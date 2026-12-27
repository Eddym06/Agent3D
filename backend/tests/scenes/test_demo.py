"""Demo en vivo: propuesta automática, objetos con física, botones y cifras."""

from __future__ import annotations

import pytest

from agent3d.plugins.motion.live import _open


@pytest.fixture
def close(rt):
    yield
    if rt in _open:
        _open[rt].end("prueba")


@pytest.fixture
def vise(prensa, job, close):
    return job("scenes.demo")


def test_old_place_and_unknown_place(vise, run):
    from pydantic import ValidationError

    from agent3d.plugins.scenes.demo import DemoData

    data = run("scenes.demo_get")
    for key in ("place", "id", "author", "changed"):
        data.pop(key)
    assert DemoData.model_validate(data).place == "workshop"
    with pytest.raises(ValidationError):
        DemoData.model_validate({**data, "props": [{**data["props"][0], "model": "missing"}]})


def meters(run):
    return run("motion.live_read", seconds=0.4)["meters"]


def test_vise_holds_the_block(vise, run, rt):
    """Apretar sujeta el taco: el tirón de 150 N no lo saca. Al aflojar, sale."""
    assert [b["id"] for b in vise["buttons"]] == ["tighten", "pull"] and vise["assumptions"]
    start = meters(run)
    assert start["force"] < 5
    shut = run("scenes.demo_press", button="tighten")
    assert not shut["reversed"] and "tighten" in shut["on"]
    now = meters(run)
    print("\nApriete:", now, "partida:", start)
    assert now["force"] == pytest.approx(800, rel=0.1) and now["gap"] < start["gap"] - 2
    held = run("scenes.demo_press", button="pull")
    assert held["held"] and held["peak_pull_N"] == pytest.approx(150, rel=0.05)
    assert run("scenes.demo_press", button="tighten")["reversed"]
    out = run("scenes.demo_press", button="pull")
    assert not out["held"]
    assert not [m for m in out["moved"] if m["part"] == "p_base"]


def test_the_screw_turns_with_the_jaw(vise, run):
    """La palanca da vueltas al apretar: 2 mm por vuelta."""
    before = {j["id"]: j["value"] for j in run("motion.live_read", seconds=0.2)["joints"]}
    after = {j["id"]: j["value"] for j in run("scenes.demo_press", button="tighten")["joints"]}
    jaw, turn = after["j_jaw"] - before["j_jaw"], after["j_spindle"] - before["j_spindle"]
    assert abs(turn) > 300 and abs(turn) / 360 * 2 == pytest.approx(abs(jaw), rel=0.05)


def test_a_hard_pull_on_the_handle_crushes_nothing(vise, run):
    """La palanca multiplica: 150 N en ella no pueden meter una mordaza dentro de la otra."""
    for to in ([110, 60, 0], [110, 0, -30], [110, -60, 40], [110, 0, 90]) * 4:
        out = run("motion.live_pull", part="p_knob_2", to=to, seconds=0.4, strength=150, hold=True)
        jaw = next(j["value"] for j in out["joints"] if j["id"] == "j_jaw")
        assert -7.5 < jaw < 32, out["joints"]
        assert not out["passed_through"]
        assert out["meters"]["force"] < 2500
    run("motion.live_release")
    run("motion.live_control", action="reset")
    assert run("motion.live_read", seconds=0.2)["meters"]["gap"] == pytest.approx(32, abs=0.3)


def test_props_rest_fall_and_stay_out_of_the_document(vise, run, rt):
    parts = set(rt.project.document.parts)
    rest = run("motion.live_read", seconds=1.5)
    assert not rest.get("broken")
    assert not [m for m in rest["moved"] if m["moved_mm"] > 8], rest["moved"]
    up = run("motion.live_pull", part="screwdriver", by=[0, 0, 150], seconds=1, hold=True, steady=True)
    lifted = next(m for m in up["moved"] if m["part"] == "screwdriver")
    assert lifted["moved_mm"] == pytest.approx(150, abs=12) and lifted["turned_deg"] < 6
    run("motion.live_release")
    down = run("motion.live_read", seconds=1)
    assert next(m for m in down["moved"] if m["part"] == "screwdriver")["moved_mm"] > 100
    assert set(rt.project.document.parts) == parts


def test_any_assembly(biela, job, run, close):
    """Biela-manivela: el botón la pone en marcha y la carrera sale de la geometría."""
    info = job("scenes.demo", language="en")
    assert info["buttons"][0]["text"] == "Start it"
    run("scenes.demo_press", button="joint_1")
    assert abs(meters(run)["read_1"]) == pytest.approx(60, rel=0.1)
    run("scenes.demo_press", button="joint_1")
    assert abs(run("motion.live_read", seconds=3)["meters"]["read_1"]) < 40


def test_saved_undone_and_edited(vise, run, rt, job, fail):
    did = vise["id"]
    assert run("scenes.list")["demos"][0]["id"] == did
    data = run("scenes.demo_get")
    prop = {"id": "tubo", "name": "Tubo", "model": "cylinder", "look": "brass", "size": [20, 20, 40], "position": [0, -120, data["table_z"]]}
    run("scenes.demo_edit", props=[*data["props"], prop])
    assert "tubo" in [x["id"] for x in job("scenes.demo", demo=did)["props"]]
    assert run("motion.live_read", seconds=0.3)["meters"]
    assert fail("scenes.demo_edit", buttons=[{"id": "x", "text": "X", "on": "nada", "steps": [{"do": "free", "joint": "j_jaw"}]}])["code"] == "part_not_found"
    assert fail("scenes.demo_edit", buttons=[{"id": "x", "text": "X", "on": "p_base", "steps": [{"do": "drive", "joint": "j_jaw", "value": 900}]}])["code"] == "joint_limit"
    assert fail("scenes.demo_edit", buttons=[{"id": "x", "text": "X", "on": "p_base", "steps": [{"do": "pull"}]}])["code"] == "params_invalid"
    assert fail("scenes.demo_press", button="nada")["code"] == "button_not_found"
    # La persona solo la abrió: en el historial queda el retoque, no la apertura.
    run("project.undo")
    assert "tubo" not in [x["id"] for x in run("scenes.demo_get")["props"]]
    assert not rt.project.history.can_undo


def test_a_demo_the_ai_opens_can_be_undone(prensa, run, rt, close):
    info = rt.jobs.wait(rt.bus.execute("scenes.demo", {}, actor="agent").job.id, 120)
    assert info.status == "done", info.error
    run("project.undo")
    assert not run("scenes.list")["demos"]


def test_needs_an_open_demo(prensa, fail):
    assert fail("scenes.demo_press", button="tighten")["code"] == "live_closed"
    assert fail("scenes.demo_get")["code"] == "demo_missing"


def test_looking_at_the_demo_does_not_change_the_project(prensa, rt, close):
    """Abrirla como persona no deja nada que guardar ni que deshacer."""
    before = rt.project.history, rt.project.dirty
    info = rt.jobs.wait(rt.bus.execute("scenes.demo", {}, actor="human").job.id, 120)
    assert info.status == "done", info.error
    assert (rt.project.history, rt.project.dirty) == before
    assert rt.project.document.ext["scenes"]["demos"]


def test_garden_and_workshop_are_independent(vise, run, job):
    garden = job("scenes.demo", place="garden")
    assert garden["id"] != vise["id"]
    data = run("scenes.demo_get", demo=garden["id"])
    assert data["place"] == "garden" and "jardín" in data["title"]
    assert run("scenes.demo_get", demo=vise["id"])["place"] == "workshop"
    assert job("scenes.demo", place="workshop")["id"] == vise["id"]
    assert job("scenes.demo", place="garden")["id"] == garden["id"]


def test_garden_catalog_edits_undo_and_bad_models(vise, job, run, fail):
    from agent3d.plugins.scenes.library import models

    info = job("scenes.demo", place="garden")
    did = info["id"]
    before = run("scenes.demo_get", demo=did)
    entries = run("scenes.demo_get", catalog=True)["catalog"]
    loose = {k for k, m in models().items() if m.stands in ("table", "floor")}
    assert {e["model"] for e in entries} == loose
    assert all(all(v > 0 for v in e["size"]) and e["mass"] > 0 for e in entries)
    assert fail("scenes.demo_edit", place="moon")["code"] == "place_not_found"
    assert fail("scenes.demo_edit", add={"model": "wolf"})["code"] == "model_not_found"
    assert fail("scenes.demo_edit", actors=[{**before["actors"][0], "model": "bird"}])["code"] == "params_invalid"
    assert fail("scenes.demo_edit", add={"model": "cat", "id": "cat"})["code"] == "demo_ids"
    pot = next(p for p in before["props"] if p["model"] == "pot")
    assert fail("scenes.demo_edit", add={"model": "pot", "position": pot["position"]})["code"] == "place_full"
    run("scenes.demo_edit", demo=did, add={"model": "cat", "near": pot["id"], "id": "miso"})
    cat = run("scenes.demo_get")["actors"][-1]
    assert cat["id"] == "miso" and cat["position"][2] == before["table_z"] - 750
    run("scenes.demo_edit", move={"id": "miso", "behavior": "sit"})
    assert run("scenes.demo_get")["actors"][-1]["behavior"] == "sit"
    run("scenes.demo_edit", remove="miso")
    assert run("scenes.demo_get")["actors"] == before["actors"]
    run("project.undo")
    assert run("scenes.demo_get")["actors"][-1]["id"] == "miso"
    run("project.undo")
    run("project.undo")
    assert run("scenes.demo_get")["actors"] == before["actors"]
    for model in sorted(k for k in loose if models()[k].source != "actor"):
        w, d, _ = models()[model].size
        if max(w, d) > 1200 or models()[model].stands == "table" and w * d > 1.3e5:  # Muy grandes para la mesa del jardín con un diseño encima.
            continue
        run("scenes.demo_edit", add={"model": model})
        obj = run("scenes.demo_get")["props"][-1]
        assert obj["model"] == model
        assert obj["position"] not in [other["position"] for other in before["props"]]
        run("project.undo")
    assert job("scenes.demo", demo=did)["id"] == did
    assert not run("motion.live_read", seconds=0.3).get("broken")


def test_a_design_left_in_another_pose_opens(prensa, job, run, close, rt):
    """Con una junta fuera de cero la propuesta también sale."""
    joint = next(j for j in rt.project.document.joints.values() if j.limits)
    run("joints.set_value", joint=joint.id, value=(joint.limits.lower + joint.limits.upper) / 2 or 1)
    assert job("scenes.demo")["buttons"]


def test_who_left_while_it_was_getting_ready_is_not_brought_back(prensa, run, job, rt, close, monkeypatch):
    from agent3d.plugins.scenes import demo

    real = demo.launch

    def leaves(ctx, *args):
        run("view.set", mode="produce")
        return real(ctx, *args)

    monkeypatch.setattr(demo, "launch", leaves)
    run("view.set", mode="demo")
    job("scenes.demo")
    assert rt.project.session.mode == "produce"
    monkeypatch.undo()
    run("view.set", mode="assemble")
    job("scenes.demo")
    assert rt.project.session.mode == "demo", "si nadie se movió, se enseña"
