"""Qué se ve y qué se guarda, con resultados fabricados: no hacen falta los programas de cálculo."""

import numpy as np
import pytest
from build123d import Box, Sphere

from agent3d.plugins.fea import mesh as msh
from agent3d.plugins.fea import results
from agent3d.plugins.fea import run as fea
from agent3d.plugins.fea.mesh import _straighten, min_jacobian

NODES = np.array([[0, 0, 0], [2, 0, 0], [0, 2, 0], [0, 0, 2], [1, 0, 0], [1, 1, 0], [0, 1, 0], [0, 0, 1], [1, 0, 1], [0, 1, 1.0]])
TETS = np.arange(10)[None]


@pytest.fixture
def save(rt, add):
    def _save(rid, part, created, *, kind=None, factor=None, batch=None):
        if part not in rt.project.document.parts:
            add(Box(10, 10, 10), pid=part, name=part)
        summary = {"part": part, "factor": factor, "max_von_mises": {"value": 5.0}, "study": None, **({"kind": kind} if kind else {}), **({"modes": []} if kind else {})}
        head = {"id": rid, "title": rid, "created": created, "design": "", "geometry": "", "definition": {"part": part}, "summary": summary, **({"batch": batch} if batch else {})}
        fields = [] if kind else [("von_mises", "MPa", np.arange(10.0))]
        shapes = [("Modo 1", 10.0, "Hz", NODES)] if kind else None
        rt.project.results[results.PREFIX + rid] = results.encode(head, NODES, 0 * NODES, fields, np.array([[0, 1, 2, 4, 5, 6]]), np.zeros(1, int), ["f"], shapes=shapes)

    return _save


def test_all_the_parts_of_a_motion_one_of_them_or_another_kind(rt, run, save):
    save("res_a", "p_a", 1, factor=3.0, batch="lote_1")
    save("res_b", "p_b", 2, factor=0.5, batch="lote_1")
    save("res_c", "p_c", 3, factor=9.0, batch="lote_1")
    save("res_m", "p_a", 4, kind="modes")
    run("fea.show", result="res_m")
    assert run("fea.show", kind="stress")["result"] == "res_a"  # la misma pieza
    save("res_s", "p_a", 5, factor=2.0)
    every = run("fea.show", all=True)
    assert (every["result"], every["all"], every["kind"], every["visible"]) == ("res_b", True, "stress", True)
    one = run("fea.show", part="p_a")
    assert (one["result"], one["all"]) == ("res_a", False)  # la del mismo cálculo, no la última
    vibration = run("fea.show", kind="modes")
    assert (vibration["result"], vibration["shape"], vibration["all"]) == ("res_m", 1, False)
    assert run("fea.show", kind="stress")["result"] == "res_s"
    missing = run("fea.show", kind="buckling")
    assert missing["result"] is None and missing["kind"] == "buckling"
    bad = rt.bus.execute("fea.show", {"part": "p_nada"})
    assert not bad.ok and bad.error["code"] == "part_not_found"
    assert run("fea.show", result="res_c")["all"] is False


def test_part_without_a_result_and_no_motion_at_all(rt, run, add, save):
    save("res_s", "p_a", 1, factor=2.0)
    add(Box(5, 5, 5), pid="p_sin", name="Sin")
    lone, none = rt.bus.execute("fea.show", {"part": "p_sin"}), rt.bus.execute("fea.show", {"all": True})
    assert lone.error["code"] == none.error["code"] == "result_not_found"
    assert lone.error["details"]["with_results"] == ["p_a"]


def test_a_motion_is_kept_or_dropped_whole(rt, save):
    kept = lambda: sorted(k.removeprefix(results.PREFIX) for k in rt.project.results if k.startswith(results.PREFIX))  # noqa: E731
    for i in range(12):
        save(f"res_1{i:02}", "p_a", i, batch="lote_1")
    fea.prune(rt)
    assert len(kept()) == 12
    for i in range(12):
        save(f"res_2{i:02}", "p_a", 100 + i, batch="lote_2")
    fea.prune(rt)
    assert len(kept()) == 24
    save("res_900", "p_a", 900)
    fea.prune(rt)
    assert len(kept()) == 13 and not [k for k in kept() if k.startswith("res_1")]
    for i in range(9):
        save(f"res_8{i:02}", "p_a", 1000 + i)
    fea.prune(rt)
    assert len(kept()) == fea.KEEP


def test_a_few_twisted_elements_are_straightened_without_gmsh():
    many = np.concatenate([NODES + [5 * i, 0, 0] for i in range(40)])
    tets = np.arange(400).reshape(40, 10)
    many[4] = [1, 1.6, 0.9]  # el punto medio de un lado, muy fuera de su sitio: el elemento queda del revés
    assert min_jacobian(many, tets) < 0
    fixed = _straighten(many, tets, 0.1)
    assert fixed is not None and min_jacobian(fixed, tets) > 0.99
    assert np.array_equal(fixed[10:], many[10:])
    assert _straighten(many[:10], tets[:1], 0.1) is None  # si son demasiados, que lo haga Gmsh


@pytest.mark.usefixtures("_tools")
def test_meshing_does_not_get_stuck_smoothing(rt, add, tmp_path, monkeypatch):
    """Una bola con elementos gruesos sale con lados torcidos: se enderezan esos y no hace falta el alisado, que tardaba minutos."""
    from agent3d.plugins.fea import tools

    geo = add(Sphere(10) - Sphere(8.5), pid="p_bola")
    asked = []
    write = msh.write_geo
    monkeypatch.setattr(msh, "write_geo", lambda *a, **k: (asked.append(k.get("smooth", False)), write(*a, **k))[1])
    gmsh, _ = tools.require(rt.home)

    class Job:
        def run_process(self, args, *, cwd, env=None, timeout=0):
            import os
            import subprocess

            done = subprocess.run(args, cwd=cwd, env={**os.environ, **env}, capture_output=True, text=True, timeout=60, check=False)
            return done.returncode, done.stdout

        def check(self):
            pass

    mesh = msh.tetrahedralize(gmsh.path, rt.project.geometry, geo, "draft", tmp_path, Job())
    assert min_jacobian(mesh.nodes, mesh.tets) > 0 and not any(asked)
