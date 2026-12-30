"""Cambios pequeños sobre un sólido exacto: agujeros, bordes, caras y cortes. Todo en los ejes de la pieza, en mm.

Cada función recibe la forma y devuelve otra nueva; la original no se toca. Si el resultado no es un sólido sano, se niega.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from typing import Any

import numpy as np
from build123d import Axis, Compound, Edge, Face, Plane, Shape, Solid, SweepFrame, Vector, Wire
from build123d.topology import downcast
from nanocct.BRepAdaptor import BRepAdaptor_Curve2d, BRepAdaptor_Surface
from nanocct.BRepAlgoAPI import (
    BRepAlgoAPI_Common,
    BRepAlgoAPI_Cut,
    BRepAlgoAPI_Defeaturing,
    BRepAlgoAPI_Fuse,
    BRepAlgoAPI_Splitter,
)
from nanocct.BRepCheck import BRepCheck_Analyzer
from nanocct.BRepClass3d import BRepClass3d_SolidClassifier
from nanocct.BRepFilletAPI import BRepFilletAPI_MakeChamfer, BRepFilletAPI_MakeFillet
from nanocct.BRepGProp import BRepGProp_Domain, BRepGProp_Face, BRepGProp_Vinert
from nanocct.BRepTools import BRepTools
from nanocct.GeomAbs import GeomAbs_CurveType
from nanocct.gp import gp_Dir, gp_Lin, gp_Pnt, gp_Pnt2d, gp_Vec, gp_Vec2d
from nanocct.IntCurvesFace import IntCurvesFace_ShapeIntersector
from nanocct.IntCurveSurface import IntCurveSurface_TransitionOnCurve
from nanocct.NCollection import NCollection_List__TopoDS_Shape as ShapeList
from nanocct.ShapeUpgrade import ShapeUpgrade_UnifySameDomain
from nanocct.TopAbs import TopAbs_Orientation, TopAbs_ShapeEnum, TopAbs_State
from nanocct.TopExp import TopExp_Explorer

from ...core.errors import A3DError
from ...core.models import Geometry
from . import screwthread

SMOOTH = {"PLANE", "CYLINDER", "CONE", "SPHERE", "TORUS"}
ORIGIN = gp_Pnt(0.0, 0.0, 0.0)
GAUSS, FEW = (np.polynomial.legendre.leggauss(n) for n in (8, 4))  # Con 4 puntos sale exacto lo que da una cúbica
NEAR = 1e-3  # mm a los que dos cotas son la misma


def _u(v: Any) -> np.ndarray:
    v = np.asarray(v, float)
    n = float(np.linalg.norm(v))
    if n < 1e-9:
        raise A3DError("vector_zero", "La dirección no puede ser cero.", status=422)
    return v / n


def volume(shape: Shape) -> float:
    return float(sum(s.volume for s in shape.solids()))


def once(what: str, shape: Any, run: Callable[[Any], Any]) -> Any:
    """Lo que se mide de una forma, una sola vez. Vale mientras la forma sea la misma; una copia movida se vuelve a medir."""
    known = shape.__dict__.get(what)
    if known is None or known[0] is not shape.wrapped:
        known = shape.__dict__[what] = (shape.wrapped, run(shape))
    return known[1]


def known(what: str, shape: Any) -> Any:
    """Lo que `once` ya midió de una forma, o None."""
    got = shape.__dict__.get(what)
    return got[1] if got is not None and got[0] is shape.wrapped else None


def measured(shape: Any, near: Iterable[Any] = ()) -> float:
    """El volumen, con el cuidado que pidan sus caras. `near`, las formas de las que sale."""
    return once("_a3d_volume", shape, lambda s: _volume(s, near))


def _volume(shape: Any, near: Iterable[Any] = ()) -> float:
    """La suma de lo que aporta cada cara respecto del origen, que es como lo calcula el núcleo. Con caras de spline recortadas el cálculo rápido se va
    hasta un 3 %: ahí se usa el preciso, más lento. Lo de cada cara se guarda con la forma: en una operación casi todas siguen siendo las mismas."""
    pieces = [s.faces() for s in shape.solids()]
    fine = any(f.geom_type.name not in SMOOTH for faces in pieces for f in faces)
    before = [got[1] for x in near if (got := known("_a3d_shares", x)) is not None and got[0] == fine]
    shares: dict[Any, float] = {}
    total = 0.0
    for faces in pieces:
        for f in faces:
            way = -1.0 if f.wrapped.Orientation() == TopAbs_Orientation.TopAbs_REVERSED else 1.0
            share = next((got for x in before if (got := x.get(f)) is not None), None)
            if share is None:
                surface = BRepGProp_Face()
                surface.Load(f.wrapped)
                edges = BRepGProp_Domain(f.wrapped)
                exact = _swept(f) if fine else None
                share = exact if exact is not None else way * (BRepGProp_Vinert(surface, edges, ORIGIN, 1e-6) if fine else BRepGProp_Vinert(surface, edges, ORIGIN)).Mass()
            shares[f] = share
            total += way * share
    once("_a3d_shares", shape, lambda _: (fine, shares))
    return float(total)


def _xyz(v: Any) -> np.ndarray:
    return np.array([v.X(), v.Y(), v.Z()])


def _swept(face: Face) -> float | None:
    """Lo que aporta una cara plana o extruida, sin su sentido: ahí la integral se queda en una vuelta a su borde y sale exacta. Con un contorno de spline
    el integrador preciso del núcleo se equivoca hasta un 2 %. None si la cara es de otra clase."""
    kind = face.geom_type.name
    if kind not in ("PLANE", "EXTRUSION"):
        return None
    surface = BRepAdaptor_Surface(face.wrapped)
    if kind == "PLANE":
        plane = surface.Plane()
        o, n = _xyz(plane.Location()), _xyz(plane.Position().XDirection().Crossed(plane.Position().YDirection()))
        level, knots, plain = float(o @ n) / 3, np.zeros(0), False
        flux = lambda _: level  # noqa: E731
    else:
        d, base = _xyz(surface.Direction()), surface.BasisCurve()
        knots, plain = np.zeros(0), False
        if base.GetType() == GeomAbs_CurveType.GeomAbs_BSplineCurve:
            spline = base.BSpline()
            knots = np.array([spline.Knot(i) for i in range(1, spline.NbKnots() + 1)])
            plain = spline.Degree() <= 3 and not spline.IsRational()
        at, along = gp_Pnt(), gp_Vec()

        def flux(u: np.ndarray) -> np.ndarray:
            rows = []
            for x in u.tolist():
                surface.D1(x, 0.0, at, along, gp_Vec())
                rows.append((at.X(), at.Y(), at.Z(), along.X(), along.Y(), along.Z()))
            rows = np.array(rows).reshape(-1, 6)
            return np.einsum("ij,ij->i", rows[:, :3], np.cross(rows[:, 3:], d)) / 3

    total = 0.0
    ahead = downcast(face.wrapped.Oriented(TopAbs_Orientation.TopAbs_FORWARD))
    look = TopExp_Explorer(ahead, TopAbs_ShapeEnum.TopAbs_EDGE)
    while look.More():
        edge = downcast(look.Current())
        look.Next()
        if edge.Orientation() not in (TopAbs_Orientation.TopAbs_FORWARD, TopAbs_Orientation.TopAbs_REVERSED):
            continue
        line = BRepAdaptor_Curve2d(edge, ahead)
        first, last = line.FirstParameter(), line.LastParameter()
        sign = 1.0 if edge.Orientation() == TopAbs_Orientation.TopAbs_FORWARD else -1.0
        if line.GetType() == GeomAbs_CurveType.GeomAbs_Line:
            a, b = line.Value(first), line.Value(last)
            if abs(b.X() - a.X()) < 1e-12:
                continue  # En una extrusión, un borde a lo largo de ella no suma
            if kind == "PLANE":
                total -= sign * level * (a.Y() + b.Y()) / 2 * (b.X() - a.X())
                continue
        points, many = GAUSS, False
        stops = [first, last]
        if line.GetType() == GeomAbs_CurveType.GeomAbs_BSplineCurve:
            own = line.BSpline()
            points = GAUSS if own.IsRational() or own.Degree() > 3 else FEW
            many = own.IsRational() or own.Degree() > 7
            stops += [k for i in range(1, own.NbKnots() + 1) if first < (k := own.Knot(i)) < last]
        elif line.GetType() != GeomAbs_CurveType.GeomAbs_Line:
            stops += np.linspace(first, last, 9)[1:-1].tolist()
        stops = np.unique(stops)
        if many:  # Un arco escrito como spline puede dar la vuelta entera en un solo tramo
            stops = np.unique(np.concatenate([np.linspace(a, b, 9) for a, b in zip(stops, stops[1:], strict=False)]))
        across = np.array([line.Value(t).X() for t in stops])
        if not len(knots) and kind != "PLANE":
            stops = np.unique(np.concatenate([np.linspace(a, b, 9) for a, b in zip(stops, stops[1:], strict=False)]))
        elif len(knots):
            points = FEW if plain and line.GetType() == GeomAbs_CurveType.GeomAbs_Line else GAUSS
            crossed = [stops]
            for a, b, ua, ub in zip(stops, stops[1:], across, across[1:], strict=False):
                for k in knots[(knots > min(ua, ub) + 1e-12) & (knots < max(ua, ub) - 1e-12)]:
                    crossed.append(np.array([_reach(line, a, b, ua, ub, float(k))]))
            stops = np.unique(np.concatenate(crossed))
        half, middle = np.diff(stops) / 2, (stops[1:] + stops[:-1]) / 2
        where, weight = (middle[:, None] + half[:, None] * points[0]).ravel(), (half[:, None] * points[1]).ravel()
        spot, slope = gp_Pnt2d(), gp_Vec2d()
        rows = []
        for t in where.tolist():
            line.D1(t, spot, slope)
            rows.append((spot.X(), spot.Y(), slope.X()))
        u, v, du = np.array(rows).T
        total -= sign * float((flux(u) * v * du * weight).sum())
    return total


def _reach(line: Any, a: float, b: float, ua: float, ub: float, k: float) -> float:
    """El punto del borde donde la primera coordenada vale `k`."""
    if line.GetType() == GeomAbs_CurveType.GeomAbs_Line:
        return a + (b - a) * (k - ua) / (ub - ua)
    for _ in range(50):
        middle = (a + b) / 2
        if (line.Value(middle).X() < k) == (ua < ub):
            a = middle
        else:
            b = middle
    return (a + b) / 2


def _ok(shape: Shape | None) -> bool:
    """Si es un sólido sano, con volumen. Se mira una vez por forma, con sus caras repartidas entre los núcleos."""
    if shape is None:
        return False
    if hasattr(shape, "manifold"):
        return bool(shape.solids()) and volume(shape) > 1e-6
    return bool(once("_a3d_ok", shape, lambda s: bool(s.solids()) and measured(s) > 1e-6 and BRepCheck_Analyzer(s.wrapped, True, True).IsValid()))


def _failed(what: str, hint: str, **details: Any) -> A3DError:
    return A3DError("retouch_failed", what, status=422, hint=hint, details=details or None)


def _bool(tool: Any, a: Shape, b: Shape) -> Shape | None:
    try:
        op = tool(a.wrapped, b.wrapped)
        return Shape.cast(op.Shape()) if op.IsDone() else None
    except Exception:
        return None


def _tidy(shape: Shape | None) -> Shape | None:
    """Une las caras que tras sumar material son la misma superficie."""
    if shape is None:
        return None
    try:
        u = ShapeUpgrade_UnifySameDomain(shape.wrapped, True, True, False)
        u.Build()
        out = Shape.cast(u.Shape())
        return out if _ok(out) else shape
    except Exception:
        return shape


def cut(a: Shape, b: Shape) -> Shape | None:
    return _bool(BRepAlgoAPI_Cut, a, b)


def common(a: Shape, b: Shape) -> Shape | None:
    return _bool(BRepAlgoAPI_Common, a, b)


def fuse(a: Shape, b: Shape) -> Shape | None:
    return _tidy(_bool(BRepAlgoAPI_Fuse, a, b))


def inside(shape: Shape, p: np.ndarray) -> bool:
    return any(BRepClass3d_SolidClassifier(s.wrapped, gp_Pnt(*map(float, p)), 1e-6).State() == TopAbs_State.TopAbs_IN for s in shape.solids())


def _clean_crossings(shape: Shape, p: np.ndarray, d: np.ndarray) -> list[float] | None:
    """Lo mismo sin una booleana, si la recta entra y sale por medio de las caras. Si roza un borde, da None: ahí hay que cortar de verdad."""
    job = IntCurvesFace_ShapeIntersector()
    job.Load(shape.wrapped, 1e-7)
    job.Perform(gp_Lin(gp_Pnt(*map(float, p)), gp_Dir(*map(float, d))), -1e6, 1e6)
    if not job.IsDone():
        return None
    marks = sorted((job.WParameter(i), job.Transition(i), job.State(i)) for i in range(1, job.NbPnt() + 1))
    ways = (IntCurveSurface_TransitionOnCurve.IntCurveSurface_In, IntCurveSurface_TransitionOnCurve.IntCurveSurface_Out)
    if len(marks) % 2 or any(way != ways[i % 2] or state != TopAbs_State.TopAbs_IN for i, (_, way, state) in enumerate(marks)):
        return None
    out = [t for t, _, _ in marks]
    return out if all(b - a > NEAR for a, b in zip(out, out[1:], strict=False)) else None


def crossings(shape: Shape, p: np.ndarray, d: np.ndarray) -> list[float]:
    """Distancias, con signo, a las que la recta p + t·d atraviesa la superficie."""
    clean = _clean_crossings(shape, p, d)
    if clean is not None:
        return clean
    found = shape.intersect(Axis(tuple(map(float, p)), tuple(map(float, d))))
    out: list[float] = []
    for q in found.vertices() if found else []:
        t = float((np.array(tuple(q)) - p) @ d)
        if all(abs(t - x) > NEAR for x in out):
            out.append(t)
    return sorted(out)


# --- Agujeros ---------------------------------------------------------------------------------------


@dataclass
class Segment:
    """Un tramo del agujero, entre dos alturas del eje."""

    a: float
    b: float
    ra: float
    rb: float
    faces: list[int]
    full: bool = True
    flat: tuple[bool, bool] = (True, True)  # Cada extremo acaba en un plano recto

    @property
    def cylinder(self) -> bool:
        return abs(self.ra - self.rb) < 1e-9


@dataclass
class Hole:
    origin: np.ndarray
    axis: np.ndarray
    parts: list[Segment]
    faces: list[int]  # Todas las caras, con fondos y escalones
    open: tuple[bool, bool] = (True, True)

    @property
    def a(self) -> float:
        return self.parts[0].a

    @property
    def b(self) -> float:
        return self.parts[-1].b

    def at(self, t: float) -> np.ndarray:
        return self.origin + self.axis * t

    def segment(self, face: int) -> Segment | None:
        return next((s for s in self.parts if face in s.faces), None)


@dataclass
class _Wall:
    index: int
    origin: np.ndarray
    axis: np.ndarray
    a: float
    b: float
    ra: float
    rb: float
    turn: float
    flat: tuple[bool, bool] = field(default=(True, True))


def _walls(shape: Shape, g: Geometry, outer: bool = False) -> list[_Wall]:
    """Paredes redondas: las de los agujeros o, con `outer`, las de ejes y salientes."""
    out = []
    for i, (face, meta) in enumerate(zip(shape.faces(), g.faces, strict=True)):
        if meta.kind not in ("cylinder", "cone") or meta.normal is None:
            continue
        surface = face.geom_adaptor()
        while hasattr(surface, "BasisSurface"):  # Un cilindro recortado envuelve al de verdad
            surface = surface.BasisSurface()
        surface = surface.Cylinder() if meta.kind == "cylinder" else surface.Cone()
        p, d = surface.Location(), surface.Axis().Direction()
        origin, axis = np.array((p.X(), p.Y(), p.Z())), np.array((d.X(), d.Y(), d.Z()))
        out_ = np.array(meta.center) - origin
        radial = out_ - axis * float(out_ @ axis)
        if (float(np.dot(meta.normal, radial)) >= 0) != outer:
            continue
        u0, u1, _, _ = BRepTools.UVBounds_s(face.wrapped)
        points, ends = [], []
        for e in face.edges():
            q = np.array([tuple(e.position_at(t)) for t in (0, 0.25, 0.5, 0.75, 1)]) - origin
            t = q @ axis
            points.append(np.column_stack([t, np.linalg.norm(q - t[:, None] * axis, axis=1)]))
            ends.append((float(t.min()), float(t.max())))
        table = np.vstack(points)
        lo, hi = int(table[:, 0].argmin()), int(table[:, 0].argmax())
        a, b = float(table[lo, 0]), float(table[hi, 0])
        # Un extremo es recto si lo cierran solo aristas a esa misma altura.
        level = lambda v: not any(abs(x - y) > NEAR and min(abs(x - v), abs(y - v)) < NEAR and abs(x - y) < abs(b - a) - NEAR for x, y in ends)  # noqa: B023, E731
        flat = tuple(any(abs(x - v) < NEAR and abs(y - v) < NEAR for x, y in ends) and level(v) for v in (a, b))
        # El radio de un cilindro es el suyo: medido en el borde de una rosca saldría con una décima de micra de más o de menos.
        ra, rb = (surface.Radius(),) * 2 if meta.kind == "cylinder" else (float(table[lo, 1]), float(table[hi, 1]))
        out.append(_Wall(i, origin, axis, a, b, ra, rb, abs(u1 - u0), flat))  # type: ignore[arg-type]
    return out


def holes(shape: Shape, g: Geometry) -> list[Hole]:
    """Agujeros redondos completos, con sus avellanados y escalones."""
    lines: list[tuple[np.ndarray, np.ndarray, list[Segment]]] = []
    for w in _walls(shape, g):
        for origin, axis, parts in lines:  # noqa: B007
            if abs(float(axis @ w.axis)) > 1 - 1e-7 and np.linalg.norm(np.cross(w.origin - origin, axis)) < NEAR:
                break
        else:
            origin, axis, parts = w.origin, w.axis, []
            lines.append((origin, axis, parts))
        move, same = float((w.origin - origin) @ axis), float(axis @ w.axis) > 0
        a, b, ra, rb, flat = (w.a + move, w.b + move, w.ra, w.rb, w.flat) if same else (move - w.b, move - w.a, w.rb, w.ra, w.flat[::-1])
        twin = next((s for s in parts if abs(s.a - a) < NEAR and abs(s.b - b) < NEAR and abs(s.ra - ra) < NEAR and abs(s.rb - rb) < NEAR), None)
        if twin:  # Medio cilindro más de la misma pared
            twin.faces.append(w.index)
            twin.turn += w.turn  # type: ignore[attr-defined]
        else:
            s = Segment(a, b, ra, rb, [w.index], flat=flat)  # type: ignore[arg-type]
            s.turn = w.turn  # type: ignore[attr-defined]
            parts.append(s)
    faces, found = shape.faces(), []
    for origin, axis, parts in lines:
        parts = sorted((s for s in parts if s.turn > 2 * math.pi - 0.01), key=lambda s: s.a)  # type: ignore[attr-defined]
        groups: list[list[Segment]] = []
        for s in parts:
            if groups and abs(groups[-1][-1].b - s.a) < NEAR:
                groups[-1].append(s)
            else:
                groups.append([s])
        for run in groups:
            if not any(s.cylinder for s in run):
                continue
            h = Hole(origin, axis, run, [i for s in run for i in s.faces])
            widest = max(max(s.ra, s.rb) for s in run)
            for i, (f, m) in enumerate(zip(faces, g.faces, strict=True)):
                if m.kind != "plane" or m.normal is None or abs(float(np.dot(m.normal, axis))) < 1 - 1e-6:
                    continue
                t = float((np.array(m.center) - origin) @ axis)
                if not h.a - NEAR <= t <= h.b + NEAR:
                    continue
                q = np.array([tuple(e.position_at(x)) for e in f.edges() for x in (0, 0.33, 0.66)]) - origin
                if np.linalg.norm(q - np.outer(q @ axis, axis), axis=1).max() <= widest + NEAR:
                    h.faces.append(i)
            step = 1e-3 + 1e-5 * float(np.linalg.norm(np.subtract(g.bbox_max, g.bbox_min)))
            h.open = (not inside(shape, h.at(h.a - step)), not inside(shape, h.at(h.b + step)))
            found.append(h)
    return found


def turns(found: list[Hole], h: Hole) -> list[Hole]:
    """Las vueltas de una misma rosca: tramos del mismo eje y diámetro que se solapan. En un agujero liso solo sale él."""
    same = sorted((x for x in found if x.origin is h.origin and abs(x.parts[0].ra - h.parts[0].ra) < NEAR), key=lambda x: x.a)
    i = next(k for k, x in enumerate(same) if x is h)
    lo = hi = i
    while lo and same[lo - 1].b > same[lo].a + NEAR:
        lo -= 1
    while hi + 1 < len(same) and same[hi].b > same[hi + 1].a + NEAR:
        hi += 1
    return same[lo : hi + 1]


def hole_of(shape: Shape, g: Geometry, index: int) -> Hole:
    every = holes(shape, g)
    found = next((h for h in every if index in h.faces), None)
    if found is not None and len(turns(every, found)) > 1:
        raise A3DError("threaded_hole", "Ese agujero tiene la rosca tallada.", status=422, hint="Deshaz la rosca, cambia el agujero y vuelve a tallarla.")
    if found is None:
        raise A3DError("not_a_hole", "Esa cara no es de un agujero redondo completo.", status=422, hint="shape.holes lista los agujeros de la pieza y sus caras.")
    return found


def _room(shape: Shape, h: Hole, end: int, want: float) -> float:
    """Cuánto puede salir la herramienta por un extremo abierto sin tocar otra pared de enfrente."""
    if not h.open[end]:
        return 0.0
    p, d = h.at(h.b if end else h.a), h.axis if end else -h.axis
    ahead = [t for t in crossings(shape, p, d) if t > 1e-2]
    return min(want, ahead[0] / 2) if ahead else want


def _rod(h: Hole, a: float, b: float, ra: float, rb: float | None = None) -> Shape:
    plane = Plane(origin=tuple(h.at(a)), z_dir=tuple(h.axis))
    if rb is None or abs(ra - rb) < 1e-9:
        return Solid.make_cylinder(ra, b - a, plane)
    return Solid.make_cone(ra, rb, b - a, plane)


def _drill(shape: Shape, h: Hole, parts: Iterable[Segment], out: float) -> list[Shape]:
    """Las herramientas que hacen esos tramos. En un extremo abierto sobresalen un poco."""
    parts = list(parts)
    tools = [_rod(h, s.a, s.b, s.ra, s.rb) for s in parts]
    for end, s, r in ((0, parts[0], parts[0].ra), (1, parts[-1], parts[-1].rb)):
        if (more := _room(shape, h, end, out)) > 0:
            tools.append(_rod(h, s.b, s.b + more, r) if end else _rod(h, s.a - more, s.a, r))
    return tools


def _apply(shape: Shape, tools: Iterable[Shape], op: Callable[[Shape, Shape], Shape | None]) -> Shape | None:
    out: Shape | None = shape
    for t in tools:
        if out is not None:
            out = op(out, t)
    return out


def _without(shape: Shape, which: list[int]) -> Shape | None:
    faces = shape.faces()
    try:
        op = BRepAlgoAPI_Defeaturing()
        op.SetShape(shape.wrapped)
        for i in which:
            op.AddFaceToRemove(faces[i].wrapped)
        op.Build()
        return Shape.cast(op.Shape()) if op.IsDone() and not op.HasErrors() else None
    except Exception:
        return None


def fill_hole(shape: Shape, h: Hole) -> Shape:
    """Tapa el agujero entero siguiendo las caras de alrededor."""
    before = volume(shape)
    out = _without(shape, h.faces)
    if not _ok(out) or volume(out) <= before + 1e-6:  # type: ignore[arg-type]
        ends = (h.parts[0].flat[0] or not h.open[0]) and (h.parts[-1].flat[1] or not h.open[1])
        out = _apply(shape, [_rod(h, s.a, s.b, s.ra, s.rb) for s in h.parts], fuse) if ends else None
    if not _ok(out) or volume(out) <= before + 1e-6:  # type: ignore[arg-type]
        raise _failed("No se pudo tapar ese agujero.", "Sale a una superficie irregular. Hazlo en el CAD.")
    return out  # type: ignore[return-value]


def resize_hole(shape: Shape, g: Geometry, index: int, diameter: float) -> tuple[Shape, float]:
    """Cambia el diámetro del tramo al que pertenece la cara. Devuelve también el que tenía."""
    h = hole_of(shape, g, index)
    s = h.segment(index)
    if s is None or not s.cylinder:
        raise A3DError("not_a_cylinder", "Elige la pared recta del agujero, no su fondo ni su avellanado.", status=422, hint="shape.holes da en `steps` la cara de cada tramo.")
    old, new = s.ra, diameter / 2
    if abs(new - old) < 1e-6:
        raise A3DError("nothing_changes", "Ese agujero ya tiene ese diámetro.", status=422)
    first, last = s is h.parts[0], s is h.parts[-1]
    if new > old:
        room = [(_room(shape, h, e, 0.01 if s.flat[e] else 2 * new + 1) if edge else 0.0) for e, edge in ((0, first), (1, last))]
        out = cut(shape, _rod(h, s.a - room[0], s.b + room[1], new))
    elif all(s.flat):
        tube = cut(_rod(h, s.a, s.b, old), _rod(h, s.a - 1, s.b + 1, new))
        out = fuse(shape, tube) if tube is not None else None
    else:
        parts = [Segment(x.a, x.b, new, new, []) if x is s else x for x in h.parts]
        filled = fill_hole(shape, h)
        out = _apply(filled, _drill(shape, h, parts, 2 * new + 1), cut)
    if not _ok(out):
        raise _failed("No se pudo cambiar ese diámetro.", "Prueba con uno menor: puede que se salga de la pieza o toque otro hueco.")
    return out, 2 * old  # type: ignore[return-value]


def move_hole(shape: Shape, h: Hole, by: np.ndarray) -> tuple[Shape, float]:
    """Mueve el agujero entero. Devuelve también qué parte de él queda dentro de la pieza."""
    if abs(float(by @ h.axis)) > 1e-4:
        raise A3DError("move_along_axis", "Un agujero se mueve de lado, no a lo largo de su eje.", status=422, hint="Para cambiar su hondura, tápalo y añade otro.", details={"axis": h.axis.round(6).tolist()})
    if float(np.linalg.norm(by)) < 1e-6:
        raise A3DError("nothing_changes", "El desplazamiento es cero.", status=422)
    filled = fill_hole(shape, h)
    there = Hole(h.origin + by, h.axis, h.parts, [], h.open)
    out = _apply(filled, _drill(filled, there, h.parts, 2 * max(max(s.ra, s.rb) for s in h.parts) + 1), cut)
    if not _ok(out):
        raise _failed("No se pudo mover ese agujero.", "Comprueba que el sitio nuevo cae dentro de la pieza.")
    whole = sum(math.pi * (s.b - s.a) * (s.ra**2 + s.ra * s.rb + s.rb**2) / 3 for s in h.parts)
    return out, min((volume(filled) - volume(out)) / whole, 1.0)  # type: ignore[arg-type]


def drill(marks: list[float], solid_there: bool, at: np.ndarray, into: np.ndarray, diameter: float, depth: float | None, seat: tuple[str, float, float] | None) -> tuple[list[Shape], float, bool]:
    """Las herramientas de un agujero que entra desde un punto de la superficie. `marks` son las paredes que cruza esa recta. Devuelve también hondura y si atraviesa."""
    r = diameter / 2
    along = [t for t in marks if t > 1e-2]
    if not solid_there or not along:
        raise A3DError("not_on_surface", "En ese punto no hay material que taladrar.", status=422, hint="Da un punto de la cara, en los ejes de la pieza.")
    wall = along[0]
    through = depth is None or depth >= wall - 1e-6
    deep = wall if through else float(depth)  # type: ignore[arg-type]
    past = min(2 * r + 1, (along[1] - wall) / 2 if len(along) > 1 else math.inf) if through else 0.0
    plane = lambda t: Plane(origin=tuple(at + into * t), z_dir=tuple(into))  # noqa: E731
    behind = [-t for t in marks if t < -1e-2]
    lift = min(2 * r + 1, behind[0] / 2 if behind else math.inf)
    tools: list[Shape] = [Solid.make_cylinder(r, lift + deep + past, plane(-lift))]
    if seat:
        kind, wide, value = seat
        if wide <= diameter:
            raise A3DError("seat_small", "El alojamiento de la cabeza tiene que ser más ancho que el agujero.", status=422)
        if kind == "counterbore":
            if value >= deep:
                raise A3DError("seat_deep", "El alojamiento de la cabeza es más hondo que la pared.", status=422, details={"wall": round(deep, 3)})
            tools.append(Solid.make_cylinder(wide / 2, lift + value, plane(-lift)))
        else:
            high = (wide / 2 - r) / math.tan(math.radians(value) / 2)
            if high >= deep:
                raise A3DError("seat_deep", "El avellanado es más hondo que la pared.", status=422, details={"wall": round(deep, 3), "countersink": round(high, 3)})
            tools += [Solid.make_cone(wide / 2, r, high, plane(0)), Solid.make_cylinder(wide / 2, lift, plane(-lift))]
    return tools, deep, through


def add_hole(shape: Shape, at: np.ndarray, into: np.ndarray, diameter: float, depth: float | None, seat: tuple[str, float, float] | None) -> tuple[Shape, float, bool]:
    """Agujero desde un punto de la superficie hacia dentro. `depth` vacío = atraviesa la primera pared. Devuelve hondura y si atraviesa."""
    tools, deep, through = drill(crossings(shape, at, into), inside(shape, at + into * 1e-2), at, into, diameter, depth, seat)
    out = _apply(shape, tools, cut)
    if not _ok(out):
        raise _failed("No se pudo hacer ese agujero.", "Prueba otro punto u otro diámetro.")
    return out, deep, through  # type: ignore[return-value]


# --- Ejes, roscas y detalles ------------------------------------------------------------------------


def shaft_of(shape: Shape, g: Geometry, index: int) -> _Wall:
    """El tramo cilíndrico completo, por fuera, al que pertenece la cara."""
    walls = [w for w in _walls(shape, g, outer=True) if abs(w.ra - w.rb) < 1e-6]
    mine = next((w for w in walls if w.index == index), None)
    if mine is None:
        raise A3DError("not_a_cylinder", "Esa cara no es la pared recta de un agujero, un eje o un saliente redondo.", status=422, hint="Elige la cara cilíndrica: measure.entities las lista con su radio.")
    turn = 0.0
    for w in walls:
        gap, same = w.origin - mine.origin, float(w.axis @ mine.axis)
        if abs(same) > 1 - 1e-7 and np.linalg.norm(np.cross(gap, mine.axis)) < NEAR and abs(w.ra - mine.ra) < NEAR:
            ends = sorted(float(gap @ mine.axis) + same * t for t in (w.a, w.b))
            if abs(ends[0] - mine.a) < NEAR and abs(ends[1] - mine.b) < NEAR:
                turn += w.turn
    if turn < 2 * math.pi - 0.01:
        raise A3DError("not_a_shaft", "Esa pared no da la vuelta entera: es un borde redondeado o un eje con un corte.", status=422, hint="Quita material con cut o añádelo con add.")
    return mine


def _ring(w: _Wall, small: float, big: float) -> Shape | None:
    plane = Plane(origin=tuple(w.origin + w.axis * w.a), z_dir=tuple(w.axis))
    return cut(Solid.make_cylinder(big, w.b - w.a, plane), Solid.make_cylinder(small, w.b - w.a, plane))


def resize_shaft(shape: Shape, g: Geometry, index: int, diameter: float) -> tuple[Shape, float]:
    """Engorda o adelgaza un tramo de eje. Devuelve también el diámetro que tenía."""
    w, new = shaft_of(shape, g, index), diameter / 2
    if abs(new - w.ra) < 1e-6:
        raise A3DError("nothing_changes", "Ese eje ya tiene ese diámetro.", status=422)
    if not all(w.flat):
        raise A3DError("shaft_uneven", "Ese tramo no acaba en planos rectos: termina en un redondeo, un chaflán u otra forma.", status=422, hint="Quita antes ese borde con remove, cambia el diámetro y vuelve a redondear.")
    if new > w.ra and shape.faces()[index].inner_wires():
        raise A3DError("shaft_crossed", "Un agujero atraviesa ese tramo: al engordarlo quedaría tapado.", status=422, hint="Tapa el agujero con remove, engorda el eje y vuelve a hacerlo.")
    ring = _ring(w, w.ra, new) if new > w.ra else _ring(w, new, w.ra)
    out = None if ring is None else fuse(shape, ring) if new > w.ra else _tidy(cut(shape, ring))
    both = _bool(BRepAlgoAPI_Common, shape, ring) if ring is not None else None
    change = 0.0 if both is None else volume(ring) - volume(both) if new > w.ra else -volume(both)  # type: ignore[arg-type]
    if not _ok(out) or abs(volume(out) - volume(shape) - change) > 1e-4 * volume(shape):  # type: ignore[arg-type]
        raise _failed("No se pudo cambiar el diámetro de ese eje.", "Prueba con una medida menos distinta.")
    return out, 2 * w.ra  # type: ignore[return-value]


def thread(shape: Shape, origin: np.ndarray, axis: np.ndarray, a: float, b: float, now: float, major: float, pitch: float, inner: bool) -> Shape:
    """Rosca métrica (60°) modelada de verdad en un tramo de agujero o de eje. `now` = diámetro que tiene; `major` = el nominal."""
    long, top, half = b - a, major / 2, now / 2
    if long / pitch > 120:
        raise A3DError("thread_long", f"Son {long / pitch:.0f} vueltas: el máximo es 120.", status=422, hint="Usa un paso mayor o un tramo más corto.")
    core = max(half, top - 0.5413 * pitch) if inner else top - 0.6134 * pitch
    if core <= 0.2 or top - core < 0.05 * pitch:
        raise A3DError("thread_mismatch", "Ese diámetro no deja sitio para la rosca con ese paso.", status=422)
    base = Plane(origin=tuple(origin + axis * a), z_dir=tuple(axis))
    if (made := screwthread.carve(shape, base, long, half, core, top, pitch, inner)) is not None and _ok(made[0]) and abs(volume(made[0]) - made[1]) < 1e-5 * made[1]:
        return made[0]
    slope, t = math.tan(math.radians(30)), pitch / 16
    # Volumen del filete entre el núcleo y la cresta: su ancho a cada radio, a lo largo de la hélice.
    radii = np.linspace(core, top, 201)
    ridge = float(np.trapezoid(2 * (t + (top - radii) * slope) * 2 * math.pi * radii, radii)) * long / pitch
    bare = cut(shape, Solid.make_cylinder(core, long, base)) if inner and core > half + 1e-6 else shape
    if not inner:
        ring = cut(Solid.make_cylinder(max(half, top), long, base), Solid.make_cylinder(core, long, base))
        bare = cut(shape, ring) if ring is not None else None
    if bare is None or not _ok(bare):
        raise _failed("No se pudo tallar esa rosca.", "Elige un tramo sin cortes ni agujeros que lo crucen.")
    want = volume(bare) + (-ridge if inner else ridge)
    # Con unas posiciones de la costura el núcleo geométrico da un sólido sano pero sin el centro: se comprueba el volumen y se prueba otra.
    for lead, pad in ((1.3, 0.05), (1.0, 0.05), (1.37, 0.07), (1.15, 0.06), (1.61, 0.1), (1.83, 0.08)):
        root = core - pad * pitch
        w, z = t + (top - root) * slope, -lead * pitch
        try:
            helix = Edge.make_helix(pitch, long + 2 * lead * pitch, root, center=(0, 0, z))
            tooth = Face(Wire.make_polygon([Vector(root, 0, z - w), Vector(top, 0, z - t), Vector(top, 0, z + t), Vector(root, 0, z + w)]))
            band = _bool(BRepAlgoAPI_Common, Solid.sweep(tooth, Wire([helix]), frame=SweepFrame.FRENET), Solid.make_cylinder(top + pitch, long))
            out = _bool(BRepAlgoAPI_Cut if inner else BRepAlgoAPI_Fuse, bare, band.moved(base.location)) if band is not None else None
        except Exception:
            continue
        if _ok(out) and abs(volume(out) - want) < 0.03 * ridge:  # type: ignore[arg-type]
            return out  # type: ignore[return-value]
    raise _failed("No se pudo tallar esa rosca.", "Prueba con otro paso o un tramo sin cortes.")


def remove(shape: Shape, g: Geometry, which: list[int]) -> Shape:
    """Quita un detalle (redondeo, saliente, hueco) y prolonga las caras de alrededor."""
    if len(which) == 1 and any(which[0] in h.faces for h in holes(shape, g)):
        return fill_hole(shape, hole_of(shape, g, which[0]))
    out = _without(shape, which)
    if not _ok(out) or (abs(volume(out) - volume(shape)) < 1e-6 and len(out.faces()) >= len(shape.faces())):  # type: ignore[arg-type,union-attr]
        raise _failed("No se pudo quitar ese detalle.", "Da todas sus caras, también el fondo y los lados. Si las de alrededor no se pueden prolongar hasta cerrarse, usa cut o add.")
    return out  # type: ignore[return-value]


def hollow(shape: Shape, faces: list[Any], wall: float) -> Shape:
    """Vacía la pieza dejando una pared. `faces` son las que quedan abiertas."""
    body = shape.solids()
    if len(body) != 1:
        raise A3DError("many_solids", "Solo se puede vaciar una pieza de un solo cuerpo.", status=422)
    try:
        out = body[0].hollow(faces, -wall) if faces else cut(body[0], body[0].offset_3d(None, -wall))
    except Exception:
        out = None
    if not _ok(out) or not 1e-6 < volume(out) < volume(shape) - 1e-6:  # type: ignore[arg-type]
        raise _failed("No se pudo vaciar con esa pared.", "Prueba con una pared más fina, o vacía antes de redondear los bordes.")
    return out  # type: ignore[return-value]


# --- Bordes y caras ---------------------------------------------------------------------------------


def _smooth(shape: Shape, edges: list[Any]) -> list[bool]:
    """Qué aristas unen dos caras tangentes: ahí no hay borde, solo el final de un redondeo."""
    around: dict[Any, list[Any]] = {}
    for f in shape.faces():
        for e in f.edges():
            around.setdefault(e, []).append(f)
    out = []
    for raw in edges:
        e = next((x for x in around if x.wrapped.IsSame(raw)), None)
        faces = around.get(e, [])
        try:
            out.append(len(faces) == 2 and all(float(Vector(faces[0].normal_at(p)).dot(Vector(faces[1].normal_at(p)))) > 0.9995 for p in (e.position_at(t) for t in (0.2, 0.5, 0.8))))  # type: ignore[union-attr]
        except Exception:
            out.append(False)
    return out


def soften_fitting(shape: Shape, edges: list[Any], size: float, chamfer: bool) -> tuple[Shape, list[int]]:
    """Redondea las aristas que lo admiten a la vez. Devuelve la pieza y las que se quedan vivas."""
    soft = _smooth(shape, edges)

    def attempt(some: list[int]) -> Shape | None:
        try:
            op = (BRepFilletAPI_MakeChamfer if chamfer else BRepFilletAPI_MakeFillet)(shape.wrapped)
            for i in some:
                op.Add(size, edges[i])
            op.Build()
            out = Shape.cast(op.Shape()) if op.IsDone() else None
        except Exception:
            return None
        return out if _ok(out) and abs(volume(out) - volume(shape)) > 1e-9 else None  # type: ignore[arg-type]

    good: list[int] = []
    best: Shape | None = None

    def add(some: list[int]) -> None:
        """Mete el grupo entero si cabe con lo ya hecho; si no, lo parte."""
        nonlocal good, best
        if not some:
            return
        if (out := attempt(good + some)) is not None:
            good, best = good + some, out
        elif len(some) > 1:
            add(some[: len(some) // 2])
            add(some[len(some) // 2:])

    live = [i for i, s in enumerate(soft) if not s]
    add(live)
    if best is None:
        what = "chaflán" if chamfer else "radio"
        raise _failed(f"Ese {what} no cabe en ninguna de esas aristas.", "Prueba con una medida menor.", largest=0)
    return best, [i for i in live if i not in good]


def soften(shape: Shape, edges: list[Any], size: float, chamfer: bool, names: list[str] | None = None) -> Shape:
    """Redondea o achaflana unas aristas (TopoDS_Edge). `names` son sus ids, para decir cuáles estorban."""
    soft = _smooth(shape, edges)
    if edges and all(soft):
        raise A3DError("already_smooth", "Ahí no hay borde vivo: esas aristas son el límite de un redondeo que ya existe.", status=422, hint="Para cambiar ese redondeo, quítalo con remove y hazlo de nuevo.")
    names = [n for n, s in zip(names or [""] * len(edges), soft, strict=True) if not s]
    edges = [e for e, s in zip(edges, soft, strict=True) if not s]

    def fits_alone(e: Any, v: float) -> bool:
        nonlocal edges
        every, edges = edges, [e]
        try:
            return attempt(v) is not None
        finally:
            edges = every

    def attempt(v: float) -> Shape | None:
        try:
            op = (BRepFilletAPI_MakeChamfer if chamfer else BRepFilletAPI_MakeFillet)(shape.wrapped)
            for e in edges:
                op.Add(v, e)
            op.Build()
            out = Shape.cast(op.Shape()) if op.IsDone() else None
        except Exception:
            return None
        return out if _ok(out) and abs(volume(out) - volume(shape)) > 1e-9 else None  # type: ignore[arg-type]

    if (out := attempt(size)) is not None:
        return out
    box = shape.bounding_box().size
    low, high = 0.0, min(size, max(box.X, box.Y, box.Z))  # Cuál es el mayor que sí sale
    for _ in range(10):
        mid = (low + high) / 2
        low, high = (mid, high) if attempt(mid) is not None else (low, mid)
    fits = math.floor(low * 20) / 20
    what = "chaflán" if chamfer else "radio"
    if len(edges) > 1 and any(names):
        stuck = [n for n, e in list(zip(names, edges, strict=True))[:40] if not fits_alone(e, size)]
        if stuck:
            hint = (f"El mayor que sale es de unos {f'{fits:g}'.replace('.', ',')} mm. " if fits > 0 else "") + f"{'Esta no lo admite' if len(stuck) == 1 else 'Estas no lo admiten'} ni sola{'' if len(stuck) == 1 else 's'}: {', '.join(stuck[:8])}."
            raise A3DError("retouch_failed", f"Ese {what} no cabe en todas esas aristas.", status=422, hint=hint, details={"largest": fits, "limited_by": stuck})
    raise _failed(f"Ese {what} no cabe en esas aristas.", f"El mayor que sale es de unos {f'{fits:g}'.replace('.', ',')} mm." if fits > 0 else "Prueba con menos aristas o en otro orden.", largest=fits)


def _slope(a: Any, b: Any, p: Any) -> float:
    return abs(float(Vector(a.normal_at(p)).dot(Vector(b.normal_at(p)))))


def move_face(shape: Shape, index: int, by: float) -> Shape:
    """Saca (+) o mete (−) una cara plana, alargando las paredes que la rodean."""
    faces = shape.faces()
    face = faces[index]
    around: dict[Any, list[Any]] = {}
    for f in faces:
        for e in f.edges():
            around.setdefault(e, []).append(f)
    for e in face.edges():
        for other in around.get(e, []):
            if other.is_same(face):
                continue
            if any(_slope(face, other, e.position_at(t)) > 1e-3 for t in (0.25, 0.5, 0.75)):
                raise A3DError("face_slanted", "Esa cara termina en un borde redondeado, un chaflán o una pared inclinada: al moverla quedaría un escalón.", status=422,
                               hint="Elige una cara con paredes rectas alrededor, o hazlo en el CAD.")
    n = _u(tuple(face.normal_at()))
    block = Solid.extrude(face, Vector(*(n * by)))
    out = fuse(shape, block) if by > 0 else _tidy(cut(shape, block))
    if not _ok(out):
        raise _failed("No se pudo mover esa cara tanto.", "Prueba con menos distancia.")
    if by < 0 and abs(volume(shape) - volume(out) - face.area * -by) > max(1e-3 * volume(shape), 1e-3):  # type: ignore[arg-type]
        raise _failed("Al meter tanto esa cara se comería otra parte de la pieza.", "Prueba con menos distancia.")
    return out  # type: ignore[return-value]


# --- Cortar en dos ----------------------------------------------------------------------------------


def split(shape: Shape, at: np.ndarray, normal: np.ndarray) -> tuple[Shape, Shape]:
    """Dos mitades: la primera, hacia donde mira `normal`."""
    box = shape.bounding_box()
    size = 4 * float(np.linalg.norm(tuple(box.size))) + float(np.linalg.norm(at - np.array(tuple(box.center()))))
    knife = Face.make_rect(size, size, Plane(origin=tuple(at), z_dir=tuple(normal)))
    args, tools = ShapeList(), ShapeList()
    args.Append(shape.wrapped)
    tools.Append(knife.wrapped)
    op = BRepAlgoAPI_Splitter()
    op.SetArguments(args)
    op.SetTools(tools)
    op.Build()
    up, down = [], []
    for s in Shape.cast(op.Shape()).solids():
        (up if float((np.array(tuple(s.center())) - at) @ normal) > 0 else down).append(s)
    if not up or not down:
        raise A3DError("split_misses", "Ese plano no corta la pieza.", status=422, hint="Da un punto que quede dentro de la pieza.")
    a, b = (x[0] if len(x) == 1 else Compound(children=x) for x in (up, down))
    if not _ok(a) or not _ok(b):
        raise _failed("No se pudo cortar por ahí.", "Mueve un poco el plano: puede coincidir justo con una cara.")
    return a, b


def pin_places(a: Shape, b: Shape, at: np.ndarray, normal: np.ndarray, count: int, radius: float, deep: float) -> list[np.ndarray]:
    """Sitios del corte con material de sobra alrededor y en las dos mitades, lo más separados posible."""
    box = a.bounding_box() if a.bounding_box().diagonal > b.bounding_box().diagonal else b.bounding_box()
    x = _u(np.cross(normal, (0, 0, 1) if abs(normal[2]) < 0.9 else (1, 0, 0)))
    y = np.cross(normal, x)
    corners = np.array([[p, q, r] for p in (box.min.X, box.max.X) for q in (box.min.Y, box.max.Y) for r in (box.min.Z, box.max.Z)]) - at
    lo, hi = np.array([corners @ x, corners @ y]).min(axis=1), np.array([corners @ x, corners @ y]).max(axis=1)
    wall = radius + max(1.2, radius * 0.6)
    ring = [(0.0, 0.0), *[(wall * math.cos(t), wall * math.sin(t)) for t in np.arange(8) * math.pi / 4]]
    good = []
    for u in np.linspace(lo[0], hi[0], 23)[1:-1]:
        for v in np.linspace(lo[1], hi[1], 23)[1:-1]:
            p = at + x * u + y * v
            if all(inside(half, p + x * i + y * j + normal * way * k) for half, way in ((a, 1), (b, -1)) for k in (0.05, deep + 1) for i, j in ring):
                good.append(p)
    if not good:
        return []
    table = np.array(good)
    middle = table.mean(axis=0)
    if count == 1:
        return [table[np.linalg.norm(table - middle, axis=1).argmin()]]
    chosen = [table[np.linalg.norm(table - middle, axis=1).argmax()]]
    while len(chosen) < count:
        gap = np.min([np.linalg.norm(table - c, axis=1) for c in chosen], axis=0)
        if gap.max() < 4 * radius:
            break
        chosen.append(table[gap.argmax()])
    return chosen
