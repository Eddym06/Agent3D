"""Esfuerzo para sostenerse, frente a la cuenta hecha a mano."""

from __future__ import annotations

import pytest
from build123d import Box

G = 9.81


@pytest.fixture
def arm(add, run):
    """Dos barras de 1 kg y 0,5 kg en voladizo, de 200 y 100 mm, con codo."""
    add("p_base", Box(20, 20, 20), pos=(0, 0, 0))
    run("joints.create", type="fixed", child="p_base")
    add("p_one", Box(200, 10, 10), pos=(100, 0, 0), density=1 / (200 * 100 * 1e-9))
    add("p_two", Box(100, 10, 10), pos=(250, 0, 0), density=0.5 / (100 * 100 * 1e-9))
    one = run("joints.create", type="revolute", parent="p_base", child="p_one", origin=[0, 0, 0], axis=[0, 1, 0], name="hombro",
              limits={"lower": -90, "upper": 90}, motor={"kind": "position", "max_force": 5})["joint"]["id"]
    two = run("joints.create", type="revolute", parent="p_one", child="p_two", origin=[200, 0, 0], axis=[0, 1, 0], name="codo", limits={"lower": 0, "upper": 120})["joint"]["id"]
    return one, two


def by_name(out):
    return {j["name"]: j for j in out["joints"]}


def test_torques_match_the_hand_calculation(run, arm):
    out = by_name(run("joints.hold", loads=[{"part": "p_two", "mass": 0.2, "point": [300, 0, 0]}]))
    shoulder, elbow = G * (1 * 0.1 + 0.5 * 0.25 + 0.2 * 0.3), G * (0.5 * 0.05 + 0.2 * 0.1)
    assert abs(out["hombro"]["now"]) == pytest.approx(shoulder, rel=1e-3) and abs(out["codo"]["now"]) == pytest.approx(elbow, rel=1e-3)
    assert out["hombro"]["margin"] == pytest.approx(5 / shoulder, rel=1e-3)


def test_the_worst_posture_is_found_from_any_other(run, arm):
    straight = abs(by_name(run("joints.hold"))["hombro"]["now"])
    run("joints.set_value", joint=arm[0], value=80)
    run("joints.set_value", joint=arm[1], value=100)
    bent = by_name(run("joints.hold"))["hombro"]
    assert abs(bent["now"]) < 0.5 * straight and abs(bent["worst"]) == pytest.approx(straight, rel=0.01)
    assert set(bent["worst_at"]) == {"hombro", "codo"}
    assert "worst" not in by_name(run("joints.hold", worst=False))["hombro"]


def test_a_vertical_slider_holds_the_weight_and_a_rack_passes_it_to_the_pinion(add, run):
    add("p_base", Box(20, 20, 20))
    run("joints.create", type="fixed", child="p_base")
    add("p_lift", Box(10, 10, 10), pos=(0, 0, 50), density=2 / (1000 * 1e-9))
    add("p_pin", Box(1, 1, 1), pos=(50, 0, 0), density=0.001)
    lift = run("joints.create", type="slider", parent="p_base", child="p_lift", origin=[0, 0, 0], axis=[0, 0, 1], name="sube")["joint"]["id"]
    pin = run("joints.create", type="revolute", parent="p_base", child="p_pin", origin=[50, 0, 0], axis=[0, 1, 0], name="pinon")["joint"]["id"]
    run("joints.couple", first=pin, second=lift, ratio=0.1745329, kind="rack")  # 10 mm de radio
    out = by_name(run("joints.hold"))
    assert out["sube"]["now"] == pytest.approx(2 * G, rel=1e-3) and out["sube"]["unit"] == "N"
    assert out["pinon"]["now"] == pytest.approx(2 * G * 0.010, rel=1e-3)


def test_refusals_say_what_to_do(rt, run, add, fail):
    assert fail("joints.hold")["code"] == "nothing_to_simulate"
    add("p_a", Box(1, 1, 1))
    assert fail("joints.hold")["code"] == "nothing_moves"
