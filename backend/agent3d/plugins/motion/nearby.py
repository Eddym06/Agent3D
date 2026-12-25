"""Choques de conjuntos grandes: MuJoCo solo mira las parejas de formas que están cerca, y esa lista se rehace al moverse.

Un brazo de 80 piezas tiene casi un millón de parejas de formas convexas; en cada momento se acercan unos cientos. El modelo lleva
un número fijo de huecos y aquí se decide qué pareja ocupa cada uno. No se pierde ninguna: una pareja entra antes de que sus
cajas puedan tocarse, porque la lista se rehace en cuanto algo recorre una parte de la distancia de aviso.
"""

from __future__ import annotations

from collections.abc import Sequence

import mujoco
import numpy as np

from ...core.errors import A3DError

SLOTS = 20_000
WATCH = 0.010  # m: distancia de aviso
TIGHT = 0.002  # m: la que se usa si con la otra no caben


class Nearby:
    """`groups`: por pareja de piezas, el primer geom y cuántos tiene cada una, su rozamiento y qué parejas de formas se descartan ya."""

    def __init__(self, model: mujoco.MjModel, slots: Sequence[int], idle: tuple[int, int],
                 groups: Sequence[tuple[int, int, int, int, float, np.ndarray | None]]) -> None:
        self.model, self.slots, self.idle = model, np.asarray(slots, int), idle
        self.groups = groups
        self.banned: set[tuple[int, int]] = set()
        self.first = np.array([(g[0], g[2]) for g in groups], int).reshape(-1, 2)
        self.last = np.array([(g[0] + g[1], g[2] + g[3]) for g in groups], int).reshape(-1, 2)
        spans = sorted({(int(a), int(z)) for col in (0, 1) for a, z in zip(self.first[:, col], self.last[:, col], strict=True)})
        self.spans = np.array(spans, int).reshape(-1, 2)
        where = {s: i for i, s in enumerate(spans)}
        self.ends = np.array([[where[int(self.first[i, c]), int(self.last[i, c])] for c in (0, 1)] for i in range(len(groups))], int).reshape(-1, 2)
        # Esquinas de cada pieza en los ejes de su cuerpo: lo que más se aleja de un punto al girar es siempre una esquina.
        self.body = np.array([model.geom_bodyid[a] for a, _ in spans], int)
        corners = np.array([[x, y, z] for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)], float)
        self.corners = np.zeros((len(spans), 8, 3))
        for i, (a, z) in enumerate(spans):
            rot = np.zeros(9)
            points = []
            for g in range(a, z):
                mujoco.mju_quat2Mat(rot, model.geom_quat[g])
                points.append((model.geom_aabb[g, :3] + corners * model.geom_aabb[g, 3:]) @ rot.reshape(3, 3).T + model.geom_pos[g])
            p = np.vstack(points)
            low, high = p.min(axis=0), p.max(axis=0)
            self.corners[i] = (low + high) / 2 + corners * (high - low) / 2
        self.dropped = np.zeros(len(groups), bool)
        self.used = 0
        self.room = 0.0
        self.seen = np.full_like(self.corners, np.inf)

    def drop(self, which: set[int]) -> None:
        """Parejas de piezas que ya no se miran."""
        self.dropped[list(which)] = True

    def _corners(self, data: mujoco.MjData) -> np.ndarray:
        rot = data.xmat[self.body].reshape(-1, 3, 3)
        return np.einsum("nij,nkj->nki", rot, self.corners) + data.xpos[self.body][:, None]

    def watch(self, data: mujoco.MjData) -> None:
        """Antes de cada paso: rehace la lista si algo se movió lo bastante."""
        now = self._corners(data)
        if np.abs(now - self.seen).max() < self.room:
            return
        self.refresh(data, now)

    def refresh(self, data: mujoco.MjData, now: np.ndarray | None = None) -> None:
        now = self._corners(data) if now is None else now
        for reach in (WATCH, TIGHT):
            one, two, mu = self._near(data, now, reach)
            if len(one) <= len(self.slots):
                break
        else:
            raise A3DError("too_many_pairs", f"Hay {len(one)} parejas de formas a punto de chocar a la vez; caben {len(self.slots)}.",
                           hint="Une con juntas fijas las que no se mueven entre sí, o simula en modo borrador.")
        m, n = self.model, len(one)
        fill = self.slots[:n]
        m.pair_geom1[fill], m.pair_geom2[fill] = one, two
        m.pair_friction[fill, 0] = m.pair_friction[fill, 1] = mu
        m.pair_geom1[self.slots[n:self.used]], m.pair_geom2[self.slots[n:self.used]] = self.idle
        self.used, self.seen = n, now
        # Dos piezas pueden acercarse a la vez, y cada eje cuenta por separado: con un cuarto de la distancia siempre se llega a tiempo.
        self.room = reach / 4

    def _near(self, data: mujoco.MjData, now: np.ndarray, reach: float) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        low, high = now.min(axis=1), now.max(axis=1)
        a, b = self.ends.T
        close = ((low[a] - reach <= high[b]) & (low[b] - reach <= high[a])).all(axis=1)
        m = self.model
        rot = data.geom_xmat.reshape(-1, 3, 3)
        mid = data.geom_xpos + np.einsum("nij,nj->ni", rot, m.geom_aabb[:, :3])
        half = np.einsum("nij,nj->ni", np.abs(rot), m.geom_aabb[:, 3:]) + reach / 2
        lo, hi = mid - half, mid + half
        ones, twos, mus = [], [], []
        for i in np.flatnonzero(close & ~self.dropped):
            g1, n1, g2, n2, mu, never = self.groups[i]
            # Primero contra la caja de la otra pieza: casi todas las formas quedan fuera.
            x = g1 + np.flatnonzero(((lo[g1:g1 + n1] <= high[b[i]] + reach) & (hi[g1:g1 + n1] >= low[b[i]] - reach)).all(axis=1))
            y = g2 + np.flatnonzero(((lo[g2:g2 + n2] <= high[a[i]] + reach) & (hi[g2:g2 + n2] >= low[a[i]] - reach)).all(axis=1))
            if not len(x) or not len(y):
                continue
            meet = ((lo[x][:, None] <= hi[y][None]) & (lo[y][None] <= hi[x][:, None])).all(axis=2)
            if never is not None:
                meet &= ~never[np.ix_(x - g1, y - g2)]
            p, q = np.nonzero(meet)
            ones.append(x[p])
            twos.append(y[q])
            mus.append(np.full(len(p), mu))
        if not ones:
            return np.zeros(0, int), np.zeros(0, int), np.zeros(0)
        one, two, mu = np.concatenate(ones), np.concatenate(twos), np.concatenate(mus)
        if self.banned:
            keep = np.array([(int(p), int(q)) not in self.banned for p, q in zip(one, two, strict=True)], bool)
            one, two, mu = one[keep], two[keep], mu[keep]
        return one, two, mu
