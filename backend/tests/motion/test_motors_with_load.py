"""Un motor con fuerza de sobra hace lo que se le pide aunque lleve carga: antes, con piezas ligeras, cedía sin decirlo."""

import pytest
from build123d import Box, Cylinder


@pytest.fixture
def lift(add, run):
    """Un carro de 124 g que sube por una guía."""
    add("base", Box(60, 20, 300), pos=(0, 0, 150))
    run("joints.create", type="fixed", child="base")
    add("cart", Box(60, 40, 40), pos=(0, 31, 70), density=1290)
    return run("joints.create", type="slider", parent="base", child="cart", origin=[0, 11, 70], axis=[0, 0, 1], name="sube",
               limits={"lower": 0, "upper": 200})["joint"]["id"]


@pytest.fixture
def arm(add, run):
    add("base", Box(40, 40, 10), pos=(0, 0, -20))
    run("joints.create", type="fixed", child="base")
    add("drum", Cylinder(10, 10), density=1290)
    return run("joints.create", type="revolute", parent="base", child="drum", origin=[0, 0, 0], axis=[0, 0, 1], name="giro")["joint"]["id"]


@pytest.mark.parametrize("draft", [False, True])
@pytest.mark.parametrize("limit", [100, None])
def test_it_climbs_with_its_weight(lift, sim, draft, limit):
    out = sim(duration=1.5, floor=False, draft=draft, targets=[{"joint": lift, "kind": "velocity", "value": 10, **({"max_force": limit} if limit else {})}])
    j = out["joints"][0]
    assert j["end"] == pytest.approx(10 * (1.5 - 0.2), rel=0.02) and not [w for w in out["warnings"] if "motor" in w]
    assert abs(j["peak_motor"]) == pytest.approx(0.0960 * 1.290 * 9.81, rel=0.1)  # Lo que pesa


def test_a_twist_from_outside_does_not_win(arm, sim):
    push = [{"part": "drum", "torque": [0, 0, -0.1]}]
    go = lambda **t: sim(duration=1, floor=False, loads=push, targets=[{"joint": arm, "max_force": 2, **t}])["joints"][0]  # noqa: E731
    assert go(kind="velocity", value=60)["end"] == pytest.approx(48, rel=0.02)
    still = go(kind="position", value=0)
    assert max(abs(still["min"]), abs(still["max"])) < 0.5 and abs(still["peak_motor"]) == pytest.approx(0.1, rel=0.1)
    # Una carga que llega de repente también se corrige
    late = sim(duration=1, floor=False, loads=[{**push[0], "start": 0.5}], targets=[{"joint": arm, "kind": "position", "value": 30, "max_force": 2}])
    assert late["joints"][0]["end"] == pytest.approx(30, abs=0.5)


def test_a_weak_motor_still_loses_and_says_so(lift, sim):
    out = sim(duration=1, floor=False, targets=[{"joint": lift, "kind": "velocity", "value": 10, "max_force": 0.6}])
    assert out["joints"][0]["end"] < 0.1 and out["joints"][0]["motor_saturated"]
    assert any("no alcanzó" in w for w in out["warnings"]), "estar en el tope de abajo queriendo subir no es haber llegado"


def test_stiffness_set_by_hand_gives_way(arm, sim, run):
    run("joints.update", joint=arm, motor={"kind": "position", "target": 0, "stiffness": 1.0, "max_force": 2, "enabled": True})
    out = sim(duration=1, floor=False, loads=[{"part": "drum", "torque": [0, 0, -0.1]}])
    assert out["joints"][0]["end"] == pytest.approx(-5.73, rel=0.05)  # 0,1 N·m entre 1 N·m por radián
