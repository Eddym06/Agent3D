"""Que una IA dé a cada pieza su material y su acabado: la ayuda, las palabras del lenguaje y el aviso cuando todo es de lo mismo."""

from __future__ import annotations

import pytest

from agent3d.core.finishes import FINISHES
from agent3d.core.materials import CATALOG, USES
from agent3d.plugins.forge import helping


def pieces(*materials: str | None, common: str = "", extra: str = "") -> str:
    """Un conjunto de cubos sueltos en fila, cada uno con su material."""
    body = "".join(f'  piece p{i} "Pieza {i}" {{\n{f"    material {m}{chr(10)}" if m else ""}{extra}    c = add box [10, 10, 10] mm at [0, 0, 0]\n  }}\n' for i, m in enumerate(materials))
    return f'forgedown 1\nassembly "Fila" {{\n{common}{body}' + "".join(f"  place p{i} at [{20 * i}, 0, 0] mm\n" for i in range(len(materials))) + "}"


def lonely(out) -> list[str]:
    return [w for w in out["warnings"] if "piezas son de" in w]


@pytest.fixture
def refused(rt):
    def _refused(command, **params):
        res = rt.bus.execute(command, params)
        assert not res.ok, res.result
        return res.error
    return _refused


def test_the_page_read_in_every_design_lists_every_material():
    text = helping.overview()
    block = text[text.index("MATERIALES"):text.index("UNIDADES")]
    listed = [k for ids in USES.values() for k in ids]
    assert sorted(listed) == sorted(CATALOG), "un material nuevo del catálogo necesita su grupo en USES"
    assert all(k in block.replace(",", " ").split() for k in CATALOG) and "rubber juntas y correas" in block
    assert len(block) < 750, "se lee en cada diseño"
    assert len(text) < 10_000 and all(k in text for k in FINISHES)


def test_the_topic_gives_the_figures():
    text = helping.topic("materials")
    assert text == helping.topic("acabados") and "Silicona" in text and "2500 kg/m³" in text and "translucent translúcido" in text
    assert "finish" in helping.topic("finish") and "constrain" in helping.topic("constrain") and "0,001 mm" in helping.topic("constrain")


def test_the_language_sets_the_finish(rt, run, refused):
    out = run("forge.create", source=pieces("glass", "rubber", common="  finish gloss\n", extra=""))
    parts = list(rt.project.document.parts.values())
    assert [p.finish for p in parts] == ["gloss", "gloss"], "el común vale para todas"
    pid = out["pieces"][0]["part"]
    run("forge.edit", part=pid, edits=[{"old": "material glass", "new": "material glass\n    finish translucent"}])
    now = lambda: [p.finish for p in rt.project.document.parts.values()]  # noqa: E731
    assert now() == ["translucent", "gloss"]
    run("project.undo")
    assert now() == ["gloss", "gloss"]
    run("forge.edit", part=pid, edits=[{"old": "  finish gloss\n", "new": ""}])
    assert now() == [None, None], "si el texto deja de pedirlo, vuelve el de su material"
    error = refused("forge.create", source=pieces("glass", "rubber", common="  finish shiny\n"))
    assert "«shiny»" in error["message"] and "mirror (espejo)" in error["message"]


def test_a_finish_put_by_hand_wins_until_the_text_changes(rt, run):
    out = run("forge.create", source=pieces("glass", "rubber", common="  param alto = 10 mm in 5..20\n  finish gloss\n"))
    pid = out["pieces"][0]["part"]
    rt.edit("A mano", lambda doc: setattr(doc.parts[pid], "finish", "matte"))
    out = run("forge.edit", part=pid, params={"alto": 12})
    assert rt.project.document.parts[pid].finish == "matte" and any("acabado" in w for w in out["warnings"])
    run("forge.edit", part=pid, edits=[{"old": "finish gloss", "new": "finish satin"}])
    assert rt.project.document.parts[pid].finish == "satin"


def test_an_older_design_with_a_step_called_finish_still_works(run):
    out = run("forge.create", source='forgedown 1\npart "Taco" {\n  base = add box [20, 20, 10] mm at [0, 0, 0]\n  finish = round 1 mm edges base.top\n}')
    assert out["steps"][-1]["name"] == "finish"


@pytest.mark.parametrize("preview", [True, False])
def test_four_pieces_of_one_material_warn(run, preview):
    out = run("forge.create", source=pieces(None, None, None, None, common="  material pla\n"), preview=preview)
    assert len(lonely(out)) == 1 and "Las 4 piezas son de PLA" in lonely(out)[0]


@pytest.mark.parametrize("source", [
    pieces(None, None, None, common="  material pla\n"),
    pieces(None, None, None, "rubber", common="  material pla\n"),
    pieces(None, None, None, None, common="  material pla  // sale todo de la misma impresión\n"),
    pieces(None, None, None, None, common="  // Es un juguete de una sola pieza de plástico\n  material pla\n"),
    pieces(None, None, None, None),
], ids=["tres", "dos materiales", "explicado al lado", "explicado encima", "sin material"])
def test_it_stays_quiet_when_there_is_nothing_to_say(run, source):
    assert not lonely(run("forge.create", source=source))


def test_the_warning_goes_away_when_a_piece_gets_its_material(run):
    out = run("forge.create", source=pieces(None, "pla", None, None, common="  material pla\n"))
    assert lonely(out)
    out = run("forge.edit", part=out["pieces"][1]["part"], edits=[{"old": "    material pla", "new": "    material silicone"}])
    assert not lonely(out)


def test_a_wrong_material_says_every_one_that_exists(refused):
    assert set(CATALOG) <= set(refused("forge.create", source=pieces("crystal"))["details"]["known"])
