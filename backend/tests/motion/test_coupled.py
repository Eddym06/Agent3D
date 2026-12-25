"""Juntas acopladas: se mueven juntas al colocarlas, en mecanismos distintos, con lazos y en la física."""

from __future__ import annotations

import pytest
from build123d import Box, Cylinder

from agent3d.core.runtime import REPO


@pytest.fixture
def three(add, run):
    """Una base y tres piezas: dos giran y una avanza."""
    add("p_base", Box(300, 100, 5), pos=(0, 0, -10))
    run("joints.create", type="fixed", child="p_base")
    ids = {}
    for name, x in (("a", -100), ("b", 0)):
        add(f"p_{name}", Cylinder(20, 10), pos=(x, 0, 0))
        ids[name] = run("joints.create", type="revolute", parent="p_base", child=f"p_{name}", origin=[x, 0, 0], axis=[0, 0, 1], name=name)["joint"]["id"]
    add("p_c", Box(20, 20, 10), pos=(100, 0, 0))
    ids["c"] = run("joints.create", type="slider", parent="p_base", child="p_c", origin=[100, 0, 0], axis=[1, 0, 0], name="c")["joint"]["id"]
    return ids


def values(rt):
    return {j.name: j.value for j in rt.project.document.joints.values() if j.type != "fixed"}


def test_moving_either_joint_moves_the_whole_chain(rt, run, three, fail):
    run("joints.couple", first=three["a"], second=three["b"], ratio=-0.5, kind="gear")
    run("joints.couple", first=three["b"], second=three["c"], ratio=0.2, kind="rack")
    out = run("joints.set_value", joint=three["a"], value=90)
    assert out["other_joints"] == {three["b"]: -45, three["c"]: -9} and set(out["moved_parts"]) == {"p_a", "p_b", "p_c"}
    assert rt.project.document.parts["p_c"].pose.position[0] == pytest.approx(91)
    run("joints.set_value", joint=three["c"], value=18)
    assert values(rt) == pytest.approx({"a": -180, "b": 90, "c": 18})
    run("joints.set_value", joint=three["a"], value=900)
    assert values(rt)["b"] == pytest.approx(-450), "también con más de una vuelta"
    run("joints.update", joint=three["c"], limits={"lower": -100, "upper": 5})
    assert "«c»" in fail("joints.set_value", joint=three["a"], value=-90)["message"], "el tope de la que sigue también cuenta"
    assert len(run("joints.list")["couplings"]) == 2
    run("joints.couple", first=three["c"], second=three["b"])
    assert fail("joints.couple", first=three["c"], second=three["b"])["code"] == "couple_none"
    run("joints.set_value", joint=three["a"], value=0)
    assert values(rt)["c"] == pytest.approx(-90) and values(rt)["b"] == 0


def test_couplings_across_two_separate_mechanisms(rt, run, add, three):
    add("p_far", Box(50, 50, 5), pos=(0, 500, 0))
    add("p_hand", Box(5, 30, 5), pos=(0, 515, 8))
    far = run("joints.create", type="revolute", parent="p_far", child="p_hand", origin=[0, 500, 0], axis=[0, 0, 1], name="hand")["joint"]["id"]
    run("joints.couple", first=three["a"], second=far, ratio=2)
    run("joints.set_value", joint=three["a"], value=45)
    assert values(rt)["hand"] == 90 and rt.project.document.parts["p_hand"].pose.position == pytest.approx((-15, 500, 8), abs=1e-6)


def test_coupling_after_moving_puts_the_second_where_it_belongs(rt, run, three):
    run("joints.set_value", joint=three["a"], value=30)
    run("joints.couple", first=three["a"], second=three["b"], ratio=-1)
    assert values(rt)["b"] == -30
    run("joints.reset")
    assert values(rt) == {"a": 0, "b": 0, "c": 0}


def test_impossible_couplings_change_nothing(rt, run, three, fail):
    run("joints.couple", first=three["a"], second=three["b"], ratio=-1, kind="gear")
    run("joints.couple", first=three["b"], second=three["c"], ratio=1)
    assert fail("joints.couple", first=three["c"], second=three["a"], ratio=1)["code"] == "couple_loop"
    assert fail("joints.couple", first=three["a"], second=three["a"], ratio=1)["code"] == "couple_same"
    assert fail("joints.couple", first=three["a"], second=three["c"], ratio=0)["code"] == "couple_ratio"
    assert len(rt.project.document.couplings) == 2
    run("joints.couple", first=three["a"], second=three["b"], ratio=-3)
    assert len(rt.project.document.couplings) == 2, "las mismas dos juntas: cambia el que había"


def test_couplings_go_away_with_their_joints_and_come_back_with_undo(rt, run, three, tmp_path):
    run("joints.couple", first=three["a"], second=three["b"], ratio=-1)
    run("parts.delete", parts=["p_b"])
    assert not rt.project.document.couplings
    run("project.undo")
    assert len(rt.project.document.couplings) == 1
    path = str(rt.home / "acople.a3d")
    run("project.save", path=path)
    run("project.open", path=path)
    assert len(rt.project.document.couplings) == 1
    assert "acople" in run("joints.update", joint=three["b"], type="slider")["warnings"][0] and not rt.project.document.couplings


def test_a_loop_keeps_closing_while_it_drives_something_else(rt, run, add):
    """El cigüeñal mueve el pistón por su lazo, y el pistón, por un acople, una aguja que está aparte."""
    run("project.open", path=str(REPO / "examples" / "biela" / "biela.a3d"), discard=True)
    add("p_needle", Box(2, 20, 2), pos=(0, 300, 0))
    needle = run("joints.create", type="revolute", child="p_needle", origin=[0, 300, 0], axis=[0, 0, 1])["joint"]["id"]
    run("joints.couple", first="j_piston", second=needle, ratio=3)
    out = run("joints.set_value", joint="j_crank", value=37)["other_joints"]
    assert abs(out["j_piston"]) > 1 and out[needle] == pytest.approx(3 * out["j_piston"], abs=1e-3)
    # Y al revés: la aguja mueve el pistón, y con él todo el lazo.
    run("joints.set_value", joint=needle, value=out[needle] / 2)
    assert rt.project.document.joints["j_piston"].value == pytest.approx(out["j_piston"] / 2, abs=1e-3)
    assert all("detached" not in j for j in run("joints.list")["joints"])


def test_in_physics_a_motor_drives_the_coupled_joints(run, three, sim):
    run("joints.couple", first=three["a"], second=three["b"], ratio=-0.5, kind="gear")
    run("joints.couple", first=three["b"], second=three["c"], ratio=0.2, kind="rack")
    run("joints.update", joint=three["a"], motor={"kind": "velocity", "target": 180, "max_force": 5})
    end = {j["name"]: j["end"] for j in sim(duration=1.0, floor=False)["joints"]}
    assert end["a"] > 100, "el motor arranca con rampa"
    assert end["b"] == pytest.approx(-0.5 * end["a"], abs=0.1) and end["c"] == pytest.approx(0.2 * end["b"], abs=0.02)


def test_live_physics_follows_whichever_joint_is_driven_last(rt, run, three):
    run("joints.couple", first=three["a"], second=three["b"], ratio=-0.5, kind="gear")
    run("joints.couple", first=three["b"], second=three["c"], ratio=0.2, kind="rack")
    info = rt.jobs.wait(run("motion.live_start", floor=False).id, 120)
    assert info.status == "done", info.error
    try:
        at = lambda out: {j["name"]: j["value"] for j in out["joints"]}  # noqa: E731
        run("motion.live_drive", joint=three["a"], value=60, seconds=0.6)
        first = at(run("motion.live_read", seconds=0.5))
        assert first["a"] == pytest.approx(60, abs=1) and first["b"] == pytest.approx(-30, abs=0.6) and first["c"] == pytest.approx(-6, abs=0.15)
        run("motion.live_drive", joint=three["c"], value=8, seconds=0.6)
        then = at(run("motion.live_read", seconds=0.5))
        assert then["c"] == pytest.approx(8, abs=0.2) and then["a"] == pytest.approx(-80, abs=2)
    finally:
        from agent3d.plugins.motion.live import _open
        if rt in _open:
            _open[rt].end("prueba")


def test_a_light_pinion_pushes_a_heavy_rack_with_all_its_torque(rt, run, add, sim):
    """Un piñón de gramos que mueve algo pesado: el acople no puede ceder como una goma. La fuerza sale de par / radio."""
    add("p_base", Box(200, 60, 5), pos=(0, 0, -10))
    run("joints.create", type="fixed", child="p_base")
    add("p_pin", Cylinder(4, 5), pos=(-60, 0, 0), density=1000)
    add("p_jaw", Box(20, 20, 10), pos=(0, 0, 0))
    add("p_wall", Box(10, 40, 20), pos=(35, 0, 3))
    run("joints.create", type="fixed", child="p_wall", parent="p_base")
    pin = run("joints.create", type="revolute", parent="p_base", child="p_pin", origin=[-60, 0, 0], axis=[0, 0, 1], name="pinon")["joint"]["id"]
    jaw = run("joints.create", type="slider", parent="p_base", child="p_jaw", origin=[0, 0, 0], axis=[1, 0, 0], name="dedo")["joint"]["id"]
    run("joints.couple", first=pin, second=jaw, ratio=0.12217305, kind="rack")  # 7 mm de radio
    s = sim(duration=1.5, targets=[{"joint": pin, "kind": "position", "value": 300, "max_force": 0.04}])
    end = {j["name"]: j["end"] for j in s["joints"]}
    assert end["dedo"] == pytest.approx(20, abs=0.3), "llega a la pared y se queda"
    assert end["pinon"] * 0.12217305 == pytest.approx(end["dedo"], abs=0.2), "los dos siguen juntos aunque empuje"
    push = next(c for c in s["contacts"] if {c["a"], c["b"]} == {"p_jaw", "p_wall"})
    assert push["mean_force_N"] > 0.7 * 0.04 / 0.007, push


def test_a_joint_left_without_a_target_is_named(run, three, sim):
    s = sim(duration=0.2, targets=[{"joint": three["a"], "kind": "position", "value": 5, "max_force": 5}])
    assert any("se mueven libres" in w and "b" in w and "c" in w for w in s["warnings"]), s["warnings"]
