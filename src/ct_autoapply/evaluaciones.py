import base64
import json
import re
import subprocess
import tempfile
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from playwright.sync_api import Page

from . import selectores as s
from .config import Config
from .modelo import ClienteOllama, ErrorModelo
from .navegador import (
    PestanaNoEncontrada,
    SesionCaducada,
    SesionTest,
    conectar_test,
    verificar_sesion,
)

TIPO_UNICA = "unica"
TIPO_MULTIPLE = "multiple"
TIPO_ABIERTA = "abierta"

MAX_PAGINAS = 50


class ErrorTest(RuntimeError):
    """Error controlado al resolver un test de Computrabajo."""


class ErrorRespuestas(ErrorTest):
    pass


class ErrorTranscripcion(ErrorTest):
    pass


@dataclass(frozen=True)
class Opcion:
    texto: str
    valor: str
    nombre: str
    tipo: str


@dataclass(frozen=True)
class Pregunta:
    indice: int
    clase: str
    enunciado: str
    opciones: tuple[Opcion, ...] = ()
    tipo_dato: int = 0


@dataclass(frozen=True)
class PaginaTest:
    estado: str
    titulo: str
    contexto: str
    preguntas: tuple[Pregunta, ...]
    audios: tuple[str, ...] = ()
    progreso: str = ""
    tiempo: str = ""
    cuerpo: str = ""


@dataclass(frozen=True)
class Respuesta:
    indice: int
    opciones: tuple[int, ...] = ()
    texto: str = ""


def _clase_pregunta(datos: dict) -> str:
    opciones = datos.get("opciones") or []
    if not opciones:
        return TIPO_ABIERTA
    if any(o.get("tipo") == "checkbox" for o in opciones):
        return TIPO_MULTIPLE
    return TIPO_UNICA


def interpretar_pagina(datos: dict) -> PaginaTest:
    preguntas: list[Pregunta] = []
    for i, grupo in enumerate(datos.get("grupos") or []):
        opciones = tuple(
            Opcion(
                texto=str(o.get("texto") or ""),
                valor=str(o.get("valor") or ""),
                nombre=str(o.get("nombre") or ""),
                tipo=str(o.get("tipo") or "radio"),
            )
            for o in (grupo.get("opciones") or [])
        )
        preguntas.append(
            Pregunta(
                indice=i,
                clase=_clase_pregunta(grupo),
                enunciado=str(grupo.get("enunciado") or ""),
                opciones=opciones,
                tipo_dato=int(grupo.get("tipo") or 0),
            )
        )
    return PaginaTest(
        estado=str(datos.get("estado") or "desconocido"),
        titulo=str(datos.get("titulo") or ""),
        contexto=str(datos.get("contexto") or ""),
        preguntas=tuple(preguntas),
        audios=tuple(str(u) for u in (datos.get("audios") or [])),
        progreso=str(datos.get("progreso") or ""),
        tiempo=str(datos.get("tiempo") or ""),
        cuerpo=str(datos.get("cuerpo") or ""),
    )


def leer_pagina(page: Page) -> PaginaTest:
    return interpretar_pagina(page.evaluate(s.JS_LEER_TEST))


def _lineas_preguntas(preguntas: tuple[Pregunta, ...]) -> list[str]:
    etiquetas = {
        TIPO_UNICA: "opción única",
        TIPO_MULTIPLE: "opción múltiple",
        TIPO_ABIERTA: "respuesta abierta",
    }
    lineas: list[str] = []
    for numero, pregunta in enumerate(preguntas, start=1):
        lineas.append(f"{numero}. [{etiquetas[pregunta.clase]}] {pregunta.enunciado}")
        if pregunta.opciones:
            opciones = " | ".join(
                f"{j}) {opcion.texto}" for j, opcion in enumerate(pregunta.opciones, start=1)
            )
            lineas.append(f"   Opciones: {opciones}")
    return lineas


def construir_prompt(pagina: PaginaTest, transcripcion: str = "") -> str:
    partes = [
        "Resolvé correctamente este test de idioma. Respondé SOLO con un objeto JSON válido, sin texto adicional.",
        "",
        "CONTENIDO DEL TEST:",
        pagina.contexto.strip() or "(sin contexto)",
    ]
    if transcripcion.strip():
        partes.extend(["", "TRANSCRIPCIÓN DEL AUDIO:", transcripcion.strip()])
    partes.append("")
    partes.append(f"PREGUNTAS ({len(pagina.preguntas)}):")
    partes.extend(_lineas_preguntas(pagina.preguntas))
    partes.extend(
        [
            "",
            "Devolvé exactamente un JSON con esta forma:",
            '{"respuestas": [{"indice": 1, "opciones": [2]}, ...]}',
            '- "indice" es el número de pregunta (1..N).',
            '- En preguntas de opción única, "opciones" tiene un solo número de opción.',
            '- En preguntas de opción múltiple, "opciones" tiene todos los números correctos.',
            '- En preguntas abiertas, usá {"indice": N, "texto": "respuesta breve"}.',
            "- Los números de opción son los de la lista (1..M), no el texto de la opción.",
        ]
    )
    return "\n".join(partes)


def _extraer_json(texto: str):
    if not isinstance(texto, str):
        raise ErrorRespuestas("La respuesta del modelo no es texto")
    decodificador = json.JSONDecoder()
    for inicio, caracter in enumerate(texto):
        if caracter not in "{[":
            continue
        try:
            objeto, _ = decodificador.raw_decode(texto[inicio:])
        except json.JSONDecodeError:
            continue
        if isinstance(objeto, (dict, list)):
            return objeto
    raise ErrorRespuestas("No se encontró un JSON válido en la respuesta del modelo")


def _entero(valor) -> int | None:
    if isinstance(valor, bool):
        return None
    if isinstance(valor, int):
        return valor
    if isinstance(valor, str) and valor.strip().isdigit():
        return int(valor.strip())
    return None


def _normalizar_texto(texto: str) -> str:
    descompuesto = unicodedata.normalize("NFD", texto)
    sin_tildes = "".join(c for c in descompuesto if unicodedata.category(c) != "Mn")
    return re.sub(
        r"\s+",
        " ",
        sin_tildes.replace("\u00a0", " ").replace("´", "'").replace("’", "'"),
    ).strip().lower()


def _indice_opcion(valor, opciones: tuple[Opcion, ...]) -> int | None:
    """Acepta el número de opción (1..M) o el texto exacto de la opción."""
    if isinstance(valor, bool):
        return None
    if isinstance(valor, int):
        return valor - 1 if 1 <= valor <= len(opciones) else None
    if not isinstance(valor, str):
        return None
    texto = valor.strip()
    if texto.isdigit():
        numero = int(texto)
        if 1 <= numero <= len(opciones):
            return numero - 1
    normalizado = _normalizar_texto(texto)
    for i, opcion in enumerate(opciones):
        if _normalizar_texto(opcion.texto) == normalizado:
            return i
    return None


def parsear_respuestas(
    texto: str, preguntas: tuple[Pregunta, ...] | list[Pregunta]
) -> tuple[Respuesta, ...]:
    objeto = _extraer_json(texto)
    if isinstance(objeto, dict):
        lista = objeto.get("respuestas")
    else:
        lista = objeto
    if not isinstance(lista, list):
        raise ErrorRespuestas('El JSON debe contener una lista "respuestas"')

    por_indice: dict[int, dict] = {}
    for elemento in lista:
        if not isinstance(elemento, dict):
            raise ErrorRespuestas("Cada respuesta debe ser un objeto JSON")
        numero = _entero(elemento.get("indice"))
        if numero is None:
            raise ErrorRespuestas('Cada respuesta necesita "indice" numérico')
        if numero in por_indice:
            raise ErrorRespuestas(f"La pregunta {numero} aparece repetida")
        por_indice[numero] = elemento

    respuestas: list[Respuesta] = []
    for pregunta in preguntas:
        numero = pregunta.indice + 1
        elemento = por_indice.get(numero)
        if elemento is None:
            raise ErrorRespuestas(f"Falta la respuesta de la pregunta {numero}")
        if pregunta.clase == TIPO_ABIERTA:
            valor = elemento.get("texto")
            if not isinstance(valor, str) or not valor.strip():
                raise ErrorRespuestas(f'La pregunta {numero} necesita un "texto" no vacío')
            respuestas.append(Respuesta(pregunta.indice, texto=valor.strip()))
            continue
        bruto = elemento.get("opciones")
        if bruto is None:
            bruto = elemento.get("opcion")
        if bruto is None:
            raise ErrorRespuestas(f'La pregunta {numero} necesita "opciones"')
        if isinstance(bruto, (int, str)):
            valores = [bruto]
        elif isinstance(bruto, list):
            valores = bruto
        else:
            raise ErrorRespuestas(
                f'Las "opciones" de la pregunta {numero} deben ser una lista'
            )
        elegidas: list[int] = []
        for valor in valores:
            indice = _indice_opcion(valor, pregunta.opciones)
            if indice is None:
                raise ErrorRespuestas(f"Opción inválida en la pregunta {numero}: {valor!r}")
            elegidas.append(indice)
        if len(set(elegidas)) != len(elegidas):
            raise ErrorRespuestas(f"Hay opciones repetidas en la pregunta {numero}")
        if pregunta.clase == TIPO_UNICA and len(elegidas) != 1:
            raise ErrorRespuestas(
                f"La pregunta {numero} es de opción única y necesita exactamente una opción"
            )
        if pregunta.clase == TIPO_MULTIPLE and not elegidas:
            raise ErrorRespuestas(f"La pregunta {numero} necesita al menos una opción")
        respuestas.append(Respuesta(pregunta.indice, opciones=tuple(sorted(elegidas))))
    return tuple(respuestas)


def resolver_pagina(
    pagina: PaginaTest,
    cliente: ClienteOllama,
    transcripcion: str = "",
    intentos: int = 2,
) -> tuple[Respuesta, ...]:
    prompt = construir_prompt(pagina, transcripcion)
    max_tokens = min(4096, max(600, 80 * len(pagina.preguntas) + 200))
    ultimo_error = ""
    for intento in range(intentos):
        actual = prompt
        if intento:
            actual += (
                f"\n\nATENCIÓN: tu respuesta anterior no fue válida ({ultimo_error}). "
                "Respondé otra vez SOLO con el objeto JSON válido, con una entrada por cada pregunta."
            )
        texto = cliente.generar(actual, num_predict=max_tokens)
        try:
            return parsear_respuestas(texto, pagina.preguntas)
        except ErrorRespuestas as error:
            ultimo_error = str(error)
    raise ErrorRespuestas(f"No se obtuvieron respuestas válidas del modelo: {ultimo_error}")


def comando_asr(cfg: Config, wav: Path) -> list[str]:
    ejecutable = cfg.asr_ejecutable.strip()
    if not ejecutable:
        raise ErrorTranscripcion(
            "No hay transcriptor configurado; usá --asr RUTA o configurá asr_ejecutable"
        )
    return [ejecutable, "asr", "transcribe", "--wav", str(wav), "--json"]


def parsear_salida_asr(salida: str) -> str:
    decodificador = json.JSONDecoder()
    for inicio, caracter in enumerate(salida):
        if caracter != "{":
            continue
        try:
            objeto, _ = decodificador.raw_decode(salida[inicio:])
        except json.JSONDecodeError:
            continue
        transcripcion = objeto.get("transcript") if isinstance(objeto, dict) else None
        if isinstance(transcripcion, str) and transcripcion.strip():
            return transcripcion.strip()
    coincidencia = re.search(r"^transcript:\s*(.+)$", salida, re.MULTILINE)
    if coincidencia:
        return coincidencia.group(1).strip()
    raise ErrorTranscripcion("El transcriptor no devolvió una transcripción")


def transcribir_wav(cfg: Config, wav: Path) -> str:
    comando = comando_asr(cfg, wav)
    try:
        resultado = subprocess.run(
            comando,
            cwd=cfg.asr_directorio.strip() or None,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=cfg.asr_tiempo_limite,
        )
    except FileNotFoundError as error:
        raise ErrorTranscripcion(f"No se encontró el transcriptor: {comando[0]}") from error
    except subprocess.TimeoutExpired as error:
        raise ErrorTranscripcion(
            f"El transcriptor tardó más de {cfg.asr_tiempo_limite} s"
        ) from error
    except OSError as error:
        raise ErrorTranscripcion(f"No se pudo ejecutar el transcriptor: {error}") from error
    salida = (resultado.stdout or "") + "\n" + (resultado.stderr or "")
    for candidata in (resultado.stdout or "", salida):
        try:
            return parsear_salida_asr(candidata)
        except ErrorTranscripcion:
            continue
    detalle = salida.strip()[-400:]
    raise ErrorTranscripcion(f"El transcriptor falló: {detalle or 'sin salida'}")


def obtener_wav(contexto, page: Page, url: str) -> bytes:
    respuesta = contexto.request.get(url, timeout=60000)
    if not respuesta.ok:
        raise ErrorTranscripcion(f"No se pudo descargar el audio ({respuesta.status}): {url}")
    base64_audio = base64.b64encode(respuesta.body()).decode("ascii")
    wav_b64 = page.evaluate(s.JS_AUDIO_A_WAV, base64_audio)
    if not isinstance(wav_b64, str) or not wav_b64:
        raise ErrorTranscripcion(f"El navegador no pudo decodificar el audio: {url}")
    return base64.b64decode(wav_b64)


def transcribir_audios(
    contexto,
    page: Page,
    urls: tuple[str, ...] | list[str],
    cfg: Config,
    transcriptor: Callable[[Config, Path], str] | None = None,
) -> str:
    transcribir = transcriptor or transcribir_wav
    partes: list[str] = []
    with tempfile.TemporaryDirectory(prefix="ct-test-") as carpeta:
        for numero, url in enumerate(urls, start=1):
            wav = obtener_wav(contexto, page, url)
            ruta = Path(carpeta) / f"audio_{numero}.wav"
            ruta.write_bytes(wav)
            texto = transcribir(cfg, ruta).strip()
            if texto:
                partes.append(texto)
    if not partes:
        raise ErrorTranscripcion("El transcriptor devolvió transcripciones vacías")
    return "\n\n".join(partes)


def marcar_respuestas(
    page: Page, pagina: PaginaTest, respuestas: tuple[Respuesta, ...] | list[Respuesta]
) -> None:
    for respuesta in respuestas:
        pregunta = pagina.preguntas[respuesta.indice]
        if pregunta.clase == TIPO_ABIERTA:
            campo = s.grupo_test(page, pregunta.indice).locator("textarea, input[type=text]").first
            campo.fill(respuesta.texto)
            continue
        for numero in respuesta.opciones:
            opcion = pregunta.opciones[numero]
            s.opcion_test(page, opcion.nombre, opcion.valor).evaluate("e => e.click()")


def faltantes_respuestas(page: Page) -> list[int]:
    return list(page.evaluate(s.JS_TEST_FALTANTES))


def avanzar(page: Page) -> None:
    boton = s.boton_siguiente_test(page)
    with page.expect_navigation(wait_until="domcontentloaded", timeout=45000):
        boton.click()


def iniciar(page: Page) -> None:
    boton = s.boton_empezar_test(page)
    with page.expect_navigation(wait_until="domcontentloaded", timeout=45000):
        boton.click()


def resumen_resultado(cuerpo: str) -> str:
    lineas = [linea.strip() for linea in cuerpo.splitlines() if linea.strip()]
    claves = [
        linea
        for linea in lineas
        if re.search(r"felicidades|has completado|nivel", linea, re.IGNORECASE)
    ]
    if claves:
        return " | ".join(claves[:4])
    return lineas[0] if lineas else "(sin mensaje)"


def _resumen_pagina(pagina: PaginaTest) -> str:
    primera = pagina.contexto.splitlines()[0].strip() if pagina.contexto else ""
    partes = [
        pagina.titulo,
        primera,
        pagina.progreso,
        f"tiempo {pagina.tiempo}" if pagina.tiempo else "",
    ]
    return " | ".join(parte for parte in partes if parte)


def opciones_elegidas(pregunta: Pregunta, respuesta: Respuesta) -> str:
    if pregunta.clase == TIPO_ABIERTA:
        return respuesta.texto
    return " | ".join(pregunta.opciones[i].texto for i in respuesta.opciones)


def imprimir_respuestas(pagina: PaginaTest, respuestas: tuple[Respuesta, ...]) -> None:
    for respuesta in respuestas:
        pregunta = pagina.preguntas[respuesta.indice]
        print(
            f"  {pregunta.indice + 1}. {pregunta.enunciado[:140]} → "
            f"{opciones_elegidas(pregunta, respuesta)}"
        )


def _pedir(mensaje: str) -> str:
    return input(mensaje).strip()


def _preparar_respuestas(
    page: Page,
    datos: PaginaTest,
    cfg: Config,
    cliente: ClienteOllama,
    transcriptor: Callable[[Config, Path], str] | None,
) -> tuple[Respuesta, ...]:
    transcripcion = ""
    if datos.audios:
        print(f"  Audio detectado ({len(datos.audios)}); transcribiendo...")
        transcripcion = transcribir_audios(
            page.context, page, datos.audios, cfg, transcriptor
        )
        resumen = transcripcion[:400].replace("\n", " ")
        print("  Transcripción: " + resumen + ("..." if len(transcripcion) > 400 else ""))
    respuestas = resolver_pagina(datos, cliente, transcripcion)
    imprimir_respuestas(datos, respuestas)
    return respuestas


def _simular(
    page: Page,
    datos: PaginaTest,
    cfg: Config,
    cliente: ClienteOllama,
    transcriptor: Callable[[Config, Path], str] | None,
) -> int:
    print(f"\nSimulación: test en curso | {_resumen_pagina(datos)}")
    if not datos.preguntas:
        raise ErrorTest("No se encontraron preguntas en la página del test")
    print(f"  {len(datos.preguntas)} preguntas detectadas")
    _preparar_respuestas(page, datos, cfg, cliente, transcriptor)
    print("\nModo simulación: no se marcó ninguna respuesta ni se avanzó de página.")
    return 0


def _resolver_test(
    page: Page,
    cfg: Config,
    cliente: ClienteOllama,
    transcriptor: Callable[[Config, Path], str] | None,
) -> int:
    for numero in range(1, MAX_PAGINAS + 1):
        datos = leer_pagina(page)
        if datos.estado == "finalizado":
            print("\nTest completado.")
            print("Resultado: " + resumen_resultado(datos.cuerpo))
            return 0
        if datos.estado != "en_curso":
            raise ErrorTest(
                "La página del test cambió a un estado inesperado: "
                + resumen_resultado(datos.cuerpo)
            )
        if not datos.preguntas:
            raise ErrorTest("No se encontraron preguntas en la página del test")
        print(
            f"\n--- Página {numero} | {_resumen_pagina(datos)} | "
            f"{len(datos.preguntas)} preguntas ---"
        )
        respuestas = _preparar_respuestas(page, datos, cfg, cliente, transcriptor)
        marcar_respuestas(page, datos, respuestas)
        faltan = faltantes_respuestas(page)
        if faltan:
            raise ErrorTest(f"Quedaron preguntas sin responder: {[i + 1 for i in faltan]}")
        avanzar(page)
    raise ErrorTest(f"Se superó el máximo de {MAX_PAGINAS} páginas sin terminar el test")


def _recorrer(
    page: Page,
    cfg: Config,
    cliente: ClienteOllama,
    transcriptor: Callable[[Config, Path], str] | None,
) -> int:
    pagina = leer_pagina(page)
    if pagina.estado == "finalizado":
        print("El test ya está completado: " + resumen_resultado(pagina.cuerpo))
        return 0
    if pagina.estado == "desconocido":
        raise ErrorTest("No se reconoció la pantalla del test: " + resumen_resultado(pagina.cuerpo))
    if pagina.estado == "inicio":
        if cfg.modo_simulacion:
            print("Test detectado en la pantalla de inicio.")
            print("Modo simulación: no se inicia el test. Usa --real para empezar y resolverlo.")
            return 0
        print("Test detectado en la pantalla de inicio.")
        print("Al empezar corre el tiempo y la prueba no se puede repetir hasta el próximo mes.")
        if _pedir("Escribe EMPEZAR para iniciar el test: ") != "EMPEZAR":
            print("No iniciado. Nada se envió.")
            return 0
        iniciar(page)
        pagina = leer_pagina(page)
        if pagina.estado == "finalizado":
            print("El test ya está completado: " + resumen_resultado(pagina.cuerpo))
            return 0
        if pagina.estado != "en_curso":
            raise ErrorTest("Después de iniciar no apareció la página del test")
    if pagina.estado != "en_curso":
        raise ErrorTest("Estado de página inesperado: " + resumen_resultado(pagina.cuerpo))
    if cfg.modo_simulacion:
        return _simular(page, pagina, cfg, cliente, transcriptor)
    print(f"Test en curso: {_resumen_pagina(pagina)}")
    print("Las respuestas se marcan y se avanza de página automáticamente.")
    if _pedir("Escribe RESOLVER para responder el test en curso: ") != "RESOLVER":
        print("No iniciado. No se respondió ninguna página.")
        return 0
    return _resolver_test(page, cfg, cliente, transcriptor)


def ejecutar(
    cfg: Config,
    cliente: ClienteOllama | None = None,
    transcriptor: Callable[[Config, Path], str] | None = None,
) -> int:
    from playwright.sync_api import sync_playwright

    cliente = cliente or ClienteOllama(cfg.ollama_url, cfg.modelo_local)
    try:
        with sync_playwright() as p:
            sesion: SesionTest = conectar_test(p, cfg.cdp_url)
            verificar_sesion(sesion)
            return _recorrer(sesion.pagina, cfg, cliente, transcriptor)
    except (ErrorTest, ErrorModelo, PestanaNoEncontrada, SesionCaducada) as error:
        print(f"Error: {error}")
        return 1
