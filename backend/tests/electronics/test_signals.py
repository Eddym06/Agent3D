"""Señales rápidas: la sección contra las soluciones conocidas, el rebote contra la cuenta a mano y contra ngspice, y una placa pequeña entera."""

from __future__ import annotations

import math
import os

import numpy as np
import pytest
from scipy.special import ellipk

from agent3d.core.errors import A3DError
from agent3d.plugins.electronics import signals


def microstrip(w, h, er, t):
    """Hammerstad y Jensen, con el grosor del cobre."""
    u, thick = w / h, t / h
    wide = thick / math.pi * math.log(1 + 4 * math.e * math.tanh(math.sqrt(6.517 * u)) ** 2 / thick)
    ur = u + 0.5 * (1 + 1 / math.cosh(math.sqrt(er - 1))) * wide
    f = 6 + (2 * math.pi - 6) * math.exp(-((30.666 / ur) ** 0.7528))
    a = 1 + math.log((ur**4 + (ur / 52) ** 2) / (ur**4 + 0.432)) / 49 + math.log(1 + (ur / 18.1) ** 3) / 18.7
    eff = (er + 1) / 2 + (er - 1) / 2 * (1 + 10 / ur) ** (-a * 0.564 * ((er - 0.9) / (er + 3)) ** 0.053)
    return 376.73 / (2 * math.pi) * math.log(f / ur + math.sqrt(1 + 4 / ur**2)) / math.sqrt(eff)


@pytest.mark.parametrize(("w", "h", "er", "t"), [(0.2, 0.12, 4.1, 0.035), (1, 0.2, 4.3, 0.035), (3, 1.6, 4.3, 0.035)])
def test_a_track_over_a_plane(w, h, er, t):
    assert signals.section(w, t, (h, er), None)[0] == pytest.approx(microstrip(w, h, er, t), rel=0.015)


@pytest.mark.parametrize(("w", "s"), [(0.1, 0.1), (0.3, 0.3), (0.8, 0.1)])
def test_tracks_between_two_planes(w, s):
    """Solución exacta con cobre sin grosor (Cohn), sola y en par."""
    b, side = 0.4, (0.199, 4.3)
    k = 1 / math.cosh(math.pi * w / 2 / b)
    alone = 29.976 * math.pi / math.sqrt(4.3) * ellipk(k * k) / ellipk(1 - k * k)
    odd = math.tanh(math.pi * w / 2 / b) / math.tanh(math.pi * (w + s) / 2 / b)
    pair = 29.976 * math.pi / math.sqrt(4.3) * ellipk(1 - odd * odd) / ellipk(odd * odd)
    assert signals.section(w, 0.002, side, side)[0] == pytest.approx(alone, rel=0.03)
    assert signals.section(w, 0.002, side, side, s)[0] == pytest.approx(pair, rel=0.035)


def test_bounce_by_hand():
    """25 Ω contra 50 Ω: el primer golpe llega a 2 · 3,3 · 50/75 = 4,4 V. Con 50 Ω no se pasa."""
    assert signals.bounce([(50, 1e-9)], 1e-10, 3.3, 25, 1e6, 0)["peak_V"] == pytest.approx(4.4, rel=0.005)
    assert signals.bounce([(50, 1e-9)], 1e-10, 3.3, 50, 1e6, 0)["peak_V"] == pytest.approx(3.3, rel=0.005)


@pytest.mark.skipif(not os.environ.get("AGENT3D_NGSPICE"), reason="falta ngspice")
def test_bounce_against_ngspice():
    from agent3d.plugins.electronics import spice

    deck = "Rebote\nV1 s 0 PWL(0 0 0.5n 3.3 50n 3.3)\nR1 s a 20\nT1 a 0 b 0 Z0=60 TD=0.8n\nT2 b 0 c 0 Z0=45 TD=0.5n\nC1 c 0 5p\nR2 c 0 1meg\n.tran 5p 20n 0 5p\n.end"
    curve = spice.run(deck, ["v(c)"])["curves"]["v(c)"]
    got = signals.bounce([(60, 0.8e-9), (45, 0.5e-9)], 0.5e-9, 3.3, 20, 1e6, 5e-12)
    assert got["peak_V"] == pytest.approx(max(curve["y"]), rel=0.01)


def track(net, x0, y0, x1, y1, layer="F.Cu", width=0.2):
    return {"kind": "segment", "net": net, "layer": layer, "width": width, "start": [x0, y0], "end": [x1, y1], "length": math.hypot(x1 - x0, y1 - y0)}


def board(tracks, plane=((0, 0), (100, 0), (100, 50), (0, 50)), stackup=True):
    stack = [{"name": "F.Cu", "mm": 0.035}, {"name": "", "mm": 0.12, "er": 4.1, "tand": 0.02}, {"name": "B.Cu", "mm": 0.035}] if stackup else []
    return {"layers": ["F.Cu", "B.Cu"], "thickness_mm": 1.6, "pads": [], "tracks": tracks, "vias": [], "stackup": stack,
            "zones": [{"net": "GND", "layers": ["B.Cu"], "polygons": [], "filled_polygons": [[list(p) for p in plane]]}]}


def test_a_whole_board():
    tracks = [track("CLK", 5, 40, 95, 40), track("D+", 5, 10, 60, 10), track("D-", 5, 10.35, 60, 10.35), track("D-", 60, 10.35, 60, 15.35), track("GND", 0, 0, 5, 0)]
    out = signals.analyze(board(tracks), rise_ns=0.2, nets=[])
    nets = {n["net"]: n for n in out["nets"]}
    assert set(nets) == {"CLK", "D+", "D-"}
    clk = nets["CLK"]
    assert clk["ohm"] == pytest.approx(51.7, abs=1) and clk["delay_ps"] == pytest.approx(90e-3 * math.sqrt(2.93) / 299792458 * 1e12, rel=0.02)
    assert clk["overshoot_V"] > 0.5 and 20 < clk["series_ohm"] < 35
    [pair] = out["pairs"]
    assert pair["skew_mm"] == 5 and 80 < pair["ohm"] < 103 and pair["together"] > 0.9
    assert {w["code"] for w in out["warnings"]} == {"reflection", "pair_skew"}
    slow = signals.analyze(board(tracks), rise_ns=20, nets=[])
    assert not slow["warnings"] and not any(n["long"] for n in slow["nets"])  # Lento: la misma placa no tiene nada que decir


def test_a_track_that_leaves_its_plane_and_an_unknown_stackup():
    out = signals.analyze(board([track("CLK", 5, 25, 95, 25)], plane=((0, 0), (50, 0), (50, 50), (0, 50)), stackup=False), rise_ns=0.2, nets=["CLK"])
    codes = [w["code"] for w in out["warnings"]]
    assert codes[0] == "stackup_assumed" and np.isfinite(out["nets"][0]["ohm"])
    with pytest.raises(A3DError):
        signals.analyze(board([]), rise_ns=1, nets=["NADA"])
