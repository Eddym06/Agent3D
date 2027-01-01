"""Hacer un video: qué se graba, quién lo graba y qué pasa si la ventana falla. La ventana se finge; los fotogramas los prueba el frontend."""

import threading
import time
import types

import pytest
from fastapi.testclient import TestClient

from agent3d.api.app import create_app
from agent3d.core.errors import A3DError
from agent3d.plugins import video
from agent3d.plugins.agent.tools import call_tool

MP4 = b"\0\0\0\x18ftypisom" + bytes(40)


@pytest.fixture
def web(prensa):
    with TestClient(create_app(prensa)) as client:
        yield client


@pytest.fixture
def window(prensa, web, monkeypatch):
    """Una ventana abierta: cuenta como cliente y hace lo que diga `act(id, post)` al llegar el encargo."""
    monkeypatch.setattr(type(prensa.hub), "clients", property(lambda _: 1))
    seen = []

    def open_(act):
        def post(vid, what, body=b"", **query):
            return web.post(f"/api/x/video/{vid}/{what}", params={"window": "w1", **query}, content=body)

        def hear(event):
            if event.type == "video.wanted":
                seen.append(event.data["id"])
                threading.Thread(target=act, args=(event.data["id"], post), daemon=True).start()

        prensa.hub.listen(hear)
        return seen

    return open_


def make(rt, run, **params):
    return rt.jobs.wait(run("video.make", **params).id, 30)


def test_without_a_window_it_says_so(prensa, run):
    info = make(prensa, run)
    assert info.status == "failed" and info.error["code"] == "browser_needed" and not video._shoots


def test_the_first_window_films_and_the_file_is_served(prensa, run, web, window):
    got = {}

    def act(vid, post):
        got["order"] = post(vid, "claim").json()["order"]
        got["second"] = web.post(f"/api/x/video/{vid}/claim", params={"window": "w2"}).json()["order"]
        got["stranger"] = web.post(f"/api/x/video/{vid}/progress", params={"window": "w2"}).status_code
        post(vid, "progress", done=10, total=40)
        got["look"] = call_tool(prensa, "agent_look", {"view": "iso"})
        post(vid, "file", MP4, seconds=12.345, codec="h264")

    window(act)
    info = make(prensa, run, shape="tall", title="Mi prensa")
    assert info.status == "done", info.error
    r, order = info.result, got["order"]
    assert got["second"] is None and got["stranger"] == 410 and "grabando" in str(got["look"])
    assert (order["width"], order["height"]) == (720, 1280) and order["title"] == "Mi prensa"
    assert r["seconds"] == 12.35 or r["seconds"] == 12.34
    assert r["file"].endswith("Mi prensa.mp4") and "note" not in r and not video._shoots
    assert web.get(r["url"]).content == MP4 and web.get(r["url"], headers={"range": "bytes=4-7"}).content == b"ftyp"


def test_what_goes_wrong_in_the_window_reaches_who_asked(prensa, run, window, monkeypatch):
    window(lambda vid, post: (post(vid, "claim"), post(vid, "failed", message="Sin memoria")))
    info = make(prensa, run)
    assert info.error["code"] == "video_failed" and info.error["hint"] == "Sin memoria"


def test_a_browser_that_cannot_film_and_one_that_dies(prensa, run, window, monkeypatch):
    monkeypatch.setattr(video, "CLAIM", 0.6)
    monkeypatch.setattr(video, "SILENCE", 0.6)
    acts = [lambda vid, post: post(vid, "claim", cannot=True), lambda vid, post: post(vid, "claim"), lambda vid, post: None]
    window(lambda vid, post: acts.pop(0)(vid, post))
    assert [make(prensa, run).error["code"] for _ in range(3)] == ["browser_cannot_film", "video_lost", "browser_needed"]


def test_cancel_stops_the_window_and_frees_the_place(prensa, run, window):
    after, ready = [], threading.Event()

    def act(vid, post):
        post(vid, "claim")
        ready.set()
        while (code := post(vid, "progress", done=1, total=9).status_code) != 410:
            time.sleep(0.05)
        after.append(code)

    window(act)
    job = run("video.make")
    assert ready.wait(10)
    busy = prensa.jobs.wait(run("video.make").id, 10)
    assert busy.error["code"] == "video_busy"
    prensa.jobs.cancel(job.id)
    assert prensa.jobs.wait(job.id, 10).status == "cancelled" and not video._shoots
    for _ in range(100):
        if after:
            break
        time.sleep(0.05)
    assert after == [410]


def _plan(rt, **params):
    return [s["kind"] for s in video.plan(types.SimpleNamespace(doc=rt.project.document, app=rt), video.MakeParams(**params))]


def test_by_default_it_films_what_the_project_has(prensa):
    doc = prensa.project.document
    assert doc.steps and _plan(prensa)[:3] == ["tour", "build", "cut"]
    doc.steps = []
    assert _plan(prensa)[:3] == ["tour", "explode", "cut"]
    assert _plan(prensa, scenes=["cut", "tour"]) == ["cut", "tour"]
    with pytest.raises(A3DError) as no_steps:
        _plan(prensa, scenes=["build"])
    with pytest.raises(A3DError) as no_run:
        _plan(prensa, runs=["run_no_existe"], scenes=["run"])
    assert "steps.propose" in no_steps.value.hint and no_run.value.code == "run_not_found"
    for part in list(doc.parts)[1:]:
        doc.parts[part].visible = False
    assert _plan(prensa) == ["tour", "cut"]


def test_a_simulation_is_filmed_only_if_it_is_of_this_design(prensa, run):
    with pytest.raises(A3DError) as none:
        _plan(prensa, scenes=["run"])
    assert none.value.code == "nothing_to_film"
    info = prensa.jobs.wait(run("motion.simulate", duration=0.1).id, 60)
    assert info.status == "done", info.error
    rid = info.result["run"]
    assert _plan(prensa)[-1] == "run" and _plan(prensa, scenes=["run"], runs=[rid]) == ["run"]
    next(iter(prensa.project.document.parts.values())).density = 1234.0
    with pytest.raises(A3DError) as old:
        _plan(prensa, scenes=["run"], runs=[rid])
    assert old.value.code == "run_stale" and "run" not in _plan(prensa)
