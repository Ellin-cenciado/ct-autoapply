import json
import urllib.error
from pathlib import Path

import pytest

from ct_autoapply.modelo import (
    ClienteOllama,
    ErrorModelo,
    construir_prompt,
    hechos_como_texto,
    parsear_propuesta,
    proponer_carta,
)


class _Respuesta:
    def __init__(self, cuerpo: bytes):
        self._cuerpo = cuerpo
        self.cerrada = False

    def read(self) -> bytes:
        return self._cuerpo

    def close(self) -> None:
        self.cerrada = True


def test_generar_devuelve_el_campo_response_y_envia_think_false():
    capturado = {}

    def abrir(peticion, timeout):
        capturado["peticion"] = peticion
        capturado["timeout"] = timeout
        return _Respuesta(json.dumps({"response": "Hola mundo"}).encode("utf-8"))

    cliente = ClienteOllama("http://127.0.0.1:11434", "qwen3.5:9b", abrir=abrir)

    assert cliente.generar("un prompt") == "Hola mundo"

    cuerpo = json.loads(capturado["peticion"].data.decode("utf-8"))
    assert cuerpo["model"] == "qwen3.5:9b"
    assert cuerpo["stream"] is False
    assert cuerpo["think"] is False
    assert cuerpo["options"] == {"temperature": 0, "num_predict": 1200}
    assert capturado["peticion"].full_url == "http://127.0.0.1:11434/api/generate"


def test_generar_error_del_json_lanza_error_modelo():
    def abrir(_peticion, timeout):
        return _Respuesta(json.dumps({"error": "modelo no encontrado"}).encode("utf-8"))

    cliente = ClienteOllama("http://127.0.0.1:11434", "qwen3.5:9b", abrir=abrir)

    with pytest.raises(ErrorModelo):
        cliente.generar("un prompt")


def test_generar_respuesta_vacia_lanza_error_modelo():
    def abrir(_peticion, timeout):
        return _Respuesta(json.dumps({"response": "   "}).encode("utf-8"))

    cliente = ClienteOllama("http://127.0.0.1:11434", "qwen3.5:9b", abrir=abrir)

    with pytest.raises(ErrorModelo):
        cliente.generar("un prompt")


def test_generar_error_de_conexion_lanza_error_modelo(monkeypatch):
    def fallar(*_args, **_kwargs):
        raise urllib.error.URLError("connection refused")

    monkeypatch.setattr("urllib.request.urlopen", fallar)
    cliente = ClienteOllama("http://127.0.0.1:11434", "qwen3.5:9b")

    with pytest.raises(ErrorModelo, match="No se pudo conectar"):
        cliente.generar("un prompt")


def test_parsear_propuesta_acepta_bloque_json():
    texto = 'Aquí va:\n```json\n{"carta": "Estimados, ...", "ids": ["EXP-01", "FOR-01"]}\n```'

    propuesta = parsear_propuesta(texto)

    assert propuesta.carta == "Estimados, ..."
    assert propuesta.ids == ("EXP-01", "FOR-01")


def test_parsear_propuesta_rechaza_json_sin_carta():
    with pytest.raises(ErrorModelo):
        parsear_propuesta('{"ids": ["EXP-01"]}')


def test_parsear_propuesta_rechaza_ids_invalidos():
    with pytest.raises(ErrorModelo):
        parsear_propuesta('{"carta": "Hola", "ids": [1, 2]}')


class _ClienteGuion:
    def __init__(self, respuestas):
        self.respuestas = iter(respuestas)
        self.prompts = []

    def generar(self, prompt: str, num_predict: int = 1200) -> str:
        self.prompts.append(prompt)
        return next(self.respuestas)


def test_proponer_carta_reintenta_una_vez_si_la_primera_es_invalida():
    cliente = _ClienteGuion(
        [
            "esto no es JSON",
            json.dumps({"carta": "Carta válida", "ids": ["EXP-01"]}),
        ]
    )

    propuesta = proponer_carta(cliente, "Oferta", "Soporte", "soporte", "**EXP-01** x", "", "")

    assert propuesta.carta.startswith("Carta válida")
    assert propuesta.carta.endswith("Atentamente,\nJavier Benitez")
    assert propuesta.ids == ("EXP-01",)
    assert len(cliente.prompts) == 2
    assert cliente.prompts[0] == cliente.prompts[1]


def test_proponer_carta_falla_si_el_segundo_intento_tambien_es_invalido():
    cliente = _ClienteGuion(["no json", "tampoco"])

    with pytest.raises(ErrorModelo):
        proponer_carta(cliente, "Oferta", "Soporte", "soporte", "", "", "")

    assert len(cliente.prompts) == 2


def test_construir_prompt_incluye_oferta_y_exige_solo_json():
    prompt = construir_prompt(
        descripcion_oferta="Horario de lunes a viernes de 9 a 18.",
        titulo="Soporte IT",
        rol="soporte",
        perfil_hechos="**EXP-01** Experiencia en reparación.",
        reglas="No inventar empresas.",
        respuestas="Disponibilidad inmediata.",
    )

    assert "Horario de lunes a viernes de 9 a 18." in prompt
    assert "Soporte IT" in prompt
    assert "**EXP-01** Experiencia en reparación." in prompt
    assert "No inventar empresas." in prompt
    assert "Disponibilidad inmediata." in prompt
    assert "SOLO" in prompt
    assert '"carta"' in prompt and '"ids"' in prompt
    assert "Desarrollador web" in prompt


PERFIL = """# Perfil

## Común

- **DAT-01** Nombre: Javier.
- **EXP-01** Experiencia común.

## Perfil soporte

- **SOP-01** Soporte técnico.
- **SOP-02** Redes.

## Perfil desarrollo

- **DEV-01** Java y React.
"""


def test_hechos_como_texto_devuelve_solo_comun_mas_el_rol(tmp_path: Path):
    ruta = tmp_path / "perfil.md"
    ruta.write_text(PERFIL, encoding="utf-8")

    texto = hechos_como_texto(ruta, "soporte")

    assert "**DAT-01** Nombre: Javier." in texto
    assert "**EXP-01** Experiencia común." in texto
    assert "**SOP-01** Soporte técnico." in texto
    assert "**SOP-02** Redes." in texto
    assert "DEV-01" not in texto


def test_hechos_como_texto_sin_rol_devuelve_solo_comun(tmp_path: Path):
    ruta = tmp_path / "perfil.md"
    ruta.write_text(PERFIL, encoding="utf-8")

    texto = hechos_como_texto(ruta, None)

    assert "DAT-01" in texto
    assert "SOP-01" not in texto
    assert "DEV-01" not in texto


def test_con_firma_agrega_la_firma_si_falta():
    from ct_autoapply.modelo import con_firma

    assert con_firma("Cuerpo de la carta").endswith("Atentamente,\nJavier Benitez")


def test_con_firma_no_duplica_la_firma():
    from ct_autoapply.modelo import con_firma

    texto = "Cuerpo.\n\nAtentamente,\nJavier Benitez"
    assert con_firma(texto) == texto


def test_proponer_carta_devuelve_carta_con_firma():
    respuesta = json.dumps({"carta": "Cuerpo de la carta.", "ids": ["EXP-01"]})

    def abrir(_peticion, timeout):
        return _Respuesta(json.dumps({"response": respuesta}).encode("utf-8"))

    cliente = ClienteOllama("http://127.0.0.1:11434", "qwen3.5:9b", abrir=abrir)
    propuesta = proponer_carta(cliente, "desc", "Puesto", "soporte", "**EXP-01** x", "", "")

    assert propuesta.carta.endswith("Atentamente,\nJavier Benitez")
    assert propuesta.ids == ("EXP-01",)


def test_construir_prompt_no_incluye_la_seccion_de_curriculums():
    respuestas = (
        "## Preguntas filtro\n- alias: x\n\n"
        "## Currículums\n\n### Español / soporte\n- archivo: CV_Soporte.pdf\n"
    )
    prompt = construir_prompt("desc", "Puesto", "soporte", "**EXP-01** x", "", respuestas)

    assert "CV_Soporte.pdf" not in prompt
    assert "Preguntas filtro" in prompt


def test_proponer_carta_descarta_ids_que_no_son_codigos_de_hechos():
    respuesta = json.dumps({"carta": "Cuerpo.", "ids": ["Curriculum_x.pdf", "EXP-01"]})

    def abrir(_peticion, timeout):
        return _Respuesta(json.dumps({"response": respuesta}).encode("utf-8"))

    cliente = ClienteOllama("http://127.0.0.1:11434", "qwen3.5:9b", abrir=abrir)
    propuesta = proponer_carta(cliente, "desc", "Puesto", "soporte", "**EXP-01** x", "", "")

    assert propuesta.ids == ("EXP-01",)


def test_construir_prompt_lista_los_ids_disponibles():
    prompt = construir_prompt("desc", "Puesto", "soporte", "**EXP-01** x\n**SOP-02** y", "", "")
    assert "IDs DISPONIBLES" in prompt
    assert "EXP-01" in prompt and "SOP-02" in prompt


def test_proponer_carta_reintenta_si_no_cita_ids_validos():
    respuestas = [
        json.dumps({"carta": "Primera.", "ids": ["ID-1"]}),
        json.dumps({"carta": "Segunda.", "ids": ["EXP-01"]}),
    ]

    class Guion:
        def __init__(self):
            self.prompts = []

        def generar(self, prompt, num_predict=1200):
            self.prompts.append(prompt)
            return respuestas[len(self.prompts) - 1]

    cliente = Guion()
    propuesta = proponer_carta(cliente, "desc", "Puesto", "soporte", "**EXP-01** x", "", "")

    assert len(cliente.prompts) == 2
    assert "IDs permitidos" in cliente.prompts[1]
    assert propuesta.ids == ("EXP-01",)
