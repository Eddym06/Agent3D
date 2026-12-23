"""Objetos de la escena y agarre de las manos: formas sencillas generadas por código."""

from __future__ import annotations

import math
from functools import lru_cache
from typing import Any

import numpy as np
import trimesh

from ..hands.plan import OPEN, Body, _lanes
from .schema import SIZES, Prop


def euler(deg: tuple[float, float, float]) -> np.ndarray:
    x, y, z = (math.radians(v) for v in deg)
    rx = np.array([[1, 0, 0], [0, math.cos(x), -math.sin(x)], [0, math.sin(x), math.cos(x)]])
    ry = np.array([[math.cos(y), 0, math.sin(y)], [0, 1, 0], [-math.sin(y), 0, math.cos(y)]])
    rz = np.array([[math.cos(z), -math.sin(z), 0], [math.sin(z), math.cos(z), 0], [0, 0, 1]])
    return rz @ ry @ rx


def size_of(p: Prop) -> np.ndarray:
    s = np.maximum(np.array(p.size or SIZES[p.shape], float), 0.05)
    if p.shape == "person":
        s = np.array(SIZES["person"]) * (s[2] / SIZES["person"][2])
    elif p.shape == "cylinder":
        s[1] = s[0]
    elif p.shape == "sphere":
        s[1] = s[2] = s[0]
    elif p.shape == "bar":
        s[2] = s[1]
    return s


def base_matrix(p: Prop) -> np.ndarray:
    m = np.eye(4)
    m[:3, :3], m[:3, 3] = euler(p.rotation), p.position
    return m


@lru_cache(maxsize=64)
def _local(shape: str, size: tuple[float, float, float]) -> np.ndarray:
    """Triángulos en sus ejes, con la base centrada en el origen."""
    x, y, z = size
    if shape == "cylinder":
        mesh = trimesh.creation.cylinder(x / 2, z, sections=48)
    elif shape == "sphere":
        mesh = trimesh.creation.icosphere(subdivisions=3, radius=x / 2)
    elif shape == "bar":
        mesh = trimesh.creation.cylinder(y / 2, x, sections=32)
        mesh.apply_transform(trimesh.transformations.rotation_matrix(math.pi / 2, (0, 1, 0)))
    else:
        mesh = trimesh.creation.box((x, y, z))
    return np.asarray(mesh.triangles, float) + (0, 0, z / 2)


def triangles(p: Prop, m: np.ndarray) -> np.ndarray:
    return _local(p.shape, tuple(size_of(p).tolist())) @ m[:3, :3].T + m[:3, 3]


def depth_inside(shape: str, size: np.ndarray, points: np.ndarray) -> float:
    """Cuánto se mete el punto más hondo dentro del objeto, mm. Puntos en los ejes del objeto; 0 si ninguno entra."""
    if shape == "person":
        return 0.0
    q = points - (0, 0, size[2] / 2)
    if shape == "sphere":
        d = size[0] / 2 - np.linalg.norm(q, axis=1)
    elif shape == "cylinder":
        d = np.minimum(size[0] / 2 - np.hypot(q[:, 0], q[:, 1]), size[2] / 2 - np.abs(q[:, 2]))
    elif shape == "bar":
        d = np.minimum(size[1] / 2 - np.hypot(q[:, 1], q[:, 2]), size[0] / 2 - np.abs(q[:, 0]))
    else:
        d = (size / 2 - np.abs(q)).min(axis=1)
    return max(float(d.max()), 0.0) if len(d) else 0.0


# --- Manos --------------------------------------------------------------------------------------


def unit(v: Any) -> np.ndarray:
    v = np.array(v, float)
    return v / max(float(np.linalg.norm(v)), 1e-12)


def grasp(tri: np.ndarray, gesture: str, approach: np.ndarray, across: np.ndarray | None) -> tuple[dict[str, Any] | None, float]:
    """Por dónde coge la mano una forma dada como triángulos del mundo. Devuelve el agarre (mismo formato que hands.plan) y la abertura, mm.

    La mano se dibuja siempre a su tamaño real: en una escena sirve también para dar escala.
    """
    body, a = Body(tri, 1500), unit(approach)
    points = body.samples[0]
    along = points @ a
    top, length = float(along.min()), float(np.ptp(along))
    if gesture == "press":
        center = (points.max(axis=0) + points.min(axis=0)) / 2
        hit = body.hit(center - a * (length + 100), a)
        if hit is None:
            return None, 0.0
        c = unit(np.cross(a, np.eye(3)[int(np.argmin(np.abs(a)))]))
        return _out("press", hit[0], a, c, [("index", *hit)]), 0.0
    depth = min(14.0, length * 0.5)
    layer = points[np.abs(along - top - depth) <= max(5.0, length * 0.05)]
    if len(layer) < 8:
        layer = points
    if across is None:
        e1 = unit(np.cross(a, np.eye(3)[int(np.argmin(np.abs(a)))]))
        e2 = np.cross(a, e1)
        turns = [e1 * math.cos(k * math.pi / 12) + e2 * math.sin(k * math.pi / 12) for k in range(24)]
        # Lo más estrecho primero; a igualdad, los dedos por encima del pulgar.
        ways = sorted(turns, key=lambda d: (round(float(np.ptp(layer @ d)), 1), -round(float(d[2]), 3)))
    else:
        ways = [unit(np.array(across, float) - a * (np.array(across, float) @ a))]
    width = float(np.ptp(layer @ ways[0]))
    for c in ways:
        if contacts := _touch(body, layer, gesture, a, c, top + depth):
            lo, hi = float((layer @ c).min()), float((layer @ c).max())
            return _out("pinch" if len(contacts[1]) == 2 else gesture, contacts[0], a, c, contacts[1]), hi - lo
    return None, width


def _touch(body: Body, layer: np.ndarray, gesture: str, a: np.ndarray, c: np.ndarray, at: float) -> tuple[np.ndarray, list[tuple[str, np.ndarray, np.ndarray]]] | None:
    """Centro del agarre y qué toca cada dedo cerrando en la dirección `c`, o None si el pulgar no tiene nada enfrente."""
    u = np.cross(c, a)
    lo, hi = float((layer @ c).min()), float((layer @ c).max())
    g = a * at + u * float((layer @ u).max() + (layer @ u).min()) / 2 + c * (lo + hi) / 2
    far, half = (hi - lo) + 60, (hi - lo) / 2
    loose = max(half * 0.35, 1.5)  # Un dedo que cae en un agujero no está sujetando.
    lanes = {"index": 0.0} if gesture == "pinch" else _lanes(float(np.ptp(layer @ u)) / 2, 1.0)
    thumb = body.hit(g - c * far, c)
    if thumb is None or abs(float((thumb[0] - g) @ c) + half) > loose:
        return None
    fingers = [(d, *hit) for d, x in lanes.items() if (hit := body.hit(g + u * x + c * far, -c)) and abs(float((hit[0] - g) @ c) - half) < loose]
    return (g, [("thumb", *thumb), *fingers]) if fingers else None


def _out(style: str, g: np.ndarray, a: np.ndarray, c: np.ndarray, contacts: list[tuple[str, np.ndarray, np.ndarray]]) -> dict[str, Any]:
    r = lambda v: [round(float(x), 3) for x in v]  # noqa: E731
    return {"side": "right", "style": style, "point": r(g), "approach": r(a), "close": r(c), "scale": 1.0,
            "contacts": [{"digit": d, "point": r(p), "normal": r(n)} for d, p, n in contacts]}


__all__ = ["OPEN", "base_matrix", "depth_inside", "euler", "grasp", "size_of", "triangles", "unit"]
