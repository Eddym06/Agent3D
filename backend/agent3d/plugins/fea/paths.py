"""Por dónde pasa la fuerza entre piezas: por las superficies que se tocan, no por el dibujo de las juntas fijas.

Dentro de un cuerpo rígido la física no dice nada de lo que se transmiten sus piezas. Aquí cada superficie de contacto es una unión
elástica con rigidez proporcional a su área y las piezas son rígidas: el reparto que sale cumple el equilibrio de cada pieza exactamente y,
si la fuerza tiene varios caminos, elige uno razonable. No conoce el apriete de los tornillos ni la elasticidad de las piezas: con varios
caminos es una estimación. Lo mismo vale para una junta móvil: su fuerza y su par entran por donde un lado toca al otro.

Todo se calcula con las piezas montadas (`home`), en mm y N.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from typing import Any

import fcl
import numpy as np

from ...core.models import Document

TOUCH = 0.3  # mm: holgura con la que dos superficies cuentan como apoyadas (juego de un eje, tornillo en su rosca)
POINTS = 5000  # muestras por pieza


@dataclass
class Skin:
    points: np.ndarray
    normals: np.ndarray
    each: float  # mm² por muestra
    lo: np.ndarray
    hi: np.ndarray
    tree: fcl.CollisionObject


@dataclass
class Bond:
    a: str
    b: str
    points: np.ndarray | None  # en el conjunto montado; None = no se tocan y las une la junta `joint`
    normals: np.ndarray | None  # hacia fuera de `a`
    reach: float  # mm entre muestras
    center: np.ndarray
    stiff: np.ndarray  # 6 × 6 alrededor del origen de su grupo
    joint: str | None = None


@dataclass
class Group:
    """Un cuerpo de la física con varias piezas."""

    nodes: list[str]
    held: list[str]
    bonds: list[Bond]
    origin: np.ndarray
    scale: float
    solve: np.ndarray  # fuerzas de las piezas libres → sus desplazamientos
    several: set[str]  # piezas con más de un camino


@dataclass
class Paths:
    groups: list[Group] = field(default_factory=list)
    joints: dict[str, tuple[np.ndarray, float, list[Bond], np.ndarray]] = field(default_factory=dict)  # origen, escala, uniones (a = lado hijo), inversa
    clamped: set[str] = field(default_factory=set)  # sujetas con un anclaje: no se sabe por dónde
    ground: dict[str, str] = field(default_factory=dict)  # pieza → su junta fija al suelo
    several: set[str] = field(default_factory=set)


def _skin(shape: Any, turn: np.ndarray, move: np.ndarray, seed: int) -> Skin:
    v = shape.vertices @ turn.T + move
    a, b, c = (v[shape.faces[:, k]] for k in range(3))
    n = np.cross(b - a, c - a)
    area = np.linalg.norm(n, axis=1) / 2
    rng = np.random.default_rng(seed)
    pick = np.searchsorted(np.cumsum(area), (np.arange(POINTS) + rng.random(POINTS)) / POINTS * area.sum()).clip(0, len(area) - 1)
    r, s = np.sqrt(rng.random(POINTS))[:, None], rng.random(POINTS)[:, None]
    points = (1 - r) * a[pick] + r * (1 - s) * b[pick] + r * s * c[pick]
    normals = n[pick] / np.maximum(2 * area[pick, None], 1e-12)
    return Skin(points, normals, float(area.sum()) / POINTS, v.min(axis=0), v.max(axis=0), fcl.CollisionObject(shape.bvh, fcl.Transform(turn, move)))


def _touch(a: Skin, b: Skin) -> np.ndarray:
    """Qué muestras de `a` están apoyadas en `b`."""
    near = np.flatnonzero(((a.points > b.lo - TOUCH) & (a.points < b.hi + TOUCH)).all(axis=1))
    ball, request = fcl.Sphere(TOUCH), fcl.CollisionRequest()
    return np.array([i for i in near if fcl.collide(fcl.CollisionObject(ball, fcl.Transform(a.points[i])), b.tree, request, fcl.CollisionResult())], int)


def _cross(r: np.ndarray) -> np.ndarray:
    z = np.zeros(len(r))
    return np.stack([np.stack([z, -r[:, 2], r[:, 1]], 1), np.stack([r[:, 2], z, -r[:, 0]], 1), np.stack([-r[:, 1], r[:, 0], z], 1)], 1)


def _stiffness(points: np.ndarray, each: float, origin: np.ndarray, scale: float, firm: float = 0.5) -> np.ndarray:
    """Fuerza y momento (este, partido por `scale`) por unidad de movimiento. `firm` (mm) da algo de rigidez al giro a un apoyo en línea."""
    rows = np.concatenate([np.broadcast_to(np.eye(3), (len(points), 3, 3)), -_cross((points - origin) / scale)], axis=2)
    out = np.einsum("kia,kib->ab", rows, rows) * each
    out[3:, 3:] += np.eye(3) * each * len(points) * (firm / scale) ** 2
    return out


def build(doc: Document, run_parts: list[str], part_body: np.ndarray, info: dict[str, Any], moving: list[Any], anchors: list[str]) -> Paths:
    out = Paths()
    skins = {pid: _skin(info[pid].solid, info[pid].home_R, info[pid].home_pos, i) for i, pid in enumerate(run_parts)}
    body = {pid: int(part_body[i]) for i, pid in enumerate(run_parts)}
    fixed = [j for j in doc.joints.values() if j.type == "fixed" and j.child in body and (j.parent is None or j.parent in body)]
    out.ground = {j.child: j.id for j in fixed if j.parent is None}
    out.clamped = {x for x in anchors if x in body and x not in out.ground}
    linked: dict[frozenset[int], list[Any]] = defaultdict(list)
    for j in moving:
        linked[frozenset((body[j.child], body[j.parent] if j.parent else 0))].append(j)
    touching: dict[tuple[str, str], tuple[np.ndarray, np.ndarray, float]] = {}
    for i, a in enumerate(run_parts):
        for b in run_parts[i + 1:]:
            if body[a] != body[b] and frozenset((body[a], body[b])) not in linked:
                continue
            if (skins[a].lo > skins[b].hi + TOUCH).any() or (skins[b].lo > skins[a].hi + TOUCH).any():
                continue
            one, two = (a, b) if skins[a].each <= skins[b].each else (b, a)  # las muestras de la pequeña están más juntas
            hit = _touch(skins[one], skins[two])
            if len(hit) >= 3:
                touching[one, two] = skins[one].points[hit], skins[one].normals[hit], skins[one].each

    def bond(a: str, b: str, points: np.ndarray, normals: np.ndarray, each: float, origin: np.ndarray, scale: float) -> Bond:
        return Bond(a, b, points, normals, 1.5 * each**0.5, points.mean(axis=0), _stiffness(points, each, origin, scale))

    members: dict[int, list[str]] = defaultdict(list)
    for pid in run_parts:
        members[body[pid]].append(pid)
    for nodes in members.values():
        if len(nodes) < 2 and body[nodes[0]] != 0:
            continue
        inside = set(nodes)
        origin = np.mean([(skins[x].lo + skins[x].hi) / 2 for x in nodes], axis=0)
        scale = max(float(np.linalg.norm(np.max([skins[x].hi for x in nodes], axis=0) - np.min([skins[x].lo for x in nodes], axis=0))) / 2, 1.0)
        bonds = [bond(a, b, *x, origin, scale) for (a, b), x in touching.items() if a in inside and b in inside]
        root = {x: x for x in nodes}

        def top(x: str, root: dict[str, str] = root) -> str:
            while root[x] != x:
                x = root[x]
            return x

        several = False
        for x in bonds:
            one, two = top(x.a), top(x.b)
            several |= one == two
            root[one] = two
        for j in fixed:  # Unidas en el dibujo sin tocarse: solo ahí se usa la propia junta
            if j.parent in inside and j.child in inside and top(j.parent) != top(j.child):
                root[top(j.parent)] = top(j.child)
                at = np.array(j.origin, float)
                bonds.append(Bond(j.child, j.parent, None, None, 0.0, at, _stiffness(at[None], 10.0, origin, scale, firm=10.0), j.id))
        held = [x for x in nodes if x in out.ground or x in out.clamped] if body[nodes[0]] == 0 else []
        free = [x for x in nodes if x not in held]
        at = {x: 6 * i for i, x in enumerate(free)}
        k = np.zeros((6 * len(free),) * 2)
        for x in bonds:
            for p, q, sign in ((x.a, x.a, 1), (x.b, x.b, 1), (x.a, x.b, -1), (x.b, x.a, -1)):
                if p in at and q in at:
                    k[at[p]:at[p] + 6, at[q]:at[q] + 6] += sign * x.stiff
        loops = set()
        if several or len(held) > 1:
            loops = {x for x in nodes if sum(x in (y.a, y.b) for y in bonds) > 1}
        out.several |= loops
        out.groups.append(Group(nodes, held, bonds, origin, scale, np.linalg.pinv(k, rcond=1e-11, hermitian=True) if free else k, loops))

    for pair, joints in linked.items():
        found = [((a, b), x) for (a, b), x in touching.items() if frozenset((body[a], body[b])) == pair and body[a] != body[b]]
        mine: dict[str, list[Any]] = defaultdict(list)
        for key, x in found:
            center = x[0].mean(axis=0)
            mine[min(joints, key=lambda j: float(np.linalg.norm(np.array(j.origin) - center))).id].append((key, x))
        for j in joints:
            if not mine[j.id]:
                continue
            origin = np.array(j.origin, float)
            scale = max(max(float(np.linalg.norm(x[0] - origin, axis=1).max()) for _, x in mine[j.id]), 1.0)
            bonds = []
            for (a, b), (points, normals, each) in mine[j.id]:
                child = body[a] == body[j.child]
                bonds.append(bond(a if child else b, b if child else a, points, normals if child else -normals, each, origin, scale))
            out.joints[j.id] = origin, scale, bonds, np.linalg.pinv(sum(x.stiff for x in bonds), rcond=1e-11, hermitian=True)
    return out


def split_joint(paths: Paths, jid: str, force: np.ndarray, torque: np.ndarray) -> list[tuple[Bond, np.ndarray, np.ndarray, np.ndarray]]:
    """Reparte lo que la base hace sobre la hija (en el conjunto montado, par respecto al origen de la junta): unión, fuerza y par en su centro."""
    origin, scale, bonds, inverse = paths.joints[jid]
    move = inverse @ np.r_[force, torque / scale]
    out = []
    for x in bonds:
        f = x.stiff @ move
        out.append((x, x.center, f[:3], f[3:] * scale - np.cross(x.center - origin, f[:3])))
    return out


def inner(group: Group, nets: dict[str, tuple[np.ndarray, np.ndarray]]) -> tuple[list[tuple[Bond, np.ndarray, np.ndarray, np.ndarray]], dict[str, tuple[np.ndarray, np.ndarray]]]:
    """Lo que se transmiten las piezas de un cuerpo. `nets`: fuerza y momento de cada una respecto al origen del grupo, sin contar a sus vecinas.
    Devuelve, por unión, lo que `b` hace sobre `a`; y lo que recibe del suelo cada pieza sujeta."""
    free = [x for x in group.nodes if x not in group.held]
    move = {x: np.zeros(6) for x in group.nodes}
    if free:
        got = group.solve @ np.concatenate([np.r_[nets[x][0], nets[x][1] / group.scale] for x in free])
        move |= {x: got[6 * i:6 * i + 6] for i, x in enumerate(free)}
    rest = {x: np.r_[nets[x][0], nets[x][1] / group.scale] for x in group.held}
    out = []
    for x in group.bonds:
        f = x.stiff @ (move[x.b] - move[x.a])
        for node, sign in ((x.a, 1), (x.b, -1)):
            if node in rest:
                rest[node] = rest[node] + sign * f
        out.append((x, x.center, f[:3], f[3:] * group.scale - np.cross(x.center - group.origin, f[:3])))
    return out, {k: (-v[:3], -v[3:] * group.scale) for k, v in rest.items()}
