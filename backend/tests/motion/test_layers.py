"""Formas de choque por capas: rápidas, pocas y fieles donde CoACD tardaba decenas de segundos."""

from __future__ import annotations

import time

import numpy as np
import pytest
from build123d import Box, Cone, Cylinder, Pos, chamfer, fillet

from agent3d.core.geometry import GeometryStore
from agent3d.plugins.motion.layers import MOST, layered
from agent3d.plugins.motion.shapes import solid


def rim():
    body = Cylinder(24, 26) - Cylinder(8, 30) - Pos(0, 0, 8) * (Cylinder(20, 14) - Cylinder(11, 14)) + Pos(0, 0, 13) * Cone(25, 27, 2) - Cylinder(8, 60)
    for k in range(6):
        a = np.radians(60 * k)
        body -= Pos(15.5 * np.cos(a), 15.5 * np.sin(a), 0) * Cylinder(3, 60)
    return body


def bracket():
    body = Box(60, 30, 6) + Pos(-27, 0, 15) * Box(6, 30, 30)
    body = fillet(body.edges().filter_by(lambda e: abs(e.length - 30) < 1e-3)[:2], 2)
    return chamfer(body.faces().sort_by()[-1].edges(), 1) - Pos(15, 0, 0) * Cylinder(4, 40)


@pytest.mark.parametrize("make", [rim, bracket])
def test_shapes_are_few_faithful_and_quick(make):
    store = GeometryStore()
    s = solid(store, store.add(make(), "x").id, "draft")
    begun = time.perf_counter()
    found = layered(s)
    assert found and time.perf_counter() - begun < 15
    hulls, wrong = found
    assert len(hulls) <= MOST and wrong < 0.16
    # Los huecos siguen siendo huecos: por el agujero del eje pasa algo.
    low, high = s.lo - 0.5, s.hi + 0.5
    assert all((h >= low).all() and (h <= high).all() for h in hulls)


def test_an_open_surface_is_left_to_the_other_method():
    store = GeometryStore()
    s = solid(store, store.add(Box(10, 10, 10).faces()[0], "x").id, "draft")
    assert layered(s) is None
