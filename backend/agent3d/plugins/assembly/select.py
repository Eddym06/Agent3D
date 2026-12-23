"""Elegir piezas por id o por grupo."""

from __future__ import annotations

from pydantic import Field

from ...core.bus import Context, Params
from ...core.errors import A3DError, NotFound
from ...core.models import Document


def parts_of(doc: Document, groups: list[str]) -> list[str]:
    """Piezas contenidas en esos grupos, a cualquier profundidad."""
    inside = set(groups)
    for g in groups:
        if g not in doc.groups:
            raise NotFound("group", g, list(doc.groups))
    grew = True
    while grew:
        more = {g.id for g in doc.groups.values() if g.parent in inside} - inside
        inside |= more
        grew = bool(more)
    return [p.id for p in doc.parts.values() if p.parent in inside]


class PartsParams(Params):
    parts: list[str] = Field([], description="Ids de piezas")
    groups: list[str] = Field([], description="Ids de grupos: se aplica a todas las piezas que contienen")

    def resolve(self, ctx: Context) -> list[str]:
        for pid in self.parts:
            ctx.part(pid)
        ids = list(dict.fromkeys(self.parts + parts_of(ctx.doc, self.groups)))
        if not ids:
            raise A3DError("nothing_given", "No has indicado ninguna pieza.", hint="Pasa `parts` o `groups` con ids vigentes.")
        return ids
