from dataclasses import dataclass

from playwright.sync_api import Page, TimeoutError

from . import selectores as s
from .config import Config
from .humano import pausa
from .perfil import normalizar

DOMINIO = "ar.computrabajo.com"
MAX_PAGINAS = 50


@dataclass(frozen=True)
class OfertaResumen:
    oi: str
    titulo: str
    postulada: bool


def url_busqueda(termino: str, ubicacion: str, pagina: int = 1) -> str:
    slug = normalizar(termino).replace(" ", "-")
    lugar = normalizar(ubicacion).replace(" ", "-")
    base = f"https://{DOMINIO}/trabajo-de-{slug}-en-{lugar}"
    return base if pagina <= 1 else f"{base}?p={pagina}"


def buscar(page: Page, termino: str, cfg: Config, pagina: int = 1) -> list[OfertaResumen]:
    pausa(cfg)
    page.goto(url_busqueda(termino, cfg.ubicacion, pagina), wait_until="domcontentloaded")
    try:
        s.contenedor_tarjetas(page).first.wait_for(state="attached", timeout=15000)
        page.wait_for_load_state("networkidle", timeout=15000)
    except TimeoutError:
        return []
    return ofertas(page)


def hay_siguiente(page: Page) -> bool:
    try:
        return bool(page.evaluate(s.JS_HAY_SIGUIENTE))
    except Exception:
        return False


def buscar_todas(
    page: Page, termino: str, cfg: Config, max_paginas: int = MAX_PAGINAS
) -> list[OfertaResumen]:
    """Recorre todas las páginas del listado y devuelve las ofertas sin repetir."""
    todas: list[OfertaResumen] = []
    vistas: set[str] = set()
    for pagina in range(1, max_paginas + 1):
        ofertas_pagina = buscar(page, termino, cfg, pagina)
        if not ofertas_pagina:
            break
        nuevas = [o for o in ofertas_pagina if o.oi not in vistas]
        if not nuevas:
            break
        vistas.update(o.oi for o in nuevas)
        todas.extend(nuevas)
        if not hay_siguiente(page):
            break
    return todas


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
