"""Embragues y frenos: resbalan con su par justo, agarran si les sobra, y entre todos hacen una caja automática de verdad."""

from __future__ import annotations

import math
from pathlib import Path

import pytest
from build123d import Cylinder

R, S = 72, 30  # dientes de corona y sol, iguales en los dos trenes
WANTED = {"1": 2 + S / R, "2": 1 + S / R, "3": 1.0, "R": -R / S}


def turn(run, child, parent=None, **more):
    return run("joints.create", type="revolute", parent=parent, child=child, origin=[0, 0, 0], axis=[1, 0, 0], name=child, **more)["joint"]["id"]


@pytest.fixture
def two(add, run):
    """Motor y volante en el mismo eje, sin nada que los una."""
    add("p_motor", Cylinder(20, 10), pos=(0, 0, 0), quat=(0, math.sqrt(0.5), 0, math.sqrt(0.5)))
    add("p_volante", Cylinder(40, 10), pos=(30, 0, 0), quat=(0, math.sqrt(0.5), 0, math.sqrt(0.5)))
    return turn(run, "p_motor"), turn(run, "p_volante")


@pytest.fixture
def simpson(add, run):
    """El tren Simpson entero con discos lisos en lugar de piezas: la salida es el portasatélites delantero con la corona trasera."""
    laid = (0, math.sqrt(0.5), 0, math.sqrt(0.5))
    for k, (pid, radius) in enumerate({"in": 45, "out": 75, "corona": 30, "sol": 20, "porta": 30}.items()):
        add(f"p_{pid}", Cylinder(radius, 15), pos=(k * 20, 0, 0), quat=laid)
    j = {"in": turn(run, "p_in"), "out": turn(run, "p_out", damping=0.0005)}
    j |= {x: turn(run, f"p_{x}", "p_out") for x in ("corona", "sol", "porta")}
    run("joints.couple", first=j["sol"], second=j["corona"], ratio=-S / R)  # vistos desde el portasatélites delantero
    run("joints.couple", first=j["sol"], second=j["porta"], ratio=S / (R + S))  # vistos desde la corona trasera
    make = lambda name, a, b=None: run("joints.clutch", a=f"p_{a}", b=b and f"p_{b}", torque=1.5, name=name)["clutch"]["id"]  # noqa: E731
    c = {"avance": make("avance", "in", "corona"), "directo": make("directo", "in", "sol"), "intermedio": make("intermedio", "sol"), "bajo": make("bajo", "porta")}
    return j, c


GEARS = {"1": ("avance", "bajo"), "2": ("avance", "intermedio"), "3": ("avance", "directo"), "R": ("directo", "bajo"), "N": ()}


def test_it_slips_with_exactly_its_torque_and_then_holds(run, two, sim):
    """Dos volantes, uno girando y otro parado: el par, el tiempo hasta ir juntos, la velocidad común y la energía perdida salen de una cuenta a mano."""
    motor, wheel = two
    cid = run("joints.clutch", a="p_motor", b="p_volante", torque=0.05, name="Embrague")["clutch"]["id"]
    out = sim(duration=0.5, floor=False, initial=[{"joint": motor, "velocity": 3600}], clutches=[{"clutch": cid, "points": [{"t": 0, "value": 1}]}])
    one, two_ = (0.5 * math.pi * r**4 * 0.01 * 7850 for r in (0.02, 0.04))
    speed, joint = math.radians(3600), one * two_ / (one + two_)
    plate = out["clutches"][0]
    assert plate["state"] == "locked" and plate["peak_torque_Nm"] == pytest.approx(0.05, rel=1e-3)
    assert plate["slip_s"] == pytest.approx(joint * speed / 0.05, rel=0.05)
    assert plate["lost_J"] == pytest.approx(0.5 * joint * speed**2, rel=0.05)
    turned = {x["id"]: x["end"] for x in out["joints"]}
    together = math.degrees(speed * one / (one + two_))
    assert turned[wheel] == pytest.approx(together * (0.5 - plate["slip_s"] / 2), rel=0.02)


def test_released_it_does_nothing_and_a_brake_can_be_overcome(run, two, sim):
    motor, wheel = two
    spin = [{"joint": motor, "kind": "velocity", "value": 360, "max_force": 5}]
    end = lambda o, j: next(x for x in o["joints"] if x["id"] == j)["end"]  # noqa: E731
    cid = run("joints.clutch", a="p_motor", b="p_volante", torque=1)["clutch"]["id"]
    assert end(sim(duration=0.4, floor=False, targets=spin), wheel) == pytest.approx(0, abs=1e-3)
    run("joints.clutch", clutch=cid, on=True)
    assert end(sim(duration=0.4, floor=False, targets=spin), wheel) > 20
    run("joints.clutch", clutch=cid, remove=True)
    run("joints.clutch", a="p_volante", torque=0.1, on=True, name="Freno")
    push = lambda nm: [{"part": "p_volante", "torque": [nm, 0, 0]}]  # noqa: E731
    assert abs(end(sim(duration=0.4, floor=False, loads=push(0.09)), wheel)) < 0.05
    assert end(sim(duration=0.4, floor=False, loads=push(0.2)), wheel) > 5


def test_a_light_motor_does_not_overshoot_when_it_drags_a_heavy_wheel(add, run, sim):
    """Su regulador se ajustaba solo a su eje: con un volante cincuenta veces mayor detrás del embrague se pasaba más de la mitad."""
    add("p_motor", Cylinder(15, 10))
    add("p_volante", Cylinder(40, 10), pos=(0, 0, 40))
    motor = run("joints.create", type="revolute", child="p_motor", origin=[0, 0, 0], axis=[0, 0, 1])["joint"]["id"]
    run("joints.create", type="revolute", child="p_volante", origin=[0, 0, 0], axis=[0, 0, 1])
    run("joints.clutch", a="p_motor", b="p_volante", torque=3, on=True)
    out = sim(duration=2, ramp=0, floor=False, targets=[{"joint": motor, "kind": "velocity", "value": 360, "max_force": 5}])
    speed = run("motion.get_series", run=out["run"], joint=motor, channel="velocity")
    assert speed["max"] < 1.25 * 360 and speed["points"][-1][1] == pytest.approx(360, rel=0.03)


@pytest.mark.parametrize("gear", GEARS)
def test_every_gear_of_a_simpson_train(run, simpson, sim, gear):
    j, c = simpson
    out = sim(duration=1.2, floor=False, targets=[{"joint": j["in"], "kind": "velocity", "value": 720, "max_force": 2}],
              shift={"joint": j["out"], "input": j["in"], "gears": [{"name": gear, "clutches": [c[x] for x in GEARS[gear]]}]})
    assert out["stable"]
    row = out["gears"][0]
    if gear == "N":
        assert "ratio" not in row and abs(next(x for x in out["joints"] if x["id"] == j["out"])["end"]) < 1
    else:
        assert row["ratio"] == pytest.approx(WANTED[gear], rel=3e-4)
        assert not any("no alcanzó" in w for w in out["warnings"]), out["warnings"]
        assert {x["name"]: x["state"] for x in out["clutches"]} == {k: "locked" if k in GEARS[gear] else "released" for k in c}


def test_it_shifts_by_itself_under_load(run, simpson, sim):
    j, c = simpson
    on = lambda g: [c[x] for x in GEARS[g]]  # noqa: E731
    shift = {"joint": j["out"], "input": j["in"], "seconds": 0.15, "start": 0.2, "gears": [
        {"name": "N", "up": 0}, {"name": "1", "clutches": on("1"), "up": 1500}, {"name": "2", "clutches": on("2"), "up": 2700, "down": 1100}, {"name": "3", "clutches": on("3"), "down": 2000}]}
    out = sim(duration=3, floor=False, targets=[{"joint": j["in"], "kind": "velocity", "value": 6000, "max_force": 0.2}], shift=shift)
    print(out["gears"], out["clutches"], out["warnings"])
    assert "hunting" not in out
    assert out["stable"] and [g["gear"] for g in out["gears"]] == ["N", "1", "2", "3"]
    for g in out["gears"][1:]:
        assert g["ratio"] == pytest.approx(WANTED[g["gear"]], rel=5e-3)
    assert all(x["peak_torque_Nm"] <= 1.501 for x in out["clutches"])


def test_it_says_what_cannot_be(rt, run, two, fail, add):
    assert fail("joints.clutch", a="p_motor", b="p_volante")["code"] == "params_invalid"
    assert fail("joints.clutch", clutch="c_nada", on=True)["code"] == "clutch_not_found"
    add("p_aparte", Cylinder(5, 5), pos=(0, 200, 0))
    assert fail("joints.clutch", a="p_motor", b="p_aparte", torque=1)["code"] == "clutch_axis"
    run("joints.create", type="revolute", child="p_aparte", origin=[0, 200, 0], axis=[1, 0, 0])
    assert "mismo eje" in fail("joints.clutch", a="p_motor", b="p_aparte", torque=1)["message"]
    cid = run("joints.clutch", a="p_motor", b="p_volante", torque=1)["clutch"]["id"]
    assert run("joints.list")["clutches"][0]["id"] == cid
    low_high = [{"name": "1", "up": 100}, {"name": "2", "down": 200}]
    assert "sin parar" in fail("motion.simulate", shift={"joint": two[1], "gears": low_high})["message"]
    run("parts.delete", parts=["p_volante"])
    assert "clutches" not in run("joints.list")
    run("project.undo")
    assert len(run("joints.list")["clutches"]) == 1


def test_the_same_train_with_its_real_teeth(rt, run, sim):
    """Nueve ruedas de verdad, sin meterse unas en otras al montar ni al girar, y la misma relación."""
    made = run("forge.create", source=(Path(__file__).parent / "simpson.forge").read_text("utf-8"))
    assert not made.get("failed") and not made.get("overlaps")
    part, j = {p.name: k for k, p in rt.project.document.parts.items()}, made["joint_ids"]
    run("joints.create", type="fixed", child=part["Base"])
    make = lambda a, b: run("joints.clutch", a=part[a], b=part[b], torque=3)["clutch"]["id"]  # noqa: E731
    on = [make("Entrada", "Corona delantera"), make("Portasatélites trasero", "Base")]
    make("Sol común", "Base")
    out = sim(duration=0.5, floor=False, targets=[{"joint": j["g_entrada"], "kind": "velocity", "value": 720}], shift={"joint": j["g_salida"], "input": j["g_entrada"], "gears": [{"name": "1", "clutches": on}]})
    assert out["stable"] and not out["passed_through"] and not out["contacts"]
    assert out["gears"][0]["ratio"] == pytest.approx(WANTED["1"], rel=5e-4)
