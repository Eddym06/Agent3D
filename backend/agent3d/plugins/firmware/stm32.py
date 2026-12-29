"""El compilador de la Blue Pill, solo con lo que usa: 1,4 GB del oficial son para otros procesadores.

`keeps_gcc` y `keeps_core` dicen qué se queda. Las usan el paquete que se publica (`scripts/compiladores/stm32.py`) y la
instalación desde el oficial, que recorta al descomprimir: por los dos caminos queda lo mismo, y ningún archivo se modifica."""

from __future__ import annotations

import os
import re
import shutil
from pathlib import Path
from typing import Any

from ...core.downloads import Downloads, extract, settle
from ...core.errors import A3DError
from ...core.jobs import JobContext
from . import tools

LOCK: dict[str, Any] = tools.STM["compiler"]
COMPILER, SUPPORT, EMULATOR = "Compilador de STM32", "Soporte de la Blue Pill", "Emulador de STM32"
PACKAGES = "datos/packages/STMicroelectronics"

# Lo que no interviene al compilar C y C++: depurador y su Python, Fortran, cobertura, manuales y lo que sirve para construir GCC.
_GCC_OUT = re.compile(
    r"bin/(DLLs/|python|arm-none-eabi-(gdb|gfortran|gcov|gprof|lto-dump|dwp)|libncurses)"
    r"|include/|lib/(?!gcc/|bfd-plugins/)|share/(?!doc/.*(COPYING|LICENSE))"
    r"|lib/gcc/arm-none-eabi/[^/]+/(plugin|finclude|install-tools|libcaf)"
    r"|libexec/gcc/arm-none-eabi/[^/]+/(f951|install-tools)"
    r"|arm-none-eabi/(share/|lib/libgfortran)")
# Las bibliotecas van repetidas por procesador; el Cortex-M3 es thumb/v7-m.
_GCC_CPU = re.compile(r"(?:arm-none-eabi/lib|lib/gcc/arm-none-eabi/[^/]+|arm-none-eabi/include/c\+\+/[^/]+/arm-none-eabi)/(arm|thumb)/([^/]+)/")
_CORE_OUT = re.compile(r"(CI|cmake|docs|doxygen|debugger|\.github)/")
_CORE_CPU = re.compile(r"(?:system/(?:Drivers/(?:CMSIS/Device/ST/)?)?|variants/)STM32([A-Z0-9]+)xx")


def keeps_gcc(name: str) -> bool:
    """`name`: ruta dentro del paquete oficial, sin su primera carpeta. Las licencias se quedan todas."""
    if name.startswith("distro-info/"):
        return True
    cpu = _GCC_CPU.match(name)
    return not _GCC_OUT.match(name) and (cpu is None or cpu.groups() == ("thumb", "v7-m"))


def keeps_core(name: str) -> bool:
    cpu = _CORE_CPU.match(name)
    return not _CORE_OUT.match(name) and (cpu is None or cpu[1] == "F1")


def trimmed_info() -> dict[str, Any]:
    """Lo que se le enseña a la persona antes de bajar nada, por los dos caminos."""
    mb = lambda n: round(n / 1e6, 1) if n < 1e7 else round(n / 1e6)  # noqa: E731
    support, emulator = sum(p["size"] for p in LOCK["parts"]), sum(f["size"] for f in tools.STM["files"].values())
    rest = [{"name": SUPPORT, "mb": mb(support)}, {"name": EMULATOR, "mb": mb(emulator)}]
    return {"disk_mb": LOCK["disk_mb"], "packages": [{"name": COMPILER, "mb": mb(LOCK["trimmed"]["size"])}, *rest],
            "official": [{"name": COMPILER, "mb": mb(LOCK["official"]["size"])}, *rest]}


def ready(root: Path) -> bool:
    return (root / PACKAGES / "hardware/stm32" / LOCK["core"]).is_dir()


def install(root: Path, job: JobContext, d: Downloads, official: bool) -> None:
    """Deja compilador y soporte donde los busca arduino-cli, dentro de `root`; quien llama comprueba que los ve. Lo que ya esté completo no se vuelve a bajar."""
    packages, work = root / PACKAGES, root / "descargas"
    if shutil.disk_usage(root).free < LOCK["disk_mb"] * 1e6 + 6e8:
        raise A3DError("disk_full", f"No hay sitio: hacen falta {(LOCK['disk_mb'] + 600) / 1000:.1f} GB libres.", status=409)

    def put(archive: Path, target: Path, **options: Any) -> None:
        temp = target.with_name(target.name + ".tmp")
        shutil.rmtree(temp, ignore_errors=True)
        extract(archive, temp, job, **options)
        shutil.rmtree(target, ignore_errors=True)
        settle(temp, target)
        archive.unlink()

    gcc = packages / "tools/xpack-arm-none-eabi-gcc" / LOCK["gcc"]
    if not gcc.is_dir():
        source = LOCK["official" if official else "trimmed"]
        try:
            archive = d.fetch(COMPILER, source["url"], source["size"], source["sha256"], work / source["url"].rsplit("/", 1)[-1])
        except A3DError as exc:
            if official:
                raise
            info = trimmed_info()
            raise A3DError("trimmed_unavailable", "No se pudo bajar el compilador recortado.", status=502,
                           hint=f"Se puede bajar el oficial con official=true, con permiso del usuario: {info['official'][0]['mb']} MB en vez de {info['packages'][0]['mb']}. "
                                f"Se recorta al instalarlo y ocupa lo mismo, unos {LOCK['disk_mb']} MB.",
                           details={"cause": exc.code, "retry_with": {"stm32": True, "official": True}, "mb": info["official"][0]["mb"],
                                    "usual_mb": info["packages"][0]["mb"], "disk_mb": LOCK["disk_mb"]}) from exc
        d.installing(COMPILER)
        put(archive, gcc, keep=keeps_gcc)
    d.done(COMPILER)
    # El soporte de la placa, el último: mientras falte, arduino-cli no da nada por instalado.
    got = [(p, d.fetch(SUPPORT, p["url"], p["size"], p["sha256"], work / p["url"].rsplit("/", 1)[-1])) for p in LOCK["parts"]]
    d.installing(SUPPORT)
    for part, archive in got:
        core = part["to"].startswith("hardware/")
        put(archive, packages / part["to"], **({"keep": keeps_core} if core else {}))


def supported() -> bool:
    return os.name == "nt"
