"""Los engranajes construidos cara a cara son los mismos que cortando y sumando cuerpos."""

import math
from collections import Counter

import pytest
from build123d import Plane, Solid

from agent3d.plugins.forge.ops import gears
from agent3d.plugins.retouch import solid


def walls(shape, radius):
    return [f for f in shape.faces() if f.geom_type.name == "CYLINDER" and abs(f.radius - radius) < 1e-6]


def same(new, old, radius):
    assert solid._ok(new) and len(new.solids()) == 1
    assert solid.measured(new) == pytest.approx(solid.measured(old), rel=2e-6)
    assert new.area == pytest.approx(old.area, rel=2e-6)
    assert Counter(f.geom_type.name for f in new.faces()) == Counter(f.geom_type.name for f in old.faces())
    a, b = new.bounding_box(), old.bounding_box()
    assert [*a.min, *a.max] == pytest.approx([*b.min, *b.max], abs=1e-3)
    # Una unión que se apoya en esa pared toma de ella su sentido: si se diera la vuelta, el mecanismo giraría al revés
    (x,), (y,) = walls(new, radius), walls(old, radius)
    assert tuple(x.axis_of_rotation.direction) == pytest.approx(tuple(y.axis_of_rotation.direction), abs=1e-9)
    assert x.wrapped.Orientation() == y.wrapped.Orientation()


@pytest.mark.parametrize("direction", [1, -1])
@pytest.mark.parametrize(("helix", "double"), [(0, False), (20, False), (-20, False), (20, True)])
def test_a_bored_wheel(helix, double, direction):
    w = gears.wheel(2, 20, 20, 0.1, 0)
    low = -1.0 if direction > 0 else -11.0
    old = solid.cut(gears.body_of(w, 10, direction, None, helix, double), Solid.make_cylinder(4, 12, Plane((0, 0, low))))
    same(gears.body_of(w, 10, direction, 8.0, helix, double), old, 4)


@pytest.mark.parametrize("direction", [1, -1])
@pytest.mark.parametrize(("helix", "double"), [(0, False), (20, False), (20, True)])
def test_an_inner_crown(helix, double, direction):
    c = gears.ring(2, 40, 20, 0.1, 100)
    turned = gears.ring_outline(c)
    hole = gears._raise(turned, 10, direction, helix, c.pitch, double)
    old = solid.cut(Solid.make_cylinder(50, 10, Plane((0, 0, min(0, direction * 10)))), hole)
    same(gears.crown_body(c, 10, direction, helix, double), old, 50)


@pytest.mark.parametrize(("teeth", "mate"), [(20, 20), (20, 40), (40, 20)])
def test_a_bored_bevel(teeth, mate):
    c = gears.cone(2, teeth, mate, 90, 20, 0.1, 6, 3)
    whole, bored = gears.cone_body(c, None), gears.cone_body(c, 6.0)
    old = solid.cut(whole, Solid.make_cylinder(3, 200, Plane((0, 0, -1))))
    same(bored, old, 3)
    # Cada diente es el mismo girado: a un paso de giro, la pieza se tapa a sí misma
    turned = bored.rotate(gears.Axis.Z, 360 / teeth)
    assert solid.measured(solid.common(bored, turned)) == pytest.approx(solid.measured(bored), rel=1e-4)
    assert math.isclose(solid.measured(whole) - solid.measured(bored), math.pi * 9 * _hub(c), rel_tol=1e-4)


def _hub(c):
    return gears._blank(c)[-1][1]
