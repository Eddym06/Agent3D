"""Cuánto se aparta cada pieza en la vista explosionada. Mismo cálculo que frontend/src/plugins/viewer/explode.ts; parity.json comprueba que dan lo mismo.

Sirve para encuadrar lo que se ve de verdad: un conjunto largo despiezado ocupa varias veces lo que mide armado.
"""

from __future__ import annotations

from collections.abc import Iterable
from typing import TYPE_CHECKING

import numpy as np

from .bounds import rotate

if TYPE_CHECKING:
    from ...core.models import Document, Part

Box = tuple[np.ndarray, np.ndarray]


def _corners(low: Iterable[float], high: Iterable[float]) -> np.ndarray:
    a, b = np.array([tuple(low), tuple(high)], float)
    return np.array([[(b if i >> k & 1 else a)[k] for k in range(3)] for i in range(8)])


def _home_box(doc: Document, part: Part) -> Box:
    g = doc.geometries[part.geometry]
    p = rotate(part.home.quat, _corners(g.bbox_min, g.bbox_max)) + np.array(part.home.position)
    return p.min(axis=0), p.max(axis=0)


def _span(box: Box, d: np.ndarray) -> tuple[float, float]:
    c = (box[0] + box[1]) / 2
    r = float(np.abs(d) @ (box[1] - c))
    return float(c @ d) - r, float(c @ d) + r


def _unit(v: Iterable[float]) -> np.ndarray | None:
    a = np.array(tuple(v), float)
    n = float(np.linalg.norm(a))
    return a / n if n > 1e-6 else None


def _across(d: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    a = _unit(np.cross(d, (0, 0, 1) if abs(d[2]) < 0.9 else (1, 0, 0)))
    assert a is not None
    return a, np.cross(d, a)


def offsets(doc: Document) -> dict[str, tuple[np.ndarray, float]]:
    """Por pieza, hacia dónde y cuánto se aparta (mm) y su turno: 0 = sale la primera; 1 = la última."""
    ids = list(doc.parts)
    if len(ids) < 2:
        return {}
    boxes = {i: _home_box(doc, doc.parts[i]) for i in ids}
    size = float(np.linalg.norm(np.max([b[1] for b in boxes.values()], axis=0) - np.min([b[0] for b in boxes.values()], axis=0)))
    if not doc.steps and not doc.joints:
        return _radial(doc, boxes, size)
    joints = list(doc.joints.values())
    carrier: dict[str, str] = {}
    for j in joints:
        if j.parent:
            carrier.setdefault(j.child, j.parent)
    order: dict[str, None] = {}
    direction: dict[str, np.ndarray] = {}
    for step in doc.steps:
        d = _unit(step.path[0].position) if step.path else None
        for i in step.parts:
            if i not in doc.parts or i in order:
                continue
            order[i] = None
            if d is not None:
                direction[i] = d

    def depth(i: str) -> int:
        seen: set[str] = set()
        while (up := carrier.get(i)) and i not in seen:
            seen.add(i)
            i = up
        return len(seen)

    loose = [i for i in ids if i not in order]
    order |= dict.fromkeys(sorted(loose, key=lambda i: (depth(i), -float(np.prod(boxes[i][1] - boxes[i][0])))))
    out: dict[str, tuple[np.ndarray, float]] = {}
    placed: dict[str, Box] = {}
    gap, total = size * 0.045, max(len(order) - 1, 1)

    def guess(i: str, up: str | None) -> np.ndarray:
        host = boxes[up if up in boxes else next(iter(placed))]
        anchor = (host[0] + host[1]) / 2
        away = (boxes[i][0] + boxes[i][1]) / 2 - anchor
        mine = [j for j in joints if j.child == i]
        joint = next((j for j in mine if j.type not in ("fixed", "ball")), None) or next((j for j in mine if j.type == "ball"), None)
        if joint:
            axis = np.array(joint.axis, float)
            return -axis if away @ axis < 0 else axis
        rel = away / np.maximum(host[1] - anchor, 1e-6)
        k = 2
        for n in range(3):
            if abs(rel[n]) > abs(rel[k]) + 1e-3:
                k = n
        return np.eye(3)[k] * (-1 if rel[k] < 0 else 1)

    for n, i in enumerate(order):
        box, up = boxes[i], carrier.get(i)
        base = out[up][0] if up in out else np.zeros(3)
        d = direction.get(i)
        if d is None and placed:
            d = guess(i, up)
        offset = base
        if d is not None and placed:
            sides = _across(d)
            moved = box[0] + base, box[1] + base
            mine = [_span(moved, s) for s in sides]
            start = _span(moved, d)[0]
            clear = start + gap * 0.6
            for other in placed.values():
                theirs = [_span(other, s) for s in sides]
                if all(m[0] < o[1] - size * 1e-3 and m[1] > o[0] + size * 1e-3 for m, o in zip(mine, theirs, strict=True)):
                    clear = max(clear, _span(other, d)[1] + gap)
            offset = base + d * (clear - start)
        out[i] = offset, 1 - n / total
        placed[i] = box[0] + offset, box[1] + offset
    return out


def _radial(doc: Document, boxes: dict[str, Box], size: float) -> dict[str, tuple[np.ndarray, float]]:
    """Sin información de montaje: los grupos se separan del centro y, dentro de cada uno, sus piezas."""
    def middle(ids: Iterable[str]) -> np.ndarray:
        own = [boxes[i] for i in ids]
        return (np.min([b[0] for b in own], axis=0) + np.max([b[1] for b in own], axis=0)) / 2

    center = middle(boxes)
    groups: dict[str, list[str]] = {}
    for i in boxes:
        g = doc.parts[i].parent
        while g and g in doc.groups and doc.groups[g].parent:
            g = doc.groups[g].parent
        groups.setdefault(g or i, []).append(i)
    out, stacked = {}, 0
    reach = {i: float(np.linalg.norm(middle([i]) - center)) for i in boxes}
    far = max(reach.values())
    for members in groups.values():
        heart = middle(members)
        push = heart - center
        if np.linalg.norm(push) <= size * 0.02:  # Concéntricos: se apilan en vertical
            push = np.array((0, 0, size * 0.12 * stacked))
            stacked += 1
        for i in members:
            inner = middle([i]) - heart if len(members) > 1 else np.zeros(3)
            out[i] = push * 0.85 + inner * 0.75, 1 - reach[i] / far if far else 0.0
    return out


def stagger(value: float, turn: float, overlap: float = 0.55) -> float:
    """Avance de una pieza para un valor global de explosión: primero sale lo de fuera."""
    x = min(max((value - turn * overlap) / (1 - overlap), 0), 1)
    return x * x * (3 - 2 * x)


def seen_box(doc: Document, parts: Iterable[Part], value: float) -> Box:
    """Lo que ocupan unas piezas tal como se ven, con la vista explosionada puesta en `value` (0 a 1)."""
    apart = offsets(doc) if value > 0 else {}
    points = []
    for part in parts:
        g = doc.geometries[part.geometry]
        p = rotate(part.pose.quat, _corners(g.bbox_min, g.bbox_max)) + np.array(part.pose.position)
        if part.id in apart:
            move, turn = apart[part.id]
            p = p + move * stagger(value, turn)
        points.append(p)
    every = np.vstack(points)
    return every.min(axis=0), every.max(axis=0)


def fit_distance(box: Box, direction: np.ndarray, fov: float, aspect: float = 1.0, fill: float = 0.86) -> float:
    """A qué distancia del centro se ve entera una caja, mirando desde `direction`. Como `fitBox` de la interfaz: más justo que con una esfera."""
    low, high = box
    half = np.maximum((high - low) / 2, 0.05)
    back = direction / np.linalg.norm(direction)
    right = np.cross((0, 0, 1), back)
    right = right / n if (n := float(np.linalg.norm(right))) > 1e-5 else np.array((1.0, 0, 0))
    up, tan, v = np.cross(back, right), float(np.tan(np.radians(fov) / 2)), _corners(-half, half)
    return float((np.maximum(np.abs(v @ right) / (tan * aspect), np.abs(v @ up) / tan) / fill + v @ back).max())
