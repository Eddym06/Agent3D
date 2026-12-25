"""Una respuesta enorme llega resumida y como buena, nunca como un fallo."""

from __future__ import annotations

from agent3d.plugins.agent.shorten import GOAL, shorten, weight


def test_nested_detail_goes_first_and_nothing_vanishes_silently():
    big = {"name": "brazo", "pieces": [{"id": f"p_{i}", "name": f"Pieza {i}", "steps": [{"n": k, "text": "x" * 40} for k in range(20)]} for i in range(80)], "ok": True}
    out, said = shorten(big)
    assert weight(out) <= GOAL and out["ok"] and len(out["pieces"]) == 80 and out["pieces"][79]["name"] == "Pieza 79"
    assert "steps" not in out["pieces"][0] and "steps" in said[0]
    assert len(big["pieces"][0]["steps"]) == 20, "no toca lo que devolvió el comando"


def test_a_flat_list_keeps_the_first_ones_and_says_how_many_there_were():
    out, said = shorten({"rows": [{"id": i, "v": "x" * 60} for i in range(2000)]})
    assert weight(out) <= GOAL and out["rows"][0]["id"] == 0 and "de 2000" in said[0]


def test_a_design_source_is_never_cut():
    text = "forgedown 1\n" + "x" * 60_000
    assert shorten({"source": text, "rows": list(range(3))})[0]["source"] == text
