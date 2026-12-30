"""Salud de una malla: une vértices, orienta las caras y cuenta huecos, aristas imposibles y cortes consigo misma."""

from __future__ import annotations

from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from typing import Any

import numpy as np
from scipy.sparse import coo_array
from scipy.sparse.csgraph import connected_components
from scipy.spatial import cKDTree

MAX_CROSS = 1_000_000  # Triángulos: por encima no se busca si se corta a sí misma


@dataclass
class Report:
    closed: bool = True
    holes: int = 0
    hole_span: float = 0.0  # mm, del hueco mayor
    crowded: int = 0  # Aristas con más de dos caras
    inverted: int = 0  # Cuerpos con las caras hacia dentro, ya girados
    turned: int = 0  # Triángulos sueltos girados
    one_sided: bool = False
    bodies: int = 1
    healed: int = 0
    dropped: int = 0
    crossings: int | None = 0  # None = sin comprobar
    crossing_at: list[float] | None = None


@dataclass
class Edges:
    """Aristas sin repetir y las caras de cada una."""

    ends: np.ndarray  # (e, 2)
    count: np.ndarray  # caras por arista
    pairs: np.ndarray  # (k, 2) caras vecinas, solo donde hay exactamente dos
    pair_edge: np.ndarray  # arista de cada pareja
    same_way: np.ndarray  # la recorren en el mismo sentido: una está al revés
    balance: np.ndarray  # recorridos en un sentido menos en el otro


def edges_of(f: np.ndarray) -> Edges:
    directed = f[:, [0, 1, 1, 2, 2, 0]].reshape(-1, 2)
    owner = np.repeat(np.arange(len(f)), 3)
    low, high = directed.min(axis=1), directed.max(axis=1)
    key = low * (int(f.max()) + 1 if len(f) else 1) + high
    order = np.argsort(key, kind="stable")
    _, first, count = np.unique(key[order], return_index=True, return_counts=True)
    forward = (directed[:, 0] == low)[order]
    two = first[count == 2]
    return Edges(np.stack([low[order][first], high[order][first]], axis=1), count, np.stack([owner[order][two], owner[order][two + 1]], axis=1),
                 np.nonzero(count == 2)[0], forward[two] == forward[two + 1], np.add.reduceat(np.where(forward, 1, -1), first) if len(first) else first)


def groups(n: int, pairs: np.ndarray) -> tuple[int, np.ndarray]:
    graph = coo_array((np.ones(len(pairs), np.int8), (pairs[:, 0], pairs[:, 1])), shape=(n, n))
    return connected_components(graph, directed=False)


def areas(v: np.ndarray, f: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Normal unitaria y área de cada triángulo."""
    cross = np.cross(v[f[:, 1]] - v[f[:, 0]], v[f[:, 2]] - v[f[:, 0]])
    size = np.linalg.norm(cross, axis=1)
    return cross / np.where(size > 0, size, 1)[:, None], size / 2


def _volumes(v: np.ndarray, f: np.ndarray, label: np.ndarray, n: int) -> np.ndarray:
    a, b, c = v[f[:, 0]], v[f[:, 1]], v[f[:, 2]]
    return np.bincount(label, np.einsum("ij,ij->i", a, np.cross(b, c)) / 6, n)


def _inside(p: np.ndarray, v: np.ndarray, f: np.ndarray) -> bool:
    """¿Está el punto dentro de esa superficie cerrada? Cuenta cruces de un rayo oblicuo."""
    ray = np.array([0.5773, 0.2113, 0.7887])
    a, e1, e2 = v[f[:, 0]], v[f[:, 1]] - v[f[:, 0]], v[f[:, 2]] - v[f[:, 0]]
    h = np.cross(ray, e2)
    det = np.einsum("ij,ij->i", e1, h)
    ok = np.abs(det) > 1e-14
    s = p - a[ok]
    x = np.einsum("ij,ij->i", s, h[ok]) / det[ok]
    q = np.cross(s, e1[ok])
    y, t = q @ ray / det[ok], np.einsum("ij,ij->i", e2[ok], q) / det[ok]
    return bool(((x >= 0) & (y >= 0) & (x + y <= 1) & (t > 0)).sum() % 2)


def _clean(v: np.ndarray, f: np.ndarray, report: Report) -> tuple[np.ndarray, np.ndarray]:
    """Fuera los triángulos sin área o repetidos y los vértices que nadie usa."""
    before = len(f)
    f = f[(f[:, 0] != f[:, 1]) & (f[:, 1] != f[:, 2]) & (f[:, 0] != f[:, 2])]
    if len(f):
        _, keep = np.unique(np.sort(f, axis=1), axis=0, return_index=True)
        f = f[np.sort(keep)]
    report.dropped += before - len(f)
    used, index = np.unique(f, return_inverse=True)
    return v[used], index.reshape(-1, 3).astype(np.int64)


def repair(v: np.ndarray, f: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray, Report]:
    """Lo que se puede arreglar sin inventar forma: unir grietas de redondeo y orientar. Los huecos no se tapan.

    Devuelve vértices, caras, cuerpo de cada cara e informe. `v` en mm.
    """
    r = Report()
    v, f = _clean(v, f, r)
    if not len(f):
        return v, f, np.zeros(0, int), r
    span = float(np.linalg.norm(np.ptp(v, axis=0)))
    e = edges_of(f)
    if (e.count == 1).any():
        # Solo se unen vértices del borde: el resto ya estaba bien pegado.
        rim = np.unique(e.ends[e.count == 1])
        near = cKDTree(v[rim]).query_pairs(max(span * 1e-5, 1e-6), output_type="ndarray")
        if len(near):
            _, label = groups(len(rim), near)
            first = np.full(label.max() + 1, len(v))
            np.minimum.at(first, label, rim)
            to = np.arange(len(v))
            to[rim] = first[label]
            r.healed = int((to != np.arange(len(v))).sum())
            v, f = _clean(v, to[f], r)
            e = edges_of(f)

    # Orientación: cada cara existe dos veces, tal cual y girada; las vecinas se unen con la versión que casa.
    n = len(f)
    a, b = e.pairs[:, 0], e.pairs[:, 1]
    links = np.concatenate([np.stack([a, np.where(e.same_way, b + n, b)], 1), np.stack([a + n, np.where(e.same_way, b, b + n)], 1)])
    _, double = groups(2 * n, links)
    bodies, label = groups(n, e.pairs)
    r.one_sided = bool((double[:n] == double[n:]).any())
    if not r.one_sided and e.same_way.any():
        lead = np.full(bodies, -1)
        lead[label[::-1]] = np.arange(n)[::-1]  # Primera cara de cada cuerpo
        flip = double[:n] != double[lead[label]]
        share = np.bincount(label, flip, bodies) / np.bincount(label, minlength=bodies)
        flip ^= share[label] > 0.5  # Manda la mayoría del cuerpo.
        f = np.where(flip[:, None], f[:, [0, 2, 1]], f)
        r.turned = int(flip.sum())

    center = v.mean(axis=0)
    volume = _volumes(v - center, f, label, bodies)
    if bodies <= 400:
        for i in np.nonzero(volume < 0)[0]:
            mine = label == i
            point = v[f[mine][0]].mean(axis=0)
            around = np.nonzero(volume > 0)[0]
            if any(_inside(point, v, f[label == j]) for j in around):
                continue  # Es el hueco interior de otro cuerpo: así debe estar.
            f[mine] = f[mine][:, [0, 2, 1]]
            r.inverted += 1

    e = edges_of(f)
    r.crowded = int((e.count > 2).sum())
    open_edges = e.count == 1
    r.closed = bool((e.balance == 0).all()) and not r.one_sided
    if open_edges.any():
        rim = e.ends[open_edges]
        ids, index = np.unique(rim, return_inverse=True)
        r.holes, hole = groups(len(ids), index.reshape(-1, 2))
        for k in range(min(r.holes, 200)):
            r.hole_span = max(r.hole_span, float(np.linalg.norm(np.ptp(v[ids[hole == k]], axis=0))))
    return v, f, _bodies(v, f, label, bodies, r), r


def _bodies(v: np.ndarray, f: np.ndarray, label: np.ndarray, n: int, r: Report) -> np.ndarray:
    """Cuerpos separados. Un hueco interior va con el cuerpo que lo rodea."""
    if n > 1:
        volume = _volumes(v - v.mean(axis=0), f, label, n)
        if n <= 400:
            for i in np.nonzero(volume < 0)[0]:
                point = v[f[label == i][0]].mean(axis=0)
                for j in np.nonzero(volume > 0)[0]:
                    if _inside(point, v, f[label == j]):
                        label = np.where(label == i, j, label)
                        break
        _, label = np.unique(label, return_inverse=True)
        n = int(label.max()) + 1
    r.bodies = n
    return label


# --- Cortes consigo misma -------------------------------------------------------------------------


def _spread(x: np.ndarray) -> np.ndarray:
    """Separa los 10 bits de cada coordenada para entrelazarlos (orden Z)."""
    x = x.astype(np.uint64)
    for shift, mask in ((16, 0x30000FF), (8, 0x300F00F), (4, 0x30C30C3), (2, 0x9249249)):
        x = (x | (x << np.uint64(shift))) & np.uint64(mask)
    return x


PAIRS = 60_000  # Parejas que se miran juntas
HANDS = 4


def crossings(v: np.ndarray, f: np.ndarray, tick: Callable[[], None] = lambda: None, spots: list[np.ndarray] | None = None) -> tuple[int, list[float] | None]:
    """Parejas de triángulos que se atraviesan y un punto donde ocurre; en `spots`, si se da, todos los puntos. Dos caras apoyadas en el mismo plano no cuentan."""
    n = len(f)
    if n < 2:
        return 0, None
    span = float(np.ptp(v, axis=0).max()) or 1.0
    tri = v[f]
    mid = (tri.mean(axis=1) - v.min(axis=0)) / span
    code = sum(_spread((mid[:, k] * 1023).astype(np.int64)) << np.uint64(k) for k in range(3))
    order = np.argsort(code, kind="stable")
    f, tri = f[order], tri[order]
    # Árbol de cajas completo: cada nivel junta de dos en dos.
    depth = int(np.ceil(np.log2(n)))
    lo, hi = np.full((1 << depth, 3), np.inf), np.full((1 << depth, 3), -np.inf)
    lo[:n], hi[:n] = tri.min(axis=1), tri.max(axis=1)
    levels = [(lo, hi)]
    for _ in range(depth):
        a, b = levels[-1]
        levels.append((np.minimum(a[::2], a[1::2]), np.maximum(b[::2], b[1::2])))
    eps = span * 1e-6
    total, where = 0, None
    stack = [(depth, np.zeros((1, 2), np.int64))]
    with ThreadPoolExecutor(HANDS) as pool:
        while stack:
            level, pairs = stack.pop()
            if level == 0:
                pairs = pairs[pairs[:, 0] != pairs[:, 1]]
                # Casi todo es cuenta con matrices, que corre fuera del candado de Python: a trozos y a la vez.
                parts = [pairs[k:k + PAIRS] for k in range(0, len(pairs), PAIRS)]
                for hits, at in pool.map(lambda p: _cross(f, tri, p, eps, spots), parts) if len(parts) > 1 else [_cross(f, tri, p, eps, spots) for p in parts]:
                    total += hits
                    where = where or at
                continue
            tick()
            a, b = pairs[:, 0], pairs[:, 1]
            apart = a != b
            kids = np.concatenate([np.stack([2 * a, 2 * b], 1), np.stack([2 * a, 2 * b + 1], 1), np.stack([2 * a + 1, 2 * b + 1], 1),
                                   np.stack([2 * a[apart] + 1, 2 * b[apart]], 1)])
            low, high = levels[level - 1]
            i, j = kids[:, 0], kids[:, 1]
            kids = kids[((low[i] <= high[j]) & (low[j] <= high[i])).all(axis=1)]
            for k in range(0, len(kids), 500_000):
                stack.append((level - 1, kids[k:k + 500_000]))
    return total, where


def _cross(f: np.ndarray, tri: np.ndarray, pairs: np.ndarray, eps: float, spots: list[np.ndarray] | None = None) -> tuple[int, list[float] | None]:
    """¿Alguna arista de uno atraviesa el interior del otro? Las que salen de un vértice compartido no cuentan."""
    hit = np.zeros(len(pairs), bool)
    at: list[float] | None = None
    shared = (f[pairs[:, 0]][:, :, None] == f[pairs[:, 1]][:, None, :]).any(axis=2).sum(axis=1)
    keep = np.nonzero(shared < 2)[0]
    for a, b in ((0, 1), (1, 0)):
        i, j = pairs[keep, a], pairs[keep, b]
        base, e1, e2 = tri[j, 0], tri[j, 1] - tri[j, 0], tri[j, 2] - tri[j, 0]
        normal = np.cross(e1, e2)
        size = np.linalg.norm(normal, axis=1)
        fine = size > 1e-12
        normal = normal / np.where(fine, size, 1)[:, None]
        side = np.einsum("nki,ni->nk", tri[i] - base[:, None], normal)
        for p, q in ((0, 1), (1, 2), (2, 0)):
            d0, d1 = side[:, p], side[:, q]
            go = np.nonzero(fine & (np.minimum(d0, d1) < -eps) & (np.maximum(d0, d1) > eps))[0]
            if not len(go):
                continue
            x = tri[i[go], p] + (tri[i[go], q] - tri[i[go], p]) * (d0[go] / (d0[go] - d1[go]))[:, None]
            w = x - base[go]
            u1 = np.einsum("ij,ij->i", np.cross(w, e2[go]), normal[go]) / size[go]
            u2 = np.einsum("ij,ij->i", np.cross(e1[go], w), normal[go]) / size[go]
            inner = (u1 > 1e-6) & (u2 > 1e-6) & (u1 + u2 < 1 - 1e-6)
            hit[keep[go[inner]]] = True
            if spots is not None and inner.any():
                spots.append(x[inner])
            if at is None and inner.any():
                at = [round(float(c), 3) for c in x[np.argmax(inner)]]
    return int(hit.sum()), at


def _n(x: float) -> str:
    return f"{x:.1f}".replace(".", ",")


def describe(r: Report, name: str) -> list[dict[str, Any]]:
    """Lo encontrado, en frases. Cada una dice también qué consecuencia tiene."""
    out: list[dict[str, Any]] = []

    def say(code: str, text: str, **extra: Any) -> None:
        out.append({"code": code, "message": f"«{name}»: {text}", **extra})

    if r.holes:
        what = "un hueco" if r.holes == 1 else f"{r.holes} huecos"
        say("mesh_open", f"está abierta, con {what} (el mayor, de {_n(r.hole_span)} mm). Sin cerrar no hay volumen ni masa fiables.", holes=r.holes)
    elif not r.closed:
        say("mesh_open", "no encierra un volumen claro: volumen y masa no son fiables.")
    if r.crossings:
        near = f", cerca de X {_n(r.crossing_at[0])}, Y {_n(r.crossing_at[1])}, Z {_n(r.crossing_at[2])}" if r.crossing_at else ""
        say("mesh_crossing", f"se corta a sí misma en {r.crossings} sitios{near}. El volumen puede contar partes dos veces.", at=r.crossing_at)
    elif r.crossings is None:
        say("mesh_unchecked", "tiene demasiados triángulos para comprobar si se corta a sí misma.")
    if r.inverted:
        say("mesh_inverted", "venía del revés, con las caras hacia dentro. Se ha girado.")
    elif r.turned:
        say("mesh_inverted", f"tenía {r.turned} triángulos del revés. Se han girado.")
    if r.one_sided:
        say("mesh_one_sided", "tiene una superficie sin dentro ni fuera: volumen y masa no son fiables.")
    if r.crowded:
        say("mesh_crowded", f"tiene {r.crowded} aristas donde se juntan más de dos caras.")
    return out


