"""Videos del proyecto: cómo es, cómo se arma, qué tiene dentro y cómo se mueve.

Los dibuja una ventana abierta de Agent3D, fotograma a fotograma y a su ritmo: el video sale igual de fluido en un equipo lento, solo
tarda más. Aquí se decide qué se graba, se comprueba que existe, se sigue el avance y se guarda el archivo en la carpeta de exportes.
"""

from __future__ import annotations

import threading
import time
import uuid
from dataclasses import dataclass, field
from typing import Any, Literal

from fastapi import APIRouter, Request
from fastapi.concurrency import run_in_threadpool
from pydantic import Field

from ...core.bus import Context, Params, command
from ...core.errors import A3DError
from ..exports.files import file_info, write_unique
from ..motion.run import _list as list_runs

router = APIRouter()
Scene = Literal["tour", "explode", "build", "cut", "run"]
SIZES = {"wide": (1280, 720), "tall": (720, 1280), "square": (1080, 1080)}
CLAIM = 12.0  # Segundos que se espera a que una ventana se ofrezca
SILENCE = 90.0  # Y a que dé señales de vida: el primer fotograma compila los materiales y en un equipo lento tarda
LIMIT = 600_000_000


@dataclass
class Shoot:
    """Un video en marcha. La ventana que lo reclama primero es la que graba."""

    order: dict[str, Any]
    owner: str | None = None
    beat: float = field(default_factory=time.monotonic)
    done: int = 0
    total: int = 0
    over: bool = False
    error: dict[str, Any] | None = None
    cannot: str | None = None
    made: dict[str, Any] | None = None
    data: bytes | None = None
    change: threading.Event = field(default_factory=threading.Event)


_shoots: dict[str, Shoot] = {}
_lock = threading.Lock()


def filming() -> bool:
    """Si alguna ventana está grabando: lo que enseña entonces es el video, no el proyecto."""
    return any(s.owner for s in _shoots.values())


class MakeParams(Params):
    scenes: list[Scene] = Field([], max_length=12, description="En orden: tour = vuelta al conjunto, explode = despiece, build = montaje paso a paso, cut = corte, "
                                "run = una simulación. Vacío = lo que el proyecto tenga")
    runs: list[str] = Field([], max_length=6, description="Simulaciones para run, una por cada run de `scenes`; vacío = la última que corresponda al diseño")
    title: str = Field("", max_length=80, description="Rótulo del principio; vacío = nombre del proyecto")
    subtitle: str = Field("", max_length=120, description="Línea bajo el título; vacío = número de piezas")
    captions: bool = Field(True, description="Rótulos: título, nombre de cada paso y velocidades")
    shape: Literal["wide", "tall", "square"] = Field("wide", description="wide = pantalla, tall = móvil, square = cuadrado")
    speed: float = Field(1.0, ge=0.25, le=4, description="Ritmo de la vuelta, el despiece, el montaje y el corte")
    run_speed: float | None = Field(None, ge=0.01, le=20, description="Ritmo de las simulaciones: 0.2 = cinco veces más lento. null = el que dé para verlo")
    see_through: list[str] | None = Field(None, description="Piezas transparentes en el montaje y la simulación; null = las que tapan lo que se mueve, [] = ninguna")
    hide: list[str] = Field([], description="Piezas que no salen en las simulaciones, como una carcasa")


def _runs(ctx: Context, p: MakeParams, wanted: int) -> list[str]:
    known = {r["run"]: r for r in list_runs(ctx.app)}
    for rid in p.runs:
        if rid not in known:
            raise A3DError("run_not_found", f"La simulación «{rid}» no existe.", status=404, hint="Mira las que hay con motion.list_runs.")
        if known[rid]["stale"]:
            raise A3DError("run_stale", f"La simulación «{known[rid]['title']}» es de antes del último cambio del diseño.", hint="Repítela con motion.simulate.")
    good = p.runs or [r["run"] for r in known.values() if not r["stale"]][:1]
    if wanted and not good:
        raise A3DError("nothing_to_film", "No hay ninguna simulación al día que grabar.", hint="Hazla con motion.simulate.")
    return [good[min(k, len(good) - 1)] for k in range(wanted)]


def plan(ctx: Context, p: MakeParams) -> list[dict[str, Any]]:
    """Las escenas que se van a grabar, comprobadas."""
    shown = [x for x in ctx.doc.parts.values() if x.visible]
    if not shown:
        raise A3DError("nothing_visible", "No hay ninguna pieza visible que grabar.", hint="Importa un modelo o muestra las piezas con parts.show_all.")
    scenes: list[str] = list(p.scenes)
    if not scenes:
        fresh = any(not r["stale"] for r in list_runs(ctx.app))
        scenes = ["tour", *(["build"] if ctx.doc.steps else ["explode"] if len(shown) > 1 else []), "cut", *(["run"] * max(len(p.runs), 1) if fresh or p.runs else [])]
    if "build" in scenes and not ctx.doc.steps:
        raise A3DError("nothing_to_film", "Este proyecto no tiene pasos de montaje.", hint="Créalos con steps.propose, o graba explode.")
    if "explode" in scenes and len(shown) < 2:
        raise A3DError("nothing_to_film", "Con una sola pieza no hay despiece que grabar.", hint="Graba tour o cut.")
    runs = iter(_runs(ctx, p, scenes.count("run")))
    return [{"kind": s, **({"run": next(runs)} if s == "run" else {})} for s in scenes]


@command("video.make", "Hacer un video", kind="control", job=True, examples=[
    {}, {"scenes": ["tour", "build"], "shape": "tall"}, {"scenes": ["run"], "runs": ["run_1a2b3c4d"], "run_speed": 0.3, "hide": ["p_1a2b3c4d"]}])
def make(ctx: Context, p: MakeParams) -> dict[str, Any]:
    """Graba un video MP4 del proyecto: vuelta, despiece, montaje, corte y simulaciones, con sus rótulos. Lo dibuja una ventana abierta de Agent3D; sin ninguna, falla.
    Mientras graba, agent.look no sirve. Tarda más o menos lo que dura el video, y varias veces más en un equipo sin tarjeta gráfica. Devuelve `url`, `file`, `seconds` y `bytes`.
    No cambia el proyecto ni la cámara del usuario. Enseña lo que hay en el diseño: no demuestra que funcione."""
    for pid in [*(p.see_through or []), *p.hide]:
        ctx.part(pid)
    scenes = plan(ctx, p)
    app, job = ctx.app, ctx.job
    nobody = A3DError("browser_needed", "Hace falta una ventana de Agent3D abierta para grabar el video.", hint="Abre Agent3D en el navegador, o pide al usuario que lo abra, y repite.")
    if not app.hub.clients:
        raise nobody
    width, height = SIZES[p.shape]
    order = {**p.model_dump(exclude={"scenes", "runs", "shape"}), "scenes": scenes, "width": width, "height": height,
             "title": p.title.strip() or ctx.doc.name, "document": ctx.doc.id}
    vid, shoot = "vid_" + uuid.uuid4().hex[:12], Shoot(order)
    with _lock:
        if _shoots:
            raise A3DError("video_busy", "Ya se está grabando otro video.", hint="Espera a que acabe o cancélalo con jobs.cancel.")
        _shoots[vid] = shoot
    try:
        app.hub.publish("video.wanted", {"id": vid}, ctx.actor)
        start = time.monotonic()
        while not shoot.made:
            shoot.change.wait(0.5)
            shoot.change.clear()
            job.progress(shoot.done / shoot.total if shoot.total else None, "Grabando el video" if shoot.owner else "Preparando la escena")
            if shoot.error:
                raise A3DError("video_failed", "La ventana no pudo grabar el video.", hint=shoot.error.get("message"))
            now = time.monotonic()
            if not shoot.owner and now - start > CLAIM:
                if shoot.cannot:
                    raise A3DError("browser_cannot_film", "El navegador abierto no sabe crear videos.", hint="Abre Agent3D en Chrome o Edge, en este mismo equipo, y repite.")
                raise nobody
            if shoot.owner and now - shoot.beat > SILENCE:
                raise A3DError("video_lost", "La ventana que grababa el video dejó de responder.", hint="Comprueba que Agent3D sigue abierto y repite.")
        job.progress(1, "Guardando el video")
        assert shoot.data
        path = write_unique(app.home / "exportes", p.title.strip() or ctx.doc.name, ".mp4", shoot.data)
        return {**file_info(path), "id": vid, **shoot.made, "width": width, "height": height, "scenes": [s["kind"] for s in scenes],
                **({"note": "Este navegador no crea H.264: el video se ve en computadoras y Android, pero puede no abrirse en un iPhone."} if shoot.made["codec"] != "h264" else {})}
    finally:
        shoot.over = True
        with _lock:
            _shoots.pop(vid, None)
        app.hub.publish("video.over", {"id": vid}, ctx.actor)


def _shoot(vid: str, window: str) -> Shoot:
    shoot = _shoots.get(vid)
    if shoot is None or shoot.over or shoot.owner != window:
        raise A3DError("video_over", "Ese video ya no se está grabando.", status=410)
    return shoot


@router.post("/{vid}/claim")
def claim(vid: str, window: str, cannot: bool = False) -> dict[str, Any]:
    """Una ventana se ofrece a grabar. Solo la primera recibe el encargo."""
    with _lock:
        shoot = _shoots.get(vid)
        if shoot is None or shoot.owner:
            return {"order": None}
        if cannot:
            shoot.cannot = window
            return {"order": None}
        shoot.owner, shoot.beat = window, time.monotonic()
    shoot.change.set()
    return {"order": shoot.order}


@router.post("/{vid}/progress")
def progress(vid: str, window: str, done: int = 0, total: int = 0) -> None:
    """Señal de vida. Responde 410 si el video se canceló: la ventana lo deja."""
    shoot = _shoot(vid, window)
    shoot.done, shoot.total, shoot.beat = done, total, time.monotonic()
    shoot.change.set()


@router.post("/{vid}/failed")
def failed(vid: str, window: str, message: str = "") -> None:
    shoot = _shoot(vid, window)
    shoot.error = {"message": message[:300] or None}
    shoot.change.set()


@router.post("/{vid}/file")
async def receive(vid: str, window: str, seconds: float, codec: Literal["h264", "vp9"], request: Request) -> None:
    """El MP4 terminado."""
    shoot = _shoot(vid, window)
    data = bytearray()
    async for chunk in request.stream():
        data += chunk
        shoot.beat = time.monotonic()
        if len(data) > LIMIT:
            raise A3DError("file_too_large", "El video es demasiado grande.", status=413)
    if data[4:8] != b"ftyp":
        raise A3DError("video_invalid", "Lo recibido no es un video MP4.")
    await run_in_threadpool(_finish, shoot, bytes(data), round(seconds, 2), codec)


def _finish(shoot: Shoot, data: bytes, seconds: float, codec: str) -> None:
    shoot.data, shoot.made = data, {"seconds": seconds, "codec": codec}
    shoot.change.set()
