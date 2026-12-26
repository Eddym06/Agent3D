"""La cuenta de la deformación al imprimir, sin comandos: la usan fea.warp, la compensación y los ajustes entre piezas."""

from __future__ import annotations

import itertools
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import numpy as np

from ...core.errors import A3DError
from . import layers

MOST_TRIANGLES = 60_000
QUALITY = {"draft": (400, 10), "normal": (800, 14), "fine": (1200, 20)}  # Nudos por capa y capas de cubos
POISSON = 0.37
Check = Callable[[], None]
Progress = Callable[[float], None]


def nothing(*_: Any) -> None:
    pass


@dataclass
class Bent:
    grid: layers.Grid
    out: layers.Printed
    move: np.ndarray  # (n, 3) mm de cada nudo, apoyada como quedaría en la mesa y ya corregida con las medidas
    unscaled: float  # mm de hueco bajo la base, sin corregir
    size: np.ndarray

    def at(self, points: np.ndarray) -> np.ndarray:
        return layers.sample(self.out, self.grid, self.move, points)


def bend(printed: np.ndarray, shrink: Callable[[np.ndarray], np.ndarray], factor: float = 1.0, quality: str = "normal", check: Check = nothing, progress: Progress = nothing) -> Bent:
    """Imprime y suelta la pieza dada por sus triángulos, ya en la postura de impresión."""
    grid = layers.fill(printed, *layers.choose(printed, *QUALITY[quality]))
    if not (grid.fill > layers.THIN).any():
        raise A3DError("warp_empty", "La pieza es demasiado fina para esta cuenta.", status=422, hint="Prueba con quality=fine.")
    out = layers.build(grid, shrink((grid.levels[1:] + grid.levels[:-1]) / 2), POISSON, check, progress)
    base = out.nodes[:, 2] == out.nodes[:, 2].min()
    unscaled, plane = layers.flat_range(out.nodes, out.move, grid, base)
    move = out.move - np.cross(np.array([plane[2], -plane[1], 0.0]), layers.positions(out.nodes, grid))
    move[:, 2] -= plane[0]
    move[:, :2] -= move[base, :2].mean(0)
    return Bent(grid, out, move * factor, unscaled, np.ptp(printed.reshape(-1, 3), axis=0))


def split(tri: np.ndarray, owner: np.ndarray, longest: float) -> tuple[np.ndarray, np.ndarray]:
    """Triángulos partidos por la mitad de su lado mayor hasta que ninguno pase de `longest`. Un lado compartido se parte igual en los dos: no quedan grietas."""
    whole = tri, owner
    while True:
        tri, owner = whole
        while len(tri) <= MOST_TRIANGLES:
            side = np.linalg.norm(tri - np.roll(tri, -1, axis=1), axis=2)
            big = side.max(1) > longest
            if not big.any():
                return tri, owner
            t, k = tri[big], side[big].argmax(1)
            row = np.arange(len(t))
            a, b, c = t[row, k], t[row, (k + 1) % 3], t[row, (k + 2) % 3]
            m = (a + b) / 2
            tri = np.concatenate([tri[~big], np.stack([a, m, c], 1), np.stack([m, b, c], 1)])
            owner = np.concatenate([owner[~big], owner[big], owner[big]])
        if len(whole[0]) > MOST_TRIANGLES:
            return whole
        longest *= 1.4


def settle(points: np.ndarray, off: np.ndarray, weight: np.ndarray) -> np.ndarray:
    """`off` sin lo que se quita moviendo y girando un poco la pieza entera."""
    w = weight / weight.sum()
    middle = w @ points
    arm = points - middle
    off = off - w @ off
    turn = np.einsum("i,ijk->jk", w, np.einsum("ij,ij->i", arm, arm)[:, None, None] * np.eye(3) - arm[:, :, None] * arm[:, None, :])
    return off - np.cross(np.linalg.lstsq(turn, w @ np.cross(arm, off), rcond=None)[0], arm)


@dataclass
class Straight:
    drawn: np.ndarray  # (t, 3, 3) como en el CAD, en la postura de impresión
    printed: np.ndarray  # los mismos, como hay que imprimirlos
    off: np.ndarray  # (t, 3, 3) mm que se aparta del CAD al soltarla
    before: float
    left: float
    moved: float


def _spread(points: np.ndarray, off: np.ndarray, which: np.ndarray) -> float:
    """mm entre lo que más sube y lo que más baja, sin la inclinación."""
    base = np.column_stack([np.ones(int(which.sum())), points[which][:, :2]])
    z = off[which, 2]
    return float(np.ptp(z - base @ np.linalg.lstsq(base, z, rcond=None)[0]))


def straighten(tri: np.ndarray, shrink: Callable[[np.ndarray], np.ndarray], factor: float, *, flat: bool, quality: str = "normal", rounds: int = 3,
               check: Check = nothing, progress: Progress = nothing) -> Straight:
    """Busca la forma que, al soltarse, acaba siendo la del CAD: imprime, mira cuánto se aparta y lo resta, unas cuantas veces.
    Con `flat` la base se queda plana sobre la cama: sale curvada, y lo demás recto."""
    size = np.ptp(tri.reshape(-1, 3), axis=0)
    tri, _ = split(tri, np.zeros(len(tri), int), max(float(size.max()) / 40, 0.5))
    points, where = np.unique(np.round(tri.reshape(-1, 3), 5), axis=0, return_inverse=True)
    where = where.ravel()
    cross = np.linalg.norm(np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]), axis=1)
    weight = np.bincount(where, np.repeat(cross, 3), len(points)) + 1e-9
    high = points[:, 2] - points[:, 2].min()
    base = high < 1e-3
    soft = min(float(size[2]) / 2, 2.0)  # mm en los que la base plana pasa a ser forma corregida
    keep = np.column_stack([np.ones((len(points), 2)), np.clip(high / soft, 0, 1) if flat else np.ones(len(points))])
    seen = high > soft - 1e-3 if flat else base
    if flat:
        weight = np.where(seen, weight, 1e-9)
    shift, best, before = np.zeros_like(points), None, 0.0
    for i in range(rounds + 1):
        now = points - shift
        bent = bend(now[where].reshape(-1, 3, 3), shrink, factor, quality, check, lambda f, i=i: progress((i + f) / (rounds + 1)))
        off = settle(points, now + bent.at(now) - points, weight)
        left = _spread(points, off, seen)
        if i == 0:
            before = left
        if best is None or left < best[0]:
            best = left, now, off, shift
        shift = shift + off * keep
        shift = shift - (shift[base].mean(0) if flat else shift.mean(0)) * np.array([1, 1, 0 if flat else 1])
    assert best is not None
    left, now, off, shift = best
    return Straight(tri, now[where].reshape(-1, 3, 3), off[where].reshape(-1, 3, 3), before, left, float(np.linalg.norm(settle(points, shift, weight), axis=1).max()))


def tightest(points: np.ndarray, out: np.ndarray, gap: np.ndarray) -> float:
    """El mayor hueco mínimo que se puede dejar colocando bien una pieza dentro de la otra. `out`: hacia dónde se abre el hueco en cada punto."""
    from scipy.optimize import linprog

    arm = points - points.mean(0)
    reach = max(float(np.abs(arm).max()), 1e-6)
    rows = np.column_stack([-out, -np.cross(arm / reach, out), np.ones(len(out))])
    found = linprog(np.r_[np.zeros(6), -1.0], A_ub=rows, b_ub=gap, bounds=[(-5, 5)] * 6 + [(None, None)], method="highs")
    return float(found.x[6]) if found.success else float(gap.min())


def around(origin: np.ndarray, axis: np.ndarray, radius: float, length: float, middle: float) -> tuple[np.ndarray, np.ndarray]:
    """(puntos, dirección hacia fuera) repartidos por un tramo de cilindro."""
    side = np.cross(axis, [1, 0, 0] if abs(axis[0]) < 0.9 else [0, 1, 0])
    side = side / np.linalg.norm(side)
    other = np.cross(axis, side)
    way = np.array([[np.cos(a), np.sin(a), s] for a, s in itertools.product(np.arange(16) * np.pi / 8, np.linspace(-0.5, 0.5, 9))])
    out = way[:, :1] * side + way[:, 1:2] * other
    return origin + (middle + length * way[:, 2:]) * axis + radius * out, out
