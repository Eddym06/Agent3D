from __future__ import annotations

import math

import pytest

from agent3d.core.errors import A3DError
from agent3d.plugins.fea import fatigue


@pytest.mark.parametrize(("material", "stress", "cycles"), [("asa", 11.79, 47978), ("asa", 21.89, 1519), ("pc", 13.35, 11269), ("nylon", 18.44, 29657), ("pc_abs", 8.29, 83566), ("petg", 13.5, 35140)])
def test_the_range_holds_what_was_measured(material, stress, cycles):
    low, high = fatigue.life(material, stress, "release")
    assert low < cycles < high <= 20 * low


def test_more_stress_or_a_full_turn_lasts_less():
    for m in fatigue.CURVES:
        lives = [fatigue.life(m, s, "release")[0] for s in (5, 10, 15, 25)]
        assert lives == sorted(lives, reverse=True), m
        assert fatigue.life(m, 12, "reverse")[0] < fatigue.life(m, 12, "release")[0] or m == "asa"
    assert fatigue.life("pc", 1, "release") == (1e6, math.inf) and fatigue.life("pla", 60, "reverse")[1] <= 10


def test_petg_matches_its_paper():
    """El artículo da 5,4 MPa a 10⁵ ciclos de flexión que da la vuelta, por lo bajo: el rango tiene que contenerlo y no prometer más de lo ensayado."""
    low, high = fatigue.life("petg", 5.4, "reverse")
    assert low > 1e5 and high == math.inf
    for stress, cycles in ((24.0, 4511), (14.0, 29019), (9.3, 64471), (6.1, 201947)):
        a, b = fatigue.life("petg", stress, "reverse")
        assert a < cycles < b
    slack = fatigue.estimate(_summary("petg", max_von_mises={"value": 3.0}), "release")
    assert slack["text"] == "más de cien mil" and slack["sources"] == [fatigue.PETG_PULL]


def test_words():
    assert fatigue.say(3000, 8000, 1e6) == "miles" and fatigue.say(3e4, 4e5, 1e6) == "entre decenas de miles y cientos de miles"
    assert fatigue.say(1e6, math.inf, 1e6) == "más de un millón" and fatigue.say(1e5, math.inf, 1e5) == "más de cien mil"


def _summary(material="nylon", **more):
    return {"material": material, "material_name": "X", "max_von_mises": {"value": 15.0}, "max_away": None, "layers": None, "plastic": None, **more}


def test_layers_can_rule_and_it_refuses_without_curves():
    flat = fatigue.estimate(_summary(), "release")
    pulled = fatigue.estimate(_summary(layers={"max_tension": {"value": 14.0}}), "release")
    assert flat["draft"] and flat["governs"] == "plane" and pulled["governs"] == "layers" and pulled["cycles_low"] < flat["cycles_low"]
    for bad, code in ((_summary("petg_cf"), "fatigue_unknown"), (_summary("steel"), "fatigue_unknown"), (_summary(kind="warp"), "fatigue_result"), (_summary(plastic={"max_strain_percent": 1}), "fatigue_yields")):
        with pytest.raises(A3DError) as why:
            fatigue.estimate(bad, "release")
        assert why.value.code == code
