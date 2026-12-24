from pathlib import Path

import pytest
from playwright.sync_api import sync_playwright

from ct_autoapply import evaluaciones
from ct_autoapply import selectores
from ct_autoapply.config import Config
from ct_autoapply.evaluaciones import (
    ErrorRespuestas,
    ErrorTest,
    ErrorTranscripcion,
    Opcion,
    PaginaTest,
    Pregunta,
    Respuesta,
    TIPO_ABIERTA,
    TIPO_MULTIPLE,
    TIPO_UNICA,
)
from ct_autoapply.navegador import es_pestana_test

FIXTURES = Path(__file__).parent / "fixtures"
RESPUESTA_UNICA = '{"respuestas": [{"indice": 1, "opciones": [2]}]}'


@pytest.fixture(scope="module")
def navegador():
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        yield browser
        browser.close()


def _abrir(navegador, archivo: str):
    contexto = navegador.new_context()
    contexto.route(
        "**/*",
        lambda ruta: ruta.abort() if not ruta.request.url.startswith("file:") else ruta.continue_(),
    )
    page = contexto.new_page()
    page.set_content((FIXTURES / archivo).read_text(encoding="utf-8"))
    return contexto, page


@pytest.fixture
def en_curso(navegador):
    contexto, page = _abrir(navegador, "test_en_curso.html")
    yield page
    contexto.close()


@pytest.fixture
def listening(navegador):
    contexto, page = _abrir(navegador, "test_listening.html")
    yield page
    contexto.close()


@pytest.fixture
def inicio(navegador):
    contexto, page = _abrir(navegador, "test_inicio.html")
    yield page
    contexto.close()


@pytest.fixture
def finalizado(navegador):
    contexto, page = _abrir(navegador, "test_finalizado.html")
    yield page
    contexto.close()


def _pagina_ejemplo() -> PaginaTest:
    preguntas = (
        Pregunta(
            0,
            TIPO_UNICA,
            "Samantha lives in the centre of London",
            (
                Opcion("True", "A", "n1", "radio"),
                Opcion("False", "B", "n1", "radio"),
            ),
        ),
        Pregunta(
            1,
            TIPO_MULTIPLE,
            "Elegí todas las correctas",
            (
                Opcion("Uno", "M1", "n2", "checkbox"),
                Opcion("Dos", "M2", "n2", "checkbox"),
            ),
        ),
        Pregunta(2, TIPO_ABIERTA, "Escribí una frase"),
    )
    return PaginaTest(
        estado="en_curso",
        titulo="Test Inglés",
        contexto="Reading PART 1\nSamantha is 23 years old.",
        preguntas=preguntas,
        audios=("https://example.test/audio.mp3",),
        progreso="40%",
        tiempo="58:43",
    )


def _pagina_curso() -> PaginaTest:
    return PaginaTest(
        estado="en_curso",
        titulo="Test Inglés",
        contexto="Reading PART 1\nTexto de prueba",
        preguntas=(
            Pregunta(
                0,
                TIPO_UNICA,
                "Pregunta uno",
                (
                    Opcion("True", "A", "n", "radio"),
                    Opcion("False", "B", "n", "radio"),
                ),
            ),
        ),
        progreso="40%",
        tiempo="58:43",
    )


def _pagina_final() -> PaginaTest:
    return PaginaTest(
        estado="finalizado",
        titulo="",
        contexto="",
        preguntas=(),
        cuerpo="¡Felicidades!\nHas completado correctamente el Test de Inglés\nNivel: Alto",
    )


class _ClienteFalso:
    def __init__(self, respuestas: list[str]):
        self.respuestas = list(respuestas)
        self.prompts: list[tuple[str, int]] = []

    def generar(self, prompt: str, num_predict: int = 1200) -> str:
        self.prompts.append((prompt, num_predict))
        return self.respuestas.pop(0)


def test_es_pestana_test_reconoce_solo_el_quiz():
    assert es_pestana_test(
        "https://candidato.ar.computrabajo.com/candidate/quiz/loadtest?fcv=true&id=ABC"
    )
    assert not es_pestana_test("https://ar.computrabajo.com/trabajo-de-mesa-de-ayuda-en-cordoba")
    assert not es_pestana_test("https://candidato.ar.computrabajo.com/candidate/test/list")
    assert not es_pestana_test("https://otro.example/candidate/quiz/loadtest")


def test_leer_pagina_extrae_contexto_preguntas_y_estado(en_curso):
    pagina = evaluaciones.leer_pagina(en_curso)
    assert pagina.estado == "en_curso"
    assert "Reading PART 1" in pagina.contexto
    assert "Samantha is 23 years old" in pagina.contexto
    assert "Samantha lives in the centre of London" not in pagina.contexto
    assert pagina.progreso == "40%"
    assert pagina.tiempo == "58:43"
    assert [p.clase for p in pagina.preguntas] == [
        TIPO_UNICA,
        TIPO_UNICA,
        TIPO_MULTIPLE,
        TIPO_ABIERTA,
    ]
    primera, _, multiple, abierta = pagina.preguntas
    assert primera.enunciado == "Samantha lives in the centre of London"
    assert [(o.texto, o.valor, o.tipo) for o in primera.opciones] == [
        ("True", "VAL_T1", "radio"),
        ("False", "VAL_F1", "radio"),
    ]
    assert primera.opciones[0].nombre.startswith("QuizAnswers[0]")
    assert [o.texto for o in multiple.opciones] == ["Uno", "Dos", "Tres"]
    assert abierta.opciones == ()
    assert abierta.tipo_dato == 1


def test_leer_pagina_listening_extrae_la_url_del_audio(listening):
    pagina = evaluaciones.leer_pagina(listening)
    assert pagina.estado == "en_curso"
    assert pagina.audios == ("https://ii.ct-stc.com/MediaQuiz/170228_025.mp3",)
    assert pagina.preguntas[0].opciones[1].texto == "Julia Portelli"


def test_leer_pagina_detecta_inicio(inicio):
    assert evaluaciones.leer_pagina(inicio).estado == "inicio"


def test_leer_pagina_detecta_finalizado(finalizado):
    pagina = evaluaciones.leer_pagina(finalizado)
    assert pagina.estado == "finalizado"
    assert "Nivel: Alto" in evaluaciones.resumen_resultado(pagina.cuerpo)
    assert "Has completado correctamente" in evaluaciones.resumen_resultado(pagina.cuerpo)


def test_marcar_respuestas_y_detectar_faltantes(en_curso):
    pagina = evaluaciones.leer_pagina(en_curso)
    assert evaluaciones.faltantes_respuestas(en_curso) == [0, 1, 2, 3]

    respuestas = [
        Respuesta(0, opciones=(1,)),
        Respuesta(1, opciones=(0,)),
        Respuesta(2, opciones=(0, 2)),
        Respuesta(3, texto="I like reading books."),
    ]
    evaluaciones.marcar_respuestas(en_curso, pagina, respuestas)

    assert en_curso.locator("#r1f").is_checked()
    assert not en_curso.locator("#r1t").is_checked()
    assert en_curso.locator("#r2t").is_checked()
    assert en_curso.locator('input[value="M1"]').is_checked()
    assert not en_curso.locator('input[value="M2"]').is_checked()
    assert en_curso.locator('input[value="M3"]').is_checked()
    assert en_curso.locator("textarea").input_value() == "I like reading books."
    assert evaluaciones.faltantes_respuestas(en_curso) == []


def test_boton_siguiente_dispara_la_validacion(en_curso):
    selectores.boton_siguiente_test(en_curso).click()
    assert en_curso.evaluate("window.__enviado") is True


def test_selector_empezar_ahora_encuentra_el_enlace(inicio):
    boton = selectores.boton_empezar_test(inicio)
    assert boton.count() == 1
    assert "Empezar ahora" in boton.inner_text()


def test_prompt_incluye_contexto_opciones_y_transcripcion():
    pagina = _pagina_ejemplo()
    prompt = evaluaciones.construir_prompt(pagina, "Hello, this is a message for Simon.")
    assert "CONTENIDO DEL TEST:" in prompt
    assert "Reading PART 1" in prompt
    assert "PREGUNTAS (3):" in prompt
    assert "1. [opción única] Samantha lives in the centre of London" in prompt
    assert "Opciones: 1) True | 2) False" in prompt
    assert "2. [opción múltiple] Elegí todas las correctas" in prompt
    assert "3. [respuesta abierta] Escribí una frase" in prompt
    assert "TRANSCRIPCIÓN DEL AUDIO:" in prompt
    assert "Hello, this is a message for Simon." in prompt
    assert '"respuestas"' in prompt

    sin_audio = evaluaciones.construir_prompt(_pagina_curso())
    assert "TRANSCRIPCIÓN DEL AUDIO" not in sin_audio


def test_parsear_respuestas_acepta_json_rodeado_de_texto():
    pagina = _pagina_ejemplo()
    texto = (
        "Claro, acá está la solución:\n```json\n"
        '{"respuestas": ['
        '{"indice": 1, "opciones": [2]}, '
        '{"indice": 2, "opciones": [1, 2]}, '
        '{"indice": 3, "texto": " Hello "}'
        "]}\n```"
    )
    respuestas = evaluaciones.parsear_respuestas(texto, pagina.preguntas)
    assert respuestas == (
        Respuesta(0, opciones=(1,)),
        Respuesta(1, opciones=(0, 1)),
        Respuesta(2, texto="Hello"),
    )


def test_parsear_respuestas_acepta_el_texto_de_la_opcion():
    texto = (
        '{"respuestas": ['
        '{"indice": 1, "opciones": ["false"]}, '
        '{"indice": 2, "opciones": ["Dos"]}, '
        '{"indice": 3, "texto": "ok"}'
        "]}"
    )
    respuestas = evaluaciones.parsear_respuestas(texto, _pagina_ejemplo().preguntas)
    assert respuestas[0] == Respuesta(0, opciones=(1,))
    assert respuestas[1] == Respuesta(1, opciones=(1,))


@pytest.mark.parametrize(
    "texto",
    [
        '{"respuestas": [{"indice": 1, "opciones": [2]}, {"indice": 2, "opciones": [1]}]}',
        '{"respuestas": [{"indice": 1, "opciones": [3]}, {"indice": 2, "opciones": [1]}, {"indice": 3, "texto": "x"}]}',
        '{"respuestas": [{"indice": 1, "opciones": [1, 2]}, {"indice": 2, "opciones": [1]}, {"indice": 3, "texto": "x"}]}',
        '{"respuestas": [{"indice": 1, "opciones": [1]}, {"indice": 2, "opciones": []}, {"indice": 3, "texto": "x"}]}',
        '{"respuestas": [{"indice": 1, "opciones": [1]}, {"indice": 2, "opciones": [1]}, {"indice": 3, "texto": "  "}]}',
        '{"respuestas": [{"indice": 1, "opciones": [1]}, {"indice": 1, "opciones": [1]}, {"indice": 3, "texto": "x"}]}',
        "esto no es json",
    ],
)
def test_parsear_respuestas_rechaza_respuestas_invalidas(texto):
    with pytest.raises(ErrorRespuestas):
        evaluaciones.parsear_respuestas(texto, _pagina_ejemplo().preguntas)


def test_resolver_pagina_reintenta_si_la_primera_respuesta_es_invalida():
    valida = (
        '{"respuestas": ['
        '{"indice": 1, "opciones": [1]}, '
        '{"indice": 2, "opciones": [2]}, '
        '{"indice": 3, "texto": "ok"}'
        "]}"
    )
    cliente = _ClienteFalso(["sin json", valida])
    respuestas = evaluaciones.resolver_pagina(_pagina_ejemplo(), cliente, "audio transcript")
    assert respuestas[0] == Respuesta(0, opciones=(0,))
    assert respuestas[1] == Respuesta(1, opciones=(1,))
    assert respuestas[2] == Respuesta(2, texto="ok")
    assert len(cliente.prompts) == 2
    assert "TRANSCRIPCIÓN DEL AUDIO" in cliente.prompts[0][0]
    assert "audio transcript" in cliente.prompts[0][0]
    assert "ATENCIÓN" in cliente.prompts[1][0]
    assert cliente.prompts[0][1] >= 600


def test_resolver_pagina_falla_si_el_modelo_no_acierta():
    cliente = _ClienteFalso(["sin json", "tampoco"])
    with pytest.raises(ErrorRespuestas):
        evaluaciones.resolver_pagina(_pagina_ejemplo(), cliente)


def test_parsear_salida_asr_usa_json_entre_logs():
    salida = (
        "ggml_cuda_init: found 1 CUDA devices\n"
        "load_backend: loaded CUDA backend\n"
        '{\n  "transcript": "Hello world",\n  "gates": {"all": true}\n}\n'
    )
    assert evaluaciones.parsear_salida_asr(salida) == "Hello world"


def test_parsear_salida_asr_acepta_linea_transcript():
    assert evaluaciones.parsear_salida_asr("[asr] ready\ntranscript: Hola mundo\n") == "Hola mundo"


def test_parsear_salida_asr_sin_transcripcion_falla():
    with pytest.raises(ErrorTranscripcion):
        evaluaciones.parsear_salida_asr("solo logs")


def test_comando_asr_arma_la_invocacion(tmp_path):
    cfg = Config(asr_ejecutable="C:/tools/asr.exe")
    assert evaluaciones.comando_asr(cfg, tmp_path / "a.wav") == [
        "C:/tools/asr.exe",
        "asr",
        "transcribe",
        "--wav",
        str(tmp_path / "a.wav"),
        "--json",
    ]


def test_comando_asr_sin_ejecutable_falla(tmp_path):
    with pytest.raises(ErrorTranscripcion):
        evaluaciones.comando_asr(Config(asr_ejecutable=""), tmp_path / "a.wav")


def test_transcribir_wav_lee_json_de_stdout(monkeypatch, tmp_path):
    class Resultado:
        stdout = '[asr] ready\n{"transcript": "Texto de prueba"}\n'
        stderr = "ggml_cuda_init: ...\n"

    llamado = {}

    def falso_run(comando, **kwargs):
        llamado["comando"] = comando
        llamado["kwargs"] = kwargs
        return Resultado()

    monkeypatch.setattr(evaluaciones.subprocess, "run", falso_run)
    cfg = Config(
        asr_ejecutable="C:/tools/asr.exe",
        asr_directorio="C:/tools",
        asr_tiempo_limite=42,
    )
    assert evaluaciones.transcribir_wav(cfg, tmp_path / "a.wav") == "Texto de prueba"
    assert llamado["comando"][0] == "C:/tools/asr.exe"
    assert llamado["kwargs"]["timeout"] == 42
    assert llamado["kwargs"]["cwd"] == "C:/tools"


def test_transcribir_audios_escribe_wav_y_concatena(monkeypatch):
    monkeypatch.setattr(
        evaluaciones,
        "obtener_wav",
        lambda contexto, page, url: b"RIFF" + url.encode("utf-8"),
    )
    vistos = []

    def transcribir(cfg, ruta):
        vistos.append((ruta.name, ruta.read_bytes()))
        return f"texto {len(vistos)}"

    resultado = evaluaciones.transcribir_audios(
        None,
        None,
        ["https://example.test/1.mp3", "https://example.test/2.mp3"],
        Config(),
        transcribir,
    )
    assert resultado == "texto 1\n\ntexto 2"
    assert vistos[0][0] == "audio_1.wav"
    assert vistos[0][1] == b"RIFFhttps://example.test/1.mp3"
    assert vistos[1][0] == "audio_2.wav"


def test_recorrer_resuelve_las_paginas_y_muestra_el_resultado(monkeypatch, capsys):
    paginas = iter([_pagina_curso(), _pagina_curso(), _pagina_final()])
    monkeypatch.setattr(evaluaciones, "leer_pagina", lambda page: next(paginas))
    monkeypatch.setattr(evaluaciones, "_pedir", lambda mensaje: "RESOLVER")
    marcadas = []
    monkeypatch.setattr(
        evaluaciones,
        "marcar_respuestas",
        lambda page, datos, respuestas: marcadas.append(respuestas),
    )
    monkeypatch.setattr(evaluaciones, "faltantes_respuestas", lambda page: [])
    avances = []
    monkeypatch.setattr(evaluaciones, "avanzar", lambda page: avances.append(True))

    codigo = evaluaciones._recorrer(
        object(), Config(modo_simulacion=False), _ClienteFalso([RESPUESTA_UNICA]), None
    )

    assert codigo == 0
    assert len(marcadas) == 1
    assert marcadas[0][0].opciones == (1,)
    assert len(avances) == 1
    salida = capsys.readouterr().out
    assert "Página 1" in salida
    assert "Test completado." in salida
    assert "Nivel: Alto" in salida


def test_simulacion_muestra_respuestas_sin_marcar_ni_avanzar(monkeypatch, capsys):
    monkeypatch.setattr(evaluaciones, "leer_pagina", lambda page: _pagina_curso())

    def prohibido(*args, **kwargs):
        raise AssertionError("no debería ejecutarse en simulación")

    monkeypatch.setattr(evaluaciones, "marcar_respuestas", prohibido)
    monkeypatch.setattr(evaluaciones, "avanzar", prohibido)
    monkeypatch.setattr(evaluaciones, "faltantes_respuestas", prohibido)

    codigo = evaluaciones._recorrer(
        object(), Config(modo_simulacion=True), _ClienteFalso([RESPUESTA_UNICA]), None
    )

    assert codigo == 0
    salida = capsys.readouterr().out
    assert "Modo simulación" in salida
    assert "→ False" in salida
    assert "no se marcó ninguna respuesta" in salida


def test_inicio_en_real_no_hace_clic_sin_confirmacion(monkeypatch):
    inicio = PaginaTest(estado="inicio", titulo="Test de Inglés", contexto="", preguntas=(), cuerpo="")
    monkeypatch.setattr(evaluaciones, "leer_pagina", lambda page: inicio)
    monkeypatch.setattr(evaluaciones, "_pedir", lambda mensaje: "NO")
    llamado = []
    monkeypatch.setattr(evaluaciones, "iniciar", lambda page: llamado.append(True))

    codigo = evaluaciones._recorrer(
        object(), Config(modo_simulacion=False), _ClienteFalso([]), None
    )

    assert codigo == 0
    assert llamado == []


def test_inicio_en_real_pide_empezar_y_luego_resuelve(monkeypatch):
    inicio = PaginaTest(estado="inicio", titulo="Test de Inglés", contexto="", preguntas=(), cuerpo="")
    paginas = iter([inicio, _pagina_curso(), _pagina_curso(), _pagina_final()])
    monkeypatch.setattr(evaluaciones, "leer_pagina", lambda page: next(paginas))
    entradas = iter(["EMPEZAR", "RESOLVER"])
    monkeypatch.setattr(evaluaciones, "_pedir", lambda mensaje: next(entradas))
    iniciado = []
    monkeypatch.setattr(evaluaciones, "iniciar", lambda page: iniciado.append(True))
    marcadas = []
    monkeypatch.setattr(evaluaciones, "marcar_respuestas", lambda *args: marcadas.append(args))
    monkeypatch.setattr(evaluaciones, "faltantes_respuestas", lambda page: [])
    monkeypatch.setattr(evaluaciones, "avanzar", lambda page: None)

    codigo = evaluaciones._recorrer(
        object(), Config(modo_simulacion=False), _ClienteFalso([RESPUESTA_UNICA]), None
    )

    assert codigo == 0
    assert iniciado == [True]
    assert len(marcadas) == 1


def test_test_ya_finalizado_informa_resultado(monkeypatch, capsys):
    monkeypatch.setattr(evaluaciones, "leer_pagina", lambda page: _pagina_final())
    codigo = evaluaciones._recorrer(object(), Config(), _ClienteFalso([]), None)
    assert codigo == 0
    salida = capsys.readouterr().out
    assert "ya está completado" in salida
    assert "Nivel: Alto" in salida


def test_no_avanza_si_quedaron_preguntas_sin_responder(monkeypatch):
    paginas = iter([_pagina_curso(), _pagina_curso()])
    monkeypatch.setattr(evaluaciones, "leer_pagina", lambda page: next(paginas))
    monkeypatch.setattr(evaluaciones, "_pedir", lambda mensaje: "RESOLVER")
    monkeypatch.setattr(evaluaciones, "marcar_respuestas", lambda *args: None)
    monkeypatch.setattr(evaluaciones, "faltantes_respuestas", lambda page: [0])

    def prohibido(page):
        raise AssertionError("no debería avanzar")

    monkeypatch.setattr(evaluaciones, "avanzar", prohibido)
    with pytest.raises(ErrorTest, match="sin responder"):
        evaluaciones._recorrer(
            object(), Config(modo_simulacion=False), _ClienteFalso([RESPUESTA_UNICA]), None
        )


def test_cli_test_por_defecto_es_simulacion(monkeypatch, capsys):
    from ct_autoapply import __main__ as cli

    capturado = {}

    def falso_ejecutar(cfg):
        capturado["cfg"] = cfg
        return 0

    monkeypatch.setattr(evaluaciones, "ejecutar", falso_ejecutar)
    assert cli.main(["test"]) == 0
    assert capturado["cfg"].modo_simulacion is True
    assert "Modo simulación" in capsys.readouterr().out


def test_cli_test_pasa_opciones_reales_y_de_asr(monkeypatch, capsys):
    from ct_autoapply import __main__ as cli

    capturado = {}

    def falso_ejecutar(cfg):
        capturado["cfg"] = cfg
        return 0

    monkeypatch.setattr(evaluaciones, "ejecutar", falso_ejecutar)
    codigo = cli.main(["test", "--real", "--asr", "C:/asr.exe", "--asr-dir", "C:/tools"])
    assert codigo == 0
    assert capturado["cfg"].modo_simulacion is False
    assert capturado["cfg"].asr_ejecutable == "C:/asr.exe"
    assert capturado["cfg"].asr_directorio == "C:/tools"
    assert "Modo REAL" in capsys.readouterr().out
