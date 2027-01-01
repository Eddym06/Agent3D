from __future__ import annotations

import csv
import json
import os
from pathlib import Path

import numpy as np
import pytest
from build123d import Box, Cylinder, Pos

from agent3d.core.models import Part, Pose
from agent3d.core.runtime import REPO
from agent3d.plugins.steps.bom import safe, stem
from agent3d.plugins.steps.trajectory import pose_at

SAMPLE = Path(__file__).parents[1] / "data" / "prensa" / "prensa.a3d"
PARITY = REPO / "frontend" / "src" / "plugins" / "steps" / "parity.json"


@pytest.fixture
def add(rt):
    def _add(pid, shape, pos=(0, 0, 0), name=None, material=None):
        g = rt.project.geometry.add(shape, pid)

        def edit(doc):
            doc.geometries[g.id] = g
            pose = Pose(position=pos)
            doc.parts[pid] = Part(id=pid, name=name or pid, geometry=g.id, pose=pose, home=pose.model_copy(), material=material)

        rt.edit("prueba", edit)

    return _add


@pytest.fixture
def work(rt, run):
    """Lanza un trabajo y devuelve su resultado."""

    def _work(name, **params):
        info = rt.jobs.wait(run(name, **params).id, 120)
        assert info.status == "done", info.error
        return info.result

    return _work


@pytest.fixture
def plate_and_peg(add):
    add("p_plate", Box(60, 60, 20) - Cylinder(5.1, 30), name="Placa")
    add("p_peg", Cylinder(5, 40), name="Perno")


def test_a_peg_through_its_hole_is_fine_and_from_the_side_is_not(rt, run, work, plate_and_peg):
    run("steps.create", title="Placa", parts=["p_plate"], path=[{"position": [0, 0, 50]}])
    peg = run("steps.create", title="Perno", parts=["p_peg"], path=[{"position": [0, 0, 60]}])["step"]
    assert work("steps.verify")["ok"] == 2
    assert [s["status"] for s in run("steps.list")["steps"]] == ["ok", "ok"]
    run("steps.update", step=peg, path=[{"position": [60, 0, 0]}])
    listed = run("steps.list")["steps"][1]
    assert listed["status"] == "stale" and "editó" in listed["why"][0]
    out = work("steps.verify")
    hit = out["colliding"][0]["collisions"][0]
    # A media entrada, el perno macizo ocupa la placa en todo su espesor: Ø10 × 20 mm.
    assert (hit["part"], hit["other"]) == ("p_peg", "p_plate") and hit["volume_mm3"] == pytest.approx(np.pi * 25 * 20, rel=0.02)
    assert hit["depth_mm"] == pytest.approx(10, abs=0.2) and abs(hit["at"][2]) < 0.1 and 5 < hit["at"][0] < 30
    assert run("steps.list")["steps"][1]["status"] == "collides"


def test_thin_wall_is_not_jumped_over(run, work, add):
    add("p_wall", Pos(0, 0, 30) * Box(60, 60, 1), name="Lámina")
    add("p_box", Box(10, 10, 10), name="Caja")
    run("steps.create", title="1", parts=["p_wall"])
    run("steps.create", title="2", parts=["p_box"], path=[{"position": [0, 0, 100]}])
    assert work("steps.verify")["colliding"][0]["collisions"][0]["other"] == "p_wall"


def test_press_fit_is_reported_but_not_a_collision(run, work, add):
    add("p_ring", Box(40, 40, 20) - Cylinder(9.6, 30), name="Aro")
    add("p_pin", Cylinder(10, 20), name="Pasador")
    run("steps.create", title="1", parts=["p_ring"])
    run("steps.create", title="2", parts=["p_pin"], action="press", path=[{"position": [0, 0, 40]}])
    out = work("steps.verify")
    assert out["ok"] == 2 and out["assembled_overlaps"][0]["thickness_mm"] == pytest.approx(0.4, abs=0.1)


def test_design_changes_make_steps_stale(rt, run, work, prensa):
    assert work("steps.verify") | {"colliding": []} == work("steps.verify") and run("steps.list")["parts_without_step"] == []
    run("project.save", path=str(rt.home / "proyectos" / "x.a3d"))
    run("project.open", path=str(rt.home / "proyectos" / "x.a3d"))
    assert {s["status"] for s in run("steps.list")["steps"]} == {"ok"}  # viaja con el proyecto

    def shift(doc):
        doc.parts["p_fixed"].home = Pose(position=(0, 0, 3))

    rt.edit("mover", shift)
    steps = run("steps.list")["steps"]
    assert steps[0]["status"] == "ok" and steps[1]["status"] == "stale" and "Mandíbula fija" in steps[1]["why"][0]
    run("project.undo")
    run("steps.reorder", step=steps[3]["id"], index=1)
    assert "mismas piezas" in " ".join(run("steps.list")["steps"][1]["why"])


def test_press_example_has_twelve_clean_steps(prensa, work):
    out = work("steps.verify", step_mm=0.75)
    assert out["checked"] == 12 and out["colliding"] == [] and not out["warnings"]


@pytest.mark.parametrize("sample", ["prensa", "biela"])
def test_proposal_covers_everything_and_verifies(rt, run, work, sample):
    run("project.open", path=str(REPO / "examples" / sample / f"{sample}.a3d"))
    out = work("steps.propose")
    doc = rt.project.document
    placed = [p for s in doc.steps for p in s.parts]
    assert out["stuck"] == [] and sorted(placed) == sorted(doc.parts) and doc.steps[0].parts == ["p_base"]
    assert work("steps.verify")["colliding"] == []
    screws = [s for s in doc.steps if s.action == "screw"]
    assert sum(len(s.parts) for s in screws) == 4 and all(len(s.parts) > 1 and s.turns for s in screws)
    run("project.undo")
    assert len(rt.project.document.steps) == {"prensa": 12, "biela": 7}[sample]


def test_a_nut_is_screwed_along_its_axis_or_not_at_all(rt, work, add):
    """Colgada bajo una tapa sale por abajo, por su eje; si algo se lo cierra solo cabe de lado, y eso no es atornillar."""
    nut = Cylinder(3, 3) - Cylinder(1.5, 3)
    add("p_lid", Box(80, 80, 4) - Cylinder(1.6, 4), name="Tapa")
    add("p_nut", nut, pos=(0, 0, -3.5), name="Tuerca M3")
    work("steps.propose")
    step = next(s for s in rt.project.document.steps if s.parts == ["p_nut"])
    assert step.action == "screw" and step.path[0].position[2] < 0 and not step.path[0].position[0]
    add("p_floor", Pos(0, 0, -20) * Box(60, 60, 20), name="Base")
    out = work("steps.propose")
    step = next(s for s in rt.project.document.steps if s.parts == ["p_nut"])
    said = next(s for s in out["steps"] if s["parts"] == ["p_nut"])["warnings"][0]
    assert step.action == "place" and not step.turns and "de lado" in said and "«Base»" in said and "«Tapa»" in said


def test_locked_parts_are_admitted(run, work, add):
    add("p_shell", Box(40, 40, 40) - Box(30, 30, 30), name="Caja cerrada")
    add("p_core", Box(20, 20, 20), name="Núcleo")
    out = work("steps.propose")
    assert [x["id"] for x in out["stuck"]] == ["p_core"]
    assert work("steps.verify")["warnings"]


def test_errors_and_editing(rt, run, plate_and_peg, fail_cmd):
    assert fail_cmd("steps.create", title="x", parts=["p_no"])["code"] == "part_not_found"
    assert fail_cmd("steps.create", title="x", parts=[])["code"] == "step_empty"
    assert fail_cmd("steps.create", title="x", parts=["p_peg"], turns=3)["code"] == "step_axis"
    assert fail_cmd("steps.show")["code"] == "no_steps"
    a = run("steps.create", title="a", parts=["p_plate"], tool="Mazo")["step"]
    b = run("steps.create", title="b", parts=["p_peg"], index=0)["step"]
    assert "ya se coloca" in run("steps.create", title="c", parts=["p_peg"])["warnings"][0]
    assert run("steps.reorder", step=a, index=0)["order"][:2] == [a, b]
    run("steps.update", step=a, tool=None, title="A")
    assert (rt.project.document.steps[0].tool, rt.project.document.steps[0].title) == (None, "A")
    assert run("steps.delete", steps=[a, b])["left"] == 1
    assert run("steps.show")["title"] == "c" and rt.project.session.mode == "steps"


@pytest.fixture
def fail_cmd(rt):
    def _fail(name, **params):
        res = rt.bus.execute(name, params)
        assert not res.ok, res.result
        return res.error

    return _fail


def test_bom_groups_and_csv_is_safe(rt, run, add):
    for i in range(3):
        add(f"p_{i}", Box(10, 10, 10), pos=(20 * i, 0, 0), name=f"=HYPERLINK(1) ({i + 1})", material="steel")
    add("p_x", Box(5, 5, 5), pos=(0, 50, 0), name="Tapa")
    out = run("steps.bom", csv=True)
    cube = next(r for r in out["items"] if r["quantity"] == 3)
    assert cube["mass_g"] == pytest.approx(7.85) and cube["total_g"] == pytest.approx(23.55) and out["pieces"] == 4 and "warning" in out
    with open(out["file"], encoding="utf-8-sig", newline="") as f:
        rows = list(csv.reader(f, delimiter=";"))
    assert ["'=HYPERLINK(1)", "3", "7,85"] == [next(r for r in rows if r[2] == "3")[i] for i in (1, 2, 5)]


@pytest.mark.parametrize("text", ["=1+1", "+1", "-1", "@x", "  =1", "\t=1", "\r=1", "＝1"])
def test_formula_cells_are_neutralised(text):
    assert safe(text).startswith("'")
    assert safe("Tornillo M6-20") == "Tornillo M6-20"


def test_common_name_of_equal_parts():
    assert stem(["Pomo derecho", "Pomo izquierdo"]) == "Pomo" and stem(["Placa de agarre fija", "Placa de agarre móvil"]) == "Placa de agarre"
    assert stem(["Tornillo M6 (1)", "Tornillo M6 (2)"]) == "Tornillo M6" and stem(["Tapa", "Aro"]) == "Tapa"


def test_screw_motion(rt, prensa):
    """Primero se acerca y luego enrosca: llega a su sitio con giro cero y gira a derechas al bajar."""
    doc = rt.project.document
    step = next(s for s in doc.steps if s.action == "screw")
    pid = step.parts[0]
    home = np.array(doc.parts[pid].home.position)
    r, p = pose_at(doc, step, pid, 1)
    assert p == pytest.approx(home) and r == pytest.approx(np.eye(3), abs=1e-9)
    r, p = pose_at(doc, step, pid, 0)
    assert (p - home)[2] == pytest.approx(70)
    r, _ = pose_at(doc, step, pid, 1 - 1e-3)  # le falta un poco de giro alrededor de -Z: se ve girado +Z
    assert r[1, 0] > 0


@pytest.mark.parametrize("sample", ["prensa", "biela"])
def test_parity_with_the_interface(rt, run, sample):
    run("project.open", path=str(SAMPLE if sample == "prensa" else REPO / "examples" / sample / f"{sample}.a3d"))
    doc = rt.project.document
    doc.steps[0].path = [Pose(position=(0, 0, 80)), Pose(position=(30, 0, 20), quat=(0, 0.6, 0, 0.8)), Pose()]
    cases = []
    for s in doc.steps:
        for u in (0, 0.2, 0.55, 0.93, 1):
            r, p = pose_at(doc, s, s.parts[-1], u)
            cases.append({"step": s.id, "part": s.parts[-1], "phase": u, "position": p.tolist(), "rotation": r.ravel().tolist()})
    if os.environ.get("AGENT3D_PARITY"):
        used = {doc.parts[c["part"]].geometry for c in cases}
        data = json.loads(PARITY.read_text("utf-8")) if PARITY.exists() else {}
        keep = ("bbox_min", "bbox_max", "center_of_mass")
        data[sample] = {"steps": [s.model_dump() for s in doc.steps], "cases": cases,
                        "parts": {c["part"]: doc.parts[c["part"]].model_dump(include={"id", "geometry", "home"}) for c in cases},
                        "geometries": {g: {k: getattr(doc.geometries[g], k) for k in keep} for g in used}}
        PARITY.parent.mkdir(parents=True, exist_ok=True)
        PARITY.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), "utf-8", newline="\n")
    for case, old in zip(cases, json.loads(PARITY.read_text("utf-8"))[sample]["cases"], strict=True):
        assert case["position"] == pytest.approx(old["position"], abs=1e-6) and case["rotation"] == pytest.approx(old["rotation"], abs=1e-6)


def test_nothing_is_left_hanging(run, work, add):
    """Un brazo metido entre dos orejas no sale recto: se dice, pero su soporte no se pone después que él."""
    add("base", Box(200, 200, 10), name="Base")
    fork = Pos(0, 0, 30) * Box(40, 40, 50) - Pos(0, 0, 35) * Box(20, 60, 30)
    add("fork", fork, name="Soporte")
    add("arm", Pos(0, 0, 35) * (Box(19.8, 30, 29.8) + Pos(0, 30, 0) * Box(60, 20, 29) + Pos(0, -30, 0) * Box(60, 20, 29)), name="Brazo")
    out = work("steps.propose")
    order = [s["title"] for s in out["steps"]]
    assert [x["name"] for x in out["stuck"]] == ["Brazo"] and [next(n for n in ("Base", "Soporte", "Brazo") if n in t) for t in order] == ["Base", "Soporte", "Brazo"]


def test_a_shaft_still_frees_its_wheel(run, work, add):
    """Quitar el eje deja la rueda suelta, y así es como sale: el eje entra el último."""
    ring = Cylinder(20, 8, rotation=(0, 90, 0)) - Cylinder(5.1, 20, rotation=(0, 90, 0))
    holder = Pos(0, 0, -30) * Box(60, 60, 10) + Pos(-14, 0, 0) * Box(8, 60, 52) + Pos(14, 0, 0) * Box(8, 60, 52) + Pos(0, 0, 24) * Box(60, 60, 4) + Pos(0, 28, 0) * Box(36, 4, 52) + Pos(0, -28, 0) * Box(36, 4, 52)
    add("holder", holder - Cylinder(5.1, 100, rotation=(0, 90, 0)) - Pos(0, 0, 24) * Box(9, 44, 10), name="Caja")
    add("wheel", ring, name="Rueda")
    add("shaft", Cylinder(5, 44, rotation=(0, 90, 0)), name="Eje")
    out = work("steps.propose")
    assert not out["stuck"] and "Eje" in out["steps"][-1]["title"]


def test_what_only_goes_in_together_is_built_on_the_table(rt, work, add):
    """Un neumático encajado en su llanta y un tornillo que entra por debajo, donde luego está la base: por separado no salen."""
    ring = lambda outer, inner, high: Cylinder(outer, high) - Cylinder(inner, high)  # noqa: E731
    add("base", Pos(0, 0, -30) * Box(200, 200, 20), name="Base")
    add("rim", Cylinder(20, 12) + Pos(0, 0, 7) * Cylinder(24, 2) + Pos(0, 0, -7) * Cylinder(24, 2) - Cylinder(3.2, 40), name="Llanta")
    add("tire", ring(30, 20.2, 11), name="Neumático", material="tpu")
    add("bolt", Pos(0, 0, 6) * Cylinder(3, 40) + Pos(0, 0, -16) * Cylinder(6, 5), name="Perno")
    out = work("steps.propose")
    steps = {s.id: s for s in rt.project.document.steps}
    group = next(s for s in steps.values() if "conjunto" in s.title)
    assert not out["stuck"] and sorted(x for s in steps.values() for x in s.parts) == ["base", "bolt", "rim", "tire"]
    assert {"rim", "tire"} <= set(group.parts) and "en este orden" in group.description and "estirando" in group.description
    assert not work("steps.verify")["colliding"]


def test_a_snap_ring_is_closed_with_pliers_as_far_as_it_gives(run, work, add):
    """Rígido no entra en su ranura. Cerrado sí, si el corte y el acero lo admiten; con el corte pequeño, no."""
    bore = Cylinder(30, 20) - Cylinder(22, 30) - Pos(0, 0, 0) * (Cylinder(23.6, 1.4) - Cylinder(20, 1.4))
    add("p_case", bore, name="Carcasa", material="aluminum")
    ring = Cylinder(23.5, 1.2) - Cylinder(21.6, 2)
    add("p_ring", ring - Pos(22, 0, 0) * Box(8, 13, 4), name="Anillo elástico", material="steel_hard")
    run("steps.create", title="Carcasa", parts=["p_case"], path=[{"position": [0, 0, 50]}])
    step = run("steps.create", title="Anillo", parts=["p_ring"], action="snap", path=[{"position": [0, 0, 40]}])["step"]
    out = work("steps.verify")
    assert out["ok"] == 2, out["colliding"]
    (bent,) = out["elastic_rings"]
    assert -1.7 < bent["radius_change_mm"] < -1.0 and bent["stress_MPa"] <= bent["yield_MPa"] == 650
    run("steps.update", step=step, action="insert")
    assert work("steps.verify")["colliding"]
    add("p_ring", ring - Pos(22, 0, 0) * Box(8, 4, 4), name="Anillo elástico", material="steel_hard")
    run("steps.update", step=step, action="snap")
    assert work("steps.verify")["colliding"]
