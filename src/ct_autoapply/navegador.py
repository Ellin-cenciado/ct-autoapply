from dataclasses import dataclass

from playwright.sync_api import Browser, BrowserContext, Page, Playwright

DOMINIO_LISTADO = "ar.computrabajo.com"
URL_HOME_CANDIDATO = "https://candidato.ar.computrabajo.com/candidate/home"
MARCA_LOGIN = "secure.computrabajo.com/Account/Login"


class SesionCaducada(RuntimeError):
    pass


class PestanaNoEncontrada(RuntimeError):
    pass


@dataclass
class Sesion:
    browser: Browser
    contexto: BrowserContext
    listado: Page


def conectar(playwright: Playwright, cdp_url: str) -> Sesion:
    browser = playwright.chromium.connect_over_cdp(cdp_url)
    if not browser.contexts:
        raise PestanaNoEncontrada("Chromium no tiene ningún contexto abierto")
    contexto = browser.contexts[0]
    for pagina in contexto.pages:
        if DOMINIO_LISTADO in pagina.url and MARCA_LOGIN not in pagina.url:
            return Sesion(browser, contexto, pagina)
    raise PestanaNoEncontrada(
        "No hay una pestaña del listado de Computrabajo abierta en Chromium"
    )


def verificar_sesion(sesion: Sesion) -> None:
    pagina = sesion.contexto.new_page()
    try:
        pagina.goto(URL_HOME_CANDIDATO, wait_until="domcontentloaded")
        if MARCA_LOGIN in pagina.url:
            raise SesionCaducada("La sesión de Computrabajo expiró; inicia sesión otra vez")
    finally:
        pagina.close()
