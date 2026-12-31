"""Fotos de referencia: la foto de un objeto real junto al modelo que lo copia, cada una con la cámara desde la que se hizo.

En `ext.photos.items[id]` va lo que se deshace: nombre, cámara, escala y comparación. La imagen, ya limpia, en `results["photos/<id>.jpg"]`.
Una foto es de la persona. No la ve ninguna IA hasta que ella lo permite, y ese permiso no va en el proyecto ni se deshace: vive en su equipo,
unido a esa imagen, y solo lo da o lo quita una persona.
"""

from __future__ import annotations

import hashlib
import json
import logging
import threading
import time
import uuid
from pathlib import Path
from typing import TYPE_CHECKING, Any, Literal

from fastapi import APIRouter, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import Response
from pydantic import BaseModel, Field, ValidationError, field_validator, model_validator

from ...core.bus import Context, Params, command
from ...core.errors import A3DError, NotFound
from ...core.models import Camera, Document
from ...core.project import FILES, new_id
from ..agent.capture import frame, image_path
from . import picture

if TYPE_CHECKING:
    from ...core.runtime import Runtime

log = logging.getLogger("agent3d.photos")
router = APIRouter()
PREFIX = "photos/"
MAX_PHOTOS = 12
Spot = tuple[float, float]
DRAFT = "La escala es aproximada: vale para lo que está a la misma distancia que lo medido. Lo más cercano sale más grande, y lo más lejano, más pequeño."


# --- Guardar y buscar -----------------------------------------------------------------------------


class Scale(BaseModel):
    a: Spot
    b: Spot
    mm: float = Field(gt=0)


class Review(BaseModel):
    matches: list[str] = []
    similar: list[str] = []
    differs: list[str] = []
    by: str = "agent"
    when: str = ""
    seen: str = ""  # Huella del modelo cuando se comparó


class Photo(BaseModel):
    id: str = Field(pattern=r"^ph_[0-9a-f]{8}$")
    name: str = Field(max_length=80)
    width: int = Field(gt=0)
    height: int = Field(gt=0)
    camera: Camera | None = None
    scale: Scale | None = None
    review: Review | None = None


def items(doc: Document) -> dict[str, dict[str, Any]]:
    """Las fotos que se entienden. Una estropeada en un archivo ajeno no impide usar las demás."""
    out = {}
    for key, value in ((doc.ext.get("photos") or {}).get("items") or {}).items():
        try:
            mine = Photo.model_validate(value)
            if mine.scale is None or picture.across(mine.scale.a, mine.scale.b, mine.width, mine.height) > 1e-6:
                out[key] = mine.model_dump(mode="json")
        except ValidationError:
            log.warning("La foto %s del proyecto no se puede leer", str(key)[:20])
    return {k: v for k, v in out.items() if v["id"] == k}


def _keep(doc: Document, now: dict[str, dict[str, Any]]) -> None:
    doc.ext["photos"] = {**(doc.ext.get("photos") or {}), "items": now}


def _get(doc: Document, pid: str) -> dict[str, Any]:
    have = items(doc)
    if pid not in have:
        raise A3DError("photo_not_found", f"No existe la foto «{pid}».", status=404, hint="photos.list dice cuáles hay.", details={"known": list(have)})
    return have[pid]


def _file(pid: str) -> str:
    return f"{PREFIX}{pid}.jpg"


def _raw(rt: Runtime, item: dict[str, Any]) -> bytes:
    raw = rt.project.results.get(_file(item["id"]))
    if raw is None:
        raise A3DError("photo_lost", f"La imagen de «{item['name']}» no está en el proyecto.", status=410, hint="Quita esa foto y vuelve a importarla.")
    return raw


# --- El permiso de la persona ---------------------------------------------------------------------

_lock = threading.Lock()


def _permits(rt: Runtime) -> Path:
    return rt.home / "fotos_permitidas.json"


def _allowed(rt: Runtime) -> set[str]:
    try:
        return set(json.loads(_permits(rt).read_text(encoding="utf-8")))
    except (OSError, ValueError, TypeError):
        return set()


def _print(rt: Runtime, item: dict[str, Any]) -> str:
    """Huella de la imagen misma: un proyecto ajeno no puede decir que su foto es una ya permitida."""
    return hashlib.sha256(rt.project.results.get(_file(item["id"]), b"")).hexdigest()


def shared(rt: Runtime, item: dict[str, Any]) -> bool:
    return _print(rt, item) in _allowed(rt)


def _seen_by_ai(ctx: Context, item: dict[str, Any]) -> None:
    if ctx.actor == "agent" and not shared(ctx.app, item):
        ctx.emit("photos.asked", {"photo": item["id"], "name": item["name"]})
        raise A3DError("photo_private", f"La persona no ha permitido que una IA vea «{item['name']}».", status=403,
                       hint="Pídeselo: es ella quien pulsa «Dejar que la IA la vea» en esa foto. Verla es enviarla al servicio de esa IA. No busques otra forma de abrirla.")


# --- Qué ha cambiado desde que se comparó ---------------------------------------------------------


def looks(doc: Document) -> str:
    """Huella de cómo se ve el modelo: formas, sitios, colores y qué está oculto."""
    seen = sorted((p.geometry, p.color, p.material, [round(v, 3) for v in (*p.pose.position, *p.pose.quat)], str(getattr(p, "finish", ""))) for p in doc.parts.values() if p.visible)
    return hashlib.sha1(json.dumps(seen, default=str).encode()).hexdigest()[:16]


def _scale(item: dict[str, Any]) -> dict[str, Any] | None:
    """Los milímetros que mide la foto, por la distancia que marcó la persona."""
    if not (s := item.get("scale")):
        return None
    tall = s["mm"] / picture.across(s["a"], s["b"], item["width"], item["height"])
    out = {**s, "photo_mm": [round(tall * item["width"] / item["height"], 1), round(tall, 1)], "draft": True, "note": DRAFT}
    if item.get("camera"):
        camera = Camera.model_validate(item["camera"])
        # Si el modelo encaja encima de la foto, esto dice cuánto le sobra o le falta de tamaño.
        out["model_size_percent"] = round(100 * picture.visible(camera) / tall, 1)
    return out


def _told(rt: Runtime, doc: Document, item: dict[str, Any]) -> dict[str, Any]:
    review = item.get("review")
    return {**{k: item[k] for k in ("id", "name", "width", "height")}, "allowed_for_ai": shared(rt, item), "camera": item.get("camera"), "scale": _scale(item),
            "review": {**{k: v for k, v in review.items() if k != "seen"}, "stale": review["seen"] != looks(doc)} if review else None}


# --- Comandos -------------------------------------------------------------------------------------


class AddParams(Params):
    path: str = Field(description="JPG, PNG o WebP, en una carpeta permitida")
    name: str = Field("", max_length=80, description="Qué enseña: «de frente», «lado izquierdo». Vacío = el nombre del archivo")


@command("photos.add", "Añadir una foto de referencia", kind="edit", examples=[{"path": "subidas/gafas.jpg", "name": "De frente"}])
def add(ctx: Context, p: AddParams) -> dict[str, Any]:
    """Guarda en el proyecto la foto de un objeto real, para copiarlo. Se rehace al entrar: pierde el lugar, la fecha y todo lo que no sea imagen. Tú no la ves hasta que la
    persona lo permita en la pantalla."""
    have = items(ctx.doc)
    if len(have) >= MAX_PHOTOS:
        raise A3DError("too_many_photos", f"Un proyecto lleva hasta {MAX_PHOTOS} fotos.", status=422, hint="Quita alguna con photos.remove.")
    path = ctx.app.resolve(p.path, suffixes=picture.SUFFIXES, base="subidas")
    if path.stat().st_size > picture.MAX_BYTES:
        raise A3DError("file_too_large", "La foto pesa más de 40 MB.", status=413, hint="Guárdala más pequeña y repite.")
    raw, width, height = picture.clean(path.read_bytes())
    pid = new_id("ph")
    item = {"id": pid, "name": (p.name.strip() or path.stem)[:80], "width": width, "height": height, "camera": None, "scale": None, "review": None}
    ctx.app.project.results[_file(pid)] = raw
    _keep(ctx.doc, {**have, pid: item})
    ctx.label = f"Añadir la foto «{item['name']}»"[:80]
    return {**_told(ctx.app, ctx.doc, item), "next": "Falta decir desde dónde se hizo (photos.set con camera) y, si se sabe una medida, su escala."}


@command("photos.list", "Fotos de referencia", examples=[{}])
def list_(ctx: Context) -> dict[str, Any]:
    """Las fotos del proyecto: si la persona te deja verlas, su cámara, su escala y qué se dijo al compararlas (`stale`: el modelo cambió después).
    `model_size_percent`: con el modelo encajado encima, 110 = mide un 10 % de más."""
    return {"photos": [_told(ctx.app, ctx.doc, x) for x in items(ctx.doc).values()]}


class LookParams(Params):
    photo: str
    mode: Literal["side", "overlay", "photo"] = Field("side", description="side: foto a la izquierda y modelo a la derecha. overlay: el modelo encima, con su contorno en azul. photo: solo la foto")
    opacity: float = Field(0.5, ge=0, le=1, description="En overlay: 0 deja solo el contorno")
    camera: Camera | None = Field(None, description="Cámara de prueba, en mm. No se guarda: cuando encaje, dásela a photos.set")
    width: int = Field(900, ge=256, le=2048, description="Ancho de cada imagen")


_looked: dict[str, str] = {}  # Qué forma del modelo se comparó por última vez con cada foto


@command("photos.look", "Comparar la foto con el modelo", blocking=True, examples=[{"photo": "ph_1a2b3c4d"}, {"photo": "ph_1a2b3c4d", "mode": "overlay", "opacity": 0.4}])
def look(ctx: Context, p: LookParams) -> dict[str, Any]:
    """La foto y el modelo en una imagen, los dos desde la misma cámara. Para hallar la cámara: mira la foto sola, prueba cámaras con overlay hasta que el contorno siga el borde del
    objeto, y guárdala con photos.set. Salen las piezas visibles donde están ahora, sin cables ni notas."""
    item = _get(ctx.doc, p.photo)
    _seen_by_ai(ctx, item)
    width, height = p.width, max(1, round(p.width * item["height"] / item["width"]))
    photo = picture.framed(picture.open_clean(_raw(ctx.app, item)), width, height)
    out: dict[str, Any] = {}
    made = photo
    if p.mode != "photo":
        if not any(x.visible for x in ctx.doc.parts.values()):
            raise A3DError("nothing_visible", "No hay ninguna pieza visible que comparar.", status=422, hint="Con mode=\"photo\" ves solo la foto.")
        saved = Camera.model_validate(item["camera"]) if item.get("camera") else None
        camera = p.camera or saved or frame(ctx, "front", [], width / height)
        try:
            seen, shape = picture.model(ctx.doc, ctx.geometry, camera, width, height)
        except A3DError as exc:
            raise A3DError(exc.code, "Este equipo no puede dibujar el modelo junto a la foto.", status=exc.status, details=exc.details,
                           hint="Mira la foto con mode=\"photo\" y el modelo con agent.look y la misma cámara, con Agent3D abierto en el navegador.") from exc
        made = picture.beside(photo, seen) if p.mode == "side" else picture.over(photo, seen, shape, p.opacity)
        out = {"camera": camera.model_dump(), "camera_from": "trial" if p.camera else "saved" if saved else "guess"}
        if not p.camera and not saved:
            out["note"] = "Esta foto aún no tiene cámara: el modelo sale de frente, sin buscar que coincida."
        if not shape.getbbox():
            out["note"] = "Desde esa cámara no se ve ninguna pieza."
        else:
            _looked[item["id"]] = looks(ctx.doc)
    cid = "cap_" + uuid.uuid4().hex[:10]
    image_path(ctx.app, cid).write_bytes(picture.png(made))
    return {"photo": item["id"], "name": item["name"], "mode": p.mode, **out, "image": {"id": cid, "url": f"/api/x/agent/captures/{cid}.png", "width": made.width, "height": made.height}}


class SetParams(Params):
    photo: str
    name: str | None = Field(None, min_length=1, max_length=80)
    camera: Camera | None = Field(None, description="Desde dónde se hizo, en mm: la que hace que el modelo encaje encima")
    points: tuple[Spot, Spot] | None = Field(None, description="Dos puntos de la foto con distancia conocida, como fracción de su ancho y alto: [0,0] arriba a la izquierda")
    mm: float | None = Field(None, gt=0, le=1e6, description="La distancia real entre esos dos puntos")
    clear: list[Literal["camera", "scale"]] = Field([], description="Qué olvidar")

    @field_validator("points")
    @classmethod
    def _inside(cls, v: tuple[Spot, Spot] | None) -> tuple[Spot, Spot] | None:
        if v and any(not 0 <= c <= 1 for q in v for c in q):
            raise ValueError("los puntos van de 0 a 1")
        return v

    @model_validator(mode="after")
    def _both(self) -> SetParams:
        if (self.points is None) != (self.mm is None):
            raise ValueError("la escala lleva los dos puntos y su distancia: points y mm")
        return self


@command("photos.set", "Cámara, escala y nombre de una foto", kind="edit", examples=[
    {"photo": "ph_1a2b3c4d", "camera": {"position": [0, -420, 60], "target": [0, 0, 20], "fov": 35}}, {"photo": "ph_1a2b3c4d", "points": [[0.21, 0.5], [0.79, 0.5]], "mm": 142}])
def set_(ctx: Context, p: SetParams) -> dict[str, Any]:
    """Guarda desde dónde se hizo la foto y su escala: dos puntos y los milímetros que los separan de verdad. La medida tiene que darla la persona o el objeto (una moneda, una
    etiqueta): no la inventes. Contesta cuántos mm abarca la foto."""
    item = dict(_get(ctx.doc, p.photo))
    if p.points and picture.across(*p.points, item["width"], item["height"]) < 0.02:
        raise A3DError("points_together", "Los dos puntos están casi en el mismo sitio.", status=422, hint="Marca dos puntos lo más separados posible: así el error es menor.")
    if p.camera:
        if sum((a - b) ** 2 for a, b in zip(p.camera.position, p.camera.target, strict=True)) < 1e-6:
            raise A3DError("camera_invalid", "La cámara está en el mismo punto al que mira.", status=422, hint="Aléjala: `position` es dónde está y `target`, a dónde mira.")
        item["camera"] = p.camera.model_copy(update={"projection": "perspective"}).model_dump(mode="json")
    if p.points:
        item["scale"] = {"a": [round(x, 5) for x in p.points[0]], "b": [round(x, 5) for x in p.points[1]], "mm": p.mm}
    for what in p.clear:
        item[what] = None
    if p.name:
        item["name"] = p.name.strip() or item["name"]
    if p.camera or "camera" in p.clear:
        item["review"] = None  # Lo comparado era desde otro sitio
    _keep(ctx.doc, {**items(ctx.doc), p.photo: item})
    ctx.label = f"Ajustar la foto «{item['name']}»"[:80]
    return _told(ctx.app, ctx.doc, item)


class ReviewParams(Params):
    photo: str
    matches: list[str] = Field([], max_length=20, description="Lo que coincide")
    similar: list[str] = Field([], max_length=20, description="Lo que se parece sin ser igual, y en qué se nota")
    differs: list[str] = Field([], max_length=20, description="Lo que falta o no coincide, también lo que la foto no deja saber")

    @field_validator("matches", "similar", "differs")
    @classmethod
    def _short(cls, v: list[str]) -> list[str]:
        out = [x.strip() for x in v if x.strip()]
        if any(len(x) > 200 for x in out):
            raise ValueError("cada línea, de 200 letras como mucho")
        return out


@command("photos.review", "Decir qué coincide con la foto", kind="edit", examples=[
    {"photo": "ph_1a2b3c4d", "matches": ["Contorno del marco"], "similar": ["La correa: más recta que en la foto"], "differs": ["Falta el logotipo", "La parte de atrás no se ve en la foto"]}])
def review(ctx: Context, p: ReviewParams) -> dict[str, Any]:
    """Antes de dar por terminado un modelo hecho a partir de una foto: qué coincide, qué se parece y qué no. Una línea por cosa, con lo que de verdad se ve en photos.look después del
    último cambio. La persona la lee tal cual: di también lo que salió mal o no se ve."""
    item = dict(_get(ctx.doc, p.photo))
    if not (p.matches or p.similar or p.differs):
        raise A3DError("review_empty", "La comparación está vacía.", status=422, hint="Escribe al menos una línea en matches, similar o differs.")
    _seen_by_ai(ctx, item)
    now = looks(ctx.doc)
    if ctx.actor == "agent" and _looked.get(item["id"]) != now:
        raise A3DError("look_first", "No has comparado esta foto con el modelo como está ahora.", status=409, hint="Míralos juntos con photos.look (side u overlay) y repite.")
    item["review"] = {"matches": p.matches, "similar": p.similar, "differs": p.differs, "by": "agent" if ctx.actor == "agent" else "human",
                      "when": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "seen": now}
    _keep(ctx.doc, {**items(ctx.doc), p.photo: item})
    ctx.label = f"Comparar con la foto «{item['name']}»"[:80]
    waiting = [x["name"] for x in items(ctx.doc).values() if shared(ctx.app, x) and (not x.get("review") or x["review"]["seen"] != now)]
    return {"photo": item["id"], "review": {k: item["review"][k] for k in ("matches", "similar", "differs")}, **({"still_to_compare": waiting} if waiting else {})}


class PhotoParams(Params):
    photo: str


@command("photos.remove", "Quitar una foto", kind="edit", examples=[{"photo": "ph_1a2b3c4d"}])
def remove(ctx: Context, p: PhotoParams) -> dict[str, Any]:
    """Quita una foto del proyecto. Se puede deshacer hasta cerrarlo; al guardar, la imagen ya no va en el archivo."""
    item = _get(ctx.doc, p.photo)
    _keep(ctx.doc, {k: v for k, v in items(ctx.doc).items() if k != p.photo})
    ctx.label = f"Quitar la foto «{item['name']}»"[:80]
    old = [v.name for v in ctx.app.project.versions.values() if p.photo in items(v.document)]
    return {"removed": p.photo, **({"still_in_versions": old, "note": "Esas versiones guardadas aún llevan la foto: para que no vaya en el archivo, bórralas también."} if old else {})}


class AllowParams(Params):
    photo: str
    allow: bool


@command("photos.allow", "Dejar que la IA vea una foto", kind="control", agent=False, examples=[{"photo": "ph_1a2b3c4d", "allow": True}])
def allow(ctx: Context, p: AllowParams) -> dict[str, Any]:
    """Da o quita el permiso para que una IA vea esta foto, lo que la envía a su servicio. Solo lo hace una persona. Vale en este equipo y no se deshace con Ctrl+Z."""
    if ctx.actor != "human":
        raise A3DError("not_for_agents", "Ese permiso solo lo da una persona.", status=403)
    item = _get(ctx.doc, p.photo)
    with _lock:
        now = _allowed(ctx.app)
        mine = hashlib.sha256(_raw(ctx.app, item)).hexdigest()
        now = now | {mine} if p.allow else now - {mine}
        path = _permits(ctx.app)
        temp = path.with_suffix(".tmp")
        temp.write_text(json.dumps(sorted(now)), encoding="utf-8")
        temp.replace(path)
    ctx.emit("photos.allowed", {"photo": p.photo, "allow": p.allow})
    return {"photo": p.photo, "allowed_for_ai": p.allow}


# --- Imágenes de la interfaz ----------------------------------------------------------------------


@router.post("/files")
async def receive(request: Request) -> dict[str, Any]:
    """Una foto elegida en la pantalla. Se limpia en memoria: la original, con sus datos, no llega a escribirse en el disco. Devuelve la ruta para `photos.add`."""
    if int(request.headers.get("content-length") or 0) > picture.MAX_BYTES:
        raise A3DError("file_too_large", "La foto pesa más de 40 MB.", status=413, hint="Guárdala más pequeña y repite.")
    rt = request.app.state.runtime
    raw = await request.body()

    def store() -> dict[str, Any]:
        clean, width, height = picture.clean(raw)
        folder = rt.home / "cache" / "fotos"
        folder.mkdir(parents=True, exist_ok=True)
        for old in folder.glob("*.jpg"):
            if time.time() - old.stat().st_mtime > 3600:
                old.unlink(missing_ok=True)
        path = folder / (uuid.uuid4().hex + ".jpg")
        path.write_bytes(clean)
        return {"path": str(path), "width": width, "height": height}

    return await run_in_threadpool(store)


@router.get("/{pid}.jpg")
def image(pid: str, request: Request) -> Response:
    rt = request.app.state.runtime
    if pid not in items(rt.project.document) or (raw := rt.project.results.get(_file(pid))) is None:
        raise NotFound("photo", pid)
    return Response(raw, media_type="image/jpeg", headers={"Cache-Control": "no-cache"})


@router.get("/state")
def state(request: Request) -> dict[str, Any]:
    """Lo mismo que photos.list, para la pantalla: el permiso no está en el documento."""
    rt = request.app.state.runtime
    doc = rt.project.document
    return {"photos": [_told(rt, doc, x) for x in items(doc).values()]}


# --- Avisos ---------------------------------------------------------------------------------------

CHANGES = ("forge.create", "forge.edit", "forge.fix", "shape.build", "agent.look", "photos.look")


def setup(rt: Runtime) -> None:
    FILES[PREFIX] = lambda doc: {_file(k) for k in items(doc)}

    def remind(spec: Any, params: Any, result: Any, actor: str, by: str | None, seen: int) -> None:
        """Quien modela con una foto a la vista se entera, en la respuesta de su cambio, de lo que falta antes de terminar."""
        if actor != "agent" or spec.name not in CHANGES or not isinstance(result, dict):
            return
        doc = rt.project.document
        mine = [x for x in items(doc).values() if shared(rt, x)]
        if not mine or not doc.parts:
            return
        now = looks(doc)
        if left := [x["name"] for x in mine if not x.get("review") or x["review"]["seen"] != now]:
            result["photos_to_compare"] = {"photos": left, "note": "Antes de dar el modelo por terminado, compara cada foto con photos.look y di qué coincide, qué se parece y qué no con photos.review."}

    rt.bus.after.append(remind)
    rt.hub.listen(lambda e: _looked.clear() if e.type == "project.opened" else None)
