"""La rosca construida cara a cara es la misma pieza que la tallada con sumas y restas."""

from collections import Counter

import numpy as np
import pytest
from build123d import Location, Plane, Solid

from agent3d.plugins.retouch import screwthread, solid


def bar(r, h, z=0.0):
    return Solid.make_cylinder(r, h, Plane((0, 0, z)))


def cone(a, b, h, z):
    return Solid.make_cone(a, b, h, Plane((0, 0, z)))


def block(h, z=0.0):
    return Solid.make_box(20, 20, h, Plane((-10, -10, z)))


CASES = {  # Pieza, dónde empieza y acaba la pared, diámetro que tiene, nominal, paso, interior
    "varilla": (lambda: bar(4, 8), 0, 8, 8, 7.8, 1.25, False),
    "varilla sin holgura": (lambda: bar(4, 8), 0, 8, 8, 8, 1.25, False),
    "tornillo con chaflan": (lambda: bar(6, 5, -5) + bar(4, 8) + cone(4, 3, 1, 8), 0, 8, 8, 7.8, 1.25, False),
    "tornillo con chaflan sin holgura": (lambda: bar(6, 5, -5) + bar(4, 8) + cone(4, 3, 1, 8), 0, 8, 8, 8, 1.25, False),
    "tuerca": (lambda: block(8) - bar(3.4, 8), 0, 8, 6.8, 8.2, 1.25, True),
    "tuerca justa": (lambda: block(8) - bar(3.4, 8), 0, 8, 6.8, 8, 1.25, True),
    "tuerca avellanada": (lambda: block(10) - bar(3.4, 10) - cone(4.4, 3.4, 1, 0) - cone(3.4, 4.4, 1, 9), 1, 9, 6.8, 8, 1.25, True),
    "ciego con punta": (lambda: block(14, -4) - bar(3.4, 10) - cone(0.0001, 3.4, 2, -2), 0, 10, 6.8, 8, 1.25, True),
}


def cut_by_booleans(monkeypatch, *args):
    with monkeypatch.context() as m:
        m.setattr(screwthread, "carve", lambda *a: None)
        return solid.thread(*args)


def ways(shape, axis):
    """Hacia dónde mira el eje de sus paredes redondas."""
    return {(f.geom_type.name, round(float(np.dot(tuple(f.axis_of_rotation.direction), axis)))) for f in shape.faces() if f.geom_type.name in ("CYLINDER", "CONE")}


@pytest.mark.parametrize("name", CASES)
def test_same_solid_as_with_booleans(name, monkeypatch):
    make, a, b, *rest = CASES[name]
    place = Location((7, -3, 11), (1, 2, 3), 77)
    shape = make().solids()[0].moved(place)
    m = place.wrapped.Transformation()
    origin, axis = (np.array([m.Value(i, j) for i in (1, 2, 3)]) for j in (4, 3))
    old = cut_by_booleans(monkeypatch, shape, origin, axis, a, b, *rest)
    new = solid.thread(shape, origin, axis, a, b, *rest)
    assert solid._ok(new) and len(new.solids()) == 1
    assert solid.measured(new) == pytest.approx(solid.measured(old), rel=3e-4) and new.area == pytest.approx(old.area, rel=3e-4)
    # Las mismas superficies: solo cambia dónde se parten el fondo y las astillas planas que dejaba el corte.
    was, now = (Counter(f.geom_type.name for f in s.faces()) for s in (old, new))
    assert abs(now["CYLINDER"] - was["CYLINDER"]) <= 2 and now["CONE"] == was["CONE"] and now["PLANE"] <= was["PLANE"]
    assert ways(new, axis) == ways(old, axis), "una unión apoyada en la rosca cambiaría de sentido"


@pytest.mark.parametrize("hole", [Plane((0, 0, 4), z_dir=(1, 0, 0)), Plane((4.9, -15, 4), z_dir=(0, 1, 0))])
def test_a_wall_with_something_near_is_cut_as_before(hole):
    """Un taladro que cruza la pared, o que pasa donde iría la rosca: ahí no vale construirla, y se corta."""
    shape = (block(8) - bar(3.4, 8) - Solid.make_cylinder(1, 30, hole)).solids()[0]
    assert screwthread.carve(shape, Plane.XY, 8, 3.4, 3.4, 4, 1.25, True) is None
    assert solid._ok(solid.thread(shape, np.zeros(3), np.array([0, 0, 1.0]), 0, 8, 6.8, 8, 1.25, True))
