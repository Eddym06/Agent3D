"""Partición convexa exacta de piezas prismáticas: una sección plana extruida, o varias apiladas.

Una pieza prismática tiene una dirección (eje) en la que todas sus caras planas extremas son perpendiculares y su sección no
cambia entre ellas. Se detectan los niveles de esas tapas, se corta la sección en cada tramo y se parte en polígonos convexos
con un error máximo declarado en mm. Cada polígono convexo se extruye a la altura del tramo. Lo que no cumple esa condición
devuelve None y sigue por CoACD. Todo se mide en mm, en los ejes de la geometría.
"""

from __future__ import annotations

import math
from collections import defaultdict
from typing import TYPE_CHECKING

import manifold3d
import numpy as np

if TYPE_CHECKING:
    from ...core.jobs import JobContext
    from .shapes import Solid

PRISM_ERROR = 0.01  # mm: apartamiento máximo de la sección simplificada respecto a la malla
AXIAL_EPS = 0.002  # mm: las tapas se meten un poco para que dos capas apiladas no empiecen en contacto exacto
LEVEL_EPS = 1e-4  # fracción del tamaño: agrupa vértices de una misma cara plana
MAX_AXES = 8  # ejes candidatos que se comprueban de verdad
MAX_LEVELS = 64  # tramos apilados que puede tener una pieza prismática


def _basis(axis: np.ndarray) -> np.ndarray:
    """Filas [u, v, eje] ortonormales y a derechas."""
    d = axis / np.linalg.norm(axis)
    helper = np.array([1.0, 0.0, 0.0]) if abs(d[0]) < 0.9 else np.array([0.0, 1.0, 0.0])
    u = np.cross(helper, d)
    u /= np.linalg.norm(u)
    v = np.cross(d, u)
    return np.vstack([u, v, d])


def _triangles(s: Solid) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    tri = s.vertices[s.faces]
    cross = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    area = np.linalg.norm(cross, axis=1) / 2
    good = area > 1e-12
    cross, area, tri = cross[good], area[good], tri[good]
    return tri, cross / (2 * area[:, None]), area


def _candidate_axes(normals: np.ndarray, areas: np.ndarray, vertices: np.ndarray) -> list[np.ndarray]:
    # Normales agrupadas en rejilla basta: las tapas grandes salen arriba enseguida.
    bins = np.round(normals / 0.02).astype(np.int32)
    _, inverse, counts = np.unique(bins, axis=0, return_inverse=True, return_counts=True)
    sums = np.zeros((len(counts), 3))
    np.add.at(sums, inverse, normals * areas[:, None])
    sizes = np.zeros(len(counts))
    np.add.at(sizes, inverse, areas)
    order = np.argsort(-sizes)[:14]
    top = [sums[i] / np.linalg.norm(sums[i]) for i in order if np.linalg.norm(sums[i]) > 1e-12]
    candidates = list(top)
    for i in range(len(top)):
        for j in range(i + 1, len(top)):
            if abs(float(top[i] @ top[j])) < 0.99:
                c = np.cross(top[i], top[j])
                n = np.linalg.norm(c)
                if n > 1e-6:
                    candidates.append(c / n)
    centered = vertices - vertices.mean(axis=0)
    if len(centered) >= 3:
        _, vecs = np.linalg.eigh(centered.T @ centered)
        candidates += [vecs[:, i] for i in range(3)]
    out: list[np.ndarray] = []
    for candidate in candidates:
        c = candidate / np.linalg.norm(candidate)
        if not any(abs(float(c @ d)) > 0.9999 for d in out):
            out.append(c)
    return out


def _planes(axis: np.ndarray, tri: np.ndarray, normals: np.ndarray, areas: np.ndarray,
            eps: float) -> tuple[float, list[float]] | None:
    """Niveles (coordenada sobre el eje) de las caras planas perpendiculares al eje, y su área total."""
    d = axis
    ad = np.abs(normals @ d)
    idx = np.flatnonzero(ad > 0.9995)
    if not len(idx):
        return None
    z = tri[idx] @ d
    spread = np.ptp(z, axis=1)
    keep = spread <= max(eps * 10, 1e-4)
    idx, z = idx[keep], z[keep]
    if len(idx) < 2:
        return None
    cap_area = float(areas[idx].sum())
    centers = z.mean(axis=1)
    order = np.argsort(centers)
    levels: list[float] = []
    weight: list[float] = []
    for k in order:
        c, a = float(centers[k]), float(areas[idx[k]])
        if levels and abs(c - levels[-1]) <= max(eps, 1e-5):
            total = weight[-1] + a
            levels[-1] = (levels[-1] * weight[-1] + c * a) / total
            weight[-1] = total
        else:
            levels.append(c)
            weight.append(a)
    if not 2 <= len(levels) <= MAX_LEVELS:
        return None
    return cap_area, levels


def _section_error(original: manifold3d.CrossSection, simple: manifold3d.CrossSection) -> float:
    """Más grande de los apartamientos entre dos contornos (mm), en los dos sentidos."""
    def contours(cs: manifold3d.CrossSection) -> list[np.ndarray]:
        return [np.asarray(p, float)[:, :2] for p in cs.to_polygons() if len(p) >= 3]

    def far(a: list[np.ndarray], b: list[np.ndarray]) -> float:
        starts = np.vstack([p for p in b])
        ends = np.vstack([np.roll(p, -1, axis=0) for p in b])
        seg = ends - starts
        long = np.einsum("ij,ij->i", seg, seg)
        long[long < 1e-20] = 1.0
        worst = 0.0
        pts = np.vstack(a)
        for i in range(0, len(pts), 256):
            block = pts[i:i + 256, None, :] - starts[None, :, :]
            t = np.clip(np.einsum("ijk,jk->ij", block, seg) / long[None, :], 0.0, 1.0)
            near = starts[None, :, :] + t[:, :, None] * seg[None, :, :]
            worst = max(worst, float(np.linalg.norm(pts[i:i + 256, None, :] - near, axis=2).min(axis=1).max()))
        return worst

    ca, cb = contours(original), contours(simple)
    if not ca or not cb:
        return math.inf
    return max(far(ca, cb), far(cb, ca))


def _convex_polygons(cs: manifold3d.CrossSection) -> list[np.ndarray] | None:
    """Triangula la sección con Manifold y une triángulos mientras la unión siga siendo convexa."""
    mesh = cs.extrude(1.0).to_mesh()
    points = np.asarray(mesh.vert_properties, float)
    if not len(points):
        return None
    tri = np.asarray(mesh.tri_verts, np.int64)
    low = points[:, 2].min()
    cap = np.all(np.abs(points[tri, 2] - low) < 1e-6, axis=1)
    if not cap.any():
        return None
    xy = points[:, :2]
    tris: list[list[int]] = []
    for t in tri[cap]:
        a, b, c = map(int, t)
        cross = (xy[b, 0] - xy[a, 0]) * (xy[c, 1] - xy[a, 1]) - (xy[b, 1] - xy[a, 1]) * (xy[c, 0] - xy[a, 0])
        if abs(cross) < 1e-11:
            continue
        tris.append([a, c, b] if cross < 0 else [a, b, c])
    if not tris:
        return None

    def cross2(a: np.ndarray, b: np.ndarray, c: np.ndarray) -> float:
        return float((b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0]))

    def convex(poly: list[int]) -> bool:
        n = len(poly)
        return all(cross2(xy[poly[i - 1]], xy[poly[i]], xy[poly[(i + 1) % n]]) >= -1e-7 for i in range(n))

    def clean(poly: list[int]) -> list[int]:
        out = [v for i, v in enumerate(poly) if v != poly[i - 1]]
        changed = True
        while changed and len(out) > 3:
            changed = False
            for i in range(len(out)):
                if abs(cross2(xy[out[i - 1]], xy[out[i]], xy[out[(i + 1) % len(out)]])) < 1e-9:
                    del out[i]
                    changed = True
                    break
        return out

    pieces = [list(t) for t in tris]
    while True:
        edges: dict[tuple[int, int], list[tuple[int, int, int]]] = defaultdict(list)
        for pid, poly in enumerate(pieces):
            for i, a in enumerate(poly):
                b = poly[(i + 1) % len(poly)]
                edges[(a, b) if a < b else (b, a)].append((pid, a, b))
        merged = False
        for entries in edges.values():
            if len(entries) != 2:
                continue
            (p1, a1, b1), (p2, a2, b2) = entries
            if p1 == p2 or a1 == a2 or a1 != b2 or b1 != a2:
                continue
            p, q = pieces[p1], pieces[p2]
            i = p.index(a1)
            if p[(i + 1) % len(p)] != b1:
                continue
            j = q.index(b1)
            if q[(j + 1) % len(q)] != a1:
                continue
            p_rot = [p[(i + 1 + k) % len(p)] for k in range(len(p))]  # b1 ... a1
            q_rot = [q[(j + 1 + k) % len(q)] for k in range(len(q))]  # a1 ... b1
            union = clean(p_rot + q_rot[1:-1])
            if len(union) < 3 or not convex(union):
                continue
            pieces[p1] = union
            pieces.pop(p2)
            merged = True
            break
        if not merged:
            break
    out = [xy[poly] for poly in pieces if len(poly) >= 3]
    return out or None


def _prismatic(s: Solid, error: float = PRISM_ERROR, *, job: JobContext | None = None) -> tuple[list[np.ndarray], float] | None:
    """Devuelve (envolventes convexas en mm, error máximo medido en mm) o None si la pieza no es prismática."""
    if not s.closed or not len(s.faces):
        return None
    man = s.manifold
    if man is None or man.volume() <= 0:
        return None
    tri, normals, areas = _triangles(s)
    if len(tri) < 4:
        return None
    size = float(np.linalg.norm(np.ptp(s.vertices, axis=0)))
    eps = max(size * LEVEL_EPS, 1e-4)
    total_area = float(areas.sum())
    ranked: list[tuple[float, np.ndarray, list[float], float]] = []
    for axis in _candidate_axes(normals, areas, s.vertices):
        got = _planes(axis, tri, normals, areas, eps)
        if got is None:
            continue
        cap_area, levels = got
        if cap_area < max(1e-8, total_area * 1e-6) or levels[-1] - levels[0] < eps * 4:
            continue
        ranked.append((cap_area, axis, levels, float(levels[-1] - levels[0])))
    ranked.sort(key=lambda item: -item[0])
    for _, axis, levels, _ in ranked[:MAX_AXES]:
        if job is not None:
            job.check()
        result = _try_axis(s, man, axis, levels, eps, error)
        if result is not None:
            return result
    return None


def _try_axis(s: Solid, man: manifold3d.Manifold, axis: np.ndarray, levels: list[float],
              eps: float, error: float) -> tuple[list[np.ndarray], float] | None:
    basis = _basis(axis)
    matrix = np.hstack([basis, np.zeros((3, 1))])
    moved = man.transform(matrix)
    volume = float(moved.volume())
    blocks = []
    sections: list[tuple[manifold3d.CrossSection, float, float]] = []
    for low, high in zip(levels, levels[1:], strict=False):
        if high - low <= eps:
            continue
        cs = moved.slice((low + high) / 2)
        if cs.is_empty() or cs.area() <= 1e-9:
            continue
        sections.append((cs, low, high))
        blocks.append(cs.extrude(high - low).translate((0.0, 0.0, float(low))))
    if not sections or not blocks:
        return None
    rebuilt = manifold3d.Manifold.batch_boolean(blocks, manifold3d.OpType.Add)
    apart = float((moved - rebuilt).volume() + (rebuilt - moved).volume())
    # La malla de una curva extruida no es exactamente prismática entre sus anillos de teselado: se admite su pequeño error.
    if apart > max(5e-4 * volume, 0.05):
        return None
    hulls: list[np.ndarray] = []
    worst = 0.0
    for cs, low, high in sections:
        got = None
        for factor in (1.0, 0.5, 0.25, 0.1, 0.02):
            target = error * factor
            simple = cs.simplify(target)
            if simple.is_empty() or simple.num_contour() != cs.num_contour():
                continue
            apart = _section_error(cs, simple)
            if apart > error + 1e-7:
                continue
            polys = _convex_polygons(simple)
            if polys is None:
                continue
            got = (polys, apart, simple.area())
            break
        if got is None:
            return None
        polys, apart, _ = got
        worst = max(worst, apart)
        inset = min(AXIAL_EPS, (high - low) * 0.01)
        worst = max(worst, inset)
        for poly in polys:
            pts = np.asarray(poly, float)
            z0 = np.column_stack([pts, np.full(len(pts), low + inset)])
            z1 = np.column_stack([pts, np.full(len(pts), high - inset)])
            hull = np.vstack([z0, z1]) @ basis  # filas: basis^T * p
            hulls.append(hull)
    return (hulls, worst) if hulls else None
