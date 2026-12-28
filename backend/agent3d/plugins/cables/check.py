"""Qué problemas tiene un recorrido: radio, piezas que atraviesa, juntas que lo estiran o lo aflojan y puntos que se quedaron sin pieza."""

from __future__ import annotations

import hashlib
import math
from collections import OrderedDict
from typing import Any

import fcl
import numpy as np
from scipy.spatial import cKDTree

from ...core.errors import A3DError
from ...core.geometry import GeometryStore
from ...core.models import Cable, Document, Joint
from ...core.project import clone_document
from ..motion.kinematics import DOFS, Mechanism, limits_of, pose_matrix
from ..motion.shapes import solid
from . import path

NOTE = ("Curva suave por los puntos marcados: no tiene en cuenta el peso, la rigidez ni la tracción, y no dice si el cable aguanta. "
        "Las piezas que atraviesa se miran en la postura actual.")
MARGIN = 0.5  # mm: menos que esto no se avisa como estirado
STEPS = 12  # posiciones a cada lado de la actual
_cache: OrderedDict[str, dict[str, Any]] = OrderedDict()


def mm(v: float) -> str:
    return (f"{v:.1f}" if v < 100 else f"{v:.0f}").rstrip("0").rstrip(".").replace(".", ",") if v % 1 else f"{v:.0f}"


def _key(doc: Document, cable: Cable) -> str:
    rows = [(p.id, p.name, p.geometry, p.visible, p.pose.position, p.pose.quat, p.home.position, p.home.quat) for p in doc.parts.values()]
    joints = [j.model_dump_json(exclude={"motor", "damping", "friction"}) for j in doc.joints.values()] + [c.model_dump_json() for c in doc.couplings.values()]
    rest = [c.model_dump_json(exclude={"color", "spec", "name"}) for c in doc.cables.values() if c.id != cable.id]
    return hashlib.sha1(repr((cable.model_dump_json(exclude={"color", "spec"}), rows, joints, rest)).encode()).hexdigest()


def check(doc: Document, store: GeometryStore, cable: Cable) -> dict[str, Any]:
    """Informe completo de un cable. Se guarda en memoria mientras nada cambie."""
    key = _key(doc, cable)
    if key not in _cache:
        _cache[key] = _check(doc, store, cable)
        while len(_cache) > 128:
            _cache.popitem(last=False)
    _cache.move_to_end(key)
    return _cache[key]


def facts(doc: Document, cable: Cable) -> dict[str, Any]:
    """Lo que se sabe al instante: longitudes, radio y puntos perdidos."""
    gone = path.lost(doc, cable)
    c = path.of(doc, cable) if not gone else None  # Suelto, medir lo que queda engañaría.
    tight = c.radius() if c else None
    return {"length_mm": round(float(c.lengths().sum()), 2) if c else None, "cut_mm": path.cut_length(doc, cable) if not gone else None,
            "radius_mm": round(tight[0], 2) if tight else None, "lost_points": gone}


def _check(doc: Document, store: GeometryStore, cable: Cable) -> dict[str, Any]:
    out = facts(doc, cable)
    found: list[dict[str, Any]] = []
    if out["lost_points"]:
        n = [i + 1 for i in out["lost_points"]]
        found.append({"kind": "lost", "level": "high", "points": out["lost_points"], "at": None,
                      "message": f"Está suelto: se borró la pieza del punto {n[0]}." if len(n) == 1 else f"Está suelto: se borraron las piezas de los puntos {', '.join(map(str, n))}.",
                      "fix": "Lleva esos puntos a otra pieza o quítalos."})
    c = path.of(doc, cable)
    if c is None or out["lost_points"]:  # Sin un punto, el resto del recorrido ya no es el que era.
        return {**out, "warnings": found, "slack_needed": None, "skipped_joints": []}
    if (tight := c.radius()) and tight[0] < cable.min_bend_radius * 0.995:
        k = c.source[tight[2]] + 1
        found.append({"kind": "bend", "level": "high" if tight[0] < cable.min_bend_radius / 2 else "medium", "value": round(tight[0], 2), "limit": cable.min_bend_radius,
                      "at": _list(tight[1]), "span": [k - 1, k], "message": f"Se dobla a {mm(tight[0])} mm de radio y su mínimo es {mm(cable.min_bend_radius)} mm, entre los puntos {k} y {c.source[tight[2] + 1] + 1}.",
                      "fix": "Separa esos puntos o rodea la esquina con una curva más abierta."})
    found += crossings(doc, store, cable, c) + overlaps(doc, cable, c)
    moving, needed, skipped = _joints(doc, cable)
    found += moving
    order = {"high": 0, "medium": 1, "low": 2}
    return {**out, "warnings": sorted(found, key=lambda w: order[w["level"]]), "slack_needed": needed, "skipped_joints": skipped}


def _list(p: np.ndarray) -> list[float]:
    return [round(float(v), 3) for v in p]


# --- Piezas que atraviesa ------------------------------------------------------------------------


def _inside(p: np.ndarray, v: np.ndarray, f: np.ndarray) -> np.ndarray:
    """¿Qué puntos quedan dentro de una malla cerrada? Se cuentan las caras que cruza una semirrecta oblicua."""
    ray = np.array([0.5377, 0.2811, 0.7949])
    a, e1, e2 = v[f[:, 0]], v[f[:, 1]] - v[f[:, 0]], v[f[:, 2]] - v[f[:, 0]]
    h = np.cross(ray, e2)
    det = (e1 * h).sum(axis=1)
    ok = np.abs(det) > 1e-12
    a, e1, e2, h, inv = a[ok], e1[ok], e2[ok], h[ok], 1 / det[ok]
    out = np.zeros(len(p), bool)
    for i, origin in enumerate(p):
        s = origin - a
        q = np.cross(s, e1)
        x, y = (s * h).sum(axis=1) * inv, q @ ray * inv
        far = (e2 * q).sum(axis=1) * inv
        out[i] = np.count_nonzero((x >= 0) & (y >= 0) & (x + y <= 1) & (far > 0)) % 2 == 1
    return out


NODE = 0.6  # mm entre dos puntas: son la misma, un empalme
FORK = 5.0  # mm que tardan en separarse los cables de un empalme
PLUG = 12.0  # mm: lo más hondo que un cable entra en la pieza donde se conecta


def crossings(doc: Document, store: GeometryStore, cable: Cable, c: path.Curve) -> list[dict[str, Any]]:
    r = cable.diameter / 2
    pts, along = c.sample(max(r / 2, 0.4))
    total = float(along[-1])
    first = max(2 * cable.diameter, 3.0)
    ends = [(cable.points[c.source[0]].anchor.part, along), (cable.points[c.source[-1]].anchor.part, total - along)]
    tolerance = 0.1 * cable.diameter + 0.2  # Un cable se aplasta un poco y la malla no es exacta.
    out = []
    for part in doc.parts.values():
        if not part.visible:
            continue
        s = solid(store, part.geometry)
        m = pose_matrix(part.pose)
        local = (pts - m[:3, 3]) @ m[:3, :3]
        near = ((local >= s.lo - r) & (local <= s.hi + r)).all(axis=1)
        idx = np.nonzero(near)[0]
        if not len(idx):
            continue
        body = fcl.CollisionObject(s.bvh)
        gap = np.array([max(float(fcl.distance(fcl.CollisionObject(fcl.Sphere(1e-6), fcl.Transform(q)), body)), 0.0) for q in local[idx]])
        if s.closed:
            gap = np.where(_inside(local[idx], s.vertices, s.faces), -gap, gap)
        depth = r - gap
        # Los extremos entran en su pieza: ahí es donde se conecta. En cuanto sale, ya no puede volver a entrar.
        for owner, far in ends:
            if owner == part.id:
                out_at = min(far[idx][(depth <= tolerance) & (far[idx] > first)], default=float(far[idx].max()) + 1)
                depth = np.where(far[idx] < max(first, min(out_at, PLUG)), -1.0, depth)
        i = int(np.argmax(depth))
        if depth[i] <= tolerance:
            continue
        bad = idx[depth > tolerance]
        out.append({"kind": "crosses", "level": "high", "part": part.id, "part_name": part.name, "depth_mm": round(float(min(depth[i], cable.diameter)), 2), "at": _list(pts[idx[i]]),
                    "from_mm": round(float(along[bad[0]]), 1), "to_mm": round(float(along[bad[-1]]), 1),
                    "message": f"Atraviesa «{part.name}» a {mm(float(along[idx[i]]))} mm del origen.", "fix": "Añade un punto que la rodee o pásalo por un agujero."})
    return sorted(out, key=lambda w: -w["depth_mm"])


def overlaps(doc: Document, cable: Cable, c: path.Curve) -> list[dict[str, Any]]:
    """Cables que se meten uno dentro de otro. Pueden ir pegados, y unirse donde comparten la punta: ahí hay un empalme."""
    pts, along = c.sample(max(cable.diameter / 4, 0.3))
    out = []
    for other in doc.cables.values():
        line = path.of(doc, other) if other.id != cable.id else None
        if line is None:
            continue
        theirs, _ = line.sample(max(other.diameter / 4, 0.3))
        reach = (cable.diameter + other.diameter) / 2
        if (theirs.min(axis=0) - reach > pts.max(axis=0)).any() or (theirs.max(axis=0) + reach < pts.min(axis=0)).any():
            continue
        gap = cKDTree(theirs).query(pts, distance_upper_bound=reach)[0]
        for mine in (pts[0], pts[-1]):
            for end in (theirs[0], theirs[-1]):
                if np.linalg.norm(mine - end) < NODE:
                    gap = np.where(np.linalg.norm(pts - mine, axis=1) < FORK + 2 * reach, np.inf, gap)
        i = int(np.argmin(gap))
        deep = reach - float(gap[i])
        if deep > 0.12 * reach + 0.05:  # Dos fundas blandas se aplastan un poco al tocarse.
            out.append({"kind": "overlaps", "level": "high", "cable": other.id, "cable_name": other.name, "depth_mm": round(deep, 2), "at": _list(pts[i]),
                        "message": f"Se mete dentro de «{other.name}» a {mm(float(along[i]))} mm del origen.",
                        "fix": "Llévalos lado a lado, o únelos en la misma punta si es un empalme."})
    return sorted(out, key=lambda w: -w["depth_mm"])


# --- Juntas --------------------------------------------------------------------------------------


def _range(j: Joint) -> tuple[float, float] | None:
    lim = limits_of(j)[0]
    if lim:
        return lim.lower, lim.upper
    return (j.value - 180, j.value + 180) if DOFS[j.type][0] == "r" else None


def _joints(doc: Document, cable: Cable) -> tuple[list[dict[str, Any]], float | None, list[dict[str, str]]]:
    home = path.of(doc, cable, "home")
    anchored = {p.anchor.part for p in cable.points if p.anchor.part in doc.parts} | ({None} if any(p.anchor.part is None for p in cable.points) else set())
    if home is None or len(anchored) < 2:
        return [], None, []
    mech = Mechanism.build(doc)
    if len({mech.body_of.get(p, 0) for p in anchored}) < 2:
        return [], 0.0, []  # Todo va con el mismo cuerpo: ninguna junta lo mueve.
    have = {k: v * (1 + cable.slack) for k, v in path.section_lengths(cable, home).items()}
    base = path.section_lengths(cable, home)
    out, skipped, need = [], [], 0.0
    for j in doc.joints.values():
        if j.type == "fixed":
            continue
        span = _range(j)
        if span is None:
            if mech.in_loop(j):
                continue  # En un lazo cerrado la mueven las demás, que ya se recorren.
            skipped.append({"joint": j.id, "name": j.name, "why": "No tiene límites: no se sabe hasta dónde llega."})
            continue
        rows = _travel(doc, cable, j, span)
        if rows is None:
            continue
        unit = "°" if DOFS[j.type][0] == "r" else " mm"
        worst = max(((length - have[k], k, value, c) for value, c, lengths in rows for k, length in lengths.items() if k in have), key=lambda x: x[0])
        need = max(need, max(length / base[k] - 1 for _, _, lengths in rows for k, length in lengths.items() if base.get(k)))
        common = {"joint": j.id, "joint_name": j.name}
        if worst[0] > MARGIN:
            short, (a, b), value, c = worst
            out.append({**common, "kind": "stretch", "level": "high", "value": round(value, 2), "unit": unit.strip(), "missing_mm": round(short, 1), "span": [a, b], "at": _middle(c, a, b),
                        "message": f"«{j.name}» lo estira: a {mm(value)}{unit} le faltan {mm(short)} mm" + (f" entre los puntos {a + 1} y {b + 1}." if len(have) > 1 else "."),
                        "fix": "Dale más holgura, acerca las sujeciones a la junta o limita su recorrido."})
        spare = max(((have[k] - length, k, value, c) for value, c, lengths in rows for k, length in lengths.items() if k in have), key=lambda x: x[0])
        usual = base[spare[1]] * cable.slack
        if spare[0] - usual > max(15.0, 0.15 * base[spare[1]]):
            extra, (a, b), value, c = spare
            out.append({**common, "kind": "slack", "level": "low", "value": round(value, 2), "unit": unit.strip(), "spare_mm": round(extra, 1), "span": [a, b], "at": _middle(c, a, b),
                        "message": f"«{j.name}» lo afloja: a {mm(value)}{unit} sobran {mm(extra)} mm y puede engancharse.", "fix": "Guíalo con una sujeción o deja sitio para el bucle."})
        tight = min(((r[0], value, r[1]) for value, c, _ in rows if (r := c.radius())), key=lambda x: x[0], default=None)
        now = path.of(doc, cable)
        today = now.radius() if now else None
        if tight and tight[0] < cable.min_bend_radius * 0.995 and not (today and today[0] < cable.min_bend_radius * 0.995):
            out.append({**common, "kind": "bend_moving", "level": "medium", "value": round(tight[1], 2), "unit": unit.strip(), "radius_mm": round(tight[0], 2), "limit": cable.min_bend_radius, "at": _list(tight[2]),
                        "message": f"Con «{j.name}» a {mm(tight[1])}{unit} se dobla a {mm(tight[0])} mm de radio; su mínimo es {mm(cable.min_bend_radius)} mm.", "fix": "Dale una curva más abierta cerca de la junta."})
    return out, (math.ceil(need * 100) / 100 if need > 1e-4 else 0.0), skipped


def _middle(c: path.Curve, a: int, b: int) -> list[float]:
    ka, kb = c.source.index(a), c.source.index(b)
    k = (ka + kb - 1) // 2
    return _list(c.at(k, np.array([0.5 if (kb - ka) % 2 else 1.0]))[0][0])


Row = tuple[float, path.Curve, dict[tuple[int, int], float]]


def _travel(doc: Document, cable: Cable, joint: Joint, span: tuple[float, float]) -> list[Row] | None:
    """El cable a lo largo del recorrido de una junta. None si esa junta no lo mueve o no se puede recorrer."""
    rows: list[Row] = []
    for goal in span:
        work = clone_document(doc)
        mech = Mechanism.build(work, prefer=joint.id)
        j = work.joints[joint.id]
        if any(k.id == j.id for k in mech.locked):
            return None
        start = mech.values(j)
        for i in range(0 if goal == span[0] else 1, STEPS + 1):
            q = [start[0] + (goal - start[0]) * i / STEPS, *start[1:]]
            try:
                t, values = mech.solve(j, q)
            except (A3DError, np.linalg.LinAlgError):
                break  # El mecanismo no llega más allá.
            if i and any(lim and not lim.lower - 0.01 <= v <= lim.upper + 0.01 for k, vs in values.items() if k != j.id
                         for v, lim in zip(vs, limits_of(work.joints[k]), strict=True)):
                break
            mech.apply(t)
            c = path.of(work, cable)
            if c is None:
                return None
            rows.append((q[0], c, path.section_lengths(cable, c)))
    if len(rows) < 2:
        return None
    first = _shape(rows[0][1])
    return rows if any(np.abs(_shape(c) - first).max() > 1e-4 for _, c, _ in rows if len(c.points) == len(rows[0][1].points)) else None


def _shape(c: path.Curve) -> np.ndarray:
    """Distancias entre todos los puntos: no cambian si el cable entero se mueve como un bloque."""
    return np.linalg.norm(c.points[:, None] - c.points[None], axis=2)

