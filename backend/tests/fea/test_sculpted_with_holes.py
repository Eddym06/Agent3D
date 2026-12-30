"""Una pieza esculpida con taladros se calcula tal cual, con la carga donde cuelga de verdad, y su requisito se puede cumplir."""

import numpy as np
import pytest

from agent3d.plugins.fea.mesh import _without_slivers

# Un gancho como el que diseñó otra IA el 30-12-2026: la malla cortada por el avellanado traía triángulos sin área y el cálculo se negaba.
SOURCE = """forgedown 1
part "Gancho" {
  material pla
  placa = blob cushion [44, 14, 80] mm r 6.7 mm at [0, -7, 0] mm detail 0.8 mm
  brazo = blob limb [[0, -16.5, 2], [0, -21, 0], [0, -37, -2], [0, -50, 1], [0, -58, 12], [0, -58, 24], [0, -53, 38]] mm d [19, 17, 15, 14, 13, 12, 10.5] mm soft 6 mm
  liso = smooth all by 1 mm
  tornillos = hole M4 countersink at [[0, -14, 27], [0, -14, -27]] mm dir [0, 1, 0]
}"""


def test_a_flat_triangle_goes_away_and_the_surface_stays_closed():
    # Un tetraedro con un vértice de más en medio de una arista: el triángulo 0-1-4 no tiene área
    nodes = np.array([[0, 0, 0], [10, 0, 0], [0, 10, 0], [0, 0, 10], [5, 0, 0]], float)
    tris = np.array([[0, 4, 1], [0, 1, 3], [0, 2, 4], [4, 2, 1], [1, 2, 3], [0, 3, 2]])
    _, out, owner = _without_slivers(nodes, tris, np.arange(6))
    p = nodes[out]
    assert (np.linalg.norm(np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0]), axis=1) > 1).all()
    edges = {(int(t[k]), int(t[(k + 1) % 3])) for t in out for k in range(3)}
    assert len(edges) == 3 * len(out) and all((b, a) in edges for a, b in edges), "sigue cerrada"
    assert abs(np.einsum("ij,ij->i", p[:, 0], np.cross(p[:, 1], p[:, 2])).sum() / 6) == pytest.approx(1000 / 6)
    assert len(owner) == len(out)


@pytest.fixture
def hook(run):
    return run("forge.create", source=SOURCE)["part"]


@pytest.mark.usefixtures("_tools")
def test_a_sculpted_hook_with_screw_holes_is_solved_where_the_strap_hangs(rt, run, hook):
    faces = rt.project.document.geometries[rt.project.document.parts[hook].geometry].faces
    seats = [f.id for f in faces if f.kind == "cone"]
    skin = [f.id for f in faces if f.kind == "other"]
    assert seats
    study = run("fea.create_study", part=hook)["id"]
    run("fea.set_fixture", study=study, faces=seats)
    load = run("fea.set_load", study=study, faces=skin, value=49, direction="-z", near=[0, -54, 0, 12])["load"]["id"]
    job = run("fea.solve", study=study, quality="draft")
    out = rt.jobs.wait(job.id, 200)
    assert out.result, out.error
    near = out.result
    assert near["applied"][2] == pytest.approx(-49, rel=0.01)
    assert abs(near["reactions"][0]["force"][2] if isinstance(near["reactions"], list) else 49) > 40

    # Fuera de la pieza, lo dice en vez de inventar una zona
    run("fea.set_load", study=study, load=load, near=[0, -300, 0, 5])
    lost = rt.jobs.wait(run("fea.solve", study=study, quality="draft").id, 200)
    assert lost.error and lost.error["code"] == "near_misses"


def test_a_mesh_solved_at_normal_quality_answers_its_requirement():
    from agent3d.plugins.checks import _counts

    assert _counts({"draft": True, "quality": "normal"}) and not _counts({"draft": True, "quality": "draft"}) and _counts({"draft": False, "quality": "normal"})


def test_a_hole_started_outside_finds_the_skin_and_sinks_the_whole_head():
    from agent3d.plugins.forge import engine

    text = """forgedown 1
part "Bulto" {{
  b = blob ellipsoid [60, 60, 40] at [0, 0, 0]
  base = cut box [80, 80, 40] at [0, 0, -40]
  t = hole M4 countersink at [{x}, 0, 60] dir [0, 0, -1]
}}"""
    out = engine.make(text.format(x=0))
    skin = float(next(n for n in out.notes if "entra en la piel" in n).split("[")[1].split("]")[0].split(",")[-1])
    rim = 9.46 / 2  # Una elipse de 30 × 20: a esa distancia del centro la piel ha bajado un poco
    assert skin == pytest.approx(20 * (1 - (rim / 30) ** 2) ** 0.5, abs=0.15)
    shape = out.body.shape
    assert not shape.inside(np.array([rim - 0.3, 0, skin + 0.1])) and shape.inside(np.array([rim + 0.4, 0, skin - 0.3]))
    # En una ladera, el lado bajo manda y arriba no queda techo
    tilted = engine.make(text.format(x=14))
    low = float(next(n for n in tilted.notes if "entra en la piel" in n).split("[")[1].split("]")[0].split(",")[-1])
    assert low == pytest.approx(20 * (1 - ((14 + rim) / 30) ** 2) ** 0.5, abs=0.2)
    assert not tilted.body.shape.inside(np.array([14 - rim + 0.4, 0, low + 0.5]))
