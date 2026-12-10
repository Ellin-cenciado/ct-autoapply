import time

from playwright.sync_api import Page

from . import flujo, kq, listado
from . import selectores as s
from . import verificacion
from .config import Config
from .humano import escribir, esperar_sin_overlay, pausa
from .navegador import Sesion, conectar, verificar_sesion
from .perfil import Perfil
from .registro import ESTADOS_POSTULADA, Registro


class Salir(Exception):
    pass


def _pedir(mensaje: str) -> str:
    return input(mensaje).strip()


def omitir_por_estado(estado: str | None) -> bool:
    """Se salta lo ya decidido; 'revision' y 'fallida' se pueden retomar."""
    return estado == "omitida" or estado in ESTADOS_POSTULADA


def cupo_restante(cfg: Config, registro: Registro) -> int:
    """En simulación no hay envíos, así que el tope diario no aplica."""
    if cfg.modo_simulacion:
        return cfg.max_postulaciones
    return cfg.max_postulaciones - registro.enviadas_hoy()


def _obtener(sesion: Sesion):
    return lambda url: sesion.contexto.request.get(url, timeout=30000).text()


def _responder_preguntas(page: Page, perfil: Perfil, cfg: Config) -> None:
    sin_turno = 0
    sin_pregunta = 0
    for _ in range(90):
        turno = kq.pregunta_actual(page)
        if turno is None:
            if s.boton_enviar_cv(page).count():
                sin_pregunta += 1
                if sin_pregunta >= 2:
                    return
            else:
                sin_pregunta = 0
            sin_turno += 1
            if sin_turno > 30:
                raise RuntimeError("No aparecen más preguntas ni el botón Enviar mi CV")
            time.sleep(1)
            continue
        sin_turno = 0
        sin_pregunta = 0
        decision = kq.decidir(perfil, turno)
        if decision.responder:
            print(f"  ✓ {turno.pregunta} → {decision.valor}")
            pausa(cfg, (0.5, 1.2))
            if turno.tipo == "si_no":
                kq.responder_si_no(page, decision.valor, cfg)
            else:
                kq.responder_texto(page, decision.valor, cfg)
            continue
        print(f"\n  ? {turno.pregunta}\n    Motivo: {decision.motivo}")
        valor = _pedir("    Respuesta (ENTER para detener): ")
        if not valor:
            raise Salir("Detenido en una pregunta sin respuesta")
        if turno.tipo == "si_no":
            if valor.lower() not in {o.lower() for o in turno.opciones} and valor not in turno.opciones:
                print(f"    Debe ser una de: {turno.opciones}")
                continue
            kq.responder_si_no(page, valor, cfg)
        else:
            kq.responder_texto(page, valor, cfg)


def _confirmar_envio(
    page: Page, oi: str, titulo: str, perfil: Perfil, cfg: Config, registro: Registro, obtener
) -> None:
    if not s.boton_enviar_cv(page).count():
        raise RuntimeError("El botón Enviar mi CV no está visible: quedan preguntas sin responder")
    cvs = kq.curricula_visibles(page)
    if cvs:
        print(f"\nCurrículum que se adjuntará: {', '.join(cvs)}")
    else:
        print("\nNo se pudo leer el nombre del currículum en pantalla.")
    esperado = perfil.cv_esperado(titulo)
    if esperado and esperado not in cvs:
        print(f"⚠ Según tu archivo corresponde {esperado}, pero el formulario muestra otro.")
        if _pedir("  Escribe OTRO para enviar igual, o ENTER para detener: ") != "OTRO":
            registro.fijar(oi, titulo, "revision", "Currículum distinto al esperado; envío detenido")
            raise Salir("Envío detenido: currículum distinto al esperado")
    if _pedir("\nPreguntas completas. Escribe ENVIAR para enviar mi CV: ") != "ENVIAR":
        registro.fijar(oi, titulo, "revision", "Preguntas completas, envío no confirmado")
        raise Salir("Envío no confirmado")
    esperar_sin_overlay(page)
    pausa(cfg)
    with page.expect_response(lambda r: "kq/apply" in r.url, timeout=45000) as respuesta:
        s.boton_enviar_cv(page).click()
    cuerpo = respuesta.value.json()
    resultado = flujo.interpretar(cuerpo.get("type"))
    registro.fijar(oi, titulo, resultado.estado, resultado.nota)
    if resultado.estado == "enviada" and verificacion.confirmada(obtener, oi):
        registro.fijar(oi, titulo, "confirmada", "Verificada en candidato/match")
    print(f"Resultado: {registro.estado(oi)} — {resultado.nota}")


def _abrir_carta(page: Page) -> None:
    esperar_sin_overlay(page)
    page.locator("span:visible, div:visible, a:visible, button:visible", has_text="Carta de presentación con IA").last.click()
    time.sleep(2)
    page.locator("span:visible, div:visible, a:visible, button:visible", has_text="Crea tu carta con IA").last.click()


def _adjuntar_carta(page: Page, oi: str, titulo: str, perfil: Perfil, cfg: Config, registro: Registro, obtener) -> None:
    _abrir_carta(page)
    campo = page.get_by_role("textbox", name="Introduce el cuerpo de la carta de presentación")
    campo.wait_for(timeout=30000)
    time.sleep(2)
    sitio = campo.input_value()
    previa = perfil.carta_previa(titulo)
    print("\n--- Carta previa (tuya) ---\n" + previa)
    print("\n--- Carta del sitio (IA) ---\n" + sitio)
    eleccion = _pedir("\nEscribe PREVIA para adjuntar tu carta, SITIO para la de la página, u OMITIR: ")
    if eleccion == "OMITIR":
        registro.fijar(oi, titulo, "enviada", "Sin carta adjunta")
        return
    texto = previa if eleccion == "PREVIA" else sitio
    if eleccion not in ("PREVIA", "SITIO"):
        raise Salir("Opción de carta no válida")
    escribir(campo, texto, cfg)
    time.sleep(1)
    with page.expect_response(lambda r: "attachcoverletter" in r.url, timeout=60000) as respuesta:
        page.locator("a.b_primary:visible").filter(has_text="Enviar").last.click()
    cuerpo = respuesta.value.json()
    if cuerpo.get("Success"):
        registro.fijar(oi, titulo, "carta_adjunta", f"Carta {eleccion.lower()} adjunta")
    print(f"Carta: {cuerpo.get('Message')}")


def procesar(sesion: Sesion, oi: str, cfg: Config, perfil: Perfil, registro: Registro) -> None:
    page = sesion.listado
    oferta = flujo.revisar(page, oi, cfg, registro)
    if registro.estado(oi) == "omitida":
        print(f"· {oferta.titulo[:70]} — ya postulada, omitida")
        return
    print(f"\n=== {oferta.titulo} ===")
    print(f"oi: {oi} | descripción: {len(oferta.descripcion)} caracteres")
    if registro.postulada_con_titulo(oferta.titulo):
        print("⚠ Ya tienes una postulación con este mismo título (posible duplicado).")
    print("\nCarta previa:\n" + perfil.carta_previa(oferta.titulo))
    cv = perfil.cv_esperado(oferta.titulo)
    print(f"Currículum esperado: {cv}" if cv else "Currículum esperado: sin regla para este título")
    if cfg.modo_simulacion:
        print("Modo simulación: no se pide aprobación ni se hace clic en Postularme.")
        return
    decision = _pedir("\nAPROBAR para postular, OMITIR para saltar, SALIR para terminar: ")
    if decision == "SALIR":
        raise Salir("Terminado por el usuario")
    if decision != "APROBAR":
        registro.fijar(oi, oferta.titulo, "omitida", "No aprobada")
        return
    obtener = _obtener(sesion)
    resultado = flujo.postular(page, oi, oferta.titulo, cfg, registro, True, obtener)
    print(f"Postulación: {resultado.estado} — {resultado.nota}")
    if resultado.estado == "revision":
        _responder_preguntas(page, perfil, cfg)
        _confirmar_envio(page, oi, oferta.titulo, perfil, cfg, registro, obtener)
    if registro.estado(oi) in ESTADOS_POSTULADA:
        _adjuntar_carta(page, oi, oferta.titulo, perfil, cfg, registro, obtener)


def ejecutar(terminos: list[str], cfg: Config) -> None:
    from playwright.sync_api import sync_playwright

    perfil = Perfil(cfg.ruta_respuestas)
    registro = Registro(cfg.ruta_registro)
    try:
        with sync_playwright() as p:
            sesion = conectar(p, cfg.cdp_url)
            verificar_sesion(sesion)
            for termino in terminos:
                cupo = cupo_restante(cfg, registro)
                if cupo <= 0:
                    print(f"Tope diario de {cfg.max_postulaciones} alcanzado.")
                    return
                pendientes = [o for o in listado.buscar(sesion.listado, termino, cfg) if not o.postulada]
                etiqueta = "simulación, sin tope" if cfg.modo_simulacion else f"cupo restante hoy: {cupo}"
                print(f"\n[{termino}] {len(pendientes)} pendientes ({etiqueta})")
                for oferta in pendientes:
                    if cupo_restante(cfg, registro) <= 0:
                        print("Tope diario alcanzado.")
                        return
                    if omitir_por_estado(registro.estado(oferta.oi)):
                        continue
                    procesar(sesion, oferta.oi, cfg, perfil, registro)
                    pausa(cfg, (3.0, 8.0))
    except Salir as motivo:
        print(f"\nSaliendo: {motivo}")
    finally:
        registro.cerrar()
