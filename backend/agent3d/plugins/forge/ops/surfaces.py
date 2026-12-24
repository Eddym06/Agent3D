"""Superficies: transiciones entre varios contornos, rejillas de alturas y grosor."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

import numpy as np
from build123d import Edge, Face, Location, Shape, Shell, Solid, Vector, Vertex, Wire
from nanocct.BRepAdaptor import BRepAdaptor_Curve, BRepAdaptor_Surface
from nanocct.BRepBuilderAPI import (
    BRepBuilderAPI_Copy,
    BRepBuilderAPI_MakeEdge,
    BRepBuilderAPI_MakeFace,
    BRepBuilderAPI_Sewing,
    BRepBuilderAPI_Transform,
)
from nanocct.BRepLProp import BRepLProp_SLProps
from nanocct.BRepOffset import BRepOffset_MakeOffset, BRepOffset_Skin
from nanocct.BRepOffsetAPI import BRepOffsetAPI_ThruSections
from nanocct.BRepTools import BRepTools
from nanocct.Geom import Geom_TrimmedCurve
from nanocct.GeomAbs import GeomAbs_Intersection
from nanocct.GeomAPI import GeomAPI_PointsToBSplineSurface
from nanocct.GeomConvert import GeomConvert_CompCurveToBSplineCurve
from nanocct.gp import gp_Ax2, gp_Dir, gp_Pnt, gp_Trsf
from nanocct.NCollection import NCollection_Array2
from nanocct.Precision import Precision
from nanocct.ShapeFix import ShapeFix_Shell

from ...retouch import build as old
from ...retouch import solid
from ..body import _inner_point
from ..drawing import Drawing
from ..engine import Drawn
from ..evaluate import Wrong
from ..registry import Field, surface, surface_shape

MAX_CONTOURS = 20
MAX_HEIGHTS = 1600
TOL = 1e-3


@dataclass(frozen=True)
class SkinSurface:
    """Una superficie abierta, en su sitio local, lista para darle grosor."""

    shape: Any
    digest: str = ""

    def __repr__(self) -> str:
        return f"Superficie({self.digest})"


def _mm(v: float) -> str:
    return f"{v:.6g}".replace(".", ",")


def _ordered(wire: Wire) -> list[Any]:
    return list(wire.order_edges())


def _subwire(wire: Wire, start: float, end: float) -> Wire:
    """El trozo de un alambre entre dos fracciones de su longitud, sin dar la vuelta."""
    edges = _ordered(wire)
    lengths = [float(edge.length) for edge in edges]
    total = sum(lengths)
    if total <= 0:
        raise Wrong("ese contorno no tiene longitud.")
    out, at = [], 0.0
    for edge, length in zip(edges, lengths, strict=True):
        first, last = at / total, (at + length) / total
        at += length
        low, high = max(start, first), min(end, last)
        if high - low <= 1e-10:
            continue
        a, b = (low - first) / max(last - first, 1e-12), (high - first) / max(last - first, 1e-12)
        if a <= 1e-10 and b >= 1 - 1e-10:
            out.append(edge)
        else:
            out.append(edge.trim(max(0.0, min(1.0, a)), max(0.0, min(1.0, b))))
    if not out:
        raise Wrong("dos guías dejan un tramo vacío en un contorno.", "Separa las guías o quita una.")
    return Wire(out)


def _join(wire: Wire) -> Any:
    """Une los tramos de un alambre en una sola curva exacta (rectas y arcos pasan a una spline de Bézier)."""
    edges = _ordered(wire)
    if len(edges) == 1:
        return edges[0]
    curve = None
    for edge in edges:
        adaptor = BRepAdaptor_Curve(edge.wrapped)
        part = Geom_TrimmedCurve(adaptor.Curve().Curve(), adaptor.FirstParameter(), adaptor.LastParameter())
        if curve is None:
            curve = GeomConvert_CompCurveToBSplineCurve(part)
        elif not curve.Add(part, 1e-5):
            raise Wrong("no se pudo unir el tramo de un contorno.", "Revisa que el contorno no se cruce.")
    if curve is None:
        raise Wrong("un tramo del contorno quedó vacío.")
    return Edge(BRepBuilderAPI_MakeEdge(curve.BSplineCurve()).Edge())


def _arc(wire: Wire, start: float, end: float) -> Wire:
    """El tramo del contorno que va de una guía a la siguiente, siguiendo su borde."""
    if end > start + 1e-10:
        return _subwire(wire, start, end)
    edges = _ordered(wire)
    if len(edges) == 1 and start < 1 - 1e-10 and end > 1e-10:
        edges = [edges[0].trim(start, 1.0), edges[0].trim(0.0, end)]
        return Wire([_join(Wire(edges))])
    first = _subwire(wire, start, 1.0).edges() if start < 1 - 1e-10 else []
    second = _subwire(wire, 0.0, end).edges() if end > 1e-10 else []
    edges = [*first, *second]
    if not edges:
        raise Wrong("dos guías caen en el mismo punto de un contorno.")
    return Wire(edges)


def _one_edge(wire: Wire, where: str) -> Any:
    """Un tramo entre dos guías tiene que ser una sola curva: con un quiebro, la superficie lo redondearía en silencio."""
    edges = _ordered(wire)
    if len(edges) != 1:
        raise Wrong(f"{where} tiene {len(edges)} tramos entre dos guías y con guías tiene que ser una sola recta o arco.",
                    "Pon las guías en los vértices del contorno, o quita `guides` y deja que la transición pase por los contornos.")
    return edges[0]


def _contour_object(contour: Any, z: float, index: int) -> Any:
    """Un contorno en su altura: un vértice si es un punto, o su alambre en z."""
    if not isinstance(contour, Drawing) and len(contour) == 1:
        x, y = contour[0]
        return Vertex(x, y, z)
    if isinstance(contour, Drawing):
        if len(contour.faces) != 1:
            raise Wrong(f"el contorno {index + 1} es un dibujo con {len(contour.faces)} regiones y la transición necesita una sola.", "Usa un contorno sin huecos ni trozos.")
        face = contour.faces[0]
        if face.inner_wires():
            raise Wrong(f"el contorno {index + 1} lleva huecos y la transición no los admite.", "Usa un contorno sin huecos.")
    else:
        face = old.outline(list(contour))
    if abs(z) > 1e-12:
        face = face.moved(Location((0, 0, z)))
    if face.normal_at().Z < 0:
        face = -face
    return face.outer_wire()


def _heights_after(h: float, levels: Any, count: int) -> list[float]:
    if levels is not None:
        if len(levels) != count:
            raise Wrong(f"`levels` lleva una altura por cada contorno después del primero: son {count} y hay {len(levels)}.")
        if abs(levels[-1] - h) > 1e-6:
            raise Wrong(f"la última altura de `levels` tiene que ser `h` ({_mm(h)} mm) y es {_mm(levels[-1])} mm.")
        return list(levels)
    return [h * (i + 1) / count for i in range(count)]


def _cap_face(wire: Wire, sign: float) -> Face:
    face = Face(wire)
    if face.normal_at().Z * sign < 0:
        face = -face
    return face


def _guide_edge(path: Any, k: int | float) -> Edge:
    points = [Vector(float(x), float(y), float(k * z)) for x, y, z in path]
    for a, b in zip(points, points[1:], strict=False):
        if (b - a).length < 1e-7:
            raise Wrong("una guía repite un punto seguido.", "Quita el punto repetido.")
    if len(points) == 2:
        return Edge.make_line(points[0], points[1])
    try:
        return Edge.make_spline(points)
    except Exception:
        raise Wrong("esa guía no se puede trazar.", "Revisa sus puntos y que no se cruce.") from None


def _point_of(obj: Any) -> Vector:
    return Vector(float(obj.X), float(obj.Y), float(obj.Z))


def _distance(obj: Any, point: Vector) -> float:
    if isinstance(obj, Vertex):
        return float((_point_of(obj) - point).length)
    try:
        return float(obj.distance_to(point))
    except Exception:
        return float("inf")


def _sewn(faces: list[Any], what: str, closed: bool) -> Any:
    sew = BRepBuilderAPI_Sewing(1e-3)
    for face in faces:
        sew.Add(face.wrapped)
    sew.Perform()
    shape = Shape.cast(sew.SewedShape())
    shells = shape.shells()
    if len(shells) != 1:
        raise Wrong(f"{what} sale en {len(shells) or 1} trozos y no cierra.", "Revisa los contornos y las guías.")
    shell = shells[0]
    if not shell.is_manifold:
        try:
            fixer = ShapeFix_Shell(shell.wrapped)
            fixer.Perform()
            shell = Shell(fixer.Shell())
        except Exception:
            pass
    if closed:
        if not shell.is_manifold:
            raise Wrong(f"{what} no cierra: quedan bordes sueltos.", "Revisa que las guías toquen todos los contornos en orden.")
        try:
            out = Solid(shell)
        except Exception:
            raise Wrong(f"{what} no cierra un sólido.", "Revisa que los contornos no se crucen.") from None
        return _closed_solid(out, what)
    if not shell.is_valid or float(shell.area) <= 1e-9:
        raise Wrong(f"{what} no da una superficie sana.", "Revisa los contornos y las guías.")
    return shell


def _closed_solid(shape: Any, what: str) -> Any:
    solids = shape.solids()
    if len(solids) != 1:
        raise Wrong(f"{what} no cierra un solo sólido: da {len(solids)}.", "Revisa sus contornos y medidas.")
    piece = solids[0]
    if not piece.is_manifold or not piece.is_valid or not solid._ok(shape):
        raise Wrong(f"{what} no cierra un sólido sano.", "Revisa sus contornos y medidas.")
    return shape


def _guided_faces(contours: tuple[Any, ...], objects: list[Any], h: float, guides: tuple[Any, ...], k: int, zs: list[float], close_caps: bool) -> list[Face]:
    if len(guides) < 2:
        raise Wrong("hacen falta al menos dos guías para una transición cerrada.", "Da dos o más caminos de guía, o quita `guides`.")
    if all(isinstance(obj, Vertex) for obj in objects):
        raise Wrong("todos los contornos son puntos y no queda superficie.")
    guide_edges = [_guide_edge(path, k) for path in guides]
    scale = [k * z for z in zs]
    low, high = min(scale), max(scale)
    for gi, path in enumerate(guides):
        for _x, _y, z in path:
            zk = k * z
            if zk < low - TOL or zk > high + TOL:
                raise Wrong(f"la guía {gi + 1} se sale del alto de los contornos.", "Sus puntos tienen que quedar entre el primer y el último contorno.")
        start, end = Vector(float(path[0][0]), float(path[0][1]), float(k * path[0][2])), Vector(float(path[-1][0]), float(path[-1][1]), float(k * path[-1][2]))
        d0, d1 = _distance(objects[0], start), _distance(objects[-1], end)
        if d0 > TOL:
            raise Wrong(f"la guía {gi + 1} no empieza en el primer contorno: queda a {_mm(d0)} mm.", "Haz que el primer punto de cada guía caiga sobre el contorno de abajo.")
        if d1 > TOL:
            raise Wrong(f"la guía {gi + 1} no acaba en el último contorno: queda a {_mm(d1)} mm.", "Haz que el último punto de cada guía caiga sobre el contorno de arriba.")
    witnesses: list[list[Vector]] = [[None] * len(objects) for _ in guides]  # type: ignore[list-item]
    for gi, edge in enumerate(guide_edges):
        for ci, obj in enumerate(objects):
            if isinstance(obj, Vertex):
                point = _point_of(obj)
                gap = float(edge.distance_to(point))
                if gap > TOL:
                    raise Wrong(f"la guía {gi + 1} no toca el contorno {ci + 1}: queda a {_mm(gap)} mm.", "Haz que cada guía pase por todos los contornos.")
                witnesses[gi][ci] = point
            else:
                gap, on_wire, _ = obj.distance_to_with_closest_points(edge)
                if gap > TOL:
                    raise Wrong(f"la guía {gi + 1} no toca el contorno {ci + 1}: queda a {_mm(gap)} mm.", "Haz que cada guía pase por todos los contornos.")
                witnesses[gi][ci] = on_wire
    for i in range(len(guide_edges)):
        for j in range(i + 1, len(guide_edges)):
            for step in range(2, 9):
                p = guide_edges[i].position_at(step / 10)
                if float(guide_edges[j].distance_to(p)) < TOL:
                    raise Wrong(f"las guías {i + 1} y {j + 1} se cruzan o se tocan.", "Sepáralas o cámbialas para que no se crucen.")
    reference = next(ci for ci, obj in enumerate(objects) if not isinstance(obj, Vertex))
    wire = objects[reference]
    params_ref = [float(wire.param_at_point(witnesses[gi][reference])) for gi in range(len(guides))]
    order = sorted(range(len(guides)), key=lambda gi: params_ref[gi])
    for a, b in zip(order, order[1:], strict=False):
        if abs(params_ref[b] - params_ref[a]) < 1e-6:
            raise Wrong("dos guías tocan el mismo punto de un contorno.", "Separa sus cruces o quita una.")
    all_params: list[list[float] | None] = [None] * len(objects)
    for ci, obj in enumerate(objects):
        if isinstance(obj, Vertex):
            continue
        values = [float(obj.param_at_point(witnesses[gi][ci])) for gi in order]
        diffs = [(values[(i + 1) % len(values)] - values[i]) % 1.0 for i in range(len(values))]
        if any(d < 1e-6 for d in diffs):
            raise Wrong(f"dos guías tocan el mismo punto del contorno {ci + 1}.", "Separa sus cruces o quita una.")
        if abs(sum(diffs) - 1.0) > 1e-3:
            raise Wrong(f"las guías no siguen el mismo orden en el contorno {ci + 1}.", "Revisa que las guías pasen por los contornos sin cruzarse.")
        all_params[ci] = values
    arcs: list[list[Any] | None] = [None] * len(objects)
    for ci, obj in enumerate(objects):
        if isinstance(obj, Vertex):
            continue
        values = all_params[ci]
        assert values is not None
        arcs[ci] = [_one_edge(_arc(obj, values[i], values[(i + 1) % len(values)]), f"el contorno {ci + 1}") for i in range(len(values))]
    faces: list[Face] = []
    for i in range(len(order)):
        first, second = guide_edges[order[i]], guide_edges[order[(i + 1) % len(order)]]
        profiles = [(_point_of(obj) if isinstance(obj, Vertex) else arcs[ci][i]) for ci, obj in enumerate(objects)]  # type: ignore[index]
        try:
            face = Face.make_gordon_surface(profiles=profiles, guides=[first, second])
        except Exception:
            raise Wrong("esa transición con guías se cruza o no se puede construir.", "Revisa que las guías pasen por todos los contornos sin cruzarse.") from None
        if not face.is_valid or float(face.area) <= 1e-9:
            raise Wrong("esa transición con guías no da una superficie sana.", "Revisa los contornos y las guías.")
        faces.append(face)
    if close_caps:
        if not isinstance(objects[0], Vertex):
            assert arcs[0] is not None
            faces.append(_cap_face(Wire(arcs[0]), -k))
        if not isinstance(objects[-1], Vertex):
            assert arcs[-1] is not None
            faces.append(_cap_face(Wire(arcs[-1]), k))
    return faces


def _transition(contours: tuple[Any, ...], h: float, levels: Any, guides: Any, k: int, make_solid: bool, what: str) -> Any:
    if not 2 <= len(contours) <= MAX_CONTOURS:
        raise Wrong(f"una transición lleva de 2 a {MAX_CONTOURS} contornos y hay {len(contours)}.", "Ajusta los contornos.")
    heights = _heights_after(h, levels, len(contours) - 1)
    zs = [0.0, *heights]
    objects = [_contour_object(contour, k * z, i) for i, (contour, z) in enumerate(zip(contours, zs, strict=True))]
    if all(isinstance(obj, Vertex) for obj in objects):
        raise Wrong("todos los contornos son puntos y no hay superficie que construir.")
    if not guides:
        if make_solid:
            try:
                out = Solid.loft(objects, ruled=len(objects) == 2)
            except Exception:
                raise Wrong(f"{what} no se puede construir con esos contornos.", "Revisa que los contornos no se crucen y que sus alturas suban.") from None
            out = _closed_solid(out, what)
        else:
            job = BRepOffsetAPI_ThruSections(False, len(objects) == 2)
            for obj in objects:
                if isinstance(obj, Vertex):
                    job.AddVertex(obj.wrapped)
                else:
                    job.AddWire(obj.wrapped)
            job.Build()
            if not job.IsDone():
                raise Wrong(f"{what} no se puede construir con esos contornos.", "Revisa que los contornos no se crucen.")
            shape = Shape.cast(job.Shape())
            shells = shape.shells()
            if len(shells) != 1 or not shells[0].is_valid or float(shells[0].area) <= 1e-9:
                raise Wrong(f"{what} no da una superficie sana.", "Revisa los contornos.")
            out = shells[0]
        _no_crossing(out, what)
        return out
    faces = _guided_faces(contours, objects, h, guides, k, zs, make_solid)
    out = _sewn(faces, what, make_solid)
    _no_crossing(out, what)
    return out


def loft_solid(contours: list[Any], h: float, levels: Any, guides: Any, k: int) -> Any:
    """La transición cerrada que usa la forma `loft` cuando hay varios contornos o guías."""
    return _transition(tuple(contours), h, levels, guides, k, True, "la transición")


# --- Alturas ----------------------------------------------------------------------------------------


def _surface_through_grid(rows: tuple[tuple[float, ...], ...], width: float, depth: float, k: int) -> Face:
    ny, nx = len(rows), len(rows[0])
    xs = np.linspace(-width / 2, width / 2, nx)
    ys = np.linspace(-depth / 2, depth / 2, ny)
    points = NCollection_Array2[gp_Pnt](1, nx, 1, ny)
    for i, x in enumerate(xs):
        for j, y in enumerate(ys):
            points.SetValue(i + 1, j + 1, gp_Pnt(float(x), float(y), float(k * rows[j][i])))
    try:
        job = GeomAPI_PointsToBSplineSurface()
        job.Interpolate(points)
        surface = job.Surface()
        face = Face(BRepBuilderAPI_MakeFace(surface, Precision.Confusion_s()).Face())
    except Exception:
        raise Wrong("esa rejilla de alturas no da una superficie.", "Revisa que todas las filas midan igual y que las alturas no se contradigan.") from None
    if not face.is_valid or float(face.area) <= 1e-9:
        raise Wrong("esa rejilla de alturas no da una superficie sana.", "Revisa las alturas y sus filas.")
    return face


def _check_graph(face: Face, k: int, width: float, depth: float) -> None:
    adaptor = BRepAdaptor_Surface(face.wrapped)
    u0, u1, v0, v1 = adaptor.FirstUParameter(), adaptor.LastUParameter(), adaptor.FirstVParameter(), adaptor.LastVParameter()
    samples = 28
    for i in range(samples):
        for j in range(samples):
            u = u0 + (u1 - u0) * (i + 0.5) / samples
            v = v0 + (v1 - v0) * (j + 0.5) / samples
            point = adaptor.Value(u, v)
            if k * point.Z() < -TOL:
                raise Wrong("la superficie se hunde por debajo de la base plana.", "Acerca las alturas o baja el contraste entre ellas.")
            normal = face.normal_at(Vector(point.X(), point.Y(), point.Z()))
            if k * normal.Z < 1e-4:
                raise Wrong("la rejilla de alturas se dobla y la superficie se cruza.", "Quita los picos o suaviza las alturas vecinas.")
    # Los bordes de la cuadrícula tienen que quedar en el contorno del plano.
    for edge in face.outer_wire().edges():
        for t in (0.0, 0.25, 0.5, 0.75, 1.0):
            point = edge.position_at(t)
            if abs(point.X) > width / 2 + TOL or abs(point.Y) > depth / 2 + TOL:
                raise Wrong("la superficie se sale de su tamaño en planta.", "Revisa las alturas extremas.")


def _heightmap_names(top_point: Vector, width: float, depth: float, k: int):
    def names(face: Any) -> tuple[str, ...]:
        spot = _inner_point(face)
        if float(face.distance_to(top_point)) < 1e-5:
            return ("end", "surface")
        normal = face.normal_at(spot)
        center = face.center()
        if face.geom_type.name == "PLANE" and abs(float(normal.Z)) > 0.999 and abs(float(center.Z)) < 1e-5:
            return ("start", "bottom")
        cx, cy = float(center.X) / max(width / 2, 1e-9), float(center.Y) / max(depth / 2, 1e-9)
        if abs(cx) >= abs(cy):
            index = 1 if cx > 0 else 3
        else:
            index = 0 if cy < 0 else 2
        return ("sides", f"side[{index}]")

    return names


@surface_shape("heightmap", "Sólido que pasa por una rejilla de alturas, con base plana en z=0", [
    Field("heights", "heights", "Alturas por filas (y) y columnas (x)", True, bare=True),
    Field("size", "sizes2", "[ancho, fondo] en planta", True),
], "colina = add heightmap [[1, 2, 1], [2, 3, 2], [1, 2, 1]] mm size [40, 30] mm at [0, 0, 0]",
    {"surface": "la cara de arriba", "bottom": "la base plana", "sides": "las cuatro paredes", "side[0]": "delante, derecha, detrás e izquierda, de 0 a 3"})
def heightmap(a: Any, h: float, k: int) -> Drawn:
    rows = a.heights
    if any(value < -1e-9 for row in rows for value in row):
        raise Wrong("una altura negativa baja de la base plana.", "Usa alturas de 0 en adelante: la base es z=0.")
    if max(max(row) for row in rows) <= 1e-6:
        raise Wrong("todas las alturas son cero y no queda sólido.", "Sube alguna altura.")
    width, depth = a.size
    top = _surface_through_grid(rows, width, depth, k)
    if top.normal_at(_inner_point(top)).Z * k < 0:
        top = -top
    _check_graph(top, k, width, depth)
    ny, nx = len(rows), len(rows[0])
    xs = np.linspace(-width / 2, width / 2, nx)
    ys = np.linspace(-depth / 2, depth / 2, ny)
    x0, x1, y0, y1 = float(xs[0]), float(xs[-1]), float(ys[0]), float(ys[-1])
    bottom_wire = Wire([
        Edge.make_line(Vector(x0, y0, 0), Vector(x1, y0, 0)), Edge.make_line(Vector(x1, y0, 0), Vector(x1, y1, 0)),
        Edge.make_line(Vector(x1, y1, 0), Vector(x0, y1, 0)), Edge.make_line(Vector(x0, y1, 0), Vector(x0, y0, 0)),
    ])
    bottom = Face(bottom_wire)
    if bottom.normal_at().Z * (-k) < 0:
        bottom = -bottom
    faces = [top, bottom]
    for edge in top.outer_wire().edges():
        p0, p1 = edge.position_at(0), edge.position_at(1)
        q0, q1 = Vector(p0.X, p0.Y, 0), Vector(p1.X, p1.Y, 0)
        line = Edge.make_line(q0, q1)
        box = edge.bounding_box()
        flat_bottom = abs(box.min.Z) < 1e-6 and abs(box.max.Z) < 1e-6 and line.distance_to(edge.position_at(0.5)) < 1e-6
        if flat_bottom:
            continue
        side = Face.make_surface_from_curves(edge, line)
        if isinstance(side, Shell):
            side = side.faces()[0]
        faces.append(side)
    try:
        sewn = BRepBuilderAPI_Sewing(1e-5)
        for face in faces:
            sewn.Add(face.wrapped)
        sewn.Perform()
        shape = Shape.cast(sewn.SewedShape())
        shells = shape.shells()
        if len(shells) != 1 or not shells[0].is_manifold:
            raise Wrong("la rejilla de alturas no cierra un sólido.", "Revisa las alturas de todo el borde.")
        out = Solid(shells[0])
    except Wrong:
        raise
    except Exception:
        raise Wrong("la rejilla de alturas no cierra un sólido.", "Revisa las alturas de todo el borde.") from None
    out = _closed_solid(out, "la rejilla de alturas")
    top_point = _inner_point(top)
    return Drawn(out, names=_heightmap_names(top_point, width, depth, k))


# --- Grosor -----------------------------------------------------------------------------------------


def _min_radius(shape: Any) -> float:
    """El menor radio de curvatura de la superficie, por muestreo denso de todas sus caras."""
    worst = 0.0
    faces = shape.faces()
    samples = 24 if len(faces) <= 2 else 12
    fractions = [1e-4, 1e-3, 0.01, *((i + 0.5) / samples for i in range(samples)), 0.99, 0.999, 0.9999]
    for face in faces:
        if face.geom_type.name == "PLANE":
            continue
        try:
            adaptor = BRepAdaptor_Surface(face.wrapped)
        except Exception:
            continue
        u0, u1, v0, v1 = adaptor.FirstUParameter(), adaptor.LastUParameter(), adaptor.FirstVParameter(), adaptor.LastVParameter()
        for fu in fractions:
            for fv in fractions:
                u = u0 + (u1 - u0) * fu
                v = v0 + (v1 - v0) * fv
                try:
                    props = BRepLProp_SLProps(adaptor, u, v, 2, 1e-6)
                    if not props.IsCurvatureDefined():
                        continue
                    for value in (props.MaxCurvature(), props.MinCurvature()):
                        if math.isfinite(value):
                            worst = max(worst, abs(float(value)))
                except Exception:
                    continue
    return 1.0 / worst if worst > 1e-9 else math.inf


def _flip_shape(shape: Any) -> Any:
    job = BRepBuilderAPI_Transform(shape.wrapped, _mirror_z_transform(), True)
    return Shape.cast(job.Shape())


def _flip_z(shape: Any) -> Any:
    out = _flip_shape(shape)
    if not solid._ok(out):
        raise Wrong("esa forma no se puede colocar al revés.", "Revísala en la cara donde se apoya.")
    return out


def _mirror_z_transform() -> gp_Trsf:
    trsf = gp_Trsf()
    trsf.SetMirror(gp_Ax2(gp_Pnt(0, 0, 0), gp_Dir(0, 0, 1)))
    return trsf


def _thicken_names(reference: Any, thickness: float):
    faces = reference.faces()

    def names(face: Any) -> tuple[str, ...]:
        spot = _inner_point(face)
        normal = face.normal_at(spot)
        distance, on_surface, _ = reference.distance_to_with_closest_points(spot)
        if distance < 1e-4:
            return ("skin",)
        best, source = None, None
        for candidate in faces:
            gap = float(candidate.distance_to(on_surface))
            if best is None or gap < best:
                best, source = gap, candidate
        if source is not None:
            source_normal = source.normal_at(on_surface)
            if abs(float(normal.dot(source_normal))) > 0.8 and abs(distance - abs(thickness)) < max(1e-3, 0.05 * abs(thickness) + 1e-4):
                return ("offset",)
        return ("rim",)

    return names


@surface_shape("thicken", "Da grosor a una superficie y la cierra en un sólido", [
    Field("surface", "surface", "La superficie a engrosar", True, bare=True),
    Field("by", "length", "Grosor; positivo hacia su normal, negativo al otro lado", True),
], "base = rect [40, 30] mm r 4 mm\nboca = circle d 20 mm\npiel = skin [base, boca] h 20 mm\nplaca = add thicken piel by 2 mm at [0, 0, 0]",
    {"skin": "la superficie original", "offset": "la desplazada", "rim": "los cantos que cierran el grosor"})
def thicken(a: Any, h: float, k: int) -> Drawn:
    surface = a.surface
    if not isinstance(surface, SkinSurface):
        raise Wrong("aquí va una superficie hecha con skin.")
    thickness = float(a.by)
    if abs(thickness) < 1e-6:
        raise Wrong("el grosor es cero.", "Da un grosor mayor, positivo o negativo.")
    shell = surface.shape
    radius = _min_radius(shell)
    if math.isfinite(radius) and abs(thickness) >= radius * 0.999:
        raise Wrong(f"el grosor de {_mm(abs(thickness))} mm es mayor que la curvatura: la superficie tiene un radio mínimo de {_mm(radius)} mm.",
                    "Baja el grosor o suaviza la superficie.")
    try:
        job = BRepOffset_MakeOffset()
        job.Initialize(shell.wrapped, thickness, 1e-5, BRepOffset_Skin, True, False, GeomAbs_Intersection, True, True)
        job.MakeOffsetShape()
        if not job.IsDone():
            raise Wrong("ese grosor no da un sólido sano.", "Baja el grosor o cambia la superficie.")
        out = Shape.cast(job.Shape())
    except Wrong:
        raise
    except Exception:
        raise Wrong("ese grosor no da un sólido sano.", "Baja el grosor o cambia la superficie.") from None
    out = _closed_solid(out, "el sólido con grosor")
    reference = shell
    if k < 0:
        out = _flip_z(out)
        reference = _flip_shape(shell)
    _no_crossing(out, "el sólido con grosor")
    return Drawn(out, names=_thicken_names(reference, thickness))


# --- Superficie abierta -----------------------------------------------------------------------------


@surface("skin", "Superficie abierta que une varios contornos, con guías opcionales", [
    Field("contours", "contours", "Los contornos, el primero abajo: puntos [x, y] o dibujos planos", True, bare=True),
    Field("h", "size", "Alto total", True),
    Field("levels", "levels", "Altura de cada contorno después del primero; la última es h"),
    Field("guides", "guides", "Caminos [x, y, z] de guía, de abajo arriba"),
], "base = rect [40, 30] mm r 4 mm\nboca = circle d 20 mm\npiel = skin [base, boca] h 20 mm\nplato = add thicken piel by 2 mm at [0, 0, 0]")
def skin(e: Any, step: str, a: Any) -> tuple[SkinSurface, str]:
    shape = _transition(a.contours, a.h, a.levels, a.guides, 1, False, "la superficie")
    said = f"Superficie entre {len(a.contours)} contornos" + (f" con {len(a.guides)} guías" if a.guides else "")
    return SkinSurface(shape, getattr(e, "key", "")), said


# --- Que una superficie no se atraviese a sí misma --------------------------------------------------


def _triangles_cross(shape: Any) -> bool:
    box = shape.bounding_box()
    diagonal = float((Vector(*tuple(box.max)) - Vector(*tuple(box.min))).length)
    coarse = max(0.1, diagonal * 0.004)
    # Una malla gruesa puede hacer que dos superficies cercanas se toquen por sus cuerdas: si sale un cruce, se afina antes de negar.
    for factor in (1.0, 0.35, 0.12):
        if _cross_at(shape, max(0.01, coarse * factor)):
            continue
        return False
    return True


def _cross_at(shape: Any, tessellation: float) -> bool:
    try:
        fresh = Shape.cast(BRepBuilderAPI_Copy(shape.wrapped).Shape())
        BRepTools.Clean_s(fresh.wrapped, True)
        vertices, triangles = fresh.tessellate(tessellation, 0.25)
    except Exception:
        return False
    if len(triangles) < 2:
        return False
    positions = np.array([[v.X, v.Y, v.Z] for v in vertices], float)
    tris = np.array(triangles, int)
    raw = positions[tris]
    low, high = raw.min(axis=1), raw.max(axis=1)
    points = raw.tolist()
    corners = [{tuple(round(x, 5) for x in point) for point in points[i]} for i in range(len(points))]
    eps = 1e-7

    def segment_triangle(p0: tuple[float, ...], p1: tuple[float, ...], tri: list[list[float]]) -> bool:
        e1 = (tri[1][0] - tri[0][0], tri[1][1] - tri[0][1], tri[1][2] - tri[0][2])
        e2 = (tri[2][0] - tri[0][0], tri[2][1] - tri[0][1], tri[2][2] - tri[0][2])
        dx, dy, dz = p1[0] - p0[0], p1[1] - p0[1], p1[2] - p0[2]
        nx, ny, nz = dy * e2[2] - dz * e2[1], dz * e2[0] - dx * e2[2], dx * e2[1] - dy * e2[0]
        denom = e1[0] * nx + e1[1] * ny + e1[2] * nz
        if abs(denom) < 1e-12:
            return False
        factor = 1.0 / denom
        ox, oy, oz = p0[0] - tri[0][0], p0[1] - tri[0][1], p0[2] - tri[0][2]
        u = factor * (ox * nx + oy * ny + oz * nz)
        if u < eps or u > 1 - eps:
            return False
        ax, ay, az = oy * e1[2] - oz * e1[1], oz * e1[0] - ox * e1[2], ox * e1[1] - oy * e1[0]
        v = factor * (dx * ax + dy * ay + dz * az)
        if v < eps or u + v > 1 - eps:
            return False
        t = factor * (e2[0] * ax + e2[1] * ay + e2[2] * az)
        return eps < t < 1 - eps

    order = np.argsort(low[:, 0], kind="stable")
    slack = 1e-6
    for spot, i in enumerate(order):
        ix1, iy0, iy1, iz0, iz1 = float(high[i, 0]), float(low[i, 1]), float(high[i, 1]), float(low[i, 2]), float(high[i, 2])
        for j in order[spot + 1:]:
            if float(low[j, 0]) > ix1 + slack:
                break
            if float(low[j, 1]) > iy1 + slack or float(high[j, 1]) < iy0 - slack:
                continue
            if float(low[j, 2]) > iz1 + slack or float(high[j, 2]) < iz0 - slack:
                continue
            if corners[i] & corners[j]:
                continue
            a, b = points[i], points[j]
            if (segment_triangle(a[0], a[1], b) or segment_triangle(a[1], a[2], b) or segment_triangle(a[2], a[0], b)
                    or segment_triangle(b[0], b[1], a) or segment_triangle(b[1], b[2], a) or segment_triangle(b[2], b[0], a)):
                return True
    return False


def _no_crossing(shape: Any, what: str) -> None:
    if _triangles_cross(shape):
        raise Wrong(f"{what} se atraviesa a sí mismo.", "Separa los contornos, suaviza las guías o baja el grosor; el volumen no basta para verlo.")
