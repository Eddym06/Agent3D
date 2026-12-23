"""Recorrido de un cable: una curva suave que pasa por sus puntos, con su longitud y su radio de curvatura.

Curva cúbica con curvatura continua, medida por la distancia entre puntos; el primer y el último tramo mantienen la curvatura de su vecino,
así que una recta sale recta y unos puntos sobre un arco dan ese arco. No calcula peso ni rigidez: dice por dónde se ha trazado, no cómo colgaría.

frontend/src/plugins/cables/path.ts hace el mismo cálculo para dibujarlo (parity.json lo comprueba).
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np

from ...core.models import Cable, CablePoint, Document
from ..motion.kinematics import pose_matrix

_X, _W = np.polynomial.legendre.leggauss(8)
PIECES, SAMPLES = 4, 48  # Trozos por tramo para medir la longitud, y puntos por tramo para buscar el radio menor


@dataclass
class Curve:
    points: np.ndarray  # (n, 3) sin repetidos
    source: list[int]  # a qué punto del cable corresponde cada uno
    h: np.ndarray = field(init=False)
    m: np.ndarray = field(init=False)  # segunda derivada en cada punto

    def __post_init__(self) -> None:
        p = self.points
        self.h = np.linalg.norm(np.diff(p, axis=0), axis=1)
        self.m = _bend(p, self.h)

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


def _bend(p: np.ndarray, h: np.ndarray) -> np.ndarray:
    n = len(p)
    if n < 3:
        return np.zeros((n, 3))
    slope = np.diff(p, axis=0) / h[:, None]
    right = 6 * np.diff(slope, axis=0)
    a = np.zeros((n - 2, n - 2))
    for i in range(n - 2):
        a[i, i] = 2 * (h[i] + h[i + 1])
        if i:
            a[i, i - 1] = h[i]
        if i < n - 3:
            a[i, i + 1] = h[i + 1]
    # Extremos: la curvatura del vecino, no cero, para que un arco lo siga siendo hasta el final.
    a[0, 0] += h[0]
    a[-1, -1] += h[-1]
    inner = np.linalg.solve(a, right)
    return np.vstack([inner[0], inner, inner[-1]])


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


def place(doc: Document, point: CablePoint, where: str = "pose", moved: dict[str, np.ndarray] | None = None) -> np.ndarray | None:
    """Un punto en el mundo, mm. None si se borró su pieza. `moved` son matrices de piezas que sustituyen a su pose."""
    a = point.anchor
    local = np.array(a.point or (0.0, 0.0, 0.0))
    if a.part is None:
        return local
    if a.part not in doc.parts:
        return None
    m = moved[a.part] if moved and a.part in moved else pose_matrix(getattr(doc.parts[a.part], where))
    return m[:3, :3] @ local + m[:3, 3]


def of(doc: Document, cable: Cable, where: str = "pose", moved: dict[str, np.ndarray] | None = None) -> Curve | None:
    return curve([place(doc, p, where, moved) for p in cable.points])


def sections(cable: Cable, c: Curve) -> list[tuple[int, int]]:
    """Tramos entre sujeciones, como índices de `c`: por una sujeción el cable no corre, así que cada uno tiene su propia longitud."""
    fixed = [i for i, s in enumerate(c.source) if i in (0, len(c.source) - 1) or cable.points[s].clamp]
    return list(zip(fixed, fixed[1:], strict=False))


def section_lengths(cable: Cable, c: Curve) -> dict[tuple[int, int], float]:
    """Longitud de cada tramo entre sujeciones, por los puntos del cable en que empieza y acaba."""
    each = c.lengths()
    return {(c.source[a], c.source[b]): float(each[a:b].sum()) for a, b in sections(cable, c)}


def cut_length(doc: Document, cable: Cable) -> int | None:
    """Lo que hay que cortar, mm: longitud en la posición de montaje más la holgura, redondeada hacia arriba."""
    c = of(doc, cable, "home")
    return math.ceil(round(float(c.lengths().sum()) * (1 + cable.slack), 6)) if c else None


def lost(doc: Document, cable: Cable) -> list[int]:
    """Puntos cuya pieza ya no existe."""
    return [i for i, p in enumerate(cable.points) if p.anchor.part is not None and p.anchor.part not in doc.parts]
