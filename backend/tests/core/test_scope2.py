"""Mallas sin B-Rep, versiones y cables dentro del .a3d."""

import json
import zipfile

import numpy as np
import pytest

from agent3d.core.errors import A3DError
from agent3d.core.geometry import MeshData
from agent3d.core.models import Anchor, Cable, CablePoint, Face, Part, Purchase, Step
from agent3d.core.project import Project, Version, clone_document


def cube(size=10.0, at=100.0):
    p = np.array([[x, y, z] for x in (0, 1) for y in (0, 1) for z in (0, 1)], np.float32) * size + at
    t = [[0, 1, 3], [0, 3, 2], [4, 6, 7], [4, 7, 5], [0, 4, 5], [0, 5, 1], [2, 3, 7], [2, 7, 6], [0, 2, 6], [0, 6, 4], [1, 5, 7], [1, 7, 3]]
    mesh = MeshData(p, np.zeros_like(p), np.array(t, np.uint32).ravel(), np.zeros((0, 6), np.float32), [("f_all", 0, 36)])
    return mesh, [Face(id="f_all", kind="other", area=6 * size**2, center=(at, at, at))]


def test_mesh_geometry_survives_saving(tmp_path):
    project = Project()
    mesh, faces = cube()
    g = project.geometry.add_mesh(mesh, "cubo", faces=faces, issues=["sin unidades"])
    assert g.volume == pytest.approx(1000) and g.center_of_mass == pytest.approx((105, 105, 105))
    with pytest.raises(A3DError) as e:
        project.geometry.shape(g.id)
    assert e.value.code == "brep_missing"
    doc = clone_document(project.document)
    doc.geometries[g.id] = g
    doc.parts["p_1"] = Part(id="p_1", name="cubo", geometry=g.id)
    project.commit("x", doc)
    project.save(tmp_path / "m.a3d")
    again = Project.load(tmp_path / "m.a3d")
    assert again.document.geometries[g.id] == g
    assert np.array_equal(again.geometry.mesh(g.id, "fine").indices, mesh.indices)


def test_open_mesh_has_no_volume():
    mesh, faces = cube()
    g = Project().geometry.add_mesh(mesh, faces=faces, closed=False)
    assert g.volume == 0 and g.solids == 0 and not g.closed


def test_versions_keep_geometry_no_longer_used(prensa, tmp_path):
    project = prensa.project
    project.versions["v_1"] = Version(id="v_1", name="antes", created="2026-01-01T00:00:00Z", document=project.document)
    project.touch()
    assert project.dirty
    gid = project.document.parts["p_base"].geometry
    doc = clone_document(project.document)
    doc.parts, doc.joints, doc.steps, doc.annotations, doc.geometries = {}, {}, [], {}, {}
    project.commit("vaciar", doc)
    path = tmp_path / "v.a3d"
    project.save(path)
    assert not project.dirty
    again = Project.load(path)
    assert not again.document.parts and "p_base" in again.versions["v_1"].document.parts
    assert again.geometry.mesh(gid).indices.size and gid in again.versions["v_1"].document.geometries
    # Una versión manipulada se deja fuera entera y se dice; el diseño se abre.
    bad = tmp_path / "bad.a3d"
    with zipfile.ZipFile(path) as a, zipfile.ZipFile(bad, "w") as b:
        for n in a.namelist():
            raw = a.read(n)
            if n == "versiones/v_1.json":
                raw = json.dumps({**json.loads(raw), "geometries": ["g_nada"]}).encode()
            b.writestr(n, raw)
    spoiled = Project.load(bad)
    assert not spoiled.versions and spoiled.damaged == ["versiones/v_1.json"] and spoiled.dirty


def test_cables_are_undoable_and_steps_need_them():
    project = Project()
    doc = clone_document(project.document)
    ends = [CablePoint(anchor=Anchor(point=(0, 0, 0))), CablePoint(anchor=Anchor(point=(0, 0, 90)))]
    doc.cables["c_1"] = Cable(id="c_1", name="Aire", kind="hose", diameter=6, min_bend_radius=20, points=ends)
    assert set(project.commit("cable", doc)["cables"]["set"]) == {"c_1"}
    project.undo()
    assert not project.document.cables
    broken = clone_document(project.document)
    broken.steps = [Step(id="s_1", title="Tender", parts=[], cables=["c_1"])]
    with pytest.raises(A3DError, match="cables"):
        project.commit("paso", broken)


@pytest.mark.parametrize("url", ["javascript:alert(1)", "file:///c:/x", "data:text/html,x"])
def test_purchase_links_are_web_only(url):
    with pytest.raises(ValueError):
        Purchase(url=url)
