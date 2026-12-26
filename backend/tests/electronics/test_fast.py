"""El motor rápido contra ngspice, que es el juez, y los chips que ngspice no trae contra sus fórmulas y tablas de verdad."""

from __future__ import annotations

import math

import numpy as np
import pytest

from agent3d.core.errors import A3DError
from agent3d.plugins.electronics import devices, fast, spice


def R(i, a, b, ohms):
    return {"id": i, "kind": "resistor", "pins": {"1": a, "2": b}, "props": {"ohms": ohms}}


def C(i, a, b, farads):
    return {"id": i, "kind": "capacitor", "pins": {"1": a, "2": b}, "props": {"farads": farads}}


def L(i, a, b, henries, dcr=0.1):
    return {"id": i, "kind": "inductor", "pins": {"1": a, "2": b}, "props": {"henries": henries, "dcr": dcr}}


def V(i, a, b="0", **props):
    return {"id": i, "kind": "vsource", "pins": {"+": a, "-": b}, "props": props}


def X(i, kind, props=None, **pins):
    return {"id": i, "kind": kind, "pins": pins, "props": props or {}}


PWM = {"wave": "pulse", "v1": 0, "v2": 5, "width": 4e-4, "period": 1e-3}
SINE = {"wave": "sine", "freq": 1000}
# Circuito, nudo que se mira, segundos y error medio que se admite, en % de la tensión más alta
CASES = {
    "rc": ([V("v", "a", **PWM), R("r", "a", "b", 1e3), C("c", "b", "0", 1e-7)], "b", 5e-3, 0.1),
    "rlc": ([V("v", "a", **PWM), L("l", "a", "b", 1e-3, 5), C("c", "b", "0", 1e-6), R("r", "b", "0", 200)], "b", 5e-3, 0.3),
    "puente de diodos": ([V("v", "p", "q", wave="sine", amplitude=12, freq=50, ohms=1), *(X(f"d{k}", "diode", {"if_max": 1}, A=a, K=b) for k, (a, b) in enumerate((("p", "o"), ("q", "o"), ("0", "p"), ("0", "q")))),
                          C("c", "o", "0", 4.7e-4), R("r", "o", "0", 220)], "o", 60e-3, 0.1),
    "zener": ([V("v", "a", wave="sine", offset=12, amplitude=3, freq=100), R("r", "a", "z", 220), X("z", "zener", A="0", K="z"), R("rl", "z", "0", 1e3)], "z", 20e-3, 0.3),
    "amplificador": ([V("s", "i", amplitude=0.05, **SINE), V("v", "v", dc=12), C("ci", "i", "b", 1e-6), R("r1", "v", "b", 47e3), R("r2", "b", "0", 1e4), X("q", "npn", B="b", C="c", E="e"),
                      R("rc", "v", "c", 4700), R("re", "e", "0", 1e3)], "c", 60e-3, 0.5),
    "motor con MOSFET": ([V("s", "p", **PWM), V("v", "v", dc=12, ohms=0.1), R("rg", "p", "g", 100), X("m", "nmos", G="g", D="d", S="0"), R("rp", "g", "0", 1e5), L("l", "v", "d", 5e-3, 60), X("d", "schottky", A="d", K="v")], "d", 6e-3, 2.5),
    "inversor": ([V("s", "i", amplitude=0.5, **SINE), V("vp", "p", dc=12), V("vn", "n", dc=-12), R("r1", "i", "m", 1e3), R("r2", "m", "o", 1e4), X("u", "opamp", **{"IN+": "0", "IN-": "m", "V+": "p", "V-": "n", "OUT": "o"}),
                  R("rl", "o", "0", 1e4)], "o", 5e-3, 0.1),
    "regulador": ([V("s", "i", dc=9, ohms=0.5), C("c1", "i", "0", 1e-5), X("u", "regulator", IN="i", OUT="o", GND="0"), C("c2", "o", "0", 1e-5), R("r", "o", "0", 50)], "o", 5e-3, 0.2),
}


def judge(elements, probe, seconds, extra=""):
    """La misma señal en los dos: tiempos, motor rápido y ngspice."""
    step = seconds / 400
    mine = fast.trace(elements, [probe], seconds, step)
    used: dict[str, str] = {}
    for e in elements:
        pins = list(e["pins"].values()) if e["kind"] in fast.SOURCES else [e["pins"].get(x, f"{e['id']}.{x}") for x in devices.spec(devices.kind_of(e["kind"]))["pins"]]
        for n in pins:
            if n not in fast.GROUND:
                used.setdefault(n, f"n{len(used) + 1}")
    text = fast.deck(elements, seconds, step / 4, step / 20)
    out = spice.run_isolated(text, [f"v({used[probe]})"], 60)
    curve = next(iter(out["curves"].values())) if isinstance(out["curves"], dict) else out["curves"][0]
    t = np.array(mine["time"])
    return t, np.array(mine["signals"][probe]), np.interp(t, curve["x"], curve["y"])


@pytest.mark.usefixtures("emulator", "ngspice")
@pytest.mark.parametrize("name", CASES)
def test_same_as_ngspice(name):
    elements, probe, seconds, most = CASES[name]
    _, mine, good = judge(elements, probe, seconds)
    error = 100 * np.abs(mine - good)[2:].mean() / max(np.abs(good).max(), np.ptp(good))
    print(f"\n{name}: error medio {error:.3f} %")
    assert error < most


@pytest.mark.usefixtures("emulator")
def test_fast_gate_does_not_bounce():
    """Un MOSFET pequeño vacía la puerta de otro grande en mucho menos de un ciclo: tiene que asentarse, no rebotar."""
    circuit = [V("v", "v", dc=5), V("s", "s", **PWM), X("q", "nmos", {"rds_on": 0.3, "vgs_th": 1, "vgs_rds_on": 4.5, "id_rds_on": 0.3}, G="s", D="g", S="0"), R("r", "v", "g", 1e4),
               X("p", "pmos", {"rds_on": 0.004, "id_rds_on": 20, "id_max": 100}, G="g", D="o", S="v"), R("rl", "o", "0", 10)]
    out = fast.trace(circuit, ["o", "g"], 4e-3, 1e-5, 0.1)
    volts = np.array(out["signals"]["o"])
    assert volts.max() == pytest.approx(5, abs=0.05) and abs(volts.min()) < 0.05 and out["per_second"]["jumps"] < 3e6


@pytest.mark.usefixtures("emulator", "ngspice")
def test_half_bridge_with_push_pull_keeps_up():
    """La puerta de un MOSFET empujada por dos bipolares: antes se quedaba buscando tramos sin fin. Igual que ngspice y sin atascos."""
    circuit = [V("v", "v", dc=12), V("s", "s", **PWM), R("rs", "s", "b", 70), X("up", "npn", B="b", C="v", E="g"), X("dn", "pnp", B="b", C="0", E="g"),
               X("q", "nmos", {"rds_on": 0.06, "vgs_th": 3, "vgs_rds_on": 10, "id_rds_on": 10, "id_max": 20, "ciss": 4e-10}, G="g", D="o", S="0"), R("rl", "v", "o", 50)]
    speed, mine, good = judge(circuit, "o", 4e-3)
    out = fast.trace(circuit, ["o"], 4e-3, 1e-5, 0.1)
    print(np.abs(mine - good).mean(), out["per_second"])
    assert np.abs(mine - good).mean() < 0.15 and out["per_second"]["jumps"] < 1e6


@pytest.mark.usefixtures("emulator", "ngspice")
def test_a_gate_at_five_volts_opens_less():
    """Un MOSFET pensado para 10 V, encendido con 5: cae más tensión en él y por eso se calienta más."""
    volts = {}
    for gate in (5, 10):
        circuit = [V("v", "v", dc=12), V("g", "g", dc=gate), R("r", "v", "d", 10), X("q", "nmos", {"rds_on": 0.06, "vgs_th": 3, "vgs_rds_on": 10, "id_rds_on": 10, "id_max": 20}, G="g", D="d", S="0")]
        _, mine, good = judge(circuit, "d", 1e-3)
        volts[gate] = mine[-1]
        assert mine[-1] == pytest.approx(good[-1], rel=0.08)
    assert volts[5] > 2.5 * volts[10]


@pytest.mark.usefixtures("emulator")
def test_a_mosfet_that_is_off_does_not_leak():
    """Con 100 kΩ a la alimentación, unos pocos microamperios de más ya se verían."""
    nmos = [V("v", "v", dc=3.3), R("r", "v", "d", 1e5), X("q", "nmos", G="0", D="d", S="0")]
    pmos = [V("v", "v", dc=3.3), R("r", "d", "0", 1e5), X("q", "pmos", G="v", D="d", S="v")]
    assert fast.trace(nmos, ["d"], 0.01, 1e-3)["signals"]["d"][-1] == pytest.approx(3.3, abs=0.005)
    assert fast.trace(pmos, ["d"], 0.01, 1e-3)["signals"]["d"][-1] == pytest.approx(0, abs=0.005)


@pytest.mark.usefixtures("emulator")
def test_triac_fires_both_ways():
    """Con la puerta a la red por una resistencia se dispara en los dos semiciclos y se apaga al pasar por cero."""
    t = devices.parameters("triac")
    out = fast.trace([V("v", "a", wave="sine", amplitude=34, freq=50), R("rl", "a", "t", 50), R("rg", "a", "g", 1e3), X("t", "triac", MT1="0", MT2="t", G="g")], ["i:t"], 0.02, 1e-4)
    amps = np.array(out["signals"]["i:t"])
    top = (34 - t["von"]) / (50 + t["ron"])
    assert amps[50] == pytest.approx(top, rel=0.01) and amps[150] == pytest.approx(-top, rel=0.01) and abs(amps[5]) < 1e-3 and abs(amps[100]) < 0.02


@pytest.mark.usefixtures("emulator")
def test_555_runs_at_its_formula():
    """Astable: f = 1,44 / ((R1 + 2·R2)·C), y alto (R1 + R2) / (R1 + 2·R2) del tiempo."""
    r1, r2, c = 10e3, 47e3, 1e-7
    circuit = [V("v", "v", dc=5), R("r1", "v", "d", r1), R("r2", "d", "c", r2), C("c", "c", "0", c), X("u", "timer555", GND="0", VCC="v", RESET="v", TRIG="c", THR="c", DIS="d", OUT="o")]
    out = fast.trace(circuit, ["o", "c"], 0.1, 1e-5)
    high = np.array(out["signals"]["o"]) > 2
    rises = np.flatnonzero(~high[:-1] & high[1:]) * 1e-5
    period = np.diff(rises)[1:].mean()
    assert period == pytest.approx(math.log(2) * (r1 + 2 * r2) * c, rel=0.02)
    whole = slice(int(rises[2] / 1e-5), int(rises[7] / 1e-5))
    assert high[whole].mean() == pytest.approx((r1 + r2) / (r1 + 2 * r2), abs=0.02)
    volts = np.array(out["signals"]["c"])[2000:]
    assert volts.min() == pytest.approx(5 / 3, abs=0.05) and volts.max() == pytest.approx(10 / 3, abs=0.05)


@pytest.mark.usefixtures("emulator", "ngspice")
def test_555_same_as_ngspice():
    """En ngspice, el 555 es un interruptor que se cierra a dos tercios y se abre a un tercio de la alimentación."""
    circuit = [V("v", "v", dc=5), R("r1", "v", "d", 1e4), R("r2", "d", "c", 4.7e4), C("c", "c", "0", 1e-7), X("u", "timer555", GND="0", VCC="v", RESET="v", TRIG="c", THR="c", DIS="d", OUT="o")]
    mine = fast.trace(circuit, ["c"], 0.03, 5e-5)
    text = "555\nV1 v 0 DC 5\nR1 v d 10k\nR2 d c 47k\nC1 c 0 100n IC=0\nS1 d 0 c 0 baja OFF\n.model baja SW(VT=2.5 VH=0.83333 RON=15 ROFF=1e9)\n.tran 1e-5 0.03 0 5e-6 uic\n.end"
    out = spice.run_isolated(text, ["v(c)"], 60)
    curve = next(iter(out["curves"].values())) if isinstance(out["curves"], dict) else out["curves"][0]
    good = np.interp(np.array(mine["time"]), curve["x"], curve["y"])
    error = np.abs(np.array(mine["signals"]["c"]) - good)
    print(f"\n555: error medio {1000 * error.mean():.1f} mV, máximo {1000 * error.max():.0f} mV")
    assert error.mean() < 0.05


@pytest.mark.usefixtures("emulator")
@pytest.mark.parametrize(("kind", "rows"), [("nand", "1110"), ("and", "0001"), ("or", "0111"), ("nor", "1000"), ("xor", "0110")])
def test_truth_tables(kind, rows):
    for k, wanted in enumerate(rows):
        circuit = [V("v", "v", dc=5), V("a", "a", dc=5 * (k >> 1)), V("b", "b", dc=5 * (k & 1)), X("u", kind, VCC="v", GND="0", A="a", B="b", Y="y"), R("r", "y", "0", 1e4)]
        assert (fast.trace(circuit, ["y"], 1e-4, 1e-5)["signals"]["y"][-1] > 2.5) == (wanted == "1")


def test_what_it_cannot_do_is_said():
    with pytest.raises(A3DError, match="no sabe hacer"):
        fast.compile_([V("v", "a", wave="pwl")])


def test_a_coil_with_a_loose_end_makes_no_heat():
    """Se quedaba con un golpe de corriente que no existe, y la cámara térmica la pintaba ardiendo."""
    spec, _ = fast.compile_([V("v", "in", dc=12), R("r", "in", "0", 100), L("l", "in", "x", 1e-6, 0.1), L("m", "in", "y", 1e-3, 0.1), R("q", "y", "0", 100)])
    kinds = {e["id"]: e["k"] for e in spec["parts"]}
    assert (kinds["l"], kinds["m"]) == ("R", "L")
