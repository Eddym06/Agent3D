"""La vista explosionada se calcula igual en la interfaz y en el servidor, y la IA la encuadra entera."""

import json
import os
from pathlib import Path

import numpy as np
import pytest

from agent3d.plugins.assembly.explode import _corners, offsets, seen_box, stagger

REPO = Path(__file__).parents[3]
PARITY = REPO / "frontend" / "src" / "plugins" / "viewer" / "parity.json"


@pytest.mark.parametrize("sample", ["prensa", "biela", "sueltas"])
def test_parity_with_the_interface(rt, run, sample):
    run("project.open", path=str(REPO / "examples" / ("biela/biela.a3d" if sample == "biela" else "prensa/prensa.a3d")))
    doc = rt.project.document
    if sample == "sueltas":  # Sin pasos ni juntas: se abre desde el centro, por grupos
        doc.steps, doc.joints = [], {}
    out = [{"part": i, "offset": move.tolist(), "turn": turn} for i, (move, turn) in offsets(doc).items()]
    if os.environ.get("AGENT3D_PARITY"):
        data = json.loads(PARITY.read_text("utf-8")) if PARITY.exists() else {}
        data[sample] = {"document": {
            "steps": [{"parts": s.parts, "path": [{"position": p.position} for p in s.path[:1]]} for s in doc.steps],
            "joints": {k: j.model_dump(include={"parent", "child", "type", "axis"}) for k, j in doc.joints.items()},
            "groups": {k: {"parent": g.parent} for k, g in doc.groups.items()},
            "parts": {k: p.model_dump(include={"geometry", "home", "parent"}) for k, p in doc.parts.items()},
            "geometries": {k: g.model_dump(include={"bbox_min", "bbox_max"}) for k, g in doc.geometries.items()}}, "offsets": out}
        PARITY.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), "utf-8", newline="\n")
    saved = json.loads(PARITY.read_text("utf-8"))[sample]["offsets"]
    assert len(out) == len(doc.parts) and max(np.linalg.norm(x["offset"]) for x in out) > 1
    for mine, old in zip(out, saved, strict=True):
        assert mine["part"] == old["part"] and mine["offset"] == pytest.approx(old["offset"], abs=1e-6) and mine["turn"] == pytest.approx(old["turn"])


def test_first_out_is_what_is_outside():
    assert stagger(0, 0) == 0 and stagger(1, 1) == 1 and stagger(0.3, 0) > stagger(0.3, 1)


@pytest.mark.parametrize("value", [0.0, 0.5, 1.0])
def test_view_look_frames_what_is_seen(rt, run, value):
    """Todo lo despiezado entra en la imagen, también en una cuadrada, y la llena: no se aleja de más."""
    run("project.open", path=str(REPO / "examples" / "prensa" / "prensa.a3d"))
    rt.project.session.explode = value
    for view in ("iso", "front", "top"):
        cam = run("view.look", view=view)
        box = seen_box(rt.project.document, rt.project.document.parts.values(), value)
        eye, target = np.array(cam["position"]), np.array(cam["target"])
        front = (target - eye) / np.linalg.norm(target - eye)
        right = np.cross(front, (0, 0, 1))
        right /= np.linalg.norm(right)
        v = _corners(*box) - eye
        share = max(np.abs(v @ side / (v @ front)).max() for side in (right, np.cross(right, front))) / np.tan(np.radians(cam["fov"] / 2))
        assert np.allclose(target, (box[0] + box[1]) / 2) and 0.7 < share < 0.9, view
