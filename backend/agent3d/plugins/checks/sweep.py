"""Choques en todo el recorrido de las juntas, con la geometría real y el resto del mecanismo acompañando."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from functools import lru_cache
from typing import Any

import numpy as np

from ...core import remember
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
    # 1. Dónde está cada pieza en cada posición, alejándose de donde está ahora; `back` es la posición buena anterior por ese lado.
    places = sorted({*np.linspace(lower, upper, PLACES).tolist(), min(max(now, lower), upper)}, key=lambda v: abs(v - now))
    previous: dict[int, float] = {1: now, -1: now}
    blocked: set[int] = set()
    values: list[float] = []
    back: list[float] = []
    at_place: list[dict[str, np.ndarray]] = []
    for value in places:
        side = 1 if value >= now else -1
        if side in blocked:
            continue
        pose = poses(value)
        if pose is None:
            notes.append(f"El mecanismo no llega a {value:.3g} en «{joint.name}»; de ahí en adelante no se comprobó.")
            blocked.add(side)
            continue
        values.append(value)
        back.append(previous[side])
        at_place.append(pose)
        previous[side] = value
    tick(0.1)
    if not values or len(ids) < 2:
        return [], notes
    # 2. Qué parejas pueden tocarse en cada una: se han movido una respecto a otra y sus cajas se cruzan. Todas a la vez.
    where = np.array([[pose[p] for p in ids] for pose in at_place])  # (posiciones, piezas, 4, 4)
    low, high = np.empty((2, len(values), len(ids), 3))
    for k, p in enumerate(ids):
        v = solid(store, doc.parts[p].geometry).hull @ where[:, k, :3, :3].swapaxes(1, 2) + where[:, k, None, :3, 3]
        low[:, k], high[:, k] = v.min(axis=1), v.max(axis=1)
    shift = where @ np.linalg.inv(np.array([start[p] for p in ids]))
    body = np.array([mech.body_of[p] for p in ids])
    m, n = np.triu_indices(len(ids), 1)
    keep = body[m] != body[n]
    if only is not None:
        asked = np.array([p in only for p in ids])
        keep &= asked[m] | asked[n]
    m, n = m[keep], n[keep]
    near = ((low[:, m] <= high[:, n]) & (low[:, n] <= high[:, m])).all(axis=2)
    spot, pair = np.nonzero(near)
    moved = (np.abs(shift[spot, m[pair]] - shift[spot, n[pair]]) > 1e-7 + 1e-5 * np.abs(shift[spot, n[pair]])).any(axis=(1, 2))
    spot, pair = spot[moved], pair[moved]
    order = np.argsort(pair, kind="stable")
    spots = np.split(spot[order], np.flatnonzero(np.diff(pair[order])) + 1) if len(pair) else []
    # 3. Cada pareja con sus formas reales, hasta su primer choque.
    found: list[tuple[int, int, Clash]] = []
    halfway = lru_cache(maxsize=64)(poses)
    for done, (k, mine) in enumerate(zip(np.unique(pair).tolist(), spots, strict=True)):
        tick(0.1 + 0.9 * done / len(spots))
        a, b = ids[m[k]], ids[n[k]]

        def first_clash(a: str = a, b: str = b, k: int = k, mine: np.ndarray = mine) -> list[Any]:
            rest = depth(a, b, start)[0]
            return [rest, next((int(x) for x in mine if depth(a, b, at_place[x])[0] > rest + tolerance), None)]

        key = (remember.mark(store, doc.parts[a].geometry), remember.mark(store, doc.parts[b].geometry), start[a], start[b],
               mine, where[mine, m[k]], where[mine, n[k]], float(tolerance))
        rest, at = remember.recall("recorrido", key, first_clash)
        if at is None:
            continue
        deep, point = depth(a, b, at_place[at])
        # Se acota dónde empieza entre esta posición y la anterior.
        good, bad = back[at], values[at]
        for _ in range(7):
            middle = (good + bad) / 2
            mid = halfway(middle)
            d, here = depth(a, b, mid) if mid else (0.0, None)
            if d > rest + tolerance:
                bad, deep, point = middle, d, here
            else:
                good = middle
        found.append((at, k, Clash(joint.id, a, b, round(bad, 3), round(deep, 3), [round(float(v), 3) for v in point], "deg" if DOFS[joint.type][0] == "r" else "mm")))
    hits = [c for _, _, c in sorted(found, key=lambda x: x[:2])]
    return sorted(hits, key=lambda c: abs(c.value - now)), notes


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
