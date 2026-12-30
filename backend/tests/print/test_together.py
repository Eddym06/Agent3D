"""Imprimir un mecanismo ya montado: que se note cuándo saldría pegado, trabado o suelto, y que el archivo laminado lo confirme."""

import json
import math
import struct
import sys
from pathlib import Path

import numpy as np
import pytest
from scipy import ndimage

from agent3d.plugins.forge import library
from agent3d.plugins.print import orca, slicing

HINGE = (library.ROOT / "bisagra_impresa.forge").read_text("utf-8")
ORCA = pytest.mark.skipif(sys.platform != "win32" or orca.find(Path.home() / "Agent3D") is None, reason="OrcaSlicer no está instalado")


def hinge(run, gap: float) -> list[str]:
    return run("forge.create", source=HINGE.replace("0.45 mm in 0.35..0.6", f"{gap} mm in 0.05..0.6"))["parts"]


def codes(out) -> set[str]:
    return {w["code"] for w in out["warnings"]}


def test_the_hinge_of_the_library_comes_out_moving(run):
    out = run("print.together", parts=hinge(run, 0.45))
    assert out["ready"] and not out["warnings"] and not out["needs_supports"] and not out["loose"]
    assert out["gaps"][0]["side_mm"] == pytest.approx(0.45, abs=0.02)
    assert out["moves"][0]["to"] == 180 and out["moves"][0]["hits"] == []


def test_a_tight_hinge_is_called_fused_and_says_where(run):
    out = run("print.together", parts=hinge(run, 0.12))
    assert not out["ready"] and "fused" in codes(out)
    fused = next(w for w in out["warnings"] if w["code"] == "fused")
    assert "0,12" in fused["message"] and "0,35" in fused["fix"]
    assert abs(abs(fused["point"][0]) - 40 / 6) < 5, "el hueco está entre los nudillos"
    # Lo que se guardó también lo dice la revisión de siempre
    assert run("print.together", parts=hinge(run, 0.3))["warnings"][0]["level"] == "medium"


def pair(run, a: str, b: str, joint: str = "", at: str = "[0, 0, 0]") -> list[str]:
    return run("forge.create", source=f'forgedown 1\nassembly "X" {{\n  material petg\n  piece a "Base" {{\n{a}\n  }}\n  piece b "Móvil" {{\n{b}\n  }}\n  place a at [0, 0, 0]\n  place b at {at}\n{joint}\n}}')["parts"]


def test_a_shelf_over_another_piece_traps_its_support_whatever_the_posture(run):
    # Una T metida en una ranura: el ala queda 5 mm por encima de la base
    parts = pair(run, "    c = add box [30, 30, 4] at [0, 0, 0]\n    q = cut box [8, 20, 6] at [0, 0, -1]", "    p = add box [6, 18, 12] at [0, 0, 0]\n    t = add box [30, 30, 3] at [0, 0, 9]")
    out = run("print.together", parts=parts, quat=[0, 0, 0, 1])
    trapped = [w for w in out["warnings"] if w["code"] == "trapped_support"]
    assert trapped and "Base" in trapped[0]["message"] and not out["ready"]
    assert trapped[0]["height_mm"] == pytest.approx(9.1, abs=0.2)


def test_one_layer_of_air_is_not_enough_and_two_are(run):
    base = "    c = add box [30, 30, 4] at [0, 0, 0]"
    top = "    p = add box [30, 30, 3] at [0, 0, 0]"
    levels = {z: codes(run("print.together", parts=pair(run, base, top, at=f"[0, 0, {z}]"), quat=[0, 0, 0, 1])) for z in (4.05, 4.2, 4.45)}
    assert "fused" in levels[4.05] and "tight" in levels[4.2] and levels[4.45] == {"comes_apart"}


def test_what_falls_apart_or_bumps_is_said(run):
    ring = "    c = add cylinder d 30 mm h 6 mm at [0, 0, 0]\n    q = cut cylinder d 10.8 mm h 8 mm at [0, 0, -1]"
    out = run("print.together", parts=pair(run, ring, "    p = add cylinder d 10 mm h 6 mm at [0, 0, 0]"))
    assert out["ready"] and out["loose"] and {"+z", "-z"} <= set(out["loose"][0]["toward"])
    # Un tope en medio del recorrido
    arm = "    p = add cylinder d 10 mm h 6 mm at [0, 0, 0]\n    q = add box [40, 5, 3] at [20, 0, 8]\n    r = add cylinder d 5 mm h 6 mm at [0, 0, 4]"
    parts = pair(run, ring + "\n    t = add box [3, 3, 12] at [0, 12, 0]", arm, "  joint giro = revolute a b axis z at [0, 0, 0] limits 0 deg to 180 deg")
    out = run("print.together", parts=parts, quat=[0, 0, 0, 1])
    assert 90 in out["moves"][0]["hits"] and 0 not in out["moves"][0]["hits"] and "blocked" in codes(out)


def test_they_stay_in_place_on_the_bed_and_can_be_split(rt, run):
    a, b = hinge(run, 0.45)
    run("print.together", parts=[a, b])
    poses = run("print.layout")["poses"]
    assert np.allclose(np.subtract(poses[a]["position"], poses[b]["position"]), 0, atol=1e-3)
    seen = rt.jobs.wait(run("print.check").id, 30).result
    assert seen["together"][0]["warnings"] == [] and seen["high"] == 0
    res = rt.bus.execute("print.orient", {"parts": [a]})
    assert not res.ok and res.error["code"] == "printed_together"
    run("print.together", parts=[a], split=True)
    poses = run("print.layout")["poses"]
    assert abs(poses[a]["position"][1] - poses[b]["position"][1]) + abs(poses[a]["position"][0] - poses[b]["position"][0]) > 5


def test_a_change_after_preparing_it_is_not_overlooked(rt, run):
    parts = hinge(run, 0.45)
    run("print.together", parts=parts)
    run("forge.edit", part=parts[0], params={"holgura": 0.4})
    res = rt.bus.execute("print.layout", {})
    assert not res.ok and res.error["code"] == "together_stale"
    run("print.together", parts=parts)
    assert run("print.layout")["fits"]


def pieces(rt, name: str) -> list[int]:
    """Trozos de plástico que quedan sueltos en el archivo laminado, de mayor a menor: dos cordones que se tocan son el mismo trozo."""
    raw = (slicing.folder(rt.home) / f"{name}.a3dg").read_bytes()
    size = struct.unpack("<I", raw[8:12])[0]
    head = json.loads(raw[12 : 12 + size])
    n = head["segments"]
    seg = np.frombuffer(raw, "<f4", 8 * n, 12 + size).reshape(-1, 8)
    kinds = np.frombuffer(raw, np.uint8, n, 12 + size + 32 * n)
    skip = {head["types"].index(k) for k in ("skirt", "support")}
    cell = 0.06
    keep = ~np.isin(kinds, list(skip))
    low = np.minimum(seg[keep, :2], seg[keep, 3:5]).min(axis=0) - 1
    high = np.maximum(seg[keep, :2], seg[keep, 3:5]).max(axis=0) + 1
    grid = np.zeros((len(head["layers"]), *np.ceil((high - low) / cell).astype(int)), bool)
    for k, (_, start, count) in enumerate(head["layers"]):
        for s, kind in zip(seg[start : start + count], kinds[start : start + count], strict=True):
            if kind in skip:
                continue
            steps = max(int(math.dist(s[:2], s[3:5]) / cell) + 1, 2)
            at = ((np.linspace(s[:2], s[3:5], steps) - low) / cell).round().astype(int)
            grid[k, at[:, 0], at[:, 1]] = True
        # El ancho del cordón, menos la mitad de una celda para no unir por redondeo
        grid[k] = ndimage.distance_transform_edt(~grid[k]) * cell <= 0.21 - cell / 2 if grid[k].any() else grid[k]
    marks, found = ndimage.label(grid)
    return sorted(sum(np.bincount(x.ravel(), minlength=found + 1) for x in marks)[1:].tolist(), reverse=True) if found else []


@ORCA
@pytest.mark.parametrize(("gap", "free"), [(0.45, True), (0.05, False)])
def test_the_real_file_leaves_two_loose_pieces_only_with_enough_gap(rt, run, monkeypatch, gap, free):
    monkeypatch.setenv("AGENT3D_ORCA", str(orca.find(Path.home() / "Agent3D")))
    parts = hinge(run, gap)
    run("print.together", parts=parts, quat=[0, 0, 0, 1])
    out = rt.jobs.wait(run("print.slice", parts=parts, printer="Bambu Lab A1 0.4 nozzle", supports=False).id, 100).result
    assert not out["has_supports"] and len(out["plates"]) == 1
    sizes = pieces(rt, out["plates"][0]["toolpath"])
    print(gap, sizes[:5], [w["code"] for w in out["warnings"]])
    assert (sizes[1] > 0.5 * sizes[0]) == free
    assert bool(out["warnings"]) != free


def test_the_stl_for_another_slicer_keeps_them_in_one_file(run):
    parts = hinge(run, 0.45)
    run("print.together", parts=parts)
    out = run("export.model", format="stl", on_bed=True)
    assert len(out["files"]) == 1 and out["bounds"]["min"][2] == pytest.approx(0, abs=1e-3)
