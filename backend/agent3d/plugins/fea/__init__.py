"""Resistencia: mallar con Gmsh, resolver con CalculiX y enseñar tensiones y deformaciones. Los dos se ejecutan, nunca se importan."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from ...core.bus import Context, command
from . import buckling, fast, from_motion, mesh, modes, study, thermal, tools, warp
from .run import router

if TYPE_CHECKING:
    from ...core.events import Event
    from ...core.runtime import Runtime


def setup(rt: Runtime) -> None:
    """Al abrir otro proyecto, los cálculos del anterior solo ocupan memoria."""
    def release(event: Event) -> None:
        if event.type == "project.opened":
            fast.forget()
            mesh.clear_cache()

    rt.hub.listen(release)


@command("fea.tools", "Estado de Gmsh y CalculiX")
def status(ctx: Context) -> dict[str, Any]:
    """Dice si están los programas que calculan la resistencia, y qué se descargaría si faltan."""
    found = {name: tools.find(ctx.app.home, name) for name in ("gmsh", "ccx")}
    ready = all(found.values())
    return {"available": ready, **{n: {"path": str(x.path), "version": x.version, "source": x.source} if x else None for n, x in found.items()},
            "download": None if ready else tools.download_info()}


# La descarga mayor de todas las plataformas: el texto debe ser el mismo en Windows y en Linux.
_MB = max(sum(x["size"] for x in p["zstd"] + p["packages"]) for p in tools.LOCK["platforms"].values()) >> 20


@command("fea.install_tools", "Descargar Gmsh y CalculiX", kind="control", job=True, download=True,
         confirm=f"Descarga Gmsh {tools.LOCK['gmsh']} y CalculiX {tools.LOCK['calculix']} (hasta {_MB} MB) de conda-forge "
                 "y los guarda en la carpeta de Agent3D.")
def install(ctx: Context) -> dict[str, Any]:
    """Descarga las versiones fijadas de Gmsh y CalculiX, comprueba su sha256 y las deja en la carpeta de Agent3D. No instala nada en el sistema.
    Son programas libres con licencia GPL que Agent3D ejecuta aparte."""
    if not all(tools.find(ctx.app.home, n) for n in ("gmsh", "ccx")):
        tools.install(ctx.app.home, ctx.job)
    ctx.emit("fea.tools", {})
    gmsh, ccx = tools.require(ctx.app.home)
    return {"gmsh": {"path": str(gmsh.path), "version": gmsh.version}, "calculix": {"path": str(ccx.path), "version": ccx.version}}


__all__ = ["buckling", "from_motion", "modes", "router", "study", "thermal", "warp"]
