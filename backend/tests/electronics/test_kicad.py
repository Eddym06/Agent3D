"""Leer placas y esquemas de KiCad con archivos pequeños de texto, sin KiCad ni sus ejemplos en el repositorio."""

from __future__ import annotations

import json
import math
import os
import re
from pathlib import Path

import pytest

from agent3d.plugins.electronics import kicad
from agent3d.plugins.electronics.kicad import parse_value, read_board, read_schematic

HEADER = '(kicad_pcb (version 20241229) (general (thickness 1.6))\n (layers (0 "F.Cu" signal) (2 "B.Cu" signal) (25 "Edge.Cuts" user))\n'
SIMPLE = HEADER + '''
 (net 0 "") (net 1 "VCC") (net 2 "GND")
 (gr_rect (start 100 50) (end 150 80) (layer "Edge.Cuts"))
 (gr_circle (center 145 55) (end 145 52.5) (layer "Edge.Cuts"))
 (footprint "Test:R3" (layer "F.Cu") (at 110 60 90) (uuid "aaa")
   (property "Reference" "R1") (property "Value" "4k7")
   (pad "1" smd rect (at 0 0 90) (size 1 1) (layers "F.Cu") (net 1))
   (pad "2" smd rect (at 0 5 90) (size 1 1) (layers "F.Cu") (net 2)))
 (footprint "Test:D" (layer "B.Cu") (at 130 65 0) (uuid "bbb")
   (property "Reference" "D1") (property "Value" "1N4148")
   (pad "1" smd rect (at -2 0) (size 1 1) (layers "B.Cu") (net 1))
   (pad "2" smd rect (at 2 0) (size 1 1) (layers "B.Cu") (net 2)))
 (footprint "MountingHole:MH" (layer "F.Cu") (at 145 75) (uuid "hhh")
   (property "Reference" "H1") (property "Value" "MH")
   (pad "" np_thru_hole circle (at 0 0) (size 3 3) (drill 3) (layers "*.Cu")))
 (footprint "Conn:1x02" (layer "F.Cu") (at 105 70) (uuid "ddd")
   (property "Reference" "J1") (property "Value" "Conn")
   (pad "1" thru_hole rect (at 0 0) (size 2 2) (drill 1) (layers "*.Cu") (net 1))
   (pad "2" thru_hole rect (at 2.54 0) (size 2 2) (drill 1) (layers "*.Cu") (net 2)))
 (footprint "Sensor:HC-SR04" (layer "F.Cu") (at 120 70 180) (uuid "eee")
   (property "Reference" "U1") (property "Value" "HC-SR04") (property "Agent3D" "hc_sr04")
   (pad "1" thru_hole rect (at 0 0) (size 2 2) (drill 1) (layers "*.Cu") (pinfunction "VCC") (net 1))
   (pad "2" thru_hole rect (at 2.54 0) (size 2 2) (drill 1) (layers "*.Cu") (pinfunction "TRIG") (net 2))
   (pad "3" thru_hole rect (at 5.08 0) (size 2 2) (drill 1) (layers "*.Cu") (pinfunction "ECHO") (net 2))
   (pad "4" thru_hole rect (at 7.62 0) (size 2 2) (drill 1) (layers "*.Cu") (pinfunction "GND") (net 2)))
 (segment (start 110 60) (end 110 57.46) (width 0.4) (layer "F.Cu") (net 1))
 (via (at 120 70) (size 1.6) (drill 0.6) (layers "F.Cu" "B.Cu") (net 2))
 (zone (net 2) (layer "F.Cu") (polygon (pts (xy 100 50) (xy 120 50) (xy 120 70))))
 (arc (start 100 80) (mid 105 85) (end 110 80) (width 0.3) (layer "B.Cu") (net 1))
)'''
SCH = '''(kicad_sch (version 20250114) (generator "eeschema")
 (lib_symbols
  (symbol "Device:R" (property "Reference" "R") (property "Value" "R")
    (symbol "R_1_1"
      (pin passive line (at 0 0 0) (name "~") (number "1"))
      (pin passive line (at 0 0 0) (name "~") (number "2"))
    )
  )
  (symbol "Sensor:HC-SR04" (property "Reference" "U") (property "Value" "HC-SR04")
    (symbol "HC_1_1"
      (pin power_in line (at 0 0 0) (name "VCC") (number "1"))
      (pin input line (at 0 0 0) (name "TRIG") (number "2"))
      (pin output line (at 0 0 0) (name "ECHO") (number "3"))
      (pin power_in line (at 0 0 0) (name "GND") (number "4"))
    )
  )
 )
 (symbol (lib_id "Device:R") (at 10 10 0) (unit 1) (uuid "aaa")
   (property "Reference" "R1") (property "Value" "4k7") (property "Sim.Device" "R") (property "Sim.Params" "R=4.7k"))
 (symbol (lib_id "Sensor:HC-SR04") (at 20 10 0) (unit 1) (uuid "eee")
   (property "Reference" "U1") (property "Value" "HC-SR04") (property "Sim.Device" "HC-SR04"))
)'''


def _write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def test_value_forms():
    assert parse_value("4k7") == pytest.approx(4700)
    assert parse_value("4.7k") == pytest.approx(4700)
    assert parse_value("0R1") == pytest.approx(0.1)
    assert parse_value("100n") == pytest.approx(100e-9)
    assert parse_value("10uF") == pytest.approx(10e-6)
    assert parse_value("4,7 µF") == pytest.approx(4.7e-6)
    assert parse_value("10uH") == pytest.approx(10e-6)
    assert parse_value("1N4148") is None


def test_small_board_geometry_and_python_axes(tmp_path):
    path = _write(tmp_path / "placa.kicad_pcb", SIMPLE)
    _write(tmp_path / "placa.kicad_sch", SCH)
    board = read_board(path)
    assert board["file"] == "placa.kicad_pcb" and board["version"] == 20241229 and board["thickness"] == 1.6
    assert board["size"] == [50.0, 30.0]
    assert board["outline"]["closed"] and board["outline"]["bounds"] == [100.0, 50.0, 150.0, 80.0]
    assert board["counts"] == {"pieces": 5, "nets": 2, "pads": 11, "tracks": 2, "segments": 1, "arcs": 1, "vias": 1, "zones": 1}
    holes = board["holes"]
    assert [(h["x"], h["y"], h["kind"]) for h in holes] == [(20.0, 10.0, "cutout"), (20.0, -10.0, "mounting")]
    assert holes[0]["diameter"] == pytest.approx(5.0, rel=0.01) and holes[1]["diameter"] == 3.0
    by_ref = {p["reference"]: p for p in board["pieces"]}
    r1, d1, u1, j1, h1 = (by_ref[k] for k in ("R1", "D1", "U1", "J1", "H1"))
    assert r1["side"] == "top" and r1["layer"] == "F.Cu" and r1["rotation"] == 90 and r1["type"] == "resistor"
    assert r1["at"] == [-15.0, 5.0] and r1["value_parsed"] == pytest.approx(4700)
    # El pad 2 está a +5 mm en el pie; con giro 90 en KiCad acaba a la derecha (+X) y no en Y.
    assert r1["pads"][1]["at"] == [-10.0, 5.0]
    # La cara de atrás se marca y su pad conserva la X de KiCad con la Y cambiada.
    assert d1["side"] == "bottom" and d1["layer"] == "B.Cu" and d1["mirrored"] and d1["type"] == "diode"
    assert d1["at"] == [5.0, 0.0] and d1["pads"][0]["at"] == [3.0, 0.0] and d1["pads"][1]["at"] == [7.0, 0.0]
    assert u1["type"] == "hc_sr04" and u1["simulated"] and u1["schematic"]["sim"]["Sim.Device"] == "HC-SR04"
    assert j1["kind"] == "connector" and h1["pads"][0]["number"] == ""
    assert {p["number"]: p["net"] for p in j1["pads"]} == {"1": "VCC", "2": "GND"}
    assert board["nets"]["VCC"] == ["D1.1", "J1.1", "R1.1", "U1.1"]
    assert board["nets"]["GND"] == ["D1.2", "J1.2", "R1.2", "U1.2", "U1.3", "U1.4"]
    track = board["tracks"][0]
    assert track["layer"] == "F.Cu" and track["net"] == "VCC" and track["width"] == 0.4 and track["length"] == pytest.approx(2.54)
    assert board["tracks"][1]["type"] == "arc" and board["tracks"][1]["length"] > 10
    assert board["vias"][0]["drill"] == 0.6 and board["vias"][0]["net"] == "GND" and board["vias"][0]["at"] == [-5.0, -5.0]
    assert board["zones"][0]["net"] == "GND" and board["zones"][0]["area"] == pytest.approx(200)


def test_schematic_reads_values_and_sim_properties(tmp_path):
    path = _write(tmp_path / "placa.kicad_sch", SCH)
    scheme = read_schematic(path)
    assert scheme["values"] == {"R1": "4k7", "U1": "HC-SR04"}
    assert scheme["sim"]["R1"] == {"Sim.Device": "R", "Sim.Params": "R=4.7k"}
    assert scheme["by_reference"]["U1"]["pins"] == {"1": "VCC", "2": "TRIG", "3": "ECHO", "4": "GND"}


def test_matching_rules_and_never_guess_a_transistor(tmp_path):
    text = HEADER + '''
     (net 0 "") (net 1 "A") (net 2 "B")
     (gr_rect (start 0 0) (end 80 50) (layer "Edge.Cuts"))
     (footprint "R" (layer "F.Cu") (at 10 10) (property "Reference" "R1") (property "Value" "4k7")
       (pad "1" smd rect (at -1 0) (size 1 1) (layers "F.Cu") (net 1))
       (pad "2" smd rect (at 1 0) (size 1 1) (layers "F.Cu") (net 2)))
     (footprint "C" (layer "F.Cu") (at 20 10) (property "Reference" "C1") (property "Value" "100n")
       (pad "1" smd rect (at -1 0) (size 1 1) (layers "F.Cu") (net 1))
       (pad "2" smd rect (at 1 0) (size 1 1) (layers "F.Cu") (net 2)))
     (footprint "L" (layer "F.Cu") (at 30 10) (property "Reference" "L1") (property "Value" "10uH")
       (pad "1" smd rect (at -1 0) (size 1 1) (layers "F.Cu") (net 1))
       (pad "2" smd rect (at 1 0) (size 1 1) (layers "F.Cu") (net 2)))
     (footprint "D" (layer "F.Cu") (at 40 10) (property "Reference" "D1") (property "Value" "1N4148")
       (pad "1" smd rect (at -1 0) (size 1 1) (layers "F.Cu") (net 1))
       (pad "2" smd rect (at 1 0) (size 1 1) (layers "F.Cu") (net 2)))
     (footprint "Q" (layer "F.Cu") (at 50 10) (property "Reference" "Q1") (property "Value" "BC547")
       (pad "1" thru_hole circle (at 0 0) (size 1 1) (drill 0.6) (layers "*.Cu") (net 1))
       (pad "2" thru_hole circle (at 2 0) (size 1 1) (drill 0.6) (layers "*.Cu") (net 2))
       (pad "3" thru_hole circle (at 4 0) (size 1 1) (drill 0.6) (layers "*.Cu") (net 2)))
     (footprint "IC" (layer "F.Cu") (at 60 10) (property "Reference" "U2") (property "Value" "74HC00")
       (pad "1" smd rect (at -1 0) (size 1 1) (layers "F.Cu") (net 1))
       (pad "2" smd rect (at 1 0) (size 1 1) (layers "F.Cu") (net 2)))
     (footprint "Module" (layer "F.Cu") (at 70 10) (property "Reference" "U3") (property "Value" "HC-SR04")
       (pad "1" thru_hole circle (at 0 0) (size 1 1) (drill 0.6) (layers "*.Cu") (pinfunction "VCC") (net 1))
       (pad "2" thru_hole circle (at 2 0) (size 1 1) (drill 0.6) (layers "*.Cu") (pinfunction "TRIG") (net 2))
       (pad "3" thru_hole circle (at 4 0) (size 1 1) (drill 0.6) (layers "*.Cu") (pinfunction "ECHO") (net 2))
       (pad "4" thru_hole circle (at 6 0) (size 1 1) (drill 0.6) (layers "*.Cu") (pinfunction "GND") (net 2)))
    )'''
    board = read_board(_write(tmp_path / "piezas.kicad_pcb", text))
    types = {p["reference"]: p["type"] for p in board["pieces"]}
    assert types == {"R1": "resistor", "C1": "capacitor", "L1": "inductor", "D1": "diode",
                     "Q1": None, "U2": None, "U3": "hc_sr04"}
    reasons = {p["reference"]: p["match_reason"] for p in board["pieces"]}
    assert "transistor" in reasons["Q1"] and "no se reconoce" in reasons["U2"]
    assert {u["reference"] for u in board["unmodeled"]} == {"Q1", "U2"}


def test_import_board_reimport_preserves_and_counts_changes(rt, run, fail):
    first = HEADER + '''
     (net 0 "") (net 1 "VCC") (net 2 "GND")
     (gr_rect (start 0 0) (end 40 20) (layer "Edge.Cuts"))
     (gr_circle (center 35 5) (end 35 3.5) (layer "Edge.Cuts"))
     (footprint "Module:Arduino" (layer "F.Cu") (at 10 10) (uuid "uno")
       (property "Reference" "UNO1") (property "Value" "Arduino Uno") (property "Agent3D" "arduino_uno")
       (pad "5V" thru_hole rect (at 0 0) (size 2 2) (drill 1) (layers "*.Cu") (net 1))
       (pad "GND" thru_hole rect (at 2 0) (size 2 2) (drill 1) (layers "*.Cu") (net 2))
       (pad "D9" thru_hole rect (at 4 0) (size 2 2) (drill 1) (layers "*.Cu") (net 1)))
     (footprint "Test:R" (layer "F.Cu") (at 20 10) (uuid "r1")
       (property "Reference" "R1") (property "Value" "4k7")
       (pad "1" smd rect (at -1 0) (size 1 1) (layers "F.Cu") (net 1))
       (pad "2" smd rect (at 1 0) (size 1 1) (layers "F.Cu") (net 2)))
     (footprint "Conn:1x02" (layer "F.Cu") (at 30 10) (uuid "j1")
       (property "Reference" "J1") (property "Value" "Conn")
       (pad "1" thru_hole rect (at 0 0) (size 2 2) (drill 1) (layers "*.Cu") (net 1))
       (pad "2" thru_hole rect (at 2.54 0) (size 2 2) (drill 1) (layers "*.Cu") (net 2)))
     (segment (start 10 10) (end 20 10) (width 0.3) (layer "F.Cu") (net 1))
    )'''
    path = _write(rt.home / "placa.kicad_pcb", first)
    out = run("electronics.import_board", path=str(path))
    assert out["file"] == "placa.kicad_pcb" and out["first"] and out["changed"]
    assert out["counts"]["pieces"] == 3 and out["counts"]["nets"] == 2 and out["counts"]["pads"] == 7
    assert out["unmodeled"] == []
    doc = rt.project.document
    assert len(doc.parts) == 1
    part = next(iter(doc.parts.values()))
    geometry = doc.geometries[part.geometry]
    assert list(geometry.bbox_min[:2]) == pytest.approx([-20, -10], abs=1e-3)
    assert list(geometry.bbox_max[:2]) == pytest.approx([20, 10], abs=1e-3)
    assert geometry.bbox_max[2] == pytest.approx(1.6)
    assert geometry.volume == pytest.approx(40 * 20 * 1.6 - math.pi * 1.5**2 * 1.6, rel=0.03)
    data = doc.ext["electronics"]
    assert data["source"] == "pcb" and "components" in data["board"]
    assert data["board"]["file"] == "placa.kicad_pcb" and data["board"]["sha256"] == out["sha256"]
    assert data["components"]["UNO1"]["type"] == "arduino_uno"
    assert data["components"]["R1"]["props"] == {"resistance": 4700.0}
    assert data["components"]["J1"]["type"].startswith("connector_")
    assert any(w["from"] == "J1.1" and w["to"] == "UNO1.5V" for w in data["wires"].values())
    # Programa de la placa y una pieza y un cable añadidos por la persona.
    run("firmware.set_program", component="UNO1", files={"main.ino": "void setup(){}\nvoid loop(){}\n"})
    run("electronics.apply", components={"extra": {"type": "resistor", "props": {"resistance": 330}}},
        wires={"fuera": {"from": "J1.1", "to": "extra.1"}})
    assert "fuera" in rt.project.document.ext["electronics"]["wires"]
    # Repetir sin cambios no cambia nada y conserva programa, pieza y cable de fuera.
    again = run("electronics.import_board", path=str(path))
    assert not again["changed"] and again["changes"]["pieces"] == {"added": [], "removed": [], "changed": []}
    assert not again["changes"]["wires"]["added"] and not again["changes"]["wires"]["removed"]
    saved = rt.project.document.ext["electronics"]
    assert saved["programs"]["UNO1"]["files"]["main.ino"].startswith("void setup")
    assert saved["components"]["extra"]["props"]["resistance"] == 330
    assert saved["wires"]["fuera"]["to"] == "extra.1"
    # Cambiar la placa: valor distinto, pieza nueva, grosor y agujero nuevos.
    changed = first.replace('(thickness 1.6)', '(thickness 2.0)').replace('"4k7"', '"10k"')
    changed = changed.replace('(footprint "Conn:1x02"', '''(footprint "Test:C" (layer "F.Cu") (at 25 10) (uuid "c1")
       (property "Reference" "C1") (property "Value" "100n")
       (pad "1" smd rect (at -1 0) (size 1 1) (layers "F.Cu") (net 1))
       (pad "2" smd rect (at 1 0) (size 1 1) (layers "F.Cu") (net 2)))
     (footprint "Conn:1x02"''')
    _write(path, changed)
    third = run("electronics.import_board", path=str(path))
    assert third["changed"]
    assert third["changes"]["pieces"]["added"] == ["C1"]
    assert third["changes"]["pieces"]["changed"] == [{"reference": "R1", "fields": ["value"]}]
    assert third["changes"]["board"]["thickness"] == [1.6, 2.0]
    assert third["changes"]["board"]["shape"]
    assert rt.project.document.ext["electronics"]["components"]["R1"]["props"] == {"resistance": 10000.0}
    assert rt.project.document.ext["electronics"]["components"]["C1"]["props"]["capacitance"] == pytest.approx(100e-9)
    saved = rt.project.document.ext["electronics"]
    assert saved["programs"]["UNO1"]["files"]["main.ino"].startswith("void setup")
    assert saved["components"]["extra"]["props"]["resistance"] == 330 and saved["wires"]["fuera"]["to"] == "extra.1"
    assert saved["board"]["file"] == "placa.kicad_pcb" and str(rt.home) not in json.dumps(saved)
    # Quitar una pieza de la placa no borra lo que añadió la persona ni el programa.
    changed2 = changed.replace('(footprint "Test:R" (layer "F.Cu") (at 20 10) (uuid "r1")\n       (property "Reference" "R1") (property "Value" "10k")\n       (pad "1" smd rect (at -1 0) (size 1 1) (layers "F.Cu") (net 1))\n       (pad "2" smd rect (at 1 0) (size 1 1) (layers "F.Cu") (net 2)))\n     ', '')
    _write(path, changed2)
    fourth = run("electronics.import_board", path=str(path))
    assert fourth["changes"]["pieces"]["removed"] == ["R1"]
    assert "R1" not in rt.project.document.ext["electronics"]["components"]
    assert rt.project.document.ext["electronics"]["wires"]["fuera"]["to"] == "extra.1"
    assert rt.project.document.ext["electronics"]["programs"]["UNO1"]["files"]["main.ino"].startswith("void setup")


def test_import_board_can_be_undone(rt, run):
    path = _write(rt.home / "placa.kicad_pcb", SIMPLE)
    first = run("electronics.import_board", path=str(path))
    assert len(rt.project.document.parts) == 1 and "electronics" in rt.project.document.ext
    run("project.undo")
    assert not rt.project.document.parts and "electronics" not in rt.project.document.ext
    assert first["piece"] not in rt.project.document.parts


@pytest.mark.parametrize(("text", "code"), [
    (HEADER + " (gr_rect (start 0 0) (end 10 10) (layer \"Edge.Cuts\"))", "kicad_invalid"),
    ('(kicad_pcb (version 99999999) (general (thickness 1.6)))', "kicad_version"),
    ('(kicad_pcb (version 20241229) (general (thickness 1.6)))', "kicad_outline"),
])
def test_broken_unknown_or_empty_board_is_refused(rt, fail, text, code):
    path = _write(rt.home / "mala.kicad_pcb", text)
    err = fail("electronics.import_board", path=str(path))
    assert err["code"] == code and err["hint"]


def test_giant_and_missing_files_are_refused(rt, tmp_path, fail, monkeypatch):
    path = _write(rt.home / "grande.kicad_pcb", '(kicad_pcb (version 20241229))')
    monkeypatch.setattr(kicad, "MAX_BYTES", 8)
    err = fail("electronics.import_board", path=str(path))
    assert err["code"] == "kicad_too_large" and err["hint"]
    monkeypatch.setattr(kicad, "MAX_BYTES", 128 * 1024 * 1024)
    assert fail("electronics.import_board", path=str(rt.home / "no_existe.kicad_pcb"))["code"] == "kicad_not_found"
    away = _write(tmp_path / "fuera.kicad_pcb", SIMPLE)
    inside = _write(rt.home / "dentro.kicad_pcb", SIMPLE)
    assert fail("electronics.import_board", path=str(away))["code"] == "path_forbidden"
    assert fail("electronics.import_board", path=str(inside), schematic=str(away.with_suffix(".kicad_sch")))["code"] == "path_forbidden"
    bad = _write(rt.home / "otra.txt", "(kicad_pcb)")
    assert fail("electronics.import_board", path=str(bad))["code"] == "kicad_invalid"


def test_sim_device_maps_a_passive_without_guessing_pins(tmp_path, run, rt):
    board = HEADER + '''
     (net 0 "") (net 1 "A") (net 2 "B")
     (gr_rect (start 0 0) (end 20 10) (layer "Edge.Cuts"))
     (footprint "C" (layer "F.Cu") (at 5 5)
       (property "Reference" "C1") (property "Value" "C")
       (pad "1" smd rect (at -1 0) (size 1 1) (layers "F.Cu") (net 1))
       (pad "2" smd rect (at 1 0) (size 1 1) (layers "F.Cu") (net 2)))
    )'''
    sch = SCH.replace('"R1"', '"C1"').replace('"4k7"', '"100n"').replace('Sim.Device" "R"', 'Sim.Device" "C"')
    path = _write(rt.home / "cond.kicad_pcb", board)
    _write(rt.home / "cond.kicad_sch", sch)
    out = run("electronics.import_board", path=str(path))
    assert out["pieces"][0]["type"] == "capacitor"
    comp = rt.project.document.ext["electronics"]["components"]["C1"]
    assert comp["props"]["capacitance"] == pytest.approx(100e-9)
    # Un transistor con Sim.Device NPN no se adivina.
    sch_q = '''(kicad_sch (version 20250114) (lib_symbols)
     (symbol (lib_id "Q") (uuid "q") (property "Reference" "Q1") (property "Value" "BC547") (property "Sim.Device" "NPN")))'''
    qboard = HEADER + '''
     (gr_rect (start 0 0) (end 20 10) (layer "Edge.Cuts"))
     (footprint "Q" (layer "F.Cu") (at 5 5) (property "Reference" "Q1") (property "Value" "BC547")
       (pad "1" smd rect (at 0 0) (size 1 1) (layers "F.Cu"))
       (pad "2" smd rect (at 1 0) (size 1 1) (layers "F.Cu"))
       (pad "3" smd rect (at 2 0) (size 1 1) (layers "F.Cu")))
    )'''
    qpath = _write(rt.home / "trans.kicad_pcb", qboard)
    _write(rt.home / "trans.kicad_sch", sch_q)
    qout = run("electronics.import_board", path=str(qpath))
    assert qout["pieces"][0]["type"] is None and qout["pieces"][0]["status"] == "sin simular"
    assert qout["unmodeled"][0]["reference"] == "Q1" and "transistor" in qout["unmodeled"][0]["reason"]


def test_demos_counts_without_copying_them():
    """Si están los ejemplos de KiCad instalados, se leen todos y se cuentan de dos formas."""
    root = Path(os.environ.get("AGENT3D_KICAD_DEMOS") or "sin ejemplos")
    if not root.is_dir():
        pytest.skip("no está la variable AGENT3D_KICAD_DEMOS con los ejemplos de KiCad")
    checked = 0
    for path in sorted(root.glob("*/*.kicad_pcb")):
        text = path.read_text("utf-8-sig", errors="replace")
        alt_pieces = len(re.findall(r"(?m)^\s*\(footprint ", text))
        alt_pads = len(re.findall(r"(?m)^\s*\(pad ", text))
        netmap = {int(a): b for a, b in re.findall(r"(?m)^\t\(net (\d+) \"([^\"]*)\"\)", text)}
        pad_pos = [m.start() for m in re.finditer(r"(?m)^\s*\(pad ", text)]
        nets = set()
        for i, pos in enumerate(pad_pos):
            chunk = text[pos : pad_pos[i + 1] if i + 1 < len(pad_pos) else len(text)]
            found = re.search(r'\(net (?:(\d+)(?: "[^"]*")?|"((?:[^"\\]|\\.)*)")\)', chunk)
            if found:
                name = found.group(2) if found.group(2) is not None else netmap.get(int(found.group(1)), "")
                if name:
                    nets.add(name)
        board = read_board(path)
        assert board["counts"]["pieces"] == alt_pieces, path.name
        assert board["counts"]["pads"] == alt_pads, path.name
        assert board["counts"]["nets"] == len(nets), path.name
        checked += 1
    assert checked >= 10
