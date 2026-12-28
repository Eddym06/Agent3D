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
