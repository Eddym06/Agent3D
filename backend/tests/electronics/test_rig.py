"""El montaje en vivo con piezas sueltas: el programa real mueve el circuito y el circuito mueve al programa."""

from __future__ import annotations

import base64
import json
from pathlib import Path

import pytest

from agent3d.plugins.electronics.rig import Mesh
from agent3d.plugins.electronics.schema import load
from agent3d.plugins.firmware import build

HERE = Path(__file__).parent
CODE = {"main.ino": (HERE / "piezas.ino").read_text("utf-8")}


@pytest.fixture
def montar(emulator, add, run, job, rt):
    """Pone un circuito con el programa de estas pruebas, lo enciende y deja pasar medio segundo."""
    from build123d import Box

    def _mount(components, wires, code=True, seconds=0.5):
        add("p_base", Box(50, 50, 5))
        uno = {"uno": {"type": "arduino_uno"}} if code else {}
        out = run("electronics.apply", components={**uno, **components}, wires={f"w{i}": {"from": a, "to": b} for i, (a, b) in enumerate(wires)}, programs={"uno": {"files": CODE}} if code else {})
        if code:
            p = load(rt.project.document).programs["uno"]
            report = {"source": build.source_of(p), "ok": True, "errors": [], "warnings": [], "size": {}, "hex": base64.b64encode((HERE / "piezas.uno.hex").read_bytes()).decode()}
            rt.project.results[build.key("uno")] = json.dumps(report).encode()
        job("electronics.start", anchors=["p_base"])
        return out["warnings"], run("electronics.read", seconds=seconds)

    return _mount


@pytest.fixture
def ask(run):
    """Manda una orden por serie y devuelve la montura entera al cabo de un rato."""

    def _ask(text, seconds=0.2):
        run("electronics.read")
        run("firmware.send", component="uno", text=text)
        out = run("electronics.read", seconds=seconds)
        assert "fault" not in out, out["fault"]
        return out

    return _ask


LED = ({"r": {"type": "resistor", "props": {"resistance": 220}}, "led": {"type": "led"}}, [("uno.D4", "r.1"), ("r.2", "led.A"), ("led.K", "uno.GND")])


def test_led_lights_with_its_resistor(montar, ask):
    """(5 − 2) / (220 + 25) ≈ 12 mA."""
    warnings, out = montar(*LED)
    assert warnings == [] and out["components"]["led"]["light"] == 0
    out = ask("l1")
    print(out["components"], out["warnings"])
    assert 10 < out["components"]["led"]["current_mA"] < 14 and out["components"]["led"]["light"] > 0.5 and out["warnings"] == []
    assert ask("l0")["components"]["led"]["light"] == 0


def test_led_without_resistor_warns(montar, ask):
    montar({"led": {"type": "led"}}, [("uno.D4", "led.A"), ("led.K", "uno.GND")])
    codes = {w["code"] for w in ask("l1")["warnings"]}
    assert codes & {"pin_overload", "device_current"}, codes


def test_potentiometer_through_a_filter_and_a_button(montar, ask, run):
    """La placa lee el divisor; el condensador no cambia el valor en continua. El botón se aprieta sin volver a encender."""
    parts = {"p": {"type": "potentiometer", "props": {"position": 0.25}}, "r": {"type": "resistor", "props": {"resistance": 1000}}, "c": {"type": "capacitor", "props": {"capacitance": 1e-6}}, "b": {"type": "button"}}
    montar(parts, [("p.1", "uno.GND"), ("p.3", "uno.5V"), ("p.2", "r.1"), ("r.2", "uno.A0"), ("c.1", "uno.A0"), ("c.2", "uno.GND"), ("p.2", "uno.A1"), ("b.1", "uno.D2"), ("b.3", "uno.GND")])
    read = lambda out: out["during"]["uno"]["serial"].strip()  # noqa: E731
    a, b = map(int, read(ask("a")).split())
    assert a == pytest.approx(256, abs=4) and b == pytest.approx(256, abs=4), (a, b)
    assert read(ask("b")) == "suelto"
    before = ask("b")["components"]["uno"]["time_s"]
    run("electronics.apply", components={"p": {"props": {"position": 0.75}}, "b": {"props": {"closed": 1}}})
    out = ask("b")
    assert read(out) == "apretado" and out["components"]["uno"]["time_s"] > before, out
    assert int(read(ask("a")).split()[0]) == pytest.approx(767, abs=5)


BIG = {"vgs_th": 2, "rds_on": 0.05, "vgs_rds_on": 5, "id_rds_on": 10, "id_max": 30, "pmax_w": 50, "body_if": 10}  # de lógica, como un IRLZ44N


def test_mosfet_motor_and_batteries(montar, ask):
    """El PWM de la placa abre un MOSFET que mueve un motor de pilas con su diodo: a medias gira menos, y la pila lo nota."""
    parts = {"b": {"type": "battery_aa_4"}, "m": {"type": "motor_dc_130"}, "q": {"type": "nmos", "props": BIG}, "rg": {"type": "resistor", "props": {"resistance": 100}}, "d": {"type": "schottky"}}
    montar(parts, [("b.POS", "m.M1"), ("m.M2", "q.D"), ("q.S", "b.NEG"), ("b.NEG", "uno.GND"), ("uno.D5", "rg.1"), ("rg.2", "q.G"), ("d.A", "q.D"), ("d.K", "b.POS")])
    full = ask("v255", 2)["components"]
    print(full)
    assert full["m"]["rpm"] > 9000 and full["b"]["current_mA"] == pytest.approx(full["m"]["current_mA"], abs=5) and full["m"]["current_mA"] > 40
    half = ask("v128", 2)["components"]
    print(half)
    assert 0.3 * full["m"]["rpm"] < half["m"]["rpm"] < 0.95 * full["m"]["rpm"]
    assert ask("v0", 2)["components"]["m"]["rpm"] < 200


def test_heat_follows_power_and_time():
    """Medio vatio en una resistencia de 125 °C/W: tiende a 87,5 °C, y al cabo de una constante de tiempo lleva el 63 %."""
    how, now = {"rth_ja": 125.0, "tau": 30.0}, 25.0
    for _ in range(600):  # 30 s
        now = Mesh._heat("resistor", how, 0.5, now, 0.05)
    assert now == pytest.approx(25 + 62.5 * 0.632, abs=0.5)
    for _ in range(6000):
        now = Mesh._heat("resistor", how, 0.5, now, 0.05)
    assert now == pytest.approx(87.5, abs=0.1)
    assert Mesh._heat("npn", {"rth_ja": 200.0, "tau": 0.01, "pmax": 2.0}, 2.0, 25, 0.05) == pytest.approx(150)


def test_a_hot_mosfet_conducts_worse_and_the_heat_clock_can_run(montar, ask, run):
    """Diez amperios por un MOSFET sin disipador: se calienta, su resistencia sube y por eso gasta más que en frío."""
    parts = {"f": {"type": "supply", "props": {"volts": 12, "amps": 20}}, "r": {"type": "resistor", "props": {"resistance": 1.2}}, "q": {"type": "nmos", "props": BIG | {"rds_on": 0.02, "pmax_w": 2}}}
    montar(parts, [("f.POS", "r.1"), ("r.2", "q.D"), ("q.S", "f.NEG"), ("f.NEG", "uno.GND"), ("uno.D5", "q.G")])
    cold = ask("v255", 0.3)["components"]["q"]
    out = run("electronics.thermal", speed=100)
    print(cold, out)
    assert out["speed"] == 100 and out["settled"]["q"] > cold["temp_C"] + 20
    hot = run("electronics.read", seconds=4)["components"]["q"]
    print(hot)
    assert hot["temp_C"] > 60
    assert hot["power_mW"] > 1.1 * cold["power_mW"]


def test_watts_under_pwm_and_the_thermal_camera(montar, ask, run, rt):
    """Una resistencia de 47 Ω a pulsos: los vatios son los de todo el pulso, no los de un instante. La cámara la señala."""
    parts = {"f": {"type": "supply", "props": {"volts": 12}}, "r": {"type": "resistor", "props": {"resistance": 47}}, "q": {"type": "nmos", "props": {"vgs_th": 1.6, "rds_on": 0.03, "vgs_rds_on": 4.5}}}
    montar(parts, [("f.POS", "r.1"), ("r.2", "q.D"), ("q.S", "f.NEG"), ("f.NEG", "uno.GND"), ("uno.D5", "q.G")])
    ask("v64", 0.5)
    seen = [run("electronics.read", seconds=0.05)["components"]["r"]["power_mW"] for _ in range(6)]
    print(seen)
    assert seen == pytest.approx([1000 * 12**2 / 47 * 65 / 256] * 6, rel=0.06)
    out = run("electronics.thermal")
    assert out["powered"] and next(iter(out["hottest"])) == "r" and out["hottest"]["r"] > 26
    assert rt.project.session.ext["electronics"] == {"thermal": True}
    assert run("electronics.thermal", on=False)["on"] is False


def test_bridge_gives_the_same_as_the_simple_grid(montar, ask, run):
    """Con una resistencia que no pinta nada, el puente L298N pasa al motor rápido y da lo mismo que antes."""
    parts = {"b": {"type": "battery_aa_4"}, "d": {"type": "driver_l298n"}, "m": {"type": "motor_dc_130"}}
    wires = [("b.POS", "d.12V"), ("b.NEG", "d.GND"), ("d.GND", "uno.GND"), ("d.OUT1", "m.M1"), ("d.OUT2", "m.M2"), ("d.ENA", "uno.D5"), ("d.IN1", "uno.D4"), ("d.IN2", "uno.GND")]
    montar(parts, wires)
    ask("l1")
    plain = ask("v255", 1.5)["components"]
    run("electronics.apply", components={"r": {"type": "resistor"}}, wires={"x": {"from": "r.1", "to": "uno.GND.2"}})
    ask("l1", 0.5)
    ask("l1")
    fast = ask("v255", 1.5)["components"]
    print(plain, fast, sep="\n")
    assert "volts" in fast["r"] and fast["uno"]["time_s"] < plain["uno"]["time_s"] + 3
    assert fast["m"]["rpm"] == pytest.approx(plain["m"]["rpm"], rel=0.03) and fast["b"]["volts"] == pytest.approx(plain["b"]["volts"], abs=0.05)
    half = ask("v128", 1.5)["components"]["m"]["rpm"]  # Entre pulso y pulso la bobina devuelve corriente a las pilas: frena más que en la cuenta simple
    assert 0.5 * fast["m"]["rpm"] < half < 0.9 * fast["m"]["rpm"]


def test_supply_fuse_and_servo_without_board(montar):
    """Una fuente, un fusible y un servo, sin placa: el servo recibe corriente. Con el motor bloqueado, un fusible pequeño se funde."""
    parts = {"f": {"type": "supply", "props": {"volts": 5}}, "fu": {"type": "fuse", "props": {"rated_a": 0.1, "i2t": 0.01}}, "s": {"type": "servo_sg90"}, "r": {"type": "resistor", "props": {"resistance": 10}}}
    warnings, out = montar(parts, [("f.POS", "s.VCC"), ("f.NEG", "s.GND"), ("f.POS", "fu.1"), ("fu.2", "r.1"), ("r.2", "f.NEG")], code=False)
    print(warnings, out["components"], out["warnings"])
    assert out["components"]["s"]["powered"] and out["components"]["fu"]["blown"] and out["components"]["r"]["current_mA"] < 1
    assert "fuse_blown" in [w["code"] for w in out["warnings"]]


def test_a_regulator_heats_with_what_it_uses_itself(montar):
    """12 V a 5 V con 100 Ω: 50 mA por 7 V, más su propio consumo por 12 V."""
    _, out = montar({"s": {"type": "supply", "props": {"volts": 12}}, "u": {"type": "regulator", "props": {"iq": 0.01}}, "r": {"type": "resistor", "props": {"resistance": 100}}},
                    [("s.POS", "u.IN"), ("s.NEG", "u.GND"), ("u.OUT", "r.1"), ("r.2", "s.NEG")], code=False)
    u = out["components"]["u"]
    assert u["power_mW"] == pytest.approx(7 * 50 + 12 * 10, rel=0.02)
