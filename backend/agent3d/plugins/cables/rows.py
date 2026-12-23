"""Los cables en la lista de materiales y en la guía."""

from __future__ import annotations

from typing import Any

from ...core.bus import Context
from .check import facts

KIND = {"cable": "Cable", "hose": "Manguera", "tube": "Tubo"}


def rows(ctx: Context, only: set[str] | None = None) -> list[dict[str, Any]]:
    return [{"id": c.id, "name": c.name, "kind": c.kind, "diameter_mm": c.diameter, "cut_mm": facts(ctx.doc, c)["cut_mm"], "spec": c.spec}
            for c in ctx.doc.cables.values() if only is None or c.id in only]
