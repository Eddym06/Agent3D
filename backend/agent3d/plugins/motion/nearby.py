"""Choques de conjuntos grandes: MuJoCo solo mira las parejas de formas que están cerca, y esa lista se rehace al moverse.

Un brazo de 80 piezas tiene casi un millón de parejas de formas convexas; en cada momento se acercan unos cientos. El modelo lleva
un número fijo de huecos y aquí se decide qué pareja ocupa cada uno. No se pierde ninguna: una pareja entra antes de que sus
cajas puedan tocarse, porque se rehace en cuanto algo recorre una parte de la distancia de aviso.

Solo se rehace lo que cambia: las parejas de la pieza que se movió. Y cada pieza lleva su propia distancia de aviso: corta si está
quieta, para mirar pocas parejas, y larga si va deprisa, para no rehacerlas a cada paso.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from functools import cached_property

import mujoco
import numpy as np

from ...core.errors import A3DError

SLOTS = 20_000  # los más que se ponen
LEAST = 1_000  # con cuántos se empieza como poco
WATCH = 0.016  # m: distancia de aviso de lo que va deprisa
TIGHT = 0.002  # m: la de lo que está quieto, y la de todo si con las otras no caben
OFTEN, SELDOM = 12, 100  # pasos entre dos repasos de una pieza: por debajo se le alarga la distancia; por encima se le acorta

SLIDING = (0.5, 0.5, 0.005, 0.0001, 0.0001)  # rozamiento entre piezas; los dos primeros los pone cada pareja
ROLLING = (0.5, 0.5, 0.002, 0.00012, 0.00012)  # objetos sueltos: también a rodar y a pivotar; si no, lo redondo no se pararía nunca


class Full(Exception):
    """Se reservó sitio para menos parejas de las que hay: hay que montar el modelo con más."""


def too_many(n: int, what: str, room: int | None = None) -> A3DError:
    return A3DError("too_many_pairs", f"Hay {n} {what} a la vez" + (f"; caben {room}." if room else ": no caben en la memoria de la física."),
                    hint="Une con juntas fijas las que no se mueven entre sí, o simula en modo borrador.")


@dataclass
class Groups:
    """Por pareja de piezas: el primer geom y cuántos tiene cada una, su rozamiento y, si se sabe de alguna, qué parejas de formas se descartan ya."""

    g1: np.ndarray
    n1: np.ndarray
    g2: np.ndarray
    n2: np.ndarray
    mu: np.ndarray
    never: dict[int, np.ndarray]

    @cached_property
    def most(self) -> int:
        return int((self.n1 * self.n2).sum())

    def __len__(self) -> int:
        return len(self.g1)

    def __getitem__(self, i: int) -> tuple[int, int, int, int, float, np.ndarray | None]:
        if i >= len(self.g1):
            raise IndexError(i)
        return int(self.g1[i]), int(self.n1[i]), int(self.g2[i]), int(self.n2[i]), float(self.mu[i]), self.never.get(i)


class Nearby:
    """`groups`: por pareja de piezas, el primer geom y cuántos tiene cada una, su rozamiento y qué parejas de formas se descartan ya.
    Las que van de `rolling` en adelante son de objetos sueltos, que también rozan al rodar y al pivotar."""

    def __init__(self, model: mujoco.MjModel, slots: Sequence[int], idle: tuple[int, int],
                 groups: Groups, rolling: int | None = None) -> None:
        self.model, self.slots, self.idle = model, np.asarray(slots, int), idle
        self.groups, self.rolling = groups, len(groups) if rolling is None else rolling
        self.banned: set[tuple[int, int]] = set()
        starts, stops = np.concatenate([groups.g1, groups.g2]), np.concatenate([groups.g1 + groups.n1, groups.g2 + groups.n2])
        many = model.ngeom + 1
        codes, where = np.unique(starts * many + stops, return_inverse=True)
        self.spans = np.column_stack([codes // many, codes % many])
        self.ends = where.reshape(2, -1).T
        spans = self.spans.tolist()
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
        self.radius = np.abs(self.corners).max(axis=1).sum(axis=1)  # más de lo que se mueve una esquina por cada unidad que cambia el giro
        self.at, self.turn = np.full((len(spans), 3), np.inf), np.zeros((len(spans), 9))  # dónde estaba su cuerpo en el último repaso
        self.dropped = np.zeros(len(groups), bool)
        self.used = 0
        self.steps = 0
        self.reach = np.full(len(spans), TIGHT)
        self.when = np.zeros(len(spans), int)
        self.seen = np.full_like(self.corners, np.inf)
        self.span_of = np.full(model.ngeom, -1)
        for i, (a, z) in enumerate(spans):
            self.span_of[a:z] = i
        self.mu = groups.mu
        self.found = np.zeros((3, 0), int)  # parejas de formas cercanas: grupo, una y otra
        self.all: dict[int, np.ndarray] = {}  # lo mismo sin mirar la distancia, de los grupos que alguna vez estuvieron cerca

    def drop(self, which: set[int]) -> None:
        """Parejas de piezas que ya no se miran."""
        self.dropped[list(which)] = True

    def forget(self, data: mujoco.MjData, one: int, two: int) -> None:
        """Deja de mirar la pareja de piezas cuyas primeras formas son esas."""
        g = self.groups
        self.drop(set(np.flatnonzero(((g.g1 == one) & (g.g2 == two)) | ((g.g1 == two) & (g.g2 == one))).tolist()))
        self.refresh(data)

    def _corners(self, data: mujoco.MjData) -> np.ndarray:
        rot = data.xmat[self.body].reshape(-1, 3, 3)
        return np.einsum("nij,nkj->nki", rot, self.corners) + data.xpos[self.body][:, None]

    def watch(self, data: mujoco.MjData) -> None:
        """Antes de cada paso: rehace las parejas de lo que se movió lo bastante."""
        self.steps += 1
        # Una cota rápida: si ni así ha podido llegar nadie, no hace falta mirar esquina por esquina.
        far = np.abs(data.xpos[self.body] - self.at).max(axis=1) + np.abs(data.xmat[self.body] - self.turn).max(axis=1) * self.radius
        if (far < self.reach / 4).all():
            return
        now = self._corners(data)
        # Dos piezas pueden acercarse a la vez, y cada eje cuenta por separado: con un cuarto de la distancia siempre se llega a tiempo.
        gone = np.abs(now - self.seen).max(axis=(1, 2)) / (self.reach / 4)
        if gone.max(initial=0) < 1:
            return
        moved = gone >= 0.4  # de paso, las que ya van a mitad de camino: mejor un repaso grande que muchos seguidos
        lasts = (self.steps - self.when) / np.maximum(gone, 1e-9)  # pasos que le dura su distancia, al ritmo que lleva
        self.reach[moved & (lasts < OFTEN)] *= 2
        self.reach[moved & (lasts > SELDOM)] /= 2
        np.clip(self.reach, TIGHT, WATCH, out=self.reach)
        self._redo(data, now, moved)

    def refresh(self, data: mujoco.MjData) -> None:
        """Rehace la lista entera."""
        self._redo(data, self._corners(data), np.ones(len(self.spans), bool))

    def _redo(self, data: mujoco.MjData, now: np.ndarray, moved: np.ndarray) -> None:
        self._near(data, now, moved)
        if self.found.shape[1] > len(self.slots):
            self.reach[:], moved = TIGHT, np.ones(len(self.spans), bool)
            self._near(data, now, moved)
        self.seen[moved], self.when[moved] = now[moved], self.steps
        self.at[moved], self.turn[moved] = data.xpos[self.body[moved]], data.xmat[self.body[moved]]
        n = self.found.shape[1]
        if n > len(self.slots) and len(self.slots) < min(SLOTS, self.groups.most):
            raise Full
        if n > len(self.slots):
            raise too_many(n, "parejas de formas a punto de chocar", len(self.slots))
        m, fill, (group, one, two) = self.model, self.slots[:n], self.found
        rolls = group >= self.rolling
        m.pair_geom1[fill], m.pair_geom2[fill] = one, two
        m.pair_dim[fill] = np.where(rolls, 6, 3)
        m.pair_friction[fill] = np.where(rolls[:, None], ROLLING, SLIDING)
        m.pair_friction[fill, 0] = m.pair_friction[fill, 1] = self.mu[group]
        m.pair_geom1[self.slots[n:self.used]], m.pair_geom2[self.slots[n:self.used]] = self.idle
        self.used = n

    def _every(self, i: int) -> np.ndarray:
        """Las parejas de formas del grupo que podrían tocarse alguna vez."""
        if (rows := self.all.get(i)) is None:
            g1, n1, g2, n2, _, never = self.groups[i]
            p, q = np.nonzero(~never) if never is not None else (x.ravel() for x in np.indices((n1, n2)))
            rows = np.stack([np.full(len(p), i), g1 + p, g2 + q])
            if self.banned:
                rows = rows[:, [(int(a), int(b)) not in self.banned for a, b in rows[1:].T]]
            self.all[i] = rows
        return rows

    def _near(self, data: mujoco.MjData, now: np.ndarray, moved: np.ndarray) -> None:
        a, b = self.ends.T
        todo = moved[a] | moved[b]
        kept = self.found[:, ~(todo | self.dropped)[self.found[0]]]
        low, high = now.min(axis=1), now.max(axis=1)
        reach = (self.reach[a] + self.reach[b]) / 2
        todo &= ~self.dropped & ((low[a] - reach[:, None] <= high[b]) & (low[b] - reach[:, None] <= high[a])).all(axis=1)
        which = np.flatnonzero(todo)
        if not len(which):
            self.found = kept
            return
        m = self.model
        busy = np.zeros(len(self.spans) + 1, bool)
        busy[self.ends[which]] = True
        x = np.flatnonzero(busy[self.span_of])
        rot = data.geom_xmat[x].reshape(-1, 3, 3)
        mid, half = np.zeros((3, m.ngeom)), np.zeros((3, m.ngeom))
        mid[:, x] = (data.geom_xpos[x] + np.einsum("nij,nj->ni", rot, m.geom_aabb[x, :3])).T
        half[:, x] = np.einsum("nij,nj->ni", np.abs(rot), m.geom_aabb[x, 3:]).T
        rows = np.concatenate([self._every(int(i)) for i in which], axis=1)
        for k in range(3):  # eje a eje: cada uno deja fuera a la mayoría
            _, one, two = rows
            rows = rows[:, np.abs(mid[k, one] - mid[k, two]) <= half[k, one] + half[k, two] + reach[rows[0]]]
        rows = np.concatenate([kept, rows], axis=1)
        # Siempre en el mismo orden: el resultado no depende de quién se movió antes.
        self.found = rows[:, np.argsort(rows[0], kind="stable")]
