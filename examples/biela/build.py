"""Genera examples/biela/biela.a3d: un mecanismo biela-manivela, con lazo cerrado y pasos de armado.

Uso: uv run --project backend python examples/biela/build.py

Manivela de 30 mm y biela de 110 mm. Con la manivela en ángulo a desde la vertical, el pistón está en
    x(a) = 30·sen(a) + sqrt(110² - (30·cos(a))²)
"""

from __future__ import annotations

import math
from pathlib import Path

from build123d import Axis, Box, Cylinder, Pos, Rot, fillet

from agent3d.core.materials import default_materials
from agent3d.core.models import Group, Joint, Motor, Part, Pose, Step
from agent3d.core.project import Project

OUT = Path(__file__).parent
R, L, Z, Y = 30.0, 110.0, 60.0, 5.0  # radio, biela, altura del eje y plano medio de la biela
PIN_X = math.sqrt(L * L - R * R)
SCREWS = [(112, -36), (112, 46), (178, -36), (178, 46)]


def along_y(r, y0, y1, x=0.0, z=Z):
    return Pos(x, (y0 + y1) / 2, z) * Rot(90, 0, 0) * Cylinder(r, y1 - y0)


def along_x(r, x0, x1, y=Y, z=Z):
    return Pos((x0 + x1) / 2, y, z) * Rot(0, 90, 0) * Cylinder(r, x1 - x0)


def plate(x0, x1, y0, y1, z0, z1, r=0.0):
    b = Pos((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2) * Box(x1 - x0, y1 - y0, z1 - z0)
    return fillet(b.edges().filter_by(Axis.Z), r) if r else b


def shapes():
    base = plate(-55, 195, -48, 58, 0, 10, 8)
    base += plate(-18, 18, -34, -14, 10, Z) + along_y(18, -34, -14)
    base -= along_y(8.1, -40, 0)
    cylinder = along_x(28, 100, 190) + plate(100, 190, -44, 54, 10, 18, 5) + plate(104, 186, -5, 15, 18, 40)
    cylinder -= along_x(20.1, 90, 200)
    for x, y in SCREWS:
        base -= Pos(x, y, 5) * Cylinder(2.5, 10.01)
        cylinder -= Pos(x, y, 14) * Cylinder(2.75, 8.01)
    crank = along_y(42, -12, -2) + along_y(8, -40, -12) + along_y(6, -2, 12, z=Z + R)
    crank = fillet(crank.edges().group_by(Axis.Y)[0], 1)
    # Contrapeso: sin él, la manivela pesaría más del lado del bulón.
    crank -= along_y(9, -13, -1, x=20, z=Z + 14) + along_y(9, -13, -1, x=-20, z=Z + 14)
    rod = Box(L, 10, 10) + Rot(90, 0, 0) * Cylinder(11, 10).moved(Pos(-L / 2, 0, 0))
    rod += Rot(90, 0, 0) * Cylinder(9, 10).moved(Pos(L / 2, 0, 0))
    rod -= Pos(-L / 2, 0, 0) * Rot(90, 0, 0) * Cylinder(6.1, 11)
    rod -= Pos(L / 2, 0, 0) * Rot(90, 0, 0) * Cylinder(5.1, 11)
    piston = along_x(20, PIN_X - 13, PIN_X + 37)
    piston -= plate(PIN_X - 20, PIN_X + 14, Y - 5.5, Y + 5.5, 30, 90)
    piston -= along_y(5.05, -30, 40, x=PIN_X)
    pin = along_y(5, Y - 17, Y + 17, x=PIN_X)
    screw = Pos(0, 0, 2.5) * Cylinder(4.25, 5) + Pos(0, 0, -8) * Cylinder(2.45, 16)
    hexagon = Pos(0, 0, 4) * Cylinder(2.4, 3)
    for a in (0, 60, 120):
        hexagon &= Pos(0, 0, 4) * Rot(0, 0, a) * Box(4, 20, 3)
    return {"base": base, "cylinder": cylinder, "crank": crank, "rod": rod, "piston": piston, "pin": pin,
            "screw": screw - hexagon}


TILT = math.asin(R / L) / 2  # medio giro de la biela en la posición de montaje
PARTS = [
    ("p_base", "Bancada", "base", "cast_iron", (0, 0, 0), None),
    ("p_crank", "Manivela", "crank", "steel", (0, 0, 0), None),
    ("p_rod", "Biela", "rod", "aluminum", (PIN_X / 2, Y, Z + R / 2), (0, math.sin(TILT), 0, math.cos(TILT))),
    ("p_piston", "Pistón", "piston", "aluminum", (0, 0, 0), None),
    ("p_pin", "Bulón", "pin", "steel_hard", (0, 0, 0), None),
    ("p_cylinder", "Cilindro", "cylinder", "cast_iron", (0, 0, 0), None),
    *[(f"p_screw_{i + 1}", f"Tornillo M5×16 ({i + 1})", "screw", "stainless", (x, y, 18), None)
      for i, (x, y) in enumerate(SCREWS)],
]
AY, AX, AZ = (0, 1, 0), (1, 0, 0), (0, 0, 1)
JOINTS = [
    dict(id="j_ground", name="Bancada al suelo", type="fixed", parent=None, child="p_base", origin=(0, 0, 0)),
    dict(id="j_crank", name="Giro de la manivela", type="revolute", parent="p_base", child="p_crank", origin=(0, 0, Z), axis=AY,
         damping=0.0005, motor=Motor(kind="velocity", target=360, max_force=5)),
    dict(id="j_big", name="Cabeza de biela", type="revolute", parent="p_crank", child="p_rod", origin=(0, Y, Z + R), axis=AY),
    dict(id="j_small", name="Pie de biela", type="revolute", parent="p_piston", child="p_rod", origin=(PIN_X, Y, Z), axis=AY),
    dict(id="j_piston", name="Carrera del pistón", type="slider", parent="p_cylinder", child="p_piston", origin=(PIN_X, Y, Z),
         axis=AX, damping=2.0),
    dict(id="j_pin", name="Bulón en el pistón", type="fixed", parent="p_piston", child="p_pin", origin=(PIN_X, Y, Z)),
    dict(id="j_cyl", name="Cilindro a bancada", type="fixed", parent="p_base", child="p_cylinder", origin=(145, Y, 10)),
    *[dict(id=f"j_screw_{i + 1}", name=f"Tornillo {i + 1}", type="fixed", parent="p_base", child=f"p_screw_{i + 1}", origin=(x, y, 10))
      for i, (x, y) in enumerate(SCREWS)],
]


def go(x=0.0, y=0.0, z=0.0):
    return [Pose(position=(x, y, z)), Pose()]


STEPS = [
    dict(title="Coloca la bancada", description="Con el soporte del eje hacia arriba.", parts=["p_base"], path=go(z=80), gesture="grip"),
    dict(title="Mete la manivela", description="El eje entra en el soporte; el muñón queda hacia ti.", parts=["p_crank"],
         action="insert", path=go(y=70), gesture="grip"),
    dict(title="Monta la biela en el muñón", description="Entra el ojo grande.", parts=["p_rod"], action="insert", path=go(y=50), gesture="grip"),
    dict(title="Acerca el pistón", description="La ranura abraza el ojo pequeño de la biela.", parts=["p_piston"], action="insert",
         path=go(x=80), gesture="grip"),
    dict(title="Pasa el bulón", description="Une la biela con el pistón.", parts=["p_pin"], action="insert", path=go(y=70), gesture="pinch"),
    dict(title="Desliza el cilindro sobre el pistón", description="Alinea sus cuatro agujeros con la bancada.", parts=["p_cylinder"],
         action="insert", path=go(x=130), gesture="grip", duration=1.8),
    dict(title="Atornilla el cilindro", description="Cuatro tornillos M5, en cruz.", parts=[f"p_screw_{i}" for i in (1, 2, 3, 4)],
         action="screw", path=go(z=50), axis=AZ, turns=6, tool="Llave Allen de 4 mm", gesture="twist", duration=2.4),
]


def main() -> None:
    project = Project()
    d = project.document
    d.id, d.name, d.materials = "doc_biela", "Biela y manivela", default_materials()
    d.groups = {"g_fijo": Group(id="g_fijo", name="Parte fija"), "g_movil": Group(id="g_movil", name="Parte móvil")}
    geo = {k: project.geometry.add(s, k) for k, s in shapes().items()}
    d.geometries = {g.id: g for g in geo.values()}
    moving = {"p_crank", "p_rod", "p_piston", "p_pin"}
    for pid, name, form, material, pos, quat in PARTS:
        pose = Pose(position=pos, quat=quat or (0, 0, 0, 1))
        d.parts[pid] = Part(id=pid, name=name, geometry=geo[form].id, parent="g_movil" if pid in moving else "g_fijo",
                            material=material, pose=pose, home=pose.model_copy())
    d.joints = {j["id"]: Joint(**j) for j in JOINTS}
    d.steps = [Step(id=f"s_{i + 1:02}", **s) for i, s in enumerate(STEPS)]
    project.save(OUT / "biela.a3d")
    print(f"biela.a3d: {(OUT / 'biela.a3d').stat().st_size / 1024:.0f} KB")


if __name__ == "__main__":
    main()
