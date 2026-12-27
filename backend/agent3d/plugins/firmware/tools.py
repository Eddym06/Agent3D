"""esp-emu, el emulador de ESP32: descarga con versión y sha256 fijos. No se incluye en el repositorio.

    python -m agent3d.plugins.firmware.tools        # lo deja en .tools/, que git ignora
"""

from __future__ import annotations

import hashlib
import io
import json
import os
import shutil
import tarfile
from pathlib import Path
from typing import Any

import httpx

from ...core.errors import A3DError
from ...core.runtime import REPO

LOCK: dict[str, Any] = json.loads(Path(__file__).with_name("tools.lock.json").read_text("utf-8"))


def base() -> Path:
    """`.tools/` del repositorio, que git ignora; con el instalador, la carpeta de datos, que no se borra al actualizar."""
    if (REPO / "backend" / "pyproject.toml").is_file():
        return REPO / ".tools"
    return Path(os.environ.get("AGENT3D_HOME") or Path.home() / "Agent3D").resolve() / "herramientas"


def folder() -> Path:
    return base() / f"esp-emu-{LOCK['version']}"


def installed(dest: Path | None = None) -> bool:
    return all(((dest or folder()) / name).is_file() for name in LOCK["keep"].values())


def unpack(package: bytes, dest: Path) -> None:
    """Comprueba el paquete y extrae solo los archivos de la lista, con el nombre que da la lista."""
    if len(package) != LOCK["size"] or hashlib.sha256(package).hexdigest() != LOCK["sha256"]:
        raise A3DError("checksum", "La descarga del emulador no coincide con la versión verificada y se ha descartado.",
                       hint="Prueba otra vez.")
    work = dest.with_name(dest.name + ".tmp")
    shutil.rmtree(work, ignore_errors=True)
    work.mkdir(parents=True)
    with tarfile.open(fileobj=io.BytesIO(package)) as tar:
        for member, name in LOCK["keep"].items():
            (work / name).write_bytes(tar.extractfile(member).read())
    shutil.rmtree(dest, ignore_errors=True)
    work.rename(dest)


def install(dest: Path | None = None) -> Path:
    target = dest or folder()
    if not installed(target):
        response = httpx.get(LOCK["url"], follow_redirects=True, timeout=60)
        response.raise_for_status()
        unpack(response.content, target)
    return target


if __name__ == "__main__":
    print(install())
