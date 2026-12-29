"""Lo común de los compiladores recortados: bajar el nuestro, ofrecer el oficial si no se puede y dejarlos donde los busca arduino-cli."""

from __future__ import annotations

import os
import shutil
from pathlib import Path
from typing import Any

from ...core.downloads import Downloads, extract, long, settle
from ...core.errors import A3DError
from ...core.jobs import JobContext


def supported() -> bool:
    return os.name == "nt"


def mb(size: float) -> float:
    return round(size / 1e6, 1) if size < 1e7 else round(size / 1e6)


def room(root: Path, disk_mb: float) -> None:
    if shutil.disk_usage(root).free < disk_mb * 1e6 + 6e8:
        raise A3DError("disk_full", f"No hay sitio: hacen falta {(disk_mb + 600) / 1000:.1f} GB libres.", status=409)


def put(archive: Path, target: Path, job: JobContext, **options: Any) -> None:
    """Descomprime al lado y lo pone en su sitio ya completo."""
    temp = target.with_name(target.name + ".tmp")
    shutil.rmtree(long(temp), ignore_errors=True)
    extract(archive, temp, job, **options)
    shutil.rmtree(long(target), ignore_errors=True)
    settle(temp, target)
    archive.unlink()


def fetch_compiler(d: Downloads, name: str, lock: dict[str, Any], work: Path, official: bool, retry_with: dict[str, Any], disk_mb: int) -> Path:
    """El recortado o el oficial. Si el recortado no baja, el fallo dice con qué parámetros pedir el oficial y cuánto pesa."""
    source = lock["official" if official else "trimmed"]
    try:
        return d.fetch(name, source["url"], source["size"], source["sha256"], work / source["url"].rsplit("/", 1)[-1])
    except A3DError as exc:
        if official:
            raise
        whole, usual = mb(lock["official"]["size"]), mb(lock["trimmed"]["size"])
        raise A3DError("trimmed_unavailable", "No se pudo bajar el compilador recortado.", status=502,
                       hint=f"Se puede bajar el oficial con official=true, con permiso del usuario: {whole} MB en vez de {usual}. "
                            f"Se recorta al instalarlo y ocupa lo mismo, unos {disk_mb} MB.",
                       details={"cause": exc.code, "retry_with": {**retry_with, "official": True}, "mb": whole, "usual_mb": usual, "disk_mb": disk_mb}) from exc
