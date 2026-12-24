"""Dibujo plano: contornos en z=0 que se combinan en 2D y luego se levantan, se giran o se barren.

Cada tramo del borde lleva su nombre desde que nace (`base.side[0]`). Al combinar dos dibujos, un tramo nuevo hereda el nombre
del tramo viejo que sigue por el mismo sitio; si hay duda, pierde el nombre y toma uno nuevo del paso que lo crea.
"""

from __future__ import annotations

import hashlib
import io
import math
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any

import numpy as np
from build123d import Compound, Edge, Face, Kind, Location, Plane, Shape, Vector, Wire
from build123d import offset as _offset
from nanocct.BRepAlgoAPI import BRepAlgoAPI_Common, BRepAlgoAPI_Cut, BRepAlgoAPI_Fuse
from nanocct.BRepCheck import BRepCheck_Analyzer
from nanocct.BRepFilletAPI import BRepFilletAPI_MakeFillet2d
from nanocct.NCollection import NCollection_List__TopoDS_Shape as ShapeList
from nanocct.ShapeUpgrade import ShapeUpgrade_UnifySameDomain

from ..retouch import solid
from .evaluate import Wrong

TOL = 1e-5
JOIN = 1e-4
SAMPLES = (0.2, 0.4, 0.6, 0.8)
MAX_EDGES = 2000
MODES = {"join": BRepAlgoAPI_Fuse, "minus": BRepAlgoAPI_Cut, "common": BRepAlgoAPI_Common}


@dataclass(frozen=True)
class Drawing:
    """Una región plana en z=0: sus caras, y cada tramo del borde con sus nombres."""

    faces: tuple[Any, ...]
    edges: tuple[tuple[Any, frozenset[str]], ...]

    @property
    def area(self) -> float:
        return float(sum(f.area for f in self.faces))

    @property
    def shape(self) -> Any:
        return self.faces[0] if len(self.faces) == 1 else Compound(children=list(self.faces))

    @property
    def signature(self) -> str:
        parts = [f"{self.area:.6f}"]
        for edge, labels in self.edges:
            points = " ".join(f"{x:.5f},{y:.5f}" for x, y in (_xy(edge, t) for t in (0, 0.25, 0.5, 0.75, 1)))
            parts.append(f"{edge.geom_type.name}:{edge.length:.5f}:{','.join(sorted(labels))}:{points}")
        return hashlib.sha1("|".join(parts).encode()).hexdigest()

    def __repr__(self) -> str:
        return f"Dibujo({self.signature[:10]})"


# --- Piezas de la geometría -------------------------------------------------------------------------


def _xy(edge: Any, t: float) -> tuple[float, float]:
    p = edge.position_at(t)
    return float(p.X), float(p.Y)


def _point(edge: Any, t: float) -> np.ndarray:
    return np.array(tuple(edge.position_at(t)), float)


def _far(a: Any, b: Any) -> float:
    return float(np.linalg.norm(np.asarray(a, float) - np.asarray(b, float)))


def _bbox(edge: Any) -> np.ndarray:
    box = edge.bounding_box()
    return np.array((box.min.X, box.min.Y, box.max.X, box.max.Y), float)


def _edge_key(edge: Any) -> tuple[Any, ...]:
    box = _bbox(edge)
    return (*(round(float(x), 4) for x in box), round(float(edge.length), 4), edge.geom_type.name, *(round(x, 3) for x in _xy(edge, 0.5)))


def _face_key(face: Any) -> tuple[Any, ...]:
    box = face.bounding_box()
    return (round(box.min.X, 4), round(box.min.Y, 4), round(box.max.X, 4), round(box.max.Y, 4), round(float(face.area), 4))


def _oriented(face: Any) -> Any:
    return face if face.normal_at().Z > 0 else -face


def _valid(face: Any) -> bool:
    try:
        return float(face.area) > 1e-6 and BRepCheck_Analyzer(face.wrapped).IsValid()
    except Exception:
        return False


def _normalize(shape: Any) -> tuple[Any, ...]:
    """Caras planas mirando a +Z, sin trozos coplanares sueltos."""
    try:
        job = ShapeUpgrade_UnifySameDomain(shape.wrapped, True, True, False)
        job.Build()
        merged = Shape.cast(job.Shape())
    except Exception:
        merged = shape
    faces = [_oriented(f) for f in merged.faces()]
    if any(f.geom_type.name != "PLANE" for f in faces):
        raise Wrong("ese contorno no da una figura plana.", "Revisa que no se cruce ni se salga del plano.")
    return tuple(sorted(faces, key=_face_key))


def _boundary(faces: Iterable[Any]) -> list[Any]:
    """Los tramos del borde de esas caras, cada uno una vez: los que dos caras comparten por dentro no son borde."""
    raw: list[Any] = []
    for face in faces:
        for wire in (face.outer_wire(), *face.inner_wires()):
            raw += list(wire.edges())
    groups: dict[tuple[Any, ...], list[Any]] = {}
    for edge in raw:
        spots = tuple(sorted(tuple(round(x, 4) for x in _xy(edge, t)) for t in (0, 0.5, 1)))
        groups.setdefault(spots, []).append(edge)
    return sorted((group[0] for group in groups.values() if len(group) == 1), key=_edge_key)


def _overlaps(a: Any, b: Any) -> bool:
    """¿Dos tramos comparten un trozo de curva? Con dos muestras dentro basta: tocarse en un punto no cuenta."""
    ba, bb = _bbox(a), _bbox(b)
    if ba[0] > bb[2] + TOL or bb[0] > ba[2] + TOL or ba[1] > bb[3] + TOL or bb[1] > ba[3] + TOL:
        return False
    for x, y in ((a, b), (b, a)):
        if sum(1 for t in SAMPLES if x.distance_to(Vector(*_point(y, t))) < TOL) >= 2:
            return True
    return False


def _carry(previous: Iterable[tuple[Any, frozenset[str]]], edges: Iterable[Any]) -> list[tuple[Any, frozenset[str]]]:
    old_edges = [(edge, _bbox(edge), labels) for edge, labels in previous]
    out = []
    for edge in edges:
        box = _bbox(edge)
        names: set[str] = set()
        for was, other, labels in old_edges:
            if box[0] > other[2] + TOL or other[0] > box[2] + TOL or box[1] > other[3] + TOL or other[1] > box[3] + TOL:
                continue
            if _overlaps(was, edge):
                names |= labels
        out.append((edge, frozenset(names)))
    return out


def _fresh(labeled: list[tuple[Any, frozenset[str]]], prefix: str) -> tuple[tuple[Any, frozenset[str]], ...]:
    """Un tramo sin nombre recibe uno nuevo del paso que lo crea: «paso.side[0]» si es recto y «paso.corner[0]» si es un arco."""
    out, counts = [], {"side": 0, "corner": 0}
    for edge, labels in labeled:
        if not labels:
            kind = "side" if edge.geom_type.name == "LINE" else "corner"
            labels = frozenset([f"{prefix}.{kind}[{counts[kind]}]"])
            counts[kind] += 1
        out.append((edge, labels))
    return tuple(out)


def _make(faces: Any, previous: Iterable[tuple[Any, frozenset[str]]] = (), prefix: str = "") -> Drawing:
    """Cuerpo nuevo con las caras ordenadas y el nombre de cada tramo llevado desde los de antes."""
    clean = tuple(sorted((_oriented(f) for f in faces), key=_face_key))
    if not clean or any(f.geom_type.name != "PLANE" for f in clean) or not all(_valid(f) for f in clean):
        raise Wrong("ese contorno no da una figura plana sana.", "Revisa que no se cruce ni se repita.")
    edges = _boundary(clean)
    if len(edges) > MAX_EDGES:
        raise Wrong(f"el dibujo pasa de {MAX_EDGES} tramos.")
    return Drawing(clean, _fresh(_carry(previous, edges), prefix))


def _labeled(pairs: Iterable[tuple[Any, str]], prefix: str) -> list[tuple[Any, frozenset[str]]]:
    """Pares (tramo, nombre corto) con el nombre ya del paso: «base.side[0]»."""
    return [(edge, frozenset([f"{prefix}.{name}"])) for edge, name in pairs]


# --- Formas planas -----------------------------------------------------------------------------------


def _crosses(a: np.ndarray, b: np.ndarray, c: np.ndarray, d: np.ndarray) -> bool:
    side = lambda p, q, x: (q[0] - p[0]) * (x[1] - p[1]) - (q[1] - p[1]) * (x[0] - p[0])  # noqa: E731
    return side(a, b, c) * side(a, b, d) < -1e-12 and side(c, d, a) * side(c, d, b) < -1e-12


def _vector(point: Any) -> Vector:
    return Vector(float(point[0]), float(point[1]), 0)


def _corners(points: list[tuple[float, ...]]) -> tuple[list[Any], list[Any]]:
    """Como en un contorno de `profile`: un tercer valor en un punto redondea esa esquina con un arco."""
    flat = np.array([q[:2] for q in points], float)
    if len(flat) >= 2 and np.allclose(flat[0], flat[-1]):
        flat, points = flat[:-1], points[:-1]
    count = len(flat)
    if count < 3:
        raise Wrong("un contorno necesita al menos tres puntos distintos.", "Recorre el borde y repite el primero solo al final.")
    if float(np.min(np.linalg.norm(flat - np.roll(flat, 1, axis=0), axis=1))) < 1e-6:
        raise Wrong("el contorno repite un punto.", "Quita el punto que sobra.")
    for i in range(count):
        for j in range(i + 2, count):
            if (i, j) != (0, count - 1) and _crosses(flat[i], flat[(i + 1) % count], flat[j], flat[(j + 1) % count]):
                raise Wrong("el contorno se cruza consigo mismo.", "Da los puntos en orden, recorriendo el borde.")
    starts, arcs = [], []
    for i in range(count):
        radius = float(points[i][2]) if len(points[i]) > 2 else 0.0
        if radius < 0:
            raise Wrong(f"el radio de la esquina {i + 1} no puede ser negativo.")
        a, b = flat[i - 1] - flat[i], flat[(i + 1) % count] - flat[i]
        la, lb = float(np.linalg.norm(a)), float(np.linalg.norm(b))
        a, b = a / la, b / lb
        half = math.acos(float(np.clip(a @ b, -1, 1))) / 2
        if radius <= 0 or half > math.pi / 2 - 1e-6:
            starts.append((flat[i], flat[i]))
            arcs.append(None)
            continue
        back = radius / math.tan(half)
        if back > la + 1e-9 or back > lb + 1e-9:
            raise Wrong(f"el radio {radius:g} mm no cabe en la esquina {i + 1} del contorno.", "Usa un radio menor que la mitad del lado más corto.")
        way = (a + b) / np.linalg.norm(a + b)
        starts.append((flat[i] + a * back, flat[i] + b * back))
        arcs.append(flat[i] + way * (radius / math.sin(half) - radius))
    return starts, arcs


def trace_edges(points: list[tuple[float, ...]], prefix: str) -> tuple[list[Any], list[tuple[Any, frozenset[str]]]]:
    """Un contorno recorrido de punto a punto; un tercer valor en un punto es el radio de su esquina."""
    if not 3 <= len(points) <= 400:
        raise Wrong("un contorno lleva de 3 a 400 puntos.")
    clean = list(points)
    if len(clean) >= 2 and np.allclose(np.array(clean[0][:2], float), np.array(clean[-1][:2], float)):
        clean = clean[:-1]
    starts, arcs = _corners(clean)
    count = len(clean)
    edges: list[Any] = []
    paired: list[tuple[Any, str]] = []
    for i in range(count):
        if arcs[i] is not None:
            edge = Edge.make_three_point_arc(_vector(starts[i][0]), _vector(arcs[i]), _vector(starts[i][1]))
            edges.append(edge)
            paired.append((edge, f"corner[{i}]"))
        a, b = starts[i][1], starts[(i + 1) % count][0]
        if float(np.linalg.norm(b - a)) > 1e-7:
            if float(np.dot(b - a, np.array(clean[(i + 1) % count][:2]) - np.array(clean[i][:2]))) < 0:
                raise Wrong(f"los radios de las esquinas {i + 1} y {(i + 1) % count + 1} no caben juntos.", "Usa radios menores.")
            edge = Edge.make_line(_vector(a), _vector(b))
            edges.append(edge)
            paired.append((edge, f"side[{i}]"))
    return edges, _labeled(paired, prefix)


def trace_drawing(points: list[tuple[float, ...]], prefix: str) -> Drawing:
    """Una figura plana a partir de su contorno de puntos."""
    edges, labeled = trace_edges(points, prefix)
    return _make([_face_from_loop(edges)], labeled, prefix)


def _loop_edges(edges: list[Any], tol: float = 1e-3) -> list[Any]:
    """Los tramos de un borde, encadenados y mirando hacia donde sigue el recorrido."""
    if not edges:
        raise Wrong("el contorno está vacío.", "Escribe al menos un trazado cerrado.")
    left, first = list(edges), edges[0]
    left.pop(0)
    loop, start, tail = [first], _point(first, 0), _point(first, 1)
    while left:
        best, pick = None, None
        for k, edge in enumerate(left):
            for flip, end in ((False, _point(edge, 0)), (True, _point(edge, 1))):
                gap = _far(end, tail)
                if gap <= tol and (best is None or gap < best):
                    best, pick = gap, (k, flip)
        if pick is None:
            break
        edge = left.pop(pick[0])
        edge = edge.reversed() if pick[1] else edge
        loop.append(edge)
        tail = _point(edge, 1)
    if left:
        raise Wrong("el contorno está abierto.", "Une el último punto con el primero.")
    if _far(tail, start) > max(tol * 10, 1e-3):
        a, b = (float(start[0]), float(start[1])), (float(tail[0]), float(tail[1]))
        raise Wrong(f"el contorno está abierto: empieza en [{a[0]:g}, {a[1]:g}] y acaba en [{b[0]:g}, {b[1]:g}].", "Cierra el trazado con Z o une el último punto con el primero.")
    return loop


def _face_from_loop(edges: list[Any], tol: float = 1e-3) -> Any:
    wire = Wire(_loop_edges(edges, tol))
    if not wire.is_closed:
        raise Wrong("el contorno está abierto.", "Une el último punto con el primero.")
    face = _oriented(Face(wire))
    if not _valid(face):
        raise Wrong("ese contorno se cruza consigo mismo o no cierra una figura.", "Da los puntos en orden, recorriendo el borde.")
    return face


def rect_drawing(width: float, height: float, radius: float, prefix: str) -> Drawing:
    if radius and 2 * radius > min(width, height) + 1e-9:
        raise Wrong(f"el radio {radius:g} mm no cabe: el lado menor mide {min(width, height):g} mm.")
    points = [(-width / 2, -height / 2, radius), (width / 2, -height / 2, radius), (width / 2, height / 2, radius), (-width / 2, height / 2, radius)]
    edges, labeled = trace_edges(points, prefix)
    return _make([_face_from_loop(edges)], labeled, prefix)


def circle_drawing(diameter: float, prefix: str) -> Drawing:
    edge = Wire.make_circle(diameter / 2).edges()[0]
    return _make([_face_from_loop([edge])], _labeled([(edge, "side[0]")], prefix), prefix)


def polygon_drawing(sides: int, across: float, prefix: str) -> Drawing:
    if not 3 <= sides <= 60:
        raise Wrong("un polígono lleva de 3 a 60 lados.")
    radius = across / 2 / math.cos(math.pi / sides)
    points = [(radius * math.cos(2 * math.pi * (k + 0.5) / sides), radius * math.sin(2 * math.pi * (k + 0.5) / sides)) for k in range(sides)]
    edges, labeled = trace_edges(points, prefix)
    return _make([_face_from_loop(edges)], labeled, prefix)


def capsule_drawing(length: float, width: float, prefix: str) -> Drawing:
    if length <= width + 1e-6:
        raise Wrong("`length` es el largo total y tiene que ser mayor que `width`.")
    radius, reach = width / 2, (length - width) / 2
    pairs = [
        (Edge.make_line(_vector((-reach, -radius)), _vector((reach, -radius))), "side[0]"),
        (Edge.make_three_point_arc(_vector((reach, -radius)), _vector((reach + radius, 0)), _vector((reach, radius))), "side[1]"),
        (Edge.make_line(_vector((reach, radius)), _vector((-reach, radius))), "side[2]"),
        (Edge.make_three_point_arc(_vector((-reach, radius)), _vector((-reach - radius, 0)), _vector((-reach, -radius))), "side[3]"),
    ]
    return _make([_face_from_loop([edge for edge, _ in pairs])], _labeled(pairs, prefix), prefix)


# --- Combinar ----------------------------------------------------------------------------------------


def _bool_area(mode: str, a: Any, b: Any, fuzzy: float) -> float | None:
    try:
        args, tools = ShapeList(), ShapeList()
        args.Append(a.wrapped)
        tools.Append(b.wrapped)
        job = MODES[mode]()
        job.SetArguments(args)
        job.SetTools(tools)
        if fuzzy:
            job.SetFuzzyValue(fuzzy)
        job.Build()
        return float(Shape.cast(job.Shape()).area) if job.IsDone() and not job.HasErrors() else None
    except Exception:
        return None


def combine_drawings(mode: str, a: Drawing, b: Drawing, prefix: str, step: str) -> Drawing:
    """Une, resta o deja lo común. Se calcula por dos caminos, como en la pieza: si las áreas no cuadran, se niega."""
    had, extra = a.area, b.area
    previous = list(a.edges) + list(b.edges)
    for fuzzy in (0.0, JOIN, 1e-3):
        try:
            args, tools = ShapeList(), ShapeList()
            args.Append(a.shape.wrapped)
            tools.Append(b.shape.wrapped)
            job = MODES[mode]()
            job.SetArguments(args)
            job.SetTools(tools)
            if fuzzy:
                job.SetFuzzyValue(fuzzy)
            job.Build()
            if not job.IsDone() or job.HasErrors():
                continue
            raw = Shape.cast(job.Shape())
            if not raw.faces():
                continue
        except Exception:
            continue
        common = _bool_area("common", a.shape, b.shape, fuzzy)
        if common is None:
            continue
        got = float(sum(f.area for f in raw.faces()))
        want = {"join": had + extra - common, "minus": had - common, "common": common}[mode]
        if abs(got - want) >= 1e-4 * (had + (0 if mode == "common" else extra)) + 1e-7:
            continue
        faces = _normalize(raw)
        if not faces or sum(float(f.area) for f in faces) < 1e-6:
            break
        edges = _boundary(faces)
        if len(edges) > MAX_EDGES:
            raise Wrong(f"el dibujo pasa de {MAX_EDGES} tramos.")
        return Drawing(faces, _fresh(_carry(previous, edges), prefix))
    if mode == "minus":
        raise Wrong(f"«{step}» deja el dibujo vacío.", "Revisa que lo que quitas no se lleve toda la figura.")
    if mode == "common":
        raise Wrong(f"«{step}» no deja nada: esos dos dibujos no se tocan.", "Revisa dónde está cada uno.")
    raise Wrong(f"«{step}» no se pudo hacer con un resultado fiable.", "Mueve un dibujo unas centésimas: suele pasar cuando solo se tocan por una línea.")


def _moved(drawing: Drawing, spot: Any) -> Drawing:
    faces = tuple(sorted((_oriented(f.moved(spot)) for f in drawing.faces), key=_face_key))
    edges = tuple(sorted(((e.moved(spot), labels) for e, labels in drawing.edges), key=lambda x: _edge_key(x[0])))
    return Drawing(faces, edges)


def centered(drawing: Drawing) -> Drawing:
    """El dibujo con el centro de su caja en el origen."""
    box = drawing.shape.bounding_box()
    return _moved(drawing, Location((-(box.min.X + box.max.X) / 2, -(box.min.Y + box.max.Y) / 2, 0)))


def place_drawing(drawing: Drawing, spots: tuple[tuple[float, float], ...], turn: float, prefix: str, step: str) -> Drawing:
    """Copia el dibujo en cada punto, girado `turn` sobre su origen. Con varias copias, cada una lleva su número."""
    if len(spots) == 1 and abs(spots[0][0]) < 1e-12 and abs(spots[0][1]) < 1e-12 and abs(turn) < 1e-12:
        return drawing
    out: Drawing | None = None
    for k, (x, y) in enumerate(spots, 1):
        corner = Location((0, 0, 0), (0, 0, 1), float(turn)) if abs(turn) > 1e-12 else Location((0, 0, 0))
        local = _moved(drawing, Location((float(x), float(y), 0)) * corner)
        if len(spots) > 1:
            head = f"{prefix}[{k}]."
            local = Drawing(local.faces, tuple((e, frozenset(head + (n[len(prefix) + 1:] if n.startswith(prefix + ".") else n) for n in labels)) for e, labels in local.edges))
        out = local if out is None else combine_drawings("join", out, local, prefix, step)
    return out  # type: ignore[return-value]


# --- Redondear esquinas y desplazar el borde --------------------------------------------------------


def _corner_kinds(face: Any, loop: list[Any]) -> list[tuple[np.ndarray, bool]]:
    """Cada esquina del borde con su punto y si es de fuera (el material queda dentro del ángulo)."""
    out = []
    for i in range(len(loop)):
        before, after = loop[i - 1], loop[i]
        p = _point(after, 0)[:2]
        into = np.array(tuple(before.tangent_at(1)), float)[:2]
        leave = np.array(tuple(after.tangent_at(0)), float)[:2]
        len_a, len_b = float(np.linalg.norm(into)), float(np.linalg.norm(leave))
        if len_a < 1e-9 or len_b < 1e-9:
            continue
        into, leave = into / len_a, leave / len_b
        away = -into
        angle = math.acos(float(np.clip(away @ leave, -1, 1)))
        if angle > math.pi - 1e-4:  # Sigue recto o es tangente: ahí no hay esquina
            continue
        bisector = away + leave
        size = float(np.linalg.norm(bisector))
        if size < 1e-6:
            continue
        step = min(0.05 * min(before.length, after.length), 0.1 * max(math.sin(angle / 2), 0.1))
        spot = p + bisector / size * step
        out.append((p, bool(face.is_inside(Vector(float(spot[0]), float(spot[1]), 0.0)))))
    return out


def _fillet(drawing: Drawing, radius: float, concave: bool, prefix: str, step: str) -> Drawing:
    """Redondea las esquinas de fuera (o las de dentro con `concave`) con arcos de radio `radius`."""
    faces: list[Any] = []
    made = 0
    for face in drawing.faces:
        loops = [(face.outer_wire(), True), *((w, False) for w in face.inner_wires())]
        done: list[tuple[list[Any], bool]] = []
        for wire, is_outer in loops:
            loop = _loop_edges(list(wire.edges()))
            picked = [p for p, outside in _corner_kinds(face, loop) if outside != concave]
            if not picked:
                done.append((loop, is_outer))
                continue
            single = _oriented(Face(Wire(loop)))
            job = BRepFilletAPI_MakeFillet2d(single.wrapped)
            vertices = list(single.vertices())
            for p in picked:
                vertex = min(vertices, key=lambda v: _far(tuple(v.center())[:2], p))
                job.AddFillet(vertex.wrapped, radius)
            try:
                job.Build()
                pieces = Shape.cast(job.Shape()).faces() if job.IsDone() else []
            except Exception:
                pieces = []
            if len(pieces) != 1 or not _valid(pieces[0]):
                raise Wrong(f"el radio {radius:g} mm no cabe en las esquinas de «{step}».")
            made += len(picked)
            done.append((_loop_edges(list(pieces[0].outer_wire().edges())), is_outer))
        outer = next(loop for loop, is_outer in done if is_outer)
        holes = [loop for loop, is_outer in done if not is_outer]
        try:
            new_face = _oriented(Face(Wire(outer), [Wire(h) for h in holes]) if holes else Face(Wire(outer)))
        except Exception:
            new_face = None
        if new_face is None or not _valid(new_face):
            raise Wrong(f"el radio {radius:g} mm no cabe en las esquinas de «{step}».")
        faces.append(new_face)
    if made == 0:
        raise Wrong(f"«{step}» no tiene esquinas {'de dentro' if concave else 'de fuera'} que redondear.", "Cambia `concave` o parte de otro dibujo.")
    shape = faces[0] if len(faces) == 1 else Compound(children=faces)
    now = _normalize(shape)
    area = sum(float(f.area) for f in now)
    if not now or not all(_valid(f) for f in now) or (area > drawing.area) != concave:
        raise Wrong(f"el radio {radius:g} mm no cabe en las esquinas de «{step}».")
    edges = _boundary(now)
    return Drawing(now, _fresh(_carry(drawing.edges, edges), prefix))


def fillet_drawing(drawing: Drawing, radius: float, concave: bool, prefix: str, step: str) -> Drawing:
    """Redondea las esquinas. Si no cabe, busca el mayor radio que sí y lo dice."""
    try:
        return _fillet(drawing, radius, concave, prefix, step)
    except Wrong as exc:
        if "no cabe" not in str(exc):
            raise
        low, high = 0.0, radius
        for _ in range(11):
            middle = (low + high) / 2
            try:
                _fillet(drawing, middle, concave, prefix, step)
                low = middle
            except Wrong:
                high = middle
        good = math.floor(low * 100) / 100
        raise Wrong(f"el radio {radius:g} mm no cabe en las esquinas de «{step}».", f"El mayor que cabe es de unos {good:g} mm." if good > 0 else "Ahí no cabe ningún redondeo: cambia el dibujo.") from None


def _line_pair(a: Any, b: Any) -> tuple[np.ndarray, np.ndarray, float, float] | None:
    """Si los dos tramos son rectas paralelas: punto y dirección de la primera, longitud y hueco."""
    if a.geom_type.name != "LINE" or b.geom_type.name != "LINE":
        return None
    pa, qa, pb, qb = _xy(a, 0), _xy(a, 1), _xy(b, 0), _xy(b, 1)
    ua, ub = np.array(qa) - np.array(pa), np.array(qb) - np.array(pb)
    la, lb = float(np.linalg.norm(ua)), float(np.linalg.norm(ub))
    if la < 1e-9 or lb < 1e-9:
        return None
    ua, ub = ua / la, ub / lb
    if abs(float(ua[0] * ub[1] - ua[1] * ub[0])) > 1e-6:
        return None
    rel = np.array(pb) - np.array(pa)
    return np.array(pa), ua, la, abs(float(rel[0] * ua[1] - rel[1] * ua[0]))


def _same_side(old_edge: Any, new_edge: Any, by: float) -> bool:
    """¿El tramo nuevo es el mismo lado desplazado `by` mm? Solo si encaja sin duda."""
    if old_edge.geom_type.name in ("CIRCLE", "ELLIPSE") and new_edge.geom_type.name in ("CIRCLE", "ELLIPSE"):
        try:
            oc, nc = old_edge.arc_center, new_edge.arc_center
            if _far(tuple(oc), tuple(nc)) > 1e-6:
                return False
            return abs(abs(float(old_edge.radius) - float(new_edge.radius)) - abs(by)) < 1e-4
        except Exception:
            return False
    pair = _line_pair(old_edge, new_edge)
    if pair is None:
        return False
    start, way, length, gap = pair
    if abs(gap - abs(by)) > 1e-4:
        return False
    mid = np.array(_xy(new_edge, 0.5))
    along = float((mid - start) @ way)
    return -1e-6 <= along <= length + 1e-6


def offset_drawing(drawing: Drawing, by: float, prefix: str, step: str) -> Drawing:
    """Aparta el borde `by` mm: positivo hacia fuera, negativo hacia dentro. Las esquinas de fuera toman arcos del radio."""
    if abs(by) < 1e-9:
        raise Wrong("el desplazamiento es cero.")
    try:
        out = _offset(drawing.shape, by, kind=Kind.ARC)
        faces = _normalize(Compound(children=list(out.faces())) if out.faces() else out)
    except Exception:
        raise Wrong(*_offset_gone(by, step)) from None
    area = sum(float(f.area) for f in faces)
    if not faces or area < 1e-6 or not all(_valid(f) for f in faces):
        raise Wrong(*_offset_gone(by, step))
    holes = sum(len(f.inner_wires()) for f in faces)
    bound = drawing.area + abs(by) * sum(float(e.length) for e, _ in drawing.edges) + math.pi * by * by * max(1 - holes, 0)
    if (by > 0 and not drawing.area < area <= bound + 1e-3) or (by < 0 and not 0 < area < drawing.area):
        raise Wrong(f"desplazar el borde {by:g} mm en «{step}» no da una figura fiable.", "Prueba con un desplazamiento menor.")
    edges = _boundary(faces)
    if len(edges) > MAX_EDGES:
        raise Wrong(f"el dibujo pasa de {MAX_EDGES} tramos.")
    carried: list[tuple[Any, frozenset[str]]] = []
    for edge in edges:
        matches = [names for old_edge, names in drawing.edges if _same_side(old_edge, edge, by)]
        same = bool(matches) and all(names == matches[0] for names in matches)
        carried.append((edge, matches[0] if same else frozenset()))
    return Drawing(faces, _fresh(carried, prefix))


def _offset_gone(by: float, step: str) -> tuple[str, str]:
    if by < 0:
        return f"desplazar el borde {by:g} mm en «{step}» se come el dibujo o lo parte por un sitio estrecho.", "Prueba con un desplazamiento menor, o desplaza cada parte por separado y únelas."
    return f"desplazar el borde {by:g} mm en «{step}» deja el dibujo inservible.", "Prueba con un desplazamiento menor."


# --- Contornos de fuera: SVG y DXF ------------------------------------------------------------------


def _loops_to_faces(loops: list[tuple[list[Any], list[tuple[Any, frozenset[str]]]]]) -> tuple[list[Any], list[tuple[Any, frozenset[str]]]]:
    """Bordes cerrados sueltos a figuras: el que está dentro de otro es su hueco."""
    if not loops:
        raise Wrong("el contorno está vacío.", "Escribe al menos un trazado cerrado.")
    built, pairs = [], []
    for edges, labeled in loops:
        face = _face_from_loop(edges)
        built.append((face, float(face.area), _loop_edges(edges)))
        pairs += labeled
    boxes = [f.bounding_box() for f, _, _ in built]
    for i in range(len(built)):
        for j in range(i + 1, len(built)):
            if boxes[i].min.X > boxes[j].max.X + 1e-3 or boxes[j].min.X > boxes[i].max.X + 1e-3 or boxes[i].min.Y > boxes[j].max.Y + 1e-3 or boxes[j].min.Y > boxes[i].max.Y + 1e-3:
                continue
            if _touching(built[i][2], built[j][2]):
                raise Wrong("los contornos se tocan o se cruzan.", "Sepáralos o combínalos en uno.")
    inside: list[list[int]] = [[] for _ in built]
    for i, (_, area, edges) in enumerate(built):
        spot = Vector(*map(float, _point(edges[0], 0.5)))
        for j, (other, size, _) in enumerate(built):
            if i != j and size > area + 1e-9 and other.is_inside(spot):
                inside[i].append(j)
    faces = []
    for i, (_, _, edges) in enumerate(built):
        if len(inside[i]) % 2:
            continue  # Va dentro de otro: es un hueco de ese
        holes = [j for j in range(len(built)) if inside[j] and min(inside[j], key=lambda k: built[k][1]) == i]
        face = _oriented(Face(Wire(edges), [Wire(built[j][2]) for j in holes]) if holes else Face(Wire(edges)))
        if not _valid(face):
            raise Wrong("ese contorno se cruza consigo mismo.", "Da los puntos en orden, recorriendo el borde.")
        faces.append(face)
    if not faces:
        raise Wrong("el contorno está vacío.", "Escribe al menos un trazado cerrado.")
    return faces, pairs


def _touching(a: list[Any], b: list[Any]) -> bool:
    """Si dos bordes se tocan o se cruzan: algo de uno cae sobre el otro."""
    for ea in a:
        box_a = _bbox(ea)
        for eb in b:
            box_b = _bbox(eb)
            if box_a[0] > box_b[2] + 1e-3 or box_b[0] > box_a[2] + 1e-3 or box_a[1] > box_b[3] + 1e-3 or box_b[1] > box_a[3] + 1e-3:
                continue
            if float(ea.distance_to(eb)) < 1e-4:
                return True
    return False


def _svg_traces(text: str) -> list[str]:
    """El texto de un trazado o de un SVG entero: cada figura y cada path, ya con sus giros aplicados."""
    if "<" not in text:
        return [text]
    import svgelements

    try:
        document = svgelements.SVG.parse(io.StringIO(text), ppi=25.4)  # Así «20mm» son 20 y una medida sin unidad es 1 mm
    except Exception:
        raise Wrong("ese texto SVG no se entiende como trazado.", "Usa el atributo d de un path, o un SVG con paths, rectángulos, círculos y polígonos.") from None
    traces = []
    for element in document.elements():
        if isinstance(element, svgelements.Text):
            raise Wrong("ese SVG lleva letras escritas como texto.", "Conviértelas en trazados en el programa de dibujo, o usa la forma text.")
        drawing = getattr(element, "d", None)
        if callable(drawing):
            try:
                traces.append(drawing())
            except Exception:
                raise Wrong("ese texto SVG tiene una figura que no se puede leer.", "Convierte esa figura en un path.") from None
    return traces


def svg_drawing(text: str, prefix: str) -> Drawing:
    """El trazado `d` de un SVG, o un SVG entero: rectas, arcos y curvas; cada subtrazado cerrado es un contorno.
    En un SVG la y crece hacia abajo: se voltea para que se vea igual que en pantalla, sin espejo."""
    from ocpsvg.svg import continuous_edges_from_svg_path

    if not text.strip():
        raise Wrong("el texto SVG está vacío.", "Pega el atributo d de un trazado, como «M 0 0 L 20 0 L 20 10 Z».")
    traces = _svg_traces(text)
    if not traces:
        raise Wrong("ese texto SVG no tiene ningún trazado.", "Usa el atributo d de un path, o un SVG con figuras cerradas.")
    paths: list[Any] = []
    for trace in traces:
        try:
            paths += list(continuous_edges_from_svg_path(trace))
        except Exception:
            raise Wrong("ese texto SVG no se entiende como trazado.", "Usa el atributo d de un path: M, L, H, V, C, Q, A y Z.") from None
    loops: list[tuple[list[Any], list[tuple[Any, frozenset[str]]]]] = []
    count = 0
    for raw, closed in paths:
        edges = [Shape.cast(x) for x in raw]
        if not all(isinstance(edge, Edge) for edge in edges):
            raise Wrong("ese texto SVG tiene un tramo que no se entiende.", "Usa solo paths con rectas, arcos y curvas.")
        edges = [edge.mirror(Plane.XZ) for edge in edges]
        if not edges:
            continue
        loop = _loop_edges(edges)
        if not closed and _far(_point(loop[0], 0), _point(loop[-1], 1)) > 1e-4:
            a, b = _xy(loop[0], 0), _xy(loop[-1], 1)
            raise Wrong(f"el contorno está abierto: empieza en [{a[0]:g}, {a[1]:g}] y acaba en [{b[0]:g}, {b[1]:g}].", "Cierra el trazado con Z o une el último punto con el primero.")
        labeled = [(edge, frozenset([f"{prefix}.side[{count + k}]"])) for k, edge in enumerate(loop)]
        count += len(loop)
        loops.append((loop, labeled))
    if not loops:
        raise Wrong("ese texto SVG no tiene ningún trazado.", "Usa el atributo d de un path, como «M 0 0 L 20 0 L 20 10 Z».")
    faces, labeled = _loops_to_faces(loops)
    return _make(faces, labeled, prefix)


def _dxf_edges(entity: Any) -> list[Any]:
    kind = entity.dxftype()
    out: list[Any] = []
    if kind == "LINE":
        a, b = entity.dxf.start, entity.dxf.end
        out.append(Edge.make_line((a.x, a.y, 0), (b.x, b.y, 0)))
    elif kind == "CIRCLE":
        c = entity.dxf.center
        out.append(Edge.make_circle(float(entity.dxf.radius), Plane((c.x, c.y, 0))))
    elif kind == "ARC":
        c = entity.dxf.center
        edge = Edge.make_circle(float(entity.dxf.radius), Plane((c.x, c.y, 0)), float(entity.dxf.start_angle), float(entity.dxf.end_angle))
        a, b = entity.start_point, entity.end_point
        if _far(np.array(tuple(edge.position_at(0))[:2] + (0.0,)), np.array((a.x, a.y, 0.0))) > 1e-3:
            edge = edge.reversed()
        out.append(edge)
    elif kind in ("LWPOLYLINE", "POLYLINE"):
        for piece in entity.virtual_entities():
            if piece.dxftype() not in ("LINE", "ARC"):
                raise Wrong(f"esa polilínea del DXF lleva un tramo que no se lee: {piece.dxftype()}.", "Convierte ese tramo en rectas y arcos.")
            out += _dxf_edges(piece)
    elif kind == "ELLIPSE":
        out.append(_dxf_ellipse(entity))
    elif kind == "SPLINE":
        out += _dxf_spline(entity)
    return out


def _dxf_ellipse(entity: Any) -> Any:
    c, major = entity.dxf.center, entity.dxf.major_axis
    x_radius = float(major.magnitude)
    y_radius = x_radius * float(entity.dxf.ratio)
    angle = math.degrees(math.atan2(major.y, major.x))
    plane = Plane(origin=(c.x, c.y, 0), x_dir=(math.cos(math.radians(angle)), math.sin(math.radians(angle)), 0), z_dir=(0, 0, 1))
    start = math.degrees(float(getattr(entity.dxf, "start_param", 0.0)))
    end = math.degrees(float(getattr(entity.dxf, "end_param", 2 * math.pi)))
    if abs(end - start) < 1e-9:
        end = start + 360.0
    edge = Edge.make_ellipse(x_radius, y_radius, plane, start, end)
    a = entity.start_point
    if _far(np.array(tuple(edge.position_at(0))[:2] + (0.0,)), np.array((a.x, a.y, 0.0))) > 1e-3:
        edge = edge.reversed()
    return edge


def _dxf_spline(entity: Any) -> list[Any]:
    points = [tuple(p)[:2] for p in entity.flattening(0.02)]
    return [Edge.make_line((a[0], a[1], 0), (b[0], b[1], 0)) for a, b in zip(points, points[1:], strict=False) if math.hypot(b[0] - a[0], b[1] - a[1]) > 1e-9]


def _dxf_loops(closed: list[list[Any]], open_edges: list[Any]) -> list[list[Any]]:
    """Encadena rectas y arcos por sus extremos. Un extremo suelto es un contorno abierto."""
    loops, pool = list(closed), []
    for edge in open_edges:
        if _far(_point(edge, 0), _point(edge, 1)) <= 1e-6:
            loops.append([edge])
        else:
            pool.append(edge)
    cell = 1e-3
    spots = {(i, end): _point(pool[i], end) for i in range(len(pool)) for end in (0, 1)}
    grid: dict[tuple[int, int], list[tuple[int, int]]] = {}
    for key, p in spots.items():
        grid.setdefault((int(round(float(p[0]) / cell)), int(round(float(p[1]) / cell))), []).append(key)
    near: dict[tuple[int, int], tuple[int, int]] = {}
    for (i, end), p in spots.items():
        key = (int(round(float(p[0]) / cell)), int(round(float(p[1]) / cell)))
        hits = []
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for other in grid.get((key[0] + dx, key[1] + dy), []):
                    if other[0] != i and _far(p, spots[other]) < cell:
                        hits.append(other)
        if len(hits) > 1:
            raise Wrong("los contornos del DXF se tocan o se cruzan en un punto.", "Sepáralos o úsalos de uno en uno.")
        if not hits:
            raise Wrong(f"el contorno del DXF está abierto: acaba en [{float(p[0]):g}, {float(p[1]):g}].", "Cierra el contorno con una línea o un arco.")
        near[(i, end)] = hits[0]
    used = [False] * len(pool)
    for start in range(len(pool)):
        if used[start]:
            continue
        chain, here = [pool[start]], (start, 1)
        while True:
            used[here[0]] = True
            j, oe = near[here]
            if j == start and oe == 0:
                break
            edge = pool[j] if oe == 0 else pool[j].reversed()
            chain.append(edge)
            here = (j, 1 - oe)
        loops.append(chain)
    return loops


def dxf_drawing(text: str, prefix: str, note: Any = None) -> Drawing:
    """Las curvas de un DXF: LINE, ARC, CIRCLE, LWPOLYLINE, POLYLINE, ELLIPSE y SPLINE; han de cerrar contornos."""
    import ezdxf

    if not text.strip():
        raise Wrong("el texto DXF está vacío.", "Pega el contenido de un archivo DXF.")
    try:
        doc = ezdxf.read(io.StringIO(text))
    except Exception:
        raise Wrong("ese texto DXF no se puede leer.", "Pega un DXF de texto (ASCII), no binario.") from None
    closed: list[list[Any]] = []
    open_edges: list[Any] = []
    splines = 0
    unit = ezdxf.units.conversion_factor(doc.units, ezdxf.units.MM) if doc.units else 1.0  # Sin unidad escrita: mm
    if unit != 1 and note is not None:
        note(f"El DXF dice que su unidad son {unit:g} mm: sus medidas se han pasado a mm.")
    for entity in doc.modelspace():
        kind = entity.dxftype()
        if kind in ("TEXT", "MTEXT", "ATTRIB", "ATTDEF", "DIMENSION", "LEADER", "POINT", "VIEWPORT", "IMAGE", "WIPEOUT"):
            continue
        if kind not in ("LINE", "CIRCLE", "ARC", "LWPOLYLINE", "POLYLINE", "ELLIPSE", "SPLINE"):
            raise Wrong(f"ese DXF lleva entidades que no se leen: {kind}.", "Deja solo LINE, ARC, CIRCLE, LWPOLYLINE, POLYLINE, ELLIPSE o SPLINE.")
        splines += kind == "SPLINE"
        if unit != 1:
            entity.transform(ezdxf.math.Matrix44.scale(unit))
        for edge in _dxf_edges(entity):
            if _far(_point(edge, 0), _point(edge, 1)) <= 1e-6:
                closed.append([edge])
            else:
                open_edges.append(edge)
    if splines and note is not None:
        note(f"El DXF traía {splines} spline{'s' if splines > 1 else ''}: se {'han' if splines > 1 else 'ha'} aproximado a 0,02 mm.")
    if not closed and not open_edges:
        raise Wrong("ese DXF no tiene curvas: LINE, ARC, CIRCLE, LWPOLYLINE, ELLIPSE o SPLINE.", "Comprueba que el dibujo esté en el espacio modelo.")
    loops = _dxf_loops(closed, open_edges)
    pairs, count = [], 0
    for chain in loops:
        loop = _loop_edges(chain)
        labeled = [(edge, frozenset([f"{prefix}.side[{count + k}]"])) for k, edge in enumerate(loop)]
        count += len(loop)
        pairs.append((loop, labeled))
    faces, labeled = _loops_to_faces(pairs)
    return _make(faces, labeled, prefix)


def extrude_of(drawing: Drawing, high: float, direction: int) -> Any:
    """Levanta el dibujo `high` mm hacia +z (direction 1) o −z (direction −1)."""
    from build123d import Solid

    parts = []
    for face in drawing.faces:
        try:
            parts.append(Solid.extrude(face, Vector(0, 0, direction * high)))
        except Exception:
            raise Wrong("ese dibujo no se puede levantar.", "Revisa que sus contornos no se crucen.") from None
    out = parts[0] if len(parts) == 1 else Compound(children=parts)
    if not solid._ok(out):
        raise Wrong("ese dibujo no da un sólido sano.", "Revisa las medidas y el orden de los puntos.")
    return out


__all__ = [
    "Drawing", "capsule_drawing", "centered", "circle_drawing", "combine_drawings", "dxf_drawing", "extrude_of", "fillet_drawing",
    "offset_drawing", "place_drawing", "polygon_drawing", "rect_drawing", "svg_drawing", "trace_drawing",
]
