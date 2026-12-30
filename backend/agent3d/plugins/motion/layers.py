"""Partición convexa por capas: para llantas, neumáticos, tornillos y placas con radios, que no son prismas exactos.

Se corta la pieza en rebanadas perpendiculares a un eje, más finas donde la sección cambia, y cada sección se parte en polígonos
convexos, como en `prismatic`. Donde la sección es convexa en las dos caras de la rebanada, la forma sigue el cono de verdad.
Después se unen los trozos vecinos que juntos siguen siendo casi convexos, empezando por los que menos volumen inventan.
Tarda un segundo o menos. Es aproximada: se mide cuánto sobra y cuánto falta, y si es mucho no se usa. Todo en mm.
"""

from __future__ import annotations

import heapq
import math
from typing import TYPE_CHECKING

import manifold3d
import numpy as np

from .prismatic import _basis, _candidate_axes, _convex_polygons, _planes, _triangles

if TYPE_CHECKING:
    from ...core.jobs import JobContext
    from .shapes import Solid

MOST = 48  # envolventes por pieza: más hacen lenta la física
RAW = 1200  # trozos antes de unirlos
CUT = 0.08  # parte del volumen que puede sobrar o faltar al cortar en capas
CHEAP = 0.02  # lo que se regala al unir para tener menos trozos, aunque ya sean pocos
GOOD = 0.12  # lo que se puede añadir al unir para no pasar de MOST
LIMIT = 0.16  # error total con el que todavía vale: CoACD, en una llanta, inventaba un 60 % tras 45 s
AXES = 3  # ejes que se prueban
Blocks = list[np.ndarray]


def layered(s: Solid, job: JobContext | None = None) -> tuple[Blocks, float] | None:
    """(envolventes, parte del volumen que sobra o falta), o None si por capas no sale bien."""
    man = s.manifold
    if man is None or not s.closed:
        return None
    tri, normals, areas = _triangles(s)
    size = float(np.linalg.norm(np.ptp(s.vertices, axis=0)))
    axes = []
    for axis in _candidate_axes(normals, areas, s.vertices):
        if got := _planes(axis, tri, normals, areas, max(size * 1e-4, 1e-4)):
            axes.append((got[0], axis, got[1]))
    best: tuple[Blocks, float] | None = None
    for _, axis, levels in sorted(axes, key=lambda x: -x[0])[:AXES]:
        for coarse in (0.01, 0.004, 0.0015):  # apartamiento de la sección, en partes del tamaño
            if job:
                job.check()
            if (raw := _along(man, axis, levels, size, size * coarse)) and raw[1] <= CUT:
                blocks = _merge(raw[0], float(man.volume()))
                wrong = _wrong(man, blocks)
                if len(blocks) <= MOST and (best is None or wrong < best[1]):
                    best = blocks, wrong
                break  # Más fino da más trozos y casi lo mismo
        if best and best[1] <= CUT:
            break
    return best if best and best[1] <= LIMIT else None


def _hull(points: np.ndarray) -> manifold3d.Manifold:
    return manifold3d.Manifold.hull_points(points.astype(np.float32))


def _wrong(man: manifold3d.Manifold, blocks: Blocks) -> float:
    rebuilt = manifold3d.Manifold.batch_boolean([_hull(b) for b in blocks], manifold3d.OpType.Add)
    # Lo que sobra más lo que falta, con una sola intersección.
    whole = float(man.volume())
    return max(0.0, whole + float(rebuilt.volume()) - 2 * float((man ^ rebuilt).volume())) / whole


def _merge(blocks: Blocks, volume: float) -> Blocks:
    """Une de dos en dos lo que menos volumen añade, hasta que unir más cambie la forma."""
    alive = {i: (b, b.min(axis=0), b.max(axis=0), float(_hull(b).volume())) for i, b in enumerate(blocks)}
    slop = float(np.ptp(np.vstack(blocks), axis=0).max()) * 1e-4
    queue: list[tuple[float, int, int]] = []

    def offer(i: int, others: list[int]) -> None:
        if not others:
            return
        a, lo, hi, va = alive[i]
        close = ((lo - slop <= np.array([alive[k][2] for k in others])) & (np.array([alive[k][1] for k in others]) - slop <= hi)).all(axis=1)
        for k in np.array(others)[close].tolist():
            b, _, _, vb = alive[k]
            heapq.heappush(queue, (float(_hull(np.vstack([a, b])).volume()) - va - vb, i, k))

    for i in alive:
        offer(i, [k for k in alive if k < i])
    spent, new = 0.0, len(blocks)
    while queue:
        cost, i, k = heapq.heappop(queue)
        if i not in alive or k not in alive:
            continue
        spent += max(cost, 0.0)
        if spent > volume * (GOOD if len(alive) > MOST // 2 else CHEAP):
            break
        both = _corners(np.vstack([alive.pop(i)[0], alive.pop(k)[0]]))
        alive[new] = both, both.min(axis=0), both.max(axis=0), float(_hull(both).volume())
        offer(new, [x for x in alive if x != new])
        new += 1
    return [a[0] for a in alive.values()]


def _corners(points: np.ndarray) -> np.ndarray:
    return np.asarray(_hull(points).to_mesh().vert_properties, float)[:, :3]


def _along(man: manifold3d.Manifold, axis: np.ndarray, levels: list[float], size: float, slack: float) -> tuple[Blocks, float] | None:
    basis = _basis(axis)
    moved = man.transform(np.hstack([basis, np.zeros((3, 1))]))
    volume = float(moved.volume())
    out: Blocks = []

    def cut(low: float, high: float, depth: int) -> bool:
        edge = (high - low) * 0.02
        under, middle, over = (moved.slice(z) for z in (low + edge, (low + high) / 2, high - edge))
        change = max(((under - over).area() + (over - under).area()), 2 * ((under - middle).area() + (middle - under).area())) * (high - low)
        ends = [_polygons(x, slack) for x in (under, over)]
        if ends[0] is not None and ends[1] is not None and len(ends[0]) == len(ends[1]) == 1 and _straight(ends[0][0], ends[1][0], middle):
            blocks = [np.vstack([_raise(ends[0][0], low), _raise(ends[1][0], high)])]
        elif depth and change > volume * CUT / 8:
            half = (low + high) / 2
            return cut(low, half, depth - 1) and cut(half, high, depth - 1)
        else:
            flat = _polygons(middle, slack)
            if flat is None:
                return middle.area() < 1e-6 * size * size
            blocks = [np.vstack([_raise(p, low), _raise(p, high)]) for p in flat]
        out.extend(blocks)
        return len(out) <= RAW

    for low, high in zip(levels, levels[1:], strict=False):
        if high - low > size * 1e-4 and not cut(low, high, 3):
            return None
    if not out:
        return None
    return [b @ basis for b in out], _wrong(moved, out)


def _raise(poly: np.ndarray, z: float) -> np.ndarray:
    return np.column_stack([poly, np.full(len(poly), z)])


def _polygons(cs: manifold3d.CrossSection, slack: float) -> list[np.ndarray] | None:
    simple = cs.simplify(slack)
    return None if simple.is_empty() else _convex_polygons(simple)


def _straight(a: np.ndarray, b: np.ndarray, middle: manifold3d.CrossSection) -> bool:
    """¿La sección de en medio es la media de las dos? Entonces es un cono o un prisma y basta una envolvente."""
    area = float(middle.area())
    mean = manifold3d.CrossSection.hull_points([tuple((p + q) / 2) for p in a for q in b])
    return area > 0 and math.isclose(float(mean.area()), area, rel_tol=0.03)
