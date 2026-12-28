"""La protoboard: una pata entra en sus agujeros y en ningún otro sitio, y une lo que está en la misma columna o carril."""

from __future__ import annotations

import pytest
from build123d import Box

from agent3d.plugins.electronics.schema import catalog

PINS = catalog()["protoboard_830"]["pins"]


def jumper(add, name, hole, dx=0.0):
    """Una pata cuadrada de 0,64 mm metida 4,5 mm desde arriba, como la de un cable de puente."""
    x, y, z = PINS[hole]["at"]
    add(name, Box(0.64, 0.64, 6), (x + dx, y, z - 1.5))


def overlaps(run):
    return [w["text"] for w in run("electronics.get")["warnings"] if w["code"] == "overlap"]


def test_a_jumper_goes_into_a_hole_and_nowhere_else(run, add):
    run("electronics.apply", components={"bb": {"type": "protoboard_830", "pose": {"position": [0, 0, 0], "quat": [0, 0, 0, 1]}}})
    for name, hole in (("p_a", "a1"), ("p_j", "j63"), ("p_r", "TP1")):
        jumper(add, name, hole)
    assert overlaps(run) == []
    jumper(add, "p_mal", "e30", dx=1.27)  # Entre dos agujeros
    assert len(overlaps(run)) == 1 and "p_mal" in overlaps(run)[0]


def test_it_joins_a_column_and_a_rail_but_not_across_the_middle():
    groups = [set(g) for g in catalog()["protoboard_830"]["joined"]]

    def joined(a, b):
        return any({a, b} <= g for g in groups)

    assert joined("a12", "e12") and joined("f12", "j12") and joined("TP1", "TP50")
    assert not joined("e12", "f12") and not joined("a12", "a13") and not joined("TP1", "TN1")
    assert len(PINS) == 830 and sum(len(g) for g in groups) == 830


def test_current_flows_through_its_columns(run, job, emulator):
    links = [("f.POS", "bb.TP1"), ("f.NEG", "bb.TN1"), ("bb.TP30", "bb.a10"), ("bb.e10", "r.1"), ("r.2", "bb.a20"), ("bb.c20", "d.A"), ("d.K", "bb.TN40")]
    wires = {f"w{i}": {"from": a, "to": b} for i, (a, b) in enumerate(links)}
    run("electronics.apply", components={"bb": {"type": "protoboard_830"}, "f": {"type": "supply", "props": {"volts": 5}}, "r": {"type": "resistor", "props": {"resistance": 330}}, "d": {"type": "led"}}, wires=wires)
    job("electronics.start", gravity=False)
    parts = run("electronics.read", seconds=0.1)["components"]
    assert parts["d"]["current_mA"] == pytest.approx(9.2, abs=0.5) and parts["d"]["light"] > 0.3  # 5 V, 330 Ω y 1,95 V del LED
