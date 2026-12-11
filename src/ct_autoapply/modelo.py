import json
import re
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Callable


class ErrorModelo(RuntimeError):
    """Error al comunicarse con el modelo o al interpretar su respuesta."""


class ClienteOllama:
    def __init__(
        self,
        url: str,
        modelo: str,
        timeout: float = 240.0,
        abrir: Callable[..., object] | None = None,
    ):
        self.url = url.rstrip("/")
        self.modelo = modelo
        self.timeout = timeout
        self._abrir = abrir or urllib.request.urlopen

    def generar(self, prompt: str, num_predict: int = 1200) -> str:
        payload = {
            "model": self.modelo,
            "prompt": prompt,
            "stream": False,
            "think": False,
            "options": {"temperature": 0, "num_predict": num_predict},
        }
        peticion = urllib.request.Request(
            f"{self.url}/api/generate",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            respuesta = self._abrir(peticion, timeout=self.timeout)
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


def construir_prompt(
    descripcion_oferta: str,
    titulo: str,
    rol: str,
    perfil_hechos: str,
    reglas: str,
    respuestas: str,
) -> str:
    return f"""Redactá UNA carta de presentación en español, formal y breve (3 a 4 párrafos), para el puesto "{titulo}".
El rol de la postulación es: {rol}.

Reglas obligatorias:
- Solo podés afirmar hechos que aparezcan en los HECHOS DEL PERFIL o en las RESPUESTAS DEL USUARIO.
- Citá en la lista "ids" los identificadores de los hechos del perfil que hayas usado.
- Prohibido inventar empresas, títulos, fechas, números, tecnologías o niveles que no estén en esas fuentes.
- Prohibido mencionar "Desarrollador web".
- Prohibido decir que no tenés formación específica.
- Los horarios y datos de la oferta se toman de la DESCRIPCIÓN DE LA OFERTA, no del perfil.
- En "ids" van SOLO los códigos de los hechos del perfil con su formato (por ejemplo EXP-01, DEV-02, SOP-01, DAT-02). Nunca nombres de archivo ni títulos de CV.
- La carta termina exactamente con dos líneas: "Atentamente," y "Javier Benitez".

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
    rol: str,
    perfil_hechos: str,
    reglas: str,
    respuestas: str,
) -> Propuesta:
    prompt = construir_prompt(
        descripcion_oferta, titulo, rol, perfil_hechos, reglas, respuestas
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


_SECCIONES_ROL = {
    "soporte": "## Perfil soporte",
    "desarrollo": "## Perfil desarrollo",
}

_HECHO = re.compile(r"^\s*-\s+\*\*([^*]+)\*\*\s+(.+?)\s*$")


def hechos_como_texto(ruta: Path, rol: str | None) -> str:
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
