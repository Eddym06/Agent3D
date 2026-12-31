"""Piezas largas: un perfil que sigue un recorrido. Las cuentas son a mano: largo de un arco, y volumen = sección × largo."""

from __future__ import annotations

import json
import math
import re
from pathlib import Path

import numpy as np
import pytest
from build123d import CenterOf

from agent3d.core.errors import A3DError
from agent3d.plugins.cables.path import curve
from agent3d.plugins.forge import engine, helping

PI = math.pi
BOW = "through [[0, 0, 0], [40, 0, 25], [80, 0, 0]] mm"


def one(line: str, before: str = "", material: str = ""):
    return engine.make(f'forgedown 1\npart "P" {{\n{f"material {material}" if material else ""}\n{before}\ns = add strand {line}\n}}')


def route(r, name: str = "s"):
    steps = r.steps if hasattr(r, "body") and not hasattr(r, "pieces") else [x for p in r.pieces for x in p.steps]
    return next(x["route"] for x in steps if x["name"].split(".")[-1] == name)


def refused(line: str, before: str = "") -> tuple[str, str]:
    with pytest.raises(A3DError) as e:
        one(line, before)
    return e.value.message, e.value.hint or ""


def named(r, face: str):
    return [x for x in r.body.roots if any(n.split("|")[1] == face for n in x.names)]


# --- Perfiles ---------------------------------------------------------------------------------------

AREAS = {
    "round d 5 mm": PI * 2.5**2,
    "tube d 12 mm wall 2 mm": PI * (36 - 16),
    "flat wide 20 mm thick 2 mm r 0.5 mm": 40 - (4 - PI) * 0.25,
    "flat wide 20 mm thick 2 mm r 1 mm": 36 + PI,
    "oval wide 14 mm thick 8 mm": PI * 7 * 4,
    "square wide 5 mm": 25,
    "rect wide 10 mm thick 4 mm": 40,
    "hex wide 6 mm": 6 * 9 * math.tan(PI / 6),
    "dshape wide 10 mm high 5 mm": PI * 25 / 2,
    "dshape wide 10 mm high 8 mm": 30 + PI * 25 / 2,
    "channel wide 12 mm high 8 mm wall 1.5 mm": 12 * 1.5 + 2 * 6.5 * 1.5,
    "angle wide 12 mm high 10 mm wall 2 mm": 24 + 16,
}


@pytest.mark.parametrize("profile", AREAS)
def test_a_steady_section_weighs_section_by_length(profile):
    straight = one(f"{profile} through [[0, 0, 0], [0, 30, 40]] mm")
    assert route(straight)["length_mm"] == 50 and route(straight)["min_radius_mm"] is None
    assert straight.body.volume == pytest.approx(AREAS[profile] * 50, rel=1e-6)
    bent = one(f"{profile} {BOW}")
    assert bent.body.volume == pytest.approx(AREAS[profile] * route(bent)["length_mm"], rel=3e-4)
    assert bent.body.shape.is_valid and len(bent.body.shape.solids()) == 1
    for face in ("start", "end", "sides"):
        assert named(bent, face)


def test_a_drawing_with_holes_is_a_profile():
    r = one("profile mio through [[0, 0, 0], [60, 0, 0], [60, 40, 0], [0, 40, 0]] mm bend 12 mm closed", "f = rect [8, 6] mm r 1 mm\ng = circle d 3 mm\nmio = minus f g")
    long = 2 * (36 + 16) + 2 * PI * 12
    assert route(r)["length_mm"] == pytest.approx(long, abs=1e-3) and route(r)["closed"]
    assert r.body.volume == pytest.approx((48 - (4 - PI) - PI * 2.25) * long, rel=1e-4)
    assert not named(r, "start")


def test_a_drawing_off_its_origin_goes_beside_the_path():
    r = one("profile mio through [[30, 0, 0], [0, 30, 0], [-30, 0, 0]] mm up z", "mio = rect [4, 2] mm at [5, 0]")
    out, into = PI * 35 * 8, PI * 25 * 8  # Pappus: el centro del dibujo va a 35 o a 25 mm del eje, según de qué lado queda la x
    assert min(abs(r.body.volume - out), abs(r.body.volume - into)) < 0.5


@pytest.mark.parametrize("n", [2, 3, 5])
def test_a_rope_is_one_solid_of_twisted_strands(n):
    r = one(f"rope d 8 mm strands {n} pitch 25 mm {BOW}")
    assert len(r.body.shape.solids()) == 1 and r.body.shape.is_valid
    assert 0.4 * PI * 16 < r.body.volume / route(r)["length_mm"] < 0.95 * PI * 16
    assert len(named(r, "sides")) == n and f"{n} cabos" in r.steps[-1]["text"]
    box = one(f"rope d 8 mm strands {n} pitch 25 mm through [[0, 0, 0], [0, 0, 100]] mm").body.shape.bounding_box()
    assert box.max.X <= 4.001 and box.max.X > 3.9


# --- Recorrido --------------------------------------------------------------------------------------


@pytest.mark.parametrize(("degrees", "many"), [(90, 3), (180, 3), (180, 4), (270, 5)])
def test_a_known_arc_measures_what_the_formula_says(degrees, many):
    points = [[round(30 * math.cos(math.radians(degrees * i / (many - 1))), 6), round(30 * math.sin(math.radians(degrees * i / (many - 1))), 6), 0] for i in range(many)]
    r = one(f"round d 4 mm through {points} mm")
    assert route(r)["length_mm"] == pytest.approx(math.radians(degrees) * 30, rel=2e-4)
    assert route(r)["min_radius_mm"] == pytest.approx(30, rel=0.015)
    assert r.body.volume == pytest.approx(4 * PI * math.radians(degrees) * 30, rel=3e-4)


def test_a_ring_closes_without_a_mark():
    r = one("round d 4 mm through [[30, 0, 0], [0, 30, 0], [-30, 0, 0], [0, -30, 0]] mm closed")
    assert route(r)["length_mm"] == pytest.approx(2 * PI * 30, rel=2e-4)
    assert r.body.volume == pytest.approx(2 * PI**2 * 30 * 4, rel=3e-4)
    same = one("round d 4 mm through [[30, 0, 0], [0, 30, 0], [-30, 0, 0], [0, -30, 0], [30, 0, 0]] mm")
    assert same.body.volume == pytest.approx(r.body.volume) and route(same)["closed"]


def test_straight_runs_with_round_corners():
    r = one("round d 4 mm bend 10 mm through [[0, 0, 0], [50, 0, 0], [50, 0, 40]] mm")
    long = 40 + 30 + PI / 2 * 10
    assert route(r)["length_mm"] == pytest.approx(long, abs=1e-3) and route(r)["min_radius_mm"] == 10
    tube = engine.make('forgedown 1\npart "P" {\ns = add tube [[0, 0, 0], [50, 0, 0], [50, 0, 40]] mm d 4 mm bend 10 mm at [0, 0, 0]\n}')
    assert r.body.volume == pytest.approx(tube.body.volume, rel=1e-6)


def test_the_curve_goes_through_its_points_in_space():
    points = [(0, 0, 0), (30, 20, 10), (60, -10, 25), (90, 10, 0)]
    r = one(f"round d 3 mm through {[list(p) for p in points]} mm")
    from build123d import Vector
    assert all(r.body.shape.is_inside(Vector(*p)) for p in points[1:-1])


def test_belts_touch_their_pulleys():
    r = one("flat wide 10 mm thick 2 mm through [around([0, 0, 0] mm, 20 mm), around([100, 0, 0] mm, 10 mm)] closed")
    a, b, d = 21, 11, 100  # El centro de la banda va a medio grosor de la polea
    lean = math.asin((a - b) / d)
    long = 2 * d * math.cos(lean) + a * (PI + 2 * lean) + b * (PI - 2 * lean)
    assert route(r)["length_mm"] == pytest.approx(long, abs=2e-3)


# --- Medidas y orientación --------------------------------------------------------------------------


def test_sizes_change_along_the_way():
    cone = one("round d [10, 5] mm through [[0, 0, 0], [0, 0, 40]] mm")
    assert cone.body.volume == pytest.approx(PI * 40 / 3 * (25 + 12.5 + 6.25), rel=1e-4)
    mouth = one("tube d [18, 12, 12] mm wall 2 mm through [[0, 0, 0], [20, 0, 0], [80, 0, 0]] mm")
    box = mouth.body.shape.bounding_box()
    assert box.size.Z == pytest.approx(18, abs=0.01)
    assert "3 medidas" in refused("round d [4, 3, 2] mm through [[0, 0, 0], [40, 0, 25], [80, 0, 0], [99, 0, 0]] mm")[0]


def test_a_ribbon_bends_the_easy_way_unless_told():
    flat = one(f"flat wide 20 mm thick 2 mm {BOW}").body.shape.bounding_box()
    edge = one("flat wide 20 mm thick 2 mm edge through [[0, 0, 0], [40, 0, 15], [80, 0, 0]] mm").body.shape.bounding_box()
    assert flat.size.Y == pytest.approx(20, abs=0.01) and edge.size.Y == pytest.approx(2, abs=0.01)
    up = one("flat wide 20 mm thick 2 mm up y through [[0, 0, 0], [80, 0, 0]] mm").body.shape.bounding_box()
    assert up.size.Y == pytest.approx(2, abs=0.01)


def test_a_twist_turns_the_far_end():
    r = one("flat wide 20 mm thick 2 mm twist 90 deg up z through [[0, 0, 0], [100, 0, 0]] mm")
    ends = {k: named(r, k)[0].faces[0].bounding_box().size for k in ("start", "end")}
    assert ends["start"].Y == pytest.approx(20, abs=0.01) and ends["end"].Z == pytest.approx(20, abs=0.01)
    assert r.body.volume == pytest.approx((40 - (4 - PI) * 0.25) * 100, rel=1e-3)
    parts = one("square wide 5 mm twist [0, 90, 90] deg through [[0, 0, 0], [50, 0, 0], [100, 0, 0]] mm")
    assert parts.body.volume == pytest.approx(2500, rel=1e-3)
    assert "2 ángulos" in refused(f"square wide 5 mm twist [0, 90] deg {BOW}")[0]


# --- Largo ------------------------------------------------------------------------------------------


def test_the_length_can_be_fixed():
    r = one(f"flat wide 20 mm thick 2 mm length 110 mm {BOW}")
    assert route(r)["length_mm"] == pytest.approx(110, abs=0.01)
    ends = [named(r, k)[0].center for k in ("start", "end")]
    assert np.allclose(ends, [(0, 0, 0), (80, 0, 0)], atol=1e-6)
    message, _ = refused(f"round d 3 mm length 60 mm {BOW}")
    assert "80" in message and "20" in message  # Entre los extremos hay 80 mm: faltan 20


def test_it_hangs_between_two_ends():
    r = one("round d 3 mm hang length 100 mm through [[0, 0, 50], [80, 0, 50]] mm")
    assert route(r)["length_mm"] == pytest.approx(100, abs=0.01) and route(r)["draft"]
    # Catenaria: 2a·senh(40/a) = 100, y cuelga a·(cosh(40/a) − 1)
    low, high = 10.0, 1000.0
    for _ in range(80):
        a = (low + high) / 2
        low, high = (a, high) if 2 * a * math.sinh(40 / a) > 100 else (low, a)
    assert 50 - r.body.shape.bounding_box().min.Z == pytest.approx(a * (math.cosh(40 / a) - 1) + 1.5, abs=0.02)
    assert any("aproximada" in n for n in r.notes)
    assert "length" in refused("round d 3 mm hang through [[0, 0, 0], [80, 0, 0]] mm")[0]


# --- Errores ----------------------------------------------------------------------------------------


def test_it_says_where_it_crosses_itself():
    message, hint = refused("round d 6 mm through [[0, 0, 0], [60, 60, 0], [90, 20, 0], [40, 0, 0], [20, 70, 0]] mm")
    where = [float(x.replace(",", ".")) for x in re.findall(r"-?\d+(?:\.\d+)?", message.split("en [")[1])[:2]]
    assert "cruza" in message and 5 < where[0] < 60 and 5 < where[1] < 60 and hint


def test_it_says_what_would_fit_a_tight_curve():
    message, hint = refused("round d 24 mm through [[0, 0, 0], [10, 0, 10], [20, 0, 0]] mm")
    assert "cerrada" in message and "necesita" in message
    fits = float(re.search(r"d ([\d,.]+) mm", hint).group(1).replace(",", "."))
    assert one(f"round d {fits} mm through [[0, 0, 0], [10, 0, 10], [20, 0, 0]] mm").body.volume > 0
    with pytest.raises(A3DError):
        one(f"round d {fits * 1.06} mm through [[0, 0, 0], [10, 0, 10], [20, 0, 0]] mm")


@pytest.mark.parametrize(("line", "said"), [
    (f"round {BOW}", "le falta «d»"),
    (f"round d 3 mm wall 1 mm {BOW}", "no lleva «wall»"),
    (f"tube d 6 mm wall 3 mm {BOW}", "no queda hueco"),
    (f"flat wide 10 mm thick 2 mm r 3 mm {BOW}", "no cabe"),
    (f"rope d 8 mm strands 1 {BOW}", "de 2 a 12 cabos"),
    (f"rope d 8 mm pitch 5 mm {BOW}", "de través"),
    (f"round d 3 mm pitch 5 mm {BOW}", "es de una cuerda"),
    (BOW, "falta el perfil"),
])
def test_wrong_measures_are_explained(line, said):
    message, hint = refused(line)
    assert said in message and hint


def test_it_warns_when_bending_it_would_spoil_the_material():
    assert any("Radio" in n and "Acero" in n for n in one(f"round d 3 mm {BOW}", material="steel").notes)
    assert not one(f"round d 3 mm {BOW}", material="rubber").notes
    assert not one(f"round d 3 mm {BOW}").notes  # Sin material no se sabe


# --- En un conjunto ---------------------------------------------------------------------------------

SET = """forgedown 1
assembly "Conjunto" {{
  material petg
  param sep = 100 mm in 60..200
  piece a "A" {{ c = add box [40, 6, 40] mm at [0, 0, 0]
    h = cut cylinder d 6 mm on c.front }}
  piece b "B" {{ c = add box [40, 6, 40] mm at [0, 0, 0]
    r = cut box [6, 20, 10] mm on c.top at [0, 0] mm }}
  piece grande "Grande" {{ r = add cylinder d 40 mm h 12 mm at [0, 0, 0] }}
  piece chica "Chica" {{ r = add cylinder d 20 mm h 12 mm at [0, 0, 0] }}
  piece larga "Larga" {{ s = add strand {line} }}
{places}
}}"""
PLACES = """  place a at [0, 0, 0]
  place b at [0, 80, 0] mm
  place grande at [200, 0, 0] mm
  place chica at [200 mm + sep, 0, 0]"""


def together(line: str, places: str = PLACES, **params):
    return engine.make(SET.format(line=line, places=places), params)


def wrong(line: str, places: str = PLACES) -> str:
    with pytest.raises(A3DError) as e:
        together(line, places)
    return e.value.message


def test_it_crosses_holes_and_slots():
    r = together("rope d 4 mm through [[0, -30, 40] mm, a.h.side, [10, 40, 30] mm, b.r, [0, 120, 20] mm]")
    assert not any("se cortan" in n for n in r.notes)
    larga = next(p for p in r.pieces if p.name == "larga").body.shape
    from build123d import Vector
    assert larga.is_inside(Vector(0, 0, 20))  # Por el centro del agujero


def test_a_belt_follows_its_pulleys_when_a_measure_changes():
    line = "flat wide 10 mm thick 2 mm through [around(grande.r.side), around(chica.r.side)] closed"
    for sep in (100, 150):
        lean = math.asin(10 / sep)
        assert route(together(line, sep=sep))["length_mm"] == pytest.approx(2 * sep * math.cos(lean) + 21 * (PI + 2 * lean) + 11 * (PI - 2 * lean), abs=2e-3)


def test_mistakes_between_pieces_are_explained():
    ok = "round d 3 mm through [a.h.side, b.c.front]"
    assert together(ok)
    assert "no lleva place" in wrong(ok, PLACES + "\n  place larga at [0, 0, 0]")
    assert "le falta su place" in wrong(ok, PLACES.replace("  place b at [0, 80, 0] mm\n", ""))
    assert "se cortan" in wrong("round d 3 mm through [[0, -30, 5] mm, [0, 120, 5] mm]", PLACES + "\n  place larga at [0, 0, 0]")
    assert "no es un cilindro" in wrong("round d 3 mm through [around(a.c.top), around(chica.r.side)] closed")
    loop = SET.replace("{places}", '  piece otra "Otra" {{ s = add strand round d 2 mm through [larga.s.end, [0, 0, 90] mm] }}\n{places}')
    with pytest.raises(A3DError, match="depende de sí mismo"):
        engine.make(loop.format(line="round d 3 mm through [a.h.side, otra.s.end]", places=PLACES))


# --- Lo que ya había --------------------------------------------------------------------------------

BEFORE = json.loads(Path(__file__).with_name("routes_before.json").read_text(encoding="utf-8"))


@pytest.mark.parametrize("name", BEFORE["solids"])
def test_tubes_sweeps_and_coils_give_the_same_shape(name):
    """Medidas tomadas en main antes de unir los recorridos."""
    old = BEFORE["solids"][name]
    b = engine.make(f'forgedown 1\npart "P" {{\n  a = {old["line"]} at [0, 0, 0]\n}}').body
    box = b.shape.bounding_box()
    assert [b.volume, b.shape.area] == pytest.approx([old["volume"], old["area"]], rel=1e-8)
    assert np.allclose([*box.min, *box.max], [*old["low"], *old["high"]], atol=1e-5)
    assert sorted(sorted(n.split("|")[1] for n in root.names) for root in b.roots) == sorted(old["names"])
    # El centro de masa de cada cara: el punto que da `center` cae en la costura, y cada sistema la pone en un lado
    now = [[*f.center(CenterOf.MASS), f.area] for f in b.shape.faces()]
    assert len(now) == len(old["faces"])
    for center, area in old["faces"]:
        assert min(np.abs(np.array(f) - [*center, area]).max() for f in now) < 1e-4


def test_cables_follow_the_same_curve():
    for old in BEFORE["cables"]:
        c = curve([np.array(p) for p in old["points"]])
        assert float(c.lengths().sum()) == pytest.approx(old["length"], rel=1e-12)
        t, (s, _) = c.radius(), c.sample(5)
        assert bool(t) == bool(old["radius"])
        if t:
            assert np.allclose([t[0], *t[1]], [old["radius"][0], *old["radius"][1]], atol=1e-9)
        assert np.allclose(s[len(s) // 2], old["middle"], atol=1e-9)


# --- Ayuda ------------------------------------------------------------------------------------------


def test_every_example_of_the_help_can_be_made():
    text = helping.topic("strand")
    start = text.index("forgedown 1")
    assert {p.name for p in engine.make(text[start : text.index("\n}\n", start) + 2]).pieces} >= {"manguera", "correa"}
    top = text[: text.index("MEDIDAS.")].splitlines()
    drawing = "\n".join(x for x in top if re.match(r"  (fuera|dentro|mio) ", x))
    lines = [x for x in top if "= add strand " in x and "PERFIL" not in x]
    from agent3d.plugins.forge.ops.strand import KINDS
    assert {x.split("add strand ")[1].split()[0] for x in lines} == {*KINDS, "profile"}
    for x in lines:
        assert engine.make(f'forgedown 1\npart "P" {{\n{drawing if "profile" in x else ""}\n{x}\n}}').body.volume > 0
    assert "strand" in helping.overview() and "FIJA" in text


def test_a_tensioner_pushes_from_outside():
    """Tres poleas iguales en línea recta no cambian nada; la de fuera obliga a la banda a bajar y a alargarse."""
    plain = one("round d 2 mm through [around([0, 0, 0] mm, 20 mm), around([100, 0, 0] mm, 20 mm)] closed")
    pushed = one("round d 2 mm through [around([0, 0, 0] mm, 20 mm), around([50, 20, 0] mm, 8 mm, back), around([100, 0, 0] mm, 20 mm)] closed")
    assert route(plain)["length_mm"] == pytest.approx(200 + 2 * PI * 21, abs=1e-3)
    far = math.hypot(50, 20)
    lean = math.asin(30 / far) - math.atan2(20, 50)  # Tangente interior: los radios se suman
    run, turn = math.sqrt(far**2 - 30**2), lean
    assert route(pushed)["length_mm"] == pytest.approx(100 + 2 * run + 2 * 9 * turn + 21 * (2 * PI + 2 * turn), abs=2e-3)


# --- Extremos y detalles ----------------------------------------------------------------------------


@pytest.mark.parametrize(("profile", "tip"), [("round d 10 mm", PI * 5**3 * 2 / 3), ("flat wide 20 mm thick 3 mm r 0 mm", PI * 50 * 3), ("rect wide 12 mm thick 4 mm", PI * 18 * 4)])
def test_rounded_ends_count_in_the_length(profile, tip):
    r = one(f"{profile} head round tail round through [[0, 0, 0], [100, 0, 0]] mm")
    box = r.body.shape.bounding_box()
    assert route(r)["length_mm"] == 100 and box.size.X == pytest.approx(100, abs=1e-3)
    half, area = {"round": (5, PI * 25), "flat": (10, 60), "rect": (6, 48)}[profile.split()[0]]
    assert r.body.volume == pytest.approx(area * (100 - 2 * half) + 2 * tip, rel=1e-5)
    assert named(r, "start") and named(r, "end")


def test_pointed_ends():
    r = one("rect wide 12 mm thick 4 mm tail point through [[0, 0, 0], [100, 0, 0]] mm")
    assert r.body.volume == pytest.approx(48 * 94 + 6 * 6 * 4, rel=1e-5)
    cone = one("round d 10 mm head point through [[0, 0, 0], [0, 0, 50]] mm")
    assert cone.body.volume == pytest.approx(PI * 25 * 45 + PI * 25 * 5 / 3, rel=1e-5)
    for kind in ("oval wide 14 mm thick 8 mm", "square wide 6 mm", "hex wide 8 mm", "dshape wide 10 mm high 7 mm"):
        for tip in ("round", "point"):
            assert one(f"{kind} head {tip} tail {tip} {BOW}").body.shape.is_valid
    assert "corte recto" in refused(f"tube d 8 mm wall 1 mm tail round {BOW}")[0]
    assert "cerrado" in refused("round d 3 mm tail round closed through [[30, 0, 0], [0, 30, 0], [-30, 0, 0], [0, -30, 0]] mm")[0]
    assert "ocupan" in refused("flat wide 20 mm thick 2 mm head round tail round through [[0, 0, 0], [20, 0, 0]] mm")[0]


def strip(rest: str):
    return engine.make(f'forgedown 1\npart "P" {{\ns = add strand flat wide 20 mm thick 2 mm r 0 mm through [[30, 0, 0], [0, 30, 0], [-30, 0, 0]] mm\n{rest}\n}}')


def test_holes_follow_the_curve():
    r = strip("h = hole 2 mm on s.over at row([20 mm, 0], [70 mm, 0], 6)")
    walls = [x for x in r.body.roots if any(n.startswith("h|") and n.endswith(".side") for n in x.names)]
    long = route(r)["length_mm"]
    assert len(walls) == 6 and long == pytest.approx(PI * 30, rel=2e-4)
    for k, w in enumerate(walls):  # Cada agujero apunta al eje del arco, en su ángulo
        a = (20 + 10 * k) / 30
        axis = w.faces[0].axis_of_rotation
        assert abs(float(np.dot(tuple(axis.direction), (math.cos(a), math.sin(a), 0)))) == pytest.approx(1, abs=2e-4)
    assert r.steps[-1]["volume_change_mm3"] == pytest.approx(-6 * PI * 2, rel=2e-3)


def test_teeth_are_spread_and_touch_the_strip():
    for side in ("over", "under"):
        r = strip(f"d = add box [3, 20, 2] mm on s.{side} at every(8)")
        assert len(r.body.shape.solids()) == 1
        assert 8 * 3 * 20 * 1.8 < r.steps[-1]["volume_change_mm3"] <= 8 * 3 * 20 * 2.01
    ring = engine.make('forgedown 1\npart "P" {\ns = add strand flat wide 10 mm thick 2 mm through [around([0, 0, 0] mm, 20 mm), around([80, 0, 0] mm, 20 mm)] closed\nd = add box [2, 10, 1] mm on s.over at every(7 mm)\n}')
    many = round(route(ring)["length_mm"] / 7)
    assert f"({many} veces)" in ring.steps[-1]["text"] and any(f"caben {many}" in n for n in ring.notes)


@pytest.mark.parametrize(("rest", "said"), [
    ("h = hole 2 mm on s.over at [500 mm, 0]", "cae fuera"),
    ("h = hole 2 mm on s.over at [5, 0, 0] mm", "lleva dos medidas"),
    ("h = hole 2 mm on s.over", "falta `at`"),
    ("h = hole 2 mm on s.start at every(3)", "every reparte"),
])
def test_wrong_places_along_are_explained(rest, said):
    with pytest.raises(A3DError) as e:
        strip(rest)
    assert said in e.value.message


def test_a_stripe_follows_another_strand():
    line = "round d 1 mm through [along(base.s.{})]"
    for face, far in (("over", 1.5), ("under", 1.5), ("edge", 10.5), ("edge, back", 10.5)):
        r = engine.make(f'''forgedown 1
assembly "A" {{
  material rubber
  piece base "Base" {{ s = add strand flat wide 20 mm thick 2 mm through [[30, 0, 0], [0, 30, 0], [-30, 0, 0]] mm }}
  piece franja "Franja" {{ f = add strand {line.format(face)} }}
  place base at [0, 0, 0]
}}''')
        assert not r.notes
        want = {1.5: (31.5, 28.5), 10.5: (30, 30)}[far]
        assert any(route(r, "f")["length_mm"] == pytest.approx(PI * w, rel=5e-4) for w in want), face
    with pytest.raises(A3DError, match="no es una cara de una pieza larga"):
        engine.make(SET.format(line="round d 1 mm through [along(grande.r.side)]", places=PLACES))
