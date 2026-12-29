"""La Arduino Leonardo (ATmega32U4): tabla de pines contra la ficha y el núcleo, y un programa de verdad con su USB, su servo y sus sensores."""

from __future__ import annotations

import base64
import json
import os
import re
from pathlib import Path

import pytest

from agent3d.core.runtime import REPO
from agent3d.plugins.electronics import processors
from agent3d.plugins.electronics.net import ANALOG, runs
from agent3d.plugins.electronics.schema import catalog, load
from agent3d.plugins.firmware import arduino, build, tools

HERE = Path(__file__).parent
PINS = json.loads((Path(tools.__file__).with_name("host") / "leonardo_pins.json").read_text("utf-8"))
CODE = {"main.ino": (HERE / "leonardo.ino").read_text("utf-8"), "pantalla.h": (REPO / "examples/electronica-servo/pantalla.h").read_text("utf-8")}
PARTS = {"leo": {"type": "arduino_leonardo"}, "servo": {"type": "servo_sg90", "drives": {"joint": "j_arm", "offset": -90}}, "lcd": {"type": "lcd1602_i2c"}, "sw": {"type": "button"},
         "r1": {"type": "resistor", "props": {"resistance": 1000}}, "r2": {"type": "resistor", "props": {"resistance": 1000}}, "r": {"type": "resistor", "props": {"resistance": 330}}, "led": {"type": "led"},
         "r3": {"type": "resistor", "props": {"resistance": 1000}}, "r4": {"type": "resistor", "props": {"resistance": 1000}}}
WIRES = [("leo.5V", "servo.VCC"), ("leo.GND", "servo.GND"), ("leo.D9", "servo.SIG"), ("leo.5V", "lcd.VCC"), ("leo.GND", "lcd.GND"), ("leo.D2", "lcd.SDA"), ("leo.D3", "lcd.SCL"), ("leo.D8", "sw.1"), ("sw.3", "leo.GND"),
         ("leo.5V", "r1.1"), ("r1.2", "r2.1"), ("r2.2", "leo.GND"), ("r1.2", "leo.A0"), ("leo.3V3", "r3.1"), ("r3.2", "leo.D4"), ("leo.D6", "r.1"), ("r.2", "led.A"), ("led.K", "leo.GND"), ("leo.D6", "r4.1"), ("r4.2", "leo.D7")]


def test_pin_table_matches_the_ficha_and_the_core():
    gpio = {k for k, v in catalog()["arduino_leonardo"]["pins"].items() if v["role"] == "gpio"} - {"SDA", "SCL"}
    assert set(PINS) == gpio and {p for p, x in PINS.items() if "adc" in x} == ANALOG["arduino:avr:leonardo"]
    found = sorted(Path(os.environ.get("LOCALAPPDATA", "/no")).glob("Arduino15/packages/arduino/hardware/avr/*/variants/leonardo/pins_arduino.h"))
    if not found:
        pytest.skip("no está el núcleo arduino:avr en este equipo")
    text = found[-1].read_text("utf-8", errors="replace")

    def array(name: str) -> list[str]:
        body = re.search(rf"const uint8_t PROGMEM {name}\[\]\s*=\s*\{{(.*?)\}};", text, re.S).group(1)
        return [x.strip() for x in re.sub(r"/\*.*?\*/|//.*", "", body).split(",") if x.strip()]

    ports, bits, timers = array("digital_pin_to_port_PGM"), array("digital_pin_to_bit_mask_PGM"), array("digital_pin_to_timer_PGM")
    for name, pin in PINS.items():
        i = int(name[1:]) + (18 if name[0] == "A" else 0)
        assert (pin["port"], pin["bit"]) == (ports[i][-1], int(bits[i][4])) and pin["timer"] == (None if timers[i] == "NOT_ON_TIMER" else timers[i]), name


def test_the_loose_chip_is_known(run):
    assert runs("arduino:avr:leonardo") and processors._leonardo()["PC7"] == "D13"
    pads = {str(k): port for k, port in enumerate(processors._leonardo())} | {"50": "VCC", "51": "UGND"}
    assert processors.recognize("ATMEGA32U4-AU", pads)[0] == "chip_atmega32u4"


@pytest.fixture
def board(emulator, run, job, rt, arm):
    run("electronics.apply", components=PARTS, wires={f"w{i}": {"from": a, "to": b} for i, (a, b) in enumerate(WIRES)}, programs={"leo": {"files": CODE}})
    report = {"source": build.source_of(load(rt.project.document).programs["leo"]), "ok": True, "errors": [], "warnings": [], "size": {}, "hex": base64.b64encode((HERE / "leonardo.hex").read_bytes()).decode()}
    rt.project.results[build.key("leo")] = json.dumps(report).encode()
    job("electronics.start", anchors=["p_post"])

    def _ask(text="", seconds=0.2):
        run("electronics.read")
        if text:
            run("firmware.send", component="leo", text=text)
        out = run("electronics.read", seconds=seconds)
        assert "fault" not in out, out["fault"]
        return out["during"]["leo"]["serial"].split(), out["components"]

    return _ask


def test_servo_screen_and_usb(board):
    """`Serial` pasa por el USB del chip: el programa espera a que alguien abra el puerto y luego contesta."""
    _, now = board(seconds=0.6)
    assert "listo" in now["leo"]["serial"] and now["servo"]["angle_deg"] == pytest.approx(90, abs=1.5) and now["lcd"]["lines"][0] == "Leonardo"
    assert board("p2300", 0.6)[1]["servo"]["angle_deg"] == pytest.approx(162, abs=1.5)
    assert board("e")[0] == ["eeprom", "99"]
    words, _ = board("x130")
    assert words == ["".join(chr(97 + i % 26) for i in range(130))]  # Más de lo que cabe en un paquete


def test_pins_through_the_circuit(board):
    board(seconds=0.5)
    words, _ = board("a")
    assert [int(w) for w in words] == pytest.approx([512, 675], abs=6)  # A0, y D4 como entrada analógica
    board("v64")
    words, now = board("f", 0.3)
    assert int(words[0]) == pytest.approx(49, abs=1)  # 490 Hz del temporizador 4 durante 100 ms, por el pin de interrupción
    assert 0 < now["led"]["light"] and board("b")[0] == ["suelto"]


def test_compiles(rt, run):
    if arduino.find(rt.home) is None:
        pytest.skip("falta arduino-cli")
    run("electronics.apply", components={"leo": {"type": "arduino_leonardo"}}, programs={"leo": {"files": CODE}})
    info = rt.jobs.wait(run("firmware.compile", component="leo").id, 600)
    assert info.status == "done" and info.result["ok"], info
