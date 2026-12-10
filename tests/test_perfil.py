from pathlib import Path

import pytest

from ct_autoapply.config import Config
from ct_autoapply.perfil import Perfil, Resultado, normalizar

PREGUNTAS = {
    "¿Contás con disponibilidad para trabajar de lunes a viernes de 16 a 00 hs?": "Sí",
    "¿Contás con manejo avanzado de idioma inglés como para poder conversar con usuarios?": "Sí",
    "¿Contás con experiencia en el rubro de telefonía móvil? Por Ejemplo Claro": "No",
    "¿Cuál es tu zona de residencia?": "Río Tercero, Córdoba",
    "¿Cuál es tu remuneración bruta pretendida?": "$400.000",
    "¿Contás con titulo secundario completo? Es Excluyente": "Secundario completo, recibido con una Tecnicatura de Técnico en Electrónica.",
    "¿Contás con experiencia en manejo de ticketera y resolución de incidentes?": "Sí",
}


@pytest.fixture(scope="module")
def perfil() -> Perfil:
    return Perfil(Config().ruta_respuestas)


def test_normalizar_quita_tildes_y_signos():
    assert normalizar("¿Contás con telefonía móvil?") == "contas con telefonia movil"


@pytest.mark.parametrize("pregunta,esperada", PREGUNTAS.items())
def test_cada_pregunta_conocida_tiene_una_unica_respuesta(perfil, pregunta, esperada):
    coincidencia = perfil.buscar_pregunta(pregunta)
    assert coincidencia.resultado is Resultado.OK
    assert coincidencia.entradas[0].respuesta == esperada


def test_pregunta_desconocida_no_se_responde_sola(perfil):
    coincidencia = perfil.buscar_pregunta("¿Tenés experiencia con Kubernetes?")
    assert coincidencia.resultado is Resultado.SIN_COINCIDENCIA


def test_zona_y_remuneracion_se_revisan_cada_vez(perfil):
    zona = perfil.buscar_pregunta("¿Cuál es tu zona de residencia?").entradas[0]
    remuneracion = perfil.buscar_pregunta("¿Cuál es tu remuneración bruta pretendida?").entradas[0]
    assert zona.revisar_cada_vez
    assert remuneracion.revisar_cada_vez


def test_datos_de_perfil_se_leen(perfil):
    assert perfil.dato("Ubicación") == "Río Tercero, Córdoba"
    assert perfil.dato("Correo") == "javierbenitez850@gmail.com"


def test_pregunta_con_alias_compartidos_es_ambigua(tmp_path: Path):
    md = tmp_path / "r.md"
    md.write_text(
        "## Preguntas filtro\n\n"
        "### A\n- alias: idioma\n- respuesta: Sí\n\n"
        "### B\n- alias: idioma\n- respuesta: No\n",
        encoding="utf-8",
    )
    coincidencia = Perfil(md).buscar_pregunta("¿Hablás idioma inglés?")
    assert coincidencia.resultado is Resultado.AMBIGUA
    assert len(coincidencia.entradas) == 2


def test_puesto_corto_quita_codigo_ref():
    from ct_autoapply.perfil import puesto_corto

    assert puesto_corto("REF 1066: Desarrollador Backend") == "Desarrollador Backend"
    assert puesto_corto("Mesa de Ayuda SSR / Córdoba / 09 a 18 hs") == "Mesa de Ayuda SSR"
    assert puesto_corto("Analista de Datos - Córdoba") == "Analista de Datos"


def test_curriculum_esperado_segun_titulo(tmp_path: Path):
    md = tmp_path / "r.md"
    md.write_text(
        "## Currículums\n\n"
        "### Español / soporte\n- archivo: soporte.pdf\n- alias: soporte, mesa de ayuda\n\n"
        "### Inglés / desarrollo\n- archivo: resume.pdf\n- alias: desarrollo, backend\n",
        encoding="utf-8",
    )
    perfil = Perfil(md)

    assert perfil.cv_esperado("Mesa de Ayuda SSR") == "soporte.pdf"
    assert perfil.cv_esperado("Desarrollador Backend") == "resume.pdf"
    assert perfil.cv_esperado("Vendedor de autos") is None


def test_curriculum_ambiguo_no_aplica_regla(tmp_path: Path):
    md = tmp_path / "r.md"
    md.write_text(
        "## Currículums\n\n"
        "### A\n- archivo: a.pdf\n- alias: soporte\n\n"
        "### B\n- archivo: b.pdf\n- alias: soporte\n",
        encoding="utf-8",
    )
    assert Perfil(md).cv_esperado("Soporte técnico") is None


def test_la_puntuacion_no_rompe_la_coincidencia(perfil):
    from ct_autoapply.perfil import Resultado

    # La coma pegada a la palabra no debe impedir el emparejamiento.
    coincidencia = perfil.buscar_pregunta("¿Cuál es tu remuneración, bruta pretendida?")
    assert coincidencia.resultado is Resultado.OK
    assert "remuneracion" in coincidencia.entradas[0].alias
