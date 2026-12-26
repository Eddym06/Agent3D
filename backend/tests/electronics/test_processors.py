"""Procesadores sueltos: el chip de un Arduino en una placa propia, con su programa y viviendo de su pata VCC."""

from __future__ import annotations

import base64
import json
from pathlib import Path

import pytest

from agent3d.plugins.electronics import processors
from agent3d.plugins.electronics.schema import load
from agent3d.plugins.firmware import build

HERE = Path(__file__).parent
CODE = {"main.ino": (HERE / "piezas.ino").read_text("utf-8")}
DIP = "~{RESET}/PC6 PD0 PD1 PD2 PD3 PD4 VCC GND XTAL1/PB6 XTAL2/PB7 PD5 PD6 PD7 PB0 PB1 PB2 PB3 PB4 PB5 AVCC AREF GND PC0 PC1 PC2 PC3 PC4 PC5".split()
PADS = {str(k): fn for k, fn in enumerate(DIP, 1)}


def test_the_chip_is_known_by_its_name_and_its_pads():
    tid, at = processors.recognize("ATMEGA328P-PU", PADS)
    assert tid == "chip_atmega328p" and (at["1"], at["2"], at["19"], at["20"], at["28"]) == ("RESET", "D0", "D13", "VCC", "A5")
    assert processors.recognize("ATMEGA328PB-AU", PADS) is None and processors.recognize("ATMEGA32U4", PADS) is None
    assert processors.recognize("ATMEGA328P-PU", {"1": "", "2": ""}) is None  # Sin saber qué es cada pata, no se adivina
    assert len(processors._mega()) == 70


@pytest.fixture
def chip(emulator, add, run, job, rt):
    from build123d import Box

    def _chip(volts, seconds=0.3):
        add("p_base", Box(50, 50, 5))
        wires = [("s.POS", "u.VCC"), ("s.NEG", "u.GND"), ("u.D4", "r.1"), ("r.2", "led.A"), ("led.K", "u.GND"), ("s.POS", "a.1"), ("a.2", "u.A0"), ("u.A0", "b.1"), ("b.2", "u.GND")]
        run("electronics.apply", components={"u": {"type": "chip_atmega328p"}, "s": {"type": "supply", "props": {"volts": volts}}, "r": {"type": "resistor", "props": {"resistance": 220}}, "led": {"type": "led"},
                                             "a": {"type": "resistor", "props": {"resistance": 1000}}, "b": {"type": "resistor", "props": {"resistance": 1000}}},
            wires={f"w{i}": {"from": a, "to": b} for i, (a, b) in enumerate(wires)}, programs={"u": {"files": CODE}})
        report = {"source": build.source_of(load(rt.project.document).programs["u"]), "ok": True, "errors": [], "warnings": [], "size": {}, "hex": base64.b64encode((HERE / "piezas.uno.hex").read_bytes()).decode()}
        rt.project.results[build.key("u")] = json.dumps(report).encode()
        job("electronics.start", anchors=["p_base"])
        return run("electronics.read", seconds=seconds)

    return _chip


def _ask(run, text):
    run("firmware.send", component="u", text=text)
    out = run("electronics.read", seconds=0.2)
    assert "fault" not in out, out.get("fault")
    return out


@pytest.mark.parametrize(("volts", "low", "high"), [(5, 10, 14), (3.3, 3, 7)])
def test_its_program_runs_with_the_voltage_it_gets(chip, run, volts, low, high):
    """El mismo LED da menos a 3,3 V, y media alimentación se lee como media escala con cualquiera de las dos."""
    out = chip(volts)
    assert out["components"]["led"]["light"] == 0
    out = _ask(run, "l1")
    print(out["components"], out["warnings"])
    assert low < out["components"]["led"]["current_mA"] < high
    out = _ask(run, "a")
    print(out["boards"] if "boards" in out else out)
    assert 500 < int(json.dumps(out).split('"serial": "')[1].split(" ")[0]) < 524


def test_without_voltage_it_does_nothing(chip, run):
    out = chip(1.0)
    run("firmware.send", component="u", text="l1")
    out = run("electronics.read", seconds=0.2)
    assert out["components"]["led"]["light"] == 0
