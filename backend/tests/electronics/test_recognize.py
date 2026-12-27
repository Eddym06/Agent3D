"""Qué pieza suelta es cada huella de KiCad, y que una placa con ellas se importe y se pueda encender."""

from __future__ import annotations

import pytest

from agent3d.core.runtime import Runtime
from agent3d.plugins.electronics.schema import load

HEAD = '(kicad_pcb (version 20241229) (general (thickness 1.6)) (layers (0 "F.Cu" signal) (2 "B.Cu" signal) (25 "Edge.Cuts" user))\n'
EDGE = '(gr_rect (start 90 90) (end 150 130) (layer "Edge.Cuts"))\n'


def piece(ref, value, pads, x=100, attr="smd", lib="X:Y"):
    """`pads`: número → (función, red)."""
    text = "".join(f'(pad "{n}" smd rect (at {k * 2} 0) (size 1 1) (layers "F.Cu") (net "{net}") (pinfunction "{role}"))' for k, (n, (role, net)) in enumerate(pads.items()))
    return f'(footprint "{lib}" (layer "F.Cu") (at {x} 100) (uuid "{ref}") (attr {attr}) (property "Reference" "{ref}") (property "Value" "{value}") {text})\n'


@pytest.fixture
def board(tmp_path):
    def make(*pieces, edge=EDGE):
        path = tmp_path / "home" / "placa.kicad_pcb"
        path.write_text(HEAD + edge + "".join(pieces) + ")", encoding="utf-8")
        rt = Runtime(tmp_path / "home")
        done = rt.bus.execute("electronics.import_board", {"path": str(path)})
        assert done.ok, done.error
        return done.result, load(rt.project.document)
    return make


def test_pins_come_from_what_kicad_says_not_from_their_number(board):
    _, data = board(piece("Q1", "BC547", {"1": ("C", "a"), "2": ("B", "b"), "3": ("E", "c")}), piece("D1", "1N4007", {"1": ("K", "a"), "2": ("A", "b")}, 110))
    assert data.components["Q1"].type == "npn" and data.components["D1"].type == "diode"
    pins = {m["id"]: m["pins"] for m in data.board["components"].values()}
    assert pins["Q1"] == {"1": "C", "2": "B", "3": "E"} and pins["D1"] == {"1": "K", "2": "A"}


def test_a_double_mosfet_is_never_taken_for_a_single_one(board):
    """Unir sus dos surtidores juntaría dos redes de la placa."""
    _, data = board(piece("Q1", "DMN2004 N-Channel", {"1": ("S1", "a"), "2": ("G1", "b"), "3": ("D2", "c"), "4": ("S2", "d"), "5": ("G2", "e"), "6": ("D1", "f")}))
    assert data.known[data.components["Q1"].type]["kind"] == "unmodeled"


def test_a_chip_uses_its_pads_and_an_unknown_one_stays_out(board):
    result, data = board(piece("U1", "LM358", {str(k): (role, f"n{k}") for k, role in enumerate(("", "-", "+", "V-", "+", "-", "", "V+"), 1)}), piece("U2", "XYZ123", {"1": ("", "n1"), "2": ("", "n2")}, 120))
    assert data.components["U1"].type == "opamp_dual"
    assert data.known[data.components["U2"].type]["kind"] == "unmodeled" and "U2" in str(result["unmodeled"])


def test_what_is_not_fitted_does_not_conduct(board):
    _, data = board(piece("R1", "1k", {"1": ("", "a"), "2": ("", "b")}, attr="smd dnp"), piece("R2", "1k", {"1": ("", "a"), "2": ("", "b")}, 110))
    assert data.known[data.components["R1"].type]["kind"] == "unfitted" and data.components["R2"].type == "resistor"


def test_no_outline_is_guessed_and_said(board):
    result, data = board(piece("R1", "1k", {"1": ("", "a"), "2": ("", "b")}), edge="")
    assert data.components["R1"].type == "resistor" and any("Contorno" in str(x) for x in result["assumed"])


def test_a_connector_with_hundreds_of_pins_opens_again(board):
    _, data = board(piece("J1", "Conn", {str(k): ("", f"n{k}") for k in range(1, 700)}, lib="Connector:X"))
    assert len(data.known[data.components["J1"].type]["pins"]) == 699


def test_a_piece_that_changes_kind_forgets_its_old_figures(tmp_path):
    rt, path = Runtime(tmp_path / "home"), tmp_path / "home" / "placa.kicad_pcb"
    for value, lib in (("1N4007", "Diode:D"), ("LED", "LED_THT:LED_D5.0mm")):
        path.write_text(HEAD + EDGE + piece("D1", value, {"1": ("K", "a"), "2": ("A", "b")}, lib=lib) + ")", encoding="utf-8")
        assert rt.bus.execute("electronics.import_board", {"path": str(path)}).ok
    led = load(rt.project.document).components["D1"]
    assert led.type == "led" and "vf" not in led.props
