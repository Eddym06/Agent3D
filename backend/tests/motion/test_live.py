"""Física en vivo: agarrar, accionar, soltar y dejar las piezas donde quedan."""

from __future__ import annotations

import gc
import json
import weakref

import numpy as np
import pytest
from build123d import Box
from fastapi.testclient import TestClient

from agent3d.api.app import create_app
from agent3d.plugins.motion.live import _open


@pytest.fixture
def live(rt, run):
    def _live(**params):
        info = rt.jobs.wait(run("motion.live_start", **params).id, 120)
        assert info.status == "done", info.error
        return info.result

    yield _live
    if rt in _open:
        _open[rt].end("prueba")


def test_starting_shows_it_to_whoever_is_watching(rt, add, run, live):
    """La empieza la IA y la persona mira otra cosa: la aplicación pasa a la pantalla que la enseña. Si ya está en una que vale, no se mueve."""
    add("p_a", Box(10, 10, 10), pos=(0, 0, 5))
    run("view.set", mode="strength")
    live()
    assert rt.project.session.mode == "motion"
    run("view.set", mode="electronics")
    live()
    assert rt.project.session.mode == "electronics"


def test_push_with_known_force(add, run, live):
    """Bloque sobre el suelo con mu = 0,5: 20 N lo aceleran a F/m - mu·g y 5 N no lo mueven."""
    add("p_a", Box(100, 100, 50), pos=(0, 0, 25), density=4000)  # 2 kg
    live()
    run("motion.live_read", seconds=0.3)
    still = run("motion.live_pull", part="p_a", force=[5, 0, 0], seconds=0.5)
    assert not [m for m in still["moved"] if m["moved_mm"] > 0.5]
    run("motion.live_control", action="reset")
    run("motion.live_read", seconds=0.2)
    out = run("motion.live_pull", part="p_a", point=[0, 0, 1], force=[20, 0, 0], seconds=0.4)
    expected = 0.5 * (20 / 2 - 0.5 * 9.81) * 0.4**2 * 1000
    print(f"\nEmpuje: medido {out['moved'][0]['moved_mm']} mm, analítico {expected:.1f} mm")
    assert out["moved"][0]["moved_mm"] == pytest.approx(expected, rel=0.05)


def test_hand_lifts_holds_and_drops(add, run, live):
    add("p_a", Box(40, 40, 40), pos=(0, 0, 20), density=2000)  # 0,128 kg
    live()
    up = run("motion.live_pull", part="p_a", by=[0, 0, 200], seconds=1.5, hold=True)
    assert up["moved"][0]["moved_mm"] == pytest.approx(200, abs=8)
    assert up["pulling"][0]["force_N"] == pytest.approx(0.128 * 9.81, rel=0.05)  # Sujetarla cuesta su peso
    run("motion.live_release")
    down = run("motion.live_read", seconds=1)
    assert down["moved"][0]["moved_mm"] == pytest.approx(200, abs=10) and not down["pulling"]


def test_weak_hand_says_so(add, run, live):
    add("p_a", Box(100, 100, 100), pos=(0, 0, 50), density=7850)  # 7,85 kg
    live()
    out = run("motion.live_pull", part="p_a", by=[0, 0, 100], strength=30, seconds=0.5, hold=True)
    assert out["pulling"][0]["at_limit"] and not [m for m in out["moved"] if m["moved_mm"] > 1]


def test_vise_grips_a_block(prensa, run, live, fail, add):
    """La mordaza aprieta un taco y lo aguanta; al abrirla, sale. Se detiene donde manda la geometría: 6 mm de holgura en total."""
    add("p_taco", Box(26, 30, 30), pos=(-23, 0, 39.2), density=600)
    info = live(anchors=["p_base"])
    assert any(j["id"] == "j_jaw" for j in info["joints"])
    shut = run("motion.live_drive", joint="j_jaw", value=-20, seconds=1, max_force=200)
    jaw = next(j for j in shut["joints"] if j["id"] == "j_jaw")
    assert jaw["saturated"] and jaw["value"] == pytest.approx(-6, abs=0.4)
    held = run("motion.live_pull", part="p_taco", force=[0, 0, 20], seconds=1)
    assert not [m for m in held["moved"] if m["part"] == "p_taco" and m["moved_mm"] > 1]
    hard = run("motion.live_pull", part="p_taco", by=[0, 0, 60], strength=30, seconds=1)  # Pesa 14 g, pero la mano llega a su tope
    assert hard["peak_pull_N"] == pytest.approx(30, rel=0.02) and not [m for m in hard["moved"] if m["part"] == "p_taco" and m["moved_mm"] > 1]
    run("motion.live_drive", joint="j_jaw", value=5, seconds=1)
    out = run("motion.live_pull", part="p_taco", force=[0, 0, 20], seconds=0.2)  # Ya nada lo sujeta
    assert next(m for m in out["moved"] if m["part"] == "p_taco")["moved_mm"] > 50
    assert fail("motion.live_drive", joint="j_jaw", value=999)["code"] == "joint_limit"
    assert fail("motion.live_pull", part="p_base", by=[1, 0, 0])["code"] == "part_fixed"


def test_apply_and_close(rt, add, run, live, fail):
    add("p_a", Box(20, 20, 20), pos=(0, 0, 10))
    live()
    run("motion.live_pull", part="p_a", by=[50, 0, 0], seconds=1)
    run("motion.live_apply")
    assert rt.project.document.parts["p_a"].pose.position[0] == pytest.approx(50, abs=8)
    assert fail("motion.live_read")["code"] == "live_closed"
    run("project.undo")
    assert rt.project.document.parts["p_a"].pose.position[0] == 0


def test_closes_when_the_design_changes(rt, add, run, live, fail):
    add("p_a", Box(20, 20, 20), pos=(0, 0, 10))
    live()
    run("parts.set_color", parts=["p_a"], color="#ff0000")
    run("motion.live_read", seconds=0.1)  # El color no afecta
    run("parts.move", parts=["p_a"], translate=[5, 0, 0])
    _open[rt].thread.join(3)
    assert fail("motion.live_read")["code"] == "live_closed"


def test_invalid_orders(add, run, live, fail):
    add("p_a", Box(20, 20, 20), pos=(0, 0, 10))
    assert fail("motion.live_read")["code"] == "live_closed"
    live()
    assert fail("motion.live_pull", part="p_a")["code"] == "params_invalid"
    assert fail("motion.live_pull", part="p_a", by=[1, 0, 0], seconds=0)["code"] == "params_invalid"
    assert fail("motion.live_pull", part="p_nada", by=[1, 0, 0])["code"] == "part_not_found"


def test_stream(rt, add, run, live):
    add("p_a", Box(20, 20, 20), pos=(0, 0, 60))
    with TestClient(create_app(rt)) as client:
        live()
        with client.websocket_connect("/api/x/motion/live") as ws:
            first = json.loads(ws.receive_text())
            assert first["type"] == "start" and first["parts"] == ["p_a"]
            heights = []
            while len(heights) < 20:
                m = ws.receive()
                if m.get("bytes"):
                    heights.append(np.frombuffer(m["bytes"], "<f4")[12 + 2])
            assert heights[-1] < heights[0] - 5  # Cae mientras se mira
            run("motion.live_control", action="stop")
            while not (m := ws.receive()).get("text") or json.loads(m["text"])["type"] != "end":
                pass


def test_stream_rejects_other_sites(rt, add, live):
    add("p_a", Box(20, 20, 20), pos=(0, 0, 10))
    with TestClient(create_app(rt)) as client:
        live()
        with pytest.raises(Exception), client.websocket_connect("/api/x/motion/live", headers={"origin": "https://otra.web"}) as ws:  # noqa: B017
            ws.receive_text()


def test_a_closed_session_is_let_go(rt, add, run, live):
    """Cada sesión reserva 256 MB: si algo la retiene después de cerrarla, el servidor acaba sin memoria."""
    add("p_a", Box(40, 40, 40), pos=(0, 0, 20))
    live()
    seen = weakref.ref(_open[rt])
    thread = _open[rt].thread
    run("motion.live_control", action="stop")
    thread.join(5)
    del thread
    gc.collect()
    assert rt not in _open and seen() is None


def test_what_is_still_costs_nothing_and_wakes_when_touched(rt, add, run, live):
    """Lo parado no se calcula: el reloj sigue, el contacto con el suelo sigue contando y un golpe lo despierta."""
    add("p_a", Box(40, 40, 40), pos=(0, 0, 20), density=2000)
    add("p_b", Box(40, 40, 40), pos=(100, 0, 20), density=2000)
    live()
    out = run("motion.live_read", seconds=1.5)
    now = _open[rt]
    assert now.still is not None, "todo quieto: no se calcula nada"
    steps = []
    real = now.b.step
    now.b.step = lambda: (steps.append(1), real())[1]
    out = run("motion.live_read", seconds=1.0)
    assert not steps and out["time_s"] >= 2.4
    assert {c["b"] for c in out["contacts"]} == {"p_a", "p_b"}
    # Tirar de uno solo despierta a ese; al otro lo despierta el golpe.
    out = run("motion.live_pull", part="p_a", by=[30, 0, 0], seconds=0.8, hold=True)
    assert steps and [m["part"] for m in out["moved"]] == ["p_a"]
    assert int(now.b.data.body_awake[now.b.part_body[1]]) == 0, "el que nadie toca sigue dormido"
    assert {c["b"] for c in out["contacts"]} >= {"p_b"}
    out = run("motion.live_pull", part="p_a", by=[60, 0, 0], seconds=1.5)
    assert {m["part"] for m in out["moved"]} == {"p_a", "p_b"}


def test_a_motor_wakes_what_was_still(rt, add, run, live):
    add("p_base", Box(20, 20, 10))
    add("p_arm", Box(60, 10, 5), pos=(30, 0, 20))
    run("joints.create", type="fixed", child="p_base")
    run("joints.create", type="revolute", parent="p_base", child="p_arm", origin=[0, 0, 20], axis=[0, 0, 1])
    joint = next(j.id for j in rt.project.document.joints.values() if j.type == "revolute")
    live()
    run("motion.live_read", seconds=1.0)
    assert _open[rt].still is not None
    out = run("motion.live_drive", joint=joint, value=40, seconds=1.0)
    assert out["joints"][0]["value"] == pytest.approx(40, abs=1.5)
    run("motion.live_read", seconds=1.5)
    out = run("motion.live_drive", joint=joint, value=0, seconds=1.0)
    assert out["joints"][0]["value"] == pytest.approx(0, abs=1.5)


def test_an_older_start_does_not_replace_a_newer_one(rt, add, run, live, monkeypatch):
    """La IA lo pide, tarda, y mientras alguien abre otra: la primera, al acabar, no puede quitarle la suya."""
    import threading

    from agent3d.plugins.motion import live as module

    add("p_a", Box(10, 10, 10), pos=(0, 0, 5))
    real, waiting, go, first = module.convex_parts, threading.Event(), threading.Event(), []

    def slow(*args, **kwargs):
        if not first:
            first.append(1)
            waiting.set()
            go.wait(30)
        return real(*args, **kwargs)

    monkeypatch.setattr(module, "convex_parts", slow)
    old = run("motion.live_start")
    assert waiting.wait(10)
    newer = live()["live"]
    go.set()
    info = rt.jobs.wait(old.id, 60)
    assert info.status == "failed" and info.error["code"] == "live_replaced"
    assert run("motion.live_read")["live"] == newer


def test_only_one_start_is_prepared_at_a_time(rt, add, run, monkeypatch):
    """Tres demos pedidas seguidas ocupaban los tres huecos de trabajo hasta acabar, y lo demás se quedaba «En espera»."""
    import threading

    from agent3d.plugins.motion import live as module

    add("p_a", Box(10, 10, 10), pos=(0, 0, 5))
    real, inside, go = module.build, threading.Semaphore(0), threading.Event()

    def slow(*args, check=lambda: None, **kwargs):
        inside.release()
        while not go.wait(0.01):
            check()
        return real(*args, check=check, **kwargs)

    monkeypatch.setattr(module, "build", slow)
    first = run("motion.live_start")
    assert inside.acquire(timeout=10)
    second = run("motion.live_start")
    assert rt.jobs.wait(first.id, 5).error["code"] == "live_replaced", "la primera se detiene sola"
    assert inside.acquire(timeout=10)
    run("motion.live_control", action="stop")  # Quien se va antes de que esté lista la detiene.
    assert rt.jobs.wait(second.id, 5).status == "cancelled" and rt not in module._starting
    third = run("motion.live_start")
    assert inside.acquire(timeout=10)
    run("project.new", discard=True)
    assert rt.jobs.wait(third.id, 5).status == "cancelled"


def test_leaving_the_parts_as_they_are_survives_someone_elses_change(rt, add, run, live, monkeypatch):
    """Otro cambia algo justo entonces y el comando se repite: antes la física ya se había cerrado y se perdía la postura."""
    from agent3d.plugins.motion import live as module

    add("p_a", Box(40, 40, 40), pos=(0, 0, 20))
    live()
    run("motion.live_pull", part="p_a", by=[0, 0, 100], seconds=1, hold=True)
    real, times = module.refresh_values, []

    def meddle(doc):
        times.append(1)
        if len(times) == 1:
            rt.edit("Nombre", lambda d: setattr(d.parts["p_a"], "name", "Otro"))
        return real(doc)

    monkeypatch.setattr(module, "refresh_values", meddle)
    run("motion.live_apply")
    part = rt.project.document.parts["p_a"]
    assert len(times) == 2 and part.name == "Otro" and part.pose.position[2] > 100
    assert rt not in _open
