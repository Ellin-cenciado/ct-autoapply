from .config import Config
from .registro import ESTADOS_POSTULADA, Registro


class EnvioBloqueado(RuntimeError):
    pass


def verificar_tope_y_modo(cfg: Config, registro: Registro) -> None:
    """Comprueba modo real y tope diario, sin mirar el estado de la oferta."""
    if cfg.modo_simulacion:
        raise EnvioBloqueado("Modo simulación activo: no se envía nada")
    if registro.enviadas_hoy() >= cfg.max_postulaciones:
        raise EnvioBloqueado(f"Tope diario de {cfg.max_postulaciones} postulaciones alcanzado")


def permitir_envio(cfg: Config, registro: Registro, oi: str, aprobada: bool) -> None:
    if cfg.modo_simulacion:
        raise EnvioBloqueado("Modo simulación activo: no se envía nada")
    if not aprobada:
        raise EnvioBloqueado("La oferta no fue aprobada por el usuario")
    if registro.estado(oi) in ESTADOS_POSTULADA:
        raise EnvioBloqueado("La oferta ya figura como postulada en el registro")
    verificar_tope_y_modo(cfg, registro)
