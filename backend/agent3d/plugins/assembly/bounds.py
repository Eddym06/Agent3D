"""Medidas de piezas en el mundo, a partir de la malla (error máximo: la tolerancia de mallado)."""

from __future__ import annotations

from collections.abc import Iterable

import numpy as np

from ...core.geometry import GeometryStore
from ...core.models import Part, Pose, Vec3


def rotate(quat: Iterable[float], v: np.ndarray) -> np.ndarray:
    q = np.asarray(tuple(quat), float)
    u, w = q[:3], q[3]
    return v + 2 * np.cross(u, np.cross(u, v) + w * v)


def world_bounds(store: GeometryStore, parts: Iterable[Part], *, home: bool = False) -> tuple[Vec3, Vec3]:
    """Caja alineada con los ejes que contiene las piezas."""
    low, high = np.full(3, np.inf), np.full(3, -np.inf)
    for part in parts:
        pose: Pose = part.home if home else part.pose
        p = rotate(pose.quat, store.mesh(part.geometry).positions.astype(float)) + np.array(pose.position)
        low, high = np.minimum(low, p.min(axis=0)), np.maximum(high, p.max(axis=0))
    if not np.isfinite(low).all():
        low = high = np.zeros(3)
    return tuple(map(float, low)), tuple(map(float, high))  # type: ignore[return-value]


def moved(pose: Pose, offset: np.ndarray) -> Pose:
    return Pose(position=tuple((np.array(pose.position) + offset).tolist()), quat=pose.quat)
