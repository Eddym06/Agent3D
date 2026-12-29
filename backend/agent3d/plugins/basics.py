"""Lo básico que no va en el instalador: los emuladores de placas y los programas de resistencia. Se baja de sus autores, todo de una vez."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from ..core.bus import Context, command
from ..core.downloads import Downloads
from .fea import tools as fea
from .firmware import pico, stm32, tools

STM_BYTES = sum(f["size"] for f in tools.STM["files"].values())
_FEA_MAX = max(sum(x["size"] for x in p["zstd"] + p["packages"]) for p in fea.LOCK["platforms"].values())
MB = round((tools.LOCK["size"] + STM_BYTES + pico.EMULATOR_BYTES + _FEA_MAX) / 1e6)


def missing(home: Path) -> list[tuple[str, int]]:
    out = [] if tools.installed() else [(tools.ESP, tools.LOCK["size"])]
    out += [] if tools.stm_installed() else [(stm32.EMULATOR, STM_BYTES)]
    out += [] if pico.emulator_ready() else [(pico.EMULATOR, pico.EMULATOR_BYTES)]
    if (info := fea.download_info()) and not all(fea.find(home, n) for n in ("gmsh", "ccx")):
        out.append((fea.TITLE, info["bytes"]))
    return out


@command("basics.status", "Qué falta de lo básico", blocking=True)
def status(ctx: Context) -> dict[str, Any]:
    """Qué emuladores de placas y programas de resistencia faltan, y cuánto pesan. Los compiladores van aparte, al usarlos."""
    return {"missing": [{"name": n, "mb": round(size / 1e6, 1)} for n, size in missing(ctx.app.home)]}


@command("basics.install", "Descargar lo básico", kind="control", job=True,
         confirm=f"Descarga lo que falte de los emuladores de ESP32, STM32 y Raspberry Pi Pico y de Gmsh y CalculiX (hasta {MB} MB), "
                 "de sus páginas oficiales, y lo guarda en la carpeta de Agent3D.")
def install(ctx: Context) -> dict[str, Any]:
    """Baja de una vez los emuladores de placas y los programas de resistencia que falten."""
    items = missing(ctx.app.home)
    names = [n for n, _ in items]
    with Downloads(ctx.job, list(items)) as d:
        # Cada uno queda puesto al acabar: si el siguiente falla, no se repite
        if tools.ESP in names:
            tools.install(d=d)
        if stm32.EMULATOR in names:
            tools.install_stm(d, stm32.EMULATOR)
        if pico.EMULATOR in names:
            pico.install_emulator(d)
        if fea.TITLE in names:
            fea.install(ctx.app.home, ctx.job, d=d)
            ctx.emit("fea.tools", {})
    return {"installed": names}
