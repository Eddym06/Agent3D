"""Aristas de cada geometría, con ids estables: huella de tipo, longitud, centro y extremos en coordenadas locales.

Una arista que no cambia conserva su id al guardar, abrir o reimportar. Si aun así no aparece (el redondeo cayó justo al otro lado),
`match` la busca por parecido con los datos que se guardaron al medirla.
En las mallas (STL, 3MF) son las cadenas de segmentos vivos entre dos vértices donde se juntan tres o más, y no son exactas.
"""

from __future__ import annotations

import hashlib
import math
import weakref
from dataclasses import dataclass, field
from typing import Any

import numpy as np
from nanocct.BRep import BRep_Tool
from nanocct.BRepAdaptor import BRepAdaptor_Curve
from nanocct.GCPnts import GCPnts_AbscissaPoint, GCPnts_TangentialDeflection

from ...core.geometry import GeometryStore

KINDS = {"GeomAbs_Line": "line", "GeomAbs_Circle": "circle", "GeomAbs_Ellipse": "ellipse"}


@dataclass
class Edge:
    id: str
    kind: str  # line, circle, ellipse o curve
    length: float
    mid: np.ndarray  # Punto a mitad de recorrido
    line: np.ndarray  # (n, 3) puntos para dibujarla
    closed: bool = False
    center: np.ndarray | None = None
    axis: np.ndarray | None = None  # Dirección de una recta, o eje de un círculo
    radius: float | None = None
    shape: Any = field(default=None, repr=False)  # TopoDS_Edge, si es exacta

    def snap(self) -> dict[str, Any]:
        """Lo justo para reconocerla más adelante."""
        return {"kind": self.kind, "length": round(self.length, 6), "mid": [round(float(v), 6) for v in self.mid]}


def _id(kind: str, length: float, mid: np.ndarray, ends: list[np.ndarray], scale: float) -> str:
    step = max(scale * 1e-4, 1e-3)
    # El desfase evita que las medidas redondas caigan justo en el límite del redondeo.
    r = lambda x: int(math.floor(float(x) / step + 0.377))  # noqa: E731
    points = sorted(tuple(r(v) for v in p) for p in ends)  # El sentido en que se recorre no importa.
    return hashlib.sha1(repr((kind, r(length), [r(v) for v in mid], points)).encode()).hexdigest()[:8]


def exact_edges(shape: Any, scale: float) -> list[Edge]:
    out = []
    for e in shape.edges():
        if BRep_Tool.Degenerated_s(e.wrapped):
            continue
        try:
            c = BRepAdaptor_Curve(e.wrapped)
            pts = GCPnts_TangentialDeflection(c, 0.2, max(scale * 1e-3, 1e-4))
            line = np.array([(q.X(), q.Y(), q.Z()) for q in (pts.Value(i) for i in range(1, pts.NbPoints() + 1))])
            length = float(GCPnts_AbscissaPoint.Length_s(c))
            q = c.Value((c.FirstParameter() + c.LastParameter()) / 2)
        except Exception:
            continue  # Curva dañada: no se puede señalar, pero las demás sí.
        if len(line) < 2 or length < 1e-9:
            continue
        kind = KINDS.get(c.GetType().name, "curve")
        edge = Edge("", kind, length, np.array((q.X(), q.Y(), q.Z())), line, bool(np.linalg.norm(line[0] - line[-1]) < 1e-6), shape=e.wrapped)
        if kind == "line":
            edge.axis = (line[-1] - line[0]) / np.linalg.norm(line[-1] - line[0])
        elif kind == "circle":
            k = c.Circle()
            p, d = k.Location(), k.Axis().Direction()
            edge.center, edge.axis, edge.radius = np.array((p.X(), p.Y(), p.Z())), np.array((d.X(), d.Y(), d.Z())), float(k.Radius())
        if edge.closed:  # Dónde empieza una curva cerrada es arbitrario.
            edge.id = _id(kind, length, edge.center if edge.center is not None else line.mean(axis=0), [], scale)
        else:
            edge.id = _id(kind, length, edge.mid, [line[0], line[-1]], scale)
        out.append(edge)
    return out


def _chains(segments: np.ndarray, scale: float) -> list[np.ndarray]:
    """Une segmentos sueltos en líneas, partiéndolas donde se juntan tres o más."""
    if not len(segments):
        return []
    ends = segments.reshape(-1, 3).astype(float)
    key = np.round(ends / max(scale * 1e-6, 1e-6)).astype(np.int64)
    _, first, inverse = np.unique(key, axis=0, return_index=True, return_inverse=True)
    points, pairs = ends[first], inverse.reshape(-1, 2)
    links: dict[int, list[int]] = {}
    for i, (a, b) in enumerate(pairs):
        if a != b:
            links.setdefault(int(a), []).append(i)
            links.setdefault(int(b), []).append(i)

    def corner(v: int) -> bool:
        """Un vértice corta la línea si no tiene dos vecinos o si en él la dirección cambia más de 35°."""
        if len(links[v]) != 2:
            return True
        ways = []
        for i in links[v]:
            a, b = pairs[i]
            w = points[b if a == v else a] - points[v]
            ways.append(w / max(float(np.linalg.norm(w)), 1e-12))
        return float(ways[0] @ ways[1]) > -math.cos(math.radians(35))

    sharp = {v for v in links if corner(v)}
    used, out = np.zeros(len(pairs), bool), []

    def walk(v: int, i: int) -> list[int]:
        path = [v]
        while not used[i]:
            used[i] = True
            a, b = (int(x) for x in pairs[i])
            v = b if a == v else a
            path.append(v)
            if v in sharp:
                break
            i = next((j for j in links[v] if not used[j]), i)
        return path

    for v in sorted(sharp):
        out += [walk(v, i) for i in links[v] if not used[i]]
    for i in range(len(pairs)):
        if not used[i] and pairs[i][0] != pairs[i][1]:
            out.append(walk(int(pairs[i][0]), i))
    return [points[p] for p in out if len(p) > 1]


def _circle(p: np.ndarray, scale: float) -> tuple[np.ndarray, np.ndarray, float] | None:
    """Círculo que pasa por unos puntos, si de verdad están en uno."""
    if len(p) < 6:
        return None
    c0 = p.mean(axis=0)
    _, _, vt = np.linalg.svd(p - c0)
    flat = (p - c0) @ vt[:2].T
    a = np.column_stack([2 * flat, np.ones(len(flat))])
    (x, y, k), *_ = np.linalg.lstsq(a, (flat**2).sum(axis=1), rcond=None)
    r = math.sqrt(max(k + x * x + y * y, 0))
    off = np.abs(np.linalg.norm(flat - (x, y), axis=1) - r)
    if r > scale * 5 or off.max() > max(r * 0.01, 1e-3) or np.abs((p - c0) @ vt[2]).max() > max(r * 0.01, 1e-3):
        return None
    return c0 + x * vt[0] + y * vt[1], vt[2], r


def _approximate(store: GeometryStore, gid: str, scale: float) -> list[Edge]:
    out = []
    for line in _chains(store.mesh(gid).edges.reshape(-1, 2, 3), scale):
        steps = np.linalg.norm(np.diff(line, axis=0), axis=1)
        length = float(steps.sum())
        if length < 1e-6:
            continue
        at = np.concatenate([[0], np.cumsum(steps)])
        mid = np.array([np.interp(length / 2, at, line[:, k]) for k in range(3)])
        closed = len(line) > 3 and bool(np.allclose(line[0], line[-1]))
        edge = Edge("", "curve", length, mid, line, closed)
        chord = line[-1] - line[0]
        size = float(np.linalg.norm(chord))
        if size > 0 and np.linalg.norm(np.cross(line - line[0], chord / size), axis=1).max() < max(length * 1e-3, 1e-4):
            edge.kind, edge.axis = "line", chord / size
        elif found := _circle(line[:-1] if closed else line, scale):
            edge.kind, (edge.center, edge.axis, edge.radius) = "circle", found
            sweep = 2 * math.pi if closed else length / edge.radius
            edge.length = edge.radius * sweep  # El arco, no la suma de las cuerdas.
        edge.id = _id(edge.kind, edge.length, (edge.center if edge.center is not None else line[:-1].mean(axis=0)) if closed else mid, [] if closed else [line[0], line[-1]], scale)
        out.append(edge)
    return out


_cache: weakref.WeakKeyDictionary[GeometryStore, dict[str, dict[str, Edge]]] = weakref.WeakKeyDictionary()


def edges(store: GeometryStore, gid: str) -> dict[str, Edge]:
    """Aristas de una geometría por id. Las geometrías no cambian, así que se calculan una vez."""
    known = _cache.setdefault(store, {})
    if gid not in known:
        for old in [k for k in known if not store.has(k)]:
            del known[old]
        g = store.meta(gid)
        scale = max((b - a for a, b in zip(g.bbox_min, g.bbox_max, strict=True)), default=1.0) or 1.0
        table: dict[str, Edge] = {}
        for e in _approximate(store, gid, scale) if g.source == "mesh" else exact_edges(store.shape(gid), scale):
            base, n = f"e_{e.id}", 0
            e.id = base
            while e.id in table:  # Dos aristas idénticas: el orden las distingue.
                n += 1
                e.id = f"{base}_{n}"
            table[e.id] = e
        known[gid] = table
    return known[gid]


def match(table: dict[str, Edge], snap: dict[str, Any] | None) -> Edge | None:
    """La arista que era antes `snap`, si sigue en el mismo sitio y con el mismo tamaño."""
    if not snap:
        return None
    mid, length = np.array(snap["mid"], float), float(snap["length"])
    near = [e for e in table.values() if e.kind == snap["kind"] and abs(e.length - length) < 1e-3 + length * 1e-4 and np.linalg.norm(e.mid - mid) < 1e-2 + length * 1e-4]
    return near[0] if len(near) == 1 else None
