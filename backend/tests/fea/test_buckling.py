"""Pandeo lineal: cuentas a mano con Gmsh y CalculiX de verdad, formas guardadas, comparación con el material y casos imposibles."""

from __future__ import annotations

import math
import time

import numpy as np
import pytest
from build123d import Box, Cylinder, Pos

from agent3d.core.geometry import MeshData
from agent3d.core.models import Face, Part, Pose
from agent3d.plugins.fea import results
from agent3d.plugins.fea.run import worst_stress
from agent3d.plugins.fea.study import Fixture, Load, Study

pytestmark = pytest.mark.usefixtures("_tools")


@pytest.fixture(autouse=True)
def _release_meshes():
    yield
    from agent3d.plugins.fea import fast, run

    run._meshes.clear()
    fast.forget()


def _buckling(rt, **params):
    res = rt.bus.execute("fea.buckling", params)
    assert res.ok, res.error
    info = rt.jobs.wait(res.job.id, 600)
    assert info.status == "done", info.error
    return info.result


def _error(rt, **params):
    res = rt.bus.execute("fea.buckling", params)
    if res.job:
        info = rt.jobs.wait(res.job.id, 120)
        assert info.status == "failed", info
        return info.error
    assert not res.ok, res.result
    return res.error


def _close(name: str, got: float, want: float, tol: float = 0.03) -> None:
    error = abs(got - want) / abs(want)
    print(f"\n{name}: {got:.5g} frente a {want:.5g} ({100 * error:.2f} %)")
    assert error < tol, f"{name}: {got} frente a {want}"


def _face(geo, axis: int, sign: int) -> str:
    """La cara plana más alejada hacia ese lado."""
    return max((f for f in geo.faces if f.kind == "plane" and f.normal and f.normal[axis] * sign > 0.99), key=lambda f: f.center[axis] * sign).id


def _beam(add, length=200.0, width=10.0, height=20.0, *, pid="p_viga", material="steel", pose=None, name="Viga"):
    return add(Pos(length / 2, 0, 0) * Box(length, width, height), pid=pid, material=material, pose=pose, name=name)


def _study(run, geo, part: str, *, direction="-x", value=1000.0, fixture="fixed"):
    run("fea.create_study", part=part)
    sid = run("fea.list_studies")["active"]
    run("fea.set_fixture", study=sid, faces=[_face(geo, 0, -1)], kind=fixture)
    run("fea.set_load", study=sid, faces=[_face(geo, 0, 1)], kind="force", value=value, direction=direction)
    return sid


def test_cantilever_euler_material_and_saved_result(rt, run, add, job):
    """Viga 200×10×20 empotrada y libre: Euler en sus dos lados, factor del material, formas y archivo guardado."""
    length, b, h = 200.0, 10.0, 20.0
    geo = _beam(add, length, b, h)
    sid = _study(run, geo, "p_viga")
    got = _buckling(rt, study=sid, quality="normal", modes=3)
    young = 210_000.0
    want_weak = math.pi**2 * young * (h * b**3 / 12) / (4 * length**2)
    want_strong = math.pi**2 * young * (b * h**3 / 12) / (4 * length**2)
    _close("Euler lado delgado", got["modes"][0]["factor"] * 1000.0, want_weak)
    _close("Carga total que pandea", got["load_n"], want_weak)
    _close("Euler lado grueso", got["modes"][1]["factor"] * 1000.0, want_strong)
    _close("(h/b)² entre las dos formas", got["modes"][1]["factor"] / got["modes"][0]["factor"], (h / b) ** 2)
    assert got["kind"] == "buckling" and got["governs"] == "buckling"
    assert got["load_factor"] == got["modes"][0]["factor"]
    assert got["material_factor"] and got["material_factor"] > 0 and got["material_basis"] == "yield"
    first, second = got["modes"][0], got["modes"][1]
    assert abs(first["direction"][1]) > 0.8 and abs(second["direction"][2]) > 0.8
    assert "mundo" in first["description"] and "mundo" in first["direction_text"] and len(first["world_point"]) == 3
    assert any("optimista" in w and "garantía" in w for w in got["warnings"])
    assert any("Manda el pandeo" in w for w in got["warnings"])
    assert any("más gruesa" in w and "nervio" in w for w in got["warnings"])
    assert not any("segura" in w.lower() for w in got["warnings"])
    saved = results.decode(rt.project.results["fea/" + got["result"]])
    assert saved.head["summary"]["kind"] == "buckling" and saved.head["fields"] == []
    assert [x["value"] for x in saved.head["shapes"]] == pytest.approx([m["factor"] for m in got["modes"]], rel=1e-4)
    assert all(x["unit"] == "×" for x in saved.head["shapes"])
    assert len(saved.shapes) == len(got["modes"])
    assert all(np.linalg.norm(s, axis=1).max() == pytest.approx(1.0, rel=1e-5) for s in saved.shapes)
    assert run("fea.show", result=got["result"], shape=2)["shape"] == 2
    bad = rt.bus.execute("fea.show", {"result": got["result"], "shape": 99})
    assert not bad.ok and bad.error["code"] == "shape_not_found"
    row = next(x for x in run("fea.list_results") if x["result"] == got["result"])
    assert row["kind"] == "buckling" and row["factor"] is None and row["max_von_mises"] is None and not row["stale"]
    assert row["load_factor"] == got["load_factor"]
    read = run("fea.get_result", result=got["result"])
    assert read["kind"] == "buckling" and read["shapes"][0]["unit"] == "×"
    # El doble de carga da la mitad de factor; aquí sí cuentan las cargas para el desfase.
    load_id = run("fea.list_studies")["studies"][0]["loads"][0]["id"]
    run("fea.set_load", load=load_id, value=2000.0)
    row = next(x for x in run("fea.list_results") if x["result"] == got["result"])
    assert row["stale"] and "cargas" in row["stale_reason"]
    doubled = _buckling(rt, study=sid, quality="normal", modes=1)
    _close("Doble de carga", doubled["modes"][0]["factor"], got["modes"][0]["factor"] / 2.0, 0.01)
    _close("Misma carga total", doubled["load_n"], got["load_n"], 0.02)
    # Revisión de riesgos y postproceso: un pandeo no pasa por una tensión.
    run("safety.set_context", use="Prueba", carries_load=True)
    report = job("safety.review")
    kinds = {r["kind"] for r in report["risks"]}
    assert "low_factor" not in kinds and "no_analysis" in kinds
    assert worst_stress(rt, rt.project.document, "p_viga") is None


def test_double_length_quarter_and_rotated_part(rt, run, add):
    """El doble de largo da un cuarto del factor; girar la pieza gira direcciones y puntos y deja los factores."""
    from agent3d.plugins.print.check import rotation

    length, b, h = 200.0, 10.0, 20.0
    geo = _beam(add, length, b, h)
    base = _buckling(rt, study=_study(run, geo, "p_viga"), quality="normal", modes=2)
    long_geo = _beam(add, 400.0, b, h, pid="p_larga", name="Larga")
    long = _buckling(rt, study=_study(run, long_geo, "p_larga"), quality="normal", modes=1)
    _close("Doble de largo", long["modes"][0]["factor"], base["modes"][0]["factor"] / 4.0, 0.02)
    turn = rotation((math.sin(math.pi / 4), 0, 0, math.cos(math.pi / 4)))
    rot_geo = _beam(add, length, b, h, pid="p_girada", name="Girada",
                    pose=Pose(position=(10, 5, 7), quat=(math.sin(math.pi / 4), 0, 0, math.cos(math.pi / 4))))
    rotated = _buckling(rt, study=_study(run, rot_geo, "p_girada"), quality="normal", modes=2)
    for ma, mb in zip(base["modes"], rotated["modes"], strict=True):
        _close("Factor girado", mb["factor"], ma["factor"], 0.005)
        assert np.allclose(mb["direction"], turn @ np.array(ma["direction"]), atol=0.02)
        expected = turn @ np.array(ma["world_point"]) + np.array([10, 5, 7])
        assert np.allclose(mb["world_point"], expected, atol=0.05)


def test_square_column_equal_pairs_and_short_thick_material(rt, run, add):
    """Columna cuadrada: dos formas iguales son dos; barra corta y gruesa: manda el material."""
    square = _beam(add, 200.0, 10.0, 10.0, pid="p_cuadrada", name="Cuadrada")
    got = _buckling(rt, study=_study(run, square, "p_cuadrada"), quality="normal", modes=2)
    assert len(got["modes"]) == 2
    _close("Par casi igual", got["modes"][1]["factor"], got["modes"][0]["factor"], 0.01)
    assert got["modes"][0].get("degenerate") and got["modes"][1].get("degenerate")
    short = _beam(add, 40.0, 20.0, 20.0, pid="p_corta", name="Corta")
    sid = _study(run, short, "p_corta", value=50_000.0)
    thick = _buckling(rt, study=sid, quality="normal", modes=1)
    assert thick["governs"] == "material"
    assert thick["material_factor"] and thick["material_factor"] < 5.0
    assert thick["load_factor"] > 10.0 * thick["material_factor"]
    assert any("teórico" in w and "material" in w for w in thick["warnings"])
    assert not any("están cerca" in w for w in thick["warnings"])


def test_other_supports_hollow_tube_and_a_weak_strut_among_pulled_ones(rt, run, add):
    """Los dos extremos sin girar (cuatro veces más carga), un tubo, y un puntal flojo que las formas negativas no deben esconder."""
    length, b, h = 300.0, 10.0, 20.0
    euler = math.pi**2 * 210_000.0 * (h * b**3 / 12) / length**2
    geo = add(Pos(length / 2, 0, 0) * Box(length, b, h) + Pos(length + 20, 0, 0) * Box(40, 40, h), pid="p_guiada", material="steel", name="Guiada")
    sid = _study(run, geo, "p_guiada")
    head = [f.id for f in geo.faces if f.kind == "plane" and f.normal and abs(f.normal[1]) > 0.99 and f.center[0] > length]
    run("fea.set_fixture", study=sid, faces=head, kind="slide")
    got = _buckling(rt, study=sid, modes=2)
    sideways = next(m for m in got["modes"] if abs(m["direction"][1]) > 0.9)
    _close("K = 0,5", sideways["factor"] * 1000.0, 4 * euler, 0.04)  # la cabeza no es infinitamente rígida
    limit = rt.project.document.materials["steel"].yield_strength
    _close("Material lejos de la sujeción", got["material_factor"], limit * b * h / 1000.0, 0.12)

    tube = add(Pos(0, 0, 200) * (Cylinder(10, 400) - Cylinder(8, 400)), pid="p_tubo", material="steel", name="Tubo")
    run("fea.create_study", part="p_tubo")
    run("fea.set_fixture", faces=[_face(tube, 2, -1)])
    run("fea.set_load", faces=[_face(tube, 2, 1)], kind="force", value=1000, direction="-z")
    _close("Tubo", _buckling(rt, quality="draft", modes=1)["load_n"], math.pi**2 * 210_000.0 * math.pi * (10**4 - 8**4) / 4 / (4 * 400.0**2))

    frame = Pos(0, 0, -10) * Box(140, 60, 20) + Pos(-40, 0, 75) * Box(6, 8, 150)
    for x in (0, 30, 60):
        frame += Pos(x, 0, 75) * Box(4, 5, 150)
    posts = add(frame, pid="p_postes", material="steel", name="Postes")
    tops = [f for f in posts.faces if f.kind == "plane" and f.normal and f.normal[2] > 0.99 and f.center[2] > 149]
    run("fea.create_study", part="p_postes")
    run("fea.set_fixture", faces=[_face(posts, 2, -1)])
    run("fea.set_load", faces=[f.id for f in tops if f.center[0] < -30], kind="force", value=100, direction="-z")
    run("fea.set_load", faces=[f.id for f in tops if f.center[0] > -30], kind="force", value=30_000, direction="z")
    _close("Puntal flojo", _buckling(rt, quality="draft", modes=1)["load_factor"], math.pi**2 * 210_000.0 * (8 * 6**3 / 12) / (4 * 150.0**2) / 100.0)


def test_tension_has_no_positive_and_gravity_is_announced(rt, run, add):
    """A tracción no hay factor positivo: va aparte el de la carga al revés; el peso propio se avisa."""
    geo = _beam(add, 200.0, 10.0, 20.0, pid="p_traccion", name="Traccion")
    sid = _study(run, geo, "p_traccion", direction="x")
    got = _buckling(rt, study=sid, quality="normal", modes=2)
    assert got["load_factor"] is None and got["modes"] == []
    assert got["reverse"] and all(m["factor"] < 0 for m in got["reverse"])
    want = -math.pi**2 * 210_000.0 * (20.0 * 10.0**3 / 12) / (4 * 200.0**2) / 1000.0
    _close("Pandeo con carga al revés", got["reverse"][0]["factor"], want)
    assert any("tracción" in w and "no pandea" in w for w in got["warnings"])
    assert any("negativo" in w and "al revés" in w for w in got["warnings"])
    assert any("optimista" in w for w in got["warnings"])
    saved = results.decode(rt.project.results["fea/" + got["result"]])
    assert saved.head.get("shapes") is None and saved.shapes == []
    run("fea.update_study", study=sid, gravity=True)
    with_gravity = _buckling(rt, study=sid, quality="draft", modes=1)
    assert any("peso propio" in w and "factor de pandeo" in w for w in with_gravity["warnings"])


def test_impossible_cases_and_elastomer(rt, run, add):
    """Sin material, sin cargas, sin sujeciones, pieza que se mueve entera, caucho y malla abierta se niegan con salida."""
    geo = add(Box(20, 20, 20), material=None, pid="p_cubo", name="Cubo")
    bottom, top = _face(geo, 2, -1), _face(geo, 2, 1)
    run("fea.create_study", part="p_cubo")
    sid = run("fea.list_studies")["active"]
    run("fea.set_fixture", study=sid, faces=[bottom])
    run("fea.set_load", study=sid, faces=[top], kind="force", value=100.0, direction="-z")
    assert _error(rt, study=sid, quality="draft")["code"] == "material_missing"
    run("parts.set_material", parts=["p_cubo"], material="steel")
    load_id = run("fea.list_studies")["studies"][0]["loads"][0]["id"]
    run("fea.remove_condition", ids=[load_id])
    assert _error(rt, study=sid, quality="draft")["code"] == "no_loads"
    run("fea.set_load", study=sid, faces=[top], kind="force", value=100.0, direction="-z")
    run("fea.create_study", part="p_cubo")
    loose = run("fea.list_studies")["active"]
    run("fea.set_fixture", study=loose, faces=[bottom], kind="slide")
    run("fea.set_load", study=loose, faces=[top], kind="force", value=100.0, direction="-z")
    assert _error(rt, study=loose, quality="draft")["code"] == "not_held"
    run("fea.create_study", part="p_cubo")
    empty = run("fea.list_studies")["active"]
    run("fea.set_load", study=empty, faces=[top], kind="force", value=100.0, direction="-z")
    assert _error(rt, study=empty, quality="draft")["code"] == "no_fixtures"
    run("parts.set_material", parts=["p_cubo"], material="rubber")
    assert _error(rt, study=sid, quality="draft")["code"] == "material_unsupported"
    run("parts.set_material", parts=["p_cubo"], material="steel")
    mesh = rt.project.geometry.mesh(geo.id)
    open_mesh = MeshData(mesh.positions, mesh.normals, mesh.indices[:-3], mesh.edges, [("f_todo", 0, len(mesh.indices) - 3)])
    face = Face(id="f_todo", kind="other", area=100.0, center=(0, 0, 0), normal=(0, 0, 1))
    mesh_geo = rt.project.geometry.add_mesh(open_mesh, "abierta", faces=[face], closed=False)
    study = Study(id="st_abierta", name="Abierta", part="p_abierta",
                  fixtures=[Fixture(id="fx_ab", name="Fija", kind="fixed", faces=["f_todo"])],
                  loads=[Load(id="ld_ab", name="Carga", kind="force", faces=["f_todo"], value=10.0, direction=(0, 0, 1))])

    def put(doc):
        doc.geometries[mesh_geo.id] = mesh_geo
        doc.parts["p_abierta"] = Part(id="p_abierta", name="Abierta", geometry=mesh_geo.id, material="steel", pose=Pose(), home=Pose())
        doc.ext["fea"] = {"studies": [study.model_dump()]}

    rt.edit("Añadir abierta", put)
    assert _error(rt, study="st_abierta", quality="draft")["code"] == "mesh_open"


def test_thin_wall_warning_and_cancel_midway(rt, run, add):
    """Una placa fina con malla gruesa avisa de menos de dos elementos en el grosor; cancelar limpia la carpeta."""
    geo = add(Box(100, 100, 2), material="steel", pid="p_placa", name="Placa")
    sid = _study(run, geo, "p_placa", value=100.0)
    got = _buckling(rt, study=sid, quality="draft", modes=1)
    assert got["draft"] is True and "borrador" in got["draft_reason"]
    assert any("menos de dos elementos en el grosor" in w for w in got["warnings"])
    info = run("fea.buckling", study=sid, quality="fine", modes=6)
    deadline = time.monotonic() + 60
    while (rt.jobs.get(info.id).progress or 0) < 0.02 and time.monotonic() < deadline:
        time.sleep(0.02)
    run("jobs.cancel", job=info.id)
    assert rt.jobs.wait(info.id, 20).status == "cancelled"
    assert not list((rt.home / "cache").glob("a3d-fea-*"))


def test_strength_does_not_hide_that_a_thin_bar_folds(rt, run, add):
    """Con 60 N el material aguanta 20 veces, pero Euler dice que se dobla con menos de 3."""
    def solve(name, study):
        info = rt.jobs.wait(run(name, study=study).id, 200)
        assert info.status == "done", info.error
        return info.result

    _beam(add, 200, 10, 3, material="petg")
    geo = rt.project.document.geometries[rt.project.document.parts["p_viga"].geometry]
    found = {}
    for way, direction in (("comprime", "-x"), ("dobla", "-z")):
        study = found[way] = run("fea.create_study", part="p_viga", name=way)["id"]
        run("fea.set_fixture", study=study, faces=[_face(geo, 0, -1)])
        run("fea.set_load", study=study, kind="force", faces=[_face(geo, 0, 1)], value=60 if way == "comprime" else 0.5, direction=direction)
    out = solve("fea.solve", found["comprime"])
    assert out["factor"] > 10 and 0.01 < out["may_buckle_at"] < 0.06 and "fea.buckling" in out["warnings"][0]
    assert "may_buckle_at" not in solve("fea.solve", found["dobla"]), "al doblarse, la compresión de un lado se compensa con la tracción del otro"
    run("checks.add", rule={"kind": "strength", "study": found["comprime"], "min_factor": 2})
    asked = lambda: run("checks.list")["checks"][0]  # noqa: E731
    first = asked()
    assert first["status"] == "unknown" and first["needs"] == "fea.buckling"
    solve("fea.buckling", found["comprime"])
    assert asked()["status"] == "fail" and "de lado" in asked()["text"]
