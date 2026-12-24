"""Validación de cartas de presentación contra los hechos del perfil.

El perfil (``data/perfil.md``) es la única fuente de verdad: toda cifra,
nombre propio o hecho citado en una carta debe poder rastrearse hasta él,
hasta la descripción de la oferta o hasta las respuestas curadas.
"""

import re
from dataclasses import dataclass
from pathlib import Path

from .perfil import normalizar


@dataclass(frozen=True)
class Hecho:
    id: str
    seccion: str
    rol: str | None
    texto: str


@dataclass(frozen=True)
class PerfilMd:
    hechos: dict[str, Hecho]
    reglas_texto: str


_ROL_POR_SECCION: dict[str, str | None] = {
    "Común": None,
    "Perfil soporte": "soporte",
    "Perfil desarrollo": "desarrollo",
}

_SECCIONES_IGNORADAS = {"Diferencias entre CV resueltas", "Reglas para redactar"}

_RE_HECHO = re.compile(r"^- \*\*([A-Z]+-\d+)\*\*\s+(.*)$")

_FRASES_PROHIBIDAS: tuple[str, ...] = (
    "desarrollador web",
    "solida experiencia como",
    "no cuento con formacion especifica",
    "formacion especifica en este campo",
)

_PALABRAS_PERMITIDAS: frozenset[str] = frozenset(
    normalizar(palabra)
    for palabra in (
        "FaMAF",
        "UNC",
        "Córdoba",
        "Argentina",
        "Mesa",
        "Ayuda",
        "Service",
        "Desk",
        "Help",
        "IT",
        "Jira",
        "Python",
        "Java",
        "Windows",
        "Linux",
        "Bash",
        "React",
        "WebSockets",
        "Figma",
        "GitHub",
        "MySQL",
        "TypeScript",
        "JavaScript",
        "Taller",
        "Electrónica",
        "Técnico",
        "Javier",
        "Benitez",
        "Atentamente",
        "Estimado",
        "Estimados",
        "Me",
        "Soy",
        "Cuento",
        "Durante",
        "Quedo",
        "Como",
        "Además",
        "Esta",
        "En",
        "Con",
        "Mi",
        "Tengo",
        "Río",
        "Tercero",
        "Ciencias",
        "Computación",
        "Computing",
        "Ingeniería",
        "Sistema",
        "Sistemas",
        "Operativos",
        "Gral",
        "Savio",
        "IPET",
        "Full",
        "Stack",
        "Freelancer",
        "Voluntario",
    )
)

_RE_PALABRA = re.compile(r"[A-Za-zÁÉÍÓÚÜÑáéíóúüñ]+")
_RE_RANGO_HS = re.compile(
    r"\b(\d{1,2})(?!\s*[:.])\s*(?:a|hasta)\s*(\d{1,2})(?!\s*[:.])\s*(?:hs?|horas)\b",
    re.IGNORECASE,
)
_RE_RANGO_COLON = re.compile(
    r"\b(\d{1,2})\s*[:.]\s*(\d{2})\s*(?:a|hasta)\s*(\d{1,2})\s*[:.]\s*(\d{2})\b",
    re.IGNORECASE,
)
_RE_HORA = re.compile(r"\b(\d{1,2})\s*[:.]\s*(\d{2})\b")


def cargar_perfil(ruta: Path) -> PerfilMd:
    """Lee el perfil Markdown y extrae sus hechos y reglas de redacción."""
    hechos: dict[str, Hecho] = {}
    reglas: list[str] = []
    seccion = ""
    en_reglas = False

    for linea in ruta.read_text(encoding="utf-8").splitlines():
        if linea.startswith("## "):
            seccion = linea[3:].strip()
            en_reglas = seccion == "Reglas para redactar"
            continue
        if en_reglas:
            reglas.append(linea)
            continue
        if seccion in _SECCIONES_IGNORADAS:
            continue
        coincidencia = _RE_HECHO.match(linea)
        if not coincidencia:
            continue
        identificador = coincidencia.group(1)
        hechos[identificador] = Hecho(
            id=identificador,
            seccion=seccion,
            rol=_ROL_POR_SECCION.get(seccion),
            texto=coincidencia.group(2).strip(),
        )

    return PerfilMd(hechos=hechos, reglas_texto="\n".join(reglas).strip())


def clasificar_rol(
    titulo: str,
    descripcion: str,
    palabras_soporte: tuple[str, ...],
    palabras_desarrollo: tuple[str, ...],
) -> str | None:
    """Devuelve el rol de la oferta, o ``None`` si no hay coincidencia o es ambigua."""
    texto = normalizar(f"{titulo} {descripcion}")

    def coincide(palabras: tuple[str, ...]) -> bool:
        return any(normalizar(palabra) in texto for palabra in palabras if palabra.strip())

    es_soporte = coincide(palabras_soporte)
    es_desarrollo = coincide(palabras_desarrollo)
    if es_soporte and not es_desarrollo:
        return "soporte"
    if es_desarrollo and not es_soporte:
        return "desarrollo"
    return None


def _numeros(texto: str) -> list[str]:
    return list(dict.fromkeys(re.findall(r"\d+", texto)))


def _rangos_horarios(texto: str) -> set[tuple[int, ...]]:
    rangos: set[tuple[int, ...]] = set()
    for coincidencia in _RE_RANGO_HS.finditer(texto):
        rangos.add((int(coincidencia.group(1)), int(coincidencia.group(2))))
    for coincidencia in _RE_RANGO_COLON.finditer(texto):
        inicio, minuto_inicio, fin, minuto_fin = (
            int(grupo) for grupo in coincidencia.groups()
        )
        rangos.add((inicio, minuto_inicio))
        rangos.add((fin, minuto_fin))
        if minuto_inicio == 0 and minuto_fin == 0:
            rangos.add((inicio, fin))
    for coincidencia in _RE_HORA.finditer(texto):
        rangos.add((int(coincidencia.group(1)), int(coincidencia.group(2))))
    return rangos


def _tokens_fuente(*textos: str) -> set[str]:
    tokens: set[str] = set()
    for texto in textos:
        tokens.update(normalizar(texto).split())
    return tokens


def _nombres_no_respaldados(
    texto: str,
    fuentes: set[str],
    permitidas: frozenset[str],
) -> list[str]:
    errores: list[str] = []
    inicio_frase = True
    posicion = 0
    for coincidencia in _RE_PALABRA.finditer(texto):
        entre = texto[posicion : coincidencia.start()]
        if re.search(r"[.!?\n]", entre):
            inicio_frase = True
        palabra = coincidencia.group()
        posicion = coincidencia.end()
        if inicio_frase:
            inicio_frase = False
            continue
        if not palabra[0].isupper():
            continue
        normalizada = normalizar(palabra)
        if normalizada in permitidas or normalizada in fuentes:
            continue
        errores.append(f"nombre no respaldado: {palabra}")
    return errores


def validar_carta(
    texto: str,
    perfil: PerfilMd,
    rol: str | None,
    descripcion_oferta: str,
    ids_usados: list[str],
    respuestas_texto: str = "",
) -> list[str]:
    """Valida una carta y devuelve la lista de errores (vacía si es válida)."""
    errores: list[str] = []

    for identificador in ids_usados:
        hecho = perfil.hechos.get(identificador)
        if hecho is None:
            errores.append(f"hecho desconocido: {identificador}")
        elif rol is not None and hecho.rol is not None and hecho.rol != rol:
            errores.append(
                f"hecho de otro rol: {identificador} es de {hecho.rol}, no de {rol}"
            )

    if not ids_usados:
        errores.append("sin respaldo: la carta no cita hechos")

    if not 500 <= len(texto) <= 2200:
        errores.append(
            f"largo fuera de rango: {len(texto)} caracteres (se esperan 500-2200)"
        )

    texto_normalizado = normalizar(texto)
    for frase in _FRASES_PROHIBIDAS:
        if normalizar(frase) in texto_normalizado:
            errores.append(f"frase prohibida: {frase}")

    numeros_permitidos = set(
        _numeros(descripcion_oferta)
        + _numeros(respuestas_texto)
        + [
            numero
            for hecho in perfil.hechos.values()
            for numero in _numeros(hecho.texto)
        ]
    )
    for numero in _numeros(texto):
        if numero not in numeros_permitidos:
            errores.append(f"cifra sin respaldo: {numero}")

    rangos_oferta = _rangos_horarios(descripcion_oferta)
    for rango in sorted(_rangos_horarios(texto)):
        if rango not in rangos_oferta:
            detalle = ":".join(f"{parte:02d}" for parte in rango)
            errores.append(f"horario no respaldado: {detalle}")

    fuentes = _tokens_fuente(
        descripcion_oferta,
        respuestas_texto,
        perfil.reglas_texto,
        *(hecho.texto for hecho in perfil.hechos.values()),
    )
    errores.extend(_nombres_no_respaldados(texto, fuentes, _PALABRAS_PERMITIDAS))

    final = normalizar(texto[-80:])
    if "javier benitez" not in final and "javier" not in final:
        errores.append("falta la firma de Javier Benitez al final")

    return errores
