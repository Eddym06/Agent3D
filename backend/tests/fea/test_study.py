"""Definir estudios, y todo lo que no necesita Gmsh ni CalculiX."""

from __future__ import annotations

import io
import tarfile

import numpy as np
import pytest
from build123d import Box, Cylinder, Pos

from agent3d.core.errors import A3DError
from agent3d.core.geometry import MeshData
from agent3d.core.models import Pose
from agent3d.plugins.fea import mesh, results, solver, tools


@pytest.fixture
def fail(rt):
    def _fail(name, **params):
        res = rt.bus.execute(name, params)
        if res.job:
            info = rt.jobs.wait(res.job.id, 60)
            assert info.status == "failed", info
            return info.error
        assert not res.ok, res.result
        return res.error

    return _fail


def test_study_goes_through_undo_and_file(rt, run, add, face, tmp_path):
    geo = add(Box(100, 10, 10))
    out = run("fea.create_study", part="p_pieza")
    assert out["model"] == "linear" and out["missing"] == ["Falta sujetar la pieza.", "Falta una carga."]
    run("fea.set_fixture", faces=[face(geo, 0, -1)])
    done = run("fea.set_load", faces=[face(geo, 0, 1)], value=50, direction="-z")
    assert done["missing"] == [] and done["load"]["world_direction"] == [0, 0, -1] and done["load"]["unit"] == "N"
    run("project.undo")
    assert run("fea.list_studies")["studies"][0]["loads"] == []
    run("project.redo")
    file = tmp_path / "home" / "proyectos" / "a.a3d"
    run("project.save", path=str(file))
    run("project.open", path=str(file))
    study = run("fea.list_studies")["studies"][0]
    assert study["loads"][0]["value"] == 50 and study["fixtures"][0]["kind"] == "fixed" and study["missing"] == []


def test_directions_follow_the_part(rt, run, add, face):
    """La dirección se da en el mundo y se guarda en la pieza: si la pieza gira, la carga gira con ella."""
    turned = Pose(quat=(0, 0, 2**-0.5, 2**-0.5))  # 90° alrededor de Z: la X de la pieza apunta a la Y del mundo
    geo = add(Box(100, 10, 10), pose=turned)
    run("fea.create_study", part="p_pieza")
    end = face(geo, 0, 1)
    push = run("fea.set_load", faces=[end], value=10)["load"]
    assert push["way"] == "push" and push["world_direction"] == pytest.approx([0, -1, 0], abs=1e-6) and push["direction"] == pytest.approx([-1, 0, 0], abs=1e-6)
    pulled = run("fea.set_load", load=push["id"], value=-10)["load"]
    assert pulled["way"] == "pull" and pulled["value"] == 10 and pulled["world_direction"] == pytest.approx([0, 1, 0], abs=1e-6)
    x = run("fea.set_load", load=push["id"], direction="x")["load"]
    assert x["direction"] == pytest.approx([0, -1, 0], abs=1e-6)
    twist = run("fea.set_load", kind="moment", faces=[end], value=2, direction=[0, 2, 0])["load"]
    assert twist["unit"] == "N*m" and twist["direction"] == pytest.approx([1, 0, 0], abs=1e-6)
    pressure = run("fea.set_load", load=twist["id"], kind="pressure", value=0.5)["load"]
    assert pressure["world_direction"] is None and pressure["unit"] == "MPa"


def test_errors_say_what_to_do(rt, run, add, face, fail):
    assert fail("fea.solve")["code"] == "no_study"
    geo = add(Box(20, 20, 20) + Pos(40, 0, 0) * Box(5, 5, 5), pid="p_dos")
    assert geo.solids == 2 and fail("fea.create_study", part="p_dos")["code"] == "not_one_solid"
    tube = add(Cylinder(10, 20) - Cylinder(5, 20))
    run("fea.create_study", part="p_pieza")
    assert fail("fea.solve")["code"] == "study_incomplete"
    assert fail("fea.set_fixture")["code"] == "no_faces"
    assert fail("fea.set_fixture", faces=["f_nada"])["code"] == "face_not_found"
    bore = next(f.id for f in tube.faces if f.kind == "cylinder")
    assert fail("fea.set_load", faces=[bore], value=5)["code"] == "no_normal"
    assert fail("fea.set_load", faces=[face(tube, 2, 1)], value=0)["code"] == "params_invalid"
    assert fail("fea.remove_condition", ids=["fx_nada"])["code"] == "condition_not_found"
    assert fail("fea.get_result")["code"] == "result_not_found"
    run("fea.delete_study", study=run("fea.list_studies")["active"])
    assert run("fea.list_studies") == {"active": None, "studies": []}


def test_mesh_parts_explain_what_can_be_done(rt, run, add, fail):
    """Una pieza de STL no tiene superficies exactas: se dice qué se puede hacer con ella y qué no."""
    add(Box(20, 20, 20))
    store = rt.project.geometry
    solid = store.mesh(rt.project.document.parts["p_pieza"].geometry)
    geo = store.add_mesh(MeshData(solid.positions, solid.normals, solid.indices, solid.edges, []), "stl", faces=[])
    rt.edit("Cambiar", lambda doc: (doc.geometries.update({geo.id: geo}), setattr(doc.parts["p_pieza"], "geometry", geo.id)))
    error = fail("fea.create_study", part="p_pieza")
    assert error["code"] == "brep_missing" and "STEP" in error["hint"] and "laminarla" in error["hint"]


def test_solver_needs_permission_and_tools(rt, run, add, face, fail, monkeypatch):
    geo = add(Box(20, 20, 20))
    run("fea.create_study", part="p_pieza")
    run("fea.set_fixture", faces=[face(geo, 2, -1)])
    run("fea.set_load", faces=[face(geo, 2, 1)], value=5)
    monkeypatch.setattr(tools, "find", lambda home, name: None)
    assert fail("fea.solve")["code"] == "fea_tools_missing"
    status = run("fea.tools")
    assert not status["available"]
    if status["download"]:
        assert 40e6 < status["download"]["bytes"] < 90e6 and status["download"]["licenses"]["gmsh"].startswith("GPL")
    res = rt.bus.execute("fea.install_tools", {}, actor="agent")
    assert res.error["code"] == "confirmation_required" and "MB" in res.error["message"]


def test_part_change_leaves_lost_faces(rt, run, add, face, fail):
    geo = add(Box(20, 20, 20))
    run("fea.create_study", part="p_pieza")
    run("fea.set_fixture", faces=[face(geo, 2, -1)])
    run("fea.set_load", faces=[face(geo, 2, 1)], value=5)
    add(Box(20, 20, 30))
    study = run("fea.list_studies")["studies"][0]
    assert len(study["lost_faces"]) == 2 and "ya no existen" in study["missing"][0]


# --- Herramientas -----------------------------------------------------------------------------


@pytest.mark.parametrize("key", ["win-64", "linux-64"])
def test_lock_is_complete_and_harmless(key):
    spec = tools.LOCK["platforms"][key]
    every = spec["zstd"] + spec["packages"]
    assert len({p["file"] for p in every}) == len(every)
    names = [tools.target_of(m, key == "win-64") for p in spec["packages"] for m in [*p["keep"], *p.get("links", {})]]
    assert len(names) == len({n.lower() for n in names} if key == "win-64" else set(names)), "Dos paquetes escriben el mismo archivo"
    assert all(len(p["sha256"]) == 64 and p["size"] > 0 and p["license"] for p in every)
    want = ["bin/gmsh.exe", "bin/ccx.exe", "bin/openblas.dll", "bin/vcruntime140.dll"] if key == "win-64" else ["bin/gmsh", "bin/ccx"]
    assert all(n in names for n in want)


def _tar(members: dict[str, bytes], link: str | None = None) -> tarfile.TarFile:
    raw = io.BytesIO()
    with tarfile.open(fileobj=raw, mode="w") as t:
        for name, data in members.items():
            info = tarfile.TarInfo(name)
            info.size = len(data)
            t.addfile(info, io.BytesIO(data))
        if link:
            info = tarfile.TarInfo(link)
            info.type, info.linkname = tarfile.SYMTYPE, "/etc/passwd"
            t.addfile(info)
    raw.seek(0)
    return tarfile.open(fileobj=raw)


def test_unpack_writes_only_what_was_named(tmp_path):
    dest = tmp_path / "dentro"
    package = {"file": "x", "keep": ["Library/bin/a.dll"]}
    tools.unpack(_tar({"../fuera.txt": b"no", "/abs.txt": b"no", "Library/bin/a.dll": b"si", "Library/bin/b.dll": b"no"}), package, dest, windows=True)
    assert [p.relative_to(tmp_path).as_posix() for p in tmp_path.rglob("*") if p.is_file()] == ["dentro/bin/a.dll"]
    with pytest.raises(A3DError, match="no contiene lo esperado"):
        tools.unpack(_tar({}, link="Library/bin/a.dll"), package, dest, windows=True)
    with pytest.raises(A3DError, match="faltan archivos"):
        tools.unpack(_tar({"otro": b""}), package, dest, windows=True)
    for bad in ("../a", "/a", "C:/a", "a\\b"):
        with pytest.raises(A3DError):
            tools.target_of(bad, False)


# --- Piezas del cálculo -----------------------------------------------------------------------


def test_result_format_roundtrip_and_damage():
    nodes = np.random.default_rng(0).random((8, 3))
    tris = np.array([[0, 1, 2, 3, 4, 5]])
    raw = results.encode({"id": "res_00000000"}, nodes, nodes * 0.1, [("von_mises", "MPa", np.arange(8.0))], tris, np.array([1]), ["f_a", "f_b"])
    r = results.decode(raw)
    assert r.head["vertices"] == 6 and r.triangles.shape == (4, 3) and set(r.owner) == {1}
    np.testing.assert_allclose(r.positions, nodes[:6], atol=1e-6)
    assert r.head["fields"][0] == {"key": "von_mises", "unit": "MPa", "min": 0.0, "max": 5.0}
    for bad in (raw[:-1], b"XXXX" + raw[4:], raw[:12] + b"{" * 4 + raw[16:]):
        with pytest.raises(A3DError):
            results.decode(bad)


def test_constraints_become_equations_only_when_tilted(tmp_path):
    diagonal = np.array([[1, 1, 0]]) / 2**0.5
    eq, fixed = solver._boundary_text({0: np.eye(3), 1: np.array([[0, 0, 1.0]]), 2: diagonal, 3: np.vstack([diagonal, [[0, 0, 1]]])})
    assert "1,1,3" in fixed and "2,3,3" in fixed and "4,3,3" in fixed
    assert eq.count("*EQUATION") == 2 and "3,1,1.,3,2,1." in eq
    # Dos normales casi iguales, como en los nodos de una cara curva, no bloquean una dirección de más.
    assert len(solver.reduce_rows(np.array([[1, 0, 0], [0.9999, 0.01, 0]]))) == 1


def test_consistent_loads_add_up():
    """Una presión repartida sobre un triángulo recto de seis nodos va entera a los nodos de los lados."""
    nodes = np.array([[0, 0, 0], [2, 0, 0], [0, 2, 0], [1, 0, 0], [1, 1, 0], [0, 1, 0]], float)
    shape, points, normal, area = mesh.surface_quadrature(nodes, np.arange(6)[None])
    assert area.sum() == pytest.approx(2) and normal.sum(axis=(0, 1)) == pytest.approx([0, 0, 2])
    out = mesh.nodal(shape, normal, np.arange(6)[None], 6)
    assert out[:3, 2] == pytest.approx([0, 0, 0], abs=1e-12) and out[3:, 2] == pytest.approx([2 / 3] * 3)
