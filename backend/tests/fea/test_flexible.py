"""Piezas que se doblan mucho: contra la viga con giro grande, el clip y el muelle helicoidal de manual."""

from __future__ import annotations

import math

import pytest
from build123d import Box, Circle, Cylinder, Helix, Plane, Pos, sweep

pytestmark = pytest.mark.usefixtures("_tools")


def test_cantilever_with_large_rotation(run, job, add, face):
    """P·L²/EI = 2: la punta baja 0,4935 L y se acerca 0,1606 L (Bisshopp y Drucker, 1945). La cuenta lineal daría 0,667 L."""
    long, side, young = 100, 2, 3300
    geo = add(Box(long, side, side), material="pla")
    study = run("fea.create_study", part="p_pieza", model="large")["id"]
    run("fea.set_fixture", faces=[face(geo, 0, -1)])
    run("fea.set_load", kind="force", faces=[face(geo, 0, 1)], value=2 * young * side**4 / 12 / long**2, direction="-z")
    r = job("fea.solve", quality="draft")
    assert r["max_displacement"]["value"] / long == pytest.approx(math.hypot(0.4935, 0.1606), rel=0.02)
    curve = r["flex"]["curve"]
    assert len(curve) > 5 and curve[-1][1] == pytest.approx(2 * young * side**4 / 12 / long**2, rel=0.01)
    run("fea.update_study", study=study, model="linear")
    assert job("fea.solve", quality="draft")["max_displacement"]["value"] / long == pytest.approx(0.667, rel=0.02)


def test_a_clip_says_how_hard_and_whether_it_gives(run, job, add, face):
    """Clip recto: F = 3·E·I·y/L³ y deformación 1,5·h·y/L²."""
    long, wide, high, y = 20, 5, 1.5, 0.6
    geo = add(Box(long, wide, high), material="petg")
    run("fea.create_study", part="p_pieza", model="large")
    run("fea.set_fixture", faces=[face(geo, 0, -1)])
    tip = face(geo, 0, 1)
    load = run("fea.set_load", kind="move", faces=[tip], value=y, direction="-z")["load"]
    assert load["unit"] == "mm"
    r = job("fea.solve", quality="normal")
    force = 3 * 2050 * wide * high**3 / 12 * y / long**3
    assert r["flex"]["force_n"] == pytest.approx(force, rel=0.06) and r["flex"]["limit_percent"] is None and r["equilibrium_error_percent"] < 1
    assert r["reactions"][0]["magnitude"] == pytest.approx(force, rel=0.06)
    push = run("fea.set_load", study=r["study"], kind="force", faces=[tip], value=5, direction="-z")["load"]
    assert any("no cambia el resultado" in w for w in job("fea.solve", quality="draft")["warnings"]), "una fuerza en la cara que ya se mueve no hace nada, y se dice"
    run("fea.remove_condition", ids=[push["id"]])
    run("fea.set_load", load=load["id"], value=6)
    far = job("fea.solve", quality="draft")
    # Con 1,5·h·y/L² el PETG llega a 47 MPa hacia los 4 mm.
    assert far["flex"]["limit_percent"] == pytest.approx(100 * 47 / 2050 / (1.5 * high * 6 / long**2), rel=0.15)
    # Con giro grande bajar 0,3 L pide un 11 % más que en línea recta (P·L²/EI = 1,0 baja 0,3017 L; Bisshopp y Drucker).
    assert far["flex"]["force_n"] == pytest.approx(1.11 * 10 * force, rel=0.05)
    assert "Pasa de su límite" in far["warnings"][0]


def test_helical_spring(run, job, add, face):
    """k = G·d⁴/(8·D³·n). Dos platos en los extremos, para que la fuerza vaya por el eje como en la fórmula."""
    wire, coil, turns, tall = 2.0, 20.0, 3, 18
    path = Helix(pitch=6, height=tall, radius=coil / 2)
    plate = Cylinder(coil / 2 + 1, 3)
    geo = add(sweep(Plane(origin=path @ 0, z_dir=path % 0) * Circle(wire / 2), path=path) + Pos(0, 0, -2) * plate + Pos(0, 0, tall + 2) * plate, material="steel")
    run("fea.create_study", part="p_pieza", model="large")
    run("fea.set_fixture", faces=[face(geo, 2, -1)])
    run("fea.set_load", kind="move", faces=[face(geo, 2, 1)], value=1, direction="z")
    r = job("fea.solve", quality="draft")
    assert r["flex"]["stiffness_n_mm"] == pytest.approx(210000 / 2.6 * wire**4 / (8 * coil**3 * turns), rel=0.1)
