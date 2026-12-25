"""La fuerza de dientes, correas y roscas, puesta donde se tocan: contra cuentas a mano."""

from __future__ import annotations

import math

import numpy as np
import pytest

pytestmark = pytest.mark.usefixtures("_tools")

HEAD = 'forgedown 1\nassembly "Prueba" {\n  material pla\n  piece base "Base" { p = add box [240, 120, 4] mm at [0, 0, 0] }\n  place base at [0, 0, -12 mm]\n'
PAIR = HEAD + '''  piece a "Piñon" { r = add gear module 2 mm teeth 20 h 8 mm gap 0.1 mm bore 6 mm at [0, 0, 0] }
  piece b "Rueda" { r = add gear module 2 mm teeth 40 h 8 mm gap 0.1 mm bore 8 mm at [0, 0, 0] }
  place a at [0, 0, 0]
  mesh m = a.r b.r
  joint ja = revolute base a on a.r.bore
  joint jb = revolute base b on b.r.bore
  couple c = gear ja a.r jb b.r
}'''
RING = HEAD + '''  piece a "Piñon" { r = add gear module 2 mm teeth 18 h 8 mm gap 0.1 mm bore 6 mm at [0, 0, 0] }
  piece b "Corona" { r = add gear module 2 mm teeth 48 h 8 mm gap 0.1 mm internal outer 112 mm at [0, 0, 0] }
  place a at [0, 0, 0]
  mesh m = a.r b.r
  joint ja = revolute base a on a.r.bore
  joint jb = revolute base b axis z at [30, 0, 0] mm
  couple c = gear ja a.r jb b.r
}'''
BELT = HEAD + '''  piece a "Motriz" { r = add gear module 2 mm teeth 20 h 8 mm bore 6 mm at [0, 0, 0] }
  piece b "Conducida" { r = add gear module 2 mm teeth 40 h 8 mm bore 8 mm at [0, 0, 0] }
  place a at [-50 mm, 0, 0]
  place b at [50 mm, 0, 0]
  joint ja = revolute base a on a.r.bore
  joint jb = revolute base b on b.r.bore
  couple c = belt ja a.r jb b.r
}'''
SCREW = HEAD + '''  piece a "Husillo" { r = add cylinder d 10 mm h 80 mm at [0, 0, 0] }
  piece b "Tuerca" { r = add box [30, 30, 12] mm at [0, 0, 30 mm]
    h = cut cylinder d 10.2 mm h 40 mm at [0, 0, 20 mm] }
  place a at [0, 0, 0]
  place b at [0, 0, 0]
  joint ja = revolute base a axis z at [0, 0, 0]
  joint jb = slider base b axis z at [15, 0, 30] mm
  couple c = screw ja jb pitch 2 mm
}'''
RACK = HEAD + '''  piece a "Piñon" { r = add gear module 2 mm teeth 20 h 8 mm gap 0.1 mm bore 6 mm at [0, 0, 0] }
  piece b "Cremallera" { r = add gear module 2 mm teeth 14 h 8 mm gap 0.1 mm rack at [0, 0, 0] }
  place a at [0, 0, 0]
  mesh m = a.r b.r turn 90 deg
  joint ja = revolute base a on a.r.bore
  joint jb = slider base b axis x at [0, 0, 0]
  couple c = rack ja a.r jb b.r
}'''


@pytest.fixture(autouse=True)
def _release_meshes():
    yield
    from agent3d.plugins.fea import fast, run

    run._meshes.clear()
    fast.forget()


@pytest.fixture
def push(rt, run, job):
    """Monta el diseño, equilibra el esfuerzo de una junta con el de la otra y calcula las piezas. Devuelve sus resultados por nombre."""

    def _push(source, driver, value, other, back, parts, quality="draft", tilt=None):
        run("forge.create", source=source)
        doc = rt.project.document
        joints = {j.name: j.id for j in doc.joints.values()}
        if tilt:
            run("parts.move", parts=list(doc.parts), rotate_axis=[1, 2, 3], rotate_deg=tilt)
        base = next(p.id for p in doc.parts.values() if p.name == "Base")
        run("joints.create", type="fixed", child=base)
        sim = job("motion.simulate", duration=0.5, floor=False, gravity=(0, 0, 0), targets=[
            {"joint": joints[driver], "kind": "torque", "value": value}, {"joint": joints[other], "kind": "torque", "value": back}])
        names = {p.name: p.id for p in doc.parts.values()}
        out = job("fea.from_motion", run=sim["run"], parts=[names[x] for x in parts], instants=1, quality=quality)
        return {e["name"]: e for e in out["parts"]} | {"warnings": out["warnings"]}

    return _push


def force(entry, kind):
    return next(np.array(x["force_N"]) for x in entry["loads"] if x["kind"] == kind)


def torque(entry, kind):
    return next(np.array(x["torque_Nm"]) for x in entry["loads"] if x["kind"] == kind)


def held(entry):
    """Todo cuadra: la pieza está en equilibrio y se calculó."""
    assert entry["complete"] and entry["equilibrium_error_percent"] < 0.1, entry["warnings"]
    return entry


TAN = math.tan(math.radians(20))


def test_spur_gears(push, run):
    """1 N·m en un piñón de 20 mm de radio primitivo: 50 N tangentes y 50·tan 20° que separan. El eje aguanta esa fuerza y ya no el par del diente."""
    out = push(PAIR, "ja", 1.0, "jb", 2.0, ["Piñon", "Rueda"])
    a, b = held(out["Piñon"]), held(out["Rueda"])
    tooth = force(a, "drive")
    assert tooth == pytest.approx([-50 * TAN, -50, 0], abs=0.1), "sobre el piñón: contra su giro y hacia su centro"
    assert force(b, "drive") == pytest.approx(-tooth, abs=0.01) and force(a, "joint") == pytest.approx(-tooth, abs=0.01)
    assert torque(a, "joint")[2] == pytest.approx(1, abs=0.01) and torque(b, "joint")[2] == pytest.approx(2, abs=0.01), "lo que ponen los dos motores"
    for e in (a, b):
        assert next(x for x in e["faces_used"] if x["kind"] == "acople")["detail"] == "flanco del diente"
    # Lewis para 20 dientes a 20°: Y = 0,322. La base del diente, a flexión; con la concentración de la raíz, hasta el doble.
    lewis = 50 / (8 * 2 * 0.322)
    got = a["max_von_mises"]["value"]
    print(f"Piñón: {got:.3g} MPa; Lewis {lewis:.3g}")
    assert 0.7 * lewis < got < 2.5 * lewis
    assert np.hypot(*a["max_von_mises"]["point"][:2]) > 15, "el punto débil es el diente, no el eje"
    assert not [w for w in out["warnings"] if "acople" in w]


def test_ring_gear(push):
    out = push(RING, "ja", 0.9, "jb", -2.4, ["Piñon", "Corona"])
    a, b = held(out["Piñon"]), held(out["Corona"])
    tooth, center = force(a, "drive"), np.array(b["loads"][1]["force_N"])
    assert abs(tooth[1]) == pytest.approx(50, abs=0.1) and abs(tooth[0]) == pytest.approx(50 * TAN, abs=0.1)
    assert center == pytest.approx(-tooth, abs=0.01)
    print(tooth, a["faces_used"], b["faces_used"])


def test_rack(push):
    out = push(RACK, "ja", 1.0, "jb", 50.0, ["Piñon", "Cremallera"])
    a, b = held(out["Piñon"]), held(out["Cremallera"])
    assert force(b, "drive") == pytest.approx([-50, 50 * TAN, 0], abs=0.1), "la empuja a lo largo y la aparta"
    assert force(a, "drive") == pytest.approx(-force(b, "drive"), abs=0.01)


def test_belt(push):
    """2 N·m en una polea de 20 mm de radio: 100 N en el ramal tenso, que va inclinado porque la otra es el doble de grande."""
    out = push(BELT, "ja", 2.0, "jb", -4.0, ["Motriz", "Conducida"])
    a, b = held(out["Motriz"]), held(out["Conducida"])
    pull, lean = force(a, "drive"), 20 / 100
    assert np.linalg.norm(pull) == pytest.approx(100, rel=0.005) and pull[0] == pytest.approx(100 * math.sqrt(1 - lean**2), rel=0.005)
    assert force(b, "drive") == pytest.approx(-pull, abs=0.01)
    assert next(x for x in b["faces_used"] if x["kind"] == "acople")["detail"] == "arco que abraza la correa"


def test_screw(push, run):
    """0,1 N·m en una rosca de paso 2: 2π·0,1/0,002 = 314 N de empuje. El husillo trabaja a F/A más el par."""
    thrust = 2 * math.pi * 0.1 / 0.002
    out = push(SCREW, "ja", 0.1, "jb", -thrust, ["Husillo", "Tuerca"])
    a, b = held(out["Husillo"]), held(out["Tuerca"])
    assert force(b, "drive") == pytest.approx([0, 0, thrust], abs=0.5) and torque(b, "drive")[2] == pytest.approx(0.1, abs=0.001)
    assert force(a, "drive") == pytest.approx([0, 0, -thrust], abs=0.5)
    print(a["faces_used"], b["faces_used"], a["max_von_mises"], b["max_von_mises"])


def test_tilted_assembly_gives_the_same(push):
    out = push(PAIR, "ja", 1.0, "jb", 2.0, ["Piñon"], tilt=40)
    a = held(out["Piñon"])
    assert np.linalg.norm(force(a, "drive")) == pytest.approx(50 / math.cos(math.radians(20)), rel=0.002)
