"""Dónde puede quedar atrapado un dedo: huecos entre piezas que se abren y se cierran al mover cada junta."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

import fcl
import numpy as np

from ...core.errors import A3DError
from ...core.geometry import GeometryStore
from ...core.models import Document, Joint
from ..motion.kinematics import DOFS, Mechanism, limits_of, pose_matrix
from ..motion.shapes import solid

FINGER_IN = 6.0  # mm: por aquí ya cabe la punta de un dedo
FINGER_SAFE = 25.0  # mm: hueco mínimo habitual para no aplastar un dedo (ISO 13854)
SAMPLES = 13
NEAR = 60.0  # mm: parejas más separadas que esto en todo el recorrido no interesan
MAX_PAIRS = 400


@dataclass
class Pinch:
    a: str
    b: str
    opens: float
    closes: float
    at: float  # valor de la junta donde más se cierra
    point: list[float]


def span(j: Joint, now: float) -> tuple[float, float, bool]:
    """Recorrido que se mira y si es el declarado o uno supuesto."""
    lim = limits_of(j)[0]
    if lim:
        return lim.lower, lim.upper, True
    return (now, now + 360, False) if DOFS[j.type][0] == "r" else (now - 30, now + 30, False)


def _gap(a: fcl.CollisionObject, b: fcl.CollisionObject) -> tuple[float, np.ndarray]:
    if fcl.collide(a, b, fcl.CollisionRequest(), fcl.CollisionResult()):
        return 0.0, np.array(b.getTranslation())
    near = fcl.DistanceResult()
    d = fcl.distance(a, b, fcl.DistanceRequest(enable_nearest_points=True), near)
    return max(float(d), 0.0), (np.array(near.nearest_points[0]) + np.array(near.nearest_points[1])) / 2


def pinches(doc: Document, store: GeometryStore, joint: Joint, check: Callable[[], None]) -> tuple[list[Pinch], bool]:
    """Parejas que al mover la junta pasan de dejar entrar un dedo a cerrarse sobre él. El segundo valor dice si se miró todo."""
    mech = Mechanism.build(doc, prefer=joint.id)
    if any(k.id == joint.id for k in mech.locked):
        return [], True
    now = mech.values(joint)
    low, high, _ = span(joint, now[0])
    frames: list[tuple[float, dict[str, np.ndarray]]] = []
    complete = True
    for value in np.linspace(low, high, SAMPLES):
        check()
        try:
            t, _ = mech.solve(joint, [float(value), *now[1:]])
        except A3DError:
            complete = False  # El mecanismo no llega hasta ahí.
            continue
        frames.append((float(value), {p: t[b] @ pose_matrix(doc.parts[p].home) for b in t for p in mech.bodies[b]}))
    if len(frames) < 2:
        return [], False
    moving = {p for p in frames[0][1] if any(np.abs(f[1][p] - frames[0][1][p]).max() > 1e-6 for f in frames)}
    still = {p.id: pose_matrix(p.pose) for p in doc.parts.values() if p.id not in frames[0][1]}
    place = [{**still, **f[1]} for f in frames]
    solids = {p.id: solid(store, p.geometry, "draft") for p in doc.parts.values() if p.visible}

    def box(p: str, m: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        s = solids[p]
        center, half = m[:3, :3] @ ((s.lo + s.hi) / 2) + m[:3, 3], np.abs(m[:3, :3]) @ ((s.hi - s.lo) / 2)
        return center - half, center + half

    boxes = [{p: box(p, f[p]) for p in solids} for f in place]
    pairs = []
    for a in sorted(moving & set(solids)):
        for b in solids:
            if b == a or (b in moving and b < a) or mech.body_of[a] == mech.body_of[b]:
                continue
            apart = [float(np.linalg.norm(np.maximum(0, np.maximum(f[a][0] - f[b][1], f[b][0] - f[a][1])))) for f in boxes]
            if min(apart) < FINGER_SAFE and min(apart) < NEAR:
                pairs.append((min(apart), a, b))
    pairs.sort()
    complete &= len(pairs) <= MAX_PAIRS
    objects = {p: fcl.CollisionObject(solids[p].bvh, fcl.Transform()) for p in {x for _, a, b in pairs[:MAX_PAIRS] for x in (a, b)}}
    out = []
    for _, a, b in pairs[:MAX_PAIRS]:
        check()
        row = []
        for f in place:
            for p in (a, b):
                objects[p].setTransform(fcl.Transform(f[p][:3, :3], f[p][:3, 3]))
            row.append(_gap(objects[a], objects[b]))
        gaps = [g for g, _ in row]
        k = int(np.argmin(gaps))
        wide = max(gaps)
        if wide >= FINGER_IN and gaps[k] < FINGER_SAFE and wide - gaps[k] >= 3:
            out.append(Pinch(a, b, round(wide, 1), round(gaps[k], 1), round(frames[k][0], 2), row[k][1].tolist()))
    return sorted(out, key=lambda p: p.closes - p.opens), complete
