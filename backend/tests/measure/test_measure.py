"""Medidas contra valores conocidos por construcción, exactas y sobre malla."""

from __future__ import annotations

import math

import numpy as np
import pytest
from build123d import Box, Cone, Cylinder, Pos, RegularPolygon, Rot, Sphere, extrude

from agent3d.core.models import Part, Pose
from agent3d.core.project import Project
from agent3d.plugins.measure.edges import edges


@pytest.fixture
def add(rt):
    def _add(pid, shape, pos=(0, 0, 0), quat=(0, 0, 0, 1), as_mesh=False):
        g = rt.project.geometry.add(shape, pid)
        if as_mesh:
            fine = rt.project.geometry.mesh(g.id, "fine")
            g = rt.project.geometry.add_mesh(fine, pid, faces=g.faces)

        def edit(doc):
            doc.geometries[g.id] = g
            pose = Pose(position=pos, quat=quat)
            doc.parts[pid] = Part(id=pid, name=pid, geometry=g.id, pose=pose, home=pose.model_copy())

        rt.edit("prueba", edit)
        return pid

    return _add


@pytest.fixture
def pick(run):
    """Busca una cara o arista por tipo y cercanía a un punto del mundo."""

    def _pick(part, kind, near, use="surface"):
        row = run("measure.entities", part=part, kinds=[kind], near=near, limit=1)["entities"][0]
        return {"part": part, "use": use, **{k: row[k] for k in ("face", "edge") if k in row}}

    return _pick


def take(run, *refs, kind="auto"):
    return run("measure.take", refs=list(refs), kind=kind)


def test_box_faces_edges_and_corners(run, add, pick):
    add("p_a", Box(40, 30, 20))
    left, right = pick("p_a", "plane", (-20, 0, 0)), pick("p_a", "plane", (20, 0, 0))
    out = take(run, left, right)
    assert out["value"] == pytest.approx(40, abs=1e-6) and out["exact"] and out["parallel_mm"] == pytest.approx(40)
    assert np.array(out["points"]) == pytest.approx(np.array([[-20, 0, 0], [20, 0, 0]]), abs=1e-6)  # Centrada, no en una esquina.
    assert take(run, left)["value"] == pytest.approx(600) and take(run, left)["unit"] == "mm2"
    assert take(run, pick("p_a", "line", (0, 15, 10)))["value"] == pytest.approx(40)
    assert take(run, left, pick("p_a", "plane", (0, 0, 10)), kind="angle")["value"] == pytest.approx(90)
    corners = take(run, {"part": "p_a", "point": [-20, -15, -10]}, {"part": "p_a", "point": [20, 15, 10]})
    assert corners["value"] == pytest.approx(math.sqrt(40**2 + 30**2 + 20**2)) and corners["delta_mm"] == pytest.approx([40, 30, 20])


def test_holes_axis_to_axis_and_diameters(run, add, pick):
    add("p_plate", Box(100, 60, 10) - Pos(-30, 10, 0) * Cylinder(4, 20) - Pos(25, -14, 0) * Cylinder(6.5, 20))
    a, b = pick("p_plate", "cylinder", (-30, 10, 0), "axis"), pick("p_plate", "cylinder", (25, -14, 0), "axis")
    out = take(run, a, b)
    assert out["value"] == pytest.approx(math.hypot(55, 24), abs=1e-6) and out["angle_deg"] == pytest.approx(0)
    assert out["points"][0] == pytest.approx([-30, 10, 0], abs=1e-6)
    rad = take(run, {**a, "use": "surface"})
    assert rad["kind"] == "radius" and rad["value"] == pytest.approx(4) and rad["diameter_mm"] == pytest.approx(8)
    rim = pick("p_plate", "circle", (25, -14, 5))
    assert take(run, rim)["diameter_mm"] == pytest.approx(13)
    assert take(run, rim, kind="length")["value"] == pytest.approx(math.pi * 13)
    # De centro de círculo a cara: 50 − 25.
    side = pick("p_plate", "plane", (50, 0, 0))
    assert take(run, {**rim, "use": "center"}, side)["value"] == pytest.approx(25, abs=1e-6)
    # Entre paredes de los dos agujeros: distancia entre ejes menos los radios.
    walls = take(run, {**a, "use": "surface"}, {**b, "use": "surface"})
    assert walls["value"] == pytest.approx(math.hypot(55, 24) - 10.5, abs=1e-5)


def test_poses_count_and_offset_faces_say_so(run, add, pick):
    s = math.sin(math.radians(45) / 2)
    add("p_a", Box(10, 10, 10))
    add("p_b", Box(10, 10, 10), (30, 40, 0))
    out = take(run, pick("p_a", "plane", (5, 0, 0)), pick("p_b", "plane", (25, 40, 0)))
    assert out["value"] == pytest.approx(math.hypot(20, 30)) and out["parallel_mm"] == pytest.approx(20) and "perpendicular" in out["note"]
    add("p_c", Box(10, 10, 10), (0, 0, 60), (0, s, 0, math.cos(math.radians(45) / 2)))
    lid = {**pick("p_c", "plane", (5 * math.sin(math.radians(45)), 0, 60 + 5 * math.cos(math.radians(45))))}
    assert take(run, pick("p_a", "plane", (0, 0, 5)), lid, kind="angle")["value"] in (pytest.approx(45), pytest.approx(135))


def test_angles_open_the_way_they_look(run, add, pick):
    add("p_hex", extrude(RegularPolygon(10, 6), 10))
    faces = [r for r in run("measure.entities", part="p_hex", kinds=["plane"])["entities"] if abs(r["normal"][2]) < 0.1]
    first = faces[0]
    near = sorted(faces[1:], key=lambda r: np.linalg.norm(np.array(r["center"]) - np.array(first["center"])))
    ref = lambda r: {"part": "p_hex", "face": r["face"]}  # noqa: E731
    assert take(run, ref(first), ref(near[0]), kind="angle")["value"] == pytest.approx(120)
    flat = take(run, ref(first), ref(near[-1]))  # Entre caras opuestas del hexágono.
    assert flat["value"] == pytest.approx(10 * math.sqrt(3), abs=1e-6)
    add("p_cone", Pos(100, 0, 0) * Cone(10, 5, 20))
    line = pick("p_cone", "line", (107.5, 0, 0))
    base = pick("p_cone", "plane", (100, 0, -10))
    out = take(run, line, base, kind="angle")
    assert out["value"] == pytest.approx(math.degrees(math.atan2(20, 5))) and out["supplement_deg"] == pytest.approx(180 - out["value"])
    assert take(run, pick("p_cone", "cone", (107, 0, 0), "axis"), base, kind="angle")["value"] == pytest.approx(90)


def test_skew_axes_and_spheres(run, add, pick):
    add("p_x", Rot(0, 90, 0) * Cylinder(3, 50))
    add("p_y", Rot(90, 0, 0) * Cylinder(2, 50), (0, 0, 17))
    a, b = pick("p_x", "cylinder", (0, 0, 0), "axis"), pick("p_y", "cylinder", (0, 0, 17), "axis")
    assert take(run, a, b)["value"] == pytest.approx(17) and take(run, a, b)["angle_deg"] == pytest.approx(90)
    assert take(run, {**a, "use": "surface"}, {**b, "use": "surface"})["value"] == pytest.approx(12, abs=1e-6)
    add("p_s", Sphere(5), (0, 0, 60))
    ball = pick("p_s", "sphere", (0, 0, 60))
    assert take(run, ball)["value"] == pytest.approx(5)
    assert take(run, {**ball, "use": "center"}, a)["value"] == pytest.approx(60)


def test_meshes_are_measured_and_marked(run, add, pick):
    add("p_m", Box(40, 30, 20) - Cylinder(5, 40), as_mesh=True)
    out = take(run, pick("p_m", "plane", (-20, 0, 0)), pick("p_m", "plane", (20, 0, 0)))
    assert out["value"] == pytest.approx(40, abs=1e-3) and not out["exact"] and "malla" in out["note"]
    rim = pick("p_m", "circle", (0, 0, 10))
    assert take(run, rim)["diameter_mm"] == pytest.approx(10, rel=2e-3)
    assert take(run, pick("p_m", "line", (0, 15, 10)))["value"] == pytest.approx(40, abs=1e-3)
    assert take(run, rim, pick("p_m", "plane", (20, 0, 0)))["value"] == pytest.approx(15, abs=0.02)
    add("p_n", Box(10, 10, 10), (60, 0, 0))
    assert take(run, pick("p_m", "plane", (20, 0, 0)), pick("p_n", "plane", (55, 0, 0)))["value"] == pytest.approx(35, abs=1e-3)


def test_edge_ids_survive_saving_and_reimporting(run, rt, prensa, tmp_path):
    store = rt.project.geometry
    before = {g: set(edges(store, g)) for g in rt.project.document.geometries}
    assert all(before.values()) and sum(map(len, before.values())) > 200
    path = tmp_path / "copia.a3d"
    rt.project.save(path)
    again = Project.load(path)
    for g, ids in before.items():
        assert set(edges(again.geometry, g)) == ids


def test_saved_measures_follow_the_parts_and_survive_losing_them(rt, run, add, pick, tmp_path):
    add("p_a", Box(10, 10, 10))
    add("p_b", Box(10, 10, 10), (30, 0, 0))
    one = run("measure.add", refs=[pick("p_a", "plane", (5, 0, 0)), pick("p_b", "plane", (25, 0, 0))], actor="agent")
    two = run("measure.add", refs=[pick("p_b", "line", (30, 5, 5))], name="Canto")
    assert one["name"] == "Distancia 1" and one["value"] == pytest.approx(20)
    run("parts.move", parts=["p_b"], translate=[5, 0, 0])
    listed = {m["id"]: m for m in run("measure.list")["measures"]}
    assert listed[one["id"]]["value"] == pytest.approx(25) and listed[one["id"]]["author"] == "agent"
    rt.project.save(tmp_path / "m.a3d")
    assert Project.load(tmp_path / "m.a3d").document.ext["measure"]["items"].keys() == {one["id"], two["id"]}
    # Cambia la forma de la pieza: la arista ya no existe, pero la medida se queda marcada.
    g = rt.project.geometry.add(Box(14, 12, 9), "otra")
    rt.edit("forma", lambda d: (d.geometries.__setitem__(g.id, g), setattr(d.parts["p_b"], "geometry", g.id)))
    lost = run("measure.list")
    assert lost["lost"] == 2 and all(m["status"] == "lost" and "ya no existe" in m["why"] for m in lost["measures"])
    assert sorted(m["last"]["value"] for m in lost["measures"]) == pytest.approx([10, 20])
    run("measure.update", measure=two["id"], visible=False, name="Canto viejo")
    run("measure.delete", measures=[one["id"]])
    assert [m["name"] for m in run("measure.list")["measures"]] == ["Canto viejo"]
    run("project.undo")
    assert len(run("measure.list")["measures"]) == 2


def test_errors_explain_themselves(rt, run, add, pick):
    add("p_a", Box(10, 10, 10))
    face = pick("p_a", "plane", (5, 0, 0))
    fail = lambda **p: rt.bus.execute("measure.take", p).error  # noqa: E731
    assert fail(refs=[{"part": "p_a"}])["code"] == "entity_invalid"
    assert fail(refs=[{**face, "use": "axis"}])["code"] == "no_axis"
    assert fail(refs=[face], kind="radius")["code"] == "no_radius"
    assert fail(refs=[face], kind="distance")["code"] == "measure_refs"
    assert fail(refs=[{"part": "p_a", "edge": "e_nada"}])["code"] == "entity_lost"
    assert rt.bus.execute("measure.delete", {"measures": ["m_no"]}).error["code"] == "measure_not_found"
