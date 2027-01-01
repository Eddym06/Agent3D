"""Choques entre una pieza que se mueve y las que ya están puestas, con las formas reales."""

from __future__ import annotations

from dataclasses import dataclass, field

import manifold3d
import numpy as np

from ...core.geometry import GeometryStore
from ...core.models import Document
from ..motion.kinematics import pose_matrix
from ..motion.shapes import Placed, overlap, solid, touching


@dataclass
class Clash:
    other: str
    depth: float  # mm, menor dimensión de la zona común
    thickness: float  # mm, espesor medio
    volume: float
    at: np.ndarray


@dataclass
class Scene:
    doc: Document
    store: GeometryStore
    tolerance: float
    _home: dict[str, Placed] = field(default_factory=dict)
    _box: dict[str, tuple[np.ndarray, np.ndarray]] = field(default_factory=dict)
    _rest: dict[tuple[str, str], float] = field(default_factory=dict)

    def home(self, pid: str) -> Placed:
        if pid not in self._home:
            m = pose_matrix(self.doc.parts[pid].home)
            self._home[pid] = self.doc.parts[pid].geometry, m[:3, :3], m[:3, 3]
        return self._home[pid]

    def box(self, placed: Placed) -> tuple[np.ndarray, np.ndarray]:
        g, r, p = placed
        s = solid(self.store, g)
        c, h = (s.lo + s.hi) / 2, (s.hi - s.lo) / 2
        center, half = r @ c + p, np.abs(r) @ h
        return center - half, center + half

    def home_box(self, pid: str) -> tuple[np.ndarray, np.ndarray]:
        if pid not in self._box:
            self._box[pid] = self.box(self.home(pid))
        return self._box[pid]

    def rest(self, a: str, b: str) -> float:
        """Espesor en que se solapan ya montadas: roscas simplificadas y ajustes a presión. Se descuenta en el recorrido."""
        key = (min(a, b), max(a, b))
        if key not in self._rest:
            x, y = self.home(a), self.home(b)
            found = overlap(self.store, x, y) if touching(self.store, x, y) else None
            self._rest[key] = found[1] if found else 0.0
        return self._rest[key]

    def clash(self, pid: str, r: np.ndarray, p: np.ndarray, other: str) -> Clash | None:
        """Choque de `pid` en esa pose contra otra ya colocada, si pasa de la tolerancia."""
        here: Placed = self.doc.parts[pid].geometry, r, p
        lo, hi = self.box(here)
        olo, ohi = self.home_box(other)
        if (hi < olo).any() or (ohi < lo).any():
            return None
        there = self.home(other)
        if not touching(self.store, here, there):
            # Sin superficies que se corten, una puede estar entera dentro de la otra: solo pasa si su caja también lo está.
            if not (((lo >= olo) & (hi <= ohi)).all() or ((olo >= lo) & (ohi <= hi)).all()):
                return None
        found = overlap(self.store, here, there)
        if found is None:
            return None
        volume, thickness, at = found
        if thickness <= self.tolerance + self.rest(pid, other) * 1.15:
            return None
        return Clash(other, max(thickness, _depth(self.store, here, there)), thickness, volume, at)

    def meets(self, body: manifold3d.Manifold, r: np.ndarray, p: np.ndarray, other: str) -> bool:
        """¿Choca este sólido, en los ejes de su pieza, con otra ya colocada?"""
        g, ro, po = self.home(other)
        there = solid(self.store, g).manifold
        if there is None:
            return True
        common = body.transform(np.hstack([r, np.reshape(p, (3, 1))])) ^ there.transform(np.hstack([ro, np.reshape(po, (3, 1))]))
        area = float(common.surface_area())
        return area > 1e-9 and 2 * float(common.volume()) / area > self.tolerance


def _depth(store: GeometryStore, a: Placed, b: Placed) -> float:
    ma, mb = (solid(store, g).manifold.transform(np.hstack([r, np.reshape(p, (3, 1))])) for g, r, p in (a, b))
    box = np.array((ma ^ mb).bounding_box())
    return float((box[3:] - box[:3]).min())
