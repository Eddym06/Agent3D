"""Lo que otra IA no pudo hacer con engranajes el 30-12-2026: achaflanar una helicoidal y poner tres ruedas en línea."""

import time

import numpy as np
import pytest

from agent3d.core.errors import A3DError
from agent3d.plugins.forge import engine


def make(text: str):
    return engine.make(text)


WHEEL = """forgedown 1
part "Rueda" {{
  material petg
  r = add gear module 2 mm teeth 24 h 15 mm helix 20 deg gap 0.15 mm {more} at [0, 0, 0]
  {step}
}}"""


def test_a_helical_gear_takes_a_chamfer_without_getting_stuck():
    plain = make(WHEEL.format(step="", more="")).body.volume
    began = time.monotonic()
    out = make(WHEEL.format(step="c = chamfer 0.4 mm edges r.start + r.end", more=""))
    assert time.monotonic() - began < 40, "antes no acababa en más de 100 s"
    assert out.body.shape.is_valid and len(out.body.shape.solids()) == 1
    # En cada punta se va un triángulo de 0,4 × 0,4 mm, de lo que mide de ancho la punta de un diente (entre 1 y 2 mm), 24 dientes y dos lados
    assert 24 * 2 * 0.08 * 1.0 < plain - out.body.volume < 24 * 2 * 0.08 * 2.4
    one = make(WHEEL.format(step="c = chamfer 0.4 mm edges r.end", more=""))
    assert plain - one.body.volume == pytest.approx((plain - out.body.volume) / 2, rel=0.03)
    faces = [f for r in one.body.roots if any(n.startswith("c|") for n in r.names) for f in r.faces]
    assert faces and all(f.center().Z > 14 for f in faces), "solo el lado pedido"


def test_the_bore_of_a_helical_gear_is_chamfered_too():
    without = make(WHEEL.format(step="c = chamfer 0.4 mm edges r.sides & r.end", more="bore 8 mm")).body.volume
    both = make(WHEEL.format(step="c = chamfer 0.4 mm edges r.end", more="bore 8 mm")).body.volume
    assert without - both == pytest.approx(np.pi * 8.27 * 0.08, rel=0.05)


def test_a_chamfer_bigger_than_the_tooth_is_refused():
    with pytest.raises(A3DError, match="más grande que el diente"):
        make(WHEEL.format(step="c = chamfer 5 mm edges r.end", more=""))


TRAIN = """forgedown 1
assembly "Tren" {{
  material petg
  piece a "A" {{ r = add gear module 1.25 mm teeth 18 h 10 mm gap 0.1 mm at [0, 0, 0] }}
  piece b "B" {{
    r = add gear module 1.25 mm teeth 54 h 10 mm gap 0.1 mm at [0, 0, 0]
    cuello = add cylinder d 15 mm h 1 mm at [0, 0, 10] mm
    p = add gear module 1.25 mm teeth 18 h 10 mm gap 0.1 mm at [0, 0, 11] mm
  }}
  piece c "C" {{ r = add gear module 1.25 mm teeth 54 h 9 mm gap 0.1 mm at [0, 0, 0] }}
  piece d "D" {{ r = add gear module 1.25 mm teeth 25 h 9 mm gap 0.1 mm at [0, 0, 0] }}
  place a at [0, 0, 0] turn {start} deg
  mesh m = a.r b.r turn 0 deg
  {third}
  mesh n = c.r d.r turn {last} deg
}}"""


@pytest.mark.parametrize("third", ["place c on gear b.p with c.r", "mesh k = b.p c.r"])
def test_three_wheels_come_out_in_a_line(third):
    out = make(TRAIN.format(start=0, third=third, last=0))
    at = {p.name: p.matrix[:3, 3] for p in out.pieces}
    assert at["b"][:2] == pytest.approx([45, 0], abs=1e-6)
    assert at["c"][:2] == pytest.approx([90, 0], abs=1e-6), "antes caía 2,6 mm fuera de la línea"
    assert at["d"][:2] == pytest.approx([90 + 1.25 * 79 / 2, 0], abs=1e-6)


def test_turn_counts_from_the_line_and_the_teeth_still_fit():
    out = make(TRAIN.format(start=0, third="place c on gear b.p with c.r", last=90))  # Si los dientes se cortaran, el conjunto se negaría
    at = {p.name: p.matrix[:3, 3] for p in out.pieces}
    assert at["d"][:2] == pytest.approx([90, 1.25 * 79 / 2], abs=1e-6)
