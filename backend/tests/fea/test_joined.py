"""Piezas que se tocan: contra fórmulas de manual (placas apiladas, roce, unión atornillada y Hertz)."""

from __future__ import annotations

import math

import numpy as np
import pytest
from build123d import Box, Cylinder, Pos, Sphere

from agent3d.core.models import Pose

pytestmark = pytest.mark.usefixtures("_tools")


def _pair(add, material="steel"):
    low = add(Box(40, 40, 10), pid="p_base", material=material, name="Base")
    up = add(Box(20, 20, 10), pid="p_taco", material=material, name="Taco", pose=Pose(position=(0, 0, 10)))
    return low, up


def test_stacked_plates_share_the_load(run, job, add, face):
    low, up = _pair(add)
    run("fea.create_study", part="p_base", joined=["p_taco"])
    run("fea.set_fixture", faces=[face(low, 2, -1)])
    run("fea.set_load", kind="force", faces=[f"p_taco:{face(up, 2, 1)}"], value=1000, direction="-z")
    r = job("fea.solve", quality="draft")
    pair = r["joined"]["pairs"][0]
    assert pair["normal_n"] == pytest.approx(1000, rel=0.01) and pair["area_mm2"] == pytest.approx(400, rel=0.02) and pair["state"] == "holds"
    assert r["reactions"][0]["force"][2] == pytest.approx(1000, rel=0.01) and r["equilibrium_error_percent"] < 1 and r["joined"]["escapes"] == []
    assert {p["part"] for p in r["parts"]} == {"p_base", "p_taco"} and all(p["factor"] > 1 for p in r["parts"])
    rows = run("fea.list_results")
    assert len({x["batch"] for x in rows}) == 1 and not any(x["stale"] for x in rows)


@pytest.mark.parametrize(("side", "state"), [(100, "holds"), (170, "near"), (260, "slips")])
def test_friction_holds_up_to_its_limit(run, job, add, face, side, state):
    """Con 1000 N de apriete y roce 0,2 aguanta 200 N de lado: ni uno más."""
    low, up = _pair(add)
    study = run("fea.create_study", part="p_base", joined=["p_taco"])["id"]
    run("fea.set_fixture", faces=[face(low, 2, -1)])
    run("fea.set_load", kind="clamp", faces=[face(low, 2, -1), f"p_taco:{face(up, 2, 1)}"], value=1000)
    run("fea.set_load", study=study, kind="force", faces=[f"p_taco:{face(up, 2, 1)}"], value=side, direction="x")
    r = job("fea.solve", quality="draft")
    pair = r["joined"]["pairs"][0]
    assert pair["state"] == state and pair["shear_n"] == pytest.approx(min(side, 200), rel=0.02)
    assert (r["joined"]["escapes"] == ["Taco"]) == (state == "slips") and (r["parts"][0]["factor"] is None) == (state == "slips")


def test_a_bolt_squeezes_two_plates_through_their_holes(rt, run, job, add):
    hole = Cylinder(3.2, 40)
    low = add(Box(40, 40, 8) - hole, pid="p_a", name="Placa A")
    up = add(Box(40, 40, 8) - hole, pid="p_b", name="Placa B", pose=Pose(position=(0, 0, 8)))
    bore = lambda g: next(f.id for f in g.faces if f.kind == "cylinder")  # noqa: E731
    run("fea.create_study", part="p_a", joined=["p_b"])
    side = next(f.id for f in low.faces if f.normal and f.normal[0] < -0.9)
    run("fea.set_fixture", faces=[side])
    run("fea.set_load", kind="clamp", faces=[bore(low), f"p_b:{bore(up)}"], value=2000)
    r = job("fea.solve", quality="draft")
    pair = r["joined"]["pairs"][0]
    # Lo que aprieta el tornillo es lo que aprietan las placas entre sí, y se abren en cuanto uno se aleja del agujero.
    assert pair["normal_n"] == pytest.approx(2000, rel=0.02) and math.pi * 3.2**2 * 2 < pair["area_mm2"] < 1000
    assert np.linalg.norm(r["reactions"][0]["force"]) < 40


def test_the_bolt_turns_with_plates_that_bend(run, job, add):
    """Dos pletinas de plástico solapadas, 1000 N de apriete y 150 N de tiro: el roce lleva los 150 N, no más."""
    shape = Box(60, 20, 6)
    low = add(shape - Pos(20, 0, 0) * Cylinder(2.5, 40), pid="p_a", name="Base", material="petg")
    up = add(shape - Pos(-20, 0, 0) * Cylinder(2.5, 40), pid="p_b", name="Tapa", material="petg", pose=Pose(position=(40, 0, 6)))
    bore = lambda g: next(f.id for f in g.faces if f.kind == "cylinder")  # noqa: E731
    end = lambda g, s: next(f.id for f in g.faces if f.normal and f.normal[0] * s > 0.9)  # noqa: E731
    study = run("fea.create_study", part="p_a", joined=["p_b"], friction=0.2)["id"]
    run("fea.set_fixture", faces=[end(low, -1)])
    run("fea.set_load", study=study, kind="force", faces=[f"p_b:{end(up, 1)}"], value=150, direction="x")
    run("fea.set_load", study=study, kind="clamp", faces=[bore(low), f"p_b:{bore(up)}"], value=1000)
    r = job("fea.solve", quality="draft")
    pair = r["joined"]["pairs"][0]
    assert pair["shear_n"] == pytest.approx(150, rel=0.06) and pair["normal_n"] == pytest.approx(1000, rel=0.03)
    assert pair["state"] == "near" and r["joined"]["escapes"] == [] and r["parts"][0]["factor"]


def test_it_says_when_nothing_touches_and_what_it_cannot_do(rt, run, add, face):
    low, up = _pair(add)
    study = run("fea.create_study", part="p_base", joined=["p_taco"])["id"]
    with pytest.raises(AssertionError, match="clamp_faces"):
        run("fea.set_load", kind="clamp", faces=[face(low, 2, -1)], value=10)
    with pytest.raises(AssertionError):
        run("fea.update_study", study=study, model="plastic")
    run("fea.set_fixture", faces=[face(low, 2, -1)])
    run("fea.set_load", kind="force", faces=[f"p_taco:{face(up, 2, 1)}"], value=10, direction="-z")
    info = rt.jobs.wait(run("fea.buckling").id, 60)
    assert info.error["code"] == "study_joined"


def test_refining_always_gives_the_same_mesh(rt, tmp_path):
    """Al afinar una zona, Gmsh se caía a veces y otras daba una malla distinta: el mismo estudio, dos resultados."""
    from agent3d.core.jobs import JobContext, JobInfo
    from agent3d.plugins.fea import mesh, tools

    gmsh, _ = tools.require(rt.home)
    job = JobContext(rt.jobs, JobInfo(id="job_prueba", command="prueba", title="prueba", status="running", created=0, actor="human"))
    geo, sizes = rt.project.geometry.add(Pos(0, 0, -6) * Cylinder(12, 12), "plano"), set()
    for i in range(8):
        (place := tmp_path / str(i)).mkdir()
        sizes.add(len(mesh.tetrahedralize(gmsh.path, rt.project.geometry, geo, "normal", place, job, size=3, refine=[mesh.Refine(np.array([[0.0, 0, 0]]), 0.5, 2.5)]).nodes))
    assert len(sizes) == 1


def test_a_ball_on_a_plate_presses_like_hertz(rt, tmp_path):
    """Media bola de 10 mm de radio contra un plano, 200 N, módulo 1000 MPa: huella de 6,14 mm², 48,9 MPa en el centro y 0,195 mm de acercamiento."""
    from agent3d.core.jobs import JobContext, JobInfo
    from agent3d.plugins.fea import contact, mesh, tools

    gmsh, ccx = tools.require(rt.home)
    job = JobContext(rt.jobs, JobInfo(id="job_prueba", command="prueba", title="prueba", status="running", created=0, actor="human"))
    zone = [mesh.Refine(np.array([[0.0, 0, 0]]), 0.5, 2.5)]

    def body(name, shape):
        geo, place = rt.project.geometry.add(shape, name), tmp_path / name
        place.mkdir()
        m = mesh.tetrahedralize(gmsh.path, rt.project.geometry, geo, "normal", place, job, size=3, refine=zone)
        m.size = 0.5
        return contact.Body(name, name, m, m.nodes, 1000, 0.3, {}, np.zeros_like(m.nodes), np.zeros_like(m.nodes))

    ball, plate = body("bola", (Pos(0, 0, 10) * Sphere(10)) & (Pos(0, 0, 5) * Box(30, 30, 10))), body("plano", Pos(0, 0, -6) * Cylinder(12, 12))
    plate.constraints = {int(n): np.eye(3) for n in np.flatnonzero(plate.nodes[:, 2] < -12 + 1e-6)}
    top = ball.mesh.tris[(ball.nodes[ball.mesh.tris][:, :, 2] > 10 - 1e-6).all(1)]
    shape, _, _, area = mesh.surface_quadrature(ball.nodes, top)
    ball.forces = mesh.nodal(shape, area[..., None] * np.array([0, 0, -200]) / area.sum(), top, len(ball.nodes))
    found = contact.run(ccx.path, [ball, plate], 0, tmp_path, job)
    touch = found.touches[0]
    assert touch.normal == pytest.approx(200, rel=0.01) and touch.area == pytest.approx(6.14, rel=0.1) and touch.pressure == pytest.approx(48.9, rel=0.2)
    assert np.abs(found.frames[0].displacement).max() == pytest.approx(0.195, rel=0.05)
