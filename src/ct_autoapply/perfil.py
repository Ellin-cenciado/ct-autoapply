import re
import unicodedata
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path

SECCION_PREGUNTAS = "Preguntas filtro"

ALIAS_DEBILES = frozenset(
    {
        "analista",
        "anos",
        "basico",
        "cuantos",
        "experiencia",
        "herramienta",
        "horario",
        "mesa",
        "nivel",
        "previa",
        "previo",
        "puesto",
        "similares",
        "soporte",
        "tecnico",
        "telefonia",
        "trabajo",
        "usuario",
        "usuarios",
    }
)


def puesto_corto(titulo: str) -> str:
    corto = re.split(r"\s+/\s+| – | - ", titulo, maxsplit=1)[0].strip()
    return re.sub(r"^REF\s*\d+\s*:\s*", "", corto, flags=re.IGNORECASE)


def normalizar(texto: str) -> str:
    sin_tildes = unicodedata.normalize("NFKD", texto.lower())
    sin_tildes = "".join(c for c in sin_tildes if not unicodedata.combining(c))
    solo_letras = re.sub(r"[^a-z0-9$.,]+", " ", sin_tildes)
    return re.sub(r"\s+", " ", solo_letras).strip()


def para_coincidir(texto: str) -> str:
    """Texto normalizado sin comas ni puntos, para comparar palabras completas."""
    limpio = normalizar(texto).replace(",", " ").replace(".", " ")
    return f" {' '.join(limpio.split())} "


@dataclass
class Entrada:
    titulo: str
    seccion: str
    campos: dict[str, str] = field(default_factory=dict)

    @property
    def alias(self) -> list[str]:
        return [normalizar(a) for a in self.campos.get("alias", "").split(",") if a.strip()]

    @property
    def respuesta(self) -> str:
        return self.campos.get("respuesta", "")

    @property
    def revisar_cada_vez(self) -> bool:
        return self.campos.get("revisar_cada_vez", "no").lower() == "si"


class Resultado(Enum):
    OK = "ok"
    AMBIGUA = "ambigua"
    SIN_COINCIDENCIA = "sin_coincidencia"


@dataclass
class Coincidencia:
    resultado: Resultado
    entradas: list[Entrada] = field(default_factory=list)


class Perfil:
    def __init__(self, ruta: Path):
        self.ruta = ruta
        self.datos: dict[str, str] = {}
        self.entradas: list[Entrada] = []
        self._leer()

    def _leer(self) -> None:
        seccion = ""
        actual: Entrada | None = None
        for linea in self.ruta.read_text(encoding="utf-8").splitlines():
            if linea.startswith("## "):
                seccion = linea[3:].strip()
                actual = None
                continue
            if linea.startswith("### "):
                actual = Entrada(linea[4:].strip(), seccion)
                self.entradas.append(actual)
                continue
            bullet = re.match(r"^- ([^:]+):\s*(.*)$", linea)
            if not bullet:
                continue
            clave, valor = bullet.group(1).strip(), bullet.group(2).strip()
            if actual is not None:
                actual.campos[normalizar(clave).replace(" ", "_")] = valor
            elif seccion == "Perfil":
                self.datos[clave] = valor

    def dato(self, clave: str) -> str | None:
        return self.datos.get(clave)

    def carta_previa(self, puesto: str) -> str:
        nombre = puesto_corto(puesto)
        parrafos = [
            e.respuesta.replace("\\n", "\n").replace("{puesto}", nombre)
            for e in self.entradas
            if e.seccion == "Carta" and e.respuesta
        ]
        return "\n\n".join(parrafos)

    def cv_esperado(self, titulo: str) -> str | None:
        """Currículum que corresponde según el título, o None si no hay regla clara."""
        texto = para_coincidir(titulo)
        puntajes: list[tuple[int, str]] = []
        for entrada in self.entradas:
            if entrada.seccion != "Currículums":
                continue
            archivo = entrada.campos.get("archivo", "")
            if not archivo:
                continue
            puntaje = sum(1 for alias in entrada.alias if f" {alias} " in texto)
            if puntaje:
                puntajes.append((puntaje, archivo))
        if not puntajes:
            return None
        mejor = max(p for p, _ in puntajes)
        candidatos = {archivo for p, archivo in puntajes if p == mejor}
        return candidatos.pop() if len(candidatos) == 1 else None

    def buscar_pregunta(self, texto_pregunta: str) -> Coincidencia:
        texto = para_coincidir(texto_pregunta)
        puntajes: list[tuple[int, Entrada]] = []
        for entrada in self.entradas:
            if entrada.seccion != SECCION_PREGUNTAS:
                continue
            puntaje = 0
            for alias in entrada.alias:
                if f" {alias} " not in texto:
                    continue
                if " " in alias:
                    puntaje += 2
                elif alias not in ALIAS_DEBILES:
                    puntaje += 1
            if puntaje:
                puntajes.append((puntaje, entrada))
        if not puntajes:
            return Coincidencia(Resultado.SIN_COINCIDENCIA)
        mejor = max(p for p, _ in puntajes)
        ganadoras = [e for p, e in puntajes if p == mejor]
        if len(ganadoras) > 1:
            return Coincidencia(Resultado.AMBIGUA, ganadoras)
        return Coincidencia(Resultado.OK, ganadoras)
