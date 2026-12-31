"""Un conjunto con fallos conserva lo que sale: se crean las piezas válidas, se cuentan todos los errores juntos y nada bueno se pierde."""

from __future__ import annotations

import pytest

from agent3d.core.errors import A3DError
from agent3d.plugins.forge import engine, unfinished


def cube(name: str, radius: float = 1, more: str = "") -> str:
    return f'  piece {name} "{name.capitalize()}" {{\n    b = add box [10, 10, 10] mm at [0, 0, 0]\n    r = round {radius} mm edges b.top\n{more}  }}\n'


def row(n: int, bad: set[int], extra: str = "", gap: float = 20) -> str:
    return 'forgedown 1\nassembly "Fila" {\n  material pla\n' + "".join(cube(f"p{i}", 9 if i in bad else 1) for i in range(n)) + "".join(f"  place p{i} at [{i * gap}, 0, 0] mm\n" for i in range(n)) + extra + "}\n"


@pytest.fixture
def run(rt):
    def _run(name, **params):
        res = rt.bus.execute(name, params)
        assert res.ok, res.error
        return res.result
    return _run


def names(rt) -> list[str]:
    return sorted(p.name for p in rt.project.document.parts.values())


def test_ten_pieces_with_two_failures_leave_eight_and_two_errors(rt, run):
    out = run("forge.create", source=row(10, {3, 7}))
    assert names(rt) == ["P0", "P1", "P2", "P4", "P5", "P6", "P8", "P9"] and len(out["parts"]) == 8
    assert next(iter(x for x in out if x in ("incomplete", "failed", "pieces"))) == "incomplete", "la IA lo lee antes que lo demás"
    assert [(x["what"], x["line"]) for x in out["failed"]] == [("la pieza «p3»", 18), ("la pieza «p7»", 34)]
    assert all("radio no cabe" in x["error"] and "4,95" in x["hint"] for x in out["failed"]) and "omitted" not in out
    run("project.undo")
    assert not rt.project.document.parts and "forge" not in rt.project.document.ext


def test_what_waits_for_a_failure_is_told_apart(rt, run):
    out = run("forge.create", source=row(4, {1}, "  joint a = fixed p0 p1\n  joint b = fixed p2 p3\n  must mass < 1 kg\n").replace("place p2 at [40, 0, 0] mm", "place p2 on p1.b.top"))
    assert len(out["failed"]) == 1
    assert {x["what"]: x["because"] for x in out["omitted"]} == {"la pieza «p2»": "la pieza «p1»", "la unión «a»": "la pieza «p1»", "la unión «b»": "la pieza «p1»", "la regla must de la línea 26": "el conjunto entero"}
    assert names(rt) == ["P0", "P3"] and "checks" not in out


def test_a_bad_common_measure_only_takes_what_uses_it():
    r = engine.make(row(3, set(), "").replace("  material pla\n", "  material pla\n  let malo = 5 mm + 3 deg\n").replace("round 1 mm edges b.top", "round malo edges b.top", 1), partial=True)
    assert [p.name for p in r.pieces] == ["p1", "p2"] and [x["line"] for x in r.failed] == [4]
    assert r.omitted == [{"what": "la pieza «p0»", "because": "la medida «malo»"}]


def test_a_step_named_like_a_lost_piece_is_not_that_piece():
    source = row(2, {0}).replace('  piece p1 "P1" {\n    b = add box', '  piece p1 "P1" {\n    p0 = add box').replace("edges b.top\n  }\n  place", "edges p0.top\n  }\n  place")
    assert [p.name for p in engine.make(source, partial=True).pieces] == ["p1"]


def test_two_good_pieces_that_overlap_are_both_kept_and_marked(rt, run):
    out = run("forge.create", source=row(3, set(), gap=8))
    assert len(out["parts"]) == 3 and "failed" not in out and [x["pieces"] for x in out["overlaps"]] == [["p0", "p1"], ["p1", "p2"]]
    assert "se cortan" in out["overlaps"][0]["error"] and out["overlaps"][0]["volume_mm3"] > 100
    assert len(unfinished.pending(rt.project.document)) == 1
    # Quien las separa a mano ya lo ha resuelto
    run("parts.move", parts=[next(k for k, p in rt.project.document.parts.items() if p.name == "P1")], translate=[0, 50, 0])
    assert not unfinished.pending(rt.project.document)


def test_nothing_changes_if_no_piece_works_or_the_text_is_not_understood(rt):
    for source in (row(2, {0, 1}), row(3, {1}).replace("place p0 at", "place p0 at at ]")):
        before = rt.project.revision
        out = rt.bus.execute("forge.create", {"source": source})
        assert not out.ok and out.error["code"] in ("forge_failed", "forge_syntax") and rt.project.revision == before and not rt.project.document.parts
    with pytest.raises(A3DError, match="P1"):
        engine.make(row(2, {0, 1}), partial=True)


def test_a_wrong_name_still_says_which_ones_exist(rt):
    good = row(2, set())
    none = rt.bus.execute("forge.create", {"source": good.replace("material pla", "material crystal")}, actor="agent")
    some = rt.bus.execute("forge.create", {"source": good.replace('"P0" {', '"P0" {\n    material crystal', 1)}, actor="agent")
    assert not none.ok and some.ok
    for known in (none.error["details"]["known"], some.result["known"]):
        assert set(rt.project.document.materials) <= set(known)


def test_editing_never_loses_a_good_piece(rt, run):
    links = "  joint gira = revolute p0.b.right p1.b.left\n  joint fija = fixed p1 p2\n"
    out = run("forge.create", source=row(3, set(), "  joint fija = fixed p1 p2\n  joint otra = fixed p0 p1\n"))
    del links
    doc = lambda: rt.project.document  # noqa: E731
    ids = {p.name: k for k, p in doc().parts.items()}
    shape, joints = doc().parts[ids["P1"]].geometry, dict(doc().joints)
    out = run("forge.edit", part=ids["P0"], edits=[{"old": "round 1 mm", "new": "round 9 mm", "piece": "p1"}, {"old": "round 1 mm", "new": "round 2 mm", "piece": "p2"}])
    assert out["kept_last_shape"] == ["p1"] and out["removed"] == [] and [x["what"] for x in out["failed"]] == ["la pieza «p1»"]
    assert {p.name: k for k, p in doc().parts.items()} == ids and doc().parts[ids["P1"]].geometry == shape and doc().joints.keys() == joints.keys()
    assert unfinished.pending(doc())
    # Se lee, dice por qué está así, y el texto que falla está ahí para arreglarlo
    told = run("forge.read", part=ids["P1"])
    assert "round 9 mm" in told["source"] and "radio no cabe" in told["last_good_shape"] and told["in_sync"] and told["volume_mm3"] > 900 and not told["steps"]
    out = run("forge.edit", part=ids["P1"], edits=[{"old": "round 9 mm", "new": "round 3 mm"}])
    assert "incomplete" not in out and "pending" not in next(iter(doc().ext["forge"]["sets"].values())) and doc().parts[ids["P1"]].geometry != shape
    assert doc().joints.keys() == joints.keys()
    # Quitarla del texto sí la borra
    out = run("forge.edit", part=ids["P0"], source=row(3, set()).replace(cube("p1"), "").replace("  place p1 at [20, 0, 0] mm\n", ""))
    assert out["removed"] == ["p1"] and names(rt) == ["P0", "P2"]


def test_dragging_a_measure_still_refuses_what_breaks_a_piece(rt, run):
    run("forge.create", source=row(3, set()).replace("  material pla\n", "  material pla\n  param radio = 1 mm in 0.5..9\n").replace("round 1 mm edges", "round radio edges", 1))
    pid = next(iter(rt.project.document.parts))
    assert run("forge.glimpse", part=pid, params={"radio": 2})["mesh"]
    out = rt.bus.execute("forge.glimpse", {"part": pid, "params": {"radio": 8}})
    assert not out.ok and "«P0»" in out.error["message"] and "no cabe" in out.error["message"]
    # Con otra pieza ya a medias, las demás medidas se siguen moviendo
    run("forge.edit", part=pid, edits=[{"old": "round 1 mm", "new": "round 9 mm", "piece": "p2"}])
    assert run("forge.glimpse", part=pid, params={"radio": 2})["mesh"]


def test_a_copy_and_a_subassembly_lose_only_what_fails(rt, run):
    source = '''forgedown 1
assembly pinza "Pinza" {
  piece dedo "Dedo" { b = add box [10, 10, 10] mm at [0, 0, 0] }
  piece punta "Punta" {
    b = add box [6, 6, 6] mm at [0, 0, 0]
    r = round 9 mm edges b.top
  }
  place dedo at [0, 0, 0]
  place punta on dedo.b.top
}
assembly "Mano" {
  piece palma "Palma" { b = add box [80, 10, 5] mm at [0, 0, -20] mm }
  use p = pinza
  place palma at [0, 0, 0]
  place p as izq at [-30, 0, 0] mm
  place p as der at [30, 0, 0] mm
  joint a = fixed palma izq.dedo
  joint c = fixed palma der.punta
}
'''
    out = run("forge.create", source=source)
    assert [x["piece"] for x in out["pieces"]] == ["palma", "izq.dedo", "der.dedo"] and [x["name"] for x in out["joints"]] == ["a"]
    assert [x["what"] for x in out["failed"]] == ["la pieza «punta» de «pinza»"] and [x["what"] for x in out["omitted"]] == ["la unión «c»"]


def test_a_wrong_joint_keeps_the_pieces(rt, run):
    out = run("forge.create", source=row(3, set(), "  joint a = fixed p0 p9\n  joint b = fixed p1 p2\n"))
    assert len(out["parts"]) == 3 and [x["name"] for x in out["joints"]] == ["b"] and [x["what"] for x in out["failed"]] == ["la unión «a»"]


def test_exporting_printing_or_simulating_warns_first(rt, run, tmp_path):
    run("forge.create", source=row(3, {1}))
    out = run("export.model")
    assert next(iter(out)) == "incomplete" and "«Fila»" in out["incomplete"] and "la pieza «p1»" in out["incomplete"]
    assert "incomplete" in run("steps.bom")
    job = rt.bus.execute("motion.simulate", {"duration": 0.2}).job
    info = rt.jobs.wait(job.id, 60)
    assert info.status == "done", info.error
    assert "incomplete" in info.result
    run("forge.edit", part=next(iter(rt.project.document.parts)), edits=[{"old": "round 9 mm", "new": "round 1 mm"}])
    assert "incomplete" not in run("export.model") and names(rt) == ["P0", "P1", "P2"]


def test_a_whole_design_is_the_same_as_before():
    source = row(4, set(), "  joint a = fixed p0 p1\n  must mass < 1 kg\n")
    density = lambda m: 1240.0  # noqa: E731
    a, c = engine.make(source, density=density), engine.make(source, density=density, partial=True)
    assert [(p.name, p.body.volume, p.matrix.tolist()) for p in a.pieces] == [(p.name, p.body.volume, p.matrix.tolist()) for p in c.pieces]
    assert a.checks == c.checks and a.joints == c.joints and not (c.failed or c.omitted or c.clashes or c.lost)


def test_it_survives_saving_and_opening(rt, run, tmp_path):
    run("forge.create", source=row(3, {1}))
    path = str(rt.home / "projects" / "medias.a3d") if hasattr(rt, "home") else str(tmp_path / "medias.a3d")
    run("project.save", path=path)
    run("project.open", path=path)
    assert [x["failed"][0]["what"] for x in unfinished.pending(rt.project.document).values()] == ["la pieza «p1»"]
