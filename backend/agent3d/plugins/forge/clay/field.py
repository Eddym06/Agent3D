"""Campo de distancias: para cada punto, a cuántos mm está de la superficie (negativo, dentro).

La forma esculpida es una lista de nodos que se aplican en orden. Cada uno recibe la función de lo anterior y los puntos, y devuelve la distancia nueva:
una masa la funde, un retoque la desplaza o deforma el espacio en el que se pregunta. Todo en mm y en los ejes de la pieza.
"""

from __future__ import annotations

import hashlib
import math
import os
import threading
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from functools import cached_property
from typing import Any

import numpy as np
from manifold3d import Manifold, Mesh64
from scipy.interpolate import PchipInterpolator
from scipy.spatial import cKDTree

Field = Callable[[np.ndarray], np.ndarray]
WORKERS = min(4, os.cpu_count() or 1)  # Trozos que se calculan a la vez
# Puntos que se calculan juntos: vecinos, para saltarse enteras las masas que les quedan lejos. Con trozos pequeños los hilos se pasan el rato
# esperando el candado de Python: con 6000 y seis hilos iba más lento que con uno solo.
CHUNK = 16000


def smin(a: np.ndarray, b: np.ndarray, k: float) -> np.ndarray:
    """Unión con empalme redondo: entre dos paredes a escuadra deja un radio `k` exacto."""
    out = np.minimum(a, b)
    if k > 0:
        near = (a < k) & (b < k)  # Fuera de ahí es la unión corriente
        # Dentro de un cuerpo se cuenta desde su superficie, para que la distancia no se infle con cada empalme. La hondura se
        # junta con una norma alta y no con el mínimo: el mínimo deja por dentro una arista que un hundido sacaría a la luz.
        x, y = a[near], b[near]
        nx, ny = np.maximum(-x, 0), np.maximum(-y, 0)
        inner = -np.sqrt(np.cbrt((nx * nx) ** 3 + (ny * ny) ** 3))
        u, v = np.maximum(k - (x - inner), 0), np.maximum(k - (y - inner), 0)
        out[near] = inner + k - np.sqrt(u * u + v * v)
    return out


def smax(a: np.ndarray, b: np.ndarray, k: float) -> np.ndarray:
    return -smin(-a, -b, k)


def _len(v: np.ndarray) -> np.ndarray:
    return np.sqrt(np.einsum("ij,ij->i", v, v))


def _local(m: tuple[float, ...], p: np.ndarray) -> np.ndarray:
    """Puntos de la pieza en los ejes de una masa. `m` es una matriz rígida 3×4 (puede reflejar), fila a fila."""
    t = np.array(m).reshape(3, 4)
    return (p - t[:, 3]) @ t[:, :3]


def _world(m: tuple[float, ...], p: np.ndarray) -> np.ndarray:
    t = np.array(m).reshape(3, 4)
    return p @ t[:, :3].T + t[:, 3]


def flat(m: np.ndarray) -> tuple[float, ...]:
    return tuple(float(round(x, 9)) for x in np.asarray(m)[:3, :].ravel())


_LAST = threading.local()


def _span(p: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """La caja de un grupo de puntos. El mismo grupo pasa por todas las masas: se calcula una vez."""
    if getattr(_LAST, "points", None) is not p:
        _LAST.points, _LAST.span = p, (p.min(axis=0), p.max(axis=0))
    return _LAST.span


# --- Masas ------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Mass:
    """Un cuerpo simple puesto en su sitio. `lo` y `hi` son su caja en sus ejes y `thin`, su medida más estrecha."""

    at: tuple[float, ...]  # Matriz 3×4 de sus ejes a los de la pieza

    def near(self, p: np.ndarray) -> np.ndarray:  # pragma: no cover - cada masa lo da
        raise NotImplementedError

    def box(self) -> tuple[np.ndarray, np.ndarray]:  # pragma: no cover
        raise NotImplementedError

    @cached_property
    def world(self) -> tuple[np.ndarray, np.ndarray]:
        """Su caja en los ejes de la pieza."""
        return self.bounds()

    def bounds(self) -> tuple[np.ndarray, np.ndarray]:
        lo, hi = self.box()
        corners = np.array([(x, y, z) for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2])])
        w = _world(self.at, corners)
        return w.min(axis=0), w.max(axis=0)

    def distance(self, p: np.ndarray, margin: float | np.ndarray) -> np.ndarray:
        """La distancia, calculada de verdad solo cerca: lejos de su caja vale la distancia a la caja, que nunca es mayor que la real."""
        low, high = self.world
        least, most = _span(p)
        gap = math.dist((0, 0, 0), np.maximum(np.maximum(low - most, least - high), 0))
        if gap > np.max(margin):  # Todo el grupo de puntos queda lejos
            return np.full(len(p), gap)
        q = _local(self.at, p)
        lo, hi = self.box()
        away = _len(np.maximum(np.maximum(lo - q, q - hi), 0))
        near = away < margin
        if near.any():
            away[near] = self.near(q[near])
        return away


@dataclass(frozen=True)
class Ball(Mass):
    r: float = 1.0

    @property
    def thin(self) -> float:
        return 2 * self.r

    def box(self) -> tuple[np.ndarray, np.ndarray]:
        return np.full(3, -self.r), np.full(3, self.r)

    def near(self, p: np.ndarray) -> np.ndarray:
        return _len(p) - self.r


@dataclass(frozen=True)
class Egg(Mass):
    """Elipsoide. La distancia es una aproximación muy buena cerca de la superficie, que es donde se usa."""

    semi: tuple[float, ...] = (1, 1, 1)

    @property
    def thin(self) -> float:
        return 2 * min(self.semi)

    def box(self) -> tuple[np.ndarray, np.ndarray]:
        return -np.array(self.semi), np.array(self.semi)

    def near(self, p: np.ndarray) -> np.ndarray:
        r = np.array(self.semi)
        k0, k1 = _len(p / r), _len(p / (r * r))
        return np.where(k1 > 1e-12, k0 * (k0 - 1) / np.maximum(k1, 1e-12), -min(self.semi))


@dataclass(frozen=True)
class Slab(Mass):
    """Caja: `half` es medio ancho y medio fondo; va de z=`z0` a z=`z1`. `edge` redondea solo las aristas verticales y `r`, todas."""

    half: tuple[float, ...] = (1, 1)
    z: tuple[float, ...] = (0, 1)
    r: float = 0.0
    edge: float = 0.0

    @property
    def thin(self) -> float:
        return min(2 * self.half[0], 2 * self.half[1], self.z[1] - self.z[0])

    def box(self) -> tuple[np.ndarray, np.ndarray]:
        return np.array([-self.half[0], -self.half[1], self.z[0]]), np.array([self.half[0], self.half[1], self.z[1]])

    def near(self, p: np.ndarray) -> np.ndarray:
        mid, hz = (self.z[0] + self.z[1]) / 2, (self.z[1] - self.z[0]) / 2
        if self.edge:
            q = np.abs(p[:, :2]) - np.array(self.half) + self.edge
            side = _len(np.maximum(q, 0)) + np.minimum(q.max(axis=1), 0) - self.edge
            d = np.column_stack([side, np.abs(p[:, 2] - mid) - hz])
        else:
            d = np.abs(p - (0, 0, mid)) - np.array([self.half[0], self.half[1], hz]) + self.r
        return _len(np.maximum(d, 0)) + np.minimum(d.max(axis=1), 0) - self.r


@dataclass(frozen=True)
class Post(Mass):
    """Cilindro o tronco de cono de z=0 a z=`h`."""

    r1: float = 1.0
    r2: float = 1.0
    z: tuple[float, ...] = (0, 1)

    @property
    def thin(self) -> float:
        return min(2 * max(self.r1, self.r2), self.z[1] - self.z[0])

    def box(self) -> tuple[np.ndarray, np.ndarray]:
        r = max(self.r1, self.r2)
        return np.array([-r, -r, self.z[0]]), np.array([r, r, self.z[1]])

    def near(self, p: np.ndarray) -> np.ndarray:
        h = (self.z[1] - self.z[0]) / 2
        q = np.column_stack([np.hypot(p[:, 0], p[:, 1]), p[:, 2] - (self.z[0] + self.z[1]) / 2])
        end, lean = np.array([self.r2, h]), np.array([self.r2 - self.r1, 2 * h])
        ca = np.column_stack([q[:, 0] - np.minimum(q[:, 0], np.where(q[:, 1] < 0, self.r1, self.r2)), np.abs(q[:, 1]) - h])
        cb = q - end + lean * np.clip(((end - q) @ lean) / (lean @ lean), 0, 1)[:, None]
        inside = (cb[:, 0] < 0) & (ca[:, 1] < 0)
        return np.where(inside, -1.0, 1.0) * np.sqrt(np.minimum(np.einsum("ij,ij->i", ca, ca), np.einsum("ij,ij->i", cb, cb)))


def ovals_at(rows: tuple[tuple[float, ...], ...], z: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Medio ancho x, medio ancho y y centro x, y de la piel a esas alturas, y cuánto cambian por mm. Pasa por los óvalos sin salirse entre dos de ellos."""
    table = np.array([(r[0], r[1] / 2, r[2] / 2, *(r[3:] or (0.0, 0.0))) for r in rows], float)
    curve = PchipInterpolator(table[:, 0], table[:, 1:], axis=0)
    z = np.clip(z, table[0, 0], table[-1, 0])
    return curve(z), curve(z, 1)


@dataclass(frozen=True)
class Tower(Mass):
    """Piel lisa por óvalos a varias alturas. Como en `Egg`, la distancia es muy buena junto a la superficie."""

    rows: tuple[tuple[float, ...], ...] = ()

    @property
    def thin(self) -> float:
        return min(self.rows[-1][0] - self.rows[0][0], *(min(max(r[1] for r in self.rows), max(r[2] for r in self.rows)),) * 2)

    def box(self) -> tuple[np.ndarray, np.ndarray]:
        z = np.linspace(self.rows[0][0], self.rows[-1][0], 200)
        now, _ = ovals_at(self.rows, z)
        low, high = (now[:, 2:] - now[:, :2]).min(axis=0), (now[:, 2:] + now[:, :2]).max(axis=0)
        return np.array([*low, z[0]]) - 0.01, np.array([*high, z[-1]]) + 0.01

    def near(self, p: np.ndarray) -> np.ndarray:
        bottom, top = self.rows[0][0], self.rows[-1][0]
        now, lean = ovals_at(self.rows, p[:, 2])
        r, q = now[:, :2], p[:, :2] - now[:, 2:]
        k0, k1 = _len(q / r), _len(q / (r * r))
        side = np.where(k1 > 1e-12, k0 * (k0 - 1) / np.maximum(k1, 1e-12), -r.min(axis=1))
        # Lo que se inclina la pared acorta la distancia.
        u = q / np.maximum(_len(q), 1e-12)[:, None]
        slope = np.einsum("ij,ij->i", u * u, lean[:, :2]) + np.einsum("ij,ij->i", u, lean[:, 2:])
        side = side / np.sqrt(1 + slope * slope)
        d = np.column_stack([side, np.abs(p[:, 2] - (bottom + top) / 2) - (top - bottom) / 2])
        return _len(np.maximum(d, 0)) + np.minimum(d.max(axis=1), 0)


def _cone(p: np.ndarray, a: np.ndarray, b: np.ndarray, r1: float, r2: float) -> np.ndarray:
    """Cápsula de dos radios: la envolvente de la bola de `a` y la de `b`."""
    ba, rr = b - a, r1 - r2
    l2 = float(ba @ ba)
    if l2 <= rr * rr + 1e-12:  # Una bola contiene a la otra
        return _len(p - (a if r1 >= r2 else b)) - max(r1, r2)
    a2, pa = l2 - rr * rr, p - a
    y = pa @ ba
    z = y - l2
    x2 = np.maximum(l2 * (l2 * np.einsum("ij,ij->i", pa, pa) - y * y), 0)  # |pa·l2 − ba·y|²
    y2, z2 = y * y * l2, z * z * l2
    k = math.copysign(rr * rr, rr) * x2 if rr else np.zeros_like(x2)
    out = (np.sqrt(np.maximum(x2 * a2 / l2, 0)) + y * rr) / l2 - r1
    out = np.where(np.sign(y) * a2 * y2 < k, np.sqrt(x2 + y2) / l2 - r1, out)
    return np.where(np.sign(z) * a2 * z2 > k, np.sqrt(x2 + z2) / l2 - r2, out)


def spline(points: np.ndarray, extra: np.ndarray | None, step: float, most: int = 16) -> tuple[np.ndarray, np.ndarray]:
    """Curva suave que pasa por los puntos (Catmull-Rom centrípeta), troceada cada `step` mm. `extra` es lo que acompaña a cada punto (el grosor) y se
    curva igual: así no queda un quiebro en los puntos dados."""
    extra = np.zeros(len(points)) if extra is None else extra
    if len(points) < 2:
        return points, extra
    q = np.column_stack([points, extra])
    ghost = np.vstack([2 * q[0] - q[1], q, 2 * q[-1] - q[-2]])
    out = [q[0]]
    for i in range(len(q) - 1):
        p0, p1, p2, p3 = ghost[i : i + 4]
        t1 = max(float(np.linalg.norm((p1 - p0)[:3])) ** 0.5, 1e-6)
        t2 = t1 + max(float(np.linalg.norm((p2 - p1)[:3])) ** 0.5, 1e-6)
        t3 = t2 + max(float(np.linalg.norm((p3 - p2)[:3])) ** 0.5, 1e-6)
        n = int(min(max(np.ceil(np.linalg.norm((p2 - p1)[:3]) / step), 1), most))
        for j in range(1, n + 1):
            t = t1 + (t2 - t1) * j / n
            a1 = (t1 - t) / t1 * p0 + t / t1 * p1
            a2 = (t2 - t) / (t2 - t1) * p1 + (t - t1) / (t2 - t1) * p2
            a3 = (t3 - t) / (t3 - t2) * p2 + (t - t2) / (t3 - t2) * p3
            b1 = (t2 - t) / t2 * a1 + t / t2 * a2
            b2 = (t3 - t) / (t3 - t1) * a2 + (t - t1) / (t3 - t1) * a3
            out.append((t2 - t) / (t2 - t1) * b1 + (t - t1) / (t2 - t1) * b2)
    out = np.array(out)
    keep = _thin(out, 0.06)
    return out[keep, :3], out[keep, 3]


def _thin(q: np.ndarray, most: float) -> np.ndarray:
    """Los puntos que hacen falta para no apartarse `most` mm de la curva (posición y grosor a la vez)."""
    keep, todo = {0, len(q) - 1}, [(0, len(q) - 1)]
    while todo:
        a, b = todo.pop()
        if b - a < 2:
            continue
        d = q[b] - q[a]
        s = np.clip((q[a + 1 : b] - q[a]) @ d / max(float(d @ d), 1e-300), 0, 1)
        gap = np.linalg.norm(q[a + 1 : b] - q[a] - s[:, None] * d, axis=1)
        i = int(gap.argmax())
        if gap[i] > most:
            keep.add(a + 1 + i)
            todo += [(a, a + 1 + i), (a + 1 + i, b)]
    return np.array(sorted(keep))


@dataclass(frozen=True)
class Limb(Mass):
    """Recorrido con radio variable: cápsulas encadenadas."""

    points: tuple[tuple[float, ...], ...] = ()
    radii: tuple[float, ...] = ()

    @property
    def thin(self) -> float:
        return 2 * max(self.radii)

    def box(self) -> tuple[np.ndarray, np.ndarray]:
        p, r = np.array(self.points), np.array(self.radii)[:, None]
        return (p - r).min(axis=0), (p + r).max(axis=0)

    def near(self, p: np.ndarray) -> np.ndarray:
        points, radii = np.array(self.points), self.radii
        out = np.full(len(p), np.inf)
        # De un grupo de puntos vecinos, solo cuentan los tramos que pueden ser el más cercano a alguno.
        least, most = _span(p)
        middle, half = (least + most) / 2, float(np.linalg.norm(most - least)) / 2
        r2 = np.maximum(np.array(radii[:-1]), np.array(radii[1:]))[:, None]
        low, high = np.minimum(points[:-1], points[1:]) - r2, np.maximum(points[:-1], points[1:]) + r2
        gap = np.linalg.norm(np.maximum(np.maximum(low - most, least - high), 0), axis=1)
        d = points[1:] - points[:-1]
        s = np.clip(np.einsum("ij,ij->i", middle - points[:-1], d) / np.maximum(np.einsum("ij,ij->i", d, d), 1e-300), 0, 1)
        reach = np.linalg.norm(middle - points[:-1] - d * s[:, None], axis=1) - np.minimum(np.array(radii[:-1]), np.array(radii[1:]))
        for i in np.flatnonzero(gap <= max(float(reach.min()) + half, 0.0) + 1e-9):
            a, b, r = points[i], points[i + 1], max(radii[i], radii[i + 1])
            # Solo donde este tramo puede quedar más cerca que los anteriores.
            m = _len(np.maximum(np.maximum(np.minimum(a, b) - r - p, p - np.maximum(a, b) - r), 0)) <= np.maximum(out, 0)
            m |= out < 0
            if m.any():
                out[m] = np.minimum(out[m], _cone(p[m], a, b, radii[i], radii[i + 1]))
        return out


@dataclass(frozen=True)
class Meshed(Mass):
    """Cualquier otra forma del lenguaje (un torneado, un contorno levantado, un engranaje…), a partir de su malla fina."""

    key: str = ""

    def __post_init__(self) -> None:
        if not self.key:
            raise ValueError("falta la clave de la malla")

    @property
    def thin(self) -> float:
        lo, hi = self.box()
        return float((hi - lo).min())

    def box(self) -> tuple[np.ndarray, np.ndarray]:
        tri = MESHES[self.key].triangles
        return tri.reshape(-1, 3).min(axis=0), tri.reshape(-1, 3).max(axis=0)

    def near(self, p: np.ndarray) -> np.ndarray:
        return MESHES[self.key].distance(p)


class Surface:
    """Distancia con signo a una malla cerrada: el signo, por número de vueltas; la distancia, a los triángulos más cercanos."""

    def __init__(self, vertices: np.ndarray, triangles: np.ndarray) -> None:
        self.triangles = _pieces(vertices, triangles)
        self.near = Near(self.triangles)
        self.solid = Manifold(Mesh64(vert_properties=vertices.astype(np.float64), tri_verts=triangles.astype(np.uint64)))

    def distance(self, p: np.ndarray) -> np.ndarray:
        best = _closest(p, self.near)
        inside = np.array(self.solid.winding_number(p.astype(np.float64))) != 0
        return np.where(inside, -best, best)


class Near:
    """Unos triángulos preparados para medir distancias: lo que depende solo de ellos se calcula una vez."""

    def __init__(self, tri: np.ndarray) -> None:
        a, b, c = tri[:, 0], tri[:, 1], tri[:, 2]
        self.a, middle = a, tri.mean(axis=1)
        self.radius = np.linalg.norm(tri - middle[:, None], axis=2).max(axis=1)
        n = np.cross(b - a, c - a)
        self.normal = n / np.maximum(_len(n), 1e-300)[:, None]
        self.edges = [(u, v - u, np.cross(self.normal, v - u), np.maximum(np.einsum("ij,ij->i", v - u, v - u), 1e-300)) for u, v in ((a, b), (b, c), (c, a))]
        self.tree = cKDTree(middle)


def _pieces(vertices: np.ndarray, triangles: np.ndarray) -> np.ndarray:
    """Los triángulos. Los largos se parten para que el más cercano esté entre los de centro más cercano."""
    tri = vertices[triangles]
    side = max(float(np.ptp(vertices, axis=0).max()) / 40, 0.8)
    for _ in range(12):
        edges = np.linalg.norm(tri - np.roll(tri, -1, axis=1), axis=2)
        long = edges.max(axis=1) > side
        if not long.any() or len(tri) > 150_000:
            break
        t = tri[long]
        k = edges[long].argmax(axis=1)
        i = np.arange(len(t))
        a, b, c = t[i, k], t[i, (k + 1) % 3], t[i, (k + 2) % 3]
        m = (a + b) / 2
        tri = np.vstack([tri[~long], np.stack([a, m, c], 1), np.stack([m, b, c], 1)])
    return tri


def _closest(p: np.ndarray, near_to: Near) -> np.ndarray:
    """La distancia de cada punto a los triángulos, mirando los de centro más cercano.

    Un triángulo no puede quedar más cerca que su centro menos su radio: si eso ya no mejora lo encontrado, no se calcula. Sale lo mismo con
    dos o tres triángulos por punto en vez de dieciséis."""
    k = min(16, len(near_to.a))
    gap, near = near_to.tree.query(p, k=k)
    gap, near = gap.reshape(len(p), k), near.reshape(len(p), k)
    best = np.full(len(p), np.inf)
    least = gap - near_to.radius[near]
    for j in range(k):
        todo = np.flatnonzero(least[:, j] < best)
        if len(todo):
            best[todo] = np.minimum(best[todo], _to_triangle(p[todo], near_to, near[todo, j]))
    return best


def _to_triangle(p: np.ndarray, near_to: Near, which: np.ndarray) -> np.ndarray:
    """La distancia de cada punto a su triángulo: dentro, al plano; fuera, a la arista más cercana."""
    n = near_to.normal[which]
    high = np.einsum("ij,ij->i", p - near_to.a[which], n)
    inside = np.ones(len(p), bool)
    edge = np.full(len(p), np.inf)
    for corner, way, side, long in near_to.edges:
        q, d = p - corner[which], way[which]
        inside &= np.einsum("ij,ij->i", q, side[which]) >= 0
        t = np.clip(np.einsum("ij,ij->i", q, d) / long[which], 0, 1)
        w = q - d * t[:, None]
        edge = np.minimum(edge, np.einsum("ij,ij->i", w, w))
    return np.where(inside, np.abs(high), np.sqrt(edge))


MESHES: dict[str, Surface] = {}


def meshed(vertices: np.ndarray, triangles: np.ndarray, at: tuple[float, ...]) -> Meshed:
    key = hashlib.sha1(vertices.round(6).tobytes() + triangles.tobytes()).hexdigest()
    if key not in MESHES:
        while len(MESHES) >= 32:
            MESHES.pop(next(iter(MESHES)))
        MESHES[key] = Surface(vertices, triangles)
    return Meshed(at, key)


class Hollow:
    """El hueco de una pieza: lo que queda a más de `wall` de su piel. Por las caras planas abiertas sale recto hacia fuera."""

    def __init__(self, vertices: np.ndarray, triangles: np.ndarray, wall: float, open_: np.ndarray, planes: list[tuple[np.ndarray, np.ndarray]]) -> None:
        self.wall, self.out, self.planes = wall, 0.9 * wall, planes
        self.solid = Manifold(Mesh64(vert_properties=vertices.astype(np.float64), tri_verts=triangles.astype(np.uint64)))
        self.near = Near(_pieces(vertices, triangles[~open_]))
        self.lo, self.hi = vertices.min(axis=0) - self.out, vertices.max(axis=0) + self.out

    def _inside(self, p: np.ndarray) -> np.ndarray:
        return np.array(self.solid.winding_number(p.astype(np.float64))) != 0

    def distance(self, p: np.ndarray) -> np.ndarray:
        room, cap = self._inside(p), np.full(len(p), -np.inf)
        for spot, normal in self.planes:
            high = (p - spot) @ normal
            over = ~room & (high >= 0) & (high < 2 * self.out)
            if over.any():
                mine = np.flatnonzero(over)[self._inside(p[over] - normal * (high[over] + 1e-3)[:, None])]
                room[mine] = True
                cap[mine] = np.maximum(cap[mine], high[mine] - self.out)
        d = _closest(p, self.near)
        return np.maximum(self.wall + np.where(room, -d, d), cap)


HOLLOWS: dict[str, Hollow] = {}


@dataclass(frozen=True)
class Cavity(Mass):
    key: str = ""

    @property
    def thin(self) -> float:
        return HOLLOWS[self.key].wall

    def box(self) -> tuple[np.ndarray, np.ndarray]:
        return HOLLOWS[self.key].lo, HOLLOWS[self.key].hi

    def near(self, p: np.ndarray) -> np.ndarray:
        return HOLLOWS[self.key].distance(p)


# --- Zonas ------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Zone:
    """Dónde actúa un retoque: un punto o un recorrido, y un radio."""

    path: tuple[tuple[float, ...], ...]
    r: float
    normals: tuple[tuple[float, ...], ...] = ()  # La normal de la superficie junto a cada punto, si hace falta

    def far(self, p: np.ndarray) -> bool:
        """¿Todo este grupo de puntos queda fuera de la zona?"""
        least, most = _span(p)
        pts = np.array(self.path)
        return bool(np.any(least > pts.max(axis=0) + self.r) or np.any(most < pts.min(axis=0) - self.r))

    def distance(self, p: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        """Distancia de cada punto al recorrido y el punto del recorrido más cercano."""
        pts = np.array(self.path)
        near = np.broadcast_to(pts[0], p.shape).copy()
        best = _len(p - near)
        for a, b in zip(pts[:-1], pts[1:], strict=False):
            d = b - a
            s = np.clip((p - a) @ d / max(float(d @ d), 1e-300), 0, 1)
            q = a + s[:, None] * d
            gap = _len(p - q)
            closer = gap < best
            best[closer], near[closer] = gap[closer], q[closer]
        return best, near

    def normal(self, near: np.ndarray) -> np.ndarray:
        """La normal en cada punto del recorrido, repartida entre los dos extremos de su tramo: a saltos dejaría rayas."""
        pts, normals = np.array(self.path), np.array(self.normals)
        out = np.broadcast_to(normals[0], near.shape).copy()
        best = _len(near - pts[0])
        for i in range(len(pts) - 1):
            d = pts[i + 1] - pts[i]
            s = np.clip((near - pts[i]) @ d / max(float(d @ d), 1e-300), 0, 1)[:, None]
            gap = _len(near - pts[i] - s * d)
            closer = gap <= best
            best[closer] = gap[closer]
            mixed = normals[i] * (1 - s[closer]) + normals[i + 1] * s[closer]
            out[closer] = mixed / np.maximum(_len(mixed), 1e-300)[:, None]
        return out

    def across(self, p: np.ndarray) -> np.ndarray:
        """Como `soft`, pero el radio se mide a lo largo de la superficie: así en el centro se mueve justo lo escrito."""
        if self.far(p):
            return np.zeros(len(p))
        d, near = self.distance(p)
        out = np.zeros(len(p))
        m = d < self.r
        v, n = p[m] - near[m], self.normal(near[m])
        h = np.einsum("ij,ij->i", v, n)
        t = np.clip(_len(v - n * h[:, None]) / self.r, 0, 1)
        deep = np.clip((d[m] / self.r - 0.65) / 0.35, 0, 1)  # Llega a cero justo en el borde de la zona: sin escalón
        out[m] = (1 - t * t) ** 2 * (1 - deep * deep * (3 - 2 * deep))
        return out

    def soft(self, p: np.ndarray) -> np.ndarray:
        """1 en el centro y 0 en el borde, sin escalón ni quiebro."""
        if self.far(p):
            return np.zeros(len(p))
        d, _ = self.distance(p)
        t = np.clip(d / self.r, 0, 1)
        return (1 - t * t) ** 2

    def plateau(self, p: np.ndarray) -> np.ndarray:
        """1 en el 60 % central y caída suave hasta el borde."""
        if self.far(p):
            return np.zeros(len(p))
        d, _ = self.distance(p)
        t = np.clip((d / self.r - 0.6) / 0.4, 0, 1)
        return 1 - t * t * (3 - 2 * t)

    def calm(self, p: np.ndarray) -> np.ndarray:
        """Como `plateau`, pero con la caída de primera y segunda derivada nulas en el borde: no deja ondas."""
        if self.far(p):
            return np.zeros(len(p))
        d, _ = self.distance(p)
        t = np.clip((d / self.r - 0.6) / 0.4, 0, 1)
        return 1 - t**3 * (10 - 15 * t + 6 * t * t)

    def ridge(self, p: np.ndarray) -> np.ndarray:
        """1 en el recorrido y cae a cero con suavidad: el filo de `pinch`. Mide a lo largo de la superficie, no hacia fuera."""
        if self.far(p):
            return np.zeros(len(p))
        d, near = self.distance(p)
        out = np.zeros(len(p))
        m = d < self.r
        if m.any():
            v, n = p[m] - near[m], self.normal(near[m])
            h = np.einsum("ij,ij->i", v, n)
            t = np.clip(_len(v - n * h[:, None]) / self.r, 0, 1)
            out[m] = (1 - t * t) ** 3
        return out


# --- Nodos ------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Node:
    step: str
    grow: float = 0.0  # Cuánto puede sacar la superficie hacia fuera
    ripple: float = 0.0  # Cuánto puede cambiar el campo por mm, además de 1: avisa al muestreo

    def apply(self, before: Field, p: np.ndarray, margin: float) -> np.ndarray:  # pragma: no cover
        raise NotImplementedError


@dataclass(frozen=True)
class Blend(Node):
    """Suma o resta una masa. Con simetría, `masses` lleva la masa y su reflejo, que se funden entre sí antes."""

    masses: tuple[Mass, ...] = ()
    k: float = 0.0
    carve: bool = False

    def own(self, p: np.ndarray, margin: float | np.ndarray) -> np.ndarray:
        d = self.masses[0].distance(p, margin)
        for m in self.masses[1:]:
            d = smin(d, m.distance(p, margin), self.k)
        return d

    def apply(self, before: Field, p: np.ndarray, margin: float) -> np.ndarray:
        f = before(p)
        # Una masa solo cambia algo donde llega a menos del empalme o queda más cerca que lo que ya hay: lo demás no se calcula.
        d = self.own(p, np.maximum(self.k, np.minimum(-f if self.carve else f, margin)) + 1e-6)
        return smax(f, -d, self.k) if self.carve else smin(f, d, self.k)


@dataclass(frozen=True)
class Offset(Node):
    """Infla (`by` > 0) o hunde (`by` < 0) a lo largo de la normal."""

    zones: tuple[Zone, ...] = ()
    by: float = 0.0

    def apply(self, before: Field, p: np.ndarray, margin: float) -> np.ndarray:
        w = self.zones[0].across(p)
        for z in self.zones[1:]:
            w = np.maximum(w, z.across(p))
        return before(p) - self.by * w


@dataclass(frozen=True)
class Warp(Node):
    """Deforma: se pregunta a lo anterior en otro punto. `pull` mueve en una dirección y `pinch`, hacia el recorrido."""

    zones: tuple[Zone, ...] = ()
    moves: tuple[tuple[float, ...], ...] = ()  # pull: el vector de cada zona
    by: float = 0.0  # pinch

    def apply(self, before: Field, p: np.ndarray, margin: float) -> np.ndarray:
        shift, total, most = np.zeros_like(p), np.zeros(len(p)), np.zeros(len(p))
        for i, z in enumerate(self.zones):
            w = z.soft(p)
            if not w.any():
                continue
            if self.moves:
                v = -np.broadcast_to(np.array(self.moves[i]), p.shape)
            else:
                d, near = z.distance(p)
                n = z.normal(near)
                v = p - near
                v = v - n * np.einsum("ij,ij->i", v, n)[:, None]  # Solo a lo largo de la superficie
                v *= (self.by / np.maximum(_len(v), 0.35 * z.r))[:, None]
            shift += v * w[:, None]
            total += w
            most = np.maximum(most, w)
        shift *= (most / np.maximum(total, 1e-300))[:, None]
        return before(p + shift)


def _around(pairs: int) -> np.ndarray:
    """Puntos repartidos por una bola de radio 1, en parejas opuestas: así una cara plana no se mueve. A distintas distancias del centro,
    para que una arista viva no deje anillos."""
    k = np.arange(pairs) + 0.5
    z, turn = 1 - k / pairs, k * math.pi * (3 - math.sqrt(5)) * 2
    far = 0.55 + 0.65 * ((np.arange(pairs) * 0.618034) % 1.0)
    flat = np.sqrt(1 - z * z)
    half = np.stack([flat * np.cos(turn), flat * np.sin(turn), z], axis=1) * far[:, None]
    return np.vstack([half, -half])


_SPHERE = _around(20)
_GRADE = 1.0  # Radio de la bola del promedio por cada mm de redondeo (medido: pedir 4 mm en un cubo deja 4,0)


@dataclass(frozen=True)
class Smooth(Node):
    """Redondea con radio `by`: promedia la distancia alrededor, sin ondas en el borde de la zona."""

    zones: tuple[Zone, ...] = ()
    by: float = 1.0
    every: bool = False  # Toda la pieza, sin zona

    def apply(self, before: Field, p: np.ndarray, margin: float) -> np.ndarray:
        out = before(p)
        if self.every:
            w = np.ones(len(p))
        else:
            w = self.zones[0].calm(p)
            for z in self.zones[1:]:
                w = np.maximum(w, z.calm(p))
        # Una arista o un rincón se mueven como mucho un tercio del radio: más lejos no hace falta. Se apaga poco a poco para no dejar un escalón.
        w = w * np.clip((0.8 - np.abs(out) / self.by) / 0.25, 0, 1)
        m = w > 0
        if m.any():
            span = _GRADE * self.by
            q = (p[m][None] + _SPHERE[:, None] * span).reshape(-1, 3)
            mean = before(q).reshape(len(_SPHERE), -1).mean(axis=0)
            out[m] += w[m] * (mean - out[m])
        return out


@dataclass(frozen=True)
class Pinch(Node):
    """Levanta un filo suave a lo largo de la zona: 1 en el recorrido y cae a cero sin dientes."""

    zones: tuple[Zone, ...] = ()
    by: float = 1.0

    def apply(self, before: Field, p: np.ndarray, margin: float) -> np.ndarray:
        out = before(p)
        for z in self.zones:
            w = z.ridge(p)
            m = w > 0
            if m.any():
                out[m] -= self.by * w[m]
        return out


@dataclass(frozen=True)
class Flatten(Node):
    """Lleva la superficie a un plano: rebaja lo que sobresale y rellena lo que falta."""

    zones: tuple[Zone, ...] = ()
    planes: tuple[tuple[tuple[float, ...], tuple[float, ...]], ...] = ()  # (punto, normal) de cada zona

    def apply(self, before: Field, p: np.ndarray, margin: float) -> np.ndarray:
        out = before(p)
        for z, (c, n) in zip(self.zones, self.planes, strict=True):
            w = z.plateau(p)
            # A media altura de la zona: el plano solo manda cerca de él, para no tocar la pared de enfrente.
            h = (p - np.array(c)) @ np.array(n)
            t = np.clip((np.abs(h) / z.r - 0.6) / 0.4, 0, 1)
            w = w * (1 - t * t * (3 - 2 * t))
            out = out + w * (h - out)
        return out


@dataclass(frozen=True)
class Texture(Node):
    """Relieve hundido y repetido dentro de una zona: anillos (`ribs`), estrías a lo largo de un eje (`flutes`) o grano (`grain`)."""

    zones: tuple[Zone, ...] = ()
    kind: str = "ribs"
    depth: float = 0.5
    pitch: float = 3.0
    count: int = 0
    frames: tuple[tuple[tuple[float, ...], tuple[float, ...]], ...] = ()  # (origen, eje) de cada zona

    def apply(self, before: Field, p: np.ndarray, margin: float) -> np.ndarray:
        out = before(p)
        for z, (origin, axis) in zip(self.zones, self.frames, strict=True):
            w = z.plateau(p)
            m = w > 0
            if not m.any():
                continue
            q, a = p[m] - np.array(origin), np.array(axis)
            if self.kind == "ribs":
                s = 0.5 - 0.5 * np.cos(2 * math.pi * (q @ a) / self.pitch)
            elif self.kind == "flutes":
                u = np.cross(a, (0, 0, 1) if abs(a[2]) < 0.9 else (1, 0, 0))
                u /= np.linalg.norm(u)
                x, y = q @ u, q @ np.cross(a, u)
                # Cerca del eje los canales se juntan: se apagan antes de quedar como cuchillas.
                room = np.clip(2 * math.pi * np.hypot(x, y) / self.count / (3 * self.depth) - 0.2, 0, 1)
                s = (0.5 - 0.5 * np.cos(self.count * np.arctan2(y, x))) * room * room * (3 - 2 * room)
            else:
                s = _dimples(q / self.pitch)
            out[m] += self.depth * w[m] * s
        return out


def _dimples(q: np.ndarray) -> np.ndarray:
    """Hoyos redondos repartidos sin orden aparente, siempre los mismos: 1 en el centro de uno y 0 entre ellos."""
    base = np.floor(q - 0.5).astype(np.int64)
    best = np.full(len(q), 9.0)
    for off in np.ndindex(2, 2, 2):
        c = base + off
        h = (c[:, 0] * 73856093) ^ (c[:, 1] * 19349663) ^ (c[:, 2] * 83492791)
        jitter = np.stack([((h >> s) & 1023) / 1023 - 0.5 for s in (0, 10, 20)], 1)
        best = np.minimum(best, np.einsum("ij,ij->i", q - (c + 0.5 + 0.5 * jitter), q - (c + 0.5 + 0.5 * jitter)))
    return np.maximum(1 - best / 0.36, 0) ** 2


# --- La forma entera --------------------------------------------------------------------------------


@dataclass(frozen=True)
class Clay:
    """La forma esculpida, sin triangular. Inmutable: cada paso devuelve otra."""

    nodes: tuple[Node, ...]
    detail: float | None = None  # Lado de la celda, en mm. None: según el tamaño

    @cached_property
    def key(self) -> str:
        return hashlib.sha1(repr((self.nodes, self.detail)).encode()).hexdigest()

    @property
    def grow(self) -> float:
        return sum(n.grow for n in self.nodes)

    @property
    def ripple(self) -> float:
        return sum(n.ripple for n in self.nodes)

    def bounds(self) -> tuple[np.ndarray, np.ndarray]:
        boxes = [m.bounds() for n in self.nodes if isinstance(n, Blend) and not n.carve for m in n.masses]
        lo = np.min([b[0] for b in boxes], axis=0)
        hi = np.max([b[1] for b in boxes], axis=0)
        pad = self.grow + 0.42 * max((n.k for n in self.nodes if isinstance(n, Blend)), default=0.0)
        return lo - pad, hi + pad

    def margin(self, cell: float) -> float:
        """Hasta dónde se calcula cada masa de verdad: cerca de la superficie y hasta donde alcanzan el mayor empalme y el mayor redondeo."""
        wide = max((n.by * _GRADE for n in self.nodes if isinstance(n, Smooth)), default=0.0)
        return 6 * cell + 2 * self.grow + 2 + max((n.k for n in self.nodes if isinstance(n, Blend)), default=0.0) + wide

    def value(self, p: np.ndarray, margin: float | None = None) -> np.ndarray:
        p = np.asarray(p, float).reshape(-1, 3)
        margin = self.margin(1.0) if margin is None else margin
        if not len(p):
            return np.zeros(0)
        if len(p) <= CHUNK:
            return self._upto(len(self.nodes), p, margin)
        key = np.floor(p / 10).astype(np.int64)
        order = np.lexsort((key[:, 2], key[:, 1], key[:, 0]))
        out = np.empty(len(p))
        parts = [order[i : i + CHUNK] for i in range(0, len(p), CHUNK)]
        if len(parts) < 2 or WORKERS < 2:
            for part in parts:
                out[part] = self._upto(len(self.nodes), p[part], margin)
            return out
        # Cada trozo es independiente y casi todo es cuenta con matrices, que corre fuera del candado de Python.
        with ThreadPoolExecutor(WORKERS) as pool:
            for part, got in zip(parts, pool.map(lambda part: self._upto(len(self.nodes), p[part], margin), parts), strict=True):
                out[part] = got
        return out

    def _upto(self, n: int, p: np.ndarray, margin: float) -> np.ndarray:
        if n == 0:
            return np.full(len(p), 1e6)
        return self.nodes[n - 1].apply(lambda q: self._upto(n - 1, q, margin), p, margin)

    def gradient(self, p: np.ndarray, step: float, margin: float | None = None) -> tuple[np.ndarray, np.ndarray]:
        """Valor y gradiente, con cuatro consultas en los vértices de un tetraedro."""
        t = np.array([(1, -1, -1), (-1, -1, 1), (-1, 1, -1), (1, 1, 1)], float)
        v = self.value((p[None] + t[:, None] * step).reshape(-1, 3), margin).reshape(4, -1)
        return v.mean(axis=0), (t.T @ v).T / (4 * step)

    def snap(self, p: Any) -> tuple[np.ndarray, np.ndarray, float]:
        """El punto de la superficie más cercano a `p` (aproximado), su normal y la distancia."""
        q = np.asarray(p, float).reshape(1, 3)
        for _ in range(12):
            v, g = self.gradient(q, 0.05, 1e9)
            q = q - g * (v / np.maximum(np.einsum("ij,ij->i", g, g), 0.05))[:, None]
        _, g = self.gradient(q, 0.05, 1e9)
        n = g[0] / max(float(np.linalg.norm(g[0])), 1e-12)
        return q[0], n, float(np.linalg.norm(q[0] - np.asarray(p, float)))
