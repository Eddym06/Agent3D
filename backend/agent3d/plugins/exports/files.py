"""Archivos escritos por los exportes: nombre seguro y nunca se pisa uno que ya existe."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any


def safe_stem(name: str, fallback: str = "pieza") -> str:
    """Nombre de archivo sin caracteres que no valgan en Windows, Linux o macOS."""
    clean = re.sub(r"[^\w\- ()]+", "_", name, flags=re.UNICODE).strip()[:80].strip()
    # Nombres que Windows se reserva aunque lleven extensión
    return f"_{clean}" if re.fullmatch(r"(?i)con|prn|aux|nul|com\d|lpt\d", clean) else clean or fallback


def write_unique(folder: Path, stem: str, suffix: str, data: bytes) -> Path:
    """Escribe en la carpeta de exportes y devuelve la ruta. Nunca reemplaza otro archivo."""
    folder.mkdir(parents=True, exist_ok=True)
    base = safe_stem(stem)
    n = 1
    while True:
        path = folder / f"{base}{f' ({n})' if n > 1 else ''}{suffix}"
        try:
            with path.open("xb") as out:
                out.write(data)
            return path
        except FileExistsError:
            n += 1
        except Exception:
            path.unlink(missing_ok=True)
            raise


def file_info(path: Path) -> dict[str, Any]:
    return {"file": str(path), "url": f"/api/files/{path.name}", "bytes": path.stat().st_size}
