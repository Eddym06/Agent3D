"""Diseños grandes: la IA lee y cambia solo el trozo que necesita, y el texto se guarda una vez."""

import json

import pytest

from agent3d.core.runtime import Runtime
from agent3d.plugins.forge import designs, syntax


@pytest.fixture(scope="module")
def big(tmp_path_factory):
    rt = Runtime(tmp_path_factory.mktemp("grande"))
    count = 60
    source = 'forgedown 1\nassembly "Rejilla" {\n  material petg\n  param alto = 8 mm in 4..12 "Alto"\n  // Relleno para que el texto sea largo: ' + "x" * 20_000 + "\n"
    for i in range(count):
        source += f'  piece p{i} "Pieza {i}" {{\n    b = add box [30 mm, 20 mm, {"alto" if i < 2 else f"{6 + i * 0.01:.2f} mm"}] at [0, 0, 0]\n    h = hole M4 on b.top\n  }}\n'
    for i in range(count):
        source += f"  place p{i} at [{i % 10 * 40}, {i // 10 * 30}, 0] mm\n"
    source += "}"
    out = rt.bus.execute("forge.create", {"source": source})
    assert out.ok, out.error
    yield rt, out.result, source
    rt.close()


def run(rt, name, **params):
    out = rt.bus.execute(name, params)
    assert out.ok, out.error
    return out.result


def test_the_text_is_kept_once(big, tmp_path):
    rt, made, source = big
    raw = rt.project.document.model_dump_json()
    assert raw.count("Relleno para que") == 1
    mine = designs(rt.project.document)
    assert len(mine) == 60 and all(v["source"] == mine[made["parts"][0]]["source"] for v in mine.values())
    # Un proyecto guardado antes, con el texto en cada pieza, se sigue leyendo
    doc = rt.project.document.model_copy(deep=True)
    kept = doc.ext["forge"]
    text = next(iter(kept["sets"].values())).pop("source")
    for v in kept["parts"].values():
        v["source"] = text
    assert designs(doc) == {k: {**v, "source": text} for k, v in mine.items()}


def test_answers_stay_short(big):
    rt, made, _ = big
    pid = made["parts"][0]
    assert made["pieces_total"] == 60 and len(made["pieces"]) == 40 and len(made["parts"]) == 60
    read = run(rt, "forge.read", part=pid)
    assert "source" not in read and len(read["index"]) == 60 and len(json.dumps(read)) < 15_000
    assert "Relleno" in run(rt, "forge.read", part=pid, whole=True)["source"]
    out = run(rt, "forge.edit", part=pid, params={"alto": 9})
    assert {x["piece"] for x in out["pieces"]} == {"p0", "p1"} and out["pieces_total"] == 60


def test_one_piece_is_read_and_changed_alone(big):
    rt, made, _ = big
    pid = made["parts"][0]
    one = run(rt, "forge.read", part=pid, piece="p7")
    assert one["source"].startswith('piece p7 "Pieza 7" {') and one["source"].endswith("}") and one["parts"] == [made["parts"][7]]
    assert one["links"] == ["place p7 at [280, 0, 0] mm"] and one["common"][0] == "material petg" and one["common"][1].startswith("param alto = ")
    text = designs(rt.project.document)[pid]["source"]
    assert text.splitlines()[one["line"] - 1].strip().startswith("piece p7")
    before = {k: v.geometry for k, v in rt.project.document.parts.items()}
    # «hole M4» sale sesenta veces: con `piece` basta
    assert rt.bus.execute("forge.edit", {"part": pid, "edits": [{"old": "hole M4", "new": "hole M5"}]}).error["code"] == "edit_ambiguous"
    out = run(rt, "forge.edit", part=pid, edits=[{"piece": "p7", "old": "hole M4", "new": "hole M5"}])
    assert [x["piece"] for x in out["pieces"]] == ["p7"]
    changed = {k for k, v in rt.project.document.parts.items() if v.geometry != before[k]}
    assert changed == {made["parts"][7]}
    after = designs(rt.project.document)[pid]["source"]
    assert after.count("hole M5") == 1 and len(after) == len(text)
    wrong = rt.bus.execute("forge.read", {"part": pid, "piece": "p77"}).error
    assert wrong["code"] == "piece_unknown"


def test_pieces_of_a_subassembly_have_their_own_name():
    source = 'forgedown 1\nassembly par() {\n  piece a "A" {\n    b = add box [5, 5, 5] mm at [0, 0, 0]\n  }\n  place a at [0, 0, 0]\n}\nassembly "x" {\n  piece a "A" {\n    b = add box [9, 9, 9] mm at [0, 0, 0]\n  }\n  use u = par\n  place a at [0, 0, 0]\n  place u at [40, 0, 0]\n}'
    from agent3d.plugins.forge import _blocks

    try:
        found = _blocks(source)
    except Exception:
        found = _blocks(source.replace("par()", "par"))
    assert set(found) == {"a", "par.a"} and "9, 9, 9" in found["a"][0].text and "5, 5, 5" in found["par.a"][0].text


def test_the_limit_fits_hundreds_of_pieces():
    assert syntax.MAX_SOURCE >= 300_000 and syntax.MAX_LINES >= 10_000
