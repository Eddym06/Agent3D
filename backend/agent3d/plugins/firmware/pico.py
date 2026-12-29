"""Compilador, soporte y emulador de la Raspberry Pi Pico (RP2040), solo con lo que usa.

Se bajan de los GitHub de sus autores y del registro de npm, con la suma fijada. `keeps_gcc` y `keeps_core` dicen qué se queda
al descomprimir: fuera van el RP2350, el depurador y los ejemplos de otros fabricantes. Ningún archivo se modifica."""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import tarfile
from pathlib import Path
from typing import Any

import httpx

from ...core.downloads import Downloads
from ...core.errors import A3DError
from ...core.jobs import JobContext
from . import tools, trimmed
from .trimmed import mb

LOCK: dict[str, Any] = json.loads(Path(__file__).with_name("pico.lock.json").read_text("utf-8"))
COMPILER, SUPPORT, EMULATOR = "Compilador de Raspberry Pi Pico", "Soporte de Arduino para Pico", "Emulador de Raspberry Pi Pico"
EMULATOR_BYTES = sum(LOCK["emulator"][k]["size"] for k in ("package", "bootrom"))
PACKAGES = "datos/packages/rp2040"

# El Cortex-M0+ usa las bibliotecas de `thumb/`; las de `arm/` y `thumb/autofp/` son para otros procesadores.
_GCC_OUT = re.compile(
    r"bin/arm-none-eabi-(gdb|gcov|gprof|lto-dump|gfortran)|include/|share/(info|man|gdb|gcc-)|patches/"
    r"|(arm-none-eabi/lib|lib/gcc/[^/]+/[^/]+|arm-none-eabi/include/c\+\+/[^/]+/arm-none-eabi)/(arm/|thumb/autofp/)"
    r"|lib/gcc/[^/]+/[^/]+/(plugin|install-tools)/|libexec/gcc/[^/]+/[^/]+/(plugin|install-tools)/")
_CORE_OUT = re.compile(
    r"lib/rp2350|docs/|tests/|libraries/[^/]+/(examples|extras|docs)/|libraries/iLabs_Hearth/fw/"
    r"|pico-sdk/(docs|test|bazel)/|pico-sdk/lib/(btstack/(port|test|example|3rd-party/STM32CubeF4|doc|tool)|mbedtls/(tests|docs|programs)|tinyusb/(hw/(?!mcu)|examples|docs|test)|lwip/(contrib|test|doc))/"
    r"|.*\.svd$")
_LICENSE = re.compile(r".*(LICEN[SC]E|COPYING|NOTICE)", re.I)


def keeps_gcc(name: str) -> bool:
    """`name`: ruta dentro del paquete oficial, sin su primera carpeta. Las licencias se quedan todas."""
    return bool(_LICENSE.match(name)) or not _GCC_OUT.match(name)


def keeps_core(name: str) -> bool:
    if name.startswith("variants/"):
        return name.split("/")[1] in ("generic", "rpipico")
    return bool(_LICENSE.match(name)) and not name.startswith("pico-sdk/lib/btstack/port/") or not _CORE_OUT.match(name)


def root() -> Path:
    return (tools.base() / "pico").resolve()  # arduino-cli no lee sus núcleos a través de un enlace de carpeta


def folder() -> Path:
    return tools.base() / f"rp2040js-{LOCK['emulator']['version']}"


def emulator_ready() -> bool:
    return (folder() / "bootrom.ts").is_file()  # Se pone al final


def _lacking() -> list[tuple[str, dict[str, Any]]]:
    return [(COMPILER if "gcc" in p["to"] else SUPPORT, p) for p in LOCK["parts"] if not (root() / PACKAGES / p["to"]).is_dir()]


def ready() -> bool:
    return not _lacking()


def items(every: bool = False) -> list[tuple[str, int]]:
    """Lo que falta por bajar para compilar."""
    out: dict[str, int] = {}
    for name, part in [(COMPILER if "gcc" in p["to"] else SUPPORT, p) for p in LOCK["parts"]] if every else _lacking():
        out[name] = out.get(name, 0) + part["size"]
    return list(out.items())


def info(every: bool = False, compiler: bool = False) -> dict[str, Any]:
    """Lo que se le enseña a la persona antes de bajar nada. Sin `compiler`, solo el emulador."""
    code = items(every) if every or compiler else []
    emulator = [(EMULATOR, EMULATOR_BYTES)] if every or not emulator_ready() else []
    return {"disk_mb": LOCK["disk_mb"] if code else 1, "packages": [{"name": n, "mb": mb(s)} for n, s in code + emulator], "params": {"pico": True}}


def install(job: JobContext, d: Downloads) -> None:
    """Deja lo que falte en nuestra carpeta; quien llama comprueba que arduino-cli lo ve. El soporte, el último: mientras falte, no cuenta como instalado."""
    base = root()
    trimmed.room(base, LOCK["disk_mb"])
    for name, part in _lacking():
        archive = d.fetch(name, part["url"], part["size"], part["sha256"], base / "descargas" / part["url"].rsplit("/", 1)[-1])
        d.installing(name)
        keep = keeps_gcc if name == COMPILER else keeps_core if part["to"].startswith("hardware/") else None
        trimmed.put(archive, base / PACKAGES / part["to"], job, **({"keep": keep} if keep else {}))
        if name == COMPILER:
            d.done(name)


def install_emulator(d: Downloads | None = None) -> Path:
    """rp2040js en su formato de módulos, su licencia y la memoria de arranque del chip. Sin `d`, desde la terminal."""
    target, lock = folder(), LOCK["emulator"]
    if not emulator_ready():
        work = target.with_name(target.name + ".tmp")
        shutil.rmtree(work, ignore_errors=True)
        (work / "esm").mkdir(parents=True)
        package, rom = ((d.fetch if d else _plain)(EMULATOR, lock[k]["url"], lock[k]["size"], lock[k]["sha256"], target.with_name(f"{target.name}.{k}")) for k in ("package", "bootrom"))
        if d:
            d.installing(EMULATOR)
        with tarfile.open(package) as tar:
            for m in tar.getmembers():
                name = m.name.removeprefix("package/")
                if m.isfile() and ".." not in name and (name == "LICENSE" or name.startswith("dist/esm/") and name.endswith(".js")) and (source := tar.extractfile(m)):
                    out = work / name.removeprefix("dist/")
                    out.parent.mkdir(parents=True, exist_ok=True)
                    out.write_bytes(source.read())
        (work / "package.json").write_text('{"type": "module"}\n', "utf-8")
        shutil.copyfile(rom, work / "bootrom.ts")
        shutil.rmtree(target, ignore_errors=True)
        work.rename(target)
        package.unlink()
        rom.unlink()
    if d:
        d.done(EMULATOR)
    return target


def _plain(_name: str, url: str, size: int, sha256: str, out: Path) -> Path:
    response = httpx.get(url, follow_redirects=True, timeout=60)
    response.raise_for_status()
    if len(response.content) != size or hashlib.sha256(response.content).hexdigest() != sha256:
        raise A3DError("checksum", "La descarga del emulador no coincide con la versión verificada y se ha descartado.", hint="Prueba otra vez.")
    out.write_bytes(response.content)
    return out
