"""Variador con motor sin escobillas y solenoide tras un puente, mandados por la placa emulada. Programa: `potencia.ino`."""

from __future__ import annotations

import base64
import json
from pathlib import Path

import pytest

from agent3d.plugins.electronics.schema import load
from agent3d.plugins.firmware import build

HERE = Path(__file__).parent
FILES = {"main.ino": (HERE / "potencia.ino").read_text("utf-8")}


@pytest.fixture
def board(rt, run, job, emulator):
    def _board(components, links):
        wires = {f"w{i}": {"from": a, "to": b} for i, (a, b) in enumerate(links)}
        out = run("electronics.apply", components={"uno": {"type": "arduino_uno"}, **components}, wires=wires, programs={"uno": {"files": FILES}})
        source = build.source_of(load(rt.project.document).programs["uno"])
        report = {"source": source, "ok": True, "errors": [], "warnings": [], "size": {}, "hex": base64.b64encode((HERE / "potencia.uno.hex").read_bytes()).decode()}
        rt.project.results[build.key("uno")] = json.dumps(report).encode()
        job("electronics.start", gravity=False)

        def do(letter, seconds):
            run("firmware.send", component="uno", text=letter)
            return run("electronics.read", seconds=seconds)["components"]

        do.warnings = [w["code"] for w in out["warnings"]]
        return do

    return _board


def drone(order=("U", "V", "W")):
    links = [("p.POS", "e.VBAT"), ("p.NEG", "e.GBAT"), ("e.GND", "uno.GND"), ("uno.D9", "e.SIG")]
    links += [(f"e.{a}", f"m.{b}") for a, b in zip(("U", "V", "W"), order, strict=True)]
    return {"p": {"type": "battery_lipo_2s"}, "e": {"type": "esc_30a"}, "m": {"type": "motor_brushless_2212"}}, links


def test_the_esc_arms_and_then_follows_the_throttle(board):
    do = board(*drone())
    assert do.warnings == []
    assert do("t", 0.3)["m"]["rpm"] == 0  # Sin armar no obedece
    assert do("0", 0.8)["e"]["armed"]
    half = do("m", 0.8)
    assert half["e"]["throttle"] == pytest.approx(0.5, abs=0.02) and 3000 < half["m"]["rpm"] < 4200
    full = do("t", 0.8)["m"]
    assert full["rpm"] > 1.7 * half["m"]["rpm"]
    stopped = do("s", 0.6)
    assert not stopped["e"]["armed"] and stopped["m"]["rpm"] < full["rpm"]


def test_two_swapped_phases_turn_it_backwards(board):
    do = board(*drone(("V", "U", "W")))
    do("0", 0.8)
    assert do("m", 0.8)["m"]["rpm"] < -3000


def test_the_solenoid_pulls_behind_a_bridge(board):
    links = [("f.POS", "l.12V"), ("f.NEG", "l.GND"), ("uno.GND", "l.GND"), ("uno.D7", "l.IN1"), ("uno.D8", "l.IN2"), ("l.OUT1", "s.M1"), ("l.OUT2", "s.M2")]
    do = board({"f": {"type": "supply", "props": {"volts": 12}}, "l": {"type": "driver_l298n"}, "s": {"type": "solenoid_jf0530b"}}, links)
    do("", 0.1)  # que el programa arranque
    on = do("e", 0.2)["s"]
    assert on["engaged"] and on["current_mA"] == pytest.approx(250, abs=40)
    assert not do("r", 0.2)["s"]["engaged"]
