"""Muelles en las juntas, frente a la cuenta hecha a mano."""

from __future__ import annotations

import math

import numpy as np
import pytest
from build123d import Box

from agent3d.plugins.motion.simulate import decode

G = 9.81


def series(rt, summary, joint, key):
    run = decode(rt.project.results[f"motion/{summary['run']}"])
    col = next(i for i, c in enumerate(run.head["channels"]) if c["joint"] == joint and c["key"] == key)
    return run.times.astype(float), run.series[:, col].astype(float)


def cart(add, run, mass=0.1, axis=(1, 0, 0), kind="slider", **joint):
    add("p_base", Box(20, 20, 20), pos=(0, 0, 0))
    run("joints.create", type="fixed", child="p_base")
    add("p_car", Box(10, 10, 10), pos=(0, 0, 60), density=mass / (1000 * 1e-9))
    return run("joints.create", type=kind, parent="p_base", child="p_car", origin=[0, 0, 60], axis=list(axis), **joint)["joint"]["id"]


def test_it_swings_at_the_right_pace(rt, run, add, sim):
    jid = cart(add, run, spring={"stiffness": 0.05, "rest": 5})  # 50 N/m con 0,1 kg
    t, x = series(rt, sim(duration=3, floor=False, fps=240), jid, "value")
    up = np.where((x[:-1] < 5) & (x[1:] >= 5))[0]
    cross = t[up] + (t[up + 1] - t[up]) * (5 - x[up]) / (x[up + 1] - x[up])
    assert float(np.diff(cross).mean()) == pytest.approx(2 * math.pi * math.sqrt(0.1 / 50), rel=5e-3)
    assert x.max() == pytest.approx(10, abs=0.1) and x.min() == pytest.approx(0, abs=0.1)


def test_a_weight_hangs_where_hooke_says(rt, run, add, sim):
    jid = cart(add, run, axis=(0, 0, 1), damping=2.0, spring={"stiffness": 0.2})
    _, x = series(rt, sim(duration=3, floor=False), jid, "value")
    assert x[-1] == pytest.approx(-0.1 * G / 0.2, rel=5e-3)


def test_a_hinge_spring_is_in_newton_metres_per_degree(rt, run, add, sim):
    add("p_base", Box(20, 20, 20), pos=(0, 0, 0))
    run("joints.create", type="fixed", child="p_base")
    add("p_arm", Box(100, 10, 10), pos=(50, 0, 60), density=0.2 / (10000 * 1e-9))
    jid = run("joints.create", type="revolute", parent="p_base", child="p_arm", origin=[0, 0, 60], axis=[0, 1, 0], damping=0.01, spring={"stiffness": 0.02})["joint"]["id"]
    _, a = series(rt, sim(duration=4, floor=False), jid, "value")
    assert 0.02 * a[-1] == pytest.approx(0.2 * G * 0.05 * math.cos(math.radians(a[-1])), rel=5e-3)


@pytest.mark.parametrize(("push", "moves"), [(3.0, False), (6.0, True)])
def test_a_preload_holds_until_it_is_beaten(rt, run, add, sim, push, moves):
    """0,5 N/mm y 8 mm de precarga: 4 N contra el tope. Con 6 N avanza 4 mm más."""
    jid = cart(add, run, damping=5.0, limits={"lower": 0, "upper": 10}, spring={"stiffness": 0.5, "rest": -8}, motor={"kind": "torque", "target": push})
    _, x = series(rt, sim(duration=2, floor=False), jid, "value")
    assert x[-1] == pytest.approx(4 if moves else 0, abs=0.05)


@pytest.mark.parametrize("draft", [False, True])
def test_a_preload_does_not_push_a_light_piece_through_its_stop(rt, run, add, sim, draft):
    jid = cart(add, run, mass=0.002, limits={"lower": 0, "upper": 10}, spring={"stiffness": 0.5, "rest": -8})
    _, x = series(rt, sim(duration=1, floor=False, draft=draft), jid, "value")
    assert np.abs(x).max() < 0.05


def test_live_a_preload_stays_at_its_stop(rt, run, add):
    cart(add, run, mass=0.002, limits={"lower": 0, "upper": 10}, spring={"stiffness": 0.5, "rest": -8})
    assert rt.jobs.wait(run("motion.live_start", anchors=["p_base"]).id, 60).status == "done"
    try:
        assert run("motion.live_read", seconds=0.5)["joints"][0]["value"] == pytest.approx(0, abs=0.05)
    finally:
        run("motion.live_control", action="stop")


def test_a_hard_spring_on_a_light_piece_does_not_blow_up(rt, run, add, sim):
    jid = cart(add, run, mass=0.0005, limits={"lower": -10, "upper": 10}, spring={"stiffness": 200, "rest": 3})
    s = sim(duration=0.3, floor=False, draft=True)
    _, x = series(rt, s, jid, "value")
    assert np.abs(x).max() < 7 and x[-1] == pytest.approx(3, abs=0.05)
    assert any("Muelle muy duro" in w for w in s["warnings"])


def test_holding_counts_the_spring(run, add):
    cart(add, run, axis=(0, 0, 1), name="sube", limits={"lower": 0, "upper": 10}, spring={"stiffness": 0.5, "rest": -8})
    row = next(j for j in run("joints.hold")["joints"] if j["name"] == "sube")
    assert row["now"] == pytest.approx(0.1 * G + 4, rel=1e-3) and row["worst"] == pytest.approx(0.1 * G + 9, rel=1e-3)


def test_it_is_changed_removed_and_refused_where_it_makes_no_sense(rt, run, add, fail):
    jid = cart(add, run, spring={"stiffness": 1})
    joint = lambda: rt.project.document.joints[jid]  # noqa: E731
    run("joints.update", joint=jid, spring={"stiffness": 2, "rest": 4})
    assert joint().spring.rest == 4
    assert fail("joints.update", joint=jid, spring={"stiffness": 0})["code"] == "params_invalid"
    run("joints.update", joint=jid, type="revolute")  # N/mm no son N·m por grado
    assert joint().spring is None
    run("joints.update", joint=jid, spring={"stiffness": 1})
    run("joints.update", joint=jid, spring=None)
    assert joint().spring is None
    run("joints.update", joint=jid, type="ball")
    assert fail("joints.update", joint=jid, spring={"stiffness": 1})["code"] == "joint_spring"
