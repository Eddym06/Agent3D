"""Casos de borde que un uso corriente encuentra: datos raros, archivos tocados a mano y sesiones largas."""

from __future__ import annotations

import json
import os
import zipfile
from pathlib import Path

import numpy as np
import pytest
from build123d import Box

from agent3d.core.bus import Params, command
from agent3d.core.models import Part, Pose

PLATE = """forgedown 1
part "Placa" {
  param ancho = 60 mm
  base = add box [ancho, 40 mm, 4 mm] at [0, 0, 0]
  taladro = cut cylinder d 10 mm h 20 mm at [20, 0, -5] mm
}"""


@pytest.fixture
def fail(rt):
    def _fail(name, **params):
        res = rt.bus.execute(name, params)
        info = rt.jobs.wait(res.job.id, 60) if res.job else None
        assert info.status == "failed" if info else not res.ok, res.result
        return info.error if info else res.error

    return _fail


def test_a_hole_says_where_its_axis_is(run):
    part = run("forge.create", source=PLATE)["part"]
    run("parts.move", parts=[part], translate=[100, 0, 0])
    [hole] = run("measure.entities", part=part, what="faces", kinds=["cylinder"])["entities"]
    assert hole["center"][:2] == pytest.approx([120, 0]) and hole["diameter_mm"] == 10 and 0 <= hole["center"][2] <= 4


def test_joints_take_empty_as_ground_and_refuse_a_null_axis(rt, run, fail):
    part = run("forge.create", source=PLATE)["part"]
    joint = run("joints.create", type="revolute", child=part, parent="", origin=[20, 0, 0], axis=[0, 0, 1])["joint"]["id"]
    assert rt.project.document.joints[joint].parent is None
    run("joints.update", joint=joint, parent="")
    for bad in ({"axis": [0, 0, 0]}, {"axis2": [0, 0, 0]}):
        assert fail("joints.update", joint=joint, **bad)["code"] == "joint_axis"


def test_a_tolerance_the_kernel_cannot_take_is_refused(run, fail):
    run("forge.create", source=PLATE)
    assert fail("export.model", tolerance_mm=1e-9)["code"] == "params_invalid"


def test_the_memory_of_forgotten_shapes_is_released(rt, run):
    part = run("forge.create", source=PLATE)["part"]
    store = rt.project.geometry
    for k in range(8):
        run("forge.edit", part=part, params={"ancho": 61 + k})
    doc = rt.project.document
    assert set(doc.geometries) == {doc.parts[part].geometry}, "el documento no arrastra las formas anteriores"
    assert len(store.ids()) == 9 and rt.project.tidy(idle=0) == 0, "el historial aún puede volver a todas"
    run("project.undo")
    assert rt.project.document.parts[part].geometry in rt.project.document.geometries
    run("versions.save", name="esta")
    kept = rt.project.document.parts[part].geometry
    run("forge.edit", part=part, params={"ancho": 90})
    rt.project._undo.clear()
    rt.project._redo.clear()
    assert rt.project.tidy(idle=600) == 0, "lo recién usado puede estar en un cálculo a medias"
    rt.project.tidy(idle=0)
    assert set(store.ids()) == {kept, rt.project.document.parts[part].geometry}
    run("versions.restore", version=run("versions.list")[0]["id"])
    assert store.mesh(rt.project.document.parts[part].geometry).triangles.size


def test_a_file_with_damaged_plugin_data_opens_and_says_what_was_lost(rt, run, tmp_path):
    run("forge.create", source=PLATE)
    good = run("project.save")["path"]
    bad = rt.home / "proyectos" / "tocado.a3d"
    with zipfile.ZipFile(good) as a, zipfile.ZipFile(bad, "w") as b:
        for name in a.namelist():
            data = a.read(name)
            if name == "manifest.json":
                manifest = json.loads(data)
                manifest["document"]["ext"] |= {"fea": {"studies": 5}, "checks": {"items": []}, "scenes": {"items": 7}, "print": {"include": 4}}
                data = json.dumps(manifest).encode()
            b.writestr(name, data)
    out = run("project.open", path=str(bad))
    assert out["parts"] == 1 and set(out["damaged"]) == {"fea.studies", "checks.items", "scenes.items", "print.include"}
    for name in ("fea.list_studies", "checks.list", "scenes.list", "print.parts"):
        run(name)
    assert rt.project.dirty and "damaged" not in run("project.open", path=good, discard=True)


def test_a_spoiled_result_or_version_does_not_lock_the_whole_design(rt, run):
    """Un byte cambiado en un resultado de simulación, que se puede repetir, impedía abrir el proyecto entero."""
    run("forge.create", source=PLATE)
    run("versions.save", name="una")
    rt.project.results["fea/res_x"] = os.urandom(4000)
    good = run("project.save")["path"]
    raw = bytearray(Path(good).read_bytes())
    lost = []
    with zipfile.ZipFile(good) as z:
        for i in z.infolist():
            if i.filename.startswith("resultados/") or i.filename.startswith("versiones/v_"):
                at = i.header_offset + 30 + len(i.filename) + i.compress_size // 2
                raw[at:at + 20] = bytes(b ^ 0xFF for b in raw[at:at + 20])
                lost.append(i.filename)
    bad = rt.home / "proyectos" / "tocado.a3d"
    bad.write_bytes(raw)
    out = run("project.open", path=str(bad))
    assert len(lost) >= 2 and sorted(out["damaged"]) == sorted(lost) and out["parts"] == 1
    assert rt.project.dirty and "fea/res_x" not in rt.project.results


def test_a_save_that_fails_says_why_and_keeps_the_work(rt, run, monkeypatch):
    run("forge.create", source=PLATE)
    first = run("project.save", path="buena.a3d")["path"]
    for name in ("caja:1.a3d", "¿cuál?.a3d", "a\0b.a3d"):
        error = rt.bus.execute("project.save", {"path": name}).error
        assert error["code"] == "file_name" and error["hint"]
    if os.name == "nt":
        assert rt.bus.execute("project.save", {"path": "x" * 300 + ".a3d"}).error["code"] == "save_failed"

    def full(*args):
        raise OSError(28, "No space left on device")

    before = Path(first).read_bytes()
    run("project.rename", name="Otra")
    monkeypatch.setattr("agent3d.core.project.os.replace", full)
    error = rt.bus.execute("project.save", {}).error
    assert error["code"] == "save_failed" and "sigue abierto" in error["hint"]
    assert rt.project.dirty and Path(first).read_bytes() == before and not list(Path(first).parent.glob("*.tmp"))


class _Late(Params):
    pass


@command("test.late", "Llegar tarde", job=True)
def _late(ctx, p: _Late):
    """Termina cuando ya hay otro proyecto abierto."""
    ctx.app.bus.execute("project.new", {"discard": True})
    ctx.commit(lambda doc: setattr(doc, "name", "Del otro"))


def test_a_late_result_never_lands_on_another_project(rt, fail):
    assert fail("test.late")["code"] == "project_changed" and rt.project.document.name == "Sin título"


def test_merging_two_changes_keeps_a_shape_the_other_dropped(rt):
    """Una duplica una pieza mientras otra le cambia la forma: la copia sigue teniendo la suya."""
    from agent3d.core.project import check_document, clone_document
    from agent3d.core.sharing import merge

    a, b = (rt.project.geometry.add(Box(k, 10, 10), str(k)) for k in (10, 20))

    def add(doc, pid, g):
        doc.geometries[g.id] = g
        doc.parts[pid] = Part(id=pid, name=pid, geometry=g.id, pose=Pose(), home=Pose())

    rt.edit("base", lambda doc: add(doc, "p_1", a))
    base = rt.project.document
    mine = clone_document(base)
    add(mine, "p_2", a)
    rt.edit("otra", lambda doc: add(doc, "p_1", b))
    assert a.id not in rt.project.document.geometries
    joined, _ = merge(base, mine, rt.project.document, clone_document)
    check_document(joined)
    assert np.isclose(joined.geometries[joined.parts["p_2"].geometry].bbox_max[0], 5)
