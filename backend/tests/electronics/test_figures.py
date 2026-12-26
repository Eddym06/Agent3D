"""De dónde salen las cifras de cada pieza, y que las que lee la IA se guardan, se aplican, se deshacen y se recuerdan."""

from __future__ import annotations

import pytest

from agent3d.core.runtime import Runtime
from agent3d.plugins.electronics import devices, figures
from agent3d.plugins.electronics.kicad import parse_value
from agent3d.plugins.electronics.recognize import recognize
from agent3d.plugins.electronics.schema import catalog, load

HEAD = '(kicad_pcb (version 20241229) (general (thickness 1.6)) (layers (0 "F.Cu" signal) (2 "B.Cu" signal) (25 "Edge.Cuts" user))\n'
EDGE = '(gr_rect (start 90 90) (end 150 130) (layer "Edge.Cuts"))\n'
BJT = {"1": "C", "2": "B", "3": "E"}
URL = "https://example.com/bc547.pdf"


def piece(ref, value, pads, x=100, lib="Package_TO_SOT_THT:TO-92_Inline", more=""):
    text = "".join(f'(pad "{n}" smd rect (at {k * 2} 0) (size 1 1) (layers "F.Cu") (net "{ref}{n}") (pinfunction "{role}"))' for k, (n, role) in enumerate(pads.items()))
    return f'(footprint "{lib}" (layer "F.Cu") (at {x} 100) (uuid "{ref}") (property "Reference" "{ref}") (property "Value" "{value}") {more} {text})\n'


def seen(value, pads=BJT, lib="", footprint="", **props):
    """Lo que `recognize` saca de una pieza suelta."""
    return recognize({"reference": "Q1", "value": value, "footprint": footprint, "properties": props, "schematic": {"lib_id": lib},
                      "pads": [{"number": n, "pinfunction": role} for n, role in pads.items()]}, parse_value, "")


@pytest.fixture
def rt(tmp_path):
    return Runtime(tmp_path / "home")


def bring(rt, tmp_path, *pieces, name="placa"):
    path = tmp_path / f"{name}.kicad_pcb"
    path.write_text(HEAD + EDGE + "".join(pieces) + ")", encoding="utf-8")
    done = rt.bus.execute("electronics.import_board", {"path": str(path)})
    assert done.ok, done.error
    return load(rt.project.document)


def origin(data, ref, name):
    return next(m for m in data.board["components"].values() if m["id"] == ref)["origins"].get(name)


def test_every_figure_of_the_table_is_one_the_engine_can_use():
    for e in figures.table():
        spec = catalog()[e["type"]]
        assert e["url"].startswith("https://") and e["page"], e["part"]
        for name, value in [*e["figures"].items(), *(("rth_ja", v) for v in e.get("rth_ja", {}).values())]:
            low, high = figures._RANGES[name]
            assert name in spec["props"] and low <= value <= high, (e["part"], name, value)
        merged = {k: v["default"] for k, v in spec["props"].items()} | e["figures"]
        for kind in {u["device"] for u in spec["units"]} if "units" in spec else {spec["device"]}:
            devices.parameters(kind, {k: v for k, v in merged.items() if k in devices.spec(kind)["figures"]})


def test_the_sheet_wins_and_says_it():
    got = seen("BC547B", footprint="Package_TO_SOT_THT:TO-92_Inline")
    assert got["type"] == "npn" and got["props"]["hfe"] == 290 and got["props"]["rth_ja"] == 200
    assert got["origins"]["hfe"][1] == "hoja de datos" and got["origins"]["hfe"][2].endswith("bc546-d.pdf")
    plain = seen("BC547")  # Sin la letra del grupo no es la misma parte: cifras de catálogo
    assert plain["props"]["hfe"] == 290 and plain["origins"]["hfe"] == [290, "catálogo"] and "rth_ja" not in plain["props"]


@pytest.mark.parametrize("value", ["2N7002K", "2N70021", "BSS138PS", "AO3400"])
def test_a_relative_is_not_the_same_part(value):
    got = seen(value, {"1": "G", "2": "S", "3": "D"}, lib="Transistor_FET:2N7002", Description="N-Channel")
    assert got is None or all(o[1] != "hoja de datos" for o in got["origins"].values())


def test_the_manufacturer_number_wins_over_the_symbol_and_the_description_says_so():
    got = seen("Q_NPN", MPN="BC547B")
    assert got["type"] == "npn" and got["origins"]["hfe"][1] == "hoja de datos"
    fet = seen("XX99", {"1": "G", "2": "S", "3": "D"}, Description="20 V, 2 A, 0.1 ohm N-Channel MOSFET")
    assert fet["origins"]["vds_max"][1] == "descripción de KiCad" and fet["origins"]["vgs_th"][1] == "supuesta"


def test_the_list_says_what_is_assumed_and_where_the_sheet_is(rt, tmp_path):
    bring(rt, tmp_path, piece("Q1", "BC547C", BJT, more=f'(property "Datasheet" "{URL}")'), piece("Q2", "BC547C", BJT, 110), piece("R1", "1k", {"1": "", "2": ""}, 120))
    before = rt.project.revision
    out = rt.bus.execute("electronics.figures", actor="agent")
    assert out.ok, out.error
    assert rt.project.revision == before  # Mirar no deja un paso que deshacer
    [group] = out.result["parts"]
    assert group["part"] == "BC547C" and group["count"] == 2 and group["datasheet"] == URL and out.result["more"] == 0
    assert {"vbe_on", "rth_ja"} <= set(group["assumed"]) and "hfe" not in group["assumed"]  # hfe viene del catálogo
    assert group["assumed"]["rth_ja"] == 200


@pytest.mark.parametrize("change, said", [
    ({"url": None}, "hacen falta"), ({"page": " "}, "hacen falta"), ({"url": "la hoja"}, "dirección"), ({"part": "XYZ1"}, "no hay ninguna"),
    ({"figures": {"gain": 3}}, "no tiene la cifra"), ({"figures": {"cj": 4}}, "no vale"), ({"figures": {"pd_max": 110}}, "no vale"),
])
def test_bad_figures_are_refused_and_change_nothing(rt, tmp_path, change, said):
    bring(rt, tmp_path, piece("Q1", "BC547C", BJT))
    before = rt.project.revision
    params = {"part": "BC547C", "figures": {"hfe": 520}, "url": URL, "page": "p. 2", **change}
    out = rt.bus.execute("electronics.figures", {k: v for k, v in params.items() if v is not None}, actor="agent")
    assert not out.ok and said in out.error["message"].lower(), out.error
    assert rt.project.revision == before and not (rt.home / figures.STORE).exists()


def test_what_the_ai_reads_reaches_every_equal_piece_can_be_undone_and_is_remembered(rt, tmp_path):
    bring(rt, tmp_path, piece("Q1", "BC547C", BJT), piece("Q2", "BC547C", BJT, 110), piece("Q3", "BC547", BJT, 120))
    out = rt.bus.execute("electronics.figures", {"part": "bc547c", "figures": {"hfe": 520, "rth_ja": 200}, "url": URL, "page": "p. 2", "package": "TO-92"}, actor="agent")
    assert out.ok, out.error
    assert sorted(out.result["applied_to"]) == ["Q1", "Q2"] and "hfe" not in out.result["still_assumed"]
    data = load(rt.project.document)
    assert data.components["Q1"].props["hfe"] == data.components["Q2"].props["hfe"] == 520 and data.components["Q3"].props["hfe"] == 290
    assert origin(data, "Q1", "hfe") == [520, "hoja de datos", URL, "p. 2"]
    assert rt.bus.execute("project.undo", actor="agent").ok
    assert load(rt.project.document).components["Q1"].props["hfe"] == 290
    other = bring(Runtime(rt.home), tmp_path, piece("Q7", "BC547C", BJT), name="otra")
    assert other.components["Q7"].props["hfe"] == 520 and other.components["Q7"].props["rth_ja"] == 200
    assert origin(other, "Q7", "hfe")[1] == "hoja de datos"
    elsewhere = bring(Runtime(tmp_path / "limpio"), tmp_path, piece("Q7", "BC547C", BJT), name="otra")
    assert elsewhere.components["Q7"].props["hfe"] == 290


def test_a_changed_value_forgets_the_sheet_but_keeps_what_was_set_by_hand(rt, tmp_path):
    bring(rt, tmp_path, piece("Q1", "BC547B", BJT))
    assert rt.bus.execute("electronics.apply", {"components": {"Q1": {"props": {"br": 4}}}}).ok
    data = bring(rt, tmp_path, piece("Q1", "BC546", BJT))
    props = data.components["Q1"].props
    assert props["br"] == 4 and "ft" not in props and "rth_ja" not in props
    meta = next(iter(data.board["components"].values()))
    assert figures.origin(data, "Q1", meta, "br") == "puesta a mano" and figures.origin(data, "Q1", meta, "ft") == "supuesta"
    assert figures.origin(data, "Q1", meta, "hfe") == "catálogo"


def test_a_suffix_the_ai_completes_keeps_the_figures_of_the_table(rt, tmp_path):
    bring(rt, tmp_path, piece("Q1", "2N3904G", BJT))
    assert rt.bus.execute("electronics.figures", {"part": "2N3904G", "figures": {"vbe_on": 0.66}, "url": URL, "page": "p. 2"}, actor="agent").ok
    other = bring(Runtime(rt.home), tmp_path, piece("Q9", "2N3904G", BJT), name="otra")
    assert other.components["Q9"].props["vbe_on"] == 0.66 and other.components["Q9"].props["hfe"] == 100
