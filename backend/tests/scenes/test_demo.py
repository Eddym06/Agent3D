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
        DemoData.model_validate({**data, "place": "missing"})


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
