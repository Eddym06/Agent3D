"""Mete caja.forge en Agent3D y deja el proyecto listo: embragues con su par calculado, requisitos, estudio, pasos y orientación de impresión.

Uso, desde la raíz: backend/.venv/bin/python examples/caja-automatica/montar.py [salida.a3d]
"""

from __future__ import annotations

import json
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

from agent3d.core.runtime import Runtime
from medidas import NEED, TIN, clutch

HERE = Path(__file__).parent
TITLES = {"avance": "Embrague de avance", "directo": "Embrague directo y de atrás", "intermedio": "Freno intermedio", "bajo": "Freno bajo y de atrás"}
ENDS = {"avance": ("Eje de entrada", "Corona delantera con tambor de avance"), "directo": ("Eje de entrada", "Sol común"),
        "intermedio": ("Sol común", "Carcasa"), "bajo": ("Portasatélites trasero, placa con pilares", "Carcasa")}
GEARS = {"N": (), "1": ("avance", "bajo"), "2": ("avance", "intermedio"), "3": ("avance", "directo"), "R": ("directo", "bajo")}


class Box:
    """La caja abierta en Agent3D, sin ventana."""

    def __init__(self, home: Path) -> None:
        self.rt = Runtime(home)

    def go(self, command: str, /, **params: Any) -> Any:
        res = self.rt.bus.execute(command, params)
        out = self.rt.jobs.wait(res.job.id, 1500) if res.job else res
        if out.error:
            raise SystemExit(f"{command}: {json.dumps(out.error, ensure_ascii=False)[:1500]}")
        return out.result

    @property
    def doc(self) -> Any:
        return self.rt.project.document

    def part(self, name: str) -> str:
        return next(k for k, p in self.doc.parts.items() if p.name == name)

    def joint(self, name: str) -> str:
        return next(k for k, j in self.doc.joints.items() if j.name == name)

    def clutches(self) -> dict[str, str]:
        kept = self.doc.ext["motion"]["clutches"].values()
        return {k: next(c["id"] for c in kept if c["name"] == TITLES[k]) for k in TITLES}


def build(box: Box) -> None:
    made = box.go("forge.create", source=(HERE / "caja.forge").read_text("utf-8"))
    if made.get("failed") or made.get("overlaps"):
        raise SystemExit(json.dumps({k: made.get(k) for k in ("failed", "overlaps")}, ensure_ascii=False, indent=1)[:4000])
    box.go("joints.create", type="fixed", child=box.part("Carcasa"), name="Atornillada a la mesa")
    for key, (a, b) in ENDS.items():
        box.go("joints.clutch", name=TITLES[key], a=box.part(a), b=box.part(b), torque=round(clutch(key)["par_Nm"], 2))


def simulate(box: Box, gears: list[dict[str, Any]], *, duration: float, speed: float = 1800, torque: float = TIN, load: float = 0.0, **more: Any) -> dict[str, Any]:
    """`load`: N·m que frenan la salida."""
    c, start = box.clutches(), more.pop("load_from", 0.0)
    shift = {"joint": box.joint("g_salida"), "input": box.joint("g_entrada"), "gears": [{**g, "clutches": [c[x] for x in GEARS[g["name"]]]} for g in gears], **more.pop("shift", {})}
    loads = [{"part": box.part("Brida de salida"), "torque": [-load, 0, 0], "start": start}] if load else []
    return box.go("motion.simulate", duration=duration, floor=False, shift=shift, loads=loads,
                  targets=[{"joint": box.joint("g_entrada"), "kind": "velocity", "max_force": torque, **more.pop("drive", {"value": speed})}], **more)


if __name__ == "__main__":
    started = time.time()
    out = Path(sys.argv[1] if len(sys.argv) > 1 else HERE / "caja-automatica.a3d").resolve()
    with tempfile.TemporaryDirectory() as home:
        box = Box(Path(home))
        build(box)
        for key, title in TITLES.items():
            print(f"{title}: {clutch(key)['par_Nm']:.1f} N·m, pide {NEED[key] * TIN:.2f}")
        box.go("project.save", path=str(out), overwrite=True)
        box.rt.close()
    print(f"{out.name}: {len(box.doc.parts)} piezas, {time.time() - started:.0f} s")
