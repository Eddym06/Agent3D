"""Ver el montaje con la cámara del móvil, a tamaño real y sobre una mesa. `phone.open` da el enlace; el móvil solo mira."""

from __future__ import annotations

import hashlib
import json
import re
import threading
import time
import weakref
from typing import Any

import numpy as np
from pydantic import Field

from ...core.bus import Context, Params, command, registry
from ...core.errors import A3DError
from ...core.models import Document
from ...core.runtime import REPO
from .door import IDLE, Door, address
from .model import add_cables, gather, glb, usdz

_doors: weakref.WeakKeyDictionary[Any, Door] = weakref.WeakKeyDictionary()
_keys: weakref.WeakKeyDictionary[Any, tuple[Document, str, str]] = weakref.WeakKeyDictionary()
_lock = threading.Lock()


def _key(doc: Document) -> str:
    """Cambia cuando el móvil tiene que bajar el modelo otra vez; mover piezas no cuenta."""
    parts = [(p.id, p.geometry, p.color, p.material, p.visible, *([p.finish] if p.finish else [])) for p in doc.parts.values()]
    return hashlib.sha1(json.dumps([doc.id, parts, (doc.ext.get("cnc") or {}).get("marks")]).encode()).hexdigest()[:12]


def _plan(app: Any) -> dict[str, Any]:
    """Lo que hace falta para separar las piezas, armarlas paso a paso y contar qué es cada una."""
    doc = app.project.document
    shown = {p.id: p for p in doc.parts.values() if p.visible}
    parts, geometries = {}, {}
    for p in shown.values():
        g, material = doc.geometries[p.geometry], doc.materials.get(p.material or "")
        density = p.density or (material.density if material else None)
        geometries[g.id] = {"bbox_min": g.bbox_min, "bbox_max": g.bbox_max, "center_of_mass": g.center_of_mass}
        parts[p.id] = {"id": p.id, "name": p.name, "visible": True, "geometry": g.id, "parent": p.parent, "home": p.home.model_dump(), "material": material.name if material else None,
                       "mass_g": round(g.volume * density * 1e-6, 1) if density and g.volume else None, "supply": p.supply}
    steps = [{**s.model_dump(), "parts": [q for q in s.parts if q in shown]} for s in doc.steps]
    return {"parts": parts, "geometries": geometries, "groups": {k: {"parent": g.parent} for k, g in doc.groups.items()},
            "joints": {k: j.model_dump(include={"parent", "child", "type", "axis", "origin", "limits", "value", "name"}) for k, j in doc.joints.items() if j.child in shown and (j.parent is None or j.parent in shown)}, "steps": steps,
            "cables": [c.model_dump(include={"id", "diameter", "color", "points"}) for c in doc.cables.values()], **_components(doc)}


_USE = re.compile(r"^[ \t]*use[ \t].*biblioteca\..*$", re.MULTILINE)


def _components(doc: Document) -> dict[str, Any]:
    """Lo justo para que el móvil enseñe los componentes de la biblioteca con su modelo: qué copia es cada pieza, y sus fichas. El diseño no sale de aquí."""
    from ..electronics.schema import load
    from ..forge import designs as forged

    designs = forged(doc)
    seen: dict[str, str] = {}
    parts = {}
    for k, d in designs.items():
        source = d.get("source") or ""
        if source not in seen:
            seen[source] = "\n".join(_USE.findall(source))
        if seen[source] and k in doc.parts:
            parts[k] = {"source": seen[source], **{x: d.get(x) for x in ("geometry", "set", "piece")}}
    used = {t for s in seen.values() for t in re.findall(r"biblioteca\.(\w+)", s)}
    if not used:
        return {}
    data = load(doc)
    circuit = data.model_dump(mode="json", by_alias=True, include={"components", "wires"})
    return {"ext": {"forge": {"parts": parts}}, "circuit": circuit, "catalog": {t: data.known[t] for t in sorted(used) if t in data.known}}


def _process(app: Any, live: Any) -> dict[str, Any]:
    """Qué se está haciendo y lo último que se hizo, de lo más nuevo a lo más viejo."""
    jobs = sorted((j for j in app.jobs.list()), key=lambda j: -j.created)
    running = [{"title": j.title, "progress": j.progress, "message": j.message, "actor": j.actor, "by": j.by} for j in jobs if j.status in ("queued", "running")][:4]
    log: list[dict[str, Any]] = []
    for e in reversed(app.hub.recent()):
        if e.type == "command.done" and not registry.get(e.data["command"]).job and not e.data["command"].startswith(("view.", "phone.", "agent.")):
            row = {"title": e.data["title"], "ok": True}
        elif e.type == "job.updated" and e.data["job"]["status"] in ("done", "failed"):
            row = {"title": e.data["job"]["title"], "ok": e.data["job"]["status"] == "done", "finished": True}
        else:
            continue
        row |= {"actor": e.actor, "by": e.by, "time": e.time}
        same = log[-1] if log else None
        if same and all(same.get(k) == row.get(k) for k in ("title", "ok", "actor", "by")):
            same["times"] = same.get("times", 1) + 1
            continue
        if len(log) == 20:
            break
        log.append(row)
    return {"now": time.time(), "running": running, "log": log, "live_s": round(float(live.snap.state.get("time_s", 0)), 1) if live else None}


def _now(app: Any) -> dict[str, Any]:
    """Qué hay ahora y dónde está cada pieza: en la física en vivo si está en marcha y, si no, en el proyecto."""
    from ..motion.live import _open

    doc = app.project.document
    poses, live = {p.id: [*p.pose.position, *p.pose.quat] for p in doc.parts.values() if p.visible}, _open.get(app)
    moving = live is not None and live.ended is None
    if moving:
        frame = np.frombuffer(live.snap.frame, "<f4")[-7 * len(live.b.parts):].reshape(-1, 7)
        poses |= {pid: [round(float(v), 4) for v in row] for pid, row in zip(live.b.parts, frame, strict=True) if pid in poses}
    kept = _keys.get(app)
    if kept is None or kept[0] is not doc:  # El documento no se modifica: se sustituye
        kept = _keys[app] = (doc, _key(doc), hashlib.sha1(json.dumps(_plan(app)).encode()).hexdigest()[:12])
    return {"model": kept[1], "plan": kept[2], "name": doc.name, "live": moving, "poses": poses, "process": _process(app, live if moving else None)}


class OpenParams(Params):
    address: str | None = Field(None, max_length=45, description="Dirección de este equipo en la red. Vacío = la de siempre")


@command("phone.open", "Conectar el celular", kind="control", blocking=True, examples=[{}])
def open_door(ctx: Context, p: OpenParams) -> dict[str, Any]:
    """Abre un enlace para ver el montaje con la cámara del móvil, a tamaño real y sobre una mesa. La persona ve un código QR en su pantalla y lo lee con el móvil, en la misma Wi-Fi. También puede
    separar las piezas, ver los pasos de armado y seguir lo que haces. Solo enseña: desde el móvil no se cambia nada. Los cambios y la física en vivo le llegan solos en Android. Se cierra con phone.close o a la media hora sin usarse."""
    app = ctx.app
    if not any(q.visible for q in app.project.document.parts.values()):
        raise A3DError("project_empty", "No hay piezas que enseñar.", status=409, hint="Abre o crea un proyecto.")
    web = REPO / "frontend" / "dist"
    if not (web / "movil.html").is_file():
        raise A3DError("web_missing", "Falta compilar la página del móvil.", status=409, hint="Ejecuta: cd frontend; pnpm build")
    ip = p.address or address()
    if ip is None:
        raise A3DError("no_network", "Este equipo no está conectado a ninguna red.", status=409, hint="Conéctalo a la misma Wi-Fi que el móvil.")
    now = _doors.get(app)
    if now and now.open and now.ip == ip:  # Pedirlo otra vez no echa a quien ya está dentro
        return _opened(app, now)
    made: dict[str, tuple[str, bytes]] = {}
    lock = threading.Lock()

    def build(name: str, write: Any, kind: str) -> Any:
        def make() -> tuple[bytes, str]:
            with lock:
                doc = app.project.document
                key = f"{_key(doc)} {hash(json.dumps([_now(app)['poses'], [c.model_dump() for c in doc.cables.values()]])) if name != 'model.glb' else ''}"  # El iPhone no se mueve después: su archivo lleva la postura
                if made.get(name, ("",))[0] != key:
                    scene = gather(doc, app.project.geometry)
                    if name != "model.glb":
                        where = _now(app)["poses"]
                        for part in scene["parts"]:
                            part["position"], part["quat"] = where[part["id"]][:3], where[part["id"]][3:]
                        add_cables(scene, doc, where)
                    made[name] = (key, write(scene))
                return made[name][1], kind
        return make

    show = {"model.glb": build("model.glb", glb, "model/gltf-binary"), "whole.glb": build("whole.glb", glb, "model/gltf-binary"), "model.usdz": build("model.usdz", usdz, "model/vnd.usdz+zip"),
            "plan": lambda: (json.dumps(_plan(app)).encode(), "application/json"),
            "now": lambda: (json.dumps(_now(app)).encode(), "application/json")}
    close(app)
    try:
        door = Door(ip, app.home / "movil", web, show, lambda n: app.hub.publish("phone.seen", {"phones": n}), lambda: app.hub.publish("phone.closed"))
    except OSError as exc:
        raise A3DError("no_network", f"No se puede escuchar en {ip}.", status=409, hint="Quita `address` o pon una dirección de este equipo.") from exc
    with _lock:
        _doors[app] = door
    return _opened(app, door)


def _opened(app: Any, door: Door) -> dict[str, Any]:
    app.hub.publish("phone.opened", {"url": door.url, "phones": len(door.phones)})
    return {"url": door.url, "closes_after_idle_s": IDLE,
            "next": "La persona lee el código QR de su pantalla con el móvil, en la misma Wi-Fi. Si Windows pregunta, que permita el tipo de red de su Wi-Fi: muchas de casa están como públicas."}


def close(app: Any) -> bool:
    with _lock:
        door = _doors.pop(app, None)
    if door:
        door.close()
    return door is not None


@command("phone.close", "Cerrar el enlace del móvil", kind="control", blocking=True, examples=[{}])
def close_door(ctx: Context) -> dict[str, Any]:
    """Cierra el enlace de phone.open. El código deja de valer."""
    return {"closed": close(ctx.app)}


def setup(app: Any) -> None:
    app.closers.append(lambda: close(app))
