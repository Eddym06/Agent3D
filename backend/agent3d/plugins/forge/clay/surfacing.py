"""Del campo de distancias a triángulos.

Se muestrea en una rejilla alineada con el origen (así lo simétrico sale simétrico), solo donde puede haber superficie, y se pone un vértice por celda
(dos o más si la celda corta trozos separados) y un cuadrilátero por cada arista que cambia de signo. Después los vértices se llevan a la superficie.
"""

from __future__ import annotations

import numpy as np
from manifold3d import Error, Manifold, Mesh64
from scipy.spatial import cKDTree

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


def crease(clay: Clay, vertices: np.ndarray, triangles: np.ndarray, cell: float) -> np.ndarray:
    """Lleva a la arista viva los vértices que caen a su lado: si no, el borde de una tapa sale en dientes de sierra.

    El sitio es donde se cortan los planos de los vértices vecinos. Un canto redondeado también junta normales distintas; se distingue mirando
    un paso a cada lado: en la arista viva la normal salta y en el redondeo apenas cambia."""
    ends = np.vstack([triangles[:, [0, 1]], triangles[:, [1, 2]], triangles[:, [2, 0]]])
    i, j = ends[:, 0], ends[:, 1]
    margin, step = clay.margin(cell), 0.02 * cell
    value, g = clay.gradient(vertices, step, margin)
    long = np.linalg.norm(g, axis=1)
    n = g / np.maximum(long, 1e-9)[:, None]
    least = np.ones(len(vertices))
    np.minimum.at(least, i, np.einsum("ij,ij->i", n[i], n[j]))
    who = np.flatnonzero(least < 0.77)  # Vecinos que miran a más de 40° uno de otro
    if not len(who):
        return vertices
    at = np.full(len(vertices), -1)
    at[who] = np.arange(len(who))
    use = (long[j] > 0.9) & (at[i] >= 0)
    i, j = np.concatenate([i[use], who]), np.concatenate([j[use], who])
    high = np.einsum("ij,ij->i", vertices[j] - vertices[i], n[j]) - value[j] / np.maximum(long[j], 0.1)
    a, b = np.zeros((len(who), 3, 3)), np.zeros((len(who), 3))
    np.add.at(a, at[i], n[j][:, :, None] * n[j][:, None, :])
    np.add.at(b, at[i], n[j] * high[:, None])
    many = np.bincount(at[i], minlength=len(who))
    w, u = np.linalg.eigh(a / many[:, None, None])
    move = np.einsum("nij,nj,nkj,nk->ni", u, np.where(w > 0.06, 1 / np.maximum(w, 1e-9), 0), u, b / many[:, None])
    near = np.linalg.norm(move, axis=1) < 0.55 * cell  # Más lejos es de otra celda: se amontonarían
    who, to = who[near], vertices[who[near]] + move[near]
    if not len(who):
        return vertices
    aside = u[near][:, :, 1] * 0.05 * cell  # De una cara a la otra
    _, g = clay.gradient(np.vstack([to - aside, to + aside]), step, margin)
    one, two = g.reshape(2, -1, 3)
    jump = np.einsum("ij,ij->i", one, two) < 0.87 * np.linalg.norm(one, axis=1) * np.linalg.norm(two, axis=1)  # Más de 30°
    good = jump & (np.abs(clay.value(to, margin)) < 0.05 * cell)
    out = vertices.copy()
    out[who[good]] = to[good]
    return out


def turn(clay: Clay, v: np.ndarray, triangles: np.ndarray, cell: float, seen: list[np.ndarray] | None = None, still: np.ndarray | None = None) -> np.ndarray:
    """Gira las aristas que se apartan de la superficie: de las dos maneras de partir cada par de triángulos, la que mejor la sigue.
    `seen` guarda lo medido de una vez para la siguiente, con los vértices que tenía: solo se repite donde alguno se ha movido. `still`: vértices cuyas
    aristas no se giran."""
    t, margin, count = triangles.copy(), clay.margin(cell), len(v)
    known, off = np.zeros(0, np.int64), np.zeros(0)  # Lo que ya se midió en el medio de cada arista
    if seen:
        same = (seen[2] == v).all(axis=1)
        keep = same[seen[0] // count] & same[seen[0] % count]
        known, off = seen[0][keep], seen[1][keep]

    def apart(key: np.ndarray) -> np.ndarray:
        nonlocal known, off
        fresh = np.setdiff1d(key, known)
        if len(fresh):
            got = np.abs(clay.value((v[fresh // count] + v[fresh % count]) / 2, margin))
            known, off = np.concatenate([known, fresh]), np.concatenate([off, got])
            order = np.argsort(known)
            known, off = known[order], off[order]
            if seen is not None:
                seen[:] = [known, off, v]
        return off[np.searchsorted(known, key)]

    for _ in range(8):
        n = np.cross(v[t[:, 1]] - v[t[:, 0]], v[t[:, 2]] - v[t[:, 0]])
        area = np.linalg.norm(n, axis=1)
        half = np.vstack([t[:, [0, 1]], t[:, [1, 2]], t[:, [2, 0]]])
        key = half.min(axis=1) * count + half.max(axis=1)
        order = np.argsort(key, kind="stable")
        key = key[order]
        if len(key) % 2 or (key[::2] != key[1::2]).any() or (key[1:-1:2] == key[2::2]).any():
            return t  # Una arista de cuatro caras: no se sabe qué par es
        i, j = order[::2], order[1::2]
        across, face = np.concatenate([t[:, 2], t[:, 0], t[:, 1]]), np.tile(np.arange(len(t)), 3)
        f1, f2 = face[i], face[j]
        bent = np.einsum("ij,ij->i", n[f1], n[f2]) < 0.9986 * area[f1] * area[f2]  # Más de 3°
        a, b, c, d, f1, f2, old = half[i, 0][bent], half[i, 1][bent], across[i][bent], across[j][bent], f1[bent], f2[bent], key[::2][bent]
        new = np.minimum(c, d) * count + np.maximum(c, d)
        n1, n2 = np.cross(v[a] - v[c], v[d] - v[c]), np.cross(v[b] - v[d], v[c] - v[d])
        both = n[f1] + n[f2]
        small = np.minimum(np.linalg.norm(n1, axis=1), np.linalg.norm(n2, axis=1)) > np.minimum(0.045 * cell**2, 0.5 * np.minimum(area[f1], area[f2]))
        fine = small & (c != d) & ~np.isin(new, key) & (np.einsum("ij,ij->i", n1, both) > 0) & (np.einsum("ij,ij->i", n2, both) > 0)
        if still is not None:
            fine &= ~(still[a] | still[b] | still[c] | still[d])
        a, b, c, d, f1, f2, old, new = (x[fine] for x in (a, b, c, d, f1, f2, old, new))
        gain = apart(old) - apart(new)
        better = gain > 0.004 * cell
        if not better.any():
            break
        a, b, c, d, f1, f2, new, gain = (x[better] for x in (a, b, c, d, f1, f2, new, gain))
        # Cada triángulo cambia una vez por vuelta, primero donde más se gana, y no nacen dos aristas iguales.
        place = np.empty(len(a), np.int64)
        place[np.lexsort((new, -gain))] = np.arange(len(a))
        first = np.full(len(t), len(a))
        np.minimum.at(first, f1, place)
        np.minimum.at(first, f2, place)
        go = np.flatnonzero((first[f1] == place) & (first[f2] == place))
        go = go[np.unique(new[go], return_index=True)[1]]
        t[f1[go]], t[f2[go]] = np.stack([c[go], a[go], d[go]], 1), np.stack([d[go], b[go], c[go]], 1)
    return t


def solid_of(vertices: np.ndarray, triangles: np.ndarray) -> Manifold | None:
    m = Manifold(Mesh64(vert_properties=np.ascontiguousarray(vertices, np.float64), tri_verts=np.ascontiguousarray(triangles, np.uint64)))
    return m if m.status() == Error.NoError and m.volume() > 0 else None


def crossed(m: Manifold) -> np.ndarray:
    """Los puntos donde la malla se atraviesa a sí misma."""
    mesh, spots = m.to_mesh64(), []
    crossings(np.asarray(mesh.vert_properties, float)[:, :3], np.asarray(mesh.tri_verts, np.int64), spots=spots)
    return np.vstack(spots) if spots else np.zeros((0, 3))


def folded(m: Manifold) -> bool:
    """¿Se atraviesa la malla a sí misma?"""
    return len(crossed(m)) > 0


def tidied(clay: Clay, vertices: np.ndarray, triangles: np.ndarray, cell: float) -> Manifold | None:
    """El sólido con los bordes repasados. Donde el repaso doble la malla se deshace, y solo ahí: primero el sitio de los vértices y, si no basta, también el
    giro de las aristas, cada vez un poco más lejos."""
    sharp, seen, still = crease(clay, vertices, triangles, cell), [], np.zeros(len(vertices), bool)
    for reach in (1.0, 1.0, 1.5, 2.0, 2.5, 2.5, 3.5):
        out = solid_of(sharp, turn(clay, sharp, triangles, cell, seen, still))
        spots = None if out is None else crossed(out)
        if spots is not None and not len(spots):
            return out
        near = np.ones(len(sharp), bool) if spots is None else np.isfinite(cKDTree(spots).query(vertices, distance_upper_bound=reach * cell)[0])
        if still[near].all() and (sharp[near] == vertices[near]).all():
            return None  # Ya estaba doblada antes de repasarla
        if (sharp[near] == vertices[near]).all():
            still |= near
        sharp = np.where(near[:, None], vertices, sharp)
    return None


def astray(clay: Clay, m: Manifold, cell: float, asked: float) -> float:
    """Qué parte de los triángulos se aparta de la forma un tercio de la celda pedida: ahí la malla se ha saltado algo."""
    mesh = m.to_mesh64()
    v, t = np.asarray(mesh.vert_properties, float)[:, :3], np.asarray(mesh.tri_verts, np.int64)
    return float((np.abs(clay.value(v[t].mean(axis=1), clay.margin(cell))) > asked / 3).mean())


def surface(clay: Clay, cell: float, rounds: int = 2, check: bool = True) -> Manifold:
    """El sólido de malla de la forma, cerrado. `check` mira además que no se atraviese; el borrador del arrastre se lo salta."""
    spare = None  # La primera que vale aunque sus bordes no quedaran bien
    for factor in (1.0, 0.93, 1.09, 0.87, 0.7):  # Una celda que cae mal puede dejar una arista de cuatro caras: se prueba con otra
        if factor < 0.8 and spare is None:
            break
        h = cell * factor
        values, first = sample(clay, h)
        vertices, triangles = nets(values, first, h)
        if len(triangles) > MAX_TRIANGLES:
            if spare is not None:
                break
            raise Wrong(f"salen {len(triangles)} triángulos (tope {MAX_TRIANGLES}).", f"Usa un detail de al menos {cell * (len(triangles) / MAX_TRIANGLES) ** 0.5 * 1.1:.2g} mm.")
        vertices = settle(clay, vertices, triangles, h, rounds)
        if check and (out := tidied(clay, vertices, triangles, h)) is not None:  # El borrador del arrastre se queda sin repasar
            if (off := astray(clay, out, h, cell)) < 1e-3:
                return out
            if spare is None or off < spare[0]:
                spare = off, out  # Una pared de poco más de una celda pierde sus bordes: con otra celda salen
            continue
        out = solid_of(vertices, triangles)
        if out is not None:
            crumbs = all(x.volume() < (2 * cell) ** 3 for x in out.decompose())  # No queda pieza: lo dice mejor quien llama
            if check and not crumbs and folded(out):
                continue  # Manifold puede soldar aristas y dejar la malla doblada sobre sí misma: se prueba otra celda.
            if not check or crumbs:
                return out
            if spare is None:
                spare = 1.0, out
    if spare is not None:
        return spare[1]
    raise Wrong("la forma no da una malla cerrada y sin cruces: hay paredes más finas que el detalle o que se tocan por un punto.",
                "Baja `detail` o engrosa esa zona.")
