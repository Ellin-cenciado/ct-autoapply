from datetime import date
from pathlib import Path

import pytest
from playwright.sync_api import sync_playwright

from ct_autoapply import kq, selectores
from ct_autoapply.config import Config
from ct_autoapply.kq import Turno
from ct_autoapply.orquestador import (
    ORIGEN_SUGERENCIA,
    ORIGEN_USUARIO,
    _ofrecer_guardado,
    aliases_desde_entrada,
    debe_guardar,
    decidir_origen,
    interpretar_conflicto,
    interpretar_guardado,
    nota_guardado,
    tipo_para_turno,
    validar_guardado,
)
from ct_autoapply.perfil import Perfil

FIXTURE = Path(__file__).parent / "fixtures" / "sugerencia.html"

CONTENIDO = """# Respuestas curadas

## Preguntas filtro

### Soporte mesa de ayuda
- alias: mesa de ayuda, soporte
- tipo: si_no
- respuesta: Sí
- revisar_cada_vez: no
- nota: confirmado en la prueba

### Zona de residencia
- alias: zona, residencia
- tipo: texto
- respuesta: Córdoba
- revisar_cada_vez: si
- nota: revisar en cada postulación
"""


@pytest.fixture(scope="module")
def navegador():
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        yield browser
        browser.close()


def _pagina(navegador, html: str | None = None):
    contexto = navegador.new_context()
    page = contexto.new_page()
    page.set_content(html if html is not None else FIXTURE.read_text(encoding="utf-8"))
    return contexto, page


@pytest.fixture
def pagina(navegador):
    contexto, page = _pagina(navegador)
    yield page
    contexto.close()


@pytest.fixture
def respuestas(tmp_path: Path) -> Path:
    ruta = tmp_path / "respuestas.md"
    ruta.write_text(CONTENIDO, encoding="utf-8")
    return ruta


# --- lectura de la sugerencia ----------------------------------------------


def test_leer_sugerencia_devuelve_data_full_text(pagina):
    assert (
        kq.leer_sugerencia(pagina)
        == "Puedo mantener una conversación en inglés a nivel avanzado."
    )


def test_leer_sugerencia_devuelve_none_sin_contenedor(navegador):
    contexto, page = _pagina(
        navegador,
        '<html><body><label class="fs18">¿Tenés experiencia con Kubernetes?</label></body></html>',
    )
    try:
        assert kq.leer_sugerencia(page) is None
    finally:
        contexto.close()


def test_selector_del_boton_encuentra_exactamente_uno(pagina):
    assert selectores.boton_usar_sugerencia(pagina).count() == 1


# --- decisiones puras -------------------------------------------------------


def test_decidir_origen_acepta_las_tres_opciones():
    assert decidir_origen("usar", True) == "USAR"
    assert decidir_origen("ESCRIBIR", True) == "ESCRIBIR"
    assert decidir_origen(" salir ", False) == "SALIR"


def test_decidir_origen_rechaza_valor_invalido_y_usar_sin_sugerencia():
    with pytest.raises(ValueError):
        decidir_origen("otra", True)
    with pytest.raises(ValueError):
        decidir_origen("USAR", False)


def test_interpretar_guardado():
    assert interpretar_guardado("guardar") is True
    assert interpretar_guardado("NO GUARDAR") is False
    assert interpretar_guardado("quizás") is None


def test_interpretar_conflicto():
    assert interpretar_conflicto("cancelar guardado") == "CANCELAR"
    assert interpretar_conflicto("FORZAR") == "FORZAR"
    assert interpretar_conflicto("seguir") is None


def test_aliases_desde_entrada_acepta_sugeridos_o_reemplaza():
    assert aliases_desde_entrada("", ["experiencia", "previa"]) == [
        "experiencia",
        "previa",
    ]
    assert aliases_desde_entrada("inglés, conversación, Inglés", ["x"]) == [
        "inglés",
        "conversación",
    ]


def test_nota_guardado_usa_el_origen_y_la_fecha():
    dia = date(2026, 12, 10)
    assert nota_guardado(ORIGEN_SUGERENCIA, dia) == (
        "confirmado por el usuario (2026-12-10), origen: sugerencia del sitio"
    )
    assert nota_guardado(ORIGEN_USUARIO, dia) == (
        "confirmado por el usuario (2026-12-10), origen: escrito por el usuario"
    )
    with pytest.raises(ValueError):
        nota_guardado("otro", dia)


def test_tipo_para_turno():
    assert tipo_para_turno(Turno("¿Tenés inglés?", "si_no", ("Sí", "No"))) == "si_no"
    assert tipo_para_turno(Turno("¿Cuál es tu zona?", "texto")) == "texto"
    assert tipo_para_turno(Turno("¿Tenés inglés?", "si_no", ())) == "texto"


def test_debe_guardar_solo_si_la_pregunta_no_tiene_entrada(respuestas: Path):
    perfil = Perfil(respuestas)
    assert debe_guardar(perfil, "¿Tenés experiencia con Kubernetes?")
    assert not debe_guardar(perfil, "¿Tenés experiencia en mesa de ayuda?")
    assert not debe_guardar(perfil, "¿Cuál es tu zona de residencia?")


def test_validar_guardado_detecta_conflictos_y_permite_alias_nuevos(respuestas: Path):
    assert validar_guardado(respuestas, ["mesa de ayuda"]) == ["Soporte mesa de ayuda"]
    assert validar_guardado(respuestas, ["kubernetes", "contenedores"]) == []


def _respuestas(monkeypatch, valores: list[str]) -> None:
    pendientes = iter(valores)

    def entrada(_mensaje: str) -> str:
        return next(pendientes)

    monkeypatch.setattr("builtins.input", entrada)


def test_ofrecer_guardado_guarda_sin_conflicto(tmp_path, respuestas, monkeypatch):
    cfg = Config(ruta_respuestas=respuestas)
    turno = Turno("¿Tenés experiencia con Kubernetes?", "si_no", ("Sí", "No"))
    _respuestas(monkeypatch, ["GUARDAR", ""])

    assert _ofrecer_guardado(turno, "Sí", ORIGEN_SUGERENCIA, cfg) is True

    texto = respuestas.read_text(encoding="utf-8")
    assert "### ¿Tenés experiencia con Kubernetes?" in texto
    assert f"confirmado por el usuario ({date.today().isoformat()}), origen: sugerencia del sitio" in texto
    assert "### Soporte mesa de ayuda" in texto


def test_ofrecer_guardado_cancelado_por_conflicto_no_escribe(respuestas, monkeypatch):
    cfg = Config(ruta_respuestas=respuestas)
    antes = respuestas.read_bytes()
    turno = Turno("¿Tenés experiencia en mesa de ayuda?", "si_no", ("Sí", "No"))
    _respuestas(monkeypatch, ["GUARDAR", "mesa de ayuda", "CANCELAR GUARDADO"])

    assert _ofrecer_guardado(turno, "Sí", ORIGEN_USUARIO, cfg) is False
    assert respuestas.read_bytes() == antes


def test_ofrecer_guardado_forzado_no_sobrescribe_entradas(respuestas, monkeypatch):
    cfg = Config(ruta_respuestas=respuestas)
    antes = respuestas.read_bytes()
    turno = Turno("¿Tenés experiencia en mesa de ayuda?", "si_no", ("Sí", "No"))
    _respuestas(monkeypatch, ["GUARDAR", "mesa de ayuda", "FORZAR"])

    assert _ofrecer_guardado(turno, "Sí", ORIGEN_USUARIO, cfg) is False
    assert respuestas.read_bytes() == antes
