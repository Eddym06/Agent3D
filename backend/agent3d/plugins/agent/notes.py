"""Notas ancladas a piezas y caras. Persona y agente las usan para señalar y contestarse."""

from __future__ import annotations

import time
from typing import Any

from pydantic import Field

from ...core.bus import Context, Params, command
from ...core.errors import A3DError, NotFound
from ...core.models import Anchor, Annotation
from ...core.project import new_id


def _check(ctx: Context, anchor: Anchor) -> None:
    if anchor.part is None:
        if anchor.face:
            raise A3DError("anchor_invalid", "Para señalar una cara indica también su pieza.")
        if anchor.point is None:
            raise A3DError("anchor_invalid", "La nota necesita un sitio: una pieza o un punto.")
        return
    faces = {f.id: f for f in ctx.doc.geometries[ctx.part(anchor.part).geometry].faces}
    if anchor.face and anchor.face not in faces:
        raise NotFound("face", anchor.face, list(faces))
    if anchor.point is None and anchor.face:
        anchor.point = faces[anchor.face].center


def _get(ctx: Context, nid: str) -> Annotation:
    if nid not in ctx.doc.annotations:
        raise A3DError("annotation_not_found", f"No existe la nota «{nid}».", status=404,
                       details={"known": list(ctx.doc.annotations)[:50]})
    return ctx.doc.annotations[nid]


class AddParams(Params):
    text: str = Field(min_length=1, max_length=2000)
    anchor: Anchor = Field(description="Pieza, y si quieres cara o punto local en mm")


@command("annotations.add", "Añadir nota", kind="edit", targets=lambda p: [p.anchor.part] if p.anchor.part else [],
         examples=[{"text": "Esta pared mide 0,8 mm: engrósala.", "anchor": {"part": "p_1a2b3c4d", "face": "f_9c8b7a6d"}}])
def add(ctx: Context, p: AddParams) -> dict[str, Any]:
    """Deja una nota visible sobre una pieza o una cara. Úsala para señalar un problema o una propuesta."""
    _check(ctx, p.anchor)
    note = Annotation(id=new_id("n"), text=p.text.strip(), anchor=p.anchor,
                      author="agent" if ctx.actor == "agent" else "human",
                      created=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))
    ctx.doc.annotations[note.id] = note
    return note.model_dump()


class EditParams(Params):
    note: str
    text: str | None = Field(None, min_length=1, max_length=2000)
    resolved: bool | None = None


@command("annotations.edit", "Editar nota", kind="edit")
def edit(ctx: Context, p: EditParams) -> dict[str, Any]:
    """Cambia el texto de una nota o la marca como resuelta."""
    note = _get(ctx, p.note)
    if p.text is not None:
        note.text = p.text.strip()
    if p.resolved is not None:
        note.resolved = p.resolved
    return note.model_dump()


class DeleteParams(Params):
    note: str


@command("annotations.delete", "Borrar nota", kind="edit")
def delete(ctx: Context, p: DeleteParams) -> None:
    """Borra una nota. Se puede deshacer."""
    _get(ctx, p.note)
    del ctx.doc.annotations[p.note]
