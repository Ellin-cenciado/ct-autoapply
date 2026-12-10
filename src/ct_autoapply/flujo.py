from dataclasses import dataclass
from typing import Callable

from playwright.sync_api import Page

from . import detalle
from . import selectores as s
from . import verificacion
from .config import Config
from .envio import permitir_envio
from .humano import esperar_sin_overlay, pausa
from .registro import ESTADOS_POSTULADA, Registro

TIPO_OK = 6
TIPO_YA_POSTULADO = 4
TIPO_OFERTA_CON_PREGUNTAS = 5
TIPO_SIN_SESION = 1
TIPO_FALTA_CV = 2
TIPO_FALTA_MAIL = 3


@dataclass(frozen=True)
class Resultado:
    estado: str
    nota: str


def interpretar(tipo: int | None) -> Resultado:
    if tipo == TIPO_OK:
        return Resultado("enviada", "Postulación registrada por el servidor")
    if tipo == TIPO_YA_POSTULADO:
        return Resultado("omitida", "El servidor indica que ya estaba postulada")
    if tipo == TIPO_OFERTA_CON_PREGUNTAS:
        return Resultado("revision", "Requiere preguntas filtro: detener antes de Enviar mi CV")
    if tipo == TIPO_SIN_SESION:
        return Resultado("fallida", "Sesión caducada: iniciar sesión otra vez")
    if tipo == TIPO_FALTA_CV:
        return Resultado("fallida", "Falta cargar un currículum en la cuenta")
    if tipo == TIPO_FALTA_MAIL:
        return Resultado("fallida", "Falta validar el correo en la cuenta")
    return Resultado("fallida", f"Respuesta no contemplada: type={tipo}")


def revisar(page: Page, oi: str, cfg: Config, registro: Registro) -> detalle.Detalle:
    oferta = detalle.abrir(page, oi, cfg)
    if oferta.postulada or registro.estado(oi) in ESTADOS_POSTULADA:
        registro.fijar(oi, oferta.titulo, "omitida", "Ya postulada")
    return oferta


def postular(
    page: Page,
    oi: str,
    titulo: str,
    cfg: Config,
    registro: Registro,
    aprobada: bool,
    obtener: Callable[[str], str],
) -> Resultado:
    permitir_envio(cfg, registro, oi, aprobada)
    esperar_sin_overlay(page)
    pausa(cfg)
    with page.expect_response(lambda r: "/candidate/apply/" in r.url, timeout=30000) as respuesta:
        s.boton_postularme(page, oi).click()
    tipo = respuesta.value.json().get("type")
    resultado = interpretar(tipo)
    registro.fijar(oi, titulo, resultado.estado, resultado.nota)
    if resultado.estado == "enviada" and verificacion.confirmada(obtener, oi):
        registro.fijar(oi, titulo, "confirmada", "Verificada en candidato/match")
        return Resultado("confirmada", "Verificada en candidato/match")
    return resultado
