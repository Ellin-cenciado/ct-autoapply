import re

from playwright.sync_api import Locator, Page

TEXTAREA = 'textarea[placeholder="Escribe tu respuesta aquí"]'

CONTENEDOR_SUGERENCIA = "[data-kq-answer-ia]"
TEXTO_SUGERENCIA = "[data-full-text]"
BOTON_SUGERENCIA = "[add-suggested-response]"

JS_SUGERENCIA = """
() => {
  const contenedores = Array.from(document.querySelectorAll('[data-kq-answer-ia]'))
    .filter(e => e.offsetParent !== null);
  const contenedor = contenedores[contenedores.length - 1];
  if (!contenedor) return null;
  const texto = contenedor.querySelector('[data-full-text]');
  const valor = texto ? (texto.getAttribute('data-full-text') || '').trim() : '';
  return valor || null;
}
"""

JS_PREGUNTAS = """
() => Array.from(document.querySelectorAll('label.fs18'))
  .filter(e => e.offsetParent !== null)
  .filter(e => !e.closest('[data-kq-answer-ia]'))
  .map(e => e.textContent.trim())
  .filter(t => t.length > 3)
"""

JS_GRUPOS_RADIO = """
() => {
  const grupos = {};
  const orden = [];
  document.querySelectorAll('input[type=radio]').forEach(i => {
    const etiqueta = i.closest('label') || i.parentElement;
    if (!etiqueta.offsetParent) return;
    if (!grupos[i.name]) { grupos[i.name] = {name: i.name, opciones: [], checked: false}; orden.push(i.name); }
    const texto = etiqueta.innerText.trim();
    grupos[i.name].opciones.push(texto);
    if (i.checked) grupos[i.name].checked = true;
  });
  return orden.map(n => grupos[n]);
}
"""

JS_CURRICULUMS = """
() => {
  const vistos = new Set();
  const salida = [];
  document.querySelectorAll('span, div, p, a, li, strong, b').forEach(e => {
    if (e.children.length || e.offsetParent === null) return;
    const t = e.textContent.trim();
    if (t.length > 120 || !/\\.pdf$/i.test(t)) return;
    if (vistos.has(t)) return;
    vistos.add(t);
    salida.push(t);
  });
  return salida.slice(0, 5);
}
"""

JS_TARJETAS = """
() => Array.from(document.querySelectorAll('[data-offers-grid-offer-item-container]')).map(e => ({
    oi: e.dataset.id,
    titulo: (e.querySelector('a.js-o-link')?.innerText || '').trim(),
    postulada: Array.from(e.querySelectorAll('[applied-offer-tag]')).some(t => t.offsetParent !== null),
}))
"""

JS_SIN_OVERLAY = (
    "() => !Array.from(document.querySelectorAll('[data-overlay]'))"
    ".some(e => e.offsetParent !== null)"
)

BLOQUE_MATCH = re.compile(r'data-match="([0-9A-F]{32})"')
OI_EN_AVISO = re.compile(r'data-shortcut-see-offer="[^"]*-([0-9A-F]{32})"')


def tarjeta_oferta(page: Page, oi: str) -> Locator:
    return page.locator(f'[data-offers-grid-offer-item-container][data-id="{oi}"]')


def contenedor_tarjetas(page: Page) -> Locator:
    return page.locator("[data-offers-grid-offer-item-container]")


def enlace_titulo(tarjeta: Locator) -> Locator:
    return tarjeta.locator("a.js-o-link")


def boton_postular_listado(page: Page, oi: str) -> Locator:
    return tarjeta_oferta(page, oi).locator(f'[data-href-offer-apply*="oi={oi}"]')


def detalle_oferta(page: Page) -> Locator:
    return page.locator("[data-offers-grid-detail-container]")


def panel_postularme(page: Page, oi: str) -> Locator:
    return page.locator(f'[data-offers-grid-detail-container] [data-href-offer-apply*="oi={oi}"]')


def descripcion_oferta(page: Page) -> Locator:
    return detalle_oferta(page).locator("[description-offer]").first


def boton_postularme(page: Page, oi: str) -> Locator:
    return detalle_oferta(page).locator(
        f'.box_buttons [data-apply-link][data-href-offer-apply*="oi={oi}"]'
    )


def indicador_postulado(page: Page) -> Locator:
    return detalle_oferta(page).locator("[offer-detail-applied]")


def bloque_preguntas(page: Page) -> Locator:
    return page.locator("[data-kq-answer-ia], [popup-offer-kq-container]")


def contenedor_sugerencia(page: Page) -> Locator:
    return page.locator(f"{CONTENEDOR_SUGERENCIA}:visible").last


def texto_sugerencia(page: Page) -> Locator:
    return contenedor_sugerencia(page).locator(TEXTO_SUGERENCIA).first


def boton_usar_sugerencia(page: Page) -> Locator:
    return contenedor_sugerencia(page).locator(BOTON_SUGERENCIA)


def campo_texto_pregunta(page: Page) -> Locator:
    return page.locator(TEXTAREA)


def radio_opcion(page: Page, nombre: str) -> Locator:
    return page.locator(f'label:has(input[name="{nombre}"])')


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


def boton_enviar_carta_adjunta(page: Page) -> Locator:
    return page.locator("a.b_primary:visible").filter(has_text="Enviar").last


def boton_enviar_cv(page: Page) -> Locator:
    return page.locator("a:visible, button:visible", has_text="Enviar mi CV").first


def boton_carta_previa(page: Page) -> Locator:
    return page.locator(
        "span:visible, div:visible, a:visible, button:visible",
        has_text="Carta de presentación con IA",
    ).last


def boton_carta_con_ia(page: Page) -> Locator:
    return page.locator(
        "span:visible, div:visible, a:visible, button:visible",
        has_text="Crea tu carta con IA",
    ).last
