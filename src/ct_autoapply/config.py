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
    palabras_soporte: tuple[str, ...] = ("soporte", "mesa de ayuda", "help desk", "service desk")
    palabras_desarrollo: tuple[str, ...] = ("desarrollador", "software", "backend", "frontend")
    ubicacion: str = "Córdoba"
    max_postulaciones: int = 3  # por día, reinicia a medianoche local
    modo_simulacion: bool = True  # el modo real se activa con --real en la CLI
    retardo_accion: tuple[float, float] = (0.8, 2.5)
    retardo_tecla: tuple[float, float] = (0.04, 0.14)
    retencion_capturas_dias: int = 7
    cdp_url: str = "http://localhost:9222"
    ruta_respuestas: Path = RAIZ / "data" / "respuestas.md"
    ruta_perfil: Path = RAIZ / "data" / "perfil.md"
    ollama_url: str = "http://127.0.0.1:11434"
    modelo_local: str = "qwen3.5:9b"
    usar_modelo_respuestas: bool = True
    # Transcriptor local para las secciones de audio de los tests.
    # Se puede cambiar con --asr y --asr-dir en el comando test.
    asr_ejecutable: str = r"D:\WindowsPrograms\subtitle-app-win\src\SubtitleApp.Cli\bin\Debug\net10.0\SubtitleApp.Cli.exe"
    asr_directorio: str = ""
    asr_tiempo_limite: int = 180
    dir_capturas: Path = RAIZ / "data" / "capturas"
    ruta_registro: Path = RAIZ / "data" / "registro.sqlite"
