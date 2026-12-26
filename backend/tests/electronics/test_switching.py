"""Reguladores conmutados promediados: regulan, gastan lo que toca, se protegen, y KiCad los reconoce."""

from __future__ import annotations

import re

import numpy as np
import pytest
from test_fast import C, L, R, V, X

from agent3d.plugins.electronics import fast, switching


def buck(load, vin=12, **p):
    return [V("v", "in", dc=vin, ohms=0.05), C("ci", "in", "0", 1e-4), X("u", "converter", {"vref": 1.23, "amps": 3, "efficiency": 0.8, **p}, VIN="in", GND="0", SW="sw", FB="fb", EN="in"),
            L("l", "sw", "out", 33e-6, 0.05), X("d", "schottky", {"if_max": 3}, A="0", K="sw"), C("co", "out", "0", 2.2e-4), R("r1", "out", "fb", 3090), R("r2", "fb", "0", 1000), R("rl", "out", "0", load)]


def boost(load, vin=3.7):
    return [V("v", "in", dc=vin, ohms=0.05), C("ci", "in", "0", 1e-4), X("u", "converter", {"vref": 0.6, "amps": 4, "vin_min": 2, "efficiency": 0.9}, VIN="in", GND="0", SW="sw", FB="fb", EN="in"),
            L("l", "in", "sw", 22e-6, 0.05), X("d", "schottky", {"if_max": 3}, A="sw", K="out"), C("co", "out", "0", 4.4e-5), R("r1", "out", "fb", 73.3e3), R("r2", "fb", "0", 1e4), R("rl", "out", "0", load)]


def end(circuit):
    s = fast.trace(circuit, ["out", "in", "i:v"], 0.04, 2e-4)["signals"]
    return s["out"][-1], s["in"][-1], -s["i:v"][-1], max(s["out"])


@pytest.mark.usefixtures("emulator")
@pytest.mark.parametrize(("circuit", "volts", "load", "eff"), [(buck(5), 5.03, 5, 0.8), (buck(1e4), 5.03, 1e4, None), (buck(5, vin=24), 5.03, 5, 0.8), (boost(10), 5.0, 10, 0.9)])
def test_regulates_and_takes_the_power_it_gives(circuit, volts, load, eff):
    out, vin, amps, top = end(circuit)
    print(out, vin, amps, top)
    assert out == pytest.approx(volts, rel=0.01) and top < 1.07 * volts
    if eff:
        assert vin * amps == pytest.approx(out**2 / load / eff, rel=0.04)


@pytest.mark.usefixtures("emulator")
def test_protects_itself():
    assert end(buck(0.5))[0] == pytest.approx(3 * 0.5, rel=0.03)  # corta en 3 A
    assert end(boost(1))[2] == pytest.approx(4, rel=0.03)  # y el elevador, en 4 A de entrada
    assert end(buck(5, vin=4))[0] < 0.01  # no llega a arrancar
    assert end(buck(5, en_low=1))[0] < 0.01  # apagado por su pata


@pytest.mark.usefixtures("emulator")
def test_ripple_formula_against_the_real_pulses():
    """La misma bobina y el mismo condensador, con los pulsos de verdad."""
    f, d = 1.5e5, 0.42
    circuit = [V("v", "sw", wave="pulse", v1=0, v2=12, width=d / f, period=1 / f), L("l", "sw", "out", 33e-6, 0.05), {**C("c", "out", "0", 4.7e-5), "props": {"farads": 4.7e-5, "esr": 1e-4}}, R("r", "out", "0", 5)]
    out = np.array(fast.trace(circuit, ["out"], 0.012, 1e-7)["signals"]["out"])[-1000:]
    said = switching._ripple(False, 12, 12 * d, 33e-6, 4.7e-5, f)
    print(np.ptp(out), said)
    assert np.ptp(out) == pytest.approx(said, rel=0.1)


@pytest.mark.parametrize(("text", "lib", "pins", "want"), [
    ("LM2596S-5", "Regulator_Switching", {"1": "VIN", "2": "OUT", "3": "GND", "4": "FB", "5": "~{ON}/OFF"}, {"vref": 5.0, "en_low": 1.0, "1": "VIN", "2": "SW", "5": "EN"}),
    ("TPS54331D", "Regulator_Switching", {"1": "BOOT", "2": "VIN", "3": "EN", "4": "SS", "5": "VSENSE", "6": "COMP", "7": "GND", "8": "PH"}, {"vref": 0.8, "8": "SW", "5": "FB"}),
    ("XX1234 2A, 4.5-18V INPUT, 600KHZ STEP-DOWN CONVERTER", "Regulator_Switching", {"1": "GND", "2": "SW", "3": "VIN", "4": "FB", "5": "EN", "6": "BST"}, {"amps": 2.0, "vin_max": 18.0, "freq": 6e5, "2": "SW"}),
    ("LM5116 BUCK CONTROLLER", "Regulator_Switching", {"1": "VIN", "2": "SW", "3": "GND", "4": "FB"}, None), ("LM7805", "Regulator_Linear", {"1": "VI", "2": "GND", "3": "VO"}, None)])
def test_kicad_names_its_pins(text, lib, pins, want):
    got = switching.recognize(text, lib, pins)
    print(got)
    if want is None:
        assert got is None
    else:
        assert want.items() <= (got[0] | got[1]).items()


def test_guesses_the_voltage_from_the_net():
    assert [switching._named(n) for n in ("+3V3", "/power/+5V", "+1V8_AON", "VCC_1.2V", "+12V", "GND", "Net-(U1-Pad3)")] == [3.3, 5, 1.8, 1.2, 12, None, None]


def test_how_many_kicad_symbols_it_understands():
    """Medida, no exigencia alta: cuántos de los reguladores conmutados de KiCad se reconocen por sus patas."""
    import os
    from pathlib import Path

    f = Path(os.environ.get("LOCALAPPDATA", "")) / "Programs/KiCad/10.0/share/kicad/symbols/Regulator_Switching.kicad_sym"
    if not f.is_file():
        pytest.skip("KiCad no está instalado")
    text, seen, good = f.read_text("utf-8"), 0, 0
    for block in re.split(r"\n\t\(symbol ", text)[1:]:
        if "(extends" in block:
            continue
        name = block.split('"')[1]
        about = (re.search(r'"Description" "([^"]*)"', block) or ["", ""])[1]
        pins = {number: pin for pin, number in re.findall(r'\(name "([^"]*)".*?\(number "([^"]*)"', block, re.DOTALL)}
        seen += 1
        good += switching.recognize(f"{name} {about}".upper(), "Regulator_Switching", pins) is not None
    print(good, "de", seen)
    assert good / seen > 0.4


@pytest.mark.usefixtures("emulator")
def test_the_coil_carries_what_the_load_takes():
    out = fast.trace(buck(5), ["i:l", "out"], 0.02, 1e-4, 0.05)["signals"]
    assert abs(out["i:l"][-1]) == pytest.approx(out["out"][-1] / 5, rel=0.02)


@pytest.mark.usefixtures("emulator")
def test_an_enable_that_only_goes_to_gates_counts_as_on():
    """El chip que lo manda no está en la placa: un transistor que lo escucha no lo pone a cero."""
    from test_fast import R as res

    loose = [e if e["id"] != "u" else {**e, "pins": {**e["pins"], "EN": "en"}} for e in buck(5)]
    loose += [res("re", "en", "eng", 1000), X("q", "nmos", {}, G="eng", D="in", S="0")]
    assert fast.trace(loose, ["out"], 0.02, 1e-4, 0.05)["signals"]["out"][-1] == pytest.approx(5.03, rel=0.01)
