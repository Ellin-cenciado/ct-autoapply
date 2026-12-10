from playwright.sync_api import Locator, Page


def tarjeta_oferta(page: Page, oi: str) -> Locator:
    return page.locator(f'[data-offers-grid-offer-item-container][data-id="{oi}"]')


def boton_postular_listado(page: Page, oi: str) -> Locator:
    return tarjeta_oferta(page, oi).locator(f'[data-href-offer-apply*="oi={oi}"]')


def detalle_oferta(page: Page) -> Locator:
    return page.locator("[data-offers-grid-detail-container]")


def boton_postularme(page: Page, oi: str) -> Locator:
    return detalle_oferta(page).locator(
        f'.box_buttons [data-apply-link][data-href-offer-apply*="oi={oi}"]'
    )


def indicador_postulado(page: Page) -> Locator:
    return detalle_oferta(page).locator("[offer-detail-applied]")


def bloque_preguntas(page: Page) -> Locator:
    return page.locator("[data-kq-answer-ia], [popup-offer-kq-container]")


def campo_busqueda(page: Page) -> Locator:
    return page.locator('input[type="search"]').first


def campo_ubicacion(page: Page) -> Locator:
    return page.locator('input[type="search"]').nth(1)


def boton_buscar(page: Page) -> Locator:
    return page.get_by_role("button", name="Buscar empleos")


def textarea_carta(page: Page) -> Locator:
    return page.get_by_role("textbox", name="Introduce el cuerpo de la carta de presentación")


def boton_enviar_carta(page: Page) -> Locator:
    return page.get_by_role("button", name="Enviar", exact=True)


def boton_enviar_cv(page: Page) -> Locator:
    return page.locator("a:visible, button:visible", has_text="Enviar mi CV").first


def boton_carta_con_ia(page: Page) -> Locator:
    return page.locator("span, div, a, button", has_text="Crea tu carta con IA").last
