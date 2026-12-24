from pathlib import Path

import pytest

from ct_autoapply.perfil import Perfil, Resultado, normalizar

FIXTURE = """# Respuestas de prueba

## Perfil
- Nombre: Nombre Apellido
- Correo: correo@ejemplo.com
- Ubicación: Ciudad, Provincia
- Idiomas: Español (nativo), Inglés (avanzado)

## Preguntas filtro

### Disponibilidad lunes a viernes de 16 a 00 hs
- alias: disponibilidad, lunes, viernes, 16 a 00, horario
- tipo: si_no
- respuesta: Sí
- revisar_cada_vez: no

### Manejo avanzado de inglés para conversar con usuarios
- alias: ingles, idioma, conversar, usuarios
- tipo: si_no
- respuesta: Sí
- revisar_cada_vez: no

### Experiencia en telefonía móvil (Claro)
- alias: telefonia, movil, claro
- tipo: si_no
- respuesta: No
- revisar_cada_vez: no

### Zona de residencia
- alias: zona, residencia, residis, vivis
- tipo: texto
- respuesta: Ciudad, Provincia
- revisar_cada_vez: si

### Remuneración bruta pretendida
- alias: remuneracion, pretendida, salario, sueldo
- tipo: texto
- respuesta: $100.000
- revisar_cada_vez: si

### Título secundario completo
- alias: secundario, titulo, excluyente
- tipo: texto
- respuesta: Secundario completo.
- revisar_cada_vez: no

### Experiencia en manejo de ticketera y resolución de incidentes
- alias: ticketera, incidentes, resolucion
- tipo: si_no
- respuesta: Sí
- revisar_cada_vez: no
"""

PREGUNTAS = {
    "¿Contás con disponibilidad para trabajar de lunes a viernes de 16 a 00 hs?": "Sí",
    "¿Contás con manejo avanzado de idioma inglés como para poder conversar con usuarios?": "Sí",
    "¿Contás con experiencia en el rubro de telefonía móvil? Por Ejemplo Claro": "No",
    "¿Cuál es tu zona de residencia?": "Ciudad, Provincia",
    "¿Cuál es tu remuneración bruta pretendida?": "$100.000",
    "¿Contás con titulo secundario completo? Es Excluyente": "Secundario completo.",
    "¿Contás con experiencia en manejo de ticketera y resolución de incidentes?": "Sí",
}


@pytest.fixture(scope="module")
def perfil(tmp_path_factory) -> Perfil:
    ruta = tmp_path_factory.mktemp("perfil") / "respuestas.md"
    ruta.write_text(FIXTURE, encoding="utf-8")
    return Perfil(ruta)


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
    assert perfil.dato("Ubicación") == "Ciudad, Provincia"
    assert perfil.dato("Correo") == "correo@ejemplo.com"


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


def test_alias_debil_solo_no_alcanza_para_responder(perfil):
    coincidencia = perfil.buscar_pregunta("¿Trabajás con usuarios?")
    assert coincidencia.resultado is Resultado.SIN_COINCIDENCIA


def test_alias_especifico_solo_si_alcanza(tmp_path: Path):
    md = tmp_path / "r.md"
    md.write_text(
        "## Preguntas filtro\n\n"
        "### ServiceNow\n- alias: analista, servicenow\n- respuesta: Sí\n",
        encoding="utf-8",
    )
    perfil_local = Perfil(md)

    assert (
        perfil_local.buscar_pregunta("¿Sos analista?").resultado
        is Resultado.SIN_COINCIDENCIA
    )
    assert (
        perfil_local.buscar_pregunta("¿Tenés experiencia con ServiceNow?").resultado
        is Resultado.OK
    )


def test_telefonia_no_coincide_con_pregunta_larga_de_redes(tmp_path: Path):
    md = tmp_path / "r.md"
    md.write_text(
        "## Preguntas filtro\n\n"
        "### Experiencia en telefonía móvil (Claro)\n"
        "- alias: telefonia, movil, claro\n"
        "- tipo: si_no\n"
        "- respuesta: No\n"
        "- revisar_cada_vez: no\n",
        encoding="utf-8",
    )
    perfil_local = Perfil(md)
    larga = (
        "tenes conocimiento de redes y cableado, hardware y software de PC, "
        "protocolos TCP/IP, DNS. Privilegios y permisos de usuarios. AD, "
        "servidores Windows, file server, telefonía IP, back up. Soporte de"
    )
    assert perfil_local.buscar_pregunta(larga).resultado is Resultado.SIN_COINCIDENCIA
    assert (
        perfil_local.buscar_pregunta("¿Tenés experiencia en telefonía móvil (Claro)?").resultado
        is Resultado.OK
    )
