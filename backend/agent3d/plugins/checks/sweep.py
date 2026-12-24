"""Choques en todo el recorrido de las juntas, con la geometría real y el resto del mecanismo acompañando."""

from __future__ import annotations

import itertools
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import numpy as np

from ...core.errors import A3DError
from ...core.geometry import GeometryStore
from ...core.models import Document, Joint
from ..motion.kinematics import DOFS, Mechanism, limits_of, pose_matrix
from ..motion.shapes import overlap, solid, touching

PLACES = 17  # posiciones por junta


@dataclass
class Clash:
    joint: str
    a: str
    b: str
    value: float  # primer valor de la junta en que ocurre, alejándose de donde está ahora
    depth: float
    point: list[float]
    unit: str = "mm"


def _boxes(doc: Document, store: GeometryStore, ids: list[str], pose: dict[str, np.ndarray]) -> dict[str, tuple[np.ndarray, np.ndarray]]:
    out = {}
    for p in ids:
        v = solid(store, doc.parts[p].geometry).hull @ pose[p][:3, :3].T + pose[p][:3, 3]
        out[p] = v.min(axis=0), v.max(axis=0)
    return out


def sweep(doc: Document, store: GeometryStore, joint: Joint, only: set[str] | None, tolerance: float,
          tick: Callable[[float], None], ranges: dict[str, tuple[float, float]] | None = None) -> tuple[list[Clash], list[str]]:
    """Mueve `joint` de tope a tope y busca parejas que se meten más de `tolerance` mm de lo que ya se metían al empezar."""
    lim = limits_of(joint)[0]
    if lim is None:
        lower, upper = (-180.0, 180.0) if DOFS[joint.type][0] == "r" else (0.0, 0.0)
        if lower == upper:
            raise A3DError("joint_no_limits", f"«{joint.name}» no tiene límites: no se sabe hasta dónde comprobar.", hint="Ponle límites con joints.update.")
    else:
        lower, upper = lim.lower, lim.upper
    mech = Mechanism.build(doc, prefer=joint.id)
    ids = [p for p in doc.parts if solid(store, doc.parts[p].geometry).closed]
    home = {p: pose_matrix(doc.parts[p].home) for p in ids}
    start = {p: pose_matrix(doc.parts[p].pose) for p in ids}
    notes: list[str] = []
    first = mech.values(joint)

    def poses(value: float) -> dict[str, np.ndarray] | None:
        try:
            moved, _ = mech.solve(joint, [value, *first[1:]])
        except A3DError:
            return None
        return {p: moved[mech.body_of[p]] @ home[p] if mech.body_of[p] in moved else start[p] for p in ids}

    pairs = [(a, b) for a, b in itertools.combinations(ids, 2) if mech.body_of[a] != mech.body_of[b] and (only is None or a in only or b in only)]

    def depth(a: str, b: str, pose: dict[str, np.ndarray]) -> tuple[float, Any]:
        pa, pb = ((doc.parts[x].geometry, pose[x][:3, :3], pose[x][:3, 3]) for x in (a, b))
        found = overlap(store, pa, pb) if touching(store, pa, pb) else None
        # Una pieza metida entera en otra no cruza superficies, pero sus centros sí lo delatarían en el paso anterior.
        return (found[1], found[2]) if found else (0.0, None)

    now = first[0]
    if mech.cuts and mech.in_loop(joint):  # En un lazo manda el mecanismo: se recorre hasta donde llega, no hasta donde se pide.
        ends = []
        for end in (lower, upper):
            try:
                mech.solve(joint, [end, *first[1:]])
                ends.append(end)
            except A3DError as exc:
                ends.append(float((exc.details or {}).get("reached", now)))
        if lim and (ends[0] > lower or ends[1] < upper):
            notes.append(f"«{joint.name}» solo llega de {ends[0]:.3g} a {ends[1]:.3g}: no alcanza los límites que tiene puestos.")
        lower, upper = ends
    if ranges is not None:
        ranges[joint.id] = (round(lower, 2), round(upper, 2))
    base: dict[tuple[str, str], float] = {}
    hits: dict[tuple[str, str], Clash] = {}
    places = sorted({*np.linspace(lower, upper, PLACES).tolist(), min(max(now, lower), upper)}, key=lambda v: abs(v - now))
    previous: dict[int, float] = {1: now, -1: now}
    blocked: set[int] = set()
    for n, value in enumerate(places):
        tick(n / len(places))
        side = 1 if value >= now else -1
        if side in blocked:
            continue
        pose = poses(value)
        if pose is None:
            notes.append(f"El mecanismo no llega a {value:.3g} en «{joint.name}»; de ahí en adelante no se comprobó.")
            blocked.add(side)
            continue
        box = _boxes(doc, store, ids, pose)
        shift = {p: pose[p] @ np.linalg.inv(start[p]) for p in ids}
        for a, b in pairs:
            if (a, b) in hits or np.allclose(shift[a], shift[b], atol=1e-7) or not ((box[a][0] <= box[b][1]).all() and (box[b][0] <= box[a][1]).all()):
                continue
            if (a, b) not in base:
                base[a, b] = depth(a, b, start)[0]
            deep, point = depth(a, b, pose)
            if deep <= base[a, b] + tolerance:
                continue
            # Se acota dónde empieza entre esta posición y la anterior.
            good, bad = previous[side], value
            for _ in range(7):
                middle = (good + bad) / 2
                mid = poses(middle)
                d, at = depth(a, b, mid) if mid else (0.0, None)
                if d > base[a, b] + tolerance:
                    bad, deep, point = middle, d, at
                else:
                    good = middle
            hits[a, b] = Clash(joint.id, a, b, round(bad, 3), round(deep, 3), [round(float(v), 3) for v in point],
                                "deg" if DOFS[joint.type][0] == "r" else "mm")
        previous[side] = value
    return sorted(hits.values(), key=lambda c: abs(c.value - now)), notes


def walk(doc: Document, store: GeometryStore, joints: list[str] | None, only: set[str] | None, tolerance: float,
         tick: Callable[[float], None], ranges: dict[str, tuple[float, float]] | None = None) -> tuple[list[Clash], list[str], list[Joint]]:
    """Recorre esas juntas, o todas las que tienen recorrido, una a una: (choques, lo que no se pudo mirar, juntas recorridas)."""
    mech = Mechanism.build(doc)
    able = [j for j in doc.joints.values() if j.type not in ("fixed", "ball") and not any(k.id == j.id for k in mech.locked)]
    chosen = [doc.joints[j] for j in joints] if joints is not None else [j for j in able if limits_of(j)[0] or DOFS[j.type][0] == "r"]
    clashes: list[Clash] = []
    notes: list[str] = []
    for n, j in enumerate(chosen):
        hits, said = sweep(doc, store, j, only, tolerance, lambda f, n=n: tick((n + f) / len(chosen)), ranges)
        clashes += hits
        notes += said
    skipped = [j.name for j in able if joints is None and j not in chosen]
    if skipped:
        notes.append(f"Sin recorrer, porque no tienen límites: {', '.join(skipped[:4])}.")
    return clashes, notes, chosen
