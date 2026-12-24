from pathlib import Path

from ct_autoapply.config import Config
from ct_autoapply.kq import Turno, decidir
from ct_autoapply.perfil import Perfil
from ct_autoapply.registro import Registro

SI_NO = ("Sí", "No")


def _perfil() -> Perfil:
    ruta = Config().ruta_respuestas
    if not ruta.exists():
        ruta = Path(__file__).resolve().parents[1] / "data" / "respuestas.example.md"
    return Perfil(ruta)


def test_puesto_corto_quita_sufijos_de_la_oferta():
    from ct_autoapply.perfil import puesto_corto

    titulo = "Mesa de Ayuda Service Desk IT SSR / Córdoba / Inglés Bilingüe / Hibrido / L a V 09 a 18 hs"
    assert puesto_corto(titulo) == "Mesa de Ayuda Service Desk IT SSR"
    assert puesto_corto("Soporte IT Junior – Part Time") == "Soporte IT Junior"
    assert puesto_corto("Analista Técnico") == "Analista Técnico"


def test_carta_previa_reemplaza_puesto_y_firma():
    perfil = _perfil()
    carta = perfil.carta_previa("Mesa de Ayuda X")
    assert "puesto de Mesa de Ayuda X en Córdoba" in carta
    assert "{puesto}" not in carta
    assert "\\n" not in carta
    assert carta.rstrip().endswith("Javier Benitez")


def test_decidir_responde_si_coincide_y_no_requiere_revision():
    perfil = _perfil()
    turno = Turno("¿Contás con disponibilidad para trabajar de lunes a viernes de 16 a 00 hs?", "si_no", SI_NO)
    decision = decidir(perfil, turno)
    assert decision.responder and decision.valor == "Sí"


def test_decidir_pregunta_si_requiere_revision():
    perfil = _perfil()
    turno = Turno("¿Cuál es tu zona de residencia?", "texto")
    decision = decidir(perfil, turno)
    assert not decision.responder
    assert "revisar" in decision.motivo


def test_decidir_pregunta_si_no_hay_respuesta():
    perfil = _perfil()
    turno = Turno("¿Tenés experiencia con Kubernetes?", "si_no", SI_NO)
    assert not decidir(perfil, turno).responder


def test_decidir_pregunta_si_la_opcion_no_coincide():
    perfil = _perfil()
    turno = Turno("¿Contás con disponibilidad para trabajar de lunes a viernes de 16 a 00 hs?", "si_no", ("Tal vez", "Quizás"))
    assert not decidir(perfil, turno).responder


def test_pregunta_repetida_no_se_responde_otra_vez():
    from ct_autoapply.orquestador import pregunta_repetida

    turno = Turno("¿Tenés experiencia con Kubernetes?", "si_no", SI_NO)
    assert not pregunta_repetida(turno, set())
    assert pregunta_repetida(turno, {turno.pregunta})
    assert not pregunta_repetida(None, {turno.pregunta})


def test_anotar_conserva_el_estado(tmp_path):
    reg = Registro(tmp_path / "r.sqlite")
    try:
        reg.fijar("A", "Mesa de Ayuda", "confirmada", "Verificada en candidato/match")
        reg.anotar("A", "Sin carta adjunta")
        assert reg.estado("A") == "confirmada"
        nota = reg.con.execute("SELECT nota FROM postulaciones WHERE oi = 'A'").fetchone()[0]
        assert nota == "Sin carta adjunta"
    finally:
        reg.cerrar()


def test_omite_solo_lo_ya_decidido():
    from ct_autoapply.orquestador import omitir_por_estado

    assert omitir_por_estado("omitida")
    assert omitir_por_estado("enviada")
    assert omitir_por_estado("carta_adjunta")
    assert omitir_por_estado("confirmada")
    assert not omitir_por_estado("revision")
    assert not omitir_por_estado("fallida")
    assert not omitir_por_estado(None)


def test_detecta_postulacion_previa_con_mismo_titulo(tmp_path):
    reg = Registro(tmp_path / "r.sqlite")
    try:
        assert not reg.postulada_con_titulo("Mesa de Ayuda")
        reg.fijar("A", "Mesa de Ayuda", "confirmada")
        assert reg.postulada_con_titulo("Mesa de Ayuda")
        reg.fijar("B", "Otro puesto", "omitida")
        assert not reg.postulada_con_titulo("Otro puesto")
    finally:
        reg.cerrar()


def test_opcion_valida_ignora_tildes():
    from ct_autoapply.kq import opcion_valida

    assert opcion_valida("Si", ("Sí", "No")) == "Sí"
    assert opcion_valida("sí", ("Si", "No")) == "Si"
    assert opcion_valida("Tal vez", ("Sí", "No")) is None


def test_respuesta_no_posible_es_error_controlado():
    from ct_autoapply.kq import RespuestaNoPosible

    assert issubclass(RespuestaNoPosible, RuntimeError)


def test_ejecutar_recorre_todas_las_paginas(tmp_path, monkeypatch):
    from types import SimpleNamespace

    from ct_autoapply import listado, orquestador
    from ct_autoapply.config import Config

    respuestas = tmp_path / "respuestas.md"
    respuestas.write_text("## Preguntas filtro\n", encoding="utf-8")
    cfg = Config(
        modo_simulacion=True,
        ruta_respuestas=respuestas,
        ruta_registro=tmp_path / "reg.sqlite",
    )
    paginas = {
        1: [listado.OfertaResumen("A", "A", False), listado.OfertaResumen("B", "B", False)],
        2: [listado.OfertaResumen("C", "C", False)],
    }
    estado = {"pagina": 0}

    def falso_buscar(page, termino, cfg_arg, pagina=1):
        estado["pagina"] = pagina
        return paginas.get(pagina, [])

    monkeypatch.setattr(orquestador.listado, "buscar", falso_buscar)
    monkeypatch.setattr(orquestador.listado, "hay_siguiente", lambda page: estado["pagina"] < 2)
    monkeypatch.setattr(
        orquestador,
        "conectar",
        lambda p, url: SimpleNamespace(listado=object(), contexto=object()),
    )
    monkeypatch.setattr(orquestador, "verificar_sesion", lambda sesion: None)
    procesadas = []
    monkeypatch.setattr(
        orquestador,
        "procesar",
        lambda sesion, oi, cfg_arg, perfil, registro: procesadas.append(oi),
    )
    monkeypatch.setattr(orquestador, "pausa", lambda *args, **kwargs: None)

    class _FakeCM:
        def __enter__(self):
            return object()

        def __exit__(self, *args):
            return False

    monkeypatch.setattr("playwright.sync_api.sync_playwright", lambda: _FakeCM())

    orquestador.ejecutar(["IT"], cfg)

    assert procesadas == ["A", "B", "C"]
