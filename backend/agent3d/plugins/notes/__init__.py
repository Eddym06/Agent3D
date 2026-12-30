"""Notas: comentarios anclados a piezas, con la vista desde la que se hicieron y dibujos encima. Persona e IA las usan igual."""

from __future__ import annotations

import hashlib
import json
import time
import uuid
from pathlib import Path
from typing import TYPE_CHECKING, Any, Literal

from fastapi import APIRouter, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import Response
from PIL import Image
from pydantic import AliasChoices, Field

from ...core.bus import Context, Params, command
from ...core.errors import A3DError, NotFound
from ...core.models import Anchor, Annotation, Document, SavedView, Stroke
from ...core.project import new_id
from ..agent.capture import image_path
from ..agent.render import render
from . import picture

if TYPE_CHECKING:
    from ...core.runtime import Runtime

router = APIRouter()
INK = {"human": "#2f78d4", "agent": "#d4581f"}
MAX_UPLOAD = 40_000_000
NOTE = Field(validation_alias=AliasChoices("note", "id"), description="El `id` de la nota o del pedido")
POINT = "Fracción del ancho y del alto de la imagen: [0,0] arriba a la izquierda, [1,1] abajo a la derecha"


def _check(ctx: Context, anchor: Anchor, needed: bool) -> None:
    if anchor.part is None:
        if anchor.face:
            raise A3DError("anchor_invalid", "Para señalar una cara indica también su pieza.")
        if anchor.point is None and needed:
            raise A3DError("anchor_invalid", "La nota necesita un sitio: una pieza, un punto o una vista guardada.")
        return
    faces = {f.id: f for f in ctx.doc.geometries[ctx.part(anchor.part).geometry].faces}
    if anchor.face and anchor.face not in faces:
        raise NotFound("face", anchor.face, list(faces))
    if anchor.point is None and anchor.face:
        anchor.point = faces[anchor.face].center


def _get(doc: Document, nid: str) -> Annotation:
    if nid not in doc.annotations:
        raise A3DError("annotation_not_found", f"No existe la nota «{nid}».", status=404, details={"known": list(doc.annotations)[:50]})
    return doc.annotations[nid]


# --- Qué cambió desde la nota --------------------------------------------------------------------


def _placed(doc: Document) -> dict[str, str]:
    """Huella de forma y sitio de cada pieza visible."""
    out = {}
    for p in doc.parts.values():
        if p.visible:
            data = [p.geometry, [round(v, 3) + 0.0 for v in p.pose.position], [round(abs(v), 4) for v in p.pose.quat]]
            out[p.id] = hashlib.sha1(json.dumps(data).encode()).hexdigest()[:8]
    return out


def _then(doc: Document) -> dict[str, dict[str, Any]]:
    return doc.ext.get("notes", {}).get("then", {})


def changes(doc: Document, nid: str) -> dict[str, Any]:
    """Piezas que ya no están como cuando se escribió la nota. Las notas antiguas no guardaban nada: entonces no se sabe."""
    old = _then(doc).get(nid)
    if old is None:
        return {"known": False, "moved": [], "gone": []}
    now = _placed(doc)
    names = old.get("names", {})
    moved = [p for p, key in old["parts"].items() if p in doc.parts and now.get(p, key) != key]
    return {"known": True, "moved": [{"part": p, "name": doc.parts[p].name} for p in moved],
            "gone": [{"part": p, "name": names.get(p, p)} for p in old["parts"] if p not in doc.parts]}


# --- Imagen -------------------------------------------------------------------------------------


def _result_key(nid: str) -> str:
    return f"notas/{nid}.png"


def _store(ctx: Context, note: Annotation, png: bytes) -> None:
    assert note.view is not None
    note.view.capture = _result_key(note.id)
    ctx.app.project.results[note.view.capture] = png
    ctx.app.project.touch()


def _scene_image(ctx: Context, view: SavedView) -> Image.Image:
    """Sin navegador: la escena desde esa cámara, con las piezas donde están ahora."""
    doc = ctx.doc.model_copy()
    doc.parts = {k: (p.model_copy(update={"visible": False}) if k in view.hidden else p) for k, p in ctx.doc.parts.items()}
    h = 800
    pixels = render(doc, ctx.geometry, view.camera, min(max(round(h * view.aspect), 320), 1600), h, set(), view.section)
    return Image.fromarray(pixels)


# --- Comandos -----------------------------------------------------------------------------------


class Mark(Params):
    """Lo que dibuja la IA: un trazo libre o una figura."""

    shape: Literal["arrow", "circle", "box", "line"] = Field("arrow", description="arrow = de donde sale a lo que señala; circle y box = las dos esquinas opuestas; line = trazo libre por todos los puntos")
    points: list[tuple[float, float]] = Field(min_length=2, max_length=400, description=POINT)
    color: str | None = Field(None, pattern=r"^#[0-9a-fA-F]{6}$")


def _strokes(strokes: list[Stroke], marks: list[Mark], actor: str, aspect: float) -> list[Stroke]:
    ink = INK["agent" if actor == "agent" else "human"]
    out = [s if "color" in s.model_fields_set else s.model_copy(update={"color": ink}) for s in strokes]
    for m in marks:
        lines = [list(m.points)] if m.shape == "line" else picture.shape(m.shape, m.points, aspect)
        out += [Stroke(points=line, color=m.color or ink, width=4) for line in lines]
    return out


class AddParams(Params):
    text: str = Field("", max_length=2000, description="Puede ir vacío si hay dibujo")
    anchor: Anchor = Field(default_factory=Anchor, description="Pieza, y si quieres cara o punto local en mm. Puede faltar si hay `view`")
    view: SavedView | None = Field(None, description="Desde dónde se mira, para poder volver. Si vas a dibujar sobre una imagen de agent.look, pon aquí su `camera`")
    strokes: list[Stroke] = Field([], max_length=200, description="Trazos a mano")
    marks: list[Mark] = Field([], max_length=40, description="Flechas, círculos y recuadros: lo más cómodo para señalar")
    capture: str | None = Field(None, description="Id de la imagen sobre la que se dibuja: `image.id` de agent.look")
    request: bool = Field(False, description="Pedido de la persona a la IA. Solo lo puede poner una persona")


@command("annotations.add", "Añadir nota", kind="edit", targets=lambda p: [p.anchor.part] if p.anchor.part else [], examples=[
    {"text": "Esta pared mide 0,8 mm: engrósala.", "anchor": {"part": "p_1a2b3c4d", "face": "f_9c8b7a6d"}},
    {"text": "Aquí falta sitio para la llave.", "anchor": {"part": "p_1a2b3c4d"}, "capture": "cap_0123456789",
     "view": {"camera": {"position": [260, -320, 220], "target": [0, 0, 20]}}, "marks": [{"shape": "arrow", "points": [[0.8, 0.2], [0.62, 0.41]]}]}])
def add(ctx: Context, p: AddParams) -> dict[str, Any]:
    """Deja una nota en una pieza, una cara o un punto (un pedido de la persona puede ir sin sitio). Puede llevar la vista desde la que se mira y un dibujo encima, para señalar un problema
    o una propuesta. Para dibujar: mira con agent.look, usa su `image.id` en `capture` y su `camera` en `view.camera`, y da los puntos como
    fracción de esa imagen. Sin `view` y con dibujo se usa la vista actual del usuario. Comprueba el resultado con annotations.read."""
    drawn = bool(p.strokes or p.marks)
    if not p.text.strip() and not drawn:
        raise A3DError("note_empty", "La nota está vacía.", hint="Escribe un texto o añade un dibujo.")
    base = None
    if p.capture:
        path = image_path(ctx.app, p.capture)
        if not path.is_file():
            raise A3DError("capture_expired", "Esa imagen ya no está.", status=410, hint="Vuelve a mirar con agent.look y usa el id nuevo.")
        if p.view is None:
            raise A3DError("view_missing", "Falta `view.camera`: la cámara con la que se hizo la imagen.", hint="La devuelve agent.look junto a la imagen.")
        base = picture.open_png(path.read_bytes())
    view = p.view.model_copy(deep=True) if p.view else None
    if view is None and drawn:
        s = ctx.session
        view = SavedView(camera=s.camera, section=s.section, explode=s.explode, hidden=[x.id for x in ctx.doc.parts.values() if not x.visible])
    if view:
        view.capture = None
        view.hidden = [x for x in view.hidden if x in ctx.doc.parts]
        if base:
            view.aspect = base.width / base.height
    asked = p.request and ctx.actor != "agent"
    _check(ctx, p.anchor, view is None and not asked)  # Un pedido puede no referirse a ningún sitio.
    note = Annotation(id=new_id("n"), text=p.text.strip(), anchor=p.anchor, author="agent" if ctx.actor == "agent" else "human",
                      request=asked, created=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), view=view,
                      strokes=_strokes(p.strokes, p.marks, ctx.actor, view.aspect if view else 1.6))
    if base:
        _store(ctx, note, picture.draw(base, note.strokes))
    ctx.doc.annotations[note.id] = note
    here = _placed(ctx.doc)
    ctx.doc.ext["notes"] = {**ctx.doc.ext.get("notes", {}), "then": {
        **{k: v for k, v in _then(ctx.doc).items() if k in ctx.doc.annotations},
        note.id: {"parts": here, "names": {k: ctx.doc.parts[k].name for k in here}}}}
    return note.model_dump()


class DrawParams(Params):
    note: str = NOTE
    strokes: list[Stroke] = Field([], max_length=200, description="Trazos a mano")
    marks: list[Mark] = Field([], max_length=40)


@command("annotations.draw", "Dibujar en una nota", kind="edit", examples=[{"note": "n_1a2b3c4d", "marks": [{"shape": "circle", "points": [[0.4, 0.4], [0.55, 0.6]]}]}])
def draw_on(ctx: Context, p: DrawParams) -> dict[str, Any]:
    """Añade trazos al dibujo de una nota, sobre su misma imagen, por ejemplo para contestar. Léela antes con annotations.read: los puntos son
    fracciones de esa imagen."""
    note = _get(ctx.doc, p.note)
    if note.view is None:
        raise A3DError("view_missing", "Esa nota no guardó ninguna vista sobre la que dibujar.", hint="Crea otra con annotations.add y `view`.")
    fresh = _strokes(p.strokes, p.marks, ctx.actor, note.view.aspect)
    if not fresh:
        raise A3DError("note_empty", "No hay nada que dibujar.")
    if len(note.strokes) + len(fresh) > 200:
        raise A3DError("too_many", "La nota ya tiene demasiados trazos (máximo 200).", hint="Crea otra nota.")
    note.strokes = [*note.strokes, *fresh]
    if raw := ctx.app.project.results.get(note.view.capture or ""):
        # Imagen nueva y no la misma cambiada: deshacer devuelve la anterior.
        key = f"notas/{note.id}-{uuid.uuid4().hex[:6]}.png"
        ctx.app.project.results[key] = picture.draw(picture.open_png(raw), fresh)
        note.view.capture = key
        ctx.app.project.touch()
    return {"note": note.id, "strokes": len(note.strokes)}


class EditParams(Params):
    note: str = NOTE
    text: str | None = Field(None, min_length=1, max_length=2000)
    resolved: bool | None = None
    reply: str | None = Field(None, max_length=2000, description="Contestación a un pedido: qué se hizo o por qué no. La persona la ve")


@command("annotations.edit", "Editar nota", kind="edit")
def edit(ctx: Context, p: EditParams) -> dict[str, Any]:
    """Cambia el texto de una nota o la marca como resuelta. Para cerrar un pedido de la persona: `resolved` = true y `reply` con lo que hiciste."""
    note = _get(ctx.doc, p.note)
    if p.text is not None:
        note.text = p.text.strip()
    if p.resolved is not None:
        note.resolved = p.resolved
    if p.reply is not None:
        note.reply = p.reply.strip()
    return note.model_dump()


class DeleteParams(Params):
    note: str = NOTE


@command("annotations.delete", "Borrar nota", kind="edit")
def delete(ctx: Context, p: DeleteParams) -> None:
    """Borra una nota. Se puede deshacer."""
    _get(ctx.doc, p.note)
    del ctx.doc.annotations[p.note]


def _summary(doc: Document, n: Annotation) -> dict[str, Any]:
    part = doc.parts.get(n.anchor.part or "")
    return {"id": n.id, "text": n.text, "author": n.author, "resolved": n.resolved, "request": n.request, "reply": n.reply, "created": n.created, "part": n.anchor.part,
            "part_name": part.name if part else None, "has_view": n.view is not None, "has_drawing": bool(n.strokes), "since": changes(doc, n.id)}


class ListParams(Params):
    resolved: bool = Field(True, description="Incluir las ya resueltas")


@command("annotations.list", "Ver notas")
def list_(ctx: Context, p: ListParams) -> dict[str, Any]:
    """Notas del proyecto. `since` dice qué piezas se han movido, cambiado o borrado desde que se escribió cada una: si hay alguna, puede que lo
    señalado ya no esté ahí. Las que tienen dibujo hay que verlas con annotations.read."""
    return {"notes": [_summary(ctx.doc, n) for n in ctx.doc.annotations.values() if p.resolved or not n.resolved]}


def pending(doc: Document) -> list[Annotation]:
    """Pedidos de la persona que nadie ha cerrado todavía."""
    return [n for n in doc.annotations.values() if n.request and not n.resolved]


class RequestsParams(Params):
    wait: float = Field(0, ge=0, le=40, description="Segundos que esperar a que llegue uno si no hay ninguno pendiente")


@command("annotations.requests", "Ver pedidos de la persona", blocking=True, examples=[{}, {"wait": 30}])
def requests(ctx: Context, p: RequestsParams) -> dict[str, Any]:
    """Lo que la persona ha pedido cambiar desde la interfaz (botón «Cambiar») y sigue pendiente. Cada uno dice qué pieza señaló; míralo con
    annotations.read para ver su imagen y lo que rodeó. Cuando lo hagas, ciérralo con annotations.edit (`resolved` = true, `reply` = qué hiciste).
    Si lo que dice no cuadra con la pieza señalada, no elijas por la persona: pregunta en `reply` y déjalo sin resolver.
    Para quedarte a la escucha, llama con `wait` y repite."""
    end = time.monotonic() + p.wait
    while not (found := pending(ctx.app.project.document)) and time.monotonic() < end:
        time.sleep(0.25)
    return {"requests": [_summary(ctx.app.project.document, n) for n in found]}


class Suggestion(Params):
    title: str = Field(min_length=1, max_length=60, description="Lo que se lee en el menú: «¿Aguanta la mandíbula el apriete?»")
    why: str = Field("", max_length=140, description="Una línea: por qué vale la pena en este diseño")
    ask: str = Field("", max_length=500, description="El pedido que recibirás si la persona la elige; vacío = el título")


class SuggestParams(Params):
    suggestions: list[Suggestion] = Field(max_length=4, description="Sustituyen a las anteriores; lista vacía = quitarlas")


@command("annotations.suggest", "Sugerir qué probar", kind="edit", examples=[
    {"suggestions": [{"title": "¿Aguanta la mandíbula el apriete?", "why": "Es la pieza que recibe toda la fuerza del husillo.",
                      "ask": "Haz una prueba de resistencia de la mandíbula móvil con la fuerza de apriete."}]}])
def suggest(ctx: Context, p: SuggestParams) -> dict[str, Any]:
    """Pone en el menú «+» de la persona hasta cuatro cosas concretas que valdría la pena probar o preparar en ESTE diseño. No calcula nada:
    si elige una, llega como pedido (annotations.requests). Ofrece solo lo que puedas cumplir, y cambia la lista cuando el diseño cambie."""
    items = [{"title": s.title.strip(), "why": s.why.strip(), "ask": s.ask.strip() or s.title.strip()} for s in p.suggestions]
    ctx.doc.ext["notes"] = {**ctx.doc.ext.get("notes", {}), "suggestions": items}
    return {"suggestions": items}


class ReadParams(Params):
    note: str = NOTE


@command("annotations.read", "Leer nota", blocking=True, targets=lambda p: [], examples=[{"note": "n_1a2b3c4d"}])
def read(ctx: Context, p: ReadParams) -> dict[str, Any]:
    """Una nota completa y, si guardó una vista, su imagen con el dibujo encima, tal como la vio quien la escribió. `since` avisa de lo que se
    ha movido desde entonces: compárala con agent.look usando `view.camera`. `image_source` = now si no se guardó imagen y se ha dibujado
    con las piezas donde están ahora. Si no se puede dibujar, llega todo lo demás y `image_error` dice por qué."""
    note = _get(ctx.doc, p.note)
    out = {**_summary(ctx.doc, note), "anchor": note.anchor.model_dump(), "view": note.view.model_dump() if note.view else None,
           "strokes": [s.model_dump() for s in note.strokes] if sum(len(s.points) for s in note.strokes) < 200 else f"{len(note.strokes)} trazos: míralos en la imagen"}
    if note.view is None:
        return out
    raw = ctx.app.project.results.get(note.view.capture or "")
    if raw:
        png, source = raw, "saved"
    else:
        try:
            png, source = picture.draw(_scene_image(ctx, note.view), note.strokes), "now"
        except A3DError as exc:
            return {**out, "image_error": f"{exc.message} {exc.hint or ''}".strip()}
    # Las imágenes para la IA salen de la caché de capturas, con su propio id.
    cid = "cap_" + uuid.uuid4().hex[:10]
    path: Path = image_path(ctx.app, cid)
    path.write_bytes(png)
    with Image.open(path) as im:
        size = im.size
    return {**out, "image": {"id": cid, "url": f"/api/x/agent/captures/{cid}.png", "width": size[0], "height": size[1]}, "image_source": source}


@command("annotations.show", "Volver a la vista de una nota", kind="session", examples=[{"note": "n_1a2b3c4d"}])
def show(ctx: Context, p: ReadParams) -> dict[str, Any]:
    """Lleva al usuario a la vista en la que se escribió una nota, con su corte, su separación y su dibujo. No mueve piezas."""
    note = _get(ctx.doc, p.note)
    if note.view:
        ctx.session.camera = note.view.camera.model_copy(deep=True)
        ctx.session.section = note.view.section.model_copy(deep=True)
        ctx.session.explode = note.view.explode
    ctx.emit("notes.show", {"note": note.id})
    return _summary(ctx.doc, note)


# --- Imágenes de la interfaz ----------------------------------------------------------------------


@router.post("/captures")
async def receive(request: Request) -> dict[str, str]:
    """Captura limpia de la vista, antes de guardar la nota. Devuelve el id para `annotations.add`."""
    if int(request.headers.get("content-length") or 0) > MAX_UPLOAD:
        raise A3DError("file_too_large", "La captura es demasiado grande.", status=413)
    rt = request.app.state.runtime
    raw = await request.body()

    def store() -> str:
        cid = "cap_" + uuid.uuid4().hex[:10]
        picture.open_png(raw).save(image_path(rt, cid), "PNG")
        return cid

    return {"id": await run_in_threadpool(store)}


@router.get("/{nid}.png")
def image(nid: str, request: Request) -> Response:
    project = request.app.state.runtime.project
    note = _get(project.document, nid)
    raw = project.results.get((note.view.capture if note.view else None) or "")
    if not raw:
        raise NotFound("capture", nid)
    return Response(raw, media_type="image/png", headers={"Cache-Control": "no-cache"})


def setup(rt: Runtime) -> None:
    def tidy(event: Any) -> None:
        """Al abrir un proyecto ya no hay nada que deshacer: sobran las imágenes de notas borradas."""
        if event.type != "project.opened":
            return
        project = rt.project
        docs = [project.document, *(v.document for v in project.versions.values())]
        used = {n.view.capture for d in docs for n in d.annotations.values() if n.view}
        for key in [k for k in project.results if k.startswith("notas/") and k not in used]:
            del project.results[key]

    rt.hub.listen(tidy)
