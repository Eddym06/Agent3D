"""Una pieza alargada: un perfil que sigue un recorrido (`routes.py`). De aquí salen los perfiles y el sólido.

Cada lado del perfil da una cara por tramo. En las rectas y los arcos sin torsión la superficie es exacta (plano, cilindro, toro). En lo demás es una B-spline
cuyos polos siguen el recorrido: dos caras vecinas comparten los polos de su arista, así que casan sin holgura, también con torsión o medidas que cambian.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass, replace
from functools import cached_property, lru_cache
from typing import Any

import numpy as np
from build123d import Edge, Face, Keep, Plane, Shape, Solid, Vector, Vertex, Wire
from nanocct.BRep import BRep_Tool
from nanocct.BRepBuilderAPI import (
    BRepBuilderAPI_MakeEdge,
    BRepBuilderAPI_MakeFace,
    BRepBuilderAPI_MakeSolid,
    BRepBuilderAPI_MakeWire,
    BRepBuilderAPI_Sewing,
)
from nanocct.BRepLib import BRepLib
from nanocct.BRepPrimAPI import BRepPrimAPI_MakePrism, BRepPrimAPI_MakeRevol
from nanocct.Geom import Geom_BSplineCurve, Geom_BSplineSurface, Geom_TrimmedCurve
from nanocct.GeomConvert import GeomConvert
from nanocct.gp import gp_Ax1, gp_Dir, gp_Pln, gp_Pnt, gp_Vec
from nanocct.NCollection import (
    NCollection_Array1__double,
    NCollection_Array1__gp_Pnt,
    NCollection_Array1__int,
    NCollection_Array2__double,
    NCollection_Array2__gp_Pnt,
)
from scipy.interpolate import BSpline, make_interp_spline

from .evaluate import Wrong
from .routes import FINE, Arc, Bow, Line, Route, Track, mm

Dims = dict[str, np.ndarray]


@dataclass(frozen=True)
class Side:
    """Un lado del perfil: polos en su plano (una fila por parada, si cambian de medida)."""

    poles: np.ndarray  # (paradas, m, 2)
    weights: np.ndarray
    knots: np.ndarray  # con repeticiones
    degree: int
    kind: str = ""  # line, arc o nada
    names: tuple[str, ...] = ()

    def points(self, many: int = 12) -> np.ndarray:
        """(paradas, many, 2), sin el último."""
        lines = [BSpline(self.knots, np.concatenate((self.poles[k] * self.weights[:, None], self.weights[:, None]), axis=1), self.degree)(np.linspace(self.knots[0], self.knots[-1], many + 1)[:-1])
                 for k in range(len(self.poles))]
        q = np.array(lines)
        return q[:, :, :2] / q[:, :, 2:]


def line(a: Any, b: Any, *names: str) -> Side:
    a, b = np.broadcast_arrays(np.stack(np.broadcast_arrays(*a), axis=-1).astype(float), np.stack(np.broadcast_arrays(*b), axis=-1).astype(float))
    return Side(np.stack((np.atleast_2d(a), np.atleast_2d(b)), axis=1), np.ones(2), np.array((0.0, 0, 1, 1)), 1, "line", names)


def arc(cx: Any, cy: Any, rx: Any, ry: Any, a0: float, a1: float, *names: str) -> Side:
    """Un arco de elipse exacto, de `a0` a `a1` radianes."""
    many = max(1, math.ceil(abs(a1 - a0) / (math.pi / 2) - 1e-9))
    half = (a1 - a0) / many / 2
    rows, weights = [], []
    for i in range(2 * many + 1):
        a, w = a0 + i * half, math.cos(half) if i % 2 else 1.0
        rows.append(np.stack(np.broadcast_arrays(cx + rx * math.cos(a) / (w if i % 2 else 1), cy + ry * math.sin(a) / (w if i % 2 else 1)), axis=-1))
        weights.append(w)
    knots = np.concatenate(([0.0] * 3, *([k, k] for k in range(1, many)), [many] * 3)).astype(float)
    poles = np.stack([np.atleast_2d(r) for r in np.broadcast_arrays(*rows)], axis=1)
    round_ = bool(np.allclose(rx, ry, atol=1e-12))
    return Side(poles.astype(float), np.array(weights), knots, 2, "arc" if round_ else "", names)


# --- Perfiles ---------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Shape2:
    """El perfil en unas paradas: sus bucles (el primero, el de fuera), su área y el centro de su área."""

    loops: tuple[tuple[Side, ...], ...]
    area: np.ndarray
    center: np.ndarray

    def outline(self) -> np.ndarray:
        return np.concatenate([x.points(2 if x.kind == "line" else 12) for x in self.loops[0]], axis=1)


@dataclass(frozen=True)
class Profile:
    kind: str
    dims: tuple[tuple[str, tuple[float, ...]], ...]  # medidas: una, dos o una por punto
    make: Callable[[Dims], tuple[tuple[Side, ...], ...]]
    wide: bool = False  # tiene un lado ancho: por defecto dobla por el fácil
    fold: int = 1  # veces que se repite en una vuelta; 0, redondo
    drawn: tuple[float, float, float] | None = None  # área y centro, si es un dibujo
    twist: float = 0.0  # radianes por mm: los cabos de una cuerda
    said: str = ""

    @property
    def steady(self) -> bool:
        return all(len(set(v)) == 1 for _, v in self.dims)

    @cached_property
    def most(self) -> Shape2:
        """El perfil más grande, para saber cuánto ocupa."""
        return self.at({k: np.array([max(v)]) for k, v in self.dims})

    def at(self, dims: Dims) -> Shape2:
        loops = self.make(dims)
        if self.drawn is not None:
            area, x, y = self.drawn
            many = len(dims["one"])
            return Shape2(loops, np.full(many, area), np.tile((x, y), (many, 1)))
        area, first = np.zeros(1), np.zeros((1, 2))
        for i, loop in enumerate(loops):
            a, f = _measure(loop)
            area, first = area + (abs(a) if i == 0 else -abs(a)), first + f * (np.sign(a) * (1 if i == 0 else -1))[:, None]
        return Shape2(loops, area, first / area[:, None])


_GX, _GW = np.polynomial.legendre.leggauss(16)


@lru_cache(maxsize=512)
def _weights(knots: bytes, count: int, degree: int, a: float, b: float) -> tuple[np.ndarray, np.ndarray]:
    """Lo que pesa cada polo, y su derivada, en los puntos de la cuenta: vale para todas las secciones a la vez."""
    f = BSpline(np.frombuffer(knots), np.eye(count), degree)
    t = (a + b) / 2 + (b - a) / 2 * _GX
    return f(t), f.derivative()(t)


def _measure(loop: tuple[Side, ...]) -> tuple[np.ndarray, np.ndarray]:
    """Área y momentos de un bucle, por Green."""
    area, first = 0.0, 0.0
    for x in loop:
        for a, b in zip(np.unique(x.knots)[:-1], np.unique(x.knots)[1:], strict=True):
            base, slope = _weights(x.knots.tobytes(), len(x.weights), x.degree, float(a), float(b))
            w, dw = (base @ x.weights)[:, None], (slope @ x.weights)[:, None]
            poles = x.poles * x.weights[:, None]
            p = base @ poles / w
            d = (slope @ poles - p * dw) / w
            cross = (p[:, :, 0] * d[:, :, 1] - p[:, :, 1] * d[:, :, 0]) * _GW * (b - a) / 2
            area = area + cross.sum(axis=1) / 2
            first = first + np.einsum("ij,ijk->ik", cross, p) / 3
    return np.atleast_1d(area), np.atleast_2d(first)


def _boxed(w: Any, t: Any, r: float, names: tuple[str, str, str, str], full: bool) -> tuple[Side, ...]:
    """Un rectángulo con las esquinas de radio `r`. `full`: el grosor entero es redondo y no quedan lados cortos."""
    x, y = w / 2, t / 2
    under, right, over, left = names
    if r <= 0:
        return (line((-x, -y), (x, -y), under), line((x, -y), (x, y), right), line((x, y), (-x, y), over), line((-x, y), (-x, -y), left))
    if full:
        return (line((-x + y, -y), (x - y, -y), under), arc(x - y, 0 * y, y, y, -math.pi / 2, math.pi / 2, right),
                line((x - y, y), (-x + y, y), over), arc(-x + y, 0 * y, y, y, math.pi / 2, 1.5 * math.pi, left))
    q = math.pi / 2
    return (line((-x + r, -y), (x - r, -y), under), arc(x - r, -y + r, r, r, -q, 0, "edge"), line((x, -y + r), (x, y - r), right), arc(x - r, y - r, r, r, 0, q, "edge"),
            line((x - r, y), (-x + r, y), over), arc(-x + r, y - r, r, r, q, 2 * q, "edge"), line((-x, y - r), (-x, -y + r), left), arc(-x + r, -y + r, r, r, 2 * q, 3 * q, "edge"))


def disc(d: Any, *names: str) -> tuple[Side, ...]:
    return (arc(0 * d, 0 * d, d / 2, d / 2, 0, math.pi, *names), arc(0 * d, 0 * d, d / 2, d / 2, math.pi, 2 * math.pi, *names))


def poly(points: list[tuple[Any, Any]], names: dict[int, str] | None = None) -> tuple[Side, ...]:
    return tuple(line(points[i], points[(i + 1) % len(points)], *((names or {}).get(i, ""),) if (names or {}).get(i) else ()) for i in range(len(points)))


def centered(loops: Callable[[Dims], tuple[tuple[Side, ...], ...]]) -> Callable[[Dims], tuple[tuple[Side, ...], ...]]:
    """El recorrido pasa por el centro de su área: así el volumen es siempre sección × largo."""
    def made(d: Dims) -> tuple[tuple[Side, ...], ...]:
        out = loops(d)
        area, first = _measure(out[0])
        off = (first / area[:, None])[:, None]
        return tuple(tuple(replace(x, poles=x.poles - off) for x in loop) for loop in out)
    return made


def drawn(drawing: Any) -> tuple[tuple[Side, ...], ...]:
    """Los bucles de un dibujo plano, tal como está dibujado."""
    if len(drawing.faces) != 1:
        raise Wrong(f"ese dibujo son {len(drawing.faces)} trozos sueltos y un perfil es uno solo.", "Únelos con join, o haz una pieza con cada uno.")
    face, loops, number = drawing.faces[0], [], 0
    for wire in (face.outer_wire(), *face.inner_wires()):
        sides: list[Side] = []
        for e in wire.order_edges():
            full = e.is_closed
            for a, b in ((0.0, 0.5), (0.5, 1.0)) if full else ((0.0, 1.0),):
                sides.append(_side(e, a, b, f"side[{number}]"))
            number += 1
        loops.append(tuple(sides))
    return tuple(loops)


def _side(e: Any, a: float, b: float, name: str) -> Side:
    p, q = (np.array(tuple(e.position_at(u)))[:2] for u in (a, b))
    if e.geom_type.name == "LINE":
        return line((p[0], p[1]), (q[0], q[1]), name)
    if e.geom_type.name == "CIRCLE":
        c, r = np.array(tuple(e.arc_center))[:2], float(e.radius)
        m = np.array(tuple(e.position_at((a + b) / 2)))[:2]
        a0, am, a1 = (math.atan2(*(v - c)[::-1]) for v in (p, m, q))
        up = (am - a0) % (2 * math.pi) < math.pi
        turn = (a1 - a0) % (2 * math.pi) if up else -((a0 - a1) % (2 * math.pi))
        return arc(np.array([c[0]]), np.array([c[1]]), r, r, a0, a0 + turn, name)
    curve = BRep_Tool.Curve_s(e.wrapped, 0.0, 1.0)
    first, last = e.param_at(0), e.param_at(1)
    cut = first + (last - first) * a, first + (last - first) * b
    spline = GeomConvert.CurveToBSplineCurve_s(Geom_TrimmedCurve(curve, *cut))
    many = spline.NbPoles()
    poles = np.array([(spline.Pole(i).X(), spline.Pole(i).Y()) for i in range(1, many + 1)])
    knots = np.concatenate([[spline.Knot(i)] * spline.Multiplicity(i) for i in range(1, spline.NbKnots() + 1)])
    return Side(poles[None], np.array([spline.Weight(i) for i in range(1, many + 1)]), knots, spline.Degree(), "", (name,))


# --- El sólido --------------------------------------------------------------------------------------


def _pnt(p: Any) -> gp_Pnt:
    return gp_Pnt(float(p[0]), float(p[1]), float(p[2]))


def _knotted(knots: np.ndarray) -> tuple[Any, Any]:
    values, counts = np.unique(knots, return_counts=True)
    k, m = NCollection_Array1__double(1, len(values)), NCollection_Array1__int(1, len(values))
    for i, (v, c) in enumerate(zip(values, counts, strict=True), 1):
        k.SetValue(i, float(v))
        m.SetValue(i, int(c))
    return k, m


def _edge(side: Side, k: int, at: np.ndarray, x: np.ndarray, y: np.ndarray) -> Any:
    """Un lado del perfil, puesto en su sitio del recorrido."""
    poles = at + side.poles[min(k, len(side.poles) - 1)] @ np.stack((x, y))
    if side.kind == "line":
        return BRepBuilderAPI_MakeEdge(_pnt(poles[0]), _pnt(poles[-1])).Edge()
    if side.kind == "arc":
        q = side.poles[min(k, len(side.poles) - 1)]
        f = BSpline(side.knots, np.concatenate((q * side.weights[:, None], side.weights[:, None]), axis=1), 2)((side.knots[0] + side.knots[-1]) / 2)
        middle = at + (f[:2] / f[2]) @ np.stack((x, y))
        return Edge.make_three_point_arc(Vector(*poles[0]), Vector(*middle), Vector(*poles[-1])).wrapped
    pts, weights = NCollection_Array1__gp_Pnt(1, len(poles)), NCollection_Array1__double(1, len(poles))
    for i, (p, w) in enumerate(zip(poles, side.weights, strict=True), 1):
        pts.SetValue(i, _pnt(p))
        weights.SetValue(i, float(w))
    return BRepBuilderAPI_MakeEdge(Geom_BSplineCurve(pts, weights, *_knotted(side.knots), side.degree)).Edge()


def _surface(side: Side, x: Track, path: tuple[Any, ...]) -> Any:
    """La cara que deja un lado por un tramo con curva, torsión o medidas que cambian. `path` interpola sus polos en t."""
    knots, coefficients = path
    many, m = len(coefficients), coefficients.shape[1]
    pts, weights = NCollection_Array2__gp_Pnt(1, many, 1, m), NCollection_Array2__double(1, many, 1, m)
    for i in range(many):
        for j in range(m):
            pts.SetValue(i + 1, j + 1, _pnt(coefficients[i, j]))
            weights.SetValue(i + 1, j + 1, float(side.weights[j]))
    uk, um = _knotted(knots)
    vk, vm = _knotted(side.knots)
    return BRepBuilderAPI_MakeFace(Geom_BSplineSurface(pts, weights, uk, vk, um, vm, 3, side.degree), 1e-7).Face()


def _poles(x: Track, profile: Shape2, side: Side, slope: tuple[np.ndarray, np.ndarray], turn: np.ndarray) -> tuple[Any, ...]:
    """Cada polo del lado, seguido por el tramo: una cúbica que pasa por todas las paradas con la dirección justa en los extremos."""
    q = np.broadcast_to(side.poles, (len(x.t), *side.poles.shape[1:]))
    data = x.at[:, None] + q[:, :, :1] * x.x[:, None] + q[:, :, 1:] * x.y[:, None]
    ends = []
    for k, dq in ((0, slope[0]), (-1, slope[1])):
        dx = turn[k] * x.y[k] - float(x.bend[k] @ x.x[k]) * x.way[k]
        dy = -turn[k] * x.x[k] - float(x.bend[k] @ x.y[k]) * x.way[k]
        ends.append(x.speed[k] * (x.way[k] + dq[:, :1] * x.x[k] + dq[:, 1:] * x.y[k] + q[k][:, :1] * dx + q[k][:, 1:] * dy))
    f = make_interp_spline(x.t, data, k=3, bc_type=([(1, ends[0])], [(1, ends[1])]))
    return f.t, f.c


@dataclass
class Made:
    shape: Any
    names: Callable[[Any], tuple[str, ...]]
    volume: float  # el que sale de la cuenta


def solid_of(route: Route, profile: Profile, sizes: Callable[[np.ndarray], Dims]) -> Made:
    """Cose las caras de todos los lados y, si está abierto, las dos bocas."""
    sew = BRepBuilderAPI_Sewing(1e-4)
    said: list[tuple[Any, tuple[str, ...]]] = []
    want, last = 0.0, len(route.tracks) - 1
    tiny = min(1e-3, route.length * 1e-6)
    for n, x in enumerate(route.tracks):
        here = profile.at(sizes(x.s))
        after, before = (profile.at(sizes(np.array([x.s[0] + e, x.s[-1] - e]))) for e in (tiny, 0.0))
        turn = np.gradient(x.phi, x.s, edge_order=2 if len(x.s) > 2 else 1) if len(x.s) > 1 and not x.rigid else np.zeros(len(x.t))
        want += _swept(x, profile, sizes)
        for j, loop in enumerate(here.loops):
            for i, side in enumerate(loop):
                names = side.names
                names = names if j or "bore" in names else ("sides", *names)
                if x.rigid:
                    edge = _edge(side, 0, x.at[0], x.x[0], x.y[0])
                    if isinstance(x.span, Line):
                        face = BRepPrimAPI_MakePrism(edge, gp_Vec(*(float(v) for v in x.span.b - x.span.a))).Shape()
                    else:
                        assert isinstance(x.span, Arc)
                        face = BRepPrimAPI_MakeRevol(edge, gp_Ax1(_pnt(x.span.center), gp_Dir(*(float(v) for v in x.span.axis))), x.span.angle).Shape()
                else:
                    a, b = after.loops[j][i].poles, before.loops[j][i].poles
                    if len(a) == 1:
                        slope = np.zeros(a.shape[1:]), np.zeros(a.shape[1:])
                    else:
                        slope = (a[0] - b[0]) / tiny, (b[1] - a[1]) / tiny
                    face = _surface(side, x, _poles(x, here, side, slope, turn))
                sew.Add(face)
                said.append((face, names))
        for k, name, on in ((0, "start", n == 0), (-1, "end", n == last)):
            if on and not route.closed:
                cap = _cap(here, k, x)
                sew.Add(cap)
                said.append((cap, (name,)))
    sew.Perform()
    shells = Shape.cast(sew.SewedShape()).shells()
    if not shells:
        raise Wrong("ese recorrido no da un sólido sano.", "Revisa los puntos y las medidas del perfil.")
    shells = sorted(shells, key=lambda q: -max(q.bounding_box().size))
    job = BRepBuilderAPI_MakeSolid(shells[0].wrapped)
    out = job.Solid()
    BRepLib.OrientClosedSolid_s(out)
    whole = Shape.cast(out)
    for inner in shells[1:]:  # Un tubo cerrado sobre sí mismo tiene la pared de dentro aparte
        hole = BRepBuilderAPI_MakeSolid(inner.wrapped).Solid()
        BRepLib.OrientClosedSolid_s(hole)
        whole = whole - Shape.cast(hole)
        whole = whole.solids()[0] if len(whole.solids()) == 1 else whole
    known = [(sew.ModifiedSubShape(f) if sew.IsModifiedSubShape(f) else f, names) for f, names in said]

    def names(face: Any) -> tuple[str, ...]:
        for f, said_ in known:
            if face.wrapped.IsSame(f):
                return said_
        spot = face.position_at(0.5, 0.5)
        return min(known, key=lambda q: Shape.cast(q[0]).distance_to(spot))[1]

    return Made(whole, names, want)


def _cap(profile: Shape2, k: int, x: Track) -> Any:
    wires = []
    for loop in profile.loops:
        job = BRepBuilderAPI_MakeWire()
        for side in loop:
            job.Add(_edge(side, k, x.at[k], x.x[k], x.y[k]))
        if not job.IsDone():
            raise Wrong("ese perfil no cierra.", "Revisa que el dibujo sea un contorno cerrado.")
        wires.append(job.Wire())
    plane = gp_Pln(_pnt(x.at[k]), gp_Dir(*(float(v) for v in x.way[k])))
    job = BRepBuilderAPI_MakeFace(plane, wires[0], True)
    for w in wires[1:]:
        job.Add(w)
    face = job.Face()
    if len(wires) > 1:
        from nanocct.ShapeFix import ShapeFix_Face

        fix = ShapeFix_Face(face)
        fix.FixOrientation()
        fix.Perform()
        face = fix.Face()
    return face


def tipped(made: Made, route: Route, profile: Profile, sizes: Callable[[np.ndarray], Dims], ends: tuple[str, str]) -> Made:
    """Le pone extremos redondeados o en punta. `route` ya viene recortado: cada extremo ocupa medio ancho más allá de él."""
    whole, extra, volume = made.shape, [], made.volume
    for k, how, name in ((0, ends[0], "start"), (-1, ends[1], "end")):
        if how == "flat":
            continue
        x = route.tracks[k]
        here = profile.at(sizes(x.s))
        cap = Shape.cast(_cap(here, k, x))
        at, out = Vector(*x.at[k]), Vector(*(x.way[k] * (1 if k else -1)))
        side, up = Vector(*x.x[k]), Vector(*x.y[k])
        half = float(np.abs(here.outline()[k][:, 0]).max())
        if how == "round":
            face = cap.split(Plane(origin=at, z_dir=side, x_dir=up), keep=Keep.TOP)
            axis = up * (-1 if (up.cross(side)).dot(out) < 0 else 1)
            job = BRepPrimAPI_MakeRevol(face.faces()[0].wrapped, gp_Ax1(_pnt(x.at[k]), gp_Dir(axis.X, axis.Y, axis.Z)), math.pi)
            tip = Shape.cast(job.Shape())
        elif profile.fold == 0:
            tip = Solid.make_cone(half, 0, half, Plane(origin=at, z_dir=out))
        elif profile.fold in (4, 6):
            tip = Solid.make_loft([cap.faces()[0].outer_wire(), Vertex(*(at + out * half))], True)
        else:
            bar = Shape.cast(BRepPrimAPI_MakePrism(cap.wrapped, gp_Vec(*(out * half))).Shape())
            tall = float(np.ptp(here.outline()[k][:, 1])) * 2 + 1
            low = at - up * (tall / 2)
            wedge = Face(Wire.make_polygon([low + side * half, low + out * half, low - side * half], close=True))
            tip = bar & Shape.cast(BRepPrimAPI_MakePrism(wedge.wrapped, gp_Vec(*(up * tall))).Shape())
        tip = tip.solids()[0]
        volume += abs(float(tip.volume))
        whole = whole + tip
        extra += [(f.wrapped, (name,)) for f in tip.faces()]
    solids = whole.solids()
    if len(solids) != 1:
        raise Wrong("ese recorrido no da un sólido sano.", "Usa extremos rectos.")

    def names(face: Any) -> tuple[str, ...]:
        spot = face.position_at(0.5, 0.5)
        near = min(extra, key=lambda q: Shape.cast(q[0]).distance_to(spot))
        return near[1] if Shape.cast(near[0]).distance_to(spot) < 1e-5 else made.names(face)

    return Made(solids[0], names, volume)


def _swept(x: Track, profile: Profile, sizes: Callable[[np.ndarray], Dims]) -> float:
    """El volumen de un tramo: la suma de su sección por lo que recorre el centro de su área."""
    mid, half = (x.t[1:] + x.t[:-1]) / 2, (x.t[1:] - x.t[:-1]) / 2
    if x.rigid or profile.steady and profile.drawn is None:
        one = profile.at(sizes(x.s[:1]))
        if float(np.linalg.norm(one.center)) < 1e-9:
            return float(one.area[0]) * float(x.s[-1] - x.s[0])
    total = 0.0
    gx, gw = np.polynomial.legendre.leggauss(4)
    t = (mid[:, None] + half[:, None] * gx).ravel()
    _, d1, d2 = x.span.at(t)
    speed = np.linalg.norm(d1, axis=1)
    way = d1 / speed[:, None]
    bend = (d2 - way * np.einsum("ij,ij->i", d2, way)[:, None]) / (speed**2)[:, None]
    side = np.stack([np.interp(t, x.t, x.x[:, c]) for c in range(3)], axis=1)
    side -= way * np.einsum("ij,ij->i", side, way)[:, None]
    side /= np.linalg.norm(side, axis=1)[:, None]
    up = np.cross(way, side)
    p = profile.at(sizes(np.interp(t, x.t, x.s)))
    lean = 1 - np.einsum("ij,ij->i", bend, side) * p.center[:, 0] - np.einsum("ij,ij->i", bend, up) * p.center[:, 1]
    total = float(np.sum(p.area * lean * speed * (half[:, None] * gw).ravel()))
    return total


def pace(reach: float, turning: float) -> float:
    """Cuánto puede girar entre dos paradas sin apartarse más de `FINE`: el error de una cúbica crece con la cuarta potencia."""
    return min(math.radians(30), (384 * FINE / max(reach, 1e-3)) ** 0.25) if turning else math.radians(30)


__all__ = ["Bow", "Made", "Profile", "Shape2", "Side", "arc", "centered", "disc", "drawn", "line", "mm", "pace", "poly", "solid_of"]
