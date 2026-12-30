"""Fabricación: qué proceso, desde qué lados, qué agujeros y qué avisos."""

from __future__ import annotations

import numpy as np
import pytest
from build123d import Align, Axis, Box, Cylinder, Pos, Rot, fillet

from agent3d.core.models import Part, Pose


@pytest.fixture
def add(rt):
    def _add(shape, material="aluminum", name="Pieza"):
        geo = rt.project.geometry.add(shape, name)

        def put(doc):
            doc.geometries[geo.id] = geo
            doc.parts["p"] = Part(id="p", name=name, geometry=geo.id, material=material, pose=Pose(), home=Pose())

        rt.edit("Añadir", put)
        return geo

    return _add


@pytest.fixture
def one(run):
    return lambda: run("making.get", parts=["p"])["pieces"][0]


def test_drilled_block_is_milled_and_drilled_from_the_right_sides(add, one):
    block = Box(60, 40, 20) - Pos(20, 0, 0) * Cylinder(3, 20) - Pos(-15, 0, 10) * Box(16, 20, 12)
    block -= Pos(0, 20, 0) * Rot(90, 0, 0) * Cylinder(2, 16)
    add(block)
    p = one()
    assert p["process"] == "mill" and p["proposal"]
    assert {o["from"] for o in p["operations"] if o["op"] == "mill"} >= {"+z", "-z"}
    drills = {h["diameter"]: h for o in p["operations"] for h in o.get("holes", [])}
    assert drills[6]["through"] and drills[6]["depth"] == pytest.approx(20, abs=0.01)
    assert not drills[4]["through"] and drills[4]["depth"] == pytest.approx(8, abs=0.01)
    assert "sharp_corner" in {w["code"] for w in p["warnings"]}  # La caja tiene las esquinas vivas
    assert "unreachable" not in {w["code"] for w in p["warnings"]}
    low, high = np.array(p["stock"]["low"]), np.array(p["stock"]["high"])
    assert (np.sort(high - low) > np.array([20, 40, 60])).all() and 0 < p["wasted_percent"] < 60


def test_rounded_pocket_has_no_sharp_corner_warning(add, one):
    pocket = Box(16, 20, 12)
    pocket = fillet(pocket.edges().filter_by(Axis.Z), 3)
    add(Box(60, 40, 20) - Pos(-15, 0, 10) * pocket)
    assert "sharp_corner" not in {w["code"] for w in one()["warnings"]}


def test_hidden_groove_is_reported(add, one):
    """Una ranura en T cerrada por dentro no se alcanza desde ningún lado."""
    add(Box(60, 40, 30) - Box(30, 20, 10) - Pos(0, 0, 10) * Box(8, 8, 12))
    p = one()
    found = next(w for w in p["warnings"] if w["code"] == "unreachable")
    assert found["faces"]


def test_small_steps_of_a_shaft_are_reachable(add, one):
    up = (Align.CENTER, Align.CENTER, Align.MIN)
    add(Cylinder(9, 60, align=up) + Pos(0, 0, 60) * Cylinder(7, 110, align=up) + Pos(0, 0, 170) * Cylinder(5, 50, align=up))
    p = one()
    assert p["process"] == "turn"
    assert "unreachable" not in {w["code"] for w in p["warnings"]}


def test_shaft_is_turned_from_standard_bar(add, one):
    """El eje está tumbado en X: el marco lo pone en Z y el taladro de través sigue siendo de través."""
    shaft = Rot(0, 90, 0) * (Cylinder(9, 80) + Pos(0, 0, 45) * Cylinder(5.2, 10))
    add(shaft - Pos(20, 0, 0) * Cylinder(2, 40), "steel")
    p = one()
    assert p["process"] == "turn" and p["stock"]["size"][0] == 18 and p["stock"]["size"][2] == pytest.approx(94, abs=0.1)
    assert [o["op"] for o in p["operations"]] == ["turn", "drill"]
    drill = p["operations"][1]
    assert drill["from"][1] != "z" and drill["holes"][0]["diameter"] == 4


@pytest.mark.parametrize(("shape", "process"), [(lambda: Box(80, 60, 3) - Cylinder(5, 10), "laser"), (lambda: Box(200, 10, 10), "saw")])
def test_sheet_and_bar(add, one, shape, process):
    add(shape(), "steel")
    assert one()["process"] == process


def test_deciding_updates_the_guide_and_undoes(add, one, run, rt):
    add(Box(30, 30, 30))
    run("making.set_process", parts=["p"], process="print")
    assert one()["process"] == "print" and not one()["proposal"] and rt.project.document.parts["p"].supply == "print"
    run("project.undo")
    assert one()["process"] == "mill" and rt.project.document.parts["p"].supply is None
    res = rt.bus.execute("making.set_process", {"parts": ["p"], "process": "turn"})
    assert not res.ok and res.error["code"] == "process_unfit"
    # Si alguien decide otra cosa en la guía, manda lo último.
    run("making.set_process", parts=["p"], process="print")
    run("guide.assign", parts=["p"], supply="buy")
    assert one()["process"] == "buy" and one()["operations"] == []


def test_own_operations_keep_their_holes(add, one, run):
    add(Box(40, 30, 10) - Cylinder(2.5, 10))
    run("making.set_operations", parts=["p"], operations=[{"op": "drill", "from": "+z", "title": "Agujero"}, {"op": "hand", "title": "Roscar M6", "tool": "Macho M6"}])
    p = one()
    assert p["edited"] and [o["title"] for o in p["operations"]] == ["Agujero", "Roscar M6"] and p["operations"][0]["holes"][0]["diameter"] == 5
    run("making.set_operations", parts=["p"], operations=[])
    assert not one()["edited"] and one()["operations"][0]["op"] == "mill"


def test_sample_vise(prensa, run):
    pieces = {r["name"]: r for r in run("making.get")["pieces"]}
    assert pieces["Husillo"]["process"] == "turn" and pieces["Base"]["process"] == "mill"
    bolt = next(v for k, v in pieces.items() if k.startswith("Tornillo"))
    assert bolt["process"] == "buy" and bolt["quantity"] == 4
    assert run("making.show")["shown"] and prensa.project.session.mode == "making"
    assert prensa.bus.execute("making.show", {"part": bolt["parts"][0]}).error["code"] == "part_bought"


def test_reading_the_plan_does_not_stop_everything_else(prensa, run, monkeypatch):
    """La primera vez mira cada pieza y tarda segundos: mientras, los demás comandos tienen que poder entrar."""
    from agent3d.plugins import making

    free = []

    def look(project, doc):
        free.append(not prensa.bus.lock._is_owned())
        return []

    monkeypatch.setattr(making, "rows", look)
    run("making.get")
    assert free == [True]
