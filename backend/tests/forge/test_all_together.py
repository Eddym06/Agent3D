"""Piezas largas, espejos, acabados y conjuntos a medias en el mismo diseño: cada uno funciona también con los demás."""

from __future__ import annotations

import numpy as np
import pytest

from agent3d.core.errors import A3DError
from agent3d.core.models import Camera
from agent3d.plugins.forge import designs, engine, sets
from agent3d.plugins.photos import picture

BOX = "add box [20, 20, 20] mm at [0, 0, 0]"


def hose(filtro: str = BOX, more: str = "", end: str = "", strand: str = "tube d 8 mm wall 2 mm") -> str:
    return f"""forgedown 1
assembly "Manguera" {{
  material petg
  piece bomba "Bomba" {{ c = {BOX} }}
  piece filtro "Filtro" {{ c = {filtro} }}
  piece manguera "Manguera" {{ material rubber
    m = add strand {strand} through [bomba.c.top, [40, 0, 60] mm, filtro.c.top] }}
{more}
  place bomba at [0, 0, 0]
  place filtro at [80, 0, 0] mm
{end}
}}"""


def ids(rt):
    return {v["piece"]: k for k, v in designs(rt.project.document).items()}


def names(r) -> list[str]:
    return [p.name for p in r.pieces]


def test_a_long_piece_that_fails_leaves_the_rest():
    r = engine.make(hose(strand="tube d 8 mm wall 9 mm"), partial=True)
    assert names(r) == ["bomba", "filtro"]
    assert {x["what"] for x in r.failed} == {"la pieza «manguera»"} and not r.omitted


def test_a_long_piece_waits_for_the_one_it_passes_through():
    r = engine.make(hose(filtro="add box [20, 20, -5] mm at [0, 0, 0]", end="  joint u = fixed bomba manguera"), partial=True)
    assert names(r) == ["bomba"]
    assert {x["what"] for x in r.failed} == {"la pieza «filtro»"}
    assert {x["what"]: x["because"] for x in r.omitted} == {"la pieza «manguera»": "la pieza «filtro»", "la unión «u»": "la pieza «filtro»"}


def test_a_missing_place_is_one_error_and_not_two():
    r = engine.make(hose().replace("  place filtro at [80, 0, 0] mm\n", ""), partial=True)
    assert names(r) == ["bomba"] and [x["what"] for x in r.failed] == ["la pieza «filtro»"] and "le falta su place" in r.failed[0]["error"]
    assert [x["what"] for x in r.omitted] == ["la pieza «manguera»"]


def test_two_long_pieces_that_need_each_other_do_not_stop_the_rest():
    loop = "  piece otra \"Otra\" { m = add strand round d 2 mm through [manguera.m.end, [0, 90, 0] mm] }"
    source = hose(more=loop).replace("filtro.c.top] }", "otra.m.end] }")
    r = engine.make(source, partial=True)
    assert names(r) == ["bomba", "filtro"] and len(r.failed) == 1 and "depende de sí mismo" in r.failed[0]["error"]
    with pytest.raises(A3DError, match="depende de sí mismo"):
        engine.make(source)


def test_the_twin_of_a_long_piece_is_its_reflection():
    r = engine.make(hose(more='  piece gemela "Gemela" mirror manguera across xz shift -40 mm'))
    was, twin = (next(p for p in r.pieces if p.name == n) for n in ("manguera", "gemela"))
    assert twin.body.volume == pytest.approx(was.body.volume, rel=1e-6) and not twin.strands and not twin.rails
    assert r.routes == ["manguera", "gemela"]
    a, b = was.body.shape.bounding_box(), twin.body.shape.bounding_box()
    y = twin.matrix[1, 3]
    assert (b.min.Y + y, b.max.Y + y) == pytest.approx((80 - a.max.Y, 80 - a.min.Y), abs=1e-3)


def test_something_can_rest_on_the_twin_of_a_long_piece():
    more = '  piece gemela "Gemela" mirror manguera across xz shift -40 mm\n  piece tapa "Tapa" { c = add cylinder d 4 mm h 2 mm at [0, 0, 0] }'
    r = engine.make(hose(more=more, end="  place tapa at [0, 200, 0] mm\n  joint u = fixed gemela tapa"))
    assert set(names(r)) == {"bomba", "filtro", "manguera", "gemela", "tapa"}


def test_without_the_original_there_is_no_twin():
    more = '  piece gemela "Gemela" mirror filtro across xz shift -40 mm'
    r = engine.make(hose(filtro="add box [20, 20, -5] mm at [0, 0, 0]", more=more), partial=True)
    assert names(r) == ["bomba"] and {x["what"] for x in r.failed} == {"la pieza «filtro»"}
    assert {x["what"] for x in r.omitted} == {"la pieza «manguera»", "la pieza «gemela»"}
    late = engine.make(hose(strand="tube d 8 mm wall 9 mm", more='  piece gemela "Gemela" mirror manguera across xz shift -40 mm'), partial=True)
    assert names(late) == ["bomba", "filtro"] and [x["what"] for x in late.omitted] == ["la pieza «gemela»"]


def test_a_bad_twin_or_a_needless_place_does_not_stop_the_rest():
    r = engine.make(hose(more='  piece gemela "Gemela" mirror nadie across xz'), partial=True)
    assert names(r) == ["bomba", "filtro", "manguera"] and [x["what"] for x in r.failed] == ["la pieza «gemela»"]
    r = engine.make(hose(more='  piece gemela "Gemela" mirror filtro across xz shift -40 mm', end="  place gemela at [0, 0, 0]\n  place manguera at [0, 0, 0]"), partial=True)
    assert len(r.pieces) == 4 and [x["what"] for x in r.failed] == ["la pieza «gemela»", "la pieza «manguera»"]


def test_a_long_piece_follows_also_in_an_unfinished_set(rt, run):
    out = run("forge.create", source=hose(more='  piece rota "Rota" { c = add box [20, 20, -5] mm at [0, 0, 0] }', end="  place rota at [0, 90, 0] mm"))
    assert [x["what"] for x in out["failed"]] == ["la pieza «rota»"]
    before = rt.project.document.parts[ids(rt)["manguera"]].geometry
    run("parts.move", parts=[ids(rt)["filtro"]], translate=[30, 0, 0])
    assert rt.project.document.parts[ids(rt)["manguera"]].geometry != before
    assert next(iter(sets(rt.project.document).values()))["pending"]["failed"]


def test_a_long_piece_that_breaks_keeps_its_last_shape(rt, run):
    run("forge.create", source=hose())
    pid, before = ids(rt)["manguera"], rt.project.document.parts[ids(rt)["manguera"]].geometry
    out = run("forge.edit", part=pid, edits=[{"old": "wall 2 mm", "new": "wall 9 mm"}])
    assert out["kept_last_shape"] == ["manguera"] and rt.project.document.parts[pid].geometry == before
    run("parts.move", parts=[ids(rt)["filtro"]], translate=[30, 0, 0])  # Mover nunca falla por esto
    assert rt.project.document.parts[pid].geometry == before
    assert run("forge.routes", part=pid) == {"routes": []}
    run("forge.edit", part=pid, edits=[{"old": "wall 9 mm", "new": "wall 2 mm"}])
    assert rt.project.document.parts[pid].geometry != before, "vuelve a salir, ya donde está el filtro"


def test_the_twin_wears_the_same_material_and_finish(rt, run):
    run("forge.create", source=hose(filtro=BOX + "\n    material glass\n    finish translucent", more='  piece gemela "Gemela" mirror filtro across xz shift -40 mm'))
    twin = rt.project.document.parts[ids(rt)["gemela"]]
    assert (twin.material, twin.finish) == ("glass", "translucent")


@pytest.mark.parametrize("finish", ["mirror", "translucent", "gloss"])
def test_the_outline_over_a_photo_does_not_depend_on_the_finish(rt, run, finish):
    import os
    run("forge.create", source='forgedown 1\npart "Bola" {\n  cuerpo = add sphere 40 mm at [0, 0, 0]\n}')
    camera = Camera(position=(0, -300, 0), target=(0, 0, 0), fov=20)

    def outline() -> np.ndarray:
        try:
            return np.asarray(picture.model(rt.project.document, rt.project.geometry, camera, 200, 200)[1])
        except A3DError as e:
            if os.environ.get("CI") and e.code == "render_failed":
                pytest.skip("sin OpenGL en CI")
            raise
    plain = outline()
    run("parts.set_finish", parts=list(rt.project.document.parts), finish=finish)
    assert plain.any() and (outline() == plain).all()
