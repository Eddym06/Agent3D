"""Recorrido de un cable: una curva suave que pasa por sus puntos, con su longitud y su radio de curvatura.

La curva es la de `core/curves.py`, la misma que siguen las piezas alargadas. No calcula peso ni rigidez: dice por dónde se ha trazado, no cómo colgaría.

frontend/src/plugins/cables/path.ts hace el mismo cálculo para dibujarlo (parity.json lo comprueba).
"""

from __future__ import annotations

import math

import numpy as np

from ...core.curves import Curve, curve
from ...core.models import Cable, CablePoint, Document
from ..motion.kinematics import pose_matrix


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
