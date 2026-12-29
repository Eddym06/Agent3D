"""Un ESP32 emulado con un programa en C++ mueve la física y el circuito. El programa, `esp32.ino`, va ya compilado para la DevKit V1."""

from __future__ import annotations

import base64
import json
import os
from pathlib import Path

import httpx
import pytest
from build123d import Box

from agent3d.core.runtime import REPO
from agent3d.plugins.electronics.net import runs
from agent3d.plugins.electronics.schema import load
from agent3d.plugins.firmware import arduino, build, tools

HERE = Path(__file__).parent
CODE = {"main.ino": (HERE / "esp32.ino").read_text("utf-8"), "pantalla.h": (REPO / "examples/electronica-servo/pantalla.h").read_text("utf-8")}
BOARD = {"esp": {"type": "esp32_devkit_v1"}}
SERVO = {"servo": {"type": "servo_sg90", "drives": {"joint": "j_arm", "offset": -90}}}
POWER = [("esp.VIN", "servo.VCC"), ("esp.GND", "servo.GND"), ("esp.GPIO18", "servo.SIG")]


@pytest.fixture
def mount(emulator, run, job, rt):
    """Monta, da por compilado el programa, enciende y deja que arranque: la memoria de un ESP32 tarda en leerse."""
    if not tools.installed():
        if os.environ.get("AGENT3D_NEED_EMULATORS"):
            pytest.fail("falta esp-emu")
        pytest.skip("falta esp-emu: ejecuta `python -m agent3d.plugins.firmware.tools`")

    def _mount(components, wires, anchors, seconds=0.8, sketch="esp32", chip="esp32", **options):
        code = CODE if sketch == "esp32" else {"main.ino": (HERE / f"{sketch}.ino").read_text("utf-8")}
        out = run("electronics.apply", components={**BOARD, **components}, wires={f"w{i}": {"from": a, "to": b} for i, (a, b) in enumerate(wires)}, programs={"esp": {"files": code}})
        report = {"source": build.source_of(load(rt.project.document).programs["esp"]), "ok": True, "errors": [], "warnings": [], "size": {},
                  "hex": base64.b64encode((HERE / f"{sketch}.{chip}.bin.gz").read_bytes()).decode()}
        rt.project.results[build.key("esp")] = json.dumps(report).encode()
        job("electronics.start", anchors=anchors, **options)
        read = run("electronics.read", seconds=seconds)
        assert "fault" not in read, read["fault"]
        return [w["code"] for w in out["warnings"]], read

    return _mount


@pytest.fixture
def ask(run):
    def _ask(text, seconds=0.15):
        run("electronics.read")
        run("firmware.send", component="esp", text=text)
        out = run("electronics.read", seconds=seconds)
        assert "fault" not in out, out["fault"]
        return out["during"]["esp"]["serial"].split(), out["components"]

    return _ask


def test_servo_and_screen(mount, ask, arm):
    """El pulso sale del PWM del chip, llega al servo y mueve la junta. La pantalla escribe por I2C."""
    warnings, out = mount({**SERVO, "lcd": {"type": "lcd1602_i2c"}}, [*POWER, ("esp.VIN", "lcd.VCC"), ("esp.GND2", "lcd.GND"), ("esp.GPIO21", "lcd.SDA"), ("esp.GPIO22", "lcd.SCL")], ["p_post"])
    assert warnings == [] and "80 MHz" in out["components"]["esp"]["serial"]
    assert out["components"]["servo"]["angle_deg"] == pytest.approx(90, abs=1) and out["components"]["lcd"]["lines"][0] == "Hola"
    _, now = ask("p2500", 0.6)
    assert now["servo"]["pulse_us"] == pytest.approx(2500, abs=5) and now["servo"]["angle_deg"] == pytest.approx(180, abs=1.5)
    assert ask("tC++")[1]["lcd"]["lines"][0] == "C++"


def test_the_p4_moves_the_servo_and_reads(mount, ask, arm):
    """Otro procesador (RISC-V de dos núcleos) y otra tabla de pines y registros: servo, pantalla, tensión y salida."""
    board = {"esp": {"type": "esp32_p4_function_ev"}, "b": {"type": "battery_aa_4"}, "lcd": {"type": "lcd1602_i2c"}, "r1": {"type": "resistor", "props": {"resistance": 1000}}, "r2": {"type": "resistor", "props": {"resistance": 1000}}}
    wires = [("b.POS", "servo.VCC"), ("b.NEG", "servo.GND"), ("esp.GND", "servo.GND"), ("esp.GPIO20", "servo.SIG"), ("esp.5V", "lcd.VCC"), ("esp.GND", "lcd.GND"), ("esp.GPIO7", "lcd.SDA"), ("esp.GPIO8", "lcd.SCL"),
             ("esp.3V3", "r1.1"), ("r1.2", "r2.1"), ("r2.2", "esp.GND"), ("r1.2", "esp.GPIO21")]
    _, out = mount({**board, **SERVO}, wires, ["p_post"], chip="esp32p4")
    assert out["components"]["servo"]["angle_deg"] == pytest.approx(90, abs=1) and out["components"]["lcd"]["lines"][0] == "Hola"
    assert ask("p2500", 0.6)[1]["servo"]["angle_deg"] == pytest.approx(180, abs=1.5)
    assert int(ask("a")[0][0]) == pytest.approx(1650, abs=50)
    assert ask("l1")[1]["esp"]["pins"]["GPIO26"] == "high"


def test_restart_by_the_program_and_by_the_power(mount, ask, arm, run):
    """`ESP.restart()` arranca otra vez sin que el reloj del montaje retroceda. Reiniciar el montaje, también."""
    mount(SERVO, POWER, ["p_post"])
    ask("p2500", 0.5)
    words, now = ask("R", 0.9)
    assert "adios" in words and "listo" in words and now["servo"]["angle_deg"] == pytest.approx(90, abs=1.5)
    run("motion.live_control", action="reset")
    again = run("electronics.read", seconds=0.8)
    assert "listo" in again["components"]["esp"]["serial"] and "fault" not in again


def test_ultrasonic_and_its_five_volts(mount, ask, add):
    """Mide la pared, y avisa de que ECHO da 5 V a un pin que aguanta 3,3."""
    add("p_wall", Box(10, 3000, 3000), pos=(13.6 + 800 + 5, 0, 1500))
    r = 0.70710678
    warnings, _ = mount({"s": {"type": "hc_sr04", "pose": {"position": (0, 0, 1500), "quat": (0, r, 0, r)}}},
                        [("esp.VIN", "s.VCC"), ("esp.GND", "s.GND"), ("esp.GPIO5", "s.TRIG"), ("esp.GPIO19", "s.ECHO")], ["p_wall"], gravity=False)
    words, _ = ask("u")
    print(words)
    assert int(words[1]) / 58.2 * 10 == pytest.approx(800, rel=0.015) and warnings == ["over_voltage"]


@pytest.mark.parametrize(("kind", "wires", "letter", "check"), [
    ("dht22", [("esp.3V3", "s.VCC"), ("esp.GPIO23", "s.DATA")], "c", lambda w, s: w[1] == "1" and int(w[2]) / 10 == pytest.approx(25, abs=3)),
    ("imu_mpu6050", [("esp.3V3", "s.VCC"), ("esp.GPIO21", "s.SDA"), ("esp.GPIO22", "s.SCL")], "m", lambda w, s: int(w[1]) == pytest.approx(16384, rel=0.05)),
])
def test_sensors(mount, ask, add, kind, wires, letter, check):
    add("p_base", Box(50, 50, 5))
    warnings, _ = mount({"s": {"type": kind, "pose": {"position": (0, 0, 200)}}}, [*wires, ("esp.GND", "s.GND")], ["p_base"], gravity=kind.startswith("imu"))
    words, out = ask(letter)
    print(words, out["s"])
    assert warnings == [] and check(words, out["s"])


def test_switch_uses_the_inner_resistor(mount, ask, add, run):
    add("p_base", Box(50, 50, 5))
    mount({"s": {"type": "limit_switch", "pose": {"position": (0, 0, 200)}}}, [("esp.GND", "s.COM"), ("esp.GPIO4", "s.NC")], ["p_base"], gravity=False)
    assert ask("b")[0] == ["apretado"]  # NC está cerrado mientras nadie lo toca
    run("electronics.apply", remove=["w0"])
    assert ask("b")[0] == ["suelto"]


def test_lidar_by_the_second_port(mount, ask, add):
    """230 400 bits por segundo en Serial1, con los pines que diga el programa. El Serial2 de este chip no llega a oír en el emulador, y se avisa."""
    add("p_box", Box(20, 400, 400), pos=(500, 0, 200))
    mount({"s": {"type": "lidar_d500", "pose": {"position": (0, 0, 200)}}}, [("esp.VIN", "s.VCC"), ("esp.GND", "s.GND"), ("esp.GPIO16", "s.TX")], ["p_box"], gravity=False)
    words, out = ask("s", 0.5)
    print(words, out["s"].get("lost"))
    assert int(words[1]) > 5000 and int(words[2]) == pytest.approx(int(words[1]) / 47, rel=0.05)


def test_loose_parts_share_the_circuit(mount, ask, add):
    """Con piezas sueltas: 3,3 V en la salida, un divisor medido en milivoltios, y un PWM filtrado que vuelve al chip."""
    add("p_base", Box(50, 50, 5))
    parts = {"r": {"type": "resistor", "props": {"resistance": 220}}, "led": {"type": "led"}, "r1": {"type": "resistor", "props": {"resistance": 10000}}, "r2": {"type": "resistor", "props": {"resistance": 10000}},
             "rf": {"type": "resistor", "props": {"resistance": 1000}}, "rx": {"type": "resistor", "props": {"resistance": 1000}}, "cf": {"type": "capacitor", "props": {"capacitance": 1e-5}}}
    wires = [("esp.GPIO26", "r.1"), ("r.2", "led.A"), ("led.K", "esp.GND"), ("esp.3V3", "r1.1"), ("r1.2", "r2.1"), ("r2.2", "esp.GND"), ("r1.2", "esp.GPIO34"),
             ("esp.GPIO25", "rf.1"), ("rf.2", "cf.1"), ("cf.2", "esp.GND"), ("rf.2", "esp.GPIO35"), ("esp.GPIO25", "rx.1"), ("rx.2", "esp.GPIO27")]
    _, out = mount(parts, wires, ["p_base"])
    assert out["components"]["led"]["light"] == 0
    _, now = ask("l1")
    print(now["led"])
    assert 3.5 < now["led"]["current_mA"] < 7  # (3,3 − 2) / 245
    ask("v64", 0.3)
    words, _ = ask("a")
    print(words)
    assert int(words[0]) == pytest.approx(1650, abs=40) and int(words[1]) == pytest.approx(3300 * 64 / 255, abs=60)
    ask("f")
    words, _ = ask("f", 0.1)
    print(words)
    assert int(words[0]) > 50  # 1000 Hz contados por interrupción, a través del circuito


def test_wifi_page_moves_the_servo(mount, run, arm):
    """El programa se une a la red inventada y sirve su página. Se le pide desde aquí y con un navegador, y no puede salir fuera."""
    _, out = mount(SERVO, POWER, ["p_post"], 4, "esp32_web")
    wifi = out["components"]["esp"]["wifi"]
    assert "Conectada: 192.168.4." in out["components"]["esp"]["serial"] and wifi["network"] == "Agent3D" and wifi["url"].startswith("http://127.0.0.1:")
    assert "Servo a 90 grados" in run("firmware.send", component="esp", http="/")["body"]
    assert run("firmware.send", component="esp", http="GET /servo?a=30") == {"status": 303, "body": "", "location": "/"}
    out = run("electronics.read", seconds=0.6)["components"]
    assert out["servo"]["angle_deg"] == pytest.approx(30, abs=1.5)
    page = httpx.get(wifi["url"] + "luz?on=1", follow_redirects=True, timeout=30)
    assert page.status_code == 200 and "Servo a 30 grados" in page.text and "connect-src 'self'" in page.headers["content-security-policy"]
    assert run("electronics.read")["components"]["esp"]["pins"]["GPIO2"] == "high"
    assert httpx.get(wifi["url"], headers={"Host": "otra.example"}, timeout=10).status_code == 403
    assert run("firmware.send", component="esp", http="/fuera")["body"] == "no sale"
    assert run("electronics.read", seconds=0.1)["components"]["esp"]["wifi"]["refused"] == ["192.0.2.1:80"]


def test_bluetooth_reads_and_writes(mount, run, arm):
    """Se anuncia; desde aquí se ve qué ofrece, se lee su ángulo y se le escribe otro, que mueve el brazo."""
    _, out = mount(SERVO, POWER, ["p_post"], 1, "esp32_ble")
    assert out["components"]["esp"]["bluetooth"] == "Agent3D-servo"
    angle = "a3d00002-0000-4000-8000-000000000001"
    ask = lambda text: run("firmware.send", component="esp", ble=text)  # noqa: E731
    assert {"uuid": angle, "can": ["read", "write"]} in ask("")["values"]
    assert ask(angle) == {"value": "5a"}
    assert ask(f"{angle} 1e") == {"written": "1e"} and ask(angle) == {"value": "1e"}
    out = run("electronics.read", seconds=0.6)["components"]
    assert out["servo"]["angle_deg"] == pytest.approx(30, abs=1.5) and "Angulo 30" in out["esp"]["serial"]


def test_warnings_of_its_pins(run):
    """GPIO34 no puede mandar, y una salida analógica necesita un pin que mida."""
    kit = {**BOARD, "servo": {"type": "servo_sg90"}, "l": {"type": "light_ldr"}}
    out = run("electronics.apply", components=kit, wires={"a": {"from": "esp.VIN", "to": "servo.VCC"}, "b": {"from": "esp.GND", "to": "servo.GND"}, "c": {"from": "esp.GPIO34", "to": "servo.SIG"},
                                                          "d": {"from": "esp.VIN", "to": "l.VCC"}, "e": {"from": "esp.GND2", "to": "l.GND"}, "f": {"from": "esp.GPIO18", "to": "l.AO"}})
    assert {"input_only", "not_analog", "over_voltage"} <= {w["code"] for w in out["warnings"]}


def test_warns_about_the_deaf_port(run):
    lidar = {"s": {"type": "lidar_d500"}}
    wires = {"v": {"from": "esp.VIN", "to": "s.VCC"}, "g": {"from": "esp.GND", "to": "s.GND"}, "t": {"from": "esp.GPIO16", "to": "s.TX"}}
    codes = lambda n: [w["code"] for w in run("electronics.apply", components={**BOARD, **lidar}, wires=wires, programs={"esp": {"files": {"main.ino": f"void setup() {{ Serial{n}.begin(230400, SERIAL_8N1, 16, 17); }} void loop() {{}}"}}})["warnings"]]  # noqa: E731
    assert codes(2) == ["deaf_serial"] and codes(1) == []


def test_vin_gives_and_takes(run):
    """Con el USB, VIN da 5 V; si unas pilas le dan a él, no es un cortocircuito."""
    out = run("electronics.apply", components={**BOARD, "b": {"type": "battery_aa_4"}}, wires={"a": {"from": "b.POS", "to": "esp.VIN"}, "g": {"from": "b.NEG", "to": "esp.GND"}})
    assert "short" not in {w["code"] for w in out["warnings"]}


def test_which_ones_run():
    assert all(runs(f"esp32:esp32:{x}") for x in ("esp32", "esp32doit-devkit-v1", "esp32cam", "esp32s3", "esp32c3", "esp32p4"))
    assert not any(runs(x) for x in ("esp32:esp32:esp32p4_core_board", "esp32:esp32:esp32c6", "esp32:esp32:esp32s2", "arduino:renesas_uno:unor4wifi"))


@pytest.mark.parametrize(("kind", "signal"), [("esp32_devkit_v1", "GPIO18"), ("esp32_s3_devkitc", "GPIO18"), ("esp32_c3_supermini", "GPIO7"), ("esp32_p4_wifi6", "GPIO20")])
def test_compiles_and_runs_in_every_chip(emulator, rt, run, job, arm, kind, signal):
    """De C++ a mover el brazo, con el compilador de verdad. Sin él se salta."""
    if arduino.find(rt.home, arduino.ESPRESSIF) is None or not tools.installed():
        pytest.skip("falta el soporte de ESP32 en arduino-cli o su emulador")
    wires = {"v": {"from": "b.POS", "to": "servo.VCC"}, "n": {"from": "b.NEG", "to": "servo.GND"}, "g": {"from": "esp.GND", "to": "servo.GND"}, "s": {"from": f"esp.{signal}", "to": "servo.SIG"}}
    run("electronics.apply", components={"esp": {"type": kind}, "b": {"type": "battery_aa_4"}, **SERVO}, wires=wires, programs={"esp": {"files": CODE}})
    info = rt.jobs.wait(run("firmware.compile", component="esp").id, 600)
    assert info.status == "done" and info.result["ok"], info
    job("electronics.start", anchors=["p_post"])
    run("electronics.read", seconds=0.8)
    run("firmware.send", component="esp", text="p2000")
    out = run("electronics.read", seconds=0.6)
    assert "fault" not in out and out["components"]["servo"]["angle_deg"] == pytest.approx(135, abs=1.5), (out.get("fault"), out["components"]["servo"], out["components"]["esp"]["serial"])
