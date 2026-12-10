from pathlib import Path

from ct_autoapply import verificacion

FIXTURE = (Path(__file__).parent / "fixtures" / "match_listado.html").read_text(encoding="utf-8")
OI_NUESTRA = "9B421414CB492F4A61373E686DCF3405"
OI_OTRA = "8584F56D0517E15C61373E686DCF3405"


def test_parsea_postulaciones_con_oi_titulo_y_estado():
    items = verificacion.parsear(FIXTURE)
    assert [i.oi for i in items] == [OI_NUESTRA, OI_OTRA]
    assert items[0].titulo.startswith("Mesa de Ayuda Service Desk IT SSR")
    assert all(i.estado == "Postulado" for i in items)


def test_confirmada_si_la_oferta_figura_postulada():
    paginas = {verificacion.url_pagina(1): FIXTURE}
    assert verificacion.confirmada(lambda url: paginas.get(url, ""), OI_NUESTRA)


def test_no_confirmada_si_la_oferta_no_aparece():
    paginas = {verificacion.url_pagina(1): FIXTURE}
    assert not verificacion.confirmada(lambda url: paginas.get(url, ""), "0" * 32)


def test_encuentra_la_oferta_en_una_pagina_siguiente():
    sin_nuestra = FIXTURE.replace(OI_NUESTRA, "F" * 32)
    paginas = {
        verificacion.url_pagina(1): sin_nuestra,
        verificacion.url_pagina(2): FIXTURE,
    }
    encontrada = verificacion.buscar_postulacion(lambda url: paginas.get(url, ""), OI_NUESTRA, max_paginas=3)
    assert encontrada is not None
    assert encontrada.oi == OI_NUESTRA


def test_se_detiene_en_pagina_vacia():
    llamadas = []

    def obtener(url):
        llamadas.append(url)
        return "<div match-div-offers=\"\"></div>"

    assert verificacion.buscar_postulacion(obtener, OI_NUESTRA, max_paginas=5) is None
    assert llamadas == [verificacion.url_pagina(1)]
