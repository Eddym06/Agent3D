"""Materiales a los que les falta un dato, frágiles o muy elásticos: cada cálculo lo dice, y ninguno se cae.

La malla se hace aquí, a mano, así que estas pruebas no necesitan Gmsh ni CalculiX: lo lineal lo resuelve Agent3D."""

from __future__ import annotations

from itertools import permutations, product
from pathlib import Path

import numpy as np
import pytest
from build123d import Box, Pos

from agent3d.core.materials import CATALOG, CLOTH, ELASTOMERS
from agent3d.plugins.fea import joined, mesh, run, thermal, tools

SIDE, LONG = 10.0, 40.0  # Barra de 10 × 10 × 40 mm


def bar(geo, cells=(2, 2, 6)) -> mesh.TetMesh:
    """Una caja en tetraedros de 10 nodos: cada cubo se parte en seis."""
    low, high = np.array(geo.bbox_min), np.array(geo.bbox_max)
    axes = [np.linspace(a, b, n + 1) for a, b, n in zip(low, high, cells, strict=True)]
    corner = np.array(list(product(*axes)))
    at = lambda c: (c[0] * (cells[1] + 1) + c[1]) * (cells[2] + 1) + c[2]  # noqa: E731
    tets = []
    for cell in product(*map(range, cells)):
        for order in permutations(range(3)):
            way = [np.array(cell)]
            for axis in order:
                way.append(way[-1] + np.eye(3, dtype=int)[axis])
            t = [at(c) for c in way]
            a, b, c, d = corner[t]
            tets.append(t if np.dot(np.cross(b - a, c - a), d - a) > 0 else [t[1], t[0], *t[2:]])
    tets = np.array(tets)
    edges = np.sort(tets[:, mesh._EDGES].reshape(-1, 2), axis=1)
    pairs, where = np.unique(edges, axis=0, return_inverse=True)
    nodes = np.vstack([corner, corner[pairs].mean(axis=1)])
    ten = np.hstack([tets, len(corner) + where.reshape(-1, 6)])
    mid = {tuple(p): len(corner) + k for k, p in enumerate(pairs.tolist())}
    tris, face = [], []
    for t in tets:
        for three, inside in ((t[[0, 1, 2]], t[3]), (t[[0, 1, 3]], t[2]), (t[[0, 2, 3]], t[1]), (t[[1, 2, 3]], t[0])):
            p = corner[three]
            on = next((k for k, f in enumerate(geo.faces) if np.allclose((p - f.center) @ np.array(f.normal), 0, atol=1e-6)), None)
            if on is None:
                continue
            if np.dot(np.cross(p[1] - p[0], p[2] - p[0]), corner[inside] - p[0]) > 0:
                three = three[[0, 2, 1]]
            i, j, k = map(int, three)
            tris.append([i, j, k, *(mid[tuple(sorted(e))] for e in ((i, j), (j, k), (k, i)))])
            face.append(on)
    return mesh.TetMesh(nodes, ten, np.array(tris), np.array(face), float(SIDE / cells[0]))


@pytest.fixture
def by_hand(monkeypatch):
    """Sin programas de fuera. Si algo los necesita de verdad, falla al intentar abrirlos."""
    none = tools.Tool(Path("no-existe"), "0", "env")
    for where in (tools, run.tools, thermal.tools, joined.tools):
        monkeypatch.setattr(where, "require", lambda home: (none, none))
    for where in (run, thermal):
        monkeypatch.setattr(where, "_mesh", lambda gmsh, ctx, geo, *a, **k: bar(geo))


@pytest.fixture
def pulled(rt, run, add, face):
    """Una barra sujeta por abajo de la que se tira con 1000 N: 10 MPa en toda su sección."""
    def _pulled(material):
        geo = add(Box(SIDE, SIDE, LONG), material=material, name="Barra")
        study = run("fea.create_study", part="p_pieza")["id"]
        run("fea.set_fixture", faces=[face(geo, 2, -1)], kind="slide")
        for axis in (0, 1):
            run("fea.set_fixture", faces=[face(geo, axis, -1)], kind="slide")
        run("fea.set_load", faces=[face(geo, 2, 1)], kind="force", value=1000.0, direction="z")
        return study
    return _pulled


def lacking(rt, base="steel", **fields):
    """Un material del proyecto al que le faltan esos datos."""
    def put(doc):
        doc.materials["raro"] = CATALOG[base].model_copy(update={"id": "raro", "name": "Material raro", **fields})
    rt.edit("Material", put)


def solve(rt, command="fea.solve", **params):
    info = rt.jobs.wait(rt.bus.execute(command, params).job.id, 120)
    assert info.status == "done" or info.error["code"] != "internal", info.error
    return info


@pytest.mark.parametrize("material", ["glass", "acrylic"])
def test_a_brittle_material_is_compared_with_its_breaking_point(rt, by_hand, pulled, material):
    pulled(material)
    out = solve(rt).result
    m = CATALOG[material]
    assert out["max_von_mises"]["value"] == pytest.approx(10, rel=1e-3), "1000 N entre 100 mm²"
    assert out["max_displacement"]["value"] == pytest.approx(10 / m.young * LONG, rel=0.2), "tensión entre módulo por largo; de lado también encoge"
    assert out["strength"]["basis"] == "ultimate" and out["factor"] == pytest.approx(m.ultimate_strength / 10, rel=1e-2)
    assert any("se rompe sin avisar" in w for w in out["warnings"])


def test_no_strength_means_no_factor_but_the_stress_is_still_given(rt, by_hand, pulled):
    lacking(rt, yield_strength=None, ultimate_strength=None)
    pulled("raro")
    out = solve(rt).result
    assert out["factor"] is None and out["max_von_mises"]["value"] == pytest.approx(10, rel=1e-3)
    assert any("no se puede dar un factor" in w for w in out["warnings"])


@pytest.mark.parametrize("gap", [{"young": None}, {"poisson": None}])
def test_no_stiffness_is_refused_by_name(rt, by_hand, pulled, gap):
    lacking(rt, **gap)
    study = pulled("raro")
    for command in ("fea.solve", "fea.buckling", "fea.modes"):
        error = solve(rt, command, study=study).error
        assert error["code"] == "material_incomplete" and "Material raro" in error["message"] and error["hint"], command


@pytest.mark.parametrize("material", CLOTH)
def test_cloth_is_refused_with_its_reason(rt, by_hand, pulled, material):
    study = pulled(material)
    for command in ("fea.solve", "fea.buckling", "fea.modes"):
        error = solve(rt, command, study=study).error
        assert error["code"] == "material_incomplete" and CATALOG[material].name in error["message"] and "ceden distinto en cada dirección" in error["hint"], command


def test_silicone_opens_as_hyperelastic_and_never_gives_a_factor(rt, run, by_hand, pulled):
    assert "silicone" in ELASTOMERS
    study = pulled("silicone")
    assert run("fea.list_studies")["studies"][0]["model"] == "hyperelastic"
    assert solve(rt, "fea.buckling", study=study).error["code"] == "material_unsupported"
    run("fea.update_study", study=study, model="linear")  # Lo pide alguien a propósito
    out = solve(rt).result
    assert out["factor"] is None and out["strength"]["basis"] is None and any("muy elástico" in a for a in out["assumptions"])
    run("fea.update_study", study=study, model="plastic")
    assert solve(rt).error["code"] == "material_incomplete"


def test_heat_asks_for_what_it_does_not_know(rt, by_hand, add, face):
    geo = add(Box(SIDE, SIDE, LONG), material="glass", name="Barra")
    heat = [{"faces": [face(geo, 2, -1)], "temperature": 20.0}, {"faces": [face(geo, 2, 1)], "temperature": 60.0}]
    lacking(rt)  # «Material raro» no está en ninguna tabla térmica
    rt.edit("Cambiar", lambda doc: setattr(doc.parts["p_pieza"], "material", "raro"))
    error = solve(rt, "fea.thermal", part="p_pieza", heat=heat).error
    assert error["code"] == "thermal_properties_missing" and "conductividad" in error["message"]


def test_a_soft_part_against_another_is_calculated_as_linear_and_says_so(rt, run, by_hand, add, face):
    base, pad = add(Box(SIDE, SIDE, LONG), pid="p_base", name="Base"), add(Pos(0, 0, LONG) * Box(SIDE, SIDE, LONG), pid="p_junta", material="silicone", name="Junta")
    study = run("fea.create_study", part="p_junta", joined=["p_base"])
    assert study["model"] == "linear", "varias piezas juntas solo se calculan así"
    run("fea.set_fixture", faces=[f"p_base:{face(base, 2, -1)}"])
    run("fea.set_load", faces=[face(pad, 2, 1)], kind="force", value=1.0, direction="-z")
    lacking(rt, young=None)
    rt.edit("Cambiar", lambda doc: setattr(doc.parts["p_base"], "material", "raro"))
    error = solve(rt).error
    assert error["code"] == "material_incomplete" and "«Base»" in error["message"] and "Junta" not in error["message"]
