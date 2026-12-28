"""TB6612 y DRV8825 mandados por la placa emulada. Programa: `controladores.ino`."""

from __future__ import annotations

import base64
import json
from pathlib import Path

import pytest

from agent3d.plugins.electronics.schema import load
from agent3d.plugins.firmware import build

HERE = Path(__file__).parent
FILES = {"main.ino": (HERE / "controladores.ino").read_text("utf-8")}


@pytest.fixture
def board(rt, run, job, emulator):
    def _board(components, links):
        wires = {f"w{i}": {"from": a, "to": b} for i, (a, b) in enumerate(links)}
        run("electronics.apply", components={"uno": {"type": "arduino_uno"}, **components}, wires=wires, programs={"uno": {"files": FILES}})
        source = build.source_of(load(rt.project.document).programs["uno"])
        report = {"source": source, "ok": True, "errors": [], "warnings": [], "size": {}, "hex": base64.b64encode((HERE / "controladores.uno.hex").read_bytes()).decode()}
        rt.project.results[build.key("uno")] = json.dumps(report).encode()
        job("electronics.start", gravity=False)

        def do(letter, seconds=0.6):
            run("firmware.send", component="uno", text=letter)
            return run("electronics.read", seconds=seconds)["components"]

        return do

    return _board


def tb6612(standby=True):
    links = [("f.POS", "t.VM"), ("f.NEG", "t.GND"), ("uno.GND", "t.GND2"), ("uno.5V", "t.VCC"), ("t.AO1", "m.M1"), ("t.AO2", "m.M2")]
    links += [("uno.D4", "t.AIN1"), ("uno.D5", "t.AIN2"), ("uno.D6", "t.PWMA")] + ([("uno.D7", "t.STBY")] if standby else [])
    return {"t": {"type": "driver_tb6612"}, "m": {"type": "motor_dc_130"}, "f": {"type": "supply", "props": {"volts": 6}}}, links


def test_the_tb6612_follows_its_truth_table(board):
    do = board(*tb6612())
    do("", 0.1)
    ahead = do("f")["m"]["rpm"]
    assert ahead > 1000
    assert do("r", 1.0)["m"]["rpm"] < -1000
    do("f", 1.0)
    assert 0 < do("h", 1.0)["m"]["rpm"] < 0.8 * ahead
    do("f", 1.0)
    coasting = abs(do("z", 0.05)["m"]["rpm"])
    do("f", 1.0)
    assert abs(do("b", 0.05)["m"]["rpm"]) < coasting  # Frenar lo para antes que soltarlo
    assert abs(do("q", 1.5)["m"]["rpm"]) < 100


def test_the_tb6612_does_nothing_with_standby_loose(board):
    do = board(*tb6612(standby=False))
    do("", 0.1)
    assert do("f")["m"]["rpm"] == 0


def drv8825(awake=True):
    links = [("uno.D2", "d.STEP"), ("uno.D3", "d.DIR"), ("uno.D11", "d.M0"), ("uno.D12", "d.M1"), ("uno.D13", "d.M2"), ("uno.GND", "d.GND2"), ("f.POS", "d.VMOT"), ("f.NEG", "d.GND")]
    links += [(f"d.{out}", f"m.{pin}") for out, pin in zip(("A1", "A2", "B1", "B2"), ("A+", "A-", "B+", "B-"), strict=True)]
    links += [("d.RST", "d.SLP"), ("uno.5V", "d.SLP")] if awake else []
    return {"d": {"type": "driver_drv8825"}, "m": {"type": "stepper_nema17"}, "f": {"type": "supply", "props": {"volts": 12}}}, links


@pytest.mark.parametrize(("letter", "steps"), [("1", 320), ("4", 20), ("5", 10)])
def test_the_drv8825_divides_the_step(board, letter, steps):
    do = board(*drv8825())
    do("", 0.1)
    start = do(letter, 0.1)["m"]["steps"]
    after = do("p", 0.8)["m"]
    assert abs(after["steps"] - start) == pytest.approx(steps, abs=1.1) and after["missed"] == 0


def test_the_drv8825_stays_asleep_with_rst_and_slp_loose(board):
    do = board(*drv8825(awake=False))
    do("1", 0.1)
    assert do("p", 0.8)["m"]["steps"] == 0
