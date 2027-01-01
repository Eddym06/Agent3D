"""Pruebas de función: si el mecanismo hace su trabajo en la simulación, y si lo vuelve a hacer."""

from __future__ import annotations

import json

import pytest
from build123d import Box

from agent3d.core.models import Part, Pose
from agent3d.plugins.motion.simulate import header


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
def sim(rt, run):
    def _sim(**params):
        info = rt.jobs.wait(run("motion.simulate", **params).id, 120)
        assert info.status == "done", info.error
        return info.result

    return _sim


@pytest.fixture
def check(rt, run):
    """Añade la prueba de función, la ejecuta y devuelve su fila."""

    def _check(**rule):
        cid = run("checks.add", rule={"kind": "function", **rule})["id"]
        return again(rt, run, cid)

    return _check


def again(rt, run, cid, **params):
    info = rt.jobs.wait(run("checks.run", **params).id, 240)
    assert info.status == "done", info.error
    return next(r for r in info.result["checks"] if r["id"] == cid)


def slider(run, child, axis, upper):
    return run("joints.create", type="slider", child=child, origin=[0, 0, 0], axis=axis, limits={"lower": 0, "upper": upper})["joint"]["id"]


@pytest.fixture
def cart(add, run, sim):
    """Un carro que va a 30 mm y vuelve en un segundo."""
    add("p_carro", Box(20, 20, 20))
    jid = slider(run, "p_carro", [1, 0, 0], 50)
    made = sim(duration=1.0, floor=False, title="Ida y vuelta", targets=[
        {"joint": jid, "kind": "position", "points": [{"t": 0, "value": 0}, {"t": 0.4, "value": 30}, {"t": 0.6, "value": 30}, {"t": 1, "value": 0}]}])
    return jid, made["run"]


@pytest.fixture
def gripper(add, run, sim):
    """Dos dedos que aprietan un bloque suelto con 10 N cada uno, lo sujetan sin suelo y lo sueltan… sobre una mesa."""
    add("p_mesa", Box(200, 100, 10), pos=(0, 0, -5))
    add("p_bloque", Box(20, 20, 20), pos=(0, 0, 10))
    run("joints.create", type="fixed", child="p_mesa")
    fingers = []
    for name, x, way in (("p_izq", -16, 1), ("p_der", 16, -1)):
        add(name, Box(10, 20, 20), pos=(x, 0, 11))
        fingers.append(slider(run, name, [way, 0, 0], 3))
    push = [{"t": 0, "value": 0}, {"t": 0.1, "value": 10}, {"t": 0.9, "value": 10}, {"t": 1.0, "value": -2}, {"t": 1.4, "value": -2}, {"t": 1.5, "value": 0}]
    made = sim(duration=1.5, floor=False, targets=[{"joint": j, "kind": "torque", "points": push} for j in fingers],
               loads=[{"part": "p_bloque", "force": [0, 3, 0], "start": 0.5, "end": 0.9}])
    assert made["stable"], made["warnings"]
    return made["run"]


HOLDS = [{"of": "contact", "a": "p_izq", "b": "p_bloque", "min": 8, "when": "always", "start": 0.4, "end": 0.85},
         {"of": "slip", "a": "p_bloque", "b": "p_izq", "max": 1, "when": "always", "start": 0.4, "end": 0.85},
         {"of": "turn", "a": "p_bloque", "max": 3, "when": "always"},
         {"of": "contact", "a": "p_izq", "b": "p_bloque", "max": 0.1, "when": "end"}]


def test_it_goes_and_comes_back_twice(cart, check):
    jid, made = cart
    row = check(run=made, repeat=2, expect=[{"of": "value", "joint": jid, "min": 29, "when": "sometime"}, {"of": "value", "joint": jid, "max": 1, "when": "end"}])
    assert row["status"] == "pass", row["text"]
    assert row["value"] == 2 and "2 veces" in row["text"] and "motion" not in row["rule"] and "run" not in row
    assert row["expect"][0]["value"] == pytest.approx(30, abs=0.5)


def test_what_fails_says_how_much_and_when_and_leaves_the_run_to_be_seen(rt, run, cart, check):
    jid, made = cart
    row = check(run=made, expect=[{"of": "value", "joint": jid, "min": 40, "when": "sometime"}, {"of": "value", "joint": jid, "max": 1, "when": "end"}])
    assert row["status"] == "fail" and row["value"] == 1 and "40 o más" in row["text"]
    assert row["expect"][0]["status"] == "fail" and row["expect"][0]["value"] == pytest.approx(30, abs=0.5) and 0.3 < row["expect"][0]["at"] < 0.7
    assert row["at"] == row["expect"][0]["at"] and "crossed" not in row, "el instante al que lleva el botón de la pantalla"
    assert run("motion.get_result", run=row["run"])["stable"]
    other = again(rt, run, row["id"], force=True)
    titles = [header(v)[0]["title"] for k, v in rt.project.results.items() if k.startswith("motion/")]
    assert other["run"] != row["run"] and len(titles) == 2, "la nueva ocupa el sitio de la anterior y no toca las de la persona"


def test_a_gripper_holds_lets_go_and_does_it_again(gripper, check):
    row = check(run=gripper, repeat=2, expect=HOLDS)
    assert row["status"] == "pass", [x["text"] for x in row["expect"]]


def test_a_weak_grip_is_found(gripper, check):
    row = check(run=gripper, expect=[{**HOLDS[0], "min": 20}])
    assert row["status"] == "fail" and 8 < row["expect"][0]["value"] < 12, row["text"]


def test_where_the_parts_are_now_does_not_matter_but_the_design_does(rt, run, cart, check):
    jid, made = cart
    row = check(run=made, expect=[{"of": "value", "joint": jid, "min": 29, "when": "sometime"}])
    run("joints.set_value", joint=jid, value=20)
    state = next(r for r in run("checks.list")["checks"] if r["id"] == row["id"])
    assert state["status"] == "pass"
    assert again(rt, run, row["id"], force=True)["status"] == "pass"
    run("joints.update", joint=jid, limits={"lower": 0, "upper": 20})
    state = next(r for r in run("checks.list")["checks"] if r["id"] == row["id"])
    assert state["status"] == "unknown" and state["before"] == "pass" and state["needs"] == "checks.run"
    now = again(rt, run, row["id"])
    assert now["status"] == "unknown" and "límites" in now["text"], "ya no se puede hacer ese movimiento"


def test_parts_that_go_through_each_other_fail_even_if_the_conditions_hold(prensa):
    """La cabeza del husillo de la prensa topa con el soporte a los 24 mm, y la junta deja pasar."""
    doc, run = prensa.project.document, lambda name, **kw: prensa.bus.execute(name, kw)
    base = next(p.id for p in doc.parts.values() if p.name == "Base")
    joint = next(j.id for j in doc.joints.values() if j.name == "Avance de la mandíbula")
    assert run("parts.reset_pose").ok
    made = prensa.jobs.wait(run("motion.simulate", duration=2, draft=True, anchors=[base], targets=[{"joint": joint, "kind": "position", "value": -30}]).job.id, 150)
    assert made.status == "done", made.error
    got = run("checks.add", rule={"kind": "function", "run": made.result["run"], "expect": [{"of": "value", "joint": joint, "max": 1, "when": "always"}]})
    assert got.ok, got.error
    done = prensa.jobs.wait(run("checks.run").job.id, 240)
    assert done.status == "done", done.error
    row = next(r for r in done.result["checks"] if r["id"] == got.result["id"])
    assert row["status"] == "fail" and "se atraviesan" in row["text"] and row["expect"][0]["status"] == "pass"
    assert row["at"] == row["crossed"]["at"] > 0 and {row["crossed"]["a"], row["crossed"]["b"]} == set(row["parts"]) and row["run"]


def test_changing_the_conditions_keeps_the_movement(rt, run, cart, check):
    jid, made = cart
    row = check(run=made, expect=[{"of": "value", "joint": jid, "min": 40, "when": "sometime"}])
    run("checks.update", check=row["id"], rule={"kind": "function", "expect": [{"of": "value", "joint": jid, "min": 25, "when": "sometime"}]})
    assert again(rt, run, row["id"])["status"] == "pass"
    kept = rt.project.document.ext["checks"]["items"][row["id"]]["rule"]
    assert kept["motion"]["duration"] == 1.0 and "title" not in kept["motion"] and json.dumps(kept)


def test_it_counts_in_the_final_test(rt, run, cart, check):
    jid, made = cart
    check(run=made, expect=[{"of": "value", "joint": jid, "min": 40, "when": "sometime"}])
    info = rt.jobs.wait(run("checks.final").id, 200)
    assert info.status == "done", info.error
    by = {s["id"]: s for s in info.result["sections"]}
    assert info.result["answer"] == "no" and by["requirements"]["status"] == "fail" and "40 o más" in by["requirements"]["text"]
    assert not any("qué trabajo" in n for n in by["movement"]["notes"])


def test_what_cannot_be_tested_is_refused(rt, run, sim, cart, add):
    jid, made = cart
    good = {"of": "value", "joint": jid, "min": 1, "when": "sometime"}
    ask = lambda **rule: rt.bus.execute("checks.add", {"rule": {"kind": "function", "expect": [good], **rule}}).error  # noqa: E731
    assert ask()["code"] == "params_invalid"
    assert ask(run="run_00000000")["code"] == "run_not_found"
    assert ask(run=made, expect=[{**good, "start": 2}])["code"] == "params_invalid"
    assert ask(run=made, expect=[{"of": "value", "joint": jid, "when": "end"}])["code"] == "params_invalid"
    assert ask(run=made, expect=[{"of": "slip", "joint": jid, "max": 1, "when": "end"}])["code"] == "params_invalid"
    oneway = sim(duration=1, floor=False, targets=[{"joint": jid, "kind": "position", "points": [{"t": 0, "value": 0}, {"t": 1, "value": 30}]}])["run"]
    assert ask(run=oneway) is None
    assert "acabar donde empieza" in ask(run=oneway, repeat=2)["message"]
    run("joints.set_value", joint=jid, value=10)
    moved = sim(duration=0.5, floor=False, targets=[{"joint": jid, "kind": "position", "value": 20}])["run"]
    assert ask(run=moved)["code"] == "run_not_home"
    add("p_otra", Box(5, 5, 5), pos=(0, 0, 100))
    assert ask(run=made)["code"] == "run_stale"
