"""El ejemplo del brazo de metal se abre y cumple lo esencial: montaje sin avisos, par con margen, piezas fresables y rutina sin choques.
La física con el programa en marcha no se repite aquí: pide el compilador y el emulador de ESP32."""

from __future__ import annotations

import re

from agent3d.core.runtime import REPO

FOLDER = REPO / "examples" / "brazo-metal"
OFFSET = {"base": -90, "hombro": -60, "codo": -80, "muneca": -90, "giro": -90, "manivela": -90}  # junta = ángulo del servo + esto
STALL_NM = {"hombro": 3.14, "codo": 2.28, "muneca": 2.28}  # a 6 V: DS3235 y DS3225


def overlaps(rt, run):
    found = rt.jobs.wait(run("parts.check_collisions").id, 120)
    return [(p["a_name"], p["b_name"]) for p in found.result["pairs"] if p["kind"] != "contact"]


def test_brazo_metal(rt, run):
    run("project.open", path=str(FOLDER / "brazo-metal.a3d"))
    parts = {p.name: pid for pid, p in rt.project.document.parts.items()}
    assert not run("electronics.apply")["warnings"]

    palm = parts["Garra, palma"]
    held = run("joints.hold", loads=[{"part": palm, "mass": 0.1, "point": [115, 0, 30]}])
    held = held if "joints" in held else held["result"]
    worst = {j["name"]: abs(j["worst"]) for j in held["joints"]}
    for joint, stall in STALL_NM.items():
        assert stall / worst[joint] >= 1.8, joint

    plates = [pid for name, pid in parts.items() if name.startswith(("Base, placa", "Brazo, placa", "Antebrazo", "Torreta", "Garra", "Muñeca"))]
    for item in run("parts.inspect", parts=plates)["parts"]:
        size = sorted((b - a for a, b in zip(item["bounds"]["min"], item["bounds"]["max"], strict=True)), reverse=True)
        assert all(a <= b + 0.1 for a, b in zip(size, (200, 140, 40), strict=True)) or item["name"] == "Muñeca, horquilla", (item["name"], size)

    joints = {j.name: jid for jid, j in rt.project.document.joints.items()}
    routine = re.findall(r'\{"(\w+)", \{([^}]*)\}, \d+\}', (FOLDER / "brazo.ino").read_text("utf-8"))
    assert len(routine) == 11
    for step, angles in routine:
        for (name, offset), angle in zip(OFFSET.items(), angles.split(","), strict=True):
            value = float(angle) + offset
            if step in ("coge", "sube", "gira", "baja") and name == "manivela":
                value = 4.8  # con el objeto entre las yemas la garra no llega a cerrar del todo
            run("joints.set_value", joint=joints[name], value=value)
        assert not [p for p in overlaps(rt, run) if not any("Objeto" in n for n in p)], step
