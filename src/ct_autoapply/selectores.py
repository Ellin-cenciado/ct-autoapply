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

JS_PREGUNTA_ACTUAL = """
() => {
  const visible = e => !!(e && e.offsetParent !== null);
  const textoLabel = e => {
    const completo = e.getAttribute('data-kq-question-text');
    if (completo && completo.trim().length > 3) return completo.trim();
    return (e.textContent || '').trim();
  };
  const esPregunta = e => {
    if (!e || e.tagName !== 'LABEL' || !e.classList.contains('fs18')) return false;
    if (!visible(e)) return false;
    if (e.closest('[data-kq-answer-ia]')) return false;
    if (e.querySelector('input[type=radio], input[type=checkbox]')) return false;
    return textoLabel(e).length > 3;
  };
  const labelsVisibles = () => Array.from(document.querySelectorAll('label.fs18'))
    .filter(esPregunta)
    .map(textoLabel);
  const etiquetaAsociada = control => {
    let nodo = control.parentElement;
    while (nodo && nodo !== document.body) {
      const textos = Array.from(new Set(
        Array.from(nodo.querySelectorAll('label.fs18'))
          .filter(esPregunta)
          .map(textoLabel)
      ));
      if (textos.length === 1) return textos[0];
      if (textos.length > 1) return null;
      nodo = nodo.parentElement;
    }
    return null;
  };
  const ultimaVisible = () => {
    const todos = labelsVisibles();
    return todos.length ? todos[todos.length - 1] : null;
  };

  const grupos = {};
  const orden = [];
  document.querySelectorAll('input[type=radio]').forEach(i => {
    const etiqueta = i.closest('label') || i.parentElement;
    if (!etiqueta || !etiqueta.offsetParent) return;
    if (!grupos[i.name]) { grupos[i.name] = {name: i.name, opciones: [], checked: false}; orden.push(i.name); }
    const texto = etiqueta.innerText.trim();
    grupos[i.name].opciones.push(texto);
    if (i.checked) grupos[i.name].checked = true;
  });
  const pendientes = orden.map(n => grupos[n]).filter(g => !g.checked);
  if (pendientes.length) {
    const grupo = pendientes[0];
    let control = null;
    document.querySelectorAll('input[type=radio]').forEach(i => {
      if (control !== null || i.name !== grupo.name) return;
      const etiqueta = i.closest('label') || i.parentElement;
      if (etiqueta && etiqueta.offsetParent) control = i;
    });
    const texto = (control && etiquetaAsociada(control)) || ultimaVisible();
    if (!texto) return null;
    return {pregunta: texto, tipo: 'si_no', opciones: grupo.opciones};
  }

  const campos = Array.from(document.querySelectorAll('textarea[placeholder="Escribe tu respuesta aquí"]'))
    .filter(e => visible(e) && !e.disabled);
  if (campos.length) {
    const texto = etiquetaAsociada(campos[0]) || ultimaVisible();
    if (!texto) return null;
    return {pregunta: texto, tipo: 'texto', opciones: []};
  }
  return null;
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

JS_HAY_SIGUIENTE = """
() => Array.from(document.querySelectorAll('[title="Siguiente"]')).some(e => {
  if (!e.offsetParent) return false;
  if (e.classList.contains('disabled')) return false;
  return !!(e.getAttribute('data-path') || e.getAttribute('href'));
})
"""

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


# --- Tests de Computrabajo (/candidate/quiz/) ---

JS_TEST_ESTADO = """
() => {
  const texto = document.body ? document.body.innerText : '';
  if (document.getElementById('LevelForm')) return 'en_curso';
  if (/Has completado correctamente|¡Felicidades!/i.test(texto)) return 'finalizado';
  if (/Empezar ahora/i.test(texto)) return 'inicio';
  return 'desconocido';
}
"""

JS_LEER_TEST = """
() => {
  const norm = s => (s || '')
    .replace(/\\u00a0/g, ' ')
    .replace(/[ \\t]+/g, ' ')
    .replace(/\\s*\\n\\s*/g, '\\n')
    .trim();
  const textoPagina = document.body ? document.body.innerText : '';
  let estado = 'desconocido';
  if (document.getElementById('LevelForm')) estado = 'en_curso';
  else if (/Has completado correctamente|¡Felicidades!/i.test(textoPagina)) estado = 'finalizado';
  else if (/Empezar ahora/i.test(textoPagina)) estado = 'inicio';

  const cont = document.querySelector('.w_70') || document.body;
  const grupos = Array.from(cont.querySelectorAll('[data-item-answer]')).map((g, i) => {
    const padre = g.closest('.field_radio, .field_checkbox, .field_textarea, .field') || g.parentElement;
    const titulo = padre ? padre.querySelector('label.fs16') : null;
    const opciones = Array.from(g.querySelectorAll('input[type=radio], input[type=checkbox]')).map(inp => {
      const lab = inp.closest('label');
      return {
        texto: norm(lab ? lab.innerText : ''),
        valor: inp.value,
        nombre: inp.name,
        tipo: inp.type
      };
    });
    return {
      indice: i,
      tipo: parseInt(g.getAttribute('data-item-answer'), 10) || 0,
      enunciado: titulo ? norm(titulo.innerText) : '',
      opciones: opciones,
      texto: !!g.querySelector('textarea, input[type=text]')
    };
  });

  const audios = [];
  document.querySelectorAll('audio').forEach(a => {
    [a.currentSrc, a.src].forEach(u => {
      if (u && /^https?:/i.test(u)) audios.push(u);
    });
    a.querySelectorAll('source').forEach(src => {
      if (src.src && /^https?:/i.test(src.src)) audios.push(src.src);
    });
  });

  const partes = [];
  Array.from(cont.children).forEach(hijo => {
    if (hijo.matches('script, style, input, button, .field_radio, .field_checkbox, .field_textarea')) return;
    if (hijo.querySelector && hijo.querySelector('[data-item-answer]')) return;
    const t = norm(hijo.innerText);
    if (t) partes.push(t);
  });
  let contexto = partes.join('\\n');
  if (!contexto) {
    const copia = cont.cloneNode(true);
    copia.querySelectorAll('.field_radio, .field_checkbox, .field_textarea, input, button, textarea, script, style, audio')
      .forEach(e => e.remove());
    contexto = norm(copia.innerText);
  }

  const progresoEl = document.querySelector('.progress_bar');
  const minTimer = document.getElementById('minTimer');
  const secTimer = document.getElementById('secTimer');
  return {
    estado: estado,
    titulo: norm((document.querySelector('h1') || {}).innerText || ''),
    contexto: contexto,
    grupos: grupos,
    audios: Array.from(new Set(audios)),
    progreso: progresoEl && progresoEl.previousElementSibling
      ? norm(progresoEl.previousElementSibling.textContent)
      : '',
    tiempo: minTimer ? ((minTimer.textContent || '') + ':' + ((secTimer || {}).textContent || '')) : '',
    cuerpo: norm(textoPagina).slice(0, 4000)
  };
}
"""

JS_TEST_FALTANTES = """
() => {
  const cont = document.querySelector('.w_70') || document.body;
  const faltan = [];
  Array.from(cont.querySelectorAll('[data-item-answer]')).forEach((g, i) => {
    const marcables = Array.from(g.querySelectorAll('input[type=radio], input[type=checkbox]'));
    if (marcables.length) {
      if (!marcables.some(r => r.checked)) faltan.push(i);
      return;
    }
    const campo = g.querySelector('textarea, input[type=text]');
    if (!campo || !campo.value.trim()) faltan.push(i);
  });
  return faltan;
}
"""

JS_AUDIO_A_WAV = """
async (b64) => {
  const bin = atob(b64);
  const bytes = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
  const ctx = new OfflineAudioContext(1, 16000, 16000);
  const buf = await ctx.decodeAudioData(bytes.buffer);
  const rate = 16000;
  const octx = new OfflineAudioContext(1, Math.max(1, Math.ceil(buf.duration * rate)), rate);
  const src = octx.createBufferSource();
  src.buffer = buf;
  src.connect(octx.destination);
  src.start(0);
  const rendered = await octx.startRendering();
  const ch = rendered.getChannelData(0);
  const n = ch.length;
  const wav = new ArrayBuffer(44 + n * 2);
  const dv = new DataView(wav);
  const w = (o, s) => { for (let i = 0; i < s.length; i++) dv.setUint8(o + i, s.charCodeAt(i)); };
  w(0, 'RIFF'); dv.setUint32(4, 36 + n * 2, true); w(8, 'WAVE'); w(12, 'fmt ');
  dv.setUint32(16, 16, true); dv.setUint16(20, 1, true); dv.setUint16(22, 1, true);
  dv.setUint32(24, rate, true); dv.setUint32(28, rate * 2, true); dv.setUint16(32, 2, true); dv.setUint16(34, 16, true);
  w(36, 'data'); dv.setUint32(40, n * 2, true);
  for (let i = 0; i < n; i++) {
    const s = Math.max(-1, Math.min(1, ch[i]));
    dv.setInt16(44 + i * 2, s < 0 ? s * 32768 : s * 32767, true);
  }
  const u8 = new Uint8Array(wav);
  let str = '';
  for (let i = 0; i < u8.length; i += 0x8000) str += String.fromCharCode.apply(null, u8.subarray(i, i + 0x8000));
  return btoa(str);
}
"""


def boton_empezar_test(page: Page) -> Locator:
    return page.locator(
        'a:visible:has-text("Empezar ahora"), '
        'button:visible:has-text("Empezar ahora"), '
        'input[type="button"][value*="Empezar"], '
        'input[type="submit"][value*="Empezar"]'
    ).first


def boton_siguiente_test(page: Page) -> Locator:
    return page.locator(
        '#btnNext, input[type="button"][value="Siguiente"], '
        'input[type="submit"][value="Siguiente"], button:has-text("Siguiente")'
    ).first


def contenedor_test(page: Page) -> Locator:
    cont = page.locator(".w_70")
    return cont.first if cont.count() else page.locator("body").first


def grupo_test(page: Page, indice: int) -> Locator:
    return contenedor_test(page).locator("[data-item-answer]").nth(indice)


def opcion_test(page: Page, nombre: str, valor: str) -> Locator:
    return page.locator(f'input[name="{nombre}"][value="{valor}"]')
