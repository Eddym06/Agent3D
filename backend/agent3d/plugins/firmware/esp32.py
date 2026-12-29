"""El compilador de ESP32, solo con lo del chip que se usa. El oficial baja 1,9 GB y ocupa 6,4 porque trae nueve chips y sus depuradores.

`keeps_gcc` y `keeps_core` dicen qué se queda, en el paquete que se publica (`scripts/compiladores/esp32.py`) y al instalar desde
el oficial. Ningún archivo se modifica. Las bibliotecas de Espressif se bajan siempre de su GitHub."""

from __future__ import annotations

import json
import re
import zlib
from pathlib import Path
from typing import Any

from ...core.downloads import Downloads
from ...core.errors import A3DError
from ...core.jobs import JobContext
from . import tools, trimmed
from .trimmed import mb

LOCK: dict[str, Any] = json.loads(Path(__file__).with_name("esp32.lock.json").read_text("utf-8"))
CHIPS: dict[str, dict[str, Any]] = LOCK["chips"]
COMPILER, SUPPORT = "Compilador de ESP32", "Soporte de Arduino para ESP32"
PACKAGES = "datos/packages/esp32"

# Fuera: la otra biblioteca de C (picolibc), manuales, cobertura, lo que sirve para construir GCC, el ESP32-S2, el ESP8266 y dos DLL que ningún programa usa.
_GCC_OUT = re.compile(
    r"picolibc/|include/|package\.json|share/(?!licenses/)|bin/[^/]*\.dll|bin/.*-(gcov|gcov-dump|gcov-tool|gprof|lto-dump)\.exe"
    r"|bin/xtensa-esp32s2|lib/xtensa_esp(32s2|8266)\.so|libexec/.*/(plugin|install-tools)/|lib/gcc/[^/]+/[^/]+/(plugin|install-tools)/|.*/esp32s2/")
# De los RISC-V se quedan el del C3, rv32imc, y el del P4, rv32imafc. Los demás son del C6, H2 y S31.
_RISCV_OUT = re.compile(r".*/rv32(i|imac)_zicsr_zifencei/|.*/rv32imafc_zicsr_zifencei_zba_zbb_zbc_zbs/|riscv32-esp-elf/lib/no-rtti/[^/]+\.a$|lib/gcc/riscv32-esp-elf/[^/]+/no-rtti/")
# Arduino compila siempre con -fno-rtti: las bibliotecas con RTTI no se enlazan nunca.
_RTTI = re.compile(r"((xtensa|riscv32)-esp-elf/lib|lib/gcc/[^/]+/[^/]+)/(?!.*no-rtti/).*\.a$")
_CORE_OUT = re.compile(r"tools/ide-debug/|libraries/[^/]+/examples/|docs/")
_VARIANTS = {"esp32", "esp32s3", "esp32c3", "esp32p4", "doitESP32devkitV1", "esp32da"}


def keeps_gcc(name: str) -> bool:
    """`name`: ruta dentro del paquete oficial, sin su primera carpeta. Las licencias se quedan todas."""
    return name.startswith("share/licenses/") or not (_GCC_OUT.match(name) or _RISCV_OUT.match(name) or _RTTI.match(name))


def keeps_core(name: str) -> bool:
    return not _CORE_OUT.match(name) and (not name.startswith("variants/") or name.split("/")[1] in _VARIANTS)


def chip_of(board: str) -> str | None:
    """El chip de una placa, si es de los que se ejecutan y sus archivos de placa están en el recorte."""
    names = {"esp32": "esp32", "esp32doit-devkit-v1": "esp32", "esp32cam": "esp32", "esp32s3": "esp32s3", "esp32c3": "esp32c3", "esp32p4": "esp32p4"}
    return names.get(board.split(":")[2]) if board.startswith("esp32:esp32:") else None


def root() -> Path:
    return (tools.base() / "esp32").resolve()  # arduino-cli no lee sus núcleos a través de un enlace de carpeta


def _parts(chip: str) -> list[tuple[str, dict[str, Any]]]:
    """Lo que necesita un chip, en el orden en que se instala. El soporte, el último: mientras falte, arduino-cli no da nada por instalado."""
    info = CHIPS[chip]
    return [(COMPILER, LOCK["compilers"][info["compiler"]]), (f"Bibliotecas de {info['name']}", info["libs"]), (SUPPORT, LOCK["esptool"]), (SUPPORT, LOCK["core"])]


def _lacking(chip: str) -> list[tuple[str, dict[str, Any]]]:
    return [(name, part) for name, part in _parts(chip) if not (root() / PACKAGES / part["to"] / part.get("needs", "")).is_dir()]


def ready(chip: str | None) -> bool:
    return chip in CHIPS and not _lacking(chip)


def items(chip: str, official: bool = False) -> list[tuple[str, int]]:
    """Lo que falta por bajar de este chip, sin contar lo que ya se bajó para otro."""
    out: dict[str, int] = {}
    for name, part in _lacking(chip):
        out[name] = out.get(name, 0) + (part["official" if official else "trimmed"] if name == COMPILER else part)["size"]
    return list(out.items())


def info(chip: str) -> dict[str, Any]:
    """Lo que se le enseña a la persona antes de bajar nada."""
    emulator = [] if tools.installed() else [(tools.ESP, tools.LOCK["size"])]
    return {"chip": chip, "disk_mb": CHIPS[chip]["disk_mb"] if items(chip) else 20, "packages": [{"name": n, "mb": mb(s)} for n, s in items(chip) + emulator]}


def install(chip: str, job: JobContext, d: Downloads, official: bool) -> None:
    """Deja lo que falte en nuestra carpeta; quien llama comprueba que arduino-cli lo ve. Lo que ya esté completo no se vuelve a bajar."""
    base, disk = root(), CHIPS[chip]["disk_mb"]
    trimmed.room(base, disk)
    lacking, work = _lacking(chip), base / "descargas"
    for i, (name, part) in enumerate(lacking):
        target, file = base / PACKAGES / part["to"], work / part.get("url", "").rsplit("/", 1)[-1]
        if name == COMPILER:
            archive = trimmed.fetch_compiler(d, name, part, work, official, {"esp32": True, "chip": chip}, disk)
            d.installing(name)
            trimmed.put(archive, target, job, keep=keeps_gcc)
        elif "keep" in part:
            _unzip_head(d.fetch(name, part["url"], part["size"], part["sha256"], file, head=True), target, part["keep"])
        else:
            archive = d.fetch(name, part["url"], part["size"], part["sha256"], file)
            d.installing(name)
            trimmed.put(archive, target, job, **({"keep": keeps_core} if part is LOCK["core"] else {}))
        if name != SUPPORT and name not in [n for n, _ in lacking[i + 1:]]:
            d.done(name)


def _unzip_head(file: Path, target: Path, keep: list[str]) -> None:
    """Los archivos que caben enteros en el principio de un .zip. Sin su índice, que va al final, se leen uno tras otro."""
    data, at, found = file.read_bytes(), 0, {}
    while data[at:at + 4] == b"PK\x03\x04":
        method, size = int.from_bytes(data[at + 8:at + 10], "little"), int.from_bytes(data[at + 18:at + 22], "little")
        name, extra = int.from_bytes(data[at + 26:at + 28], "little"), int.from_bytes(data[at + 28:at + 30], "little")
        start = at + 30 + name + extra
        label = data[at + 30:at + 30 + name].decode("utf-8").rsplit("/", 1)[-1]
        if label in keep:
            found[label] = zlib.decompress(data[start:start + size], -15) if method == 8 else data[start:start + size]
        at = start + size
    if set(found) != set(keep):
        raise A3DError("unsafe_archive", "El paquete no trae lo que se esperaba.", details={"found": sorted(found)})
    target.mkdir(parents=True, exist_ok=True)
    for label, content in found.items():
        (target / label).write_bytes(content)
    file.unlink()
