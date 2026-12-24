import json
import urllib.error
from pathlib import Path

import pytest

from ct_autoapply.modelo import (
    ClienteOllama,
    ErrorModelo,
    construir_prompt,
    construir_prompt_limpieza,
    construir_prompt_respuesta,
    hechos_como_texto,
    limpiar_respuesta,
    parsear_propuesta,
    parsear_propuesta_respuesta,
    parsear_respuesta_limpia,
    proponer_carta,
    proponer_respuesta,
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
    assert cuerpo["options"] == {
        "temperature": 0,
        "num_predict": 1200,
        "num_ctx": 16384,
    }
    assert capturado["peticion"].full_url == "http://127.0.0.1:11434/api/generate"


def test_generar_http_error_incluye_el_mensaje_de_ollama():
    import io

    error = urllib.error.HTTPError(
        "http://127.0.0.1:11434/api/generate",
        400,
        "Bad Request",
        {},
        io.BytesIO(
            json.dumps({"error": "the prompt is longer than the context length"}).encode(
                "utf-8"
            )
        ),
    )

    def abrir(_peticion, timeout):
        raise error

    cliente = ClienteOllama("http://127.0.0.1:11434", "qwen3.5:9b", abrir=abrir)
    with pytest.raises(ErrorModelo, match="context length"):
        cliente.generar("un prompt")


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
    assert "Usá la CARTA PLANTILLA como base" in prompt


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


def test_hechos_como_texto_sin_rol_devuelve_todos_los_hechos(tmp_path: Path):
    ruta = tmp_path / "perfil.md"
    ruta.write_text(PERFIL, encoding="utf-8")

    texto = hechos_como_texto(ruta, None)

    assert "DAT-01" in texto
    assert "SOP-01" in texto
    assert "DEV-01" in texto


def test_construir_prompt_incluye_plantilla_y_adaptacion_a_la_oferta():
    prompt = construir_prompt(
        descripcion_oferta="Buscamos vendedor con atención al público y manejo de caja.",
        titulo="Vendedor/a de Salón",
        rol=None,
        perfil_hechos="**EXP-01** Atención a usuarios.",
        reglas="No inventar.",
        respuestas="Disponibilidad full time.",
        carta_plantilla="Me dirijo a ustedes para postularme al puesto de Vendedor/a de Salón.",
    )
    assert "CARTA PLANTILLA" in prompt
    assert "postularme al puesto de Vendedor/a de Salón" in prompt
    assert "Buscamos vendedor con atención al público" in prompt
    assert "sin clasificar" in prompt
    assert "habilidades transferibles" in prompt
    assert "No la copies literalmente" in prompt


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


def test_construir_prompt_respuesta_pide_rol_de_candidato_y_respuesta_especifica():
    prompt = construir_prompt_respuesta(
        "¿Qué habilidades te caracterizan?",
        "texto",
        (),
        "Soporte IT",
        "Se requiere soporte a usuarios.",
        "soporte",
        "**SOP-01** Diagnóstico y reparación. **SOP-03** Orientación al usuario.",
        "",
    )
    assert "Sos Javier Benitez" in prompt
    assert "primera persona" in prompt
    assert "No des una presentación genérica" in prompt
    assert "¿Qué habilidades te caracterizan?" in prompt
    assert "habilidades concretas" in prompt


def test_construir_prompt_respuesta_incluye_pregunta_opciones_y_abstencion():
    prompt = construir_prompt_respuesta(
        "¿Tenés experiencia en mesa de ayuda?",
        "si_no",
        ("Sí", "No"),
        "Soporte IT",
        "Se requiere mesa de ayuda.",
        "soporte",
        "**EXP-01** Experiencia en soporte.",
        "## Currículums\n- archivo: CV.pdf\n",
    )

    assert "¿Tenés experiencia en mesa de ayuda?" in prompt
    assert '"Sí"' in prompt and '"No"' in prompt
    assert "CV.pdf" not in prompt
    assert "ids" in prompt.lower()
    assert "EXP-01" in prompt


def test_parsear_propuesta_respuesta_acepta_abstencion():
    propuesta = parsear_propuesta_respuesta('{"respuesta": "", "ids": []}')
    assert propuesta.respuesta == ""
    assert propuesta.ids == ()


def test_proponer_respuesta_texto_valida_ids_y_numeros():
    cliente = _ClienteGuion(
        [json.dumps({"respuesta": "Reparo 6 equipos por semana.", "ids": ["EXP-01"]})]
    )

    propuesta = proponer_respuesta(
        cliente,
        "¿Qué hacés en el taller?",
        "texto",
        (),
        "Soporte IT",
        "Se requiere soporte.",
        "soporte",
        "**EXP-01** Reparo 6 equipos por semana.",
        "",
    )

    assert propuesta is not None
    assert propuesta.respuesta == "Reparo 6 equipos por semana."
    assert propuesta.ids == ("EXP-01",)


def test_proponer_respuesta_si_no_normaliza_la_opcion():
    cliente = _ClienteGuion([json.dumps({"respuesta": "Si", "ids": ["EXP-01"]})])

    propuesta = proponer_respuesta(
        cliente,
        "¿Tenés experiencia en soporte?",
        "si_no",
        ("Sí", "No"),
        "Soporte IT",
        "Se requiere soporte.",
        "soporte",
        "**EXP-01** Experiencia en soporte.",
        "",
    )

    assert propuesta is not None
    assert propuesta.respuesta == "Sí"


def test_proponer_respuesta_se_abstiene_sin_respaldo():
    cliente = _ClienteGuion([json.dumps({"respuesta": "", "ids": []})])

    propuesta = proponer_respuesta(
        cliente,
        "¿Tenés experiencia con Kubernetes?",
        "si_no",
        ("Sí", "No"),
        "Soporte IT",
        "Se requiere soporte.",
        "soporte",
        "**EXP-01** Experiencia en soporte.",
        "",
    )

    assert propuesta is None
    assert len(cliente.prompts) == 1


def test_proponer_respuesta_corrige_ids_y_numeros_no_respaldados():
    cliente = _ClienteGuion(
        [
            json.dumps({"respuesta": "Trabajo con 999 equipos.", "ids": ["ID-1"]}),
            json.dumps({"respuesta": "Trabajo con 6 equipos.", "ids": ["EXP-01"]}),
        ]
    )

    propuesta = proponer_respuesta(
        cliente,
        "¿Con cuántos equipos trabajás?",
        "texto",
        (),
        "Soporte IT",
        "Se requiere soporte.",
        "soporte",
        "**EXP-01** Trabajo con 6 equipos.",
        "",
    )

    assert propuesta is not None
    assert propuesta.ids == ("EXP-01",)
    assert "999" not in propuesta.respuesta
    assert len(cliente.prompts) == 2
    assert "IDs permitidos" in cliente.prompts[1]


def test_construir_prompt_limpieza_incluye_respuesta_pregunta_y_opciones():
    prompt = construir_prompt_limpieza(
        "si, tengo experiencia", "¿Tenés experiencia en soporte?", "si_no", ("Sí", "No"), "Soporte IT"
    )
    assert "si, tengo experiencia" in prompt
    assert "¿Tenés experiencia en soporte?" in prompt
    assert '"Sí"' in prompt and '"No"' in prompt
    assert "No agregues hechos" in prompt
    assert "JSON" in prompt


def test_parsear_respuesta_limpia_extrae_el_texto():
    assert parsear_respuesta_limpia('```json\n{"respuesta": " Texto limpio. "}\n```') == "Texto limpio."
    with pytest.raises(ErrorModelo):
        parsear_respuesta_limpia('{"respuesta": ""}')
    with pytest.raises(ErrorModelo):
        parsear_respuesta_limpia("sin json")


def test_limpiar_respuesta_normaliza_opcion_si_no():
    cliente = _ClienteGuion([json.dumps({"respuesta": "si"})])
    limpia = limpiar_respuesta(
        cliente, "si", "¿Tenés experiencia?", "si_no", ("Sí", "No"), "Soporte IT"
    )
    assert limpia == "Sí"


def test_limpiar_respuesta_rechaza_numeros_inventados_y_reintenta():
    cliente = _ClienteGuion(
        [
            json.dumps({"respuesta": "Trabajo con 99 equipos por semana."}),
            json.dumps({"respuesta": "Trabajo con 6 equipos por semana."}),
        ]
    )
    limpia = limpiar_respuesta(
        cliente, "trabajo con 6 equipos por semana", "¿Cuántos equipos?", "texto", ()
    )
    assert limpia == "Trabajo con 6 equipos por semana."
    assert len(cliente.prompts) == 2
    assert "ATENCIÓN" in cliente.prompts[1]


def test_limpiar_respuesta_devuelve_none_si_no_logra_limpiar():
    cliente = _ClienteGuion(
        [
            json.dumps({"respuesta": "Opción inválida"}),
            json.dumps({"respuesta": "Otra opción inválida"}),
        ]
    )
    assert limpiar_respuesta(cliente, "si", "¿Tenés experiencia?", "si_no", ("Sí", "No")) is None
