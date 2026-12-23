"""Zonas de una malla: agrupa triángulos en caras planas, cilíndricas, cónicas, esféricas o curvas.

Una malla no guarda sus superficies; aquí se deducen para poder señalar, medir y encajar. Lo deducido es aproximado.
"""

from __future__ import annotations

import hashlib
import math
from typing import Any

import numpy as np

from ...core.geometry import MeshData
from ...core.models import Face
from .mesh_check import Edges, areas, edges_of, groups

SMOOTH = math.cos(math.radians(28))  # Más que esto entre dos triángulos es una arista
FLAT = math.cos(math.radians(0.1))
MAX_REGIONS = 3000


def _bend(v: np.ndarray, f: np.ndarray, n: np.ndarray, area: np.ndarray, e: Edges, span: float) -> tuple[np.ndarray, np.ndarray]:
    """Por pareja de vecinas: coseno entre normales y si están en el mismo plano."""
    a, b = e.pairs[:, 0], e.pairs[:, 1]
    cos = np.einsum("ij,ij->i", n[a], n[b])
    # La normal de una esquirla es ruido: se le perdona el ángulo que explica el redondeo de sus vértices.
    side = np.linalg.norm(v[f] - v[f[:, [1, 2, 0]]], axis=2).max(axis=1)
    height = 2 * area / np.maximum(side, 1e-300)
    noise = span * 2e-6 / np.maximum(np.minimum(height[a], height[b]), 1e-300)
    return cos, (cos > FLAT) | ((cos > 0.9) & (np.arccos(np.clip(cos, -1, 1)) < noise))


def regions(v: np.ndarray, f: np.ndarray) -> tuple[np.ndarray, list[dict[str, Any]]]:
    """Zona de cada triángulo y descripción de cada zona."""
    n, area = areas(v, f)
    span = float(np.linalg.norm(np.ptp(v, axis=0))) or 1.0
    e = edges_of(f)
    cos, flat = _bend(v, f, n, area, e, span)
    count, facet = groups(len(f), e.pairs[flat])

    size = np.bincount(facet, area, count)
    normal = np.stack([np.bincount(facet, n[:, k] * area, count) for k in range(3)], 1)
    normal /= np.maximum(np.linalg.norm(normal, axis=1, keepdims=True), 1e-300)
    # Una curva muy fina también encadena triángulos casi coplanares: si el conjunto se aparta del plano, no es una cara plana.
    middle = np.stack([np.bincount(facet, v[f].mean(axis=1)[:, k] * area, count) for k in range(3)], 1) / np.maximum(size, 1e-300)[:, None]
    off = np.abs(np.einsum("nki,ni->nk", v[f] - middle[facet][:, None], normal[facet])).max(axis=1)
    warp = np.zeros(count)
    np.maximum.at(warp, facet, off)
    bent = warp > span * 1e-4
    if bent.any():
        lonely = bent[facet]
        facet = np.where(lonely, count + np.cumsum(lonely), facet)
        _, facet = np.unique(facet, return_inverse=True)
        count = int(facet.max()) + 1
        size = np.bincount(facet, area, count)
        normal = np.stack([np.bincount(facet, n[:, k] * area, count) for k in range(3)], 1)
        normal /= np.maximum(np.linalg.norm(normal, axis=1, keepdims=True), 1e-300)

    fa, fb = facet[e.pairs[:, 0]], facet[e.pairs[:, 1]]
    soft = (fa != fb) & (cos > SMOOTH)
    fa, fb = fa[soft], fb[soft]
    rival, around = np.zeros(count), np.zeros(count)
    np.maximum.at(rival, fa, size[fb])
    np.maximum.at(rival, fb, size[fa])
    _, once = np.unique(np.minimum(fa, fb) * count + np.maximum(fa, fb), return_index=True)
    np.add.at(around, fa[once], size[fb[once]])
    np.add.at(around, fb[once], size[fa[once]])
    # Sin vecinas suaves, o mucho mayor que ellas: es un plano y no un lado de una curva.
    plane = (rival == 0) | ((size > 3 * rival) & (size > 1.3 * around) & (size > 1e-5 * area.sum()))

    link = np.stack([fa, fb], 1)
    corners = v[f]
    tri_of = _split(facet, np.ones(len(f), bool))
    out = np.full(count, -1)
    found: list[dict[str, Any]] = []

    def add(ids: np.ndarray, d: dict[str, Any]) -> None:
        out[ids] = len(found)
        found.append(d)

    def fit(ids: np.ndarray) -> dict[str, Any] | None:
        return _fit(v, f[np.concatenate([tri_of[i] for i in ids])], normal[ids], size[ids], span)

    def loose() -> list[np.ndarray]:
        """Zonas curvas todavía sin nombre, cada una de una pieza."""
        free = (out < 0) & ~plane
        _, sub = groups(count, link[free[link].all(axis=1)])
        return list(_split(sub, free).values())

    def absorb() -> None:
        """Facetas sueltas que tocan un cilindro y caen en él: triángulos irregulares junto a un agujero, por ejemplo."""
        for _ in range(200):
            grown = False
            for x, y in ((0, 1), (1, 0)):
                k = np.nonzero((out[link[:, x]] >= 0) & (out[link[:, y]] < 0))[0]
                for i, j in {(int(out[link[q, x]]), int(link[q, y])) for q in k}:
                    d = found[i]
                    if d["kind"] == "cylinder" and out[j] < 0 and abs(normal[j] @ d["axis"]) < 0.3 and _gap(corners[tri_of[j]], d).max() < _slack(d["radius"], span):
                        out[j] = i
                        grown = True
            if not grown:
                return

    for ids in loose():
        if d := fit(ids):
            add(ids, d)
    absorb()
    hints = np.eye(3)
    for i in np.argsort(-size)[:40]:
        if plane[i] and len(hints) < 9 and (np.abs(hints @ normal[i]) < 0.9999).all():
            hints = np.vstack([hints, normal[i]])
    # Mezcla de curvas (un canto redondeado que sigue por la esquina): se sacan los cilindros uno a uno. Aquí entran también los planos
    # con vecinas suaves, porque junto a un agujero un cilindro tiene triángulos grandes que lo parecen.
    free = out < 0
    _, sub = groups(count, link[free[link].all(axis=1)])
    for ids in _split(sub, free).values():
        if (~plane[ids]).sum() > 8 and len(found) < MAX_REGIONS:
            mine = np.concatenate([tri_of[i] for i in ids])
            local = np.searchsorted(ids, link[np.isin(link, ids).all(axis=1)])
            for some, d in _cylinders(v, f[mine], np.repeat(np.arange(len(ids)), [len(tri_of[i]) for i in ids]), normal[ids], size[ids], local, span, hints):
                add(ids[some], d)
    absorb()
    for ids in np.nonzero(plane & (out < 0))[0]:
        add(np.array([ids]), {"kind": "plane"})
    for ids in loose():
        if d := fit(ids):
            add(ids, d)
            continue
        if len(ids) <= 3 and size[ids].min() > 1e-3 * size.sum():  # Dos planos que se juntan en ángulo suave.
            for i in ids:
                add(np.array([i]), {"kind": "plane"})
    for ids in loose():
        add(ids, {"kind": "other"})
    out, found = _merge(out, found, link, fit)

    zone = out[facet]
    if len(found) > MAX_REGIONS:  # Un escaneo con ruido: las zonas pequeñas se juntan en una sola.
        total = np.bincount(zone, area, len(found))
        big = np.sort(np.argsort(-total)[: MAX_REGIONS - 1])
        new = np.full(len(found), len(big))
        new[big] = np.arange(len(big))
        zone, found = new[zone], [*(found[i] for i in big), {"kind": "other"}]
    return zone, found


def _cylinders(v: np.ndarray, f: np.ndarray, facet: np.ndarray, n: np.ndarray, size: np.ndarray, link: np.ndarray, span: float,
               hints: np.ndarray) -> list[tuple[np.ndarray, dict[str, Any]]]:
    """Cilindros dentro de una zona que mezcla curvas: dos facetas vecinas dan el eje, y se queda lo que toca y encaja.

    `hints` son direcciones probables (normales de los planos): junto a un agujero los triángulos salen torcidos y su cruce no da el eje."""
    out: list[tuple[np.ndarray, dict[str, Any]]] = []
    free = np.ones(len(n), bool)
    corners, tris = v[f], _split(facet, np.ones(len(f), bool))
    halves = (corners + corners[:, [1, 2, 0]]) / 2
    misses = work = 0

    def reach(seed: int, d: dict[str, Any]) -> np.ndarray:
        """Facetas libres sobre ese cilindro a las que se llega desde `seed`."""
        worst = np.zeros(len(n))
        np.maximum.at(worst, facet, _gap(corners, d).max(axis=1))
        fits = free & (worst < _slack(d["radius"], span)) & (np.abs(n @ d["axis"]) < 0.3)
        # Un rectángulo siempre cabe en algún cilindro: sus lados han de ser cuerdas cortas.
        worst[:] = 0
        np.maximum.at(worst, facet, _gap(halves, d).max(axis=1))
        fits &= worst < 0.035 * d["radius"]
        _, sub = groups(len(n), link[fits[link].all(axis=1)])
        return np.nonzero(fits & (sub == sub[seed]))[0]

    for seed in np.argsort(-size)[:400]:
        # Cada intento mira toda la zona: en un escaneo enorme no hay cilindros que compensen la espera.
        work += len(f)
        if misses > 30 or len(out) > 200 or work > 4_000_000:
            break
        if not free[seed]:
            continue
        beside = np.concatenate([link[link[:, 0] == seed, 1], link[link[:, 1] == seed, 0]])
        best: tuple[np.ndarray, dict[str, Any]] | None = None
        for other in sorted({int(x) for x in beside if free[x]}, key=lambda x: -size[x])[:3]:
            p = np.concatenate([corners[tris[int(seed)]], corners[tris[other]]]).reshape(-1, 3)
            for axis in (np.cross(n[seed], n[other]), *hints):
                length = np.linalg.norm(axis)
                if length < 1e-4 or max(abs(n[seed] @ axis), abs(n[other] @ axis)) > 0.3 * length:
                    continue
                d = _around(p, _positive(axis / length))
                if not 0 < d["radius"] < span * 5 or _gap(p, d).max() > _slack(d["radius"], span):
                    continue
                some = reach(int(seed), d)
                if best is None or len(some) > len(best[0]):
                    best = some, d
        if best and len(best[0]) >= 4 and seed in best[0]:  # Tres siempre encajan: un plano y los dos lados que lo rodean.
            # Dos facetas estrechas dan un radio poco fino: con las que ya encajan se afina y se vuelve a mirar qué más entra.
            for _ in range(4):
                d = _around(corners[np.isin(facet, best[0])].reshape(-1, 3), best[1]["axis"])
                some = reach(int(seed), d)
                if len(some) <= len(best[0]):
                    break
                best = some, d
            kept, fit = best
            if (n[kept] @ n[seed]).min() > math.cos(math.radians(18)) and (n[kept] @ n[kept[0]]).min() > math.cos(math.radians(18)):
                misses += 1  # Casi plano: en una superficie libre cualquier trocito se parece a un cilindro.
                continue
            out.append((kept, fit))
            free[kept] = False
            misses = 0
        else:
            misses += 1
    # Un toro también se deja cortar en rodajas casi cilíndricas: se las reconoce porque la de al lado es igual y está algo girada.
    owner = np.full(len(n), -1)
    for i, (some, _) in enumerate(out):
        owner[some] = i
    touch = np.unique(owner[link], axis=0)
    touch = touch[(touch >= 0).all(axis=1) & (touch[:, 0] != touch[:, 1])]
    known = [bool((np.abs(hints @ d["axis"]) > 0.99996).any()) for _, d in out]
    fake: set[int] = set()
    for i, j in touch:
        a, b = out[i][1], out[j][1]
        if abs(a["radius"] - b["radius"]) < 0.2 * a["radius"] and 0.88 < abs(float(a["axis"] @ b["axis"])) < 0.99996:
            # De tamaño parecido son dos rodajas; si no, la grande es de verdad y la otra un trozo mal ajustado.
            sizes = {int(k): size[out[k][0]].sum() for k in (i, j)}
            fake |= {k for k, x in sizes.items() if x < 4 * min(sizes.values())}
    before = -1
    while len(fake) != before:  # Y las rodajas sueltas que las tocan.
        before = len(fake)
        fake |= {int(x) for i, j in touch for x, y in ((i, j), (j, i)) if int(y) in fake and not known[x] and size[out[x][0]].sum() < 4 * size[out[y][0]].sum()}
    return [x for i, x in enumerate(out) if i not in fake]


def _around(p: np.ndarray, axis: np.ndarray) -> dict[str, Any]:
    """El cilindro de ese eje que mejor pasa por los puntos."""
    x = np.cross(axis, [1, 0, 0] if abs(axis[0]) < 0.8 else [0, 1, 0])
    x /= np.linalg.norm(x)
    y, base = np.cross(axis, x), p.mean(axis=0)
    q = np.stack([(p - base) @ x, (p - base) @ y], 1)
    s, *_ = np.linalg.lstsq(np.column_stack([2 * q, np.ones(len(q))]), (q**2).sum(axis=1), rcond=None)
    return {"kind": "cylinder", "axis": axis, "axis_origin": base + s[0] * x + s[1] * y, "radius": math.sqrt(max(s[2] + s[0] ** 2 + s[1] ** 2, 0))}


def _slack(radius: float, span: float) -> float:
    """Los vértices de una malla de CAD caen sobre la superficie; solo se perdona el redondeo del archivo."""
    return max(min(radius * 4e-4, span * 4e-5), span * 1e-5)


def _gap(p: np.ndarray, d: dict[str, Any]) -> np.ndarray:
    """Distancia de los puntos a la superficie de un cilindro."""
    q = p - d["axis_origin"]
    return np.abs(np.linalg.norm(q - (q @ d["axis"])[..., None] * d["axis"], axis=-1) - d["radius"])


def _merge(out: np.ndarray, found: list[dict[str, Any]], link: np.ndarray, fit: Any) -> tuple[np.ndarray, list[dict[str, Any]]]:
    """Trozos del mismo cilindro que se tocan son una sola cara: se ajusta la unión y, si encaja, se queda."""
    to = np.arange(len(found))
    for i, j in np.unique(np.sort(out[link], axis=1), axis=0):
        i, j = to[i], to[j]
        a, b = found[i], found[j]
        if i != j and a["kind"] == b["kind"] == "cylinder" and abs(a["radius"] - b["radius"]) < 0.1 * a["radius"] and abs(a["axis"] @ b["axis"]) > 0.998:
            d = fit(np.nonzero(np.isin(to[out], (i, j)))[0])
            if d and d["kind"] == "cylinder":
                found[i] = d
                to[to == j] = i
    kept, index = np.unique(to, return_inverse=True)
    return index[out], [found[i] for i in kept]


def _split(label: np.ndarray, mask: np.ndarray) -> dict[int, np.ndarray]:
    ids = np.nonzero(mask)[0]
    if not len(ids):
        return {}
    order = ids[np.argsort(label[ids], kind="stable")]
    keys, start = np.unique(label[order], return_index=True)
    return dict(zip(keys.tolist(), np.split(order, start[1:]), strict=True))


def _fit(v: np.ndarray, f: np.ndarray, n: np.ndarray, w: np.ndarray, span: float) -> dict[str, Any] | None:
    """Cilindro, esfera o cono que pasa por todos los vértices, o nada."""
    if len(n) < 3:
        return None
    p = v[np.unique(f)]
    w = w / w.sum()
    center = p.mean(axis=0)

    def close(gap: np.ndarray, radius: float) -> bool:
        return bool(np.abs(gap).max() < max(radius * 2e-3, span * 2e-5)) and radius < span * 20

    values, axes = np.linalg.eigh((n * w[:, None]).T @ n)
    if values[0] < 2e-3 and values[1] > 5e-3:  # Las normales son perpendiculares a un eje, salvo algún triángulo cruzado.
        axis = _positive(axes[:, 0])
        d = _around(p, axis)
        if d["radius"] and close(_gap(p, d), d["radius"]):
            return d
    if len(n) >= 8 and values[0] > 1e-3:
        q = p - center
        s, *_ = np.linalg.lstsq(np.column_stack([2 * q, np.ones(len(q))]), (q**2).sum(axis=1), rcond=None)
        radius = math.sqrt(max(s[3] + (s[:3] ** 2).sum(), 0))
        if radius and close(np.linalg.norm(q - s[:3], axis=1) - radius, radius):
            return {"kind": "sphere", "axis_origin": center + s[:3], "radius": radius}
    lean = n - (n * w[:, None]).sum(axis=0)
    values, axes = np.linalg.eigh((lean * w[:, None]).T @ lean)
    if values[0] < 1e-4 and values[1] > 1e-3:  # Todas las normales forman el mismo ángulo con un eje.
        axis = _positive(axes[:, 0])
        # Los planos de todas las facetas pasan por el vértice del cono.
        first = v[f[:, 0]]
        fn, fa = areas(v, f)
        apex, *_ = np.linalg.lstsq(fn * fa[:, None], np.einsum("ij,ij->i", fn, first) * fa, rcond=None)
        q = p - apex
        h = q @ axis
        r = np.linalg.norm(q - h[:, None] * axis, axis=1)
        side = np.abs(h) > span * 1e-6
        if side.sum() > 3:
            slope = float((r[side] * np.abs(h[side])).sum() / (h[side] ** 2).sum())
            if 0.01 < slope < 100 and close((r - slope * np.abs(h)) / math.hypot(1, slope), float(r.max())):
                return {"kind": "cone", "axis": axis, "axis_origin": apex}
    return None


def _positive(a: np.ndarray) -> np.ndarray:
    """El sentido del eje es arbitrario: siempre el mismo, para que los ids no cambien."""
    return a if a[int(np.argmax(np.abs(a) > 0.3))] > 0 else -a


def _id(d: dict[str, Any], scale: float) -> str:
    step = max(scale * 1e-4, 1e-3)
    parts = [d["kind"], round(math.sqrt(d["area"]) / step), *(round(c / step) for c in d["center"]), *(round(c * 100) + 0 for c in d["normal"])]
    return hashlib.sha1(repr(parts).encode()).hexdigest()[:8]


def build(v: np.ndarray, f: np.ndarray) -> tuple[MeshData, list[Face]]:
    """Malla por zonas, como la de una pieza de CAD, con sus caras descritas. `v` en mm."""
    zone, found = regions(v, f)
    order = np.argsort(zone, kind="stable")
    f, zone = f[order], zone[order]
    n, area = areas(v, f)
    starts = np.searchsorted(zone, np.arange(len(found) + 1))
    scale = max(float(np.ptp(v, axis=0).max()), 1e-3)

    # Cada zona tiene sus propios vértices: así el borde entre dos caras queda nítido.
    key, index = np.unique(np.stack([np.repeat(zone, 3), f.ravel()], 1), axis=0, return_inverse=True)
    positions = v[key[:, 1]]
    normals = np.zeros_like(positions)
    index = index.reshape(-1)
    np.add.at(normals, index, np.repeat(n * area[:, None], 3, axis=0))
    normals /= np.maximum(np.linalg.norm(normals, axis=1, keepdims=True), 1e-300)

    seen: dict[str, int] = {}
    faces, ranges = [], []
    middles = v[f].mean(axis=1)
    for i, d in enumerate(found):
        a, b = int(starts[i]), int(starts[i + 1])
        total = float(area[a:b].sum())
        mean = (middles[a:b] * area[a:b, None]).sum(axis=0) / max(total, 1e-300)
        # En una superficie cerrada hay muchos igual de cerca: el orden de los triángulos no debe decidir.
        gap = np.round(np.linalg.norm(middles[a:b] - mean, axis=1) / scale, 5)
        ties = a + np.nonzero(gap == gap.min())[0]
        near = int(ties[np.lexsort(np.round(middles[ties] / scale, 5).T)[0]])
        if d["kind"] == "plane":
            normal = (n[a:b] * area[a:b, None]).sum(axis=0)
            center, normal = mean, normal / max(np.linalg.norm(normal), 1e-300)
        else:
            center, normal = middles[near], n[near]
            if d["kind"] == "cylinder":  # A media altura y sobre la superficie, no sobre la cuerda.
                h = (v[f[a:b]].reshape(-1, 3) - d["axis_origin"]) @ d["axis"]
                d["axis_origin"] = d["axis_origin"] + d["axis"] * (h.min() + h.max()) / 2
                out = center - d["axis_origin"]
                out -= (out @ d["axis"]) * d["axis"]
                out /= np.linalg.norm(out)
                center, normal = d["axis_origin"] + out * d["radius"], out * np.sign(normal @ out)
        data = {"kind": d["kind"], "area": total, "center": center, "normal": normal, **{k: d[k] for k in ("axis", "axis_origin", "radius") if k in d}}
        base = _id(data, scale)
        k = seen[base] = seen.get(base, -1) + 1
        fid = f"f_{base}" + (f"_{k}" if k else "")
        faces.append(Face(id=fid, **{k: tuple(float(c) for c in x) if isinstance(x, np.ndarray) else x for k, x in data.items()}))
        ranges.append((fid, a * 3, (b - a) * 3))

    e = edges_of(f)
    line = e.count != 2
    line[e.pair_edge] = zone[e.pairs[:, 0]] != zone[e.pairs[:, 1]]
    segments = v[e.ends[line]].reshape(-1, 6)
    return MeshData(positions.astype(np.float32), normals.astype(np.float32), index.astype(np.uint32), segments.astype(np.float32), ranges), faces
