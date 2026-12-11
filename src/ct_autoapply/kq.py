import time
from dataclasses import dataclass

from playwright.sync_api import Page

from . import selectores as s
from .config import Config
from .humano import escribir
from .perfil import Perfil, Resultado, normalizar


class RespuestaNoPosible(RuntimeError):
    pass


@dataclass(frozen=True)
class Turno:
    pregunta: str
    tipo: str
    opciones: tuple[str, ...] = ()


def pregunta_actual(page: Page) -> Turno | None:
    preguntas = page.evaluate(s.JS_PREGUNTAS)
    grupos = [g for g in page.evaluate(s.JS_GRUPOS_RADIO) if not g["checked"]]
    if not preguntas:
        return None
    ultima = preguntas[-1]
    if grupos:
        return Turno(ultima, "si_no", tuple(grupos[0]["opciones"]))
    campo = s.campo_texto_pregunta(page)
    if campo.count() and campo.first.is_visible() and campo.first.is_enabled():
        return Turno(ultima, "texto", ())
    return None


def leer_sugerencia(page: Page) -> str | None:
    """Texto de la "Respuesta generada con IA", o None si no hay sugerencia."""
    try:
        texto = page.evaluate(s.JS_SUGERENCIA)
    except Exception:
        return None
    if not texto or not str(texto).strip():
        return None
    return str(texto).strip()


def opcion_valida(valor: str, opciones: tuple[str, ...]) -> str | None:
    buscado = normalizar(valor)
    return next((o for o in opciones if normalizar(o) == buscado), None)


@dataclass(frozen=True)
class Decision:
    responder: bool
    valor: str | None
    motivo: str


def decidir(perfil: Perfil, turno: Turno) -> Decision:
    coincidencia = perfil.buscar_pregunta(turno.pregunta)
    if coincidencia.resultado is not Resultado.OK:
        return Decision(False, None, "Sin respuesta única en el archivo")
    entrada = coincidencia.entradas[0]
    if entrada.revisar_cada_vez:
        return Decision(False, None, "Marcada para revisar cada vez")
    valor = entrada.respuesta
    if turno.tipo == "si_no":
        opcion = next((o for o in turno.opciones if normalizar(o) == normalizar(valor)), None)
        if opcion is None:
            return Decision(False, None, f"'{valor}' no coincide con las opciones {turno.opciones}")
        valor = opcion
    return Decision(True, valor, "Respuesta del archivo")


def responder_si_no(page: Page, valor: str, cfg: Config) -> None:
    pendientes = [g for g in page.evaluate(s.JS_GRUPOS_RADIO) if not g["checked"]]
    if not pendientes:
        raise RespuestaNoPosible("No hay una pregunta de opciones pendiente")
    grupo = pendientes[0]
    opcion = opcion_valida(valor, tuple(grupo["opciones"]))
    if opcion is None:
        raise RespuestaNoPosible(f"'{valor}' no es una opción de {grupo['opciones']}")
    indice = grupo["opciones"].index(opcion)
    s.radio_opcion(page, grupo["name"]).nth(indice).click()
    time.sleep(1.5)


def responder_texto(page: Page, valor: str, cfg: Config) -> None:
    campo = s.campo_texto_pregunta(page).first
    if not campo.is_enabled():
        raise RespuestaNoPosible("El campo de texto está deshabilitado")
    escribir(campo, valor, cfg)
    campo.press("Enter")
    time.sleep(3)


def curricula_visibles(page: Page) -> list[str]:
    """Nombres de CV que muestra el formulario, para avisar antes de enviar."""
    try:
        return page.evaluate(s.JS_CURRICULUMS)
    except Exception:
        return []
