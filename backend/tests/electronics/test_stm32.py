"""Una Blue Pill (STM32F103) y una Black Pill (F401 y F411) emuladas con un programa en C++ mueven la física, el circuito y sus sensores.

El mismo programa, `stm32.ino`, va ya compilado para cada una. Son emuladores distintos."""

from __future__ import annotations

import base64
import gzip
import json
import os
from pathlib import Path

import pytest
from build123d import Box

from agent3d.core.runtime import REPO
from agent3d.plugins.electronics.net import BLACKPILLS, BLUEPILL, runs
from agent3d.plugins.electronics.schema import load
from agent3d.plugins.firmware import arduino, build, tools

HERE = Path(__file__).parent
CODE = {"main.ino": (HERE / "stm32.ino").read_text("utf-8"), "pantalla.h": (REPO / "examples/electronica-servo/pantalla.h").read_text("utf-8")}
SERVO = {"servo": {"type": "servo_sg90", "drives": {"joint": "j_arm", "offset": -90}}}
POWER = [("stm.5V", "servo.VCC"), ("stm.GND", "servo.GND"), ("stm.PB9", "servo.SIG")]


BOARDS = {"stm32_bluepill": "stm32", "chip_stm32f103": "stm32", "chip_stm32f401": "stm32f401", "chip_stm32f411": "stm32f411"}
SUPPLIES = {"s3": {"type": "supply", "props": {"volts": 3.3}}, "s5": {"type": "supply", "props": {"volts": 5}}}
FED = [("s3.POS", "stm.VCC"), ("s3.NEG", "stm.GND"), ("s5.NEG", "stm.GND")]


@pytest.fixture(params=BOARDS)
def board(request):
    return request.param


def fed(board, wires):
    """Un chip suelto no saca corriente: lo que en la placa sale de sus pines, aquí viene de dos fuentes."""
    if board == "stm32_bluepill":
        return {}, wires
    ends = {"stm.5V": "s5.POS", "stm.3V3": "s3.POS", "stm.GND2": "stm.GND"}
    return SUPPLIES, [*FED, *((ends.get(a, a), ends.get(b, b)) for a, b in wires)]


@pytest.fixture
def mount(emulator, run, job, rt, board):
    if not tools.stm_installed():
        if os.environ.get("AGENT3D_NEED_EMULATORS"):
            pytest.fail("falta el emulador de STM32")
        pytest.skip("falta el emulador de STM32: firmware.install_tools con stm32=true")

    def _mount(components, wires, anchors, seconds=0.6, **options):
        more, wires = fed(board, wires)
        out = run("electronics.apply", components={"stm": {"type": board}, **more, **components}, wires={f"w{i}": {"from": a, "to": b} for i, (a, b) in enumerate(wires)}, programs={"stm": {"files": CODE}})
        report = {"source": build.source_of(load(rt.project.document).programs["stm"]), "ok": True, "errors": [], "warnings": [], "size": {}, "hex": base64.b64encode((HERE / f"{BOARDS[board]}.bin.gz").read_bytes()).decode()}
        rt.project.results[build.key("stm")] = json.dumps(report).encode()
        job("electronics.start", anchors=anchors, **options)
        read = run("electronics.read", seconds=seconds)
        assert "fault" not in read, read["fault"]
        return [w["code"] for w in out["warnings"]], read

    return _mount


@pytest.fixture
def ask(run):
    def _ask(text, seconds=0.2):
        run("electronics.read")
        run("firmware.send", component="stm", text=text)
        out = run("electronics.read", seconds=seconds)
        assert "fault" not in out, out["fault"]
        return out["during"]["stm"]["serial"].split(), out["components"]

    return _ask


def test_servo_screen_and_led(mount, ask, arm):
    """La biblioteca Servo cuenta el pulso con un temporizador y sus interrupciones. La pantalla va por I2C."""
    warnings, out = mount({**SERVO, "lcd": {"type": "lcd1602_i2c"}}, [*POWER, ("stm.5V", "lcd.VCC"), ("stm.GND2", "lcd.GND"), ("stm.PB7", "lcd.SDA"), ("stm.PB6", "lcd.SCL")], ["p_post"])
    assert warnings == [] and out["components"]["servo"]["angle_deg"] == pytest.approx(90, abs=1.5) and out["components"]["lcd"]["lines"][0] == "Hola"
    _, now = ask("p2300", 0.7)
    assert now["servo"]["pulse_us"] == pytest.approx(2300, abs=5) and now["servo"]["angle_deg"] == pytest.approx(162, abs=1.5)
    assert ask("t")[1]["lcd"]["lines"][0] == "STM32"
    assert ask("l1")[1]["stm"]["pins"]["PC13"] == "low"


def test_restart_by_the_program_and_by_the_power(mount, ask, arm, run):
    mount(SERVO, POWER, ["p_post"])
    ask("p2300", 0.5)
    words, now = ask("R", 0.9)
    assert "adios" in words and "listo" in words and now["servo"]["angle_deg"] == pytest.approx(90, abs=1.5)
    run("motion.live_control", action="reset")
    assert "listo" in run("electronics.read", seconds=0.6)["components"]["stm"]["serial"]


def test_timer_interrupts_and_what_it_keeps(mount, ask, add, board):
    """Un temporizador rápido avisa mil veces por segundo. Lo guardado en la EEPROM, que es memoria flash, sigue ahí al reiniciar;
    en la Blue Pill se pierde, pero no se cuelga."""
    add("p_base", Box(50, 50, 5))
    mount({}, [], ["p_base"])
    words, _ = ask("g", 0.3)
    print(words)
    assert int(words[1]) == pytest.approx(100, abs=1) and int(words[3]) == pytest.approx(100_000, rel=0.02)
    assert ask("e42", 0.3)[0] == ["habia", "255"]
    assert "listo" in ask("R", 0.6)[0]
    assert ask("e7", 0.3)[0] == ["habia", "42" if "f4" in BOARDS[board] else "255"]


def test_ultrasonic(mount, ask, add):
    add("p_wall", Box(10, 3000, 3000), pos=(13.6 + 800 + 5, 0, 1500))
    r = 0.70710678
    warnings, _ = mount({"s": {"type": "hc_sr04", "pose": {"position": (0, 0, 1500), "quat": (0, r, 0, r)}}},
                        [("stm.5V", "s.VCC"), ("stm.GND", "s.GND"), ("stm.PB12", "s.TRIG"), ("stm.PB4", "s.ECHO")], ["p_wall"], gravity=False)
    words, _ = ask("u")
    print(words)
    assert int(words[1]) / 58.2 * 10 == pytest.approx(800, rel=0.015) and warnings == []  # PB4 aguanta 5 V


@pytest.mark.parametrize(("kind", "wires", "letter", "check"), [
    ("dht22", [("stm.3V3", "s.VCC"), ("stm.PB3", "s.DATA")], "c", lambda w: w[1] == "1" and int(w[2]) / 10 == pytest.approx(25, abs=3)),
    ("imu_mpu6050", [("stm.3V3", "s.VCC"), ("stm.PB7", "s.SDA"), ("stm.PB6", "s.SCL")], "m", lambda w: int(w[1]) == pytest.approx(16384, rel=0.05)),
])
def test_sensors(mount, ask, add, kind, wires, letter, check):
    add("p_base", Box(50, 50, 5))
    warnings, _ = mount({"s": {"type": kind, "pose": {"position": (0, 0, 200)}}}, [*wires, ("stm.GND", "s.GND")], ["p_base"], gravity=kind.startswith("imu"))
    words, out = ask(letter)
    print(words, out["s"])
    assert warnings == [] and check(words)


def test_lidar_by_the_second_port(mount, ask, add):
    add("p_box", Box(20, 400, 400), pos=(500, 0, 200))
    mount({"s": {"type": "lidar_d500", "pose": {"position": (0, 0, 200)}}}, [("stm.5V", "s.VCC"), ("stm.GND", "s.GND"), ("stm.PA3", "s.TX")], ["p_box"], gravity=False)
    words, out = ask("s", 0.5)
    print(words, out["s"].get("lost"))
    assert int(words[1]) == pytest.approx(0.3 * 23040 * 0.86, rel=0.2)


def test_loose_parts_share_the_circuit(mount, ask, add):
    """Un divisor, un PWM filtrado que vuelve al chip, un LED con PWM, un botón y flancos contados a través del circuito."""
    add("p_base", Box(50, 50, 5))
    parts = {"r": {"type": "resistor", "props": {"resistance": 220}}, "led": {"type": "led"}, "r1": {"type": "resistor", "props": {"resistance": 10000}}, "r2": {"type": "resistor", "props": {"resistance": 10000}},
             "rf": {"type": "resistor", "props": {"resistance": 1000}}, "rx": {"type": "resistor", "props": {"resistance": 1000}}, "cf": {"type": "capacitor", "props": {"capacitance": 1e-5}}, "sw": {"type": "button"}}
    wires = [("stm.PA8", "r.1"), ("r.2", "led.A"), ("led.K", "stm.GND"), ("stm.3V3", "r1.1"), ("r1.2", "r2.1"), ("r2.2", "stm.GND"), ("r1.2", "stm.PA0"),
             ("stm.PA8", "rf.1"), ("rf.2", "cf.1"), ("cf.2", "stm.GND"), ("rf.2", "stm.PA1"), ("stm.PA8", "rx.1"), ("rx.2", "stm.PB1"), ("stm.PB5", "sw.1"), ("sw.3", "stm.GND")]
    mount(parts, wires, ["p_base"])
    ask("v64", 0.3)
    words, now = ask("a")
    print(words, now["led"])
    assert int(words[0]) == pytest.approx(1650, abs=40) and int(words[1]) == pytest.approx(3300 * 64 / 255, abs=60)
    words, _ = ask("f", 0.3)
    assert int(words[0]) == pytest.approx(100, abs=2)  # 1 kHz durante 100 ms
    assert ask("b")[0] == ["suelto"]


def test_what_it_can_run(run):
    assert runs(BLUEPILL) and all(map(runs, BLACKPILLS)) and not runs("STMicroelectronics:stm32:Nucleo_64")
    kit = {"stm": {"type": "stm32_bluepill"}, "l": {"type": "light_ldr"}}
    out = run("electronics.apply", components=kit, wires={"d": {"from": "stm.5V", "to": "l.VCC"}, "e": {"from": "stm.GND", "to": "l.GND"}, "f": {"from": "stm.PA2", "to": "l.AO"}})
    assert "over_voltage" in {w["code"] for w in out["warnings"]}
    out = run("electronics.apply", wires={"f": {"from": "stm.PB12", "to": "l.AO"}})
    assert "not_analog" in {w["code"] for w in out["warnings"]}


def test_compiles_and_runs(emulator, rt, run, job, arm, board):
    """De C++ a mover el brazo, con el compilador de verdad. Sin él se salta."""
    more, wires = fed(board, POWER)
    run("electronics.apply", components={"stm": {"type": board}, **more, **SERVO}, wires={f"w{i}": {"from": a, "to": b} for i, (a, b) in enumerate(wires)}, programs={"stm": {"files": CODE}})
    if arduino.find(rt.home, arduino.STM, load(rt.project.document).programs["stm"].board) is None or not tools.stm_installed():
        pytest.skip("falta el soporte de STM32")
    info = rt.jobs.wait(run("firmware.compile", component="stm").id, 600)
    assert info.status == "done" and info.result["ok"], info
    if os.environ.get("AGENT3D_SAVE_STM32"):
        (HERE / f"{BOARDS[board]}.bin.gz").write_bytes(gzip.compress(build.program_of(json.loads(rt.project.results[build.key("stm")])), 9, mtime=0))
    job("electronics.start", anchors=["p_post"])
    run("electronics.read", seconds=0.6)
    run("firmware.send", component="stm", text="p2000")
    out = run("electronics.read", seconds=0.6)
    assert out["components"]["servo"]["angle_deg"] == pytest.approx(135, abs=1.5)
