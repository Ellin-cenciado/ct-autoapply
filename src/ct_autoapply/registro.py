import sqlite3
from datetime import datetime, timezone
from pathlib import Path

ESTADOS = (
    "pendiente",
    "revision",
    "aprobada",
    "enviada",
    "carta_adjunta",
    "confirmada",
    "fallida",
    "omitida",
)
ESTADOS_POSTULADA = ("enviada", "carta_adjunta", "confirmada")


class Registro:
    def __init__(self, ruta: Path):
        ruta.parent.mkdir(parents=True, exist_ok=True)
        self.con = sqlite3.connect(ruta)
        self.con.execute(
            "CREATE TABLE IF NOT EXISTS postulaciones ("
            "oi TEXT PRIMARY KEY, titulo TEXT, estado TEXT NOT NULL, "
            "actualizado TEXT NOT NULL, nota TEXT, postulada_en TEXT)"
        )
        self._migrar()
        self.con.commit()

    def _migrar(self) -> None:
        """Agrega postulada_en a bases creadas antes de que existiera."""
        columnas = [fila[1] for fila in self.con.execute("PRAGMA table_info(postulaciones)")]
        if "postulada_en" in columnas:
            return
        self.con.execute("ALTER TABLE postulaciones ADD COLUMN postulada_en TEXT")
        marcas = ",".join("?" for _ in ESTADOS_POSTULADA)
        self.con.execute(
            f"UPDATE postulaciones SET postulada_en = actualizado WHERE estado IN ({marcas})",
            ESTADOS_POSTULADA,
        )
        self.con.commit()

    def estado(self, oi: str) -> str | None:
        fila = self.con.execute("SELECT estado FROM postulaciones WHERE oi = ?", (oi,)).fetchone()
        return fila[0] if fila else None

    def fijar(self, oi: str, titulo: str, estado: str, nota: str = "") -> None:
        if estado not in ESTADOS:
            raise ValueError(f"Estado desconocido: {estado}")
        ahora = datetime.now(timezone.utc).isoformat(timespec="seconds")
        postulada_en = ahora if estado in ESTADOS_POSTULADA else None
        self.con.execute(
            "INSERT INTO postulaciones (oi, titulo, estado, actualizado, nota, postulada_en) "
            "VALUES (?, ?, ?, ?, ?, ?) "
            "ON CONFLICT(oi) DO UPDATE SET estado=excluded.estado, actualizado=excluded.actualizado, "
            "nota=excluded.nota, "
            "postulada_en=COALESCE(postulaciones.postulada_en, excluded.postulada_en)",
            (oi, titulo, estado, ahora, nota, postulada_en),
        )
        self.con.commit()

    def enviadas_hoy(self) -> int:
        """Cuenta por fecha de envío, no por la última actualización del estado."""
        hoy = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        marcas = ",".join("?" for _ in ESTADOS_POSTULADA)
        fila = self.con.execute(
            f"SELECT COUNT(*) FROM postulaciones WHERE estado IN ({marcas}) "
            "AND COALESCE(postulada_en, actualizado) LIKE ?",
            (*ESTADOS_POSTULADA, f"{hoy}%"),
        ).fetchone()
        return fila[0]

    def postulada_con_titulo(self, titulo: str) -> bool:
        marcas = ",".join("?" for _ in ESTADOS_POSTULADA)
        fila = self.con.execute(
            f"SELECT COUNT(*) FROM postulaciones WHERE titulo = ? AND estado IN ({marcas})",
            (titulo, *ESTADOS_POSTULADA),
        ).fetchone()
        return fila[0] > 0

    def cerrar(self) -> None:
        self.con.close()
