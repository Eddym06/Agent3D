"""Prueba E-0: el mismo programa en un Uno y en un ESP32 emulados, en el sistema donde corran las pruebas."""

from __future__ import annotations

import gzip
import json
import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from agent3d.core.errors import A3DError
from agent3d.core.runtime import REPO
from agent3d.plugins.firmware import tools

HERE = Path(__file__).parent
HOST = Path(tools.__file__).with_name("host")
MODULES = REPO / "frontend" / "node_modules"
US_PER_DEGREE = 1000 / 90

# Obtenidas en Linux. Si en Windows sale otra, el programa no corre igual.
FINGERPRINT = {
    "uno": "499ece97022a03e9d991e0d6f3d52da9f3c43ea8bc58ddf7bdbf14619e9c2f96",
    "esp32": "36bb1781def516ba13752b85eb73b4b983b543cf553967cb862947f118c6aa40",
}


def need(ok: bool, reason: str) -> None:
    if ok:
        return
    if os.environ.get("AGENT3D_NEED_EMULATORS"):
        pytest.fail(reason)
    pytest.skip(reason)


def node(script: Path, *args: str, read: list[Path]) -> subprocess.CompletedProcess[str]:
    """Como correrá de verdad: sin escribir, sin lanzar procesos y leyendo solo lo que se nombra."""
    exe = shutil.which("node")
    need(exe is not None, "falta Node.js")
    allowed = [f"--allow-fs-read={p}" for p in (HOST, REPO / "frontend" / "package.json", MODULES, MODULES.resolve(), *read)]
    return subprocess.run([exe, "--permission", *allowed, str(script), *args], capture_output=True, text=True, encoding="utf-8", timeout=120)


def probe(board: str, program: Path, **options: object) -> dict:
    args, read = ["--board", board, "--program", str(program)], [program]
    if board == "uno":
        need((MODULES / "avr8js").exists(), "falta avr8js: ejecuta `pnpm install` en frontend")
    else:
        need(tools.installed(), "falta esp-emu: ejecuta `python -m agent3d.plugins.firmware.tools`")
        args += ["--emulator", str(tools.folder())]
        read.append(tools.folder())
    for key, value in options.items():
        args += [f"--{key.replace('_', '-')}", str(value)]
    done = node(HOST / "probe.mjs", *args, read=read)
    assert done.returncode == 0, done.stderr
    result = json.loads(done.stdout)
    print({k: result[k] for k in ("board", "platform", "node", "load_ms", "slice_ms", "speed", "speed_busy", "slice_wall_ms", "pulses")})
    return result


@pytest.fixture
def program(tmp_path: Path):
    def _program(board: str) -> Path:
        if board == "uno":
            return HERE / "prueba_e0.uno.hex"
        path = tmp_path / "prueba.bin"
        path.write_bytes(gzip.decompress((HERE / "prueba_e0.esp32.bin.gz").read_bytes()))
        return path

    return _program


def check(result: dict, analog: range) -> None:
    widths = [(float(w), n) for w, n in result["pulses"].items()]
    for nominal in (1000, 1500, 2000):
        assert sum(n for w, n in widths if abs(w - nominal) < US_PER_DEGREE / 2) >= 5, f"faltan pulsos de {nominal} µs"
    # El primer pulso del ESP32 sale cortado porque el canal arranca a mitad de periodo. Ninguno más.
    assert sum(n for w, n in widths if min(abs(w - x) for x in (1000, 1500, 2000)) > US_PER_DEGREE / 2) <= 1
    assert result["period_us"] == pytest.approx(20_000, rel=0.002)
    assert result["screen"] == "Hola"
    said = dict(re.findall(r"^(\w+) (\d+)\r?$", result["serial"], re.M))
    assert (said["pantalla"], said["ausente"], said["sensor"], said["boton"], said["fin"]) == ("0", "2", str(0x1980), "0", "1000")
    assert int(said["analogico"]) in analog


@pytest.mark.parametrize(("board", "analog"), [("uno", range(335, 340)), ("esp32", range(1700, 2100))])
def test_runs_the_same_everywhere(program, board, analog):
    result = probe(board, program(board))
    check(result, analog)
    assert result["fingerprint"] == FINGERPRINT[board]


def test_slices_and_pauses_do_not_change_the_run(program):
    for options in ({"slice_ms": 1}, {"slice_ms": 20}, {"pause_ms": 500}):
        assert probe("uno", program("uno"), **options)["fingerprint"] == FINGERPRINT["uno"], options


def test_esp32_pause_does_not_advance_its_clock(program):
    assert probe("esp32", program("esp32"), pause_ms=500)["fingerprint"] == FINGERPRINT["esp32"]


def test_freshly_compiled_program():
    """El CI compila el mismo programa con arduino-cli en Windows y lo pasa por aquí."""
    path = os.environ.get("AGENT3D_UNO_HEX")
    if not path:
        pytest.skip("AGENT3D_UNO_HEX no está definido")
    check(probe("uno", Path(path)), range(335, 340))


def test_endless_loop_returns_control(tmp_path):
    hexfile = tmp_path / "bucle.hex"
    hexfile.write_text(":02000000FFCF30\n:00000001FF\n")  # rjmp a sí mismo
    assert probe("uno", hexfile, seconds=1)["emulated_s"] == pytest.approx(1, abs=1e-6)


def test_damaged_program_is_refused(tmp_path):
    hexfile = tmp_path / "malo.hex"
    hexfile.write_text(":02000000FFCF31\n:00000001FF\n")
    done = node(HOST / "probe.mjs", "--board", "uno", "--program", str(hexfile), read=[hexfile])
    assert done.returncode != 0


def test_host_process_cannot_touch_the_computer(tmp_path):
    secret, script = tmp_path / "secreto.txt", tmp_path / "intento.mjs"
    secret.write_text("no")
    script.write_text(
        'import fs from "node:fs"; import { spawnSync } from "node:child_process";\n'
        f"const file = {json.dumps(str(secret))};\n"
        "const tries = [() => fs.readFileSync(file), () => fs.writeFileSync(file, 'x'), () => { const r = spawnSync('node', ['-v']); if (r.error) throw r.error; }];\n"
        "console.log(JSON.stringify(tries.map((t) => { try { t(); return 'pasó'; } catch (e) { return e.code; } })));\n", "utf-8")
    assert json.loads(node(script, read=[script]).stdout) == ["ERR_ACCESS_DENIED"] * 3


def test_download_is_verified(tmp_path):
    with pytest.raises(A3DError):
        tools.unpack(b"otra cosa", tmp_path / "esp-emu")
    assert not (tmp_path / "esp-emu").exists()
