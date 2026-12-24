from pathlib import Path

import pytest
from playwright.sync_api import sync_playwright

from ct_autoapply import listado

LISTADO = Path(__file__).parent / "fixtures" / "listado.html"


def test_url_busqueda_usa_slug_y_ubicacion():
    assert (
        listado.url_busqueda("desarrollador", "Córdoba")
        == "https://ar.computrabajo.com/trabajo-de-desarrollador-en-cordoba"
    )
    assert (
        listado.url_busqueda("mesa de ayuda", "Córdoba")
        == "https://ar.computrabajo.com/trabajo-de-mesa-de-ayuda-en-cordoba"
    )
    assert (
        listado.url_busqueda("mesa de ayuda", "Córdoba", 2)
        == "https://ar.computrabajo.com/trabajo-de-mesa-de-ayuda-en-cordoba?p=2"
    )


@pytest.fixture(scope="module")
def navegador():
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        yield browser
        browser.close()


def test_hay_siguiente_detecta_boton_habilitado(navegador):
    contexto = navegador.new_context()
    page = contexto.new_page()
    try:
        page.set_content(
            '<span class="b_primary w48 buildLink" '
            'data-path="https://ar.computrabajo.com/trabajo-de-it-en-cordoba?p=2" '
            'title="Siguiente">Siguiente</span>'
        )
        assert listado.hay_siguiente(page) is True
        page.set_content('<span class="b_primary_inv disabled w48" title="Siguiente">Siguiente</span>')
        assert listado.hay_siguiente(page) is False
        page.set_content('<div>última página</div>')
        assert listado.hay_siguiente(page) is False
    finally:
        contexto.close()


def test_buscar_todas_recorre_paginas_sin_repetir(monkeypatch):
    class _Pagina:
        pass

    page = _Pagina()
    paginas = {
        1: [listado.OfertaResumen("A", "A", False), listado.OfertaResumen("B", "B", False)],
        2: [listado.OfertaResumen("B", "B", False), listado.OfertaResumen("C", "C", True)],
        3: [],
    }

    def falso_buscar(pagina_arg, termino, cfg, pagina=1):
        page.pagina = pagina
        return paginas.get(pagina, [])

    monkeypatch.setattr(listado, "buscar", falso_buscar)
    monkeypatch.setattr(listado, "hay_siguiente", lambda p: p.pagina < 2)

    ofertas = listado.buscar_todas(page, "IT", None)

    assert [o.oi for o in ofertas] == ["A", "B", "C"]


@pytest.fixture(scope="module")
def ofertas_guardadas(navegador):
    contexto = navegador.new_context()
    contexto.route(
        "**/*",
        lambda ruta: ruta.abort() if not ruta.request.url.startswith("file:") else ruta.continue_(),
    )
    page = contexto.new_page()
    page.set_content(LISTADO.read_text(encoding="utf-8"))
    page.add_style_tag(content=".hide { display: none !important; }")
    yield listado.ofertas(page)
    contexto.close()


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
