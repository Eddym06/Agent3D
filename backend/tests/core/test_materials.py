from __future__ import annotations

import pytest

from agent3d.core.materials import ACROSS, CATALOG, CLOTH, ELASTOMERS, PRINTED, THERMAL, recognise
from agent3d.plugins.fea.plastics import PLASTICS, pull
from agent3d.plugins.print.cabin import CABIN
from agent3d.plugins.print.check import WARP


def test_printed_plastics_are_known_everywhere():
    """Un plástico que se imprime tiene ficha, riesgo de despegue y, si la hoja lo mide, resistencia entre capas menor que en la capa."""
    assert set(PRINTED) == set(WARP) <= set(CATALOG)
    assert set(ACROSS) <= set(PRINTED) and set(THERMAL) <= set(CATALOG)
    assert all(0 < z <= (CATALOG[k].ultimate_strength or 0) for k, (z, _) in ACROSS.items())
    assert set(CABIN) - {"nylon_cf"} <= set(PRINTED) and all(CATALOG[k].source for k in PRINTED)


def test_the_materials_of_everyday_objects_say_where_their_numbers_come_from():
    for k, (density, young) in {"silicone": (1130, 2.5), "glass": (2500, 70000), "acrylic": (1190, 3300)}.items():
        m = CATALOG[k]
        assert (m.density, m.young) == (density, young) and m.yield_strength is None and m.ultimate_strength and m.source and THERMAL[k]["source"]
    assert "Fricción sin dato fiable" in (CATALOG["silicone"].source or "") and "Fricción sin dato fiable" in (CATALOG["glass"].source or "")
    s = 50  # Dureza Shore A de la silicona; la relación de Gent (1958) da su módulo
    assert CATALOG["silicone"].young == pytest.approx(0.0981 * (56 + 7.62336 * s) / (0.137505 * (254 - 2.54 * s)), rel=0.03)


def test_cloth_and_leather_leave_empty_what_nobody_measured():
    leather, woven, cotton = (CATALOG[k] for k in ("leather", "nylon_woven", "cotton"))
    # Las nueve muestras de cuero del artículo: rigidez y rotura en MPa
    young, breaks = (53, 24.1, 30.6, 49.4, 38.5, 32.1, 39.9, 28.1, 29.6), (10.8, 5.82, 5.59, 11.5, 9.83, 9.19, 7.59, 7.68, 7.51)
    assert leather.young == pytest.approx(sum(young) / 9, rel=0.02) and leather.ultimate_strength == pytest.approx(sum(breaks) / 9, rel=0.02)
    # Cintas MIL-W-4088: ancho y grosor medio en pulgadas, onzas por yarda y libras de rotura mínima
    webs = [(1.718, .08, 2.35, 6000), (1.718, .055, 1.6, 4000), (1, .0575, 1.15, 2500), (1, .13, 2.05, 6000), (1.718, .1, 2.9, 7000), (1.718, .1225, 3.7, 9500), (1.75, .115, 4.1, 10000),
            (3, .0825, 4, 9000), (2.25, .095, 3.8, 8700), (1.25, .075, 1.7, 3600), (1, .1025, 1.5, 4500), (1.718, .0625, 2, 4500), (1.718, .04, 1.15, 2500), (3, .0325, 1.2, 1800),
            (1.718, .105, 3.5, 9500), (1.75, .165, 4.9, 15000)]
    assert woven.density == pytest.approx(sum(oz * 0.0283495 / (w * t * 36 * 1.6387e-5) for w, t, oz, _ in webs) / 16, rel=0.02)
    assert woven.ultimate_strength == pytest.approx(sum(lb * 4.448 / (w * t * 645.16) for w, t, _, lb in webs) / 16, rel=0.02)
    # Telas Ventile: g/m² y rotura mínima por trama, N en 5 cm
    weft = [n / 0.05 / g * cotton.density * 1e-3 for g, n in ((145, 650), (170, 650), (200, 650), (240, 750), (270, 1000), (300, 1400))]
    assert cotton.ultimate_strength == pytest.approx(sum(weft) / 6, rel=0.05)
    assert all(m.poisson is None and "Poisson" in m.source and "vacío" in m.source for m in (leather, woven, cotton))
    assert woven.young is None and cotton.young is None and not set(CLOTH) & set(THERMAL)


def test_warping_scale_follows_the_plastics_table():
    for k in ("asa", "pc", "pc_abs", "pei", "pla_cf", "petg_cf", "abs_cf", "pa6_cf", "pa12_cf", "paht_cf", "pet_cf", "ppa_cf"):
        assert WARP[k] == pytest.approx(pull(k, 25) / pull("abs", 25), abs=0.06), k
    assert not set(PLASTICS) & set(ELASTOMERS)


@pytest.mark.parametrize(("name", "id"), [("Bambu PETG-CF", "petg_cf"), ("PA6-GF", "pa6_gf"), ("PA-CF", "pa6_cf"), ("PAHT-CF", "paht_cf"), ("PC-ABS", "pc_abs"), ("ASA", "asa"),
                                          ("PETG HF", "petg"), ("PLA Basic", "pla"), ("Nylon 6/6", "nylon"), ("PET-CF", "pet_cf"), ("AISI 304", "stainless"), ("Carbon fiber sheet", None),
                                          ("Silicone Rubber", "silicone"), ("Silicon Steel", "steel"), ("Nitrile rubber", "rubber"), ("Acrylic (Medium-high impact)", "acrylic"), ("Plexiglás PMMA", "acrylic"),
                                          ("Soda-lime glass", "glass"), ("Vidrio templado", "glass"), ("E-Glass Fiber", None), ("PTFE glass filled", None),
                                          ("Leather, full grain", "leather"), ("Cuero", "leather"), ("Nylon webbing 25 mm", "nylon_woven"), ("Tela de nailon", "nylon_woven"), ("Cotton canvas", "cotton"), ("Algodón", "cotton")])
def test_recognises_filament_names(name, id):
    assert recognise(name) == id
