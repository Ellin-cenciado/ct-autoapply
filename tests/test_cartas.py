from pathlib import Path

from ct_autoapply import orquestador
from ct_autoapply.config import Config
from ct_autoapply.modelo import Propuesta
from ct_autoapply.perfil import Perfil


def test_carta_para_oferta_usa_modelo_con_plantilla_y_descripcion(tmp_path: Path, monkeypatch):
    respuestas = tmp_path / "respuestas.md"
    respuestas.write_text(
        "## Carta\n\n### Apertura\n- respuesta: Plantilla base para {puesto}.\n",
        encoding="utf-8",
    )
    perfil_md = tmp_path / "perfil.md"
    perfil_md.write_text(
        "## Común\n"
        "- **EXP-01** Experiencia común.\n\n"
        "## Perfil soporte\n"
        "- **SOP-01** Soporte técnico.\n\n"
        "## Reglas para redactar\n"
        "- No inventar.\n",
        encoding="utf-8",
    )
    cfg = Config(ruta_respuestas=respuestas, ruta_perfil=perfil_md)
    perfil = Perfil(respuestas)
    llamadas = {}

    def falso_proponer(
        cliente, descripcion, titulo, rol, perfil_hechos, reglas, resp, plantilla=""
    ):
        llamadas.update(
            descripcion=descripcion,
            titulo=titulo,
            rol=rol,
            hechos=perfil_hechos,
            plantilla=plantilla,
        )
        return Propuesta("Carta adaptada al puesto. Atentamente,\nJavier Benitez", ("EXP-01",))

    monkeypatch.setattr(orquestador, "ClienteOllama", lambda *a, **k: object())
    monkeypatch.setattr(orquestador, "proponer_carta", falso_proponer)
    monkeypatch.setattr(orquestador, "validar_carta", lambda *a, **k: [])

    carta, origen = orquestador.carta_para_oferta(
        "Vendedor/a de Salón", "Atención al público y ventas.", cfg, perfil
    )

    assert llamadas["rol"] is None
    assert llamadas["descripcion"] == "Atención al público y ventas."
    assert llamadas["titulo"] == "Vendedor/a de Salón"
    assert "Plantilla base para Vendedor/a de Salón" in llamadas["plantilla"]
    assert "EXP-01" in llamadas["hechos"]
    assert "SOP-01" in llamadas["hechos"]
    assert carta.startswith("Carta adaptada")
    assert origen.startswith("modelo ")
