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


def test_wheels_below_the_base_open_too(rt, run, job, close):
    """Un eje de coche: la base cuelga más alta que las ruedas y el calzo llega hasta ella, no hasta lo más bajo."""
    from build123d import Box, Cylinder, Rot

    from agent3d.core.models import Part, Pose

    def add(pid, shape, pos):
        g = rt.project.geometry.add(shape, pid)

        def edit(doc):
            doc.geometries[g.id] = g
            pose = Pose(position=pos, quat=(0, 0, 0, 1))
            doc.parts[pid] = Part(id=pid, name=pid, geometry=g.id, pose=pose, home=pose.model_copy(), density=1200.0)

        rt.edit("prueba", edit)

    add("p_base", Box(60, 80, 6), (0, 0, 40))
    for name, y in (("p_left", 60), ("p_right", -60)):
        add(name, Rot(90, 0, 0) * Cylinder(32, 20), (0, y, 40))
        run("joints.create", type="revolute", parent="p_base", child=name, origin=[0, y, 40], axis=[0, 1, 0])
    run("joints.create", type="fixed", child="p_base")
    job("scenes.demo")
    data = run("scenes.demo_get")
    block = data["block"]
    assert block["position"][2] + block["size"][2] == pytest.approx(37, abs=0.1)
    assert data["table_z"] < 8
    assert block["size"][0] < 31 and block["size"][1] < 41  # la mitad de la base: las ruedas giran sin rozarlo


def test_in_a_linkage_the_button_moves_what_drives_it():
    """Una dirección: la rueda es la pieza más grande, pero quien arrastra a las demás es la que sale de la base."""
    from types import SimpleNamespace as New

    from agent3d.core.models import Joint
    from agent3d.plugins.motion.kinematics import WORLD
    from agent3d.plugins.scenes.demo import TEXT, _joints

    joints = [Joint(id="j_wheel", name="rueda", type="revolute", parent="p_knuckle", child="p_wheel", origin=(0, 0, 0)),
              Joint(id="j_servo", name="servo", type="revolute", parent="p_base", child="p_arm", origin=(0, 0, 0))]
    sizes = {"p_wheel": 900, "p_arm": 10}
    doc = New(joints={j.id: j for j in joints}, parts={k: New(name=k, geometry=k) for k in sizes}, geometries={k: New(volume=v) for k, v in sizes.items()})
    for cuts, first in (([New(id="j_closing")], "j_servo"), ([], "j_wheel")):
        buttons: list = []
        _joints(doc, New(locked=[], cuts=cuts, bodies={WORLD: ["p_base"]}), TEXT["es"], buttons, [], [])
        assert buttons[0].steps[0].joint == first


def test_play_makes_it_do_its_work_and_pause_holds_it_there(vise, run, fail):
    """Reproducir abre y cierra la mordaza sin que nadie pulse nada; en pausa se queda donde está y luego sigue. Lo que tira del taco no entra."""
    from agent3d.plugins.scenes.demo import Cycle, DemoData

    data = run("scenes.demo_get")
    steps = Cycle(DemoData.model_validate({k: v for k, v in data.items() if k in DemoData.model_fields}).buttons).steps
    assert [(b.id, back) for b, back, _, last in steps if last] == [("tighten", False), ("tighten", True)]
    jaw = lambda: run("motion.live_read", seconds=0.1)["meters"]["gap"]  # noqa: E731
    start = jaw()
    assert run("scenes.demo_press", play=True)["playing"]
    read = run("motion.live_read", seconds=2.3)
    assert read["playing"] and "tighten" in read["on"] and read["meters"]["gap"] < start - 2
    run("motion.live_read", seconds=1.2)
    assert not run("scenes.demo_press", play=False)["playing"]
    held = jaw()
    run("motion.live_read", seconds=1.5)
    assert jaw() == pytest.approx(held, abs=0.3)
    run("scenes.demo_press", play=True)
    seen = [run("motion.live_read", seconds=0.8)["meters"]["gap"] for _ in range(8)]
    assert max(seen) - min(seen) > 2
    # Pulsar un botón toma el mando.
    assert not run("scenes.demo_press", button="tighten")["playing"]
    for bad in ({}, {"play": True, "button": "tighten"}):
        assert fail("scenes.demo_press", **bad)["code"] == "params_invalid"


def test_what_only_spins_keeps_spinning(biela, job, run, close):
    job("scenes.demo")
    run("scenes.demo_press", play=True)
    for _ in range(3):
        out = run("motion.live_read", seconds=2)
        assert out["playing"] and abs(out["meters"]["read_1"]) > 40
    run("scenes.demo_press", play=False)
    assert abs(run("motion.live_read", seconds=2)["meters"]["read_1"]) < 5


def test_asking_to_play_twice_does_not_stop_it(biela, job, run, close):
    job("scenes.demo")
    run("scenes.demo_press", play=True)
    run("motion.live_read", seconds=2)
    run("scenes.demo_press", play=True)
    assert abs(run("motion.live_read", seconds=0.4)["meters"]["read_1"]) > 40


def test_play_skips_a_button_that_cannot_move(vise, job, run, close, rt, fail):
    """Un botón guardado puede mover una junta que luego quedó sujeta por los dos lados: al reproducir se salta, y la física sigue."""
    from agent3d.core.models import Joint

    def tie(doc):
        doc.joints["j_tie"] = Joint(id="j_tie", name="Unión", type="fixed", parent="p_base", child="p_moving", origin=(0, 0, 0))

    rt.edit("Unir", tie)
    run("scenes.demo_edit", screws=[])
    job("scenes.demo")
    assert fail("scenes.demo_press", play=True)["code"] == "nothing_to_play"
    assert run("motion.live_read", seconds=0.1)["live"]
