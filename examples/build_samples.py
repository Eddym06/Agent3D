"""Genera los ensambles de ejemplo. Uso: uv run --project backend python examples/build_samples.py

prensa: prensa de banco de 14 piezas. Sale como .a3d y también como STEP + JSON de entrada,
que es lo que entregaría la herramienta de CAD.
"""

from __future__ import annotations

import json
from pathlib import Path

from build123d import Axis, Box, Color, Compound, Cylinder, Location, Pos, Rot, Sphere, export_step, fillet

from agent3d.core.materials import CATALOG, default_materials
from agent3d.core.models import Group, InputManifest, Joint, Limits, Motor, Part, Pose, Step
from agent3d.core.project import Project

OUT = Path(__file__).parent / "prensa"


def block(x0, x1, w, z0, z1, r=2.0):
    b = Pos((x0 + x1) / 2, 0, (z0 + z1) / 2) * Box(x1 - x0, w, z1 - z0)
    return fillet(b.edges().filter_by(Axis.Z), r) if r else b


def along_x(r, x0, x1, z=36):
    return Pos((x0 + x1) / 2, 0, z) * Rot(0, 90, 0) * Cylinder(r, x1 - x0)


HEAD = 117  # Centro de la cabeza del husillo: deja 2 mm hasta el soporte con la mandíbula cerrada
ARM = 27  # Del eje al pomo: el pomo pasa a 2 mm de la mesa
SCREWS = [(-63, 22), (-63, -22), (69, 18), (69, -18)]


def shapes():
    base = block(-80, 80, 76, 0, 14, 8) + block(-44, 62, 24, 14, 24, 0)
    for x, y in SCREWS:
        base -= Pos(x, y, 8) * Cylinder(3, 12.01)
    for x in (-73, 73):
        base -= Pos(x, 0, 7) * Cylinder(3.5, 14.01)
    base = fillet(base.edges().group_by(Axis.Z)[0], 1.0)

    def pocket(body, x, y):
        body -= Pos(x, y, 34) * Cylinder(3.3, 60)
        return body - Pos(x, y, 50.75) * Cylinder(5.4, 6.51)

    fixed = block(-72, -44, 70, 14, 54)
    for x, y in SCREWS[:2]:
        fixed = pocket(fixed, x, y)
    bracket = block(62, 76, 50, 14, 54)
    for x, y in SCREWS[2:]:
        bracket = pocket(bracket, x, y)
    bracket -= along_x(6.1, 60, 78)
    moving = block(0, 30, 70, 14, 54) - Pos(15, 0, 19) * Box(31, 24.4, 10.2)
    moving -= along_x(6.1, 21.8, 31)
    plate = Box(6, 66, 24)
    plate = fillet(plate.edges().filter_by(Axis.X), 1.5)
    for y in range(-28, 29, 8):
        plate -= Pos(3, y, 0) * Rot(0, 0, 45) * Box(1.4, 1.4, 25)
    spindle = along_x(6, 22, HEAD - 7, 0) + along_x(10, HEAD - 7, HEAD + 7, 0)
    spindle = fillet(spindle.edges().group_by(Axis.X)[-1], 2) - Pos(HEAD, 0, 0) * Rot(90, 0, 0) * Cylinder(3, 30)
    rod = Rot(90, 0, 0) * Cylinder(2.95, 2 * ARM)
    knob = Sphere(7) - Pos(0, 0, -4) * Cylinder(3, 8.01) - Pos(0, 0, -10) * Box(20, 20, 8)
    screw = Pos(0, 0, 3) * Cylinder(5, 6) + Pos(0, 0, -22) * Cylinder(2.95, 44)
    screw = fillet(screw.edges().group_by(Axis.Z)[-1], 0.8)
    hexagon = Pos(0, 0, 5) * Cylinder(2.9, 4.01)
    for a in (0, 60, 120):
        hexagon &= Pos(0, 0, 5) * Rot(0, 0, a) * Box(5, 20, 4.01)
    return {"base": base, "fixed": fixed, "bracket": bracket, "moving": moving, "plate": plate,
            "spindle": spindle, "rod": rod, "knob": knob, "screw": screw - hexagon}


# id, nombre, forma, grupo, material, posición, cuaternión
H = 0.5**0.5
PARTS = [
    ("p_base", "Base", "base", "g_cuerpo", "cast_iron", (0, 0, 0), None),
    ("p_fixed", "Mandíbula fija", "fixed", "g_cuerpo", "cast_iron", (0, 0, 0), None),
    ("p_bracket", "Soporte del husillo", "bracket", "g_cuerpo", "cast_iron", (0, 0, 0), None),
    ("p_plate_f", "Placa de agarre fija", "plate", "g_cuerpo", "steel_hard", (-41, 0, 40), None),
    *[(f"p_screw_{i + 1}", f"Tornillo M6×44 ({i + 1})", "screw", "g_cuerpo", "stainless", (x, y, 47.5), None)
      for i, (x, y) in enumerate(SCREWS)],
    ("p_moving", "Mandíbula móvil", "moving", "g_carro", "cast_iron", (0, 0, 0), None),
    ("p_plate_m", "Placa de agarre móvil", "plate", "g_carro", "steel_hard", (-3, 0, 40), (0, 0, 1, 0)),
    ("p_spindle", "Husillo", "spindle", "g_husillo", "steel", (0, 0, 36), None),
    ("p_rod", "Palanca", "rod", "g_husillo", "stainless", (HEAD, 0, 36), None),
    ("p_knob_1", "Pomo derecho", "knob", "g_husillo", "brass", (HEAD, ARM, 36), (-H, 0, 0, H)),
    ("p_knob_2", "Pomo izquierdo", "knob", "g_husillo", "brass", (HEAD, -ARM, 36), (H, 0, 0, H)),
]
GROUPS = [("g_cuerpo", "Cuerpo"), ("g_carro", "Carro"), ("g_husillo", "Conjunto del husillo")]
X, Z = (1, 0, 0), (0, 0, 1)
JOINTS = [
    dict(id="j_jaw", name="Avance de la mandíbula", type="slider", parent="p_base", child="p_moving",
         origin=(15, 0, 24), axis=X, limits=Limits(lower=-32, upper=30), damping=40, friction=4),
    dict(id="j_spindle", name="Giro del husillo", type="revolute", parent="p_moving", child="p_spindle",
         origin=(22, 0, 36), axis=X, damping=0.002, friction=0.01,
         motor=Motor(kind="velocity", target=180, max_force=2, enabled=False)),
    *[dict(id=f"j_{i}", name=n, type="fixed", parent=a, child=b, origin=o) for i, (n, a, b, o) in enumerate([
        ("Mandíbula fija a base", "p_base", "p_fixed", (-58, 0, 14)),
        ("Soporte a base", "p_base", "p_bracket", (69, 0, 14)),
        ("Placa fija", "p_fixed", "p_plate_f", (-44, 0, 40)),
        ("Placa móvil", "p_moving", "p_plate_m", (0, 0, 40)),
        ("Tornillo 1", "p_base", "p_screw_1", (-63, 22, 14)),
        ("Tornillo 2", "p_base", "p_screw_2", (-63, -22, 14)),
        ("Tornillo 3", "p_base", "p_screw_3", (69, 18, 14)),
        ("Tornillo 4", "p_base", "p_screw_4", (69, -18, 14)),
        ("Palanca", "p_spindle", "p_rod", (HEAD, 0, 36)),
        ("Pomo derecho", "p_rod", "p_knob_1", (HEAD, ARM, 36)),
        ("Pomo izquierdo", "p_rod", "p_knob_2", (HEAD, -ARM, 36)),
    ])],
]


def go(x=0.0, y=0.0, z=0.0):
    return [Pose(position=(x, y, z)), Pose()]


STEPS = [
    dict(title="Coloca la base", description="Apóyala sobre una superficie plana, con la guía hacia arriba.",
         parts=["p_base"], action="place", path=go(z=80), gesture="grip"),
    dict(title="Monta la mandíbula fija", description="Alinea sus dos agujeros con los de la base.",
         parts=["p_fixed"], action="place", path=go(z=90), gesture="grip"),
    dict(title="Atornilla la mandíbula fija", description="Dos tornillos M6. Aprieta de forma alterna.",
         parts=["p_screw_1", "p_screw_2"], action="screw", path=go(z=70), axis=Z, turns=8, tool="Llave Allen de 5 mm",
         gesture="twist", duration=2.4),
    dict(title="Fija la placa de agarre", description="Las ranuras quedan hacia la zona de trabajo.",
         parts=["p_plate_f"], action="glue", path=go(x=30), gesture="pinch"),
    dict(title="Desliza la mandíbula móvil", description="Entra por arriba, encajada en la guía.",
         parts=["p_moving"], action="insert", path=go(z=90), gesture="grip"),
    dict(title="Fija la placa móvil", description="Ranuras enfrentadas a las de la placa fija.",
         parts=["p_plate_m"], action="glue", path=go(x=-28), gesture="pinch"),
    dict(title="Monta el soporte del husillo", description="Queda en el extremo de la guía.",
         parts=["p_bracket"], action="place", path=go(z=90), gesture="grip"),
    dict(title="Atornilla el soporte", description="Dos tornillos M6 iguales a los anteriores.",
         parts=["p_screw_3", "p_screw_4"], action="screw", path=go(z=70), axis=Z, turns=8, tool="Llave Allen de 5 mm",
         gesture="twist", duration=2.4),
    dict(title="Enrosca el husillo", description="Atraviesa el soporte y entra en la mandíbula móvil.",
         parts=["p_spindle"], action="screw", path=go(x=110), axis=X, turns=10, gesture="twist", duration=2.8),
    dict(title="Pasa la palanca", description="Céntrala en la cabeza del husillo.",
         parts=["p_rod"], action="insert", path=go(y=100), gesture="pinch"),
    dict(title="Coloca los pomos", description="Uno en cada extremo, a presión.",
         parts=["p_knob_1"], action="press", path=go(y=40), gesture="press"),
    dict(title="Coloca el segundo pomo", description="Sujeta la palanca mientras presionas.",
         parts=["p_knob_2"], action="press", path=go(y=-40), gesture="press"),
]


def main() -> None:
    OUT.mkdir(exist_ok=True)
    forms = shapes()
    project = Project()
    d = project.document
    d.id, d.name, d.materials = "doc_prensa", "Prensa de banco", default_materials()
    d.groups = {i: Group(id=i, name=n) for i, n in GROUPS}
    geo = {k: project.geometry.add(s, k) for k, s in forms.items()}
    d.geometries = {g.id: g for g in geo.values()}
    for pid, name, form, group, material, pos, quat in PARTS:
        pose = Pose(position=pos, quat=quat or (0, 0, 0, 1))
        d.parts[pid] = Part(id=pid, name=name, geometry=geo[form].id, parent=group, material=material,
                            pose=pose, home=pose.model_copy())
    d.joints = {j["id"]: Joint(**j) for j in JOINTS}
    d.steps = [Step(id=f"s_{i + 1:02}", **s) for i, s in enumerate(STEPS)]
    project.save(OUT / "prensa.a3d")

    # Lo mismo tal como lo entregaría la herramienta de CAD: STEP jerárquico + JSON.
    names = {p[0]: p[1] for p in PARTS}
    groups = []
    for gid, gname in GROUPS:
        children = []
        for _, name, form, group, material, pos, quat in PARTS:
            if group != gid:
                continue
            child = forms[form].solid().moved(_location(pos, quat))
            child.label, child.color = name, Color(CATALOG[material].color)
            children.append(child)
        groups.append(Compound(label=gname, children=children))
    export_step(Compound(label="Prensa de banco", children=groups), OUT / "prensa.step",
                timestamp="2026-01-01T00:00:00")
    ref = lambda i: names[i] if i else None  # noqa: E731
    manifest = InputManifest.model_validate({
        "name": "Prensa de banco",
        "parts": [{"match": p[1], "material": p[4]} for p in PARTS],
        "joints": [{**{k: _dump(v) for k, v in j.items() if k != "id"}, "parent": ref(j["parent"]),
                    "child": ref(j["child"])} for j in JOINTS],
        "steps": [{**{k: _dump(v) for k, v in s.items()}, "parts": [names[p] for p in s["parts"]]} for s in STEPS],
    })
    (OUT / "prensa.json").write_text(
        json.dumps(manifest.model_dump(exclude_defaults=True) | {"format": "agent3d.input", "version": 1},
                   ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    for f in sorted(OUT.iterdir()):
        print(f"{f.name}: {f.stat().st_size / 1024:.0f} KB")


def _dump(v):
    if isinstance(v, list):
        return [_dump(x) for x in v]
    return v.model_dump() if hasattr(v, "model_dump") else v


def _location(pos, quat):
    from nanocct.gp import gp_Quaternion, gp_Trsf, gp_Vec

    t = gp_Trsf()
    t.SetTransformation(gp_Quaternion(*(quat or (0, 0, 0, 1))), gp_Vec(*pos))
    return Location(t)


if __name__ == "__main__":
    main()
