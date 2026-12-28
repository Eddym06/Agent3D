"""Los motores paso a paso en la placa emulada: el rotor sigue a las bobinas que enciende el programa. Programa: `pasos.ino`."""

from __future__ import annotations

import base64
import json
from pathlib import Path

import pytest

from agent3d.plugins.electronics.schema import load
from agent3d.plugins.firmware import build

HERE = Path(__file__).parent
FILES = {"main.ino": (HERE / "pasos.ino").read_text("utf-8")}


@pytest.fixture
def board(rt, run, job, emulator):
    def _board(components, links):
        wires = {f"w{i}": {"from": a, "to": b} for i, (a, b) in enumerate(links)}
        out = run("electronics.apply", components={"uno": {"type": "arduino_uno"}, **components}, wires=wires, programs={"uno": {"files": FILES}})
        source = build.source_of(load(rt.project.document).programs["uno"])
        report = {"source": source, "ok": True, "errors": [], "warnings": [], "size": {}, "hex": base64.b64encode((HERE / "pasos.uno.hex").read_bytes()).decode()}
        rt.project.results[build.key("uno")] = json.dumps(report).encode()
        job("electronics.start", gravity=False)

        def do(letter, seconds):
            run("firmware.send", component="uno", text=letter)
            read = run("electronics.read", seconds=seconds)
            return read["components"]

        do.warnings = [w["code"] for w in out["warnings"]]
        return do

    return _board


def unipolar():
    links = [(f"uno.D{8 + k}", f"u.IN{k + 1}") for k in range(4)] + [("uno.GND", "u.GND"), ("uno.5V", "u.VCC")]
    links += [("u.OUT1", "m.NARANJA"), ("u.OUT2", "m.AMARILLO"), ("u.OUT3", "m.ROSA"), ("u.OUT4", "m.AZUL"), ("u.COM", "m.ROJO")]
    return {"u": {"type": "driver_uln2003"}, "m": {"type": "stepper_28byj48"}}, links


def bipolar(reset=True):
    """Con una fuente de laboratorio de 12 V: al ser una pieza suelta, de paso se prueba el otro motor de circuito."""
    links = [("uno.D2", "d.STEP"), ("uno.D3", "d.DIR"), ("uno.5V", "d.VDD"), ("uno.GND", "d.GND2"), ("f.POS", "d.VMOT"), ("f.NEG", "d.GND")]
    links += [(f"d.{out}", f"m.{pin}") for out, pin in zip(("1A", "1B", "2A", "2B"), ("A+", "A-", "B+", "B-"), strict=True)]
    links += [("d.RST", "d.SLP")] if reset else []
    return {"d": {"type": "driver_a4988"}, "m": {"type": "stepper_nema17"}, "f": {"type": "supply", "props": {"volts": 12}}}, links


def test_the_28byj48_turns_both_ways_following_its_coils(board):
    do = board(*unipolar())
    assert do.warnings == []
    start = do("", 0.1)["m"]["steps"]
    one = do("a", 1.3)["m"]
    assert one["steps"] - start == pytest.approx(512, abs=1) and one["angle_deg"] == pytest.approx(one["steps"] * 360 / 2048, abs=0.01)
    back = do("b", 1.3)
    assert back["m"]["steps"] - start == pytest.approx(0, abs=1) and back["m"]["missed"] == 0
    assert back["u"]["current_mA"] == pytest.approx(200, abs=20)


def test_the_wrong_pin_order_or_too_fast_does_not_turn(board):
    do = board(*unipolar())
    start = do("", 0.1)["m"]["steps"]
    assert abs(do("w", 1.3)["m"]["steps"] - start) < 20
    fast = do("f", 0.4)["m"]
    assert fast["missed"] > 100 and abs(fast["steps"] - start) < 400


def test_the_a4988_counts_pulses_in_both_directions(board):
    do = board(*bipolar())
    assert do.warnings == []
    start = do("", 0.1)["m"]["steps"]
    assert do("c", 0.4)["m"]["steps"] - start == pytest.approx(200, abs=0.1)
    assert do("d", 0.3)["m"]["steps"] - start == pytest.approx(100, abs=0.1)


def test_the_a4988_stays_asleep_without_the_reset_bridge(board):
    do = board(*bipolar(reset=False))
    assert do.warnings == ["needs_reset"]
    start = do("", 0.1)["m"]["steps"]
    state = do("c", 0.4)
    assert state["m"]["steps"] == start and state["d"]["steps"] == 0
