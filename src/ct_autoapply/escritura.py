import os
import tempfile
from pathlib import Path

from .perfil import SECCION_PREGUNTAS, Perfil, normalizar, para_coincidir

TIPOS_VALIDOS = ("si_no", "texto")

STOPWORDS = frozenset(
    normalizar(palabra)
    for palabra in (
        "experiencia", "nivel", "mesa", "cuantos", "anos", "previa", "previo", "trabajo", "puesto", "empresa", "similares", "principal", "tenes",
        "contas",
        "tenes",
        "cual",
        "para",
        "como",
        "pero",
        "desde",
        "sobre",
        "entre",
        "tiene",
        "tener",
        "trabajar",
        "usted",
        "esta",
        "este",
        "estas",
        "estos",
        "todos",
        "sera",
        "puede",
        "puedes",
        "hacer",
        "donde",
        "cuando",
        "algun",
        "alguna",
        "ninguno",
        "tienes",
        "con",
        "por",
        "los",
        "las",
        "del",
        "una",
        "unos",
        "unas",
        "que",
        "sus",
        "mas",
        "muy",
        "sin",
        "nos",
        "les",
        "otro",
        "otra",
    )
)


class ConflictoAlias(Exception):
    """Los alias nuevos chocan con entradas existentes de "Preguntas filtro"."""

    def __init__(self, conflictos: list[str]):
        self.conflictos = list(conflictos)
        self.detalle = ", ".join(self.conflictos) if self.conflictos else "sin detalle"
        super().__init__(self.conflictos)

    def __str__(self) -> str:
        return f"conflicto de alias con: {self.detalle}"


def sugerir_aliases(pregunta: str, maximo: int = 4) -> list[str]:
    """Palabras significativas de la pregunta, en orden y sin repetir."""
    if maximo <= 0:
        return []
    sugeridos: list[str] = []
    vistos: set[str] = set()
    for palabra in normalizar(pregunta).split():
        if len(palabra) < 4 or not palabra.isalpha():
            continue
        if palabra in STOPWORDS or palabra in vistos:
            continue
        vistos.add(palabra)
        sugeridos.append(palabra)
        if len(sugeridos) >= maximo:
            break
    return sugeridos


def alias_en_conflicto(
    ruta: Path, aliases: list[str], titulo_excluido: str | None = None
) -> list[str]:
    """Títulos de entradas cuyos alias coinciden con alguno de los nuevos."""
    nuevos = [normalizar(alias) for alias in aliases if alias.strip()]
    if not nuevos:
        return []
    texto = para_coincidir(", ".join(nuevos))
    excluido = normalizar(titulo_excluido) if titulo_excluido is not None else None

    conflictos: list[str] = []
    for entrada in Perfil(ruta).entradas:
        if entrada.seccion != SECCION_PREGUNTAS:
            continue
        if excluido is not None and normalizar(entrada.titulo) == excluido:
            continue
        if any(f" {alias} " in texto for alias in entrada.alias):
            if entrada.titulo not in conflictos:
                conflictos.append(entrada.titulo)
    return conflictos


def _bloque(titulo: str, aliases: list[str], tipo: str, respuesta: str, nota: str) -> str:
    limpios = [alias.strip() for alias in aliases if alias.strip()]
    lineas = [
        f"### {titulo}",
        f"- alias: {', '.join(limpios)}",
        f"- tipo: {tipo}",
        f"- respuesta: {respuesta}",
        "- revisar_cada_vez: no",
        f"- nota: {nota}",
    ]
    return "\n".join(lineas) + "\n"


def _insertar_en_preguntas(texto: str, bloque: str) -> str:
    lineas = texto.splitlines(keepends=True)
    inicio = None
    for indice, linea in enumerate(lineas):
        if linea.rstrip("\r\n").strip() == f"## {SECCION_PREGUNTAS}":
            inicio = indice
            break
    if inicio is None:
        raise ValueError(f'no existe la sección "{SECCION_PREGUNTAS}"')

    fin = len(lineas)
    for indice in range(inicio + 1, len(lineas)):
        if lineas[indice].startswith("## "):
            fin = indice
            break

    posicion = sum(len(linea) for linea in lineas[:fin])
    prefijo, sufijo = texto[:posicion], texto[posicion:]

    if not prefijo or prefijo.endswith("\n\n"):
        antes = ""
    elif prefijo.endswith("\n"):
        antes = "\n"
    else:
        antes = "\n\n"

    despues = "\n" if sufijo and not bloque.endswith("\n\n") else ""
    return prefijo + antes + bloque + despues + sufijo


def _escribir_atomico(ruta: Path, contenido: str) -> None:
    ruta = Path(ruta)
    modo = ruta.stat().st_mode if ruta.exists() else None
    temporal = tempfile.NamedTemporaryFile(
        "w",
        encoding="utf-8",
        newline="",
        delete=False,
        dir=ruta.parent,
    )
    destino = Path(temporal.name)
    try:
        temporal.write(contenido)
        temporal.flush()
        os.fsync(temporal.fileno())
        temporal.close()
        if modo is not None:
            os.chmod(destino, modo)
        os.replace(destino, ruta)
    except BaseException:
        if not temporal.closed:
            temporal.close()
        destino.unlink(missing_ok=True)
        raise


def _existe_titulo(perfil: Perfil, titulo: str) -> bool:
    buscado = normalizar(titulo)
    return any(
        entrada.seccion == SECCION_PREGUNTAS and normalizar(entrada.titulo) == buscado
        for entrada in perfil.entradas
    )


def agregar_entrada(
    ruta: Path,
    titulo: str,
    aliases: list[str],
    tipo: str,
    respuesta: str,
    nota: str,
) -> None:
    """Agrega una entrada al final de "Preguntas filtro" de forma atómica."""
    if tipo not in TIPOS_VALIDOS:
        raise ValueError(f"tipo inválido: {tipo!r}; usá 'si_no' o 'texto'")

    ruta = Path(ruta)
    original = ruta.read_text(encoding="utf-8")
    perfil = Perfil(ruta)

    if _existe_titulo(perfil, titulo):
        raise ValueError("ya existe")

    conflictos = alias_en_conflicto(ruta, aliases)
    if conflictos:
        raise ConflictoAlias(conflictos)

    bloque = _bloque(titulo, aliases, tipo, respuesta, nota)
    actualizado = _insertar_en_preguntas(original, bloque)
    _escribir_atomico(ruta, actualizado)

    if not _existe_titulo(Perfil(ruta), titulo):
        _escribir_atomico(ruta, original)
        raise RuntimeError("no se pudo verificar la entrada nueva; se restauró el archivo")
