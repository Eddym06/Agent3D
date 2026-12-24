"""Restricciones de un dibujo plano: relaciones entre sus tramos y puntos, resueltas con mínimos cuadrados.

El dibujo de partida es el que se escribió; la solución es la más cercana que cumple todas las relaciones. Se cuentan
los grados de libertad y, si queda alguno, se dicen los puntos que aún pueden moverse. Una relación que no se cumple
a 0,001 mm es un error: nunca se da por buena una aproximación.
"""

from __future__ import annotations

import math
import re
from collections.abc import Callable
from dataclasses import dataclass
from functools import partial
from typing import Any

import numpy as np
from build123d import Edge, Face, Plane, Vector, Wire
from scipy.optimize import least_squares

from . import syntax as s
from .drawing import (
    Drawing,
    _bool_area,
    _edge_key,
    _face_from_loop,
    _make,
    _oriented,
    _point,
    _touching,
    _valid,
)
from .evaluate import Wrong, close, value
from .units import ANGLE, LENGTH, NONE, Q
from .units import kind as dim_kind

TOL = 1e-3          # lo que tiene que cumplir cada relación, en mm
ARC_TOL = 1e-4      # los extremos de un arco sobre su círculo
CLOSE = 1e-5        # peso de «lo más cerca posible del dibujo escrito»
MAX_RELATIONS = 200


# --- Lo escrito --------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Ref:
    """Un tramo, un punto o un eje, tal como se nombra en una relación."""

    kind: str  # segment | point | axis
    text: str
    label: str | None = None
    where: str | None = None  # start | end | center | origin


@dataclass(frozen=True)
class Relation:
    """Una relación ya convertida: nombres de tramos, medida en mm o grados, y su texto para los errores."""

    kind: str
    refs: tuple[Ref, ...]
    value: float | None
    text: str


KINDS = ("horizontal", "vertical", "parallel", "perpendicular", "tangent", "equal", "coincident", "distance", "angle", "radius", "symmetry")


def _ref_text(node: Any, scope: Any) -> str | None:
    """El nombre de un tramo o punto, si el árbol es un nombre con atributos e índices."""

    def walk(x: Any) -> str | None:
        if isinstance(x, s.Name):
            if x.id in scope.values:
                return None
            return x.id
        if isinstance(x, s.Attr):
            base = walk(x.of)
            return None if base is None else f"{base}.{x.name}"
        if isinstance(x, s.Index):
            base = walk(x.of)
            if base is None:
                return None
            try:
                at = value(x.at, scope)
            except Wrong:
                return None
            if not isinstance(at, Q) or at.d != NONE or at.v != int(at.v) or at.v < 0:
                return None
            return f"{base}[{int(at.v)}]"
        return None

    return walk(node)


_SEGMENT = re.compile(r"(?:^|\.)(?:side|corner)\[\d+\]$")


def _segment_label(text: str) -> bool:
    return bool(_SEGMENT.search(text))


def _parse_ref(node: Any, scope: Any) -> Ref | None:
    text = _ref_text(node, scope)
    if text is None:
        return None
    if text == "origin":
        return Ref("point", text, where="origin")
    if text in ("x", "y"):
        return Ref("axis", text)
    for suffix in (".start", ".end", ".center"):
        if text.endswith(suffix):
            return Ref("point", text, label=text[: -len(suffix)], where=suffix[1:])
    if _segment_label(text):
        return Ref("segment", text, label=text)
    return None


def _length_of(node: Any, scope: Any, text: str, *, positive: bool = False, nonnegative: bool = False) -> float:
    x = value(node, scope)
    if not isinstance(x, Q) or x.d != LENGTH and not (x.v == 0 and x.d == NONE):
        if isinstance(x, Q) and x.d == NONE:
            raise Wrong(f"en «{text}» a {x} le falta la unidad.", "Escribe la medida en mm, como 40 mm.")
        raise Wrong(f"en «{text}» aquí va una longitud, no {dim_kind(x.d) if isinstance(x, Q) else 'otra cosa'}.")
    v = float(x.v)
    if abs(v) > 5000:
        raise Wrong(f"en «{text}» {x} se sale de lo admitido: hasta 5000 mm.")
    if positive and v <= 0:
        raise Wrong(f"en «{text}» la medida tiene que ser mayor que 0 y vale {x}.")
    if nonnegative and v < 0:
        raise Wrong(f"en «{text}» una distancia no puede ser negativa: {x}.")
    return v


def _angle_of(node: Any, scope: Any, text: str) -> float:
    x = value(node, scope)
    if not isinstance(x, Q) or x.d != ANGLE and not (x.v == 0 and x.d == NONE):
        if isinstance(x, Q) and x.d == NONE:
            raise Wrong(f"en «{text}» a {x} le falta la unidad.", "Escribe el ángulo en grados, como 30 deg.")
        raise Wrong(f"en «{text}» aquí va un ángulo, no {dim_kind(x.d) if isinstance(x, Q) else 'otra cosa'}.")
    return float(x.v)


def _need(node: Any, scope: Any, wanted: tuple[str, ...], text: str, what: str) -> Ref:
    ref = _parse_ref(node, scope)
    if ref is None or ref.kind not in wanted:
        raise Wrong(f"en «{text}» aquí va {what}, no «{s.show(node)}».")
    return ref


def _relation(call: s.Call, scope: Any) -> Relation:
    text, kind, args = s.show(call), call.name, call.args
    if kind not in KINDS:
        raise Wrong(f"no existe la relación «{kind}».{close(kind, KINDS)}", f"Hay: {', '.join(KINDS)}.")
    if len(args) > 4:
        raise Wrong(f"«{text}» lleva demasiados valores.")

    def refs(*wanted: str) -> tuple[Ref, ...]:
        if len(args) != len(wanted):
            raise Wrong(f"«{text}» lleva {len(wanted)} referencias, no {len(args)}.")
        what = {"point": "un punto", "line": "una recta", "segment": "un tramo", "curve": "un arco o un círculo"}
        return tuple(_need(a, scope, ("segment", "axis") if w == "line" else ("segment",) if w in ("segment", "curve") else ("point",), text, what[w]) for a, w in zip(args, wanted, strict=True))

    if kind in ("horizontal", "vertical"):
        return Relation(kind, refs("line"), None, text)
    if kind in ("parallel", "perpendicular"):
        return Relation(kind, refs("line", "line"), None, text)
    if kind == "tangent":
        return Relation(kind, _pair_geom(args, scope, text), None, text)
    if kind == "equal":
        return Relation(kind, refs("segment", "segment"), None, text)
    if kind == "coincident":
        return Relation(kind, refs("point", "point"), None, text)
    if kind == "radius":
        if len(args) != 2:
            raise Wrong(f"«{text}» lleva un arco o círculo y su radio.")
        return Relation(kind, (_need(args[0], scope, ("segment",), text, "un arco o un círculo"),), _length_of(args[1], scope, text, positive=True), text)
    if kind == "angle":
        if len(args) != 3:
            raise Wrong(f"«{text}» lleva dos rectas y el ángulo.")
        return Relation(kind, (_need(args[0], scope, ("segment", "axis"), text, "una recta"), _need(args[1], scope, ("segment", "axis"), text, "una recta")), _angle_of(args[2], scope, text), text)
    if kind == "symmetry":
        if len(args) != 3:
            raise Wrong(f"«{text}» lleva dos puntos y el eje de simetría.")
        return Relation(kind, (_need(args[0], scope, ("point",), text, "un punto"), _need(args[1], scope, ("point",), text, "un punto"), _need(args[2], scope, ("segment", "axis"), text, "una recta como eje")), None, text)
    # distance: (tramo, medida) o (punto, punto, medida) o (punto, recta, medida)
    if kind == "distance":
        if len(args) == 2:
            seg = _need(args[0], scope, ("segment",), text, "un tramo")
            return Relation(kind, (seg,), _length_of(args[1], scope, text, nonnegative=True), text)
        if len(args) == 3:
            a, b = _parse_ref(args[0], scope), _parse_ref(args[1], scope)
            both_points = a is not None and b is not None and a.kind == "point" and b.kind == "point"
            point_line = a is not None and b is not None and ((a.kind == "point" and b.kind in ("segment", "axis")) or (b.kind == "point" and a.kind in ("segment", "axis")))
            if both_points or point_line:
                return Relation(kind, (a, b), _length_of(args[2], scope, text, nonnegative=True), text)
            raise Wrong(f"en «{text}» se mide entre dos puntos, o de un punto a una recta, o el largo de un tramo.", "Ejemplos: distance(side[0], 40 mm), distance(side[0].start, side[1].end, 30 mm), distance(side[0].start, side[1], 12 mm).")
        raise Wrong(f"«{text}» lleva dos o tres valores.")
    raise Wrong(f"no se entiende la relación «{text}».")


def _pair_geom(args: Any, scope: Any, text: str) -> tuple[Ref, Ref]:
    if len(args) != 2:
        raise Wrong(f"«{text}» lleva dos tramos.")
    return (_need(args[0], scope, ("segment", "axis"), text, "un tramo"), _need(args[1], scope, ("segment", "axis"), text, "un tramo"))


def parse_relations(node: Any, scope: Any) -> tuple[Relation, ...]:
    """Convierte la lista escrita de relaciones en valores inmutables; así entra en la clave de la caché."""
    if not isinstance(node, s.List) or not node.items:
        raise Wrong("aquí va una lista de relaciones, como [horizontal(side[0]), distance(side[0], 40 mm)].", f"Relaciones: {', '.join(KINDS)}.")
    if len(node.items) > MAX_RELATIONS:
        raise Wrong(f"son {len(node.items)} relaciones: el máximo es {MAX_RELATIONS}.")
    out = []
    for item in node.items:
        if not isinstance(item, s.Call):
            raise Wrong(f"«{s.show(item)}» no es una relación.", f"Cada relación se escribe nombre(…): {', '.join(KINDS)}.")
        out.append(_relation(item, scope))
    return tuple(out)


# --- El dibujo como variables -----------------------------------------------------------------------


@dataclass(frozen=True)
class FixedPoint:
    x: float
    y: float
    name: str


@dataclass(frozen=True)
class VarPoint:
    ix: int
    iy: int
    name: str


@dataclass(frozen=True)
class LineOperand:
    a: Any
    b: Any
    name: str
    initial_length: float | None


@dataclass(frozen=True)
class CurveOperand:
    center: VarPoint
    radius: int
    name: str


@dataclass(frozen=True)
class LineNode:
    labels: frozenset[str]
    start: int
    end: int
    name: str


@dataclass(frozen=True)
class ArcNode:
    labels: frozenset[str]
    start: int | None
    end: int | None
    cx: int
    cy: int
    radius: int
    clockwise: bool
    full: bool
    name: str


@dataclass
class Loop:
    nodes: list[Any]


def _canon(labels: frozenset[str], fallback: str) -> str:
    return sorted(labels)[0] if labels else fallback


def _xy_of(x: np.ndarray, point: Any) -> np.ndarray:
    if isinstance(point, FixedPoint):
        return np.array((point.x, point.y), float)
    return np.array((x[point.ix], x[point.iy]), float)


def _unit(v: np.ndarray) -> np.ndarray:
    n = float(math.hypot(float(v[0]), float(v[1])))
    return v / n if n > 1e-12 else np.zeros(2)


def _wrap(angle: float) -> float:
    return (angle + math.pi) % (2 * math.pi) - math.pi


def _circle_params(edge: Any) -> tuple[tuple[float, float], float] | None:
    """Centro y radio si el tramo es un círculo o un arco circular; None si es una elipse de verdad."""
    kind = edge.geom_type.name
    if kind == "CIRCLE":
        center = tuple(edge.arc_center)[:2]
        return (float(center[0]), float(center[1])), float(edge.radius)
    if kind == "ELLIPSE":
        try:
            center = edge.arc_center
            radius = float(np.linalg.norm(np.array(tuple(edge.position_at(0))[:2], float) - np.array((center.X, center.Y), float)))
            for t in (0.25, 0.5, 0.75, 1.0):
                spot = edge.position_at(t)
                if abs(float(np.linalg.norm(np.array((spot.X, spot.Y), float) - np.array((center.X, center.Y), float))) - radius) > 1e-5 * max(1.0, radius):
                    return None
            return (float(center.X), float(center.Y)), radius
        except Exception:
            return None
    return None


def _res_horizontal(x: np.ndarray, line: LineOperand) -> np.ndarray:
    d = _xy_of(x, line.b) - _xy_of(x, line.a)
    return np.array((d[1],))


def _res_vertical(x: np.ndarray, line: LineOperand) -> np.ndarray:
    d = _xy_of(x, line.b) - _xy_of(x, line.a)
    return np.array((d[0],))


def _res_parallel(x: np.ndarray, a: LineOperand, b: LineOperand, scale: float) -> np.ndarray:
    ua, ub = _unit(_xy_of(x, a.b) - _xy_of(x, a.a)), _unit(_xy_of(x, b.b) - _xy_of(x, b.a))
    return np.array((scale * (ua[0] * ub[1] - ua[1] * ub[0]),))


def _res_perpendicular(x: np.ndarray, a: LineOperand, b: LineOperand, scale: float) -> np.ndarray:
    ua, ub = _unit(_xy_of(x, a.b) - _xy_of(x, a.a)), _unit(_xy_of(x, b.b) - _xy_of(x, b.a))
    return np.array((scale * (ua[0] * ub[0] + ua[1] * ub[1]),))


def _res_angle(x: np.ndarray, a: LineOperand, b: LineOperand, target: float, scale: float) -> np.ndarray:
    ua, ub = _unit(_xy_of(x, a.b) - _xy_of(x, a.a)), _unit(_xy_of(x, b.b) - _xy_of(x, b.a))
    got = math.atan2(ua[0] * ub[1] - ua[1] * ub[0], ua[0] * ub[0] + ua[1] * ub[1])
    return np.array((_wrap(got - target) * scale,))


def _res_line_length(x: np.ndarray, line: LineOperand, target: float) -> np.ndarray:
    d = _xy_of(x, line.b) - _xy_of(x, line.a)
    return np.array((math.hypot(float(d[0]), float(d[1])) - target,))


def _res_point_distance(x: np.ndarray, p: Any, q: Any, target: float) -> np.ndarray:
    d = _xy_of(x, p) - _xy_of(x, q)
    if target == 0:
        return np.array((d[0], d[1]))
    return np.array((math.hypot(float(d[0]), float(d[1])) - target,))


def _signed_distance(x: np.ndarray, p: Any, line: LineOperand) -> float:
    u = _unit(_xy_of(x, line.b) - _xy_of(x, line.a))
    v = _xy_of(x, p) - _xy_of(x, line.a)
    return float(u[0] * v[1] - u[1] * v[0])


def _res_point_line(x: np.ndarray, p: Any, line: LineOperand, sign: float, target: float) -> np.ndarray:
    sd = _signed_distance(x, p, line)
    return np.array((sd if target == 0 else sign * sd - target,))


def _res_coincident(x: np.ndarray, p: Any, q: Any) -> np.ndarray:
    d = _xy_of(x, p) - _xy_of(x, q)
    return np.array((d[0], d[1]))


def _res_equal_lines(x: np.ndarray, a: LineOperand, b: LineOperand) -> np.ndarray:
    da, db = _xy_of(x, a.b) - _xy_of(x, a.a), _xy_of(x, b.b) - _xy_of(x, b.a)
    return np.array((math.hypot(float(da[0]), float(da[1])) - math.hypot(float(db[0]), float(db[1])),))


def _res_equal_radii(x: np.ndarray, a: CurveOperand, b: CurveOperand) -> np.ndarray:
    return np.array((x[a.radius] - x[b.radius],))


def _res_radius(x: np.ndarray, curve: CurveOperand, target: float) -> np.ndarray:
    return np.array((x[curve.radius] - target,))


def _res_tangent_line_circle(x: np.ndarray, line: LineOperand, curve: CurveOperand, sign: float) -> np.ndarray:
    sd = _signed_distance(x, curve.center, line)
    return np.array((sign * sd - x[curve.radius],))


def _res_tangent_shared(x: np.ndarray, line: LineOperand, curve: CurveOperand, point: VarPoint) -> np.ndarray:
    """Tangencia en un extremo que la recta y el arco comparten: el radio es perpendicular a la recta."""
    u = _unit(_xy_of(x, line.b) - _xy_of(x, line.a))
    v = _xy_of(x, point) - _xy_of(x, curve.center)
    return np.array((u[0] * v[0] + u[1] * v[1],), float)


def _res_tangent_circles(x: np.ndarray, a: CurveOperand, b: CurveOperand, internal: bool) -> np.ndarray:
    d = _xy_of(x, a.center) - _xy_of(x, b.center)
    gap = math.hypot(float(d[0]), float(d[1]))
    ra, rb = float(x[a.radius]), float(x[b.radius])
    want = abs(ra - rb) if internal else ra + rb
    return np.array((gap - want,))


def _res_symmetry(x: np.ndarray, p: Any, q: Any, axis: LineOperand) -> np.ndarray:
    u = _unit(_xy_of(x, axis.b) - _xy_of(x, axis.a))
    ppts, qpts = _xy_of(x, p), _xy_of(x, q)
    mid = (ppts + qpts) / 2
    along = u[0] * (qpts[0] - ppts[0]) + u[1] * (qpts[1] - ppts[1])
    side = u[0] * (mid[1] - _xy_of(x, axis.a)[1]) - u[1] * (mid[0] - _xy_of(x, axis.a)[0])
    return np.array((side, along))


class Model:
    """Los tramos del dibujo, sus puntos y sus variables; resuelve las relaciones y rehace el dibujo."""

    def __init__(self, drawing: Drawing, prefix: str) -> None:
        self.drawing, self.prefix = drawing, prefix
        self.vertices: list[dict[str, Any]] = []  # x, y, ix, iy, name
        self.arcs: list[ArcNode] = []
        self.lines: list[LineNode] = []
        self.loops: list[Loop] = []
        self.faces: list[tuple[int, list[int]]] = []
        self.x0: list[float] = []
        self.points: list[tuple[str, int, int]] = []  # nombre, ix, iy (para los grados libres)
        self.radii: list[tuple[str, int]] = []
        self._build()

    # --- Leer la geometría ---------------------------------------------------------------------------

    def _vertex(self, point: tuple[float, float], name: str) -> int:
        index = len(self.vertices)
        ix, iy = len(self.x0), len(self.x0) + 1
        self.x0 += [float(point[0]), float(point[1])]
        self.vertices.append({"x": float(point[0]), "y": float(point[1]), "ix": ix, "iy": iy, "name": name})
        self.points.append((name, ix, iy))
        return index

    def _curve_vars(self, center: tuple[float, float], radius: float, name: str) -> tuple[int, int, int]:
        cx, cy, rr = len(self.x0), len(self.x0) + 1, len(self.x0) + 2
        self.x0 += [float(center[0]), float(center[1]), float(radius)]
        center_name = f"{name}.center"
        self.points.append((center_name, cx, cy))
        self.radii.append((name, rr))
        return cx, cy, rr

    def _labels_of(self, edge: Any) -> frozenset[str]:
        if edge.is_closed:
            mine = _circle_params(edge)
            if mine is not None:
                for old, labels in self.drawing.edges:
                    if not old.is_closed:
                        continue
                    other = _circle_params(old)
                    if other is not None and float(np.linalg.norm(np.array(other[0], float) - np.array(mine[0], float))) < 1e-4 and abs(other[1] - mine[1]) < 1e-4:
                        return labels
        key = _edge_key(edge)
        for old, labels in self.drawing.edges:
            if _edge_key(old) == key:
                return labels
        spot = _point(edge, 0.5)
        best, found = None, frozenset()
        for old, labels in self.drawing.edges:
            gap = float(np.linalg.norm(_point(old, 0.5) - spot))
            if best is None or gap < best:
                best, found = gap, labels
        if best is not None and best < 1e-3:
            return found
        raise Wrong("no se pudo relacionar un tramo del dibujo con su nombre.", "Vuelve a crear el dibujo antes de restringirlo.")

    def _loop_of(self, wire: Any) -> list[tuple[Any, frozenset[str]]]:
        from .drawing import _loop_edges

        ordered = _loop_edges(list(wire.edges()))
        return [(edge, self._labels_of(edge)) for edge in ordered]

    def _build(self) -> None:
        for edge, _ in self.drawing.edges:
            kind = edge.geom_type.name
            if kind != "LINE" and not (kind in ("CIRCLE", "ELLIPSE") and _circle_params(edge) is not None):
                raise Wrong("solo se pueden restringir dibujos de rectas y arcos circulares.", "Un trazado con curvas de otro tipo (elipses, splines) no lleva restricciones.")
        for face in self.drawing.faces:
            wires = [face.outer_wire(), *face.inner_wires()]
            ids = []
            for wire in wires:
                infos = self._loop_of(wire)
                loop_id = self._add_loop(infos)
                ids.append(loop_id)
            self.faces.append((ids[0], ids[1:]))

    def _add_loop(self, infos: list[tuple[Any, frozenset[str]]]) -> int:
        if not infos:
            raise Wrong("el dibujo tiene un contorno vacío.")
        if len(infos) == 1 and infos[0][0].is_closed:
            edge, labels = infos[0]
            circle = _circle_params(edge)
            if circle is None:
                raise Wrong("un contorno de un solo tramo tiene que ser un círculo.")
            name = _canon(labels, f"{self.prefix}.side[0]")
            center, radius = circle
            cx, cy, rr = self._curve_vars(center, radius, name)
            node = ArcNode(labels, None, None, cx, cy, rr, False, True, name)
            self.arcs.append(node)
            loop_id = len(self.loops)
            self.loops.append(Loop([node]))
            return loop_id
        count = len(infos)
        if count < 2:
            raise Wrong("un contorno abierto no se puede restringir.")
        vertices = []
        for i, (edge, labels) in enumerate(infos):
            name = _canon(labels, f"{self.prefix}.side[{i}]")
            p = edge.position_at(0)
            vertices.append(self._vertex((float(p.X), float(p.Y)), f"{name}.start"))
        nodes = []
        for i, (edge, labels) in enumerate(infos):
            name = _canon(labels, f"{self.prefix}.side[{i}]")
            if edge.geom_type.name == "LINE":
                node: Any = LineNode(labels, vertices[i], vertices[(i + 1) % count], name)
                self.lines.append(node)
            else:
                if edge.is_closed:
                    raise Wrong("un arco cerrado dentro de un contorno con más tramos no se entiende.")
                circle = _circle_params(edge)
                if circle is None:
                    raise Wrong("solo se pueden restringir dibujos de rectas y arcos circulares.", "Un trazado con curvas de otro tipo (elipses, splines) no lleva restricciones.")
                center, radius = circle
                p0, p1, pm = edge.position_at(0), edge.position_at(1), edge.position_at(0.5)
                cx, cy, rr = self._curve_vars(center, radius, name)
                a0 = math.atan2(float(p0.Y) - center[1], float(p0.X) - center[0])
                a1 = math.atan2(float(p1.Y) - center[1], float(p1.X) - center[0])
                am = math.atan2(float(pm.Y) - center[1], float(pm.X) - center[0])
                ccw = (a1 - a0) % (2 * math.pi)
                halfway = (am - a0) % (2 * math.pi)
                clockwise = not (0 < halfway < ccw)
                node = ArcNode(labels, vertices[i], vertices[(i + 1) % count], cx, cy, rr, clockwise, False, name)
                self.arcs.append(node)
            nodes.append(node)
        loop_id = len(self.loops)
        self.loops.append(Loop(nodes))
        return loop_id

    # --- Resolver nombres ----------------------------------------------------------------------------

    def _segment(self, ref: Ref, text: str) -> Any:
        label = ref.label or ""
        nodes = [n for n in (*self.lines, *self.arcs) if label in n.labels]
        if not nodes:
            nodes = [n for n in (*self.lines, *self.arcs) if any(old == label or old.endswith("." + label) for old in n.labels)]
        if not nodes:
            names = sorted({old for n in (*self.lines, *self.arcs) for old in n.labels})
            raise Wrong(f"en «{text}» no existe el tramo «{label}».", f"Tramos: {', '.join(names) or 'ninguno'}.")
        if len(nodes) > 1:
            names = sorted({old for n in nodes for old in n.labels})
            raise Wrong(f"en «{text}» «{label}» puede ser más de un tramo.", f"Escribe el nombre completo: {', '.join(names)}.")
        return nodes[0]

    def _point(self, ref: Ref, text: str) -> Any:
        if ref.where == "origin":
            return FixedPoint(0.0, 0.0, "origin")
        node = self._segment(ref, text)
        if ref.where == "center":
            if isinstance(node, LineNode):
                raise Wrong(f"en «{text}» «{ref.text}»: una recta no tiene centro.", "Usa .start o .end en sus extremos.")
            return VarPoint(node.cx, node.cy, f"{node.name}.center")
        if isinstance(node, ArcNode) and node.full:
            raise Wrong(f"en «{text}» «{ref.text}»: un círculo no tiene extremos.", f"Usa {node.name}.center o su radio.")
        vertex_id = node.start if ref.where == "start" else node.end
        v = self.vertices[vertex_id]
        return VarPoint(v["ix"], v["iy"], v["name"])

    def _line(self, ref: Ref, text: str) -> LineOperand:
        if ref.kind == "axis":
            if ref.text == "x":
                return LineOperand(FixedPoint(0.0, 0.0, "origin"), FixedPoint(1.0, 0.0, "x"), "x", None)
            return LineOperand(FixedPoint(0.0, 0.0, "origin"), FixedPoint(0.0, 1.0, "y"), "y", None)
        node = self._segment(ref, text)
        if not isinstance(node, LineNode):
            raise Wrong(f"en «{text}» «{ref.text}» es una curva, no una recta.", "Esta relación va sobre rectas; para arcos usa radius, tangent o equal.")
        a, b = self.vertices[node.start], self.vertices[node.end]
        length = math.hypot(b["x"] - a["x"], b["y"] - a["y"])
        return LineOperand(VarPoint(a["ix"], a["iy"], a["name"]), VarPoint(b["ix"], b["iy"], b["name"]), node.name, length)

    def _curve(self, ref: Ref, text: str) -> CurveOperand:
        node = self._segment(ref, text)
        if not isinstance(node, ArcNode):
            raise Wrong(f"en «{text}» «{ref.text}» es una recta, no un arco ni un círculo.", "Esta relación va sobre un arco o un círculo.")
        return CurveOperand(VarPoint(node.cx, node.cy, f"{node.name}.center"), node.radius, node.name)

    # --- Las ecuaciones ------------------------------------------------------------------------------

    def _scale(self, *lines: LineOperand) -> float:
        lengths = [line.initial_length for line in lines if line.initial_length is not None]
        return max(1.0, sum(lengths) / len(lengths)) if lengths else 1.0

    def compile(self, relations: tuple[Relation, ...]) -> None:
        self.relations = relations
        self.functions: list[Callable[[np.ndarray], np.ndarray]] = []
        x0 = np.array(self.x0, float)
        for rel in relations:
            self.functions.append(self._compile(rel, x0))

    def _compile(self, rel: Relation, x0: np.ndarray) -> Callable[[np.ndarray], np.ndarray]:
        kind, text, refs = rel.kind, rel.text, rel.refs
        if kind == "horizontal":
            return partial(_res_horizontal, line=self._line(refs[0], text))
        if kind == "vertical":
            return partial(_res_vertical, line=self._line(refs[0], text))
        if kind in ("parallel", "perpendicular"):
            a, b = self._line(refs[0], text), self._line(refs[1], text)
            return partial(_res_parallel if kind == "parallel" else _res_perpendicular, a=a, b=b, scale=self._scale(a, b))
        if kind == "angle":
            a, b = self._line(refs[0], text), self._line(refs[1], text)
            return partial(_res_angle, a=a, b=b, target=math.radians(float(rel.value)), scale=self._scale(a, b))
        if kind == "equal":
            na, nb = self._segment(refs[0], text), self._segment(refs[1], text)
            if isinstance(na, LineNode) and isinstance(nb, LineNode):
                return partial(_res_equal_lines, a=self._line(refs[0], text), b=self._line(refs[1], text))
            if isinstance(na, ArcNode) and isinstance(nb, ArcNode):
                return partial(_res_equal_radii, a=self._curve(refs[0], text), b=self._curve(refs[1], text))
            raise Wrong(f"en «{text}» «igual» necesita dos rectas o dos arcos o círculos, no una de cada.", "Iguala sus largos con distance o sus radios con radius.")
        if kind == "coincident":
            return partial(_res_coincident, p=self._point(refs[0], text), q=self._point(refs[1], text))
        if kind == "radius":
            return partial(_res_radius, curve=self._curve(refs[0], text), target=float(rel.value))
        if kind == "tangent":
            curve_refs, line_refs = [], []
            for ref in refs:
                if ref.kind == "segment" and isinstance(self._segment(ref, text), ArcNode):
                    curve_refs.append(ref)
                else:
                    line_refs.append(ref)
            if not curve_refs:
                raise Wrong(f"en «{text}» «tangent» necesita al menos un arco o un círculo.", "Dos rectas no se tocan: usa parallel o distance.")
            if len(curve_refs) == 2:
                ca, cb = self._curve(curve_refs[0], text), self._curve(curve_refs[1], text)
                d0 = float(np.linalg.norm(np.array((x0[ca.center.ix], x0[ca.center.iy]) - np.array((x0[cb.center.ix], x0[cb.center.iy])))))
                r1, r2 = float(x0[ca.radius]), float(x0[cb.radius])
                internal = abs(d0 - abs(r1 - r2)) < abs(d0 - (r1 + r2))
                return partial(_res_tangent_circles, a=ca, b=cb, internal=internal)
            line = self._line(line_refs[0], text)
            curve = self._curve(curve_refs[0], text)
            if line_refs[0].kind == "segment":
                line_node, curve_node = self._segment(line_refs[0], text), self._segment(curve_refs[0], text)
                shared = {line_node.start, line_node.end} & {curve_node.start, curve_node.end}
                if shared:
                    v = self.vertices[min(shared)]
                    return partial(_res_tangent_shared, line=line, curve=curve, point=VarPoint(v["ix"], v["iy"], v["name"]))
            sd0 = _signed_distance(x0, curve.center, line)
            sign = -1.0 if sd0 < -1e-7 else 1.0
            return partial(_res_tangent_line_circle, line=line, curve=curve, sign=sign)
        if kind == "symmetry":
            p, q = self._point(refs[0], text), self._point(refs[1], text)
            return partial(_res_symmetry, p=p, q=q, axis=self._line(refs[2], text))
        if kind == "distance":
            if len(refs) == 1:
                node = self._segment(refs[0], text)
                if not isinstance(node, LineNode):
                    raise Wrong(f"en «{text}» un arco no tiene largo recto: mide su radio con radius.", "Usa distance(punto, punto, medida) para dos puntos de un arco.")
                a, b = self.vertices[node.start], self.vertices[node.end]
                line = LineOperand(VarPoint(a["ix"], a["iy"], a["name"]), VarPoint(b["ix"], b["iy"], b["name"]), node.name, None)
                return partial(_res_line_length, line=line, target=float(rel.value))
            ra, rb = refs
            if ra.kind == "point" and rb.kind == "point":
                return partial(_res_point_distance, p=self._point(ra, text), q=self._point(rb, text), target=float(rel.value))
            if ra.kind == "point":
                point, lineref = self._point(ra, text), rb
            elif rb.kind == "point":
                point, lineref = self._point(rb, text), ra
            else:
                raise Wrong(f"en «{text}» se mide entre dos puntos, o de un punto a una recta.", "Para dos rectas usa su distancia perpendicular con un punto de una de ellas.")
            line = self._line(lineref, text)
            sd0 = _signed_distance(x0, point, line)
            sign = -1.0 if sd0 < -1e-7 else 1.0
            return partial(_res_point_line, p=point, line=line, sign=sign, target=float(rel.value))
        raise Wrong(f"no se sabe resolver «{kind}».")

    def internal(self, x: np.ndarray) -> np.ndarray:
        out: list[float] = []
        for arc in self.arcs:
            if arc.full:
                continue
            center = np.array((x[arc.cx], x[arc.cy]), float)
            r = float(x[arc.radius])
            for vid in (arc.start, arc.end):
                v = self.vertices[int(vid)]
                d = np.array((x[v["ix"]], x[v["iy"]]), float) - center
                out.append(math.hypot(float(d[0]), float(d[1])) - r)
        return np.array(out, float)

    def user(self, x: np.ndarray) -> np.ndarray:
        if not self.functions:
            return np.zeros(0, float)
        return np.concatenate([fn(x) for fn in self.functions])

    def all(self, x: np.ndarray) -> np.ndarray:
        return np.concatenate((self.internal(x), self.user(x)))

    # --- Resolver ------------------------------------------------------------------------------------

    def solve(self) -> tuple[Drawing, int, list[str], list[str]]:
        """Devuelve el dibujo resuelto, los grados de libertad y las listas de puntos y radios sueltos."""
        x0 = np.array(self.x0, float)
        n = len(x0)
        lower = np.full(n, -np.inf)
        upper = np.full(n, np.inf)
        for _, index in self.radii:
            lower[index] = 1e-4

        def near(x: np.ndarray) -> np.ndarray:
            return np.concatenate((self.all(x), CLOSE * (x - x0)))

        options = {"bounds": (lower, upper), "method": "trf", "ftol": 1e-13, "xtol": 1e-13, "gtol": 1e-13, "max_nfev": 4000}
        solved = least_squares(near, self._walk(x0, lower, upper), **options)
        if not np.all(np.isfinite(solved.x)):
            raise Wrong("las relaciones no dan una solución numérica.", "Revisa las medidas: puede haber una división por cero o una forma sin salida.")
        x = solved.x
        worst = float(np.max(np.abs(self.all(x)))) if len(self.all(x)) else 0.0
        if TOL * 0.1 < worst <= 1.0:  # puede ser la holgura del peso de cercanía: aprieta sin soltar los puntos libres
            def tighter(z: np.ndarray) -> np.ndarray:
                return np.concatenate((self.all(z), (CLOSE * 0.01) * (z - x0)))

            again = least_squares(tighter, x, **options)
            if np.all(np.isfinite(again.x)) and float(np.max(np.abs(self.all(again.x)))) < worst:
                x = again.x
        errors = []
        for fn in self.functions:
            residual = fn(x)
            errors.append(float(np.max(np.abs(residual))) if len(residual) else 0.0)
        bad = [(rel.text, err) for rel, err in zip(self.relations, errors, strict=True) if err > TOL]
        if bad:
            said = ", ".join(f"{text} falla en {_mm(err)} mm" for text, err in bad)
            raise Wrong(f"no se cumplen todas las relaciones a 0,001 mm: {said}.", "Revisa esas relaciones: se contradicen entre sí o con el dibujo de partida.")
        internal_error = self.internal(x)
        if len(internal_error) and float(np.max(np.abs(internal_error))) > ARC_TOL:
            raise Wrong("las relaciones no dejan los extremos de un arco sobre su círculo.", "Revisa las medidas que tocan ese arco.")
        if any(a * b < 0 for a, b in zip(self._turns(x0), self._turns(x), strict=True)):
            raise Wrong("las relaciones le darían la vuelta al dibujo, como en un espejo.", "Escribe el dibujo de partida más parecido al que quieres, con sus medidas aproximadas.")
        drawing = self._rebuild(x)
        dof, loose_points, loose_radii = self._freedom(x)
        return drawing, dof, loose_points, loose_radii

    def _walk(self, x0: np.ndarray, lower: np.ndarray, upper: np.ndarray) -> np.ndarray:
        """Va del dibujo escrito a las medidas pedidas poco a poco. De un salto, una medida muy distinta de la escrita acaba en otra
        solución igual de válida, como la misma figura en espejo."""
        first = self.all(x0)
        size = max(float(np.ptp(x0)), 1.0)
        steps = min(math.ceil(float(np.max(np.abs(first), initial=0.0)) / (0.1 * size)), 60)
        x = x0
        for i in range(1, steps):
            left = first * (1 - i / steps)
            here = x
            step = least_squares(lambda z, left=left, here=here: np.concatenate((self.all(z) - left, 1e-3 * (z - here))), x, bounds=(lower, upper), method="trf", max_nfev=30)
            if not np.all(np.isfinite(step.x)):
                break
            x = step.x
        return np.clip(x, lower, upper)

    def _turns(self, x: np.ndarray) -> list[float]:
        """Área con signo de cada contorno por sus vértices: cambia de signo si el contorno se da la vuelta. 0 = no se puede decir."""
        out = []
        for loop in self.loops:
            p = np.array([self._point_at(x, node.start) for node in loop.nodes if not getattr(node, "full", False)])
            out.append(float(np.sum(p[:, 0] * np.roll(p[:, 1], -1) - np.roll(p[:, 0], -1) * p[:, 1])) if len(p) > 2 else 0.0)
        return out

    def _freedom(self, x: np.ndarray) -> tuple[int, list[str], list[str]]:
        m, n = len(self.all(x)), len(x)
        if m == 0:
            return n, list(dict.fromkeys(name for name, _, _ in self.points)), list(dict.fromkeys(name for name, _ in self.radii))
        else:
            jac = np.zeros((m, n))
            for j in range(n):
                h = 1e-6 * max(1.0, abs(float(x[j])))
                up, down = x.copy(), x.copy()
                up[j] += h
                down[j] -= h
                jac[:, j] = (self.all(up) - self.all(down)) / (2 * h)
        _, singular, vt = np.linalg.svd(jac, full_matrices=True)
        largest = float(singular[0]) if len(singular) else 0.0
        limit = max(1e-6, 1e-7 * max(jac.shape) * largest)
        rank = int(np.sum(singular > limit))
        dof = n - rank
        if dof <= 0:
            return 0, [], []
        null = vt[rank:]
        moving = np.sum(np.abs(null), axis=0)
        points = [name for name, ix, iy in self.points if moving[ix] > 1e-5 or moving[iy] > 1e-5]
        radii = [name for name, index in self.radii if moving[index] > 1e-5]
        return dof, list(dict.fromkeys(points)), list(dict.fromkeys(radii))

    # --- Rehacer la geometría ------------------------------------------------------------------------

    def _point_at(self, x: np.ndarray, vertex_id: int) -> np.ndarray:
        v = self.vertices[vertex_id]
        return np.array((x[v["ix"]], x[v["iy"]]), float)

    def _rebuild(self, x: np.ndarray) -> Drawing:
        new_edges: list[list[Any]] = []
        labeled: list[tuple[Any, frozenset[str]]] = []
        for loop in self.loops:
            edges = []
            for node in loop.nodes:
                if isinstance(node, LineNode):
                    p, q = self._point_at(x, node.start), self._point_at(x, node.end)
                    if float(np.linalg.norm(q - p)) < 1e-5:
                        raise Wrong(f"las relaciones dejan el tramo «{node.name}» sin longitud.", "Revisa las distancias o los puntos coincidentes.")
                    edge = Edge.make_line(Vector(float(p[0]), float(p[1]), 0), Vector(float(q[0]), float(q[1]), 0))
                elif node.full:
                    c, r = (float(x[node.cx]), float(x[node.cy])), float(x[node.radius])
                    if r <= 1e-5:
                        raise Wrong(f"las relaciones dejan el círculo «{node.name}» sin radio.", "Revisa su radio o las distancias que lo tocan.")
                    edge = Edge.make_circle(r, Plane((c[0], c[1], 0)))
                else:
                    p, q = self._point_at(x, node.start), self._point_at(x, node.end)
                    c, r = np.array((x[node.cx], x[node.cy]), float), float(x[node.radius])
                    if r <= 1e-5:
                        raise Wrong(f"las relaciones dejan el arco «{node.name}» sin radio.", "Revisa su radio o las distancias que lo tocan.")
                    if float(np.linalg.norm(p - c) - r) > ARC_TOL or float(np.linalg.norm(q - c) - r) > ARC_TOL:
                        raise Wrong(f"las relaciones dejan el arco «{node.name}» despegado de sus extremos.", "Revisa las medidas que tocan ese arco.")
                    a0 = math.atan2(float(p[1] - c[1]), float(p[0] - c[0]))
                    a1 = math.atan2(float(q[1] - c[1]), float(q[0] - c[0]))
                    sign = -1.0 if node.clockwise else 1.0
                    sweep = ((a0 - a1) if node.clockwise else (a1 - a0)) % (2 * math.pi)
                    if sweep < 1e-6 or sweep > 2 * math.pi - 1e-6:
                        raise Wrong(f"las relaciones dejan el arco «{node.name}» sin recorrido.", "Revisa los puntos que toca o su radio.")
                    middle = a0 + sign * sweep / 2
                    mid = c + r * np.array((math.cos(middle), math.sin(middle)), float)
                    edge = Edge.make_three_point_arc(Vector(float(p[0]), float(p[1]), 0), Vector(float(mid[0]), float(mid[1]), 0), Vector(float(q[0]), float(q[1]), 0))
                edges.append(edge)
                labeled.append((edge, node.labels))
            self._check_loop(edges)
            new_edges.append(edges)

        faces = []
        loops = {i: edges for i, edges in enumerate(new_edges)}
        for outer_id, hole_ids in self.faces:
            outer = loops[outer_id]
            outer_face = _face_from_loop(outer)
            holes = []
            for hole_id in hole_ids:
                hole = loops[hole_id]
                for other_id, other in loops.items():
                    if other_id in (hole_id, outer_id):
                        continue
                    if _touching(hole, other):
                        raise Wrong("las relaciones dan contornos que se tocan o se cruzan.", "Revisa las medidas que los acercan.")
                if _touching(hole, outer):
                    raise Wrong("las relaciones dan un hueco que toca su contorno.", "Revisa las medidas que los acercan.")
                spot = Vector(*map(float, _point(hole[0], 0.5)))
                if not outer_face.is_inside(spot):
                    raise Wrong("las relaciones dejan un hueco fuera de su contorno.", "Revisa las medidas que lo mueven.")
                holes.append(Wire(hole))
            try:
                face = _oriented(Face(Wire(outer), holes) if holes else Face(Wire(outer)))
            except Exception:
                raise Wrong("las relaciones dan un contorno que no cierra una figura.") from None
            if not _valid(face):
                raise Wrong("las relaciones dan un contorno que se cruza o no cierra una figura.", "Revisa las medidas o añade una relación que lo impida.")
            faces.append(face)
        for i in range(len(faces)):
            for j in range(i + 1, len(faces)):
                overlap = _bool_area("common", faces[i], faces[j], 0.0)
                if overlap is not None and overlap > 1e-6:
                    raise Wrong("las relaciones dan contornos que se superponen.", "Revisa las medidas que los acercan.")
        try:
            return _make(faces, labeled, self.prefix)
        except Wrong as exc:
            raise Wrong(f"las relaciones dan un dibujo que no vale: {exc.message}", exc.hint) from None

    def _check_loop(self, edges: list[Any]) -> None:
        for i in range(len(edges)):
            for j in range(i + 1, len(edges)):
                if j == i + 1 or (i == 0 and j == len(edges) - 1):
                    continue
                if float(edges[i].distance_to(edges[j])) < 1e-4:
                    raise Wrong("las relaciones dan un contorno que se cruza o se toca consigo mismo.", "Revisa las medidas o añade relaciones que lo eviten.")


def solve_drawing(drawing: Drawing, relations: tuple[Relation, ...], prefix: str) -> tuple[Drawing, int, list[str], list[str]]:
    model = Model(drawing, prefix)
    model.compile(relations)
    return model.solve()


def _mm(v: float) -> str:
    return f"{v:.4g}".replace(".", ",")
