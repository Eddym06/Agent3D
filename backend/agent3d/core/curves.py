"""Curva suave que pasa por unos puntos, con su longitud y su radio de curvatura. La usan los cables y las piezas que siguen un recorrido.

Curva cúbica con curvatura continua, medida por la distancia entre puntos. Por defecto el primer y el último tramo mantienen la curvatura de su
vecino, así que una recta sale recta y unos puntos sobre un arco dan ese arco. También puede salir y llegar en una dirección dada, o cerrarse.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np

_X, _W = np.polynomial.legendre.leggauss(8)
PIECES, SAMPLES = 4, 48  # Trozos por tramo para medir la longitud, y puntos por tramo para buscar el radio menor


@dataclass
class Curve:
    points: np.ndarray  # (n, 3) sin repetidos
    source: list[int]  # a qué punto de los dados corresponde cada uno
    closed: bool = False  # el primer punto se repite al final y la curva sigue sin esquina
    ends: tuple[np.ndarray | None, np.ndarray | None] = (None, None)  # derivada al salir y al llegar; None = libre
    h: np.ndarray = field(init=False)
    m: np.ndarray = field(init=False)  # segunda derivada en cada punto

    def __post_init__(self) -> None:
        p = self.points
        self.h = np.linalg.norm(np.diff(p, axis=0), axis=1)
        self.m = _loop(p, self.h) if self.closed else _bend(p, self.h, *self.ends)

    @property
    def spans(self) -> int:
        return len(self.h)

    def at(self, k: int, u: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        """Posición y derivadas en el tramo k, con u de 0 a 1."""
        h, a, b = self.h[k], self.points[k], self.points[k + 1]
        ma, mb = self.m[k], self.m[k + 1]
        s = np.asarray(u, float)[:, None]
        r = 1 - s
        pos = r * a + s * b + ((r**3 - r) * ma + (s**3 - s) * mb) * h * h / 6
        d1 = (b - a) / h + ((1 - 3 * r * r) * ma + (3 * s * s - 1) * mb) * h / 6
        return pos, d1, r * ma + s * mb

    def lengths(self) -> np.ndarray:
        """Longitud de cada tramo, mm."""
        out = np.zeros(self.spans)
        for k in range(self.spans):
            u = np.concatenate([(i + (_X + 1) / 2) / PIECES for i in range(PIECES)])
            speed = np.linalg.norm(self.at(k, u)[1], axis=1)
            out[k] = float(speed @ np.tile(_W, PIECES)) * self.h[k] / (2 * PIECES)
        return out

    def radius(self) -> tuple[float, np.ndarray, int] | None:
        """Radio de curvatura menor (mm), dónde está y en qué tramo; None si es recto."""
        best = None
        for k in range(self.spans):
            pos, d1, d2 = self.at(k, np.linspace(0, 1, SAMPLES + 1))
            speed = np.linalg.norm(d1, axis=1)
            curve = np.linalg.norm(np.cross(d1, d2), axis=1) / np.maximum(speed, 1e-9) ** 3
            i = int(np.argmax(curve))
            if curve[i] > 1e-7 and (best is None or curve[i] > best[0] + 1e-12):
                best = float(curve[i]), pos[i], k
        return (1 / best[0], best[1], best[2]) if best else None

    def sample(self, step: float, limit: int = 800) -> tuple[np.ndarray, np.ndarray]:
        """Puntos cada `step` mm, más o menos, y a qué distancia del origen están."""
        lengths = self.lengths()
        step = max(step, float(lengths.sum()) / limit)
        pos, along, base = [], [], 0.0
        for k, length in enumerate(lengths):
            n = max(2, math.ceil(length / step))
            u = np.linspace(0, 1, n, endpoint=k == self.spans - 1)
            pos.append(self.at(k, u)[0])
            along.append(base + u * length)
            base += float(length)
        return np.vstack(pos), np.concatenate(along)


def _bend(p: np.ndarray, h: np.ndarray, out: np.ndarray | None = None, into: np.ndarray | None = None) -> np.ndarray:
    n = len(p)
    if n < 3 and out is None and into is None:
        return np.zeros((n, 3))
    slope = np.diff(p, axis=0) / h[:, None]
    a, right = np.zeros((n, n)), np.zeros((n, 3))
    for i in range(1, n - 1):
        a[i, i - 1 : i + 2] = h[i - 1], 2 * (h[i - 1] + h[i]), h[i]
        right[i] = 6 * (slope[i] - slope[i - 1])
    # Extremos libres: la curvatura del vecino, no cero, para que un arco lo siga siendo hasta el final.
    a[0, :2] = (1, -1) if out is None else (2 * h[0], h[0])
    a[-1, -2:] = (-1, 1) if into is None else (h[-1], 2 * h[-1])
    if out is not None:
        right[0] = 6 * (slope[0] - out)
    if into is not None:
        right[-1] = 6 * (into - slope[-1])
    return np.linalg.solve(a, right)


def _loop(p: np.ndarray, h: np.ndarray) -> np.ndarray:
    n = len(h)
    slope = np.diff(p, axis=0) / h[:, None]
    a = np.zeros((n, n))
    for i in range(n):
        a[i, i - 1] += h[i - 1]
        a[i, i] += 2 * (h[i - 1] + h[i])
        a[i, (i + 1) % n] += h[i]
    m = np.linalg.solve(a, 6 * (slope - np.roll(slope, 1, axis=0)))
    return np.vstack([m, m[:1]])


def curve(points: list[np.ndarray | None]) -> Curve | None:
    """Los puntos perdidos (None) y los que coinciden con el anterior se saltan. None si no quedan dos."""
    keep: list[np.ndarray] = []
    source: list[int] = []
    for i, p in enumerate(points):
        if p is None or (keep and float(np.linalg.norm(p - keep[-1])) < 1e-6):
            continue
        keep.append(np.asarray(p, float))
        source.append(i)
    return Curve(np.array(keep), source) if len(keep) > 1 else None
