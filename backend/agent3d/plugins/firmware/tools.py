"""Los emuladores de ESP32, STM32 y Pico: descarga con versión y sha256 fijos. No se incluyen en el repositorio.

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

from ...core.downloads import Downloads
from ...core.errors import A3DError
from ...core.runtime import REPO

LOCK: dict[str, Any] = json.loads(Path(__file__).with_name("tools.lock.json").read_text("utf-8"))
STM: dict[str, Any] = json.loads(Path(__file__).with_name("stm32.lock.json").read_text("utf-8"))

ESP = "Emulador de ESP32"
STM_BYTES = sum(f["size"] for f in STM["files"].values()) + STM["f4"]["size"]


def base() -> Path:
    """`.tools/` del repositorio, que git ignora; con el instalador, la carpeta de datos, que no se borra al actualizar."""
    if (REPO / "backend" / "pyproject.toml").is_file():
        return REPO / ".tools"
    return Path(os.environ.get("AGENT3D_HOME") or Path.home() / "Agent3D").resolve() / "herramientas"


def folder() -> Path:
    return base() / f"esp-emu-{LOCK['version']}"


def installed(dest: Path | None = None) -> bool:
    return all(((dest or folder()) / name).is_file() for name in LOCK["keep"].values())


def unpack(package: bytes, dest: Path, lock: dict[str, Any] = LOCK) -> None:
    """Comprueba el paquete y extrae solo los archivos de la lista, con el nombre que da la lista."""
    if len(package) != lock["size"] or hashlib.sha256(package).hexdigest() != lock["sha256"]:
        raise A3DError("checksum", "La descarga del emulador no coincide con la versión verificada y se ha descartado.",
                       hint="Prueba otra vez.")
    work = dest.with_name(dest.name + ".tmp")
    shutil.rmtree(work, ignore_errors=True)
    work.mkdir(parents=True)
    with tarfile.open(fileobj=io.BytesIO(package)) as tar:
        for member, name in lock["keep"].items():
            (work / name).write_bytes(tar.extractfile(member).read())
    shutil.rmtree(dest, ignore_errors=True)
    work.rename(dest)


def install(dest: Path | None = None, d: Downloads | None = None) -> Path:
    target = dest or folder()
    if not installed(target):
        if d is None:
            response = httpx.get(LOCK["url"], follow_redirects=True, timeout=60)
            response.raise_for_status()
            unpack(response.content, target)
        else:
            archive = d.fetch(ESP, LOCK["url"], LOCK["size"], LOCK["sha256"], target.with_name(target.name + ".descarga"))
            d.installing(ESP)
            unpack(archive.read_bytes(), target)
            archive.unlink()
    if d:
        d.done(ESP)
    return target


def stm_folder() -> Path:
    return base() / f"stm32-bluepill-emu-{STM['version']}"


def stm4_folder() -> Path:
    return base() / f"stm32-emu-{STM['f4']['version']}"


def _f1_installed() -> bool:
    return all((stm_folder() / name).is_file() for name in STM["files"])


def _f4_installed() -> bool:
    return all((stm4_folder() / name).is_file() for name in STM["f4"]["keep"].values())


def stm_installed() -> bool:
    """Los dos: el de la Blue Pill (F103) y el de la Black Pill (F401 y F411)."""
    return _f1_installed() and _f4_installed()


def install_stm(d: Downloads | None = None, label: str = "") -> Path:
    """El de F1, archivos sueltos de su repositorio; el de F4, su paquete de npm. En una versión fija, y ninguno se pone en su sitio si no casa."""
    target, got, lack = stm_folder(), {}, not stm_installed()
    if lack and not _f1_installed():
        for name, want in STM["files"].items():
            if d:
                got[name] = d.fetch(label, STM["url"] + want["from"], want["size"], want["sha256"], target.with_name(target.name + ".tmp") / name).read_bytes()
                continue
            response = httpx.get(STM["url"] + want["from"], follow_redirects=True, timeout=60)
            response.raise_for_status()
            got[name] = response.content
            if len(got[name]) != want["size"] or hashlib.sha256(got[name]).hexdigest() != want["sha256"]:
                raise A3DError("checksum", "La descarga del emulador no coincide con la versión verificada y se ha descartado.", hint="Prueba otra vez.")
        target.mkdir(parents=True, exist_ok=True)
        for name, data in got.items():
            (target / name).write_bytes(data)
        shutil.rmtree(target.with_name(target.name + ".tmp"), ignore_errors=True)
    if lack and not _f4_installed():
        lock, other = STM["f4"], stm4_folder()
        if d:
            archive = d.fetch(label, lock["url"], lock["size"], lock["sha256"], other.with_name(other.name + ".descarga"))
            d.installing(label)
            unpack(archive.read_bytes(), other, lock)
            archive.unlink()
        else:
            response = httpx.get(lock["url"], follow_redirects=True, timeout=60)
            response.raise_for_status()
            unpack(response.content, other, lock)
    if d:
        d.done(label)
    return target


if __name__ == "__main__":
    from .pico import install_emulator

    print(install(), install_stm(), install_emulator())
