from pathlib import Path

import pytest
from playwright.sync_api import sync_playwright

from ct_autoapply import selectores

RAIZ = Path(__file__).resolve().parents[2]
LISTADO = RAIZ / "Trabajo de it en Córdoba _ Empleo Argentina.html"
DETALLE = Path(__file__).parent / "fixtures" / "detalle_postularme.html"
OI = "9B421414CB492F4A61373E686DCF3405"


@pytest.fixture(scope="module")
def navegador():
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        yield browser
        browser.close()


def _pagina(navegador, archivo: Path):
    contexto = navegador.new_context()
    contexto.route("**/*", lambda ruta: ruta.abort() if not ruta.request.url.startswith("file:") else ruta.continue_())
    page = contexto.new_page()
    page.set_content(archivo.read_text(encoding="utf-8"))
    return contexto, page


@pytest.fixture
def listado(navegador):
    contexto, page = _pagina(navegador, LISTADO)
    yield page
    contexto.close()


@pytest.fixture
def detalle(navegador):
    contexto, page = _pagina(navegador, DETALLE)
    yield page
    contexto.close()


def test_tarjeta_de_la_oferta_es_unica(listado):
    assert selectores.tarjeta_oferta(listado, OI).count() == 1


def test_boton_postular_del_listado_pertenece_a_la_oferta(listado):
    assert selectores.boton_postular_listado(listado, OI).count() == 1


def test_boton_postularme_identifica_la_oferta_correcta(detalle):
    boton = selectores.boton_postularme(detalle, OI)
    assert boton.count() == 1
    assert selectores.boton_postularme(detalle, "0000000000000000").count() == 0


def test_estado_postulado_oculto_si_no_se_postulo(detalle):
    indicador = selectores.indicador_postulado(detalle)
    assert indicador.count() == 1
    assert not indicador.is_visible()
