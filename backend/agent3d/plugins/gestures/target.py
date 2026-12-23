"""Dónde trabaja la herramienta en un paso: el punto del tornillo, el eje y por qué lado cabe la mano."""

from __future__ import annotations

import math
from typing import Any

import numpy as np

from ...core.geometry import GeometryStore
from ...core.models import Document, Step
from ..assembly.bounds import rotate
from ..hands import plan as planner
from ..steps.status import before
from .store import TOOLS

FIST = 46.0  # Radio que ocupa un puño alrededor del mango, mm


def _placed(doc: Document, store: GeometryStore, step: Step, pid: str) -> planner.Body | None:
    ids = [p for p in dict.fromkeys([*before(doc, step), *(p for p in step.parts if p != pid)]) if p in doc.parts]
    return planner.Body(np.concatenate([planner.body(doc, store, p, 1).triangles for p in ids]), 9000) if ids else None


def target(doc: Document, store: GeometryStore, step: Step, pid: str, tool: str, eye: np.ndarray, scale: float) -> dict[str, Any]:
    """Punto donde apoya la punta, eje hacia fuera (`axis`) y lado de la mano (`side`), en mm del mundo y con la pieza en su sitio."""
    spec, own, d = TOOLS[tool], planner.body(doc, store, pid), planner.heading(step)
    part = doc.parts[pid]
    center = rotate(part.home.quat, np.array(doc.geometries[part.geometry].center_of_mass, float)) + np.array(part.home.position)
    points = own.samples[0]
    along = (points - center) @ d
    top, length = float(along.min()), float(np.ptp(along))
    point = center + d * top
    near = points[along <= top + max(length * 0.12, 0.5)]
    radial = near - center - np.outer((near - center) @ d, d)
    head = float(np.linalg.norm(radial, axis=1).max())  # Radio de la cabeza
    if spec["group"] in ("drive", "power") or tool == "hex_key":
        # La punta entra en el hueco de la cabeza, si lo tiene, pero no por un agujero pasante.
        hit = own.hit(center + d * (top - 60), d)
        if hit is not None and 0 <= (hit[0] - point) @ d <= min(length * 0.6, head * 1.6):
            point = hit[0]
    elif spec["group"] == "wrench":
        point = point + d * min(head * 0.7, length / 2)  # Las bocas abrazan el hexágono por el costado.
    axis = -d
    e1, e2 = planner._across(doc, pid, d)
    around = _placed(doc, store, step, pid)
    low = min(float(b.triangles[..., 2].min()) for b in (own, around) if b)
    scene = planner.Scene(around, low if d[2] < 0.5 else None, eye / max(float(np.linalg.norm(eye)), 1e-9), scale)
    handle = spec["handle"] or {"from": [0, 0, 20], "to": [0, 0, 60], "radius": 10}
    a, b = np.array(handle["from"], float), np.array(handle["to"], float)
    right = np.cross((0.0, 0.0, 1.0), scene.eye)
    best: tuple[float, float, np.ndarray] | None = None
    for k in range(24):
        y = e1 * math.cos(k * math.pi / 12) + e2 * math.sin(k * math.pi / 12)
        rows, radii = [], []
        for f in np.linspace(0, 1, 5):  # El puño y, detrás, el antebrazo
            p = a + (b - a) * f
            rows.append(point + (axis * p[2] + y * p[1]) * scale)
            radii.append((handle["radius"] + (FIST - 14 if 0 < f < 1 else 4)) * scale)
        for reach in (70, 130, 190):
            p = (a + b) / 2
            rows.append(point + (axis * (p[2] + reach * 0.45) + y * (p[1] + reach * 0.9)) * scale)
            radii.append(34 * scale)
        clash = float(scene.depth(np.array(rows), np.array(radii), []).max()) / scale
        # El brazo de quien mira sale de su lado, hacia abajo a la derecha de la imagen, sin taparle la pieza.
        score = clash / 6 - 0.9 * float(y @ right) - 0.35 * float(y @ scene.eye) + 0.8 * max(0.0, float(y @ scene.eye) - 0.75) + 0.4 * max(0.0, -float(y[2]))
        if best is None or score < best[0]:
            best = (score, clash, y)
    assert best is not None
    r = lambda v: [round(float(x), 4) + 0.0 for x in v]  # noqa: E731
    return {"point": r(point), "axis": r(axis), "side": r(best[2]), "clash_mm": round(best[1], 1), "head_mm": round(head * 2, 2)}


def scale_of(doc: Document, store: GeometryStore) -> float:
    return planner.scale_of(doc, store)
