"""Cada chip leído con la librería que usa de verdad la gente. Programas: `librerias_*.ino`."""

from __future__ import annotations

import base64
import json
from pathlib import Path

import pytest

from agent3d.plugins.electronics.schema import load
from agent3d.plugins.firmware import build

HERE = Path(__file__).parent


@pytest.fixture
def board(rt, run, job, emulator):
    def _board(sketch, components, links):
        wires = {f"w{i}": {"from": a, "to": b} for i, (a, b) in enumerate(links)}
        run("electronics.apply", components={"uno": {"type": "arduino_uno"}, **components}, wires=wires,
            programs={"uno": {"files": {"main.ino": (HERE / f"{sketch}.ino").read_text("utf-8")}}})
        source = build.source_of(load(rt.project.document).programs["uno"])
        report = {"source": source, "ok": True, "errors": [], "warnings": [], "size": {}, "hex": base64.b64encode((HERE / f"{sketch}.uno.hex").read_bytes()).decode()}
        rt.project.results[build.key("uno")] = json.dumps(report).encode()
        job("electronics.start", gravity=False)

        def read(seconds=0.1):
            return run("electronics.read", seconds=seconds)["components"]

        def say(letter, seconds=1.0):
            before = len(read()["uno"]["serial"])
            run("firmware.send", component="uno", text=letter)
            return read(seconds)["uno"]["serial"][before:].split()

        read()
        read.say = say
        return read

    return _board


def i2c(kind, supply="VCC", props=None):
    return {"x": {"type": kind, "props": props or {}}}, [("uno.5V", f"x.{supply}"), ("uno.GND", "x.GND"), ("uno.A4", "x.SDA"), ("uno.A5", "x.SCL")]


def test_adafruit_bmp280(board):
    do = board("librerias_i2c", *i2c("bmp280", props={"temp": 31.5, "hpa": 900}))
    temp, hpa = (float(v) for v in do.say("b"))
    assert temp == pytest.approx(31.5, abs=0.1) and hpa == pytest.approx(900, abs=2)


def test_adafruit_sht31(board):
    do = board("librerias_i2c", *i2c("sht31", "VIN", {"temp": -12.3, "humidity": 71}))
    temp, humidity = (float(v) for v in do.say("h"))
    assert temp == pytest.approx(-12.3, abs=0.1) and humidity == pytest.approx(71, abs=0.1)


def test_adafruit_ina219(board):
    components, links = i2c("ina219")
    components |= {"f": {"type": "battery_aa_4"}, "m": {"type": "motor_dc_130"}}
    links += [("f.POS", "x.VIN+"), ("x.VIN-", "m.M1"), ("m.M2", "f.NEG"), ("f.NEG", "uno.GND")]
    do = board("librerias_i2c", components, links)
    do(seconds=0.6)
    volts, mA = (float(v) for v in do.say("i"))
    assert 4 < volts < 6.5 and mA == pytest.approx(do()["m"]["current_mA"], rel=0.15, abs=15)


def test_adafruit_tcs34725(board):
    do = board("librerias_i2c", *i2c("tcs34725", "VIN", {"light": 200, "red": 255, "green": 60, "blue": 0}))
    clear, red, green, blue = (int(v) for v in do.say("c"))
    assert clear > 0 and red > 3 * green > 0 and blue == 0


def test_rtclib_ds3231(board):
    # Bajo cero RTClib lee mal (junta los bytes sin signo), también con el chip de verdad: se prueba en positivo
    do = board("librerias_i2c", *i2c("ds3231", props={"temp": 23.75}))
    year, month, day, minute, temp = do.say("r", 2.0)
    assert (year, month, day, minute, float(temp)) == ("2027", "3", "15", "30", 23.75)


def test_pololu_vl53l0x(board):
    do = board("librerias_i2c", *i2c("vl53l0x", "VIN"))
    ok, mm = do.say("v", 2.0)
    assert ok == "ok" and int(mm) > 8000  # Delante no hay nada


def powered(cid, pin="VCC"):
    return [("uno.5V", f"{cid}.{pin}"), ("uno.GND", f"{cid}.GND")]


def test_dallas_temperature(board):
    do = board("librerias_propias", {"t": {"type": "ds18b20", "props": {"temp": -10.125}}}, [*powered("t"), ("uno.D2", "t.DQ")])
    count, temp = do.say("d", 2.0)
    assert (count, float(temp)) == ("1", pytest.approx(-10.125, abs=0.006))


def test_hx711_library(board):
    links = [*powered("h"), ("uno.D3", "h.DT"), ("uno.D4", "h.SCK"), ("c.E+", "h.E+"), ("c.E-", "h.E-"), ("c.A+", "h.A+"), ("c.A-", "h.A-")]
    do = board("librerias_propias", {"h": {"type": "hx711"}, "c": {"type": "load_cell_5kg", "props": {"mass": 1000}}}, links)
    do(seconds=0.3)
    do.say("h")
    assert float(do.say("h")[0]) == pytest.approx(8000 + 429497, abs=2)


def test_tm1637_library(board):
    do = board("librerias_propias", {"d": {"type": "tm1637"}}, [*powered("d"), ("uno.D5", "d.CLK"), ("uno.D6", "d.DIO")])
    assert do.say("t") == ["ok"]
    state = do()["d"]
    assert state["segs"] == [0x06, 0xDB, 0x4F, 0x66] and state["on"] and state["bright"] == 7


def test_adafruit_neopixel(board):
    do = board("librerias_propias", {"n": {"type": "neopixel_ring16"}}, [*powered("n", "5V"), ("uno.D7", "n.DIN")])
    assert do.say("n") == ["ok"]
    assert do()["n"]["colors"][:3] == ["#ff0000", "#00ff00", "#000000"]


def test_adafruit_ssd1306(board):
    do = board("librerias_oled", *i2c("oled_ssd1306"))
    assert do.say("o") == ["pintado"]
    state = do()["x"]
    ram = base64.b64decode(state["pixels"])
    assert state["on"] and list(ram[:9]) == [0xFF] * 8 + [0] and any(ram[256:384])  # El cuadrado y, en la tercera página, el texto
