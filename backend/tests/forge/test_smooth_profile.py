"""Contornos `smooth` y el volumen exacto de paredes extruidas de una curva, contra la integral hecha aparte."""

from __future__ import annotations

import numpy as np
import pytest
from scipy.interpolate import CubicSpline

from agent3d.core.errors import A3DError
from agent3d.plugins.forge import engine

POINTS = [[-20, -10], [0, -14], [20, -10], [24, 0], [10, 12], [-14, 14], [-26, 2]]


def area(points) -> float:
    """El área que encierra la cúbica cerrada, exacta: la integral de un polinomio en cada tramo."""
    ring = np.array([*points, points[0]], float)
    t = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(ring, axis=0), axis=1))])
    c = CubicSpline(t, ring, bc_type="periodic")
    x, w = np.polynomial.legendre.leggauss(6)
    s = (t[1:, None] + t[:-1, None]) / 2 + np.diff(t)[:, None] / 2 * x
    p, d = c(s), c(s, 1)
    return abs(float(((p[..., 0] * d[..., 1] - p[..., 1] * d[..., 0]) * w * np.diff(t)[:, None] / 2).sum() / 2))


def make(body: str):
    return engine.make(f'forgedown 1\npart "P" {{\n{body}\n}}').body


@pytest.mark.parametrize("points", [POINTS, POINTS[::-1]])
def test_a_smooth_profile_has_exactly_its_volume(points):
    assert make(f"a = add profile {points} mm smooth h 9 mm at [0, 0, 0]").volume == pytest.approx(9 * area(points), rel=1e-9)
    cut = make(f"b = add box [100, 60, 5] mm at [0, 0, 0]\na = cut profile {points} mm smooth h 9 mm at [0, 0, -2] mm")
    assert cut.volume == pytest.approx(30000 - 5 * area(points), rel=1e-9)
    assert len(cut.shape.faces()) == 7, "la curva es una sola pared"


def test_an_oblique_cut_removes_more_by_its_slant():
    slant = np.linalg.norm([0.3, 0.1, 1])  # La sección se estira en el plano de la placa
    small = [[x / 2, y / 2] for x, y in POINTS]
    cut = make(f"b = add box [100, 60, 5] mm at [0, 0, 0]\na = cut profile {small} mm smooth h 90 mm at [-12, -4, -40] mm dir [0.3, 0.1, 1]")
    assert cut.volume == pytest.approx(30000 - 5 * area(small) * slant, rel=1e-7)


def test_extruded_and_twisted_teeth_weigh_the_same():
    """Una hélice no cambia la sección: antes, el recto salía 2,4 mm³ más pesado que el helicoidal."""
    straight = make("g = add gear module 2 mm teeth 20 h 8 mm at [0, 0, 0]").volume
    twisted = make("g = add gear module 2 mm teeth 20 h 8 mm helix 20 deg at [0, 0, 0]").volume
    assert straight == pytest.approx(twisted, rel=1e-6)


@pytest.mark.parametrize(("points", "why"), [("[[0, 0], [10, 10], [10, 0], [0, 10]]", "se cruza"), ("[[0, 0, 2], [10, 10], [10, 0]]", "no llevan radio"), ("[[0, 0], [0, 0], [10, 0], [9, 9]]", "ninguno repetido")])
def test_bad_curves_are_refused(points, why):
    with pytest.raises(A3DError, match=why):
        make(f"a = add profile {points} mm smooth h 9 mm at [0, 0, 0]")
