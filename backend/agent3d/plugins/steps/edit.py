"""Comandos para crear, editar, ordenar, listar y enseñar pasos."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import Field

from ...core.bus import Context, Params, command
from ...core.errors import A3DError, NotFound
from ...core.models import Document, Gesture, Pose, Step, Vec3
from ...core.project import new_id
from .status import statuses

ActionKind = Literal["place", "insert", "screw", "snap", "press", "glue", "other"]
PATH = ("Recorrido de entrada: desplazamientos respecto a la posición montada, del punto de partida al final. Posición en mm "
        "en los ejes del mundo y giro [x,y,z,w] alrededor del centro de la pieza. [{'position':[0,0,80]}] la baja 80 mm. "
        "Vacío = aparece en su sitio")
TURNS = "Vueltas alrededor de `axis` al final del recorrido, como una rosca a derechas"


def get_step(doc: Document, sid: str) -> Step:
    for s in doc.steps:
        if s.id == sid:
            return s
    raise NotFound("step", sid, [s.id for s in doc.steps])


def _check(ctx: Context, step: Step) -> list[str]:
    for pid in step.parts:
        ctx.part(pid)
    if not step.parts and not step.cables:
        raise A3DError("step_empty", "El paso no coloca nada.", hint="Añade piezas en `parts` o cables en `cables`.")
    if lost := [c for c in step.cables if c not in ctx.doc.cables]:
        raise NotFound("cable", lost[0], list(ctx.doc.cables))
    if len(set(step.parts)) != len(step.parts):
        raise A3DError("step_parts", "Hay piezas repetidas en el paso.")
    if step.turns and step.axis is None:
        raise A3DError("step_axis", "Para girar hace falta `axis`, la dirección del tornillo.", hint="Por ejemplo [0, 0, 1].")
    if step.axis is not None and sum(c * c for c in step.axis) < 1e-12:
        raise A3DError("step_axis", "El eje no puede ser cero.")
    notes = []
    for other in ctx.doc.steps:
        both = [p for p in step.parts if p in other.parts] if other.id != step.id else []
        if both:
            names = ", ".join(f"«{ctx.doc.parts[p].name}»" for p in both)
            notes.append(f"{names} ya se coloca en «{other.title}».")
    return notes


def _only_here(doc: Document, step: Step) -> None:
    """Un cable se tiende una sola vez."""
    for s in doc.steps:
        if s.id != step.id and set(s.cables) & set(step.cables):
            s.cables = [c for c in s.cables if c not in step.cables]


class CreateParams(Params):
    title: str = Field(min_length=1, max_length=160, description="Qué se hace, en imperativo: «Atornilla la tapa»")
    parts: list[str] = Field([], description="Piezas que se colocan. Las iguales pueden ir juntas. Vacío solo si el paso tiende cables")
    description: str = Field("", max_length=2000)
    action: ActionKind = Field("place", description="screw, press y snap colocan sus piezas de una en una; las demás, a la vez")
    path: list[Pose] = Field([], max_length=50, description=PATH)
    turns: float = Field(0.0, ge=0, le=200, description=TURNS)
    axis: Vec3 | None = Field(None, description="Dirección del tornillo en el mundo; el sentido se deduce del recorrido")
    tool: str | None = Field(None, max_length=120, description="Herramienta, con su medida")
    gesture: Gesture = Field("none", description="Gesto de las manos animadas")
    duration: float = Field(1.2, gt=0, le=60, description="s que dura la animación de cada pieza")
    cables: list[str] = Field([], description="Cables o mangueras que se tienden en este paso")
    index: int | None = Field(None, ge=0, description="Posición en la lista, desde 0; si falta, al final")


@command("steps.create", "Crear paso", kind="edit", targets=lambda p: p.parts, examples=[
    {"title": "Coloca la tapa", "parts": ["p_1a2b3c4d"], "path": [{"position": [0, 0, 60]}], "gesture": "grip"},
    {"title": "Atornilla la tapa", "parts": ["p_5e6f7a8b", "p_9c0d1e2f"], "action": "screw", "path": [{"position": [0, 0, 40]}],
     "turns": 8, "axis": [0, 0, 1], "tool": "Llave Allen de 4 mm", "gesture": "twist"}])
def create(ctx: Context, p: CreateParams) -> dict[str, Any]:
    """Añade un paso de armado: qué piezas se colocan, por dónde entran y con qué herramienta. No comprueba choques:
    ejecuta steps.verify después. Para generar todos los pasos de una vez usa steps.propose."""
    step = Step(id=new_id("s"), **{k: getattr(p, k) for k in CreateParams.model_fields if k != "index"})
    if p.turns and "duration" not in p.model_fields_set:
        step.duration = 2.8  # Para que dé tiempo a ver el destornillador girar
    notes = _check(ctx, step)
    _only_here(ctx.doc, step)
    at = len(ctx.doc.steps) if p.index is None else min(p.index, len(ctx.doc.steps))
    ctx.doc.steps.insert(at, step)
    return {"step": step.id, "index": at, "warnings": notes}


class UpdateParams(Params):
    step: str
    title: str | None = Field(None, min_length=1, max_length=160)
    parts: list[str] | None = None
    cables: list[str] | None = Field(None, description="Cables que se tienden en este paso")
    description: str | None = Field(None, max_length=2000)
    action: ActionKind | None = None
    path: list[Pose] | None = Field(None, max_length=50, description=PATH)
    turns: float | None = Field(None, ge=0, le=200, description=TURNS)
    axis: Vec3 | None = Field(None, description="Envía null para quitarlo")
    tool: str | None = Field(None, max_length=120, description="Envía null para quitarla")
    gesture: Gesture | None = None
    duration: float | None = Field(None, gt=0, le=60, description="s")


@command("steps.update", "Editar paso", kind="edit", targets=lambda p: p.parts or [], examples=[
    {"step": "s_1a2b3c4d", "path": [{"position": [0, 0, 120]}, {"position": [0, 0, 40]}]}, {"step": "s_1a2b3c4d", "tool": None}])
def update(ctx: Context, p: UpdateParams) -> dict[str, Any]:
    """Cambia solo los campos enviados de un paso."""
    step = get_step(ctx.doc, p.step)
    data = step.model_dump()
    for name in p.model_fields_set - {"step"}:
        value = getattr(p, name)
        if value is not None or name in ("axis", "tool"):
            data[name] = value
    new = Step.model_validate(data)
    notes = _check(ctx, new)
    ctx.doc.steps[ctx.doc.steps.index(step)] = new
    _only_here(ctx.doc, new)
    return {"step": new.id, "warnings": notes}


class ReorderParams(Params):
    step: str
    index: int = Field(ge=0, description="Posición nueva, desde 0")


@command("steps.reorder", "Reordenar pasos", kind="edit", examples=[{"step": "s_1a2b3c4d", "index": 0}])
def reorder(ctx: Context, p: ReorderParams) -> dict[str, Any]:
    """Mueve un paso a otra posición de la lista. El orden importa: cada pieza se comprueba contra las colocadas antes."""
    step = get_step(ctx.doc, p.step)
    ctx.doc.steps.remove(step)
    ctx.doc.steps.insert(min(p.index, len(ctx.doc.steps)), step)
    return {"order": [s.id for s in ctx.doc.steps]}


class DeleteParams(Params):
    steps: list[str] = Field(min_length=1)


@command("steps.delete", "Borrar pasos", kind="edit", examples=[{"steps": ["s_1a2b3c4d"]}])
def delete(ctx: Context, p: DeleteParams) -> dict[str, Any]:
    """Borra pasos. Las piezas no se tocan."""
    gone = {get_step(ctx.doc, s).id for s in p.steps}
    ctx.doc.steps = [s for s in ctx.doc.steps if s.id not in gone]
    return {"deleted": len(gone), "left": len(ctx.doc.steps)}


@command("steps.list", "Listar pasos")
def list_(ctx: Context) -> dict[str, Any]:
    """Pasos en orden, con sus piezas, sus cables y el estado de su última comprobación: ok, collides, stale (el diseño, el paso o lo colocado antes
    cambió desde entonces; `why` dice qué) o unverified. También las piezas que ningún paso coloca."""
    state = statuses(ctx.app.project, ctx.doc)
    used = {p for s in ctx.doc.steps for p in s.parts}
    return {
        "steps": [{"index": i, "id": s.id, "title": s.title, "action": s.action, "tool": s.tool, "duration_s": s.duration,
                   "parts": [{"id": p, "name": ctx.doc.parts[p].name} for p in s.parts],
                   "cables": [{"id": c, "name": ctx.doc.cables[c].name} for c in s.cables if c in ctx.doc.cables], **state[s.id]} for i, s in enumerate(ctx.doc.steps)],
        "parts_without_step": [{"id": p.id, "name": p.name} for p in ctx.doc.parts.values() if p.id not in used],
    }


class ShowParams(Params):
    step: str | None = Field(None, description="Paso; si falta, el primero")
    play: bool = Field(True, description="Reproduce desde ese paso; false = lo enseña terminado y quieto")


@command("steps.show", "Enseñar un paso", kind="session", examples=[{"step": "s_1a2b3c4d"}, {}])
def show(ctx: Context, p: ShowParams) -> dict[str, Any]:
    """Lleva al usuario al banco Armar y le enseña un paso animado, o todos seguidos desde el primero."""
    if not ctx.doc.steps:
        raise A3DError("no_steps", "Todavía no hay pasos de armado.", hint="Créalos con steps.propose o steps.create.")
    step = get_step(ctx.doc, p.step) if p.step else ctx.doc.steps[0]
    ctx.session.mode = "steps"
    ctx.emit("steps.show", {"step": step.id, "play": p.play, "all": p.step is None})
    return {"step": step.id, "title": step.title}
