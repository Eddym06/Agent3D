"""Cálculo lineal en memoria: tetraedros de 10 nodos, los mismos que CalculiX (C3D10), sin archivos ni programas de por medio.

El sistema se resuelve con gradiente conjugado y un precondicionador de tres niveles: la malla completa, sus vértices y grupos de vértices
que se mueven como sólidos rígidos. Son métodos de libro (p-multigrid y agregación suavizada); nada depende de CalculiX, que queda como
árbitro en las pruebas y como salida si esto no converge. Unidades: mm, N, MPa.
"""

from __future__ import annotations

import os
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from hashlib import blake2b
from threading import Lock, Timer

import numpy as np
import scipy.linalg as sl
import scipy.sparse as sp
from scipy.sparse.csgraph import connected_components

from ...core import memory

EDGES = np.array([(0, 1), (1, 2), (0, 2), (0, 3), (1, 3), (2, 3)])  # Nodos 4 a 9, orden de CalculiX
_A, _B = 0.5854101966249685, 0.1381966011250105
GAUSS = np.array([[_B, _B, _B], [_A, _B, _B], [_B, _A, _B], [_B, _B, _A]])  # Un punto cerca de cada vértice, en el mismo orden
TOLERANCE, ROUNDS, BATCH = 1e-7, 400, 60_000
_CORES = os.cpu_count() or 2
THREADS = max(1, min(8, max(_CORES // 2, min(4, _CORES - 1))))  # Siempre queda al menos uno libre para la ventana
_pool = ThreadPoolExecutor(THREADS, thread_name_prefix="fea")


GB_PER_NODE = 25e-6  # Medido: de 16 a 25 KB por nodo, entre 1700 y 16 000 nodos


class NotConverged(Exception):
    """No llegó a la tolerancia: hay que usar el otro solver."""


def _gradients(at: np.ndarray) -> np.ndarray:
    """Derivadas de las 10 funciones de forma respecto a (r, s, t)."""
    r, s, t = at
    bary = np.array([1 - r - s - t, r, s, t])
    slope = np.array([[-1.0, -1, -1], [1, 0, 0], [0, 1, 0], [0, 0, 1]])
    return np.vstack([(4 * bary[:, None] - 1) * slope, 4 * (bary[EDGES[:, 0], None] * slope[EDGES[:, 1]] + bary[EDGES[:, 1], None] * slope[EDGES[:, 0]])])


def _shapes(nodes: np.ndarray, tets: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """(derivadas por elemento, punto y nodo en ejes del mundo; peso de cada punto)."""
    corner = nodes[tets]
    grads, weights = [], []
    for at in GAUSS:
        local = _gradients(at)
        jac = np.einsum("ni,enj->eij", local, corner)
        grads.append(np.einsum("eij,nj->eni", np.linalg.inv(jac), local))
        weights.append(np.linalg.det(jac) / 24)
    return np.stack(grads, 1), np.stack(weights, 1)


def _stiffness(grads: np.ndarray, weights: np.ndarray, young: float, poisson: float) -> np.ndarray:
    """Rigidez por elemento en bloques 3×3: (elementos, 10, 10, 3, 3)."""
    lam, mu = young * poisson / ((1 + poisson) * (1 - 2 * poisson)), young / (2 * (1 + poisson))
    outer = np.einsum("eg,egai,egbj->eabij", weights, grads, grads, optimize=True)
    out = lam * outer + mu * outer.swapaxes(-1, -2)
    trace = mu * np.trace(outer, axis1=-2, axis2=-1)
    for i in range(3):
        out[..., i, i] += trace
    return out


def _assemble(tets: np.ndarray, grads: np.ndarray, weights: np.ndarray, young: float, poisson: float, n: int) -> sp.bsr_matrix:
    """Suma los elementos por tandas, para que una malla grande no pida gigas de golpe."""
    m, k = tets.shape
    rows, cols = np.repeat(tets, k, axis=1).ravel().astype(np.int64), np.tile(tets, (1, k)).ravel()
    keys, where = np.unique(rows * n + cols, return_inverse=True)
    where = where.reshape(m, k * k)
    data = np.zeros((len(keys), 9))
    for i in range(0, m, BATCH):
        flat, at = _stiffness(grads[i : i + BATCH], weights[i : i + BATCH], young, poisson).reshape(-1, 9), where[i : i + BATCH].ravel()
        for c in range(9):
            data[:, c] += np.bincount(at, flat[:, c], len(keys))
    data = data.reshape(-1, 3, 3)
    pointer = np.concatenate([[0], np.cumsum(np.bincount(keys // n, minlength=n))])
    return sp.bsr_matrix((data, (keys % n).astype(np.int32), pointer.astype(np.int32)), shape=(3 * n, 3 * n))


def _turns(n: int, constraints: dict[int, np.ndarray]) -> tuple[np.ndarray, np.ndarray]:
    """Ejes propios de cada nodo (n, 3, 3) y qué direcciones quedan libres (n, 3): así también se bloquean direcciones oblicuas."""
    from .solver import reduce_rows

    turn, free = np.tile(np.eye(3), (n, 1, 1)), np.ones((n, 3))
    for node, raw in constraints.items():
        rows = reduce_rows(raw)
        if len(rows) < 3:
            _, _, vt = np.linalg.svd(rows)
            turn[node] = np.vstack([rows, vt[len(rows) :]])
        free[node, : len(rows)] = 0
    return turn, free


def _held(nodes: np.ndarray, constraints: dict[int, np.ndarray]) -> bool:
    """¿Las fijaciones frenan los seis movimientos de un sólido?"""
    if not constraints:
        return False
    size = float(np.linalg.norm(np.ptp(nodes, axis=0)))
    ids = np.concatenate([np.full(len(np.atleast_2d(v)), k) for k, v in constraints.items()])
    rows = np.concatenate([np.atleast_2d(v) for v in constraints.values()])
    grip = np.hstack([rows, np.cross((nodes[ids] - nodes.mean(0)) / size, rows)])
    s = np.linalg.svd(grip.T @ grip, compute_uv=False)
    return bool(s[-1] > 1e-9 * s[0])


def _block_diagonal(blocks: np.ndarray) -> sp.bsr_matrix:
    n = len(blocks)
    return sp.bsr_matrix((blocks, np.arange(n, dtype=np.int32), np.arange(n + 1, dtype=np.int32)), shape=(n * blocks.shape[1], n * blocks.shape[2]))


class _Split:
    """Producto matriz por vector repartido entre hilos, por filas."""

    def __init__(self, a: sp.bsr_matrix):
        cuts = np.unique(np.searchsorted(a.indptr, np.linspace(0, a.indptr[-1], THREADS + 1)))
        cuts[0], cuts[-1] = 0, len(a.indptr) - 1
        self.parts = [(3 * i, 3 * j, sp.bsr_matrix((a.data[a.indptr[i] : a.indptr[j]], a.indices[a.indptr[i] : a.indptr[j]], a.indptr[i : j + 1] - a.indptr[i]),
                                                  shape=(3 * (j - i), a.shape[1]))) for i, j in zip(cuts[:-1], cuts[1:], strict=True) if j > i]

    def __call__(self, x: np.ndarray) -> np.ndarray:
        return np.concatenate(list(_pool.map(lambda part: part[2] @ x, self.parts)))


class _Smoother:
    """Polinomio de Chebyshev sobre los bloques de la diagonal: suaviza el error que los niveles gruesos no ven."""

    def __init__(self, a: sp.bsr_matrix, times: Callable[[np.ndarray], np.ndarray], degree: int = 3):
        self.times, self.degree = times, degree
        self.inverse = np.linalg.inv(_diagonal(a))
        x = np.random.default_rng(0).standard_normal(a.shape[0])
        top = 1.0
        for _ in range(12):
            x /= np.linalg.norm(x)
            x = self.scale(times(x))
            top = float(np.linalg.norm(x))
        self.high, self.low = 1.15 * top, 1.15 * top / 12

    def scale(self, r: np.ndarray) -> np.ndarray:
        return np.einsum("nij,nj->ni", self.inverse, r.reshape(-1, 3)).ravel()

    def __call__(self, b: np.ndarray, x: np.ndarray | None = None) -> np.ndarray:
        middle, half = (self.high + self.low) / 2, (self.high - self.low) / 2
        r = b if x is None else b - self.times(x)
        x = np.zeros_like(b) if x is None else x
        rho = half / middle
        d = self.scale(r) / middle
        for i in range(self.degree):
            x = x + d
            if i + 1 == self.degree:
                break
            r = r - self.times(d)
            new = 1 / (2 * middle / half - rho)
            d = new * rho * d + 2 * new / half * self.scale(r)
            rho = new
        return x


def _diagonal(a: sp.bsr_matrix) -> np.ndarray:
    n = a.shape[0] // 3
    row = np.repeat(np.arange(n), np.diff(a.indptr))
    out = np.tile(np.eye(3), (n, 1, 1))
    hit = a.indices == row
    out[row[hit]] = a.data[hit]
    return out


def _groups(points: np.ndarray, size: int) -> np.ndarray:
    """Reparte los puntos en grupos compactos de unos `size`, partiendo siempre por el lado más largo."""
    group, todo, count = np.zeros(len(points), int), [np.arange(len(points))], 0
    while todo:
        ids = todo.pop()
        if len(ids) <= size:
            group[ids] = count
            count += 1
            continue
        p = points[ids]
        order = ids[np.argsort(p[:, int(np.argmax(np.ptp(p, axis=0)))], kind="stable")]
        half = len(order) // 2
        todo += [order[:half], order[half:]]
    return group


def _rigid(points: np.ndarray, group: np.ndarray, turn: np.ndarray, free: np.ndarray) -> sp.csr_matrix:
    """Cada grupo se mueve como un sólido: 3 traslaciones y 3 giros, en base ortonormal."""
    rows, cols, values, column = [], [], [], 0
    for ids in np.split(np.argsort(group, kind="stable"), np.cumsum(np.bincount(group))[:-1]):
        x, y, z = (points[ids] - points[ids].mean(0)).T
        o, one = np.zeros(len(ids)), np.ones(len(ids))
        modes = np.array([[one, o, o, o, z, -y], [o, one, o, -z, o, x], [o, o, one, y, -x, o]]).transpose(2, 0, 1)
        local = (free[ids][:, :, None] * (turn[ids] @ modes)).reshape(-1, 6)
        u, s, _ = np.linalg.svd(local, full_matrices=False)
        u = u[:, s > 1e-8 * max(float(s[0]), 1e-300)] if s[0] > 0 else u[:, :0]
        if not u.shape[1]:
            continue
        where = (3 * ids[:, None] + np.arange(3)).ravel()
        rows.append(np.repeat(where, u.shape[1]))
        cols.append(np.tile(np.arange(column, column + u.shape[1]), len(where)))
        values.append(u.ravel())
        column += u.shape[1]
    return sp.csr_matrix((np.concatenate(values), (np.concatenate(rows), np.concatenate(cols))), shape=(3 * len(points), column))


class System:
    """Una malla con su material y sus fijaciones, lista para resolver cualquier carga."""

    def __init__(self, nodes: np.ndarray, tets: np.ndarray, young: float, poisson: float, constraints: dict[int, np.ndarray], check: Callable[[], None]):
        n = len(nodes)
        self.tets, self.young, self.poisson = tets, young, poisson
        self.grads, weights = _shapes(nodes, tets)
        if weights.min() <= 0:
            raise NotConverged("elemento del revés")
        stiff = self.stiff = _assemble(tets, self.grads, weights, young, poisson, n)
        links = sp.csr_matrix((np.ones(len(stiff.indices), np.int8), stiff.indices, stiff.indptr), shape=(n, n))
        if not _held(nodes, constraints) or connected_components(links, directed=False)[0] > 1:
            raise NotConverged("pieza sin sujetar del todo o en trozos sueltos")
        check()
        turn, free = _turns(n, constraints)
        # K en los ejes de cada nodo, con las direcciones bloqueadas fuera del sistema.
        row = np.repeat(np.arange(n), np.diff(stiff.indptr))
        side = self.side = turn * free[:, :, None]
        moved = side[row] @ stiff.data @ side[stiff.indices].swapaxes(1, 2)
        held = row == stiff.indices
        scale = float(np.trace(stiff.data[held], axis1=1, axis2=2).mean()) / 3
        moved[held] += scale * np.einsum("ni,ij->nij", 1 - free[row[held]], np.eye(3))
        a = sp.bsr_matrix((moved, stiff.indices, stiff.indptr), shape=stiff.shape)

        # Nivel 2: los vértices. Un nodo de arista vale la media de sus extremos.
        corners = np.unique(tets[:, :4])
        index = np.full(n, -1)
        index[corners] = np.arange(len(corners))
        middle, first = np.unique(tets[:, 4:], return_index=True)
        ends = tets[first // 6][np.arange(len(first))[:, None], EDGES[first % 6]]
        r = np.concatenate([corners, middle, middle])
        c = np.concatenate([corners, ends[:, 0], ends[:, 1]])
        w = np.concatenate([np.ones(len(corners)), np.full(2 * len(middle), 0.5)])
        order = np.argsort(r, kind="stable")
        r, c, w = r[order], c[order], w[order]
        blocks = w[:, None, None] * (side[r] @ side[c].swapaxes(1, 2))
        pointer = np.concatenate([[0], np.cumsum(np.bincount(r, minlength=n))]).astype(np.int32)
        self.up = sp.bsr_matrix((blocks, index[c].astype(np.int32), pointer), shape=(3 * n, 3 * len(corners)))
        self.down = self.up.T.tobsr((3, 3))
        a2 = (self.down @ a @ self.up).tobsr((3, 3))
        a2 = (a2 + _block_diagonal(scale * np.einsum("ni,ij->nij", 1 - free[corners], np.eye(3)))).tobsr((3, 3))
        check()
        self.times, self.times2 = _Split(a), _Split(a2)
        self.smooth, self.smooth2 = _Smoother(a, self.times), _Smoother(a2, self.times2)

        # Nivel 3: grupos de vértices que se mueven como sólidos, suavizados un paso.
        tent = _rigid(nodes[corners], _groups(nodes[corners], max(12, len(corners) // 500)), turn[corners], free[corners])
        self.up3 = (tent - (4 / 3 / self.smooth2.high) * (_block_diagonal(self.smooth2.inverse) @ (a2 @ tent))).tocsr()
        self.down3 = self.up3.T.tocsr()
        a3 = (self.down3 @ (a2 @ self.up3)).toarray()
        a3[np.diag_indices_from(a3)] += 1e-12 * np.trace(a3) / len(a3)
        # La inversa entera: se usa decenas de veces por carga y multiplicar cuesta mucho menos que sustituir.
        factor = sl.cho_factor(np.asfortranarray(a3), lower=True, overwrite_a=True, check_finite=False)[0]
        inverse, wrong = sl.lapack.dpotri(factor, lower=1, overwrite_c=1)
        if wrong:
            raise NotConverged("nivel grueso sin inversa")
        self.coarse = np.tril(inverse) + np.tril(inverse, -1).T

    def _precondition(self, b: np.ndarray) -> np.ndarray:
        x = self.smooth(b)
        b2 = self.down @ (b - self.times(x))
        y = self.smooth2(b2)
        y = y + self.up3 @ (self.coarse @ (self.down3 @ (b2 - self.times2(y))))
        y = self.smooth2(b2, y)
        return self.smooth(b, x + self.up @ y)

    def solve(self, forces: np.ndarray, check: Callable[[], None]) -> dict[str, np.ndarray]:
        b = (self.side @ forces[:, :, None]).ravel()
        x, r = np.zeros_like(b), b.copy()
        goal, z = TOLERANCE * float(np.linalg.norm(b)), self._precondition(r)
        d, rz, rounds = z.copy(), float(r @ z), 0
        while float(np.linalg.norm(r)) > goal:
            check()
            rounds += 1
            q = self.times(d)
            bend = float(d @ q)
            if rounds > ROUNDS or not np.isfinite(bend) or bend <= 0:
                raise NotConverged(f"{rounds} vueltas")
            step = rz / bend
            x += step * d
            r -= step * q
            z = self._precondition(r)
            rz, old = float(r @ z), rz
            d = z + rz / old * d
        move = np.einsum("nji,nj->ni", self.side, x.reshape(-1, 3))
        force = (self.stiff @ move.ravel()).reshape(-1, 3)
        return {"displacement": move, "force": force, **_recover(self.tets, self.grads, move, self.young, self.poisson, len(move))}


_last: tuple[str, System] | None = None  # Solo la última: ocupa cientos de MB
_guard = Lock()
_timer: Timer | None = None
_IDLE_S = 180.0


def _arm_idle() -> None:
    """Libera el sistema FEA tras unos minutos sin uso para no retener cientos de MB."""
    global _timer
    if _timer is not None:
        _timer.cancel()
    _timer = Timer(_IDLE_S, forget)
    _timer.daemon = True
    _timer.start()


def forget() -> None:
    global _last, _timer
    with _guard:
        if _timer is not None:
            _timer.cancel()
            _timer = None
        _last = None


memory.cleaners.append(forget)


def solve(nodes: np.ndarray, tets: np.ndarray, young: float, poisson: float, constraints: dict[int, np.ndarray], forces: np.ndarray,
          check: Callable[[], None] = lambda: None) -> dict[str, np.ndarray]:
    """Desplazamiento, tensión, deformación, fuerza interna y error estimado por nodo. Si solo cambian las cargas, aprovecha lo ya preparado."""
    global _last
    key = blake2b(repr((young, poisson)).encode())
    for part in (nodes, tets, np.fromiter(constraints, int, len(constraints)), *constraints.values()):
        key.update(np.ascontiguousarray(part).tobytes())
    name = key.hexdigest()
    with _guard:
        system = _last[1] if _last and _last[0] == name else None
        if system is None:
            _last = None  # Suelta la memoria de la anterior antes de preparar otra
        else:
            _arm_idle()
    if system is None:
        system = System(nodes, tets, young, poisson, constraints, check)
        with _guard:
            _last = (name, system)
            _arm_idle()
    return system.solve(forces, check)


def _recover(tets: np.ndarray, grads: np.ndarray, move: np.ndarray, young: float, poisson: float, n: int) -> dict[str, np.ndarray]:
    """Tensiones: de los puntos de cálculo a los nodos de cada elemento y luego la media entre los elementos que comparten el nodo, como CalculiX."""
    slope = np.einsum("egai,eaj->egij", grads, move[tets])
    strain = (slope + slope.swapaxes(-1, -2)) / 2
    lam, mu = young * poisson / ((1 + poisson) * (1 - 2 * poisson)), young / (2 * (1 + poisson))
    stress = 2 * mu * strain + lam * np.trace(strain, axis1=-2, axis2=-1)[..., None, None] * np.eye(3)
    pick = ([0, 1, 2, 0, 1, 2], [0, 1, 2, 1, 2, 0])
    # Valor en los vértices de la recta que pasa por los puntos de Gauss; en las aristas, la media.
    out = np.linalg.inv(np.column_stack([1 - GAUSS.sum(1), GAUSS]))
    spread = np.vstack([out, (out[EDGES[:, 0]] + out[EDGES[:, 1]]) / 2])
    count = np.bincount(tets.ravel(), minlength=n).clip(1)[:, None]

    def average(field: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        local = np.einsum("ng,egc->enc", spread, field[..., pick[0], pick[1]])
        flat = local.reshape(-1, 6)
        return np.stack([np.bincount(tets.ravel(), flat[:, c], n) for c in range(6)], 1) / count, local

    stress_n, local = average(stress)
    strain_n, _ = average(strain)
    # Error: cuánto discrepan los elementos vecinos en el mismo nodo, frente a la tensión que hay allí.
    gap = local - stress_n[tets]
    gap = np.sqrt((gap[..., :3] ** 2).sum(-1) + 2 * (gap[..., 3:] ** 2).sum(-1))
    size = np.sqrt((stress_n[:, :3] ** 2).sum(1) + 2 * (stress_n[:, 3:] ** 2).sum(1))
    # Cada elemento vale lo que su peor nodo: el de una esquina no tiene vecinos con quien comparar.
    worst = np.bincount(tets.ravel(), np.repeat(gap.max(1), tets.shape[1]), n) / count[:, 0]
    return {"stress": stress_n, "strain": strain_n, "error": 100 * worst / np.maximum(size, 1e-3 * size.max() + 1e-300)}
