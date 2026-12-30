"""Aligerar: dónde caben los agujeros, contra cuentas a mano, y una placa de verdad que pesa menos y sigue cumpliendo."""

from __future__ import annotations

import math

import numpy as np
import pytest
from test_fixing import fix  # noqa: F401

from agent3d.plugins.fea import tools
from agent3d.plugins.forge import engine, lighten


def settled(rt, job, seconds):
    info = rt.jobs.wait(job.id, seconds)
    assert info.status == "done", info.error or info
    return info.result


def walls_of(rt, body: str, blocked=()):
    shape = engine.make(f'forgedown 1\npart "P" {{\n{body}\n}}').body.shape
    geo = rt.project.geometry.add(shape, "P")
    return geo, lighten.walls(geo, rt.project.geometry.mesh(geo.id, "fine"), set(blocked))


def test_holes_keep_their_ribs(rt):
    _, found = walls_of(rt, "b = add box [100, 60, 5] mm at [0, 0, 0]\nh = cut cylinder d 20 mm h 9 mm at [0, 0, -2] mm")
    w = found[0]
    assert w.thick == pytest.approx(5) and abs(w.n[2]) == pytest.approx(1)
    spots = lighten.grid(w, 12, 4)
    assert len(spots) >= 8
    apart = np.linalg.norm(spots[:, None] - spots[None], axis=2) + np.eye(len(spots)) * 99
    assert apart.min() >= 16 - 1e-6, "entre dos agujeros quedan 4 mm"
    assert np.linalg.norm(spots @ [[1, 0], [0, 1]], axis=1).min() >= 10 + 4 + 6 - 0.02, "y otros 4 hasta el agujero que ya había"
    assert len(lighten.grid(w, 60, 4)) == 0


def test_a_hidden_passage_and_a_loaded_face_are_respected(rt):
    geo, found = walls_of(rt, "b = add box [100, 60, 20] mm at [0, 0, 0]\nt = cut cylinder d 8 mm h 120 mm at [-60, 0, 10] mm dir x")
    flat = next(w for w in found if abs(w.n[2]) > 0.9)
    for s in lighten.grid(flat, 10, 4):
        y = abs((flat.u * s[0] + flat.v * s[1])[1])
        assert y >= 4 + 4 + 5 - 0.05, "no corta el conducto de lado que va por dentro"
    top = next(f.id for f in geo.faces if f.normal and f.normal[2] > 0.99)
    loaded = [w for w in lighten.walls(geo, rt.project.geometry.mesh(geo.id, "fine"), {top}) if abs(w.n[2]) > 0.9]
    for w in loaded:  # La cara con carga queda entera: como mucho, un hueco ciego por la otra
        low, tall = w.span(0)
        assert w.closed == round(w.n[2]) and (low + tall if w.closed > 0 else -low) <= 20 - w.skin + 1e-9
    both = {top, next(f.id for f in geo.faces if f.normal and f.normal[2] < -0.99)}
    assert not any(abs(w.n[2]) > 0.9 for w in lighten.walls(geo, rt.project.geometry.mesh(geo.id, "fine"), both))


def test_the_new_lines_give_exactly_the_planned_volume(rt):
    text = 'forgedown 1\npart "P" {\n  material petg\n  b = add box [5 mm, 60 mm, 80 mm] at [0, 0, 0]  // de pie\n  must mass < 90 g\n}'
    geo, found = walls_of(rt, "b = add box [5 mm, 60 mm, 80 mm] at [0, 0, 0]")
    nodes = np.array([(x, y, z) for x in (-2.5, 2.5) for y in range(-30, 31, 3) for z in range(0, 81, 4)], float)
    cuts = next(p for p in lighten.plans(found[:1], 4, nodes, nodes[:, 2]) if len(p) > 3)
    heights = [found[0].u[2] * c.spot[0] + found[0].v[2] * c.spot[1] for c in cuts]
    assert heights[0] < heights[-1], "primero, los que menos trabajan"
    new = lighten.insert(text, None, lighten.lines(found, cuts, {"b"}))
    r = engine.make(new, density=lambda _: 1270)
    assert r.body.volume == pytest.approx(geo.volume - sum(math.pi * c.d**2 / 4 * 5 for c in cuts), rel=1e-6)
    assert new.index("aligerado") < new.index("must") and "// de pie" in new


PLATE = """forgedown 1
part "Placa" {
  material petg
  param espesor = 8 mm in 4..10 "Espesor"
  param largo = 120 mm in 80..140 "Largo"
  b = add box [largo, 60 mm, espesor] at [0, 0, 0]
}"""


@pytest.fixture
def plate(rt, run):
    if not all(tools.find(rt.home, n) for n in ("gmsh", "ccx")):
        pytest.skip("Faltan Gmsh o CalculiX")

    def _plate(factor):
        pid = run("forge.create", source=PLATE)["part"]
        ends = {f.id: f.center[0] for f in rt.project.document.geometries[rt.project.document.parts[pid].geometry].faces if abs(f.center[0]) > 59}
        study = run("fea.create_study", part=pid)["id"]
        run("fea.set_fixture", study=study, faces=[min(ends, key=ends.get)])
        run("fea.set_load", study=study, kind="force", faces=[max(ends, key=ends.get)], value=40, direction="-z")
        run("checks.add", rule={"kind": "strength", "study": study, "min_factor": factor})
        return pid, study

    return _plate


def test_a_plate_loses_weight_and_still_holds(rt, run, plate):
    pid, study = plate(2.5)
    before, start = rt.project.revision, rt.project.document.geometries[rt.project.document.parts[pid].geometry].volume
    info = rt.jobs.wait(run("forge.lighten", minutes=3).id, 200)
    assert info.status == "done", info.error
    out = info.result
    assert out["status"] == "lighter" and out["applied"], out
    now = rt.project.document.geometries[rt.project.document.parts[pid].geometry].volume
    assert out["style"] == "organic" and "smooth" in run("forge.read", part=pid)["source"]
    assert out["saved_percent"] > 30 and now == pytest.approx(start * (1 - out["saved_percent"] / 100), rel=0.01)
    assert rt.project.revision == before + 1 and "largo" not in out["params"], "la longitud no es un grosor: no se toca"
    done = settled(rt, run("fea.solve", study=study), 100)  # Otra vez, aquí y con la malla buena
    assert done["factor"] >= 2.5
    run("project.undo")
    assert "aligerado" not in run("forge.read", part=pid)["source"]


def test_a_tall_thin_wall_keeps_enough_material_not_to_buckle(rt, run):
    """La resistencia sola dejaría quitar mucho más: aquí manda el pandeo."""
    if not all(tools.find(rt.home, n) for n in ("gmsh", "ccx")):
        pytest.skip("Faltan Gmsh o CalculiX")
    pid = run("forge.create", source='forgedown 1\npart "Pilar" {\n  material petg\n  b = add box [40 mm, 3 mm, 120 mm] at [0, 0, 0]\n}')["part"]
    ends = {f.id: f.center[2] for f in rt.project.document.geometries[rt.project.document.parts[pid].geometry].faces if f.normal and abs(f.normal[2]) > 0.9}
    study = run("fea.create_study", part=pid)["id"]
    run("fea.set_fixture", study=study, faces=[min(ends, key=ends.get)])
    run("fea.set_load", study=study, kind="force", faces=[max(ends, key=ends.get)], value=75, direction="-z")
    run("checks.add", rule={"kind": "strength", "study": study, "min_factor": 2})
    out = settled(rt, run("forge.lighten", minutes=3, style="round"), 200)
    assert out["status"] == "lighter", out
    assert float(out["checks"][0]["after"].split()[1].strip(",").replace(",", ".")) > 4, "por resistencia sobraba más del doble"
    assert 2 <= out["buckling"]["factor"] < 5
    assert settled(rt, run("fea.buckling", study=study), 100)["load_factor"] >= 2


def test_it_needs_to_know_what_it_must_hold(rt, run):
    run("forge.create", source=PLATE)
    out = settled(rt, run("forge.lighten", minutes=1), 100)
    assert out["status"] == "no_strength" and not out["applied"]


def test_when_buckling_cannot_be_computed_it_is_said_and_the_rest_goes_on():
    from types import SimpleNamespace

    from agent3d.core.errors import A3DError

    def ask(name, **_):
        raise A3DError("material_unsupported", "La goma no tiene cuenta de pandeo.", status=422)

    lab = SimpleNamespace(rules={"k": {"rule": {"study": "s", "min_factor": 2}}}, names={"k": "Aguanta"}, tick=lambda _: None, ask=ask)
    bends = lighten.Bends(lab, ["k"])
    assert bends.holds({}) and bends.last is None and "goma" in bends.blind
    lab.ask = lambda name, quality, **_: {"load_factor": {"draft": 3.0, "normal": 1.9}[quality]}
    assert not bends.holds({}) and bends.failed, "va justo: manda la malla buena"
    lab.ask = lambda name, quality, **_: {"load_factor": None if quality == "draft" else 0}
    assert bends.holds({}) and bends.last is None, "a tracción no pandea"
