"""Con muchas parejas de formas solo se vigilan las cercanas: tiene que dar lo mismo que vigilarlas todas."""

from __future__ import annotations

import pytest
from build123d import Box, Cylinder, Pos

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


def _reach_of(near):
    return {(int(p), int(q)) for _, p, q in near.found.T}


def test_only_what_moves_is_looked_at_again_and_nothing_is_missed(pile, rt, monkeypatch):
    """Paso a paso, la lista rehecha a trozos contiene siempre todo lo que está a punto de tocarse."""
    import mujoco
    import numpy as np

    from agent3d.plugins.motion.shapes import convex_parts

    monkeypatch.setattr(mjc, "MAX_PAIRS", 0)
    doc, store = rt.project.document, rt.project.geometry
    ids = [p.geometry for p in doc.parts.values()]
    b = mjc.build(doc, store, convex_parts(rt.jobs, store, ids, draft=False), dt=1e-3, gravity=(0, 0, -9.81), floor=None, anchors=[], motors={})
    look, every, redone = b.near, 0, []
    redo = nearby.Nearby._redo
    monkeypatch.setattr(nearby.Nearby, "_redo", lambda self, d, now, moved: (redone.append(int(moved.sum())), redo(self, d, now, moved))[1])
    b.data.qvel[:3] = (1.5, 0, 0)
    for _ in range(600):
        b.step()
        m, d = b.model, b.data
        rot = d.geom_xmat.reshape(-1, 3, 3)
        mid = d.geom_xpos + np.einsum("nij,nj->ni", rot, m.geom_aabb[:, :3])
        half = np.einsum("nij,nj->ni", np.abs(rot), m.geom_aabb[:, 3:])
        listed = _reach_of(look)
        for g1, n1, g2, n2, _, never in look.groups:
            for i in range(n1):
                for k in range(n2):
                    if (never is None or not never[i, k]) and (np.abs(mid[g1 + i] - mid[g2 + k]) <= half[g1 + i] + half[g2 + k]).all():
                        every += 1
                        assert (g1 + i, g2 + k) in listed
    assert every > 500 and np.isfinite(d.qpos).all() and isinstance(m, mujoco.MjModel)
    assert len(redone) < 400 and min(redone) < len(look.spans)


def test_rings_only_drop_what_can_never_touch():
    """Un anillo dentro de otro, o a otra altura, no se toca girando; uno que se cruza, sí."""
    import numpy as np

    hub, sleeve = np.array([[8, 20, 0, 10]], float), np.array([[0, 5, 0, 10]], float)
    assert mjc._apart_turning(hub, sleeve).all()
    assert mjc._apart_turning(hub, np.array([[0, 30, 10.5, 12]], float)).all()
    assert not mjc._apart_turning(hub, np.array([[0, 8.01, 0, 10]], float)).any()
    assert not mjc._apart_turning(hub, np.array([[0, 30, 9, 12]], float)).any()


def test_room_grows_without_changing_the_physics(pile, sim, monkeypatch):
    """Se empieza con pocos huecos; si se juntan más piezas de las esperadas, se añaden sin perder nada."""
    monkeypatch.setattr(mjc, "MAX_PAIRS", 0)
    whole = sim(duration=0.6)
    monkeypatch.setattr(nearby, "LEAST", 1)
    monkeypatch.setattr(mjc, "WIDE", -100.0)
    grown = []
    grow = mjc.Built.grow
    monkeypatch.setattr(mjc.Built, "grow", lambda self: (grown.append(1), grow(self))[1])
    tight = sim(duration=0.6, title="otra")
    assert grown
    for a, b in zip(whole["parts"], tight["parts"], strict=True):
        assert a["part"] == b["part"] and b["position"] == pytest.approx(a["position"], abs=0.02)


def test_too_many_pairs_end_in_a_draft_that_says_so(add, sim, monkeypatch):
    """Antes que negarse, cada pieza choca con su envolvente y el resultado queda como borrador."""
    from agent3d.plugins.motion import run as motion_run

    monkeypatch.setattr(motion_run, "smooth_parts", lambda *a, **k: {})  # como si no hubiera forma lisa que valiera
    monkeypatch.setattr(mjc, "MAX_PAIRS", 0)
    monkeypatch.setattr(nearby, "SLOTS", 40)
    for i in range(3):
        add(f"p_{i}", Box(30, 20, 8) - Pos(9, 0, 0) * Cylinder(4, 8), pos=(0, 0, 4 + 8 * i))
    s = sim(duration=0.1)
    assert s["stable"] and s["draft"] and any("borrador" in w for w in s["warnings"]), s
