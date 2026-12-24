from datetime import date
from pathlib import Path

import pytest
from playwright.sync_api import sync_playwright

from ct_autoapply import kq, selectores
from ct_autoapply.config import Config
from ct_autoapply.kq import Turno
from ct_autoapply.modelo import PropuestaRespuesta
from ct_autoapply import orquestador
from ct_autoapply.orquestador import (
    ORIGEN_MODELO,
    ORIGEN_SUGERENCIA,
    ORIGEN_USUARIO,
    ORIGEN_USUARIO_MODELO,
    _ofrecer_guardado,
    _propuesta_modelo,
    _responder_con_opciones,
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


def test_pregunta_actual_asocia_la_etiqueta_al_control_pendiente(navegador):
    html = """
    <div><label class="fs18">Pregunta anterior que no corresponde</label></div>
    <div class="bloque">
      <label class="fs18">¿Tenés experiencia en redes?</label>
      <label class="radio"><input type="radio" name="r1"> Sí</label>
      <label class="radio"><input type="radio" name="r1"> No</label>
    </div>
    """
    contexto, page = _pagina(navegador, html)
    try:
        assert kq.pregunta_actual(page) == Turno(
            "¿Tenés experiencia en redes?", "si_no", ("Sí", "No")
        )
    finally:
        contexto.close()


def test_pregunta_actual_usa_el_texto_completo_si_la_etiqueta_se_esta_tipeando(navegador):
    html = """
    <div class="field_textarea">
      <label class="fwB fs18 text_typed"
        data-kq-question-text="tienes de 1 a 2 años de experienicia en lo que pide el perfil y porque? ">
        tiene
      </label>
      <textarea placeholder="Escribe tu respuesta aquí"></textarea>
    </div>
    """
    contexto, page = _pagina(navegador, html)
    try:
        assert kq.pregunta_actual(page) == Turno(
            "tienes de 1 a 2 años de experienicia en lo que pide el perfil y porque?",
            "texto",
            (),
        )
    finally:
        contexto.close()


def test_pregunta_actual_asocia_la_etiqueta_al_textarea(navegador):
    html = """
    <div><label class="fs18">Pregunta anterior que no corresponde</label></div>
    <div class="bloque">
      <label class="fs18">¿Qué habilidades te caracterizan?</label>
      <textarea placeholder="Escribe tu respuesta aquí"></textarea>
    </div>
    """
    contexto, page = _pagina(navegador, html)
    try:
        assert kq.pregunta_actual(page) == Turno(
            "¿Qué habilidades te caracterizan?", "texto", ()
        )
    finally:
        contexto.close()


def test_misma_pregunta_tolera_texto_agregado_o_tildes():
    assert kq.misma_pregunta("¿Tenés experiencia en redes?", "Tenes experiencia en redes")
    assert kq.misma_pregunta(
        "tenes conocimiento de redes y cableado, telefonía IP",
        "tenes conocimiento de redes y cableado, telefonía IP, back up. Soporte de",
    )
    assert not kq.misma_pregunta("¿Tenés inglés?", "¿Cuál es tu zona de residencia?")


# --- decisiones puras -------------------------------------------------------


def test_decidir_origen_acepta_las_cuatro_opciones():
    assert decidir_origen("sitio", True, False) == "SITIO"
    assert decidir_origen("MODELO", False, True) == "MODELO"
    assert decidir_origen("ESCRIBIR", False, False) == "ESCRIBIR"
    assert decidir_origen(" salir ", False, False) == "SALIR"


def test_decidir_origen_rechaza_valor_invalido_y_opciones_no_disponibles():
    with pytest.raises(ValueError):
        decidir_origen("otra", True, True)
    with pytest.raises(ValueError):
        decidir_origen("SITIO", False, True)
    with pytest.raises(ValueError):
        decidir_origen("MODELO", True, False)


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
    assert nota_guardado(ORIGEN_USUARIO_MODELO, dia) == (
        "confirmado por el usuario (2026-12-10), origen: escrito por el usuario "
        "y corregido por el modelo local"
    )
    assert nota_guardado(ORIGEN_MODELO, dia) == (
        "confirmado por el usuario (2026-12-10), origen: propuesta del modelo "
        "local confirmada por el usuario"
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


class _PaginaFalsa:
    def __init__(self, pregunta: str, tipo: str = "si_no", opciones=("Sí", "No")):
        self.pregunta = pregunta
        self.tipo = tipo
        self.opciones = tuple(opciones)

    def evaluate(self, script: str):
        if "etiquetaAsociada" in script:
            return {
                "pregunta": self.pregunta,
                "tipo": self.tipo,
                "opciones": list(self.opciones) if self.tipo == "si_no" else [],
            }
        raise AssertionError(f"script inesperado: {script[:80]}")


class _BotonSugerenciaFalso:
    def __init__(self):
        self.clicks = 0

    def count(self):
        return 1

    @property
    def first(self):
        return self

    def click(self):
        self.clicks += 1


def test_responder_con_opciones_muestra_ambas_y_usa_modelo(monkeypatch, capsys):
    turno = Turno("¿Tenés experiencia en mesa de ayuda?", "si_no", ("Sí", "No"))
    propuesta = PropuestaRespuesta("Sí", ("EXP-01",))
    escritas = []

    mensajes = []

    def entrada(mensaje):
        mensajes.append(mensaje)
        return "MODELO"

    monkeypatch.setattr("builtins.input", entrada)
    monkeypatch.setattr(
        "ct_autoapply.orquestador._escribir_respuesta",
        lambda _page, _turno, valor, _cfg: escritas.append(valor),
    )

    resultado = _responder_con_opciones(
        _PaginaFalsa(turno.pregunta),
        turno,
        "Respuesta del sitio",
        propuesta,
        Config(),
        "Soporte",
        "Soporte",
    )

    assert resultado == ("Sí", ORIGEN_MODELO)
    assert escritas == ["Sí"]
    salida = capsys.readouterr().out
    assert "Sugerencia del sitio: Respuesta del sitio" in salida
    assert "Propuesta del modelo local: Sí" in salida
    assert "SITIO, MODELO, ESCRIBIR o SALIR" in mensajes[0]


def test_responder_con_opciones_usa_sitio(monkeypatch):
    turno = Turno("¿Tenés experiencia en mesa de ayuda?", "si_no", ("Sí", "No"))
    propuesta = PropuestaRespuesta("No", ("EXP-01",))
    boton = _BotonSugerenciaFalso()

    monkeypatch.setattr("builtins.input", lambda _mensaje: "SITIO")
    monkeypatch.setattr(
        "ct_autoapply.orquestador.s.boton_usar_sugerencia", lambda _page: boton
    )
    monkeypatch.setattr("ct_autoapply.orquestador.time.sleep", lambda _s: None)

    resultado = _responder_con_opciones(
        _PaginaFalsa(turno.pregunta),
        turno,
        "Sí",
        propuesta,
        Config(),
        "Soporte",
        "Soporte",
    )

    assert resultado == ("Sí", ORIGEN_SUGERENCIA)
    assert boton.clicks == 1


def test_responder_con_opciones_escribir_pasa_por_limpieza_sin_confirmar(monkeypatch):
    turno = Turno("¿Cuál es tu zona de residencia?", "texto")
    entradas = iter(["ESCRIBIR", "vivo en rio tercero cordoba"])
    monkeypatch.setattr("builtins.input", lambda _mensaje: next(entradas))
    llamadas = []
    escritas = []

    def limpieza_falsa(cliente, valor, pregunta, tipo, opciones, titulo=""):
        llamadas.append((valor, pregunta, tipo, opciones, titulo))
        return "Vivo en Río Tercero, Córdoba."

    monkeypatch.setattr(orquestador, "limpiar_respuesta", limpieza_falsa)
    monkeypatch.setattr(orquestador, "ClienteOllama", lambda *a, **k: object())
    monkeypatch.setattr(
        "ct_autoapply.orquestador._escribir_respuesta",
        lambda _page, _turno, valor, _cfg: escritas.append(valor),
    )

    resultado = _responder_con_opciones(
        _PaginaFalsa(turno.pregunta, tipo="texto"),
        turno,
        "Río Tercero",
        PropuestaRespuesta("Río Tercero, Córdoba", ("DAT-02",)),
        Config(),
        "Soporte",
        "Soporte",
    )

    assert resultado == ("Vivo en Río Tercero, Córdoba.", ORIGEN_USUARIO_MODELO)
    assert escritas == ["Vivo en Río Tercero, Córdoba."]
    assert llamadas == [
        ("vivo en rio tercero cordoba", turno.pregunta, "texto", (), "Soporte")
    ]


def test_responder_con_opciones_escribir_usa_original_si_limpieza_falla(monkeypatch):
    turno = Turno("¿Cuál es tu zona de residencia?", "texto")
    entradas = iter(["ESCRIBIR", "Rio Tercero, Cordoba"])
    monkeypatch.setattr("builtins.input", lambda _mensaje: next(entradas))
    escritas = []

    monkeypatch.setattr(orquestador, "limpiar_respuesta", lambda *a, **k: None)
    monkeypatch.setattr(orquestador, "ClienteOllama", lambda *a, **k: object())
    monkeypatch.setattr(
        "ct_autoapply.orquestador._escribir_respuesta",
        lambda _page, _turno, valor, _cfg: escritas.append(valor),
    )

    resultado = _responder_con_opciones(
        _PaginaFalsa(turno.pregunta, tipo="texto"),
        turno,
        None,
        PropuestaRespuesta("Río Tercero, Córdoba", ("DAT-02",)),
        Config(),
    )

    assert resultado == ("Rio Tercero, Cordoba", ORIGEN_USUARIO)
    assert escritas == ["Rio Tercero, Cordoba"]


def test_propuesta_modelo_no_se_pide_si_esta_deshabilitada(respuestas):
    perfil = Perfil(respuestas)
    cfg = Config(
        ruta_respuestas=respuestas,
        usar_modelo_respuestas=False,
    )
    desconocida = Turno("¿Tenés experiencia con Kubernetes?", "si_no", ("Sí", "No"))
    assert _propuesta_modelo(desconocida, perfil, cfg, "Soporte", "Soporte") is None


def test_responder_preguntas_muestra_sitio_y_modelo_juntos(
    respuestas: Path, monkeypatch
):
    turno = Turno("¿Tenés experiencia con Kubernetes?", "si_no", ("Sí", "No"))
    perfil = Perfil(respuestas)
    cfg = Config(ruta_respuestas=respuestas)
    vista = {"n": 0}

    def pregunta_actual(_page):
        vista["n"] += 1
        return turno if vista["n"] == 1 else None

    monkeypatch.setattr(orquestador.kq, "pregunta_actual", pregunta_actual)
    monkeypatch.setattr(
        orquestador.kq,
        "decidir",
        lambda _perfil, _turno: orquestador.kq.Decision(False, None, "Sin coincidencia"),
    )
    monkeypatch.setattr(orquestador.kq, "leer_sugerencia", lambda _page: "Sugerencia del sitio")
    monkeypatch.setattr(orquestador.s, "boton_enviar_cv", lambda _page: _BotonSugerenciaFalso())
    monkeypatch.setattr(orquestador.s, "boton_usar_sugerencia", lambda _page: _BotonSugerenciaFalso())
    monkeypatch.setattr(orquestador, "debe_guardar", lambda _perfil, _pregunta: False)
    monkeypatch.setattr(orquestador.time, "sleep", lambda _s: None)
    propuesta = PropuestaRespuesta("No", ("EXP-01",))
    monkeypatch.setattr(
        orquestador, "_propuesta_modelo", lambda *args: propuesta
    )
    capturado = {}

    def responder_falso(page, turno_arg, sugerencia, propuesta_arg, cfg_arg, titulo, descripcion):
        capturado["sugerencia"] = sugerencia
        capturado["propuesta"] = propuesta_arg
        return "No", ORIGEN_MODELO

    monkeypatch.setattr(orquestador, "_responder_con_opciones", responder_falso)

    orquestador._responder_preguntas(object(), perfil, cfg, "Soporte", "Soporte")

    assert capturado == {"sugerencia": "Sugerencia del sitio", "propuesta": propuesta}


def test_propuesta_modelo_se_pide_para_pregunta_marcada_revisar(
    respuestas: Path, tmp_path: Path, monkeypatch
):
    perfil = Perfil(respuestas)
    ruta_perfil = tmp_path / "perfil.md"
    ruta_perfil.write_text(
        "## Común\n- **DAT-02** Localidad: Río Tercero, Córdoba.\n", encoding="utf-8"
    )
    cfg = Config(
        ruta_respuestas=respuestas,
        ruta_perfil=ruta_perfil,
        usar_modelo_respuestas=True,
    )
    llamadas = []

    def propuesta_falsa(
        cliente, pregunta, tipo, opciones, titulo, descripcion, rol, hechos, respuestas_txt
    ):
        llamadas.append((pregunta, tipo, opciones, titulo, rol))
        return PropuestaRespuesta("Río Tercero, Córdoba", ("DAT-02",))

    monkeypatch.setattr(orquestador, "ClienteOllama", lambda *a, **k: object())
    monkeypatch.setattr(orquestador, "proponer_respuesta", propuesta_falsa)

    marcada = Turno("¿Cuál es tu zona de residencia?", "texto")
    propuesta = _propuesta_modelo(marcada, perfil, cfg, "Soporte", "Soporte")

    assert propuesta == PropuestaRespuesta("Río Tercero, Córdoba", ("DAT-02",))
    assert llamadas == [
        ("¿Cuál es tu zona de residencia?", "texto", (), "Soporte", "soporte")
    ]


def test_entrada_si_no_no_auto_responde_pregunta_de_texto(tmp_path):
    ruta = tmp_path / "respuestas.md"
    ruta.write_text(
        "## Preguntas filtro\n\n"
        "### Disponibilidad\n"
        "- alias: disponibilidad\n"
        "- tipo: si_no\n"
        "- respuesta: Sí\n"
        "- revisar_cada_vez: no\n",
        encoding="utf-8",
    )
    perfil = Perfil(ruta)
    turno = Turno("¿Cuál es tu disponibilidad horaria?", "texto")
    decision = kq.decidir(perfil, turno)
    assert not decision.responder
    assert "Sí/No" in decision.motivo


def test_escribir_sobrevive_a_texto_de_pregunta_levemente_distinto(monkeypatch):
    original = (
        "tenes conocimiento de redes y cableado, hardware y software de PC, "
        "protocolos TCP/IP, DNS. Privilegios y permisos de usuarios. AD, "
        "servidores Windows, file server, telefonía IP, back up. Soporte de"
    )
    actual = original + " Sistemas"
    turno = Turno(original, "texto")

    class _PaginaTextoCambiante(_PaginaFalsa):
        def __init__(self):
            super().__init__(original, tipo="texto")
            self.llamadas = 0

        def evaluate(self, script):
            self.llamadas += 1
            datos = super().evaluate(script)
            datos["pregunta"] = actual
            return datos

    entradas = iter(
        ["ESCRIBIR", "Como parte de mi formacion adquiri conocimientos de redes"]
    )
    monkeypatch.setattr("builtins.input", lambda _mensaje: next(entradas))
    escritas = []
    limpia = "Como parte de mi formación, adquirí conocimientos de redes."
    monkeypatch.setattr(
        orquestador,
        "limpiar_respuesta",
        lambda cliente, valor, pregunta, tipo, opciones, titulo="": limpia,
    )
    monkeypatch.setattr(orquestador, "ClienteOllama", lambda *a, **k: object())
    monkeypatch.setattr(
        "ct_autoapply.orquestador._escribir_respuesta",
        lambda _page, _turno, valor, _cfg: escritas.append((_turno.pregunta, valor)),
    )

    resultado = _responder_con_opciones(
        _PaginaTextoCambiante(),
        turno,
        None,
        PropuestaRespuesta("No", ("EXP-01",)),
        Config(),
    )

    assert resultado == (limpia, ORIGEN_USUARIO_MODELO)
    assert escritas == [(actual, limpia)]


def test_escribir_no_escribe_si_la_pregunta_cambio_realmente(monkeypatch):
    turno = Turno("¿Cuál es tu zona de residencia?", "texto")
    class _PaginaOtra(_PaginaFalsa):
        def __init__(self):
            super().__init__("¿Tenés disponibilidad para viajar?", tipo="texto")

    entradas = iter(["ESCRIBIR", "Río Tercero"])
    monkeypatch.setattr("builtins.input", lambda _mensaje: next(entradas))
    escritas = []
    monkeypatch.setattr(
        "ct_autoapply.orquestador._escribir_respuesta",
        lambda *args: escritas.append(args),
    )

    resultado = _responder_con_opciones(
        _PaginaOtra(),
        turno,
        None,
        PropuestaRespuesta("Río Tercero", ("DAT-02",)),
        Config(),
    )

    assert resultado is None
    assert escritas == []
