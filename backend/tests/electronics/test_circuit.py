"""Montar el circuito por comando, avisos de conexión y la memoria de la pantalla. No hace falta emulador."""

from __future__ import annotations

import pytest

from agent3d.plugins.electronics.parts import Lcd, Servo
from agent3d.plugins.electronics.schema import KEY, catalog


def codes(out):
    return [w["code"] for w in out["warnings"]]


def test_whole_circuit_in_one_step(arm, run, rt, circuit, files):
    out = run("electronics.apply", **circuit, programs={"uno": {"files": files}})
    assert out == {"components": ["uno", "servo", "lcd"], "wires": 7, "warnings": [], "programs": {"uno": "sin compilar"}}
    data = rt.project.document.ext[KEY]
    assert data["version"] == 1 and data["source"] == "manual"
    assert data["wires"]["s1"] == {"from": "uno.D9", "to": "servo.SIG", "color": "orange", "kind": "", "cable": None}
    assert data["wires"]["v1"]["color"] == "red" and data["wires"]["g1"]["color"] == "black"
    spots = [data["components"][c]["pose"]["position"] for c in ("uno", "servo", "lcd")]
    assert all(p[1] < -40 for p in spots) and spots[0][0] < spots[1][0] < spots[2][0]  # Delante del conjunto y sin pisarse
    run("project.undo")
    assert KEY not in rt.project.document.ext


def test_what_it_saves_can_be_applied_again(arm, run, rt, circuit):
    """Un importador puede mandar el circuito entero tal como se guarda."""
    run("electronics.apply", **circuit)
    saved = rt.project.document.ext[KEY]
    run("electronics.apply", components=saved["components"], wires=saved["wires"], replace=True)
    assert rt.project.document.ext[KEY] == saved


def test_change_and_remove(arm, run, rt, circuit, files):
    run("electronics.apply", **circuit, programs={"uno": {"files": files}})
    run("electronics.apply", components={"servo": {"props": {"pulse_min": 600}}})
    servo = rt.project.document.ext[KEY]["components"]["servo"]
    assert servo["props"] == {"pulse_min": 600} and servo["drives"]["joint"] == "j_arm"
    out = run("electronics.apply", remove=["uno"])
    assert out["components"] == ["servo", "lcd"] and out["wires"] == 0 and not rt.project.document.ext[KEY]["programs"]
    run("electronics.apply", remove=["servo", "lcd"])
    assert KEY not in rt.project.document.ext


@pytest.mark.parametrize(("change", "code"), [
    ({"remove": ["v1"]}, "no_power"),
    ({"remove": ["g1"]}, "no_ground"),
    ({"remove": ["s1"]}, "no_signal"),
    ({"remove": ["sda"]}, "no_bus"),
    ({"remove": ["v1"], "wires": {"v": {"from": "uno.3V3", "to": "servo.VCC"}}}, "voltage"),
    ({"remove": ["v1"], "wires": {"v": {"from": "uno.D5", "to": "servo.VCC"}}}, "no_power"),
    ({"wires": {"x": {"from": "uno.5V", "to": "uno.GND"}}}, "short"),
    ({"wires": {"x": {"from": "uno.5V", "to": "uno.3V3"}}}, "short"),
    ({"remove": ["sda", "scl"], "wires": {"a": {"from": "uno.A5", "to": "lcd.SDA"}, "b": {"from": "uno.A4", "to": "lcd.SCL"}}}, "no_bus"),
    ({"components": {"otro": {"type": "servo_sg90", "drives": {"joint": "j_arm"}}}}, "joint_shared"),
    ({"components": {"dos": {"type": "lcd1602_i2c"}}, "wires": {"a": {"from": "uno.5V", "to": "dos.VCC"}, "b": {"from": "uno.GND", "to": "dos.GND"},
      "c": {"from": "uno.SDA", "to": "dos.SDA"}, "d": {"from": "uno.SCL", "to": "dos.SCL"}}}, "same_address"),
])
def test_warnings(arm, run, circuit, files, change, code):
    run("electronics.apply", **circuit, programs={"uno": {"files": files}})
    out = run("electronics.apply", **change)
    assert code in codes(out), out["warnings"]
    assert all(w["text"] and w["fix"] for w in out["warnings"])


def test_deleted_joint_is_a_warning(arm, run, rt, circuit):
    run("electronics.apply", **circuit)
    rt.edit("quitar", lambda doc: doc.joints.pop("j_arm"))
    assert "joint_missing" in codes(run("electronics.get"))
    run("electronics.apply", components={"lcd": {"name": "Pantalla"}})  # Lo demás se puede seguir editando


@pytest.mark.parametrize(("params", "code"), [
    ({"components": {"x": {"type": "teletransportador"}}}, "component_type"),
    ({"components": {"x": {}}}, "params_invalid"),
    ({"components": {"x": {"type": "servo_sg90", "props": {"voltios": 9}}}}, "params_invalid"),
    ({"components": {"x": {"type": "servo_sg90", "props": {"pulse_min": 9}}}}, "params_invalid"),
    ({"components": {"x": {"type": "servo_sg90", "drives": {"joint": "j_nada"}}}}, "joint_not_found"),
    ({"components": {"x": {"type": "lcd1602_i2c", "drives": {"joint": "j_arm"}}}}, "params_invalid"),
    ({"components": {"x": {"type": "arduino_uno"}}, "wires": {"w": {"from": "x.D9", "to": "x.D99"}}}, "pin_not_found"),
    ({"wires": {"w": {"from": "y.D9", "to": "y.D8"}}}, "component_not_found"),
    ({"components": {"x": {"type": "arduino_uno"}}, "programs": {"x": {"files": {"../../fuera.ino": ""}}}}, "params_invalid"),
    ({"components": {"x": {"type": "lcd1602_i2c"}}, "programs": {"x": {"files": {"main.ino": ""}}}}, "params_invalid"),
    ({"remove": ["nada"]}, "component_not_found"),
])
def test_rejects(arm, fail, rt, params, code):
    assert fail("electronics.apply", **params)["code"] == code
    assert KEY not in rt.project.document.ext


def test_opening_and_saving_start_nothing(arm, run, rt, circuit, files, tmp_path, fail):
    run("electronics.apply", **circuit, programs={"uno": {"files": files}})
    run("project.save", path=str(rt.home / "proyectos" / "c.a3d"))
    run("project.open", path=str(rt.home / "proyectos" / "c.a3d"))
    out = run("electronics.get")
    assert not out["running"] and out["builds"] == {"uno": None} and out["programs"]["uno"]["files"] == files
    assert not [j for j in rt.jobs.list() if j.command.startswith(("electronics.", "firmware."))]
    assert fail("electronics.read")["code"] == "electronics_off"


def test_start_needs_a_circuit_and_a_program(arm, run, fail, circuit):
    assert fail("electronics.start")["code"] == "electronics_empty"
    run("electronics.apply", **circuit)
    assert fail("electronics.start")["code"] == "no_program"


def test_every_figure_says_where_it_comes_from():
    for name, spec in catalog().items():
        assert spec["figures"], name
        for f in spec["figures"]:
            assert f.get("source", "").startswith("https://") or f.get("assumed") is True, (name, f)


# --- Pantalla y servo, sueltos ---


class Wire:
    """Lo que mandaría LiquidCrystal_I2C por el cable."""

    def __init__(self, lcd):
        self.lcd, self.t = lcd, 0.0
        lcd.power(True)
        for b in (0x30, 0x30, 0x30, 0x20):
            self.half(b, 0)
        for b in (0x28, 0x0C, 0x06, 0x01):
            self.order(b)

    def half(self, high, rs):
        for byte in (high | 8 | 4 | rs, high | 8 | rs):
            self.t += 100
            self.lcd.write(self.t, byte)

    def order(self, b):
        self.half(b & 0xF0, 0), self.half(b << 4 & 0xF0, 0)

    def text(self, s):
        for b in s.encode("latin1"):
            self.half(b & 0xF0, 1), self.half(b << 4 & 0xF0, 1)


@pytest.fixture
def lcd():
    return Lcd()


def test_lcd_two_lines_and_clear(lcd):
    w = Wire(lcd)
    w.text("Temp 21")
    w.half(0xD0, 1), w.half(0xF0, 1)  # El grado del chip
    w.order(0x80 | 0x40)
    w.text("Segunda")
    assert lcd.lines() == ["Temp 21°", "Segunda"]
    w.order(0x01)
    assert lcd.lines() == ["", ""]


def test_lcd_text_past_the_edge_scrolls_into_view(lcd):
    w = Wire(lcd)
    w.text("0123456789abcdefXYZ")
    assert lcd.lines()[0] == "0123456789abcdef"
    for _ in range(3):
        w.order(0x18)
    assert lcd.lines()[0] == "3456789abcdefXYZ"


def test_lcd_own_glyph_and_backlight(lcd):
    w = Wire(lcd)
    w.order(0x40 | 8)
    w.text("\x0a\x1f\x1f\x0e\x04\x00\x00\x00")
    w.order(0x80)
    w.text("\x01")
    s = lcd.state()
    assert s["glyphs"][8:16] == [10, 31, 31, 14, 4, 0, 0, 0] and s["cells"][0][0] == 1 and s["backlight"]
    lcd.write(w.t + 1, 0)
    assert not lcd.state()["backlight"] and lcd.state()["cells"][0][0] == 1
    lcd.power(False)
    assert lcd.lines() == ["", ""] and lcd.state()["cells"] is None


def test_servo_ignores_noise_and_lets_go(lcd):
    s = Servo(catalog()["servo_sg90"]["servo"], 500, 2500)
    s.listen([(1, 0), (0, 1500), (1, 20_000), (0, 20_050)])  # Un pulso bueno y un pico
    for i in range(15):
        s.step(20_000 + i * 5000, 0.005, True, joined=False)
    assert s.goal == pytest.approx(90)
    s.step(200_000, 0.005, True, joined=False)
    assert s.goal is None and s.state()["signal"] is False


@pytest.mark.parametrize("spoil", [
    lambda d: d["components"]["servo"].update(type="desconocido"),
    lambda d: d["wires"]["s1"].update({"to": "servo.NADA"}),
    lambda d: d["wires"]["s1"].update({"to": "nadie.SIG"}),
    lambda d: d["programs"]["uno"].update(board="--otra-cosa"),
])
def test_a_damaged_file_is_refused_with_a_clear_error(arm, run, rt, circuit, files, spoil):
    """Un .a3d ajeno no pasa por electronics.apply: se comprueba al leerlo, antes de darle nada al compilador."""
    run("electronics.apply", **circuit, programs={"uno": {"files": files}})
    spoil(rt.project.document.ext[KEY])
    for name, params in (("electronics.get", {}), ("firmware.set_program", {"component": "uno", "files": {}})):
        assert rt.bus.execute(name, params, actor="agent").error["code"] == "electronics_invalid"
