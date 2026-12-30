"""El programa que hace Agent3D se simula entero: ni choca ni se come la pieza, y solo deja lo que no alcanza."""

from __future__ import annotations

import pytest
from build123d import Axis, Box, Cylinder, Pos, fillet

from agent3d.core.models import Part, Pose


def _plate():
    b = fillet(Box(110, 70, 16).edges().filter_by(Axis.Z), 8)
    b -= Pos(22, 0, 5) * fillet(Box(50, 40, 10).edges().filter_by(Axis.Z), 4)
    b -= Pos(-15, 0, 0) * Cylinder(11, 40)
    b -= Pos(-15, 0, 6) * Cylinder(15, 5)
    for x, y in ((-45, 25), (-45, -25)):
        b -= Pos(x, y, 0) * Cylinder(2.75, 40)
    b -= Pos(-45, 25, 6) * Cylinder(5, 5)  # Cajera para la cabeza del tornillo
    return b


def _link():
    """Una biela con dos tetones y un alma rebajada."""
    b = fillet(Box(120, 30, 12).edges().filter_by(Axis.Z), 14.5)
    b -= Pos(0, 0, 4) * fillet(Box(56, 18, 8).edges().filter_by(Axis.Z), 5)
    for x in (-45, 45):
        b -= Pos(x, 0, 0) * Cylinder(8, 40)
    return b


@pytest.mark.parametrize(("shape", "material", "left"), [(_plate, "aluminum", 5), (_link, "aluminum", 5), (_link, "pom", 5)])
def test_program_cuts_the_part(rt, run, shape, material, left):
    geo = rt.project.geometry.add(shape(), "Pieza")

    def put(doc):
        doc.geometries[geo.id] = geo
        doc.parts["p"] = Part(id="p", name="Pieza", geometry=geo.id, material=material, pose=Pose(), home=Pose())

    rt.edit("Añadir", put)
    made = run("cnc.mill_program", part="p", side="+z")
    job = rt.jobs.wait(run("cnc.simulate", **made["simulate"]).id, 120)
    assert job.status == "done", job.error
    out = job.result
    assert not out["warnings"], out["warnings"]
    assert out["match"]["gouge_max_mm"] == 0 or out["match"]["gouge_mm3"] < 3, out["match"]
    assert not made["warnings"]
    assert out["match"]["left_mm3"] < left, (out["match"], made["tools"], made["warnings"])
    assert out["tool_changes"] == len(made["tools"]) - 1


def test_what_can_only_be_cut_from_the_side_is_said(rt, run):
    """Una ranura lateral no se ve desde arriba: antes el programa y la simulación lo daban por perfecto."""
    b = Box(80, 50, 15) - Pos(0, -23, 0) * Box(80, 4, 4)
    geo = rt.project.geometry.add(b, "Pieza")

    def put(doc):
        doc.geometries[geo.id] = geo
        doc.parts["p"] = Part(id="p", name="Pieza", geometry=geo.id, material="aluminum", pose=Pose(), home=Pose())

    rt.edit("Añadir", put)
    made = run("cnc.mill_program", part="p", side="+z")
    assert any("de lado" in w for w in made["warnings"])
    job = rt.jobs.wait(run("cnc.simulate", **made["simulate"]).id, 120)
    assert job.result["match"]["unreachable_mm3"] == pytest.approx(1280, rel=0.03)
    assert any(w["code"] == "unreachable" for w in job.result["warnings"])
