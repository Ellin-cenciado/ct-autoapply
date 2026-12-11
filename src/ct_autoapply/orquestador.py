import time
from datetime import date

from playwright.sync_api import Page

from . import flujo, kq, listado
from . import selectores as s
from . import verificacion
from .config import Config
from .envio import verificar_tope_y_modo
from .validador import cargar_perfil, clasificar_rol, validar_carta
from .escritura import (
    ConflictoAlias,
    agregar_entrada,
    alias_en_conflicto,
    sugerir_aliases,
)
from .humano import escribir, esperar_sin_overlay, pausa
from .modelo import ClienteOllama, ErrorModelo, hechos_como_texto, proponer_carta
from .navegador import Sesion, conectar, verificar_sesion
from .perfil import Perfil, Resultado
from .registro import ESTADOS_POSTULADA, Registro

ORIGEN_SUGERENCIA = "sugerencia"
ORIGEN_USUARIO = "usuario"


class Salir(Exception):
    pass


def decidir_origen(entrada: str, hay_sugerencia: bool) -> str:
    """Valida la elección USAR/ESCRIBIR/SALIR antes de tocar la página."""
    opcion = entrada.strip().upper()
    if opcion not in ("USAR", "ESCRIBIR", "SALIR"):
        raise ValueError("elegí USAR, ESCRIBIR o SALIR")
    if opcion == "USAR" and not hay_sugerencia:
        raise ValueError("no hay una sugerencia del sitio para usar")
    return opcion


def interpretar_guardado(entrada: str) -> bool | None:
    """True para GUARDAR, False para NO GUARDAR, None si no es válido."""
    opcion = entrada.strip().upper()
    if opcion == "GUARDAR":
        return True
    if opcion == "NO GUARDAR":
        return False
    return None


def aliases_desde_entrada(entrada: str, sugeridos: list[str]) -> list[str]:
    """ENTER conserva los sugeridos; el texto reemplaza la lista, sin repetir."""
    candidatos = list(sugeridos) if not entrada.strip() else entrada.split(",")
    aliases: list[str] = []
    vistos: set[str] = set()
    for candidato in candidatos:
        alias = candidato.strip()
        clave = alias.lower()
        if not alias or clave in vistos:
            continue
        vistos.add(clave)
        aliases.append(alias)
    return aliases


def interpretar_conflicto(entrada: str) -> str | None:
    """Devuelve CANCELAR, FORZAR o None si la respuesta no es válida."""
    opcion = entrada.strip().upper()
    if opcion == "CANCELAR GUARDADO":
        return "CANCELAR"
    if opcion == "FORZAR":
        return "FORZAR"
    return None


def tipo_para_turno(turno: kq.Turno) -> str:
    return "si_no" if turno.tipo == "si_no" and turno.opciones else "texto"


def nota_guardado(origen: str, fecha: date | None = None) -> str:
    dia = fecha or date.today()
    if origen == ORIGEN_SUGERENCIA:
        etiqueta = "sugerencia del sitio"
    elif origen == ORIGEN_USUARIO:
        etiqueta = "escrito por el usuario"
    else:
        raise ValueError(f"origen inválido: {origen!r}")
    return f"confirmado por el usuario ({dia.isoformat()}), origen: {etiqueta}"


def debe_guardar(perfil: Perfil, pregunta: str) -> bool:
    """Solo se guarda cuando la pregunta no tiene ninguna entrada en el archivo."""
    return perfil.buscar_pregunta(pregunta).resultado is Resultado.SIN_COINCIDENCIA


def validar_guardado(
    ruta, aliases: list[str], titulo_excluido: str | None = None
) -> list[str]:
    return alias_en_conflicto(ruta, aliases, titulo_excluido)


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


def pregunta_repetida(turno: kq.Turno | None, respondidas: set[str]) -> bool:
    return turno is not None and turno.pregunta in respondidas


def _responder_preguntas(page: Page, perfil: Perfil, cfg: Config) -> None:
    sin_turno = 0
    sin_pregunta = 0
    respondidas: set[str] = set()
    for _ in range(90):
        turno = kq.pregunta_actual(page)
        if pregunta_repetida(turno, respondidas):
            turno = None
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
            _escribir_respuesta(page, turno, decision.valor, cfg)
            respondidas.add(turno.pregunta)
            continue
        print(f"\n  ? {turno.pregunta}\n    Motivo: {decision.motivo}")
        sugerencia = kq.leer_sugerencia(page)
        if sugerencia and not s.boton_usar_sugerencia(page).count():
            print("    Hay una sugerencia sin botón para usarla; se pide por terminal.")
            sugerencia = None
        if sugerencia:
            resultado = _responder_con_sugerencia(page, turno, sugerencia, cfg)
        else:
            resultado = _responder_manual(page, turno, cfg)
        if resultado is None:
            continue
        valor, origen = resultado
        respondidas.add(turno.pregunta)
        if debe_guardar(perfil, turno.pregunta):
            if _ofrecer_guardado(turno, valor, origen, cfg):
                perfil = Perfil(perfil.ruta)


def _responder_manual(
    page: Page, turno: kq.Turno, cfg: Config
) -> tuple[str, str] | None:
    while True:
        valor = _pedir("    Respuesta (ENTER para detener): ")
        if not valor:
            raise Salir("Detenido en una pregunta sin respuesta")
        actual = kq.pregunta_actual(page)
        if actual is None or actual.pregunta != turno.pregunta:
            print("    La pregunta cambió o ya se respondió en la página; no escribo nada.")
            return None
        if turno.tipo == "si_no":
            opcion = kq.opcion_valida(valor, turno.opciones)
            if opcion is None:
                print(f"    Debe ser una de: {turno.opciones}")
                continue
            valor = opcion
        _escribir_respuesta(page, turno, valor, cfg)
        return valor, ORIGEN_USUARIO


def _responder_con_sugerencia(
    page: Page, turno: kq.Turno, sugerencia: str, cfg: Config
) -> tuple[str, str] | None:
    print(f"    Sugerencia del sitio: {sugerencia}")
    while True:
        try:
            opcion = decidir_origen(_pedir("    USAR, ESCRIBIR o SALIR: "), True)
        except ValueError as error:
            print(f"    {error}")
            continue
        if opcion == "SALIR":
            raise Salir("Detenido en una pregunta sin respuesta")
        if opcion == "ESCRIBIR":
            return _responder_manual(page, turno, cfg)

        valor = sugerencia
        if turno.tipo == "si_no":
            coincidencia = kq.opcion_valida(valor, turno.opciones)
            if coincidencia is None:
                print(
                    f"    La sugerencia '{valor}' no coincide con {turno.opciones}; "
                    "elegí ESCRIBIR o SALIR."
                )
                continue
            valor = coincidencia
        actual = kq.pregunta_actual(page)
        if actual is None or actual.pregunta != turno.pregunta:
            print("    La pregunta cambió o ya se respondió en la página; no uso la sugerencia.")
            return None
        boton = s.boton_usar_sugerencia(page)
        if not boton.count():
            print("    No encontré el botón para usar la sugerencia.")
            return None
        boton.first.click()
        time.sleep(3)
        print(f"  ✓ {turno.pregunta} → {valor} (sugerencia del sitio)")
        return valor, ORIGEN_SUGERENCIA


def _ofrecer_guardado(
    turno: kq.Turno, respuesta: str, origen: str, cfg: Config
) -> bool:
    eleccion = ""
    while interpretar_guardado(eleccion) is None:
        eleccion = _pedir("    GUARDAR o NO GUARDAR: ")
    if not interpretar_guardado(eleccion):
        print("    La respuesta no se guardó en el archivo.")
        return False

    sugeridos = sugerir_aliases(turno.pregunta)
    etiqueta = ", ".join(sugeridos) if sugeridos else "(ninguno)"
    print(f"    Alias sugeridos: {etiqueta}")
    aliases = aliases_desde_entrada(
        _pedir("    ENTER para aceptarlos o escribe alias separados por coma: "),
        sugeridos,
    )
    while not aliases:
        aliases = aliases_desde_entrada(_pedir("    Escribe al menos un alias: "), [])

    conflictos = validar_guardado(cfg.ruta_respuestas, aliases)
    if conflictos:
        print(f"    ⚠ Conflicto de alias con: {', '.join(conflictos)}")
        decision = ""
        while interpretar_conflicto(decision) is None:
            decision = _pedir("    CANCELAR GUARDADO o FORZAR: ")
        if interpretar_conflicto(decision) != "FORZAR":
            print("    Guardado cancelado.")
            return False
        print("    Se intentará guardar sin sobrescribir ninguna entrada existente.")

    try:
        agregar_entrada(
            cfg.ruta_respuestas,
            titulo=turno.pregunta,
            aliases=aliases,
            tipo=tipo_para_turno(turno),
            respuesta=respuesta,
            nota=nota_guardado(origen),
        )
    except (ConflictoAlias, ValueError) as error:
        print(f"    No se pudo guardar: {error}")
        return False
    print("    ✓ Respuesta guardada en respuestas.md")
    return True


def _escribir_respuesta(page: Page, turno: kq.Turno, valor: str, cfg: Config) -> None:
    try:
        if turno.tipo == "si_no":
            kq.responder_si_no(page, valor, cfg)
        else:
            kq.responder_texto(page, valor, cfg)
    except kq.RespuestaNoPosible as error:
        raise Salir(f"No se pudo responder '{turno.pregunta}': {error}") from error


def _confirmar_envio(
    page: Page, oi: str, titulo: str, perfil: Perfil, cfg: Config, registro: Registro, obtener
) -> None:
    if not s.boton_enviar_cv(page).count():
        raise RuntimeError("El botón Enviar mi CV no está visible: quedan preguntas sin responder")
    cvs = kq.curricula_visibles(page)
    if cvs:
        print(f"\nCurrículum que se adjuntará: {', '.join(cvs)}")
    else:
        print("\nEl formulario no muestra el currículum; se verificará en la pantalla de éxito.")
    esperado = perfil.cv_esperado(titulo)
    if cvs and esperado and esperado not in cvs:
        print(f"⚠ Según tu archivo corresponde {esperado}, pero el formulario muestra otro.")
        if _pedir("  Escribe OTRO para enviar igual, o ENTER para detener: ") != "OTRO":
            registro.fijar(oi, titulo, "revision", "Currículum distinto al esperado; envío detenido")
            raise Salir("Envío detenido: currículum distinto al esperado")
    if _pedir("\nPreguntas completas. Escribe ENVIAR para enviar mi CV: ") != "ENVIAR":
        registro.fijar(oi, titulo, "revision", "Preguntas completas, envío no confirmado")
        raise Salir("Envío no confirmado")
    verificar_tope_y_modo(cfg, registro)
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
    s.boton_carta_previa(page).click()
    time.sleep(2)
    s.boton_carta_con_ia(page).click()


def carta_para_oferta(titulo: str, descripcion: str, cfg: Config, perfil: Perfil) -> tuple[str, str]:
    """Carta propuesta por el modelo si pasa el validador; si no, la plantilla. Devuelve (carta, origen)."""
    plantilla = perfil.carta_previa(titulo)
    rol = clasificar_rol(titulo, descripcion, cfg.palabras_soporte, cfg.palabras_desarrollo)
    if rol is None:
        return plantilla, "plantilla (rol ambiguo o sin clasificar)"
    try:
        perf = cargar_perfil(cfg.ruta_perfil)
        respuestas = cfg.ruta_respuestas.read_text(encoding="utf-8")
        propuesta = proponer_carta(
            ClienteOllama(cfg.ollama_url, cfg.modelo_local),
            descripcion,
            titulo,
            rol,
            hechos_como_texto(cfg.ruta_perfil, rol),
            perf.reglas_texto,
            respuestas,
        )
        errores = validar_carta(propuesta.carta, perf, rol, descripcion, list(propuesta.ids), respuestas)
    except (ErrorModelo, OSError) as error:
        return plantilla, f"plantilla (modelo no disponible: {error})"
    if errores:
        return plantilla, "plantilla (el validador rechazó la propuesta: " + "; ".join(errores[:3]) + ")"
    return propuesta.carta, f"modelo {cfg.modelo_local}, validado"


def _adjuntar_carta(page: Page, oi: str, titulo: str, previa: str, cfg: Config, registro: Registro, obtener) -> None:
    _abrir_carta(page)
    campo = s.textarea_carta(page)
    campo.wait_for(timeout=30000)
    time.sleep(2)
    sitio = campo.input_value()
    print("\n--- Carta previa (tuya) ---\n" + previa)
    print("\n--- Carta del sitio (IA) ---\n" + sitio)
    eleccion = _pedir("\nEscribe PREVIA para adjuntar tu carta, SITIO para la de la página, u OMITIR: ")
    if eleccion == "OMITIR":
        registro.anotar(oi, "Sin carta adjunta")
        return
    texto = previa if eleccion == "PREVIA" else sitio
    if eleccion not in ("PREVIA", "SITIO"):
        raise Salir("Opción de carta no válida")
    escribir(campo, texto, cfg)
    time.sleep(1)
    with page.expect_response(lambda r: "attachcoverletter" in r.url, timeout=60000) as respuesta:
        s.boton_enviar_carta_adjunta(page).click()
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
    previa, origen = carta_para_oferta(oferta.titulo, oferta.descripcion, cfg, perfil)
    print(f"\nCarta previa ({origen}):\n" + previa)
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
        _adjuntar_carta(page, oi, oferta.titulo, previa, cfg, registro, obtener)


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
                    try:
                        procesar(sesion, oferta.oi, cfg, perfil, registro)
                    except Salir:
                        raise
                    except Exception as error:
                        nota = f"Error: {type(error).__name__}"
                        if registro.estado(oferta.oi) is None:
                            registro.fijar(oferta.oi, oferta.titulo, "revision", nota)
                        else:
                            registro.anotar(oferta.oi, nota)
                        raise Salir(
                            f"error en '{oferta.titulo[:60]}': {error}. "
                            "La oferta queda en revisión y se retomará en la próxima ejecución."
                        ) from error
                    pausa(cfg, (3.0, 8.0))
    except Salir as motivo:
        print(f"\nSaliendo: {motivo}")
    finally:
        registro.cerrar()
