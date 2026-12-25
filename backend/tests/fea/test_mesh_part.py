"""Piezas de malla para resistencia: archivo para Gmsh, reparto de zonas y rechazos, sin lanzar programas."""

from __future__ import annotations

import struct
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from agent3d.core.errors import A3DError
from agent3d.core.geometry import GeometryStore, MeshData
from agent3d.core.models import Face, Part, Pose
from agent3d.plugins.fea import mesh as msh
from agent3d.plugins.importer.mesh_check import repair
from agent3d.plugins.importer.mesh_regions import build


def _box_triangles():
    return np.array(
        [[0, 4, 6], [0, 6, 2], [1, 7, 5], [1, 3, 7], [0, 1, 5], [0, 5, 4],
         [2, 6, 7], [2, 7, 3], [0, 2, 3], [0, 3, 1], [4, 5, 7], [4, 7, 6]]
    )


def _box(sx=30.0, sy=20.0, sz=10.0, offset=(0.0, 0.0, 0.0), *, right: bool = True):
    """Caja asimétrica en seis zonas. `right=False` la deja en espejo, con las caras al revés."""
    x = np.array([0.0, sx]) if right else np.array([0.0, -sx])
    p = np.array([[a, b, c] for a in x for b in (0.0, sy) for c in (0.0, sz)], float) + np.array(offset)
    t = _box_triangles()
    v, f, _, _ = repair(p, t)
    return build(v, f)


def _add_mesh_part(rt, mesh, faces, *, pid="p_malla", name="Malla", material="steel", pose=None, closed=True):
    geo = rt.project.geometry.add_mesh(mesh, name, faces=faces, closed=closed)

    def put(doc):
        doc.geometries[geo.id] = geo
        doc.parts[pid] = Part(id=pid, name=name, geometry=geo.id, material=material, pose=pose or Pose(), home=pose or Pose())

    rt.edit("Añadir malla", put)
    return geo


def _area_of_face(face: Face, sx: float, sy: float, sz: float) -> float:
    normal = np.abs(np.array(face.normal or (0, 0, 0)))
    if normal[0] > 0.9:
        return sy * sz
    if normal[1] > 0.9:
        return sx * sz
    return sx * sy


def test_mesh_geo_and_stl_are_read_back(tmp_path):
    """El STL que recibe Gmsh y su .geo: tamaño, posición, unidades, orientación y volumen a mano."""
    sx, sy, sz, offset = 30.0, 20.0, 10.0, (12.0, -8.0, 5.0)
    mesh, faces = _box(sx, sy, sz, offset)
    geo = GeometryStore().add_mesh(mesh, "caja", faces=faces)
    surface = msh.mesh_surface(geo, mesh)
    stl, script = tmp_path / "pieza.stl", tmp_path / "pieza.geo"
    msh.write_surface_stl(stl, surface)
    raw = stl.read_bytes()
    count = struct.unpack("<I", raw[80:84])[0]
    assert count == len(surface.tris) and len(raw) == 84 + 50 * count
    record = np.frombuffer(raw, dtype=np.dtype([("normal", "<f4", 3), ("vertices", "<f4", (3, 3)), ("attr", "<u2")]), count=count, offset=84)
    corners = record["vertices"].astype(float)
    all_points = corners.reshape(-1, 3)
    np.testing.assert_allclose(all_points.min(axis=0), [offset[0], offset[1], offset[2]], atol=1e-4)
    np.testing.assert_allclose(all_points.max(axis=0), [offset[0] + sx, offset[1] + sy, offset[2] + sz], atol=1e-4)
    volume = float(np.einsum("ij,ij->i", corners[:, 0], np.cross(corners[:, 1], corners[:, 2])).sum() / 6)
    assert volume == pytest.approx(sx * sy * sz, rel=1e-5)
    center = np.array(offset) + np.array([sx, sy, sz]) / 2
    outward = np.einsum("ij,ij->i", record["normal"].astype(float), corners.mean(axis=1) - center)
    assert (outward > 0).all(), "las normales del STL tienen que apuntar hacia fuera"

    msh.write_mesh_geo(script, size=2.5, floor=0.25, algorithm=10)
    lines = script.read_text("ascii").splitlines()
    assert lines[:3] == ['Merge "pieza.stl";', "Surface Loop(1) = {1};", "Volume(1) = {1};"]
    for wanted in ("Mesh.MeshSizeMax = 2.5;", "Mesh.MeshSizeMin = 0.25;", "Mesh.ElementOrder = 2;", "Mesh.SecondOrderLinear = 1;",
                   "Mesh.Algorithm3D = 10;", "Mesh.MshFileVersion = 2.2;", "Mesh.Binary = 0;", "Mesh.SaveAll = 1;"):
        assert wanted in lines

    # La misma caja en espejo: el STL también cierra con volumen positivo y hacia fuera.
    mirrored, mirrored_faces = _box(sx, sy, sz, offset, right=False)
    mirrored_geo = GeometryStore().add_mesh(mirrored, "espejo", faces=mirrored_faces)
    mirrored_surface = msh.mesh_surface(mirrored_geo, mirrored)
    mirror_stl = tmp_path / "espejo.stl"
    msh.write_surface_stl(mirror_stl, mirrored_surface)
    raw = mirror_stl.read_bytes()
    count = struct.unpack("<I", raw[80:84])[0]
    record = np.frombuffer(raw, dtype=np.dtype([("normal", "<f4", 3), ("vertices", "<f4", (3, 3)), ("attr", "<u2")]), count=count, offset=84)
    corners = record["vertices"].astype(float)
    volume = float(np.einsum("ij,ij->i", corners[:, 0], np.cross(corners[:, 1], corners[:, 2])).sum() / 6)
    assert volume == pytest.approx(sx * sy * sz, rel=1e-5)
    mirror_center = np.array(offset) + np.array([-sx, sy, sz]) / 2
    outward = np.einsum("ij,ij->i", record["normal"].astype(float), corners.mean(axis=1) - mirror_center)
    assert (outward > 0).all()


def test_zones_of_a_mesh_box_keep_every_face_and_do_not_leak():
    """Las seis zonas de una caja llegan al borde de los tetraedros con su área y sin meterse en la vecina."""
    sx, sy, sz = 30.0, 20.0, 10.0
    mesh, faces = _box(sx, sy, sz)
    geo = GeometryStore().add_mesh(mesh, "caja", faces=faces)
    surface = msh.mesh_surface(geo, mesh)
    expected = np.array([_area_of_face(face, sx, sy, sz) for face in geo.faces])
    assert sorted(np.round(expected, 6)) == [200.0, 200.0, 300.0, 300.0, 600.0, 600.0]

    # Como los devuelve Gmsh: nodos y triángulos revueltos, vértices girados y nodos intermedios añadidos.
    rng = np.random.default_rng(2)
    permutation = rng.permutation(len(surface.nodes))
    inverse = np.empty_like(permutation)
    inverse[permutation] = np.arange(len(permutation))
    nodes = np.vstack([surface.nodes[permutation], surface.nodes[:4] + 1.0])
    corners = inverse[surface.tris][:, [1, 0, 2]]
    order = rng.permutation(len(corners))
    corners = corners[order]
    zones = msh.map_zones(surface, nodes, corners)
    assert np.array_equal(zones, surface.tri_zone[order])
    areas = msh.zone_areas(surface, nodes, corners, zones)
    assert (np.abs(areas - expected) / expected < 0.01).all(), areas
    points = nodes[corners]
    for i, face in enumerate(geo.faces):
        normal, center = np.array(face.normal), np.array(face.center)
        distance = np.abs((points[zones == i].mean(axis=1) - center) @ normal)
        assert distance.max() < 1e-4, f"un triángulo de {face.id} se ha ido a la cara vecina"

    # Y si Gmsh remalla la superficie partiendo cada triángulo en cuatro: el reparto sigue sin perder ni mezclar zonas.
    welded = surface.nodes.copy()
    subtris = []
    for a, b, c in surface.tris:
        pa, pb, pc = welded[a], welded[b], welded[c]
        iab, ibc, ica = len(welded), len(welded) + 1, len(welded) + 2
        welded = np.vstack([welded, (pa + pb) / 2, (pb + pc) / 2, (pc + pa) / 2])
        subtris += [[a, iab, ica], [iab, b, ibc], [ica, ibc, c], [iab, ibc, ica]]
    subtris = np.array(subtris)
    mixed = msh.map_zones(surface, welded, subtris)
    assert len(np.unique(mixed)) == len(geo.faces)
    mixed_areas = msh.zone_areas(surface, welded, subtris, mixed)
    assert (np.abs(mixed_areas - expected) / expected < 0.01).all(), mixed_areas
    centers = welded[subtris].mean(axis=1)
    for i, face in enumerate(geo.faces):
        normal, center = np.array(face.normal), np.array(face.center)
        assert np.abs((centers[mixed == i] - center) @ normal).max() < 1e-3


def test_open_and_crossing_meshes_are_refused(rt, run):
    mesh, faces = _box()
    open_faces = list(mesh.faces)
    fid, start, count = open_faces[-1]
    open_faces[-1] = (fid, start, count - 3)
    broken = MeshData(mesh.positions, mesh.normals, mesh.indices[:-3], mesh.edges, open_faces)
    _add_mesh_part(rt, broken, faces, pid="p_abierta", name="Abierta")  # mismas zonas, un triángulo menos
    result = rt.bus.execute("fea.create_study", {"part": "p_abierta"})
    assert result.error["code"] == "mesh_open" and "STEP" in result.error["hint"]

    v1, f1, _, _ = repair(np.array([[x, y, z] for x in (0, 30) for y in (0, 20) for z in (0, 10)], float), _box_triangles())
    v2, f2, _, _ = repair(np.array([[x, y, z] for x in (15, 45) for y in (5, 25) for z in (0, 10)], float), _box_triangles())
    both = MeshData(np.vstack([v1, v2]).astype(np.float32), np.zeros((len(v1) + len(v2), 3), np.float32),
                    np.vstack([f1, f2 + len(v1)]).astype(np.uint32).ravel(), np.zeros((0, 6), np.float32),
                    [("f_todo", 0, (len(f1) + len(f2)) * 3)])
    one = [Face(id="f_todo", kind="other", area=4400.0, center=(15, 5, 5), normal=(0, 0, 1))]
    _add_mesh_part(rt, both, one, pid="p_cruce", name="Cruce")
    result = rt.bus.execute("fea.create_study", {"part": "p_cruce"})
    assert result.error["code"] == "mesh_crossing" and "STEP" in result.error["hint"]


def test_too_thin_wall_is_refused_before_running_gmsh(rt, run, face):
    """Una chapa de 0,05 mm con elementos de 0,2 mm: se dice antes de lanzar Gmsh y se explica qué hacer."""
    mesh, faces = _box(100.0, 10.0, 0.05)
    geo = _add_mesh_part(rt, mesh, faces, pid="p_fina", name="Chapa")
    run("fea.create_study", part="p_fina")
    run("fea.set_fixture", faces=[face(geo, 0, -1)])
    run("fea.set_load", faces=[face(geo, 0, 1)], kind="force", value=10, direction="-z")
    info = rt.jobs.wait(run("fea.solve", quality="draft").id, 30)
    assert info.status == "failed" and info.error["code"] == "mesh_thin"
    assert "pared" in info.error["message"] and "fine" in info.error["hint"]


def test_mesh_part_rotated_and_same_names(rt, run, face):
    """Dos piezas de malla con el mismo nombre se distinguen por id, y la dirección sigue a la pieza girada."""
    first, first_faces = _box(30, 20, 10)
    second, second_faces = _box(20, 20, 20)
    turned = Pose(quat=(0, 0, 2**-0.5, 2**-0.5))
    geo = _add_mesh_part(rt, first, first_faces, pid="p_uno", name="Pieza", pose=turned)
    _add_mesh_part(rt, second, second_faces, pid="p_dos", name="Pieza")
    a = run("fea.create_study", part="p_uno")
    b = run("fea.create_study", part="p_dos")
    assert a["part"] == "p_uno" and b["part"] == "p_dos" and a["id"] != b["id"]
    end = face(geo, 0, 1)
    load = run("fea.set_load", study=a["id"], faces=[end], value=10)["load"]
    assert load["way"] == "push" and load["world_direction"] == pytest.approx([0, -1, 0], abs=1e-6)
    assert load["direction"] == pytest.approx([-1, 0, 0], abs=1e-6)


def _tetra_surface():
    points = np.array([[0, 0, 0], [3, 0, 0], [0, 2, 0], [0, 0, 1]], float)
    faces = np.array([[0, 2, 1], [0, 1, 3], [0, 3, 2], [1, 2, 3]])
    vertices, triangles, _, _ = repair(points, faces)
    mesh, described = build(vertices, triangles)
    store = GeometryStore()
    geo = store.add_mesh(mesh, "tetraedro", faces=described)
    surface = msh.mesh_surface(geo, mesh)
    lookup = {tuple(np.round(point, 5)): i for i, point in enumerate(surface.nodes)}
    tet = np.array([[lookup[tuple(np.round(vertices[k], 5))] for k in range(4)]])
    nodes, tets, tris = msh.elevate_linear(surface.nodes, tet, surface.tris)
    return store, geo, surface, nodes, tets, tris


def _msh_text(nodes, tets, tris, *, swap: bool = False) -> str:
    raw = tets[:, [0, 1, 2, 3, 4, 5, 6, 7, 9, 8]]
    if swap:
        raw = raw.copy()
        raw[0, [0, 1]] = raw[0, [1, 0]]
    lines = ["$MeshFormat", "2.2 0 8", "$EndMeshFormat", "$Nodes", str(len(nodes))]
    lines += [f"{i} {x:.12g} {y:.12g} {z:.12g}" for i, (x, y, z) in enumerate(nodes.tolist(), 1)]
    lines += ["$EndNodes", "$Elements", str(len(raw) + len(tris))]
    lines.append("1 11 2 1 1 " + " ".join(str(x + 1) for x in raw[0]))
    lines += [f"{j} 9 2 1 1 " + " ".join(str(x + 1) for x in tri) for j, tri in enumerate(tris, 2)]
    lines += ["$EndElements"]
    return "\n".join(lines) + "\n"


class _FakeGmsh:
    def __init__(self, text: str, good: str | None = None):
        self.text, self.good, self.calls, self.info = text, good, 0, SimpleNamespace(draft=False)

    def progress(self, *_) -> None:
        pass

    def check(self) -> None:
        pass

    def run_process(self, args, *, cwd, **_):
        self.calls += 1
        data = self.good if self.calls > 1 and self.good is not None else self.text
        (Path(cwd) / args[args.index("-o") + 1]).write_text(data, "ascii")
        return 0, ""


def test_gmsh_output_is_read_and_bad_tets_are_retried(tmp_path):
    """Sin lanzar Gmsh: se lee un .msh, se reparten las zonas y un tetraedro del revés obliga a repetir."""
    store, geo, surface, nodes, tets, tris = _tetra_surface()
    work = tmp_path / "trabajo"
    work.mkdir()
    fake = _FakeGmsh(_msh_text(nodes, tets, tris, swap=True), _msh_text(nodes, tets, tris))
    result = msh.tetrahedralize_mesh(tmp_path / "gmsh", store, geo, "draft", work, fake)
    assert fake.calls == 2 and result.attempts == 2 and result.algorithm == 10 and result.bad_tets == 0
    assert result.worst_jacobian == pytest.approx(1.0, abs=1e-4)
    assert len(result.tets) == 1 and len(result.tris) == 4 and set(result.tri_face) == {0, 1, 2, 3}
    assert msh.summary(result)["bad_tets"] == 0
    assert (work / "pieza.stl").stat().st_size == 84 + 50 * result.surface_triangles
    assert 'Merge "pieza.stl";' in (work / "pieza.geo").read_text("ascii")


def test_bad_tets_that_never_fix_are_refused(tmp_path):
    """Si todos los intentos salen con jacobiano negativo, se niega con código y no se devuelve un resultado."""
    store, geo, _surface, nodes, tets, tris = _tetra_surface()
    work = tmp_path / "trabajo"
    work.mkdir()
    fake = _FakeGmsh(_msh_text(nodes, tets, tris, swap=True))
    with pytest.raises(A3DError) as caught:
        msh.tetrahedralize_mesh(tmp_path / "gmsh", store, geo, "draft", work, fake)
    assert caught.value.code == "mesh_quality" and caught.value.status == 422
    assert caught.value.details["bad_tets"] == 1 and "repara" in (caught.value.hint or "")



def test_surface_is_fitted_to_the_element_size_keeping_its_zones():
    """Los triángulos largos se parten y los que sobran se quitan; cada zona conserva su área exacta."""
    mesh, faces = _box(100.0, 10.0, 10.0)
    surface = msh.mesh_surface(GeometryStore().add_mesh(mesh, "viga", faces=faces, closed=True), mesh)
    fitted = msh.fit_surface(surface, 4.0, 12_000)
    corners = fitted.nodes[fitted.tris]
    assert np.linalg.norm(corners - corners[:, [1, 2, 0]], axis=2).max() <= 1.5 * 4.0
    assert fitted.zone_areas == pytest.approx(surface.zone_areas, rel=1e-5) and fitted.volume == pytest.approx(10_000, rel=1e-5)
    assert msh.fit_surface(surface, 0.2, 12_000) is None, "no cabe: se dice, no se recorta en silencio"
