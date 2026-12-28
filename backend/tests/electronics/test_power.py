"""Pilas, motor y controlador: las cuentas de `power` contra las hechas a mano, y con el programa real de la placa."""

from __future__ import annotations

import base64
import json
from pathlib import Path

import pytest
from build123d import Cylinder, Pos

from agent3d.core.models import Joint
from agent3d.plugins.electronics.net import Circuit, review
from agent3d.plugins.electronics.parts import Battery, Bridge, Motor, Servo
from agent3d.plugins.electronics.power import Grid, mixes
from agent3d.plugins.electronics.schema import Electronics, catalog, props, store
from agent3d.plugins.firmware import build

HERE = Path(__file__).parent
CODE = {"main.ino": (HERE / "motores.ino").read_text("utf-8")}
STILL = [({}, 1.0)]


def plan(components, *wires):
    return Electronics.model_validate({"components": components, "wires": {f"w{i}": {"from": a, "to": b} for i, (a, b) in enumerate(wires)}})


def grid(data):
    parts = {}
    for cid, c in data.components.items():
        spec = catalog()[c.type]
        if spec["kind"] == "battery":
            parts[cid] = Battery(spec["battery"], props(data, c))
        elif spec["kind"] == "motor":
            parts[cid] = Motor(spec["motor"])
        elif spec["kind"] == "driver":
            parts[cid] = Bridge(spec["driver"], bool(props(data, c)["regulator"]))
        elif spec["kind"] == "servo":
            parts[cid] = Servo(spec["servo"], 500, 2500)
    return Grid(Circuit(data), parts), parts


def run_motor(g, parts, seconds, levels=STILL):
    for _ in range(round(seconds / 0.005)):
        g.step(0.005, {"uno": True}, levels)
        for p in parts.values():
            if isinstance(p, Motor):
                p.step(0.005)


@pytest.mark.parametrize(("kind", "config", "volts", "ohms"), [
    ("battery_aa_1", None, 1.58, 0.2), ("battery_aa_2", "serie", 3.16, 0.4), ("battery_aa_2", "paralelo", 1.58, 0.1),
    ("battery_aa_4", "serie", 6.32, 0.8), ("battery_aa_4", "paralelo", 1.58, 0.05), ("battery_aa_4", "mixto", 3.16, 0.2)])
def test_every_way_of_joining_cells(kind, config, volts, ohms):
    how = {"config": config} if config else {}
    g, parts = grid(plan({"b": {"type": kind, "props": how}}))
    g.step(0.005, {}, STILL)
    assert parts["b"].emf == pytest.approx(volts, abs=0.01) and parts["b"].ohms == pytest.approx(ohms, abs=0.001)
    assert parts["b"].state()["volts"] == pytest.approx(volts, abs=0.01)


def test_cells_drain_and_last_twice_as_long_in_parallel():
    left = {}
    for config in ("serie", "paralelo"):
        b = Battery(catalog()["battery_aa_2"]["battery"], {"config": config, "cell": "alcalina", "charge": 100, "reversed": 0})
        for _ in range(3600):
            b.drain(0.285, 1.0, 1.0)  # Una hora a 285 mA: la décima parte de una pila
        left[config] = b.charge
    assert left["serie"] == pytest.approx(0.9, abs=0.001) and left["paralelo"] == pytest.approx(0.95, abs=0.001)


@pytest.mark.parametrize(("config", "count", "emf"), [("serie", 1, 3.16), ("serie", 2, 0.0), ("paralelo", 1, 0.79)])
def test_reversed_cells(config, count, emf, rt):
    data = plan({"b": {"type": "battery_aa_4", "props": {"config": config, "reversed": count}}, "m": {"type": "motor_dc_130"}}, ("b.POS", "m.M1"), ("b.NEG", "m.M2"))
    assert grid(data)[1]["b"].emf == pytest.approx(emf, abs=0.01)
    assert "battery_reversed" in [w["code"] for w in review(data, rt.project.document)]


def test_motor_free_and_blocked():
    """A 6 V de verdad da las cifras de su ficha; parado, su resistencia manda."""
    m = Motor(catalog()["motor_dc_130"]["motor"])
    for _ in range(400):
        m.feel((6 - m.k * m.speed) / m.ohms, 6, 1)
        m.step(0.005)
    s = m.state()
    assert s["rpm"] == pytest.approx(11500, rel=0.01) and s["current_mA"] == pytest.approx(70, abs=3) and not s["stalled"]
    m.speed = 0
    m.feel(6 / m.ohms, 6, 1)
    assert m.state()["torque_mNm"] == pytest.approx(3.3, abs=0.1)


def test_motor_on_cells_by_hand():
    """2 pilas en serie: 3,16 V y 0,4 ohmios. Bloqueado, I = 3,16 / (7,5 + 0,4) = 0,4 A."""
    g, parts = grid(plan({"b": {"type": "battery_aa_2"}, "m": {"type": "motor_dc_130"}}, ("b.POS", "m.M1"), ("b.NEG", "m.M2")))
    g.step(0.005, {}, STILL)
    assert parts["m"].amps == pytest.approx(0.4, abs=0.002) and parts["b"].volts == pytest.approx(3.0, abs=0.005)
    run_motor(g, parts, 1.5)
    assert 5000 < parts["m"].state()["rpm"] < 6200
    back, moved = grid(plan({"b": {"type": "battery_aa_2"}, "m": {"type": "motor_dc_130"}}, ("b.POS", "m.M2"), ("b.NEG", "m.M1")))
    run_motor(back, moved, 1.5)
    assert moved["m"].speed == pytest.approx(-parts["m"].speed, rel=1e-6)


BRIDGE = [("b.POS", "d.12V"), ("b.NEG", "d.GND"), ("d.GND", "uno.GND"), ("d.OUT1", "m.M1"), ("d.OUT2", "m.M2"),
          ("d.ENA", "uno.D5"), ("d.IN1", "uno.D7"), ("d.IN2", "uno.D8")]
WITH = {"uno": {"type": "arduino_uno"}, "d": {"type": "driver_l298n"}, "m": {"type": "motor_dc_130"}}


def test_bridge_keeps_part_of_the_volts():
    """4 pilas, bloqueado: I = (6,32 − 1,4) / (0,8 + 0,65 + 7,5 + 0,5) ≈ 0,52 A."""
    g, parts = grid(plan({**WITH, "b": {"type": "battery_aa_4"}}, *BRIDGE))
    ahead = [({"uno.D5": 1, "uno.D7": 1, "uno.D8": 0}, 1.0)]
    for _ in range(4):  # El regulador tarda un par de tramos en arrancar
        g.step(0.005, {"uno": True}, ahead)
    assert parts["m"].amps == pytest.approx(0.515, abs=0.01) and parts["d"].logic < 4.5
    run_motor(g, parts, 1.5, ahead)
    full = parts["m"].state()["rpm"]
    run_motor(g, parts, 1.5, [({"uno.D5": 1, "uno.D7": 0, "uno.D8": 1}, 1.0)])
    assert parts["m"].state()["rpm"] == pytest.approx(-full, rel=0.02)
    run_motor(g, parts, 1.5, [({"uno.D5": 1, "uno.D7": 1, "uno.D8": 0}, 0.5), ({"uno.D5": 0, "uno.D7": 1, "uno.D8": 0}, 0.5)])
    assert 0.4 * full < parts["m"].state()["rpm"] < full


def test_bridge_with_two_cells_moves_nothing():
    g, parts = grid(plan({**WITH, "b": {"type": "battery_aa_2"}}, *BRIDGE))
    run_motor(g, parts, 0.5, [({"uno.D5": 1, "uno.D7": 1, "uno.D8": 0}, 1.0)])
    assert not parts["d"].works and parts["m"].speed == 0


def test_mixes_add_up():
    shares, last = mixes({"uno.D5": 0, "uno.D7": 1}, {"uno.D5": [(1, 1000), (0, 1500), (1, 3000), (0, 3500)]}, 0, 5000)
    assert {k["uno.D5"]: round(v, 3) for k, v in shares} == {0: 0.8, 1: 0.2} and last == {"uno.D5": 0, "uno.D7": 1}


@pytest.mark.parametrize(("components", "wires", "code"), [
    ({"uno": {"type": "arduino_uno"}, "m": {"type": "motor_dc_130"}}, [("uno.D9", "m.M1"), ("uno.GND", "m.M2")], "pin_overload"),
    ({"b": {"type": "battery_aa_4"}}, [("b.POS", "b.NEG")], "short"),
    ({"b": {"type": "battery_aa_2"}, "s": {"type": "servo_mg90s"}}, [("b.POS", "s.VCC"), ("b.NEG", "s.GND")], "voltage"),
    ({"b": {"type": "battery_aa_4"}, "m": {"type": "motor_dc_130"}}, [("b.POS", "m.M1")], "no_power"),
    ({**WITH, "b": {"type": "battery_aa_4"}}, BRIDGE, "low_logic"),
    ({**WITH, "b": {"type": "battery_aa_2"}}, BRIDGE, "voltage"),
    ({**WITH, "b": {"type": "battery_aa_4"}}, [w for w in BRIDGE if w != ("d.GND", "uno.GND")], "no_ground"),
    ({**WITH, "b": {"type": "battery_aa_4"}}, [*BRIDGE, ("uno.5V", "d.5V")], "two_sources"),
])
def test_warnings_before_burning_anything(components, wires, code, rt):
    out = review(plan(components, *wires), rt.project.document)
    assert code in [w["code"] for w in out], out
    assert all(w["text"] and w["fix"] for w in out)


def test_good_wiring_has_no_warnings(rt):
    good = plan({**WITH, "d": {"type": "driver_l298n", "props": {"regulator": 0}}, "b": {"type": "battery_aa_4"}}, *BRIDGE, ("uno.5V", "d.5V"))
    assert [w["code"] for w in review(good, rt.project.document)] == ["no_program"]


# --- Con el programa de verdad ---


@pytest.fixture
def burn(rt, emulator):
    def _burn(data):
        data.programs["uno"] = build_program()
        rt.edit("montar", lambda doc: store(doc, data))
        report = {"source": build.source_of(data.programs["uno"]), "ok": True, "errors": [], "warnings": [], "size": {},
                  "hex": base64.b64encode((HERE / "motores.uno.hex").read_bytes()).decode()}
        rt.project.results[build.key("uno")] = json.dumps(report).encode()

    return _burn


def build_program():
    from agent3d.plugins.electronics.schema import program
    return program(CODE, "arduino:avr:uno")


def test_real_pwm_moves_the_motor(burn, run, job):
    burn(plan({**WITH, "d": {"type": "driver_l298n", "props": {"regulator": 0}}, "b": {"type": "battery_aa_4"}}, *BRIDGE, ("uno.5V", "d.5V")))
    job("electronics.start")
    say = lambda text: run("firmware.send", component="uno", text=text)  # noqa: E731
    run("electronics.read", seconds=0.3)
    say("+"), say("v255")
    full = run("electronics.read", seconds=1)["components"]
    say("v128")
    half = run("electronics.read", seconds=1)["components"]
    say("-")
    back = run("electronics.read", seconds=1)["components"]
    say("v0")
    off = run("electronics.read", seconds=1.5)["components"]
    print("\n", full["m"], "\n", half["m"], "\n", back["m"], "\n", off["m"], "\n", full["b"], full["d"])
    assert full["m"]["rpm"] > 7000 and 0.4 * full["m"]["rpm"] < half["m"]["rpm"] < full["m"]["rpm"]
    assert back["m"]["rpm"] == pytest.approx(-half["m"]["rpm"], rel=0.05) and abs(off["m"]["rpm"]) < 100
    assert full["b"]["current_mA"] > 60 and full["b"]["volts"] < 6.32


def test_motor_turns_a_joint_through_a_gearbox(burn, run, job, rt, add):
    """Una rueda con reducción 48:1: gira unas 48 veces más despacio que el motor y en su sentido."""
    from build123d import Box

    add("p_base", Box(40, 40, 10))
    add("p_wheel", Pos(0, 0, 0) * Cylinder(32, 8), pos=(0, 0, 20))
    rt.edit("junta", lambda doc: doc.joints.update(j_w=Joint(id="j_w", name="Rueda", type="revolute", parent="p_base", child="p_wheel", origin=(0, 0, 20), axis=(0, 0, 1))))
    data = plan({**WITH, "m": {"type": "motor_dc_130", "drives": {"joint": "j_w", "scale": 1 / 48}},
                 "d": {"type": "driver_l298n", "props": {"regulator": 0}}, "b": {"type": "battery_aa_4"}}, *BRIDGE, ("uno.5V", "d.5V"))
    burn(data)
    job("electronics.start", anchors=["p_base"])
    run("electronics.read", seconds=0.3)
    run("firmware.send", component="uno", text="+")
    run("firmware.send", component="uno", text="v255")
    first = run("electronics.read", seconds=1.0)
    out = run("electronics.read", seconds=1.0)
    turned = [next(j["value"] for j in x["joints"] if j["id"] == "j_w") for x in (first, out)]
    print("\n", out["components"]["m"], turned)
    assert (turned[1] - turned[0]) / 6 == pytest.approx(out["components"]["m"]["rpm"] / 48, rel=0.1)
    assert out["components"]["m"]["rpm"] > 5000


def test_mg90s_on_four_cells(burn, run, job, arm):
    """Con 4 pilas el servo se mueve y las pilas lo notan; al gastarse, deja de poder."""
    wires = [("b.POS", "s.VCC"), ("b.NEG", "s.GND"), ("b.NEG", "uno.GND"), ("uno.D9", "s.SIG")]
    kit = {"uno": {"type": "arduino_uno"}, "s": {"type": "servo_mg90s", "drives": {"joint": "j_arm", "offset": -90}}, "b": {"type": "battery_aa_4"}}
    burn(plan(kit, *wires))
    job("electronics.start", anchors=["p_post"])
    run("electronics.read", seconds=0.5)
    run("firmware.send", component="uno", text="p2500")
    out = run("electronics.read", seconds=0.6)
    print("\n", out["components"]["s"], out["components"]["b"], out["during"])
    assert out["components"]["s"]["angle_deg"] == pytest.approx(180, abs=1) and 5.8 < out["components"]["s"]["volts"] < 6.33
    assert out["during"]["b"]["current_max_mA"] > 15
    run("electronics.apply", components={"b": {"props": {"charge": 0}}})
    run("firmware.send", component="uno", text="p500")
    out = run("electronics.read", seconds=0.6)
    assert not out["components"]["s"]["powered"] and out["components"]["s"]["angle_deg"] == pytest.approx(180, abs=5)


def test_packs_in_series_add_up_and_have_ground():
    both = {**WITH, "b": {"type": "battery_aa_4"}, "c": {"type": "battery_aa_2"}, "m": {"type": "motor_dc_130", "drives": None}}
    wires = [("b.POS", "c.NEG"), ("c.POS", "d.12V"), ("c.POS", "uno.VIN"), ("b.NEG", "d.GND"), ("b.NEG", "uno.GND")]
    circuit = Circuit(plan(both, *wires))
    assert circuit.feed("d")[1] == pytest.approx(9, abs=0.6)
    assert Circuit(plan(both, *wires[:3])).feed("d") is None  # Sin masa sigue sin haber circuito


def test_geared_motor_has_the_torque_of_its_sheet():
    spec = catalog()["motor_tt"]["motor"]
    m = Motor(spec)
    m.feel(spec["stall_mA"] / 1000, 6, 1)
    assert m.push() * 1000 == pytest.approx(78.5, rel=0.01)
    for _ in range(4000):
        m.feel((6 - m.k * m.speed) / m.ohms, 6, 1)
        m.step(0.001)
    assert m.state()["rpm"] == pytest.approx(250, rel=0.02)
