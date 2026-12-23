"""Escena de prueba para medir la fluidez del visor: 200 piezas y alrededor de un millón de triángulos.

Uso: backend/.venv/Scripts/python examples/estres/build.py SALIDA.a3d [--piezas 200] [--triangulos 1000000]

20 formas distintas (engranajes y casquillos redondeados) repetidas en rejilla. El .a3d no se guarda en git.
En la web, la acción «Medir la fluidez del visor» (solo en desarrollo) orbita y da las cifras.
"""

from __future__ import annotations

import argparse
import math
from pathlib import Path

from build123d import Axis, Cylinder, PolarLocations, Pos, fillet

from agent3d.core.models import Group, Part, Pose
from agent3d.core.project import Project

SHAPES = 20
MATERIALS = ["aluminum", "steel", "brass", "abs", "pla"]


def gear(i: int, rounded: int):
    """Rueda con dientes redondeados y taladros: muchas caras curvas, como una pieza real."""
    r, h, teeth = 16 + i % 5, 8 + i % 7, 14 + i
    body = Cylinder(r, h) - Cylinder(5, h + 1)
    body -= [loc * Cylinder(2.2, h + 1) for loc in PolarLocations(r * 0.62, 6)]
    body -= [loc * Cylinder(r * math.pi / teeth / 2.4, h + 1) for loc in PolarLocations(r, teeth)]
    # Los redondeos multiplican los triángulos por diez: solo en algunas, como en un ensamble real.
    return body if i % rounded else fillet(body.edges().group_by(Axis.Z)[-1], 0.35)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("salida", type=Path)
    ap.add_argument("--piezas", type=int, default=200)
    ap.add_argument("--triangulos", type=int, default=1_000_000)
    ap.add_argument("--redondeo", type=int, default=10, help="una de cada N ruedas lleva los cantos redondeados; 1 = todas")
    args = ap.parse_args()

    project = Project()
    doc = project.document
    doc.name = f"Estrés {args.piezas} piezas"
    geometries = []
    for i in range(SHAPES):
        geo = project.geometry.add(gear(i, args.redondeo), f"Rueda {i + 1}")
        doc.geometries[geo.id] = geo
        geometries.append(geo)
    side = math.ceil(math.sqrt(args.piezas / 2))
    known = [m for m in MATERIALS if m in doc.materials] or list(doc.materials)[:5]
    total = 0
    for n in range(args.piezas):
        geo = geometries[n % SHAPES]
        gid = f"g_fila{n // 20}"
        doc.groups.setdefault(gid, Group(id=gid, name=f"Fila {n // 20 + 1}"))
        pose = Pose(position=((n % side) * 46.0, (n // side % side) * 46.0, 10 + 30.0 * (n // (side * side))))
        doc.parts[f"p_{n:04d}"] = Part(id=f"p_{n:04d}", name=f"Rueda {n + 1}", geometry=geo.id, parent=gid, material=known[n % len(known)],
                                      pose=pose, home=pose.model_copy())
        total += geo.triangles
    args.salida.parent.mkdir(parents=True, exist_ok=True)
    project.save(args.salida)
    print(f"{args.piezas} piezas, {total:,} triángulos ({total / args.triangulos:.0%} del objetivo), {args.salida}")


if __name__ == "__main__":
    main()
