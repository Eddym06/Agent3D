from __future__ import annotations

import time

import numpy as np
import pytest
from build123d import Box, Cylinder, Pos

from agent3d.core.models import Joint
from agent3d.plugins.motion.kinematics import DOFS, displacement, measure


@pytest.fixture
def pair(add):
    add("p_a", Box(20, 20, 20))
    add("p_b", Box(20, 20, 20), pos=(40, 0, 0))


@pytest.mark.parametrize("kind", [k for k in DOFS if k != "fixed"])
def test_measure_inverts_displacement(kind):
    j = Joint(id="j", name="j", type=kind, child="p", origin=(3, -4, 12), axis=(0.3, 0.5, 0.8),
              axis2=(0.5, -0.3, 0) if kind in ("pin_slot", "planar") else None)
    q = [23.0, -7.5, 11.0][: len(DOFS[kind])]
    assert measure(j, displacement(j, q)) == pytest.approx(q, abs=1e-9)


def test_life_of_a_joint(rt, run, pair, fail):
    j = run("joints.create", type="revolute", parent="p_a", child="p_b", origin=[20, 0, 0], axis=[0, 0, 2],
            limits={"lower": -90, "upper": 90})["joint"]
    assert j["axis"] == [0, 0, 1] and j["value"] == 0
    assert run("joints.set_value", joint=j["id"], value=90)["moved_parts"] == ["p_b"]
    assert rt.project.document.parts["p_b"].pose.position == pytest.approx((20, 20, 0), abs=1e-9)
    assert fail("joints.set_value", joint=j["id"], value=91)["code"] == "joint_limit"
    assert "fuera" in run("joints.update", joint=j["id"], limits={"lower": -10, "upper": 10})["warnings"][0]
    assert run("joints.update", joint=j["id"], limits=None)["joint"]["limits"] is None
    changed = run("joints.update", joint=j["id"], type="slider", motor={"kind": "torque", "target": 1})["joint"]
    assert changed["type"] == "slider" and changed["motor"]["target"] == 1
    run("joints.reset")
    assert rt.project.document.parts["p_b"].pose == rt.project.document.parts["p_b"].home
    run("joints.delete", joints=[j["id"]])
    assert run("joints.list")["loose_parts"] == ["p_a", "p_b"]
    run("project.undo")
    assert j["id"] in rt.project.document.joints


@pytest.mark.parametrize("params, code", [
    ({"type": "revolute", "child": "p_x", "origin": [0, 0, 0]}, "part_not_found"),
    ({"type": "revolute", "parent": "p_a", "child": "p_a", "origin": [0, 0, 0]}, "joint_same_part"),
    ({"type": "revolute", "child": "p_a"}, "joint_origin"),
    ({"type": "revolute", "child": "p_a", "origin": [0, 0, 0], "axis": [0, 0, 0]}, "joint_axis"),
    ({"type": "pin_slot", "child": "p_a", "origin": [0, 0, 0]}, "joint_axis2"),
    ({"type": "fixed", "child": "p_a", "limits": {"lower": 0, "upper": 1}}, "joint_fixed"),
    ({"type": "revolute", "child": "p_a", "origin": [0, 0, 0], "limits": {"lower": 1, "upper": 0}}, "params_invalid"),
])
def test_impossible_joints_are_explained(run, pair, fail, params, code):
    error = fail("joints.create", **params)
    assert error["code"] == code and error["message"]


def test_joint_axis_from_a_hole(run, add, rt):
    add("p_plate", Pos(5, 0, 0) * Box(60, 40, 10) - Pos(12, 7, 0) * Cylinder(4, 20))
    face = next(f for f in rt.project.document.geometries[rt.project.document.parts["p_plate"].geometry].faces if f.kind == "cylinder")
    j = run("joints.create", type="revolute", child="p_plate", face={"part": "p_plate", "face": face.id})["joint"]
    assert j["origin"][:2] == pytest.approx([12, 7]) and abs(j["axis"][2]) == pytest.approx(1)


def test_simulation_can_be_cancelled_and_leaves_nothing(rt, run, add):
    add("p_a", Box(20, 20, 20), pos=(0, 0, 500))
    job = run("motion.simulate", duration=120, timestep_ms=0.05)
    time.sleep(0.5)
    run("jobs.cancel", job=job.id)
    assert rt.jobs.wait(job.id, 20).status == "cancelled"
    assert run("motion.list_runs") == []


def test_simulation_errors(run, pair, fail):
    assert fail("motion.simulate", anchors=["p_x"])["code"] == "part_not_found"
    assert fail("motion.simulate", anchors=["p_a", "p_b"])["code"] == "nothing_moves"
    assert fail("motion.simulate", floor_z=5)["code"] == "floor_overlap"
    assert fail("motion.get_result")["code"] == "run_not_found"


def test_results_travel_with_the_project_and_go_stale(rt, run, pair, sim, tmp_path):
    s = sim(duration=0.4)
    path = str(rt.home / "proyectos" / "x.a3d")
    run("project.save", path=path)
    run("project.open", path=path)
    runs = run("motion.list_runs")
    assert [r["run"] for r in runs] == [s["run"]] and not runs[0]["stale"]
    series = run("motion.get_series", channel="energy", points=10)
    assert series["unit"] == "J" and len(series["points"]) <= 12
    run("motion.apply")
    assert rt.project.document.parts["p_a"].pose.position[2] == pytest.approx(run("motion.get_poses", time=9)["poses"]["p_a"]["position"][2], abs=1e-3)
    run("joints.create", type="fixed", child="p_a")
    assert run("motion.list_runs")[0]["stale"]


def test_free_bodies_collide_with_real_shapes(rt, add, sim):
    """Una bola de cubo cae por un agujero de verdad: la forma de choque no puede taparlo."""
    add("p_ring", Pos(0, 0, 10) * (Box(80, 80, 20) - Cylinder(25, 30)))
    add("p_drop", Box(20, 20, 20), pos=(0, 0, 60))
    s = sim(duration=0.8, anchors=["p_ring"], floor_z=-100)
    z = next(p for p in s["parts"] if p["part"] == "p_drop")["position"][2]
    assert z == pytest.approx(-90, abs=0.3), np.round(z, 2)


def test_suggested_axes_come_from_shared_cylinders(rt, run, prensa):
    ids = {p.name: p.id for p in rt.project.document.parts.values()}
    best = run("joints.suggest", child=ids["Husillo"], parent=ids["Soporte del husillo"])["options"][0]
    assert best["why"] == "shared_axis" and abs(best["axis"][0]) == pytest.approx(1) and best["origin"][1:] == pytest.approx([0, 36])
    assert run("joints.suggest", child=ids["Mandíbula fija"], parent=ids["Base"])["options"]
    assert run("joints.suggest", child=ids["Husillo"])["options"][0]["why"] == "own_axis"


def test_axis_from_a_face_when_the_base_has_moved(rt, run, add):
    add("p_base", Box(60, 40, 10) - Pos(12, 7, 0) * Cylinder(4, 20))
    add("p_arm", Box(10, 10, 10), pos=(12, 7, 10))
    ground = run("joints.create", type="slider", child="p_base", origin=[0, 0, 0], axis=[0, 1, 0])["joint"]["id"]
    j = run("joints.create", type="revolute", parent="p_base", child="p_arm", origin=[0, 0, 0], axis=[1, 0, 0])["joint"]["id"]
    run("joints.set_value", joint=ground, value=25)
    face = next(f for f in rt.project.document.geometries[rt.project.document.parts["p_base"].geometry].faces if f.kind == "cylinder")
    out = run("joints.update", joint=j, face={"part": "p_base", "face": face.id})["joint"]
    assert out["origin"][:2] == pytest.approx([12, 7]) and abs(out["axis"][2]) == pytest.approx(1)
