"""Descartar de golpe las parejas lejanas no puede cambiar qué puede chocar ni cómo acaba el movimiento."""

import numpy as np
import pytest
from build123d import Box, Cylinder, Pos

from agent3d.plugins.motion import mjc


@pytest.fixture
def carousel(add, run):
    """Una base con postes cerca y lejos de un aspa que gira, todos con agujero, y una pieza suelta que cae."""
    add("base", Box(400, 400, 10) - Pos(0, 0, 0) * Cylinder(4, 30), pos=(0, 0, -5))
    run("joints.create", type="fixed", child="base")
    for i, (x, y, z) in enumerate([(70, 0, 12), (0, 110, 12), (150, 150, 12), (-170, -170, 12), (45, 45, 60)]):
        add(f"post{i}", Box(16, 16, 24) - Cylinder(3, 60), pos=(x, y, z))
        run("joints.create", type="fixed", parent="base", child=f"post{i}")
    add("arm", Box(100, 14, 8) - Pos(35, 0, 0) * Cylinder(3, 20), pos=(0, 0, 12))
    turn = run("joints.create", type="revolute", parent="base", child="arm", origin=[0, 0, 12], axis=[0, 0, 1], name="giro")["joint"]["id"]
    add("nut", Box(12, 12, 6) - Cylinder(3, 20), pos=(-150, 100, 20))
    return turn


def _outcome(sim, turn):
    out = sim(duration=0.4, initial=[{"joint": turn, "velocity": 200}])
    return out["parts"], out["contacts_total"], out["ignored_contacts"], out["joints"]


def test_same_with_and_without_the_shortcut(carousel, sim, monkeypatch):
    seen = []
    for name in ("_never_whole", "_never_turning"):
        real = getattr(mjc, name)
        monkeypatch.setattr(mjc, name, lambda *a, real=real: seen.append(real(*a)) or seen[-1])
    quick = _outcome(sim, carousel)
    assert any(x.any() for x in seen), "el caso tiene que usar el atajo"
    for name in ("_never_whole", "_never_turning"):
        monkeypatch.setattr(mjc, name, lambda *a: np.zeros(len(next(x for x in a if isinstance(x, np.ndarray) and x.ndim == 1)), bool))
    assert _outcome(sim, carousel) == quick
