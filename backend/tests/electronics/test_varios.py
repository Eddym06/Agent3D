"""Relé, zumbador, teclado, reductor y cargador en la placa emulada. Programa: `varios.ino`."""

from __future__ import annotations

import base64
import json
from pathlib import Path

import pytest

from agent3d.plugins.electronics.schema import load
from agent3d.plugins.firmware import build

HERE = Path(__file__).parent
FILES = {"main.ino": (HERE / "varios.ino").read_text("utf-8")}


@pytest.fixture
def board(rt, run, job, emulator):
    def _board(components, links):
        wires = {f"w{i}": {"from": a, "to": b} for i, (a, b) in enumerate(links)}
        out = run("electronics.apply", components={"uno": {"type": "arduino_uno"}, **components}, wires=wires, programs={"uno": {"files": FILES}})
        source = build.source_of(load(rt.project.document).programs["uno"])
        report = {"source": source, "ok": True, "errors": [], "warnings": [], "size": {}, "hex": base64.b64encode((HERE / "varios.uno.hex").read_bytes()).decode()}
        rt.project.results[build.key("uno")] = json.dumps(report).encode()
        job("electronics.start", gravity=False)

        def do(letter="", seconds=0.1):
            if letter:
                run("firmware.send", component="uno", text=letter)
            return run("electronics.read", seconds=seconds)["components"]

        do.warnings = [w["code"] for w in out["warnings"]]
        do.set = lambda cid, **props: run("electronics.apply", components={cid: {"props": props}})
        do()  # que el programa arranque
        return do

    return _board


def test_the_relay_switches_a_motor(board):
    links = [("uno.5V", "k.VCC"), ("uno.GND", "k.GND"), ("uno.D7", "k.IN"), ("p.POS", "k.COM"), ("k.NO", "m.M1"), ("m.M2", "p.NEG")]
    do = board({"k": {"type": "relay_module"}, "p": {"type": "battery_aa_4"}, "m": {"type": "motor_dc_130"}}, links)
    off = do(seconds=0.2)
    assert not off["k"]["engaged"] and off["m"]["rpm"] == 0
    on = do("a", 0.5)
    assert on["k"]["engaged"] and on["k"]["current_mA"] == pytest.approx(76, abs=2) and on["m"]["rpm"] > 1000
    assert not do("r", 0.2)["k"]["engaged"]


def test_the_buzzer_sounds_at_the_tone_of_the_program(board):
    do = board({"z": {"type": "buzzer_ky006"}}, [("uno.D6", "z.S"), ("uno.GND", "z.GND")])
    assert not do()["z"]["sounding"]
    assert do("t")["z"]["hz"] == pytest.approx(2000, abs=10)
    assert not do("s")["z"]["sounding"]


def test_the_program_reads_the_pressed_key(board):
    links = [(f"uno.D{2 + k}", f"t.R{k + 1}") for k in range(4)] + [(f"uno.D{8 + k}", f"t.C{k + 1}") for k in range(4)]
    do = board({"t": {"type": "keypad_4x4"}}, links)
    assert do.warnings == []
    for key, char in ((0, "-"), (1, "1"), (8, "B"), (15, "#"), (0, "-")):
        do.set("t", key=key)
        do()
        before = len(do()["uno"]["serial"])
        assert do("k")["uno"]["serial"][before:].strip() == char, key


def test_the_regulator_holds_its_output(board):
    links = [("f.POS", "r.IN+"), ("f.NEG", "r.IN-"), ("r.OUT+", "m.M1"), ("r.OUT-", "m.M2")]
    do = board({"f": {"type": "battery_lipo_2s"}, "r": {"type": "regulator_lm2596", "props": {"volts": 5}}, "m": {"type": "motor_dc_130"}}, links)
    state = do(seconds=0.6)
    assert state["r"]["out_volts"] == pytest.approx(5, abs=0.15) and state["m"]["rpm"] > 1000
    assert 0 < state["f"]["current_mA"] < state["r"]["current_mA"]  # Más voltios a la entrada: menos corriente


def test_the_charger_fills_one_lithium_cell(board):
    links = [("uno.5V", "c.IN+"), ("uno.GND", "c.IN-"), ("c.B+", "b.POS"), ("c.B-", "b.NEG")]
    do = board({"c": {"type": "charger_tp4056"}, "b": {"type": "battery_18650_2", "props": {"config": "paralelo", "charge": 30}}}, links)
    state = do(seconds=0.5)
    assert state["c"]["charging"] and state["c"]["current_mA"] == pytest.approx(1000, abs=150)
    assert state["b"]["current_mA"] < -800  # Entrando
