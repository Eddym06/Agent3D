"""Dónde trabaja la herramienta en un paso: el punto del tornillo, el eje y por qué lado cabe la mano."""

from __future__ import annotations

import math
import re
from typing import Any

import numpy as np

from ...core.geometry import GeometryStore
from ...core.models import Document, Step
from ..assembly.bounds import rotate
from ..hands import plan as planner
from ..steps.propose import is_fastener
from ..steps.status import before
from .store import TOOLS

KEYS = ("hex_key", "torx_key")
NUT = re.compile(r"\b(tuerca|nut)s?\b", re.IGNORECASE)
METRIC = re.compile(r"\bM(\d+(?:[.,]\d+)?)", re.IGNORECASE)
FIST = 46.0  # Radio que ocupa un puño alrededor del mango, mm


def _placed(doc: Document, store: GeometryStore, step: Step, *skip: str) -> planner.Body | None:
    ids = [p for p in dict.fromkeys([*before(doc, step), *step.parts]) if p in doc.parts and p not in skip]
    return planner.Body(np.concatenate([planner.body(doc, store, p, 1).triangles for p in ids]), 9000) if ids else None


def target(doc: Document, store: GeometryStore, step: Step, pid: str, tool: str, eye: np.ndarray, scale: float, way: np.ndarray | None = None) -> dict[str, Any]:
    """Punto donde apoya la punta, eje hacia fuera (`axis`) y lado de la mano (`side`), en mm del mundo y con la pieza en su sitio.
    `way` es hacia dónde se mira la pieza, si no es por donde entra."""
    spec, own, d = TOOLS[tool], planner.body(doc, store, pid), planner.heading(step) if way is None else way
    part = doc.parts[pid]
    center = rotate(part.home.quat, np.array(doc.geometries[part.geometry].center_of_mass, float)) + np.array(part.home.position)
    points = own.samples[0]
    along = (points - center) @ d
    top, length = float(along.min()), float(np.ptp(along))
    point = center + d * top
    near = points[along <= top + max(length * 0.12, 0.5)]
    radial = near - center - np.outer((near - center) @ d, d)
    head = float(np.linalg.norm(radial, axis=1).max())  # Radio de la cabeza
    if spec["group"] in ("drive", "power") or tool in KEYS:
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


def hold(doc: Document, store: GeometryStore, step: Step, pid: str, eye: np.ndarray, scale: float) -> dict[str, Any] | None:
    """Con qué se sujeta lo que hay al otro lado mientras se aprieta `pid`: una llave en la tuerca o, si lo que gira es la tuerca, la llave de su tornillo.
    None si no hay nada, si la tuerca va encajada en su hueco (no gira) o si no se llega."""
    if not step.turns or not is_fastener(doc.parts[pid].name):
        return None
    d, own, turning_nut = planner.heading(step), planner.body(doc, store, pid), NUT.search(doc.parts[pid].name) is not None
    center = lambda q: rotate(doc.parts[q].home.quat, np.array(doc.geometries[doc.parts[q].geometry].center_of_mass, float)) + np.array(doc.parts[q].home.position)  # noqa: E731
    mine, along = center(pid), own.samples[0] @ d
    for q in [*before(doc, step), *step.parts[: step.parts.index(pid)]]:
        if q == pid or q not in doc.parts or not is_fastener(doc.parts[q].name) or (NUT.search(doc.parts[q].name) is not None) == turning_nut:
            continue
        gap = center(q) - mine
        if np.linalg.norm(gap - d * (gap @ d)) > 0.8:
            continue
        other = planner.body(doc, store, q).samples[0]
        reach = other @ d
        if reach.min() > along.max() + 1 or reach.max() < along.min() - 1:  # Uno no llega al otro
            continue
        size = METRIC.search(doc.parts[q].name)
        around = _placed(doc, store, step, q, pid)
        if turning_nut:
            tool = "torx_key" if "torx" in doc.parts[q].name.lower() else "hex_key"
        else:
            tool = "combination_wrench"
            if around and _captive(other, center(q), d, around):
                return None
        end = center(q) + d * (float(reach.max()) - float(center(q) @ d) + 0.5)
        if around and (wall := around.hit(end, d)) is not None and (wall[0] - end) @ d < 12:
            return None  # Hay algo justo detrás: no cabe ninguna llave
        got = target(doc, store, step, q, tool, eye, scale, way=-d)
        return {**got, "part": q, "tool": tool, "metric": size[1].replace(",", ".") if size else None}
    return None


def _captive(points: np.ndarray, center: np.ndarray, d: np.ndarray, around: planner.Body) -> bool:
    """¿Tiene pared pegada a los lados? Entonces la sujeta la pieza y la llave no entra."""
    radial = points - center - np.outer((points - center) @ d, d)
    r = float(np.linalg.norm(radial, axis=1).max())
    e1 = np.cross(d, (1.0, 0, 0) if abs(d[0]) < 0.9 else (0, 1.0, 0))
    e1 /= np.linalg.norm(e1)
    e2 = np.cross(d, e1)
    walls = 0
    for k in range(12):
        ray = e1 * math.cos(k * math.pi / 6) + e2 * math.sin(k * math.pi / 6)
        hit = around.hit(center, ray)
        walls += hit is not None and float((hit[0] - center) @ ray) < r + 2.5
    return walls >= 4


def scale_of(doc: Document, store: GeometryStore) -> float:
    return planner.scale_of(doc, store)
