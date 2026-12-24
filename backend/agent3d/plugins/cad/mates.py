"""De restricciones de CAD a juntas. No traduce una a una: junta las ecuaciones de todas y mira qué movimiento le queda a cada pareja.

Así un eje sujeto por tres piezas, dos caras que solo juntas forman un carril o un mecanismo cerrado salen bien sin casos especiales.
Cada pieza tiene una velocidad (giro w y avance v en el origen). Una restricción son filas C·x = 0, y lo que puede moverse es el núcleo.
"""

from __future__ import annotations

import math
import re
from collections import defaultdict
from dataclasses import dataclass
from typing import Any

import numpy as np

TOL = 1e-5
MANY = 350  # Cuerpos a partir de los que se mira pareja a pareja
COINCIDENT, CONCENTRIC, PERPENDICULAR, PARALLEL, TANGENT, DISTANCE, ANGLE = range(7)
SYMMETRIC, CAM, GEAR, WIDTH, TO_SKETCH, RACK = 8, 9, 10, 11, 12, 13
PATH, LOCK, SCREW, COUPLER, UNIVERSAL, COORDINATE, SLOT, HINGE, SLIDER, PROFILE, MAGNETIC = range(15, 26)
COUPLED = {CAM: "leva", GEAR: "engranaje", RACK: "cremallera", SCREW: "rosca", COUPLER: "acoplamiento", UNIVERSAL: "cardán"}
ROUND = ("cylinder", "cone", "line", "circle")


def _cross(p: np.ndarray) -> np.ndarray:
    return np.array([[0, -p[2], p[1]], [p[2], 0, -p[0]], [-p[1], p[0], 0]])


def _across(d: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    a = np.cross(d, (1, 0, 0) if abs(d[0]) < 0.9 else (0, 1, 0))
    a /= np.linalg.norm(a)
    return a, np.cross(d, a)


def _turn(d: np.ndarray) -> np.ndarray:
    """No gira alrededor de d."""
    return np.concatenate([d, np.zeros(3)])


def _go(d: np.ndarray, p: np.ndarray) -> np.ndarray:
    """El punto p no avanza según d: d·(v + w×p) = 0."""
    return np.concatenate([np.cross(p, d), d])


@dataclass
class Entity:
    node: int
    kind: str
    p: np.ndarray
    d: np.ndarray

    @property
    def flat(self) -> bool:
        return self.kind == "plane"

    @property
    def round(self) -> bool:
        return self.kind in ROUND


def rows(kind: int, e: list[Entity]) -> list[np.ndarray] | None:
    """Lo que impide una restricción entre las dos primeras entidades; None si no se sabe traducir."""
    a, b = e[0], e[1]
    if kind == LOCK:
        return [np.eye(6)[i] for i in range(6)]
    if kind == WIDTH and len(e) >= 3:
        b = e[2]
    if kind in (CONCENTRIC, HINGE, SLOT, PROFILE) and (a.round or b.round):
        if "sphere" in (a.kind, b.kind):
            return [_go(x, a.p) for x in np.eye(3)]
        axis = a if a.round else b
        s, t = _across(axis.d)
        out = [_turn(s), _turn(t), _go(s, axis.p), _go(t, axis.p)]
        return out if kind == CONCENTRIC else [*out, _go(axis.d, axis.p)] if kind == HINGE else [_turn(s), _turn(t)] if kind == SLOT else [*out, _go(axis.d, axis.p)]
    if kind == CONCENTRIC and "sphere" in (a.kind, b.kind):
        return [_go(x, a.p) for x in np.eye(3)]
    if kind == PARALLEL:
        return [_turn(x) for x in _across(a.d)] if a.flat == b.flat else _lean(a, b)
    if kind in (PERPENDICULAR, ANGLE):
        return _lean(a, b)
    if kind in (COINCIDENT, DISTANCE, TANGENT, WIDTH, SYMMETRIC, COORDINATE):
        if kind == COORDINATE:
            return [np.eye(6)[i] for i in range(6)]
        if a.flat and b.flat:
            return [*(_turn(x) for x in _across(a.d)), _go(a.d, a.p)]
        if a.flat or b.flat:
            plane, other = (a, b) if a.flat else (b, a)
            hold = [_go(plane.d, other.p)]
            return hold + (_lean(plane, other) if other.round and other.kind != "circle" else [])
        if kind == TANGENT or (kind == DISTANCE and "point" in (a.kind, b.kind)):
            gap = b.p - a.p
            if a.round and b.round:
                gap = gap - a.d * float(gap @ a.d)
            size = float(np.linalg.norm(gap))
            return [_go(gap / size, b.p)] if size > 1e-6 else []
        if a.kind == b.kind == "point" or "sphere" in (a.kind, b.kind):
            return [_go(x, a.p) for x in np.eye(3)]
        if a.round and b.round:
            s, t = _across(a.d)
            return [_turn(s), _turn(t), *([_go(s, a.p), _go(t, a.p)] if kind != DISTANCE else [])]
        if a.round or b.round:  # Un punto en una recta
            line, point = (a, b) if a.round else (b, a)
            return [_go(x, point.p) for x in _across(line.d)]
    return None


def _lean(a: Entity, b: Entity) -> list[np.ndarray]:
    """Se conserva el ángulo entre las dos direcciones."""
    n = np.cross(a.d, b.d)
    size = float(np.linalg.norm(n))
    return [_turn(n / size)] if size > 1e-6 else [_turn(x) for x in _across(a.d)]


def null(c: np.ndarray) -> np.ndarray:
    """Base del núcleo, por columnas."""
    if not len(c):
        return np.eye(c.shape[1])
    _, s, vt = np.linalg.svd(c, full_matrices=True)
    rank = int((s > TOL * max(1.0, s[0])).sum())
    return vt[rank:].T


def _span(m: np.ndarray, tol: float = 1e-4) -> np.ndarray:
    """Base ortonormal por filas de lo que abarcan las columnas de m."""
    if not m.size:
        return np.zeros((0, 6))
    u, s, _ = np.linalg.svd(m, full_matrices=False)
    return u[:, s > tol].T


@dataclass
class Freedom:
    type: str | None  # None = no hay junta que lo describa
    dof: int
    point: np.ndarray | None = None
    axis: np.ndarray | None = None
    axis2: np.ndarray | None = None
    note: str | None = None
    basis: Any = None


def freedom(basis: np.ndarray) -> Freedom:
    """Qué junta es un movimiento relativo dado por filas (w, v)."""
    out = _name(basis)
    out.basis = basis
    return out


def _name(basis: np.ndarray) -> Freedom:
    n = len(basis)
    if n == 0:
        return Freedom("fixed", 0)
    turns = np.linalg.svd(basis[:, :3])[1]
    spin = int((turns > 1e-3).sum())
    # Combinaciones que no giran: avances puros.
    z = np.linalg.svd(basis[:, :3].T, full_matrices=True)[2][spin:]
    slides = _span((z @ basis)[:, 3:].T)[:, :3] if n > spin else np.zeros((0, 3))
    if spin == 0:
        return Freedom("slider", 1, axis=slides[0]) if n == 1 else Freedom("planar", n, axis=np.cross(slides[0], slides[1]), note="sin giro") if n == 2 else Freedom(None, n)
    if spin == 1:
        i = int(np.argmax(np.linalg.norm(basis[:, :3], axis=1)))
        w, v = basis[i, :3], basis[i, 3:]
        size = float(np.linalg.norm(w))
        axis, v = w / size, v / size
        pitch = float(axis @ v)
        for s in slides:
            v = v - s * float(s @ v)
        point = np.cross(axis, v)
        if n == 1:
            return Freedom("revolute", 1, point, axis) if abs(pitch) < 1e-3 else Freedom("cylindrical", 1, point, axis, note="gira y avanza a la vez")
        along = [abs(float(s @ axis)) for s in slides]
        if n == 2 and along[0] > 0.999:
            return Freedom("cylindrical", 2, point, axis)
        if n == 2 and along[0] < 1e-3:
            return Freedom("pin_slot", 2, point, axis, slides[0])
        return Freedom("planar", 3, point, axis) if n == 3 and max(along) < 1e-3 else Freedom(None, n)
    # Giros en varias direcciones: es una rótula si todos pasan por un punto.
    if n == spin:
        a, b = np.vstack([-_cross(w) for w in basis[:, :3]]), basis[:, 3:].ravel()
        c, *_ = np.linalg.lstsq(a, b, rcond=None)
        if float(np.abs(a @ c - b).max()) < 1e-3:
            return Freedom("ball", n, c, np.array([0.0, 0, 1]), note=None if n == 3 else "solo gira en dos direcciones")
    return Freedom(None, n)


def solve(raw: dict[str, Any], free_pose: bool = True) -> dict[str, Any]:
    """Juntas entre piezas a partir de lo leído del CAD. Nombra las piezas como el CAD (`Conjunto-1/Pieza-2`)."""
    parts = {c["name"]: c for c in raw["components"]}
    notes: list[str] = []
    # Un subconjunto rígido es un solo cuerpo; uno flexible, un marco con sus piezas sueltas dentro.
    def body(name: str | None) -> str | None:
        if name is None:
            return None
        steps = name.split("/")
        for i in range(1, len(steps)):
            up = "/".join(steps[:i])
            if up in parts and not parts[up]["flexible"]:
                return up
        return name

    ids: dict[str | None, int] = {None: 0}
    for n in parts:
        ids.setdefault(body(n), len(ids))
    count = len(ids)
    members: dict[int, list[str]] = defaultdict(list)
    for n, c in parts.items():
        if not c["assembly"]:
            members[ids[body(n)]].append(n)
    group = list(range(count))

    def top(i: int) -> int:
        while group[i] != i:
            group[i] = group[group[i]]
            i = group[i]
        return i

    welds: list[tuple[str | None, str | None, str, np.ndarray]] = []

    def weld(a: int, b: int, pa: str | None, pb: str | None, why: str, at: Any) -> None:
        ra, rb = sorted((top(a), top(b)))
        if ra != rb:
            group[rb] = ra
            welds.append((pa, pb, why, np.array(at, float)))

    center = lambda n: np.array(parts[n]["matrix"], float)[:3, 3]  # noqa: E731
    lead = lambda n: next(iter(members[ids[body(n)]]), None) if n is None or parts[n]["assembly"] else n  # noqa: E731
    for n, c in parts.items():
        if c["fixed"] and body(n) == n:
            up = n.rpartition("/")[0] or None
            weld(ids[up], ids[n], None if up is None else up, lead(n), "Fija en el ensamble" if up is None else "Fija en su conjunto", center(n))

    size = max(1.0, float(np.ptp([center(n) for n in parts], axis=0).max()) if len(parts) > 1 else 1.0)
    held, limits, found = [], [], []
    for m in raw["mates"]:
        if m["suppressed"] or len(m["entities"]) < 2:
            continue
        ents, names = [], []
        for e in m["entities"]:
            name = e["component"]
            p, d = np.array([*e["point"], 1.0]), np.array(e["dir"], float)
            if m["inside"]:  # Se leyó en su propio documento: se lleva a donde está ese conjunto aquí.
                here = f"{m['inside']}/{name}" if name else m["inside"]
                if here not in parts:
                    break
                move = np.array(parts[here]["matrix"], float) @ np.linalg.inv(np.array(m["frames"][name], float) if name else np.eye(4))
                p, d, name = move @ p, move[:3, :3] @ d, here
            unit = float(np.linalg.norm(d))
            ents.append(Entity(ids[body(name)], e["kind"], p[:3] / size, d / unit if unit > 1e-9 else d))
            names.append(name)
        if len(ents) != len(m["entities"]):
            continue
        kind = m["type"]
        if kind == WIDTH and len(names) >= 3:
            names, use = [names[0], names[2]], [ents[0], ents[1], ents[2]]
            pair = (ents[0].node, ents[2].node)
        else:
            use, pair = ents, (ents[0].node, ents[1].node)
        if pair[0] == pair[1]:
            continue
        if kind in COUPLED:
            notes.append(f"«{m['name']}» es una transmisión ({COUPLED[kind]}): cada pieza se mueve por su cuenta, Agent3D no las enlaza.")
            continue
        sketch = any(e["sketch"] and x is None for e, x in zip(m["entities"], names, strict=False))
        if free_pose and (kind in (ANGLE, PATH, TO_SKETCH) or sketch) and m["span"][0] == m["span"][1]:
            held.append(m["name"])
            continue
        if m["span"][0] != m["span"][1] and kind in (ANGLE, DISTANCE, HINGE):
            limits.append((pair, kind, use, m))
            if kind != HINGE:
                continue
        r = rows(kind, use)
        if r is None:
            notes.append(f"«{m['name']}» es de un tipo que no se traduce y se omitió.")
            continue
        found.append((pair, r, m["name"], names, np.mean([x.p for x in use[:2]], axis=0) * size))
    if held:
        notes.append("Solo fijan la postura, así que no bloquean la junta: " + ", ".join(f"«{h}»" for h in held[:12]) + ".")

    links: dict[tuple[int, int], list[int]] = {}

    def gather() -> None:
        links.clear()
        for i, (pair, *_) in enumerate(found):
            a, b = sorted((top(pair[0]), top(pair[1])))
            if a != b:
                links.setdefault((a, b), []).append(i)

    def names_of(which: list[int], a: int) -> tuple[str | None, str | None, np.ndarray]:
        pair, _, _, names, at = found[which[0]]
        x, y = names[0], names[1]
        return (x, y, at) if top(pair[0]) == a else (y, x, at)

    def attach(a: int, b: int, which: list[int]) -> None:
        x, y, at = names_of(which, a)
        weld(a, b, x, y, " + ".join(found[i][2] for i in which[:3]), at)

    # Primero lo que ya queda rígido por parejas: reduce mucho el problema.
    changed = True
    while changed:
        changed = False
        gather()
        for (a, b), which in list(links.items()):
            if top(a) == a and top(b) == b and not null(np.array([r for i in which for r in found[i][1]])).shape[1]:
                attach(a, b, which)
                changed = True
    gather()
    nodes = sorted({top(i) for i in range(count)})
    at_ = {n: k for k, n in enumerate(nodes)}
    basis = None
    if len(nodes) <= MANY:
        eqs = np.zeros((sum(len(found[i][1]) for w in links.values() for i in w) + 6, 6 * len(nodes)))
        k = 0
        for w in links.values():
            for i in w:
                a, b = (at_[top(x)] for x in found[i][0])
                for r in found[i][1]:
                    eqs[k, 6 * b:6 * b + 6] = r
                    eqs[k, 6 * a:6 * a + 6] = -r
                    k += 1
        eqs[k:k + 6, :6] = np.eye(6)  # El suelo no se mueve.
        basis = null(eqs)
    else:
        notes.append("El ensamble es muy grande: las juntas se miran pareja a pareja, y alguna puede quedar más libre de lo real.")

    edges = []
    for (a, b), which in links.items():
        alone = freedom(null(np.array([r for i in which for r in found[i][1]])).T)
        real = alone
        if basis is not None:
            real = freedom(_span(basis[6 * at_[b]:6 * at_[b] + 6] - basis[6 * at_[a]:6 * at_[a] + 6]))
            if real.type is None and alone.type:
                real = alone
        edges.append((real, a, b, which))
    edges.sort(key=lambda e: (e[0].type is None, e[0].dof))
    for f, a, b, which in edges:
        if f.type == "fixed" and top(a) != top(b):
            attach(a, b, which)

    joints: list[dict[str, Any]] = []
    tree = list(range(count))

    def root(i: int) -> int:
        while tree[i] != i:
            i = tree[i]
        return i

    kept: list[tuple[Freedom, int, int, list[int], bool]] = []

    def between(a: int, b: int) -> np.ndarray:
        """Movimientos que ya permite el camino de juntas entre dos cuerpos."""
        back: dict[int, tuple[int, np.ndarray]] = {a: (a, np.zeros((0, 6)))}
        queue = [a]
        while queue and b not in back:
            here = queue.pop(0)
            for f, x, y, _, _ in kept:
                for u, v in ((x, y), (y, x)):
                    if u == here and v not in back:
                        back[v] = (u, f.basis)
                        queue.append(v)
        got = []
        while b != a:
            b, moves = back[b]
            got.append(moves)
        return _span(np.vstack(got).T)

    for f, a, b, which in edges:
        a, b = top(a), top(b)
        if f.type == "fixed" or a == b:
            continue
        first = names_of(which, a)
        label = f"{_plain(first[0]) if first[0] else 'suelo'} y {_plain(first[1]) if first[1] else 'suelo'}"
        if f.type is None:
            notes.append(f"Entre {label} quedan {f.dof} movimientos libres: no hay junta que lo describa, van sueltas.")
            continue
        loop = root(a) == root(b)
        if not loop:
            tree[root(b)] = root(a)
        elif len(path := between(a, b)) <= f.dof and np.allclose(path - path @ f.basis.T @ f.basis, 0, atol=1e-3):
            continue  # Las juntas que ya hay no permiten más que esta: no añade nada.
        if f.note:
            notes.append(f"Entre {label}: {f.note}; se aproxima con una junta «{f.type}».")
        kept.append((f, a, b, which, loop))

    # Del suelo hacia fuera: el padre es el que está más cerca de lo fijo.
    depth = {top(0): 0}
    queue = [top(0)]
    near: dict[int, list[int]] = defaultdict(list)
    for _, a, b, *_ in kept:
        near[a].append(b)
        near[b].append(a)
    for start in [top(0), *nodes]:
        s = top(start)
        if s not in depth:
            depth[s] = 0
            queue.append(s)
        while queue:
            here = queue.pop(0)
            for x in near[here]:
                if x not in depth:
                    depth[x] = depth[here] + 1
                    queue.append(x)

    for f, a, b, which, loop in kept:
        flip = depth[a] > depth[b]
        x, y, at = names_of(which, b if flip else a)
        axis = f.axis if f.axis is not None else np.array([0.0, 0, 1])
        axis = _tidy(axis)
        if f.point is None:
            origin = at
        elif f.type == "ball":
            origin = f.point * size
        else:  # El punto del eje más cercano a donde se tocan
            c = f.point * size
            origin = c + axis * float((at - c) @ axis)
        x, y = _rep(x, members, ids, body), _rep(y, members, ids, body)
        if y is None:
            x, y = y, x
        item: dict[str, Any] = {"name": f"{_plain(x) if x else 'Suelo'} – {_plain(y)}", "type": f.type, "parent": x, "child": y, "origin": origin.tolist(), "axis": axis.tolist(),
                                "mates": [found[i][2] for i in which], "loop": loop}
        if f.axis2 is not None:
            item["axis2"] = _tidy(f.axis2).tolist()
        if f.type in ("revolute", "slider"):
            for (pa, pb), kind, ents, m in limits:
                if {top(pa), top(pb)} == {a, b} and (span := _limit(kind, ents, m["span"], axis, top(pa) == (b if flip else a), size)):
                    if (f.type == "revolute") == (kind != DISTANCE):
                        item["limits"] = {"lower": span[0], "upper": span[1]}
        joints.append(item)

    fixed = []
    for names in members.values():
        for n in names[1:]:
            fixed.append({"name": f"{_plain(names[0])} – {_plain(n)}", "type": "fixed", "parent": names[0], "child": n, "origin": center(n).tolist(), "mates": ["Subconjunto rígido"], "loop": False})
    for x, y, why, at in welds:
        x, y = _rep(x, members, ids, body), _rep(y, members, ids, body)
        if y is None:
            x, y = y, x
        if y is not None and x != y:
            fixed.append({"name": f"{_plain(x) if x else 'Suelo'} – {_plain(y)}", "type": "fixed", "parent": x, "child": y, "origin": at.tolist(), "mates": [why], "loop": False})
    loose = [_plain(members[n][0]) for n in nodes if top(n) == n and n != top(0) and members[n] and not near[n]]
    if loose:
        notes.append("Sin junta que las una: " + ", ".join(f"«{x}»" for x in loose[:12]) + ".")
    if top(0) == 0 and not any(j["parent"] is None for j in [*fixed, *joints]):
        notes.append("Nada está fijo al suelo en el CAD: al simular, el conjunto se caerá si no fijas una pieza.")
    return {"joints": [*fixed, *joints], "notes": notes, "free": 0 if basis is None else basis.shape[1], "held": held}


def _rep(name: str | None, members: dict[int, list[str]], ids: dict[str | None, int], body: Any) -> str | None:
    """La pieza que representa a un conjunto; ella misma si ya es una pieza."""
    if name is None:
        return None
    inside = members[ids[body(name)]]
    return name if name in inside else inside[0] if inside else None


def _tidy(v: np.ndarray) -> np.ndarray:
    v = np.where(np.abs(v) < 1e-7, 0.0, v)
    v = v / np.linalg.norm(v)
    return (-v if v[int(np.argmax(np.abs(v)))] < 0 else v) + 0.0


def _plain(name: str) -> str:
    """`Conjunto-1/Pieza-2` → `Pieza (2)`."""
    m = re.fullmatch(r"(.*)-(\d+)", name.rpartition("/")[2])
    return name if not m else m[1] if m[2] == "1" else f"{m[1]} ({m[2]})"


def _limit(kind: int, e: list[Entity], span: list[float], axis: np.ndarray, forward: bool, size: float) -> tuple[float, float] | None:
    """Límites medidos desde la posición actual, en el sentido de la junta."""
    a, b = (e[-2], e[-1]) if kind == HINGE and len(e) >= 4 else (e[0], e[1])
    lo, hi = sorted(span)
    if kind == DISTANCE:
        n = a.d if a.flat else b.d
        gap = float((b.p - a.p) @ n) * size
        way = float(axis @ n) * (1 if gap >= 0 else -1) * (1 if forward else -1)
        now, scale = abs(gap), 1000.0
    else:
        now = math.acos(max(-1.0, min(1.0, float(a.d @ b.d))))
        # Cómo cambia el ángulo al girar la segunda pieza un poco en el sentido del eje.
        way = -float(a.d @ np.cross(axis, b.d)) * (1 if forward else -1)
        scale = math.degrees(1)
        now *= scale
    if abs(way) < 1e-6:
        return None
    ends = sorted(((lo * scale - now) * math.copysign(1, way), (hi * scale - now) * math.copysign(1, way)))
    return (round(ends[0], 4), round(ends[1], 4)) if ends[1] - ends[0] > 1e-6 else None
