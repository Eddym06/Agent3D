"""Insertos metálicos, llaves que sujetan por detrás, y el orden en que se pone cada cosa."""

from __future__ import annotations

import pytest

CODE = '''forgedown 1
assembly "Caja con insertos" {
  material pla
  piece base "Base" {
    c = add box [40, 30, 12] mm at [0, 0, 0] mm
    a = hole M3 insert at [[-14, 0], [14, 0]] mm on c.top
    l = hole M3 insert at [0, 0] mm on c.front
  }
  piece tapa "Tapa" { c = add box [40, 30, 3] mm at [0, 0, 12] mm
    p = hole M3 at [[-14, 0], [14, 0]] mm on c.top }
  piece ia "Inserto M3" { t = add insert M3 at [-14, 0, 12] mm }
  piece ib "Inserto M3" { t = add insert M3 at [14, 0, 12] mm }
  piece il "Inserto M3" { t = add insert M3 at [0, -15, 6] mm dir [0, -1, 0] }
  piece ta "Tornillo M3x8" { t = add screw M3 length 8 mm at [-14, 0, 15] mm }
  piece tb "Tornillo M3x8" { t = add screw M3 length 8 mm at [14, 0, 15] mm }
  place base at [0, 0, 0] mm
  place tapa at [0, 0, 0] mm
  place ia at [0, 0, 0] mm
  place ib at [0, 0, 0] mm
  place il at [0, 0, 0] mm
  place ta at [0, 0, 0] mm
  place tb at [0, 0, 0] mm
}'''
BOLTED = '''forgedown 1
assembly "Con tuerca" {
  material pla
  piece base "Base" { c = add box [30, 30, 5] mm at [0, 0, 0] mm
    p = hole M4 on c.top }
  piece tapa "Tapa" { c = add box [30, 30, 5] mm at [0, 0, 5] mm
    p = hole M4 on c.top }
  piece t "Tornillo M4x16" { t = add screw M4 length 16 mm at [0, 0, 10] mm }
  piece n "Tuerca M4" { t = add nut M4 at [0, 0, -3.2] mm }
  place base at [0, 0, 0] mm
  place tapa at [0, 0, 0] mm
  place t at [0, 0, 0] mm
  place n at [0, 0, 0] mm
}'''


def names(doc, step):
    return [doc.parts[p].name for p in step.parts]


def test_inserts_go_in_before_what_covers_them(rt, run):
    run("forge.create", source=CODE)
    doc = rt.project.document
    inserts = [p for p in doc.parts.values() if p.name.startswith("Inserto")]
    assert len(inserts) == 3 and {p.supply for p in inserts} == {"buy"} and {p.material for p in inserts} == {"brass"}
    assert rt.jobs.wait(run("steps.propose").id, 60).result["stuck"] == []
    doc = rt.project.document
    order = [n for s in doc.steps for n in names(doc, s)]
    assert max(i for i, n in enumerate(order) if n.startswith("Inserto")) < order.index("Tapa") < order.index("Tornillo M3x8"), order
    put = [s for s in doc.steps if names(doc, s)[0].startswith("Inserto")]
    assert sorted(len(s.parts) for s in put) == [1, 2], "los dos de arriba van juntos y el de lado aparte"
    assert all(s.action == "press" and "insertos" in s.tool and not s.turns for s in put)
    side = next(s for s in put if len(s.parts) == 1)
    assert side.path[0].position[1] < -30 and abs(side.path[0].position[2]) < 1, "entra recto por su lado"
    checked = rt.jobs.wait(run("steps.verify").id, 60)
    assert checked.status == "done" and not any(s.warnings for s in rt.project.document.steps), checked.result


def test_a_free_nut_is_held_with_its_wrench(rt, run):
    run("forge.create", source=BOLTED)
    ids = {p.name: p.id for p in rt.project.document.parts.values()}
    run("steps.create", title="Bases", parts=[ids["Base"], ids["Tapa"]])
    run("steps.create", title="Tuerca", parts=[ids["Tuerca M4"]], path=[{"position": [0, 0, -40]}, {}])
    s = run("steps.create", title="Tornillo", parts=[ids["Tornillo M4x16"]], action="screw", turns=6, axis=[0, 0, 1], path=[{"position": [0, 0, 40]}, {}])
    held = run("gestures.plan", step=s["step"], tool="hex_key")["targets"][ids["Tornillo M4x16"]]["hold"]
    assert held["tool"] == "combination_wrench" and held["part"] == ids["Tuerca M4"] and held["metric"] == "4" and held["axis"][2] == pytest.approx(-1)
    assert -3.3 < held["point"][2] < 0, "la boca abraza la tuerca"


def test_a_nut_in_its_pocket_needs_no_wrench(rt, run):
    run("forge.create", source=BOLTED.replace("p = hole M4 on c.top }\n  piece tapa", "p = hole M4 nut on c.bottom }\n  piece tapa", 1).replace("[0, 0, -3.2] mm", "[0, 0, 0.1] mm"))
    ids = {p.name: p.id for p in rt.project.document.parts.values()}
    run("steps.create", title="Bases", parts=[ids["Base"], ids["Tapa"], ids["Tuerca M4"]])
    s = run("steps.create", title="Tornillo", parts=[ids["Tornillo M4x16"]], action="screw", turns=6, axis=[0, 0, 1], path=[{"position": [0, 0, 40]}, {}])
    assert "hold" not in run("gestures.plan", step=s["step"], tool="hex_key")["targets"][ids["Tornillo M4x16"]]
