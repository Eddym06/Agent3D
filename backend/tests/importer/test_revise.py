"""Otra versión del mismo STEP: cambia la forma y se queda lo que se había decidido."""

from __future__ import annotations

import pytest
from build123d import Box, Compound, Cylinder, Pos, export_step

from agent3d.plugins.assembly.bounds import world_bounds

from .test_importer import PRENSA, folder, load  # noqa: F401


def model(path, *, long=60.0, hole=20.0, extra=True, shift=0.0, new=False, pin_radius=4.0):
    """Placa con un agujero a `hole` mm del centro, un pasador dentro y, según el caso, una tapa y un pie."""
    plate = Box(long, 40, 10) - Pos(hole, 0, 0) * Cylinder(4.2, 20)
    pin = Cylinder(pin_radius, 30)
    lid, foot = Box(20, 20, 4), Box(8, 8, 8)
    items = [("Placa", plate, (shift, 0, 0)), ("Pasador", pin, (hole + shift, 0, 5))]
    items += [("Tapa", lid, (-20 + shift, 0, 7))] if extra else []
    items += [("Pie", foot, (-20 + shift, 0, -9))] if new else []
    children = []
    for label, shape, at in items:
        s = Pos(*at) * shape
        s.label = label
        children.append(s)
    export_step(Compound(label="Montaje", children=children), path)
    return path


@pytest.fixture
def ready(rt, run, folder, load):  # noqa: F811
    """Primera versión con material, junta, estudio, comentario y otro nombre."""
    load(model(folder / "montaje.step"))
    ids = {p.name: p.id for p in rt.project.document.parts.values()}
    run("parts.set_material", parts=list(ids.values()), material="steel")
    run("parts.rename", part=ids["Placa"], name="Placa base")
    joint = run("joints.create", type="revolute", parent=ids["Placa"], child=ids["Pasador"], origin=[20, 0, 0], axis=[0, 0, 1])["joint"]["id"]
    top = run("measure.entities", part=ids["Placa"], what="faces", near=[0, 0, 5], limit=1)["entities"][0]["face"]
    end = run("measure.entities", part=ids["Placa"], what="faces", near=[-30, 0, 0], limit=1)["entities"][0]["face"]
    run("fea.create_study", part=ids["Placa"], name="Carga")
    run("fea.set_fixture", faces=[end], kind="fixed")
    run("fea.set_load", faces=[top], kind="force", value=100, direction="-z")
    return ids, joint


def revise(rt, load, path, **params):  # noqa: F811
    job = load(path, mode="revise", **params)
    assert job.status == "done", job.error
    return job.result["revision"], rt.project.document


def test_grows_and_keeps_everything(rt, run, folder, load, ready):  # noqa: F811
    ids, joint = ready
    r, doc = revise(rt, load, model(folder / "montaje_v2.step", long=80))
    assert [x["name"] for x in r["updated"]] == ["Placa base"] and r["updated"][0]["size_after"][0] == pytest.approx(80, abs=0.01)
    assert not r["missing"] and not r["added"] and not r["suspect_joints"] and not r["faces_lost"]
    assert set(doc.parts) == set(ids.values()) and all(p.material == "steel" for p in doc.parts.values()) and joint in doc.joints
    # El estudio sigue a sus caras: el extremo se fue de x = -30 a x = -40.
    study = doc.ext["fea"]["studies"][0]
    faces = {f.id: f for f in doc.geometries[doc.parts[ids["Placa"]].geometry].faces}
    assert faces[study["fixtures"][0]["faces"][0]].center[0] == pytest.approx(-40, abs=0.01)
    assert faces[study["loads"][0]["faces"][0]].normal[2] == pytest.approx(1)
    run("project.undo")
    assert rt.project.document.geometries[rt.project.document.parts[ids["Placa"]].geometry].bbox_max[0] == pytest.approx(30, abs=0.01)


def test_new_gone_and_deleted(rt, folder, load, ready):  # noqa: F811
    ids, _ = ready
    path = model(folder / "montaje_v3.step", extra=False, new=True)
    r, doc = revise(rt, load, path)
    assert [x["name"] for x in r["added"]] == ["Pie"] and [x["name"] for x in r["missing"]] == ["Tapa"] and ids["Tapa"] in doc.parts
    r, doc = revise(rt, load, path, drop_missing=True)
    assert r["deleted"] == 1 and ids["Tapa"] not in doc.parts and not r["added"]


def test_whole_assembly_moves_with_its_joints(rt, folder, load, ready):  # noqa: F811
    _, joint = ready
    r, doc = revise(rt, load, model(folder / "montaje.step", shift=100))
    assert [x["moved_mm"] for x in r["moved"]] == pytest.approx([100] * 3, abs=1e-3) and not r["updated"] and not r["suspect_joints"]
    assert doc.joints[joint].origin[0] == pytest.approx(120)


def test_moved_hole_is_reported(rt, folder, load, ready):  # noqa: F811
    """El agujero y su pasador se corren 5 mm: la junta se queda sin eje y hay que decirlo."""
    r, _ = revise(rt, load, model(folder / "montaje.step", hole=15))
    assert r["suspect_joints"]


def test_same_file_changes_nothing(rt, load):  # noqa: F811
    """También en un proyecto guardado antes de recordar los orígenes: ahí se empareja por nombre."""
    load(PRENSA / "prensa.step", manifest=str(PRENSA / "prensa.json"))
    rt.edit("Como los de antes", lambda d: d.ext.pop("importer"))
    before = rt.project.document.model_copy(deep=True)
    r, doc = revise(rt, load, PRENSA / "prensa.step", manifest=str(PRENSA / "prensa.json"))
    assert r["unchanged"] == 14 and not r["added"] and not r["missing"] and not r["suspect_joints"] and r["joints_added"] == 0
    assert set(doc.joints) == set(before.joints) and [s.id for s in doc.steps] == [s.id for s in before.steps]
    assert {p.id: (p.name, p.material) for p in doc.parts.values()} == {p.id: (p.name, p.material) for p in before.parts.values()}


def test_other_design_is_refused(folder, load, ready):  # noqa: F811
    b = Box(3, 3, 3)
    b.label = "Otra cosa"
    export_step(b, folder / "otro.step")
    job = load(folder / "otro.step", mode="revise")
    assert job.status == "failed" and job.error["code"] == "revise_no_match"


def test_example_saved_with_other_origins(rt, run, load):  # noqa: F811
    """En prensa.a3d la palanca tiene su origen en otro punto que en el STEP: al actualizar no cambia de sitio en el mundo."""
    run("project.open", path=str(PRENSA / "prensa.a3d"))
    r, doc = revise(rt, load, PRENSA / "prensa.step")
    assert r["unchanged"] == 14 and len(doc.parts) == 14 and not r["added"] and not r["missing"] and not r["suspect_joints"]
    assert world_bounds(rt.project.geometry, [doc.parts["p_rod"]]) == (pytest.approx([104.05, -40, 33.05], abs=0.1), pytest.approx([109.95, 40, 38.95], abs=0.1))
