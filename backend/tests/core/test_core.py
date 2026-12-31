from __future__ import annotations

import json
import os
import time
import zipfile
from pathlib import Path

import numpy as np
import pytest
from build123d import Box, Cylinder, Pos
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from agent3d.api.app import create_app
from agent3d.contracts import write_contracts
from agent3d.core.bus import Params, command, registry
from agent3d.core.errors import A3DError
from agent3d.core.geometry import GeometryStore, MeshData
from agent3d.core.models import Limits, Pose
from agent3d.core.project import Project
from agent3d.core.runtime import REPO

SAMPLE = REPO / "examples" / "prensa" / "prensa.a3d"


class _Sleep(Params):
    seconds: float = 5


@command("test.sleep", "Esperar", job=True)
def _sleep(ctx, p: _Sleep):
    """Trabajo de prueba."""
    end = time.monotonic() + p.seconds
    while time.monotonic() < end:
        ctx.job.progress(None, "esperando")
        time.sleep(0.01)
    return {"slept": p.seconds}


@command("test.danger", "Peligroso", confirm="Esto borra cosas.")
def _danger(ctx):
    """Comando de prueba con confirmación."""
    return "hecho"


@command("test.break", "Romper", kind="edit")
def _break(ctx):
    """Deja el documento incoherente."""
    next(iter(ctx.doc.parts.values())).geometry = "nada"


def test_mesh_is_closed_and_outward():
    store = GeometryStore()
    g = store.add(Box(60, 40, 8) - Cylinder(5, 8), "placa")
    m = store.mesh(g.id, "fine")
    p, t = m.positions.astype(float), m.triangles
    volume = np.einsum("ij,ij->i", p[t[:, 0]], np.cross(p[t[:, 1]], p[t[:, 2]])).sum() / 6
    assert volume == pytest.approx(g.volume, rel=2e-3)
    assert sum(c for _, _, c in m.faces) == len(m.indices)
    hole = next(f for f in g.faces if f.kind == "cylinder")
    assert hole.radius == pytest.approx(5)
    again = MeshData.decode(m.encode())
    assert np.array_equal(again.indices, m.indices) and again.faces == m.faces


def test_face_ids_survive_unrelated_change():
    store = GeometryStore()
    a = store.add(Box(60, 40, 8))
    b = store.add(Box(60, 40, 8) - Pos(10, 0, 0) * Cylinder(3, 8))
    ids_a, ids_b = {f.id for f in a.faces}, {f.id for f in b.faces}
    assert len(ids_a) == 6
    assert len(ids_a & ids_b) == 4  # Las 4 laterales no cambian; arriba y abajo pierden área.


def test_mesh_decode_rejects_garbage():
    for raw in (b"", b"A3DM", b"A3DM" + b"\xff" * 40):
        with pytest.raises(A3DError):
            MeshData.decode(raw)


def test_roundtrip_keeps_everything(prensa, run, tmp_path):
    before = prensa.project.document
    run("project.rename", name="Copia")
    saved = run("project.save", path="copia.a3d")
    again = Project.load(prensa.resolve(saved["path"], suffixes=(".a3d",)))
    after = again.document
    assert after.name == "Copia"
    assert after.parts == before.parts and after.joints == before.joints and after.steps == before.steps
    for gid, g in before.geometries.items():
        h = after.geometries[gid]
        assert [f.id for f in h.faces] == [f.id for f in g.faces]
        assert h.volume == pytest.approx(g.volume, rel=1e-6)


def test_undo_redo(prensa, run):
    run("project.rename", name="A")
    run("project.rename", name="B")
    assert run("project.undo") == {"undone": "Renombrar proyecto"}
    assert prensa.project.document.name == "A"
    run("project.redo")
    assert prensa.project.document.name == "B"
    run("project.undo")
    run("project.rename", name="C")
    assert not prensa.bus.execute("project.redo").ok


def test_broken_edit_is_discarded(prensa):
    rev = prensa.project.revision
    res = prensa.bus.execute("test.break")
    assert not res.ok and res.error["code"] == "document_invalid"
    assert prensa.project.revision == rev
    assert all(p.geometry != "nada" for p in prensa.project.document.parts.values())


def test_validation_errors_are_readable(rt):
    res = rt.bus.execute("project.rename", {"nombre": "x"})
    assert res.error["code"] == "params_invalid" and res.error["details"]
    assert rt.bus.execute("no.existe").error["code"] == "command_not_found"


def test_unsaved_guard_and_confirmation(prensa, run):
    run("project.rename", name="X")
    assert prensa.bus.execute("project.new").error["code"] == "unsaved_changes"
    run("project.new", discard=True)
    assert prensa.bus.execute("test.danger", actor="agent").error["code"] == "confirmation_required"
    assert prensa.bus.execute("test.danger", actor="agent", confirmed=True).ok
    assert prensa.bus.execute("test.danger", actor="human").ok


def test_job_cancel(rt, run):
    job = run("test.sleep")
    run("jobs.cancel", job=job.id)
    assert rt.jobs.wait(job.id, 3).status == "cancelled"
    ok = run("test.sleep", seconds=0.01)
    assert rt.jobs.wait(ok.id, 3).result == {"slept": 0.01}


def test_process_dies_on_cancel(rt, tmp_path):
    import sys

    info = rt.jobs.start("x", "x", lambda c: c.run_process([sys.executable, "-c", "import time; time.sleep(60)"], cwd=tmp_path))
    time.sleep(0.3)
    t = time.monotonic()
    rt.jobs.cancel(info.id)
    assert rt.jobs.wait(info.id, 5).status == "cancelled" and time.monotonic() - t < 4


def test_paths_are_confined(rt):
    # Fuera de Windows, «C:/…» es un nombre relativo: cae dentro de la carpeta de proyectos y no hay nada que prohibir.
    for bad in ("../../x.a3d", "/etc/x.a3d", *(["C:/Windows/x.a3d"] if os.name == "nt" else [])):
        assert rt.bus.execute("project.open", {"path": bad}).error["code"] == "path_forbidden"
    assert rt.bus.execute("project.open", {"path": "x.exe"}).error["code"] == "file_type"


@pytest.mark.parametrize("case", ["not_zip", "traversal", "no_manifest", "bad_json", "newer", "no_step", "dangling"])
def test_hostile_projects(rt, prensa_file, case):
    target = rt.home / "proyectos" / "malo.a3d"
    if case == "not_zip":
        target.write_bytes(b"hola")
    else:
        with zipfile.ZipFile(prensa_file) as src, zipfile.ZipFile(target, "w") as dst:
            for item in src.namelist():
                data = src.read(item)
                if item == "manifest.json":
                    if case == "no_manifest":
                        continue
                    m = json.loads(data)
                    if case == "newer":
                        m["version"] = 99
                    if case == "dangling":
                        m["document"]["joints"]["j_jaw"]["child"] = "p_nada"
                    data = b"{" if case == "bad_json" else json.dumps(m).encode()
                if item == "geometria.step" and case == "no_step":
                    continue
                dst.writestr(item, data)
            if case == "traversal":
                dst.writestr("../fuera.txt", "x")
    code = {"not_zip": "a3d_corrupt", "traversal": "a3d_unsafe", "no_manifest": "a3d_corrupt", "bad_json": "a3d_corrupt",
            "newer": "a3d_newer", "no_step": "a3d_corrupt", "dangling": "document_invalid"}[case]
    assert rt.bus.execute("project.open", {"path": "malo.a3d"}).error["code"] == code
    assert rt.project.document.parts == {}


def test_model_rules():
    with pytest.raises(ValueError):
        Limits(lower=2, upper=1)
    with pytest.raises(ValueError):
        Pose(quat=(0, 0, 0, 0))
    assert Pose(quat=(0, 0, 0, 2)).quat == (0, 0, 0, 1)


def test_contracts_are_current():
    assert write_contracts(check=True) == 0


def test_every_command_is_documented():
    names = [s.tool_name for s in registry.all()]
    assert len(names) == len(set(names))
    for s in registry.all():
        assert len(s.tool_name) <= 64 and len(s.description) > 10
        s.schema()
        for ex in s.examples:
            s.params.model_validate(ex)


def test_http_and_events(rt):
    with TestClient(create_app(rt)) as c:
        assert c.get("/api/health").json()["ok"]
        with c.websocket_connect("/api/events") as ws:
            assert ws.receive_json()["type"] == "hello"
            r = c.post("/api/commands/project.open", json={"params": {"path": str(SAMPLE)}, "client": "t"}).json()
            assert r["ok"] and r["result"]["parts"] == 14
            assert ws.receive_json()["type"] == "project.opened"
            assert ws.receive_json()["type"] == "command.done"
            c.post("/api/commands/project.rename", json={"params": {"name": "Z"}})
            patch = ws.receive_json()
            assert patch["type"] == "document.patch" and patch["data"]["patch"] == {"name": "Z"}
        gid = next(iter(c.get("/api/state").json()["document"]["geometries"]))
        assert c.get(f"/api/geometry/{gid}/mesh").content[:4] == b"A3DM"
        assert c.get("/api/geometry/zzz/mesh").status_code == 404
        up = c.post("/api/files", files={"file": ("../../a b.step", b"x")}).json()
        assert up["path"].startswith(str(rt.home)) and up["name"] == "a b.step"
        assert c.post("/api/files", files={"file": ("a.exe", b"x")}).status_code == 400
        assert c.post("/api/files", files={"file": ("placa.kicad_pcb", b"x")}).json()["name"] == "placa.kicad_pcb"
        assert c.get("/api/files/../manifest.json").status_code == 404
        assert c.get("/api/state", headers={"origin": "https://malo.example"}).status_code == 403
        assert c.get("/api/state", headers={"host": "malo.example"}).status_code == 403
        # Otra página de este mismo equipo tampoco manda: solo la que sirve Agent3D, en su puerto.
        here = {"host": "127.0.0.1:8130"}
        body = {"params": {"name": "Ajeno"}}
        for origin in ("http://127.0.0.1:50123", "http://localhost:8130", "http://127.0.0.1", "null", "http://127.0.0.1:x"):
            assert c.post("/api/commands/project.rename", json=body, headers={**here, "origin": origin}).status_code == 403, origin
            for route in ("/api/events", "/api/x/motion/live"):
                with pytest.raises(WebSocketDisconnect), c.websocket_connect(route, headers={**here, "origin": origin}) as ws:
                    ws.receive_json()
        assert c.post("/api/commands/project.rename", json=body, headers={**here, "origin": "http://127.0.0.1:8130"}).json()["ok"]


@pytest.mark.skipif(os.name != "nt", reason="rutas de red de Windows")
def test_network_folders_are_refused_without_asking_them(rt, tmp_path):
    begun = time.monotonic()
    for bad in ("\\\\203.0.113.7\\x\\a.a3d", "//203.0.113.7/x/a.a3d", "\\\\?\\UNC\\203.0.113.7\\x\\a.a3d", "\\\\203.0.113.7"):
        assert rt.bus.execute("project.open", {"path": bad}).error["code"] == "path_forbidden", bad
        assert rt.bus.execute("electronics.import_board", {"path": bad}).error["code"] == "path_forbidden", bad
    assert time.monotonic() - begun < 2
    rt.roots.append(Path("//equipo/compartida"))
    assert not rt.remote(Path("//equipo/compartida/robot/a.a3d")) and rt.remote(Path("//equipo/compartida/../otra/a.a3d"))


def test_broken_uploads_are_not_offered_as_recent(rt, run):
    folder = rt.home / "subidas" / "u_rota"
    folder.mkdir(parents=True)
    for name, data in (("roto.step", b"hola"), ("roto.a3d", b"hola"), ("vacio.stl", b""), ("bueno.step", b"ISO-10303-21;\nHEADER;")):
        (folder / name).write_bytes(data)
    names = {f["name"] for f in run("project.list_files") if Path(f["path"]).parent == folder}
    assert names == {"bueno.step"}


def test_opening_a_project_releases_what_the_plugins_kept(rt, run):
    from agent3d.plugins.fea import fast, mesh
    from agent3d.plugins.forge import engine

    engine.CACHE.put("x", engine.State(body=None))
    fast._last = ("x", None)
    mesh._SURFACES[("x",)] = None
    run("project.open", path=str(REPO / "examples" / "prensa" / "prensa.a3d"))
    assert "x" not in engine.CACHE.data and fast._last is None and ("x",) not in mesh._SURFACES


def test_old_meshes_leave_when_they_do_not_fit(monkeypatch):
    store = GeometryStore()
    ids = [store.add(Box(10 + i, 10, 10)).id for i in range(3)]
    size = store._mesh_size(store.mesh(ids[0]))
    monkeypatch.setattr(store, "_MESH_MAX_BYTES", int(size * 2.5))
    store._meshes.clear()
    store._mesh_bytes = 0
    for g in (ids[0], ids[1], ids[0], ids[2]):  # La primera se vuelve a usar: sale la segunda
        store.mesh(g)
    assert [k[0] for k in store._meshes] == [ids[0], ids[2]]
    assert len(store.mesh(ids[1]).positions) and store._mesh_bytes == sum(map(store._mesh_size, store._meshes.values()))


def test_a_rounded_edge_shines_evenly():
    """La luz y los reflejos siguen a la normal de cada vértice: a la misma altura de un canto redondeado tiene que ser la misma."""
    from build123d import Axis, Cylinder, Location, fillet

    from agent3d.core.geometry import _face_table, tessellate

    lid = Cylinder(37, 7)
    for shape, middle in ((fillet(lid.edges().group_by(Axis.Z)[-1], 2), (0, 0, 0)), (fillet(lid.edges().group_by(Axis.Z)[0], 2).moved(Location((5, 6, 7), (180, 0, 0))), (5, 6, 7))):
        mesh = tessellate(shape, _face_table(shape, None))
        p = mesh.positions - middle
        edge = (p[:, 2] > 1.6) & (p[:, 2] < 3.4)
        assert edge.sum() > 100
        out = np.linalg.norm(p[edge, :2], axis=1) - 35
        want = np.column_stack([p[edge, :2] / np.linalg.norm(p[edge, :2], axis=1, keepdims=True) * (out / 2)[:, None], (p[edge, 2] - 1.5) / 2])
        assert np.degrees(np.arccos(np.clip((mesh.normals[edge] * want).sum(1), -1, 1))).max() < 0.5
        assert np.allclose(np.linalg.norm(mesh.normals, axis=1), 1, atol=1e-3)
