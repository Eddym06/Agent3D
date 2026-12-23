"""Formato de un gesto y su carpeta: ~/Agent3D/gestos/<id>.gesto.json. El vídeo, si la persona lo pidió, va aparte en gestos/videos/."""

from __future__ import annotations

import base64
import binascii
import json
import os
import re
import tempfile
import time
from functools import cached_property
from pathlib import Path
from typing import Any, Literal

import numpy as np
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator, model_validator

from ...core.errors import A3DError, NotFound

VERSION = 1
MAX_SECONDS, MAX_FRAMES, MAX_TAKES, MAX_FILE = 90, 7200, 24, 60_000_000
TOOLS: dict[str, dict[str, Any]] = {t["id"]: t for t in json.loads(Path(__file__).with_name("tools.json").read_text("utf-8"))["tools"]}
Label = Literal["screw", "tighten", "loosen", "fit", "press", "hold", "uncap", "strike", "cut", "solder", "drill", "measure", "pick", "place", "plug", "other"]
Side = Literal["right", "left"]
#: Canales de cada mano: cuántos números por fotograma y cuánto vale cada unidad guardada.
CHANNELS = {
    "image": (63, 5e-5), "world": (63, 1e-5), "conf": (1, 1e-3), "seen": (5, 1e-3),
    "posture": (17, 0.01), "wrist_p": (3, 0.05), "wrist_q": (4, 1 / 32767),
}
RAW = ("image", "world")
_ID = re.compile(r"^[gt]_[0-9a-z]{4,24}$")


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class Channel(Strict):
    """Números enteros seguidos, fotograma a fotograma, en base64 (little-endian). Valor real = entero × `scale`."""

    type: Literal["i16", "i32"] = "i16"
    size: int = Field(ge=1, le=64, description="Números por fotograma")
    scale: float = Field(gt=0)
    data: str = Field(max_length=8_000_000)

    @cached_property
    def values(self) -> np.ndarray:
        try:
            raw = np.frombuffer(base64.b64decode(self.data, validate=True), "<i2" if self.type == "i16" else "<i4")
        except (binascii.Error, ValueError) as exc:
            raise ValueError("los números no se pueden leer") from exc
        if len(raw) % self.size:
            raise ValueError("sobran o faltan números")
        return raw.reshape(-1, self.size) * self.scale


def pack(values: np.ndarray, scale: float, kind: Literal["i16", "i32"] = "i16") -> dict[str, Any]:
    v = np.asarray(values, float)
    v = v.reshape(len(v), -1)
    top = 32767 if kind == "i16" else 2**31 - 1
    raw = np.clip(np.round(v / scale), -top, top).astype("<i2" if kind == "i16" else "<i4")
    return {"type": kind, "size": v.shape[1], "scale": scale, "data": base64.b64encode(raw.tobytes()).decode()}


class Phases(Strict):
    """Segundos desde el inicio de la toma. Acercar va del recorte a `grasp`; agarrar, hasta `act`; actuar, hasta `release`; soltar, hasta `back`; y volver, hasta el final."""

    grasp: float = Field(ge=0)
    act: float = Field(ge=0)
    release: float = Field(ge=0)
    back: float = Field(ge=0)
    source: Literal["auto", "human", "agent"] = "auto"
    confidence: float = Field(0.0, ge=0, le=1)

    @model_validator(mode="after")
    def _order(self) -> Phases:
        if not self.grasp <= self.act < self.release <= self.back:
            raise ValueError("las fases van en orden: agarrar ≤ actuar < soltar ≤ volver")
        return self


class Stats(Strict):
    """Lo medido en la toma. Con `drive_deg` y `cycle_s` se sabe cuántos vaivenes hacen falta para dar N vueltas."""

    twist_deg: float = Field(0, description="Giro acumulado de la muñeca alrededor del eje, en el sentido en que más avanza")
    drive_deg: float = Field(0, ge=0, description="Giro útil de cada vaivén")
    cycles: int = Field(0, ge=0)
    cycle_s: float = Field(0, ge=0)
    lost: float = Field(0, ge=0, le=1, description="Parte de los fotogramas en que no se vio la mano")
    guessed: float = Field(0, ge=0, le=1, description="Parte de los dedos que no se vieron y están estimados")
    delay_ms: float | None = Field(None, ge=0, description="Retraso medio entre la cámara y la mano 3D al grabar")


class HandTrack(Strict):
    conf: Channel
    seen: Channel
    posture: Channel
    wrist_p: Channel
    wrist_q: Channel
    image: Channel | None = None
    world: Channel | None = None


class Video(Strict):
    type: Literal["video/webm", "video/mp4"]
    bytes: int = Field(ge=0)
    offset_ms: float = Field(0, description="Instante de la toma en que empieza el vídeo")
    width: int = 0
    height: int = 0


class Take(Strict):
    id: str
    created: str = ""
    fps: float = Field(gt=0, le=240, description="Media real, no la pedida a la cámara")
    frames: int = Field(ge=2, le=MAX_FRAMES)
    duration: float = Field(gt=0, le=MAX_SECONDS, description="s")
    trim: tuple[float, float]
    frame_tool: str = Field("none", description="Herramienta con la que se fijaron los ejes de `wrist_*`: origen en su punta al actuar y Z por su eje. Si luego se cambia la herramienta, el simulador los rehace")
    up: tuple[float, float, float] = Field((0.0, 0.0, 1.0), description="La vertical de la mesa en los ejes de `wrist_*`; supuesta si no se marcó la mesa")
    phases: Phases
    stats: Stats = Field(default_factory=Stats)
    t: Channel = Field(description="Instante real de cada fotograma, ms")
    hands: dict[Side, HandTrack] = Field(min_length=1)
    video: Video | None = None

    @field_validator("id")
    @classmethod
    def _good_id(cls, v: str) -> str:
        return _check_id(v)

    @model_validator(mode="after")
    def _shape(self) -> Take:
        t = self.t.values
        if t.shape != (self.frames, 1) or (np.diff(t[:, 0]) <= 0).any():
            raise ValueError("los instantes no crecen o no son uno por fotograma")
        for track in self.hands.values():
            for name, (size, _) in CHANNELS.items():
                c = getattr(track, name)
                if c is not None and c.values.shape != (self.frames, size):
                    raise ValueError(f"«{name}» no tiene {size} números por fotograma")
            if (np.abs(np.linalg.norm(track.wrist_q.values, axis=1) - 1) > 0.01).any():
                raise ValueError("hay giros de muñeca que no son unitarios")
        a, b = self.trim
        if not 0 <= a < b <= self.duration + 1e-3 or b - a < 0.1:
            raise ValueError("el recorte se sale de la toma o deja menos de 0,1 s")
        if self.phases.grasp < a - 1e-3 or self.phases.back > b + 1e-3:
            raise ValueError("las fases se salen del recorte")
        return self


class Fit(Strict):
    """Ajuste a mano de la herramienta sobre el agarre automático, en los ejes de la mano: mm y grados (X, Y, Z)."""

    position: tuple[float, float, float] = (0.0, 0.0, 0.0)
    rotation: tuple[float, float, float] = (0.0, 0.0, 0.0)

    @model_validator(mode="after")
    def _near(self) -> Fit:
        if max(map(abs, self.position)) > 200 or max(map(abs, self.rotation)) > 180:
            raise ValueError("el ajuste pasa de 200 mm o de 180°")
        return self


class Setup(Strict):
    """Cómo se grabó: qué es medido y qué supuesto."""

    hand_mm: float = Field(185, ge=120, le=250, description="De la muñeca a la punta del corazón")
    hand_measured: bool = False
    table: bool = Field(False, description="La persona marcó el plano de la mesa; si no, la vertical es supuesta")
    opened: bool = Field(False, description="Se midió el largo de los dedos con la mano abierta")
    fov_deg: float = Field(60, gt=20, lt=130, description="Ángulo de visión supuesto de la cámara")
    mirrored: bool = False
    width: int = 0
    height: int = 0


class GestureDoc(Strict):
    format: Literal["agent3d.gesture"] = "agent3d.gesture"
    version: Literal[1] = 1
    id: str
    name: str = Field(min_length=1, max_length=120)
    label: Label = "other"
    description: str = Field("", max_length=4000)
    tool: str = "none"
    tool_size: str | None = Field(None, max_length=12)
    fastener: str = Field("", max_length=120, description="Tipo de fijación, libre: «M4 Allen», «clip»")
    hand: Side = Field("right", description="Mano que trabaja")
    direction: Literal["cw", "ccw"] = Field("cw", description="Sentido en que gira visto desde la herramienta: cw aprieta una rosca normal")
    fit: Fit = Field(default_factory=Fit)
    setup: Setup = Field(default_factory=Setup)
    created: str = ""
    updated: str = ""
    best: str = Field(description="Toma elegida")
    takes: list[Take] = Field(min_length=1, max_length=MAX_TAKES)

    @field_validator("id")
    @classmethod
    def _good_id(cls, v: str) -> str:
        return _check_id(v)

    @field_validator("tool")
    @classmethod
    def _known(cls, v: str) -> str:
        if v not in TOOLS:
            raise ValueError(f"no existe esa herramienta; hay {', '.join(TOOLS)}")
        return v

    @model_validator(mode="after")
    def _whole(self) -> GestureDoc:
        ids = [t.id for t in self.takes]
        if len(set(ids)) != len(ids) or self.best not in ids:
            raise ValueError("la toma elegida no está, o hay tomas repetidas")
        sizes = TOOLS[self.tool]["sizes"]
        if self.tool_size is not None and self.tool_size not in sizes:
            raise ValueError(f"esa medida no existe para la herramienta; hay {', '.join(sizes) or 'una sola'}")
        if any(self.hand not in t.hands for t in self.takes):
            raise ValueError("hay tomas en las que no sale la mano que trabaja")
        return self

    def take(self, tid: str | None = None) -> Take:
        for t in self.takes:
            if t.id == (tid or self.best):
                return t
        raise NotFound("take", tid or "", [t.id for t in self.takes])


def _check_id(v: str) -> str:
    if not _ID.match(v):
        raise ValueError("identificador no válido")
    return v


def parse(raw: Any) -> GestureDoc:
    if isinstance(raw, dict) and raw.get("format") == "agent3d.gesture" and isinstance(raw.get("version"), int) and raw["version"] > VERSION:
        raise A3DError("gesture_newer", "Este gesto se grabó con una versión más nueva de Agent3D.", hint="Actualiza Agent3D y vuelve a abrirlo.")
    try:
        return GestureDoc.model_validate(raw)
    except ValidationError as exc:
        errors = [{"at": ".".join(map(str, e["loc"])) or "(raíz)", "error": e["msg"]} for e in exc.errors(include_input=False, include_context=False)[:12]]
        raise A3DError("gesture_invalid", f"El gesto no es válido: {errors[0]['at']}: {errors[0]['error']}", hint="No se guardó nada.", status=422, details=errors) from exc


now = lambda: time.strftime("%Y-%m-%dT%H:%M:%S")  # noqa: E731


class Library:
    def __init__(self, home: Path) -> None:
        self.root = home / "gestos"
        self.videos = self.root / "videos"
        self._seen: dict[str, tuple[tuple[int, int], GestureDoc]] = {}

    def path(self, gid: str) -> Path:
        try:
            return self.root / f"{_check_id(gid)}.gesto.json"
        except ValueError:
            raise NotFound("gesture", gid, self.ids()) from None

    def ids(self) -> list[str]:
        return sorted(p.name.removesuffix(".gesto.json") for p in self.root.glob("*.gesto.json")) if self.root.is_dir() else []

    def get(self, gid: str) -> GestureDoc:
        path = self.path(gid)
        try:
            stat = path.stat()
        except OSError:
            raise NotFound("gesture", gid, self.ids()) from None
        key = (stat.st_mtime_ns, stat.st_size)
        old = self._seen.get(gid)
        if old is None or old[0] != key:
            try:
                raw = json.loads(path.read_text("utf-8"))
            except ValueError as exc:
                raise A3DError("gesture_broken", f"El archivo del gesto {gid} está dañado.", hint=f"Está en {path}. No se ha tocado.") from exc
            old = self._seen[gid] = (key, parse(raw))
        return old[1].model_copy(deep=True)

    def all(self) -> tuple[list[GestureDoc], list[str]]:
        """Los gestos legibles, del más reciente al más antiguo, y los archivos que no se pudieron leer."""
        good, bad = [], []
        for gid in self.ids():
            try:
                good.append(self.get(gid))
            except A3DError:
                bad.append(gid)
        return sorted(good, key=lambda g: g.updated, reverse=True), bad

    def put(self, doc: GestureDoc) -> GestureDoc:
        self.root.mkdir(parents=True, exist_ok=True)
        doc.updated = now()
        doc.created = doc.created or doc.updated
        doc = parse(doc.model_dump())  # Un cambio hecho campo a campo también se valida entero.
        fd, tmp = tempfile.mkstemp(dir=self.root, suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
                json.dump(doc.model_dump(exclude_none=True), f, ensure_ascii=False, separators=(",", ":"))
            os.replace(tmp, self.path(doc.id))
        finally:
            Path(tmp).unlink(missing_ok=True)
        return doc

    def delete(self, gid: str) -> int:
        doc = self.get(gid)
        n = sum(self.drop_video(gid, t.id) for t in doc.takes)
        self.path(gid).unlink()
        self._seen.pop(gid, None)
        return n

    def video(self, gid: str, tid: str) -> Path | None:
        return next((p for ext in ("webm", "mp4") if (p := self.videos / f"{_check_id(gid)}-{_check_id(tid)}.{ext}").is_file()), None)

    def drop_video(self, gid: str, tid: str) -> int:
        path = self.video(gid, tid)
        if path:
            path.unlink()
        return int(path is not None)


def summary(doc: GestureDoc, *, takes: bool = True) -> dict[str, Any]:
    best = doc.take()
    out = {**doc.model_dump(include={"id", "name", "label", "description", "tool", "tool_size", "fastener", "hand", "direction", "created", "updated", "best"}),
           "tool_name": TOOLS[doc.tool]["name"]["es"], "seconds": round(best.trim[1] - best.trim[0], 2), "takes": len(doc.takes), "video": any(t.video for t in doc.takes)}
    if takes:
        out["takes"] = [{**t.model_dump(exclude={"t", "hands"}), "hands": sorted(t.hands), "best": t.id == doc.best} for t in doc.takes]
        out |= {"fit": doc.fit.model_dump(), "setup": doc.setup.model_dump()}
    return out


def compact(doc: GestureDoc, tid: str | None = None) -> dict[str, Any]:
    """Lo que viaja dentro del proyecto: una toma, sin los puntos de la cámara ni rastro del vídeo."""
    take = doc.take(tid).model_copy(deep=True)
    take.video = None
    for track in take.hands.values():
        track.image = track.world = None
    return doc.model_copy(update={"takes": [take], "best": take.id}).model_dump(exclude_none=True)
