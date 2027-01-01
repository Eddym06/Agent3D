"""Holgura entre dos piezas, cara a cara: exacta entre cilindros con el mismo eje y entre planos paralelos; sobre malla en el resto."""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any

import numpy as np

from ...core import remember
from ...core.geometry import GeometryStore
from ...core.models import Document, Face, Part
from ..assembly.collisions import deflection
from ..print.check import rotation


@dataclass
class Gap:
    """Hueco (o aprieto, si es negativo) entre una cara de cada pieza. Coordenadas del mundo, mm."""

    a: str
    b: str
    faces_a: list[str]
    faces_b: list[str]
    gap: float  # por lado; negativo = se aprietan
    point: np.ndarray
    kind: str  # cylinder, plane o mesh
    exact: bool
    accuracy: float
    diameter: float | None = None  # del eje, en ajustes cilíndricos
    hole: float | None = None  # diámetro del agujero
    shaft_in: str | None = None  # pieza que lleva el eje
    offset: float = 0.0  # cuánto están descentrados los ejes
    length: float = 0.0  # tramo en el que se enfrentan


@dataclass
class _Cylinder:
    faces: list[str]
    axis: np.ndarray
    origin: np.ndarray
    radius: float
    outward: bool  # eje (convexo) o agujero
    span: list[tuple[float, float]] = field(default_factory=list)


class Shapes:
    """Caras de las piezas colocadas en el mundo; se calculan una vez por pieza."""

    def __init__(self, doc: Document, store: GeometryStore) -> None:
        self.doc, self.store = doc, store
        self._placed: dict[str, tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]] = {}
        self._cylinders: dict[str, list[_Cylinder]] = {}

    def faces(self, pid: str) -> list[Face]:
        return self.doc.geometries[self.doc.parts[pid].geometry].faces

    def exact(self, pid: str) -> bool:
        return self.doc.geometries[self.doc.parts[pid].geometry].source == "brep"

    def place(self, part: Part, v: object, *, point: bool) -> np.ndarray:
        out = np.asarray(v, float) @ rotation(part.pose.quat).T
        return out + np.array(part.pose.position) if point else out

    def triangles(self, pid: str) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
        """(triángulos, normales, áreas, posición de su cara) en el mundo."""
        if pid not in self._placed:
            part = self.doc.parts[pid]
            mesh = self.store.mesh(part.geometry, "fine")
            tri = self.place(part, mesh.positions, point=True)[mesh.triangles.astype(np.int64)]
            cross = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
            size = np.linalg.norm(cross, axis=1)
            owner = np.zeros(len(tri), int)
            for i, (_, start, count) in enumerate(mesh.faces):
                owner[start // 3 : (start + count) // 3] = i
            keep = size > 1e-12
            self._placed[pid] = tri[keep], cross[keep] / size[keep, None], size[keep] / 2, owner[keep]
        return self._placed[pid]

    def cylinders(self, pid: str) -> list[_Cylinder]:
        """Cilindros de la pieza, juntando las caras en que el CAD parte uno mismo."""
        if pid in self._cylinders:
            return self._cylinders[pid]
        part, out = self.doc.parts[pid], []
        tri, _, _, owner = self.triangles(pid)
        for i, f in enumerate(self.faces(pid)):
            if f.kind != "cylinder" or not (f.axis and f.axis_origin and f.radius and f.normal):
                continue
            mine = tri[owner == i].reshape(-1, 3)
            if not len(mine):
                continue
            axis, origin, center = self.place(part, f.axis, point=False), self.place(part, f.axis_origin, point=True), self.place(part, f.center, point=True)
            axis = axis / np.linalg.norm(axis)
            arm = center - origin
            arm -= axis * (arm @ axis)
            outward = float(arm @ self.place(part, f.normal, point=False)) > 0
            along = (mine - origin) @ axis
            same = next((c for c in out if c.outward == outward and abs(c.radius - f.radius) < 1e-4 and abs(c.axis @ axis) > 1 - 1e-8
                         and np.linalg.norm(np.cross(c.axis, origin - c.origin)) < 1e-3), None)
            if same:
                along = (mine - same.origin) @ same.axis
                same.faces.append(f.id)
                same.span.append((float(along.min()), float(along.max())))
            else:
                out.append(_Cylinder([f.id], axis, origin, f.radius, outward, [(float(along.min()), float(along.max()))]))
        self._cylinders[pid] = out
        return out


def cylinder_gaps(shapes: Shapes, a: str, b: str, reach: float) -> list[Gap]:
    """Ejes dentro de agujeros con el mismo eje, y también los que no entran porque el eje es mayor."""
    out = []
    for ca in shapes.cylinders(a):
        for cb in shapes.cylinders(b):
            if ca.outward == cb.outward:
                continue
            shaft, hole = (ca, cb) if ca.outward else (cb, ca)
            if abs(shaft.axis @ hole.axis) < math.cos(math.radians(0.5)):
                continue
            play = hole.radius - shaft.radius
            if abs(play) > max(reach, 0.12 * shaft.radius):
                continue
            offset = float(np.linalg.norm(np.cross(hole.axis, shaft.origin - hole.origin)))
            if offset > max(play, 0) + 0.15 * shaft.radius + 1e-6:
                continue  # Mismo sentido, pero uno no va dentro del otro.
            if play - offset > reach:
                continue
            flip = float(np.sign(shaft.axis @ hole.axis))
            shift = float((shaft.origin - hole.origin) @ hole.axis)
            common = [(max(h0, s0), min(h1, s1)) for h0, h1 in hole.span for t0, t1 in shaft.span
                      for s0, s1 in [sorted((shift + flip * t0, shift + flip * t1))] if min(h1, s1) - max(h0, s0) > 1e-3]
            if not common:
                continue
            low, high = max(common, key=lambda s: s[1] - s[0])
            if play < 0 and _inside(shapes, *((a, b) if ca.outward else (b, a)), hole, low, high):
                continue
            exact = shapes.exact(a) and shapes.exact(b)
            way = shaft.origin - hole.origin
            way = way - hole.axis * (way @ hole.axis)
            size = np.linalg.norm(way)
            side = way / size if size > 1e-6 else np.cross(hole.axis, [1, 0, 0] if abs(hole.axis[0]) < 0.9 else [0, 1, 0])
            side = side / np.linalg.norm(side)
            point = hole.origin + hole.axis * (low + high) / 2 + side * hole.radius
            out.append(Gap(a, b, ca.faces, cb.faces, play - offset, point, "cylinder", exact, 0.0 if exact else _accuracy(shapes, a, b),
                           2 * shaft.radius, 2 * hole.radius, a if ca.outward else b, offset, high - low))
    return out


def _inside(shapes: Shapes, outer: str, inner: str, hole: _Cylinder, low: float, high: float) -> bool:
    """¿Es `outer` un tubo con `inner` entero dentro? Su cara de fuera es mayor que cualquier agujero de `inner`, pero no está metida en él.
    Se mira en los triángulos de ese tramo, porque una pared con ranuras no es una cara cilíndrica."""
    def ring(pid: str) -> tuple[np.ndarray, ...]:
        tri, normal, _, _ = shapes.triangles(pid)
        rel = tri - hole.origin
        along = rel @ hole.axis
        flat = rel - along[..., None] * hole.axis
        here = np.minimum(along.max(axis=1), high) - np.maximum(along.min(axis=1), low) > 1e-3
        mid = flat[here].mean(axis=1)
        return np.linalg.norm(flat[here], axis=2), np.linalg.norm(mid, axis=1), (mid * normal[here]).sum(axis=1), along[here]

    skin, *_ = ring(inner)
    _, near, facing, along = ring(outer)
    if not len(skin) or not len(near) or near.min() <= skin.max():
        return False
    at = low  # la pared de dentro tiene que cubrir el tramo: si no, ahí podría ser macizo
    wall = facing < -1e-6 * near
    for s0, s1 in sorted(zip(along[wall].min(axis=1).tolist(), along[wall].max(axis=1).tolist(), strict=True)):
        if s0 > at + 1e-3:
            return False
        at = max(at, s1)
    return at >= high - 1e-3


def _accuracy(shapes: Shapes, a: str, b: str) -> float:
    return sum(deflection(shapes.doc.geometries[shapes.doc.parts[p].geometry], "fine") for p in (a, b))


def surface_gaps(shapes: Shapes, a: str, b: str, reach: float, samples: int = 900) -> list[Gap]:
    """Huecos menores que `reach` entre superficies que se miran de frente, uno por pareja de caras.

    Desde puntos repartidos por la zona cercana de `a` se sale en perpendicular hasta dar con `b`.
    """
    ta, na, area, oa = shapes.triangles(a)
    tb, nb, _, ob = shapes.triangles(b)
    near = lambda t, other: (t.min(axis=1) <= other.reshape(-1, 3).max(axis=0) + reach).all(axis=1) & (t.max(axis=1) >= other.reshape(-1, 3).min(axis=0) - reach).all(axis=1)  # noqa: E731
    ka, kb = np.nonzero(near(ta, tb))[0], np.nonzero(near(tb, ta))[0]
    if not len(ka) or not len(kb):
        return []
    rng = np.random.default_rng(2)
    each = np.array([rng.choice(ka[oa[ka] == f]) for f in np.unique(oa[ka])])
    pick = np.concatenate([each, rng.choice(ka, samples, p=area[ka] / area[ka].sum())])
    u, v = np.sqrt(rng.random(len(pick))), rng.random(len(pick))
    p = ta[pick]
    origin = (1 - u)[:, None] * p[:, 0] + (u * (1 - v))[:, None] * p[:, 1] + (u * v)[:, None] * p[:, 2]
    way, tri, normal = na[pick], tb[kb], nb[kb]
    e1, e2 = tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]
    best: dict[tuple[int, int], tuple[float, np.ndarray]] = {}
    low, high = tri.min(axis=1) - 1e-6, tri.max(axis=1) + 1e-6
    chunk = max(1, int(1.5e6 // len(tri)))
    for i in range(0, len(pick), chunk):
        o, d = origin[i : i + chunk], way[i : i + chunk]
        end = o + reach * d
        start, stop = np.minimum(o, end), np.maximum(o, end)
        # De frente: una pared de lado o en ángulo no es una holgura. Y solo los triángulos que toca la caja de un rayo tan corto: casi ninguno.
        may = d @ normal.T < -0.94
        for k in range(3):
            may &= (start[:, k, None] <= high[None, :, k]) & (stop[:, k, None] >= low[None, :, k])
        ray, t = np.nonzero(may)
        if not len(ray):
            continue
        h = np.cross(d[ray], e2[t])
        det = np.einsum("nk,nk->n", e1[t], h)
        with np.errstate(divide="ignore", invalid="ignore"):
            inv = 1 / det
            to = o[ray] - tri[t, 0]
            x = np.einsum("nk,nk->n", to, h) * inv
            q = np.cross(to, e1[t])
            y = np.einsum("nk,nk->n", d[ray], q) * inv
            far = np.einsum("nk,nk->n", e2[t], q) * inv
            hit = (np.abs(det) > 1e-12) & (x >= 0) & (y >= 0) & (x + y <= 1) & (far > -1e-9) & (far <= reach)
        ray, t, far = ray[hit], t[hit], far[hit]
        order = np.lexsort((t, far, ray))  # El más cercano de cada rayo
        ray, first = np.unique(ray[order], return_index=True)
        for r, n in zip(ray.tolist(), order[first].tolist(), strict=True):
            g, k = float(far[n]), (int(oa[pick[i + r]]), int(ob[kb[t[n]]]))
            if k not in best or g < best[k][0]:
                best[k] = max(g, 0.0), origin[i + r] + way[i + r] * g / 2
    fa, fb, out = shapes.faces(a), shapes.faces(b), []
    rough = _accuracy(shapes, a, b)
    pa, pb = shapes.doc.parts[a], shapes.doc.parts[b]
    brep = shapes.exact(a) and shapes.exact(b)
    for (i, j), (gap, point) in best.items():
        x, y = fa[i] if i < len(fa) else None, fb[j] if j < len(fb) else None
        if x is None or y is None:
            continue
        flat = x.kind == y.kind == "plane" and x.normal is not None and y.normal is not None
        if flat:
            n = shapes.place(pa, x.normal, point=False)
            parallel = float(n @ shapes.place(pb, y.normal, point=False)) < -1 + 1e-6
            if parallel:
                gap = max(float((shapes.place(pb, y.center, point=True) - shapes.place(pa, x.center, point=True)) @ n), 0.0)
            out.append(Gap(a, b, [x.id], [y.id], gap, point, "plane", brep and parallel, 0.0 if brep and parallel else rough))
        else:
            out.append(Gap(a, b, [x.id], [y.id], gap, point, "mesh", False, rough))
    return out


def between(shapes: Shapes, a: str, b: str, reach: float) -> list[Gap]:
    """Todos los huecos menores que `reach` entre dos piezas, del más justo al más holgado, sin repetir un ajuste cilíndrico."""
    pa, pb = shapes.doc.parts[a], shapes.doc.parts[b]
    key = (*remember.placed(shapes.store, pa.geometry, pa.pose), *remember.placed(shapes.store, pb.geometry, pb.pose), float(reach))

    def make() -> list[dict[str, Any]]:
        return [{**vars(g), "a": "", "b": "", "point": g.point.tolist(), "shaft_in": g.shaft_in and "ab"[g.shaft_in == b]} for g in _between(shapes, a, b, reach)]

    return [Gap(**{**g, "a": a, "b": b, "point": np.array(g["point"]), "shaft_in": {"a": a, "b": b}.get(g["shaft_in"])}) for g in remember.recall("huecos", key, make)]


def _between(shapes: Shapes, a: str, b: str, reach: float) -> list[Gap]:
    fits = cylinder_gaps(shapes, a, b, reach)
    known = {(x, y) for g in fits for x in g.faces_a for y in g.faces_b}
    rest = [g for g in surface_gaps(shapes, a, b, reach) if (g.faces_a[0], g.faces_b[0]) not in known]
    return sorted(fits + rest, key=lambda g: g.gap)
