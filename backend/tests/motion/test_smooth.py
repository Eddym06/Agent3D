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
    light = sim(duration=0.6)
    monkeypatch.setattr(motion_run, "smooth_parts", lambda *a, **k: {})
    full = sim(duration=0.6, title="entera")
    assert light["stable"] and full["stable"]
    ends = [{x["part"]: x["position"] for x in s["parts"]} for s in (light, full)]
    start = {f"p_{i}": (0.4 * i, 0.3 * i, 8 * i) for i in range(2)}
    for p, at in start.items():
        assert ends[0].get(p, at) == pytest.approx(ends[1].get(p, at), abs=0.1), p
    force = [{frozenset((c["a"], c["b"])): c["mean_force_N"] for c in s["contacts"]} for s in (light, full)]
    assert force[0].keys() == force[1].keys()
    for k in force[0]:
        assert force[0][k] == pytest.approx(force[1][k], rel=0.03)


def test_a_pin_still_falls_through_its_hole(add, sim, run):
    add("p_plate", plate(), pos=(0, 0, 40))
    run("joints.create", type="fixed", child="p_plate")
    add("p_pin", Cylinder(1.8, 12), pos=(9, 0, 60), density=1200)
    s = sim(duration=0.5)
    assert next(x for x in s["parts"] if x["part"] == "p_pin")["position"][2] < 30
