from __future__ import annotations

import pytest

from agent3d.plugins.agent.tools import call_tool

BOX = 'forgedown 1\npart "{name}" {{\n  param ancho = {w} mm in 10..90 "Ancho"\n  param alto = 8 mm in 4..20 "Alto"\n  cuerpo = add box [ancho, 30 mm, alto] at [0, 0, 0]\n}}\n'


@pytest.fixture
def ia(rt):
    """Llama como lo hace una IA con ese nombre. Con `ok=False` devuelve el error."""

    def call(who, tool, ok=True, **args):
        out = call_tool(rt, tool, {**args, **({"as": who} if who else {})})
        assert out["ok"] is ok, out.get("error") or out
        return out["result"] if ok else out["error"]

    return call


@pytest.fixture
def pair(ia):
    ia(None, "team", do="join", name="a")
    ia(None, "team", do="join", name="b")
    return ia


@pytest.fixture
def box(ia):
    def make(who, name, w=40, **place):
        pid = ia(who, "forge", do="create", source=BOX.format(name=name, w=w))["part"]
        if place:
            ia(who, "parts_place", do="move", parts=[pid], **place)
        return pid

    make.source = BOX
    return make


@pytest.fixture
def crew(ia):
    """Directora y dos ayudantes, con un módulo cada uno."""
    ia(None, "team", do="join", name="jefa", director=True)
    ia("jefa", "team", do="plan", goal="Dos cajas", modules=[{"name": "Uno", "brief": "La de la izquierda", "who": "ana"}, {"name": "Dos", "brief": "La de la derecha"}])
    assert ia(None, "team", do="join", name="ana")["yours"][0]["brief"] == "La de la izquierda"
    assert ia(None, "team", do="join", name="berta", module="Dos")["yours"][0]["module"] == "dos"
    return ia
