"""Una Raspberry Pi Pico (RP2040) emulada con un programa en C++ mueve la física, el circuito y sus sensores. El programa, `pico.ino`, va ya compilado."""

from __future__ import annotations

import base64
import json
import os
from pathlib import Path

import pytest
from build123d import Box

from agent3d.core.runtime import REPO
from agent3d.plugins.electronics import processors
from agent3d.plugins.electronics.net import PICO, logic_volts, runs
from agent3d.plugins.electronics.schema import load
from agent3d.plugins.firmware import arduino, build, pico

HERE = Path(__file__).parent
CODE = {"main.ino": (HERE / "pico.ino").read_text("utf-8"), "pantalla.h": (REPO / "examples/electronica-servo/pantalla.h").read_text("utf-8")}
BOARD = {"pi": {"type": "chip_rp2040"}, "s3": {"type": "supply", "props": {"volts": 3.3}}, "s5": {"type": "supply", "props": {"volts": 5}}}
FEED = [("s3.POS", "pi.VCC"), ("s3.NEG", "pi.GND"), ("s5.NEG", "pi.GND")]
SERVO = {"servo": {"type": "servo_sg90", "drives": {"joint": "j_arm", "offset": -90}}}
POWER = [("s5.POS", "servo.VCC"), ("pi.GND", "servo.GND"), ("pi.GP15", "servo.SIG")]


@pytest.fixture
def mount(emulator, run, job, rt):
    if not pico.emulator_ready():
        if os.environ.get("AGENT3D_NEED_EMULATORS"):
            pytest.fail("falta el emulador de Pico")
        pytest.skip("falta el emulador de Pico: firmware.install_tools con pico=true")

    def _mount(components, wires, anchors, seconds=0.6, **options):
        out = run("electronics.apply", components={**BOARD, **components}, wires={f"w{i}": {"from": a, "to": b} for i, (a, b) in enumerate([*FEED, *wires])}, programs={"pi": {"files": CODE}})
        report = {"source": build.source_of(load(rt.project.document).programs["pi"]), "ok": True, "errors": [], "warnings": [], "size": {}, "hex": base64.b64encode((HERE / "pico.bin.gz").read_bytes()).decode()}
        rt.project.results[build.key("pi")] = json.dumps(report).encode()
        job("electronics.start", anchors=anchors, **options)
        read = run("electronics.read", seconds=seconds)
        assert "fault" not in read, read["fault"]
        return [w["code"] for w in out["warnings"]], read

    return _mount


@pytest.fixture
def ask(run):
    def _ask(text, seconds=0.2):
        run("electronics.read")
        run("firmware.send", component="pi", text=text)
        out = run("electronics.read", seconds=seconds)
        assert "fault" not in out, out["fault"]
        return out["during"]["pi"]["serial"].split(), out["components"]

    return _ask


def test_servo_screen_and_led(mount, ask, arm):
    """La biblioteca Servo de la Pico hace el pulso con una máquina PIO: aquí va con el reloj del chip."""
    warnings, out = mount({**SERVO, "lcd": {"type": "lcd1602_i2c"}}, [*POWER, ("s5.POS", "lcd.VCC"), ("pi.GND", "lcd.GND"), ("pi.GP4", "lcd.SDA"), ("pi.GP5", "lcd.SCL")], ["p_post"])
    print(warnings, out["components"]["servo"])
    assert out["components"]["servo"]["angle_deg"] == pytest.approx(90, abs=1.5) and out["components"]["lcd"]["lines"][0] == "Hola"
    _, now = ask("p2300", 0.7)
    assert now["servo"]["pulse_us"] == pytest.approx(2300, abs=5) and now["servo"]["angle_deg"] == pytest.approx(162, abs=1.5)
    assert ask("t")[1]["lcd"]["lines"][0] == "Pico"
    assert ask("l1")[1]["pi"]["pins"]["GP25"] == "high"
    assert ask("e")[0] == ["eeprom", "99"]


def test_restart_by_the_program_and_by_the_power(mount, ask, arm, run):
    mount(SERVO, POWER, ["p_post"])
    ask("p2300", 0.5)
    words, now = ask("R", 0.9)
    assert "adios" in words and "listo" in words and now["servo"]["angle_deg"] == pytest.approx(90, abs=1.5)
    run("motion.live_control", action="reset")
    assert "listo" in run("electronics.read", seconds=0.6)["components"]["pi"]["serial"]


def test_ultrasonic(mount, ask, add):
    add("p_wall", Box(10, 3000, 3000), pos=(13.6 + 800 + 5, 0, 1500))
    r = 0.70710678
    mount({"s": {"type": "hc_sr04", "pose": {"position": (0, 0, 1500), "quat": (0, r, 0, r)}}},
                        [("s5.POS", "s.VCC"), ("pi.GND", "s.GND"), ("pi.GP14", "s.TRIG"), ("pi.GP13", "s.ECHO")], ["p_wall"], gravity=False)
    words, _ = ask("u")
    assert int(words[1]) / 58.2 * 10 == pytest.approx(800, rel=0.015)


@pytest.mark.parametrize(("kind", "wires", "letter", "check"), [
    ("dht22", [("s3.POS", "s.VCC"), ("pi.GP12", "s.DATA")], "d", lambda w: w[1] == "1" and int(w[2]) / 10 == pytest.approx(25, abs=3)),
    # Preguntar si hay alguien no pasa por el periférico I2C: 0 es que sí, 2 que no
    ("imu_mpu6050", [("s3.POS", "s.VCC"), ("pi.GP4", "s.SDA"), ("pi.GP5", "s.SCL")], "m", lambda w: w[1:3] == ["0", "2"] and int(w[3]) == pytest.approx(16384, rel=0.05)),
])
def test_sensors(mount, ask, add, kind, wires, letter, check):
    add("p_base", Box(50, 50, 5))
    mount({"s": {"type": kind, "pose": {"position": (0, 0, 200)}}}, [*wires, ("pi.GND", "s.GND")], ["p_base"], gravity=kind.startswith("imu"))
    words, out = ask(letter)
    print(words, out["s"])
    assert check(words)


def test_lidar_by_serial1(mount, ask, add):
    add("p_box", Box(20, 400, 400), pos=(500, 0, 200))
    mount({"s": {"type": "lidar_d500", "pose": {"position": (0, 0, 200)}}}, [("s5.POS", "s.VCC"), ("pi.GND", "s.GND"), ("pi.GP1", "s.TX")], ["p_box"], gravity=False)
    words, out = ask("s", 0.5)
    print(words, out["s"].get("lost"))
    assert int(words[1]) == pytest.approx(0.3 * 23040 * 0.86, rel=0.2)


def test_loose_parts_share_the_circuit(mount, ask, add):
    """Un divisor, un PWM filtrado que vuelve al chip, un LED con PWM, un botón y flancos contados a través del circuito."""
    add("p_base", Box(50, 50, 5))
    parts = {"r": {"type": "resistor", "props": {"resistance": 220}}, "led": {"type": "led"}, "r1": {"type": "resistor", "props": {"resistance": 10000}}, "r2": {"type": "resistor", "props": {"resistance": 10000}},
             "rf": {"type": "resistor", "props": {"resistance": 1000}}, "rx": {"type": "resistor", "props": {"resistance": 1000}}, "cf": {"type": "capacitor", "props": {"capacitance": 1e-5}}, "sw": {"type": "button"}}
    wires = [("pi.GP11", "r.1"), ("r.2", "led.A"), ("led.K", "pi.GND"), ("s3.POS", "r1.1"), ("r1.2", "r2.1"), ("r2.2", "pi.GND"), ("r1.2", "pi.GP26"),
             ("pi.GP11", "rf.1"), ("rf.2", "cf.1"), ("cf.2", "pi.GND"), ("rf.2", "pi.GP27"), ("pi.GP11", "rx.1"), ("rx.2", "pi.GP9"), ("pi.GP10", "sw.1"), ("sw.3", "pi.GND")]
    mount(parts, wires, ["p_base"])
    ask("v64", 0.3)
    words, now = ask("a")
    print(words, now["led"])
    assert int(words[0]) == pytest.approx(1650, abs=40) and int(words[1]) == pytest.approx(3300 * 64 / 255, abs=60)
    words, _ = ask("f", 0.3)
    assert int(words[0]) == pytest.approx(100, abs=2)  # 1 kHz durante 100 ms
    assert ask("b")[0] == ["suelto"]


def test_what_it_can_run(run):
    assert runs(PICO) and logic_volts(PICO) == 3.3 and not runs("rp2040:rp2040:rpipico2")
    kit = {"pi": {"type": "chip_rp2040"}, "two": {"type": "battery_aa_2"}, "l": {"type": "light_ldr"}, "b": {"type": "arduino_uno"}}
    wires = [("two.POS", "pi.VCC"), ("two.NEG", "pi.GND"), ("b.5V", "l.VCC"), ("pi.GND", "l.GND"), ("b.GND", "pi.GND"), ("pi.GP26", "l.AO")]
    out = run("electronics.apply", components=kit, wires={f"w{i}": {"from": a, "to": b} for i, (a, b) in enumerate(wires)})
    assert "over_voltage" in {w["code"] for w in out["warnings"]}
    out = run("electronics.apply", wires={"w5": {"from": "pi.GP2", "to": "l.AO"}})
    assert "not_analog" in {w["code"] for w in out["warnings"]}


def test_the_chip_is_known_by_its_pads():
    pads = {str(k): f"GPIO{k}" for k in range(26)} | {str(k): f"GPIO{k}/ADC{k - 26}" for k in range(26, 30)} | {"40": "IOVDD", "41": "GND", "42": "DVDD"}
    tid, at = processors.recognize("RP2040", pads)
    assert tid == "chip_rp2040" and at["15"] == "GP15" and at["26"] == "GP26" and at["40"] == "VCC" and "42" not in at


def test_what_the_trimmed_package_keeps():
    gcc, core = pico.keeps_gcc, pico.keeps_core
    assert all(map(gcc, ("bin/arm-none-eabi-g++.exe", "arm-none-eabi/lib/thumb/libstdc++.a", "lib/gcc/arm-none-eabi/16.1.0/thumb/libgcc.a", "arm-none-eabi/include/c++/16.1.0/vector")))
    assert not any(map(gcc, ("bin/arm-none-eabi-gdb.exe", "arm-none-eabi/lib/arm/autofp/v5te/fpu/libc.a", "arm-none-eabi/lib/thumb/autofp/v7/fpu/libc.a", "share/info/gcc.info")))
    assert all(map(core, ("boards.txt", "lib/rp2040/libpico.a", "variants/rpipico/pins_arduino.h", "libraries/Servo/src/Servo.cpp", "pico-sdk/lib/mbedtls/LICENSE", "pico-sdk/src/rp2350/hardware_regs/include/hardware/regs/a.h")))
    assert not any(map(core, ("lib/rp2350/libpico.a", "variants/waveshare/pins_arduino.h", "pico-sdk/lib/btstack/port/x/LICENSE", "libraries/Servo/examples/a/a.ino")))


def test_compiles_and_runs(emulator, rt, run, job, arm):
    """De C++ a mover el brazo, con el compilador de verdad. Sin él se salta."""
    if arduino.find(rt.home, arduino.PICO) is None or not pico.emulator_ready():
        pytest.skip("falta el soporte de Pico")
    run("electronics.apply", components={**BOARD, **SERVO}, wires={f"w{i}": {"from": a, "to": b} for i, (a, b) in enumerate([*FEED, *POWER])}, programs={"pi": {"files": CODE}})
    info = rt.jobs.wait(run("firmware.compile", component="pi").id, 600)
    assert info.status == "done" and info.result["ok"], info
    job("electronics.start", anchors=["p_post"])
    out = run("electronics.read", seconds=0.6)
    assert out["components"]["servo"]["angle_deg"] == pytest.approx(90, abs=1.5)
