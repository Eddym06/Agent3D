"""Capturas: la hace el navegador abierto si lo hay; si no, el servidor."""

from __future__ import annotations

import io
import math
import re
import threading
import time
import uuid
from pathlib import Path
from typing import TYPE_CHECKING, Any, Literal

import numpy as np
from PIL import Image
from pydantic import Field

from ...core.bus import Context, Params, command
from ...core.errors import A3DError, NotFound
from ...core.models import Camera
from ..assembly.explode import fit_distance, seen_box
from .render import render

if TYPE_CHECKING:
    from ...core.runtime import Runtime


def filming() -> bool:
    from ..video import filming  # Aquí dentro: el agente se carga antes que los demás

    return filming()


_pending: dict[str, threading.Event] = {}
_arrival = threading.Lock()
VIEWS = {
    "iso": (1, -1.25, 0.85), "iso_back": (-1, 1.25, 0.85), "front": (0, -1, 0), "back": (0, 1, 0),
    "right": (1, 0, 0), "left": (-1, 0, 0), "top": (0, -1e-4, 1), "bottom": (0, -1e-4, -1),
}


def image_path(rt: Runtime, cid: str) -> Path:
    if not re.fullmatch(r"cap_[0-9a-f]{10}", cid):
        raise A3DError("capture_invalid", "Identificador de captura no válido.")
    folder = rt.home / "cache" / "capturas"
    folder.mkdir(parents=True, exist_ok=True)
    return folder / f"{cid}.png"


def store_image(rt: Runtime, cid: str, raw: bytes) -> None:
    """Guarda lo que envía el navegador. Se vuelve a codificar: nunca se confía en los bytes recibidos."""
    path = image_path(rt, cid)
    if path.is_file():
        return  # Otra ventana llegó antes
    if cid not in _pending:
        raise A3DError("capture_expired", "Esa captura ya no se espera.", status=410)
    temp = path.with_name(f"{cid}-{uuid.uuid4().hex[:8]}.tmp")
    try:
        with Image.open(io.BytesIO(raw), formats=["PNG"]) as im:
            if im.width * im.height > 4096 * 4096:
                raise ValueError("demasiado grande")
            im.convert("RGBA" if im.mode == "RGBA" else "RGB").save(temp, "PNG")
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError) as exc:
        temp.unlink(missing_ok=True)
        raise A3DError("capture_invalid", "La imagen recibida no es válida.") from exc
    # Con dos ventanas abiertas llegan dos imágenes a la vez: vale la primera, y solo aparece cuando está entera.
    with _arrival:
        waiting = _pending.get(cid)
        if waiting is None or waiting.is_set():
            temp.unlink(missing_ok=True)
        else:
            temp.replace(path)
            waiting.set()


def world_box(ctx: Context, parts: list[str], explode: float = 0.0) -> tuple[np.ndarray, np.ndarray]:
    chosen = [ctx.part(p) for p in parts] or [p for p in ctx.doc.parts.values() if p.visible]
    if not chosen:
        raise A3DError("nothing_visible", "No hay ninguna pieza visible que mirar.",
                       hint="Importa un STEP o muestra las piezas ocultas.")
    return seen_box(ctx.doc, chosen, explode)


def frame(ctx: Context, view: str, parts: list[str], aspect: float, explode: float = 0.0) -> Camera:
    """Cámara para ver unas piezas enteras. `explode`: lo despiezado que se van a ver; el servidor las dibuja siempre armadas."""
    lo, hi = world_box(ctx, parts, explode)
    center, fov, direction = (lo + hi) / 2, 35.0, np.array(VIEWS[view], float)
    eye = center + direction / np.linalg.norm(direction) * fit_distance((lo, hi), direction, fov, aspect)
    return Camera(position=tuple(eye.tolist()), target=tuple(center.tolist()), fov=fov)


def _misses(ctx: Context, cam: Camera) -> bool:
    """Si con esa cámara no se ve ninguna pieza, o todas quedan como un punto."""
    lo, hi = world_box(ctx, [], ctx.session.explode if ctx.app.hub.clients else 0)
    eye, center = np.array(cam.position, float), (lo + hi) / 2
    radius, away = float(np.linalg.norm(hi - lo)) / 2, float(np.linalg.norm(center - eye))
    if away <= radius:
        return False
    ahead = np.array(cam.target, float) - eye
    off = math.acos(float(np.clip(ahead @ (center - eye) / (np.linalg.norm(ahead) * away + 1e-12), -1, 1)))
    size = math.asin(min(1.0, radius / away))
    return off - size > math.radians(cam.fov) * 0.8 or size < math.radians(cam.fov) * 0.02


class LookParams(Params):
    view: Literal["current", "iso", "iso_back", "front", "back", "right", "left", "top", "bottom"] = Field(
        "current", description="current = lo que ve el usuario. Las demás encuadran `parts`, o todo")
    parts: list[str] = Field([], description="Piezas que encuadrar en una vista con nombre")
    camera: Camera | None = Field(None, description="Cámara exacta, en mm; tiene prioridad sobre `view` y `parts`")
    highlight: list[str] = Field([], description="Piezas que resaltar en azul; solo en capturas sin navegador")
    width: int = Field(1024, ge=128, le=2048)
    height: int = Field(768, ge=128, le=2048)
    annotations: bool = Field(True, description="Incluir ejes, notas y otros elementos dibujados sobre la escena")


@command("agent.look", "Mirar la escena", blocking=True,
         examples=[{}, {"view": "iso", "parts": ["p_1a2b3c4d"]}, {"view": "top", "width": 800, "height": 800}])
def look(ctx: Context, p: LookParams) -> dict[str, Any]:
    """Captura una imagen de la escena para que la veas. No mueve la cámara del usuario.
    Úsala después de cada cambio importante: comprueba con los ojos lo que dicen los números.
    `source` indica si la imagen es del visor (incluye explosión, sección y mapas de resultados) o del servidor
    (solo piezas en su pose guardada: sin cables, objetos ni manos de una escena, notas, mapas ni explosión). En ese caso `note` lo recuerda."""
    for pid in p.parts + p.highlight:
        ctx.part(pid)
    if filming():
        raise A3DError("video_busy", "La ventana está grabando un video: lo que enseña ahora no es el proyecto.", hint="Espera a que acabe con jobs.wait.")
    lost = p.camera is None and p.view == "current" and ctx.actor == "agent" and any(x.visible for x in ctx.doc.parts.values()) and _misses(ctx, ctx.session.camera)

    def aim(explode: float) -> Camera | None:
        if p.camera or (p.view == "current" and not lost):
            return p.camera
        return frame(ctx, "iso" if lost else p.view, [] if lost else p.parts, p.width / p.height, explode)

    camera = aim(ctx.session.explode)
    app = ctx.app
    cid = "cap_" + uuid.uuid4().hex[:10]
    path = image_path(app, cid)
    source = "server"
    if app.hub.clients:
        done = _pending[cid] = threading.Event()
        try:
            app.hub.publish("agent.capture", {"id": cid, "width": p.width, "height": p.height, "layers": p.annotations,
                                              "camera": camera.model_dump() if camera else None}, ctx.actor)
            if done.wait(6):
                source = "viewer"
        finally:
            _pending.pop(cid, None)
    if source == "server":
        cam = aim(0) or ctx.session.camera
        if not ctx.doc.parts:
            raise A3DError("nothing_visible", "El proyecto está vacío.", hint="Importa un STEP con import.step.")
        pixels = render(ctx.doc, ctx.geometry, cam, p.width, p.height, set(p.highlight), ctx.session.section)
        Image.fromarray(pixels).save(path, "PNG")
        camera = cam
    for old in path.parent.glob("cap_*.png"):
        if time.time() - old.stat().st_mtime > 86400:
            old.unlink(missing_ok=True)
    used = camera or ctx.session.camera
    note = {"note": "No hay ningún navegador con Agent3D abierto: esta imagen solo enseña las piezas en su sitio. No salen cables, escenas, manos, notas, explosión ni "
                    "mapas de resultados. Compruébalos con sus datos o pide al usuario que abra Agent3D."} if source == "server" else {}
    return {"image": {"id": cid, "url": f"/api/x/agent/captures/{cid}.png", "width": p.width, "height": p.height},
            "source": source, "camera": used.model_dump(), **note,
            **({"reframed": "Desde la cámara actual no se veía ninguna pieza: la imagen es de todo el conjunto en iso."} if lost else {})}


def open_image(rt: Runtime, cid: str) -> Path:
    path = image_path(rt, cid)
    if not path.is_file():
        raise NotFound("capture", cid)
    return path
