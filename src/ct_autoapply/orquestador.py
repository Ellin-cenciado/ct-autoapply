import time
from datetime import date

from playwright.sync_api import Error as PlaywrightError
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
from .modelo import (
    ClienteOllama,
    ErrorModelo,
    PropuestaRespuesta,
    hechos_como_texto,
    limpiar_respuesta,
    proponer_carta,
    proponer_respuesta,
)
from .navegador import Sesion, conectar, verificar_sesion
from .perfil import Perfil, Resultado
from .registro import ESTADOS_POSTULADA, Registro

ORIGEN_SUGERENCIA = "sugerencia"
ORIGEN_USUARIO = "usuario"
ORIGEN_USUARIO_MODELO = "usuario_modelo"
ORIGEN_MODELO = "modelo"


class Salir(Exception):
    pass


def decidir_origen(entrada: str, hay_sitio: bool, hay_modelo: bool) -> str:
    """Valida la elección SITIO/MODELO/ESCRIBIR/SALIR antes de tocar la página."""
    opcion = entrada.strip().upper()
    if opcion not in ("SITIO", "MODELO", "ESCRIBIR", "SALIR"):
        raise ValueError("elegí SITIO, MODELO, ESCRIBIR o SALIR")
    if opcion == "SITIO" and not hay_sitio:
        raise ValueError("no hay una sugerencia del sitio para usar")
    if opcion == "MODELO" and not hay_modelo:
        raise ValueError("no hay una propuesta del modelo local para usar")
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
    elif origen == ORIGEN_USUARIO_MODELO:
        etiqueta = "escrito por el usuario y corregido por el modelo local"
    elif origen == ORIGEN_MODELO:
        etiqueta = "propuesta del modelo local confirmada por el usuario"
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


def _responder_preguntas(
    page: Page, perfil: Perfil, cfg: Config, titulo: str = "", descripcion: str = ""
) -> None:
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
            print(f"    Sugerencia del sitio (sin botón para usarla): {sugerencia}")
            sugerencia = None
        propuesta = _propuesta_modelo(turno, perfil, cfg, titulo, descripcion)
        resultado = _responder_con_opciones(
            page, turno, sugerencia, propuesta, cfg, titulo, descripcion
        )
        if resultado is None:
            continue
        valor, origen = resultado
        respondidas.add(turno.pregunta)
        if debe_guardar(perfil, turno.pregunta):
            if _ofrecer_guardado(turno, valor, origen, cfg):
                perfil = Perfil(perfil.ruta)


def _limpiar_respuesta_usuario(
    valor: str, turno: kq.Turno, cfg: Config, titulo: str = "", descripcion: str = ""
) -> tuple[str, str]:
    """Pasa la respuesta escrita por el usuario por el modelo local para pulirla."""
    if not cfg.usar_modelo_respuestas:
        return valor, ORIGEN_USUARIO
    try:
        limpia = limpiar_respuesta(
            ClienteOllama(cfg.ollama_url, cfg.modelo_local),
            valor,
            turno.pregunta,
            tipo_para_turno(turno),
            turno.opciones,
            titulo,
        )
    except (ErrorModelo, OSError, ValueError) as error:
        print(f"    No se pudo limpiar la respuesta con el modelo local: {error}")
        return valor, ORIGEN_USUARIO
    if limpia is None:
        print("    El modelo local no devolvió una respuesta limpia válida; se usa la original.")
        return valor, ORIGEN_USUARIO
    if limpia != valor:
        print(f"    Respuesta corregida por el modelo local: {limpia}")
    return limpia, ORIGEN_USUARIO_MODELO


def _responder_manual(
    page: Page, turno: kq.Turno, cfg: Config, titulo: str = "", descripcion: str = ""
) -> tuple[str, str] | None:
    while True:
        valor = _pedir("    Respuesta (ENTER para detener): ")
        if not valor:
            raise Salir("Detenido en una pregunta sin respuesta")
        actual = kq.pregunta_actual(page)
        if (
            actual is None
            or actual.tipo != turno.tipo
            or not kq.misma_pregunta(turno.pregunta, actual.pregunta)
        ):
            print("    La pregunta cambió o ya se respondió en la página; no escribo nada.")
            return None
        turno = actual
        if turno.tipo == "si_no":
            opcion = kq.opcion_valida(valor, turno.opciones)
            if opcion is None:
                print(f"    Debe ser una de: {turno.opciones}")
                continue
            valor = opcion
        valor_final, origen = _limpiar_respuesta_usuario(valor, turno, cfg, titulo, descripcion)
        _escribir_respuesta(page, turno, valor_final, cfg)
        return valor_final, origen


def _propuesta_modelo(
    turno: kq.Turno, perfil: Perfil, cfg: Config, titulo: str, descripcion: str
) -> PropuestaRespuesta | None:
    """Propone una respuesta con el modelo local a partir del perfil y las respuestas guardadas."""
    if not cfg.usar_modelo_respuestas:
        return None
    try:
        perf = cargar_perfil(cfg.ruta_perfil)
        rol = clasificar_rol(
            titulo, descripcion, cfg.palabras_soporte, cfg.palabras_desarrollo
        )
        respuestas = cfg.ruta_respuestas.read_text(encoding="utf-8")
        return proponer_respuesta(
            ClienteOllama(cfg.ollama_url, cfg.modelo_local),
            turno.pregunta,
            turno.tipo,
            turno.opciones,
            titulo,
            descripcion,
            rol,
            hechos_como_texto(cfg.ruta_perfil, rol),
            respuestas,
        )
    except (ErrorModelo, OSError, ValueError) as error:
        print(f"    No se pudo obtener una propuesta del modelo local: {error}")
        return None


def _valor_para_turno(valor: str, turno: kq.Turno) -> str | None:
    if turno.tipo != "si_no":
        return valor
    return kq.opcion_valida(valor, turno.opciones)


def _aplicar_sugerencia_sitio(
    page: Page, turno: kq.Turno, valor: str, cfg: Config
) -> tuple[str, str] | None:
    actual = kq.pregunta_actual(page)
    if (
        actual is None
        or actual.tipo != turno.tipo
        or not kq.misma_pregunta(turno.pregunta, actual.pregunta)
    ):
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


def _aplicar_propuesta_modelo(
    page: Page, turno: kq.Turno, valor: str, cfg: Config
) -> tuple[str, str] | None:
    actual = kq.pregunta_actual(page)
    if (
        actual is None
        or actual.tipo != turno.tipo
        or not kq.misma_pregunta(turno.pregunta, actual.pregunta)
    ):
        print("    La pregunta cambió o ya se respondió en la página; no uso la propuesta.")
        return None
    _escribir_respuesta(page, turno, valor, cfg)
    print(f"  ✓ {turno.pregunta} → {valor} (propuesta del modelo local)")
    return valor, ORIGEN_MODELO


def _responder_con_opciones(
    page: Page,
    turno: kq.Turno,
    sugerencia: str | None,
    propuesta: PropuestaRespuesta | None,
    cfg: Config,
    titulo: str = "",
    descripcion: str = "",
) -> tuple[str, str] | None:
    if sugerencia:
        print(f"    Sugerencia del sitio: {sugerencia}")
    if propuesta is not None:
        print(f"    Propuesta del modelo local: {propuesta.respuesta}")
    if not sugerencia and propuesta is None:
        return _responder_manual(page, turno, cfg, titulo, descripcion)
    while True:
        try:
            opcion = decidir_origen(
                _pedir("    SITIO, MODELO, ESCRIBIR o SALIR: "),
                bool(sugerencia),
                propuesta is not None,
            )
        except ValueError as error:
            print(f"    {error}")
            continue
        if opcion == "SALIR":
            raise Salir("Detenido en una pregunta sin respuesta")
        if opcion == "ESCRIBIR":
            return _responder_manual(page, turno, cfg, titulo, descripcion)
        if opcion == "SITIO":
            valor = _valor_para_turno(sugerencia, turno)
            if valor is None:
                print(
                    f"    La sugerencia '{sugerencia}' no coincide con {turno.opciones}; "
                    "elegí otra opción."
                )
                continue
            return _aplicar_sugerencia_sitio(page, turno, valor, cfg)
        valor = _valor_para_turno(propuesta.respuesta, turno)
        if valor is None:
            print(
                f"    La propuesta '{propuesta.respuesta}' no coincide con {turno.opciones}; "
                "elegí otra opción."
            )
            continue
        return _aplicar_propuesta_modelo(page, turno, valor, cfg)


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


def _recuperar_envio_manual(
    oi: str, titulo: str, registro: Registro, obtener
) -> bool:
    """Si el usuario ya envió la postulación desde el navegador, deja el estado confirmado."""
    try:
        if not verificacion.confirmada(obtener, oi):
            return False
    except Exception:
        return False
    registro.fijar(
        oi,
        titulo,
        "confirmada",
        "Verificada en candidato/match (envío manual desde el navegador)",
    )
    print("\nLa postulación ya figura como enviada en candidato/match; se registra como confirmada.")
    return True


def _confirmar_envio(
    page: Page, oi: str, titulo: str, perfil: Perfil, cfg: Config, registro: Registro, obtener
) -> None:
    if not s.boton_enviar_cv(page).count():
        if _recuperar_envio_manual(oi, titulo, registro, obtener):
            return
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
    if _recuperar_envio_manual(oi, titulo, registro, obtener):
        return
    verificar_tope_y_modo(cfg, registro)
    esperar_sin_overlay(page)
    pausa(cfg)
    try:
        with page.expect_response(lambda r: "kq/apply" in r.url, timeout=45000) as respuesta:
            s.boton_enviar_cv(page).click()
        cuerpo = respuesta.value.json()
    except PlaywrightError:
        if _recuperar_envio_manual(oi, titulo, registro, obtener):
            return
        raise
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
    """Carta redactada por el modelo a partir de la plantilla, el perfil y la oferta.

    Si el modelo no está disponible o el validador rechaza la propuesta, devuelve la
    plantilla. Devuelve (carta, origen).
    """
    plantilla = perfil.carta_previa(titulo)
    rol = clasificar_rol(titulo, descripcion, cfg.palabras_soporte, cfg.palabras_desarrollo)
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
            plantilla,
        )
        errores = validar_carta(
            propuesta.carta,
            perf,
            rol,
            f"{titulo}\n{descripcion}",
            list(propuesta.ids),
            respuestas,
        )
    except (ErrorModelo, OSError) as error:
        return plantilla, f"plantilla (modelo no disponible: {error})"
    if errores:
        return plantilla, "plantilla (el validador rechazó la propuesta: " + "; ".join(errores[:3]) + ")"
    return propuesta.carta, f"modelo {cfg.modelo_local}, validado"


def _respuesta_carta_ok(respuestas_carta) -> bool:
    for respuesta in respuestas_carta:
        try:
            cuerpo = respuesta.json()
        except Exception:
            continue
        if isinstance(cuerpo, dict) and cuerpo.get("Success"):
            return True
    return False


def _carta_enviada_manualmente(respuestas_carta, oi: str, titulo: str, registro: Registro) -> bool:
    if _respuesta_carta_ok(respuestas_carta):
        registro.fijar(
            oi, titulo, "carta_adjunta", "Carta enviada manualmente desde el navegador"
        )
        print("\nCarta enviada manualmente desde el navegador detectada; se registra como adjunta.")
        return True
    return False


def _recuperar_carta_manual(
    respuestas_carta, oi: str, titulo: str, registro: Registro, obtener
) -> bool:
    """Recupera el flujo solo cuando la ventana de carta falló o ya no está disponible."""
    if _carta_enviada_manualmente(respuestas_carta, oi, titulo, registro):
        return True
    try:
        confirmada = verificacion.confirmada(obtener, oi)
    except Exception:
        confirmada = False
    if confirmada:
        estado = registro.estado(oi)
        nota = "Verificada en candidato/match; carta no adjuntada desde el programa"
        if estado in (None, "revision", "enviada"):
            registro.fijar(oi, titulo, "confirmada", nota)
        elif estado == "confirmada":
            registro.anotar(oi, nota)
        print(
            "\nLa ventana de carta ya no está disponible y la postulación figura como enviada; "
            "se continúa sin adjuntar carta."
        )
        return True
    return False


def _adjuntar_carta(page: Page, oi: str, titulo: str, previa: str, cfg: Config, registro: Registro, obtener) -> None:
    respuestas_carta = []

    def guardar_respuesta(respuesta):
        if "attachcoverletter" in respuesta.url:
            respuestas_carta.append(respuesta)

    page.on("response", guardar_respuesta)
    try:
        try:
            _abrir_carta(page)
            campo = s.textarea_carta(page)
            campo.wait_for(timeout=30000)
            time.sleep(2)
            sitio = campo.input_value()
        except PlaywrightError:
            page.wait_for_timeout(500)
            if _recuperar_carta_manual(respuestas_carta, oi, titulo, registro, obtener):
                return
            raise
        print("\n--- Carta previa (tuya) ---\n" + previa)
        print("\n--- Carta del sitio (IA) ---\n" + sitio)
        eleccion = _pedir("\nEscribe PREVIA para adjuntar tu carta, SITIO para la de la página, u OMITIR: ")
        page.wait_for_timeout(500)
        if _carta_enviada_manualmente(respuestas_carta, oi, titulo, registro):
            return
        if eleccion == "OMITIR":
            registro.anotar(oi, "Sin carta adjunta")
            return
        texto = previa if eleccion == "PREVIA" else sitio
        if eleccion not in ("PREVIA", "SITIO"):
            raise Salir("Opción de carta no válida")
        try:
            escribir(campo, texto, cfg)
            time.sleep(1)
            with page.expect_response(lambda r: "attachcoverletter" in r.url, timeout=60000) as respuesta:
                s.boton_enviar_carta_adjunta(page).click()
            cuerpo = respuesta.value.json()
        except PlaywrightError:
            page.wait_for_timeout(500)
            if _recuperar_carta_manual(respuestas_carta, oi, titulo, registro, obtener):
                return
            raise
        if cuerpo.get("Success"):
            registro.fijar(oi, titulo, "carta_adjunta", f"Carta {eleccion.lower()} adjunta")
        print(f"Carta: {cuerpo.get('Message')}")
    finally:
        page.remove_listener("response", guardar_respuesta)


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
        _responder_preguntas(page, perfil, cfg, oferta.titulo, oferta.descripcion)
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
                for pagina in range(1, listado.MAX_PAGINAS + 1):
                    cupo = cupo_restante(cfg, registro)
                    if cupo <= 0:
                        print(f"Tope diario de {cfg.max_postulaciones} alcanzado.")
                        return
                    ofertas = listado.buscar(sesion.listado, termino, cfg, pagina)
                    if not ofertas:
                        break
                    hay_mas = listado.hay_siguiente(sesion.listado)
                    pendientes = [o for o in ofertas if not o.postulada]
                    etiqueta = "simulación, sin tope" if cfg.modo_simulacion else f"cupo restante hoy: {cupo}"
                    print(f"\n[{termino}] página {pagina}: {len(pendientes)} pendientes ({etiqueta})")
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
                            estado_actual = registro.estado(oferta.oi)
                            if estado_actual in ESTADOS_POSTULADA:
                                raise Salir(
                                    f"error en '{oferta.titulo[:60]}': {error}. "
                                    f"La oferta ya figura como {estado_actual} y no se reintentará."
                                ) from error
                            try:
                                confirmada = verificacion.confirmada(_obtener(sesion), oferta.oi)
                            except Exception:
                                confirmada = False
                            if confirmada:
                                registro.fijar(
                                    oferta.oi,
                                    oferta.titulo,
                                    "confirmada",
                                    "Verificada en candidato/match tras error",
                                )
                                raise Salir(
                                    f"error en '{oferta.titulo[:60]}': {error}. "
                                    "La postulación figura como enviada en candidato/match; "
                                    "se registra como confirmada."
                                ) from error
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
                    if not hay_mas:
                        break
    except Salir as motivo:
        print(f"\nSaliendo: {motivo}")
    finally:
        registro.cerrar()
