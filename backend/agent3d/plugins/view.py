"""Vista compartida: selección, cámara, apariencia y banco de trabajo. No entra en el historial."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import Field

from ..core.bus import Context, Params, command
from ..core.errors import A3DError, NotFound
from ..core.models import Camera, FaceRef, SectionPlane


class ViewParams(Params):
    mode: str | None = Field(None, description="Banco: assemble, motion, steps, strength o print")
    camera: Camera | None = None
    environment: str | None = None
    finish: Literal["solid", "color"] | None = Field(None, description="solid = gris uniforme; color = materiales")
    edges: bool | None = None
    shadows: bool | None = None
    grid: bool | None = None
    explode: float | None = Field(None, ge=0, le=1, description="0 = armado, 1 = separado del todo")
    section: SectionPlane | None = None


@command("view.set", "Cambiar la vista", kind="session", examples=[{"explode": 0.6}, {"finish": "solid", "edges": True}])
def set_view(ctx: Context, p: ViewParams) -> None:
    """Cambia cualquier aspecto de la vista. Solo se modifican los campos enviados."""
    for name in p.model_fields_set:
        value = getattr(p, name)
        if value is not None:
            setattr(ctx.session, name, value)


class SelectParams(Params):
    parts: list[str] = []
    faces: list[FaceRef] = []
    op: Literal["set", "add", "remove", "toggle"] = "set"


@command("view.select", "Seleccionar", kind="session", targets=lambda p: p.parts + [f.part for f in p.faces],
         examples=[{"parts": ["p_1a2b3c4d"]}, {}])
def select(ctx: Context, p: SelectParams) -> dict[str, Any]:
    """Selecciona piezas o caras. Sin argumentos, limpia la selección."""
    for pid in p.parts:
        ctx.part(pid)
    for f in p.faces:
        known = [x.id for x in ctx.doc.geometries[ctx.part(f.part).geometry].faces]
        if f.face not in known:
            raise NotFound("face", f.face, known)
    sel = ctx.session.selection.model_copy(deep=True)

    def merge(current: list[Any], given: list[Any]) -> list[Any]:
        if p.op == "set":
            return list(dict.fromkeys(given)) if all(isinstance(g, str) for g in given) else given
        if p.op == "add":
            return current + [g for g in given if g not in current]
        if p.op == "remove":
            return [c for c in current if c not in given]
        return [c for c in current if c not in given] + [g for g in given if g not in current]

    sel.parts = merge(sel.parts, p.parts)
    sel.faces = merge(sel.faces, p.faces)
    if len(sel.faces) > 500:
        raise A3DError("too_many", "No se pueden seleccionar más de 500 caras a la vez.")
    ctx.session.selection = sel
    return sel.model_dump()
