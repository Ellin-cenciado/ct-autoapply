from pathlib import Path

import pytest

from ct_autoapply.escritura import (
    ConflictoAlias,
    agregar_entrada,
    alias_en_conflicto,
    sugerir_aliases,
)
from ct_autoapply.perfil import Perfil, Resultado

CONTENIDO = """# Respuestas curadas

## Perfil
- Nombre: Persona de Prueba
- Correo: prueba@example.com

## Preguntas filtro

### Disponibilidad horaria
- alias: disponibilidad, horario
- tipo: si_no
- respuesta: Sí
- revisar_cada_vez: no
- nota: confirmado en la prueba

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

## Experiencia destacada

### Jira
- alias: jira
- tipo: texto
- respuesta: Proyecto académico
- revisar_cada_vez: no
- nota: dato de prueba
"""


@pytest.fixture
def respuestas(tmp_path: Path) -> Path:
    ruta = tmp_path / "respuestas.md"
    ruta.write_text(CONTENIDO, encoding="utf-8")
    return ruta


# --- sugerir_aliases -------------------------------------------------------


def test_sugerir_aliases_descarta_stopwords_y_conserva_orden():
    pregunta = "¿Tenés experiencia previa en posiciones similares como analista mesa de ayuda?"
    assert sugerir_aliases(pregunta) == ["posiciones", "analista", "ayuda"]


def test_sugerir_aliases_respeta_el_maximo_y_no_repite():
    pregunta = "experiencia experiencia posiciones analista soporte"
    assert sugerir_aliases(pregunta, maximo=2) == ["posiciones", "analista"]


def test_sugerir_aliases_devuelve_vacio_si_no_hay_palabras_validas():
    assert sugerir_aliases("¿Sí o no?") == []
    assert sugerir_aliases("¿Cuál? ¿Para qué?") == []


# --- alias_en_conflicto ----------------------------------------------------


def test_alias_en_conflicto_detecta_coincidencia_en_preguntas(respuestas: Path):
    assert alias_en_conflicto(respuestas, ["mesa de ayuda"]) == ["Soporte mesa de ayuda"]
    assert alias_en_conflicto(respuestas, ["soporte"]) == ["Soporte mesa de ayuda"]


def test_alias_en_conflicto_ignora_el_titulo_excluido(respuestas: Path):
    assert (
        alias_en_conflicto(
            respuestas,
            ["mesa de ayuda"],
            titulo_excluido="Soporte mesa de ayuda",
        )
        == []
    )


def test_alias_en_conflicto_solo_mira_preguntas_filtro_y_palabras_completas(
    respuestas: Path,
):
    assert alias_en_conflicto(respuestas, ["jira"]) == []
    assert alias_en_conflicto(respuestas, ["zonas"]) == []


# --- agregar_entrada -------------------------------------------------------


def test_agregar_entrada_inserta_al_final_de_preguntas_sin_tocar_lo_demas(
    respuestas: Path,
):
    antes = respuestas.read_text(encoding="utf-8")
    agregar_entrada(
        respuestas,
        "Experiencia con Kubernetes",
        ["kubernetes", "contenedores"],
        "si_no",
        "Sí",
        "dato nuevo",
    )
    despues = respuestas.read_text(encoding="utf-8")

    bloque = (
        "### Experiencia con Kubernetes\n"
        "- alias: kubernetes, contenedores\n"
        "- tipo: si_no\n"
        "- respuesta: Sí\n"
        "- revisar_cada_vez: no\n"
        "- nota: dato nuevo\n"
    )
    assert bloque in despues
    assert "\n\n### Experiencia con Kubernetes" in despues
    assert "dato nuevo\n\n## Experiencia destacada" in despues
    assert despues.index("### Zona de residencia") < despues.index(
        "### Experiencia con Kubernetes"
    )
    assert despues.index("### Experiencia con Kubernetes") < despues.index(
        "## Experiencia destacada"
    )

    # Las demás secciones y las entradas previas quedan intactas.
    assert despues.split("## Experiencia destacada")[1] == antes.split(
        "## Experiencia destacada"
    )[1]
    assert despues.split("### Experiencia con Kubernetes")[0].rstrip("\n") == antes.split(
        "## Experiencia destacada"
    )[0].rstrip("\n")

    perfil = Perfil(respuestas)
    coincidencia = perfil.buscar_pregunta("¿Tenés experiencia con Kubernetes?")
    assert coincidencia.resultado is Resultado.OK
    assert coincidencia.entradas[0].respuesta == "Sí"
    assert perfil.buscar_pregunta("¿Cuál es tu zona de residencia?").resultado is Resultado.OK


def test_agregar_entrada_funciona_si_preguntas_es_la_ultima_seccion(tmp_path: Path):
    ruta = tmp_path / "ultima.md"
    ruta.write_text(
        "## Perfil\n- Nombre: Prueba\n\n"
        "## Preguntas filtro\n\n"
        "### Existente\n- alias: existente\n- tipo: si_no\n"
        "- respuesta: No\n- revisar_cada_vez: no\n- nota: prueba\n",
        encoding="utf-8",
    )
    agregar_entrada(ruta, "Nueva", ["nueva"], "texto", "Valor", "nota final")

    texto = ruta.read_text(encoding="utf-8")
    assert texto.endswith(
        "\n\n### Nueva\n- alias: nueva\n- tipo: texto\n- respuesta: Valor\n"
        "- revisar_cada_vez: no\n- nota: nota final\n"
    )
    assert Perfil(ruta).buscar_pregunta("¿Nueva?").resultado is Resultado.OK


def test_agregar_entrada_rechaza_titulo_duplicado(respuestas: Path):
    antes = respuestas.read_bytes()
    with pytest.raises(ValueError, match="ya existe"):
        agregar_entrada(
            respuestas,
            "Zona de residencia",
            ["otra zona"],
            "texto",
            "Otra",
            "duplicada",
        )
    assert respuestas.read_bytes() == antes


def test_agregar_entrada_rechaza_conflicto_de_alias_sin_escribir(respuestas: Path):
    antes = respuestas.read_bytes()
    with pytest.raises(ConflictoAlias) as error:
        agregar_entrada(
            respuestas,
            "Nueva entrada",
            ["mesa de ayuda"],
            "si_no",
            "Sí",
            "con conflicto",
        )
    assert error.value.conflictos == ["Soporte mesa de ayuda"]
    assert respuestas.read_bytes() == antes


def test_agregar_entrada_rechaza_tipo_invalido(respuestas: Path):
    antes = respuestas.read_bytes()
    with pytest.raises(ValueError):
        agregar_entrada(respuestas, "Nueva", ["nueva"], "opcion", "a", "b")
    assert respuestas.read_bytes() == antes


def test_sugerir_aliases_descarta_palabras_genericas_de_experiencia():
    from ct_autoapply.escritura import sugerir_aliases

    aliases = sugerir_aliases("¿Cuántos años de experiencia tenés en mesa de ayuda de nivel 1?")
    assert "experiencia" not in aliases
    assert "mesa" not in aliases
    assert "nivel" not in aliases
