from dataclasses import dataclass

from playwright.sync_api import Page, TimeoutError

from . import selectores as s
from .config import Config
from .humano import pausa
from .perfil import normalizar

DOMINIO = "ar.computrabajo.com"


@dataclass(frozen=True)
class OfertaResumen:
    oi: str
    titulo: str
    postulada: bool


def url_busqueda(termino: str, ubicacion: str) -> str:
    slug = normalizar(termino).replace(" ", "-")
    lugar = normalizar(ubicacion).replace(" ", "-")
    return f"https://{DOMINIO}/trabajo-de-{slug}-en-{lugar}"


def buscar(page: Page, termino: str, cfg: Config) -> list[OfertaResumen]:
    pausa(cfg)
    page.goto(url_busqueda(termino, cfg.ubicacion), wait_until="domcontentloaded")
    try:
        s.contenedor_tarjetas(page).first.wait_for(state="attached", timeout=15000)
        page.wait_for_load_state("networkidle", timeout=15000)
    except TimeoutError:
        return []
    return ofertas(page)


def ofertas(page: Page) -> list[OfertaResumen]:
    filas = page.evaluate(s.JS_TARJETAS)
    vistas: set[str] = set()
    resultado = []
    for fila in filas:
        if not fila["oi"] or fila["oi"] in vistas:
            continue
        vistas.add(fila["oi"])
        resultado.append(OfertaResumen(fila["oi"], fila["titulo"], fila["postulada"]))
    return resultado


def pendientes(page: Page) -> list[OfertaResumen]:
    return [oferta for oferta in ofertas(page) if not oferta.postulada]
