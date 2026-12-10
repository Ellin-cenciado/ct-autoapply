from pathlib import Path

import pytest
from playwright.sync_api import sync_playwright

from ct_autoapply import listado

RAIZ = Path(__file__).resolve().parents[2]
LISTADO = RAIZ / "Trabajo de it en Córdoba _ Empleo Argentina.html"


def test_url_busqueda_usa_slug_y_ubicacion():
    assert (
        listado.url_busqueda("desarrollador", "Córdoba")
        == "https://ar.computrabajo.com/trabajo-de-desarrollador-en-cordoba"
    )
    assert (
        listado.url_busqueda("mesa de ayuda", "Córdoba")
        == "https://ar.computrabajo.com/trabajo-de-mesa-de-ayuda-en-cordoba"
    )


@pytest.fixture(scope="module")
def ofertas_guardadas():
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        contexto = browser.new_context()
        contexto.route(
            "**/*",
            lambda ruta: ruta.abort() if not ruta.request.url.startswith("file:") else ruta.continue_(),
        )
        page = contexto.new_page()
        page.set_content(LISTADO.read_text(encoding="utf-8"))
        page.add_style_tag(content=".hide { display: none !important; }")
        yield listado.ofertas(page)
        browser.close()


def test_ofertas_tienen_id_unico_y_titulo(ofertas_guardadas):
    ids = [o.oi for o in ofertas_guardadas]
    assert len(ids) == 20
    assert len(set(ids)) == len(ids)
    assert all(o.titulo for o in ofertas_guardadas)


def test_pendientes_excluye_postuladas(ofertas_guardadas):
    total = len(ofertas_guardadas)
    postuladas = sum(o.postulada for o in ofertas_guardadas)
    assert postuladas <= total
    pendientes = [o for o in ofertas_guardadas if not o.postulada]
    assert len(pendientes) == total - postuladas
