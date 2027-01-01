"""La cinemática del servidor y la de la interfaz dan lo mismo: comparten parity.json.

Para regenerarlo tras un cambio deliberado: AGENT3D_PARITY=1 pytest tests/motion/test_kinematics.py
"""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from agent3d.core.runtime import REPO

FILE = REPO / "frontend" / "src" / "plugins" / "motion" / "parity.json"
CASES = {"biela": [("j_crank", 37, []), ("j_crank", -140, []), ("j_piston", 15, []), ("j_small", -9, [])],
         "prensa": [("slider", -12.5, []), ("revolute", 77, [])],
         "varios": [("j_cyl", 40, [12]), ("j_slot", -25, [6]), ("j_flat", 9, [-4, 30]), ("j_ball", 20, [15, -10])],
         "acoples": [("j_crank", 37, []), ("j_needle", 30, []), ("j_slide", -4, []), ("j_piston", 0, [])]}


def various(rt, run):
    from build123d import Box

    from agent3d.core.models import Part, Pose

    g = rt.project.geometry.add(Box(10, 10, 10), "cubo")

    def edit(doc):
        doc.geometries[g.id] = g
        for i in range(5):
            pose = Pose(position=(30 * i, 5 * i, i), quat=(0.1 * i, 0.2, 0, 1))
            doc.parts[f"p_{i}"] = Part(id=f"p_{i}", name=f"p{i}", geometry=g.id, pose=pose, home=pose.model_copy())

    rt.edit("prueba", edit)
    common = {"origin": [15, 2, 3], "axis": [0.2, 0.3, 1]}
    names = {}
    for i, (kind, extra) in enumerate([("cylindrical", {}), ("pin_slot", {"axis2": [1, 0, -0.2]}), ("planar", {}), ("ball", {})]):
        out = run("joints.create", type=kind, parent=f"p_{i}", child=f"p_{i + 1}", **common, **extra)
        names[["j_cyl", "j_slot", "j_flat", "j_ball"][i]] = out["joint"]["id"]
    return names


def coupled(rt, run):
    """La biela mueve por su pistón una aguja aparte, y la aguja, un carro."""
    from build123d import Box

    from agent3d.core.models import Part, Pose

    run("project.open", path=str(REPO / "examples" / "biela" / "biela.a3d"))
    g = rt.project.geometry.add(Box(2, 20, 2), "barra")

    def edit(doc):
        doc.geometries[g.id] = g
        for i, name in enumerate(("p_needle", "p_slide")):
            pose = Pose(position=(0, 300 + 100 * i, 0))
            doc.parts[name] = Part(id=name, name=name, geometry=g.id, pose=pose, home=pose.model_copy())

    rt.edit("prueba", edit)
    needle = run("joints.create", type="revolute", child="p_needle", origin=[0, 300, 0], axis=[0, 0, 1])["joint"]["id"]
    slide = run("joints.create", type="slider", child="p_slide", origin=[0, 400, 0], axis=[1, 0, 0])["joint"]["id"]
    one = run("joints.couple", first="j_piston", second=needle, ratio=3)["coupling"]["id"]
    two = run("joints.couple", first=slide, second=needle, ratio=-5)["coupling"]["id"]
    return {"j_needle": needle, "j_slide": slide, "k_one": one, "k_two": two}


@pytest.mark.parametrize("name", CASES)
def test_parity_with_the_interface(rt, run, name):
    alias = {}
    if name == "varios":
        alias = various(rt, run)
    elif name == "acoples":
        alias = coupled(rt, run)
    else:
        # La prensa, la de siempre: la interfaz guarda las mismas cuentas en parity.json
        run("project.open", path=str((REPO / "examples" if name != "prensa" else Path(__file__).parents[1] / "data") / name / f"{name}.a3d"))
        alias = {j.type: j.id for j in rt.project.document.joints.values()} if name == "prensa" else {}
    doc = rt.project.document
    start = {"parts": {k: {"id": k, "geometry": p.geometry, "pose": p.pose.model_dump(), "home": p.home.model_dump()} for k, p in doc.parts.items()},
             "geometries": {k: {"volume": g.volume} for k, g in doc.geometries.items()},
             "joints": {k: j.model_dump() for k, j in doc.joints.items()}, "couplings": {k: c.model_dump() for k, c in doc.couplings.items()}}
    cases = []
    for joint, value, others in CASES[name]:
        jid = alias.get(joint, joint)
        run("joints.set_value", joint=jid, value=value, others=others)
        poses = {k: [*p.pose.position, *p.pose.quat] for k, p in rt.project.document.parts.items()}
        cases.append({"joint": joint, "value": value, "others": others, "poses": poses})
    if os.environ.get("AGENT3D_PARITY"):
        data = json.loads(FILE.read_text("utf-8")) if FILE.exists() else {}
        names = {v: k for k, v in alias.items()}
        text = json.dumps({"document": start, "cases": cases})
        for real, short in names.items():  # ids estables en el archivo
            text = text.replace(real, short)
        data[name] = json.loads(text)
        FILE.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), "utf-8", newline="\n")
    saved = json.loads(FILE.read_text("utf-8"))[name]["cases"]
    for case, old in zip(cases, saved, strict=True):
        for pid, pose in case["poses"].items():
            sign = 1 if sum(a * b for a, b in zip(pose[3:], old["poses"][pid][3:], strict=True)) > 0 else -1
            assert pose[:3] == pytest.approx(old["poses"][pid][:3], abs=1e-3)
            assert [sign * v for v in pose[3:]] == pytest.approx(old["poses"][pid][3:], abs=1e-5)
