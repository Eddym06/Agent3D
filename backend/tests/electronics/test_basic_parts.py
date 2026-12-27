"""Las ocho piezas básicas con cuerpo propio: mismas patas en ficha y modelo, y la simulación que ya tenían."""

from __future__ import annotations

import pytest

from agent3d.plugins.electronics.checking import MODEL_DIR, SPEC_DIR, review
from agent3d.plugins.electronics.schema import catalog
from tests.electronics.test_rig import ask, montar  # noqa: F401 - se usan como accesorios

BASIC = {"resistor": "resistor", "capacitor_electrolytic": "capacitor", "led": "led", "diode_1n4007": "diode", "npn": "npn",
         "mosfet_irlz44n": "nmos", "button": "switch", "potentiometer": "potentiometer"}


@pytest.mark.parametrize("name", BASIC)
def test_complies_and_keeps_its_logic(name):
    spec = catalog()[name]
    assert spec["kind"] == "device" and spec["device"] == BASIC[name] and spec["pins"].keys() == set(spec["maps"].values()) | {p for g in spec["joined"] for p in g}
    assert (MODEL_DIR / name / "modelo.glb").stat().st_size < 80 * 1024
    done = review(name, SPEC_DIR / name / "ficha.json", MODEL_DIR / name / "modelo.glb", SPEC_DIR / name / "forma.forge", echo=False)
    assert not done.bad, done.bad


def test_mosfet_switches_a_load_and_the_diode_keeps_its_figures(montar, ask):  # noqa: F811
    """Un pin de 5 V manda 0,5 A con el IRLZ44N; el 1N4007 en serie se queda cerca de 1 V."""
    parts = {"s": {"type": "supply", "props": {"volts": 12}}, "load": {"type": "resistor", "props": {"resistance": 22, "pmax_w": 10, "rth_ja": 5}}, "d": {"type": "diode_1n4007"},
             "q": {"type": "mosfet_irlz44n"}, "g": {"type": "resistor", "props": {"resistance": 10_000}}}
    wires = [("s.POS", "d.A"), ("d.K", "load.1"), ("load.2", "q.D"), ("q.S", "s.NEG"), ("s.NEG", "uno.GND"), ("uno.D4", "q.G"), ("q.G", "g.1"), ("g.2", "uno.GND")]
    _, off = montar(parts, wires)
    assert abs(off["components"]["load"]["current_mA"]) < 1
    on = ask("l1")["components"]
    print({k: on[k] for k in parts})
    assert 470 < on["load"]["current_mA"] < 530 and on["q"]["volts"] < 0.1 and 0.8 < on["d"]["volts"] < 1.15
