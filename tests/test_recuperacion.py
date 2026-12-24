from pathlib import Path

import pytest
from playwright.sync_api import Error as PlaywrightError

from ct_autoapply import orquestador
from ct_autoapply.config import Config
from ct_autoapply.registro import Registro

OI = "DC51049913E0F50F61373E686DCF3405"
TITULO = "Soporte IT"


@pytest.fixture
def registro(tmp_path: Path):
    reg = Registro(tmp_path / "registro.sqlite")
    yield reg
    reg.cerrar()


class _RespuestaCarta:
    url = "https://candidato.ar.computrabajo.com/candidate/attachcoverletter"

    def __init__(self, success: bool = True):
        self.success = success

    def json(self):
        return {"Success": self.success, "Message": "ok"}


class _EsperaRespuesta:
    def __init__(self, respuesta):
        self.value = respuesta

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


class _PaginaCarta:
    def __init__(self, respuesta=None, respuesta_attach=None):
        self.respuesta = respuesta
        self.respuesta_attach = respuesta_attach or _RespuestaCarta(True)
        self.handlers = []
        self.escuchando = False
        self.pumps = 0

    def on(self, evento, callback):
        if evento == "response":
            self.handlers.append(callback)
            self.escuchando = True

    def remove_listener(self, evento, callback):
        if evento == "response" and callback in self.handlers:
            self.handlers.remove(callback)
            self.escuchando = False

    def wait_for_timeout(self, ms):
        self.pumps += 1
        if self.pumps == 1 and self.respuesta is not None:
            for handler in list(self.handlers):
                handler(self.respuesta)

    def expect_response(self, predicate, timeout):
        return _EsperaRespuesta(self.respuesta_attach)


class _CampoQueFalla:
    def wait_for(self, timeout=0):
        raise PlaywrightError("Timeout 30000ms exceeded")

    def input_value(self):
        raise AssertionError("no debería leerse el campo")


class _CampoOK:
    def wait_for(self, timeout=0):
        return None

    def input_value(self):
        return "Carta del sitio"


def test_recuperar_envio_manual_marca_confirmada_si_el_sitio_lo_tiene(registro, monkeypatch):
    monkeypatch.setattr(orquestador.verificacion, "confirmada", lambda obtener, oi: True)
    assert orquestador._recuperar_envio_manual(OI, TITULO, registro, lambda url: "") is True
    assert registro.estado(OI) == "confirmada"
    assert "envío manual" in registro.con.execute(
        "SELECT nota FROM postulaciones WHERE oi = ?", (OI,)
    ).fetchone()[0]


def test_recuperar_envio_manual_no_marca_si_no_esta_en_match(registro, monkeypatch):
    monkeypatch.setattr(orquestador.verificacion, "confirmada", lambda obtener, oi: False)
    assert orquestador._recuperar_envio_manual(OI, TITULO, registro, lambda url: "") is False
    assert registro.estado(OI) is None


def test_confirmar_envio_recupera_si_ya_se_envio_desde_el_navegador(registro, monkeypatch):
    monkeypatch.setattr(orquestador.verificacion, "confirmada", lambda obtener, oi: True)

    class _SinBoton:
        def count(self):
            return 0

    monkeypatch.setattr(orquestador.s, "boton_enviar_cv", lambda page: _SinBoton())

    orquestador._confirmar_envio(
        object(), OI, TITULO, object(), Config(modo_simulacion=False), registro, lambda url: ""
    )

    assert registro.estado(OI) == "confirmada"


def test_recuperar_carta_manual_marca_carta_adjunta_con_respuesta(registro):
    assert (
        orquestador._recuperar_carta_manual(
            [_RespuestaCarta()], OI, TITULO, registro, lambda url: ""
        )
        is True
    )
    assert registro.estado(OI) == "carta_adjunta"
    nota = registro.con.execute(
        "SELECT nota FROM postulaciones WHERE oi = ?", (OI,)
    ).fetchone()[0]
    assert "manualmente" in nota


def test_recuperar_carta_manual_sin_respuesta_pero_confirmada_no_falla(registro, monkeypatch):
    monkeypatch.setattr(orquestador.verificacion, "confirmada", lambda obtener, oi: True)
    registro.fijar(OI, TITULO, "confirmada", "Verificada en candidato/match")
    assert (
        orquestador._recuperar_carta_manual([], OI, TITULO, registro, lambda url: "") is True
    )
    assert registro.estado(OI) == "confirmada"
    nota = registro.con.execute(
        "SELECT nota FROM postulaciones WHERE oi = ?", (OI,)
    ).fetchone()[0]
    assert "sin carta adjuntada" in nota or "no adjuntada" in nota


def test_adjuntar_carta_envia_previa_aunque_la_postulacion_ya_este_confirmada(
    registro, monkeypatch
):
    registro.fijar(OI, TITULO, "confirmada", "Verificada en candidato/match")
    page = _PaginaCarta(respuesta=None, respuesta_attach=_RespuestaCarta(True))
    monkeypatch.setattr(orquestador, "_abrir_carta", lambda page: None)
    monkeypatch.setattr(orquestador.s, "textarea_carta", lambda page: _CampoOK())
    monkeypatch.setattr(orquestador.time, "sleep", lambda seconds: None)
    monkeypatch.setattr(orquestador, "_pedir", lambda mensaje: "PREVIA")
    monkeypatch.setattr(orquestador.verificacion, "confirmada", lambda obtener, oi: True)
    escritos = []
    monkeypatch.setattr(
        orquestador, "escribir", lambda campo, texto, cfg: escritos.append(texto)
    )
    clicks = []

    class _Boton:
        def click(self):
            clicks.append(True)

    monkeypatch.setattr(orquestador.s, "boton_enviar_carta_adjunta", lambda page: _Boton())

    orquestador._adjuntar_carta(
        page, OI, TITULO, "carta previa completa", Config(), registro, lambda url: ""
    )

    assert escritos == ["carta previa completa"]
    assert clicks == [True]
    assert registro.estado(OI) == "carta_adjunta"
    nota = registro.con.execute(
        "SELECT nota FROM postulaciones WHERE oi = ?", (OI,)
    ).fetchone()[0]
    assert nota == "Carta previa adjunta"


def test_recuperar_carta_manual_sin_respaldo_devuelve_false(registro, monkeypatch):
    monkeypatch.setattr(orquestador.verificacion, "confirmada", lambda obtener, oi: False)
    assert (
        orquestador._recuperar_carta_manual([], OI, TITULO, registro, lambda url: "") is False
    )


def test_adjuntar_carta_recupera_si_el_popup_se_cerro_por_envio_manual(registro, monkeypatch):
    registro.fijar(OI, TITULO, "confirmada", "Verificada en candidato/match")
    page = _PaginaCarta(_RespuestaCarta(True))
    monkeypatch.setattr(orquestador, "_abrir_carta", lambda page: None)
    monkeypatch.setattr(orquestador.s, "textarea_carta", lambda page: _CampoQueFalla())

    orquestador._adjuntar_carta(
        page, OI, TITULO, "carta previa", Config(), registro, lambda url: ""
    )

    assert registro.estado(OI) == "carta_adjunta"
    assert page.escuchando is False


def test_adjuntar_carta_recupera_si_el_usuario_envia_mientras_espera_input(
    registro, monkeypatch
):
    registro.fijar(OI, TITULO, "confirmada", "Verificada en candidato/match")
    page = _PaginaCarta(_RespuestaCarta(True))
    campo = _CampoOK()
    monkeypatch.setattr(orquestador, "_abrir_carta", lambda page: None)
    monkeypatch.setattr(orquestador.s, "textarea_carta", lambda page: campo)
    monkeypatch.setattr(orquestador.time, "sleep", lambda seconds: None)
    monkeypatch.setattr(orquestador, "_pedir", lambda mensaje: "PREVIA")

    def no_escribir(*args, **kwargs):
        raise AssertionError("no debería escribir la carta si ya se envió manualmente")

    monkeypatch.setattr(orquestador, "escribir", no_escribir)

    orquestador._adjuntar_carta(
        page, OI, TITULO, "carta previa", Config(), registro, lambda url: ""
    )

    assert registro.estado(OI) == "carta_adjunta"
    assert page.pumps >= 1
