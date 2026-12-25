"""Cálculo completo de una pieza de malla con Gmsh y CalculiX de verdad. Se salta si faltan los programas."""

from __future__ import annotations

import numpy as np
import pytest
from build123d import Box

from agent3d.core.geometry import MeshData
from agent3d.core.models import Face, Part, Pose
from agent3d.core.runtime import REPO

pytestmark = pytest.mark.usefixtures("_tools")


def _grid_box(x0, x1, y0, y1, z0, z1, cell):
    """Caja en seis zonas con una superficie triangulada de `cell` mm, como una malla importada o esculpida."""
    coordinates: list[tuple[float, float, float]] = []
    index: dict[tuple[float, float, float], int] = {}
    triangles: list[list[int]] = []
    ranges: list[tuple[str, int, int]] = []
    faces: list[Face] = []
    start = 0

    def vertex(point) -> int:
        key = tuple(round(float(v), 6) for v in point)
        if key not in index:
            index[key] = len(coordinates)
            coordinates.append(key)  # type: ignore[arg-type]
        return index[key]

    def panel(name, origin, u, v, normal):
        nonlocal start
        u, v, origin, normal = (np.asarray(x, float) for x in (u, v, origin, normal))
        nu, nv = max(1, int(round(np.linalg.norm(u) / cell))), max(1, int(round(np.linalg.norm(v) / cell)))
        du, dv = u / nu, v / nv
        grid = [[vertex(origin + du * i + dv * j) for j in range(nv + 1)] for i in range(nu + 1)]
        local = []
        for i in range(nu):
            for j in range(nv):
                a, b, c, d = grid[i][j], grid[i + 1][j], grid[i + 1][j + 1], grid[i][j + 1]
                one, two = [a, b, c], [a, c, d]
                p0, p1, p2 = (np.array(coordinates[k]) for k in one)
                if float(np.dot(np.cross(p1 - p0, p2 - p0), normal)) < 0:
                    one, two = one[::-1], two[::-1]
                local += [one, two]
        triangles.extend(local)
        count = len(local) * 3
        ranges.append((name, start, count))
        start += count
        area = sum(float(np.linalg.norm(np.cross(np.array(coordinates[t[1]]) - np.array(coordinates[t[0]]),
                                                 np.array(coordinates[t[2]]) - np.array(coordinates[t[0]]))) / 2) for t in local)
        center = origin + du * nu / 2 + dv * nv / 2
        faces.append(Face(id=name, kind="plane", area=area, center=tuple(center.tolist()), normal=tuple(normal.tolist())))

    panel("f_x-", (x0, y0, z0), (0, y1 - y0, 0), (0, 0, z1 - z0), (-1, 0, 0))
    panel("f_x+", (x1, y0, z0), (0, y1 - y0, 0), (0, 0, z1 - z0), (1, 0, 0))
    panel("f_y-", (x0, y0, z0), (x1 - x0, 0, 0), (0, 0, z1 - z0), (0, -1, 0))
    panel("f_y+", (x0, y1, z0), (x1 - x0, 0, 0), (0, 0, z1 - z0), (0, 1, 0))
    panel("f_z-", (x0, y0, z0), (x1 - x0, 0, 0), (0, y1 - y0, 0), (0, 0, -1))
    panel("f_z+", (x0, y0, z1), (x1 - x0, 0, 0), (0, y1 - y0, 0), (0, 0, 1))
    positions = np.array(coordinates, np.float32)
    indices = np.array(triangles, np.uint32).ravel()
    return MeshData(positions, np.zeros_like(positions), indices, np.zeros((0, 6), np.float32), ranges), faces


def _add_mesh_part(rt, mesh, faces, *, pid="p_malla", name="Viga de malla"):
    geo = rt.project.geometry.add_mesh(mesh, name, faces=faces, closed=True)

    def put(doc):
        doc.geometries[geo.id] = geo
        doc.parts[pid] = Part(id=pid, name=name, geometry=geo.id, material="steel", pose=Pose(), home=Pose())

    rt.edit("Añadir malla", put)
    return geo


def test_mesh_cantilever_matches_the_beam(rt, run, add, face, job):
    """Viga de malla de 100 × 10 × 10 mm: la flecha coincide con Euler-Bernoulli y con la misma viga exacta."""
    exact_geo = add(Box(100, 10, 10), pid="p_exacta", name="Viga exacta")
    run("fea.create_study", part="p_exacta")
    run("fea.set_fixture", faces=[face(exact_geo, 0, -1)])
    run("fea.set_load", faces=[face(exact_geo, 0, 1)], kind="force", value=100, direction="-z")
    exact = job("fea.solve", quality="normal")

    mesh, faces = _grid_box(0, 100, -5, 5, -5, 5, 2.5)
    mesh_geo = _add_mesh_part(rt, mesh, faces)
    run("fea.create_study", part="p_malla", name="Viga de malla")
    run("fea.set_fixture", faces=[face(mesh_geo, 0, -1)])
    run("fea.set_load", faces=[face(mesh_geo, 0, 1)], kind="force", value=100, direction="-z")
    got = job("fea.solve", quality="normal")

    inertia, young = 10**4 / 12, 210_000
    bend = 100 * 100**3 / (3 * young * inertia)
    error_bend = abs(got["max_displacement"]["value"] - bend) / bend
    error_exact = abs(got["max_displacement"]["value"] - exact["max_displacement"]["value"]) / exact["max_displacement"]["value"]
    print(f"\nFlecha de malla: {got['max_displacement']['value']:.5g} mm; Euler {bend:.5g} mm ({100 * error_bend:.2f} %); "
          f"exacta {exact['max_displacement']['value']:.5g} mm ({100 * error_exact:.2f} %)")
    assert error_bend < 0.05 and error_exact < 0.05
    assert got["max_displacement"]["world_point"][0] == pytest.approx(100.0, abs=2.0)
    assert got["draft"] is True and got.get("draft_reason") and "malla" in got["draft_reason"].lower()
    assert any("malla" in w.lower() for w in got["warnings"])
    assert any("malla" in a.lower() for a in got["assumptions"])
    assert got["mesh"]["bad_tets"] == 0 and got["mesh"]["elements"] > 200
    assert got["equilibrium_error_percent"] < 0.1
    assert sum(reaction["force"][2] for reaction in got["reactions"]) == pytest.approx(100.0, abs=0.5)
    assert exact["draft"] is False and "draft_reason" not in exact


@pytest.mark.parametrize("cell", [1000, 1.0])
def test_the_result_does_not_depend_on_the_triangles_that_arrive(rt, run, face, job, cell):
    """Un STL de caja trae 12 triángulos y uno denso, miles: la flecha es la misma."""
    mesh, faces = _grid_box(0, 100, -5, 5, -5, 5, cell)
    geo = _add_mesh_part(rt, mesh, faces)
    run("fea.create_study", part="p_malla")
    run("fea.set_fixture", faces=[face(geo, 0, -1)])
    run("fea.set_load", faces=[face(geo, 0, 1)], kind="force", value=100, direction="-z")
    got = job("fea.solve", quality="normal")
    assert got["max_displacement"]["value"] == pytest.approx(100 * 100**3 / (3 * 210_000 * 10**4 / 12), rel=0.02)


@pytest.mark.parametrize("name", ["gato", "mango_destornillador", "bandeja_pajaro"])
def test_the_sculpted_samples_can_be_solved(rt, run, job, name):
    """Las tres muestras esculpidas de ForgeDown, de más de 40 000 triángulos: con su apoyo abajo y 20 N encima, en equilibrio."""
    out = run("forge.create", source=(REPO / "examples" / "forgedown" / f"{name}.forge").read_text("utf-8"))
    pid = (out.get("parts") or [out.get("part")])[0]
    run("parts.set_material", parts=[pid], material="pla")
    doc = rt.project.document
    zones = sorted(doc.geometries[doc.parts[pid].geometry].faces, key=lambda f: f.center[2])
    run("fea.create_study", part=pid)
    run("fea.set_fixture", faces=[zones[0].id])
    run("fea.set_load", faces=[zones[-1].id], kind="force", value=20, direction="-z")
    got = job("fea.solve", quality="draft")
    assert got["mesh"]["elements"] < 16_000 and got["mesh"]["bad_tets"] == 0 and got["draft"] is True
    if name == "gato":  # Con más elementos sale lo mismo
        fine = job("fea.solve", quality="normal")
        assert fine["max_displacement"]["value"] == pytest.approx(got["max_displacement"]["value"], rel=0.03) and fine["mesh"]["elements"] > 20_000
    assert got["equilibrium_error_percent"] < 0.1 and 0 < got["max_displacement"]["value"] < 1
