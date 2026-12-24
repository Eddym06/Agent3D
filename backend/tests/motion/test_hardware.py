"""Tornillería que llega girando suelta: se fija la que no mueve nada y se respeta todo lo demás."""

import pytest
from build123d import Box, Cylinder

from agent3d.plugins.motion.hardware import Link, is_hardware, settle

Z = (0, 0, 1)


def link(key, a, b, type="revolute", at=(0, 0, 0), axis=Z, keep=False):
    return Link(key, type, a, b, at, axis, keep)


@pytest.mark.parametrize("name", ["pan cross head base (26)", "hex nut beater", "bolt2", "Tornillo M6×44 (1)", "arandela", "socket_head_cap_screw", "ISO 4762 M5", "bearing (2)", "drive shaft pin", "Schraube"])
def test_names_of_hardware(name):
    assert is_hardware(name)


@pytest.mark.parametrize("name", ["wheel", "rueda", "pinion", "lead screw", "ball_screw", "Husillo", "Tornillo de potencia", "bearing housing", "spindle", "nutrient", "pomo", "spinner", "Tornillo sinfín", "caster frame"])
def test_names_of_things_that_must_turn(name):
    assert not is_hardware(name)


def test_only_idle_hardware_is_fixed():
    links = [link("rueda", "chasis", "rueda"), link("t", "chasis", "tornillo"), link("rod", "tornillo", "rodamiento"), link("motor", "chasis", "perno", keep=True), link("cerrojo", "chasis", "pasador", "slider")]
    assert settle(links, {"tornillo", "rodamiento", "perno", "pasador"}) == {"rod": "tornillo", "t": "chasis"}


def test_a_hinge_pin_keeps_the_hinge():
    """El pasador gira en las dos piezas: se fija a una y la puerta sigue abriendo."""
    pair = [link("a", "marco", "pasador"), link("b", "pasador", "puerta")]
    assert settle(pair, {"pasador"}) == {"a": "marco"}
    assert settle([pair[0], link("b", "pasador", "puerta", at=(9, 0, 0))], {"pasador"}) == {}, "con otro eje es una biela, no un pasador"
    assert settle([*pair, link("c", "marco", "puerta")], {"pasador"}) == {}, "ya hay otra junta entre las dos"


def test_command_fixes_puts_back_and_undoes(rt, run, add):
    add("p_base", Box(100, 100, 10))
    add("p_t", Cylinder(3, 20), name="tornillo M6")
    add("p_x", Cylinder(3, 20), pos=(20, 0, 0), name="pieza rara")
    add("p_rueda", Cylinder(40, 20), pos=(0, 0, 30), name="rueda")
    ids = {c: run("joints.create", type="revolute", parent="p_base", child=c, origin=at, axis=[0, 0, 1])["joint"]["id"] for c, at in (("p_t", [0, 0, 0]), ("p_x", [20, 0, 0]), ("p_rueda", [0, 0, 30]))}
    run("joints.set_value", joint=ids["p_t"], value=30)
    out = run("joints.fix_hardware")
    assert out["fixed"] == 1 and out["moving_left"] == 2 and [d["part"] for d in out["doubtful"]] == ["p_x"]
    doc = rt.project.document
    assert doc.joints[ids["p_t"]].type == "fixed" and doc.parts["p_t"].pose == doc.parts["p_t"].home
    seen = run("joints.list", actor="agent")
    assert len(seen["joints"]) == 2 and [f["id"] for f in seen["fixed"]] == [ids["p_t"]] and len(run("joints.list")["joints"]) == 3
    assert run("joints.fix_hardware", parts=["p_x"])["fixed"] == 1 and run("joints.fix_hardware")["fixed"] == 0
    run("project.undo"), run("project.undo"), run("project.undo")
    assert rt.project.document.joints[ids["p_t"]].type == "revolute"
