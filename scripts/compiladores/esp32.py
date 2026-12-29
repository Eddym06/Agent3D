"""Prepara los dos compiladores recortados de ESP32 que se publican en GitHub Releases. No publica nada.

    backend/.venv/Scripts/python scripts/compiladores/esp32.py xtensa|riscv OFICIAL.zip CARPETA [--lock]

Comprueba que OFICIAL.zip es el paquete de Espressif fijado en `esp32.lock.json`, se queda con lo que dice `keeps_gcc` y añade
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
from agent3d.plugins.firmware.esp32 import LOCK, keeps_gcc  # noqa: E402

DATE = "2026-12-28"
CHIPS = {"xtensa": ("ESP32 y ESP32-S3", "ESP32 and ESP32-S3"), "riscv": ("ESP32-C3 y ESP32-P4", "ESP32-C3 and ESP32-P4")}
NOTE = """COMPILADOR DE ESP32 RECORTADO PARA AGENT3D  /  TRIMMED ESP32 COMPILER FOR AGENT3D

ES. Este NO es el paquete oficial. Es el GCC de Espressif {version} para Windows x64, del que el {date} Agent3D quitó archivos
para que ocupe menos. Ningún archivo que queda está modificado. Sirve para {es} con Arduino. Se quitaron: las bibliotecas de los
demás chips, las que llevan RTTI (Arduino compila sin él), picolibc, la cobertura, los manuales, lo que sirve para construir el
propio GCC y dos DLL que ningún programa usa.
Las licencias de cada componente están en share/licenses. GCC y binutils son GPL-3.0; las bibliotecas de GCC llevan la GCC Runtime
Library Exception, que permite usarlas en programas con cualquier licencia. El código fuente completo está junto a este paquete:
  {release}
Si tienes problemas con él, avisa a Agent3D y no a Espressif.

EN. This is NOT the official package. It is Espressif's GCC {version} for Windows x64, from which Agent3D removed files on {date}
to make it smaller. No remaining file was modified. It targets {en} with Arduino. Removed: libraries for the other chips, those
built with RTTI (Arduino compiles without it), picolibc, coverage tools, manuals, what is only needed to build GCC itself and two
DLLs that no program uses.
Each component's licence is in share/licenses. GCC and binutils are GPL-3.0; the GCC libraries carry the GCC Runtime Library
Exception, which allows using them in programs under any licence. The complete source code is next to this package:
  {release}
Report problems to Agent3D, not to Espressif.

Oficial / Official: {url}
SHA-256: {sha256}
Guion del recorte / Trimming script: https://github.com/Eddym06/Agent3D/blob/main/scripts/compiladores/esp32.py
Se quitaron / Removed: {removed} archivos, {removed_mb} MB. Quedan / Kept: {kept} archivos, {kept_mb} MB.
"""


def main() -> None:
    ask = argparse.ArgumentParser(description=__doc__)
    ask.add_argument("family", choices=CHIPS)
    ask.add_argument("official", type=Path)
    ask.add_argument("folder", type=Path)
    ask.add_argument("--lock", action="store_true")
    args = ask.parse_args()
    want, url = LOCK["compilers"][args.family]["official"], LOCK["compilers"][args.family]["trimmed"]["url"]
    with args.official.open("rb") as f:
        if hashlib.file_digest(f, "sha256").hexdigest() != want["sha256"]:
            raise SystemExit("Ese archivo no es el paquete oficial fijado.")
    args.folder.mkdir(parents=True, exist_ok=True)
    out = args.folder / url.rsplit("/", 1)[-1]

    with zipfile.ZipFile(args.official) as z:
        every = [(i, *i.filename.split("/", 1)) for i in z.infolist() if not i.is_dir()]
        kept = sorted((x for x in every if keeps_gcc(x[2])), key=lambda x: (x[2].rsplit(".", 1)[-1], x[2].rsplit("/", 1)[-1], x[2]))  # Los parecidos juntos: comprime más
        size, whole = sum(x[0].file_size for x in kept), sum(x[0].file_size for x in every)
        es, en = CHIPS[args.family]
        note = NOTE.format(version="14.2.0_20260121", date=DATE, es=es, en=en, release=url.rsplit("/", 1)[0].replace("/download/", "/tag/"), url=want["url"], sha256=want["sha256"],
                           removed=len(every) - len(kept), removed_mb=(whole - size) // 10**6, kept=len(kept), kept_mb=size // 10**6)

        def add(tar: tarfile.TarFile, name: str, data: bytes) -> None:
            info = tarfile.TarInfo(f"{every[0][1]}/{name}")
            info.size, info.mtime, info.mode = len(data), 0, 0o755
            tar.addfile(info, io.BytesIO(data))

        with tarfile.open(out, "w:xz", preset=9, format=tarfile.GNU_FORMAT) as tar:
            add(tar, "RECORTE.txt", note.encode())
            for info, _, name in kept:
                add(tar, name, z.read(info))
    with out.open("rb") as f:
        digest = hashlib.file_digest(f, "sha256").hexdigest()
    print(json.dumps({"file": out.name, "size": out.stat().st_size, "sha256": digest, "files": len(kept), "unpacked": size, "official_unpacked": whole}, indent=1))
    if args.lock:
        path = REPO / "backend/agent3d/plugins/firmware/esp32.lock.json"
        lock = json.loads(path.read_text("utf-8"))
        lock["compilers"][args.family]["trimmed"] |= {"size": out.stat().st_size, "sha256": digest}
        path.write_text(json.dumps(lock, ensure_ascii=False, indent=1) + "\n", "utf-8", newline="\n")


if __name__ == "__main__":
    main()
