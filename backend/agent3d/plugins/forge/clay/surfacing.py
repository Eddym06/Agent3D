"""Del campo de distancias a triángulos.

Se muestrea en una rejilla alineada con el origen (así lo simétrico sale simétrico), solo donde puede haber superficie, y se pone un vértice por celda
(dos o más si la celda corta trozos separados) y un cuadrilátero por cada arista que cambia de signo. Después los vértices se llevan a la superficie.
"""

from __future__ import annotations

import numpy as np
from manifold3d import Error, Manifold, Mesh64

from ...importer.mesh_check import crossings
from ..evaluate import Wrong
from .field import Clay

BLOCK = 4
MAX_GRID, MAX_SAMPLES, MAX_TRIANGLES = 40_000_000, 5_000_000, 400_000
CORNERS = np.array([(i, j, k) for i in (0, 1) for j in (0, 1) for k in (0, 1)])
EDGES = [(a, b) for a in range(8) for b in range(a + 1, 8) if np.abs(CORNERS[a] - CORNERS[b]).sum() == 1]


def _table() -> tuple[np.ndarray, int]:
    """Para cada combinación de esquinas dentro: a qué vértice de la celda va cada arista que cambia de signo."""
    table, most = np.full((256, 12), -1, np.int8), 1
    for mask in range(256):
        inside = [bool(mask >> c & 1) for c in range(8)]
        group = list(range(8))

        def root(x: int, group: list[int] = group) -> int:
            while group[x] != x:
                x = group[x]
            return x

        for a, b in EDGES:
            if inside[a] and inside[b]:
                group[root(a)] = root(b)
        names: dict[int, int] = {}
        for e, (a, b) in enumerate(EDGES):
            if inside[a] != inside[b]:
                table[mask, e] = names.setdefault(root(a if inside[a] else b), len(names))
        most = max(most, len(names))
    return table, most


TABLE, COMPONENTS = _table()


def extent(clay: Clay, cell: float) -> tuple[np.ndarray, np.ndarray]:
    """Primer índice de la rejilla y cuántos puntos tiene en cada dirección."""
    lo, hi = clay.bounds()
    first = np.floor(lo / cell).astype(int) - 2
    count = np.ceil(hi / cell).astype(int) + 3 - first
    # Bloques enteros.
    count = (np.ceil((count - 1) / BLOCK).astype(int) * BLOCK) + 1
    return first, count


def sample(clay: Clay, cell: float) -> tuple[np.ndarray, np.ndarray]:
    """La distancia en cada punto de la rejilla. Lejos de la superficie vale lo que en el centro de su bloque: solo importa su signo."""
    first, count = extent(clay, cell)
    if int(np.prod(count)) > MAX_GRID:
        size = (count - 1) * cell
        raise Wrong(f"la forma mide {size[0]:.0f} × {size[1]:.0f} × {size[2]:.0f} mm y con detail {cell:g} mm no cabe en la rejilla.",
                    f"Usa un detail de al menos {cell * (np.prod(count) / MAX_GRID) ** (1 / 3) * 1.1:.2g} mm.")
    blocks = (count - 1) // BLOCK
    mid = np.stack(np.meshgrid(*[np.arange(n) * BLOCK + BLOCK / 2 for n in blocks], indexing="ij"), -1).reshape(-1, 3)
    margin, half = clay.margin(cell), BLOCK * cell * 3**0.5 / 2
    reach = half * (1.45 + clay.ripple) + cell
    centers = clay.value((mid + first) * cell, margin + half)
    active = (np.abs(centers) <= reach).reshape(blocks)
    values = np.empty(count, np.float32)
    coarse = np.where(centers < 0, -half, half).reshape(blocks).astype(np.float32)
    big = coarse
    for axis in range(3):
        big = np.repeat(big, BLOCK, axis=axis)
    values[:-1, :-1, :-1] = big
    values[-1, :, :] = values[:, -1, :] = values[:, :, -1] = half
    need = np.zeros(count, bool)
    for i, j, k in np.argwhere(active):
        need[i * BLOCK : (i + 1) * BLOCK + 1, j * BLOCK : (j + 1) * BLOCK + 1, k * BLOCK : (k + 1) * BLOCK + 1] = True
    total = int(need.sum())
    if total > MAX_SAMPLES:
        raise Wrong(f"con detail {cell:g} mm hay que calcular {total / 1e6:.1f} millones de puntos (tope {MAX_SAMPLES / 1e6:g}).",
                    f"Usa un detail de al menos {cell * (total / MAX_SAMPLES) ** 0.5 * 1.1:.2g} mm.")
    if not total:
        raise Wrong("la forma no tiene nada: no queda material.", "Revisa lo que se le ha quitado.")
    where = np.argwhere(need)
    values[need] = clay.value((where + first) * cell, margin)
    values[values == 0] = 1e-6
    return values, first


def nets(values: np.ndarray, first: np.ndarray, cell: float) -> tuple[np.ndarray, np.ndarray]:
    """Vértices y triángulos, con la normal hacia fuera."""
    inside = values < 0
    nx, ny, nz = values.shape
    mask = np.zeros((nx - 1, ny - 1, nz - 1), np.uint8)
    for c, (i, j, k) in enumerate(CORNERS):
        mask |= inside[i : nx - 1 + i, j : ny - 1 + j, k : nz - 1 + k].astype(np.uint8) << c
    cells = np.argwhere((mask != 0) & (mask != 255))
    if not len(cells):
        raise Wrong("la forma no tiene nada: no queda material.", "Revisa lo que se le ha quitado.")
    codes = mask[tuple(cells.T)]
    corner = cells[:, None] + CORNERS
    v = values[corner[..., 0], corner[..., 1], corner[..., 2]].astype(float)
    total = np.zeros((len(cells), COMPONENTS, 3))
    many = np.zeros((len(cells), COMPONENTS))
    rows = np.arange(len(cells))
    for e, (a, b) in enumerate(EDGES):
        which = TABLE[codes, e]
        hit = which >= 0
        t = v[hit, a] / (v[hit, a] - v[hit, b])
        point = cells[hit] + CORNERS[a] + np.clip(t, 0.02, 0.98)[:, None] * (CORNERS[b] - CORNERS[a])
        np.add.at(total, (rows[hit], which[hit]), point)
        np.add.at(many, (rows[hit], which[hit]), 1)
    used = many > 0
    index = np.full((len(cells), COMPONENTS), -1)
    index[used] = np.arange(int(used.sum()))
    vertices = (total[used] / many[used][:, None] + first) * cell
    lookup = np.full(mask.shape, -1)
    lookup[tuple(cells.T)] = rows

    triangles = []
    for axis in range(3):
        u, w = (axis + 1) % 3, (axis + 2) % 3
        step = np.eye(3, dtype=int)
        low = inside[tuple(slice(0, -1) if a == axis else slice(None) for a in range(3))]
        high = inside[tuple(slice(1, None) if a == axis else slice(None) for a in range(3))]
        starts = np.argwhere(low != high)
        if not len(starts):
            continue
        quad = []
        for du, dw in ((1, 1), (0, 1), (0, 0), (1, 0)):  # Las cuatro celdas que rodean la arista, en sentido directo
            c = starts - du * step[u] - dw * step[w]
            row = lookup[tuple(c.T)]
            local = np.zeros(3, int)
            local[u], local[w] = du, dw
            a = int(np.flatnonzero((CORNERS == local).all(axis=1))[0])
            b = int(np.flatnonzero((CORNERS == local + step[axis]).all(axis=1))[0])
            quad.append(index[row, TABLE[codes[row], EDGES.index((a, b))]])
        q = np.stack(quad, 1)
        out = inside[tuple(starts.T)]  # Dentro al principio de la arista: la normal va hacia +eje
        q[~out] = q[~out][:, ::-1]
        short = np.linalg.norm(vertices[q[:, 0]] - vertices[q[:, 2]], axis=1) <= np.linalg.norm(vertices[q[:, 1]] - vertices[q[:, 3]], axis=1)
        triangles += [q[short][:, [0, 1, 2]], q[short][:, [0, 2, 3]], q[~short][:, [0, 1, 3]], q[~short][:, [1, 2, 3]]]
    return vertices, np.vstack(triangles)


def settle(clay: Clay, vertices: np.ndarray, triangles: np.ndarray, cell: float, rounds: int) -> np.ndarray:
    """Reparte los vértices por la superficie y los deja sobre ella."""
    edges = np.vstack([triangles[:, [0, 1]], triangles[:, [1, 2]], triangles[:, [2, 0]]])
    degree = np.bincount(edges[:, 0], minlength=len(vertices))[:, None].astype(float)
    margin = clay.margin(cell)
    v = vertices.copy()
    for i in range(rounds + 1):
        value, g = clay.gradient(v, cell * 0.15, margin)
        g2 = np.einsum("ij,ij->i", g, g)
        step = g * (value / np.maximum(g2, 0.25))[:, None]
        length = np.linalg.norm(step, axis=1)
        step *= np.minimum(1, 0.5 * cell / np.maximum(length, 1e-12))[:, None]
        if i < rounds:
            mean = np.stack([np.bincount(edges[:, 0], v[edges[:, 1], k], len(v)) for k in range(3)], 1) / np.maximum(degree, 1)
            slide = mean - v
            n = g / np.sqrt(np.maximum(g2, 1e-12))[:, None]
            slide -= n * np.einsum("ij,ij->i", slide, n)[:, None]
            step -= 0.5 * slide
        v -= step
    return v


def solid_of(vertices: np.ndarray, triangles: np.ndarray) -> Manifold | None:
    m = Manifold(Mesh64(vert_properties=np.ascontiguousarray(vertices, np.float64), tri_verts=np.ascontiguousarray(triangles, np.uint64)))
    return m if m.status() == Error.NoError and m.volume() > 0 else None


def folded(m: Manifold) -> bool:
    """¿Se atraviesa la malla a sí misma?"""
    mesh = m.to_mesh64()
    return bool(crossings(np.asarray(mesh.vert_properties, float)[:, :3], np.asarray(mesh.tri_verts, np.int64))[0])


def surface(clay: Clay, cell: float, rounds: int = 2, check: bool = True) -> Manifold:
    """El sólido de malla de la forma, cerrado. `check` mira además que no se atraviese; el borrador del arrastre se lo salta."""
    for factor in (1.0, 0.93, 1.09, 0.87):  # Una celda que cae mal puede dejar una arista de cuatro caras: se prueba con otra
        h = cell * factor
        values, first = sample(clay, h)
        vertices, triangles = nets(values, first, h)
        if len(triangles) > MAX_TRIANGLES:
            raise Wrong(f"salen {len(triangles)} triángulos (tope {MAX_TRIANGLES}).", f"Usa un detail de al menos {cell * (len(triangles) / MAX_TRIANGLES) ** 0.5 * 1.1:.2g} mm.")
        vertices = settle(clay, vertices, triangles, h, rounds)
        out = solid_of(vertices, triangles)
        if out is not None:
            crumbs = all(x.volume() < (2 * cell) ** 3 for x in out.decompose())  # No queda pieza: lo dice mejor quien llama
            if check and not crumbs and folded(out):
                continue  # Manifold puede soldar aristas y dejar la malla doblada sobre sí misma: se prueba otra celda.
            return out
    raise Wrong("la forma no da una malla cerrada y sin cruces: hay paredes más finas que el detalle o que se tocan por un punto.",
                "Baja `detail` o engrosa esa zona.")
