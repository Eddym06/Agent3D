"""Los módulos sencillos en la placa emulada: lo que se pone en sus ajustes es lo que lee el programa. Programa: `modulos.ino`."""

from __future__ import annotations

import base64
import json
from pathlib import Path

import pytest

from agent3d.plugins.electronics.schema import load
from agent3d.plugins.firmware import build

HERE = Path(__file__).parent
FILES = {"main.ino": (HERE / "modulos.ino").read_text("utf-8")}


@pytest.fixture
def board(rt, run, job, emulator):
    def _board(kind, pins):
        wires = {f"w{i}": {"from": f"uno.{a}", "to": f"s.{b}"} for i, (b, a) in enumerate(pins.items())}
        wires["g"] = {"from": "uno.GND", "to": "s.GND"}
        wires |= {"v": {"from": "uno.5V", "to": "s.VCC"}}
        out = run("electronics.apply", components={"uno": {"type": "arduino_uno"}, "s": {"type": kind}}, wires=wires, programs={"uno": {"files": FILES}})
        source = build.source_of(load(rt.project.document).programs["uno"])
        report = {"source": source, "ok": True, "errors": [], "warnings": [], "size": {}, "hex": base64.b64encode((HERE / "modulos.uno.hex").read_bytes()).decode()}
        rt.project.results[build.key("uno")] = json.dumps(report).encode()
        job("electronics.start", gravity=False)

        def read(letter="r", **props):
            if props:
                run("electronics.apply", components={"s": {"type": kind, "props": props}})
            run("electronics.read", seconds=0.1)
            run("firmware.send", component="uno", text=letter)
            return run("electronics.read", seconds=0.15)["during"]["uno"]["serial"].split()

        read.warnings = [w["code"] for w in out["warnings"]]
        return read

    return _board


def test_capacitive_soil_drops_when_wet(board):
    read = board("soil_capacitive", {"AOUT": "A0"})
    assert read.warnings == []
    assert float(read(moisture=0)[0]) == pytest.approx(3.0, abs=0.03)
    assert float(read(moisture=100)[0]) == pytest.approx(1.2, abs=0.03)


def test_resistive_soil_switches_at_its_screw(board):
    read = board("soil_resistive", {"AO": "A0", "DO": "D4"})
    assert read(moisture=30, threshold=50)[3] == "1"
    wet = read(moisture=80, threshold=50)
    assert wet[3] == "0" and float(wet[0]) < 2.6


@pytest.mark.parametrize(("kind", "prop", "out", "high_at_rest"), [("gas_mq2", "gas", "DO", "1"), ("flame", "flame", "DO", "1"), ("sound_ky037", "sound", "DO", "0"),
                                                                   ("hall_a3144", "magnet", "DO", "1"), ("vibration_sw420", "vibration", "DO", "0")])
def test_digital_outputs_change_with_what_happens_outside(board, kind, prop, out, high_at_rest):
    read = board(kind, {out: "D4"})
    assert read()[3] == high_at_rest
    assert read(**{prop: 1 if kind in ("hall_a3144", "vibration_sw420") else 100})[3] != high_at_rest


def test_water_level_rises(board):
    read = board("water_level", {"S": "A0"})
    assert float(read(level=0)[0]) == 0 and float(read(level=50)[0]) == pytest.approx(1.5, abs=0.03)


def test_joystick_axes_and_button(board):
    read = board("joystick_ky023", {"VRx": "A0", "VRy": "A1", "SW": "D7"})
    assert [float(v) for v in read()[:2]] == pytest.approx([2.5, 2.5], abs=0.03) and read()[5] == "1"
    moved = read(x=100, y=-100, pressed=1)
    assert [float(v) for v in moved[:2]] == pytest.approx([5.0, 0.0], abs=0.03) and moved[5] == "0"
    assert read(pressed=0)[5] == "1"


def test_dht11_answers_whole_numbers(board):
    read = board("dht11", {"DATA": "D8"})
    assert read("t", temp=31, humidity=64) == ["64", "0", "31", "0"]
