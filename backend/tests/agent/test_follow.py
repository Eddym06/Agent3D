"""Lo que la pantalla de la persona necesita para seguir a la IA."""

from __future__ import annotations

from agent3d.core.bus import registry
from agent3d.plugins.agent.cursor import MOST, writing


def _said(rt, command, params):
    spec = registry.get(command)
    return writing(spec, spec.params.model_validate(params))


def test_a_program_travels_with_its_file_name(rt):
    out = _said(rt, "firmware.set_program", {"component": "uno", "files": {"main.ino": "void setup() {}"}})
    assert out == [{"name": "main.ino", "text": "void setup() {}"}]


def test_step_texts_travel_but_a_bare_name_does_not(rt):
    out = _said(rt, "steps.create", {"title": "Coloca el motor", "description": "Con el eje fuera", "parts": ["p"]})
    assert [w["name"] for w in out] == ["title", "description"]
    assert _said(rt, "parts.rename", {"part": "p", "name": "Eje"}) == []


def test_queries_say_nothing_and_long_texts_are_cut(rt):
    assert _said(rt, "steps.list", {}) == []
    out = _said(rt, "forge.edit", {"part": "p", "source": "a" * (MOST + 500)})
    assert len(out[0]["text"]) == MOST


def test_the_waiting_screen_knows_there_is_an_ai_and_what_it_says(rt):
    """La pantalla de espera solo sale si hay una IA, y enseña lo que ella dice; decirlo no cuenta como empezar a diseñar."""
    from agent3d.plugins.agent import presence
    from agent3d.plugins.agent.tools import call_tool

    here = presence.of(rt)
    assert here.state() == {"working": False, "text": ""}
    presence.listed(rt)
    assert here.state()["working"], "acaba de conectarse"
    assert not here.state(here.listed + presence.LISTED + 1)["working"], "se conectó pero no pidió nada"
    seen = []
    rt.hub.listen(lambda e: seen.append((e.type, e.actor, e.data)))
    out = call_tool(rt, "view", {"do": "say", "text": "  Eligiendo\n el servo "})
    assert out["ok"], out
    assert ("agent.say", "agent", {"text": "Eligiendo el servo"}) in seen
    assert not [s for s in seen if s[0] == "agent.intent"]
    assert here.state() == {"working": True, "text": "Eligiendo el servo"}
    assert here.state(here.called + presence.CALLED + 1) == {"working": False, "text": ""}
    assert not call_tool(rt, "view", {"do": "say", "text": "x" * 81})["ok"]
    rt.bus.execute("project.new", {"discard": True}, actor="agent")
    assert here.state()["text"] == "", "otro proyecto, otra idea"
