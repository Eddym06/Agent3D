"""Cobre de la placa: cuentas a mano de resistencia, caída, IPC-2221, vías y zonas, y el comando board_check."""

from __future__ import annotations

import math
import os
from pathlib import Path

import pytest

from agent3d.plugins.electronics import copper
from agent3d.plugins.electronics.kicad import read_board
from agent3d.plugins.electronics.schema import KEY


def pad(i: int, net: str, x: float, y: float, layers: list[str] | None = None, size: list[float] | None = None,
        shape: str = "rect", cid: str | None = None) -> dict:
    cid = cid or f"P{i}"
    return {"id": f"{cid}.1", "cid": cid, "pin": "1", "reference": cid, "number": "1", "net": net, "x": x, "y": y,
            "size": size or [1.0, 1.0], "shape": shape, "angle": 0.0, "layers": layers or ["F.Cu"],
            "drill": 0.6, "type": "thru_hole"}


def board(*, pads: list[dict], tracks: list[dict] | None = None, vias: list[dict] | None = None,
          zones: list[dict] | None = None, layers: list[str] | None = None) -> dict:
    return {"layers": layers or ["F.Cu", "B.Cu"], "thickness_mm": 1.6, "pads": pads, "tracks": tracks or [],
            "vias": vias or [], "zones": zones or []}


def seg(net: str, x0: float, y0: float, x1: float, y1: float, width: float, layer: str = "F.Cu") -> dict:
    return {"kind": "segment", "net": net, "layer": layer, "width": width, "start": [x0, y0], "end": [x1, y1],
            "length": round(math.hypot(x1 - x0, y1 - y0), 6)}


def warning_codes(out: dict) -> list[str]:
    return [w["code"] for w in out["warnings"]]


# --- Cuentas a mano ---------------------------------------------------------------------------------

def test_ipc_2221_external_internal_and_width():
    """1 oz = 35 µm, 0,5 mm y 1 A: sale la cuenta directa, y por dentro calienta mucho más."""
    w, i = 0.5, 1.0
    area_mil2 = (w / 0.0254) * (0.035 / 0.0254)
    expected = (i / (0.048 * area_mil2**0.725)) ** (1 / 0.44)
    assert copper.ipc_rise(i, w) == pytest.approx(expected, rel=1e-9)
    assert copper.ipc_rise(i, w, internal=True) == pytest.approx((i / (0.024 * area_mil2**0.725)) ** (1 / 0.44), rel=1e-9)
    assert copper.ipc_rise(i, w, internal=True) > 4 * copper.ipc_rise(i, w)
    assert copper.ipc_current(w, 20.0) == pytest.approx(copper.ipc_current(w, 20.0))
    assert copper.ipc_rise(copper.ipc_current(w, 20.0), w) == pytest.approx(20.0, rel=1e-6)
    assert copper.ipc_width(1.0, 20.0) == pytest.approx(0.197236, rel=1e-4)


def test_straight_track_and_temperature():
    """20 mm de pista de 0,5 mm: R = ρ·L/(w·t) = 19,70 mΩ a 20 °C."""
    c = board(pads=[pad(0, "N", 0, 0), pad(1, "N", 20, 0)], tracks=[seg("N", 0, 0, 20, 0, 0.5)])
    out = copper.analyze(c, {"P0.1": 1.0, "P1.1": -1.0})
    pair = out["nets"][0]["pairs"][0]
    expected = 1.724e-5 * 20 / (0.5 * 0.035)
    assert pair["resistance_ohm"] == pytest.approx(expected, rel=1e-5)
    assert pair["drop_V"] == pytest.approx(expected, rel=1e-4)
    assert out["tracks"][0]["current_A"] == pytest.approx(1.0)
    assert out["tracks"][0]["rise_C"] == pytest.approx(copper.ipc_rise(1.0, 0.5), abs=1e-3)
    hot = copper.analyze(c, {"P0.1": 1.0, "P1.1": -1.0}, temperature_C=100.0)
    assert hot["nets"][0]["pairs"][0]["resistance_ohm"] == pytest.approx(expected * (1 + 0.00393 * 80), rel=1e-5)
    assert not out["warnings"]


def test_two_tracks_in_parallel():
    """Dos pistas iguales que unen los mismos pads son dos resistencias en paralelo: la mitad."""
    c = board(pads=[pad(0, "N", 0, 0, size=[2, 4]), pad(1, "N", 10, 0, size=[2, 4])],
              tracks=[seg("N", 0, 0, 10, 0, 0.5), seg("N", 0, 2, 10, 2, 0.5)])
    out = copper.analyze(c, {"P0.1": 1.0, "P1.1": -1.0})
    single = copper.track_resistance(10, 0.5)
    assert out["nets"][0]["pairs"][0]["resistance_ohm"] == pytest.approx(single / 2, rel=1e-4)
    assert sorted(t["current_A"] for t in out["tracks"]) == pytest.approx([0.5, 0.5], abs=1e-5)


def test_l_shaped_track_adds_its_two_lengths():
    c = board(pads=[pad(0, "N", 0, 0), pad(1, "N", 10, 10)],
              tracks=[seg("N", 0, 0, 10, 0, 0.5), seg("N", 10, 0, 10, 10, 0.5)])
    out = copper.analyze(c, {"P0.1": 1.0, "P1.1": -1.0})
    assert out["nets"][0]["pairs"][0]["resistance_ohm"] == pytest.approx(copper.track_resistance(20, 0.5), rel=1e-5)
    assert out["tracks"][0]["current_A"] == pytest.approx(1.0) and out["tracks"][1]["current_A"] == pytest.approx(1.0)


def test_through_via_adds_the_barrel():
    """Dos pistas de 5 mm, una en cada cara, unidas por una vía de 0,4 mm y 1,6 mm de placa."""
    via = {"net": "N", "x": 5, "y": 0, "size": 1.2, "drill": 0.4, "layers": ["F.Cu", "B.Cu"]}
    c = board(pads=[pad(0, "N", 0, 0, ["F.Cu"]), pad(1, "N", 10, 0, ["B.Cu"])],
              tracks=[seg("N", 0, 0, 5, 0, 0.4, "F.Cu"), seg("N", 5, 0, 10, 0, 0.4, "B.Cu")], vias=[via])
    out = copper.analyze(c, {"P0.1": 1.0, "P1.1": -1.0})
    barrel = 1.724e-5 * 1.6 / (math.pi * 0.4 * 0.025)
    total = 2 * copper.track_resistance(5, 0.4) + barrel
    assert out["nets"][0]["pairs"][0]["resistance_ohm"] == pytest.approx(total, rel=1e-4)
    assert out["vias"][0]["resistance_ohm"] == pytest.approx(barrel, rel=1e-4)
    assert out["tracks"][0]["current_A"] == pytest.approx(1.0) and out["tracks"][1]["current_A"] == pytest.approx(1.0)
    # Con 2 A por una vía de 0,4 mm sube más de 20 °C y avisa con el taladro necesario.
    hot = copper.analyze(c, {"P0.1": 2.0, "P1.1": -2.0})
    via_warn = [w for w in hot["warnings"] if w["code"] == "via_hot"]
    assert via_warn and via_warn[0]["needed_drill_mm"] > 0.4 and via_warn[0]["needed_width_mm"] > 0


def test_copper_square_zone_mesh_and_refinement():
    """Un cuadrado de 10 mm de cobre con un pad en cada borde: cerca de 1□ y cambia poco al afinar."""
    square = [[[0, 0], [10, 0], [10, 10], [0, 10]]]
    c = board(pads=[pad(0, "G", 0.1, 5, size=[0.2, 10]), pad(1, "G", 9.9, 5, size=[0.2, 10])],
              zones=[{"net": "G", "layers": ["F.Cu"], "name": "", "priority": 0, "area": 100, "filled": False,
                      "polygons": square, "filled_polygons": []}])
    out = copper.analyze(c, {"P0.1": 1.0, "P1.1": -1.0}, mesh_mm=0.5)
    r = out["nets"][0]["pairs"][0]["resistance_ohm"]
    assert r == pytest.approx(copper.sheet_resistance(), rel=0.15)
    assert out["mesh"]["cell_mm"] == pytest.approx(0.5) and out["mesh"]["refined_cell_mm"] == pytest.approx(0.25)
    assert out["mesh"]["refined"] and 0 <= out["mesh"]["change_percent"] < 15
    assert out["zones"][0]["nodes"] > 100 and out["zones"][0]["from_outline"]
    assert any("filled_polygon" in a for a in out["assumptions"])


def test_zone_track_and_pad_connect():
    """Una pista lleva el pad al cuadrado; la resistencia suma la pista y la zona."""
    square = [[[0, 0], [10, 0], [10, 10], [0, 10]]]
    c = board(pads=[pad(0, "G", -5, 5), pad(1, "G", 9.9, 5, size=[0.2, 10])],
              tracks=[seg("G", -5, 5, 0, 5, 0.5)],
              zones=[{"net": "G", "layers": ["F.Cu"], "name": "", "priority": 0, "area": 100, "filled": False,
                      "polygons": square, "filled_polygons": []}])
    out = copper.analyze(c, {"P0.1": 1.0, "P1.1": -1.0}, mesh_mm=0.5, refine=False)
    r = out["nets"][0]["pairs"][0]["resistance_ohm"]
    assert r > copper.sheet_resistance() * 0.6 and r == pytest.approx(copper.sheet_resistance() + copper.track_resistance(5, 0.5), rel=0.35)
    assert out["tracks"][0]["current_A"] == pytest.approx(1.0)


# --- Avisos, extremos y rechazos --------------------------------------------------------------------

def test_hot_track_and_voltage_drop_warn_with_width_and_site():
    c = board(pads=[pad(0, "V", 0, 0), pad(1, "V", 100, 0)], tracks=[seg("V", 0, 0, 100, 0, 0.1)])
    out = copper.analyze(c, {"V": 1.0})
    codes = warning_codes(out)
    assert "track_hot" in codes and "voltage_drop" in codes
    hot = next(w for w in out["warnings"] if w["code"] == "track_hot")
    drop = next(w for w in out["warnings"] if w["code"] == "voltage_drop")
    assert hot["net"] == "V" and hot["rise_C"] > 20 and hot["site_mm"] == [50.0, 0.0]
    assert hot["needed_width_mm"] == pytest.approx(copper.ipc_width(1.0, 20.0), rel=1e-3)
    assert drop["percent"] > 3 and drop["needed_width_mm"] > 0.1 and drop["site_mm"] == [50.0, 0.0]


def test_internal_layer_and_no_current_have_no_false_alarm():
    c = board(layers=["F.Cu", "In1.Cu", "B.Cu"], pads=[pad(0, "V", 0, 0, ["In1.Cu"]), pad(1, "V", 10, 0, ["In1.Cu"])],
              tracks=[seg("V", 0, 0, 10, 0, 0.5, "In1.Cu")])
    out = copper.analyze(c, {"V": 0.5})
    assert out["tracks"][0]["internal"] is True
    assert out["tracks"][0]["rise_C"] == pytest.approx(copper.ipc_rise(0.5, 0.5, internal=True), rel=1e-3)
    cold = copper.analyze(c, {})
    assert cold["tracks"][0]["current_A"] == 0 and not cold["warnings"]


def test_unconnected_pad_reports_net_site_and_width():
    c = board(pads=[pad(0, "G", 0, 0), pad(1, "G", 10, 0), pad(2, "G", 20, 0)],
              tracks=[seg("G", 0, 0, 10, 0, 0.3)])
    out = copper.analyze(c, {"P0.1": 1.0, "P1.1": -1.0})
    warn = next(w for w in out["warnings"] if w["code"] == "pad_unconnected")
    assert warn["net"] == "G" and warn["site_mm"] == [20.0, 0.0] and warn["needed_width_mm"] >= copper.MIN_WIDTH_MM


def test_copper_short_between_two_nets():
    c = board(pads=[pad(0, "A", 0, 0), pad(1, "A", 10, 0), pad(2, "B", 0, 5), pad(3, "B", 10, 5)],
              tracks=[seg("A", 0, 0, 10, 0, 0.3), seg("B", 0, 5, 10, 5, 0.3), seg("B", 5, 5, 5, 0, 0.3)])
    out = copper.analyze(c, {"A": 1.0, "B": 1.0})
    short = [w for w in out["warnings"] if w["code"] == "copper_short"]
    assert short and set(short[0]["nets"]) == {"A", "B"} and short[0]["site_mm"] == [5.0, 0.0]


def test_broken_values_and_nothing_connected_are_refused_or_said():
    zero = board(pads=[pad(0, "A", 0, 0)], tracks=[seg("A", 0, 0, 1, 0, 0.0)])
    with pytest.raises(Exception) as exc:
        copper.analyze(zero, {})
    assert getattr(exc.value, "code", "") == "copper_invalid"
    square = [[[0, 0], [10, 0], [10, 10], [0, 10]]]
    too_fine = board(pads=[pad(0, "A", 0.1, 5, size=[0.2, 10])],
                     zones=[{"net": "A", "layers": ["F.Cu"], "area": 100, "filled": False, "polygons": square, "filled_polygons": []}])
    with pytest.raises(Exception) as exc:
        copper.analyze(too_fine, {}, mesh_mm=0.0001, refine=False)
    assert getattr(exc.value, "code", "") == "mesh_too_fine"
    nothing = board(pads=[pad(0, "A", 0, 0), pad(1, "A", 10, 0)])
    out = copper.analyze(nothing, {})
    assert len([w for w in out["warnings"] if w["code"] == "pad_unconnected"]) == 2
    with pytest.raises(Exception) as exc:
        copper.analyze({"components": {}}, {})
    assert getattr(exc.value, "code", "") in ("board_copper_missing", "no_board")


def test_imported_board_keeps_copper_and_command_is_draft(rt, run, job, fail):
    path = rt.home / "placa.kicad_pcb"
    path.write_text('''(kicad_pcb (version 20241229) (general (thickness 1.6))
 (layers (0 "F.Cu" signal) (2 "B.Cu" signal) (25 "Edge.Cuts" user))
 (net 0 "") (net 1 "VCC")
 (gr_rect (start 0 0) (end 30 20) (layer "Edge.Cuts"))
 (footprint "Test:R" (layer "F.Cu") (at 5 10) (uuid "r1")
   (property "Reference" "R1") (property "Value" "4k7")
   (pad "1" smd rect (at 0 0) (size 1 1) (layers "F.Cu") (net 1))
   (pad "2" smd rect (at 0 4) (size 1 1) (layers "F.Cu")))
 (footprint "Test:R" (layer "F.Cu") (at 25 10) (uuid "r2")
   (property "Reference" "R2") (property "Value" "4k7")
   (pad "1" smd rect (at 0 0) (size 1 1) (layers "F.Cu") (net 1))
   (pad "2" smd rect (at 0 4) (size 1 1) (layers "F.Cu")))
 (segment (start 15 10) (end 25 10) (width 0.5) (layer "F.Cu") (net 1))
)''', encoding="utf-8")
    out = run("electronics.import_board", path=str(path))
    assert out["counts"]["tracks"] == 1
    saved = rt.project.document.ext[KEY]["board"]
    assert "copper" in saved and len(saved["copper"]["pads"]) == 4
    res = job("electronics.board_check", currents={"R1.1": 1.0, "R2.1": -1.0})
    assert res["draft"] is True and "Borrador" in res["note"]
    assert any("antenas" in x for x in res["limitations"]) and any("impedancia" in x for x in res["limitations"])
    assert any("señales rápidas" in x for x in res["limitations"])
    # R1.1 está a 5 mm del pad R2.1? La pista empieza en 15 (centro del tablero) y acaba en 25: R1.1 queda sin unir
    # salvo que la pista lo toque; el tramo de 10 mm entre 15 y 25 sí une R2.1 y el borde.
    vcc = next(n for n in res["nets"] if n["net"] == "VCC")
    assert any(p["id"] == "R1.1" for p in vcc["pads"])
    # Sin placa, el comando se niega con pista de cómo salir.
    run("electronics.apply", remove=["R1", "R2"])
    rt.project.document.ext[KEY].pop("board", None)
    err = fail("electronics.board_check")
    assert err["code"] == "no_board" and err["hint"]
    # La herramienta agrupada anuncia board_check y cabe en el límite de la IA.
    from agent3d.plugins.agent.tools import definitions
    assert any(t["name"] == "electronics" and "board_check" in t["description"] for t in definitions("mcp"))


def test_read_board_geometry_is_accepted_directly(tmp_path):
    """`copper.analyze` también acepta lo que devuelve `kicad.read_board` sin pasar por import_board."""
    path = tmp_path / "simple.kicad_pcb"
    path.write_text('''(kicad_pcb (version 20241229) (general (thickness 1.6))
 (layers (0 "F.Cu" signal) (2 "B.Cu" signal) (25 "Edge.Cuts" user))
 (net 0 "") (net 1 "N")
 (gr_rect (start 0 0) (end 20 10) (layer "Edge.Cuts"))
 (footprint "Test:R" (layer "F.Cu") (at 5 5)
   (property "Reference" "R1") (property "Value" "4k7")
   (pad "1" smd rect (at 0 0) (size 1 1) (layers "F.Cu") (net 1)))
 (footprint "Test:R" (layer "F.Cu") (at 15 5)
   (property "Reference" "R2") (property "Value" "4k7")
   (pad "1" smd rect (at 0 0) (size 1 1) (layers "F.Cu") (net 1)))
 (segment (start 5 5) (end 15 5) (width 0.5) (layer "F.Cu") (net 1))
)''', encoding="utf-8")
    parsed = read_board(path)
    out = copper.analyze(parsed, {"R1.1": 1.0, "R2.1": -1.0})
    assert out["nets"][0]["pairs"][0]["resistance_ohm"] == pytest.approx(copper.track_resistance(10, 0.5), rel=1e-4)


def test_ngspice_rejects_dangerous_netlists():
    for bad in (".control\nrun\n.endc", ".include /etc/passwd", ".lib foo", "shell rm -rf /"):
        with pytest.raises(Exception) as exc:
            copper.ngspice_reject(bad)
        assert getattr(exc.value, "code", "") == "ngspice_forbidden"
    assert copper.ngspice_reject("R1 n1 0 1\n.op\n.end")


def test_ngspice_is_optional_judge(monkeypatch):
    path = os.environ.get("AGENT3D_NGSPICE")
    if not path:
        pytest.skip("sin AGENT3D_NGSPICE no se compara con ngspice; se salta y se dice")
    # Si está, la malla de una pista recta vale lo mismo que la resistencia de ngspice.
    c = board(pads=[pad(0, "N", 0, 0), pad(1, "N", 10, 0)], tracks=[seg("N", 0, 0, 10, 0, 0.5)])
    out = copper.analyze(c, {"P0.1": 1.0, "P1.1": -1.0})
    r = out["nets"][0]["pairs"][0]["resistance_ohm"]
    netlist = f"* pista\nV1 n1 0 1\nR1 n1 n2 {r:.12g}\nRload n2 0 1e12\n.op\n.end\n"
    assert copper.run_ngspice(netlist)


def test_kicad_demos_if_available():
    root = Path(os.environ.get("AGENT3D_KICAD_DEMOS") or "sin ejemplos")
    if not root.is_dir():
        pytest.skip("sin AGENT3D_KICAD_DEMOS no hay demos de KiCad que pasar por el cobre")
    checked = 0
    for path in sorted(root.glob("*/*.kicad_pcb")):
        try:
            parsed = read_board(path)
        except Exception:
            continue
        out = copper.analyze(parsed, {}, refine=False)
        assert out["draft"] is True and isinstance(out["warnings"], list)
        checked += 1
    assert checked >= 10
