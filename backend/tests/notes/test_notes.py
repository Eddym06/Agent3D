"""Notas: anclaje, vista, dibujo, imagen para la IA y aviso si las piezas se movieron."""

from __future__ import annotations

import base64
import io
import json
import zipfile

import numpy as np
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from agent3d.api.app import create_app
from agent3d.core.models import Stroke
from agent3d.core.project import Project
from agent3d.plugins.agent.capture import image_path
from agent3d.plugins.agent.tools import call_tool
from agent3d.plugins.notes import picture

CAMERA = {"position": [260, -320, 220], "target": [0, 0, 20]}


@pytest.fixture
def shot(rt):
    """Una captura gris de 800×500, como las que deja agent.look."""

    def _shot(cid="cap_0123456789", size=(800, 500)):
        Image.new("RGB", size, "#808080").save(image_path(rt, cid), "PNG")
        return cid

    return _shot


def pixels(raw):
    return np.asarray(Image.open(io.BytesIO(raw)).convert("RGB")).astype(int)


def test_old_behaviour_still_holds(prensa, run):
    face = next(iter(prensa.project.document.geometries[prensa.project.document.parts["p_base"].geometry].faces))
    note = call_tool(prensa, "annotations_add", {"text": "Mira", "anchor": {"part": "p_base", "face": face.id}})["result"]
    assert note["author"] == "agent" and tuple(note["anchor"]["point"]) == face.center and note["view"] is None
    run("annotations.edit", note=note["id"], resolved=True)
    assert prensa.project.document.annotations[note["id"]].resolved
    run("annotations.delete", note=note["id"])
    run("project.undo")
    assert note["id"] in prensa.project.document.annotations
    for bad, code in (({"text": "x", "anchor": {}}, "anchor_invalid"), ({"text": " ", "anchor": {"part": "p_base"}}, "note_empty"),
                      ({"text": "x", "anchor": {"part": "p_base", "face": "f_no"}}, "face_not_found")):
        assert prensa.bus.execute("annotations.add", bad).error["code"] == code


def test_the_agent_draws_on_what_it_saw_and_reads_it_back(prensa, run, shot):
    out = call_tool(prensa, "annotations_add", {
        "text": "Falta sitio", "anchor": {"part": "p_rod"}, "capture": shot(), "view": {"camera": CAMERA},
        "marks": [{"shape": "circle", "points": [[0.4, 0.4], [0.6, 0.6]]}, {"shape": "arrow", "points": [[0.9, 0.1], [0.62, 0.42]]}]})
    assert out["ok"], out
    note = out["result"]
    assert note["view"]["aspect"] == pytest.approx(1.6) and len(note["strokes"]) == 3 and note["strokes"][0]["color"] == "#d4581f"
    got = call_tool(prensa, "annotations_read", {"note": note["id"]})
    assert got["result"]["image_source"] == "saved" and got["result"]["has_drawing"] and len(got["images"]) == 1
    im = pixels(base64.b64decode(got["images"][0]["data"]))
    assert im.shape == (500, 800, 3)
    orange = (im[..., 0] - im[..., 2]) > 120
    assert orange[250, 478:483].any() and orange[198:203, 400].any()  # El círculo pasa por donde se pidió.
    assert not orange[250, 400] and not orange[:20].any()
    assert (np.abs(im[5, 5] - 128) <= 1).all()  # Fuera del dibujo, la imagen no cambia.


def test_answering_on_the_same_picture_can_be_undone(prensa, run, shot):
    note = run("annotations.add", text="Aquí", capture=shot(), view={"camera": CAMERA}, strokes=[{"points": [[0.1, 0.1], [0.2, 0.1]]}])
    before = prensa.project.results[note["view"]["capture"]]
    assert note["strokes"][0]["color"] == "#2f78d4"
    run("annotations.draw", note=note["id"], marks=[{"shape": "box", "points": [[0.5, 0.5], [0.7, 0.7]]}], actor="agent")
    now = prensa.project.document.annotations[note["id"]]
    assert len(now.strokes) == 2 and now.strokes[1].color == "#d4581f" and prensa.project.results[now.view.capture] != before
    run("project.undo")
    assert prensa.project.results[prensa.project.document.annotations[note["id"]].view.capture] == before


def test_warns_when_parts_moved_since(prensa, run):
    note = run("annotations.add", text="Holgura", anchor={"part": "p_moving"})
    calm = run("annotations.list")["notes"][0]["since"]
    assert calm == {"known": True, "moved": [], "gone": []}
    run("parts.move", parts=["p_moving"], translate=[3, 0, 0])
    assert [m["part"] for m in run("annotations.read", note=note["id"])["since"]["moved"]] == ["p_moving"]
    run("project.undo")
    assert not run("annotations.list")["notes"][0]["since"]["moved"]
    run("parts.delete", parts=["p_rod"])
    assert [g["part"] for g in run("annotations.list")["notes"][0]["since"]["gone"]] == ["p_rod"]


def test_without_a_picture_it_is_drawn_from_the_same_camera(prensa, run, monkeypatch):
    seen = {}

    def fake(doc, store, cam, w, h, hl, cut=None):
        seen.update(cam=cam, hidden=[p.id for p in doc.parts.values() if not p.visible], size=(w, h))
        return np.full((h, w, 3), 200, np.uint8)

    monkeypatch.setattr("agent3d.plugins.notes.render", fake)
    note = run("annotations.add", view={"camera": CAMERA, "aspect": 1.5, "hidden": ["p_base", "p_nada"]}, strokes=[{"points": [[0.5, 0.5], [0.6, 0.6]]}])
    out = run("annotations.read", note=note["id"])
    assert out["image_source"] == "now" and seen["size"] == (1200, 800) and seen["hidden"] == ["p_base"]
    assert list(seen["cam"].position) == CAMERA["position"]


def test_going_back_restores_the_view_and_moves_nothing(prensa, run):
    note = run("annotations.add", text="Por dentro", view={"camera": CAMERA, "explode": 0.4, "section": {"enabled": True, "normal": [0, 1, 0], "offset": 5}})
    revision = prensa.project.revision
    run("annotations.show", note=note["id"])
    s = prensa.project.session
    assert s.explode == 0.4 and s.section.enabled and list(s.camera.position) == CAMERA["position"] and prensa.project.revision == revision


def test_saved_with_the_project_and_cleaned_when_unused(prensa, run, shot, tmp_path):
    keep = run("annotations.add", text="Se queda", capture=shot(), view={"camera": CAMERA}, strokes=[{"points": [[0.1, 0.1], [0.3, 0.3]]}])
    drop = run("annotations.add", text="Se va", capture=shot(), view={"camera": CAMERA}, strokes=[{"points": [[0.1, 0.1], [0.3, 0.3]]}])
    run("annotations.delete", note=drop["id"])
    path = prensa.home / "proyectos" / "con-notas.a3d"
    prensa.project.save(path)
    assert f"resultados/notas/{keep['id']}.png" in zipfile.ZipFile(path).namelist()
    run("project.open", path=str(path))
    assert [k for k in prensa.project.results if k.startswith("notas/")] == [f"notas/{keep['id']}.png"]
    assert run("annotations.read", note=keep["id"])["image_source"] == "saved"


def test_projects_from_before_open_the_same(prensa, run, tmp_path):
    run("annotations.add", text="Antigua", anchor={"part": "p_base"})
    path = tmp_path / "nuevo.a3d"
    prensa.project.save(path)
    old = tmp_path / "viejo.a3d"
    with zipfile.ZipFile(path) as a, zipfile.ZipFile(old, "w") as b:
        for n in a.namelist():
            raw = a.read(n)
            if n == "manifest.json":
                m = json.loads(raw)
                m["document"]["ext"].pop("notes")
                for note in m["document"]["annotations"].values():
                    del note["view"], note["strokes"]
                raw = json.dumps(m).encode()
            b.writestr(n, raw)
    prensa.replace_project(Project.load(old), "human")
    (note,) = run("annotations.list")["notes"]
    assert note["text"] == "Antigua" and note["since"]["known"] is False and not note["has_view"]


def test_uploads_are_checked(prensa, run):
    with TestClient(create_app(prensa)) as c:
        assert c.post("/api/x/notes/captures", content=b"no soy un png").status_code == 400
        buf = io.BytesIO()
        Image.new("RGB", (640, 400), "white").save(buf, "PNG")
        cid = c.post("/api/x/notes/captures", content=buf.getvalue()).json()["id"]
        note = run("annotations.add", capture=cid, view={"camera": CAMERA}, strokes=[{"points": [[0.5, 0.5]], "width": 20}])
        r = c.get(f"/api/x/notes/{note['id']}.png")
        assert r.status_code == 200 and (pixels(r.content)[200, 320] == [0x2F, 0x78, 0xD4]).all()
        assert c.get("/api/x/notes/n_no.png").status_code == 404
    assert prensa.bus.execute("annotations.add", {"text": "x", "capture": "cap_ffffffffff", "view": {"camera": CAMERA}}).error["code"] == "capture_expired"
    assert prensa.bus.execute("annotations.add", {"text": "x", "capture": "../../etc", "view": {"camera": CAMERA}}).error["code"] == "capture_invalid"


def test_arrow_head_keeps_its_shape_in_wide_views():
    (line, head) = picture.shape("arrow", [(0.1, 0.5), (0.5, 0.5)], 2.0)
    assert line[-1] == (0.5, 0.5) and head[1] == (0.5, 0.5)
    left, right = head[0], head[2]
    assert left[0] == pytest.approx(right[0]) and left[1] + right[1] == pytest.approx(1.0) and left[0] < 0.5
    raw = picture.draw(Image.new("RGB", (400, 200), "black"), [Stroke(points=line, color="#ff0000", width=10)])
    assert (np.abs(pixels(raw)[100, 100] - [255, 0, 0]) < 12).all()


def test_reading_a_note_without_drawing_keeps_its_text(prensa, monkeypatch):
    from agent3d.core.errors import A3DError
    from agent3d.plugins import notes

    def fail(*_):
        raise A3DError("render_failed", "No se pudo dibujar.", hint="Abre Agent3D.")

    monkeypatch.setattr(notes, "_scene_image", fail)
    camera = {"position": [300, -300, 200], "target": [0, 0, 0], "fov": 35}
    made = prensa.bus.execute("annotations.add", {"text": "Roza aquí", "anchor": {"part": "p_moving"}, "view": {"camera": camera}}, actor="agent")
    assert made.ok, made.error
    note = made.result.get("note") or made.result.get("id")
    out = prensa.bus.execute("annotations.read", {"note": note}, actor="agent")
    assert out.ok and out.result["text"] == "Roza aquí" and "No se pudo dibujar" in out.result["image_error"] and "image" not in out.result


def test_a_request_from_the_person_reaches_the_ai(prensa, run):
    """La persona pide; la IA lo ve en cualquier respuesta, lo lee y lo cierra contestando."""
    assert run("annotations.requests")["requests"] == []
    nid = run("annotations.add", text="Hazla más alta", anchor={"part": "p_base"}, request=True)["id"]
    assert call_tool(prensa, "project_get_state", {})["pending_requests"] == 1
    got = call_tool(prensa, "annotations_requests", {"wait": 5})["result"]["requests"]
    assert [(r["id"], r["part"], r["text"]) for r in got] == [(nid, "p_base", "Hazla más alta")]
    call_tool(prensa, "annotations_edit", {"note": nid, "resolved": True, "reply": "Subida 5 mm."})
    assert run("annotations.requests")["requests"] == []
    assert "pending_requests" not in call_tool(prensa, "project_get_state", {})
    assert prensa.project.document.annotations[nid].reply == "Subida 5 mm."


def test_the_ai_cannot_ask_itself(prensa):
    note = call_tool(prensa, "annotations_add", {"text": "x", "anchor": {"part": "p_base"}, "request": True})["result"]
    assert note["request"] is False


def test_waiting_for_a_request_that_does_not_come(prensa, run):
    assert run("annotations.requests", wait=0.3) == {"requests": []}


def test_suggestions_and_a_request_without_a_place(prensa, run):
    """La IA propone en el «+»; la persona puede pedir sin señalar nada."""
    out = call_tool(prensa, "annotations_suggest", {"suggestions": [{"title": "¿Aguanta el apriete?"}]})["result"]
    assert out["suggestions"] == [{"title": "¿Aguanta el apriete?", "why": "", "ask": "¿Aguanta el apriete?"}]
    run("annotations.add", text="¿Aguanta el apriete?", request=True)
    assert [r["part"] for r in run("annotations.requests")["requests"]] == [None]
    assert prensa.project.document.ext["notes"]["suggestions"]  # Añadir una nota no las borra.
    call_tool(prensa, "annotations_suggest", {"suggestions": []})
    assert prensa.project.document.ext["notes"]["suggestions"] == []
    assert not call_tool(prensa, "annotations_add", {"text": "sin sitio", "request": True})["ok"]  # La IA sí necesita un sitio.


def test_the_id_of_a_request_opens_it(prensa, run):
    """annotations.requests entrega `id`: con ese nombre también se lee y se cierra."""
    run("annotations.add", text="Agrándalo", request=True, anchor={"part": "p_moving"})
    (req,) = run("annotations.requests", actor="agent")["requests"]
    assert call_tool(prensa, "annotations", {"do": "read", "id": req["id"]})["result"]["id"] == req["id"]
    assert call_tool(prensa, "annotations", {"do": "edit", "id": req["id"], "resolved": True, "reply": "Hecho"})["ok"]
    assert call_tool(prensa, "annotations", {"do": "read"})["error"]["code"] == "params_invalid"
