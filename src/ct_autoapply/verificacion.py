import html as html_lib
import re
from dataclasses import dataclass
from typing import Callable

URL_MATCH = "https://candidato.ar.computrabajo.com/candidate/match/"
ESTADO_POSTULADO = "Postulado"

BLOQUE = re.compile(r'data-match="([0-9A-F]{32})"')
OI_EN_AVISO = re.compile(r'data-shortcut-see-offer="[^"]*-([0-9A-F]{32})"')
TITULO = re.compile(r"<h1[^>]*>(.*?)</h1>", re.S)
ESTADO = re.compile(r'<p class="fc_link[^"]*">(.*?)</p>', re.S)


@dataclass(frozen=True)
class Postulacion:
    match_id: str
    oi: str
    titulo: str
    estado: str


def url_pagina(numero: int) -> str:
    return URL_MATCH if numero <= 1 else f"{URL_MATCH}?p={numero}"


def parsear(html: str) -> list[Postulacion]:
    marcas = list(BLOQUE.finditer(html))
    resultado = []
    for indice, marca in enumerate(marcas):
        fin = marcas[indice + 1].start() if indice + 1 < len(marcas) else len(html)
        bloque = html[marca.start():fin]
        oi = OI_EN_AVISO.search(bloque)
        if not oi:
            continue
        titulo = TITULO.search(bloque)
        estado = ESTADO.search(bloque)
        resultado.append(
            Postulacion(
                match_id=marca.group(1),
                oi=oi.group(1),
                titulo=html_lib.unescape(titulo.group(1)).strip() if titulo else "",
                estado=html_lib.unescape(estado.group(1)).strip() if estado else "",
            )
        )
    return resultado


def buscar_postulacion(
    obtener: Callable[[str], str],
    oi: str,
    max_paginas: int = 5,
) -> Postulacion | None:
    for numero in range(1, max_paginas + 1):
        postulaciones = parsear(obtener(url_pagina(numero)))
        if not postulaciones:
            return None
        for postulacion in postulaciones:
            if postulacion.oi == oi:
                return postulacion
    return None


def confirmada(obtener: Callable[[str], str], oi: str, max_paginas: int = 5) -> bool:
    postulacion = buscar_postulacion(obtener, oi, max_paginas)
    return postulacion is not None and postulacion.estado == ESTADO_POSTULADO
