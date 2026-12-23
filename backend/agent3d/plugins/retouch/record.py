"""Lista de retoques de cada pieza: para contárselos a quien lleva el CAD y para repetirlos cuando llega otra versión del STEP."""

from __future__ import annotations

import math
from typing import Any

import numpy as np

from ...core.models import Document, Geometry
from ..importer.revise import congruent, middle


def notes(doc: Document) -> dict[str, dict[str, Any]]:
    return dict(doc.ext.get("retouch", {}).get("parts", {}))


def keep(doc: Document, mine: dict[str, dict[str, Any]]) -> None:
    mine = {k: v for k, v in mine.items() if k in doc.parts}
    if mine:
        doc.ext["retouch"] = {"parts": mine}
    else:
        doc.ext.pop("retouch", None)


def write(doc: Document, pid: str, before: Geometry, after: Geometry, entry: dict[str, Any]) -> None:
    mine = notes(doc)
    now = mine.get(pid)
    if now is None or now.get("pending"):
        now = {"base": before.model_dump(mode="json"), "log": []}
    log = [*now["log"], {"n": len(now["log"]) + 1, "volume_before": round(before.volume, 3), "volume_after": round(after.volume, 3), "before": before.id, **entry}]
    mine[pid] = {**now, "log": log}
    keep(doc, mine)


def spot(g: Geometry, index: int) -> dict[str, Any]:
    """Lo justo para volver a encontrar una cara en otra versión de la pieza."""
    f = g.faces[index]
    return {"kind": f.kind, "center": list(f.center), "normal": f.normal and list(f.normal), "axis": f.axis and list(f.axis), "origin": f.axis_origin and list(f.axis_origin), "radius": f.radius, "area": f.area}


def find(g: Geometry, s: dict[str, Any]) -> int | None:
    """La cara que está donde estaba aquella. Si dos podrían serlo, ninguna."""
    size = float(np.linalg.norm(np.subtract(g.bbox_max, g.bbox_min)))
    costs = []
    for i, f in enumerate(g.faces):
        if f.kind != s["kind"] or (s["normal"] and f.normal and f.kind == "plane" and float(np.dot(s["normal"], f.normal)) < 0.99) or (s["axis"] and f.axis and abs(float(np.dot(s["axis"], f.axis))) < 0.999):
            continue
        gap = float(np.linalg.norm(middle(s["center"], s["axis"], s["origin"]) - middle(f.center, f.axis, f.axis_origin)))
        costs.append((gap + abs(math.sqrt(max(f.area, 0)) - math.sqrt(max(s["area"], 0))) + 2 * abs((f.radius or 0) - (s["radius"] or 0)), i))
    costs.sort()
    if not costs or costs[0][0] > 0.12 * size or (len(costs) > 1 and costs[1][0] - costs[0][0] < 1e-3 * size):
        return None
    return costs[0][1]


def revised(doc: Document, pid: str, new: Geometry) -> bool:
    """Llega otra versión del archivo. Cierto si la pieza no cambió en él y conviene dejar la retocada; si cambió, sus retoques quedan pendientes."""
    mine = notes(doc)
    if pid not in mine or mine[pid].get("pending"):
        return False
    base = Geometry(**mine[pid]["base"])
    if congruent(base, new) and np.allclose((*base.bbox_min, *base.bbox_max, *base.center_of_mass), (*new.bbox_min, *new.bbox_max, *new.center_of_mass), atol=2e-3):
        return True
    mine[pid] = {**mine[pid], "pending": True}
    keep(doc, mine)
    return False


def pending(doc: Document) -> list[str]:
    return [k for k, v in notes(doc).items() if v.get("pending") and k in doc.parts]
