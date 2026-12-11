from playwright.sync_api import TimeoutError

from ct_autoapply import humano


class TecladoFalso:
    def __init__(self):
        self.presionadas = []

    def press(self, tecla):
        self.presionadas.append(tecla)


class PaginaFalsa:
    def __init__(self):
        self.keyboard = TecladoFalso()

    def wait_for_function(self, *args, **kwargs):
        raise TimeoutError("sin overlay")


def test_timeout_de_overlay_no_presiona_escape():
    page = PaginaFalsa()

    assert humano.esperar_sin_overlay(page, timeout=1) is False
    assert page.keyboard.presionadas == []
