"""Dónde está una pieza en cada momento de su paso. frontend/src/plugins/steps/path.ts hace el mismo cálculo (parity.json).

- `Step.path` son desplazamientos respecto a `home`: posición en mm sumada en el mundo y giro alrededor del centro de masa.
- La fase va de 0 (inicio) a 1 (colocada). Los tramos se recorren según su longitud.
- Al atornillar hay una aproximación rápida y después el roscado, lento y con giro: ocupa el tramo final, de la longitud
  de la pieza a lo largo del recorrido. Gira como una rosca a derechas: avanza en el sentido en que avanza el giro.
"""

from __future__ import annotations

import math

import numpy as np

from ...core.models import Document, Pose, Step
from ..motion.kinematics import about, pose_matrix, rotvec
from ..motion.shapes import rot

APPROACH = 0.4  # parte de la fase que dura la aproximación en un atornillado
ONE_BY_ONE = {"screw", "press", "snap"}  # estas acciones se hacen pieza a pieza; las demás, todas a la vez


def waypoints(step: Step) -> list[Pose]:
    pts = list(step.path)
    if pts and (math.hypot(*pts[-1].position) > 1e-9 or abs(pts[-1].quat[3]) < 1 - 1e-12):
        pts.append(Pose())
    return pts or [Pose()]


def _lengths(pts: list[Pose]) -> list[float]:
    """Longitud de cada tramo en mm; un giro puro cuenta 1 mm por cada 3 grados."""
    out = []
    for a, b in zip(pts, pts[1:], strict=False):
        angle = 2 * math.degrees(math.acos(min(1.0, abs(sum(x * y for x, y in zip(a.quat, b.quat, strict=True))))))
        out.append(max(math.dist(a.position, b.position), angle / 3))
    return out


def length(step: Step) -> float:
    return sum(_lengths(waypoints(step)))


def _along(pts: list[Pose], s: float) -> tuple[np.ndarray, np.ndarray]:
    for a, b, n in zip(pts, pts[1:], _lengths(pts), strict=False):
        if s <= n and n > 0:
            k = s / n
            ra, rb = rot(a.quat), rot(b.quat)
            v = rotvec(rb @ ra.T)
            angle = float(np.linalg.norm(v))
            r = (about(v / angle, angle * k) if angle > 1e-9 else np.eye(3)) @ ra
            return np.array(a.position) + (np.array(b.position) - np.array(a.position)) * k, r
        s -= n
    return np.array(pts[-1].position, float), rot(pts[-1].quat)


def _heading(pts: list[Pose]) -> np.ndarray:
    """Dirección del último tramo con avance."""
    for a, b in reversed(list(zip(pts, pts[1:], strict=False))):
        d = np.array(b.position) - np.array(a.position)
        if (n := float(np.linalg.norm(d))) > 1e-9:
            return d / n
    return np.zeros(3)


def pose_at(doc: Document, step: Step, pid: str, phase: float) -> tuple[np.ndarray, np.ndarray]:
    """Giro (3x3) y posición (mm) de una pieza del paso."""
    part = doc.parts[pid]
    g = doc.geometries[part.geometry]
    home = pose_matrix(part.home)
    pts, total = waypoints(step), length(step)
    phase, turn = min(max(phase, 0.0), 1.0), np.eye(3)
    s = phase * total
    if step.turns and step.axis:
        d, axis = _heading(pts), np.array(step.axis, float)
        r = home[:3, :3]
        half = (np.array(g.bbox_max) - np.array(g.bbox_min)) / 2
        size = float(2 * np.abs(d @ r) @ half) if d.any() else 0.0
        thread = min(size, total * 0.6)
        if thread > 0:
            s = phase / APPROACH * (total - thread) if phase < APPROACH else total - thread * (1 - phase) / (1 - APPROACH)
        done = max(0.0, (phase - APPROACH) / (1 - APPROACH)) if thread > 0 else phase
        axis = axis * (-1.0 if axis @ d < -1e-9 else 1.0)
        turn = about(axis, -2 * math.pi * step.turns * (1 - done))
    move, r = _along(pts, s)
    r = r @ turn
    center = home[:3, :3] @ np.array(g.center_of_mass) + home[:3, 3]
    return r @ home[:3, :3], r @ (home[:3, 3] - center) + center + move


def windows(step: Step) -> list[tuple[str, float, float]]:
    """Qué parte de la fase del paso ocupa cada pieza."""
    n = len(step.parts)
    if step.action in ONE_BY_ONE and n > 1:
        return [(p, i / n, (i + 1) / n) for i, p in enumerate(step.parts)]
    return [(p, 0.0, 1.0) for p in step.parts]
