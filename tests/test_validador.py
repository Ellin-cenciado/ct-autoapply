from pathlib import Path

from ct_autoapply.config import Config
from ct_autoapply.validador import (
    cargar_perfil,
    clasificar_rol,
    validar_carta,
)

PERFIL_MINIMO = """# Perfil mínimo

## Común

- **DAT-01** Nombre: Javier Benitez.
- **DAT-02** Localidad: Ciudad, Provincia.
- **EXP-01** Voluntario en taller de reparación: 6-12 equipos por semana, 3-4 equipos por turno.

## Perfil soporte

- **SOP-01** Soporte técnico a usuarios con Windows y Linux.
- **SOP-02** Mesa de ayuda y diagnóstico de fallas.

## Perfil desarrollo

- **DEV-01** Desarrollo full-stack con Java y React.

## Diferencias entre CV resueltas

| Tema | CV-SOP | CV-DEV |
|---|---|---|
| Localidad | Ciudad | Otra Ciudad |

## Reglas para redactar

- No inventar datos.
- Usar solo hechos con identificador.
- **REG-01** Esta línea no debe contar como hecho.
"""

DESCRIPCION_SOPORTE = (
    "Buscamos Soporte Técnico para Mesa de Ayuda. "
    "Disponibilidad de lunes a viernes de 16 a 00 hs."
)

PALABRAS_SOPORTE = ("soporte", "mesa de ayuda", "help desk", "service desk")
PALABRAS_DESARROLLO = ("desarrollador", "software", "backend", "frontend")

CARTA_VALIDA = (
    "Estimados: Me dirijo a ustedes para postularme al puesto de Soporte Técnico. "
    "Soy Javier Benitez, Técnico en Electrónica y estudiante de Ciencias de la "
    "Computación en FaMAF. Cuento con experiencia como voluntario en un taller de "
    "reparación, donde diagnostico y reparo entre 6 y 12 equipos por semana, con 3 a 4 "
    "equipos por turno. También brindo soporte técnico a usuarios, con instalación y "
    "configuración de Windows y Linux, y manejo de mesa de ayuda. Tengo disponibilidad "
    "de lunes a viernes de 16 a 00 hs. Quedo a disposición para una entrevista y "
    "agradezco la oportunidad de ser considerado. Atentamente, Javier Benitez"
)


def _perfil(tmp_path: Path):
    ruta = tmp_path / "perfil.md"
    ruta.write_text(PERFIL_MINIMO, encoding="utf-8")
    return cargar_perfil(ruta)


def test_cargar_perfil_detecta_rol_por_seccion(tmp_path: Path):
    perfil = _perfil(tmp_path)

    assert perfil.hechos["DAT-01"].rol is None
    assert perfil.hechos["DAT-01"].seccion == "Común"
    assert perfil.hechos["SOP-01"].rol == "soporte"
    assert perfil.hechos["SOP-01"].seccion == "Perfil soporte"
    assert perfil.hechos["DEV-01"].rol == "desarrollo"
    assert perfil.hechos["DEV-01"].seccion == "Perfil desarrollo"


def test_cargar_perfil_ignora_reglas_y_tablas(tmp_path: Path):
    perfil = _perfil(tmp_path)

    assert "REG-01" not in perfil.hechos
    assert "No inventar datos." in perfil.reglas_texto
    assert "Usar solo hechos con identificador." in perfil.reglas_texto


def test_id_de_otro_rol_es_error(tmp_path: Path):
    errores = validar_carta(
        CARTA_VALIDA,
        _perfil(tmp_path),
        "soporte",
        DESCRIPCION_SOPORTE,
        ["DEV-01"],
    )

    assert any("otro rol" in error for error in errores)


def test_rol_sin_clasificar_permite_hechos_de_cualquier_perfil(tmp_path: Path):
    errores = validar_carta(
        CARTA_VALIDA,
        _perfil(tmp_path),
        None,
        DESCRIPCION_SOPORTE,
        ["SOP-01", "DEV-01"],
    )

    assert errores == []


def test_id_comun_se_permite_en_cualquier_rol(tmp_path: Path):
    errores = validar_carta(
        CARTA_VALIDA,
        _perfil(tmp_path),
        "soporte",
        DESCRIPCION_SOPORTE,
        ["DAT-01"],
    )

    assert errores == []


def test_cifra_inventada_es_error(tmp_path: Path):
    carta = CARTA_VALIDA.replace(
        "Quedo a disposición", "Resuelvo 999 casos por mes. Quedo a disposición"
    )

    errores = validar_carta(
        carta, _perfil(tmp_path), "soporte", DESCRIPCION_SOPORTE, ["SOP-01"]
    )

    assert any("999" in error for error in errores)


def test_horario_incorrecto_es_error(tmp_path: Path):
    oferta = "Buscamos Soporte Técnico. Disponibilidad de lunes a viernes de 09 a 18 hs."

    errores = validar_carta(
        CARTA_VALIDA, _perfil(tmp_path), "soporte", oferta, ["SOP-01"]
    )

    assert any("horario no respaldado" in error for error in errores)


def test_frase_prohibida_es_error(tmp_path: Path):
    carta = CARTA_VALIDA.replace(
        "Quedo a disposición",
        "Tengo sólida experiencia como soporte. Quedo a disposición",
    )

    errores = validar_carta(
        carta, _perfil(tmp_path), "soporte", DESCRIPCION_SOPORTE, ["SOP-01"]
    )

    assert any("frase prohibida" in error for error in errores)


def test_nombre_propio_no_respaldado_es_error(tmp_path: Path):
    carta = CARTA_VALIDA.replace(
        "Quedo a disposición", "Conozco Kubernetes. Quedo a disposición"
    )

    errores = validar_carta(
        carta, _perfil(tmp_path), "soporte", DESCRIPCION_SOPORTE, ["SOP-01"]
    )

    assert any("nombre no respaldado: Kubernetes" in error for error in errores)


def test_sin_ids_citados_es_error(tmp_path: Path):
    errores = validar_carta(
        CARTA_VALIDA, _perfil(tmp_path), "soporte", DESCRIPCION_SOPORTE, []
    )

    assert any("no cita hechos" in error for error in errores)


def test_carta_valida_no_produce_errores(tmp_path: Path):
    errores = validar_carta(
        CARTA_VALIDA,
        _perfil(tmp_path),
        "soporte",
        DESCRIPCION_SOPORTE,
        ["DAT-01", "EXP-01", "SOP-01"],
    )

    assert errores == []


def test_clasificar_rol_solo_soporte():
    assert (
        clasificar_rol(
            "Mesa de Ayuda", "", PALABRAS_SOPORTE, PALABRAS_DESARROLLO
        )
        == "soporte"
    )


def test_clasificar_rol_solo_desarrollo():
    assert (
        clasificar_rol(
            "Desarrollador Backend", "", PALABRAS_SOPORTE, PALABRAS_DESARROLLO
        )
        == "desarrollo"
    )


def test_clasificar_rol_ambiguo_devuelve_none():
    assert (
        clasificar_rol(
            "Soporte para desarrollador",
            "",
            PALABRAS_SOPORTE,
            PALABRAS_DESARROLLO,
        )
        is None
    )


def test_clasificar_rol_sin_coincidencias_devuelve_none():
    assert (
        clasificar_rol(
            "Vendedor de autos", "", PALABRAS_SOPORTE, PALABRAS_DESARROLLO
        )
        is None
    )


def test_perfil_real_tiene_hechos_esperados():
    ruta = Config().ruta_perfil
    if not ruta.exists():
        ruta = Path(__file__).resolve().parents[1] / "data" / "perfil.example.md"
    perfil = cargar_perfil(ruta)

    for identificador in ("EXP-01", "DEV-01", "SOP-01", "DAT-02"):
        assert identificador in perfil.hechos
    assert perfil.hechos["SOP-01"].rol == "soporte"
    assert perfil.hechos["DEV-01"].rol == "desarrollo"
    assert perfil.hechos["DAT-02"].rol is None
    assert "No mencionar empresas" in perfil.reglas_texto
