import time
from dataclasses import dataclass

from playwright.sync_api import Page

from .config import Config
from .humano import escribir
from .perfil import Perfil, Resultado, normalizar

TEXTAREA = 'textarea[placeholder="Escribe tu respuesta aquí"]'

LEER_PREGUNTAS = """
() => Array.from(document.querySelectorAll('*'))
  .filter(e => e.children.length === 0 && e.offsetParent !== null)
  .filter(e => !e.closest('[data-kq-answer-ia]'))
  .map(e => e.textContent.trim())
  .filter(t => t.startsWith('¿') && t.includes('?'))
"""

LEER_GRUPOS = """
() => {
  const grupos = {};
  const orden = [];
  document.querySelectorAll('input[type=radio]').forEach(i => {
    const etiqueta = i.closest('label') || i.parentElement;
    if (!etiqueta.offsetParent) return;
    if (!grupos[i.name]) { grupos[i.name] = {name: i.name, opciones: [], checked: false}; orden.push(i.name); }
    const texto = etiqueta.innerText.trim();
    grupos[i.name].opciones.push(texto);
    if (i.checked) grupos[i.name].checked = true;
  });
  return orden.map(n => grupos[n]);
}
"""


@dataclass(frozen=True)
class Turno:
    pregunta: str
    tipo: str
    opciones: tuple[str, ...] = ()


def pregunta_actual(page: Page) -> Turno | None:
    preguntas = page.evaluate(LEER_PREGUNTAS)
    grupos = [g for g in page.evaluate(LEER_GRUPOS) if not g["checked"]]
    if not preguntas:
        return None
    ultima = preguntas[-1]
    if grupos:
        return Turno(ultima, "si_no", tuple(grupos[0]["opciones"]))
    if page.locator(TEXTAREA).count() and page.locator(TEXTAREA).first.is_visible():
        return Turno(ultima, "texto", ())
    return None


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
    grupo = next(g for g in page.evaluate(LEER_GRUPOS) if not g["checked"])
    objetivo = normalizar(valor)
    indice = next(i for i, texto in enumerate(grupo["opciones"]) if normalizar(texto) == objetivo)
    radios = page.locator(f'label:has(input[name="{grupo["name"]}"])')
    radios.nth(indice).click()
    time.sleep(1.5)


def responder_texto(page: Page, valor: str, cfg: Config) -> None:
    campo = page.locator(TEXTAREA).first
    escribir(campo, valor, cfg)
    campo.press("Enter")
    time.sleep(3)


LEER_CV = """
() => {
  const vistos = new Set();
  const salida = [];
  document.querySelectorAll('span, div, p, a, li, strong, b').forEach(e => {
    if (e.children.length || e.offsetParent === null) return;
    const t = e.textContent.trim();
    if (t.length > 120 || !/\\.pdf$/i.test(t)) return;
    if (vistos.has(t)) return;
    vistos.add(t);
    salida.push(t);
  });
  return salida.slice(0, 5);
}
"""


def curricula_visibles(page: Page) -> list[str]:
    """Nombres de CV que muestra el formulario, para avisar antes de enviar."""
    try:
        return page.evaluate(LEER_CV)
    except Exception:
        return []
