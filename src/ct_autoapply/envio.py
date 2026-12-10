from .config import Config
from .registro import ESTADOS_POSTULADA, Registro


class EnvioBloqueado(RuntimeError):
    pass


def permitir_envio(cfg: Config, registro: Registro, oi: str, aprobada: bool) -> None:
    if cfg.modo_simulacion:
        raise EnvioBloqueado("Modo simulación activo: no se envía nada")
    if not aprobada:
        raise EnvioBloqueado("La oferta no fue aprobada por el usuario")
    if registro.estado(oi) in ESTADOS_POSTULADA:
        raise EnvioBloqueado("La oferta ya figura como postulada en el registro")
    if registro.enviadas_hoy() >= cfg.max_postulaciones:
        raise EnvioBloqueado(f"Tope diario de {cfg.max_postulaciones} postulaciones alcanzado")
