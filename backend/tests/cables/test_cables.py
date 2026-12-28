from __future__ import annotations

import json
import math
import os
import time

import numpy as np
import pytest
from build123d import Box, Cylinder, Pos

from agent3d.core.models import Part, Pose
from agent3d.core.runtime import REPO
from agent3d.plugins.cables import path

PARITY = REPO / "frontend" / "src" / "plugins" / "cables" / "parity.json"


@pytest.fixture
def add(rt):
    def _add(pid, shape, pos=(0, 0, 0), name=None):
        g = rt.project.geometry.add(shape, pid)

        def edit(doc):
            doc.geometries[g.id] = g
            pose = Pose(position=pos)
            doc.parts[pid] = Part(id=pid, name=name or pid, geometry=g.id, pose=pose, home=pose.model_copy(), material="abs")

        rt.edit("prueba", edit)

    return _add


def arc(r, degrees, n):
    a = np.radians(np.linspace(0, degrees, n))
    return [np.array([r * math.cos(x), r * math.sin(x), 5.0]) for x in a]


# --- Contra soluciones conocidas -----------------------------------------------------------------


def test_straight_line_is_exact():
    c = path.curve([np.array([0.0, 0, 0]), np.array([10.0, 20, 0]), np.array([30.0, 60, 0]), np.array([100.0, 200, 0])])
    assert c.lengths().sum() == pytest.approx(math.hypot(100, 200), abs=1e-9) and c.radius() is None


@pytest.mark.parametrize(("r", "degrees", "n", "off"), [(50, 90, 4, 3e-3), (50, 90, 7, 1e-3), (50, 180, 13, 1e-3), (8, 270, 19, 1e-3), (400, 30, 5, 1e-3)])
def test_arc_gives_its_length_and_radius(r, degrees, n, off):
    c = path.curve(arc(r, degrees, n))
    assert c.lengths().sum() == pytest.approx(r * math.radians(degrees), rel=off)
    # La curva pasa por los puntos del arco: entre ellos el radio se aparta con el cuadrado del ángulo entre puntos.
    step = math.radians(degrees / (n - 1))
    assert c.radius()[0] == pytest.approx(r, rel=0.02 + 0.2 * step**2)


def test_arc_converges_when_points_are_added():
    errors = [(abs(c.lengths().sum() - 50 * math.pi / 2) / (50 * math.pi / 2), abs(c.radius()[0] - 50) / 50) for c in (path.curve(arc(50, 90, n)) for n in (4, 7, 13, 25))]
    assert all(a[0] > b[0] and a[1] > b[1] for a, b in zip(errors, errors[1:], strict=False))
    assert errors[-1][0] < 1e-5 and errors[-1][1] < 2e-3


def test_curvature_is_continuous_and_passes_through_the_points():
    p = [np.array(x, float) for x in ([0, 0, 0], [30, 0, 10], [40, 25, 10], [90, 30, 40], [95, 60, 0])]
    c = path.curve(p)
    for k in range(1, 4):
        (a, da, ma), (b, db, mb) = c.at(k - 1, np.array([1.0])), c.at(k, np.array([0.0]))
        assert a == pytest.approx(b) and da == pytest.approx(db) and ma == pytest.approx(mb) and a[0] == pytest.approx(p[k])


# --- Comandos ------------------------------------------------------------------------------------


@pytest.fixture
def towers(add):
    """Dos torres separadas 100 mm con un muro entre ellas."""
    add("p_a", Pos(0, 0, 25) * Box(10, 10, 50), name="Torre A")
    add("p_b", Pos(0, 0, 25) * Box(10, 10, 50), (100, 0, 0), "Torre B")


def test_create_measures_and_follows(run, towers):
    c = run("cables.create", diameter=4, points=[{"part": "p_a", "at": [0, 0, 50]}, {"part": "p_b", "at": [100, 0, 50]}], slack=0.1)
    assert c["length_mm"] == 100 and c["cut_mm"] == 110 and c["radius_mm"] is None and c["assumed_radius"] and c["min_bend_radius_mm"] == 16
    assert c["points"][1]["point"] == [0, 0, 50]
    run("parts.move", parts=["p_b"], translate=[0, 75, 0])
    c = run("cables.list")["cables"][0]
    assert c["length_mm"] == pytest.approx(125) and c["cut_mm"] == 110  # El corte se mide montado.
    c = run("cables.update", cable=c["id"], min_bend_radius=20, name="Señal")
    assert not c["assumed_radius"] and c["name"] == "Señal"


def test_points_resting_on_a_surface_are_lifted(run, towers, rt):
    c = run("cables.create", diameter=6, points=[{"part": "p_a", "at": [5, 1, 30], "rest": True}, {"at": [40, 1, 30]}])
    assert c["points"][0]["at"] == pytest.approx([8, 1, 30])
    c = run("cables.create", diameter=6, points=[{"part": "p_a", "at": [2, -5, 10], "rest": True}, {"at": [2, -40, 10]}])
    assert c["points"][0]["at"] == pytest.approx([2, -8, 10])


def test_edit_points(run, towers, rt):
    c = run("cables.create", diameter=4, points=[{"part": "p_a", "at": [0, 0, 50]}, {"part": "p_b", "at": [100, 0, 50]}])["id"]
    out = run("cables.add_point", cable=c, at=[50, 0, 90])
    assert [p["at"] for p in out["points"]] == [[0, 0, 50], [50, 0, 90], [100, 0, 50]] and out["points"][1]["part"] is None
    assert run("cables.set_point", cable=c, index=1, clamp=True)["points"][1]["at"] == [50, 0, 90]
    out = run("cables.set_point", cable=c, index=2, at=[100, 0, 40])["points"][2]
    assert out["part"] == "p_b" and out["point"] == [0, 0, 40]
    assert len(run("cables.remove_point", cable=c, index=1)["points"]) == 2
    assert not rt.bus.execute("cables.remove_point", {"cable": c, "index": 0}).ok
    assert not rt.bus.execute("cables.set_point", {"cable": c, "index": 9, "clamp": True}).ok
    assert not rt.bus.execute("cables.create", {"diameter": 4, "points": [{"at": [0, 0, 0]}, {"at": [0, 0, 0]}]}).ok
    assert not rt.bus.execute("cables.create", {"diameter": 4, "points": [{"part": "p_a"}, {"at": [0, 0, 0]}]}).ok


def test_a_cable_cannot_go_through_a_solid_part(run, towers, add, rt):
    add("p_wall", Pos(0, 0, 40) * Box(4, 60, 80), (50, 0, 0), "Muro")
    ends = [{"part": "p_a", "at": [0, 0, 50]}, {"part": "p_b", "at": [100, 0, 50]}]
    res = rt.bus.execute("cables.create", {"diameter": 4, "points": ends})
    assert not res.ok and res.error["code"] == "cable_through_part" and "Muro" in res.error["message"] and not rt.project.document.cables
    c = run("cables.create", diameter=4, points=[ends[0], {"at": [50, 0, 95]}, ends[1]])["id"]
    for name, more in (("cables.set_point", {"index": 1, "at": [50, 0, 60]}), ("cables.remove_point", {"index": 1}), ("cables.update", {"points": ends})):
        res = rt.bus.execute(name, {"cable": c, **more})
        assert not res.ok and res.error["code"] == "cable_through_part"
    assert [p["at"] for p in run("cables.list")["cables"][0]["points"]][1] == [50, 0, 95]


def test_a_cable_enters_the_part_it_plugs_into_but_not_out_the_other_side(run, towers, rt):
    run("cables.create", diameter=2, points=[{"part": "p_a", "at": [0, 0, 44]}, {"at": [0, 0, 80]}])
    res = rt.bus.execute("cables.create", {"diameter": 2, "points": [{"part": "p_a", "at": [0, 0, 50]}, {"at": [0, 0, -20]}]})
    assert not res.ok and res.error["code"] == "cable_through_part"


def test_warns_about_bends_and_parts_in_the_way(run, towers, add):
    c = run("cables.create", diameter=4, min_bend_radius=15, points=[{"part": "p_a", "at": [0, 0, 50]}, {"part": "p_b", "at": [100, 0, 50]}])["id"]
    add("p_wall", Pos(0, 0, 40) * Box(4, 60, 80), (50, 0, 0), "Muro")  # Una pieza que llega después: se avisa
    out = run("cables.check")["cables"][0]["warnings"]
    assert [w["kind"] for w in out] == ["crosses"] and out[0]["part"] == "p_wall" and out[0]["at"][0] == pytest.approx(50, abs=3)
    assert out[0]["from_mm"] == pytest.approx(48, abs=2) and out[0]["to_mm"] == pytest.approx(52, abs=2)
    run("cables.add_point", cable=c, at=[50, 0, 95])
    assert run("cables.check")["cables"][0]["warnings"] == []
    run("cables.update", cable=c, min_bend_radius=60)
    out = run("cables.check")["cables"][0]["warnings"][0]
    assert out["kind"] == "bend" and out["value"] < 60 == out["limit"]


def test_a_cable_through_a_hole_is_fine(run, towers, add):
    add("p_wall", Pos(0, 0, 40) * Box(4, 60, 80) - Pos(0, 0, 50) * Cylinder(5, 20, rotation=(0, 90, 0)), (50, 0, 0), "Muro")
    run("cables.create", diameter=4, points=[{"part": "p_a", "at": [0, 0, 50]}, {"part": "p_b", "at": [100, 0, 50]}])
    assert run("cables.check")["warnings"] == 0


def test_deleted_part_leaves_it_loose(run, towers, rt):
    c = run("cables.create", diameter=4, points=[{"part": "p_a", "at": [0, 0, 50]}, {"at": [50, 0, 60]}, {"part": "p_b", "at": [100, 0, 50]}])["id"]
    run("parts.delete", parts=["p_b"])
    out = run("cables.check")["cables"][0]
    assert out["lost_points"] == [2] and out["warnings"][0]["kind"] == "lost" and out["length_mm"] is None and out["cut_mm"] is None
    assert not rt.bus.execute("cables.set_point", {"cable": c, "index": 2, "at": [90, 0, 0]}).ok
    run("cables.set_point", cable=c, index=2, part=None, at=[90, 0, 50])
    assert run("cables.check")["cables"][0]["lost_points"] == []


@pytest.fixture
def slider(run, towers):
    run("joints.create", name="Carro", type="slider", parent="p_a", child="p_b", origin=[100, 0, 0], axis=[1, 0, 0], limits={"lower": -40, "upper": 25})


def test_a_joint_that_stretches_it(run, slider):
    c = run("cables.create", diameter=4, slack=0.05, points=[{"part": "p_a", "at": [0, 0, 50]}, {"part": "p_b", "at": [100, 0, 50]}])["id"]
    out = run("cables.check")["cables"][0]
    kinds = {w["kind"]: w for w in out["warnings"]}
    # A 25 mm hacen falta 125 y hay 105: faltan 20. A -40 sobran 45.
    assert kinds["stretch"]["missing_mm"] == pytest.approx(20) and kinds["stretch"]["value"] == 25 and kinds["slack"]["spare_mm"] == pytest.approx(45)
    assert out["slack_needed"] == pytest.approx(0.25)
    run("cables.update", cable=c, slack=0.25)
    assert "stretch" not in {w["kind"] for w in run("cables.check")["cables"][0]["warnings"]}


def test_clamps_split_the_length(run, slider):
    """Con holgura de sobra en total, una sujeción cerca de la junta deja sin cable al último tramo."""
    points = [{"part": "p_a", "at": [0, 0, 50]}, {"part": "p_a", "at": [0, 0, 250]}, {"part": "p_a", "at": [60, 0, 250]}, {"part": "p_a", "at": [60, 0, 50]}, {"part": "p_b", "at": [100, 0, 50]}]
    c = run("cables.create", diameter=4, slack=0.1, points=points)["id"]
    assert "stretch" not in {w["kind"] for w in run("cables.check")["cables"][0]["warnings"]}
    run("cables.set_point", cable=c, index=3, clamp=True)
    out = next(w for w in run("cables.check")["cables"][0]["warnings"] if w["kind"] == "stretch")
    assert out["span"] == [3, 4] and out["missing_mm"] > 15


def test_a_hinge_and_a_joint_without_limits(run, towers, rt):
    run("joints.create", name="Codo", type="revolute", parent="p_a", child="p_b", origin=[0, 0, 0], axis=[0, 0, 1])
    # Los dos extremos en el eje: girar no cambia nada.
    run("cables.create", diameter=4, points=[{"part": "p_a", "at": [0, 0, 60]}, {"part": "p_b", "at": [0, 0, 90]}])
    assert run("cables.check")["warnings"] == 0
    c = run("cables.create", diameter=4, slack=0, points=[{"part": "p_a", "at": [50, 0, 60]}, {"part": "p_b", "at": [100, 0, 60]}])["id"]
    out = next(w for w in run("cables.check", cables=[c])["cables"][0]["warnings"] if w["kind"] == "stretch")
    assert out["missing_mm"] == pytest.approx(100) and abs(out["value"]) == 180  # De 50 a 150 mm, en el lado opuesto.
    j = run("joints.list")["joints"][0]["id"]
    run("joints.delete", joints=[j])
    run("joints.create", name="Riel", type="slider", parent="p_a", child="p_b", origin=[100, 0, 0], axis=[1, 0, 0])
    assert run("cables.check", cables=[c])["cables"][0]["skipped_joints"][0]["name"] == "Riel"


def test_moving_the_whole_mechanism_does_not_change_the_cable(run, rt):
    """La biela tiene un lazo cerrado: un cable entre dos piezas que se mueven juntas no da avisos de juntas."""
    run("project.open", path=str(REPO / "examples" / "biela" / "biela.a3d"))
    doc = rt.project.document
    moving = next(j for j in doc.joints.values() if j.type == "revolute")
    center = np.array(doc.parts[moving.child].pose.position)
    run("cables.create", diameter=1, min_bend_radius=2, points=[{"part": moving.child, "at": (center + [0, 0, 30]).tolist()}, {"part": moving.child, "at": (center + [10, 0, 30]).tolist()}])
    started = time.monotonic()
    out = run("cables.check")["cables"][0]
    assert not [w for w in out["warnings"] if "joint" in w] and time.monotonic() - started < 20


# --- Pasos, lista de materiales y guía ----------------------------------------------------------


def test_steps_bom_and_guide(run, towers, rt):
    a = run("steps.create", title="Torres", parts=["p_a", "p_b"])["step"]
    c = run("cables.create", name="Señal", diameter=4, spec="LiYY 4×0,25", points=[{"part": "p_a", "at": [0, 0, 50]}, {"part": "p_b", "at": [100, 0, 50]}])["id"]
    g = run("guide.get")
    assert g["cables"][0]["cut_mm"] == 105 and "cable_step" in {m["code"] for m in g["missing"]}
    run("cables.set_step", cable=c, step=a)
    assert run("steps.list")["steps"][0]["cables"] == [{"id": c, "name": "Señal"}]
    own = run("cables.set_step", cable=c)["step"]
    steps = rt.project.document.steps
    assert [s.cables for s in steps] == [[], [c]] and steps[1].parts == []
    out = run("steps.bom", csv=True)
    assert out["cables"][0]["cut_mm"] == 105
    assert "Señal;1;;Ø4,0 x 105;;;;Cable;LiYY" in open(out["file"], encoding="utf-8-sig").read()
    info = rt.jobs.wait(run("steps.verify").id, 60)
    assert info.status == "done", info.error
    drawn = rt.jobs.wait(run("guide.illustrate", steps=[own]).id, 60)
    # Los servidores de CI de Windows no tienen OpenGL: allí la guía se comprueba sin imagen.
    assert drawn.status == "done" or (os.environ.get("CI") and drawn.error["code"] == "render_failed"), drawn.error
    text = run("guide.read")["text"]
    assert "Señal: Ø4 mm, cortar a 105 mm. LiYY" in text and "Cables: Señal" in text
    run("guide.mark", cables=[c])
    run("cables.update", cable=c, slack=0.3)
    assert run("guide.get")["cables"][0]["done"] == "changed"
    assert rt.jobs.wait(run("steps.propose").id, 60).status == "done"
    assert rt.project.document.steps[-1].id == own and rt.project.document.steps[-1].cables == [c]
    run("cables.delete", cables=[c])
    assert own not in {s.id for s in rt.project.document.steps} and not rt.project.document.cables


def test_survives_saving(run, towers, rt):
    run("cables.create", name="Señal", diameter=4, points=[{"part": "p_a", "at": [0, 0, 50]}, {"part": "p_b", "at": [100, 0, 50], "clamp": True}])
    before = run("cables.list")
    file = str(rt.home / "proyectos" / "x.a3d")
    run("project.save", path=file)
    run("project.open", path=file)
    assert run("cables.list") == before


def test_parity_with_the_interface():
    paths = [[[0, 0, 0], [40, 0, 0]], [[0, 0, 0], [30, 0, 10], [40, 25, 10]], [[0, 0, 0], [30, 0, 10], [40, 25, 10], [90, 30, 40], [95, 60, 0]], [x.tolist() for x in arc(50, 90, 7)]]
    cases = []
    for pts in paths:
        c = path.curve([np.array(p, float) for p in pts])
        r = c.radius()
        cases.append({"points": pts, "length": float(c.lengths().sum()), "radius": r[0] if r else None, "at": [c.at(k, np.array([0.3]))[0][0].tolist() for k in range(c.spans)]})
    if os.environ.get("AGENT3D_PARITY"):
        PARITY.write_text(json.dumps(cases, separators=(",", ":")), "utf-8", newline="\n")
    for a, b in zip(cases, json.loads(PARITY.read_text("utf-8")), strict=True):
        assert a["length"] == pytest.approx(b["length"]) and a["radius"] == (pytest.approx(b["radius"]) if b["radius"] else None)
        assert np.array(a["at"]) == pytest.approx(np.array(b["at"]))
