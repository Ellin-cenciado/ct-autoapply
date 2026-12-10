import pytest

from ct_autoapply.config import Config
from ct_autoapply.envio import EnvioBloqueado, permitir_envio
from ct_autoapply.perfil import Perfil
from ct_autoapply.plan import Pregunta, planificar
from ct_autoapply.registro import Registro
from ct_autoapply.revision import enmascarar, resumen

SI_NO = ("Sí", "No")


@pytest.fixture
def perfil():
    return Perfil(Config().ruta_respuestas)


def test_planifica_respuestas_si_no_con_la_opcion_exacta(perfil):
    preguntas = [
        Pregunta("¿Contás con disponibilidad para trabajar de lunes a viernes de 16 a 00 hs?", "si_no", SI_NO),
        Pregunta("¿Contás con experiencia en el rubro de telefonía móvil? Por Ejemplo Claro", "si_no", ("Si", "No")),
    ]
    plan = planificar(perfil, preguntas)
    assert [r.valor for r in plan.respuestas] == ["Sí", "No"]
    assert plan.pendientes == ()


def test_pregunta_sin_entrada_queda_pendiente(perfil):
    desconocida = Pregunta("¿Tenés experiencia con Kubernetes?", "si_no", SI_NO)
    plan = planificar(perfil, [desconocida])
    assert plan.respuestas == ()
    assert plan.pendientes == (desconocida,)


def test_respuesta_que_no_coincide_con_opciones_queda_pendiente(perfil):
    solo_otra = Pregunta("¿Contás con disponibilidad para trabajar de lunes a viernes de 16 a 00 hs?", "si_no", ("Tal vez",))
    plan = planificar(perfil, [solo_otra])
    assert plan.respuestas == ()
    assert plan.pendientes == (solo_otra,)


def test_respuestas_que_cambian_se_marcan_para_revisar(perfil):
    zona = Pregunta("¿Cuál es tu zona de residencia?", "texto")
    plan = planificar(perfil, [zona])
    assert plan.respuestas[0].revisar is True
    assert plan.respuestas[0].valor == "Río Tercero, Córdoba"


def test_resumen_muestra_pendientes_y_marca_revision(perfil):
    zona = Pregunta("¿Cuál es tu zona de residencia?", "texto")
    desconocida = Pregunta("¿Tenés experiencia con Kubernetes?", "si_no", SI_NO)
    texto = resumen("Mesa de Ayuda", "9B42", planificar(perfil, [zona, desconocida]), "Carta")
    assert "(revisar)" in texto
    assert "requiere tu decisión" in texto
    assert "Kubernetes" in texto


def test_enmascarar_oculta_datos_sensibles():
    assert enmascarar("Río Tercero y $400.000", ["Río Tercero", "$400.000"]) == "••• y •••"


@pytest.fixture
def registro(tmp_path):
    reg = Registro(tmp_path / "reg.sqlite")
    yield reg
    reg.cerrar()


def test_simulacion_bloquea_cualquier_envio(registro):
    cfg = Config(modo_simulacion=True)
    with pytest.raises(EnvioBloqueado, match="simulación"):
        permitir_envio(cfg, registro, "X", aprobada=True)


def test_envio_requiere_aprobacion(registro):
    cfg = Config(modo_simulacion=False)
    assert not cfg.modo_simulacion
    with pytest.raises(EnvioBloqueado, match="aprobada"):
        permitir_envio(cfg, registro, "X", aprobada=False)


def test_no_reenvia_una_oferta_ya_postulada(registro):
    cfg = Config(modo_simulacion=False)
    registro.fijar("X", "Oferta", "confirmada")
    with pytest.raises(EnvioBloqueado, match="ya figura"):
        permitir_envio(cfg, registro, "X", aprobada=True)


def test_respeta_el_tope_diario(registro):
    cfg = Config(modo_simulacion=False, max_postulaciones=2)
    registro.fijar("A", "A", "enviada")
    registro.fijar("B", "B", "carta_adjunta")
    with pytest.raises(EnvioBloqueado, match="Tope"):
        permitir_envio(cfg, registro, "C", aprobada=True)


def test_permite_envio_aprobado_dentro_del_tope(registro):
    cfg = Config(modo_simulacion=False, max_postulaciones=3)
    registro.fijar("A", "A", "enviada")
    permitir_envio(cfg, registro, "B", aprobada=True)


def test_estado_invalido_se_rechaza(registro):
    with pytest.raises(ValueError):
        registro.fijar("A", "A", "inventado")


def test_el_tope_cuenta_la_fecha_de_envio_no_la_ultima_actualizacion(registro):
    registro.fijar("A", "A", "enviada")
    registro.con.execute(
        "UPDATE postulaciones SET postulada_en = '2020-01-01T00:00:00+00:00' WHERE oi = 'A'"
    )
    registro.con.commit()

    assert registro.enviadas_hoy() == 0

    registro.fijar("A", "A", "carta_adjunta")
    assert registro.enviadas_hoy() == 0
    assert registro.estado("A") == "carta_adjunta"


def test_una_oferta_en_revision_no_consume_cupo(registro):
    registro.fijar("A", "A", "revision", "preguntas pendientes")

    assert registro.enviadas_hoy() == 0


def test_migra_una_base_sin_columna_postulada_en(tmp_path):
    import sqlite3

    ruta = tmp_path / "vieja.sqlite"
    con = sqlite3.connect(ruta)
    con.execute(
        "CREATE TABLE postulaciones (oi TEXT PRIMARY KEY, titulo TEXT, estado TEXT NOT NULL, "
        "actualizado TEXT NOT NULL, nota TEXT)"
    )
    con.execute("INSERT INTO postulaciones VALUES ('A', 'A', 'enviada', '2020-01-01T00:00:00+00:00', '')")
    con.commit()
    con.close()

    registro = Registro(ruta)
    try:
        assert registro.enviadas_hoy() == 0
        assert registro.estado("A") == "enviada"
    finally:
        registro.cerrar()


def test_simulacion_no_consume_el_tope(tmp_path):
    from ct_autoapply.orquestador import cupo_restante

    registro = Registro(tmp_path / "reg.sqlite")
    try:
        for i in range(3):
            registro.fijar(f"O{i}", "Oferta", "carta_adjunta")

        real = Config(modo_simulacion=False, max_postulaciones=3)
        simulacion = Config(modo_simulacion=True, max_postulaciones=3)

        assert cupo_restante(real, registro) == 0
        assert cupo_restante(simulacion, registro) == 3
    finally:
        registro.cerrar()
