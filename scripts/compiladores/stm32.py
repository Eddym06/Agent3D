"""Prepara el compilador recortado de STM32 que se publica en GitHub Releases. No publica nada.

    backend/.venv/Scripts/python scripts/compiladores/stm32.py OFICIAL.zip CARPETA [--lock]

Comprueba que OFICIAL.zip es el paquete de xPack fijado en `stm32.lock.json`, se queda con lo que dice `keeps_gcc` y añade
RECORTE.txt. Ningún archivo se modifica. Dos veces seguidas dan el mismo paquete. Con --lock apunta su tamaño y su suma."""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import sys
import tarfile
import zipfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "backend"))
from agent3d.plugins.firmware.stm32 import LOCK, keeps_gcc  # noqa: E402

DATE = "2026-12-29"
NOTE = """COMPILADOR DE STM32 RECORTADO PARA AGENT3D  /  TRIMMED STM32 COMPILER FOR AGENT3D

ES. Este NO es el paquete oficial. Es xPack GNU Arm Embedded GCC {gcc} para Windows x64, del que el {date} Agent3D quitó
archivos para que ocupe menos. Ningún archivo que queda está modificado. Se quitaron: las bibliotecas de los procesadores que no
son Cortex-M3 ni Cortex-M4F, el depurador y su Python, Fortran, la cobertura, los manuales y lo que sirve para construir el propio GCC.
Las licencias de cada componente están en distro-info/licenses. GCC y binutils son GPL-3.0; las bibliotecas de GCC llevan la GCC Runtime
Library Exception, que permite usarlas en programas con cualquier licencia. El código fuente completo está junto a este paquete:
  {release}
Si tienes problemas con él, avisa a Agent3D y no a xPack ni a Arm.

EN. This is NOT the official package. It is xPack GNU Arm Embedded GCC {gcc} for Windows x64, from which Agent3D removed
files on {date} to make it smaller. No remaining file was modified. Removed: libraries for processors other than Cortex-M3 and M4F,
the debugger and its Python, Fortran, coverage tools, manuals and what is only needed to build GCC itself.
Each component's licence is in distro-info/licenses. GCC and binutils are GPL-3.0; the GCC libraries carry the GCC Runtime Library
Exception, which allows using them in programs under any licence. The complete source code is next to this package:
  {release}
Report problems to Agent3D, not to xPack or Arm.

Oficial / Official: {url}
SHA-256: {sha256}
Guion del recorte / Trimming script: https://github.com/Eddym06/Agent3D/blob/main/scripts/compiladores/stm32.py
Se quitaron / Removed: {removed} archivos, {removed_mb} MB. Quedan / Kept: {kept} archivos, {kept_mb} MB.
"""


def main() -> None:
    ask = argparse.ArgumentParser(description=__doc__)
    ask.add_argument("official", type=Path)
    ask.add_argument("folder", type=Path)
    ask.add_argument("--lock", action="store_true")
    args = ask.parse_args()
    want, url = LOCK["official"], LOCK["trimmed"]["url"]
    with args.official.open("rb") as f:
        if hashlib.file_digest(f, "sha256").hexdigest() != want["sha256"]:
            raise SystemExit("Ese archivo no es el paquete oficial fijado.")
    args.folder.mkdir(parents=True, exist_ok=True)
    out = args.folder / url.rsplit("/", 1)[-1]
    root = f"xpack-arm-none-eabi-gcc-{LOCK['gcc']}"

    def add(tar: tarfile.TarFile, name: str, data: bytes) -> None:
        info = tarfile.TarInfo(f"{root}/{name}")
        info.size, info.mtime, info.mode = len(data), 0, 0o755
        tar.addfile(info, io.BytesIO(data))

    with zipfile.ZipFile(args.official) as z:
        every = [(i, i.filename.split("/", 1)[1]) for i in z.infolist() if not i.is_dir()]
        kept = sorted((x for x in every if keeps_gcc(x[1])), key=lambda x: (x[1].rsplit(".", 1)[-1], x[1].rsplit("/", 1)[-1], x[1]))  # Los parecidos juntos: comprime más
        size, whole = sum(i.file_size for i, _ in kept), sum(i.file_size for i, _ in every)
        note = NOTE.format(gcc=LOCK["gcc"], date=DATE, release=url.rsplit("/", 1)[0].replace("/download/", "/tag/"), url=want["url"], sha256=want["sha256"],
                           removed=len(every) - len(kept), removed_mb=(whole - size) // 10**6, kept=len(kept), kept_mb=size // 10**6)
        with tarfile.open(out, "w:xz", preset=9, format=tarfile.GNU_FORMAT) as tar:
            add(tar, "RECORTE.txt", note.encode())
            for info, name in kept:
                add(tar, name, z.read(info))
    with out.open("rb") as f:
        digest = hashlib.file_digest(f, "sha256").hexdigest()
    print(json.dumps({"file": out.name, "size": out.stat().st_size, "sha256": digest, "files": len(kept), "unpacked": size, "official_unpacked": whole}, indent=1))
    if args.lock:
        path = REPO / "backend/agent3d/plugins/firmware/stm32.lock.json"
        lock = json.loads(path.read_text("utf-8"))
        lock["compiler"]["trimmed"] |= {"size": out.stat().st_size, "sha256": digest}
        path.write_text(json.dumps(lock, ensure_ascii=False, indent=1) + "\n", "utf-8", newline="\n")


if __name__ == "__main__":
    main()
