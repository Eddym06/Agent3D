"""Piezas que giran sobre la misma línea: lo que no se cruza en el perfil no se toca en ninguna vuelta."""

from __future__ import annotations

import numpy as np
import pytest
from build123d import Align, Box, Cylinder, Pos

from agent3d.plugins.motion import mjc

AXIS, ORIGIN = np.array([0.0, 0, 1]), np.zeros(3)


def rings(*triangles):
    points = np.array(triangles, float).reshape(-1, 3)
    return mjc._lathe(points, np.arange(len(points)).reshape(-1, 3), AXIS, ORIGIN)


def test_the_ring_of_a_triangle_reaches_its_nearest_side():
    """El lado recto de un triángulo pasa más cerca del eje que sus esquinas."""
    (low, high, bottom, top), = rings([[10, -10, 2], [10, 10, 2], [20, 0, 5]])
    assert low == pytest.approx(10, abs=0.011) and high == pytest.approx(20, abs=0.011) and (bottom, top) == (2, 5)


def test_a_triangle_around_the_axis_starts_at_zero():
    (low, *_), = rings([[10, 0, 0], [-10, 10, 0], [-10, -10, 0]])
    assert low == 0


@pytest.mark.parametrize(("peg", "never"), [(0.0, True), (4.0, False)])
def test_shafts_joined_through_others_are_looked_at_too(add, run, sim, monkeypatch, peg, never):
    """Tres ejes huecos en cadena: el de dentro y el de fuera no tienen unión directa. Con una clavija que llega, sí se pueden tocar."""
    low = (Align.CENTER, Align.CENTER, Align.MIN)
    add("p_in", Cylinder(10, 40, align=low) + (Pos(8, 0, 30) * Box(8 + 2 * peg, 4, 4) if peg else Cylinder(10, 40, align=low)))
    add("p_mid", Cylinder(13, 20, align=low) - Cylinder(10.2, 20, align=low))
    add("p_out", Cylinder(20, 40, align=low) - Cylinder(14, 40, align=low))
    for parent, child in ((None, "p_in"), ("p_in", "p_mid"), ("p_mid", "p_out")):
        run("joints.create", type="revolute", parent=parent, child=child, origin=[0, 0, 0], axis=[0, 0, 1], name=child)
    got, real = {}, mjc._never_lathe

    def spy(doc, store, axles, mech, ties, pids, poses, one, two, *more):
        out = real(doc, store, axles, mech, ties, pids, poses, one, two, *more)
        got.update({frozenset((pids[a], pids[b])): bool(x) for a, b, x in zip(one, two, out, strict=True)})
        return out

    monkeypatch.setattr(mjc, "_never_lathe", spy)
    sim(duration=0.05, floor=False)
    assert got[frozenset(("p_in", "p_out"))] is never
    assert got[frozenset(("p_mid", "p_out"))] is True
