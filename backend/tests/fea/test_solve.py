"""El camino completo con los programas de verdad: calcular, enseñar, desfasarse, guardar y cancelar."""

from __future__ import annotations

import time

import pytest
from build123d import Box, Cylinder, Pos

pytestmark = pytest.mark.usefixtures("_tools")


@pytest.fixture
def bracket(rt, run, add, face):
    """Escuadra impresa en PLA con una esquina viva, fija por la espalda y cargada en la punta."""
    geo = add(Pos(20, 0, 2) * Box(40, 20, 4) + Pos(2, 0, 20) * Box(4, 20, 40), material="pla", name="Escuadra")
    run("fea.create_study", part="p_pieza")
    run("fea.set_fixture", faces=[face(geo, 0, -1)])
    run("fea.set_load", faces=[face(geo, 0, 1)], value=20, direction="-z")
    return geo


def test_bracket_from_solve_to_file(rt, run, bracket, job, tmp_path):
    r = job("fea.solve", quality="draft")
    assert r["draft"] and r["factor"] and r["max_displacement"]["world_point"][0] == pytest.approx(40, abs=0.5)
    assert r["layers"] and not r["layers"]["orientation_chosen"] and any("entre capas" in w for w in r["warnings"])
    assert r["max_von_mises"]["mesh_dependent"] and r["max_away"]["value"] < r["max_von_mises"]["value"]
    text = " ".join([*r["warnings"], *r["assumptions"], r["physical_test"]]).lower()
    assert "segur" not in text and "20 n (2.0 kg)" in text
    assert rt.project.dirty and rt.project.session.ext["fea"]["result"] == r["result"]
    file = tmp_path / "home" / "proyectos" / "b.a3d"
    run("project.save", path=str(file))
    run("project.open", path=str(file))
    listed = run("fea.list_results")
    assert [x["result"] for x in listed] == [r["result"]] and not listed[0]["stale"]
    # Moverla en el ensamble no cambia nada; cambiar el material o la carga, sí.
    run("parts.move", parts=["p_pieza"], translate=[10, 0, 0])
    assert not run("fea.get_result")["stale"]
    run("parts.set_material", parts=["p_pieza"], material="petg")
    old = run("fea.get_result")
    assert old["stale"] and "material" in old["stale_reason"]
    run("project.undo")
    assert not run("fea.get_result")["stale"]


def test_show_shares_the_view(rt, run, bracket, job):
    r = job("fea.solve", quality="draft")
    out = run("fea.show", field="displacement", deform=20, animate=True)
    assert out["result"] == r["result"] and out["visible"] and rt.project.session.mode == "strength"
    res = rt.bus.execute("fea.show", {"field": "plastic"})
    assert not res.ok and res.error["details"]["available"] == ["von_mises", "displacement", "layers"]
    run("fea.delete_result", result=r["result"])
    assert rt.project.session.ext["fea"]["result"] is None and run("fea.list_results") == []


def test_result_travels_by_http(rt, run, bracket, job):
    from fastapi.testclient import TestClient

    from agent3d.api.app import create_app

    r = job("fea.solve", quality="draft")
    with TestClient(create_app(rt)) as http:
        got = http.get(f"/api/x/fea/results/{r['result']}")
        assert got.status_code == 200 and got.content[:4] == b"A3DR"
        assert http.get("/api/x/fea/results/res_nada").status_code == 404


def test_hole_as_a_shaft_support(rt, run, add, face, job):
    """Un agujero apoyado deja girar y deslizar; con una cara más ya no se escapa y las reacciones equilibran."""
    geo = add(Box(60, 20, 10) - Pos(-20, 0, 0) * Cylinder(4, 20))
    bore = next(f.id for f in geo.faces if f.kind == "cylinder")
    run("fea.create_study", part="p_pieza")
    run("fea.set_fixture", faces=[bore], kind="slide")
    run("fea.set_load", faces=[face(geo, 0, 1)], value=100, direction="-y")
    info = rt.jobs.wait(run("fea.solve", quality="draft").id, 120)
    assert info.error["code"] == "not_held" and "avanzar en Z" in info.error["message"] and "girar alrededor de Z" in info.error["message"]
    assert info.error["details"]["faces_that_would_hold"], "sugiere qué caras frenarían el avance"
    top = face(geo, 2, 1)
    run("fea.set_load", faces=[top], value=10, direction="-z")
    again = rt.jobs.wait(run("fea.solve", quality="draft").id, 120).error["details"]["faces_that_would_hold"]
    assert again and top not in again, "la cara que recibe la carga no es un apoyo"
    run("fea.remove_condition", ids=[next(x["id"] for x in run("fea.list_studies")["studies"][0]["loads"] if x["faces"] == [top])])
    assert run("fea.set_load", load=run("fea.list_studies")["studies"][0]["loads"][0]["id"], direction="+y")
    run("fea.set_load", load=run("fea.list_studies")["studies"][0]["loads"][0]["id"], direction="-y")
    run("fea.set_fixture", faces=[face(geo, 0, -1)])
    r = job("fea.solve", quality="draft")
    assert r["equilibrium_error_percent"] < 0.01 and len(r["reactions"]) == 2
    assert sum(x["force"][1] for x in r["reactions"]) == pytest.approx(100, abs=0.05)


def test_cancel_stops_the_program(rt, run, bracket):
    info = run("fea.solve", quality="fine", converge=True)
    deadline = time.monotonic() + 60
    while (rt.jobs.get(info.id).progress or 0) < 0.02 and time.monotonic() < deadline:
        time.sleep(0.02)
    run("jobs.cancel", job=info.id)
    assert rt.jobs.wait(info.id, 20).status == "cancelled"
    assert not list((rt.home / "cache").glob("a3d-fea-*"))


@pytest.mark.parametrize("code", [0xC000012D, 0xC0000017, 0xC00000FD])
def test_running_out_of_memory_says_so(rt, tmp_path, monkeypatch, code):
    """Windows devuelve un número y CalculiX no llega a escribir nada."""
    from types import SimpleNamespace

    from agent3d.core.errors import A3DError
    from agent3d.plugins.fea import solver

    monkeypatch.setattr(solver, "write_inp", lambda *_: None)
    job = SimpleNamespace(progress=lambda *_: None, run_process=lambda *_, **__: (code, ""))
    with pytest.raises(A3DError) as caught:
        solver._solve(tmp_path / "ccx.exe", SimpleNamespace(model="linear", unload=False, nodes=[]), tmp_path, job, (0, 1), "x")
    assert caught.value.code == "out_of_memory" and "draft" in caught.value.hint


def test_a_job_without_memory_says_so(rt):
    def work(_):
        raise MemoryError

    info = rt.jobs.wait(rt.jobs.start("x", "x", work).id, 5)
    assert info.status == "failed" and info.error["code"] == "out_of_memory"
