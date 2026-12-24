from dataclasses import dataclass
from urllib.parse import urlparse

from playwright.sync_api import Browser, BrowserContext, Page, Playwright

DOMINIO_LISTADO = "ar.computrabajo.com"
DOMINIO_CANDIDATO = "candidato.ar.computrabajo.com"
RUTA_TEST = "/candidate/quiz/"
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


@dataclass
class SesionTest:
    browser: Browser
    contexto: BrowserContext
    pagina: Page


def _es_pestana_listado(url: str) -> bool:
    anfitrion = urlparse(url).hostname or ""
    return (
        anfitrion in (DOMINIO_LISTADO, f"www.{DOMINIO_LISTADO}")
        and MARCA_LOGIN not in url
    )


def es_pestana_test(url: str) -> bool:
    partes = urlparse(url)
    return (partes.hostname or "") == DOMINIO_CANDIDATO and partes.path.startswith(RUTA_TEST)


def _abrir_contexto(playwright: Playwright, cdp_url: str) -> tuple[Browser, BrowserContext]:
    browser = playwright.chromium.connect_over_cdp(cdp_url)
    if not browser.contexts:
        raise PestanaNoEncontrada("Chromium no tiene ningún contexto abierto")
    return browser, browser.contexts[0]


def conectar(playwright: Playwright, cdp_url: str) -> Sesion:
    browser, contexto = _abrir_contexto(playwright, cdp_url)
    for pagina in contexto.pages:
        if _es_pestana_listado(pagina.url):
            return Sesion(browser, contexto, pagina)
    raise PestanaNoEncontrada(
        "No hay una pestaña del listado de Computrabajo abierta en Chromium"
    )


def conectar_test(playwright: Playwright, cdp_url: str) -> SesionTest:
    browser, contexto = _abrir_contexto(playwright, cdp_url)
    for pagina in contexto.pages:
        if es_pestana_test(pagina.url):
            return SesionTest(browser, contexto, pagina)
    raise PestanaNoEncontrada(
        "No hay una pestaña del test de Computrabajo abierta en Chromium"
    )


def verificar_sesion(sesion: Sesion | SesionTest) -> None:
    pagina = sesion.contexto.new_page()
    try:
        pagina.goto(URL_HOME_CANDIDATO, wait_until="domcontentloaded")
        if MARCA_LOGIN in pagina.url:
            raise SesionCaducada("La sesión de Computrabajo expiró; inicia sesión otra vez")
    finally:
        pagina.close()
