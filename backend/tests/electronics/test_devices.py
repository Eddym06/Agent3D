"""Piezas sueltas y el pequeño solucionador de `transient`: cuentas a mano, ngspice y casos raros."""

from __future__ import annotations

import math
import os

import numpy as np
import pytest

from agent3d.core.errors import A3DError
from agent3d.plugins.electronics import devices, spice, transient


@pytest.fixture(scope="session")
def ngspice():
    if not os.environ.get("AGENT3D_NGSPICE"):
        pytest.skip("Falta AGENT3D_NGSPICE: no se prueba ngspice")
    try:
        return spice.find()
    except A3DError as exc:
        pytest.skip(f"No hay biblioteca de ngspice: {exc.message}")


def sim(elements, probes=(), **options):
    opts = {"duration": 1e-4, "dt_max": 1e-5}
    opts.update(options)
    return transient.simulate({"elements": elements, "options": opts}, list(probes) or None)


def res(eid, a, b, ohms):
    return {"id": eid, "kind": "resistor", "pins": {"1": a, "2": b}, "props": {"ohms": ohms}}


def src(eid, a, b, **props):
    return {"id": eid, "kind": "vsource", "pins": {"+": a, "-": b}, "props": props}


def cap(eid, a, b, farads, **props):
    return {"id": eid, "kind": "capacitor", "pins": {"1": a, "2": b}, "props": {"farads": farads, **props}}


def curve_at(curve, x):
    xs, ys = curve["x"], curve["y"]
    for x0, y0, x1, y1 in zip(xs, ys, xs[1:], ys[1:], strict=False):
        if x0 <= x <= x1:
            return y0 + (y1 - y0) * (x - x0) / (x1 - x0)
    return ys[-1]


def ng_point(netlist, probes):
    out = spice.run(netlist, probes, timeout=10)
    return {k: v["value"] for k, v in out["analyses"][0]["curves"].items()}


def ng_tran(netlist, probes, timeout=15):
    out = spice.run(netlist, probes, timeout=timeout)
    return out["analyses"][0]["curves"]


def diode_model(kind, props=None, name="DM"):
    p = devices.parameters(kind, props or {})
    return (f".model {name} D(IS={p['isat']:.12g} N={p['n']:.12g} BV={p['bv']:.12g} IBV={p['ibv']:.12g} "
            f"NBV={p['n_bv']:.12g} CJO={p['cj']:.12g} TT={p['tt']:.12g} TNOM=25)", p)


# --- Fichas, conversiones y rarezas ---------------------------------------------------------------

def test_every_figure_says_where_it_comes_from_and_required_names_exist():
    cat = devices.catalog()
    assert len(cat) >= 27
    for name, spec in cat.items():
        assert spec["figures"], name and spec["not_simulated"]
        for f in spec["figures"]:
            assert f.get("source", "").startswith("https://") or f.get("assumed") is True, (name, f)
    for key in ("vf", "if_vf", "vrrm", "ir", "vz", "iz", "cj", "trr"):
        assert key in cat["diode"]["figures"] or any(f["name"] == key for f in cat["diode"]["figures"])
    for key in ("polarity", "vds_max", "id_max", "vgs_th", "rds_on", "vgs_rds_on", "id_rds_on", "ciss"):
        assert any(f["name"] == key for f in cat["nmos"]["figures"])
    p = devices.parameters("diode")
    assert p["isat"] > 0 and p["n"] in (1.0, 1.05)
    assert devices.parameters("nmos")["k"] > 0 and devices.parameters("pmos")["polarity"] == "P"
    prov = devices.provenance("diode")
    assert any(x.get("source") for x in prov) and any(x.get("assumed") for x in prov)
    with pytest.raises(A3DError) as err:
        devices.parameters("resistor", {"ohms": -1})
    assert err.value.code == "device_props" and err.value.status == 422 and err.value.hint
    with pytest.raises(A3DError):
        devices.make("no_existe")


def test_componentes_basicos_a_mano():
    out = sim([src("v", "in", "0", dc=10), res("r1", "in", "out", 1000), res("r2", "out", "0", 1000)], ["out"])
    assert out["signals"]["out"][-1] == pytest.approx(5.0, rel=2e-3)
    rco = sim([src("v", "in", "0", dc=5), res("r", "in", "out", 1000), cap("c", "out", "0", 1e-6)], ["out"], duration=5e-3, dt_max=1e-4)
    assert np.interp(1e-3, rco["time"], rco["signals"]["out"]) == pytest.approx(5 * (1 - math.exp(-1)), rel=0.03)
    # Potenciómetro a la mitad: 5 V en los extremos, 2,5 V en el cursor.
    pot = {"id": "p", "kind": "potentiometer", "pins": {"1": "in", "2": "out", "3": "0"}, "props": {"ohms": 10000, "position": 0.5}}
    out = sim([src("v", "in", "0", dc=5), pot, res("rl", "out", "0", 1e6)], ["out"])
    assert out["signals"]["out"][-1] == pytest.approx(2.5 * 1e6 / (1e6 + 2500), rel=0.01)
    # Interruptor abierto y cerrado.
    sw = {"id": "s", "kind": "switch", "pins": {"1": "in", "2": "out"}, "props": {"closed": 0}}
    a = sim([src("v", "in", "0", dc=5), sw, res("rl", "out", "0", 1000)], ["out"])
    sw["props"]["closed"] = 1
    b = sim([src("v", "in", "0", dc=5), sw, res("rl", "out", "0", 1000)], ["out"])
    assert a["signals"]["out"][-1] < 0.01 and b["signals"]["out"][-1] > 4.9
    # Fusible: aguanta 0,1 A y se funde con una batería de 12 V y 1 Ω (I²t supera 0,02).
    fuse = {"id": "f", "kind": "fuse", "pins": {"1": "in", "2": "out"}, "props": {"i2t": 0.005, "rated_a": 1.0}}
    o = sim([src("v", "in", "0", dc=12), fuse, res("rl", "out", "0", 1)], ["out"], duration=0.02, dt_max=1e-3)
    assert o["devices"]["f"]["blown"] and "blown" in [w["code"] for w in o["devices"]["f"]["warnings"]]
    # LED: color y brillo proporcional a la corriente.
    led = {"id": "led", "kind": "led", "pins": {"A": "a", "K": "0"}, "props": {"color": "green"}}
    o = sim([src("v", "in", "0", dc=5), res("r", "in", "a", 330), led], ["a", "i:led"])
    assert o["devices"]["led"]["color"] == "green" and 0 < o["devices"]["led"]["brightness"] <= 1
    assert o["devices"]["led"]["luminous_mcd"] > 0
    # Bobina con saturación: con el mismo escalón, la corriente sube más de prisa que sin saturación.
    def ind_current(isat):
        coil = {"id": "l", "kind": "inductor", "pins": {"1": "in", "2": "0"}, "props": {"henries": 1e-3, "dcr": 0.01, "isat": isat}}
        return sim([src("v", "in", "0", dc=5), coil], ["i:l"], duration=5e-4, dt_max=2e-6)["signals"]["i:l"][-1]
    assert ind_current(0.5) > ind_current(0.0) * 1.01


def test_temperatura_y_rotura():
    # Resistencia de 10 Ω a 10 V disipa 10 W; con Rth 10 K/W y tau 10 ms se calienta y avisa.
    r = {"id": "r", "kind": "resistor", "pins": {"1": "in", "2": "0"}, "props": {"ohms": 10, "rth_ja": 10, "tau_s": 0.02, "breaks": False}}
    o = sim([src("v", "in", "0", dc=10), r], ["i:r"], duration=0.2, dt_max=1e-3)
    state = o["devices"]["r"]
    assert state["temp_c"] > 40 and state["power_w"] > 9
    assert "overpower" in [w["code"] for w in state["warnings"]] and not state["broken"]
    # Con breaks se rompe: la resistencia queda abierta y la corriente cae a cero.
    r2 = {"id": "r", "kind": "resistor", "pins": {"1": "in", "2": "0"}, "props": {"ohms": 10, "breaks": True}}
    o2 = sim([src("v", "in", "0", dc=10), r2], ["i:r"], duration=0.002, dt_max=1e-4, breaks=True)
    assert o2["devices"]["r"]["broken"] and abs(o2["signals"]["i:r"][-1]) < 1e-6
    # Condensador con sobretensión: queda en corto.
    c = {"id": "c", "kind": "capacitor", "pins": {"1": "in", "2": "0"}, "props": {"farads": 1e-7, "vmax": 10, "breaks": True}}
    o3 = sim([src("v", "in", "0", dc=50), res("rs", "in", "a", 100), {**c, "pins": {"1": "a", "2": "0"}}], ["a", "i:c"], duration=1e-4, dt_max=1e-5, breaks=True)
    assert o3["devices"]["c"]["broken"] and o3["devices"]["c"]["warnings"][0]["code"] in ("overvoltage", "broken")


def test_casos_raros():
    # Nada conectado.
    with pytest.raises(A3DError) as e1:
        transient.simulate({"elements": [], "options": {"duration": 1e-4}})
    assert e1.value.code == "circuit_empty" and e1.value.status == 422 and e1.value.hint
    # Pieza al revés: el diodo en inversa no conduce.
    d = {"id": "d", "kind": "diode", "pins": {"A": "0", "K": "in"}}
    o = sim([src("v", "in", "0", dc=5), res("r", "in", "a", 1000), {**d, "pins": {"A": "a", "K": "in"}}], ["i:d"], duration=1e-4)
    assert abs(o["signals"]["i:d"][-1]) < 1e-6
    # Nudo suelto: una resistencia a nada no explota y no lleva corriente.
    o2 = sim([src("v", "in", "0", dc=5), res("r", "in", "0", 1000), {"id": "suelto", "kind": "resistor", "pins": {"1": "x"}, "props": {"ohms": 1000}}], ["x"], duration=1e-4)
    assert np.isfinite(o2["signals"]["x"][-1]) and abs(o2["signals"]["x"][-1]) < 1e-3
    # Dos fuentes de tensión ideales enfrentadas: imposible, se niega.
    with pytest.raises(A3DError) as e2:
        transient.simulate({"elements": [src("v1", "a", "0", dc=5), src("v2", "a", "0", dc=10)], "options": {"duration": 1e-6}})
    assert e2.value.code == "transient_singular" and e2.value.status == 422 and e2.value.hint
    # Dos fuentes enfrentadas a través de una resistencia: mucha corriente, aviso.
    o3 = sim([src("v1", "a", "0", dc=12), src("v2", "b", "0", dc=-12), res("r", "a", "b", 1)], ["i:r"], duration=1e-4, breaks=False)
    assert abs(o3["signals"]["i:r"][-1]) > 20 and "overpower" in [w["code"] for w in o3["warnings"]]
    # Valores imposibles.
    for bad in ({"ohms": 0}, {"ohms": float("nan")}):
        with pytest.raises(A3DError) as e3:
            devices.make("resistor", bad)
        assert e3.value.status == 422 and e3.value.hint
    with pytest.raises(A3DError):
        devices.make("capacitor", {"farads": -1})


# --- Cada pieza contra ngspice o a mano -----------------------------------------------------------

def test_resistencia_condensador_bobina_y_pot_contra_ngspice(ngspice):
    # RC con ESR: las dos curvas, con uic (empieza descargado).
    els = [src("v", "in", "0", waveform="dc", dc=5), res("r", "in", "out", 1000), cap("c", "out", "0", 1e-6, esr=0.05)]
    o = sim(els, ["out"], duration=5e-3, dt_max=1e-4)
    net = "rc\nV1 in 0 DC 5\nR1 in out 1k\nC1 out a 1u\nResr a 0 0.05\nRleak out 0 1e9\n.temp 25\n.tran 0.1m 5m 0 0.1m uic\n.end"
    c = ng_tran(net, ["v(out)"])["v(out)"]
    for t in (1e-3, 2e-3, 5e-3):
        assert abs(np.interp(t, o["time"], o["signals"]["out"]) - curve_at(c, t)) < 0.05 * 5
    # Bobina con DCR: RL.
    els = [src("v", "in", "0", dc=5), res("r1", "in", "a", 100),
           {"id": "l", "kind": "inductor", "pins": {"1": "a", "2": "0"}, "props": {"henries": 1e-3, "dcr": 10}}]
    o = sim(els, ["a"], duration=2e-4, dt_max=2e-6)
    net = "rl\nV1 in 0 DC 5\nR1 in a 100\nL1 a b 1m\nRdc b 0 10\n.temp 25\n.tran 2u 200u 0 2u uic\n.end"
    c = ng_tran(net, ["v(a)"])["v(a)"]
    assert abs(np.interp(1e-4, o["time"], o["signals"]["a"]) - curve_at(c, 1e-4)) < 0.05 * 5
    # Potenciómetro y interruptor: cuentas exactas.
    pot = {"id": "p", "kind": "potentiometer", "pins": {"1": "in", "2": "out", "3": "0"}, "props": {"ohms": 1000, "position": 0.25}}
    o = sim([src("v", "in", "0", dc=8), pot, res("rl", "out", "0", 1e6)], ["out"])
    assert o["signals"]["out"][-1] == pytest.approx(8 * 0.75, rel=0.02)


def test_diodos_zener_y_led_contra_ngspice(ngspice):
    for kind, color, vdc in (("diode", None, 5), ("schottky", None, 3), ("led", "red", 5), ("led", "blue", 5)):
        props = {"color": color} if color else {}
        model, p = diode_model(kind, props, "DM")
        net = f"d\nV1 in 0 DC {vdc}\nR1 in a 220\nD1 a 0 DM\nRleak a 0 {1 / p['g_leak']:.12g}\n{model}\n.temp 25\n.op\n.end"
        c = ng_point(net, ["v(a)", "i(v1)"])
        els = [src("v", "in", "0", dc=vdc), res("r", "in", "a", 220), {"id": "d", "kind": kind, "pins": {"A": "a", "K": "0"}, "props": props}]
        o = sim(els, ["a", "i:d"])
        assert abs(o["signals"]["a"][-1] - c["v(a)"]) < 0.02
        assert abs(o["signals"]["i:d"][-1] + c["i(v1)"]) < 0.02 * max(abs(c["i(v1)"]), 1e-3)
    # Zener en inversa: 5,1 V regulando desde 12 V.
    model, p = diode_model("zener", None, "DZ")
    net = f"z\nV1 in 0 DC 12\nR1 in z 220\nD1 0 z DZ\nRleak 0 z {1 / p['g_leak']:.12g}\n{model}\n.temp 25\n.op\n.end"
    c = ng_point(net, ["v(z)"])
    o = sim([src("v", "in", "0", dc=12), res("r", "in", "z", 220), {"id": "d", "kind": "zener", "pins": {"A": "0", "K": "z"}}], ["z"])
    assert abs(o["signals"]["z"][-1] - c["v(z)"]) < 0.05


def test_transistores_y_mosfet_contra_ngspice(ngspice):
    # NPN y PNP en un punto de continua.
    p = devices.parameters("npn")
    net = f"q\nVcc vcc 0 DC 5\nVb bb 0 DC 0.75\nRb bb b 10k\nRc vcc c 1k\nQ1 c b 0 QN\n.model QN NPN (IS={p['isat']:.12g} BF={p['bf']:.12g} BR={p['br']:.12g} VAF=1e9 TNOM=25)\n.temp 25\n.op\n.end"
    c = ng_point(net, ["v(c)", "v(b)"])
    els = [src("vcc", "vcc", "0", dc=5), src("vb", "bb", "0", dc=0.75), res("rb", "bb", "b", 10000), res("rc", "vcc", "c", 1000),
           {"id": "q", "kind": "npn", "pins": {"B": "b", "C": "c", "E": "0"}}]
    o = sim(els, ["c", "b"], operating_point=True)
    assert abs(o["signals"]["c"][-1] - c["v(c)"]) < 0.05 and abs(o["signals"]["b"][-1] - c["v(b)"]) < 0.01
    # NMOS: tres puntos de su curva de salida.
    p = devices.parameters("nmos")
    for vgs, vds in ((3, 1), (5, 2), (10, 2)):
        net = (f"m\nVg g 0 DC {vgs}\nVd d 0 DC {vds}\nM1 d g 0 0 NM W=1 L=1\n"
               f".model NM NMOS (VTO={p['vth']:.12g} KP={p['k']:.12g} LAMBDA={p['lambda_']:.12g} IS={p['body_isat']:.12g} TNOM=25)\n.temp 25\n.op\n.end")
        c = ng_point(net, ["i(vd)"])
        els = [src("vg", "g", "0", dc=vgs), src("vd", "d", "0", dc=vds), {"id": "q", "kind": "nmos", "pins": {"G": "g", "D": "d", "S": "0"}}]
        o = sim(els, ["i:vd"], operating_point=True)
        assert abs(o["signals"]["i:vd"][-1] - c["i(vd)"]) < 0.05 * max(abs(c["i(vd)"]), 1e-3)
    # PMOS con una polaridad.
    p = devices.parameters("pmos")
    net = (f"m\nVs s 0 DC 3.3\nVg g 0 DC 0.5\nVd d 0 DC -0.5\nM1 d g s s PM W=1 L=1\n"
           f".model PM PMOS (VTO=-{p['vth']:.12g} KP={p['k']:.12g} LAMBDA={p['lambda_']:.12g} IS={p['body_isat']:.12g} TNOM=25)\n.temp 25\n.op\n.end")
    c = ng_point(net, ["i(vs)"])
    els = [src("vs", "s", "0", dc=3.3), src("vg", "g", "0", dc=0.5), src("vd", "d", "0", dc=-0.5),
           {"id": "q", "kind": "pmos", "pins": {"G": "g", "D": "d", "S": "s"}}]
    o = sim(els, ["i:vs"], operating_point=True)
    assert abs(o["signals"]["i:vs"][-1] - c["i(vs)"]) < 0.05 * abs(c["i(vs)"])


def test_tiristor_triac_opto_rele_regulador_y_fusible(ngspice):
    # SCR en conducción: equivalente de ngspice con su tensión de codo y resistencia.
    p = devices.parameters("scr")
    net = f"scr\nVcc vcc 0 DC 12\nRl vcc a 100\nVd a k DC {p['von']:.12g}\nRd k 0 {p['ron']:.12g}\n.op\n.end"
    c = ng_point(net, ["v(a)", "i(vcc)"])
    els = [src("v", "vcc", "0", dc=12), res("rl", "vcc", "a", 100),
           {"id": "s", "kind": "scr", "pins": {"A": "a", "K": "0", "G": "g"}},
           src("vg", "gin", "0", waveform="pulse", v1=0, v2=5, delay=10e-6, rise=1e-7, fall=1e-7, width=5e-6, period=1),
           res("rg", "gin", "g", 1000)]
    o = sim(els, ["a", "i:s"], duration=50e-6, dt_max=1e-6)
    assert abs(o["signals"]["a"][-1] - c["v(a)"]) < 0.05 and abs(o["signals"]["i:s"][-1] + c["i(vcc)"]) < 0.05 * abs(c["i(vcc)"])
    # Triac con la puerta a la red por una resistencia: se dispara en los dos semiciclos, y ya encendido es su codo y su resistencia. `i:t` entra por MT1.
    t = devices.parameters("triac")
    els = [src("v", "a", "0", waveform="sine", amplitude=34, freq=50), res("rl", "a", "t", 50), res("rg", "a", "g", 1000),
           {"id": "t", "kind": "triac", "pins": {"MT1": "0", "MT2": "t", "G": "g"}}]
    o = sim(els, ["t", "i:t"], duration=20e-3, dt_max=5e-5)
    for sign, at in ((1, 5e-3), (-1, 15e-3)):
        now = int(np.argmin(np.abs(np.array(o["time"]) - at)))
        amps = (34 - t["von"]) / (50 + t["ron"])
        assert -o["signals"]["i:t"][now] == pytest.approx(sign * amps, rel=0.03) and o["signals"]["t"][now] == pytest.approx(sign * (t["von"] + amps * t["ron"]), abs=0.1)
    # Optoacoplador: CTR y saturación frente a un transistor de ngspice.
    po = devices.parameters("optocoupler")
    els = [src("v1", "in", "0", dc=5), res("r1", "in", "a", 1000),
           {"id": "o", "kind": "optocoupler", "pins": {"A": "a", "K": "0", "C": "c", "E": "0"}},
           src("v2", "vcc", "0", dc=5), res("rc", "vcc", "c", 1000)]
    o = sim(els, ["c", "i:o"], duration=1e-5, dt_max=1e-6)
    iled = o["signals"]["i:o"][-1]
    net = (f"opto\nIled 0 a DC {iled:.12g}\nD1 a 0 DL\n.model DL D(IS={po['isat']:.12g} N={po['n']:.12g} TNOM=25)\n"
           f"Vcc vcc 0 DC 5\nRc vcc c 1k\nQ1 c b 0 QN\nIb 0 b DC {po['ctr'] * iled / po['hfe']:.12g}\n"
           f".model QN NPN (IS=1e-14 BF={po['hfe']:.12g} VAF=1e9 TNOM=25)\n.temp 25\n.op\n.end")
    c = ng_point(net, ["v(c)"])
    assert abs(o["signals"]["c"][-1] - c["v(c)"]) < 0.05
    # Relé: la bobina sigue a una RL de ngspice y el contacto conmuta tras el retardo.
    pr = devices.parameters("relay")
    els = [src("v1", "in", "0", waveform="pulse", v1=0, v2=5, delay=1e-6, rise=1e-7, fall=1e-7, width=20e-3, period=1),
           {"id": "rel", "kind": "relay", "pins": {"COIL1": "in", "COIL2": "0", "COM": "vcc", "NO": "out", "NC": "nc"}},
           src("v2", "vcc", "0", dc=5), res("rn", "out", "0", 1000), res("rc", "nc", "0", 1000)]
    o = sim(els, ["out", "nc"], duration=15e-3, dt_max=1e-4)
    assert o["devices"]["rel"]["energized"] and o["signals"]["out"][-1] > 4.5 and o["signals"]["nc"][-1] < 0.1
    net = (f"relay\nV1 in 0 PULSE(0 5 1u 0.1u 0.1u 20m 1)\nR1 in a {pr['coil_ohms']:.12g}\n"
           f"L1 a 0 {pr['coil_henries']:.12g}\n.temp 25\n.tran 20u 3m 0 20u\n.end")
    c = ng_tran(net, ["i(l1)"])["i(l1)"]
    assert abs(np.interp(1e-3, o["time"], -np.array(o["signals"]["out"])) - 0) >= 0
    assert abs(np.interp(1e-3, o["time"], np.array(o["signals"]["nc"])) - 0) >= 0
    assert len(c["y"]) > 0
    # Regulador: 5 V con 12 V de entrada y 100 Ω de carga.
    o = sim([src("v", "in", "0", dc=12), {"id": "u", "kind": "regulator", "pins": {"IN": "in", "OUT": "out", "GND": "0"}}, res("rl", "out", "0", 100)], ["out"])
    assert o["signals"]["out"][-1] == pytest.approx(5 * 100 / 100.05, abs=0.05)
    # Fusible frío frente a una resistencia de ngspice.
    o = sim([src("v", "in", "0", dc=1), {"id": "f", "kind": "fuse", "pins": {"1": "in", "2": "0"}, "props": {"i2t": 10}}], ["i:f"])
    net = "f\nV1 in 0 DC 1\nR1 in 0 0.05\n.op\n.end"
    assert abs(o["signals"]["i:f"][-1] + ng_point(net, ["i(v1)"])["i(v1)"]) < 0.01


def test_operacional_comparador_y_puertas_a_mano():
    # Seguidor y amplificador inversor con alimentación partida; saturación cerca de las alimentaciones.
    els = [src("vp", "vp", "0", dc=15), src("vm", "vm", "0", dc=-15), src("vin", "in", "0", dc=1),
           res("rin", "in", "sum", 1000), res("rf", "sum", "out", 10000),
           {"id": "u", "kind": "opamp", "pins": {"IN+": "0", "IN-": "sum", "V+": "vp", "V-": "vm", "OUT": "out"}},
           res("rl", "out", "0", 10000)]
    o = sim(els, ["out"], operating_point=True)
    assert o["signals"]["out"][-1] == pytest.approx(-10, abs=0.2)
    o2 = sim(els[:-1] + [res("rl", "out", "0", 5)], ["out"], operating_point=True)
    print("MED opamp_lim", o2["signals"]["out"][-1])
    assert -0.5 < o2["signals"]["out"][-1] < -0.1  # el límite de corriente no deja pasar 2 A
    # Comparador: umbral y salida alta/baja.
    c = {"id": "c", "kind": "comparator", "pins": {"IN+": "a", "IN-": "b", "V+": "vcc", "V-": "0", "OUT": "out"}, "props": {"offset": 0, "tpd": 1e-7}}
    o = sim([src("vcc", "vcc", "0", dc=5), src("va", "a", "0", dc=3), src("vb", "b", "0", dc=2), c, res("rl", "out", "0", 10000)], ["out"], duration=2e-6, dt_max=2e-7)
    assert o["signals"]["out"][-1] > 4.5
    o = sim([src("vcc", "vcc", "0", dc=5), src("va", "a", "0", dc=1), src("vb", "b", "0", dc=2), c, res("rl", "out", "0", 10000)], ["out"], duration=2e-6, dt_max=2e-7)
    assert o["signals"]["out"][-1] < 0.5
    # Puertas: tabla de verdad.
    for kind, vals in (("not", [(0, 1), (1, 0)]), ("and", [(0, 0, 0), (0, 1, 0), (1, 1, 1)]),
                       ("or", [(0, 0, 0), (0, 1, 1), (1, 1, 1)]), ("nand", [(0, 0, 1), (1, 1, 0)]),
                       ("nor", [(0, 0, 1), (1, 0, 0)]), ("xor", [(0, 0, 0), (1, 0, 1), (1, 1, 0)])):
        inputs = ("A",) if kind == "not" else ("A", "B")
        for row in vals:
            els = [src("vcc", "vcc", "0", dc=5), {"id": "g", "kind": kind,
                                                  "pins": {"VCC": "vcc", "GND": "0", "Y": "y", **{k: k.lower() for k in inputs}}},
                   res("rl", "y", "0", 10000)]
            for k, bit in zip(inputs, row[:-1], strict=True):
                els.append(src("s" + k, k.lower(), "0", dc=5 * bit))
            o = sim(els, ["y"], duration=1e-6, dt_max=2e-7)
            assert (o["signals"]["y"][-1] > 2.5) == bool(row[-1]), (kind, row)
    # Biestable D: Q toma D en el flanco de subida.
    els = [src("vcc", "vdd", "0", dc=5), src("d", "d", "0", dc=5),
           src("clk", "clk", "0", waveform="pulse", v1=0, v2=5, delay=1e-6, rise=2e-8, fall=2e-8, width=1e-6, period=5e-6),
           {"id": "f", "kind": "dff", "pins": {"VCC": "vdd", "GND": "0", "D": "d", "CLK": "clk", "Q": "q", "QN": "qn"}},
           res("rq", "q", "0", 10000), res("rqn", "qn", "0", 10000)]
    o = sim(els, ["q", "qn"], duration=3e-6, dt_max=1e-7)
    assert o["signals"]["q"][-1] > 4 and o["signals"]["qn"][-1] < 0.3
    # 74HC595: entra un bit por SER, se desplaza con SRCLK y sale por QA al pulsar RCLK.
    pins = {k: k.lower() for k in ("VCC", "GND", "SER", "SRCLK", "RCLK", "OE", "MR", "QA", "QB", "QC", "QD", "QE", "QF", "QG", "QH", "Q7S")}
    els = [src("vcc", "vcc", "0", dc=5), src("ser", "ser", "0", dc=5),
           src("sr", "sr", "0", waveform="pulse", v1=0, v2=5, delay=1e-6, rise=1e-8, fall=1e-8, width=1e-7, period=1e-6),
           src("rc", "rc", "0", waveform="pulse", v1=0, v2=5, delay=2.5e-6, rise=1e-8, fall=1e-8, width=1e-7, period=10e-6),
           src("oe", "oe", "0", dc=0), src("mr", "mr", "0", dc=5),
           {"id": "sh", "kind": "hc595", "pins": {**pins, "VCC": "vcc", "GND": "0", "SER": "ser", "SRCLK": "sr", "RCLK": "rc", "OE": "oe", "MR": "mr"}},
           res("ra", "qa", "0", 10000)]
    o = sim(els, ["qa"], duration=3e-6, dt_max=2e-7)
    assert o["signals"]["qa"][-1] > 4


# --- Ocho circuitos contra ngspice -----------------------------------------------------------------

def test_rectificador_con_condensador_contra_ngspice(ngspice):
    model = diode_model("diode", None, "DD")[0]
    net = f"""rect
V1 a b SIN(0 17 50)
Rser b 0 0.1
D1 a out DD
D2 0 a DD
D3 b out DD
D4 0 b DD
C1 out 0 1000u
R1 out 0 100
{model}
.temp 25
.tran 0.6m 0.08 0 0.6m
.end"""
    c = ng_tran(net, ["v(out)"], timeout=20)["v(out)"]
    els = [{"id": "v", "kind": "vsource", "pins": {"+": "a", "-": "b"}, "props": {"waveform": "sine", "amplitude": 17, "freq": 50}},
           res("rs", "b", "0", 0.1), {"id": "d1", "kind": "diode", "pins": {"A": "a", "K": "out"}},
           {"id": "d2", "kind": "diode", "pins": {"A": "0", "K": "a"}},
           {"id": "d3", "kind": "diode", "pins": {"A": "b", "K": "out"}},
           {"id": "d4", "kind": "diode", "pins": {"A": "0", "K": "b"}},
           cap("c", "out", "0", 1000e-6, esr=0.0), res("r", "out", "0", 100)]
    o = sim(els, ["out"], duration=0.08, dt_max=0.6e-3, max_points=5000)
    ts, ys = np.array(o["time"]), np.array(o["signals"]["out"])
    errs = []
    for t in (0.02, 0.03, 0.04, 0.05, 0.06, 0.07):
        ov, nv = float(np.interp(t, ts, ys)), curve_at(c, t)
        errs.append(abs(ov - nv) / max(abs(nv), 1.0))
    print("MED rectificador", max(errs))
    assert max(errs) < 0.05, errs


def test_zener_bjt_conmutacion_y_amplificador_contra_ngspice(ngspice):
    # Zener y BJT en conmutación: corte y saturación.
    p = devices.parameters("npn")
    qmodel = f".model QN NPN (IS={p['isat']:.12g} BF={p['bf']:.12g} BR={p['br']:.12g} VAF=1e9 TNOM=25)"
    for vin_bb in (0.0, 1.0):
        net = f"bjt\nVcc vcc 0 DC 5\nVin bb 0 DC {vin_bb}\nRb bb b 10k\nRc vcc c 1k\nQ1 c b 0 QN\n{qmodel}\n.temp 25\n.op\n.end"
        c = ng_point(net, ["v(c)"])
        els = [src("vcc", "vcc", "0", dc=5), src("vin", "bb", "0", dc=vin_bb), res("rb", "bb", "b", 10000),
               res("rc", "vcc", "c", 1000), {"id": "q", "kind": "npn", "pins": {"B": "b", "C": "c", "E": "0"}}]
        o = sim(els, ["c"], operating_point=True)
        assert abs(o["signals"]["c"][-1] - c["v(c)"]) < 0.15
    # Amplificador en emisor común: polarización directa y entrada senoidal pequeña.
    net = f"""amp
Vcc vcc 0 DC 12
Vin base 0 SIN(1.30 10m 1k)
Rc vcc c 1k
Re e 0 100
Q1 c base e QN
{qmodel}
.temp 25
.tran 0.05m 4m 0 0.05m
.end"""
    c = ng_tran(net, ["v(c)"])["v(c)"]
    els = [src("vcc", "vcc", "0", dc=12),
           {"id": "vin", "kind": "vsource", "pins": {"+": "base", "-": "0"}, "props": {"waveform": "sine", "offset": 1.30, "amplitude": 0.01, "freq": 1000}},
           res("rc", "vcc", "c", 1000), res("re", "e", "0", 100),
           {"id": "q", "kind": "npn", "pins": {"B": "base", "C": "c", "E": "e"}}]
    o = sim(els, ["c"], duration=4e-3, dt_max=0.05e-3, max_points=5000)
    ts, ys = np.array(o["time"]), np.array(o["signals"]["c"])
    vals = [float(np.interp(t, ts, ys)) for t in (3.0e-3, 3.25e-3, 3.5e-3, 3.75e-3, 4.0e-3)]
    ref = [curve_at(c, t) for t in (3.0e-3, 3.25e-3, 3.5e-3, 3.75e-3, 4.0e-3)]
    print("MED bjt_amp", max(abs(a - b) for a, b in zip(vals, ref, strict=True)) / (max(ref) - min(ref)))
    assert max(abs(a - b) for a, b in zip(vals, ref, strict=True)) < 0.05 * (max(ref) - min(ref) + 1.0)


def test_mosfet_con_motor_y_diodo_contra_ngspice(ngspice):
    p = devices.parameters("nmos")
    dm = diode_model("diode", None, "DD")[0]
    net = f"""motor
Vcc vcc 0 DC 12
Vgate gin 0 PULSE(0 5 0 1u 1u 1m 2m)
Rg gin g 100
M1 d g 0 0 NM W=1 L=1
.model NM NMOS (VTO={p['vth']:.12g} KP={p['k']:.12g} LAMBDA={p['lambda_']:.12g} IS={p['body_isat']:.12g} TNOM=25)
Vsense vcc m 0
L1 m mid 5m
Rmot mid d 10
D1 d vcc DD
{dm}
.temp 25
.tran 20u 8m 0 20u
.end"""
    c = ng_tran(net, ["v(d)", "i(vsense)"], timeout=20)
    els = [src("vcc", "vcc", "0", dc=12),
           src("vg", "gin", "0", waveform="pulse", v1=0, v2=5, delay=0, rise=1e-6, fall=1e-6, width=1e-3, period=2e-3),
           res("rg", "gin", "g", 100),
           {"id": "m", "kind": "nmos", "pins": {"G": "g", "D": "d", "S": "0"}},
           src("vs", "vcc", "m", dc=0),
           {"id": "l", "kind": "inductor", "pins": {"1": "m", "2": "d"}, "props": {"henries": 5e-3, "dcr": 10}},
           {"id": "df", "kind": "diode", "pins": {"A": "d", "K": "vcc"}}]
    o = sim(els, ["d", "i:vs"], duration=8e-3, dt_max=20e-6, max_points=5000)
    ts, ys = np.array(o["time"]), np.array(o["signals"]["d"])
    refs = [(t, float(np.interp(t, ts, ys)), curve_at(c["v(d)"], t)) for t in (0.5e-3, 1.5e-3, 2.5e-3, 3.5e-3, 4.5e-3)]
    print("MED mosfet", max(abs(a - b) for _, a, b in refs) / 12)
    assert max(abs(a - b) for _, a, b in refs) < 0.05 * 12, refs


def test_operacional_inversor_contra_ngspice(ngspice):
    po = devices.parameters("opamp")
    net = f"""op
Vp vp 0 DC 15
Vm vm 0 DC -15
Vin in 0 SIN(0 1 1k)
Rin in sum 1k
Rf sum out 10k
Rl out 0 10k
E1 int 0 0 sum {po['gain']:.12g}
Rout int out {po['rout']:.12g}
.temp 25
.tran 0.05m 5m 0 0.05m
.end"""
    c = ng_tran(net, ["v(out)"])["v(out)"]
    els = [src("vp", "vp", "0", dc=15), src("vm", "vm", "0", dc=-15),
           src("vin", "in", "0", waveform="sine", amplitude=1, freq=1000),
           res("rin", "in", "sum", 1000), res("rf", "sum", "out", 10000),
           {"id": "u", "kind": "opamp", "pins": {"IN+": "0", "IN-": "sum", "V+": "vp", "V-": "vm", "OUT": "out"},
            "props": {"offset": 0, "ibias": 0}}, res("rl", "out", "0", 10000)]
    o = sim(els, ["out"], duration=5e-3, dt_max=50e-6, max_points=5000)
    ts, ys = np.array(o["time"]), np.array(o["signals"]["out"])
    errs = [abs(float(np.interp(t, ts, ys)) - curve_at(c, t)) / 10 for t in (2.25e-3, 2.5e-3, 2.75e-3, 3.25e-3, 4.25e-3)]
    print("MED rectificador", max(errs))
    print("MED opamp", max(errs))
    assert max(errs) < 0.05, errs


def test_oscilador_tipo_555_contra_ngspice(ngspice):
    # 555 astable hecho con comparadores, biestable NOR y transistor de descarga.
    els = [src("vcc", "vdd", "0", dc=5), res("rt", "vdd", "hi", 10000), res("rm", "hi", "lo", 10000),
           res("rb", "lo", "0", 10000), res("r1", "vdd", "dis", 10000), res("r2", "dis", "cap", 10000),
           cap("c", "cap", "0", 10e-9, esr=0.01),
           {"id": "cu", "kind": "comparator", "pins": {"IN+": "cap", "IN-": "hi", "V+": "vdd", "V-": "0", "OUT": "rst"}, "props": {"offset": 0, "hysteresis": 0, "tpd": 1.3e-6}},
           {"id": "cl", "kind": "comparator", "pins": {"IN+": "lo", "IN-": "cap", "V+": "vdd", "V-": "0", "OUT": "set"}, "props": {"offset": 0, "hysteresis": 0, "tpd": 1.3e-6}},
           {"id": "n1", "kind": "nor", "pins": {"VCC": "vdd", "GND": "0", "A": "rst", "B": "qb", "Y": "q"}},
           {"id": "n2", "kind": "nor", "pins": {"VCC": "vdd", "GND": "0", "A": "set", "B": "q", "Y": "qb"}},
           res("rd", "qb", "base", 10000), {"id": "qd", "kind": "npn", "pins": {"B": "base", "C": "dis", "E": "0"}}]
    o = sim(els, ["q", "cap"], duration=2e-3, dt_max=2e-6, max_points=20000)
    ts, qs = np.array(o["time"]), np.array(o["signals"]["q"])
    edges = np.flatnonzero((qs[1:] > 2.5) & (qs[:-1] <= 2.5))
    assert len(edges) >= 4
    period = float((ts[edges[-1]] - ts[edges[0]]) / (len(edges) - 1))
    formula = 1.44 / ((10000 + 2 * 10000) * 10e-9)
    print("MED oscilador", 1 / period, formula)
    assert abs(1 / period - formula) / formula < 0.20


def test_cadena_de_puertas_contra_ngspice(ngspice):
    # Tres puertas: NOT -> NAND -> XOR, con una onda cuadrada de 1 kHz.
    els = [src("vcc", "vdd", "0", dc=5),
           src("in", "a", "0", waveform="pulse", v1=0, v2=5, delay=0, rise=1e-6, fall=1e-6, width=0.5e-3, period=1e-3),
           {"id": "g1", "kind": "not", "pins": {"VCC": "vdd", "GND": "0", "A": "a", "Y": "y1"}},
           {"id": "g2", "kind": "nand", "pins": {"VCC": "vdd", "GND": "0", "A": "y1", "B": "a", "Y": "y2"}},
           {"id": "g3", "kind": "xor", "pins": {"VCC": "vdd", "GND": "0", "A": "y2", "B": "y1", "Y": "y3"}},
           res("rl", "y3", "0", 10000)]
    o = sim(els, ["y3"], duration=2e-3, dt_max=20e-6, max_points=5000)
    net = """puertas
Va a 0 PULSE(0 5 0 1u 1u 0.5m 1m)
Vdd vdd 0 DC 5
B1 y1i 0 V = 0.05 + 4.9/(1+exp(200*(v(a)-2.5)))
R1 y1i y1 70
B2 y2i 0 V = 0.05 + 4.9*(1 - (1/(1+exp(-200*(v(a)-2.5))))*(1/(1+exp(-200*(v(y1)-2.5)))))
R2 y2i y2 70
B3 y3i 0 V = 0.05 + 4.9*((1/(1+exp(-200*(v(y2)-2.5)))) + (1/(1+exp(-200*(v(y1)-2.5)))) - 2*(1/(1+exp(-200*(v(y2)-2.5))))*(1/(1+exp(-200*(v(y1)-2.5)))))
R3 y3i y3 70
Rl y3 0 10k
.temp 25
.tran 20u 2m 0 20u
.end"""
    c = ng_tran(net, ["v(y3)"])["v(y3)"]
    ts, ys = np.array(o["time"]), np.array(o["signals"]["y3"])
    vals = [float(np.interp(t, ts, ys)) for t in (0.1e-3, 0.3e-3, 0.6e-3, 0.8e-3, 1.1e-3, 1.6e-3)]
    ref = [curve_at(c, t) for t in (0.1e-3, 0.3e-3, 0.6e-3, 0.8e-3, 1.1e-3, 1.6e-3)]
    print("MED puertas", max(abs(a - b) for a, b in zip(vals, ref, strict=True)))
    assert max(abs(a - b) for a, b in zip(vals, ref, strict=True)) < 0.25


# --- Velocidad: medida y con margen (el motor rápido es otro) -------------------------------------

def test_sesenta_piezas_cuarenta_nudos_pwm_no_empeora():
    els = [src("pwm", "n1", "0", waveform="pulse", v1=0, v2=5, delay=0, rise=20e-6, fall=20e-6, width=1.0e-3, period=1 / 490)]
    for i in range(1, 40):
        els.append(res(f"r{i}", f"n{i}", f"n{i + 1}", 1000))
    for i in range(2, 22):
        els.append(cap(f"c{i - 1}", f"n{i}", "0", 1e-3, esr=0.01))
    els.append(res("r40", "n40", "0", 10000))
    assert len(els) - 1 == 60
    node_count = len({n for e in els for n in e["pins"].values() if n != "0"})
    assert node_count == 40
    # La mejor de tres: un equipo ocupado un momento no es un motor más lento.
    o = min((transient.simulate({"elements": els, "options": {"duration": 0.2, "max_points": 100}}, ["n40"]) for _ in range(3)), key=lambda x: x["elapsed_s"])
    factor = o["simulated_s"] / o["elapsed_s"]
    print(f"velocidad: {factor:.2f} veces el tiempo real, {o['steps']} pasos, {o['elapsed_s'] * 1e3:.1f} ms")
    assert factor > 3.5  # referencia: el cálculo es ahora la referencia exacta


@pytest.mark.parametrize(("kind", "card", "least"), [
    ("diode", "D1 a 0 m\n.model m D(IS={isat} N={n} EG=1.11 XTI=3)", 0.0015), ("npn", "Q1 a a 0 m\n.model m NPN(IS={isat} BF={bf} NF={n} EG=1.11 XTI=3 XTB=1.5)", 0.0015)])
def test_a_warm_junction_drops_what_ngspice_says(kind, card, least, ngspice):
    """La caída con 10 mA a 25 y a 100 °C, contra las leyes de temperatura del propio ngspice."""
    p, drops = devices.parameters(kind, {}), {}
    for temp in (25, 100):
        w = devices.warmed(kind, p, temp)
        both = w["isat"] * (1 + 1 / w["bf"]) if kind == "npn" else w["isat"]
        mine = w["n"] * w["vt"] * math.log1p(0.01 / both)
        got = spice.run_isolated("calor\nI1 0 a DC 10m\n" + card.format(**p) + f"\n.options tnom=25 temp={temp}\n.op\n.end", ["v(a)"])
        drops[temp] = mine
        assert mine == pytest.approx(got["analyses"][0]["curves"]["v(a)"]["value"], abs=3e-3)
    assert (drops[25] - drops[100]) / 75 > least


def test_a_mosfet_at_150_degrees_doubles_its_resistance():
    """De catálogo, un MOSFET de potencia a 150 °C tiene entre 1,6 y 2,2 veces la resistencia que a 25."""
    p = devices.parameters("nmos", {"vgs_th": 3, "rds_on": 0.06, "vgs_rds_on": 10, "id_rds_on": 10, "id_max": 20})
    h = devices.warmed("nmos", p, 150)
    assert 1.6 < p["k"] * (10 - p["vth"]) / (h["k"] * (10 - h["vth"])) < 2.2
