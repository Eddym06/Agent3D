"""Compilar de verdad con arduino-cli. Sin él, estas pruebas se saltan; en el CI de Windows son obligatorias."""

from __future__ import annotations

import os

import pytest

from agent3d.core import downloads
from agent3d.core.errors import A3DError
from agent3d.core.runtime import REPO
from agent3d.plugins.firmware import arduino, build, tools

EXAMPLE = REPO / "examples" / "electronica-servo"
LCD = """#include <Servo.h>
#include <LiquidCrystal_I2C.h>
LiquidCrystal_I2C lcd(0x27, 16, 2);
Servo s;
void setup() {
  lcd.init(); lcd.backlight(); lcd.print("Hola");
  lcd.setCursor(0, 1); lcd.print("Agent3D");
  s.attach(9, 500, 2500); s.writeMicroseconds(1500);
}
void loop() {}
"""


@pytest.fixture
def board(rt, run):
    """Un Uno con el programa que se diga. `compile_` devuelve el resultado."""

    def go(**files):
        run("electronics.apply", components={"uno": {"type": "arduino_uno"}, "lcd": {"type": "lcd1602_i2c"}, "servo": {"type": "servo_sg90"}}, wires={
            "a": {"from": "uno.5V", "to": "lcd.VCC"}, "b": {"from": "uno.GND", "to": "lcd.GND"}, "c": {"from": "uno.A4", "to": "lcd.SDA"},
            "d": {"from": "uno.A5", "to": "lcd.SCL"}, "e": {"from": "uno.5V", "to": "servo.VCC"}, "f": {"from": "uno.GND", "to": "servo.GND"},
            "g": {"from": "uno.D9", "to": "servo.SIG"}})
        run("firmware.set_program", component="uno", files={k.replace("_", "."): v for k, v in files.items()})
        info = rt.jobs.wait(run("firmware.compile", component="uno").id, 600)
        assert info.status == "done", info.error
        return info.result

    return go


@pytest.fixture
def compiler(rt):
    """El arduino-cli que haya. En el CI de Windows se instala antes con el mismo comando que usa la interfaz."""
    if arduino.find(rt.home) is None:
        if os.environ.get("AGENT3D_NEED_COMPILER"):
            pytest.fail("falta arduino-cli")
        pytest.skip("falta arduino-cli")


def test_program_with_libraries_runs(compiler, board, rt, run):
    out = board(main_ino=LCD)
    print("\nCompilado:", out)
    assert out["ok"] and 0 < out["size"]["flash"] < out["size"]["flash_max"] and "hex" not in out
    info = rt.jobs.wait(run("electronics.start").id, 200)
    assert info.status == "done", info.error
    seen = run("electronics.read", seconds=1.5)
    run("motion.live_control", action="stop")
    assert seen["components"]["lcd"]["lines"] == ["Hola", "Agent3D"]
    assert seen["components"]["servo"]["angle_deg"] == pytest.approx(90, abs=1)


def test_error_points_at_the_line(compiler, board, rt, run):
    out = board(main_ino="void setup() {\n  int a = 1  // uno\n  pinMode(13, OUTPUT);\n}\nvoid loop() { abrir(); }\n")
    print("\nErrores:", out["errors"])
    assert not out["ok"]
    first = out["errors"][0]
    assert (first["file"], first["line"], first["column"]) == ("main.ino", 2, 12) and first["hint"] == "Falta un punto y coma al final de la línea 2."
    assert any(e["line"] == 5 and "«abrir» no existe" in e["hint"] for e in out["errors"])
    info = rt.jobs.wait(run("electronics.start").id, 60)
    assert info.error["code"] == "compile_failed" and "main.ino, línea 2" in info.error["message"]


def test_error_in_a_second_file_and_missing_library(compiler, board):
    out = board(main_ino='#include "mio.h"\nvoid setup() {}\nvoid loop() {}\n', mio_h="int x = ;\n")
    assert (out["errors"][0]["file"], out["errors"][0]["line"]) == ("mio.h", 1)
    out = board(main_ino="#include <NoExiste.h>\nvoid setup() {}\nvoid loop() {}\n", mio_h=None)
    assert out["errors"][0]["line"] == 1 and "NoExiste.h" in out["errors"][0]["hint"]


def test_missing_setup_has_no_line_but_explains(compiler, board):
    out = board(main_ino="void loop() {}\n")
    assert not out["ok"] and "setup()" in out["errors"][0]["hint"]


def test_example_compiles(compiler, board):
    out = board(main_ino=(EXAMPLE / "main.ino").read_text("utf-8"), pantalla_h=(EXAMPLE / "pantalla.h").read_text("utf-8"))
    assert out["ok"] and not out["warnings"], out


# --- Sin compilador ---


@pytest.fixture
def nothing(monkeypatch):
    monkeypatch.setattr(arduino, "candidates", lambda home: [])


def test_without_compiler_it_says_what_it_would_download(nothing, rt, run):
    out = run("firmware.tools")
    assert not out["available"] and out["download"]["version"] == "1.6.1" and out["download"]["license"] == "GPL-3.0"
    run("electronics.apply", components={"uno": {"type": "arduino_uno"}}, programs={"uno": {"files": {"main.ino": "void setup() {}\nvoid loop() {}\n"}}})
    info = rt.jobs.wait(run("firmware.compile").id, 30)
    assert info.error["code"] == "compiler_missing" and "permiso" in info.error["hint"]


def test_the_ai_must_ask_before_downloading(rt):
    res = rt.bus.execute("firmware.install_tools", {}, actor="agent")
    assert not res.ok and res.error["code"] == "confirmation_required" and "MB" in res.error["message"]


def test_bad_download_is_discarded(rt, monkeypatch):
    class Reply:
        status_code = 200

        def __enter__(self):
            return self

        def __exit__(self, *_):
            return False

        def raise_for_status(self):
            pass

        def iter_bytes(self, _):
            yield b"otra cosa"

    monkeypatch.setattr(downloads.httpx, "stream", lambda *a, **k: Reply())
    monkeypatch.setattr(downloads, "TRIES", 1)
    monkeypatch.setitem(arduino._package(), "size", len(b"otra cosa"))
    monkeypatch.setattr(arduino, "candidates", lambda home: [])
    info = rt.jobs.wait(rt.bus.execute("firmware.install_tools", {}).job.id, 30)
    assert info.error["code"] == "checksum" and not (arduino.folder(rt.home) / arduino._EXE).exists()


def test_edit_program_files(rt, run):
    run("electronics.apply", components={"uno": {"type": "arduino_uno"}})
    run("firmware.set_program", component="uno", files={"main.ino": "a\r\nb\n", "x.h": "1\n"})
    assert run("firmware.set_program", component="uno", files={"x.h": None})["files"] == {"main.ino": 2}
    assert not rt.bus.execute("firmware.set_program", {"component": "uno", "files": {"C:\\x.ino": ""}}).ok
    assert rt.bus.execute("firmware.set_program", {"component": "nada", "files": {}}).error["code"] == "component_not_found"


def test_source_changes_make_a_build_stale():
    from agent3d.plugins.electronics.schema import Program

    a, b = Program(files={"main.ino": "1"}), Program(files={"main.ino": "2"})
    raw = {build.key("uno"): b'{"source": "%s", "ok": true}' % build.source_of(a).encode()}
    assert build.stored(raw, "uno", a) and build.stored(raw, "uno", b) is None and build.stored({}, "uno", a) is None


def test_locks_are_complete():
    for p in arduino.LOCK["platforms"].values():
        assert len(p["sha256"]) == 64 and p["size"] > 1e6
    assert tools.LOCK["version"]


def test_the_only_board_needs_no_name():
    from agent3d.plugins.firmware import _which

    assert _which("", ["mcu"]) == "mcu" and _which("otra", ["mcu"]) == "otra" and _which("", []) == "uno"
    with pytest.raises(A3DError) as e:
        _which("", ["b", "a"])
    assert "a, b" in e.value.hint
