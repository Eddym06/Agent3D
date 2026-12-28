"""Los bordes que se ven caen donde pasó la herramienta, no en la escalera de la rejilla."""

from __future__ import annotations

import numpy as np
import pytest

from agent3d.plugins.cnc import edges
from agent3d.plugins.cnc.cut import Tool

CELL, NX, NY = 0.4, 100, 90
CENTER = np.array([20.13, 17.94])


def ring(r, n=240):
    a = np.linspace(0, 2 * np.pi, n + 1)
    return CENTER + r * np.column_stack([np.cos(a), np.sin(a)])


def grid(inside, low, high):
    """Suceso de corte por cada celda cuyo centro cumple `inside`."""
    x, y = np.meshgrid((np.arange(NX) + 0.5) * CELL, (np.arange(NY) + 0.5) * CELL)
    cell = np.flatnonzero(inside(np.hypot(x - CENTER[0], y - CENTER[1])).ravel())
    return np.ones(len(cell)), cell, np.full(len(cell), low, float)


def border(field, nudge):
    """Esquinas del borde ya movidas, en mm, y sin mover."""
    ij, _ = edges._corners(field.reshape(NY, NX), 0.1)
    move = nudge.reshape(NY + 1, NX + 1, 2)[ij[:, 1], ij[:, 0]].astype(float) / 127 * edges.SPAN
    return (ij + move) * CELL, ij * CELL


def off(p, r):
    return np.abs(np.linalg.norm(p - CENTER, axis=1) - r)


def test_laser_hole_is_round():
    path, kerf = ring(2.41), 0.18
    events = grid(lambda d: d < 2.5, 0.0, 3.0)
    nudge = edges.beam(path[:-1], path[1:], kerf, 3.0, CELL, (NX, NY), events)
    moved, before = border(edges._replay(np.full(NX * NY, 3.0, np.float32), *events, np.inf), nudge)
    assert off(before, 2.5).max() > 0.2
    assert off(moved, 2.5).max() < 0.02


def test_the_line_is_as_wide_as_the_beam():
    a, b = np.array([[5.0, 10.17]]), np.array([[35.0, 10.17]])
    row = int(10.17 / CELL)
    cell = row * NX + np.arange(int(5 / CELL), int(35 / CELL) + 1)
    nudge = edges.beam(a, b, 0.18, 3.0, CELL, (NX, NY), (np.ones(len(cell)), cell, np.zeros(len(cell)))).reshape(NY + 1, NX + 1, 2)
    y = [(j + nudge[j, 50, 1] / 127 * edges.SPAN) * CELL for j in (row, row + 1)]
    assert y == pytest.approx([10.08, 10.26], abs=0.01)


@pytest.mark.parametrize(("tool", "floor", "radius"), [(Tool(1, 6), 2.0, 8.0), (Tool(1, 6, "drill", angle=118), -4.0, 8.0), (Tool(1, 6, "ball"), -4.0, 8.0)])
def test_mill_pocket_follows_the_curve(tool, floor, radius):
    path = ring(radius - tool.radius)
    points = np.column_stack([path, np.full(len(path), floor)])
    n = len(points) - 1
    events = grid(lambda d: np.abs(d - (radius - tool.radius)) < tool.radius, max(floor, 0), 12.0)
    nudge = edges.cutter(points, np.ones(n, bool), np.ones(n, int), {1: tool}, np.arange(1.0, n + 1), 12.0, CELL, (NX, NY), (0.0, 0.0), events)
    moved, before = border(edges._replay(np.full(NX * NY, 12.0, np.float32), *events, np.inf), nudge)
    outer = np.linalg.norm(before - CENTER, axis=1) > radius - tool.radius
    assert off(before[outer], radius).max() > 0.2
    assert off(moved[outer], radius).max() < 0.03


def test_nothing_moves_without_a_tool_near():
    events = grid(lambda d: d < 2.5, 0.0, 3.0)
    path = np.array([[1.0, 1.0]]), np.array([[2.0, 1.0]])
    assert not edges.beam(*path, 0.18, 3.0, CELL, (NX, NY), events).any()
