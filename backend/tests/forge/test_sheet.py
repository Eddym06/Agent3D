"""Chapa: base de grosor constante, pestañas dobladas, alivios y desplegado con su cuenta a mano."""

from __future__ import annotations

import math

import numpy as np
import pytest

from agent3d.core.errors import A3DError
from agent3d.plugins.forge import engine, helping
from agent3d.plugins.forge.ops.sheet import DEFAULT_K
from agent3d.plugins.retouch import solid


def make(body: str, params=None, **more):
    return engine.make(f'forgedown 1\npart "Prueba" {{\n{body}\n}}', params, **more)


def fails(body: str, **more) -> A3DError:
    with pytest.raises(A3DError) as e:
        make(body, **more)
    return e.value


def _thick(shape, start, direction) -> float:
    marks = sorted(float(x) for x in solid.crossings(shape, np.array(start, float), np.array(direction, float)) if abs(float(x)) > 1e-7)
    assert len(marks) >= 2, marks
    return marks[1] - marks[0]


def bend_cross(radius: float, thickness: float, length: float, angle: float) -> float:
    """Área de la sección de una pestaña: el sector del pliegue más el tramo recto."""
    theta = math.radians(angle)
    return theta / 2 * ((radius + thickness) ** 2 - radius**2) + length * thickness


# --- Cuentas hechas a mano ---------------------------------------------------------------------------


def test_one_angle_matches_the_hand_count():
    r = make("""base = sheet [80, 50] mm thickness 2 mm k 0.4 at [0, 0, 0]
pestana = bend base.side[0] angle 90 deg length 20 mm radius 3 mm
plano = unfold""")
    radius, thickness, length, angle = 3.0, 2.0, 20.0, 90.0
    allowance = math.radians(angle) * (radius + 0.4 * thickness)
    arm = length + allowance
    assert r.body.volume == pytest.approx(80 * 50 * thickness + 80 * bend_cross(radius, thickness, length, angle), rel=1e-9)

    data = r.flat["plano"]
    assert data["draft"] is True and data["k"] == 0.4 and data["thickness_mm"] == 2.0
    assert data["area_mm2"] == pytest.approx(80 * 50 + 80 * arm, rel=1e-9)
    assert data["size_mm"] == pytest.approx([80.0, 50.0 + arm], abs=1e-5)
    assert data["bounds"] == pytest.approx([-40.0, -25.0 - arm, 40.0, 25.0], abs=1e-5)
    assert len(data["bends"]) == 1
    fold = data["bends"][0]
    assert fold["angle_deg"] == 90.0 and fold["radius_mm"] == 3.0 and fold["length_mm"] == 20.0
    assert fold["allowance_mm"] == pytest.approx(allowance)
    edge = sorted(tuple(point) for point in fold["edge"])
    assert [v for point in edge for v in point] == pytest.approx([-40.0, -25.0, 40.0, -25.0])
    assert fold["line"][0][0] == pytest.approx(-40.0) and fold["line"][1][0] == pytest.approx(40.0)
    assert fold["line"][0][1] == pytest.approx(-25.0 - allowance / 2)
    assert all(segment["kind"] == "line" for segment in data["contour"])
    assert any("borrador" in note for note in r.notes)
    assert "por defecto 0.4" in helping.topic("sheet")


def test_open_box_matches_the_hand_count_and_keeps_its_thickness():
    r = make("""base = sheet [60, 40] mm thickness 2 mm k 0.4 at [0, 0, 0]
frente = bend base.side[0] angle 90 deg length 15 mm radius 2 mm
derecha = bend base.side[1] angle 90 deg length 15 mm radius 2 mm
atras = bend base.side[2] angle 90 deg length 15 mm radius 2 mm
izquierda = bend base.side[3] angle 90 deg length 15 mm radius 2 mm
plano = unfold""")
    thickness, radius, length, k = 2.0, 2.0, 15.0, 0.4
    allowance = math.radians(90) * (radius + k * thickness)
    arm = length + allowance
    cross = bend_cross(radius, thickness, length, 90)
    assert r.body.volume == pytest.approx(60 * 40 * thickness + (2 * 60 + 2 * 40) * cross, rel=1e-9)

    data = r.flat["plano"]
    assert data["area_mm2"] == pytest.approx(60 * 40 + (2 * 60 + 2 * 40) * arm, rel=1e-9)
    assert data["size_mm"] == pytest.approx([60 + 2 * arm, 40 + 2 * arm], abs=1e-5)
    assert len(data["bends"]) == 4 and all(b["angle_deg"] == 90 for b in data["bends"])
    for b in data["bends"]:
        assert b["allowance_mm"] == pytest.approx(allowance)

    shape = r.body.shape
    assert _thick(shape, (-10, -5, -5), (0, 0, 1)) == pytest.approx(2.0)
    assert _thick(shape, (0, -30, 10), (0, 1, 0)) == pytest.approx(2.0)
    assert _thick(shape, (30, 0, 10), (-1, 0, 0)) == pytest.approx(2.0)
    assert _thick(shape, (0, 30, 10), (0, -1, 0)) == pytest.approx(2.0)
    assert _thick(shape, (-30, 0, 10), (1, 0, 0)) == pytest.approx(2.0)


def test_corner_reliefs_cut_the_flat_blank_and_the_piece():
    r = make("""base = sheet [60, 40] mm thickness 2 mm k 0.4 at [0, 0, 0]
a1 = relief base.side[0] & base.side[1] d 8 mm
a2 = relief base.side[1] & base.side[2] d 8 mm
a3 = relief base.side[2] & base.side[3] d 8 mm
a4 = relief base.side[3] & base.side[0] d 8 mm
frente = bend base.side[0] angle 90 deg length 15 mm radius 2 mm
derecha = bend base.side[1] angle 90 deg length 15 mm radius 2 mm
atras = bend base.side[2] angle 90 deg length 15 mm radius 2 mm
izquierda = bend base.side[3] angle 90 deg length 15 mm radius 2 mm
plano = unfold""")
    width, depth, thickness, radius, length, k, cut = 60.0, 40.0, 2.0, 2.0, 15.0, 0.4, 4.0
    allowance = math.pi / 2 * (radius + k * thickness)
    arm = length + allowance
    area = width * depth - math.pi * cut**2 + (2 * (width - 2 * cut) + 2 * (depth - 2 * cut)) * arm
    volume = width * depth * thickness - math.pi * cut**2 * thickness + (2 * (width - 2 * cut) + 2 * (depth - 2 * cut)) * bend_cross(radius, thickness, length, 90)
    assert r.body.volume == pytest.approx(volume, rel=1e-9)
    data = r.flat["plano"]
    assert data["area_mm2"] == pytest.approx(area, rel=1e-9)
    arcs = [segment for segment in data["contour"] if segment["kind"] == "arc"]
    assert len(arcs) == 4 and all(arc["radius"] == pytest.approx(4.0) for arc in arcs)
    corners = sorted(tuple(arc["center"]) for arc in arcs)
    assert corners == [(-30.0, -20.0), (-30.0, 20.0), (30.0, -20.0), (30.0, 20.0)]
    assert len(data["reliefs"]) == 4


def test_holes_before_and_after_bending_and_names_that_survive():
    r = make("""base = sheet [60, 40] mm thickness 2 mm k 0.4 at [0, 0, 0]
hueco = hole 4 mm on base.top at [-10, 0] mm
alivio = relief base.side[0] & base.side[1] d 8 mm
frente = bend base.side[0] angle 90 deg length 15 mm radius 2 mm
taladro = hole 3 mm on frente.outer at [0, 0] mm
plano = unfold""")
    radius, thickness, length, cut, width = 2.0, 2.0, 15.0, 4.0, 60.0 - 4.0
    cross = bend_cross(radius, thickness, length, 90)
    want = 60 * 40 * thickness - math.pi * cut**2 / 4 * thickness - math.pi * 2.0**2 * thickness + width * cross - math.pi * 1.5**2 * thickness
    assert r.body.volume == pytest.approx(want, rel=1e-6)
    assert r.body.find("base", "top") and all(x.faces for x in r.body.find("base", "top"))
    assert r.body.find("hueco", "side") and all(x.faces for x in r.body.find("hueco", "side"))
    labels = r.body.labels("frente")
    assert {"outer", "inner", "end", "bend", "bend_in", "bend_out"} <= set(labels)
    assert r.body.find("frente", "outer") and all(x.faces for x in r.body.find("frente", "outer"))
    assert r.body.find("taladro", "side") and all(x.faces for x in r.body.find("taladro", "side"))


def test_unfold_k_override_and_default():
    plain = make("""base = sheet [80, 50] mm thickness 2 mm at [0, 0, 0]
pestana = bend base.side[0] angle 90 deg length 20 mm radius 3 mm
plano = unfold""")
    assert plain.flat["plano"]["k"] == DEFAULT_K == 0.4
    assert plain.flat["plano"]["bends"][0]["allowance_mm"] == pytest.approx(math.pi / 2 * (3 + DEFAULT_K * 2))
    other = make("""base = sheet [80, 50] mm thickness 2 mm k 0.4 at [0, 0, 0]
pestana = bend base.side[0] angle 90 deg length 20 mm radius 3 mm
plano = unfold k 0.5""")
    assert other.flat["plano"]["k"] == 0.5
    assert other.flat["plano"]["bends"][0]["allowance_mm"] == pytest.approx(math.pi / 2 * (3 + 0.5 * 2))
    assert other.body.volume == pytest.approx(plain.body.volume)


def test_units_asymmetry_scale_and_orientation():
    source = """b = sheet [7 cm, 30 mm] thickness 0.2 cm at [0, 0, 0]
a = bend b.side[0] angle 90 deg length 12 mm radius 2 mm
p = unfold"""
    plain = make(source)
    want = 70 * 30 * 2 + 70 * bend_cross(2, 2, 12, 90)
    assert plain.body.volume == pytest.approx(want, rel=1e-9)
    box = plain.body.shape.bounding_box()
    assert (box.min.X, box.min.Y, box.min.Z) == pytest.approx((-35.0, -19.0, 0.0), abs=1e-4)
    assert (box.max.X, box.max.Y, box.max.Z) == pytest.approx((35.0, 15.0, 16.0), abs=1e-4)
    assert plain.flat["p"]["size_mm"] == pytest.approx([70.0, 30.0 + 12.0 + math.pi / 2 * (2 + 0.4 * 2)], abs=1e-4)

    flipped = make(source.replace("at [0, 0, 0]", "at [10, -5, 3] mm dir -z"))
    assert flipped.body.volume == pytest.approx(want, rel=1e-9)
    box = flipped.body.shape.bounding_box()
    assert (box.min.X, box.min.Y, box.min.Z) == pytest.approx((-25.0, -20.0, -13.0), abs=1e-4)
    assert (box.max.X, box.max.Y, box.max.Z) == pytest.approx((45.0, 14.0, 3.0), abs=1e-4)
    assert flipped.flat["p"]["size_mm"] == pytest.approx(plain.flat["p"]["size_mm"])

    turned = make(source.replace("at [0, 0, 0]", "at [10, -5, 3] mm turn 90 deg"))
    assert turned.body.volume == pytest.approx(want, rel=1e-9)
    assert turned.flat["p"]["size_mm"] == pytest.approx(plain.flat["p"]["size_mm"])

    scaled = make(source.replace("[7 cm, 30 mm]", "[14 cm, 60 mm]").replace("0.2 cm", "0.4 cm").replace("length 12 mm", "length 24 mm").replace("radius 2 mm", "radius 4 mm"))
    assert scaled.body.volume == pytest.approx(want * 8, rel=1e-9)
    assert scaled.flat["p"]["size_mm"] == pytest.approx([v * 2 for v in plain.flat["p"]["size_mm"]], abs=1e-4)


# --- Lo imposible ------------------------------------------------------------------------------------


def test_a_tab_shorter_than_the_minimum_is_refused():
    e = fails("""base = sheet [40, 30] mm thickness 2 mm at [0, 0, 0]
p = bend base.side[0] angle 90 deg length 5 mm radius 2 mm""")
    assert "necesita al menos 6 mm" in e.message
    assert "Alarga" in e.hint


def test_colliding_tabs_are_refused():
    e = fails("""base = sheet [60, 20] mm thickness 2 mm at [0, 0, 0]
a = bend base.side[0] angle 180 deg length 20 mm radius 1 mm
b = bend base.side[2] angle 180 deg length 20 mm radius 1 mm""")
    assert "choca" in e.message and "solapan" in e.message
    assert "alivio" in e.hint


def test_two_thicknesses_in_one_piece_are_refused():
    e = fails("""base = sheet [60, 20] mm thickness 2 mm at [0, 0, 0]
b = add box [10, 10, 3] mm on base.top""")
    assert "chapa de 2 mm" in e.message and "no se le suman" in e.message
    e = fails("""base = sheet [60, 20] mm thickness 2 mm at [0, 0, 0]
b = sheet [10, 10] mm thickness 3 mm at [0, 0, 0]""")
    assert "un solo grosor" in e.message


def test_bad_reliefs_bends_and_unfolds_are_refused():
    e = fails("""base = sheet [60, 20] mm thickness 2 mm at [0, 0, 0]
r = relief base.side[0] & base.side[1] d 40 mm""")
    assert "no cabe" in e.message
    e = fails("""base = sheet [60, 20] mm thickness 2 mm at [0, 0, 0]
a = bend base.side[0] angle 90 deg length 10 mm radius 1 mm
r = relief base.side[1] & base.side[2] d 4 mm""")
    assert "antes de doblar" in e.message
    e = fails("""base = sheet [60, 20] mm thickness 2 mm at [0, 0, 0]
a = bend base.side[0] angle 90 deg length 10 mm radius 1 mm width 70 mm""")
    assert "de ancho" in e.message and "solo tiene" in e.message
    e = fails("""base = sheet [60, 20] mm thickness 2 mm at [0, 0, 0]
a = bend base.side[0] angle 90 deg length 10 mm radius 1 mm width 20 mm shift 25 mm""")
    assert "se sale del canto" in e.message
    assert "necesita una chapa" in fails("b = add box [10, 10, 2] mm at [0, 0, 0]\na = bend b.side[0] angle 90 deg length 10 mm radius 1 mm").message
    assert "necesita una chapa" in fails("b = add box [10, 10, 2] mm at [0, 0, 0]\np = unfold").message
    assert "entre 0 y 180" in fails("""base = sheet [60, 20] mm thickness 2 mm at [0, 0, 0]
a = bend base.side[0] angle 0 deg length 10 mm radius 1 mm""").message
    assert "entre 0 y 1" in fails("""base = sheet [60, 20] mm thickness 2 mm at [0, 0, 0]
p = unfold k 1.5""").message


# --- El desplegado sale de la pieza real (revisión) ---------------------------------------------------

ANGLE = """forgedown 1
part "Escuadra" {
  base = sheet [80, 50] mm thickness 2 mm k 0.4 at [0, 0, 0] %s
  frente = bend base.side[0] angle %s deg length 20 mm radius 3 mm %s
  %s
  plano = unfold
}"""


def _flat(where="", angle=90, more="", steps=""):
    return engine.make(ANGLE % (where, angle, more, steps)).flat["plano"]


def _circles(flat):
    return sorted((*x["center"], x["radius"]) for h in flat["holes"] for x in h if x["kind"] == "circle")


@pytest.mark.parametrize(("where", "angle", "more"), [("", 90, ""), ("", 90, "down"), ("", 35, ""), ("", 140, "down"), ("turn 30 deg", 90, "")])
def test_holes_land_where_they_must_be_drilled(where, angle, more):
    """Cuenta a mano: el centro de la pestaña queda a (arco neutro + medio largo) del canto, esté doblada como esté."""
    flat = _flat(where, angle, more, "a = hole 5 mm on base.top at [-20, 10] mm\n  b = hole 4 mm on frente.outer at [0, 0]")
    arc = math.radians(angle) * (3 + 0.4 * 2)
    (x1, y1, r1), (x2, y2, r2) = _circles(flat)
    turn = math.radians(-30) if where else 0.0  # `at` va en los ejes del diseño y el plano, en los de la chapa
    want = (-20 * math.cos(turn) - 10 * math.sin(turn), -20 * math.sin(turn) + 10 * math.cos(turn), 2.5)
    assert (x1, y1, r1) == pytest.approx(want, abs=1e-4)
    assert (x2, y2, r2) == pytest.approx((0, -25 - arc - 10, 2), abs=1e-4)
    assert flat["area_mm2"] == pytest.approx(80 * (50 + arc + 20) - math.pi * (2.5**2 + 2**2), abs=1e-2)
    assert "cut_bends" not in flat


def test_an_off_centre_hole_is_not_mirrored():
    """A lo largo del canto y hacia el extremo libre: un desplegado del revés se nota aquí."""
    out = engine.make(ANGLE % ("", 90, "", "b = cut cylinder d 4 mm h 10 mm at [25, -35, 17] mm dir y"))
    (x, y, _), = _circles(out.flat["plano"])
    arc = math.pi / 2 * 3.8
    # La pestaña recta empieza a 5 mm de altura (grosor + radio): z = 17 son 12 mm de los 20
    assert (x, y) == pytest.approx((25, -25 - arc - 12), abs=1e-4)


def test_a_notch_changes_the_contour_and_a_cut_on_the_bend_is_told():
    notch = _flat(steps="n = cut box [10, 10, 10] mm at [0, 25, -1] mm")
    assert not notch["holes"] and notch["area_mm2"] == pytest.approx(80 * (70 + math.pi / 2 * 3.8) - 50, abs=1e-2)
    out = engine.make(ANGLE % ("", 90, "", "n = cut cylinder d 6 mm h 20 mm at [0, -27, -5] mm"))
    assert out.flat["plano"]["cut_bends"] == ["frente"] and any("atraviesa el pliegue" in n for n in out.notes)


def test_a_copied_flange_cannot_be_unfolded_in_silence():
    with pytest.raises(A3DError) as e:
        engine.make(ANGLE % ("", 90, "", "otra = mirror frente across xz"))
    assert "bend" in (e.value.hint or "") or "chapa" in e.value.message
