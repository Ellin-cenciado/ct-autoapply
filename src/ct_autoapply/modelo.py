import json
import re
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from .perfil import normalizar


class ErrorModelo(RuntimeError):
    """Error al comunicarse con el modelo o al interpretar su respuesta."""


MAX_CONTEXTO_MODELO = 16384


class ClienteOllama:
    def __init__(
        self,
        url: str,
        modelo: str,
        timeout: float = 240.0,
        abrir: Callable[..., object] | None = None,
        num_ctx: int = MAX_CONTEXTO_MODELO,
    ):
        self.url = url.rstrip("/")
        self.modelo = modelo
        self.timeout = timeout
        self._abrir = abrir or urllib.request.urlopen
        self.num_ctx = num_ctx

    def generar(self, prompt: str, num_predict: int = 1200) -> str:
        payload = {
            "model": self.modelo,
            "prompt": prompt,
            "stream": False,
            "think": False,
            "options": {
                "temperature": 0,
                "num_predict": num_predict,
                "num_ctx": self.num_ctx,
            },
        }
        peticion = urllib.request.Request(
            f"{self.url}/api/generate",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            respuesta = self._abrir(peticion, timeout=self.timeout)
        except urllib.error.HTTPError as exc:
            detalle = ""
            try:
                bruto = exc.read().decode("utf-8", "replace")
                datos = json.loads(bruto)
                if isinstance(datos, dict):
                    detalle = str(datos.get("error") or "")
                if not detalle:
                    detalle = bruto[:300]
            except Exception:
                detalle = ""
            raise ErrorModelo(
                f"Ollama rechazó la solicitud ({exc.code}): {detalle or exc.reason}"
            ) from exc
        except (urllib.error.URLError, OSError) as exc:
            raise ErrorModelo(
                f"No se pudo conectar con Ollama en {self.url}: {exc}"
            ) from exc

        try:
            datos = respuesta.read()
        except OSError as exc:
            raise ErrorModelo(f"Error al leer la respuesta de Ollama: {exc}") from exc
        finally:
            cerrar = getattr(respuesta, "close", None)
            if callable(cerrar):
                cerrar()

        try:
            cuerpo = json.loads(datos.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ErrorModelo("Ollama devolvió una respuesta que no es JSON válido") from exc

        if not isinstance(cuerpo, dict):
            raise ErrorModelo("Ollama devolvió un JSON con formato inesperado")
        if "error" in cuerpo:
            raise ErrorModelo(f"Ollama devolvió un error: {cuerpo['error']}")

        texto = cuerpo.get("response")
        if not isinstance(texto, str) or not texto.strip():
            raise ErrorModelo("Ollama devolvió una respuesta vacía")
        return texto


_SECCION_CURRICULUMS = re.compile(r"^##\s+Curr[ií]culums\s*$", re.IGNORECASE)
_ID_HECHO = re.compile(r"\*\*([A-Z]{2,4}-\d{2})\*\*")


def sin_curriculums(texto: str) -> str:
    """Quita la sección de currículums: sus nombres de archivo no son hechos citables."""
    salida: list[str] = []
    omitir = False
    for linea in texto.splitlines():
        if linea.startswith("## "):
            omitir = bool(_SECCION_CURRICULUMS.match(linea))
        if not omitir:
            salida.append(linea)
    return "\n".join(salida)


def ids_del_perfil(perfil_hechos: str) -> set[str]:
    return set(_ID_HECHO.findall(perfil_hechos))


def _recortar_descripcion(descripcion: str, limite: int = 8000) -> str:
    limpia = (descripcion or "").strip()
    if len(limpia) <= limite:
        return limpia
    return limpia[:limite].rstrip() + "\n[...descripción recortada...]"


def construir_prompt(
    descripcion_oferta: str,
    titulo: str,
    rol: str | None,
    perfil_hechos: str,
    reglas: str,
    respuestas: str,
    carta_plantilla: str = "",
) -> str:
    descripcion_oferta = _recortar_descripcion(descripcion_oferta)
    rol_texto = rol or "sin clasificar (fuera de soporte/desarrollo; usá todos los hechos disponibles)"
    plantilla = (carta_plantilla or "").strip() or "(sin plantilla)"
    return f"""Redactá UNA carta de presentación en español, formal y breve (3 a 4 párrafos), para el puesto "{titulo}".
El rol de la postulación es: {rol_texto}.

Reglas obligatorias:
- Usá la CARTA PLANTILLA como base y adaptala a esta oferta: reordená y destacá la experiencia, habilidades y motivaciones más relevantes según la DESCRIPCIÓN DE LA OFERTA. No la copies literalmente si conviene ajustarla al puesto.
- La carta debe ser específica para esta oferta: mencioná el puesto y conectá lo que pide la descripción con la experiencia real del candidato.
- Si el puesto no es de soporte ni desarrollo (por ejemplo ventas, atención al público, logística), destacá habilidades transferibles respaldadas por el perfil (atención al usuario, comunicación, responsabilidad, inglés, formación técnica) sin inventar experiencia en el rubro.
- Solo podés afirmar hechos que aparezcan en los HECHOS DEL PERFIL, en las RESPUESTAS DEL USUARIO o en la CARTA PLANTILLA.
- Citá en la lista "ids" los identificadores de los hechos del perfil que hayas usado.
- Prohibido inventar empresas, títulos, fechas, números, tecnologías o niveles que no estén en esas fuentes.
- Prohibido mencionar "Desarrollador web".
- Prohibido decir que no tenés formación específica.
- Los horarios y datos de la oferta se toman de la DESCRIPCIÓN DE LA OFERTA, no del perfil.
- En "ids" van SOLO los códigos de los hechos del perfil con su formato (por ejemplo EXP-01, DEV-02, SOP-01, DAT-02). Nunca nombres de archivo ni títulos de CV.
- La carta debe tener entre 700 y 2000 caracteres.
- La carta termina exactamente con dos líneas: "Atentamente," y "Javier Benitez".

CARTA PLANTILLA (base a adaptar):
{plantilla}

REGLAS DEL PERFIL:
{reglas}

HECHOS DEL PERFIL:
{perfil_hechos}

IDs DISPONIBLES (elegí al menos uno para "ids"): {", ".join(sorted(ids_del_perfil(perfil_hechos)))}

RESPUESTAS DEL USUARIO:
{sin_curriculums(respuestas)}

DESCRIPCIÓN DE LA OFERTA:
{descripcion_oferta}

Respondé SOLO con un objeto JSON válido, sin texto fuera del JSON, con exactamente estas claves:
{{"carta": "texto de la carta", "ids": ["EXP-01"]}}
"""


FIRMA = "Atentamente,\nJavier Benitez"


def con_firma(carta: str) -> str:
    """Agrega la firma si falta. La firma es plantilla, no un hecho que deba generar el modelo."""
    limpia = carta.rstrip()
    if limpia.endswith("Javier Benitez"):
        return limpia
    return f"{limpia}\n\n{FIRMA}"


@dataclass(frozen=True)
class Propuesta:
    carta: str
    ids: tuple[str, ...]


def parsear_propuesta(texto: str) -> Propuesta:
    if not isinstance(texto, str):
        raise ErrorModelo("La respuesta del modelo no es texto")

    decodificador = json.JSONDecoder()
    objeto = None
    for inicio in (i for i, c in enumerate(texto) if c == "{"):
        try:
            objeto, _ = decodificador.raw_decode(texto[inicio:])
        except json.JSONDecodeError:
            continue
        if isinstance(objeto, dict):
            break
        objeto = None

    if not isinstance(objeto, dict):
        raise ErrorModelo("No se encontró un objeto JSON en la respuesta del modelo")

    carta = objeto.get("carta")
    ids = objeto.get("ids")
    if not isinstance(carta, str) or not carta.strip():
        raise ErrorModelo('El JSON no contiene una "carta" de texto no vacía')
    if not isinstance(ids, list) or not all(isinstance(i, str) for i in ids):
        raise ErrorModelo('El JSON no contiene "ids" como lista de strings')

    return Propuesta(carta=carta, ids=tuple(ids))


def proponer_carta(
    cliente: ClienteOllama,
    descripcion_oferta: str,
    titulo: str,
    rol: str | None,
    perfil_hechos: str,
    reglas: str,
    respuestas: str,
    carta_plantilla: str = "",
) -> Propuesta:
    prompt = construir_prompt(
        descripcion_oferta,
        titulo,
        rol,
        perfil_hechos,
        reglas,
        respuestas,
        carta_plantilla,
    )
    texto = cliente.generar(prompt)
    try:
        propuesta = parsear_propuesta(texto)
    except ErrorModelo:
        texto = cliente.generar(prompt)
        propuesta = parsear_propuesta(texto)

    validos = ids_del_perfil(perfil_hechos)
    ids = tuple(i for i in propuesta.ids if i in validos)
    if not ids and validos:
        correccion = (
            f"{prompt}\n\nATENCIÓN: tu respuesta anterior no citó IDs válidos. "
            f"Los únicos IDs permitidos son: {', '.join(sorted(validos))}. "
            'Respondé otra vez SOLO el JSON, con al menos un ID de esa lista.'
        )
        try:
            propuesta = parsear_propuesta(cliente.generar(correccion))
        except ErrorModelo:
            return Propuesta(carta=con_firma(propuesta.carta), ids=())
        ids = tuple(i for i in propuesta.ids if i in validos)
    return Propuesta(carta=con_firma(propuesta.carta), ids=ids)


MAX_RESPUESTA_TEXTO = 500


@dataclass(frozen=True)
class PropuestaRespuesta:
    respuesta: str
    ids: tuple[str, ...]


def _extraer_objeto_json(texto: str) -> dict:
    if not isinstance(texto, str):
        raise ErrorModelo("La respuesta del modelo no es texto")
    decodificador = json.JSONDecoder()
    for inicio in (i for i, c in enumerate(texto) if c == "{"):
        try:
            objeto, _ = decodificador.raw_decode(texto[inicio:])
        except json.JSONDecodeError:
            continue
        if isinstance(objeto, dict):
            return objeto
    raise ErrorModelo("No se encontró un objeto JSON en la respuesta del modelo")


def parsear_propuesta_respuesta(texto: str) -> PropuestaRespuesta:
    objeto = _extraer_objeto_json(texto)
    respuesta = objeto.get("respuesta")
    ids = objeto.get("ids")
    if not isinstance(respuesta, str):
        raise ErrorModelo('El JSON no contiene "respuesta" como texto')
    if not isinstance(ids, list) or not all(isinstance(i, str) for i in ids):
        raise ErrorModelo('El JSON no contiene "ids" como lista de strings')
    return PropuestaRespuesta(respuesta=respuesta, ids=tuple(ids))


def _validar_propuesta_respuesta(
    propuesta: PropuestaRespuesta,
    tipo: str,
    opciones: tuple[str, ...],
    ids_validos: set[str],
    fuentes: str,
) -> PropuestaRespuesta | None:
    ids = tuple(dict.fromkeys(i for i in propuesta.ids if i in ids_validos))
    respuesta = propuesta.respuesta.strip()
    if not respuesta or not ids:
        return None
    if tipo == "si_no":
        buscado = normalizar(respuesta)
        opcion = next((o for o in opciones if normalizar(o) == buscado), None)
        if opcion is None:
            return None
        respuesta = opcion
    elif len(respuesta) > MAX_RESPUESTA_TEXTO:
        return None

    numeros_fuente = set(re.findall(r"\d+", fuentes))
    if any(n not in numeros_fuente for n in re.findall(r"\d+", respuesta)):
        return None
    return PropuestaRespuesta(respuesta=respuesta, ids=ids)


def construir_prompt_respuesta(
    pregunta: str,
    tipo: str,
    opciones: tuple[str, ...],
    titulo: str,
    descripcion_oferta: str,
    rol: str | None,
    perfil_hechos: str,
    respuestas: str,
) -> str:
    opciones_texto = ", ".join(f'"{o}"' for o in opciones) if opciones else "ninguna"
    rol_texto = rol or "sin clasificar"
    descripcion_oferta = _recortar_descripcion(descripcion_oferta)
    return f"""Sos Javier Benitez, el candidato que se postula al puesto "{titulo}". Respondé esta pregunta filtro como candidato, en primera persona y dirigiéndote a quien recluta.
Puesto: "{titulo}".
Rol de la oferta: {rol_texto}.
Pregunta: {pregunta}
Tipo de respuesta: {tipo}.
Opciones permitidas: {opciones_texto}.

Reglas obligatorias:
- Respondé en primera persona, como el candidato, contestando puntualmente lo que se pregunta.
- No hables de vos en tercera persona ni uses tu nombre propio (Javier o Javier Benitez) en la respuesta; usá primera persona (yo, mi, me, tengo, soy).
- No des una presentación genérica ni repitas el título de la oferta o tu formación como respuesta principal.
- Si la pregunta pide habilidades, fortalezas, motivaciones, experiencia o conocimientos, elegí 2 o 3 hechos concretos del perfil que respondan a la pregunta y mencioná brevemente cómo los aplicaste. Por ejemplo, para "¿Qué habilidades te caracterizan?" destacá habilidades concretas respaldadas por el perfil en lugar de resumir tus estudios.
- Solo afirmá hechos que aparezcan en los HECHOS DEL PERFIL o en las RESPUESTAS DEL USUARIO.
- Citá en "ids" únicamente identificadores válidos de los hechos usados.
- Nunca nombres de archivo ni títulos de CV en "ids".
- Si las fuentes no respaldan una respuesta clara, respondé exactamente {{"respuesta": "", "ids": []}}.
- Prohibido inventar empresas, títulos, fechas, números, tecnologías o niveles que no estén en esas fuentes.
- Nunca infieras remuneración pretendida, zona actual, disponibilidad horaria específica ni años exactos de experiencia si no figuran explícitamente.
- Si el tipo es si_no, "respuesta" debe ser exactamente una de las opciones permitidas.
- Si el tipo es texto, respondé en español, en 1 a 3 oraciones y con menos de {MAX_RESPUESTA_TEXTO} caracteres. Sin firma.
- Los requisitos de la oferta se toman de la DESCRIPCIÓN DE LA OFERTA.

IDs DISPONIBLES: {", ".join(sorted(ids_del_perfil(perfil_hechos)))}

HECHOS DEL PERFIL:
{perfil_hechos}

RESPUESTAS DEL USUARIO:
{sin_curriculums(respuestas)}

DESCRIPCIÓN DE LA OFERTA:
{descripcion_oferta}

Respondé SOLO con un objeto JSON válido, sin texto fuera del JSON, con exactamente estas claves:
{{"respuesta": "texto de la respuesta", "ids": ["EXP-01"]}}
"""


def proponer_respuesta(
    cliente: ClienteOllama,
    pregunta: str,
    tipo: str,
    opciones: tuple[str, ...],
    titulo: str,
    descripcion_oferta: str,
    rol: str | None,
    perfil_hechos: str,
    respuestas: str,
) -> PropuestaRespuesta | None:
    prompt = construir_prompt_respuesta(
        pregunta,
        tipo,
        opciones,
        titulo,
        descripcion_oferta,
        rol,
        perfil_hechos,
        respuestas,
    )
    ids_validos = ids_del_perfil(perfil_hechos)
    fuentes = "\n".join([pregunta, perfil_hechos, respuestas, descripcion_oferta])

    raw = cliente.generar(prompt, num_predict=500)
    try:
        propuesta = parsear_propuesta_respuesta(raw)
    except ErrorModelo:
        raw = cliente.generar(prompt, num_predict=500)
        propuesta = parsear_propuesta_respuesta(raw)

    validada = _validar_propuesta_respuesta(propuesta, tipo, opciones, ids_validos, fuentes)
    if validada is not None:
        return validada
    if not propuesta.respuesta.strip() and not propuesta.ids:
        return None

    correccion = (
        f"{prompt}\n\nATENCIÓN: tu respuesta anterior no se pudo validar. "
        f"Los únicos IDs permitidos son: {', '.join(sorted(ids_validos))}. "
        "Si no podés respaldar la respuesta con esos IDs, respondé "
        '{"respuesta": "", "ids": []}. En caso contrario, respondé otra vez SOLO el JSON válido.'
    )
    try:
        propuesta = parsear_propuesta_respuesta(cliente.generar(correccion, num_predict=500))
    except ErrorModelo:
        return None
    return _validar_propuesta_respuesta(propuesta, tipo, opciones, ids_validos, fuentes)


def construir_prompt_limpieza(
    respuesta_usuario: str,
    pregunta: str,
    tipo: str,
    opciones: tuple[str, ...],
    titulo: str = "",
) -> str:
    opciones_texto = ", ".join(f'"{o}"' for o in opciones) if opciones else "ninguna"
    return f"""Limpiá y mejorá la redacción de esta respuesta escrita por el usuario para una pregunta filtro de una postulación laboral.
Sos Javier Benitez, el candidato que se postula al puesto "{titulo}". Mantené la primera persona y el tono de candidato.
Puesto: "{titulo}".
Pregunta: {pregunta}
Tipo de respuesta: {tipo}.
Opciones permitidas: {opciones_texto}.
Respuesta original del usuario: {respuesta_usuario}

Reglas obligatorias:
- Conservá exactamente el sentido, la intención y los hechos de la respuesta original.
- Mantené la primera persona y el tono de candidato que escribió el usuario; no uses tu nombre ni hables en tercera persona.
- No agregues hechos, experiencias, fechas, números, tecnologías ni niveles que no estén en la respuesta original.
- Corregí ortografía, tildes, puntuación y gramática; hacé la redacción clara, breve y profesional.
- Si el tipo es si_no, "respuesta" debe ser exactamente una de las opciones permitidas y coincidir con la intención del usuario.
- Si el tipo es texto, respondé en español, en 1 o 2 oraciones, con menos de {MAX_RESPUESTA_TEXTO} caracteres. Sin firma.
- No agregues explicaciones ni texto fuera del JSON.

Respondé SOLO con un objeto JSON válido con exactamente esta clave:
{{"respuesta": "texto corregido"}}
"""


def parsear_respuesta_limpia(texto: str) -> str:
    objeto = _extraer_objeto_json(texto)
    respuesta = objeto.get("respuesta")
    if not isinstance(respuesta, str) or not respuesta.strip():
        raise ErrorModelo('El JSON no contiene una "respuesta" de texto no vacía')
    return respuesta.strip()


def _validar_respuesta_limpia(
    respuesta: str, tipo: str, opciones: tuple[str, ...], original: str
) -> str | None:
    respuesta = respuesta.strip()
    if not respuesta or len(respuesta) > MAX_RESPUESTA_TEXTO:
        return None
    if tipo == "si_no":
        buscado = normalizar(respuesta)
        return next((o for o in opciones if normalizar(o) == buscado), None)
    numeros_original = set(re.findall(r"\d+", original))
    if any(n not in numeros_original for n in re.findall(r"\d+", respuesta)):
        return None
    return respuesta


def limpiar_respuesta(
    cliente: ClienteOllama,
    respuesta_usuario: str,
    pregunta: str,
    tipo: str,
    opciones: tuple[str, ...],
    titulo: str = "",
) -> str | None:
    """Corrige la redacción de una respuesta del usuario sin cambiar su sentido."""
    prompt = construir_prompt_limpieza(
        respuesta_usuario, pregunta, tipo, opciones, titulo
    )
    prompt_actual = prompt
    for intento in range(2):
        try:
            limpia = parsear_respuesta_limpia(cliente.generar(prompt_actual, num_predict=300))
        except ErrorModelo as error:
            if intento == 0:
                prompt_actual = (
                    f"{prompt}\n\nATENCIÓN: tu respuesta anterior no fue válida ({error}). "
                    'Respondé SOLO el JSON válido con la clave "respuesta".'
                )
                continue
            return None
        validada = _validar_respuesta_limpia(limpia, tipo, opciones, respuesta_usuario)
        if validada is not None:
            return validada
        if intento == 0:
            prompt_actual = (
                f"{prompt}\n\nATENCIÓN: la respuesta anterior no respetó el tipo, las opciones, "
                "el largo o los números de la respuesta original. Respondé otra vez SOLO el JSON válido."
            )
    return None


_SECCIONES_ROL = {
    "soporte": "## Perfil soporte",
    "desarrollo": "## Perfil desarrollo",
}

_HECHO = re.compile(r"^\s*-\s+\*\*([^*]+)\*\*\s+(.+?)\s*$")


def hechos_como_texto(ruta: Path, rol: str | None) -> str:
    if rol is None:
        secciones = {"## Común", "## Perfil soporte", "## Perfil desarrollo"}
    else:
        secciones = {"## Común"}
        if rol in _SECCIONES_ROL:
            secciones.add(_SECCIONES_ROL[rol])

    lineas: list[str] = []
    incluir = False
    for linea in ruta.read_text(encoding="utf-8").splitlines():
        if linea.startswith("## "):
            incluir = linea.strip() in secciones
            continue
        if not incluir:
            continue
        coincidencia = _HECHO.match(linea)
        if coincidencia:
            lineas.append(f"**{coincidencia.group(1).strip()}** {coincidencia.group(2)}")
    return "\n".join(lineas)
