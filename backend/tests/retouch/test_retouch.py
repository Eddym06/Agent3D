"""Retoques de piezas STEP: volúmenes contra cuentas a mano, lo que apunta a las caras, versiones nuevas del archivo y casos que deben negarse."""

from __future__ import annotations

import math
from pathlib import Path

import pytest
from build123d import Axis, Box, Compound, Cylinder, Pos, Rot, Sphere, export_step, fillet, import_step

from agent3d.core.models import Part, Pose
from agent3d.plugins.retouch import solid


def plate():
    """60 × 40 × 20 con un paso de Ø6 y cabeza de Ø12 × 5 en X 10, y un ciego de Ø8 × 10 en X −15."""
    return Box(60, 40, 20) - Pos(10, 0, 0) * Cylinder(3, 20) - Pos(10, 0, 7.5) * Cylinder(6, 5) - Pos(-15, 5, 5) * Cylinder(4, 10)


@pytest.fixture
def add(rt):
    def _add(shape, *ids, pose=None):
        geo = rt.project.geometry.add(shape, "Placa")

        def put(doc):
            doc.geometries[geo.id] = geo
            for pid in ids or ("p",):
                doc.parts[pid] = Part(id=pid, name=f"Placa {pid}", geometry=geo.id, material="aluminum", pose=pose or Pose(), home=pose or Pose())

        rt.edit("Añadir", put)
        return geo

    return _add


@pytest.fixture
def vol(rt):
    return lambda pid="p": rt.project.document.geometries[rt.project.document.parts[pid].geometry].volume


@pytest.fixture
def code(rt):
    def _code(name, **params):
        res = rt.bus.execute(name, params)
        assert not res.ok, res.result
        return res.error["code"]

    return _code


def face(run, diameter, pid="p"):
    return next(s["face"] for h in run("shape.holes", part=pid)["holes"] for s in h["steps"] if s.get("diameter") == pytest.approx(diameter))


def flat(rt, normal, pid="p"):
    g = rt.project.document.geometries[rt.project.document.parts[pid].geometry]
    return max((f for f in g.faces if f.kind == "plane" and sum(a * b for a, b in zip(f.normal, normal, strict=True)) > 0.99), key=lambda f: f.area).id


# --- Agujeros ---------------------------------------------------------------------------------------


def test_holes_are_read_with_their_steps(add, run):
    add(plate())
    small, big = run("shape.holes", part="p")["holes"]
    assert small["through"] and small["depth"] == 20 and [s["diameter"] for s in small["steps"]] == [6, 12]
    assert not big["through"] and big["depth"] == 10 and big["diameter"] == 8


@pytest.mark.parametrize(("old", "new", "depth"), [(6, 8, 15), (6, 5, 15), (8, 9.5, 10), (8, 3, 10), (12, 14, 5)])
def test_resizing_changes_only_that_step(add, run, vol, old, new, depth):
    add(plate())
    before = vol()
    out = run("shape.edit_hole", part="p", face=face(run, old), diameter=new)
    assert vol() - before == pytest.approx(math.pi / 4 * (old**2 - new**2) * depth, rel=1e-6)
    assert out["face"] == face(run, new)  # Sirve para encadenar otro retoque.


def test_fill_and_undo(add, run, vol):
    add(plate())
    before = vol()
    run("shape.edit_hole", part="p", face=face(run, 6), fill=True)
    assert vol() - before == pytest.approx(math.pi * (9 * 15 + 36 * 5), rel=1e-6) and len(run("shape.holes", part="p")["holes"]) == 1
    run("project.undo")
    assert vol() == pytest.approx(before) and not run("shape.changes")["parts"]


def test_move_keeps_the_hole_whole(add, run, vol):
    add(plate())
    before = vol()
    out = run("shape.edit_hole", part="p", face=face(run, 6), move=[5, -3, 0])
    assert vol() == pytest.approx(before, rel=1e-6) and out["inside"] == pytest.approx(1, abs=1e-3)
    assert run("shape.holes", part="p")["holes"][0]["start"][:2] == [15, -3]


def test_move_uses_world_axes(add, run):
    add(plate(), pose=Pose(position=(100, 0, 0), quat=(0, 0, math.sqrt(0.5), math.sqrt(0.5))))  # Girada 90° en Z
    before = run("shape.holes", part="p")["holes"][0]["start"]
    run("shape.edit_hole", part="p", face=face(run, 6), move=[0, 5, 0])
    now = run("shape.holes", part="p")["holes"][0]["start"]
    assert [round(b - a, 3) for a, b in zip(before, now, strict=True)] == [0, 5, 0]


def test_hole_that_leaves_the_part_is_told(add, run):
    add(plate())
    out = run("shape.edit_hole", part="p", face=face(run, 6), move=[18, 0, 0])
    assert out["inside"] < 0.95 and "fuera" in out["warnings"][0]


def test_hole_on_a_slanted_exit(add, run, vol):
    wedge = Box(40, 40, 30) - Pos(0, 0, 20) * Rot(0, 20, 0) * Box(100, 100, 20)
    add(wedge - Cylinder(3, 60))
    solid_volume = wedge.volume
    run("shape.edit_hole", part="p", face=face(run, 6), diameter=10)
    height = (solid_volume - vol()) / (math.pi * 25)  # El corte inclinado pasa por el eje: vale la altura media.
    before = vol()
    run("shape.edit_hole", part="p", face=face(run, 10), diameter=4)
    assert vol() - before == pytest.approx(math.pi * (25 - 4) * height, rel=1e-4)


def test_enlarging_does_not_touch_the_wall_in_front(add, run, vol):
    fork = Box(60, 20, 40) - Pos(0, 0, 5) * Box(20, 20, 40) - Pos(-20, 0, 5) * Rot(0, 90, 0) * Cylinder(3, 20)
    add(fork)
    before = vol()
    run("shape.edit_hole", part="p", face=face(run, 6), diameter=9)
    assert before - vol() == pytest.approx(math.pi / 4 * (81 - 36) * 20, rel=1e-6)


def test_new_hole_for_a_screw(rt, add, run, vol):
    add(plate())
    before = vol()
    out = run("shape.add_hole", part="p", face=flat(rt, (0, 0, 1)), at=[22, 12, 10], screw="M3", head="counterbore")
    assert before - vol() == pytest.approx(math.pi * (1.7**2 * 20 + (3.25**2 - 1.7**2) * 3.4), rel=1e-6)
    assert out["through"] and out["diameter"] == 3.4 and "M3" in out["change"]


def test_new_hole_stops_at_the_first_wall(add, run, vol):
    add(Box(40, 40, 40) - Box(30, 30, 30))
    before = vol()
    out = run("shape.add_hole", part="p", at=[0, 0, 20], direction=[0, 0, -1], diameter=6)
    assert out["depth"] == 5 and before - vol() == pytest.approx(math.pi * 9 * 5, rel=1e-6)


def test_countersink_and_blind(rt, add, run, vol):
    add(Box(40, 40, 20))
    before = vol()
    run("shape.add_hole", part="p", face=flat(rt, (0, 0, 1)), at=[0, 0, 10], diameter=4, depth=8, head="countersink", head_diameter=8)
    assert before - vol() == pytest.approx(math.pi * 4 * 8 + math.pi * 2 * (16 + 8 + 4) / 3 - math.pi * 4 * 2, rel=1e-6)


# --- Bordes, caras y cortes -------------------------------------------------------------------------


def test_round_and_chamfer(rt, add, run, vol, code):
    add(Box(40, 30, 20))
    top, side = flat(rt, (0, 0, 1)), flat(rt, (1, 0, 0))
    run("shape.round_edges", part="p", faces=[top, side], size=2)
    assert 24000 - vol() == pytest.approx((4 - math.pi) * 30, rel=1e-6)
    run("project.undo")
    assert run("shape.round_edges", part="p", faces=[top], size=1, chamfer=True)["edges"] == 4
    assert 24000 - vol() == pytest.approx(0.5 * 140 - 4 / 3, rel=1e-6)


def test_too_big_a_radius_says_what_fits(rt, add):
    add(Box(40, 30, 10))
    res = rt.bus.execute("shape.round_edges", {"part": "p", "faces": [flat(rt, (0, 0, 1)), flat(rt, (1, 0, 0))], "size": 25})
    assert res.error["code"] == "retouch_failed" and 9.5 < res.error["details"]["largest"] <= 10.01
    again = rt.bus.execute("shape.round_edges", {"part": "p", "faces": [flat(rt, (0, 0, 1)), flat(rt, (1, 0, 0))], "size": 90})
    assert abs(again.error["details"]["largest"] - res.error["details"]["largest"]) <= 0.1


def test_one_face_leaves_its_holes_alone(rt, add, run, vol):
    add(plate())
    before = vol()
    assert run("shape.round_edges", part="p", faces=[flat(rt, (0, 0, 1))], size=1, chamfer=True)["edges"] == 4
    assert before - vol() == pytest.approx(0.5 * 200 - 4 / 3, rel=1e-6)


def test_face_moves_out_and_in(rt, add, run, vol):
    add(plate())
    before, area = vol(), 60 * 40 - math.pi * 9
    run("shape.move_face", part="p", face=flat(rt, (0, 0, -1)), distance=3)  # El paso de Ø6 se alarga con ella.
    assert vol() - before == pytest.approx(area * 3, rel=1e-6)
    assert run("shape.holes", part="p")["holes"][0]["depth"] == 23
    run("shape.move_face", part="p", face=flat(rt, (0, 0, -1)), distance=-5)
    assert vol() - before == pytest.approx(-area * 2, rel=1e-6)


def test_split_with_pins(rt, add, run, vol):
    add(Box(120, 30, 20))
    out = run("shape.split", part="p", normal=[1, 0, 0])
    a, b = out["parts"]
    assert len(out["pins"]) == 2 and vol(a) + vol(b) == pytest.approx(72000 - 2 * math.pi * 2.6**2 * 17, rel=1e-6)
    d = rt.project.document
    assert {d.parts[a].name, d.parts[b].name} == {"Placa p (A)", "Placa p (B)"} and sum(j.type == "fixed" for j in d.joints.values()) == 3
    clash = rt.jobs.wait(run("parts.check_collisions").id, 60).result
    assert clash["checked_parts"] == 4 and clash["overlaps"] == 0
    run("project.undo")
    assert list(rt.project.document.parts) == ["p"] and vol() == pytest.approx(72000)


def test_split_without_room_for_pins(add, run):
    add(Box(60, 4, 4))
    out = run("shape.split", part="p", normal=[1, 0, 0])
    assert out["pins"] == [] and "pasadores" in out["warnings"][0]


# --- Lo que debe negarse ----------------------------------------------------------------------------


def test_refusals(rt, add, run, code):
    body = fillet(Box(40, 40, 20).edges().filter_by(Axis.Z), 5)
    add(body - Pos(0, 0, 0) * Cylinder(4, 20))
    round_ = next(f.id for f in next(iter(rt.project.document.geometries.values())).faces if f.radius == pytest.approx(5))
    assert code("shape.edit_hole", part="p", face=round_, diameter=8) == "not_a_hole"
    assert code("shape.edit_hole", part="p", face="f_nada", diameter=8) == "face_not_found"
    assert code("shape.edit_hole", part="p", face=face(run, 8), diameter=8) == "nothing_changes"
    assert code("shape.edit_hole", part="p", face=face(run, 8), diameter=9, fill=True) == "one_change"
    assert code("shape.edit_hole", part="p", face=face(run, 8), move=[0, 0, 3]) == "move_along_axis"
    assert code("shape.move_face", part="p", face=flat(rt, (1, 0, 0)), distance=2) == "face_slanted"
    assert code("shape.add_hole", part="p", at=[0, 0, 40], direction=[0, 0, -1], diameter=3) == "not_on_surface"
    assert code("shape.split", part="p", normal=[1, 0, 0], at=[90, 0, 0]) == "split_misses"
    assert code("shape.move_face", part="p", face=flat(rt, (0, 0, 1)), distance=-20) == "retouch_failed"


def test_breaking_apart_is_refused(rt, add, code):
    add(Box(40, 10, 10))
    assert code("shape.add_hole", part="p", at=[0, 0, 5], direction=[0, 0, -1], diameter=14) == "broken_apart"


def test_meshes_are_refused(prensa, run, code, tmp_path):
    from build123d import export_stl

    path = prensa.home / "subidas" / "bola.stl"
    export_stl(Sphere(10), str(path))
    prensa.jobs.wait(run("import.mesh", paths=[str(path)], unit="mm", mode="merge").id, 60)
    pid = next(p.id for p in prensa.project.document.parts.values() if prensa.project.document.geometries[p.geometry].source == "mesh")
    assert code("shape.holes", part=pid) == "brep_missing"


# --- Alrededor --------------------------------------------------------------------------------------


def test_preview_changes_nothing(rt, add, run):
    add(plate())
    revision = rt.project.revision
    out = run("shape.edit_hole", part="p", face=face(run, 6), diameter=8, preview=True)
    assert rt.project.revision == revision and out["geometry_after"] != out["geometry_before"]
    assert rt.project.geometry.mesh(out["geometry_after"]).triangles.size  # El visor puede enseñarla.


def test_equal_parts(rt, add, run):
    add(plate(), "p", "q")
    out = run("shape.edit_hole", part="p", face=face(run, 6), diameter=7)
    assert out["equal_parts"] == ["q"]
    run("project.undo")
    run("shape.edit_hole", part="p", face=face(run, 6), diameter=7, equal=True)
    d = rt.project.document
    assert d.parts["p"].geometry == d.parts["q"].geometry and len(run("shape.changes")["parts"]) == 2


def test_measures_follow_the_face(rt, add, run):
    add(plate())
    m = run("measure.add", name="Paso", refs=[{"part": "p", "face": face(run, 6)}])
    run("shape.edit_hole", part="p", face=face(run, 6), diameter=7)
    assert face(run, 7) in str(rt.project.document.ext["measure"]), m


def test_real_part_from_a_step(prensa, run):
    """El punto medio de la pared cambia de lado al rehacerla: la cara se sigue reconociendo."""
    hole = max(run("shape.holes", part="p_bracket")["holes"], key=lambda h: h["diameter"])
    m = run("measure.add", name="Paso", refs=[{"part": "p_bracket", "face": hole["face"]}])
    out = run("shape.edit_hole", part="p_bracket", face=hole["face"], diameter=16)
    assert out["face"] and out["face"] in str(prensa.project.document.ext["measure"]), m


def test_save_and_open(rt, add, run, vol, tmp_path):
    add(plate())
    run("shape.edit_hole", part="p", face=face(run, 6), diameter=7)
    v = vol()
    path = rt.home / "proyectos" / "r.a3d"
    run("project.save", path=str(path))
    run("project.open", path=str(path))
    assert vol() == pytest.approx(v) and run("shape.changes")["parts"][0]["changes"][0]["text"].startswith("Agujero de Ø6 a Ø7")
    run("shape.edit_hole", part="p", face=face(run, 7), diameter=6)


def test_export_is_a_real_step(rt, add, run):
    add(plate(), "p", pose=Pose(position=(100, 0, 0)))
    run("shape.edit_hole", part="p", face=face(run, 6), diameter=7)
    out, again = run("shape.export"), run("shape.export")
    back = import_step(out["file"])
    assert back.volume == pytest.approx(rt.project.document.geometries[rt.project.document.parts["p"].geometry].volume, rel=1e-6)
    assert back.bounding_box().center().X == pytest.approx(100) and out["file"] != again["file"]
    assert import_step(run("shape.export", in_place=False)["file"]).bounding_box().center().X == pytest.approx(0)


# --- Llega otra versión del STEP --------------------------------------------------------------------


@pytest.fixture
def step(rt, run):
    def _step(shape, mode="replace") -> dict:
        path: Path = rt.home / "subidas" / "diseno.step"
        shape.label = "Placa"
        other = Pos(0, 80, 0) * Box(10, 10, 10)
        other.label = "Taco"
        export_step(Compound(label="diseno", children=[shape, other]), str(path))
        done = rt.jobs.wait(run("import.step", path=str(path), mode=mode, **({"discard": True} if mode == "replace" else {})).id, 120)
        assert done.status == "done", done.error
        return done.result

    return _step


def by_name(rt, name):
    return next(p.id for p in rt.project.document.parts.values() if p.name == name)


def test_unchanged_in_the_file_keeps_the_retouch(rt, run, step, vol):
    step(plate())
    pid = by_name(rt, "Placa")
    run("shape.edit_hole", part=pid, face=face(run, 6, pid), diameter=7)
    v = vol(pid)
    out = step(plate(), "revise")
    assert vol(pid) == pytest.approx(v) and out["revision"]["retouches_pending"] == []


def test_changed_in_the_file_can_be_reapplied(rt, run, step, vol, code):
    step(plate())
    pid = by_name(rt, "Placa")
    run("shape.edit_hole", part=pid, face=face(run, 6, pid), diameter=7)
    run("shape.add_hole", part=pid, face=flat(rt, (0, 0, 1), pid), at=[22, 12, 10], screw="M3")
    fresh = plate() - Pos(-25, -15, 0) * Cylinder(2, 20)
    volume = fresh.volume
    out = step(fresh, "revise")
    assert out["revision"]["retouches_pending"][0]["part"] == pid and vol(pid) == pytest.approx(volume, rel=1e-6)
    done = run("shape.reapply", part=pid)
    assert len(done["done"]) == 2 and not done["skipped"]
    assert volume - vol(pid) == pytest.approx(math.pi / 4 * (49 - 36) * 15 + math.pi * 1.7**2 * 20, rel=1e-6)
    assert code("shape.reapply", part=pid) == "nothing_pending"
    assert len(run("shape.changes")["parts"][0]["changes"]) == 2


def test_reapply_skips_what_is_gone(rt, run, step):
    step(plate())
    pid = by_name(rt, "Placa")
    run("shape.edit_hole", part=pid, face=face(run, 6, pid), diameter=7)
    step(Box(60, 40, 22), "revise")
    done = run("shape.reapply", part=pid)
    assert not done["done"] and done["skipped"][0]["reason"] and not run("shape.changes")["parts"]


def test_solids_stay_valid(rt, add):
    """Un agujero ladeado, junto a un redondeo, con todas las operaciones seguidas."""
    body = fillet(Box(50, 40, 20).edges().filter_by(Axis.Z), 4) - Pos(12, 8, 0) * Cylinder(3, 20)
    g = rt.project.geometry.add(body, "x")
    i = next(k for k, f in enumerate(g.faces) if f.radius == pytest.approx(3))
    out, old = solid.resize_hole(body, g, i, 5)
    assert old == pytest.approx(6) and out.is_valid


def test_the_only_hole_needs_no_face(rt, add, run, vol, code):
    add(Box(30, 30, 10) - Cylinder(3, 10))
    before = vol()
    run("shape.edit_hole", part="p", diameter=8)
    assert before - vol() == pytest.approx(math.pi / 4 * (8**2 - 6**2) * 10, rel=1e-6)
    add(plate(), "q")
    res = rt.bus.execute("shape.edit_hole", {"part": "q", "diameter": 9})
    assert res.error["code"] == "which_hole" and {h["diameter"] for h in res.error["details"]["holes"]} == {6, 8, 12}
    add(Box(10, 10, 10), "r")
    assert code("shape.edit_hole", part="r", diameter=2) == "no_holes"
    add(Box(30, 30, 20) - Cylinder(3, 20) - Pos(0, 0, 7.5) * Cylinder(6, 5), "s")
    assert code("shape.edit_hole", part="s", diameter=7) == "which_hole", "dos tramos: no se adivina cuál"
    run("shape.edit_hole", part="s", fill=True)
