"""Cada IA con su papel: una diseña, otra monta el entorno y la fabricación, y otra hace el componente que falte."""

from __future__ import annotations

import pytest


@pytest.fixture
def shop(ia, box):
    """La que diseña y la del taller, sin repartir módulos: así se trabaja normalmente."""
    ia(None, "team", do="join", name="jefa", director=True)
    pid = box("jefa", "Caja")
    got = ia(None, "team", do="join", name="taller", role="workshop")
    assert got["role"] == "workshop" and "entorno" in got["rules"]
    return pid


def test_the_workshop_builds_the_place_and_the_steps_but_not_the_design(rt, ia, shop):
    step = rt.bus.execute("steps.create", {"title": "Coloca la caja", "parts": [shop]}, actor="agent", by="taller")
    assert step.ok, step.error
    assert rt.bus.execute("steps.update", {"step": step.result["step"], "title": "Pon la caja"}, actor="agent", by="taller").ok
    opened = rt.bus.execute("scenes.demo", {}, actor="agent", by="taller")
    assert opened.ok or opened.error["code"] != "reserved", opened.error
    before = rt.project.document
    for name, params in (("parts.move", {"parts": [shop], "translate": [5, 0, 0]}), ("forge.create", {"source": "forgedown 1\npart \"X\" { c = add box [5, 5, 5] mm at [0, 0, 0] }"})):
        got = rt.bus.execute(name, params, actor="agent", by="taller")
        assert not got.ok and got.error["code"] == "not_yours", (name, got.error)
        assert "team.ask" in got.error["hint"]
    assert rt.project.document.parts == before.parts
    assert not rt.bus.execute("project.new", {"discard": True}, actor="agent", by="taller").ok


def test_the_helper_waits_until_it_is_called(ia, shop):
    assert ia("taller", "team", do="wait", seconds=0)["messages"] == []
    ia("jefa", "team", do="ask", to="taller", text="La forma ya casi está: ve con la fabricación")
    assert "fabricación" in ia("taller", "team", do="wait", seconds=5)["messages"][0]["text"]


def test_the_parts_role_only_adds_to_the_catalogue(rt, ia, shop):
    ia(None, "team", do="join", name="pieza", role="parts")
    known = rt.bus.execute("electronics.catalog", {"types": ["servo_sg90"]}, actor="agent", by="pieza").result["types"]["servo_sg90"]
    added = rt.bus.execute("electronics.apply", {"types": {"servo_nuevo": {**known, "name": "Servo nuevo"}}}, actor="agent", by="pieza")
    assert added.ok, added.error
    moved = rt.bus.execute("parts.move", {"parts": [shop], "translate": [5, 0, 0]}, actor="agent", by="pieza")
    assert not moved.ok and "componentes" in moved.error["message"]
    placed = rt.bus.execute("electronics.apply", {"components": {"s1": {"type": "servo_sg90"}}}, actor="agent", by="pieza")
    assert not placed.ok, "montarlo en el circuito es de quien diseña"


def test_three_at_most(ia, shop):
    ia(None, "team", do="join", name="pieza", role="parts")
    assert ia(None, "team", ok=False, do="join", name="cuarta")["code"] == "team_full"
