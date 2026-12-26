"""Los sensores ven piezas de verdad y el programa los lee en la placa emulada. Programas: `sensores.ino` y `lidar.ino`, ya compilados."""

from __future__ import annotations

import base64
import json
from pathlib import Path

import pytest
from build123d import Box, Rot

from agent3d.core.models import Material
from agent3d.plugins.electronics.schema import load
from agent3d.plugins.electronics.senses import crc8, lightness, packet
from agent3d.plugins.firmware import build

HERE = Path(__file__).parent
R = 0.70710678
FRONT = (0, R, 0, R)  # lleva +Z a +X
FLAT = (0, 0, 0, 1)
PINS = {"hc_sr04": {"TRIG": "D7", "ECHO": "D8"}, "dht22": {"DATA": "D4"}, "ir_obstacle_fc51": {"OUT": "D5"}, "line_tcrt5000": {"DO": "D6", "AO": "A0"},
        "sharp_gp2y0a21": {"VO": "A1"}, "light_ldr": {"AO": "A2"}, "pir_hc_sr501": {"OUT": "D9"}, "limit_switch": {"NO": "D10"},
        "imu_mpu6050": {"SDA": "A4", "SCL": "A5"}, "lidar_d500": {"TX": "D0"}}


@pytest.fixture
def bench(rt, run, job, emulator):
    """Enciende un sensor con su programa. Devuelve cómo preguntar: una letra, y lo que contesta."""

    def _bench(kind, position=(0, 0, 200), quat=FLAT, part=None, program="sensores", pins=None, anchors=(), board="arduino_uno", **props):
        kit = {"uno": {"type": board}, "s": {"type": kind, "props": props, **({"pose": {"position": position, "quat": quat}} if position else {}), **({"part": part} if part else {})}}
        wires = {f"w{i}": {"from": f"uno.{a}", "to": f"s.{b}"} for i, (b, a) in enumerate((pins or PINS[kind]).items())}
        wires |= {"g": {"from": "uno.GND", "to": "s.COM"}} if kind == "limit_switch" else {"v": {"from": "uno.5V", "to": "s.VCC"}, "g": {"from": "uno.GND", "to": "s.GND"}}
        out = run("electronics.apply", components=kit, wires=wires, programs={"uno": {"files": {"main.ino": (HERE / f"{program}.ino").read_text("utf-8")}}})
        source = build.source_of(load(rt.project.document).programs["uno"])
        report = {"source": source, "ok": True, "errors": [], "warnings": [], "size": {}, "hex": base64.b64encode((HERE / f"{program}.{'mega' if board == 'arduino_mega' else 'uno'}.hex").read_bytes()).decode()}
        rt.project.results[build.key("uno")] = json.dumps(report).encode()
        job("electronics.start", anchors=list(anchors), gravity=False)
        run("electronics.read", seconds=0.1)

        def ask(letter, seconds=0.12):
            run("firmware.send", component="uno", text=letter)
            read = run("electronics.read", seconds=seconds)
            return read["during"]["uno"]["serial"].split(), read

        ask.warnings = [w["code"] for w in out["warnings"]]
        return ask

    return _bench


@pytest.mark.parametrize("mm", [60, 200, 1500, 3900])
def test_ultrasonic_measures_a_wall(bench, add, mm):
    add("p_wall", Box(10, 3000, 3000), pos=(13.6 + mm + 5, 0, 1500))
    ask = bench("hc_sr04", position=(0, 0, 1500), quat=FRONT, anchors=["p_wall"])
    (_, us), read = ask("u")
    assert int(us) / 58.2 * 10 == pytest.approx(mm, rel=0.012, abs=3) and ask.warnings == []
    assert read["components"]["s"]["distance_mm"] == pytest.approx(mm, abs=2)


@pytest.mark.parametrize(("shape", "pos", "why"), [
    (Rot(0, 0, 45) * Box(10, 1500, 1500), (600, 0, 200), "girada 45°, el eco se va a otro lado"),
    (Box(10, 3000, 3000), (4400, 0, 200), "más allá de 4 m"),
    (Box(60, 60, 60), (500, 600, 200), "fuera del haz"),
])
def test_ultrasonic_misses_what_a_real_one_misses(bench, add, shape, pos, why):
    add("p_wall", shape, pos=pos)
    (_, us), _ = bench("hc_sr04", quat=FRONT, anchors=["p_wall"])("u")
    assert int(us) > 35000 or int(us) == 0, why


def test_ultrasonic_near_the_floor_sees_past_it(bench, add):
    add("p_floor", Box(1500, 600, 4), pos=(600, 0, 173))
    add("p_wall", Box(10, 600, 300), pos=(13.6 + 400 + 5, 0, 325))
    assert int(bench("hc_sr04", quat=FRONT, anchors=["p_floor", "p_wall"])("u")[0][1]) == pytest.approx(400 * 5.82, rel=0.02)


def test_ultrasonic_details(bench, add):
    """Con frío el sonido va más lento, el primero que se oye es el que vale, y 5 µs de TRIG no bastan."""
    add("p_wall", Box(10, 3000, 3000), pos=(1018.6, 0, 200))
    add("p_box", Box(10, 200, 200), pos=(518.6, 0, 200))
    ask = bench("hc_sr04", quat=FRONT, anchors=["p_wall", "p_box"], temp=0)
    assert int(ask("c")[0][1]) == 0
    assert int(ask("u")[0][1]) == pytest.approx(2 * 500 / 331.3 * 1000, rel=0.01)


@pytest.mark.parametrize(("temp", "humidity"), [(24.3, 61.5), (-5.3, 8)])
def test_dht_answers_its_forty_bits(bench, temp, humidity):
    ask = bench("dht22", temp=temp, humidity=humidity)
    assert ask("t")[0] == ["t", "1", str(round(temp * 10)), str(round(humidity * 10))]


def test_imu_feels_gravity_and_starts_at_the_right_address(bench):
    (_, who, x, y, z, t, *gyro), _ = bench("imu_mpu6050")("m")
    assert (who, x, y, z) == ("104", "0", "0", "16384") and int(t) == pytest.approx((25 - 36.53) * 340, abs=1) and gyro == ["0", "0", "0"]


def test_imu_feels_its_part_turning(bench, arm, run):
    ask = bench("imu_mpu6050", part="p_arm", position=(80, 0, 3), anchors=["p_post"])
    run("motion.live_drive", joint="j_arm", value=60)
    (*_, gz), read = ask("m", 0.3)
    x = read["during"]["s"]
    assert 5 < int(gz) / 131.072 <= x["gyro_max_dps"] + 1 and x["accel_max_g"] > 1


@pytest.mark.parametrize(("color", "gap", "sees"), [("#f0f0f0", 120, True), ("#f0f0f0", 170, False), ("#101010", 120, False), ("#101010", 15, True)])
def test_obstacle_depends_on_distance_and_colour(bench, add, rt, color, gap, sees):
    add("p_wall", Box(10, 300, 300), pos=(21 + gap + 5, 0, 200))
    rt.edit("color", lambda doc: setattr(doc.parts["p_wall"], "color", color))
    out, read = bench("ir_obstacle_fc51", anchors=["p_wall"])("d")
    assert read["components"]["s"]["detected"] is sees and out[1][0] == ("0" if sees else "1")


def test_line_sensor_tells_black_from_white(bench, add, rt):
    for pid, x, color in (("p_white", -50, "#f5f5f5"), ("p_black", 61, "#0a0a0a")):
        add(pid, Box(100, 100, 2), pos=(x, 0, 189))
        rt.edit("color", lambda doc, pid=pid, color=color: setattr(doc.parts[pid], "color", color))
    ask = bench("line_tcrt5000", anchors=["p_white", "p_black"])
    black, line = int(ask("a")[0][1]), ask("d")[0][1][1]
    assert black > 850 and line == "1"


def test_white_floor_reads_low(bench, add, rt):
    add("p_white", Box(300, 300, 2), pos=(0, 0, 189))
    rt.edit("color", lambda doc: setattr(doc.parts["p_white"], "color", "#f5f5f5"))
    ask = bench("line_tcrt5000", anchors=["p_white"])
    assert int(ask("a")[0][1]) < 300 and ask("d")[0][1][1] == "0"


def test_sharp_gives_its_curve(bench, add):
    add("p_wall", Box(10, 300, 300), pos=(13.5 + 100 + 5, 0, 200))
    assert int(bench("sharp_gp2y0a21", quat=FRONT, anchors=["p_wall"])("a")[0][2]) == pytest.approx(2.3 / 5 * 1023, abs=4)


def test_light_drops_under_a_roof(bench, add):
    add("p_roof", Box(600, 600, 5), pos=(12, 0, 230))
    _, read = bench("light_ldr", anchors=["p_roof"], lux=500)("a")
    assert read["components"]["s"]["lux"] < 60


def test_motion_and_switch_follow_the_arm(bench, arm, run):
    """El PIR salta cuando el brazo cruza, y se apaga solo pasado su tiempo."""
    ask = bench("pir_hc_sr501", position=(60, -400, 65), quat=(-R, 0, 0, R), anchors=["p_post"], hold=5)
    assert ask("d")[0][1][2] == "0"
    run("motion.live_drive", joint="j_arm", value=60)
    assert ask("d", 0.5)[0][1][2] == "1"
    run("electronics.read", seconds=7)
    assert ask("d")[0][1][2] == "0"


@pytest.mark.parametrize(("gap", "reads"), [(1, "0"), (6, "1")])
def test_limit_switch_closes_to_ground(bench, add, gap, reads):
    add("p_cam", Box(40, 40, 10), pos=(7, 0, 200 + 10.4 + gap + 5))
    ask = bench("limit_switch", anchors=["p_cam"])
    assert ask("d")[0][1][3] == reads and ask.warnings == []


def test_lidar_packet_matches_the_example_of_the_manual():
    assert crc8(b"") == 0 and crc8(b"\x01") == 0x4D
    p = packet([(32427 + 100 * i, 224, 228) for i in range(12)], 3600, 6714)
    assert len(p) == 47 and p[:2] == b"\x54\x2c" and crc8(p[:-1]) == p[-1]


def test_lidar_finds_the_nearest_thing_and_where_it_is(bench, add):
    add("p_wall", Box(10, 2000, 400), pos=(1505, 0, 200))
    add("p_box", Box(100, 100, 400), pos=(0, -750, 200))  # a la derecha del sensor: 90°
    ask = bench("lidar_d500", program="lidar", anchors=["p_wall", "p_box"], noise=0)
    out, read = ask("", 1.6)
    near, angle, good, bad = map(int, out[-4:])
    assert near == pytest.approx(700, abs=2) and angle == pytest.approx(90, abs=4) and good > 300 and bad <= 2
    s = read["components"]["s"]
    assert s["turns"] >= 15 and s["nearest_mm"] == near and s["reaches_program"]
    assert s["sectors_mm"][2] == near and s["sectors_mm"][6] is None and "scan" not in s


def test_a_mega_hears_the_lidar_by_its_second_port(bench, add):
    """Lo que una Uno no puede: el LiDAR por Serial1 y el resultado por el USB, a la vez."""
    add("p_box", Box(100, 100, 400), pos=(0, -750, 200))
    ask = bench("lidar_d500", program="lidar_serial1", board="arduino_mega", pins={"TX": "D19"}, anchors=["p_box"], noise=0)
    out, read = ask("", 1.6)
    near, angle, good, bad = map(int, out[-4:])
    assert ask.warnings == [] and near == pytest.approx(700, abs=2) and angle == pytest.approx(90, abs=4) and good > 300 and bad <= 2
    assert read["components"]["s"]["reaches_program"]


def test_lidar_needs_a_real_serial_port(bench):
    ask = bench("lidar_d500", program="lidar", pins={"TX": "D8"})
    assert ask.warnings == ["needs_uart"]


def test_light_colours():
    assert lightness("#ffffff") == 1 and lightness("#000000") == 0.02 and Material(id="x", name="x", density=1).color


def test_a_nano_runs_programs_too(bench, add):
    add("p_wall", Box(10, 3000, 3000), pos=(313.6 + 5, 0, 200))
    assert int(bench("hc_sr04", quat=FRONT, anchors=["p_wall"], board="arduino_nano")("u")[0][1]) == pytest.approx(300 * 5.82, rel=0.02)
