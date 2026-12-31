"""Una imagen por paso, para la guía. La hace el visor si hay una ventana abierta en Armar; si no, el servidor.

Viaja con el proyecto en resultados/guide/ junto a la huella de lo que enseña: si el paso o las piezas cambian, se sabe que ya no corresponde.
"""

from __future__ import annotations

import io
import json
import math
import re
import threading
import uuid
from typing import TYPE_CHECKING, Any

import numpy as np
from PIL import Image

from ...core.errors import A3DError
from ...core.models import Camera, Document, Step
from ...core.project import Project
from ..agent.render import render
from ..motion.kinematics import matrix_pose, pose_matrix
from ..motion.shapes import solid
from ..steps.status import before, part_key
from ..steps.trajectory import pose_at

if TYPE_CHECKING:
    from ...core.bus import Context
    from ...core.runtime import Runtime

INDEX = "guide/imagenes.json"
WIDTH, HEIGHT = 1080, 720
GREY = "#c9ced2"
VIEW = np.array([1.0, -1.25, 0.85])
GRAIN = 1.5  # mm
_skins: dict[tuple[Any, str], np.ndarray] = {}
_waiting: dict[str, dict[str, Any]] = {}


def file_of(sid: str) -> str:
    return "guide/" + re.sub(r"[^\w\-]", "_", sid) + ".jpg"


def image_key(doc: Document, step: Step) -> str:
    from .content import digest

    earlier = doc.steps[: next(k for k, s in enumerate(doc.steps) if s.id == step.id) + 1]  # También se ven los cables ya puestos
    look = [(p, part_key(doc, p), doc.parts[p].color, doc.parts[p].material, *([f] if (f := doc.parts[p].finish) else [])) for p in [*before(doc, step), *step.parts]]
    return digest(["modelos", step.model_dump(include={"parts", "path", "turns", "axis", "action", "cables"}), look, [doc.cables[c].model_dump() for s in earlier for c in s.cables if c in doc.cables]])


def shown_at(doc: Document, step: Step) -> float:
    """Fase en que se dibuja el paso: la pieza a punto de entrar o, si es la primera, ya en su sitio."""
    return 0.0 if before(doc, step) else 1.0


def _index(project: Project) -> dict[str, str]:
    try:
        raw = json.loads(project.results[INDEX])
        return {str(k): str(v) for k, v in raw.items()}
    except (KeyError, ValueError, AttributeError):
        return {}


def image_state(project: Project, doc: Document) -> dict[str, dict[str, Any]]:
    """Por paso: `url` de la imagen o null, y si ya no corresponde al diseño."""
    known, out = _index(project), {}
    for s in doc.steps:
        name = file_of(s.id)
        if name not in project.results or s.id not in known:
            out[s.id] = {"url": None, "stale": False}
            continue
        out[s.id] = {"url": f"/api/x/guide/images/{s.id}.jpg?v={known[s.id]}", "stale": known[s.id] != image_key(doc, s)}
    return out


def _view(step: Step) -> np.ndarray:
    """La esquina de siempre, cambiada de lado cuando la pieza entra por detrás o por debajo: si no, lo montado la taparía."""
    view = VIEW.copy()
    if step.path:
        at = np.array(step.path[0].position, float)
        k = int(np.argmax(np.abs(at)))
        if at[k] * view[k] < 0:
            view[k] = -view[k]
    return view


def _skin(ctx: Context, geometry: str) -> np.ndarray:
    """Puntos repartidos por la superficie de una pieza, a `GRAIN` mm o menos."""
    from ..cables.route import _surface

    key = (ctx.geometry, geometry)
    if key not in _skins:
        if len(_skins) > 400:
            _skins.clear()
        s = solid(ctx.geometry, geometry, "draft")
        _, first = np.unique(np.round((spots := np.vstack([s.vertices, *_surface(s.vertices, s.faces, GRAIN * 0.8)])) / GRAIN).astype(int), axis=0, return_index=True)
        _skins[key] = spots[first]
    return _skins[key]


def _clear_view(ctx: Context, step: Step, view: np.ndarray) -> np.ndarray:
    """La esquina desde la que se ve lo del paso: sus piezas donde empiezan o, si solo son cables, los cables. Se queda la de siempre salvo que otra enseñe bastante más."""
    from ..cables import path  # Aquí dentro: `cables` y la guía se necesitan una a otra al arrancar

    doc = ctx.doc
    placed, skin, lines, worth = before(doc, step), [], [], []
    turn = {pid: k for k, s in enumerate(doc.steps) for pid in s.parts}
    for cable in (doc.cables[i] for i in step.cables if i in doc.cables and not step.parts):
        if (c := path.of(doc, cable)) is None:
            continue
        line, along = c.sample(2.0)
        first, last = (turn.get(cable.points[k].anchor.part, -1) for k in (0, -1))
        far = along if first > last else along[-1] - along  # Desde la pieza más nueva, que es donde se conecta
        lines.append(line)
        worth.append(np.where(far < 0.4 * along[-1], 3.0, 1.0))
    for pid in step.parts:
        turned, at = pose_at(doc, step, pid, shown_at(doc, step))
        lines.append(_skin(ctx, doc.parts[pid].geometry) @ turned.T + at)
        worth.append(np.full(len(lines[-1]), 1.0 / len(lines[-1])))  # Un tornillo cuenta igual que una placa
    if not lines or not placed:
        return view
    pts, weight = np.vstack(lines), np.concatenate(worth)
    for pid in placed:
        m = pose_matrix(doc.parts[pid].home)
        skin.append(_skin(ctx, doc.parts[pid].geometry) @ m[:3, :3].T + m[:3, 3])
    cloud = np.vstack(skin)

    def seen(corner: np.ndarray) -> float:
        """Parte del cable que no tiene ninguna superficie delante, mirando desde esa esquina."""
        way = corner / np.linalg.norm(corner)
        side = np.cross([0.0, 0, 1], way)
        side /= np.linalg.norm(side)
        flat = np.column_stack([side, np.cross(way, side)])
        low = np.minimum((cloud @ flat).min(axis=0), (pts @ flat).min(axis=0))
        at, mine = (((x @ flat - low) / (GRAIN * 1.5)).astype(int) for x in (cloud, pts))
        front = np.full(np.maximum(at.max(axis=0), mine.max(axis=0)) + 1, -np.inf)
        np.maximum.at(front, tuple(at.T), cloud @ way)
        return float(np.average(front[tuple(mine.T)] < pts @ way + 2 * GRAIN, weights=weight))

    corners = [view * np.array(f, float) for f in ((1, 1, 1), (1, -1, 1), (-1, 1, 1), (-1, -1, 1), (1, 1, -1), (1, -1, -1), (-1, 1, -1), (-1, -1, -1))]
    rate = [seen(c) for c in corners]
    best = int(np.argmax(rate))
    return corners[best] if rate[best] > (rate[0] * 1.6 + 0.02 if step.parts else rate[0] + 0.1) else view  # Una pieza siempre se tapa por detrás a sí misma


def camera_for(ctx: Context, step: Step, aspect: float) -> Camera:
    """Encuadra lo ya montado y las piezas del paso, donde empiezan y donde acaban."""
    doc, points = ctx.doc, []
    start = shown_at(doc, step)
    for pid in [*before(doc, step), *step.parts]:
        g = doc.geometries[doc.parts[pid].geometry]
        corners = np.array([[x, y, z] for x in (g.bbox_min[0], g.bbox_max[0]) for y in (g.bbox_min[1], g.bbox_max[1]) for z in (g.bbox_min[2], g.bbox_max[2])])
        for phase in ((start, 1.0) if pid in step.parts else (1.0,)):
            if pid in step.parts:
                r, p = pose_at(doc, step, pid, phase)
            else:
                m = pose_matrix(doc.parts[pid].home)
                r, p = m[:3, :3], m[:3, 3]
            points.append(corners @ r.T + p)
    cloud = np.vstack(points) if points else np.array([[-50.0, -50, 0], [50, 50, 50]])
    back = _clear_view(ctx, step, _view(step))
    back /= np.linalg.norm(back)
    right = np.cross([0, 0, 1], back)
    right /= np.linalg.norm(right)
    up = np.cross(back, right)
    # Lo justo para que quepa: se mide sobre los ejes de la imagen y no con una esfera, que dejaría mucho papel en blanco.
    x, y = cloud @ right, cloud @ up
    center = right * (x.min() + x.max()) / 2 + up * (y.min() + y.max()) / 2 + back * float((cloud @ back).mean())
    fov = 24.0
    half = math.tan(math.radians(fov) / 2)
    rel = cloud - center
    distance = max(float(np.max(np.abs(rel @ up) / half + rel @ back)), float(np.max(np.abs(rel @ right) / (half * aspect) + rel @ back)), 1.0) * 1.08
    return Camera(position=tuple((center + back * distance).tolist()), target=tuple(center.tolist()), fov=fov)


def _draw_here(ctx: Context, step: Step, camera: Camera) -> bytes:
    """Sin navegador: las piezas del paso con su color y lo ya montado en gris."""
    doc = ctx.doc.model_copy()
    done, parts = before(ctx.doc, step), {}
    for pid in done:
        p = ctx.doc.parts[pid]
        parts[pid] = p.model_copy(update={"pose": p.home, "color": GREY, "visible": True})
    for pid in step.parts:
        r, at = pose_at(ctx.doc, step, pid, shown_at(ctx.doc, step))
        m = np.eye(4)
        m[:3, :3], m[:3, 3] = r, at
        parts[pid] = ctx.doc.parts[pid].model_copy(update={"pose": matrix_pose(m), "visible": True})
    doc.parts = parts
    return _jpeg(Image.fromarray(render(doc, ctx.geometry, camera, WIDTH, HEIGHT, set())))


def _jpeg(im: Image.Image) -> bytes:
    if im.mode == "RGBA":
        paper = Image.new("RGB", im.size, "white")
        paper.paste(im, mask=im.getchannel("A"))
        im = paper
    out = io.BytesIO()
    im.convert("RGB").save(out, "JPEG", quality=88, optimize=True)
    return out.getvalue()


def _ask_viewer(ctx: Context, step: Step, camera: Camera, wait: float) -> bytes | None:
    token = "gui_" + uuid.uuid4().hex[:12]
    slot = _waiting[token] = {"event": threading.Event(), "png": None}
    try:
        ctx.emit("guide.capture", {"id": token, "step": step.id, "phase": shown_at(ctx.doc, step), "width": WIDTH, "height": HEIGHT, "camera": camera.model_dump()})
        limit = wait
        while limit > 0 and not slot["event"].wait(0.25):
            ctx.job.check()
            limit -= 0.25
        return slot["png"]
    finally:
        _waiting.pop(token, None)


def receive(token: str, raw: bytes) -> None:
    """Imagen que envía el visor. Se decodifica y se vuelve a codificar: nunca se guardan los bytes recibidos."""
    slot = _waiting.get(token)
    if slot is None:
        raise A3DError("capture_expired", "Esa imagen ya no se espera.", status=410)
    try:
        with Image.open(io.BytesIO(raw), formats=["PNG"]) as im:
            if im.width * im.height > 4096 * 4096:
                raise ValueError("demasiado grande")
            slot["png"] = _jpeg(im.convert("RGBA"))
    except (OSError, ValueError, Image.DecompressionBombError) as exc:
        raise A3DError("capture_invalid", "La imagen recibida no es válida.") from exc
    slot["event"].set()


def illustrate(ctx: Context, sids: list[str] | None, again: bool) -> dict[str, Any]:
    project, doc = ctx.app.project, ctx.doc
    now = image_state(project, doc)
    todo = [s for s in doc.steps if (s.id in sids if sids else True) and (again or sids or not now[s.id]["url"] or now[s.id]["stale"])]
    ask = ctx.app.hub.clients > 0
    made: dict[str, tuple[bytes, str]] = {}
    sources = {"viewer": 0, "server": 0}
    for n, s in enumerate(todo):
        ctx.job.progress(n / len(todo), f"Paso {doc.steps.index(s) + 1}: {s.title}")
        camera = camera_for(ctx, s, WIDTH / HEIGHT)
        image = _ask_viewer(ctx, s, camera, 8 if n == 0 else 15) if ask else None
        if image is None:
            ask = False  # Nadie está en Armar: no se espera en cada paso.
            image = _draw_here(ctx, s, camera)
            sources["server"] += 1
        else:
            sources["viewer"] += 1
        made[s.id] = image, image_key(doc, s)
    with ctx.app.bus.lock:
        if ctx.app.project is not project:
            raise A3DError("project_changed", "Se abrió otro proyecto mientras se dibujaba.", hint="Vuelve a crear las imágenes.")
        ids = {s.id for s in project.document.steps}
        index = {k: v for k, v in {**_index(project), **{k: v[1] for k, v in made.items()}}.items() if k in ids}
        for sid, (image, _) in made.items():
            project.results[file_of(sid)] = image
        for name in [k for k in project.results if k.startswith("guide/") and k.endswith(".jpg") and k not in {file_of(x) for x in index}]:
            del project.results[name]
        project.results[INDEX] = json.dumps(index).encode()
        if made:
            project.touch()
    ctx.app.publish_project(ctx.actor)
    ctx.emit("guide.changed", {"images": list(made)})
    return {"drawn": len(made), "kept": len(doc.steps) - len(made), "from_viewer": sources["viewer"], "from_server": sources["server"]}


def read(rt: Runtime, sid: str) -> bytes:
    raw = rt.project.results.get(file_of(sid))
    if raw is None:
        raise A3DError("image_not_found", "Ese paso todavía no tiene imagen.", status=404, hint="Créalas con guide.illustrate.")
    return raw
