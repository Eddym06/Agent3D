"""Una pieza en espejo que sigue a su original."""

from __future__ import annotations

import numpy as np
import pytest

from agent3d.core.errors import A3DError
from agent3d.plugins.forge import engine
from agent3d.plugins.forge.body import Body, combine, moved

PLANES = {"yz": 0, "xz": 1, "xy": 2}
SIDES = '''forgedown 1
assembly "Gafas" {
  material pla
  param ancho = 40 mm in 20..60 "Ancho"
  param medio = 0 mm in -50..50 "Centro"
  piece marco "Marco" { cuerpo = add box [160, 6, 10] mm at [0, 0, 0] }
  piece izquierda "Izquierda" {
    placa = add box [ancho, 5, 20] mm at [0, 0, 0]
    oreja = add cylinder d 6 mm h 8 mm on placa.right at [1, 3] mm
    paso = hole 3 mm on oreja.end
  }
  piece derecha "Derecha" mirror izquierda across yz
  place marco at [0, 0, -10] mm
  place izquierda on marco.cuerpo.top at [-40, 0] mm turn 15 deg
}'''


def world(p) -> np.ndarray:
    """Los vértices de una pieza en el conjunto, ordenados."""
    if hasattr(p.body.shape, "manifold"):
        points = p.body.shape.arrays[0]
    else:
        points = np.array([tuple(v) for v in p.body.shape.vertices()])
    points = points @ p.matrix[:3, :3].T + p.matrix[:3, 3]
    return points[np.lexsort(points.round(4).T)]


def by_name(r) -> dict:
    return {p.name: p for p in r.pieces}


def reflected(points: np.ndarray, plane: str, shift: float = 0.0) -> np.ndarray:
    out = points.copy()
    k = PLANES[plane]
    out[:, k] = 2 * (-shift if plane == "xz" else shift) - out[:, k]
    return out[np.lexsort(out.round(4).T)]


def test_the_twin_is_the_exact_reflection_with_a_normal_pose_and_follows_every_change() -> None:
    for params in ({}, {"ancho": 52}, {"ancho": 28}):
        got = by_name(engine.make(SIDES, params))
        a, b = got["izquierda"], got["derecha"]
        assert np.linalg.det(b.matrix[:3, :3]) == pytest.approx(1)
        assert b.body.volume == pytest.approx(a.body.volume, rel=1e-9)
        assert np.allclose(world(b), reflected(world(a), "yz"), atol=1e-6)
        assert b.settings["material"] == "pla"


@pytest.mark.parametrize(("plane", "shift"), [("yz", 30), ("xz", 12), ("xy", -20)])
def test_the_plane_can_be_any_and_can_be_moved(plane: str, shift: float) -> None:
    source = SIDES.replace("across yz", f"across {plane} shift {shift} mm")
    source = source.replace("place marco at [0, 0, -10] mm", "place marco at [0, 200, -10] mm").replace("place izquierda on marco.cuerpo.top at [-40, 0] mm turn 15 deg",
                                                                                                         "place izquierda at [-40, 60, 5] mm dir [1, 2, 3] turn 15 deg")
    got = by_name(engine.make(source))
    assert np.allclose(world(got["derecha"]), reflected(world(got["izquierda"]), plane, shift), atol=1e-6)


def test_the_same_original_gives_the_same_shape_object() -> None:
    first, second = by_name(engine.make(SIDES)), by_name(engine.make(SIDES))
    assert first["derecha"].body.shape is second["derecha"].body.shape


def test_other_pieces_lean_on_the_twin_and_join_to_it() -> None:
    source = SIDES.replace("  place marco", '  piece tapa "Tapa" { cuerpo = add box [4, 4, 2] mm at [0, 0, 0] }\n  place marco', 1)
    source = source.rstrip("}") + '''  place tapa on derecha.placa.top at [5, 0] mm
  joint pega = fixed marco derecha
  joint giro = revolute derecha tapa on derecha.paso.side
}'''
    r = engine.make(source)
    got = by_name(r)
    assert got["tapa"].matrix[:3, 3] == pytest.approx([45, 0, 20])
    axis = next(j for j in r.joints if j.name == "giro")
    # El taladro de la izquierda mira a +X girado 15°; el de la derecha, a −X girado al revés.
    assert abs(np.dot(axis.axis, (-np.cos(np.radians(15)), np.sin(np.radians(15)), 0))) == pytest.approx(1)


def test_a_row_of_copies_has_a_row_of_twins() -> None:
    source = SIDES.replace("at [-40, 0] mm turn 15 deg", "at row([-65, 0] mm, [-25, 0] mm, 2)").replace("ancho = 40", "ancho = 22")
    got = by_name(engine.make(source))
    assert {"izquierda[0]", "izquierda[1]", "derecha[0]", "derecha[1]"} <= set(got)
    for k in (0, 1):
        assert np.allclose(world(got[f"derecha[{k}]"]), reflected(world(got[f"izquierda[{k}]"]), "yz"), atol=1e-6)


def test_a_twin_of_a_twin_makes_four() -> None:
    source = '''forgedown 1
assembly "Mesa" {
  material pla
  piece a "Pata" { p = add box [5, 8, 30] mm at [0, 0, 0]  }
  piece b "Pata b" mirror a across yz
  piece c "Pata c" mirror a across xz
  piece d "Pata d" mirror c across yz
  place a at [40, 25, 0] mm
}'''
    got = by_name(engine.make(source))
    assert [tuple(got[k].matrix[:2, 3].round(6)) for k in "abcd"] == [(40, 25), (-40, 25), (40, -25), (-40, -25)]


def test_a_sculpted_twin_is_a_sound_solid() -> None:
    source = '''forgedown 1
assembly "Guante" {
  material tpu
  piece uno "Uno" {
    palma = blob ellipsoid [40, 22, 18] mm at [0, 0, 0] mm detail 1.2 mm
    dedo = blob sphere 14 mm at [16, 8, 6] mm soft 3 mm
    paso = cut cylinder d 4 mm h 60 mm at [-8, 0, -30] mm
  }
  piece dos "Dos" mirror uno across yz
  place uno at [20, 0, 0] mm turn 20 deg
}'''
    got = by_name(engine.make(source))
    a, b = got["uno"], got["dos"]
    assert b.body.shape.volume == pytest.approx(a.body.shape.volume, rel=1e-9) and b.body.shape.volume > 0
    assert np.allclose(world(b), reflected(world(a), "yz"), atol=1e-4)
    assert len(b.body.shape.solids()) == 1
    assert [p.kind for p in b.body.shape.patches] == [p.kind for p in a.body.shape.patches]


def test_mirrored_helical_gears_change_hand_and_still_mesh() -> None:
    source = '''forgedown 1
assembly "Tren" {
  material pla
  piece a "A" { r = add gear module 2 mm teeth 18 h 8 mm helix 20 deg at [0, 0, 0] }
  piece b "B" { r = add gear module 2 mm teeth 24 h 8 mm helix -20 deg at [0, 0, 0] }
  piece c "C" mirror a across yz
  piece d "D" { r = add gear module 2 mm teeth 24 h 8 mm helix 20 deg at [0, 0, 0] }
  place a at [80, 0, 0] mm
  mesh uno = a.r b.r turn 90 deg
  mesh dos = c.r d.r turn 90 deg
}'''
    r = engine.make(source)
    got = by_name(r)
    assert got["c"].gears[0].helix == -got["a"].gears[0].helix
    placed = {k: moved(p.body, engine.transform(p.matrix)) for k, p in got.items()}
    touch = combine("keep", Body(placed["c"].shape), Body(placed["d"].shape))
    assert touch is None or touch.shape is None or touch.volume < 0.5


@pytest.mark.parametrize(("old", "new", "says"), [
    ("across yz", "", "le falta el plano"),
    ("across yz", "across zz", "no es un plano"),
    ("across yz", "across yz { c = add box [1, 1, 1] mm at [0, 0, 0] }", "no lleva pasos propios"),
    ("across yz", "across yz shift 10", "es una longitud"),
    ("mirror izquierda", "mirror izquerda", "¿Querías decir «izquierda»?"),
    ("mirror izquierda", "mirror derecha", "la original se escribe antes"),
    ("  place marco", "  place derecha at [0, 0, 0]\n  place marco", "no lleva place"),
    ("    placa = add", "    supply buy\n    placa = add", "no la venden en espejo"),
])
def test_what_does_not_fit_is_said(old: str, new: str, says: str) -> None:
    with pytest.raises(A3DError) as e:
        engine.make(SIDES.replace(old, new, 1))
    assert says in e.value.message, e.value.message


def test_a_thread_or_a_text_in_a_twin_is_warned() -> None:
    source = SIDES.replace("    oreja =", '    marca = add text "Hola" size 6 mm h 1 mm on placa.front\n    oreja =')
    assert any("se lee al revés" in n for n in engine.make(source).notes)


def test_in_the_project_changing_one_side_changes_the_other_and_undo_brings_both_back(rt, run) -> None:
    made = run("forge.create", source=SIDES)
    ids = {x["piece"]: x["part"] for x in made["pieces"]}
    volume = lambda k: rt.project.document.geometries[rt.project.document.parts[ids[k]].geometry].volume  # noqa: E731
    before = volume("derecha")
    assert volume("izquierda") == pytest.approx(before)
    done = run("forge.edit", part=ids["derecha"], params={"ancho": 50})
    assert {x["piece"] for x in done["pieces"]} >= {"izquierda", "derecha"}
    assert volume("derecha") == pytest.approx(volume("izquierda")) and volume("derecha") > before + 900
    # También un paso nuevo en la original
    run("forge.edit", part=ids["izquierda"], edits=[{"piece": "izquierda", "old": "paso = hole 3 mm on oreja.end", "new": "paso = hole 3 mm on oreja.end\n    bola = add sphere d 6 mm at [0, -4, 10] mm"}])
    assert volume("derecha") == pytest.approx(volume("izquierda")) and volume("derecha") > before + 950
    assert run("forge.read", part=ids["derecha"], piece="derecha")["source"] == 'piece derecha "Derecha" mirror izquierda across yz'
    run("project.undo")
    run("project.undo")
    assert volume("derecha") == pytest.approx(before) == pytest.approx(volume("izquierda"))
