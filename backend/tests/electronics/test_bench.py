"""El programa real de la placa mueve la física: la tabla de casos de docs/duet.md."""

from __future__ import annotations

import time

import pytest


def comp(out, cid):
    return out["components"][cid]


def say(run, text):
    run("firmware.send", component="uno", text=text)


def test_centre_pulse_and_text(bench):
    """1500 µs cada 20 ms dejan el servo en su centro, y la memoria de la pantalla contiene «Hola»."""
    servo = comp(bench, "servo")
    print("\nServo:", servo, comp(bench, "lcd"))
    assert servo["pulse_us"] == pytest.approx(1500, abs=5) and servo["angle_deg"] == pytest.approx(90, abs=1)
    assert next(j for j in bench["joints"] if j["id"] == "j_arm")["value"] == pytest.approx(0, abs=1)
    assert comp(bench, "lcd")["lines"][0] == "Hola" and comp(bench, "lcd")["backlight"]
    assert "listo" in comp(bench, "uno")["serial"] and bench["during"]["lcd"]["screens"][-1] == "Hola"
    assert comp(bench, "uno")["pins"]["D9"] in ("low", "high")


def test_moves_at_its_own_speed(bench, run):
    """90° sin carga: 0,15 s a 600 °/s, y llega donde dice el pulso."""
    say(run, "p2500")
    run("electronics.read", seconds=0.1)
    half = comp(run("electronics.read"), "servo")
    assert 95 < half["angle_deg"] < 165
    out = run("electronics.read", seconds=0.5)
    assert comp(out, "servo")["angle_deg"] == pytest.approx(180, abs=1) and not comp(out, "servo")["stalled"]
    say(run, "p1000")
    out = run("electronics.read", seconds=0.6)
    assert comp(out, "servo")["angle_deg"] == pytest.approx(45, abs=1)
    assert out["during"]["servo"]["angle_min"] < 46 and out["during"]["servo"]["angle_max"] > 178


def test_blocked_servo(emulator, arm, add, run, job, grabar, circuit, files):
    """Un tope en medio: se queda corto, sube la corriente y llega a su par máximo."""
    from build123d import Box

    add("p_stop", Box(10, 10, 80), pos=(50, 45, 40))
    run("electronics.apply", **circuit, programs={"uno": {"files": files}})
    grabar()
    job("electronics.start", anchors=["p_post", "p_stop"])
    free = comp(run("electronics.read", seconds=0.6), "servo")
    say(run, "p2500")
    out = run("electronics.read", seconds=1.2)
    servo = comp(out, "servo")
    print("\nLibre:", free, "\nBloqueado:", servo)
    assert 100 < servo["angle_deg"] < 150 and servo["goal_deg"] == pytest.approx(180, abs=1)
    assert servo["stalled"] and servo["current_mA"] > 600 > 100 > free["current_mA"]
    assert out["contacts"]


def test_loose_signal_while_running(bench, run, circuit):
    """Al soltar la señal el servo deja de obedecer y el programa sigue. Al volver a unirla, obedece."""
    run("electronics.apply", remove=["s1"])
    say(run, "p2500")
    say(run, "tsuelto")
    out = run("electronics.read", seconds=0.8)
    assert not comp(out, "servo")["signal"] and comp(out, "servo")["angle_deg"] == pytest.approx(90, abs=2)
    assert comp(out, "lcd")["lines"][0] == "suelto"
    assert [w["code"] for w in out["warnings"]] == ["no_signal"]
    run("electronics.apply", wires={"s1": circuit["wires"]["s1"]})
    out = run("electronics.read", seconds=0.6)
    assert comp(out, "servo")["angle_deg"] == pytest.approx(180, abs=1) and not out["warnings"]


def test_loose_servo_can_be_pushed_and_stays(bench, run):
    """Sin señal, una mano mueve el brazo y se queda donde lo dejan; con señal, vuelve."""
    pull = {"part": "p_arm", "point": [90, 0, 65], "to": [64, 64, 65], "seconds": 0.8, "strength": 3}
    run("motion.live_pull", **pull)
    assert abs(comp(run("electronics.read", seconds=0.4), "servo")["angle_deg"] - 90) < 2
    run("electronics.apply", remove=["s1"])
    run("electronics.read", seconds=0.3)
    run("motion.live_pull", **pull)
    assert comp(run("electronics.read", seconds=0.5), "servo")["angle_deg"] > 110


def test_loose_ground_and_power(bench, run):
    """Sin masa no hay circuito: el servo afloja, la pantalla se apaga y la placa sigue."""
    run("electronics.apply", remove=["g1", "g2"])
    out = run("electronics.read", seconds=0.4)
    assert not comp(out, "servo")["powered"] and comp(out, "servo")["current_mA"] == 0
    assert comp(out, "lcd")["lines"] == ["", ""] and not comp(out, "lcd")["backlight"]
    assert {w["code"] for w in out["warnings"]} == {"no_ground"} and comp(out, "uno")["powered"]


def test_short_stops_the_board_and_it_restarts(bench, run):
    run("electronics.apply", wires={"x": {"from": "uno.3V3", "to": "uno.GND.3"}})
    out = run("electronics.read", seconds=0.2)
    assert not comp(out, "uno")["powered"] and out["warnings"][0]["code"] == "short"
    run("electronics.apply", remove=["x"])
    out = run("electronics.read", seconds=0.5)
    assert comp(out, "uno")["time_s"] == pytest.approx(0.5, abs=0.01) and comp(out, "lcd")["lines"][0] == "Hola"


def test_pause_stops_both_clocks(bench, run, rt):
    """10 s parado: ni la física ni millis() avanzan."""

    def clock():
        say(run, "r")
        out = run("electronics.read", seconds=0.05)
        return out["time_s"], int(out["during"]["uno"]["serial"].split()[-1])

    physics, millis = clock()
    run("motion.live_control", action="pause")
    time.sleep(10)
    assert run("electronics.read")["time_s"] == pytest.approx(physics, abs=1e-6)
    run("motion.live_control", action="resume")
    later, after = clock()
    assert later - physics == pytest.approx(0.05, abs=0.02) and (after - millis) / 1000 == pytest.approx(later - physics, abs=0.012)


def test_endless_loop_answers_and_stops(bench, run, fail):
    say(run, "b")
    began = time.monotonic()
    out = run("electronics.read", seconds=1)
    assert "bucle" in out["during"]["uno"]["serial"] and comp(out, "servo")["angle_deg"] == pytest.approx(90, abs=1)
    run("motion.live_control", action="stop")
    assert time.monotonic() - began < 10
    assert fail("electronics.read")["code"] == "electronics_off"


def test_reset_starts_over(bench, run):
    say(run, "p2500")
    say(run, "tAdios")
    assert comp(run("electronics.read", seconds=0.6), "lcd")["lines"][0] == "Adios"
    run("motion.live_control", action="reset")
    out = run("electronics.read", seconds=0.6)
    assert out["time_s"] == pytest.approx(0.6, abs=0.03) and comp(out, "uno")["time_s"] == pytest.approx(out["time_s"], abs=0.006)
    assert comp(out, "lcd")["lines"][0] == "Hola" and comp(out, "servo")["angle_deg"] == pytest.approx(90, abs=1)


def test_dead_board_says_so(bench, run, rt):
    """Si el proceso de la placa muere, la física sigue y se dice."""
    from agent3d.plugins.electronics import running

    running(rt)[1].boards["uno"].runner._proc.kill()
    out = run("electronics.read", seconds=0.3)
    assert out["fault"] and not comp(out, "uno")["powered"] and out["time_s"] > 0.8


def test_without_moving_parts(emulator, run, job, grabar, circuit, files):
    """Un circuito sin piezas también se enciende: el servo gira en vacío."""
    circuit = {**circuit, "components": {**circuit["components"], "servo": {"type": "servo_sg90"}}}
    run("electronics.apply", **circuit, programs={"uno": {"files": files}})
    grabar()
    job("electronics.start")
    run("electronics.read", seconds=0.5)
    say(run, "p500")
    out = run("electronics.read", seconds=0.5)
    assert comp(out, "servo")["angle_deg"] == pytest.approx(0, abs=1) and comp(out, "lcd")["lines"][0] == "Hola"
