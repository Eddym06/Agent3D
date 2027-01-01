"""Anillos elásticos: un aro abierto de acero no entra rígido, se cierra (o se abre) con alicates. Cuánto admite sale de su corte y de su material."""

from __future__ import annotations

import math
from dataclasses import dataclass

import manifold3d
import numpy as np

from ...core.models import Document, Part
from ..motion.shapes import Solid

ROUND = 0.02  # lo que pueden apartarse del círculo sus puntos, en partes del radio
CLOSED = 0.9  # parte del corte que se puede cerrar: las puntas no llegan a tocarse


@dataclass
class OpenRing:
    """Aro plano con un corte, en los ejes de su pieza."""

    flat: np.ndarray  # (2, 3) dos direcciones de su plano; la primera mira al corte
    center: np.ndarray
    inner: float
    outer: float
    gap: float  # mm de arco, a medio grueso

    @property
    def middle(self) -> float:
        return (self.inner + self.outer) / 2

    def stress(self, change: float, young: float) -> float:
        """MPa al cambiar su radio `change` mm: flexión de una barra curva, E · (ancho/2) · ΔR / R²."""
        return young * (self.outer - self.inner) / 2 * abs(change) / self.middle**2

    def bent(self, s: Solid, change: float) -> np.ndarray:
        """Sus puntos con el radio cambiado: mide lo mismo de largo, así que el corte se cierra o se abre."""
        rel = s.vertices - self.center
        x, y = rel @ self.flat[0], rel @ self.flat[1]
        up = rel - np.outer(x, self.flat[0]) - np.outer(y, self.flat[1])
        # El ángulo se cuenta desde el lado contrario al corte, que no se mueve.
        angle = np.arctan2(-y, -x) * self.middle / (self.middle + change)
        far = np.hypot(x, y) + change
        return self.center + up - np.outer(far * np.cos(angle), self.flat[0]) - np.outer(far * np.sin(angle), self.flat[1])


def open_ring(s: Solid) -> OpenRing | None:
    """El aro abierto que es esta pieza, o None si es otra cosa."""
    size = s.hi - s.lo
    k = int(np.argmin(size))
    flat = np.delete(np.eye(3), k, axis=0)
    if s.manifold is None or size[k] > 0.25 * np.delete(size, k).min():
        return None
    points = s.hull @ flat.T
    fit = np.linalg.lstsq(np.column_stack([2 * points, np.ones(len(points))]), (points**2).sum(axis=1), rcond=None)[0]
    middle = fit[:2]
    outer = math.sqrt(max(fit[2] + middle @ middle, 0.0))
    rel = s.vertices @ flat.T - middle
    far = np.linalg.norm(rel, axis=1)
    inner = float(far.min())
    if outer <= 0 or inner < 0.5 * outer or np.minimum(np.abs(far - outer), np.abs(far - inner)).max() > ROUND * outer:
        return None
    # El corte es el mayor hueco entre puntos del aro, y el volumen dice si de verdad falta ahí material.
    turns = np.sort(np.arctan2(rel[:, 1], rel[:, 0]))
    holes = np.diff(np.append(turns, turns[0] + 2 * math.pi))
    i = int(np.argmax(holes))
    hole, at = float(holes[i]), turns[i] + holes[i] / 2
    whole = math.pi * (outer**2 - inner**2) * size[k]
    if abs(s.volume / whole - (1 - hole / (2 * math.pi))) > 0.03 or s.volume > 0.995 * whole:
        return None
    first = math.cos(at) * flat[0] + math.sin(at) * flat[1]
    second = -math.sin(at) * flat[0] + math.cos(at) * flat[1]
    center = middle @ flat
    return OpenRing(np.array([first, second]), center, inner, outer, hole * (inner + outer) / 2)


def squeezed(doc: Document, part: Part, s: Solid) -> list[tuple[float, float, manifold3d.Manifold]]:
    """Las formas que admite el aro sin quedar doblado: cambio de radio (mm), tensión (MPa) y sólido, de menos a más. Vacío si no es un aro elástico."""
    made = doc.materials.get(part.material or "")
    ring = open_ring(s) if made and made.young and made.yield_strength else None
    if ring is None:
        return []
    assert made is not None and made.young is not None and made.yield_strength is not None
    most = made.yield_strength / ring.stress(1.0, made.young)
    close = min(most, CLOSED * ring.gap / (2 * math.pi))
    out = []
    for part_of in np.linspace(0.1, 1.0, 10).tolist():
        for change in (-close * part_of, min(most, 0.2 * ring.middle) * part_of):
            m = manifold3d.Manifold(manifold3d.Mesh(ring.bent(s, change).astype(np.float32), s.faces.astype(np.uint32)))
            if m.status() == manifold3d.Error.NoError and m.volume() > 0:
                out.append((change, ring.stress(change, made.young), m))
    return out
