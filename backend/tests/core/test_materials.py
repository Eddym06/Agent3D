from __future__ import annotations

import pytest

from agent3d.core.materials import ACROSS, CATALOG, ELASTOMERS, PRINTED, THERMAL, recognise
from agent3d.plugins.fea.plastics import PLASTICS, pull
from agent3d.plugins.print.cabin import CABIN
from agent3d.plugins.print.check import WARP


def test_printed_plastics_are_known_everywhere():
    """Un plástico que se imprime tiene ficha, riesgo de despegue y, si la hoja lo mide, resistencia entre capas menor que en la capa."""
    assert set(PRINTED) == set(WARP) <= set(CATALOG)
    assert set(ACROSS) <= set(PRINTED) and set(THERMAL) <= set(CATALOG)
    assert all(0 < z <= (CATALOG[k].ultimate_strength or 0) for k, (z, _) in ACROSS.items())
    assert set(CABIN) - {"nylon_cf"} <= set(PRINTED) and all(CATALOG[k].source for k in PRINTED)


def test_warping_scale_follows_the_plastics_table():
    for k in ("asa", "pc", "pc_abs", "pei", "pla_cf", "petg_cf", "abs_cf", "pa6_cf", "pa12_cf", "paht_cf", "pet_cf", "ppa_cf"):
        assert WARP[k] == pytest.approx(pull(k, 25) / pull("abs", 25), abs=0.06), k
    assert not set(PLASTICS) & set(ELASTOMERS)


@pytest.mark.parametrize(("name", "id"), [("Bambu PETG-CF", "petg_cf"), ("PA6-GF", "pa6_gf"), ("PA-CF", "pa6_cf"), ("PAHT-CF", "paht_cf"), ("PC-ABS", "pc_abs"), ("ASA", "asa"),
                                          ("PETG HF", "petg"), ("PLA Basic", "pla"), ("Nylon 6/6", "nylon"), ("PET-CF", "pet_cf"), ("AISI 304", "stainless"), ("Carbon fiber sheet", None)])
def test_recognises_filament_names(name, id):
    assert recognise(name) == id
