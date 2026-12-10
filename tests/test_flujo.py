import pytest

from ct_autoapply.flujo import interpretar


@pytest.mark.parametrize(
    "tipo,estado",
    [
        (6, "enviada"),
        (4, "omitida"),
        (5, "revision"),
        (1, "fallida"),
        (2, "fallida"),
        (3, "fallida"),
        (99, "fallida"),
        (None, "fallida"),
    ],
)
def test_interpreta_cada_tipo_de_respuesta(tipo, estado):
    assert interpretar(tipo).estado == estado


def test_tipo_5_se_detiene_antes_de_enviar_cv():
    assert "Enviar mi CV" in interpretar(5).nota
