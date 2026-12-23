"""Escenas de uso: el objeto puesto en su sitio y usándose, con lo simulado y lo ilustrado siempre distinguidos."""

from __future__ import annotations

import re
import threading
from collections import OrderedDict
from typing import Any, Literal

import numpy as np
from fastapi import APIRouter, Request, Response
from pydantic import Field

from ...core.bus import Context, Params, command
from ...core.errors import A3DError, NotFound
from ...core.models import Document
from ...core.project import new_id
from ..motion.run import _list as list_runs
from ..motion.simulate import design_key
from . import bake, demo, examples
from .schema import Action, Label, Place, Prop, SceneData, Shot

router = APIRouter()
NOTE = ("`basis` dice de dónde sale cada movimiento: simulated = calculado con física en la simulación indicada; illustrated = animación dibujada, "
        "sin fuerzas ni choques: no demuestra que funcione así. Díselo siempre a quien pregunte.")
_cache: OrderedDict[tuple[Any, ...], tuple[dict[str, Any], np.ndarray]] = OrderedDict()
_lock = threading.Lock()


def _items(doc: Document) -> dict[str, dict[str, Any]]:
    return doc.ext.get("scenes", {}).get("items", {})


def _get(doc: Document, sid: str) -> dict[str, Any]:
    items = _items(doc)
    if sid not in items:
        raise NotFound("scene", sid, list(items))
    return items[sid]


def _data(item: dict[str, Any]) -> SceneData:
    return SceneData.model_validate(item["data"])


def baked(app: Any, doc: Document, sid: str) -> tuple[dict[str, Any], np.ndarray]:
    """Escena calculada. Se guarda mientras no cambien la escena, el diseño ni las simulaciones de las que sale."""
    item, project = _get(doc, sid), app.project
    runs = [a.get("run") for a in item["data"]["actions"] if a["kind"] == "simulation"]
    known = tuple((r, f"motion/{r}" in project.results, f"scenes/{r}" in project.results) for r in runs)
    looks = tuple((p.id, p.visible, p.name) for p in doc.parts.values())
    key = (doc.id, sid, repr(item), design_key(doc), known, looks, tuple(j.name for j in doc.joints.values()))
    with _lock:
        if key in _cache:
            _cache.move_to_end(key)
            return _cache[key]
    head, frames = bake.Baker(doc, project.geometry, _data(item), dict(project.results)).bake(item.get("design"))
    out = {"id": sid, "author": item["author"], **head}, frames
    with _lock:
        _cache[key] = out
        while len(_cache) > 6:
            _cache.popitem(last=False)
    return out


def _fill_ids(d: SceneData) -> None:
    taken = {x.id for group in (d.props, d.actions, d.labels) for x in group if x.id}
    for prefix, group in (("prop", d.props), ("act", d.actions), ("label", d.labels)):
        n = 1
        for x in group:
            if x.id:
                continue
            while f"{prefix}_{n}" in taken:
                n += 1
            x.id = f"{prefix}_{n}"
            taken.add(x.id)


def _write(ctx: Context, sid: str, data: SceneData, author: str) -> dict[str, Any]:
    """Valida, guarda y calcula. La escena conserva una copia de las simulaciones que usa: motion solo guarda las últimas."""
    _fill_ids(data)
    results = ctx.app.project.results
    for a in data.actions:
        if a.kind == "simulation" and a.run is None:
            runs = list_runs(ctx.app)
            if not runs:
                raise A3DError("run_not_found", "Todavía no hay simulaciones.", status=404, hint="Lanza una con motion.simulate.")
            a.run = runs[0]["run"]
    bake.check(ctx.doc, data, results)
    items = dict(_items(ctx.doc))
    items[sid] = {"id": sid, "author": author, "design": design_key(ctx.doc), "data": data.model_dump(mode="json")}
    ctx.doc.ext["scenes"] = {**ctx.doc.ext.get("scenes", {}), "items": items}
    for a in data.actions:
        if a.kind == "simulation" and (raw := results.get(f"motion/{a.run}")):
            results[f"scenes/{a.run}"] = raw
    used = {a["run"] for it in items.values() for a in it["data"]["actions"] if a.get("run")}
    # Las que ya no usa nadie se conservan un tiempo, para que deshacer funcione.
    for name in [k for k in results if k.startswith("scenes/") and k.removeprefix("scenes/") not in used][:-6]:
        del results[name]
    return _summary(baked(ctx.app, ctx.doc, sid)[0])


def _summary(head: dict[str, Any]) -> dict[str, Any]:
    keep = ("id", "title", "description", "duration", "basis", "author", "changed", "assumptions", "warnings")
    return {**{k: head[k] for k in keep},
            "actions": [{"id": a["id"], "title": a["title"], "kind": a["kind"], "basis": a["basis"], "start": a["start"], "end": a["end"],
                         **({"source": a["source"]} if "source" in a else {})} for a in head["actions"]],
            "props": [{"id": p["id"], "name": p["name"], "shape": p["shape"]} for p in head["props"]], "note": NOTE}


# --- Escribir -----------------------------------------------------------------------------------


class CreateParams(SceneData):
    pass


@command("scenes.create", "Crear escena de uso", kind="edit", examples=[{
    "title": "Cerrar la mordaza", "duration": 5, "place": {"kind": "table"},
    "props": [{"id": "taco", "name": "Taco de aluminio", "shape": "box", "size": [26, 44, 34], "position": [-25, 0, 24]}],
    "actions": [{"kind": "joint", "joint": "j_jaw", "name": "La mandíbula avanza", "start": 1, "end": 4, "keys": [{"t": 1, "value": 0}, {"t": 4, "value": -6}]}],
    "labels": [{"text": "Pieza sujeta", "prop": "taco", "start": 4}]}])
def create(ctx: Context, p: CreateParams) -> dict[str, Any]:
    """Crea una escena corta que enseña el objeto usándose: dónde está puesto (`place`), qué objetos sencillos entran en juego (`props`), qué se
    mueve y cuándo (`actions`), rótulos y cámara. Tiempos en segundos, medidas en mm, Z arriba. Todo parte del ensamble montado y no cambia el
    proyecto: los objetos no son piezas. Solo las acciones `simulation` cuentan como simuladas; el resto se marca como ilustrado. Para un
    movimiento con física, lanza antes motion.simulate. Lee `warnings`: dice si algo se atraviesa. Después, scenes.play y agent.look."""
    if len(_items(ctx.doc)) >= 50:
        raise A3DError("too_many", "Hay 50 escenas. Borra alguna antes de crear otra.")
    return _write(ctx, new_id("sc"), SceneData.model_validate(p.model_dump()), "agent" if ctx.actor == "agent" else "human")


class UpdateParams(Params):
    scene: str
    title: str | None = Field(None, min_length=1, max_length=120)
    description: str | None = Field(None, max_length=1000)
    duration: float | None = Field(None, ge=0.5, le=60, description="s")
    place: Place | None = None
    props: list[Prop] | None = Field(None, max_length=40, description="Sustituye todos los objetos")
    actions: list[Action] | None = Field(None, max_length=60, description="Sustituye todas las acciones")
    labels: list[Label] | None = Field(None, max_length=40, description="Sustituye todos los rótulos")
    shots: list[Shot] | None = Field(None, max_length=30, description="Sustituye todo el recorrido de cámara")
    assumptions: list[str] | None = Field(None, max_length=20)


@command("scenes.update", "Cambiar escena", kind="edit", examples=[{"scene": "sc_1a2b3c4d", "title": "Cómo se usa", "duration": 8}])
def update(ctx: Context, p: UpdateParams) -> dict[str, Any]:
    """Cambia los campos enviados de una escena; las listas se sustituyen enteras. Para tocar un solo elemento es más cómodo scenes.put.
    Sin campos, da por buena la escena con el diseño actual y quita el aviso de que el diseño cambió."""
    item = _get(ctx.doc, p.scene)
    given = {k: v for k, v in p.model_dump(exclude={"scene"}).items() if v is not None}
    return _write(ctx, p.scene, SceneData.model_validate({**item["data"], **given}), item["author"])


class PutParams(Params):
    scene: str
    props: list[Prop] = Field([], max_length=40)
    actions: list[Action] = Field([], max_length=60)
    labels: list[Label] = Field([], max_length=40)
    shots: list[Shot] = Field([], max_length=30, description="Sustituye el plano que haya en ese mismo instante")


@command("scenes.put", "Añadir a la escena", kind="edit", examples=[
    {"scene": "sc_1a2b3c4d", "labels": [{"text": "Gira a la derecha", "part": "p_1a2b3c4d", "start": 1, "end": 3}]},
    {"scene": "sc_1a2b3c4d", "actions": [{"id": "act_1", "kind": "hand", "part": "p_1a2b3c4d", "gesture": "grip", "start": 1, "end": 3}]}])
def put(ctx: Context, p: PutParams) -> dict[str, Any]:
    """Añade objetos, acciones, rótulos o planos de cámara a una escena, o sustituye los que tengan el mismo `id`. Lo demás no cambia."""
    item = _get(ctx.doc, p.scene)
    data = _data(item)
    for name in ("props", "actions", "labels"):
        now = list(getattr(data, name))
        for x in getattr(p, name):
            i = next((i for i, y in enumerate(now) if x.id and y.id == x.id), None)
            if i is None:
                now.append(x)
            else:
                now[i] = x
        setattr(data, name, now)
    fresh = {round(s.t, 3) for s in p.shots}
    data.shots = sorted([*(s for s in data.shots if round(s.t, 3) not in fresh), *p.shots], key=lambda s: s.t)
    return _write(ctx, p.scene, SceneData.model_validate(data.model_dump()), item["author"])


class RemoveParams(Params):
    scene: str
    ids: list[str] = Field([], max_length=100, description="Ids de objetos, acciones o rótulos")
    shots: list[float] = Field([], max_length=30, description="Instantes de los planos de cámara que quitar, s")


@command("scenes.remove", "Quitar de la escena", kind="edit", examples=[{"scene": "sc_1a2b3c4d", "ids": ["label_1"]}])
def remove(ctx: Context, p: RemoveParams) -> dict[str, Any]:
    """Quita elementos de una escena. Al quitar un objeto se van también las acciones y los rótulos que lo usaban."""
    item = _get(ctx.doc, p.scene)
    data, ids = _data(item), set(p.ids)
    known = {x.id for x in (*data.props, *data.actions, *data.labels)}
    if missing := ids - known:
        raise NotFound("element", sorted(missing)[0], sorted(known))
    gone = {x.id for x in data.props if x.id in ids}
    data.props = [x for x in data.props if x.id not in ids]
    data.actions = [x for x in data.actions if x.id not in ids and x.prop not in gone]
    data.labels = [x for x in data.labels if x.id not in ids and x.prop not in gone]
    data.shots = [s for s in data.shots if not any(abs(s.t - t) < 1e-3 for t in p.shots)]
    for s in data.shots:
        s.focus = [x for x in s.focus if x not in gone]
    return _write(ctx, p.scene, data, item["author"])


class SceneParams(Params):
    scene: str


@command("scenes.delete", "Borrar escena", kind="edit", examples=[{"scene": "sc_1a2b3c4d"}])
def delete(ctx: Context, p: SceneParams) -> dict[str, Any]:
    """Borra una escena. No toca las piezas ni las simulaciones. Se puede deshacer."""
    _get(ctx.doc, p.scene)
    ctx.doc.ext["scenes"] = {**ctx.doc.ext["scenes"], "items": {k: v for k, v in _items(ctx.doc).items() if k != p.scene}}
    return {"deleted": p.scene}


# --- Leer ---------------------------------------------------------------------------------------


@command("scenes.list", "Ver escenas", blocking=True)
def list_(ctx: Context) -> dict[str, Any]:
    """Escenas de uso y demos en vivo (`demos`, se abren con scenes.demo) del proyecto, con lo que se mueve en cada una, si es simulado o ilustrado y qué no cuadra (`warnings`)."""
    return {"scenes": [{k: v for k, v in _summary(baked(ctx.app, ctx.doc, sid)[0]).items() if k != "note"} for sid in _items(ctx.doc)],
            "demos": [demo.summary(x, ctx.doc) for x in demo.demos(ctx.doc).values()], "note": NOTE}


class GetParams(SceneParams):
    time: float | None = Field(None, ge=0, description="s: añade en `at` qué pasa y dónde está todo en ese instante")


@command("scenes.get", "Leer escena", blocking=True, examples=[{"scene": "sc_1a2b3c4d", "time": 3.5}])
def get(ctx: Context, p: GetParams) -> dict[str, Any]:
    """Una escena completa. Cada acción lleva `basis` (simulated o illustrated) y, si es simulada, `source` con la simulación de la que sale y si
    sigue existiendo (`status`) o el diseño cambió después (`stale`). Con `time`, `at` dice qué acciones y rótulos están activos en ese instante
    y dónde está lo que se ha movido (mm, cuaternión [x, y, z, w])."""
    head, frames = baked(ctx.app, ctx.doc, p.scene)
    out = {k: v for k, v in head.items() if k not in ("bodies", "fps")} | {"note": NOTE}
    if p.time is not None:
        t = min(p.time, head["duration"])
        f = min(round(t * bake.FPS), len(frames) - 1)
        moved = {}
        for i, body in enumerate(head["bodies"]):
            if body.startswith("hand:") or np.abs(frames[f, i] - frames[0, i]).max() < 1e-3:
                continue
            moved[body] = {"position": [round(float(v), 2) for v in frames[f, i, :3]], "quat": [round(float(v), 5) for v in frames[f, i, 3:]],
                           "moved_mm": round(float(np.linalg.norm(frames[f, i, :3] - frames[0, i, :3])), 2)}
        on = lambda x: x["start"] <= t <= x["end"]  # noqa: E731
        out["at"] = {"time": t, "actions": [{"id": a["id"], "title": a["title"], "basis": a["basis"]} for a in head["actions"] if on(a)],
                     "labels": [x["text"] for x in head["labels"] if on(x)], "props": [x["id"] for x in head["props"] if on(x)], "moved": moved}
    return out


# --- Enseñar ------------------------------------------------------------------------------------


class PlayParams(Params):
    scene: str | None = Field(None, description="Si falta, la que esté abierta; con close no hace falta")
    action: Literal["play", "pause", "seek", "close"] = "play"
    time: float | None = Field(None, ge=0, description="s; con play, desde dónde empieza")
    speed: float = Field(1, gt=0, le=4, description="1 = tiempo real")


@command("scenes.play", "Reproducir escena", kind="session", examples=[{"scene": "sc_1a2b3c4d"}, {"scene": "sc_1a2b3c4d", "action": "seek", "time": 3.5}, {"action": "close"}])
def play(ctx: Context, p: PlayParams) -> dict[str, Any]:
    """Enseña una escena en el visor del usuario: reproducir, pausar, ir a un instante o cerrarla. Cambia al banco Mover. La interfaz indica siempre
    qué es simulado y qué ilustrado. Para verla tú, usa `seek` y después agent.look."""
    current = ctx.session.ext.get("scenes", {}).get("open")
    sid = p.scene or current
    if p.action == "close":
        ctx.session.ext = {**ctx.session.ext, "scenes": {"open": None}}
        ctx.emit("scenes.playback", {"scene": None, "action": "close"})
        return {"closed": current}
    if sid is None:
        raise A3DError("scene_missing", "No hay ninguna escena abierta.", hint="Indica `scene`; scenes.list dice cuáles hay.")
    duration = _get(ctx.doc, sid)["data"]["duration"]
    ctx.session.mode = "motion"
    ctx.session.ext = {**ctx.session.ext, "scenes": {"open": sid}}
    ctx.emit("scenes.playback", {"scene": sid, "action": p.action, "time": p.time, "speed": p.speed})
    return {"scene": sid, "action": p.action, "duration": duration}


# --- Ejemplos -----------------------------------------------------------------------------------


class ExampleParams(Params):
    kind: Literal["auto", "clamp", "running", "show"] = Field(
        "auto", description="clamp = sujetar una pieza girando la palanca (necesita una corredera y un giro con el mismo eje); running = el mecanismo "
        "funcionando con una simulación (usa la última válida o la lanza); show = sobre una mesa, dando la vuelta; auto = lo que mejor encaje")
    language: Literal["es", "en"] = Field("es", description="Idioma de los rótulos")


@command("scenes.example", "Crear escena de ejemplo", kind="control", job=True, examples=[{}, {"kind": "running"}])
def example(ctx: Context, p: ExampleParams) -> dict[str, Any]:
    """Prepara una escena de uso a partir del ensamble abierto, lista para enseñar y para editar: elige apoyo, objetos, movimiento, cámara y rótulos.
    Lo que supone y no sale del diseño (por ejemplo el paso de rosca) queda escrito en `assumptions`. Devuelve la escena creada."""
    project = ctx.app.project
    kind, data = examples.build(ctx, p.kind, p.language)
    if ctx.app.project is not project:
        raise A3DError("project_changed", "Se abrió otro proyecto mientras se preparaba la escena.")
    sid, holder = new_id("sc"), {}

    def write(doc: Document) -> None:
        sub = Context(ctx.app, ctx.spec, ctx.actor, doc, ctx.session)
        holder.update(_write(sub, sid, data, "agent" if ctx.actor == "agent" else "human"))

    ctx.commit(write)
    ctx.emit("scenes.created", {"scene": sid})
    return {"kind": kind, **holder}


# --- Binario para el visor ----------------------------------------------------------------------


@router.get("/{scene}/frames")
def http_frames(scene: str, request: Request) -> Response:
    """Escena calculada en formato A3SC (ver bake.py)."""
    if not re.fullmatch(r"sc_[0-9a-f]{8}", scene):
        raise A3DError("scene_not_found", "Esa escena no existe.", status=404)
    app = request.app.state.runtime
    head, frames = baked(app, app.project.document, scene)
    return Response(bake.encode(head, frames), media_type="application/octet-stream", headers={"Cache-Control": "no-store"})
