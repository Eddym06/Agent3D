"""Recetas: volúmenes contra cuentas a mano, sitio y copias, mallas, piezas nuevas, repetición y lo que debe negarse sin tocar nada."""

from __future__ import annotations

import math

import numpy as np
import pytest
import trimesh
from build123d import Box, Cylinder, Pos

from agent3d.core.models import Part, Pose
from agent3d.plugins.importer.mesh_regions import build as describe

PI = math.pi


@pytest.fixture
def add(rt):
    def _add(shape, pid="p", pose=None, mesh=False):
        if mesh:
            m, faces = describe(np.asarray(shape.vertices, float), np.asarray(shape.faces, np.int64))
            geo = rt.project.geometry.add_mesh(m, "Malla", faces=faces)
        else:
            geo = rt.project.geometry.add(shape, "Bloque")

        def put(doc):
            doc.geometries[geo.id] = geo
            doc.parts[pid] = Part(id=pid, name=f"Bloque {pid}", geometry=geo.id, pose=pose or Pose(), home=pose or Pose())

        rt.edit("Añadir", put)
        return geo

    return _add


@pytest.fixture
def geo(rt):
    return lambda pid="p": rt.project.document.geometries[rt.project.document.parts[pid].geometry]


@pytest.fixture
def make(run, add, geo):
    """Volumen que añade (o quita) una receta sobre un bloque de 60 × 40 × 20 centrado, con la cara de arriba en Z 10."""
    def _make(*ops, shape=None):
        add(shape or Box(60, 40, 20))
        was = geo().volume
        run("shape.build", part="p", ops=list(ops))
        return geo().volume - was

    return _make


@pytest.fixture
def code(rt):
    def _code(command, **params):
        res = rt.bus.execute(command, params)
        assert not res.ok, res.result
        return res.error["code"]

    return _code


TOP = [5, 5, 10]


@pytest.mark.parametrize(("op", "volume"), [
    ({"shape": "box", "size": [10, 8, 5]}, 400),
    ({"shape": "box", "size": [10, 8], "h": 5, "r": 2}, 400 - (4 - PI) * 4 * 5),
    ({"shape": "cylinder", "d": 10, "h": 5}, PI * 25 * 5),
    ({"shape": "cone", "d": 10, "d2": 4, "h": 5}, PI * 5 * (25 + 10 + 4) / 3),
    ({"shape": "sphere", "d": 10}, PI * 1000 / 12),
    ({"shape": "prism", "sides": 6, "across": 10, "h": 5}, 100 * math.sqrt(3) / 2 * 5),
    ({"shape": "slot", "length": 20, "width": 6, "h": 5}, (14 * 6 + PI * 9) * 5),
    ({"shape": "profile", "points": [[0, 0], [10, 0], [0, 10]], "h": 5}, 250),
    ({"shape": "revolve", "points": [[2, 0], [5, 0], [5, 4], [2, 4]]}, PI * 21 * 4),
    ({"shape": "loft", "points": [[-5, -5], [5, -5], [5, 5], [-5, 5]], "points2": [[-2, -2], [2, -2], [2, 2], [-2, 2]], "h": 6}, 6 * (100 + 16 + 40) / 3),
])
def test_every_shape_adds_and_cuts_its_volume(make, run, geo, op, volume):
    """Encima de la cara de arriba suma su volumen, y restado desde la misma cara quita el mismo."""
    assert make({"op": "add", "on": TOP, "at": [0, 0, 10], **op}) == pytest.approx(volume, rel=2e-3)
    run("project.undo")
    run("shape.build", part="p", ops=[{"op": "cut", "on": TOP, "at": [0, 0, 10], **op}])
    assert geo().volume == pytest.approx(48000 - volume, rel=1e-4)


def test_tube_follows_its_path(run, geo):
    bend = {"op": "add", "shape": "tube", "path": [[0, 0, 0], [0, 0, 30], [40, 0, 30]], "d": 6, "bend": 8, "hole": 4}
    pid = run("shape.create", name="Tubo", ops=[bend])["part"]
    assert geo(pid).volume == pytest.approx(PI * 5 * (22 + 32 + 8 * PI / 2), rel=1e-3)


def test_text_is_raised_and_engraved(make):
    assert make({"op": "add", "shape": "text", "text": "Ñ8", "size": 10, "h": 1, "on": TOP}) > 20


def test_directions_match_who_looks_at_the_face(make, geo):
    """En una pared vertical, x va a la derecha e y hacia arriba: un perfil más alto por la derecha queda más alto por la derecha."""
    make({"op": "add", "shape": "profile", "points": [[0, 0], [10, 0], [10, 8]], "h": 5, "on": [0, -20, 0], "at": [0, -20, 0]})
    new = [f for f in geo().faces if f.center[1] == pytest.approx(-25)]
    assert len(new) == 1 and new[0].center[0] == pytest.approx(20 / 3) and new[0].center[2] == pytest.approx(8 / 3)


def test_points_are_in_the_world(run, add, geo):
    """Con la pieza girada y movida, los puntos siguen siendo los del mundo."""
    s = math.sin(math.pi / 4)
    add(Box(60, 40, 20), pose=Pose(position=(100, 0, 0), quat=(0, 0, s, s)))  # 90° en Z: el largo va en Y
    run("shape.build", part="p", ops=[{"op": "add", "shape": "box", "size": [4, 10, 3], "at": [100, 25, 10]}])
    top = max(geo().faces, key=lambda f: f.center[2])
    assert top.area == pytest.approx(40) and top.center == pytest.approx((25, 0, 13), abs=1e-6)


@pytest.mark.parametrize(("repeat", "count"), [
    ({"line": [10, 0, 0], "count": 3}, 3), ({"circle": [0, 0, 0], "count": 6}, 6), ({"circle": [0, 0, 0], "count": 3, "angle": 90}, 3), ({"mirror": [1, 0, 0]}, 2),
    ([{"line": [8, 0, 0], "count": 3}, {"line": [0, 9, 0], "count": 2}], 6)])
def test_copies(make, repeat, count):
    assert make({"op": "hole", "d": 4, "on": TOP, "at": [-12, -8, 10], "repeat": repeat}) == pytest.approx(-count * PI * 4 * 20)


@pytest.mark.parametrize(("hole", "volume"), [
    ({"screw": "M4"}, PI * 2.25**2 * 20), ({"screw": "M4", "kind": "tap", "depth": 8}, PI * 1.65**2 * 8), ({"screw": "M3", "kind": "insert"}, PI * 4 * 6.7),
    ({"screw": "M4", "head": "counterbore"}, PI * (2.25**2 * 15.6 + 16 * 4.4)),
    ({"screw": "M4", "kind": "nut"}, PI * 2.25**2 * 16.5 + 7.3**2 * math.sqrt(3) / 2 * 3.5)])
def test_holes_for_screws(make, hole, volume):
    assert make({"op": "hole", "on": TOP, "at": [0, 0, 10], **hole}) == pytest.approx(-volume, rel=1e-6)


def test_shaft_changes_its_diameter(run, add, geo, code):
    add(Cylinder(10, 5) + Pos(0, 0, 10) * Cylinder(4, 20))  # Cabeza de Ø20 y vástago de Ø8, de Z 0 a 20
    base = geo().volume
    run("shape.build", part="p", ops=[{"op": "resize", "face": [4, 0, 15], "d": 6}])
    assert base - geo().volume == pytest.approx(PI * 7 * 17.5)
    run("project.undo")
    run("shape.build", part="p", ops=[{"op": "resize", "face": [4, 0, 15], "d": 12}])
    assert geo().volume - base == pytest.approx(PI * 20 * 17.5)
    assert code("shape.build", part="p", ops=[{"op": "resize", "face": [0, 0, 20], "d": 5}]) == "not_a_cylinder"


@pytest.mark.parametrize(("screw", "d", "long", "inner"), [("M8", 8, 12, False), ("M4", 4, 8, False), ("M3", 3, 6, False), ("M12", 12, 14, False), ("M8", 6.8, 12, True), ("M5", 4.2, 10, True)])
def test_real_threads(run, add, geo, screw, d, long, inner):
    """La rosca de verdad deja la mitad del filete: el volumen es el del cilindro medio (exterior), o el del surco (interior)."""
    big, pitch = float(screw[1:]), {"M3": 0.5, "M4": 0.7, "M5": 0.8, "M8": 1.25, "M12": 1.75}[screw]
    add(Box(20, 20, long) - Cylinder(d / 2, long) if inner else Cylinder(d / 2, long))
    was = geo().volume
    run("shape.build", part="p", ops=[{"op": "thread", "face": [d / 2, 0, 0], "screw": screw}])
    wide = pitch / 8 + (big - d) / 2 * math.tan(math.radians(30))  # Ancho medio del surco
    want = PI * (big**2 - d**2) / 4 * long * wide / pitch if inner else PI * (big**2 - (big - 0.6495 * pitch) ** 2) / 4 * long
    assert was - geo().volume == pytest.approx(want, rel=0.1)


def test_remove_a_round_then_move_the_face(run, add, geo, code):
    """Lo que antes había que llevar al CAD: el borde redondeado impedía mover la cara."""
    add(Box(60, 40, 20))
    run("shape.build", part="p", ops=[{"op": "round", "size": 3, "edges": [[30, 0, 10]]}])
    assert code("shape.build", part="p", ops=[{"op": "move_face", "face": TOP, "by": 5}]) == "face_slanted"
    off = 30 - 3 + 3 * math.sin(math.pi / 4), 0, 10 - 3 + 3 * math.sin(math.pi / 4)
    run("shape.build", part="p", ops=[{"op": "remove", "faces": [off]}, {"op": "move_face", "face": TOP, "by": 5}, {"op": "round", "size": 3, "edges": [[30, 0, 15]]}])
    assert geo().volume == pytest.approx(60 * 40 * 25 - (9 - PI * 9 / 4) * 40)


def test_last_rounds_what_the_step_before_made(make):
    boss = {"op": "add", "shape": "cylinder", "d": 10, "h": 8, "on": TOP, "at": [0, 0, 10]}
    assert make(boss, {"op": "chamfer", "size": 1, "last": True}) > PI * 25 * 8 - 40  # La base gana y la boca pierde


def test_hollow_draft_slice_scale_and_mirror(run, add, geo):
    add(Box(60, 40, 20))
    steps = [([{"op": "hollow", "wall": 2, "open": [TOP]}], 48000 - 56 * 36 * 18), ([{"op": "slice", "at": [10, 0, 0], "dir": [1, 0, 0]}], 40 * 40 * 20), ([{"op": "scale", "by": 1.5}], 48000 * 1.5**3),
             ([{"op": "slice", "at": [10, 0, 0], "dir": [1, 0, 0]}, {"op": "mirror", "dir": [1, 0, 0], "at": [10, 0, 0], "both": True}], 80 * 40 * 20)]
    for ops, volume in steps:
        run("shape.build", part="p", ops=ops)
        assert geo().volume == pytest.approx(volume), ops
        run("project.undo")
    run("shape.build", part="p", ops=[{"op": "draft", "faces": [[30, 0, 0]], "angle": 5, "at": [0, 0, -10]}])
    assert abs(geo().volume - 48000) == pytest.approx(math.tan(math.radians(5)) * 20 * 20 / 2 * 40, rel=1e-6)


def test_another_part_as_tool(run, add, geo):
    """Hueco para que entre otra pieza, con holgura; y la receta recuerda dónde estaba."""
    add(Box(60, 40, 20))
    add(Box(10, 10, 10), "q", pose=Pose(position=(0, 0, 10)))
    res = run("shape.build", part="p", ops=[{"op": "cut", "shape": "part", "part": "q", "gap": 0.5}])
    # Ampliar 0,5 mm por fuera redondea aristas y esquinas: en la mitad que entra quedan 4 aristas de arriba abajo, 4 del fondo y 4 esquinas.
    assert 48000 - geo().volume == pytest.approx(500 + 0.5 * (100 + 200) + PI * 0.25 / 4 * (4 * 5 + 40) + 4 * PI * 0.125 / 6, rel=1e-4)
    assert res["steps"][0]["volume_change_mm3"] < 0
    assert "q" in run("shape.changes")["parts"][0]["changes"][0]["params"]["others"]


def test_a_new_part(rt, run, geo, code):
    made = run("shape.create", name="Separador", ops=[{"op": "add", "shape": "cylinder", "d": 12, "h": 8, "at": [50, 0, 0]}, {"op": "hole", "screw": "M5", "at": [50, 0, 8], "dir": [0, 0, -1]}])
    assert geo(made["part"]).volume == pytest.approx(PI * (36 - 2.75**2) * 8) and geo(made["part"]).bbox_min[0] == pytest.approx(44)
    assert code("shape.create", name="X", ops=[{"op": "cut", "shape": "sphere", "d": 3, "at": [0, 0, 0]}]) == "recipe_invalid"
    two = [{"op": "add", "shape": "sphere", "d": 3, "at": [x, 0, 0]} for x in (0, 20)]
    assert code("shape.create", name="X", ops=two) == "broken_apart"


def test_meshes_are_cut_and_drilled(run, add, geo, code):
    add(trimesh.creation.box((60, 40, 20)), mesh=True)
    top = next(f.id for f in geo().faces if f.normal[2] > 0.99)
    run("shape.build", part="p", ops=[{"op": "hole", "screw": "M4", "on": top, "at": [0, 0, 10], "repeat": {"line": [15, 0, 0], "count": 2}}, {"op": "add", "shape": "box", "size": [10, 10, 5], "at": [-20, 0, 10]},
                                      {"op": "slice", "at": [25, 0, 0], "dir": [1, 0, 0]}])
    assert geo().source == "mesh" and geo().closed
    assert geo().volume == pytest.approx(55 * 40 * 20 + 500 - 2 * PI * 2.25**2 * 20, rel=1e-3)
    assert code("shape.build", part="p", ops=[{"op": "round", "size": 1, "edges": [[0, 20, 10]]}]) == "step_only"
    whole = geo().volume
    a, b = run("shape.split", part="p", normal=[1, 0, 0], at=[-5, 0, 0])["parts"]
    assert geo(a).volume + geo(b).volume == pytest.approx(whole, rel=1e-5) and geo(a).closed and geo(b).closed


@pytest.mark.parametrize(("ops", "error", "step"), [
    ([{"op": "add", "shape": "box", "size": [5, 5, 5], "at": [0, 0, 10]}, {"op": "cut", "shape": "sphere", "d": 3, "at": [0, 0, 90]}], "nothing_changes", 2),
    ([{"op": "add", "shape": "box", "size": [5, 5, 5], "at": [0, 0, 40]}], "broken_apart", None),
    ([{"op": "cut", "shape": "box", "size": [100, 100], "at": [0, 0, -50]}], "nothing_left", 1),
    ([{"op": "add", "shape": "box", "size": [5, 5, 5]}], "recipe_invalid", 1),
    ([{"op": "add", "shape": "cylinder", "size": 5, "h": 3, "at": [0, 0, 0]}], "recipe_invalid", 1),
    ([{"op": "explota"}], "recipe_invalid", 1),
    ([{"op": "hole", "d": 3, "on": [0, 0, 55]}], "point_off", 1),
    ([{"op": "hole", "d": 1, "on": TOP, "repeat": [{"line": [1, 0, 0], "count": 30}, {"line": [0, 1, 0], "count": 30}]}], "too_many", 1),
    ([{"op": "add", "shape": "profile", "points": [[0, 0], [10, 10], [10, 0], [0, 10]], "h": 2, "at": [0, 0, 10]}], "outline_crossed", 1),
    ([{"op": "round", "size": 40, "edges": [[30, 0, 10]]}], "retouch_failed", 1)])
def test_a_bad_recipe_changes_nothing(rt, add, geo, ops, error, step):
    add(Box(60, 40, 20))
    was = geo().id
    res = rt.bus.execute("shape.build", {"part": "p", "ops": ops})
    assert not res.ok and res.error["code"] == error, res.error
    assert step is None or res.error["details"]["step"] == step
    assert geo().id == was


def test_preview_undo_and_the_list(run, add, geo):
    was = add(Box(60, 40, 20)).id
    ops = [{"op": "hole", "d": 5, "on": TOP}]
    assert run("shape.build", part="p", ops=ops, preview=True)["volume_after_mm3"] < 48000 and geo().id == was
    run("shape.build", part="p", ops=ops)
    assert run("shape.changes")["parts"][0]["changes"][0]["op"] == "recipe"
    run("project.undo")
    assert geo().id == was


def test_the_recipe_is_repeated_on_a_new_version(rt, run, add, geo):
    """Llega un STEP con la pieza 4 mm más larga: la receta busca la cara por su sitio y se repite entera."""
    add(Box(60, 40, 20))
    top = next(f.id for f in geo().faces if f.normal[2] > 0.99)
    run("shape.build", part="p", ops=[{"op": "add", "shape": "cylinder", "d": 10, "h": 5, "on": top, "at": [0, 0, 10]}, {"op": "hole", "screw": "M4", "on": [0, 0, 15], "at": [0, 0, 15]}])
    longer = rt.project.geometry.add(Box(64, 40, 20), "Bloque")

    def arrive(doc):
        doc.geometries[longer.id] = longer
        doc.parts["p"].geometry = longer.id
        doc.ext["retouch"]["parts"]["p"]["pending"] = True

    rt.edit("Otra versión", arrive)
    res = run("shape.reapply", part="p")
    assert len(res["done"]) == 1 and not res["skipped"]
    assert geo().volume == pytest.approx(64 * 40 * 20 + PI * 25 * 5 - PI * 2.25**2 * 25)


def test_text_size_is_the_height_of_a_capital(make, run, geo):
    make({"op": "add", "shape": "text", "text": "H", "size": 8, "h": 1, "on": TOP, "at": [0, 0, 10]})
    letter = [f for f in geo().faces if f.kind == "plane" and f.normal and f.normal[1] > 0.99 and f.center[2] > 10]
    assert max(f.center[1] for f in letter) == pytest.approx(4, abs=0.02)


def test_a_cut_that_falls_outside_is_told(run, add):
    add(Box(60, 40, 20))
    slot = {"op": "cut", "shape": "slot", "length": 50, "width": 8, "h": 4, "on": TOP, "at": [0, 0, 10]}
    assert not run("shape.build", part="p", ops=[slot], preview=True)["warnings"]
    assert any("%" in w for w in run("shape.build", part="p", ops=[slot | {"turn": 90}], preview=True)["warnings"])


def test_every_edge_at_once(run, add, geo, code):
    add(Box(60, 40, 20))
    assert run("shape.round_edges", part="p", size=2, all=True, preview=True)["volume_after_mm3"] < geo().volume
    run("shape.build", part="p", ops=[{"op": "chamfer", "size": 2, "all": True}])
    assert len(geo().faces) == 26
    assert code("shape.round_edges", part="p", size=40, all=True) == "retouch_failed"


def test_a_threaded_hole_is_one_hole(run, add, code):
    add(Box(60, 40, 20))
    run("shape.build", part="p", ops=[{"op": "hole", "screw": "M8", "kind": "tap", "on": TOP, "at": [0, 0, 10]}, {"op": "thread", "face": [3.4, 0, 0], "screw": "M8"}])
    found = run("shape.holes", part="p")["holes"]
    assert len(found) == 1 and found[0]["threaded"] and found[0]["depth"] > 15
    assert code("shape.edit_hole", part="p", face=found[0]["face"], diameter=10) == "threaded_hole"


def test_smooth_edges_are_skipped_and_the_limit_is_named(run, rt, add, geo, code):
    add(Box(60, 40, 20))
    run("shape.build", part="p", ops=[{"op": "round", "size": 4, "edges": [[30, 20, 0]]}])
    rows = run("measure.entities", part="p", what="edges", limit=100)["entities"]
    soft = [e["edge"] for e in rows if e["kind"] == "line" and abs(e["length_mm"] - 20) < 1e-6 and (abs(e["center"][0] - 26) < 1e-3 or abs(e["center"][1] - 16) < 1e-3)]
    assert len(soft) == 2 and code("shape.round_edges", part="p", edges=soft, size=1) == "already_smooth"
    run("shape.round_edges", part="p", all=True, size=1)
    add(Box(60, 40, 20) + Pos(0, 0, 11) * Box(60, 40, 2) + Pos(0, 0, 10.5) * Box(70, 50, 1), pid="q")
    error = rt.bus.execute("shape.round_edges", {"part": "q", "all": True, "size": 3}).error
    assert error["code"] == "retouch_failed" and error["details"]["limited_by"]
