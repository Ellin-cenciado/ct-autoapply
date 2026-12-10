from dataclasses import dataclass
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]


@dataclass(frozen=True)
class Config:
    palabras_clave: tuple[str, ...] = (
        "soporte",
        "mesa de ayuda",
        "help desk",
        "service desk",
        "desarrollador",
        "software",
        "backend",
        "frontend",
    )
    ubicacion: str = "Córdoba"
    max_postulaciones: int = 3  # por día (cuenta fechas UTC del registro)
    modo_simulacion: bool = True  # el modo real se activa con --real en la CLI
    retardo_accion: tuple[float, float] = (0.8, 2.5)
    retardo_tecla: tuple[float, float] = (0.04, 0.14)
    retencion_capturas_dias: int = 7
    cdp_url: str = "http://localhost:9222"
    ruta_respuestas: Path = RAIZ / "data" / "respuestas.md"
    dir_capturas: Path = RAIZ / "data" / "capturas"
    ruta_registro: Path = RAIZ / "data" / "registro.sqlite"
