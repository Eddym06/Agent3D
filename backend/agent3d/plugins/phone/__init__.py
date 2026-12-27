"""Ver el montaje con la cámara del móvil, a tamaño real y sobre una mesa. `phone.open` da el enlace; el móvil solo mira."""

from __future__ import annotations

import hashlib
import json
import threading
import weakref
from typing import Any

import numpy as np
from pydantic import Field

from ...core.bus import Context, Params, command
from ...core.errors import A3DError
from ...core.models import Document
from ...core.runtime import REPO
from .door import IDLE, Door, address
from .model import gather, glb, usdz

_doors: weakref.WeakKeyDictionary[Any, Door] = weakref.WeakKeyDictionary()
_lock = threading.Lock()


def _key(doc: Document) -> str:
    """Cambia cuando el móvil tiene que bajar el modelo otra vez; mover piezas no cuenta."""
    parts = [(p.id, p.geometry, p.color, p.material, p.visible) for p in doc.parts.values()]
    return hashlib.sha1(json.dumps([doc.id, parts, (doc.ext.get("cnc") or {}).get("marks")]).encode()).hexdigest()[:12]


def _now(app: Any) -> dict[str, Any]:
    """Qué hay ahora y dónde está cada pieza: en la física en vivo si está en marcha y, si no, en el proyecto."""
    from ..motion.live import _open

    doc = app.project.document
    poses, live = {p.id: [*p.pose.position, *p.pose.quat] for p in doc.parts.values() if p.visible}, _open.get(app)
    moving = live is not None and live.ended is None
    if moving:
        frame = np.frombuffer(live.snap.frame, "<f4")[-7 * len(live.b.parts):].reshape(-1, 7)
        poses |= {pid: [round(float(v), 4) for v in row] for pid, row in zip(live.b.parts, frame, strict=True) if pid in poses}
    return {"model": _key(doc), "name": doc.name, "live": moving, "poses": poses}


class OpenParams(Params):
    address: str | None = Field(None, max_length=45, description="Dirección de este equipo en la red. Vacío = la de siempre")


@command("phone.open", "Ver en la mesa con el móvil", kind="control", blocking=True, examples=[{}])
def open_door(ctx: Context, p: OpenParams) -> dict[str, Any]:
    """Abre un enlace para ver el montaje con la cámara del móvil, a tamaño real y sobre una mesa. La persona ve un código QR en su pantalla y lo lee con el móvil, en la misma Wi-Fi. Solo enseña: desde
    el móvil no se cambia nada. Los cambios y la física en vivo le llegan solos en Android. Se cierra con phone.close o a la media hora sin usarse."""
    app = ctx.app
    if not any(q.visible for q in app.project.document.parts.values()):
        raise A3DError("project_empty", "No hay piezas que enseñar.", status=409, hint="Abre o crea un proyecto.")
    web = REPO / "frontend" / "dist"
    if not (web / "movil.html").is_file():
        raise A3DError("web_missing", "Falta compilar la página del móvil.", status=409, hint="Ejecuta: cd frontend; pnpm build")
    ip = p.address or address()
    if ip is None:
        raise A3DError("no_network", "Este equipo no está conectado a ninguna red.", status=409, hint="Conéctalo a la misma Wi-Fi que el móvil.")
    made: dict[str, tuple[str, bytes]] = {}
    lock = threading.Lock()

    def build(name: str, write: Any, kind: str) -> Any:
        def make() -> tuple[bytes, str]:
            with lock:
                doc = app.project.document
                key = f"{_key(doc)} {hash(json.dumps(_now(app)['poses'])) if name == 'model.usdz' else ''}"  # El iPhone no se mueve después: su archivo lleva la postura
                if made.get(name, ("",))[0] != key:
                    scene = gather(doc, app.project.geometry)
                    if name == "model.usdz":
                        where = _now(app)["poses"]
                        for part in scene["parts"]:
                            part["position"], part["quat"] = where[part["id"]][:3], where[part["id"]][3:]
                    made[name] = (key, write(scene))
                return made[name][1], kind
        return make

    show = {"model.glb": build("model.glb", glb, "model/gltf-binary"), "model.usdz": build("model.usdz", usdz, "model/vnd.usdz+zip"),
            "now": lambda: (json.dumps(_now(app)).encode(), "application/json")}
    close(app)
    try:
        door = Door(ip, app.home / "movil", web, show, lambda n: app.hub.publish("phone.seen", {"phones": n}), lambda: app.hub.publish("phone.closed"))
    except OSError as exc:
        raise A3DError("no_network", f"No se puede escuchar en {ip}.", status=409, hint="Quita `address` o pon una dirección de este equipo.") from exc
    with _lock:
        _doors[app] = door
    app.hub.publish("phone.opened", {"url": door.url})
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
