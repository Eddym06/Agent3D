"""Escenas de uso: lo que se ve es lo que se pidió, lo simulado viene de una simulación y nada toca el proyecto."""

from __future__ import annotations

import json
import struct

import numpy as np
import pytest

from agent3d.core.models import Document
from agent3d.plugins.motion.simulate import decode
from agent3d.plugins.scenes import bake, props
from agent3d.plugins.scenes.schema import Prop

BOX = {"id": "taco", "shape": "box", "size": [26, 44, 34], "position": [-25, 0, 24]}


def slide(start=1.0, end=3.0, to=-6.0, **more):
    return {"id": "avance", "kind": "joint", "joint": "j_jaw", "start": start, "end": end, "keys": [{"t": start, "value": 0}, {"t": end, "value": to}], **more}


def frames(rt, sid):
    from agent3d.plugins.scenes import baked

    head, data = baked(rt, rt.project.document, sid)
    return head, {b: data[:, i] for i, b in enumerate(head["bodies"])}


def test_a_joint_moves_everything_that_hangs_from_it(prensa, run):
    before = {k: p.pose.model_dump() for k, p in prensa.project.document.parts.items()}
    sid = run("scenes.create", title="Cerrar", duration=4, actions=[slide()])["id"]
    head, at = frames(prensa, sid)
    for pid in ("p_moving", "p_plate_m", "p_spindle", "p_knob_1"):
        assert at[pid][-1, 0] - at[pid][0, 0] == pytest.approx(-6, abs=1e-3), pid
    assert np.ptp(at["p_base"], axis=0).max() == 0
    assert at["p_moving"][60, 0] == pytest.approx(-3, abs=1e-3)  # a mitad de camino, por simetría del arranque y la frenada
    assert len(at["p_base"]) == 4 * bake.FPS + 1 and head["basis"] == "illustrated"
    # Una escena no mueve ni una pieza del proyecto.
    assert {k: p.pose.model_dump() for k, p in prensa.project.document.parts.items()} == before


def test_two_joints_at_once_and_whole_turns(prensa, run):
    turn = {"id": "giro", "kind": "joint", "joint": "j_spindle", "start": 1, "end": 3, "ease": "linear", "keys": [{"t": 1, "value": 0}, {"t": 3, "value": -720}]}
    sid = run("scenes.create", title="Girar", duration=3, actions=[slide(ease="linear"), turn])["id"]
    _, at = frames(prensa, sid)
    knob = at["p_knob_2"]
    # A 1/8 del giro total (90°) el pomo está a un cuarto de vuelta, y la mandíbula a 1/8 de su avance.
    quarter = bake.FPS + bake.FPS // 4
    assert knob[0, :3] == pytest.approx([107, -40, 36], abs=1e-3)
    angle = np.degrees(np.unwrap(np.arctan2(knob[bake.FPS:, 2] - 36, knob[bake.FPS:, 1])))
    assert angle[-1] - angle[0] == pytest.approx(-720, abs=0.5)
    assert knob[quarter, 0] == pytest.approx(107 - 6 * (quarter - bake.FPS) / (2 * bake.FPS), abs=1e-2)


def test_simulated_comes_from_the_saved_run_and_says_which(biela, run, job):
    sim = job("motion.simulate", duration=1.0, title="Arranque")
    made = run("scenes.create", title="Gira", duration=3, actions=[{"id": "m", "kind": "simulation", "start": 1, "end": 2}])
    action = made["actions"][0]
    assert made["basis"] == action["basis"] == "simulated"
    assert action["source"]["run"] == sim["run"] and action["source"]["title"] == "Arranque" and action["source"]["status"] == "ok"
    _, at = frames(biela, made["id"])
    raw = decode(biela.project.results[f"motion/{sim['run']}"])
    i = raw.head["parts"].index("p_piston")
    for k in (0, 7, 15, 30):
        t = k / bake.FPS
        want = [np.interp(t, raw.times, raw.poses[:, i, axis]) for axis in range(3)]
        assert at["p_piston"][bake.FPS + k, :3] == pytest.approx(want, abs=0.05)
    assert at["p_piston"][-1, :3] == pytest.approx(raw.poses[-1, i, :3], abs=0.05)


def test_deleted_or_outdated_simulation_is_said(biela, run, job):
    sim = job("motion.simulate", duration=0.5)["run"]
    sid = run("scenes.create", title="Gira", duration=2, actions=[{"id": "m", "kind": "simulation", "run": sim, "start": 0, "end": 0.5}])["id"]
    run("motion.delete_run", run=sim)
    got = run("scenes.get", scene=sid)
    assert got["actions"][0]["source"]["status"] == "copy" and any("copia" in w for w in got["warnings"])
    _, at = frames(biela, sid)
    assert np.ptp(at["p_piston"][:, 0]) > 1  # se sigue viendo, con su copia
    del biela.project.results[f"scenes/{sim}"]
    got = run("scenes.get", scene=sid)
    assert got["actions"][0]["source"]["status"] == "missing" and any("se borró" in w for w in got["warnings"])
    assert np.ptp(frames(biela, sid)[1]["p_piston"], axis=0).max() == 0


def test_design_change_marks_the_scene_until_it_is_accepted(biela, run, job):
    job("motion.simulate", duration=0.5)
    sid = run("scenes.create", title="Gira", duration=2, actions=[{"kind": "simulation", "start": 0, "end": 1}])["id"]
    assert run("scenes.list")["scenes"][0]["warnings"] == []
    run("joints.update", joint="j_crank", damping=0.01)
    got = run("scenes.list")["scenes"][0]
    assert got["changed"] and got["actions"][0]["source"]["stale"]
    assert run("scenes.update", scene=sid)["changed"] is False
    assert run("scenes.get", scene=sid)["actions"][0]["source"]["stale"]  # la simulación sigue siendo de antes


def test_nobody_can_label_a_drawing_as_simulated(prensa, fail):
    error = fail("scenes.create", title="Trampa", actions=[{**slide(), "basis": "simulated"}])
    assert error["code"] == "params_invalid"


def test_simulated_and_drawn_cannot_share_a_moment(biela, run, job, fail):
    job("motion.simulate", duration=0.5)
    sim = {"kind": "simulation", "start": 0, "end": 1}
    turn = lambda a, b: {"kind": "joint", "joint": "j_crank", "start": a, "end": b, "keys": [{"t": a}, {"t": b, "value": 90}]}  # noqa: E731
    assert "real" in fail("scenes.create", title="x", duration=3, actions=[sim, turn(0.5, 1.5)])["message"]
    assert run("scenes.create", title="x", duration=3, actions=[sim, turn(1.5, 2.5)])["basis"] == "mixed"


@pytest.mark.parametrize(("params", "code"), [
    ({"actions": [slide(to=-60)]}, "joint_limit"),
    ({"actions": [slide(end=9)]}, "params_invalid"),
    ({"actions": [{"kind": "simulation", "start": 0, "end": 1}]}, "run_not_found"),
    ({"actions": [{"kind": "simulation", "run": "run_00000000", "start": 0, "end": 1}]}, "run_not_found"),
    ({"actions": [{"kind": "hand", "start": 0, "end": 1}]}, "params_invalid"),
    ({"actions": [{"kind": "hand", "prop": "nada", "start": 0, "end": 1}]}, "prop_not_found"),
    ({"actions": [{**slide(), "joint": "j_0"}]}, "joint_fixed"),
    ({"labels": [{"text": "x", "part": "p_nada"}]}, "part_not_found"),
    ({"place": {"kind": "hand"}}, "params_invalid"),
    ({"props": [{"id": "a"}, {"id": "a"}]}, "params_invalid"),
    ({"props": [{"id": "p_base"}]}, "params_invalid"),
])
def test_impossible_scenes_are_explained(prensa, fail, params, code):
    assert fail("scenes.create", title="x", duration=4, **params)["code"] == code
    assert prensa.project.document.ext.get("scenes") is None


def test_props_are_not_parts(prensa, run):
    doc = prensa.project.document
    parts, bom = set(doc.parts), run("steps.bom")
    run("scenes.create", title="x", props=[BOX])
    assert set(prensa.project.document.parts) == parts
    assert run("steps.bom") == bom and set(prensa.project.document.geometries) == set(doc.geometries)


def test_a_prop_moves_and_follows_a_part(prensa, run):
    sid = run("scenes.create", title="x", duration=4, props=[BOX, {"id": "bola", "shape": "sphere", "position": [0, 0, 54]}], actions=[
        slide(), {"id": "cae", "kind": "prop", "prop": "taco", "start": 0, "end": 1, "keys": [{"t": 0, "offset": [0, 0, 80]}, {"t": 1}]},
        {"id": "pegada", "kind": "prop", "prop": "bola", "part": "p_moving", "start": 0, "end": 4}])["id"]
    head, at = frames(prensa, sid)
    assert at["taco"][0, :3] == pytest.approx([-25, 0, 104]) and at["taco"][-1, :3] == pytest.approx([-25, 0, 24])
    assert at["bola"][-1, 0] == pytest.approx(-6, abs=1e-3)
    assert not head["warnings"]


def test_a_hand_grabs_and_goes_with_it(prensa, run):
    turn = {"kind": "joint", "joint": "j_spindle", "start": 1, "end": 3, "keys": [{"t": 1}, {"t": 3, "value": -180}]}
    hand = {"id": "mano", "kind": "hand", "part": "p_knob_2", "gesture": "pinch", "approach": [-1, 0, 0], "start": 1, "end": 3}
    sid = run("scenes.create", title="x", duration=4, actions=[turn, hand])["id"]
    head, at = frames(prensa, sid)
    grasp = head["hands"][0]["grasp"]
    assert {c["digit"] for c in grasp["contacts"]} == {"thumb", "index"}
    for c in grasp["contacts"]:  # las yemas tocan el pomo, una esfera de 7 mm de radio
        assert np.linalg.norm(np.array(c["point"]) - (107, -40.5, 36)) == pytest.approx(7, abs=0.6)
    move = at["hand:mano"]
    assert move[-1, :3] == pytest.approx([0, 81, 0], abs=1.5)  # va con el pomo al otro lado
    assert np.abs(move[:, 3:6]).max() == 0  # sin girar la muñeca


def test_a_part_that_cuts_into_something_is_warned(prensa, run):
    wide = {**BOX, "size": [40, 44, 34]}
    made = run("scenes.create", title="x", props=[wide])
    assert any("Placa de agarre" in w for w in made["warnings"])
    # La palanca barre por debajo de la mesa cuando gira.
    turn = {"kind": "joint", "joint": "j_spindle", "start": 0, "end": 2, "keys": [{"t": 0}, {"t": 2, "value": 90}]}
    made = run("scenes.create", title="x", actions=[turn])
    assert any("la mesa" in w and "Pomo" in w for w in made["warnings"])


def test_a_long_shaft_is_noticed_between_its_ends():
    p = Prop(shape="box", size=(10, 10, 10))
    assert props.depth_inside("box", props.size_of(p), np.array([[0, 0, 5.0]])) == 5
    assert props.depth_inside("sphere", np.array((10, 10, 10.0)), np.array([[0, 0, 11.0]])) == 0
    bar = props.triangles(Prop(shape="bar", size=(100, 8, 8)), np.eye(4)).reshape(-1, 3)
    assert np.ptp(bar, axis=0) == pytest.approx([100, 8, 8], abs=0.1) and bar[:, 2].min() == pytest.approx(0, abs=1e-9)


def test_put_and_remove_touch_only_what_they_name(prensa, run):
    sid = run("scenes.create", title="x", props=[BOX], actions=[slide()], labels=[{"text": "Uno", "prop": "taco"}], shots=[{"t": 0}])["id"]
    run("scenes.put", scene=sid, labels=[{"id": "label_1", "text": "Dos"}, {"text": "Tres"}], shots=[{"t": 0, "zoom": 2}, {"t": 2}])
    got = run("scenes.get", scene=sid, time=2)
    assert [x["text"] for x in got["labels"]] == ["Dos", "Tres"] and len(got["shots"]) == 2 and len(got["actions"]) == 1
    assert got["at"]["moved"]["p_moving"]["moved_mm"] == pytest.approx(3, abs=0.01) and got["at"]["actions"][0]["basis"] == "illustrated"
    run("scenes.put", scene=sid, labels=[{"id": "label_1", "text": "Dos", "prop": "taco"}])
    run("scenes.remove", scene=sid, ids=["taco"], shots=[2])
    got = run("scenes.get", scene=sid)
    assert not got["props"] and [x["text"] for x in got["labels"]] == ["Tres"] and len(got["shots"]) == 1
    run("project.undo")
    assert len(run("scenes.get", scene=sid)["props"]) == 1
    run("scenes.delete", scene=sid)
    assert run("scenes.list")["scenes"] == []


def test_a_deleted_part_does_not_break_the_scene(prensa, run):
    sid = run("scenes.create", title="x", actions=[slide(), {"kind": "hand", "part": "p_knob_1", "start": 0, "end": 1}], labels=[{"text": "Pomo", "part": "p_knob_1"}])["id"]
    run("parts.delete", parts=["p_knob_1"])
    got = run("scenes.get", scene=sid)
    assert any("ya no existe" in w for w in got["warnings"]) and got["changed"]
    assert got["hands"] == []


def test_clamp_example_is_honest_and_fits(prensa, run, job):
    made = job("scenes.example")
    assert made["kind"] == "clamp" and made["basis"] == "illustrated"
    assert made["warnings"] == []  # nada se atraviesa: ni la pieza en las mordazas ni la palanca en la mesa
    assert any("se supone" in x.lower() for x in made["assumptions"])
    head, at = frames(prensa, made["id"])
    work = head["props"][0]
    jaw = at["p_plate_m"][-1, 0] - 3  # cara de la placa móvil
    assert work["position"][0] + work["size"][0] / 2 == pytest.approx(jaw, abs=0.05)
    assert work["position"][0] - work["size"][0] / 2 == pytest.approx(-38, abs=0.05)
    top = head["place"]
    assert top["center"][0] + top["size"][0] / 2 == pytest.approx(80, abs=0.1)  # al borde de la mesa


def test_running_example_uses_a_simulation(biela, run, job):
    made = job("scenes.example", language="en")
    assert made["kind"] == "running" and made["basis"] == "simulated" and made["warnings"] == []
    runs = len(run("motion.list_runs"))
    again = job("scenes.example", kind="running")
    assert again["actions"][0]["source"]["run"] == made["actions"][0]["source"]["run"] and len(run("motion.list_runs")) == runs
    texts = [x["text"] for x in run("scenes.get", scene=made["id"])["labels"]]
    assert any(x.startswith("Travels 60") for x in texts)


def test_show_example_works_with_anything(prensa, job, fail):
    made = job("scenes.example", kind="show")
    assert made["kind"] == "show" and made["basis"] == "static"


def test_playing_opens_the_bench_and_remembers_which(prensa, run, fail):
    assert fail("scenes.play")["code"] == "scene_missing"
    sid = run("scenes.create", title="x")["id"]
    run("scenes.play", scene=sid, action="seek", time=1)
    assert prensa.project.session.mode == "motion" and run("scenes.play")["scene"] == sid
    assert run("scenes.play", action="close") == {"closed": sid}


def test_survives_saving_and_the_binary_is_complete(biela, run, job, tmp_path):
    from fastapi.testclient import TestClient

    from agent3d.api.app import create_app

    job("motion.simulate", duration=0.5)
    sid = run("scenes.create", title="Gira", duration=1, actions=[{"kind": "simulation", "start": 0, "end": 0.5}])["id"]
    path = str(biela.home / "proyectos" / "escena.a3d")
    run("project.save", path=path)
    run("project.new", discard=True)
    run("project.open", path=path)
    assert run("scenes.get", scene=sid)["warnings"] == []
    with TestClient(create_app(biela)) as client:
        raw = client.get(f"/api/x/scenes/{sid}/frames").content
        assert client.get("/api/x/scenes/sc_00000000/frames").json()["error"]["code"] == "scene_not_found"
    assert raw[:4] == b"A3SC"
    version, size = struct.unpack_from("<II", raw, 4)
    head = json.loads(raw[12: 12 + size])
    assert version == 1 and len(raw) == 12 + size + 4 * head["times"] * len(head["bodies"]) * 7
    assert head["actions"][0]["basis"] == "simulated" and isinstance(biela.project.document, Document)
