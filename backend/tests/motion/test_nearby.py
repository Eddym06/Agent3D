"""Con muchas parejas de formas solo se vigilan las cercanas: tiene que dar lo mismo que vigilarlas todas."""

from __future__ import annotations

import pytest
from build123d import Box, Cylinder

from agent3d.plugins.motion import mjc, nearby


@pytest.fixture
def pile(add, run):
    add("p_floor", Box(200, 200, 10), pos=(0, 0, -5))
    run("joints.create", type="fixed", child="p_floor")
    for i in range(4):
        add(f"p_{i}", Box(20, 20, 20) if i % 2 else Cylinder(12, 20), pos=(3 * i, 0, 12 + 22 * i), density=1000)


def test_watching_only_the_near_pairs_gives_the_same_physics(pile, sim, monkeypatch):
    every = sim(duration=1.0)
    monkeypatch.setattr(mjc, "MAX_PAIRS", 0)
    used = []
    watch = nearby.Nearby.watch
    monkeypatch.setattr(nearby.Nearby, "watch", lambda self, data: (used.append(1), watch(self, data))[1])
    near = sim(duration=1.0, gravity=[0, 0, -9.8101])  # otro valor, para que no salga de lo guardado
    assert used, "esta vez vigila solo las cercanas"
    assert near["stable"] == every["stable"]
    assert {frozenset((c["a"], c["b"])) for c in near["contacts"]} == {frozenset((c["a"], c["b"])) for c in every["contacts"]}
    for a in every["contacts"]:
        b = next(x for x in near["contacts"] if {x["a"], x["b"]} == {a["a"], a["b"]})
        assert b["mean_force_N"] == pytest.approx(a["mean_force_N"], rel=0.05, abs=0.02)
