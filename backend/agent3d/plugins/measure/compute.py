"""Medidas entre caras, aristas, puntos, ejes y centros, con las piezas donde están ahora. Exactas sobre B-Rep; sobre malla, con aviso."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

import fcl
import numpy as np
from nanocct.BRepBuilderAPI import BRepBuilderAPI_MakeEdge, BRepBuilderAPI_MakeVertex
from nanocct.BRepExtrema import BRepExtrema_DistShapeShape
from nanocct.gp import gp_Pnt, gp_Quaternion, gp_Trsf, gp_Vec
from nanocct.TopLoc import TopLoc_Location

from ...core.errors import A3DError
from ...core.geometry import GeometryStore
from ...core.models import Document, EntityRef, Part
from ..assembly.bounds import rotate
from .edges import Edge, edges, match

FACE = {"plane": "cara plana", "cylinder": "cara cilíndrica", "cone": "cara cónica", "sphere": "cara esférica", "torus": "cara tórica",
        "bspline": "cara curva", "other": "cara"}
EDGE = {"line": "arista recta", "circle": "arista circular", "ellipse": "arista elíptica", "curve": "arista curva"}
FAR = 1e4  # Un eje se trata como una recta de este largo a cada lado, en veces el tamaño de lo medido


class Lost(A3DError):
    """La entidad ya no está en el proyecto."""

    def __init__(self, why: str) -> None:
        super().__init__("entity_lost", why, status=404, hint="Vuelve a elegirla: consulta los ids vigentes con measure.entities.")


@dataclass
class Entity:
    label: str
    kind: str  # plane, cylinder, ..., line, circle, curve, point o axis
    exact: bool
    at: np.ndarray  # Punto representativo, en el mundo
    way: np.ndarray | None = None  # Normal de un plano, dirección de una recta o de un eje
    flat: bool = False  # Es un plano
    radius: float | None = None
    area: float | None = None
    length: float | None = None
    shape: Any = None  # TopoDS en el mundo
    soup: np.ndarray | None = None  # (n, 3, 3) triángulos, si no hay forma exacta
    line: np.ndarray | None = None
    endless: bool = False


def _place(part: Part) -> TopLoc_Location:
    t = gp_Trsf()
    t.SetRotation(gp_Quaternion(*part.pose.quat))
    t.SetTranslationPart(gp_Vec(*part.pose.position))
    return TopLoc_Location(t)


def _pnt(v: np.ndarray) -> gp_Pnt:
    return gp_Pnt(*(float(x) for x in v))


def find_edge(store: GeometryStore, gid: str, eid: str, snap: dict[str, Any] | None = None) -> Edge | None:
    table = edges(store, gid)
    return table.get(eid) or match(table, snap)


def resolve(doc: Document, store: GeometryStore, ref: EntityRef, snap: dict[str, Any] | None = None) -> Entity:
    """La entidad en el mundo. Lanza Lost si la pieza, la cara o la arista ya no existen."""
    part = doc.parts.get(ref.part)
    if part is None:
        raise Lost("La pieza que se medía ya no está.")
    if sum(x is not None for x in (ref.face, ref.edge, ref.point)) != 1:
        raise A3DError("entity_invalid", "Indica una sola cosa de la pieza: `face`, `edge` o `point`.",
                       hint="Los ids salen de measure.entities. Para la separación entre dos piezas enteras usa parts.check_collisions.")
    name, g, exact = f"«{part.name}»", doc.geometries[part.geometry], doc.geometries[part.geometry].source == "brep"
    offset = np.array(part.pose.position)
    world = lambda v: rotate(part.pose.quat, np.array(v, float)) + offset  # noqa: E731
    turn = lambda v: rotate(part.pose.quat, np.array(v, float))  # noqa: E731
    if ref.point is not None:
        p = world(ref.point)
        return Entity(f"{name}, punto", "point", exact, p, shape=BRepBuilderAPI_MakeVertex(_pnt(p)).Vertex())
    if ref.face is not None:
        i = next((i for i, f in enumerate(g.faces) if f.id == ref.face), None)
        if i is None:
            raise Lost(f"Esa cara de {name} ya no existe: la pieza cambió de forma.")
        f = g.faces[i]
        axis, origin = (turn(f.axis) if f.axis else None), (world(f.axis_origin) if f.axis_origin else None)
        out = Entity(f"{name}, {FACE[f.kind]}", f.kind, exact, world(f.center), axis, radius=f.radius, area=f.area)
        if f.kind == "plane" and f.normal:
            out.way, out.flat = turn(f.normal), True
        if exact:
            out.shape = store.shape(part.geometry).faces()[i].wrapped.Moved(_place(part))
        mesh = store.mesh(part.geometry, "fine")
        start, count = next((s, c) for k, s, c in mesh.faces if k == f.id)
        soup = mesh.positions[mesh.indices[start : start + count].astype(np.int64)].astype(float)
        out.soup = (rotate(part.pose.quat, soup) + offset).reshape(-1, 3, 3)
        if ref.use == "surface":
            return out
        if ref.use == "center":
            if f.kind == "sphere" and origin is not None:
                return _point(f"{name}, centro de la esfera", exact, origin)
            if axis is not None and origin is not None:
                return _point(f"{name}, centro del {'cilindro' if f.kind == 'cylinder' else 'eje'}", exact, _middle(out.soup, origin, axis))
            return _point(f"{name}, centro de la cara", exact, out.at)
        if axis is None or origin is None:
            raise A3DError("no_axis", f"Esa cara de {name} no tiene eje.", hint="Tienen eje los cilindros, conos y toros, y las aristas circulares.")
        what = f"eje Ø{f.radius * 2:.6g}".replace(".", ",") if f.radius else "eje"
        return _axis(f"{name}, {what}", exact, _middle(out.soup, origin, axis), axis)
    e = find_edge(store, part.geometry, ref.edge or "", snap)
    if e is None:
        raise Lost(f"Esa arista de {name} ya no existe: la pieza cambió de forma.")
    way = turn(e.axis) if e.axis is not None else None
    if ref.use == "center":
        return _point(f"{name}, centro de la {EDGE[e.kind]}", exact, world(e.center if e.center is not None else e.mid))
    if ref.use == "axis":
        if way is None:
            raise A3DError("no_axis", f"Esa arista de {name} no tiene eje.", hint="Tienen eje las aristas rectas y las circulares.")
        return _axis(f"{name}, eje", exact, world(e.center if e.center is not None else e.mid), way)
    line = np.array([world(p) for p in e.line])
    out = Entity(f"{name}, {EDGE[e.kind]}", e.kind, exact, world(e.mid), way if e.kind == "line" else None, radius=e.radius, length=e.length, line=line)
    if e.shape is not None:
        out.shape = e.shape.Moved(_place(part))
    return out


def _point(label: str, exact: bool, p: np.ndarray) -> Entity:
    return Entity(label, "point", exact, p, shape=BRepBuilderAPI_MakeVertex(_pnt(p)).Vertex())


def _axis(label: str, exact: bool, at: np.ndarray, way: np.ndarray) -> Entity:
    return Entity(label, "axis", exact, at, way / np.linalg.norm(way), endless=True)


def _middle(soup: np.ndarray, origin: np.ndarray, axis: np.ndarray) -> np.ndarray:
    """Punto del eje a mitad de lo que ocupa la cara."""
    t = (soup.reshape(-1, 3) - origin) @ axis
    return origin + axis * (t.min() + t.max()) / 2


# --- Distancia ----------------------------------------------------------------------------------


def _soup(e: Entity, reach: float) -> np.ndarray:
    """Triángulos equivalentes: una recta o un punto son triángulos sin anchura."""
    if e.kind == "point":
        return np.array([[e.at, e.at, e.at]])
    line = np.array([e.at - e.way * reach, e.at + e.way * reach]) if e.endless else e.line
    if line is not None:
        return np.stack([line[:-1], line[1:], line[1:]], axis=1)
    assert e.soup is not None
    return e.soup


def _fcl(t: np.ndarray) -> fcl.CollisionObject:
    m = fcl.BVHModel()
    m.beginModel(len(t) * 3, len(t))
    m.addSubModel(t.reshape(-1, 3), np.arange(len(t) * 3).reshape(-1, 3))
    m.endModel()
    return fcl.CollisionObject(m)


def _segment_points(p: np.ndarray, t: np.ndarray) -> tuple[float, np.ndarray]:
    """Punto de unos triángulos (o segmentos) más cercano a p."""
    a, ab, ac, ap = t[:, 0], t[:, 1] - t[:, 0], t[:, 2] - t[:, 0], p - t[:, 0]
    n = np.cross(ab, ac)
    area = (n * n).sum(axis=1)
    ok = area > 1e-18
    safe = np.where(ok, area, 1)
    v, w = (np.cross(ap, ac) * n).sum(axis=1) / safe, (np.cross(ab, ap) * n).sum(axis=1) / safe
    inside = ok & (v >= 0) & (w >= 0) & (v + w <= 1)
    best = a + ab * v[:, None] + ac * w[:, None]
    gap = np.where(inside, np.linalg.norm(p - best, axis=1), np.inf)
    for x, y in ((0, 1), (1, 2), (2, 0)):
        s, d = t[:, x], t[:, y] - t[:, x]
        k = np.clip(((p - s) * d).sum(axis=1) / np.maximum((d * d).sum(axis=1), 1e-30), 0, 1)
        q = s + d * k[:, None]
        far = np.linalg.norm(p - q, axis=1)
        closer = far < gap
        gap, best = np.where(closer, far, gap), np.where(closer[:, None], q, best)
    i = int(np.argmin(gap))
    return float(gap[i]), best[i]


def _near(a: Entity, b: Entity) -> tuple[float, np.ndarray, np.ndarray]:
    """Distancia mínima y los dos puntos."""
    reach = FAR * max(1.0, float(np.linalg.norm(a.at - b.at)))
    if a.endless and b.endless:
        cross = np.cross(a.way, b.way)
        size = float(cross @ cross)
        r = b.at - a.at
        if size < 1e-12:
            q = b.at - b.way * ((b.at - a.at) @ b.way)
            return float(np.linalg.norm(q - a.at)), a.at, q
        t = float(np.cross(r, b.way) @ cross) / size
        s = float(np.cross(r, a.way) @ cross) / size
        p, q = a.at + a.way * t, b.at + b.way * s
        return float(np.linalg.norm(q - p)), p, q
    if a.kind == "point" and b.kind == "point":
        return float(np.linalg.norm(b.at - a.at)), a.at, b.at
    for x, y, flip in ((a, b, False), (b, a, True)):
        if x.endless and y.kind == "point":
            q = x.at + x.way * ((y.at - x.at) @ x.way)
            return (float(np.linalg.norm(q - y.at)), *((y.at, q) if flip else (q, y.at)))
    line = lambda e: BRepBuilderAPI_MakeEdge(_pnt(e.at - e.way * reach), _pnt(e.at + e.way * reach)).Edge()  # noqa: E731
    sa, sb = (line(e) if e.endless else e.shape for e in (a, b))
    if sa is not None and sb is not None:
        found = BRepExtrema_DistShapeShape(sa, sb)
        if not found.IsDone() or not found.NbSolution():
            raise A3DError("measure_failed", "No se pudo calcular la distancia entre esas dos entidades.", status=500)
        p, q = found.PointOnShape1(1), found.PointOnShape2(1)
        return float(found.Value()), np.array((p.X(), p.Y(), p.Z())), np.array((q.X(), q.Y(), q.Z()))
    if a.kind == "point" or b.kind == "point":
        x, y = (a, b) if a.kind == "point" else (b, a)
        gap, q = _segment_points(x.at, _soup(y, reach))
        return gap, *((x.at, q) if x is a else (q, x.at))
    result = fcl.DistanceResult()
    gap = fcl.distance(_fcl(_soup(a, reach)), _fcl(_soup(b, reach)), fcl.DistanceRequest(enable_nearest_points=True), result)
    p, q = (np.array(v, float) for v in result.nearest_points)
    if gap <= 0:
        q = p
    return max(float(gap), 0.0), p, q


def _facing(a: Entity, b: Entity, gap: float, p: np.ndarray, q: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Si hay muchos pares igual de cercanos (caras o rectas paralelas), el más centrado: así la cota no cae en una esquina."""
    if a.way is None or b.way is None or not (a.flat or a.kind == "line") or not (b.flat or b.kind == "line") or a.flat != b.flat or abs(a.way @ b.way) < 1 - 1e-9:
        return p, q
    for x, y, flip in ((a, b, False), (b, a, True)):
        foot, s = _segment_points(x.at, _soup(y, 1))
        if abs(foot - gap) < 1e-4 + gap * 1e-4:
            return (s, x.at) if flip else (x.at, s)
    return p, q


def distance(a: Entity, b: Entity) -> dict[str, Any]:
    gap, p, q = _near(a, b)
    p, q = _facing(a, b, gap, p, q)
    out: dict[str, Any] = {"value": gap, "unit": "mm", "points": [p, q], "exact": a.exact and b.exact, "delta_mm": q - p}
    straight = [e for e in (a, b) if e.way is not None]
    if len(straight) == 2 and abs(a.way @ b.way) > 1 - 1e-7 and a.flat == b.flat:
        # Planos o rectas paralelos: además del mínimo entre los trozos, cuánto separa a los planos o a las rectas enteras.
        d = b.at - a.at
        apart = abs(float(d @ a.way)) if a.flat else float(np.linalg.norm(d - a.way * (d @ a.way)))
        out["parallel_mm"] = apart
        if abs(apart - gap) > 1e-4 + gap * 1e-4:
            out["note"] = "No quedan una frente a otra: `value` es la distancia mínima en línea recta y `parallel_mm`, la separación perpendicular."
    if gap < 1e-6:
        out["note"] = "Se tocan o se cruzan."
    return out


# --- Ángulo -------------------------------------------------------------------------------------


def _unit(v: np.ndarray) -> np.ndarray:
    n = float(np.linalg.norm(v))
    return v / n if n > 1e-12 else v


def angle(a: Entity, b: Entity) -> dict[str, Any]:
    for e in (a, b):
        if e.way is None:
            raise A3DError("no_direction", f"{e.label}: no tiene una dirección con la que medir un ángulo.",
                           hint="Sirven caras planas, aristas rectas y ejes (use = axis).")
    n1, n2 = _unit(a.way), _unit(b.way)
    parallel = float(np.linalg.norm(np.cross(n1, n2))) < 1e-7
    if a.flat and b.flat:
        if parallel:
            return _parallel(a, b, "Son paralelas.")
        along = _unit(np.cross(n1, n2))
        # Recta común de los dos planos, cerca de las caras.
        base = np.linalg.solve(np.array([n1, n2, along]), np.array([n1 @ a.at, n2 @ b.at, along @ ((a.at + b.at) / 2)]))
        arms = []
        for e, n in ((a, n1), (b, n2)):
            w = np.cross(along, n)
            arms.append(w if (e.at - base) @ w >= 0 else -w)
    elif a.flat != b.flat:
        plane, line = (a, b) if a.flat else (b, a)
        n, d = _unit(plane.way), _unit(line.way)
        flat = d - n * (d @ n)
        if abs(d @ n) < 1e-7:
            return _parallel(a, b, "La recta es paralela al plano.")
        base = line.at + d * ((plane.at - line.at) @ n / (d @ n))
        if (line.at - base) @ d < 0:
            d, flat = -d, -flat
        if np.linalg.norm(flat) < 1e-7:
            flat = _unit(np.cross(n, np.eye(3)[int(np.argmin(np.abs(n)))]))
        arms = [_unit(flat), d] if plane is a else [d, _unit(flat)]
    else:
        if parallel:
            return _parallel(a, b, "Son paralelas.")
        cross = np.cross(n1, n2)
        r = b.at - a.at
        p = a.at + n1 * float(np.cross(r, n2) @ cross) / float(cross @ cross)
        q = b.at + n2 * float(np.cross(r, n1) @ cross) / float(cross @ cross)
        base = (p + q) / 2
        arms = [n1 if (a.at - p) @ n1 >= -1e-9 else -n1, n2 if (b.at - q) @ n2 >= -1e-9 else -n2]
    value = math.degrees(math.atan2(float(np.linalg.norm(np.cross(arms[0], arms[1]))), float(arms[0] @ arms[1])))
    reach = max(min(float(np.linalg.norm(a.at - base)), float(np.linalg.norm(b.at - base))), 1e-3)
    return {"value": value, "unit": "deg", "points": [base + arms[0] * reach, base, base + arms[1] * reach], "exact": a.exact and b.exact,
            "supplement_deg": 180 - value}


def _parallel(a: Entity, b: Entity, note: str) -> dict[str, Any]:
    return {"value": 0.0, "unit": "deg", "points": [a.at, b.at], "exact": a.exact and b.exact, "supplement_deg": 180.0, "note": note}


# --- Una sola entidad ---------------------------------------------------------------------------


def radius(e: Entity, doc: Document, store: GeometryStore, ref: EntityRef, snap: dict[str, Any] | None) -> dict[str, Any]:
    if e.radius is None:
        raise A3DError("no_radius", f"{e.label}: no tiene un radio único.", hint="Sirven cilindros, esferas y aristas circulares.")
    center = resolve(doc, store, ref.model_copy(update={"use": "center"}), snap).at
    if e.line is not None:
        way = _unit(e.line[len(e.line) // 2] - center)
    else:
        way = e.at - center
        way = _unit(way - e.way * (way @ e.way)) if e.way is not None else _unit(way)
    return {"value": e.radius, "unit": "mm", "diameter_mm": e.radius * 2, "points": [center - way * e.radius, center + way * e.radius], "center": center, "exact": e.exact}


def take(doc: Document, store: GeometryStore, kind: str, refs: list[EntityRef], snaps: list[dict[str, Any] | None] | None = None) -> dict[str, Any]:
    """Una medida completa. `kind` = auto elige según lo que se señala."""
    snaps = snaps or [None] * len(refs)
    items = [resolve(doc, store, r, s) for r, s in zip(refs, snaps, strict=True)]
    if kind == "auto":
        kind = "distance" if len(items) == 2 else "position" if items[0].kind in ("point", "axis") else "radius" if items[0].radius else "area" if items[0].area else "length"
    need = 2 if kind in ("distance", "angle") else 1
    if len(items) != need:
        raise A3DError("measure_refs", f"Para medir {TITLE[kind].lower()} hace{'n' if need == 2 else ''} falta {need} entidad{'es' if need == 2 else ''}.")
    a = items[0]
    if kind == "distance":
        out = distance(a, items[1])
        if a.way is not None and items[1].way is not None:
            out["angle_deg"] = angle(a, items[1])["value"]
    elif kind == "angle":
        out = angle(a, items[1])
    elif kind == "radius":
        out = radius(a, doc, store, refs[0], snaps[0])
    elif kind == "area":
        if a.area is None:
            raise A3DError("no_area", f"{a.label}: no tiene área.", hint="Indica una cara.")
        out = {"value": a.area, "unit": "mm2", "points": [a.at], "exact": a.exact}
    elif kind == "length":
        if a.length is None:
            raise A3DError("no_length", f"{a.label}: no tiene longitud.", hint="Indica una arista con `edge`.")
        out = {"value": a.length, "unit": "mm", "points": [a.line[0], a.line[-1]], "at": a.at, "exact": a.exact}
    else:
        out = {"value": None, "unit": "mm", "points": [a.at], "exact": a.exact}
    if not out["exact"]:
        note = "Medido sobre malla: el error puede llegar a lo que la malla se aparta de la forma real."
        out["note"] = f"{out['note']} {note}" if out.get("note") else note
    return {"kind": kind, "of": [e.label for e in items], **{k: _clean(v) for k, v in out.items()}}


TITLE = {"distance": "Distancia", "angle": "Ángulo", "radius": "Radio", "area": "Área", "length": "Longitud", "position": "Posición"}


def _clean(v: Any) -> Any:
    if isinstance(v, np.ndarray):
        return [round(float(x), 6) + 0.0 for x in v]
    if isinstance(v, list):
        return [_clean(x) for x in v]
    if isinstance(v, float):
        return round(v, 6) + 0.0
    return v


