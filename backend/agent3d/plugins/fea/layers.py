"""Pieza hecha por capas en una rejilla de cubos: cada capa nace sobre lo ya impreso, encoge, y al final la pieza se suelta de la cama.

Solo hace cuentas: no sabe de plásticos ni de impresoras. Los cubos llevan modos de flexión propios (Wilson), así que dos en el grueso bastan
para doblarse como una viga. Todo lineal; la rigidez no cambia la forma final, solo la tensión. Unidades: mm y MPa.
"""

from __future__ import annotations

import itertools
from collections.abc import Callable
from dataclasses import dataclass

import numpy as np
import scipy.linalg as sl
import scipy.sparse as sp
from scipy.sparse.csgraph import connected_components

THIN = 0.02  # Un cubo con menos material que esto se da por vacío
SAMPLES = 3  # Rayos por lado de cada cubo


@dataclass
class Grid:
    origin: np.ndarray
    cell: np.ndarray  # dx, dy
    levels: np.ndarray  # (nz + 1,) mm sobre la cama: las capas de cubos no son todas igual de altas
    fill: np.ndarray  # (nx, ny, nz) parte del cubo con material, 0..1


@dataclass
class Printed:
    nodes: np.ndarray  # (n, 3) índices enteros en la rejilla
    move: np.ndarray  # (n, 3) mm, ya suelta
    pull: np.ndarray  # (n,) MPa que tira de la cama hacia arriba antes de soltarla; 0 lejos de ella
    pieces: int  # Trozos sin unir: solo se calcula el mayor


def choose(tri: np.ndarray, plane: int, high: int) -> tuple[np.ndarray, np.ndarray]:
    """(lados del cubo en planta, alturas de las capas) para no pasar mucho de `plane` nudos por capa ni de `high` capas. Las caras horizontales
    grandes caen justo entre dos capas: si no, una placa fina saldría más gruesa o más delgada de lo que es."""
    size = np.ptp(tri.reshape(-1, 3), axis=0)
    side = float(np.sqrt(size[0] * size[1] / plane))
    n = [max(2, int(np.ceil(s / side))) for s in size[:2]]
    while (n[0] + 1) * (n[1] + 1) > 1.15 * plane and max(n) > 2:
        n[int(np.argmax(n))] -= 1
    z = tri[:, :, 2] - tri[:, :, 2].min()
    cross = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    flat = np.ptp(z, axis=1) < 1e-3
    heights, where = np.unique(np.round(z[flat].mean(1), 3), return_inverse=True)
    area = np.bincount(where, np.abs(cross[flat, 2]) / 2, len(heights))
    cuts = [0.0]
    for i in np.argsort(-area)[: high // 2]:
        if area[i] > 0.02 * size[0] * size[1] and min(abs(heights[i] - c) for c in (*cuts, size[2])) > 0.02 * size[2]:
            cuts.append(float(heights[i]))
    cuts = sorted([*cuts, float(size[2])])
    target = max(size[2] / high, min(side, size[2] / 6))
    levels = [0.0]
    for low, up in itertools.pairwise(cuts):
        parts = max(2, int(np.ceil((up - low) / target - 1e-6)))
        levels += [low + (up - low) * (i + 1) / parts for i in range(parts)]
    return size[:2] / n, np.array(levels)


def fill(tri: np.ndarray, cell: np.ndarray, levels: np.ndarray) -> Grid:
    """Cuánto material hay en cada cubo. Rayos verticales: cada cara que mira arriba suma lo que tiene debajo y cada una que mira abajo lo resta."""
    low, high = tri.reshape(-1, 3).min(0), tri.reshape(-1, 3).max(0)
    n = (*np.maximum(np.rint((high - low)[:2] / cell).astype(int), 1), len(levels) - 1)
    tall = np.diff(levels)
    step = cell / SAMPLES
    nudge = np.array([0.0131, 0.0173])  # Para que ningún rayo caiga justo en una arista
    p = (tri[:, :, :2] - low[:2]) / step - 0.5 - nudge
    z = tri[:, :, 2] - low[2]
    total = np.zeros((n[0] * SAMPLES, n[1] * SAMPLES, n[2]))
    det = (p[:, 1, 0] - p[:, 0, 0]) * (p[:, 2, 1] - p[:, 0, 1]) - (p[:, 2, 0] - p[:, 0, 0]) * (p[:, 1, 1] - p[:, 0, 1])
    for t in np.flatnonzero(np.abs(det) > 1e-12):
        a, b, c = p[t]
        lo = np.maximum(np.ceil(p[t].min(0)).astype(int), 0)
        hi = np.minimum(np.floor(p[t].max(0)).astype(int), np.array(total.shape[:2]) - 1)
        if (hi < lo).any():
            continue
        x, y = np.meshgrid(np.arange(lo[0], hi[0] + 1), np.arange(lo[1], hi[1] + 1), indexing="ij")
        u = ((x - a[0]) * (c[1] - a[1]) - (c[0] - a[0]) * (y - a[1])) / det[t]
        v = ((b[0] - a[0]) * (y - a[1]) - (x - a[0]) * (b[1] - a[1])) / det[t]
        inside = (u >= 0) & (v >= 0) & (u + v <= 1)
        if not inside.any():
            continue
        height = z[t, 0] + u[inside] * (z[t, 1] - z[t, 0]) + v[inside] * (z[t, 2] - z[t, 0])
        total[x[inside], y[inside]] += np.sign(det[t]) * np.clip(height[:, None] - levels[:-1], 0, tall)
    part = total.reshape(n[0], SAMPLES, n[1], SAMPLES, n[2]).mean((1, 3)) / tall
    return Grid(low, cell, levels, np.clip(part, 0, 1))


def element(cell: np.ndarray, poisson: float) -> tuple[np.ndarray, np.ndarray]:
    """(rigidez 24×24 con módulo 1, fuerzas 24×6 que causa cada encogimiento). Nudos con x el que más corre, luego y, luego z."""
    half = np.asarray(cell) / 2
    lam, mu = poisson / ((1 + poisson) * (1 - 2 * poisson)), 1 / (2 * (1 + poisson))
    law = np.diag([2 * mu] * 3 + [mu] * 3)
    law[:3, :3] += lam
    sign = np.array(list(itertools.product((-1, 1), repeat=3)))[:, ::-1]

    def strain(slope: np.ndarray) -> np.ndarray:
        rows = [np.array([[x, 0, 0], [0, y, 0], [0, 0, z], [y, x, 0], [0, z, y], [z, 0, x]]) for x, y, z in slope]
        return np.hstack(rows)

    uu, ua, aa, load = np.zeros((24, 24)), np.zeros((24, 9)), np.zeros((9, 9)), np.zeros((24, 6))
    for at in itertools.product((-1 / np.sqrt(3), 1 / np.sqrt(3)), repeat=3):
        f = 1 + sign * np.array(at)
        slope = np.stack([sign[:, 0] * f[:, 1] * f[:, 2], sign[:, 1] * f[:, 0] * f[:, 2], sign[:, 2] * f[:, 0] * f[:, 1]], 1) / 8 / half
        b, extra, w = strain(slope), strain(np.diag(-2 * np.array(at) / half)), float(np.prod(half))
        uu += w * b.T @ law @ b
        ua += w * b.T @ law @ extra
        aa += w * extra.T @ law @ extra
        load += w * b.T @ law
    return uu - ua @ np.linalg.solve(aa, ua.T), load


def _spd(a: np.ndarray) -> tuple[np.ndarray, bool]:
    """Factor de Cholesky. Si un voladizo nace suelto no hay quien lo sujete: entonces, y solo entonces, un apoyo flojísimo hace de soporte.
    Ponerlo siempre no vale: en una placa fina sería más rígido que la propia placa al doblarse."""
    size = float(np.trace(a)) / len(a)
    for prop in (1e-13, 1e-7):
        try:
            tried = a.copy()
            tried[np.diag_indices_from(tried)] += prop * size
            return sl.cho_factor(tried, lower=True, overwrite_a=True, check_finite=False)
        except np.linalg.LinAlgError:
            continue
    raise ValueError("una capa no tiene rigidez")


def _slices(k: sp.csr_matrix, force: np.ndarray, plane: np.ndarray, check: Callable[[], None]) -> np.ndarray:
    """Resuelve por rebanadas a lo largo del lado mayor: cada una solo toca a la anterior y a la siguiente."""
    order = [np.flatnonzero(plane == i) for i in range(int(plane.max()) + 1)]
    order = [o for o in order if len(o)]
    kept, right = [], [force[o].copy() for o in order]
    diagonal = k[order[0]][:, order[0]].toarray()
    for i, here in enumerate(order):
        check()
        factor = _spd(diagonal)
        link = k[here][:, order[i + 1]].tocsr() if i + 1 < len(order) else None
        kept.append((factor, link))
        if link is not None:
            right[i + 1] -= link.T @ sl.cho_solve(factor, right[i], check_finite=False)
            diagonal = k[order[i + 1]][:, order[i + 1]].toarray() - link.T @ sl.cho_solve(factor, link.toarray(), check_finite=False)
    out = np.zeros_like(force)
    for i in range(len(order) - 1, -1, -1):
        factor, link = kept[i]
        value = right[i] if link is None else right[i] - link @ out[order[i + 1]]
        out[order[i]] = sl.cho_solve(factor, value, check_finite=False)
    return out


def build(grid: Grid, shrink: np.ndarray, poisson: float, check: Callable[[], None] = lambda: None, progress: Callable[[float], None] = lambda f: None) -> Printed:
    """`shrink`: cuánto encoge en el plano cada capa de cubos (positivo). Las capas nacen con los nudos de abajo ya movidos y los de arriba en su sitio
    del archivo, que es donde pone el plástico la impresora. Bajo un voladizo se supone un soporte."""
    nx, ny, nz = grid.fill.shape
    solid = grid.fill > THIN
    cells = np.argwhere(solid)
    corner = np.array(list(itertools.product((0, 1), repeat=3)))[:, ::-1]
    ids = (cells[:, None, :] + corner) @ np.array([1, nx + 1, (nx + 1) * (ny + 1)])
    names, where = np.unique(ids, return_inverse=True)
    where = where.reshape(ids.shape)
    links = sp.csr_matrix((np.ones(7 * len(where)), (np.repeat(where[:, 0], 7), where[:, 1:].ravel())), shape=(len(names),) * 2)
    pieces, label = connected_components(links, directed=False)
    if pieces > 1:
        main = np.argmax(np.bincount(label[where[:, 0]], grid.fill[solid], pieces))
        only = np.zeros_like(solid)
        only[tuple(cells[label[where[:, 0]] == main].T)] = True
        out = build(Grid(grid.origin, grid.cell, grid.levels, np.where(only, grid.fill, 0)), shrink, poisson, check, progress)
        out.pieces = pieces
        return out
    nodes = np.stack([names % (nx + 1), names // (nx + 1) % (ny + 1), names // ((nx + 1) * (ny + 1))], 1)
    made = [element(np.array([*grid.cell, t]), poisson) for t in np.diff(grid.levels)]
    stiff, load = np.stack([k for k, _ in made])[cells[:, 2]], np.stack([f @ np.array([-1.0, -1, 0, 0, 0, 0]) for _, f in made])
    amount = grid.fill[solid]
    dof = (3 * where[:, :, None] + np.arange(3)).reshape(len(where), 24)
    n = 3 * len(names)
    full = sp.csr_matrix(((amount[:, None, None] * stiff).ravel(), (np.repeat(dof, 24, 1).ravel(), np.tile(dof, (1, 24)).ravel())), shape=(n, n))
    force = np.zeros(n)
    level, layer = np.repeat(nodes[:, 2], 3), cells[:, 2]
    slot = np.zeros(n, int)
    below, top, reduced = np.flatnonzero(level == layer.min()), None, None
    for z in range(int(layer.min()), int(layer.max()) + 1):
        check()
        progress((z - layer.min()) / max(np.ptp(layer) + 1, 1))
        mine = np.flatnonzero(layer == z)
        above = np.flatnonzero(level == z + 1)
        slot[below], slot[above] = np.arange(len(below)), np.arange(len(above))
        lo, hi = slot[dof[mine, :12]], slot[dof[mine, 12:]]
        k, one, pushed = amount[mine], made[z][0], load[z]

        def put(block: np.ndarray, rows: np.ndarray, cols: np.ndarray, shape: tuple[int, int], k: np.ndarray = k) -> np.ndarray:
            at = (np.repeat(rows, 12, 1).ravel(), np.tile(cols, (1, 12)).ravel())
            return sp.csr_matrix(((k[:, None, None] * block).ravel(), at), shape=shape).toarray()

        a00 = put(one[:12, :12], lo, lo, (len(below),) * 2)
        a01 = put(one[:12, 12:], lo, hi, (len(below), len(above)))
        a11 = put(one[12:, 12:], hi, hi, (len(above),) * 2)
        f0 = np.bincount(lo.ravel(), (k[:, None] * pushed[:12] * shrink[z]).ravel(), len(below))
        f1 = np.bincount(hi.ravel(), (k[:, None] * pushed[12:] * shrink[z]).ravel(), len(above))
        if top is None:  # La primera va pegada a la cama
            reduced, right = a11, f1
            force[below] += f0
        else:
            f0, f1 = f0 + a00 @ top, f1 + a01.T @ top
            force[below] += f0
            # Lo que nace en el aire lo sostiene un soporte tan firme como la propia pieza, hasta que se suelta.
            hung = np.flatnonzero(np.diag(reduced) == 0)
            reduced[hung, hung] = float(np.diag(one).mean())
            factor = _spd(reduced + a00)
            right = f1 - a01.T @ sl.cho_solve(factor, f0 + reduced @ top, check_finite=False)
            reduced = a11 - a01.T @ sl.cho_solve(factor, a01, check_finite=False)
        force[above] += f1
        top = sl.cho_solve(_spd(reduced), right, check_finite=False)
        below = above
    # Suelta: tres nudos lejanos quitan los seis movimientos de cuerpo entero sin hacer fuerza, porque lo que queda dentro se equilibra solo.
    spot = positions(nodes, grid)
    a = int(np.argmin(spot.sum(1)))
    b = int(np.argmax(np.linalg.norm(spot - spot[a], axis=1)))
    line = (spot[b] - spot[a]) / np.linalg.norm(spot[b] - spot[a])
    away = spot - spot[a] - ((spot - spot[a]) @ line)[:, None] * line
    c = int(np.argmax(np.linalg.norm(away, axis=1)))
    side = away[c] / np.linalg.norm(away[c])
    hold = 10 * full.diagonal().max()
    pins = sp.lil_matrix((n, n))
    for node, ways in ((a, np.eye(3)), (b, np.array([side, np.cross(line, side)])), (c, np.cross(line, side)[None])):
        pins[3 * node : 3 * node + 3, 3 * node : 3 * node + 3] = hold * ways.T @ ways
    axis = int(np.argmax(np.ptp(nodes, axis=0) / np.maximum(1, np.ptp(nodes, axis=0) == 0)))
    plane = np.repeat(nodes[:, axis], 3)
    freed = full + pins.tocsr()
    move = _slices(freed, force, plane, check)
    move += _slices(freed, force - full @ move, plane, check)
    # Pegada: lo que tira la cama es la fuerza que falta en sus nudos.
    bed = level == layer.min()
    pinned = full + sp.diags(np.where(bed, 1e4 * hold, 0.0)).tocsr()
    stuck = _slices(pinned, force, plane, check)
    react = (full @ stuck - force) * bed
    floor = where[layer == layer.min(), :4]
    area = np.bincount(floor.ravel(), np.repeat(amount[layer == layer.min()], 4) * grid.cell[0] * grid.cell[1] / 4, len(names))
    pull = np.where(area > 0, -react.reshape(-1, 3)[:, 2] / np.maximum(area, 1e-12), 0.0)
    return Printed(nodes, move.reshape(-1, 3), pull, pieces)


def positions(nodes: np.ndarray, grid: Grid) -> np.ndarray:
    """mm desde la esquina baja de la pieza."""
    return np.column_stack([nodes[:, :2] * grid.cell, grid.levels[nodes[:, 2]]])


def flat_range(nodes: np.ndarray, move: np.ndarray, grid: Grid, which: np.ndarray) -> tuple[float, np.ndarray]:
    """(mm entre el punto más bajo y el más alto de esos nudos, plano medio [z0, giro x, giro y]) como al apoyar la pieza en un cristal."""
    at = nodes[which, :2] * grid.cell
    base = np.column_stack([np.ones(len(at)), at])
    plane = np.linalg.lstsq(base, move[which, 2], rcond=None)[0]
    return float(np.ptp(move[which, 2] - base @ plane)), plane


def sample(printed: Printed, grid: Grid, values: np.ndarray, points: np.ndarray) -> np.ndarray:
    """Valores de los nudos llevados a cualquier punto; fuera de los cubos con material, los del nudo más cercano."""
    n = np.array(grid.fill.shape) + 1
    values = values.reshape(len(printed.nodes), -1)
    box = np.zeros((*n, values.shape[1]))
    has = np.zeros(tuple(n))
    where = tuple(printed.nodes.T)
    box[where], has[where] = values, 1
    away = points - grid.origin
    at = np.clip(np.column_stack([away[:, :2] / grid.cell, np.interp(away[:, 2], grid.levels, np.arange(n[2]))]), 0, n - 1 - 1e-9)
    base = at.astype(int)
    part = at - base
    out, weight = np.zeros((len(points), values.shape[1])), np.zeros(len(points))
    for corner in itertools.product((0, 1), repeat=3):
        c = np.array(corner)
        w = np.prod(np.where(c, part, 1 - part), 1)
        spot = tuple((base + c).T)
        w = w * has[spot] + 1e-12 * has[spot]
        out += w[:, None] * box[spot]
        weight += w
    lost = weight < 1e-9
    if lost.any():
        from scipy.spatial import cKDTree

        near = cKDTree(positions(printed.nodes, grid)).query(away[lost])[1]
        out[lost], weight[lost] = values[near], 1
    return out / weight[:, None]
