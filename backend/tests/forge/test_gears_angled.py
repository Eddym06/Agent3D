"""Helicoidales, en espiga y cónicos: que sus dientes engranan de verdad en todo el giro, su forma contra cuentas a mano y cada negativa."""

from __future__ import annotations

import math

import numpy as np
import pytest
from build123d import Vertex
from test_gears import fails, make, tooth_area

from agent3d.core.errors import A3DError
from agent3d.plugins.forge import engine, meshbody
from agent3d.plugins.forge.ops import gears

PI = math.pi


def pair(first: str, second: str, turn: float = 0.0) -> engine.AssemblyResult:
    return engine.make(f"""forgedown 1
assembly "Par" {{
  material pla
  piece base "Base" {{ b = add box [4, 4, 4] mm at [0, 0, -60] mm }}
  piece uno "Uno" {{ r = add gear {first} at [0, 0, 0] }}
  piece dos "Dos" {{ r = add gear {second} at [0, 0, 0] }}
  place base at [0, 0, 0]
  place uno at [0, 0, 0]
  mesh malla = uno.r dos.r turn {turn} deg
  joint g1 = revolute base uno on uno.r.bore
  joint g2 = revolute base dos on dos.r.bore
  couple c = gear g1 g2
}}""")


def around(origin, axis, degrees: float) -> np.ndarray:
    k, a = np.asarray(axis, float), math.radians(degrees)
    x = np.array([[0, -k[2], k[1]], [k[2], 0, -k[0]], [-k[1], k[0], 0]])
    turn = np.eye(3) + math.sin(a) * x + (1 - math.cos(a)) * x @ x
    return np.column_stack((turn, np.asarray(origin) - turn @ np.asarray(origin)))


def overlap(out, steps: int = 7, nudge=(0.0, 0.0, 0.0)) -> list[float]:
    """Lo que se cortan las dos ruedas al girar un diente entero, cada una sobre su unión y con la relación del acople."""
    by, joints, ratio = {p.name: p for p in out.pieces}, {j.name: j for j in out.joints}, out.couplings[0].ratio
    one, two = (meshbody._exact(by[n].body)[0].transform(by[n].matrix[:3]) for n in ("uno", "dos"))
    said = []
    for i in range(steps):
        angle = 360 / 20 * i / steps
        a = one.transform(around(joints["g1"].origin, joints["g1"].axis, angle))
        b = two.transform(around(joints["g2"].origin, joints["g2"].axis, angle * ratio)).translate(nudge)
        said.append((a ^ b).volume())
    return said


@pytest.mark.parametrize(("first", "second", "turn"), [
    ("module 2 mm teeth 20 h 10 mm bore 6 mm gap 0.05 mm helix 20 deg", "module 2 mm teeth 31 h 10 mm bore 6 mm gap 0.05 mm helix -20 deg", 37),
    ("module 2 mm teeth 20 h 10 mm bore 6 mm gap 0.05 mm helix -25 deg herringbone", "module 2 mm teeth 24 h 10 mm bore 6 mm gap 0.05 mm helix 25 deg herringbone", 0),
    ("module 2 mm teeth 20 h 8 mm bore 6 mm gap 0.05 mm bevel 20", "module 2 mm teeth 20 h 8 mm bore 6 mm gap 0.05 mm bevel 20", 0),
    ("module 2 mm teeth 20 h 9 mm bore 6 mm gap 0.05 mm bevel 41", "module 2 mm teeth 41 h 9 mm bore 6 mm gap 0.05 mm bevel 20", 25),
    ("module 2 mm teeth 20 h 8 mm bore 6 mm gap 0.05 mm bevel 30 axes 60 deg", "module 2 mm teeth 30 h 8 mm bore 6 mm gap 0.05 mm bevel 20 axes 60 deg", 100),
])
def test_a_pair_turns_without_cutting_and_really_touches(first, second, turn):
    out = pair(first, second, turn)
    assert max(overlap(out)) < 0.02, "no se cortan en ningún punto del giro"
    m1, m2 = (next(p.matrix for p in out.pieces if p.name == n) for n in ("uno", "dos"))
    z1, z2 = m1[:3, 2], m2[:3, 2]
    way = z2 - z1 * float(z1 @ z2) if "bevel" in first else m1[:3, 3] - m2[:3, 3]  # Un cónico entra por su eje; una recta, hacia la otra
    way = way / np.linalg.norm(way)
    assert max(overlap(out, 3, tuple(0.4 * way))) > 0.5, "acercarlas 0,4 mm sí las corta: la prueba mira lo que toca"


def test_ratio_and_directions():
    straight = pair("module 2 mm teeth 20 h 8 mm bore 6 mm helix 20 deg", "module 2 mm teeth 40 h 8 mm bore 6 mm helix -20 deg")
    assert straight.couplings[0].ratio == pytest.approx(-0.5)
    cones = pair("module 2 mm teeth 20 h 8 mm bore 6 mm bevel 40", "module 2 mm teeth 40 h 8 mm bore 6 mm bevel 20")
    assert abs(cones.couplings[0].ratio) == pytest.approx(0.5)
    z1, z2 = (next(p.matrix for p in cones.pieces if p.name == n)[:3, 2] for n in ("uno", "dos"))
    assert abs(float(z1 @ z2)) < 1e-9, "los ejes quedan a escuadra"


@pytest.mark.parametrize("extra", ["", " herringbone"])
def test_a_helical_wheel_keeps_the_exact_profile_at_every_height(extra):
    out = make(f"r = add gear module 2 mm teeth 20 h 12 mm helix 20 deg{extra} at [0, 0, 0]").body
    assert out.volume == pytest.approx(12 * tooth_area(2, 20), rel=1e-4)
    w, high = gears.wheel(2, 20, 20, 0, 0), 5.0
    turn = high * math.tan(math.radians(20)) / w.pitch  # A derechas: al subir, gira en sentido contrario a las agujas
    points = gears._flank(gears._pressure(w.start, w.base), gears._pressure(w.tip, w.base), w.base)
    for x, y in points[2:-1:3]:
        a = turn - w.half_base
        spot = Vertex(x * math.cos(a) - y * math.sin(a), x * math.sin(a) + y * math.cos(a), high)
        assert min(f.distance_to(spot) for f in out.shape.faces()) < 0.003


def test_a_helical_ring_takes_a_pinion_with_the_same_hand():
    crown = meshbody._exact(make("r = add gear module 1.5 mm teeth 60 h 8 mm internal outer 105 mm gap 0.05 mm helix 20 deg at [0, 0, 0]").body)[0]
    pinion = meshbody._exact(make("r = add gear module 1.5 mm teeth 20 h 8 mm gap 0.05 mm helix 20 deg at [0, 0, 0]").body)[0]
    half = 360 / 60 / 2  # Un hueco de la corona en el ángulo 0, donde el piñón tiene un diente
    for step in range(5):
        a = step * 18 / 5
        assert (pinion.rotate((0, 0, a)).translate((30, 0, 0)) ^ crown.rotate((0, 0, half + a / 3))).volume() < 0.02
    assert (pinion.translate((30.4, 0, 0)) ^ crown.rotate((0, 0, half))).volume() > 0.5


def test_a_bevel_wheel_by_hand():
    """El cono de paso de una pareja 20/40 a 90°: atan(20/40), y el largo del cono, módulo·√(z1²+z2²)/2."""
    c = gears.cone(2, 20, 40, 90, 20, 0, 9, 4)
    assert math.degrees(c.pitch) == pytest.approx(math.degrees(math.atan(0.5))) and c.length == pytest.approx(math.hypot(20, 40))
    assert math.sin(c.base) == pytest.approx(math.cos(math.radians(20)) * math.sin(c.pitch))
    out = make("r = add gear module 2 mm teeth 20 h 9 mm bevel 40 bore 6 mm at [0, 0, 0]").body
    box = out.shape.bounding_box()
    assert box.min.Z == pytest.approx(0, abs=1e-6)
    assert box.max.X == pytest.approx(20 + 2 * math.cos(c.pitch), abs=0.05), "radio de paso más un módulo por el coseno del cono"
    names = {n for r in out.roots for n in r.names}
    assert {"r|start", "r|end", "r|bore", "r|sides"} <= names


@pytest.mark.parametrize(("body", "says"), [
    ("module 2 mm teeth 20 h 8 mm helix 60 deg", "demasiado"),
    ("module 2 mm teeth 20 h 8 mm herringbone", "necesita el ángulo"),
    ("module 2 mm teeth 20 h 8 mm rack helix 20 deg", "cremallera no lleva"),
    ("module 2 mm teeth 20 h 8 mm bevel 40 helix 20 deg", "cónico no lleva"),
    ("module 2 mm teeth 20 h 30 mm bevel 20", "demasiado cerca del vértice"),
    ("module 2 mm teeth 8 h 4 mm bevel 20", "socavado"),
    ("module 2 mm teeth 20 h 8 mm bevel 20 bore 40 mm", "no cabe"),
    ("module 2 mm teeth 20 h 8 mm axes 60 deg", "es para un cónico"),
    ("module 2 mm teeth 20 h 8 mm bevel 20 axes 5 deg", "no valen para dos cónicos"),
])
def test_refusals(body, says):
    error = fails(f"r = add gear {body} at [0, 0, 0]")
    assert says in error.message and error.hint


@pytest.mark.parametrize(("first", "second", "says"), [
    ("module 2 mm teeth 20 h 8 mm bore 6 mm helix 20 deg", "module 2 mm teeth 20 h 8 mm bore 6 mm helix 20 deg", "hélices no encajan"),
    ("module 2 mm teeth 20 h 8 mm bore 6 mm helix 20 deg herringbone", "module 2 mm teeth 20 h 8 mm bore 6 mm helix -20 deg", "espiga"),
    ("module 2 mm teeth 20 h 8 mm bore 6 mm bevel 20", "module 2 mm teeth 20 h 8 mm bore 6 mm", "solo engrana con otro cónico"),
    ("module 2 mm teeth 20 h 8 mm bore 6 mm bevel 30", "module 2 mm teeth 20 h 8 mm bore 6 mm bevel 20", "no son pareja"),
])
def test_pairs_that_do_not_match_are_refused(first, second, says):
    with pytest.raises(A3DError) as caught:
        pair(first, second)
    assert says in caught.value.message
