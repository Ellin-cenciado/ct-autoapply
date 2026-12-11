from dataclasses import dataclass

from playwright.sync_api import Page

from . import selectores as s
from .config import Config
from .humano import esperar_sin_overlay, pausa


class DetalleNoCarga(RuntimeError):
    pass


@dataclass(frozen=True)
class Detalle:
    oi: str
    titulo: str
    descripcion: str
    postulada: bool
    tiene_boton_postularme: bool


def abrir(page: Page, oi: str, cfg: Config) -> Detalle:
    tarjeta = s.tarjeta_oferta(page, oi)
    enlace = s.enlace_titulo(tarjeta)
    titulo = enlace.inner_text().strip()
    esperar_sin_overlay(page)
    pausa(cfg)
    enlace.click()

    panel = s.panel_postularme(page, oi)
    try:
        panel.first.wait_for(state="attached", timeout=15000)
    except Exception as error:
        raise DetalleNoCarga(f"El panel de la oferta {oi} no cargó") from error

    descripcion = s.descripcion_oferta(page).inner_text().strip()
    return Detalle(
        oi=oi,
        titulo=titulo,
        descripcion=descripcion,
        postulada=s.indicador_postulado(page).evaluate_all(
            "els => els.some(e => e.offsetParent !== null)"
        ),
        tiene_boton_postularme=s.boton_postularme(page, oi).count() == 1,
    )
