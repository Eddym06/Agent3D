"""Gestos con datos inventados: formato, permisos, biblioteca, uso en un paso y exportación. La cámara no interviene: vive en el navegador."""

from __future__ import annotations

import json

import numpy as np
import pytest
from build123d import Box, Cylinder, Pos

from agent3d.core.models import Part, Pose
from agent3d.plugins.gestures import store

FRAMES = 60


def channel(values, name, kind="i16"):
    return store.pack(np.asarray(values, float), store.CHANNELS[name][1] if name in store.CHANNELS else 0.1, kind)


def gesture(gid: str = "g_prueba01", **over) -> dict:
    """Dos segundos a 30 fps: la muñeca quieta con los dedos a medio cerrar."""
    t = np.arange(FRAMES) / 30
    hand = {
        "conf": channel(np.full((FRAMES, 1), 0.9), "conf"), "seen": channel(np.ones((FRAMES, 5)), "seen"), "posture": channel(np.full((FRAMES, 17), 20.0), "posture"),
        "wrist_p": channel(np.tile([0.0, -90.0, 40.0], (FRAMES, 1)), "wrist_p"), "wrist_q": channel(np.tile([0.0, 0.0, 0.0, 1.0], (FRAMES, 1)), "wrist_q"),
        "image": channel(np.full((FRAMES, 63), 0.5), "image"), "world": channel(np.zeros((FRAMES, 63)), "world"),
    }
    take = {"id": "t_toma0001", "fps": 30, "frames": FRAMES, "duration": float(t[-1]), "trim": [0, float(t[-1])], "t": store.pack(t[:, None] * 1000, 0.1, "i32"),
            "phases": {"grasp": 0.3, "act": 0.5, "release": 1.4, "back": 1.7}, "stats": {"drive_deg": 70, "cycles": 3, "cycle_s": 0.4}, "hands": {"right": hand}}
    return {"format": "agent3d.gesture", "version": 1, "id": gid, "name": "Apretar", "label": "tighten", "tool": "hex_key", "tool_size": "5", "best": take["id"], "takes": [take], **over}


@pytest.fixture
def saved(run):
    run("gestures.save", gesture=gesture())
    return "g_prueba01"


@pytest.fixture
def bolt(rt, run):
    """Una placa con un tornillo y su paso de atornillar."""
    def add(pid, shape):
        g = rt.project.geometry.add(shape, pid)

        def edit(doc):
            doc.geometries[g.id] = g
            doc.parts[pid] = Part(id=pid, name=pid, geometry=g.id, pose=Pose(), home=Pose())

        rt.edit("prueba", edit)

    add("p_plate", Pos(0, 0, 5) * Box(80, 80, 10))
    add("p_bolt", Pos(0, 0, 14) * Cylinder(6, 8) + Cylinder(3, 20))
    return run("steps.create", title="Tornillo", parts=["p_bolt"], action="screw", path=[{"position": [0, 0, 40]}], turns=5, axis=[0, 0, 1])["step"]


def test_the_agent_cannot_record(rt, saved):
    res = rt.bus.execute("gestures.save", {"gesture": gesture("g_prueba02")}, actor="agent")
    assert not res.ok and res.error["code"] in ("human_only", "forbidden", "not_for_agent")
    assert rt.bus.execute("gestures.list", {}, actor="agent").result["gestures"][0]["id"] == saved


def test_list_get_and_status(run, saved):
    assert run("gestures.status")["gestures"] == 1
    row = run("gestures.list")["gestures"][0]
    assert row["tool_name"] and row["seconds"] == pytest.approx(1.97, abs=0.02)
    out = run("gestures.get", gesture=saved)
    assert "file" not in out and out["takes"][0]["hands"] == ["right"] and "una sola cámara" in out["note"]
    assert run("gestures.get", gesture=saved, data=True)["file"]["takes"][0]["t"]["type"] == "i32"
    assert {t["id"] for t in run("gestures.tools", label="tighten")["tools"]} >= {"hex_key", "ratchet"}


@pytest.mark.parametrize("break_", [
    lambda g: g.update(tool="sierra"),
    lambda g: g.update(tool_size="7"),
    lambda g: g.update(hand="left"),
    lambda g: g["takes"][0].update(frames=10),
    lambda g: g["takes"][0].update(phases={"grasp": 1, "act": 0.5, "release": 1.4, "back": 1.7}),
    lambda g: g.update(id="../fuera"),
])
def test_bad_gestures_are_refused(rt, break_):
    raw = gesture()
    break_(raw)
    res = rt.bus.execute("gestures.save", {"gesture": raw}, actor="human")
    assert not res.ok and res.error["code"] == "gesture_invalid"
    assert not (rt.home / "gestos").exists() or not list((rt.home / "gestos").glob("*.json"))


def test_update_and_trim(run, rt, saved):
    out = run("gestures.update", actor="agent", gesture=saved, name="Apretar M6", tool="ratchet", phases={"grasp": 0.2, "act": 0.4, "release": 1.5, "back": 1.8})
    assert out["name"] == "Apretar M6" and out["tool"] == "ratchet" and out["takes"][0]["phases"]["source"] == "agent"
    cut = run("gestures.trim", gesture=saved, start=0.3, end=1.6)["takes"][0]
    assert cut["trim"] == [0.3, 1.6] and cut["phases"]["grasp"] == 0.3 and cut["phases"]["back"] == 1.6
    res = rt.bus.execute("gestures.trim", {"gesture": saved, "start": 1.6, "end": 1.9}, actor="human")
    assert not res.ok and res.error["code"] == "trim_action"


def test_delete_asks_the_agent_first(run, rt, saved):
    res = rt.bus.execute("gestures.delete", {"gesture": saved}, actor="agent")
    assert not res.ok and res.error["code"] == "confirmation_required"
    assert rt.bus.execute("gestures.delete", {"gesture": saved}, actor="agent", confirmed=True).ok
    assert run("gestures.list")["gestures"] == []


def test_assign_to_a_step_and_plan(run, rt, bolt, saved):
    out = run("gestures.assign", actor="agent", step=bolt, gesture=saved)
    assert out["repeats"]["real"] == 26 and out["real_seconds"] > out["duration"]
    mine = rt.project.document.ext["gestures"]
    assert mine["steps"][bolt]["gesture"] == saved
    # La copia del proyecto no lleva los puntos de la cámara.
    hand = mine["library"][saved]["takes"][0]["hands"]["right"]
    assert "image" not in hand and "world" not in hand
    target = run("gestures.plan", step=bolt)["targets"]["p_bolt"]
    assert target["axis"] == pytest.approx([0, 0, 1], abs=1e-3) and target["point"][2] == pytest.approx(18, abs=0.5)
    # Borrado de la biblioteca, el proyecto lo sigue enseñando.
    run("gestures.delete", gesture=saved)
    assert run("gestures.assign", step=bolt, gesture=saved, yaw=90)["gesture"] == saved
    run("project.undo")
    run("gestures.assign", step=bolt, gesture=None)
    assert "gestures" not in rt.project.document.ext


def test_plan_without_gesture(rt, bolt):
    res = rt.bus.execute("gestures.plan", {"step": bolt}, actor="human")
    assert not res.ok and res.error["code"] == "no_gesture"


def test_export_and_import(run, rt, saved):
    out = run("gestures.export", gesture=saved)
    raw = json.loads(open(out["path"], encoding="utf-8").read())
    assert raw["format"] == "agent3d.gesture" and raw["takes"][0].get("video") is None
    back = run("gestures.import", path=out["path"])
    assert back["copied"] and back["id"] != saved and len(run("gestures.list")["gestures"]) == 2


def test_dataset(run, rt, saved):
    job = run("gestures.export_dataset")
    done = rt.jobs.wait(job.id, timeout=30)
    assert done.status == "done", done.error
    index = json.loads(open(f"{done.result['path']}/index.json", encoding="utf-8").read())
    item = index["items"][0]
    data = np.load(f"{done.result['path']}/{item['data']}")
    assert item["label"] == "tighten" and item["tool_size"] == "5" and data["right_posture"].shape == (FRAMES, 17) and data["right_image"].shape == (FRAMES, 21, 3)
    assert set(np.unique(data["phase"])) == {0, 1, 2, 3, 4}


def test_open_never_touches_the_camera(run, rt):
    assert "la enciende la persona" in run("gestures.open", actor="agent", tool="hex_key", label="tighten")["camera"]
    res = rt.bus.execute("gestures.open", {"tool": "sierra"}, actor="agent")
    assert not res.ok and res.error["code"] == "tool_unknown"


def test_video_needs_a_real_take(rt, saved):
    from fastapi.testclient import TestClient

    from agent3d.api.app import create_app

    client = TestClient(create_app(rt), headers={"host": "127.0.0.1"})
    url = f"/api/x/gestures/video/{saved}/t_toma0001"
    assert client.get(url).status_code == 404
    assert client.put(url, content=b"nada de video", headers={"content-type": "video/webm"}).status_code == 400
    assert client.put(url, content=b"\x1a\x45\xdf\xa3" + b"0" * 64, headers={"content-type": "video/webm"}).status_code == 200
    assert client.get(url).status_code == 200
    assert client.get("/api/x/gestures/model").status_code == 409
