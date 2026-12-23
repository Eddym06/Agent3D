"""Escribe base.nc, el programa de ejemplo para la primera cara de la base de la prensa. Hace de CAM sencillo: desbaste por capas y taladros.

Desde backend:  .venv/Scripts/python ../examples/fresadora/generar.py
Es para probar el simulador, no para llevarlo a una máquina.
"""

from __future__ import annotations

import math
import tempfile
from pathlib import Path

import numpy as np
from scipy import ndimage

from agent3d.core.runtime import Runtime
from agent3d.plugins.cnc import SimulateParams, _place
from agent3d.plugins.cnc.cut import heights
from agent3d.plugins.making.plan import plan

HERE = Path(__file__).parent
CELL, TOOL, STEP, DOWN = 0.5, 10.0, 4.0, 3.0


class Ctx:
    """Lo mínimo que `_place` pide de un contexto."""

    def __init__(self, rt):
        self.app, self.doc, self.geometry = rt, rt.project.document, rt.project.geometry

    def part(self, pid):
        return self.doc.parts[pid]


def main() -> None:
    rt = Runtime(Path(tempfile.mkdtemp()))
    rt.bus.execute("project.open", {"path": str(HERE.parent / "prensa" / "prensa.a3d")})
    ctx = Ctx(rt)
    place = _place(ctx, SimulateParams(file="x.nc", part="p_base"))
    sx, sy, sz = place["stock"]
    r = TOOL / 2
    edge = math.ceil((r + 2) / CELL)
    nx, ny = round(sx / CELL) + 2 * edge, round(sy / CELL) + 2 * edge
    top = heights(place["tri"], -edge * CELL, -edge * CELL, CELL, nx, ny)
    bottom = float(place["at"][2])
    top = np.where(np.isfinite(top), top, bottom)
    # Los agujeros los hace la broca: aquí se tapan.
    holes = [h for o in plan(rt.project, ctx.doc, ctx.part("p_base"))["operations"] if o["op"] == "drill" and o["from"] == "+z" for h in o["holes"]]
    top = ndimage.grey_closing(top, footprint=_disc(6 / CELL))
    safe = ndimage.maximum_filter(top, footprint=_disc(r / CELL + 1), mode="nearest")  # Adonde puede bajar la punta sin tocar la pieza
    x, y = (np.arange(nx) - edge + 0.5) * CELL, (np.arange(ny) - edge + 0.5) * CELL
    out = ["%", "O1001 (BASE DE LA PRENSA, PRIMERA CARA)", "(Ejemplo para el simulador. No usar en una maquina real.)", "(T1 D=10. CR=0. - ZMIN=-25.5 - flat end mill)", "(T2 D=6. CR=0. TAPER=118deg - drill)",
           "G90 G94 G17 G21", "T1 M6", "S4000 M3", "G54", f"G0 X{x[0]:.3f} Y{y[0]:.3f}", "G43 Z15 H1", "Z2"]
    level = sz
    while level > bottom + 1e-6:
        level = max(level - DOWN, bottom)
        out.append(f"(Capa a Z{level - sz:.3f})")
        z = np.maximum(safe, level)
        for n, j in enumerate(range(0, ny, round(STEP / CELL))):
            line = z[:, j]
            order = range(nx) if n % 2 == 0 else range(nx - 1, -1, -1)
            keep = [i for k, i in enumerate(order) if k in (0, nx - 1) or line[i] != line[min(i + 1, nx - 1)] or line[i] != line[max(i - 1, 0)]]
            out += [f"G0 X{x[keep[0]]:.3f} Y{y[j]:.3f}" if n == 0 else f"G1 Y{y[j]:.3f} F900"]
            now = None
            for i in keep:
                if now is not None and line[i] > now + 1e-6:  # Sube antes de acercarse a la pared, ya en vertical.
                    out.append(f"G1 Z{line[i] - sz:.3f}")
                out.append(f"G1 X{x[i]:.3f} Z{max(line[i], now or line[i]) - sz:.3f} F900" if now is not None and line[i] < now else f"G1 X{x[i]:.3f} Z{line[i] - sz:.3f} F900")
                if now is not None and line[i] < now - 1e-6:
                    out.append(f"G1 Z{line[i] - sz:.3f} F300")
                now = line[i]
            if j + round(STEP / CELL) < ny:
                out.append(f"G0 Z{sz - sz + 2:.3f}")
        out.append("G0 Z2")
    out += ["G0 Z15", "M5", "G28 G91 Z0", "G90", "T2 M6", "S1200 M3", "G43 Z15 H2"]
    turn = _matrix(place["quat"]) @ _matrix(ctx.part("p_base") and plan(rt.project, ctx.doc, ctx.part("p_base"))["frame"]["quat"]).T
    for k, h in enumerate(holes):
        p = turn @ np.array(h["at"]) + place["shift"] - [0, 0, sz]
        deep = p[2] - h["depth"] - (1.8 if h["through"] else 0)
        out.append(f"G98 G83 X{p[0]:.3f} Y{p[1]:.3f} Z{deep:.3f} R{p[2] + 2:.3f} Q3 F120" if k == 0 else f"X{p[0]:.3f} Y{p[1]:.3f} Z{deep:.3f} R{p[2] + 2:.3f}")
        print("agujero", h["diameter"], h["depth"], np.round(p, 2))
    out += ["G80", "G0 Z15", "M5", "G28 G91 Z0", "M30", "%"]
    (HERE / "base.nc").write_text("\n".join(out) + "\n", "utf-8")
    print(len(out), "líneas")
    rt.close()


def _disc(r: float) -> np.ndarray:
    n = math.ceil(r)
    a, b = np.ogrid[-n : n + 1, -n : n + 1]
    return a * a + b * b <= r * r


def _matrix(q: list[float]) -> np.ndarray:
    x, y, z, w = q
    return np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)], [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)], [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])


main()
