"""Huecos orgánicos para aligerar: ventanas de curva suave que dejan entre sí brazos como los de un hueso, por donde pasa la fuerza.

La pared se reparte en celdas alrededor de unos centros, que se separan solos hasta quedar bien repartidos. Cada celda se estira a lo largo de la fuerza que
la cruza, así los brazos siguen su camino en vez de cortarlo. Donde el material trabaja más, el hueco mengua y el brazo engorda, hasta que no hay hueco.
Todo se hace con contornos exactos: entre dos huecos, y hasta cualquier borde, queda siempre al menos el nervio pedido.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
from manifold3d import CrossSection, JoinType

from .ops.shapes import smooth_points

STRETCH = 0.7  # Cuánto se alarga una celda donde toda la fuerza va en una dirección
LEAST = 1.5  # Radio del círculo que ha de caber en un hueco: uno menor no compensa ni se imprime limpio
SPARE = 0.15  # mm que se dejan de más, por lo que se aparte la curva de su contorno
MOST = 48  # Celdas por pared: cada hueco es una línea del diseño


@dataclass
class Force:
    """Lo que trabaja el material, visto sobre el plano de la pared: dónde, cuánto y hacia dónde."""

    at: np.ndarray  # n × 2
    size: np.ndarray  # n
    way: np.ndarray  # n × 2 × 2: su mayor dirección es la de la fuerza, tire o empuje


def force_on(nodes: np.ndarray, moved: np.ndarray, triangles: np.ndarray, stress: np.ndarray, frame: np.ndarray, low: float, thick: float, poisson: float = 0.35) -> Force:
    """La fuerza en las dos caras de una pared, sacada de cuánto se estira cada triángulo. `frame`: u, v y n en columnas."""
    height = nodes @ frame[:, 2] - low
    flat = (np.abs(height) < 0.05) | (np.abs(height - thick) < 0.05)
    tris = triangles[flat[triangles].all(1) & (np.ptp(height[triangles], axis=1) < 0.05)]
    p, d = nodes[tris] @ frame[:, :2], moved[tris] @ frame[:, :2]
    a = np.stack([p[:, 1] - p[:, 0], p[:, 2] - p[:, 0]], 2)
    solid = np.abs(np.linalg.det(a)) > 1e-9
    p, d, a, tris = p[solid], d[solid], a[solid], tris[solid]
    grad = np.stack([d[:, 1] - d[:, 0], d[:, 2] - d[:, 0]], 2) @ np.linalg.inv(a)
    strain = (grad + grad.transpose(0, 2, 1)) / 2
    pull = strain + poisson / (1 - poisson) * np.trace(strain, axis1=1, axis2=2)[:, None, None] * np.eye(2)
    return Force(p.mean(1), stress[tris].mean(1), pull @ pull)


def squeezed(force: Force) -> bool:
    """¿Hay fuerza de verdad en esa pared? Sin ella no puede pandear."""
    return bool(len(force.size) and force.size.max() > 0)


def both(forces: list[Force]) -> Force:
    """Varios estudios a la vez: en cada sitio manda el que más pide, medido contra su propio máximo."""
    top = [max(float(f.size.max(initial=0)), 1e-12) for f in forces]
    size = [max(float(np.trace(f.way, axis1=1, axis2=2).max(initial=0)), 1e-30) for f in forces]
    return Force(np.concatenate([f.at for f in forces]), np.concatenate([f.size / t for f, t in zip(forces, top, strict=True)]),
                 np.concatenate([f.way / t for f, t in zip(forces, size, strict=True)]))


def region(tris: np.ndarray) -> CrossSection:
    """La silueta de unos triángulos."""
    area = (tris[:, 1, 0] - tris[:, 0, 0]) * (tris[:, 2, 1] - tris[:, 0, 1]) - (tris[:, 1, 1] - tris[:, 0, 1]) * (tris[:, 2, 0] - tris[:, 0, 0])
    keep = np.abs(area) > 1e-9
    turned = np.where((area < 0)[:, None, None], tris[:, ::-1], tris)[keep]
    return CrossSection(list(turned)) if len(turned) else CrossSection()


def inside(points: np.ndarray, shape: CrossSection) -> np.ndarray:
    """Qué puntos caen dentro."""
    odd = np.zeros(len(points), bool)
    for ring in shape.to_polygons():
        a, b = np.asarray(ring), np.roll(np.asarray(ring), -1, axis=0)
        x, y = points[:, 0][:, None], points[:, 1][:, None]
        cross = (a[:, 1] > y) != (b[:, 1] > y)
        with np.errstate(divide="ignore", invalid="ignore"):
            hit = cross & (x < a[:, 0] + (y - a[:, 1]) / (b[:, 1] - a[:, 1]) * (b[:, 0] - a[:, 0]))
        odd ^= hit.sum(1) % 2 == 1
    return odd


def mirrors(shape: CrossSection, middle: np.ndarray) -> list[int]:
    """En qué ejes es igual a un lado y al otro."""
    out = []
    for k in (0, 1):
        flip = np.eye(2, 3)
        flip[k] = [-1 if j == k else 0 for j in range(2)] + [2 * middle[k]]
        if (shape - shape.transform(flip)).area() < 0.003 * shape.area():
            out.append(k)
    return out


def _metric(points: np.ndarray, force: Force, reach: float) -> np.ndarray:
    """Con qué vara mide cada centro: a lo largo de la fuerza las distancias cuentan menos y la celda se alarga."""
    out = np.tile(np.eye(2), (len(points), 1, 1))
    if not len(force.at):
        return out
    apart = ((points[:, None] - force.at) ** 2).sum(2)
    weight = np.exp(-apart / (reach * reach))
    way = np.einsum("ij,jkl->ikl", weight, force.way)
    values, axes = np.linalg.eigh(way)
    ok = values[:, 1] > 1e-300
    lean = np.zeros(len(points))
    lean[ok] = 1 - np.sqrt(np.clip(values[ok, 0] / values[ok, 1], 0, 1))
    long = 1 + STRETCH * lean
    return np.einsum("ikl,il,iml->ikm", axes, np.stack([long, 1 / long], 1), axes)


def _spread(shape: CrossSection, size: float, force: Force, even: list[int], middle: np.ndarray) -> tuple[np.ndarray, list[tuple[int, np.ndarray]]]:
    """Los centros: una rejilla de panal que se acomoda al contorno y a la fuerza."""
    x0, y0, x1, y1 = shape.bounds()
    reach = np.array([max(middle[0] - x0, x1 - middle[0]), max(middle[1] - y0, y1 - middle[1])])
    row = size * math.sqrt(3) / 2
    best, score, twins = np.zeros((0, 2)), 0.0, []
    for du, dv in ((0, 0), (0.5, 0), (0, 0.5), (0.25, 0.5)):
        rows, cols = int(reach[1] / row) + 2, int(reach[0] / size) + 2
        spots = np.array([((i + du + 0.5 * (j % 2)) * size, (j + dv) * row) for j in range(-rows, rows + 1) for i in range(-cols, cols + 1)]) + middle
        spots = spots[inside(spots, shape)]
        if not len(spots):
            continue
        pairs = _twins(spots, even, middle, size)
        if (worth := len(spots) * (1.0 if len(pairs) == len(even) else 0.75)) > score:
            best, score, twins = spots, worth, pairs
    if not len(best) or len(best) > MOST:
        return best[:0], []
    step = size / 7
    nx, ny = np.ceil(reach / step).astype(int)
    grid = np.stack(np.meshgrid(np.arange(-nx, nx + 1) * step, np.arange(-ny, ny + 1) * step, indexing="ij"), 2).reshape(-1, 2) + middle
    grid = grid[inside(grid, shape)]
    for _ in range(24):
        metric = _metric(best, force, size)
        d = grid[:, None] - best
        owner = np.einsum("ijk,jkl,ijl->ij", d, metric, d).argmin(1)
        count = np.bincount(owner, minlength=len(best))
        fresh = np.stack([np.bincount(owner, grid[:, k], len(best)) for k in (0, 1)], 1) / np.maximum(count, 1)[:, None]
        fresh = np.where(count[:, None] > 0, fresh, best)
        for k, twin in twins:
            other = fresh[twin].copy()
            other[:, k] = 2 * middle[k] - other[:, k]
            fresh = (fresh + other) / 2
        done = np.abs(fresh - best).max() < size * 0.003
        best = fresh
        if done:
            break
    return best, twins


def _twins(spots: np.ndarray, even: list[int], middle: np.ndarray, size: float) -> list[tuple[int, np.ndarray]]:
    """Cada centro con su reflejo: van juntos y el dibujo sale simétrico."""
    out = []
    for k in even:
        seen = spots.copy()
        seen[:, k] = 2 * middle[k] - seen[:, k]
        apart = ((seen[:, None] - spots) ** 2).sum(2)
        if (np.sqrt(apart.min(1)) < size * 0.05).all():
            out.append((k, apart.argmin(1)))
    return out


def _clip(ring: np.ndarray, point: np.ndarray, normal: np.ndarray) -> np.ndarray:
    """Lo que queda de un polígono convexo al lado de acá de una recta."""
    side = (ring - point) @ normal
    after, far = np.roll(ring, -1, axis=0), np.roll(side, -1)
    out = []
    for a, b, s, t in zip(ring, after, side, far, strict=True):
        if s <= 0:
            out.append(a)
        if (s < 0) != (t < 0) and abs(s - t) > 1e-15:
            out.append(a + (b - a) * (s / (s - t)))
    return np.array(out).reshape(-1, 2)


def _room(shape: CrossSection, most: float) -> float:
    """El radio del mayor círculo que cabe."""
    low, high = 0.0, most
    for _ in range(14):
        middle = (low + high) / 2
        low, high = (low, middle) if shape.offset(-middle, JoinType.Round).is_empty() else (middle, high)
    return low


@dataclass
class Cell:
    ring: np.ndarray  # Su parte del plano: un polígono convexo
    room: float  # Radio del círculo que cabe en ella, ya con el nervio quitado
    work: float  # Lo que trabaja ahí el material


def cells(shape: CrossSection, size: float, rib: float, force: Force) -> list[Cell]:
    """El reparto. `shape` es donde puede haber hueco: la pared sin sus bordes."""
    x0, y0, x1, y1 = shape.bounds()
    middle = np.array([x0 + x1, y0 + y1]) / 2
    spots, twins = _spread(shape, size, force, mirrors(shape, middle), middle)
    if not len(spots):
        return []
    metric, far = _metric(spots, force, size), 4 * size
    out: list[Cell] = []
    of: dict[int, Cell] = {}
    for i, p in enumerate(spots):
        ring = p + np.array([(-far, -far), (far, -far), (far, far), (-far, far)])
        for j in np.argsort(((spots - p) ** 2).sum(1)):
            if j == i or np.linalg.norm(spots[j] - p) > 3.5 * size or len(ring) < 3:
                continue
            ring = _clip(ring, (p + spots[j]) / 2, (metric[i] + metric[j]) @ (spots[j] - p))  # La misma recta vista desde los dos: nunca se pisan
        if len(ring) < 3:
            continue
        room = _room(CrossSection([ring]).offset(-rib / 2 - SPARE, JoinType.Miter) ^ shape, 2 * size)
        if room < LEAST:
            continue
        near = inside(force.at, CrossSection([ring]) ^ shape.offset(rib)) if len(force.at) else np.zeros(0, bool)
        out.append(Cell(ring, room, float(np.quantile(force.size[near], 0.85)) if near.any() else math.inf if len(force.at) else 0.0))
        of[i] = out[-1]
    for _, twin in twins:  # Si trabajan casi igual, la diferencia es de la malla del cálculo y no de la pieza
        for i, a in of.items():
            b = of.get(int(twin[i]))
            if b is not None and a.work != b.work and max(a.work, b.work) < 1.4 * min(a.work, b.work):
                a.work = b.work = max(a.work, b.work)
    return out


def hole(cell: Cell, shape: CrossSection, rib: float, limit: float) -> np.ndarray | None:
    """Los puntos de la curva de un hueco, o None si no queda. Con `limit` baja, los huecos donde se trabaja más menguan y desaparecen."""
    share = min(cell.work / limit, 1.0) if limit > 0 else 1.0
    shrink = cell.room * share * share
    if cell.room - shrink < LEAST:
        return None
    left = CrossSection([cell.ring]).offset(-rib / 2 - SPARE - shrink, JoinType.Miter) ^ shape
    pieces = left.decompose()
    if not pieces:
        return None
    left = max(pieces, key=lambda c: c.area())
    room = _room(left, cell.room + 1)
    if room < LEAST:
        return None
    r = max(0.8 * room, min(LEAST, 0.98 * room))
    smooth = left.offset(-r, JoinType.Round, quality=64).offset(r, JoinType.Round, quality=64)
    ring = np.asarray(max(smooth.decompose(), key=lambda c: c.area()).to_polygons()[0])
    return _curve(ring)


def _curve(ring: np.ndarray) -> np.ndarray | None:
    """Los menos puntos por los que una curva suave sigue ese contorno sin salirse."""
    sides = np.linalg.norm(np.roll(ring, -1, axis=0) - ring, axis=1)
    where = np.concatenate([[0], np.cumsum(sides)])
    closed = np.vstack([ring, ring[:1]])
    whole = CrossSection([ring]).area()
    allowed = CrossSection([ring]).offset(SPARE, JoinType.Round)
    for pull in (0.0, 0.1, 0.3):  # Si se sale por poco, un pelo más pequeño
        for n in (8, 12, 16, 20, 26, 32):
            at = np.linspace(0, where[-1], n, endpoint=False)
            points = np.stack([np.interp(at, where, closed[:, k]) for k in (0, 1)], 1)
            points = np.round(points + (points.mean(0) - points) * pull * 0.1, 2)
            line = CrossSection([smooth_points(points, 12)])
            if (line - allowed).area() < 1e-6 and line.area() > (0.95 - 0.1 * pull) * whole:
                return points
    return None
