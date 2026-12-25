"""Biblioteca y hojas de lugar: fichas completas, lugares hechos con datos y lugares propios."""

from __future__ import annotations

from pathlib import Path

import pytest

from agent3d.core.errors import A3DError
from agent3d.plugins.motion.live import _open
from agent3d.plugins.scenes import places
from agent3d.plugins.scenes.library import materials, models, skies

SHAPES = Path(__file__).parents[3] / "frontend/src/plugins/scenes/library"


@pytest.fixture
def close(rt):
    yield
    if rt in _open:
        _open[rt].end("prueba")


def test_every_card_has_its_shape_and_its_source():
    made = (SHAPES / "made.ts").read_text(encoding="utf-8")
    for m in models().values():
        assert m.license and m.origin and {"es", "en"} <= set(m.name) and all(v > 0 for v in m.size), m.id
        if m.source == "glb":
            file = SHAPES / "models" / f"{m.id}.glb"
            assert file.is_file() and file.stat().st_size < 1.3e6, m.id
        elif m.source == "code":
            assert f'case "{m.id}"' in made, m.id
        # Las formas de choque caben en el tamaño que dice la ficha.
        for kind, data, at in m.solids():
            if kind == "hull":
                assert max(abs(v[0]) for v in data) <= m.size[0] / 2 + 2 and max(v[2] for v in data) <= m.size[2] + 2, m.id
            elif kind == "box":
                assert abs(at[0]) + data[0] / 2 <= m.size[0] / 2 + 20, m.id
    assert {p.stem for p in (SHAPES / "models").glob("*.glb")} == {m.id for m in models().values() if m.source == "glb"}
    for k, x in materials().items():
        for part in ("color", "normal", "rough", "arm"):
            assert part not in x or (SHAPES / "materials" / f"{x[part]}.webp").is_file(), k
    assert all("file" not in s or (SHAPES / "skies" / f"{s['file']}.hdr").is_file() for s in skies().values())


def test_shipped_places_are_whole():
    assert {"workshop", "garden"} <= set(places.shipped())
    for k in places.shipped():
        assert {"es", "en"} <= set(places.get(k).name), k
    garden, shop = places.get("garden"), places.get("workshop")
    assert garden.surface((160, 90)) == ("table", (1600, 840)) and garden.surface((900, 300)) == ("ground", (3200, 3000))
    assert shop.surface((160, 90)) == ("table", (1900, 800)) and shop.surface((1000, 400)) == ("table", (2400, 1300))


@pytest.mark.parametrize(("sheet", "code"), [
    ({}, "place_invalid"),
    ({"like": "moon"}, "place_not_found"),
    ({"like": "workshop", "without": ["piano"]}, "place_item"),
    ({"like": "workshop", "colour": "red"}, "place_invalid"),
    ({"like": "workshop", "decor": [{"id": "x", "model": "dragon"}]}, "model_not_found"),
    ({"like": "workshop", "decor": [{"id": "x", "model": "chair", "on": "floor"}]}, "place_floor"),
    ({"like": "workshop", "decor": [{"id": "x", "model": "pot", "on": "toolbox"}]}, "place_support"),
    ({"like": "garden", "decor": [{"id": "x", "model": "saw", "on": "wall"}]}, "place_wall"),
    ({"like": "workshop", "cast": [{"id": "cat", "model": "cat", "at": [400, 500]}]}, "place_floor"),
    ({"like": "workshop", "loose": [{"id": "x", "model": "box", "at": [100, 0]}]}, "place_invalid"),
    ({"like": "workshop", "table": {"material": "gold"}}, "material_not_found"),
    ({"like": "workshop", "build": [{"id": "x", "kind": "volcano"}]}, "builder_not_found"),
])
def test_bad_sheets_say_what_is_wrong(sheet, code):
    with pytest.raises(A3DError) as e:
        places.build("mine", sheet)
    assert e.value.code == code


def test_a_place_like_another(prensa, run, job, fail, rt, close):
    sheet = {"like": "workshop", "without": ["lamp", "wrench"], "name": {"es": "Taller limpio"}, "title": {"es": "{name}, limpio"},
             "loose": [{"id": "laptop", "model": "laptop", "at": [-320, 120], "turn": 18}, {"id": "ball", "at": [120, -40]}]}
    assert fail("scenes.place_save", id="workshop", sheet=sheet)["code"] == "place_taken"
    run("scenes.place_save", id="clean", sheet=sheet)
    listed = {x["id"]: x for x in run("scenes.places")["places"]}
    assert listed["clean"]["custom"] and "lamp" not in listed["clean"]["items"] and "toolbox" in listed["clean"]["items"]
    info = job("scenes.demo", place="clean")
    data = run("scenes.demo_get")
    ids = {p["id"]: p for p in data["props"]}
    assert data["title"].endswith("limpio") and "laptop" in ids and "wrench" not in ids and ids["ball"]["look"] == "steel"
    # El portátil se apoya y no se mueve solo.
    rest = run("motion.live_read", seconds=1)
    assert not rest.get("broken") and not [m for m in rest["moved"] if m["part"] == "laptop" and m["moved_mm"] > 3]
    kit = run("scenes.places", demo=info["id"])
    assert kit["on"] == "table" and "laptop" in kit["models"] and "shapes" not in kit["models"]["laptop"]
    # Cambiar el lugar rehace la demo que nadie retocó.
    run("scenes.place_save", id="clean", sheet={**sheet, "without": ["lamp", "wrench", "hammer"]})
    job("scenes.demo", demo=info["id"])
    assert "hammer" not in {p["id"] for p in run("scenes.demo_get")["props"]}
    assert fail("scenes.place_save", id="clean", sheet=None)["code"] == "place_used"
    run("scenes.demo_delete", demo=info["id"])
    assert run("scenes.place_save", id="clean", sheet=None)["places"] == []


def test_adding_avoids_what_is_fixed(prensa, run, job, close):
    """En el taller, lo que se añade no cae sobre la caja de herramientas ni la lámpara."""
    job("scenes.demo")
    for _ in range(5):
        run("scenes.demo_edit", add={"model": "plant"})
    data = run("scenes.demo_get")
    back, shop = data["center"][1] + data["bench"][1] * 0.62, places.get("workshop")
    for p in data["props"]:
        if p["model"] == "plant":
            for q in shop.decor:
                if q.on == "table":
                    dx, dy = abs(p["position"][0] - data["center"][0] - q.at[0]), abs(p["position"][1] - back - q.at[1])
                    w, t, _ = models()[q.model].size
                    assert dx > 84 + w / 3 or dy > 92 + t / 3, q.id
