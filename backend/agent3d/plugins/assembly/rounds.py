"""Tramos redondos de una pieza: qué mide cada parte de un eje y cada agujero. La caja sola engaña: un husillo de Ø12 con cabeza de Ø20 mide 20."""

from __future__ import annotations

import math
from typing import Any

import numpy as np
from nanocct.BRepTools import BRepTools

from ...core.geometry import GeometryStore

FULL = math.radians(300)  # Menos vuelta que esto es un redondeo o una esquina, no un eje ni un agujero
MOST = 8
_known: dict[str, list[dict[str, Any]]] = {}  # La forma de una geometría no cambia nunca: su id sale de ella.


def rounds(store: GeometryStore, gid: str) -> list[dict[str, Any]]:
    """[{kind: shaft | hole, diameter, length, face}], del tramo más largo al más corto. Vacío si la pieza es una malla."""
    if gid in _known:
        return _known[gid]
    meta = store.meta(gid)
    if meta.source == "mesh":
        return []
    groups: dict[tuple[Any, ...], dict[str, Any]] = {}
    for f, face in zip(meta.faces, store.shape(gid).faces(), strict=True):
        if f.kind != "cylinder" or not (f.radius and f.axis and f.axis_origin and f.normal):
            continue
        axis, origin = np.array(f.axis), np.array(f.axis_origin)
        axis = axis * (1 if axis[int(np.argmax(np.abs(axis)))] > 0 else -1)
        out = np.array(f.center) - origin
        out -= axis * (out @ axis)
        kind = "shaft" if float(out @ np.array(f.normal)) > 0 else "hole"
        u0, u1, v0, v1 = BRepTools.UVBounds_s(face.wrapped)
        turn, length = abs(u1 - u0), abs(v1 - v0)
        middle = float(np.array(tuple(face.bounding_box().center())) @ axis)
        line = origin - axis * (origin @ axis)
        key = (kind, round(f.radius, 3), *np.round(axis, 3).tolist(), *np.round(line, 2).tolist(), round(middle, 1))
        row = groups.setdefault(key, {"kind": kind, "diameter": round(2 * f.radius, 3), "length": 0.0, "face": f.id, "turn": 0.0})
        row["turn"] += turn
        row["length"] = max(row["length"], round(length, 3))
    found = sorted((r for r in groups.values() if r.pop("turn") > FULL), key=lambda r: -r["length"])
    if len(_known) > 4000:
        _known.clear()
    _known[gid] = found
    return found
