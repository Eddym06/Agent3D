"""La Arduino Mega 2560: tabla de pines contra la ficha y el núcleo, los cuatro series y los programas de prueba.

Los programas de `mega/` se compilan con arduino-cli y se corren con Node y avr8js cuando están en el equipo.
Si falta alguno, la prueba lo dice y se salta; en el CI con `AGENT3D_NEED_COMPILER` o `AGENT3D_NEED_EMULATORS`, falla.
"""

from __future__ import annotations

import base64
import json
import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from agent3d.core.runtime import REPO
from agent3d.plugins.electronics.net import RUNS, SERIAL_RX
from agent3d.plugins.electronics.schema import catalog, load
from agent3d.plugins.firmware import arduino, build, tools

HERE = Path(__file__).parent
HOST = Path(tools.__file__).with_name("host")
MEGA = HERE / "mega"
MODULES = REPO / "frontend" / "node_modules"
PINS = json.loads((HOST / "mega_pins.json").read_text("utf-8"))
DIGITAL = [f"D{i}" for i in range(54)]
ANALOG = [f"A{i}" for i in range(16)]
US_PER_DEGREE = 1000 / 90


def core_pins() -> Path | None:
    """La copia local del núcleo arduino:avr, si está instalada en este equipo."""
    roots: list[Path] = []
    if raw := os.environ.get("ARDUINO_AVR_CORE"):
        roots.append(Path(raw))
    for var, sub in (("LOCALAPPDATA", "Arduino15"), ("HOME", ".arduino15"), ("HOME", "AppData/Local/Arduino15")):
        if raw := os.environ.get(var):
            roots.append(Path(raw) / sub / "packages/arduino/hardware/avr")
    for root in roots:
        if root.is_file():
            return root
        if not root.exists():
            continue
        for pattern in ("*/variants/mega/pins_arduino.h", "variants/mega/pins_arduino.h"):
            hits = sorted(root.glob(pattern))
            if hits:
                return hits[-1]
    return None


def test_pin_table_matches_the_board_and_the_ficha():
    assert list(PINS) == DIGITAL + ANALOG
    ficha = catalog()["arduino_mega"]
    gpio = {k for k, v in ficha["pins"].items() if v["role"] == "gpio"} - {"SDA", "SCL"}
    assert set(PINS) == gpio
    assert PINS["D0"] == {"port": "E", "bit": 0, "timer": None, "uart": "USART0_RX"}
    assert PINS["D2"]["port"] == "E" and PINS["D2"]["bit"] == 4 and PINS["D2"]["timer"] == "TIMER3B"
    assert PINS["D13"]["port"] == "B" and PINS["D13"]["bit"] == 7 and PINS["D13"]["timer"] == "TIMER0A"
    assert PINS["D46"] == {"port": "L", "bit": 3, "timer": "TIMER5A", "pwm": True}
    assert PINS["A0"] == {"port": "F", "bit": 0, "timer": None, "adc": 0}
    assert PINS["A15"] == {"port": "K", "bit": 7, "timer": None, "adc": 15}
    assert PINS["D19"]["uart"] == "USART1_RX" and PINS["D18"]["uart"] == "USART1_TX"
    assert PINS["D17"]["uart"] == "USART2_RX" and PINS["D16"]["uart"] == "USART2_TX"
    assert PINS["D15"]["uart"] == "USART3_RX" and PINS["D14"]["uart"] == "USART3_TX"


def test_pin_table_matches_the_arduino_core():
    path = core_pins()
    if path is None:
        pytest.skip("no está el núcleo arduino:avr en este equipo")
    text = path.read_text("utf-8", errors="replace")

    def array(name: str) -> list[str]:
        body = re.search(rf"const uint8_t PROGMEM {name}\[\]\s*=\s*\{{(.*?)\}};", text, re.S).group(1)
        return [x.strip() for x in re.sub(r"//.*", "", body).split(",") if x.strip()]

    ports, bits, timers = array("digital_pin_to_port_PGM"), array("digital_pin_to_bit_mask_PGM"), array("digital_pin_to_timer_PGM")
    assert len(ports) == len(bits) == len(timers) == 70
    names = DIGITAL + ANALOG
    for i, name in enumerate(names):
        pin = PINS[name]
        assert pin["port"] == ports[i][-1], name
        assert pin["bit"] == int(re.search(r"_BV\(\s*(\d+)\s*\)", bits[i]).group(1)), name
        timer = None if timers[i] == "NOT_ON_TIMER" else timers[i]
        assert pin["timer"] == timer, name
        assert pin.get("pwm", False) is (timer is not None), name


def test_mega_runs_and_has_four_serial_receivers():
    assert "arduino:avr:mega" in RUNS
    assert SERIAL_RX["arduino:avr:mega"] == ("D0", "D19", "D17", "D15")


def test_lidar_can_use_serial1_serial2_and_serial3(run):
    def warnings(pin: str) -> list[str]:
        out = run("electronics.apply", replace=True, components={"mega": {"type": "arduino_mega"}, "lidar": {"type": "lidar_d500"}}, wires={
            "v": {"from": "mega.5V", "to": "lidar.VCC"}, "g": {"from": "mega.GND", "to": "lidar.GND"},
            "t": {"from": f"mega.{pin}", "to": "lidar.TX"}})
        return [w["code"] for w in out["warnings"]]

    for pin in ("D0", "D19", "D17", "D15"):
        assert "needs_uart" not in warnings(pin), pin
    assert "needs_uart" in warnings("D8")


# --- Compilar con arduino-cli y correr con Node, cuando se puede ---


def need_emulator(ok: bool, reason: str) -> None:
    if ok:
        return
    if os.environ.get("AGENT3D_NEED_EMULATORS"):
        pytest.fail(reason)
    pytest.skip(reason)


@pytest.fixture
def compiler(rt):
    if arduino.find(rt.home) is None:
        if os.environ.get("AGENT3D_NEED_COMPILER"):
            pytest.fail("falta arduino-cli")
        pytest.skip("falta arduino-cli")
    return True


def build_sketch(rt, run, path: Path, extra: dict[str, str] | None = None) -> dict:
    files = {"main.ino": path.read_text("utf-8")}
    files.update(extra or {})
    run("electronics.apply", replace=True, components={"mega": {"type": "arduino_mega"}}, programs={"mega": {"files": files}})
    info = rt.jobs.wait(run("firmware.compile", component="mega").id, 600)
    assert info.status == "done", info.error
    return info.result


def node_probe(tmp_path: Path, hex_bytes: bytes, **options: object) -> dict:
    exe = shutil.which("node")
    need_emulator(exe is not None, "falta Node.js")
    need_emulator((MODULES / "avr8js").exists(), "falta avr8js: ejecuta `pnpm install` en frontend")
    program = tmp_path / "mega.hex"
    program.write_bytes(hex_bytes)
    args = ["--board", "mega", "--program", str(program)]
    for key, value in options.items():
        args += [f"--{key.replace('_', '-')}", str(value)]
    allowed = [f"--allow-fs-read={p}" for p in (HOST, REPO / "frontend" / "package.json", MODULES, MODULES.resolve(), program)]
    done = subprocess.run([exe, "--permission", *allowed, str(HOST / "probe.mjs"), *args], capture_output=True, text=True, encoding="utf-8", timeout=120)
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)


@pytest.mark.parametrize("name", sorted(p.name for p in MEGA.glob("*.ino")))
def test_mega_sketches_compile(compiler, rt, run, name):
    out = build_sketch(rt, run, MEGA / name)
    assert out["ok"], out["errors"]
    assert 0 < out["size"]["flash"] < out["size"]["flash_max"] and out["size"]["flash_max"] > 200_000


def test_mega_serie_sketch_runs(compiler, rt, run, tmp_path):
    out = build_sketch(rt, run, MEGA / "mega_serie.ino")
    assert out["ok"], out["errors"]
    program = load(rt.project.document).programs["mega"]
    report = build.stored(rt.project.results, "mega", program)
    result = node_probe(tmp_path, base64.b64decode(report["hex"]), seconds=0.3)
    assert result["serial"] == "serie0\r\nlisto\r\n"  # Al monitor USB solo llega Serial
    assert result["uarts"] == ["serie1\r\n", "serie2\r\n", "serie3\r\n"]


def test_mega_timers_sketch_runs(compiler, rt, run, tmp_path):
    out = build_sketch(rt, run, MEGA / "mega_timers.ino")
    assert out["ok"], out["errors"]
    program = load(rt.project.document).programs["mega"]
    report = build.stored(rt.project.results, "mega", program)
    result = node_probe(tmp_path, base64.b64decode(report["hex"]), seconds=2)
    widths = [(float(w), n) for w, n in result["pulses"].items()]
    for nominal in (1000, 1500, 2000):
        assert sum(n for w, n in widths if abs(w - nominal) < US_PER_DEGREE / 2) >= 5, f"faltan pulsos de {nominal} µs"
    assert result["period_us"] == pytest.approx(20_000, rel=0.005)
    assert re.search(r"fin (999|1000|1001)\b", result["serial"]) and "pulsos 0" in result["serial"] and "listo" in result["serial"], result["serial"]


def test_mega_pines_and_memoria_sketches_run(compiler, rt, run, tmp_path):
    for name, expected in (
        ("mega_pines.ino", ["pines ok", "puertoL 5A", "adc 337 0 0", "lcd 0", "ausente 2", "sensor 6528", "spi 0", "listo"]),
        ("mega_memoria.ino", ["rampz 2", "eind 1", "pgm 496", "suma 1234", "listo"]),
    ):
        out = build_sketch(rt, run, MEGA / name)
        assert out["ok"], out["errors"]
        program = load(rt.project.document).programs["mega"]
        report = build.stored(rt.project.results, "mega", program)
        result = node_probe(tmp_path, base64.b64decode(report["hex"]), seconds=0.8)
        for text in expected:
            assert text in result["serial"], (name, text, result["serial"])
