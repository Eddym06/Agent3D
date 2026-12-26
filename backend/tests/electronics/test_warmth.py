"""El calor de la placa, contra soluciones exactas: una chapa redonda no hace falta, basta lejos de los bordes."""

from __future__ import annotations

import time

import numpy as np
import pytest
from scipy.special import k0

from agent3d.plugins.electronics.warmth import (
    COPPER_K,
    COPPER_M,
    FR4_K,
    ROOM,
    STILL_AIR,
    Package,
    Warmth,
    package_of,
)

PLAIN = Package(100, 1e9, 1e-3, 1e-6)  # todo su calor va a la placa


def plate(side: float, copper: bool = False, **pieces) -> Warmth:
    square = [[0, 0], [side, 0], [side, side], [0, side]]
    zones = [{"layers": ["F.Cu"], "filled_polygons": [square], "polygons": [square]}] if copper else []
    return Warmth({"layers": ["F.Cu", "B.Cu"], "zones": zones}, 1.6, {k: (v[0], v[1], []) for k, v in pieces.items()}, outline=square)


def test_all_the_heat_leaves_by_the_air():
    """En reposo, lo que entra sale: la media de la placa es P / (2·h·A)."""
    w = plate(50, copper=True, a=(PLAIN, (25, 25)))
    for _ in range(400):
        w.step({"a": 0.5}, 10.0)
    assert w.rise[: w.plate].mean() == pytest.approx(0.5 / (2 * STILL_AIR * w.plate * (w.cell * 1e-3) ** 2), rel=1e-3)
    assert w.temps()["a"] == pytest.approx(w.settled({"a": 0.5})["a"], abs=0.01)


@pytest.mark.parametrize("copper", [False, True])
def test_spreads_like_the_exact_solution(copper):
    """Un punto caliente en una chapa grande: los grados caen como la función de Bessel K0."""
    side = 200.0
    w = plate(side, copper, a=(PLAIN, (side / 2, side / 2)))
    w.settled({"a": 1.0})
    rise = w._solver(np.inf).solve(w._power({"a": 1.0}))[: w.plate].reshape(w.ny, w.nx)
    sheet = FR4_K * 1.6e-3 + (COPPER_K * COPPER_M if copper else 0)
    reach = np.sqrt(sheet / (2 * STILL_AIR)) * 1e3
    iy = ix = int(side / 2 / w.cell)
    for far in (4, 6):
        r = far * w.cell
        assert rise[iy, ix + far] == pytest.approx(k0(r / reach) / (2 * np.pi * sheet), rel=0.05), far


def test_a_neighbour_gets_warm_and_copper_carries_it():
    small = package_of("Package_TO_SOT_SMD:SOT-223-3_TabPin2")
    bare, dressed = (plate(40, c, hot=(small, (10, 20)), near=(small, (25, 20))) for c in (False, True))
    a, b = bare.settled({"hot": 0.5}), dressed.settled({"hot": 0.5})
    assert b["hot"] < a["hot"] - 10  # el cobre lo enfría
    assert b["near"] > a["near"] + 2 > ROOM + 2  # y calienta a la vecina
    assert 60 < (b["hot"] - ROOM) / 0.5 < 130  # un SOT-223 sobre cobre: de catálogo, unos 60 a 110 K/W


def test_a_faster_clock_ends_at_the_same_place():
    slow, fast = (plate(40, True, a=(package_of("TO-220-3_Vertical"), (20, 20))) for _ in range(2))
    for _ in range(1200):
        slow.step({"a": 1.0}, 0.5)
    for _ in range(60):
        fast.step({"a": 1.0}, 10.0)
    assert fast.temps()["a"] == pytest.approx(slow.temps()["a"], abs=0.5)
    assert 55 < slow.temps()["a"] - ROOM < 75  # TO-220 sin disipador: unos 62 K/W


def test_a_step_is_cheap():
    w = plate(100, True, **{f"p{k}": (package_of("R_0603_1608Metric"), (k % 30 * 3 + 2, k // 30 * 3 + 2)) for k in range(800)})
    watts = dict.fromkeys(w.ids, 0.01)
    w.step(watts, 0.05)
    start = time.perf_counter()
    for _ in range(50):
        w.step(watts, 0.05)
    each = (time.perf_counter() - start) / 50
    print("ms por paso", each * 1000)
    assert each < 0.01


def test_two_boards_in_one_file_do_not_touch():
    square = [[0, 0], [20, 0], [20, 20], [0, 20]]
    track = {"start": [40, 5], "end": [50, 15], "width": 1, "layer": "F.Cu"}
    w = Warmth({"layers": ["F.Cu"], "tracks": [track]}, 1.6, {"a": (PLAIN, (10, 10), []), "b": (PLAIN, (45, 10), [])}, outline=square)
    out = w.settled({"b": 0.2})
    assert out["b"] > ROOM + 20 and out["a"] == pytest.approx(ROOM)
