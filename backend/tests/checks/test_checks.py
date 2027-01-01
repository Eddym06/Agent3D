"""Requisitos: qué se cumple, qué no, y qué no se sabe."""

from __future__ import annotations

import pytest
from build123d import Box, Cylinder

from agent3d.core.models import Part, Pose
from agent3d.core.runtime import REPO


@pytest.fixture
def add(rt):
    def _add(pid, shape, pos=(0, 0, 0), material="steel"):
        geo = rt.project.geometry.add(shape, pid)

        def put(doc):
            doc.geometries[geo.id] = geo
            pose = Pose(position=pos)
            doc.parts[pid] = Part(id=pid, name=pid, geometry=geo.id, material=material, pose=pose, home=pose.model_copy())

        rt.edit("Añadir", put)

    return _add


@pytest.fixture
def check(rt, run):
    """Añade un requisito, comprueba y devuelve su fila."""

    def _check(**rule):
        cid = run("checks.add", rule=rule)["id"]
        return measure(rt, run, cid)

    return _check


def measure(rt, run, cid):
    info = rt.jobs.wait(run("checks.run").id, 120)
    assert info.status == "done", info.error
    return next(r for r in info.result["checks"] if r["id"] == cid)


def test_mass_and_size(rt, add, run, check):
    add("p_a", Box(100, 50, 20))  # 100 cm³ de acero: 0,785 kg
    assert check(kind="mass", max_kg=0.8)["status"] == "pass"
    over = check(kind="mass", max_kg=0.7)
    assert over["status"] == "fail" and over["value"] == pytest.approx(0.785, rel=0.01)
    assert check(kind="size", max_mm=[20, 100, 50])["status"] == "pass"  # En cualquier orden de ejes
    assert check(kind="size", max_mm=[20, 90, 50])["status"] == "fail"
    add("p_b", Box(5, 5, 5), pos=(0, 0, 50), material=None)
    row = next(r for r in run("checks.list")["checks"] if r["id"] == over["id"])
    assert row["status"] == "unknown" and "material" in row["text"]


def test_clearance_and_wall(add, check):
    add("p_buje", Box(30, 30, 20) - Cylinder(5.15, 30))
    add("p_eje", Cylinder(5, 60))
    good = check(kind="clearance", a="p_buje", b="p_eje", min_mm=0.15)
    assert good["status"] == "pass" and good["value"] == pytest.approx(0.15, abs=1e-3)
    assert check(kind="clearance", a="p_eje", b="p_buje", min_mm=0.2)["status"] == "fail"
    wall = check(kind="wall", part="p_buje", min_mm=12)
    assert wall["status"] == "fail" and wall["value"] == pytest.approx(9.85, abs=0.15)
    assert check(kind="wall", part="p_buje", min_mm=9)["status"] == "pass"


def test_clash_along_the_travel(rt, add, run, check):
    """Un carro libre donde está, que da con un tope a 30 mm: el choque se encuentra y se acota."""
    add("p_carro", Box(20, 20, 20))
    add("p_tope", Box(10, 20, 20), pos=(45, 0, 0))
    jid = run("joints.create", type="slider", child="p_carro", origin=[0, 0, 0], axis=[1, 0, 0], limits={"lower": -50, "upper": 50})["joint"]["id"]
    assert check(kind="no_clash", joints=[])["status"] == "pass"
    row = check(kind="no_clash")
    assert row["status"] == "fail" and row["joint"] == jid and row["at"] == pytest.approx(30, abs=0.4) and set(row["parts"]) == {"p_carro", "p_tope"}
    run("joints.update", joint=jid, limits={"lower": -50, "upper": 29})
    stale = next(r for r in run("checks.list")["checks"] if r["id"] == row["id"])
    assert stale["status"] == "unknown" and stale["before"] == "fail" and stale["needs"] == "checks.run"
    assert measure(rt, run, row["id"])["status"] == "pass"
    run("parts.set_color", parts=["p_carro"], color="#ff0000")  # No afecta a la medida
    assert next(r for r in run("checks.list")["checks"] if r["id"] == row["id"])["status"] == "pass"


def test_vise_travel(prensa, run, check):
    row = check(kind="no_clash")
    print(row["text"], row.get("clashes"), row.get("notes"))
    assert row["status"] in ("pass", "fail")


def test_strength_never_passes_without_a_fresh_result(rt, add, run, check, monkeypatch):
    add("p_a", Box(100, 10, 10))
    study = run("fea.create_study", part="p_a")["id"]
    row = check(kind="strength", study=study, min_factor=2)
    assert row["status"] == "unknown" and row["needs"] == "fea.solve"
    result = {"study": study, "stale": False, "draft": True, "factor": 5.0, "max_displacement": 0.1, "result": "res_1"}
    monkeypatch.setattr("agent3d.plugins.checks.listing", lambda _: [result])
    assert run("checks.list")["checks"][0]["status"] == "unknown"  # Un borrador no basta
    result["draft"] = False
    assert run("checks.list")["checks"][0]["status"] == "pass"
    result["factor"] = 1.9
    assert run("checks.list")["checks"][0]["status"] == "fail"
    run("fea.delete_study", study=study)
    assert run("checks.list")["checks"][0]["status"] == "unknown"


def test_edit_undo_save(rt, add, run):
    add("p_a", Box(10, 10, 10))
    cid = run("checks.add", rule={"kind": "mass", "max_kg": 1}, why="Lo pide el cliente")["id"]
    run("checks.update", check=cid, rule={"kind": "mass", "max_kg": 2})
    path = run("project.save", path="req.a3d")["path"]
    run("checks.remove", check=cid)
    assert run("checks.list")["checks"] == []
    run("project.undo")
    run("project.save")
    run("project.open", path=path)
    (row,) = run("checks.list")["checks"]
    assert row["rule"]["max_kg"] == 2 and row["why"] == "Lo pide el cliente"


def test_bad_rules(rt, add):
    add("p_a", Box(10, 10, 10))
    for rule, code in [({"kind": "wall", "part": "p_x", "min_mm": 1}, "part_not_found"), ({"kind": "clearance", "a": "p_a", "b": "p_a", "min_mm": 1}, "params_invalid"),
                       ({"kind": "no_clash", "joints": ["j_x"]}, "joint_not_found"), ({"kind": "strength", "study": "st_x", "min_factor": 2}, "study_not_found"),
                       ({"kind": "otra"}, "params_invalid")]:
        assert rt.bus.execute("checks.add", {"rule": rule}).error["code"] == code


def test_travel_without_writing_a_check(prensa, run):
    """La prensa se recorre en una llamada: dice qué choca y desde dónde, y no deja nada movido ni guardado."""
    still = prensa.jobs.wait(run("parts.check_collisions").id, 60).result
    assert "travel" in still["only_here"], "quieta avisa de que no ha mirado el recorrido"
    before = prensa.project.document.model_dump_json()
    out = prensa.jobs.wait(run("parts.check_collisions", travel=True, contacts=False).id, 120)
    assert out.status == "done", out.error
    assert out.result["overlaps"] == 0, "donde está no choca"
    hit = next(c for c in out.result["travel"]["clashes"] if {c["a"], c["b"]} == {"p_spindle", "p_bracket"})
    assert out.result["travel"]["clear"] is False and hit["unit"] == "mm" and -25 < hit["at"] < -23
    assert prensa.project.document.model_dump_json() == before


def test_travel_is_clear_only_if_everything_moved(rt, add, run):
    add("p_carro", Box(20, 20, 20))
    add("p_tope", Box(10, 20, 20), pos=(45, 0, 0))
    jid = run("joints.create", type="slider", child="p_carro", origin=[0, 0, 0], axis=[1, 0, 0], limits={"lower": -10, "upper": 20})["joint"]["id"]
    look = lambda: rt.jobs.wait(run("parts.check_collisions", travel=True).id, 60).result["travel"]  # noqa: E731
    assert look()["clear"] is True
    run("joints.delete", joints=[jid])
    assert look()["clear"] is None, "sin juntas no se ha recorrido nada"


def test_the_vise_of_the_examples_closes_without_touching_anything(rt, run):
    """Cerraba 8 mm antes de tiempo: la cabeza del husillo topaba con el soporte. Y la palanca bajaba de la mesa."""
    run("project.open", path=str(REPO / "examples" / "prensa" / "prensa.a3d"))
    out = rt.jobs.wait(run("parts.check_collisions", travel=True, contacts=False).id, 120)
    assert out.status == "done", out.error
    assert out.result["overlaps"] == 0 and out.result["travel"]["clear"] is True, out.result["travel"]
    doc = rt.project.document
    jaw, knob = doc.joints["j_jaw"], doc.parts["p_knob_1"].home.position
    plates = doc.parts["p_plate_m"].home.position[0] - doc.parts["p_plate_f"].home.position[0] - 6
    assert jaw.limits.lower == -plates, "cierra del todo"
    assert knob[2] - abs(knob[1]) - 7 > 0, "la palanca da la vuelta sin tocar la mesa"
