"""Busca por dónde llevar un cable de un pin a otro: rodea las piezas, prefiere ir por dentro y junto a los que ya están.

El espacio se parte en una rejilla con la distancia de cada celda a la pieza más cercana. El camino más corto por ella se suaviza sin acercarse a nada.
Mira las piezas donde están ahora: no sabe por dónde pasará lo que se mueve. Eso lo dice después cables.check.
"""

from __future__ import annotations

import heapq
import math
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field

import numpy as np
from scipy import ndimage
from scipy.spatial import cKDTree

from . import path
from .check import FORK, NODE

CELLS = 1_300_000  # Más celdas no mejoran el camino y tardan
EDGE = 14.0  # mm libres alrededor del conjunto
NEAR = 5.0  # mm: pegado a una pieza todavía cabe, pero cuesta más
MOVES = [(i, j, k) for i in (-1, 0, 1) for j in (-1, 0, 1) for k in (-1, 0, 1) if (i, j, k) != (0, 0, 0)]


@dataclass
class End:
    at: np.ndarray  # punta del pin, mm
    out: np.ndarray  # hacia dónde sale


@dataclass
class Space:
    """Lo que ocupan las piezas."""

    low: np.ndarray
    step: float
    gap: np.ndarray  # mm hasta la pieza más cercana, con signo solo positivo
    open: np.ndarray  # de 0 (encerrado) a 1 (a la intemperie)
    laid: dict[str, tuple[np.ndarray, float]] = field(default_factory=dict)  # eje y diámetro de cada cable puesto
    kept: dict[str, tuple[np.ndarray, float]] = field(default_factory=dict)  # salida de cada pin que aún espera su cable
    near: tuple[cKDTree, np.ndarray] | None = None  # los que estorban al que se está buscando

    @classmethod
    def build(cls, meshes: Iterable[tuple[np.ndarray, np.ndarray]], tick: Callable[[], None] = lambda: None) -> Space:
        meshes = list(meshes)
        low = np.min([v.min(axis=0) for v, _ in meshes], axis=0)
        high = np.max([v.max(axis=0) for v, _ in meshes], axis=0)
        floor = low[2]
        low, high = low - EDGE, high + EDGE
        step = max(1.0, float(np.prod(high - low) / CELLS) ** (1 / 3))
        shape = np.ceil((high - low) / step).astype(int) + 1
        size = int(np.prod(shape))
        count, middle = np.zeros(size), np.zeros((3, size))  # Dónde cae de verdad la superficie dentro de cada celda
        for v, f in meshes:
            tick()
            for spots in _surface(v, f, step * 0.7):
                at = np.ravel_multi_index(tuple(np.round((spots - low) / step).astype(int).T), shape)
                count += np.bincount(at, minlength=size)
                for k in range(3):
                    middle[k] += np.bincount(at, weights=spots[:, k], minlength=size)
        full = (count > 0).reshape(shape)
        nearest = np.ravel_multi_index(tuple(ndimage.distance_transform_edt(~full, return_distances=False, return_indices=True)), shape)
        gap = np.zeros(shape)
        for k in range(3):
            here = (low[k] + np.arange(shape[k]) * step).reshape([-1 if j == k else 1 for j in range(3)])
            gap += (here - (middle[k] / np.maximum(count, 1))[nearest]) ** 2
        gap = np.sqrt(gap) - 0.2
        gap[:, :, : max(0, int((floor - low[2]) / step))] = -1.0  # Por debajo del suelo no se pasa
        # Lo que se ve: sobre todo desde arriba, y algo desde los lados y desde abajo.
        walls = np.zeros(shape, np.float32)
        for axis in range(3):
            below = np.maximum.accumulate(full, axis=axis)
            above = np.flip(np.maximum.accumulate(np.flip(full, axis), axis=axis), axis)
            walls += (0.1 * below + (0.5 if axis == 2 else 0.1) * above).astype(np.float32)
        return cls(low, step, gap, 1 - walls)

    def cell(self, p: np.ndarray) -> tuple[int, int, int]:
        i = np.clip(np.round((p - self.low) / self.step).astype(int), 0, np.array(self.gap.shape) - 1)
        return int(i[0]), int(i[1]), int(i[2])

    def room(self, pts: np.ndarray) -> np.ndarray:
        """mm libres en cada punto hasta una pieza, interpolado."""
        return ndimage.map_coordinates(self.gap, ((np.atleast_2d(pts) - self.low) / self.step).T, order=1, mode="nearest")

    def apart(self, pts: np.ndarray) -> np.ndarray:
        """mm libres en cada punto hasta la funda de otro cable."""
        if self.near is None:
            return np.full(len(pts), np.inf)
        far, i = self.near[0].query(pts)
        return far - self.near[1][i]

    def aside(self, pts: np.ndarray, radius: float) -> np.ndarray:
        """Aparta los puntos que se meten en otro cable, lo justo para ir a su lado."""
        if self.near is None:
            return pts
        far, i = self.near[0].query(pts)
        push = np.clip(radius + 0.12 - (far - self.near[1][i]), 0, None)
        way = pts - self.near[0].data[i]
        return pts + way / np.maximum(far, 1e-3)[:, None] * push[:, None]

    def keep(self, pin: str, end: End, diameter: float) -> None:
        """Guarda el sitio delante de un pin para que otro cable no se lo tape."""
        way = end.out / max(float(np.linalg.norm(end.out)), 1e-9)
        self.kept[pin] = (end.at + way * np.arange(0, 6.5, 0.5)[:, None], diameter)

    def around(self, tips: tuple[np.ndarray, np.ndarray]) -> None:
        """Se queda con los cables que estorban. Los que nacen de la misma punta no cuentan junto a ella: es un empalme."""
        keep, size = [], []
        for line, diameter in self.kept.values():
            if min(np.linalg.norm(line[0] - tip) for tip in tips) > NODE:
                keep.append(line)
                size.append(np.full(len(line), diameter / 2))
        for line, diameter in self.laid.values():
            ok = np.ones(len(line), bool)
            for tip in tips:
                if min(np.linalg.norm(line[0] - tip), np.linalg.norm(line[-1] - tip)) < NODE:
                    ok &= np.linalg.norm(line - tip, axis=1) > FORK
            keep.append(line[ok])
            size.append(np.full(int(ok.sum()), diameter / 2))
        self.near = (cKDTree(np.vstack(keep)), np.concatenate(size)) if keep and sum(map(len, keep)) else None


def _surface(v: np.ndarray, f: np.ndarray, pitch: float) -> Iterable[np.ndarray]:
    """Puntos sobre todos los triángulos, separados como mucho `pitch`."""
    a, b, c = v[f[:, 0]], v[f[:, 1]], v[f[:, 2]]
    long = np.maximum.reduce([np.linalg.norm(b - a, axis=1), np.linalg.norm(c - b, axis=1), np.linalg.norm(a - c, axis=1)])
    parts = np.maximum(1, np.ceil(long / pitch)).astype(int)
    for n in np.unique(parts):
        mine = parts == n
        i, j = np.meshgrid(np.arange(n + 1), np.arange(n + 1), indexing="ij")
        ok = i + j <= n
        u, w = (i[ok] / n)[None, :, None], (j[ok] / n)[None, :, None]
        for some in np.array_split(np.nonzero(mine)[0], max(1, math.ceil(mine.sum() * ok.sum() / 2_000_000))):
            yield (a[some, None] * (1 - u - w) + b[some, None] * u + c[some, None] * w).reshape(-1, 3)


def _leave(space: Space, end: End, need: float, main: np.ndarray, lead: float) -> np.ndarray | None:
    """Un sitio libre saliendo recto del pin, a `lead` mm si se puede para que el cable no se doble al nacer; si no lo hay, el más cercano."""
    way = end.out / max(float(np.linalg.norm(end.out)), 1e-9)
    first, clear = None, False
    for far in np.arange(3.0, 32.0, space.step / 2):
        p = end.at + way * far
        if main[space.cell(p)] and space.gap[space.cell(p)] >= need:
            first = p
            if far >= lead:
                break
        elif first is not None or (clear and space.room(p)[0] < need * 0.5):
            break  # Ya había salido y vuelve a chocar: por ahí no se sigue
        clear = clear or space.room(p)[0] >= need
    if first is not None:
        return first
    c = np.array(space.cell(end.at))
    k = int(20 / space.step)
    lo, hi = np.maximum(c - k, 0), np.minimum(c + k + 1, main.shape)
    free = np.argwhere(main[lo[0]:hi[0], lo[1]:hi[1], lo[2]:hi[2]])
    if not len(free):
        return None
    best = free[int(np.argmin(np.linalg.norm(free + lo - c, axis=1)))] + lo
    return space.low + best * space.step


def _search(cost: np.ndarray, a: tuple[int, int, int], b: tuple[int, int, int]) -> list[tuple[int, int, int]] | None:
    shape = cost.shape
    strides = (shape[1] * shape[2], shape[2], 1)
    flat = cost.ravel()
    index = lambda c: c[0] * strides[0] + c[1] * strides[1] + c[2]  # noqa: E731
    moves = [(index(m), math.sqrt(m[0] ** 2 + m[1] ** 2 + m[2] ** 2)) for m in MOVES]
    start, goal = index(a), index(b)
    cheap = 1.1  # Lo que cuesta de media avanzar: tira hacia el destino sin mirarlo todo. El camino sale casi igual y mucho antes
    best = {start: 0.0}
    before: dict[int, int] = {}
    done = set()
    gx, gy, gz = b
    queue = [(0.0, start)]
    while queue:
        _, i = heapq.heappop(queue)
        if i in done:
            continue
        done.add(i)
        if i == goal:
            out = [i]
            while out[-1] != start:
                out.append(before[out[-1]])
            return [(k // strides[0], k % strides[0] // strides[1], k % strides[1]) for k in reversed(out)]
        g, here = best[i], flat[i]
        for d, length in moves:
            j = i + d
            c = flat[j]
            if c == math.inf or j in done:
                continue
            new = g + length * (here + c) / 2
            if new < best.get(j, math.inf):
                best[j] = new
                before[j] = i
                x, y, z = j // strides[0], j % strides[0] // strides[1], j % strides[1]
                heapq.heappush(queue, (new + cheap * math.sqrt((x - gx) ** 2 + (y - gy) ** 2 + (z - gz) ** 2), j))
    return None


def _guided(cost: np.ndarray, a: tuple[int, int, int], b: tuple[int, int, int]) -> list[tuple[int, int, int]] | None:
    """Primero en una rejilla el doble de gruesa, que dice por qué zona; después el camino fino solo por esa zona."""
    size = np.array(cost.shape) // 2
    free = np.isfinite(cost)
    blocks = lambda x: x[: size[0] * 2, : size[1] * 2, : size[2] * 2].reshape(size[0], 2, size[1], 2, size[2], 2)  # noqa: E731
    count = blocks(free).sum(axis=(1, 3, 5))
    rough = blocks(np.where(free, cost, 0)).sum(axis=(1, 3, 5)) / np.maximum(count, 1)
    rough[count < 4] = np.inf
    ends = [tuple(int(v) for v in np.clip(np.array(x) // 2, 1, size - 2)) for x in (a, b)]
    for x in ends:
        rough[x] = min(rough[x], 3.0)
    for k in range(3):
        rough[(slice(None),) * k + (0,)] = rough[(slice(None),) * k + (-1,)] = np.inf
    way = _search(rough, ends[0], ends[1])
    if way:
        zone = np.zeros(size, bool)
        zone[tuple(np.array(way).T)] = True
        zone = np.kron(ndimage.binary_dilation(zone, np.ones((3, 3, 3)), iterations=2), np.ones((2, 2, 2), bool))
        near = np.full(cost.shape, np.inf)
        inside = tuple(slice(0, n) for n in zone.shape)
        near[inside] = np.where(zone, cost[inside], np.inf)
        near[a], near[b] = cost[a], cost[b]
        if cells := _search(near, a, b):
            return cells
    return _search(cost, a, b)


def find(space: Space, a: End, b: End, diameter: float, bend: float, spare: float = 0.3) -> list[np.ndarray] | None:
    """Puntos del recorrido, del pin `a` al `b`. None si no hay por dónde pasar."""
    need = diameter / 2 + spare
    space.around((a.at, b.at))
    wide = max(need, space.step * 0.88)  # Con menos, un paso en diagonal saltaría al otro lado de una pared
    free = space.gap >= wide
    off = None
    if space.near is not None:
        # Junto a otro cable, mejor; dentro de él, nunca.
        busy = np.ones(space.gap.shape, bool)
        spots = np.clip(np.round((space.near[0].data - space.low) / space.step).astype(int), 0, np.array(busy.shape) - 1)
        busy[tuple(spots.T)] = False
        off = ndimage.distance_transform_edt(busy) * space.step - float(space.near[1].max())
        free &= off >= diameter / 2 + space.step * 0.55
    free[0], free[-1] = False, False
    free[:, 0], free[:, -1], free[:, :, 0], free[:, :, -1] = False, False, False, False
    labels, n = ndimage.label(free, structure=np.ones((3, 3, 3)))
    if not n:
        return None
    main = labels == (1 + int(np.argmax(np.bincount(labels.ravel())[1:])))
    p, q = _leave(space, a, wide, main, bend), _leave(space, b, wide, main, bend)
    if p is None or q is None:
        return None
    cost = 1 + 1.5 * np.clip(1 - space.gap / (diameter + NEAR), 0, 1) + 5 * space.open
    if off is not None:
        cost = np.where(off < diameter * 3 + 2, cost * 0.6, cost)
    cost[~main] = np.inf
    cells = _guided(cost, space.cell(p), space.cell(q))
    if cells is None:
        return None
    middle = [space.low + np.array(c) * space.step for c in cells[1:-1]]
    line = _smooth(space, _even(np.array([a.at, p, *middle, q, b.at]), 1.5), need, diameter / 2)
    return _pick(space, line, need, diameter / 2, bend, float(np.linalg.norm(p - a.at)), float(np.linalg.norm(q - b.at)))


def _even(line: np.ndarray, pitch: float) -> np.ndarray:
    along = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(line, axis=0), axis=1))])
    n = max(2, int(along[-1] / pitch) + 1)
    return np.stack([np.interp(np.linspace(0, along[-1], n), along, line[:, k]) for k in range(3)], axis=1)


def _smooth(space: Space, line: np.ndarray, need: float, radius: float) -> np.ndarray:
    """Tensa la línea sin que nada se le acerque de más. Los dos primeros milímetros de cada punta salen rectos del pin."""
    line = line.copy()
    held = 3 if len(line) > 8 else 1
    start, beside = space.room(line), space.apart(line)
    for _ in range(260):
        new = line.copy()
        new[held:-held] += 0.5 * ((line[held - 1:-held - 1] + line[held + 1:len(line) - held + 1]) / 2 - line[held:-held])
        new[held:-held] = space.aside(new[held:-held], radius)
        room, other = space.room(new), space.apart(new)
        ok = (room >= np.minimum(need + 0.3, start - 0.05)) & (other >= np.minimum(radius + 0.1, beside - 0.02))
        line[ok] = new[ok]
        beside = np.where(ok, np.maximum(beside, np.minimum(other, radius + 0.1)), beside)
        start = np.where(ok, np.maximum(start, np.minimum(room, need + 0.3)), start)
    return line


def _pick(space: Space, line: np.ndarray, need: float, radius: float, bend: float, head: float, tail: float) -> list[np.ndarray]:
    """Los menos puntos con los que la curva sigue sin tocar nada y sin doblarse de más."""
    best: tuple[float, list[np.ndarray]] | None = None
    for pitch in (40.0, 30.0, 22.0, 16.0, 12.0, 9.0, 7.0, 5.0, 3.5, 2.2):
        pts = list(_even(line, pitch))
        c = path.curve(pts)
        if c is None:
            continue
        spots, along = c.sample(0.8)
        # Al salir y al llegar siempre hay pieza: la del propio pin.
        inner = (along > head + 1) & (along < along[-1] - tail - 1)
        short = float(np.clip(need - 0.2 - space.room(spots[inner]), 0, None).max()) if inner.any() else 0.0
        short += float(np.clip(radius - space.apart(spots), 0, None).max())
        tight = c.radius()
        curl = max(0.0, 1 - tight[0] / bend) if tight else 0.0
        score = 4 * short + curl
        if best is None or score < best[0] - 1e-9:
            best = score, pts
        if score < 0.05:
            break
    return best[1] if best else [line[0], line[-1]]


def remember(space: Space, key: str, pts: list[np.ndarray], diameter: float) -> None:
    c = path.curve(pts)
    if c is not None:
        space.laid[key] = (c.sample(0.4)[0], diameter)
