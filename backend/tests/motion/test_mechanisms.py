"""Los ejemplos reales: la prensa no explota y la biela-manivela cierra su lazo."""

from __future__ import annotations

import math

import numpy as np
import pytest

from agent3d.core.runtime import REPO
from agent3d.plugins.motion.simulate import decode

ROD, CRANK = 110.0, 30.0
BIELA = REPO / "examples" / "biela" / "biela.a3d"


def stroke(degrees):
    a = np.radians(degrees)
    return CRANK * np.sin(a) + np.sqrt(ROD**2 - (CRANK * np.cos(a)) ** 2) - math.sqrt(ROD**2 - CRANK**2)


@pytest.fixture
def biela(rt, run):
    run("project.open", path=str(BIELA))
    return rt


def test_slider_crank_follows_its_equation(biela, run):
    for angle in (45, 90, 200, 360, -90):
        out = run("joints.set_value", joint="j_crank", value=angle)
        assert out["other_joints"]["j_piston"] == pytest.approx(stroke(angle), abs=1e-3)


def test_slider_crank_dead_point_is_refused_and_nothing_moves(biela, run, fail):
    before = biela.project.document.parts["p_piston"].pose
    assert fail("joints.set_value", joint="j_piston", value=60)["code"] == "joint_unreachable"
    assert biela.project.document.parts["p_piston"].pose == before


def test_slider_crank_simulation_turns_and_keeps_its_loop_closed(biela, sim):
    s = sim(duration=1.6)
    run_ = decode(biela.project.results[f"motion/{s['run']}"])
    at = {(c["joint"], c["key"]): i for i, c in enumerate(run_.head["channels"])}
    q, x = (run_.series[:, at[j, "value"]].astype(float) for j in ("j_crank", "j_piston"))
    error = float(np.abs(x - stroke(q)).max())
    print(f"\nBiela: gira {q[-1]:.1f}°, error máximo del pistón {error:.5f} mm")
    assert s["stable"] and q[-1] > 450 and error < 0.02
    assert not any("abrirse" in w or "atraviesan" in w for w in s["warnings"])
    assert s["contacts_total"] == 0  # la biela pasa por dentro del cilindro sin tocarlo


def test_vise_rests_and_closes(prensa, run, sim):
    joints = {j["name"]: j for j in run("joints.list")["joints"]}
    jaw = joints["Avance de la mandíbula"]
    rest = sim(duration=1)
    assert rest["stable"] and rest["parts_moved"] == 0
    weight = rest["total_mass_kg"] * 9.81
    assert rest["contacts"][0]["mean_force_N"] == pytest.approx(weight, rel=0.01)
    s = sim(duration=1.5, anchors=[jaw["parent"]], motors=False,
            targets=[{"joint": jaw["id"], "kind": "position", "value": 20, "max_force": 300}])
    end = next(j for j in s["joints"] if j["id"] == jaw["id"])
    assert s["stable"] and end["end"] == pytest.approx(20, abs=0.2)


def test_vise_handle_hits_the_base_when_it_lies_across(prensa, run, sim):
    """Hallazgo real del ejemplo: al cerrar 20 mm con la palanca girada, el pomo da en la base."""
    joints = {j["name"]: j for j in run("joints.list")["joints"]}
    jaw, screw = joints["Avance de la mandíbula"], joints["Giro del husillo"]
    s = sim(duration=2.5, anchors=[jaw["parent"]], targets=[
        {"joint": jaw["id"], "kind": "position", "points": [{"t": 0, "value": 0}, {"t": 2, "value": -32}], "max_force": 500},
        {"joint": screw["id"], "kind": "velocity", "value": 360}])
    assert s["stable"] and any("esfuerzo máximo" in w for w in s["warnings"])
    assert any("Pomo" in " ".join(c["names"]) and "Base" in c["names"] for c in s["contacts"])


def test_two_simulations_are_identical(biela, sim):
    a, b = (decode(biela.project.results[f"motion/{sim(duration=0.3)['run']}"]).poses for _ in range(2))
    assert np.array_equal(a, b)


def test_reports_parts_that_pass_through_and_targets_not_met(prensa):
    """La cabeza del husillo topa con el soporte a los 24 mm: la junta no lo ve, así que hay que decirlo con datos."""
    anchors = [next(p.id for p in prensa.project.document.parts.values() if p.name == "Base")]
    joint = next(j.id for j in prensa.project.document.joints.values() if j.name == "Avance de la mandíbula")

    def go(**target):
        info = prensa.jobs.wait(prensa.bus.execute("motion.simulate", {"duration": 2, "draft": True, "anchors": anchors, "targets": [{"joint": joint, **target}]}).job.id, 150)
        assert info.status == "done", info.error
        return info.result

    far = go(kind="position", value=-30)
    assert any("Husillo" in x["names"] and "Soporte del husillo" in x["names"] and x["first_s"] > 0 for x in far["passed_through"]), far["passed_through"]
    hit = next(x for x in far["passed_through"] if "Husillo" in x["names"] and "Soporte del husillo" in x["names"])
    assert -30 < hit["joints_at_first"]["Avance de la mandíbula"] < -20, "dice en qué punto del recorrido empieza el choque"
    slow = go(kind="velocity", value=-16)
    assert any("no alcanzó su objetivo de velocidad" in w for w in slow["warnings"]), slow["joints"]
    near = go(kind="position", value=-5)
    assert near["passed_through"] == [] and not any("no alcanzó" in w for w in near["warnings"]), near["warnings"]


def test_a_force_pushes_where_it_is_told(add, run, sim):
    """Una barra con el origen lejos de ella: en su centro de masas no gira; en la punta, sí."""
    from build123d import Box, Pos

    add("p_bar", Pos(200, 0, 0) * Box(100, 10, 10))
    run("joints.create", type="revolute", child="p_bar", origin=[200, 0, 0], axis=[0, 0, 1])
    push = lambda **k: abs(sim(duration=0.3, gravity=[0, 0, 0], loads=[{"part": "p_bar", "force": [0, 1, 0], **k}])["joints"][0]["end"])  # noqa: E731
    assert push() < 0.01 and push(point=[250, 0, 0]) > 5


def test_the_reach_of_a_loop_is_found_and_swept(biela, run):
    """Con límites que no alcanza, la carrera del pistón la da la biela: se recorre entera y se dice."""
    from agent3d.plugins.checks.sweep import walk

    run("joints.update", joint="j_piston", limits={"lower": -90, "upper": 90})
    doc, ranges = biela.project.document, {}
    _, notes, _ = walk(doc, biela.project.geometry, ["j_piston"], None, 0.1, lambda _: None, ranges)
    low, high = ranges["j_piston"]
    assert any("solo llega" in n for n in notes)
    assert low == pytest.approx(min(stroke(a) for a in range(360)), abs=0.6) and high == pytest.approx(max(stroke(a) for a in range(360)), abs=0.6)


def test_unreachable_says_how_far_it_really_goes(biela, fail):
    error = fail("joints.set_value", joint="j_piston", value=60)
    top = max(stroke(a) for a in range(0, 360))
    assert error["details"]["reached"] == pytest.approx(top, abs=0.6)
