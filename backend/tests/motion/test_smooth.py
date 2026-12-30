"""Formas lisas entre piezas sueltas: mismas posiciones con muchas menos parejas, y nunca donde algo pueda entrar en un agujero."""

from __future__ import annotations

import pytest
from build123d import Align, Box, Cylinder, Pos, Sphere

from agent3d.plugins.motion import run as motion_run
from agent3d.plugins.motion.smooth import fits_none, smooth_parts

FLAT = (Align.CENTER, Align.CENTER, Align.MIN)


def plate(hole=2.25):
    return Box(30, 20, 8, align=FLAT) - Pos(-9, 0, 0) * Cylinder(hole, 8, align=FLAT) - Pos(9, 0, 0) * Cylinder(hole, 8, align=FLAT)


def _find(rt, *pids):
    doc = rt.project.document
    got = smooth_parts(rt.jobs, rt.project.geometry, [doc.parts[p].geometry for p in pids])
    return [got.get(doc.parts[p].geometry) for p in pids]


def test_holes_are_plugged_only_against_what_does_not_fit(add, rt):
    add("p_plate", plate())
    add("p_pin", Cylinder(1.8, 30), pos=(100, 0, 0))
    add("p_block", Box(20, 20, 20), pos=(200, 0, 0))
    add("p_ball", Sphere(10), pos=(300, 0, 0))
    a, pin, block, ball = _find(rt, "p_plate", "p_pin", "p_block", "p_ball")
    assert len(a.hulls) == 1 and a.plug == pytest.approx(4.5, abs=0.01)
    assert fits_none(a, a) and fits_none(a, block)
    assert pin.blunt == pytest.approx(3.6, rel=0.02) and not fits_none(a, pin)
    assert ball is None, "una bola se asienta en la boca del agujero: siempre con la forma entera"


def test_a_stack_rests_where_it_did_with_every_convex_piece(add, sim, monkeypatch):
    for i in range(2):
        add(f"p_{i}", plate(), pos=(0.4 * i, 0.3 * i, 8 * i), density=1200)
    light = sim(duration=0.1, timestep_ms=1)
    monkeypatch.setattr(motion_run, "smooth_parts", lambda *a, **k: {})
    full = sim(duration=0.1, timestep_ms=1, title="entera")
    assert light["stable"] and full["stable"]
    ends = [{x["part"]: x["position"] for x in s["parts"]} for s in (light, full)]
    start = {f"p_{i}": (0.4 * i, 0.3 * i, 8 * i) for i in range(2)}
    for p, at in start.items():
        assert ends[0].get(p, at) == pytest.approx(ends[1].get(p, at), abs=0.1), p
    force = [{frozenset((c["a"], c["b"])): c["mean_force_N"] for c in s["contacts"]} for s in (light, full)]
    assert force[0].keys() == force[1].keys()
    weight = plate().volume * 1200e-9 * 9.81
    top = frozenset(("p_0", "p_1"))
    assert force[0][top] == pytest.approx(weight, rel=0.03), "lo que pesa la de encima"
    assert abs(force[0][top] - weight) <= abs(force[1][top] - weight), "y no se acerca menos que con todos los trozos"


def test_a_pin_still_falls_through_its_hole(add, sim, run):
    add("p_plate", plate(), pos=(0, 0, 40))
    run("joints.create", type="fixed", child="p_plate")
    add("p_pin", Cylinder(1.8, 12), pos=(9, 0, 60), density=1200)
    s = sim(duration=0.5)
    assert next(x for x in s["parts"] if x["part"] == "p_pin")["position"][2] < 30


def test_partitions_made_by_helpers_are_the_ones_made_here(add, rt, monkeypatch, tmp_path):
    """Con muchas piezas nuevas las hacen otros procesos: mismos trozos, mismo error y misma forma lisa."""
    import numpy as np

    from agent3d.plugins.motion import shapes

    def made(folder, helped):
        monkeypatch.setenv("AGENT3D_BUILDERS", "1" if helped else "0")
        monkeypatch.setattr("agent3d.plugins.forge.builders.MAX", 2)  # También en un equipo de pocos núcleos
        monkeypatch.setattr("agent3d.plugins.forge.builders.COLD", 0.0)
        monkeypatch.setattr("agent3d.plugins.forge.builders.WARM", 0.0)
        rt.jobs.cache_dir = tmp_path / folder
        shapes._cache.clear()
        calls = []
        real = shapes._prismatic
        monkeypatch.setattr(shapes, "_prismatic", lambda *a, **k: (calls.append(1), real(*a, **k))[1])
        doc, store = rt.project.document, rt.project.geometry
        gids = [p.geometry for p in doc.parts.values()]
        hulls = shapes.convex_parts(rt.jobs, store, gids, draft=False)
        flat = smooth_parts(rt.jobs, store, gids)
        shapes.close(rt.jobs)
        return [hulls[g] for g in gids], [flat[g] for g in gids], [shapes.solid(store, g, "draft").hulls_error for g in gids], len(calls)

    for i in range(3):
        add(f"p_{i}", plate(2.0 + 0.1 * i), pos=(0, 0, 10 * i))
    here, there = made("aqui", False), made("fuera", True)
    assert here[3] >= 3 and there[3] == 0, "las hicieron los ayudantes"
    for a, b in zip(here[0], there[0], strict=True):
        assert len(a) == len(b) and all(np.array_equal(x, y) for x, y in zip(a, b, strict=True))
    for a, b in zip(here[1], there[1], strict=True):
        assert (a.plug, a.blunt) == (b.plug, b.blunt) and len(a.hulls) == len(b.hulls)
    assert here[2] == there[2]
