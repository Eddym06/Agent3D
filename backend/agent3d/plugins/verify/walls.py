"""Dónde es delgada una pieza. Mide con `thickness` de print/check.py; aquí solo se añade el sitio y se juntan las dos caras de cada pared."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import numpy as np
from scipy.spatial import cKDTree

from ...core import remember
from ...core.geometry import GeometryStore, MeshData
from ..print.check import Solid, thickness


@dataclass
class Wall:
    faces: list[str]
    thickness: float
    point: np.ndarray  # coordenadas de la pieza, en mitad de la pared


def _split(mesh: MeshData, edge: float, limit: int = 6_000) -> tuple[np.ndarray, np.ndarray]:
    """Triángulos partidos hasta que ninguno sea grande, para que cada medida tenga un sitio concreto. (triángulos, cara)."""
    tri = mesh.positions[mesh.triangles.astype(np.int64)].astype(float)
    owner = np.zeros(len(tri), int)
    for i, (_, start, count) in enumerate(mesh.faces):
        owner[start // 3 : (start + count) // 3] = i
    for _ in range(8):
        side = np.linalg.norm(tri - np.roll(tri, 1, axis=1), axis=2)
        big = side.max(axis=1) > edge
        if not big.any() or len(tri) + big.sum() > limit:
            break
        # Se corta siempre el lado mayor: los triángulos no se afilan.
        t, k = tri[big], side[big].argmax(axis=1)
        r = np.arange(len(t))
        p, q, o = t[r, (k - 1) % 3], t[r, k], t[r, (k + 1) % 3]
        m = (p + q) / 2
        tri = np.concatenate([tri[~big], np.stack([p, m, o], 1), np.stack([m, q, o], 1)])
        owner = np.concatenate([owner[~big], owner[big], owner[big]])
    order = np.argsort(owner, kind="stable")
    return tri[order], owner[order]


def _measured(mesh: MeshData, edge: float, samples: int) -> tuple[Solid, np.ndarray, np.ndarray, np.ndarray]:
    """(malla partida, cara de cada triángulo, triángulo de cada muestra, su espesor)."""
    tri, owner = _split(mesh, edge)
    ids = [f[0] for f in mesh.faces]
    start, count = np.searchsorted(owner, np.arange(len(ids))), np.bincount(owner, minlength=len(ids))
    ranges = [(ids[i], int(start[i]) * 3, int(count[i]) * 3) for i in range(len(ids))]
    fine = MeshData(tri.reshape(-1, 3).astype(np.float32), np.zeros((len(tri) * 3, 3), np.float32), np.arange(len(tri) * 3, dtype=np.uint32), mesh.edges, ranges)
    solid = Solid(fine)
    solid.face_of = np.arange(len(tri))  # Cada triángulo hace de cara: así la medida dice en cuál cayó.
    keep = solid.area > 1e-10
    solid.area = np.where(keep, solid.area, 0)
    return solid, owner, *thickness(solid, int(np.clip(1.5e7 / len(tri), 350, samples)))


SPOT = 15.0  # mm² de pared fina para contarla: las rebabas y los picos de una letra son menos


def least_wall(mesh: MeshData, crossings: Callable[[np.ndarray, np.ndarray], list[float]] | None = None, samples: int = 800) -> tuple[float, np.ndarray] | None:
    """El grosor de la pared más fina que ocupa al menos `SPOT` (o un 2 % de una pieza pequeña), y un punto en medio de ella. Sale de muestras: lo que es más pequeño no cuenta.
    `crossings` da los cortes de una recta con la forma exacta: con ella se quita el error de la malla en las paredes curvas."""
    low, high = mesh.positions.min(axis=0), mesh.positions.max(axis=0)
    solid, _, where, thick = _measured(mesh, float(np.linalg.norm(high - low)) / 18, samples)
    skip = min(sum(count >= 3 for _, _, count in mesh.faces), len(thick) // 2)  # Las primeras van una por cara, no por área
    where, thick = where[skip:], thick[skip:]
    area = float(solid.area.sum())
    need = max(3, int(np.ceil(min(SPOT, 0.02 * area) / area * len(thick))))
    order = np.argsort(thick)
    if len(order) < need or not np.isfinite(thick[order[need - 1]]):
        return None
    i = order[need - 1]
    got, normal = float(thick[i]), solid.normal[where[i]]
    middle = solid.tri[where[i]].mean(axis=0) - normal * got / 2
    if crossings is not None:
        try:
            cuts = crossings(middle, normal)
        except Exception:
            cuts = []
        up, down = [t for t in cuts if t > 0], [-t for t in cuts if t < 0]
        if up and down and abs(min(up) + min(down) - got) < 0.1 * got + 0.05:
            got = min(up) + min(down)
    return got, middle


def thin_walls(mesh: MeshData, limit: float, samples: int = 1500) -> tuple[list[Wall], float | None]:
    """(paredes más finas que `limit`, espesor mínimo medido en toda la pieza)."""
    low, high = mesh.positions.min(axis=0), mesh.positions.max(axis=0)
    diagonal = float(np.linalg.norm(high - low))
    ids = [f[0] for f in mesh.faces]
    solid, owner, where, thick = _measured(mesh, max(diagonal / 18, 2 * limit), samples)
    if not np.isfinite(thick).any():
        return [], None
    thinnest = float(thick[np.isfinite(thick)].min())
    hit = np.nonzero(thick < limit)[0]
    if not len(hit):
        return [], thinnest
    here = solid.tri[where[hit]].mean(axis=1)
    there = here - solid.normal[where[hit]] * thick[hit][:, None]
    face = owner[where[hit]]
    # Dos caras son la misma pared si el otro lado de una cae sobre la otra.
    parent = {int(f): int(f) for f in np.unique(face)}

    def root(f: int) -> int:
        while parent[f] != f:
            f = parent[f]
        return f

    near = cKDTree(here)
    reach = max(diagonal / 18, 2 * limit)
    for i, j in enumerate(near.query(there, distance_upper_bound=reach)[1]):
        if j < len(here):
            parent[root(int(face[i]))] = root(int(face[j]))
    walls = {}
    for i, f in enumerate(face):
        r = root(int(f))
        if r not in walls or thick[hit[i]] < walls[r][0]:
            walls[r] = float(thick[hit[i]]), (here[i] + there[i]) / 2
    out = [Wall([ids[f] for f in sorted(parent) if root(f) == r], t, p) for r, (t, p) in walls.items()]
    return sorted(out, key=lambda w: w.thickness), thinnest


def walls_of(store: GeometryStore, gid: str, limit: float) -> tuple[list[Wall], float | None]:
    """`thin_walls` de una forma, sin repetirlo mientras no cambie."""
    def make() -> list[Any]:
        found, least = thin_walls(store.mesh(gid), limit)
        return [[[w.faces, w.thickness, w.point.tolist()] for w in found], least]

    found, least = remember.recall("paredes", (remember.mark(store, gid), float(limit)), make)
    return [Wall(faces, t, np.array(p)) for faces, t, p in found], least
