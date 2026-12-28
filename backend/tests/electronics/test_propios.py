"""DS18B20, HX711 con su célula, TM1637, NeoPixel y OLED en la placa emulada. Programa: `propios.ino`."""

from __future__ import annotations

import base64
import json
from pathlib import Path

import pytest

from agent3d.plugins.electronics.schema import load
from agent3d.plugins.firmware import build

HERE = Path(__file__).parent
FILES = {"main.ino": (HERE / "propios.ino").read_text("utf-8")}


@pytest.fixture
def board(rt, run, job, emulator):
    def _board(components, links):
        wires = {f"w{i}": {"from": a, "to": b} for i, (a, b) in enumerate(links)}
        out = run("electronics.apply", components={"uno": {"type": "arduino_uno"}, **components}, wires=wires, programs={"uno": {"files": FILES}})
        source = build.source_of(load(rt.project.document).programs["uno"])
        report = {"source": source, "ok": True, "errors": [], "warnings": [], "size": {}, "hex": base64.b64encode((HERE / "propios.uno.hex").read_bytes()).decode()}
        rt.project.results[build.key("uno")] = json.dumps(report).encode()
        job("electronics.start", gravity=False)

        def do(letter="", seconds=0.2):
            if letter:
                run("firmware.send", component="uno", text=letter)
            return run("electronics.read", seconds=seconds)["components"]

        def say(letter, seconds=0.4):
            before = len(do()["uno"]["serial"])
            return do(letter, seconds)["uno"]["serial"][before:].split()

        do.warnings, do.say = [w["code"] for w in out["warnings"]], say
        do()
        return do

    return _board


def powered(cid, pin="VCC"):
    return [("uno.5V", f"{cid}.{pin}"), ("uno.GND", f"{cid}.GND")]


def test_ds18b20_is_found_and_read(board):
    do = board({"t": {"type": "ds18b20", "props": {"temp": -10.125}}}, [*powered("t"), ("uno.D2", "t.DQ")])
    family, ok, temp = do.say("d")
    assert (family, ok, float(temp)) == ("28", "ok", pytest.approx(-10.125, abs=0.006))


@pytest.mark.parametrize("swapped", [False, True])
def test_hx711_weighs_what_the_cell_carries(board, swapped):
    a = ("A-", "A+") if swapped else ("A+", "A-")
    links = [*powered("h"), ("uno.D3", "h.DT"), ("uno.D4", "h.SCK"), ("c.E+", "h.E+"), ("c.E-", "h.E-"), (f"c.{a[0]}", "h.A+"), (f"c.{a[1]}", "h.A-")]
    do = board({"h": {"type": "hx711"}, "c": {"type": "load_cell_5kg", "props": {"mass": 1000}}}, links)
    do(seconds=0.3)
    do.say("h")  # La primera puede ser de antes de saber lo que carga
    value = int(do.say("h")[0])
    assert value == pytest.approx(8000 + (-429497 if swapped else 429497), abs=2)


def test_tm1637_shows_the_digits(board):
    do = board({"d": {"type": "tm1637"}}, [*powered("d"), ("uno.D5", "d.CLK"), ("uno.D6", "d.DIO")])
    assert do.say("t") == ["ok"]
    state = do()["d"]
    assert state["segs"] == [0x06, 0xDB, 0x4F, 0x66] and state["on"] and state["bright"] == 7


def test_neopixel_takes_the_colours_of_the_program(board):
    do = board({"n": {"type": "neopixel_ring16"}}, [*powered("n", "5V"), ("uno.D7", "n.DIN")])
    assert do.say("n") == ["luces"]
    assert do()["n"]["colors"][:4] == ["#ff0000", "#00ff00", "#201040", "#000000"]


def test_the_oled_keeps_what_was_drawn(board):
    do = board({"o": {"type": "oled_ssd1306"}}, [*powered("o"), ("uno.A4", "o.SDA"), ("uno.A5", "o.SCL")])
    assert do.warnings == []
    assert do.say("o") == ["pintado"]
    state = do()["o"]
    ram = base64.b64decode(state["pixels"])
    assert state["on"] and list(ram[:5]) == [0xFF, 0x81, 0x81, 0xFF, 0]
