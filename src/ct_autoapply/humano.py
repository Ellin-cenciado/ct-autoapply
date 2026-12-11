import random
import time

from playwright.sync_api import Locator, TimeoutError

from . import selectores as s
from .config import Config


def esperar_sin_overlay(page, timeout: int = 20000) -> bool:
    """Espera a que no haya overlay visible. Si no se va, avisa y devuelve False."""
    try:
        page.wait_for_function(s.JS_SIN_OVERLAY, timeout=timeout)
        return True
    except TimeoutError:
        print("  (aviso: quedó un overlay visible después de esperar)")
        return False


def pausa(cfg: Config, rango: tuple[float, float] | None = None) -> None:
    desde, hasta = rango or cfg.retardo_accion
    time.sleep(random.uniform(desde, hasta))


def escribir(campo: Locator, texto: str, cfg: Config) -> None:
    campo.click()
    campo.fill("")
    desde, hasta = cfg.retardo_tecla
    for caracter in texto:
        campo.press_sequentially(caracter)
        time.sleep(random.uniform(desde, hasta))
