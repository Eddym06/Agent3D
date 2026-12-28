"""Los encoders en la placa emulada: el del motor cuenta sus flancos y el mando giratorio dice hacia dónde giró. Programa: `encoder.ino`."""

from __future__ import annotations

import base64
import json
from pathlib import Path

import pytest

from agent3d.plugins.electronics.schema import load
from agent3d.plugins.firmware import build

HERE = Path(__file__).parent
FILES = {"main.ino": (HERE / "encoder.ino").read_text("utf-8")}


@pytest.fixture
def board(rt, run, job, emulator):
    def _board(components, wires):
        out = run("electronics.apply", components={"uno": {"type": "arduino_uno"}, **components}, wires=wires, programs={"uno": {"files": FILES}})
        source = build.source_of(load(rt.project.document).programs["uno"])
        report = {"source": source, "ok": True, "errors": [], "warnings": [], "size": {}, "hex": base64.b64encode((HERE / "encoder.uno.hex").read_bytes()).decode()}
        rt.project.results[build.key("uno")] = json.dumps(report).encode()
        job("electronics.start", gravity=False)

        def ask(letter):
            run("electronics.read", seconds=0.05)
            run("firmware.send", component="uno", text=letter)
            return [int(x) for x in run("electronics.read", seconds=0.05)["during"]["uno"]["serial"].split()]

        ask.warnings = [w["code"] for w in out["warnings"]]
        return ask

    return _board


def motor(kind, plus="b.POS", minus="b.NEG", vcc="uno.5V"):
    wires = [(plus, "m.M1"), (minus, "m.M2"), ("b.NEG", "uno.GND"), ("uno.GND.2", "m.GND"), ("m.A", "uno.D2"), ("m.B", "uno.D3")]
    wires += [(vcc, "m.VCC")] if vcc else []
    return {"b": {"type": "battery_aa_4"}, "m": {"type": kind}}, {f"w{i}": {"from": a, "to": b} for i, (a, b) in enumerate(wires)}


@pytest.mark.parametrize(("kind", "per_turn"), [("motor_n20_encoder", 2800), ("motor_jgb37_520", 1320)])
def test_the_program_counts_every_edge_of_the_motor_encoder(board, run, kind, per_turn):
    components, wires = motor(kind)
    ask = board(components, wires)
    assert ask.warnings == []
    run("electronics.read", seconds=0.3)
    first = ask("m")[0]
    second = ask("m")[0]
    state = run("electronics.read", seconds=0.001)["components"]["m"]
    assert state["rpm"] > 40 and first > 0
    assert (second - first) / 0.1 == pytest.approx(state["rpm"] / 60 * per_turn, rel=0.1)  # Entre dos preguntas pasan 0,1 s
    # Lo que giró antes de que la placa arrancara no lo vio. A partir de ahí no puede faltar ni sobrar un flanco
    def stopped():
        run("electronics.apply", remove=["w0"])
        run("electronics.read", seconds=1.5)
        state = run("electronics.read", seconds=0.05)["components"]["m"]
        assert state["rpm"] == 0
        return state["counts"], ask("m")[0]

    turned, seen = stopped()
    run("electronics.apply", wires={"w0": wires["w0"]})
    run("electronics.read", seconds=0.5)
    turned_again, seen_again = stopped()
    assert turned_again - turned > per_turn / 2
    assert seen_again - seen == pytest.approx(turned_again - turned, abs=2)


def test_reversing_the_motor_counts_backwards(board, run):
    ask = board(*motor("motor_n20_encoder", plus="b.NEG", minus="b.POS"))
    run("electronics.read", seconds=0.3)
    assert ask("m")[0] < -500


def test_an_encoder_without_power_says_so_and_stays_quiet(board, run):
    ask = board(*motor("motor_n20_encoder", vcc=None))
    assert ask.warnings == ["no_power"]
    run("electronics.read", seconds=0.2)
    assert ask("m") == [0]


def test_the_knob_tells_clicks_direction_and_button(board, run):
    wires = [("uno.D7", "k.CLK"), ("uno.D8", "k.DT"), ("uno.D9", "k.SW"), ("uno.5V", "k.VCC"), ("uno.GND", "k.GND")]
    ask = board({"k": {"type": "encoder_ky040"}}, {f"w{i}": {"from": a, "to": b} for i, (a, b) in enumerate(wires)})
    assert ask.warnings == [] and ask("k") == [0, 0]

    def turn(**props):
        run("electronics.apply", components={"k": {"type": "encoder_ky040", "props": props}})
        run("electronics.read", seconds=0.1)
        return ask("k")

    assert turn(position=5) == [20, 0]  # Cinco clics en sentido horario: CLK cambia antes
    assert turn(position=-2) == [-8, 0]
    assert turn(position=-2, pressed=1) == [-8, 1]
    assert turn(position=-2, pressed=0) == [-8, 0]


def test_the_encoder_also_counts_when_there_are_loose_parts(board, run):
    """Con una pieza suelta el montaje pasa al otro motor de circuito."""
    components, wires = motor("motor_n20_encoder")
    components["r"] = {"type": "resistor"}
    wires |= {"r1": {"from": "uno.5V", "to": "r.1"}, "r2": {"from": "r.2", "to": "uno.GND"}}
    ask = board(components, wires)
    run("electronics.read", seconds=0.3)
    first = ask("m")[0]
    second = ask("m")[0]
    rpm = run("electronics.read", seconds=0.001)["components"]["m"]["rpm"]
    assert rpm > 40 and (second - first) / 0.1 == pytest.approx(rpm / 60 * 2800, rel=0.1)
