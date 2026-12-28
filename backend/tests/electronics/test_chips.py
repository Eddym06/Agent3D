"""Los chips I2C leídos desde la placa emulada como lo hacen sus librerías. Programa: `chips.ino`."""

from __future__ import annotations

import base64
import json
from pathlib import Path

import pytest

from agent3d.plugins.electronics.schema import load
from agent3d.plugins.firmware import build

HERE = Path(__file__).parent
FILES = {"main.ino": (HERE / "chips.ino").read_text("utf-8")}


@pytest.fixture
def board(rt, run, job, emulator):
    def _board(kind, supply="VCC", props=None, links=(), extra=None):
        wires = [("uno.5V", f"x.{supply}"), ("uno.GND", "x.GND"), ("uno.A4", "x.SDA"), ("uno.A5", "x.SCL"), *links]
        out = run("electronics.apply", components={"uno": {"type": "arduino_uno"}, "x": {"type": kind, "props": props or {}}, **(extra or {})},
                  wires={f"w{i}": {"from": a, "to": b} for i, (a, b) in enumerate(wires)}, programs={"uno": {"files": FILES}})
        source = build.source_of(load(rt.project.document).programs["uno"])
        report = {"source": source, "ok": True, "errors": [], "warnings": [], "size": {}, "hex": base64.b64encode((HERE / "chips.uno.hex").read_bytes()).decode()}
        rt.project.results[build.key("uno")] = json.dumps(report).encode()
        job("electronics.start", gravity=False)

        def do(letter="", seconds=0.2):
            if letter:
                run("firmware.send", component="uno", text=letter)
            read = run("electronics.read", seconds=seconds)
            return read["components"]

        def say(letter):
            before = len(do()["uno"]["serial"])
            return do(letter, 0.3)["uno"]["serial"][before:].split()

        do.warnings, do.say = [w["code"] for w in out["warnings"]], say
        do()
        return do

    return _board


def test_bmp280_gives_the_weather_through_its_calibration(board):
    do = board("bmp280", props={"temp": 31.5, "hpa": 900})
    assert do.warnings == []
    chip, temp, hpa = do.say("b")
    assert chip == "58" and float(temp) == pytest.approx(31.5, abs=0.1) and float(hpa) == pytest.approx(900, abs=2)


def test_sht31_answers_with_a_good_crc(board):
    do = board("sht31", "VIN", {"temp": -12.3, "humidity": 71})
    ok, temp, humidity = do.say("h")
    assert ok == "ok" and float(temp) == pytest.approx(-12.3, abs=0.1) and float(humidity) == pytest.approx(71, abs=0.1)


def test_ina219_measures_what_goes_through_it(board):
    do = board("ina219", links=[("f.POS", "x.VIN+"), ("x.VIN-", "m.M1"), ("m.M2", "f.NEG"), ("f.NEG", "uno.GND")],
               extra={"f": {"type": "battery_aa_4"}, "m": {"type": "motor_dc_130"}})
    do(seconds=0.6)
    volts, mA = (float(v) for v in do.say("i"))
    truth = do()["m"]["current_mA"]
    assert 4 < volts < 6.5 and mA == pytest.approx(truth, rel=0.15, abs=15) and mA > 30


def test_tcs34725_sees_the_colour_given(board):
    do = board("tcs34725", "VIN", {"light": 200, "red": 255, "green": 60, "blue": 0})
    chip, c, r, g, b = do.say("c")
    assert chip == "44" and int(c) == 840 and int(r) > 3 * int(g) > 0 and int(b) == 0


def test_ds3231_counts_and_can_be_set(board):
    do = board("ds3231", props={"temp": -5.25})
    date, temp = do.say("r")
    assert date.startswith("260101120") and float(temp) == -5.25
    assert do.say("s") == ["puesto"]
    do(seconds=2.0)
    assert do.say("r")[0] in ("270315083002", "270315083003")


def test_vl53l0x_measures_what_is_in_front(board):
    do = board("vl53l0x", "VIN")
    model, mm = do.say("v")
    assert model == "EE" and int(mm) == 8190
