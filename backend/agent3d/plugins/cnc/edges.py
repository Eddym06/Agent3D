"""Bordes suaves para la pantalla. El material se enseña en celdas cuadradas; aquí se calcula cuánto mover cada esquina de la rejilla para que caiga sobre el borde que dejó la herramienta.
Es solo dibujo: ninguna medida sale de aquí."""

from __future__ import annotations

from collections.abc import Callable

import numpy as np
from scipy.spatial import cKDTree

SPAN = 2.0  # celdas: lo más que se puede mover una esquina en el archivo
INTO, OUT = 0.9, 1.6  # celdas: hacia el material, sin cruzar la esquina siguiente, y hacia lo ya cortado
GROUPS, MOST = 24, 600_000


def _corners(field: np.ndarray, least: float) -> tuple[np.ndarray, np.ndarray]:
    """Esquinas (i, j) en las que se juntan alturas distintas, y la altura que separa lo alto de lo bajo. `field` va por [y, x]."""
    pad = np.pad(field, 1, mode="edge")
    four = np.sort(np.stack([pad[:-1, :-1], pad[:-1, 1:], pad[1:, :-1], pad[1:, 1:]], -1), -1)
    gap = np.diff(four, axis=-1)
    k = gap.argmax(-1)
    j, i = np.nonzero(gap.max(-1) > least)
    n = k[j, i]
    return np.column_stack([i, j]), (four[j, i, n] + four[j, i, n + 1]) / 2


def _toward(field: np.ndarray, ij: np.ndarray, level: np.ndarray) -> np.ndarray:
    """De cada esquina, hacia dónde queda el material. Cero si lo hay por igual a los dos lados."""
    pad = np.pad(field, 1, mode="edge")
    out = np.zeros((len(ij), 2))
    for dy in (0, 1):
        for dx in (0, 1):
            out += (pad[ij[:, 1] + dy, ij[:, 0] + dx] > level)[:, None] * np.array([2 * dx - 1, 2 * dy - 1])
    return out


def _settle(at: np.ndarray, cell: float, signed: Callable[[np.ndarray], tuple[np.ndarray, np.ndarray]]) -> np.ndarray:
    """Lleva cada punto al borde. `signed` da la distancia (+ = en el material) y hacia dónde se sale de lo cortado. En un rincón hacen falta varias vueltas. NaN = sin borde cerca."""
    now = at.copy()
    good = np.ones(len(at), bool)
    for _ in range(4):
        gap, way = signed(now)
        good &= np.isfinite(gap)
        now[good] -= gap[good, None] * way[good]
        if not good.any() or np.abs(gap[good]).max() < cell * 0.02:
            break
    move = (now - at) / cell
    first, _ = signed(at)
    size = np.linalg.norm(move, axis=1)
    good &= (size <= OUT) & np.isfinite(first)
    limit = np.where(first < 0, INTO, OUT)
    move *= np.minimum(1, limit / np.maximum(size, 1e-9))[:, None]
    move[~good] = np.nan
    return move


def _pack(moves: np.ndarray) -> np.ndarray:
    return np.round(np.nan_to_num(moves) / SPAN * 127).clip(-127, 127).astype(np.int8)


def _replay(field: np.ndarray, when: np.ndarray, cell: np.ndarray, height: np.ndarray, until: float) -> np.ndarray:
    n = int(np.searchsorted(when, until, side="right"))
    np.minimum.at(field, cell[:n].astype(int), height[:n].astype(np.float32))
    return field


def beam(a: np.ndarray, b: np.ndarray, kerf: float, thick: float, cell: float, shape: tuple[int, int], events: tuple[np.ndarray, np.ndarray, np.ndarray]) -> np.ndarray:
    """Láser: el borde está a medio ancho de corte del trazo, en el lado del material. `a` y `b`, desde la esquina de la plancha."""
    nx, ny = shape
    out = np.full((ny + 1, nx + 1, 2), np.nan)
    if len(a):
        field = _replay(np.full(nx * ny, thick, np.float32), *events, np.inf).reshape(ny, nx)
        ij, level = _corners(field, 1e-3)
        solid = _toward(field, ij, level)
        n = np.maximum(1, np.ceil(np.linalg.norm(b - a, axis=1) / (cell / 2))).astype(int)
        if len(ij) and n.sum() < MOST:
            k = np.repeat(np.arange(len(a)), n)
            f = (np.arange(len(k)) - np.repeat(np.cumsum(n) - n, n) + 0.5) / n[k]
            tree, along = cKDTree(a[k] + (b - a)[k] * f[:, None]), b - a
            long2 = np.maximum((along**2).sum(1), 1e-12)

            def signed(p: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
                _, who = tree.query(p, k=min(4, len(k)))
                seg = k[who.reshape(len(p), -1)]
                t = np.clip(((p[:, None] - a[seg]) * along[seg]).sum(-1) / long2[seg], 0, 1)
                off = p[:, None] - a[seg] - along[seg] * t[..., None]
                far = np.linalg.norm(off, axis=-1)
                pick = far.argmin(1)
                rows = np.arange(len(p))
                far, off = far[rows, pick], off[rows, pick]
                way = off / np.maximum(far, 1e-9)[:, None]
                wrong = (way * solid).sum(1) < -1e-6  # Quedó al otro lado del trazo: hay que cruzarlo
                gap = np.where(wrong, -far, far) - kerf / 2
                return np.where((far > 1e-6) & (far < 2 * cell + kerf), gap, np.nan), np.where(wrong[:, None], -way, way)

            out[ij[:, 1], ij[:, 0]] = _settle(ij * cell, cell, signed)
    return _pack(out)


def _reach(tool, up: np.ndarray) -> np.ndarray:
    """Radio de la herramienta a una altura sobre su punta."""
    r = tool.radius
    if tool.type == "ball" or (tool.type == "bull" and tool.corner > 0):
        c = r if tool.type == "ball" else min(tool.corner, r)
        q = np.clip(up, 0, c)
        return r - c + np.sqrt(np.maximum(c * c - (c - q) ** 2, 0))
    if tool.type in ("drill", "vee"):
        return np.minimum(up * np.tan(np.radians(tool.angle) / 2), r)
    return np.full_like(up, r)


def cutter(points: np.ndarray, use: np.ndarray, tool_of: np.ndarray, tools: dict, end: np.ndarray, height: float, cell: float, shape: tuple[int, int], origin: tuple[float, float],
           events: tuple[np.ndarray, np.ndarray, np.ndarray]) -> np.ndarray:
    """Fresadora: el borde está a un radio del recorrido que pasó por debajo de esa altura. Se mira el final y, donde ahí ya no hay borde, cómo quedó tras cada herramienta."""
    nx, ny = shape
    out = np.full((ny + 1, nx + 1, 2), np.nan)
    delta = points[1:] - points[:-1]
    long = np.hypot(delta[:, 0], delta[:, 1])
    step = max(cell, float(long[use].sum()) / MOST)
    n = np.where(use, np.maximum(1, np.ceil(long / step)), 0).astype(int)
    k = np.repeat(np.arange(len(delta)), n)
    f = (np.arange(len(k)) - np.repeat(np.cumsum(n) - n, n) + 1) / n[k]
    spot, owner = points[k] + delta[k] * f[:, None], tool_of[k]
    # Los puntos altos no cortan nada.
    keep = spot[:, 2] < height - 1e-6
    spot, owner, k = spot[keep], owner[keep], k[keep]
    changes = np.flatnonzero(np.diff(tool_of)) if len(tool_of) > 1 else np.zeros(0, int)
    for last in [len(end) - 1, *changes[::-1][:6].tolist()]:
        field = _replay(np.full(nx * ny, height, np.float32), *events, float(end[last]) if last < len(end) - 1 else np.inf).reshape(ny, nx)
        ij, level = _corners(field, 0.2)
        new = np.isnan(out[ij[:, 1], ij[:, 0], 0])
        ij, level = ij[new], level[new]
        if not len(ij):
            continue
        group = np.round(level, 1)
        if len(names := np.unique(group)) > GROUPS:
            names = np.unique(np.quantile(group, np.linspace(0, 1, GROUPS)).round(1))
            group = names[np.abs(group[:, None] - names).argmin(1)]
        done = k <= last
        for z in names:
            mine = group == z
            below = done & (spot[:, 2] < z)
            trees = []
            for t in np.unique(owner[below]):
                own = spot[below & (owner == t)]
                deep = own[np.argsort(own[:, 2], kind="stable")]  # De los que pisan el mismo sitio manda el más hondo.
                _, one = np.unique(np.round(deep[:, :2] / (cell * 0.25)).astype(np.int64) @ np.array([1 << 24, 1]), return_index=True)
                deep = deep[one]
                trees.append((tools[int(t)], cKDTree(deep[:, :2]), deep))
            if not trees or not mine.any():
                continue

            def signed(p: np.ndarray, trees: list = trees, z: float = z) -> tuple[np.ndarray, np.ndarray]:
                best, way = np.full(len(p), np.inf), np.zeros((len(p), 2))
                for tool, tree, deep in trees:
                    far, who = tree.query(p, distance_upper_bound=tool.radius + 2.5 * cell)
                    ok = np.flatnonzero(np.isfinite(far))
                    gap = far[ok] - _reach(tool, z - deep[who[ok], 2])
                    win = gap < best[ok]
                    at = ok[win]
                    best[at] = gap[win]
                    way[at] = (p[at] - deep[who[at], :2]) / np.maximum(far[at], 1e-9)[:, None]
                return np.where(np.isfinite(best) & (np.abs(best) < 2.5 * cell), best, np.nan), way

            here = ij[mine]
            out[here[:, 1], here[:, 0]] = _settle(np.array(origin) + here * cell, cell, signed)
    return _pack(out)
