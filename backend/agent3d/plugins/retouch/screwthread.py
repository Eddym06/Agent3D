"""Rosca tallada construida cara a cara, sin sumar ni restar cuerpos.

Una rosca cortada por un plano perpendicular a su eje da siempre el mismo dibujo, girado: dos arcos y dos espirales. Ese dibujo, levantado con su
giro, es la varilla roscada exacta. Aquí se cambia la pared lisa por la de esa varilla y se rehacen los dos bordes donde acaba: unos 80 ms, frente al
segundo largo que cuesta cruzar una hélice de muchas vueltas con la pieza. Si la pared o sus bordes no son sencillos devuelve None, y se talla como siempre.
"""

from __future__ import annotations

import math
from typing import Any

import numpy as np
from build123d import Edge, Face, Plane, Shape, Solid, Vector, Wire
from nanocct import TopoDS
from nanocct.BRep import BRep_Builder, BRep_Tool
from nanocct.BRepBuilderAPI import BRepBuilderAPI_MakeEdge, BRepBuilderAPI_MakeFace, BRepBuilderAPI_Transform
from nanocct.BRepLib import BRepLib
from nanocct.Geom import Geom_CylindricalSurface
from nanocct.Geom2d import Geom2d_BSplineCurve
from nanocct.gp import gp_Ax3, gp_Dir, gp_Pln, gp_Pnt, gp_Pnt2d, gp_Trsf
from nanocct.NCollection import NCollection_Array1__double as Reals
from nanocct.NCollection import NCollection_Array1__gp_Pnt2d as Points2d
from nanocct.NCollection import NCollection_Array1__int as Ints
from nanocct.TopAbs import TopAbs_Orientation
from nanocct.TopExp import TopExp
from nanocct.TopLoc import TopLoc_Location
from nanocct.TopoDS import TopoDS_Face, TopoDS_Iterator, TopoDS_Shell, TopoDS_Solid, TopoDS_Wire

FORWARD, REVERSED = TopAbs_Orientation.TopAbs_FORWARD, TopAbs_Orientation.TopAbs_REVERSED
TURN = 2 * math.pi
NEAR = 1e-5
PHASE = 1.3 * TURN  # Dónde cae el filete al empezar: el mismo giro que daba la talla de antes


class _Simple(Exception):
    """La pared no es de las sencillas."""


def section(core: float, top: float, pitch: float, phase: float) -> tuple[Wire, float]:
    """La rosca cortada por un plano, y su área. El flanco sube recto con el ángulo: en el plano es una espiral de Arquímedes."""
    slope, crest = math.tan(math.radians(30)), pitch / 16
    half = lambda r: TURN / pitch * (crest + (top - r) * slope)  # noqa: E731  Media anchura del filete a ese radio, en radianes

    def spot(r: float, a: float) -> Vector:
        return Vector(r * math.cos(a), r * math.sin(a), 0)

    radii = np.linspace(core, top, 13)
    up = Edge.make_spline([spot(r, phase - half(r)) for r in radii])
    down = Edge.make_spline([spot(r, phase + half(r)) for r in radii[::-1]])
    a, b = half(top), half(core)
    arc = lambda r, x, y: Edge.make_circle(r, Plane.XY, math.degrees(x), math.degrees(y))  # noqa: E731
    wire = Wire([arc(core, phase + b, phase + TURN - b), up, arc(top, phase - a, phase + a), down])
    return wire, float(Face(wire).area)


def _line2d(a: tuple[float, float], b: tuple[float, float], first: float, last: float) -> Any:
    poles, knots, mults = Points2d(1, 2), Reals(1, 2), Ints(1, 2)
    for i, (p, t) in enumerate(((a, first), (b, last)), 1):
        poles.SetValue(i, gp_Pnt2d(*p))
        knots.SetValue(i, t)
        mults.SetValue(i, 2)
    return Geom2d_BSplineCurve(poles, knots, mults, 1)


class _Bar:
    """Una arista en los ejes de la rosca: por dónde va y en qué sentido."""

    def __init__(self, edge: Any, into: np.ndarray) -> None:
        self.edge = TopoDS.Edge(edge.Oriented(FORWARD))
        self.curve, self.first, self.last = BRep_Tool.Curve_s(self.edge)
        self.into = into
        self.ends = self.at(self.first), self.at(self.last)

    def at(self, t: float) -> np.ndarray:
        """Radio, ángulo y altura."""
        q = self.curve.Value(t)
        x, y, z = (self.into @ (q.X(), q.Y(), q.Z(), 1.0))[:3]
        return np.array((math.hypot(x, y), math.atan2(y, x), z))


def _split(bar: _Bar, marks: list[float], vertices: list[Any]) -> list[Any]:
    """La arista partida en esos parámetros. Cada trozo conserva su dibujo en las caras de al lado."""
    b, out = BRep_Builder(), []
    ends = [TopExp.FirstVertex_s(bar.edge), *vertices, TopExp.LastVertex_s(bar.edge)]
    stops = [bar.first, *marks, bar.last]
    for i in range(len(stops) - 1):
        part = TopoDS.Edge(bar.edge.EmptyCopied())
        b.Add(part, ends[i].Oriented(FORWARD))
        b.Add(part, ends[i + 1].Oriented(REVERSED))
        b.Range(part, stops[i], stops[i + 1])
        out.append(part)
    return out


def _wire(edges: list[Any]) -> Any:
    b, out = BRep_Builder(), TopoDS_Wire()
    b.MakeWire(out)
    for e in edges:
        b.Add(out, e)
    out.Closed(True)
    return out


def _children(shape: Any) -> list[Any]:
    """Lo que hay justo dentro, en su sitio y sin girar. Value() da siempre el mismo objeto, que cambia al avanzar: se copia."""
    out, it = [], TopoDS_Iterator(shape, False, True)
    while it.More():
        out.append(it.Value().Oriented(it.Value().Orientation()))
        it.Next()
    return out


def _turned(edges: list[Any]) -> list[Any]:
    return [e.Reversed() for e in reversed(edges)]


def _angle(x: float, start: float) -> float:
    """El ángulo x llevado a [start, start + 360°)."""
    return start + (x - start) % TURN


class _Rod:
    """La varilla roscada de largo `long`, con el fondo en tiras de una vuelta sobre su cilindro exacto."""

    def __init__(self, core: float, top: float, pitch: float, long: float, phase: float, whole: np.ndarray) -> None:
        wire, self.area = section(core, top, pitch, phase)
        body = Solid.extrude_linear_with_rotation(Face(wire), (0, 0, 0), (0, 0, long), math.degrees(TURN * long / pitch))
        t = gp_Trsf()
        t.SetValues(*[float(whole[i, j]) for i in range(3) for j in range(4)])
        shape = Shape.cast(BRepBuilderAPI_Transform(body.wrapped, t, True).Shape())
        self.core, self.top, self.long, self.pitch, self.whole = core, top, long, pitch, whole
        self.into = np.linalg.inv(whole)
        self.b, self.faces = BRep_Builder(), []
        slope = TURN / pitch
        flanks = []
        for f in shape.faces():
            q = self.into @ (*tuple(f.position_at(0.37, 0.41)), 1.0)
            r = math.hypot(q[0], q[1])
            if f.geom_type.name == "PLANE":
                continue
            if abs(r - top) < 1e-4:
                self.faces.append(f.wrapped)
            elif abs(r - core) > 1e-4:
                flanks.append(f)
        if len(self.faces) != 1 or len(flanks) != 2:
            raise _Simple
        wide = TURN - 2 * slope * (pitch / 16 + (top - core) * math.tan(math.radians(30)))
        left = phase + TURN / 2 - wide / 2  # Donde empieza el fondo, a la altura 0
        self.sides: tuple[dict[str, tuple[Any, bool]], ...] = ({}, {})  # Por extremo: cada tramo del dibujo y si va hacia ángulos mayores
        helix: dict[str, _Bar] = {}
        for e in {x: x for f in shape.faces() for x in f.edges()}:
            bar = _Bar(e.wrapped, self.into)
            (r0, a0, z0), (r1, a1, z1) = bar.ends
            if abs(z0 - z1) > 1e-6:
                if abs(r0 - core) < 1e-4:
                    low = a0 if z0 < z1 else a1
                    helix["A" if abs((low - left + 0.1) % TURN - 0.1) < 1e-4 else "B"] = bar
                continue
            side = self.sides[0 if abs(z0) < 1e-6 else 1]
            middle = bar.at((bar.first + bar.last) / 2)
            if abs(r0 - r1) < 1e-6:
                grows = (middle[1] - a0) % TURN < (a1 - a0) % TURN
                side["root" if abs(r0 - core) < 1e-4 else "crest"] = (bar, grows)
            else:
                at = phase if side is self.sides[0] else phase + slope * long
                before = (a0 - at) % TURN > math.pi  # El flanco de antes del filete
                side["up" if before else "down"] = (bar, (r0 < r1) == before)
        if set(helix) != {"A", "B"} or any(set(x) != {"root", "crest", "up", "down"} for x in self.sides):
            raise _Simple
        # El corte de las tiras va en un ángulo que no toque los arcos de los extremos.
        arcs = [(left, wide), (left + slope * long, wide)]
        seam = next((x for x in (0.0, *np.linspace(0, TURN, 73)) if all(0.02 < (x - a) % TURN - w < TURN - w - 0.02 for a, w in arcs)), None)
        if seam is None or any(bar.ends[0][2] > bar.ends[1][2] for bar in helix.values()):
            raise _Simple
        cuts = []
        k = math.ceil((left + wide - seam) / TURN)
        while seam + k * TURN < left + slope * long:
            cuts.append(seam + k * TURN)
            k += 1
        lines, pieces, marks = {"A": left, "B": left + wide}, {}, {}
        points: dict[str, list[Any]] = {}
        for name, bar in helix.items():
            at, spots = [], []
            for u in cuts:
                z = (u - lines[name]) / slope
                t = bar.first + (bar.last - bar.first) * z / long
                r_, a_, z_ = bar.at(t)
                if abs(z_ - z) > 1e-5 or abs(r_ - core) > 1e-5 or abs((a_ - u + math.pi) % TURN - math.pi) * core > 1e-5:
                    raise _Simple
                at.append(t)
                v = BRepBuilderAPI_MakeEdge(bar.curve, bar.first, t).Vertex2()
                spots.append(v)
            points[name], marks[name] = spots, [bar.first, *at, bar.last]
            pieces[name] = _split(bar, at, spots)
        across = [BRepBuilderAPI_MakeEdge(TopoDS.Vertex(p), TopoDS.Vertex(q)).Edge() for p, q in zip(points["B"], points["A"], strict=True)]
        for f in flanks:
            self.faces.append(self._flank(f.wrapped, helix, pieces))
        frame = gp_Ax3(gp_Pnt(*whole[:3, 3]), gp_Dir(*whole[:3, 2]), gp_Dir(*(whole[:3, 0] * math.cos(seam) + whole[:3, 1] * math.sin(seam))))
        for i in range(len(cuts) + 1):
            surface = Geom_CylindricalSurface(frame, core)
            shift = (cuts[i] - TURN) if i < len(cuts) else cuts[-1] if cuts else seam + math.floor((left - seam) / TURN) * TURN

            def spot(u: float, z: float, shift: float = shift) -> tuple[float, float]:
                return u - shift, z

            loop = []
            for name in ("B", "A"):
                e, (t0, t1) = pieces[name][i], marks[name][i:i + 2]
                bar = helix[name]
                zs = [(t - bar.first) / (bar.last - bar.first) * long for t in (t0, t1)]
                self._draw(e, surface, spot(lines[name] + slope * zs[0], zs[0]), spot(lines[name] + slope * zs[1], zs[1]), t0, t1)
                loop.append(e if name == "B" else e.Reversed())
            if i < len(cuts):
                end = across[i]
                self._draw(end, surface, spot(cuts[i], (cuts[i] - lines["B"]) / slope), spot(cuts[i], (cuts[i] - lines["A"]) / slope), *self._range(end))
            else:
                end = self._arc(1, surface, spot, lines, slope).Reversed()
            if i:
                begin = across[i - 1]
                self._draw(begin, surface, spot(cuts[i - 1], (cuts[i - 1] - lines["B"]) / slope), spot(cuts[i - 1], (cuts[i - 1] - lines["A"]) / slope), *self._range(begin))
                begin = begin.Reversed()
            else:
                begin = self._arc(0, surface, spot, lines, slope)
            face = TopoDS_Face()
            self.b.MakeFace(face, surface, 1e-7)
            self.b.Add(face, _wire([begin, loop[0], end, loop[1]]))
            self.faces.append(face)

    @staticmethod
    def _range(edge: Any) -> tuple[float, float]:
        return BRep_Tool.Range_s(edge)

    def _draw(self, edge: Any, surface: Any, a: tuple[float, float], b: tuple[float, float], first: float, last: float, near: float = 1e-6) -> None:
        self.b.UpdateEdge(edge, _line2d(a, b, first, last), surface, TopLoc_Location(), near)

    def _arc(self, end: int, surface: Any, spot: Any, lines: dict[str, float], slope: float) -> Any:
        """El arco del fondo en un extremo, hacia ángulos mayores."""
        bar, grows = self.sides[end]["root"]
        z = self.long * end
        ends = [spot(lines[n] + slope * z, z) for n in ("A", "B")]
        self._draw(bar.edge, surface, *(ends if grows else ends[::-1]), bar.first, bar.last, 1e-5)  # Un arco de spline no avanza del todo por igual: hasta 5 millonésimas de mm
        return bar.edge if grows else bar.edge.Reversed()

    def _flank(self, face: Any, helix: dict[str, _Bar], pieces: dict[str, list[Any]]) -> Any:
        """El flanco, con su borde de dentro en los mismos trozos que el fondo."""
        old = _children(face)[0]
        edges = []
        for e in _children(old):
            name = next((n for n, bar in helix.items() if bar.edge.IsSame(e)), None)
            if name is None:
                edges.append(e)
            else:
                same = [x.Oriented(e.Orientation()) for x in pieces[name]]
                edges += same if e.Orientation() == FORWARD else same[::-1]
        out = TopoDS.Face(face.EmptyCopied().Oriented(FORWARD))
        wire = _wire(edges)
        self.b.Add(out, wire.Oriented(old.Orientation()))
        return out.Oriented(face.Orientation())

    def around(self, end: int, only: tuple[str, ...] = ("root", "up", "crest", "down")) -> list[Any]:
        """El dibujo de la rosca en un extremo, hacia ángulos mayores."""
        return [bar.edge if grows else bar.edge.Reversed() for bar, grows in (self.sides[end][n] for n in only)]


def _circle_of(edge: Any, bar: _Bar, radius: float) -> bool:
    return edge.geom_type.name == "CIRCLE" and edge.is_closed and abs(bar.ends[0][0] - radius) < NEAR and abs(bar.at((bar.first + bar.last) / 2)[0] - radius) < NEAR


def _grows(bar: _Bar) -> bool:
    return (bar.at(bar.first + (bar.last - bar.first) * 0.01)[1] - bar.ends[0][1]) % TURN < math.pi


def carve(shape: Any, base: Plane, long: float, half: float, core: float, top: float, pitch: float, inner: bool) -> tuple[Any, float] | None:
    """La pieza con su pared lisa de radio `half` cambiada por la rosca, y el volumen que debe tener; None si esa pared no es sencilla.
    `base` está al principio de la pared, mirando a lo largo de ella."""
    from . import solid

    try:
        return _carve(solid, shape, base, long, half, core, top, pitch, inner)
    except (_Simple, RuntimeError, ValueError, IndexError, TypeError, StopIteration):
        return None


def _carve(solid: Any, shape: Any, base: Plane, long: float, half: float, core: float, top: float, pitch: float, inner: bool) -> tuple[Any, float]:
    whole = np.eye(4)
    for i, v in enumerate((base.x_dir, base.y_dir, base.z_dir, base.origin)):
        whole[:3, i] = tuple(v)
    into = np.linalg.inv(whole)
    bodies = shape.solids()
    if len(bodies) != 1:
        raise _Simple
    faces = shape.faces()
    wall, rims = None, {}
    for f in faces:
        if f.geom_type.name != "CYLINDER" or abs(f.radius - half) > NEAR:
            continue
        bars = [(e, _Bar(e.wrapped, into)) for e in f.edges()]
        circles = [(e, x) for e, x in bars if _circle_of(e, x, half)]
        if sorted(round(x.ends[0][2] / long, 5) for _, x in circles) == [0.0, 1.0] and len(bars) == 3:
            wall, rims = f, {0 if x.ends[0][2] < long / 2 else 1: (e, x) for e, x in circles}
    if wall is None:
        raise _Simple
    # Entre la pared y lo más hondo de la rosca tiene que haber material entero: ningún otro hueco ni pared cerca.
    low, high = (half, top) if inner else (core, half)
    tube = solid.cut(Solid.make_cylinder(high, long, base), Solid.make_cylinder(low, long, base))
    full = solid.common(shape, tube)
    if full is None or abs(solid.volume(full) - math.pi * (high**2 - low**2) * long) > 1e-6 * math.pi * high**2 * long:
        raise _Simple
    beside = {}
    for end, (e, _) in rims.items():
        near = [f for f in faces if not f.is_same(wall) and any(x.is_same(e) for x in f.edges())]
        if len(near) != 1:
            raise _Simple
        beside[end] = near[0]
    if beside[0].is_same(beside[1]):
        raise _Simple
    touch = abs((core if inner else top) - half) < NEAR  # El dibujo de la rosca pisa el borde de la pared
    flat = {end: f.geom_type.name == "PLANE" and abs(float(np.array(tuple(f.normal_at())) @ whole[:3, 2])) > 1 - 1e-9 for end, f in beside.items()}
    phase = PHASE
    if touch and not all(flat.values()):
        # La costura del borde no puede caer dentro del arco compartido: se gira la rosca lo justo.
        slope, crest = TURN / pitch, pitch / 16
        wide = slope * (pitch - 2 * (crest + (top - core) * math.tan(math.radians(30)))) if inner else slope * 2 * crest
        off = math.pi if inner else 0.0
        phase = next(p for p in (PHASE + k * TURN / 48 for k in range(48))
                     if all(abs((rims[end][1].ends[0][1] - (p + off + slope * long * end) + math.pi) % TURN - math.pi) > wide / 2 + 0.03 for end in (0, 1) if not flat[end]))
    rod = _Rod(core, top, pitch, long, phase, whole)
    b = BRep_Builder()
    swap: dict[Any, Any] = {}
    fresh: list[Any] = [f.Reversed() for f in rod.faces] if inner else list(rod.faces)
    for end, (e, bar) in rims.items():
        f = beside[end]
        grows = _grows(bar)
        if flat[end]:
            put = lambda x, end=end, grows=grows: rod.around(end) if (x.Orientation() == FORWARD) == grows else _turned(rod.around(end))  # noqa: E731
            swap[f] = _reface(b, f.wrapped, e.wrapped, put)
            continue
        lid = Plane(origin=tuple(whole[:3, 3] + whole[:3, 2] * long * end), z_dir=tuple(whole[:3, 2] * (1 if end == 0 else -1)))
        pln = gp_Pln(gp_Ax3(gp_Pnt(*tuple(lid.origin)), gp_Dir(*tuple(lid.z_dir))))
        circle = [bar.edge if grows else bar.edge.Reversed()]  # Hacia ángulos mayores
        if not touch:
            loops = [rod.around(end), circle] if inner else [circle, rod.around(end)]
        else:
            shared, turn = rod.sides[end]["root" if inner else "crest"]
            rest = ("up", "crest", "down") if inner else ("down", "root", "up")
            pieces, whole_ring = _share(b, bar, shared, turn, f, grows)
            put = lambda x, ring=whole_ring: [y if x.Orientation() == FORWARD else y.Reversed() for y in (ring if x.Orientation() == FORWARD else ring[::-1])]  # noqa: E731
            swap[f] = _reface(b, f.wrapped, e.wrapped, put)
            back = [p if grows else p.Reversed() for p in (pieces if grows else pieces[::-1])]
            loops = [[*rod.around(end, rest), *_turned(back)]] if inner else [[*back, *_turned(rod.around(end, rest))]]
        cap = _lid(b, pln, loops, end == 0)
        fresh.append(cap)
    # El sólido de antes, con sus caras cambiadas. Las demás son las mismas: así conservan su nombre.
    out = TopoDS_Solid()
    b.MakeSolid(out)
    done = False
    for shell in _children(bodies[0].wrapped):
        parts = _children(shell)
        if not any(wall.wrapped.IsSame(x) for x in parts):
            b.Add(out, shell)
        else:
            new = TopoDS_Shell()
            b.MakeShell(new)
            for x in parts:
                if x.IsSame(wall.wrapped):
                    continue
                to = next((y for f, y in swap.items() if f.wrapped.IsSame(x)), None)
                b.Add(new, x if to is None else to.Oriented(x.Orientation()))
            for x in fresh:
                b.Add(new, x if shell.Orientation() == FORWARD else x.Reversed())
            new.Closed(True)
            b.Add(out, new.Oriented(shell.Orientation()))
            done = True
    if not done:
        raise _Simple
    made = Solid(out.Oriented(bodies[0].wrapped.Orientation()))
    BRepLib.UpdateTolerances_s(made.wrapped, True)
    lost = math.pi * half**2 * long
    return made, solid.volume(shape) + (lost - rod.area * long if inner else rod.area * long - lost)


def _reface(b: Any, face: Any, edge: Any, put: Any) -> Any:
    """La misma cara con una arista de su borde cambiada por otras."""
    out = TopoDS.Face(face.EmptyCopied().Oriented(FORWARD))
    for wire in _children(face):
        edges = [y for x in _children(wire) for y in (put(x) if x.IsSame(edge) else [x])]
        b.Add(out, _wire(edges).Oriented(wire.Orientation()))
    return out.Oriented(face.Orientation())


def _lid(b: Any, plane: Any, loops: list[list[Any]], up: bool) -> Any:
    """Una cara plana. Los contornos vienen hacia ángulos mayores alrededor del eje de la rosca; los de dentro van al revés."""
    out = TopoDS.Face(BRepBuilderAPI_MakeFace(plane).Face().EmptyCopied())
    for i, loop in enumerate(loops):
        b.Add(out, _wire(loop if (i == 0) == up else _turned(loop)))
    return out


def _share(b: Any, bar: _Bar, shared: _Bar, turn: bool, face: Any, grows: bool) -> tuple[list[Any], list[Any]]:
    """El borde redondo de una cara, partido donde la rosca lo pisa. Devuelve los trozos que quedan libres y el borde entero, en el sentido del borde."""
    start = bar.ends[0][1]
    angles = [x[1] for x in shared.ends]
    ts = [bar.first + ((a - start) % TURN if grows else (start - a) % TURN) / TURN * (bar.last - bar.first) for a in angles]
    same = turn == grows
    t0, t1 = ts if same else ts[::-1]
    if not bar.first < t0 < t1 < bar.last:
        raise _Simple
    for x, t in zip((shared.ends[0], shared.ends[1]), ts, strict=True):
        if np.linalg.norm([(bar.at(t)[1] - x[1] + math.pi) % TURN - math.pi, bar.at(t)[2] - x[2]]) > 1e-5:
            raise _Simple
    first, last = TopExp.FirstVertex_s(shared.edge), TopExp.LastVertex_s(shared.edge)
    if not same:
        first, last = last, first
    head, _, tail = _split(bar, [t0, t1], [first, last])
    drawn, _, _ = BRep_Tool.CurveOnSurface_s(bar.edge, TopoDS.Face(face.wrapped))
    p, q, m = (drawn.Value(t) for t in (*ts, sum(ts) / 2))
    if abs(m.X() - (p.X() + q.X()) / 2) + abs(m.Y() - (p.Y() + q.Y()) / 2) > 1e-6:
        raise _Simple
    b.UpdateEdge(shared.edge, _line2d((p.X(), p.Y()), (q.X(), q.Y()), shared.first, shared.last), TopoDS.Face(face.wrapped), 1e-5)
    middle = shared.edge if same else shared.edge.Reversed()
    return [tail, head], [head, middle, tail]
