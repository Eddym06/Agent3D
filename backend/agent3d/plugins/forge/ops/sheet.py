"""Chapa: base plana de grosor constante, pestañas dobladas, alivio en las esquinas y desplegado."""

from __future__ import annotations

import math
from dataclasses import dataclass, replace
from typing import Any

import numpy as np
from build123d import Box, Edge, Face, Plane, Pos, Solid, Vector, Wire
from nanocct.BRepAlgoAPI import BRepAlgoAPI_Common

from ...retouch import solid
from .. import drawing as dr
from ..body import Body, center
from ..engine import Drawn, Engine
from ..evaluate import Wrong
from ..registry import PLACE, Field, op

DEFAULT_K = 0.4
MIN_FLANGE_THICKNESSES = 2.0  # La pestaña recta necesita radio + 2 grosores para que la plegadora la sujete
RELIEF_MARGIN = 1.0


def _mm(v: float) -> str:
    return f"{v:.6g}".replace(".", ",")


@dataclass(frozen=True)
class Fold:
    """Un pliegue de la chapa: canto, tramo que ocupa, ángulo, largo recto y radio interior."""

    step: str
    side: int
    start: float  # Desde la esquina donde empieza ese canto, en sus ejes de la base
    end: float
    angle: float
    length: float
    radius: float
    down: bool = False


@dataclass(frozen=True)
class Relief:
    """Un alivio redondo en una esquina de la chapa plana."""

    step: str
    corner: int
    diameter: float


@dataclass(frozen=True)
class Sheet:
    """Lo que sabe de una chapa: su base plana, sus pliegues y sus alivios, en los ejes de la base."""

    width: float
    depth: float
    thickness: float
    k: float
    matrix: tuple[tuple[float, float, float, float], ...]  # Base local a ejes de la pieza
    bends: tuple[Fold, ...] = ()
    reliefs: tuple[Relief, ...] = ()
    step: str = ""  # El paso que creó la base

    def moved(self, m: np.ndarray) -> Sheet:
        """La chapa entera, movida o girada como la pieza."""
        turn = m @ np.array(self.matrix, float)
        return replace(self, matrix=tuple(tuple(float(v) for v in row) for row in turn))


def _axes(sheet: Sheet) -> np.ndarray:
    return np.array(sheet.matrix, float)


def _sides(sheet: Sheet) -> list[tuple[np.ndarray, np.ndarray, np.ndarray, float]]:
    """Por canto: esquina de salida, dirección a lo largo, dirección hacia fuera y largo, en ejes de la base."""
    w, d = sheet.width, sheet.depth
    corners = [np.array((-w / 2, -d / 2, 0.0)), np.array((w / 2, -d / 2, 0.0)), np.array((w / 2, d / 2, 0.0)), np.array((-w / 2, d / 2, 0.0))]
    ways = [np.array((1.0, 0, 0)), np.array((0, 1.0, 0)), np.array((-1.0, 0, 0)), np.array((0, -1.0, 0))]
    outs = [np.array((0, -1.0, 0)), np.array((1.0, 0, 0)), np.array((0, 1.0, 0)), np.array((-1.0, 0, 0))]
    long = [w, d, w, d]
    return [(corners[i], ways[i], outs[i], long[i]) for i in range(4)]


def _relief_radius(sheet: Sheet, corner: int) -> float:
    return next((r.diameter / 2 for r in sheet.reliefs if r.corner == corner), 0.0)


def _flat_point(sheet: Sheet, side: int, along: float, out: float) -> np.ndarray:
    c, u, n, _ = _sides(sheet)[side]
    return c + u * along + n * out


def _local(sheet: Sheet, point: Any) -> np.ndarray:
    m = np.linalg.inv(_axes(sheet))
    return (m @ [*map(float, point), 1.0])[:3]


def _world(sheet: Sheet, point: Any) -> np.ndarray:
    m = _axes(sheet)
    return (m @ [*map(float, point), 1.0])[:3]


def _world_dir(sheet: Sheet, direction: Any) -> np.ndarray:
    return solid._u(_axes(sheet)[:3, :3] @ np.asarray(direction, float))


def _side_of(e: Engine, sheet: Sheet, ref: Any) -> tuple[int, Any]:
    """Qué canto de la base es esa cara plana, y la cara."""
    names = {n for r in e.roots(ref) for n in r.names}
    side = next((i for i in range(4) if f"{sheet.step}|side[{i}]" in names), None)
    if side is None:
        raise Wrong("esa cara no es un canto de la chapa base.", "Usa una cara side[0]…side[3] de la chapa base.")
    if any(f.side == side for f in sheet.bends):
        raise Wrong("ese canto ya lleva una pestaña.", "Una pestaña por canto; elige otro canto.")
    got = e.faces(ref)
    if len(got) != 1:
        raise Wrong(f"ese canto son {len(got)} caras y aquí va una.", "Elige una cara con su número, como side[0].")
    face = got[0]
    if face.geom_type.name != "PLANE":
        raise Wrong("la pestaña se dobla en un canto plano de la chapa base.", "Elige una cara side[0]…side[3] de la chapa.")
    middle = _local(sheet, tuple(face.center()))
    normal = np.linalg.inv(_axes(sheet))[:3, :3] @ np.array(tuple(face.normal_at()), float)
    normal = solid._u(normal)
    corner, _, out, _ = _sides(sheet)[side]
    if abs(normal[2]) > 0.05 or float(normal @ out) < 0.999 or abs(float((middle - corner) @ out)) > 1e-3:
        raise Wrong("la pestaña se dobla en una cara lateral de la chapa base.", "Elige una cara side[0]…side[3], no la de arriba o abajo.")
    return side, face


def _extent(sheet: Sheet, side: int) -> tuple[float, float]:
    _, _, _, long = _sides(sheet)[side]
    low, high = _relief_radius(sheet, side), long - _relief_radius(sheet, (side + 1) % 4)
    if high - low < 1e-6:
        raise Wrong("ese canto no tiene un tramo recto donde doblar.", "Corta un alivio menor o elige otro canto.")
    return low, high


def _common_volume(a: Any, b: Any) -> float:
    try:
        got = solid._bool(BRepAlgoAPI_Common, a.shape, b.shape)
    except Exception:
        return 0.0
    if got is None or not got.solids():
        return 0.0
    return float(sum(float(s.volume) for s in got.solids()))


def _bend_names(sheet: Sheet, side: int, down: bool, theta: float, radius: float, start: float, end: float):
    """Nombra las caras de una pestaña: los dos pliegues, las dos caras grandes, el extremo y los cantos."""
    _, u_l, n_l, _ = _sides(sheet)[side]
    u = _world_dir(sheet, u_l)
    n = _world_dir(sheet, n_l)
    top = _world_dir(sheet, (0, 0, 1))
    w = -top if down else top
    p_start = _world(sheet, _sides(sheet)[side][0] + u_l * start)
    inner_origin = p_start + (top * sheet.thickness if not down else 0.0)
    centre = inner_origin + radius * w
    angle = math.radians(theta)
    tangent = math.cos(angle) * n + math.sin(angle) * w
    across = -math.cos(angle) * w + math.sin(angle) * n

    def label(face: Any) -> tuple[str, ...]:
        if face.geom_type.name in ("CYLINDER", "CIRCLE"):
            v = np.array(tuple(center(face)), float) - centre
            apart = float(np.linalg.norm(v - u * float(v @ u)))
            return ("bend", "bend_in") if abs(apart - radius) < abs(apart - (radius + sheet.thickness)) else ("bend", "bend_out")
        normal = solid._u(np.array(tuple(face.normal_at()), float))
        if abs(float(normal @ u)) > 0.99:
            along = float((np.array(tuple(center(face)), float) - p_start) @ u)
            return ("sides", "side[0]") if along < (end - start) / 2 else ("sides", "side[1]")
        if abs(float(normal @ tangent)) > 0.99:
            return ("end",)
        if abs(float(normal @ n)) > 0.99 and abs(float((np.array(tuple(center(face)), float) - p_start) @ n)) < 1e-3:
            return ("start",)
        if abs(float(normal @ across)) > 0.99:
            return ("inner",) if float(normal @ across) < 0 else ("outer",)
        return ("new",)

    return label


def _make_bend(sheet: Sheet, side: int, start: float, end: float, angle: float, length: float, radius: float, down: bool) -> Any:
    """Sólido de la pestaña: el arco del pliegue y el tramo recto, con el grosor de la chapa."""
    corner, u_l, out_l, _ = _sides(sheet)[side]
    top = _world_dir(sheet, (0, 0, 1))
    w = -top if down else top
    u = _world_dir(sheet, u_l)
    out = _world_dir(sheet, out_l)
    origin = _world(sheet, corner + u_l * start)
    inner = origin + (top * sheet.thickness if not down else 0.0)
    theta = math.radians(angle)
    centre = inner + radius * w

    def at(r: float, phi: float) -> np.ndarray:
        return centre + r * (math.sin(phi) * out - math.cos(phi) * w)

    def v(point: np.ndarray) -> Vector:
        return Vector(*map(float, point))

    i0, i1, im = at(radius, 0.0), at(radius, theta), at(radius, theta / 2)
    o0, o1, om = at(radius + sheet.thickness, 0.0), at(radius + sheet.thickness, theta), at(radius + sheet.thickness, theta / 2)
    tangent = math.cos(theta) * out + math.sin(theta) * w
    i_end, o_end = i1 + length * tangent, o1 + length * tangent
    edges = [Edge.make_three_point_arc(v(i0), v(im), v(i1)), Edge.make_line(v(i1), v(i_end)), Edge.make_line(v(i_end), v(o_end)),
             Edge.make_line(v(o_end), v(o1)), Edge.make_three_point_arc(v(o1), v(om), v(o0)), Edge.make_line(v(o0), v(i0))]
    try:
        face = Face(Wire(edges))
        tool = Solid.extrude(face, Vector(*map(float, u * (end - start))))
    except Exception as exc:
        raise Wrong("ese pliegue no da un sólido sano.", "Revisa el ángulo, el radio y el largo de la pestaña.") from exc
    if not solid._ok(tool):
        raise Wrong("ese pliegue no da un sólido sano.", "Revisa el ángulo, el radio y el largo de la pestaña.")
    return tool


def _at_side(corner: int, side: int) -> bool:
    """¿Ese alivio recorta ese canto? La esquina i junta los cantos i−1 e i."""
    return side in (corner, (corner - 1) % 4)


# --- Operaciones ------------------------------------------------------------------------------------


@op("sheet", "Chapa plana de grosor constante", [
    Field("size", "sizes2", "[ancho, fondo] de la base", True, bare=True),
    Field("thickness", "size", "Grosor constante de la chapa", True),
    Field("k", "number", "Factor K para el desplegado (0 a 1)", default=DEFAULT_K),
    *PLACE,
], "base = sheet [60, 40] mm thickness 2 mm at [0, 0, 0]",
    {"start": "la base, por abajo", "end": "la de arriba", "sides": "los cuatro cantos", "side[0]": "delante, derecha, detrás e izquierda, de 0 a 3"})
def sheet(e: Engine, step: str, a: Any) -> str:
    if e.body.shape is not None:
        if e.body.sheet is not None:
            raise Wrong(f"ya hay una chapa de {_mm(e.body.sheet.thickness)} mm: una pieza tiene un solo grosor.", "Haz las pestañas con «bend», no con otra «sheet».")
        raise Wrong("«sheet» empieza la pieza: ya hay algo.", "Una chapa se hace sola, desde su base plana.")
    if not 0 <= a.k <= 1:
        raise Wrong(f"el factor K vale {_mm(a.k)} y tiene que estar entre 0 y 1.", "Usa un valor como 0.3 o 0.5.")
    width, depth = a.size
    thickness = a.thickness
    where, on_face = e.seat(a)
    if len(where) != 1 or on_face:
        raise Wrong("la base de una chapa va en un solo sitio y sin apoyarse en otra cara.", "Ponla con at [x, y, z].")
    m = where[0]
    shape = Pos(0, 0, thickness / 2) * Box(width, depth, thickness)
    corners = ((-width / 2, -depth / 2), (width / 2, -depth / 2), (width / 2, depth / 2), (-width / 2, depth / 2))
    body = e.named(step, Drawn(shape, segments=corners), thickness, m)
    info = Sheet(width, depth, thickness, float(a.k), tuple(tuple(float(v) for v in row) for row in m), step=step)
    e.body = Body(body.shape, body.roots, info)
    return f"Chapa de {_mm(width)} × {_mm(depth)} × {_mm(thickness)} mm"


@op("bend", "Dobla una pestaña en un canto", [
    Field("face", "face", "Canto de la chapa donde se dobla", True, bare=True),
    Field("angle", "angle", "Ángulo del pliegue (0 a 180°)", True),
    Field("length", "size", "Largo recto de la pestaña desde el pliegue", True),
    Field("radius", "size", "Radio interior del pliegue", True),
    Field("width", "size", "Ancho de la pestaña a lo largo del canto; sin él, todo el canto"),
    Field("shift", "length", "Desplaza la pestaña a lo largo del canto, de frente a la cara", default=0.0),
    Field("down", "flag", "Dobla hacia abajo en vez de hacia arriba"),
], "b = sheet [60, 40] mm thickness 2 mm at [0, 0, 0]\np = bend b.side[0] angle 90 deg length 12 mm radius 2 mm")
def bend(e: Engine, step: str, a: Any) -> str:
    sheet = e.body.sheet
    if sheet is None:
        raise Wrong("«bend» necesita una chapa hecha con «sheet».", "Empieza por base = sheet [ancho, fondo] thickness grosor at [0, 0, 0].")
    e.need("bend")
    if not 0 < a.angle <= 180:
        raise Wrong(f"el ángulo del pliegue vale {_mm(a.angle)}° y tiene que estar entre 0 y 180°.")
    need = a.radius + MIN_FLANGE_THICKNESSES * sheet.thickness
    if a.length + 1e-9 < need:
        raise Wrong(f"la pestaña mide {_mm(a.length)} mm y con radio {_mm(a.radius)} y grosor {_mm(sheet.thickness)} necesita al menos {_mm(need)} mm.",
                    "Alarga la pestaña o baja el radio interior.")
    side, _face = _side_of(e, sheet, a.face)
    low, high = _extent(sheet, side)
    middle = (low + high) / 2
    width = (high - low) if a.width is None else a.width
    if width > high - low + 1e-6:
        raise Wrong(f"la pestaña mide {_mm(width)} mm de ancho y el canto solo tiene {_mm(high - low)} mm.",
                    f"Baja `width` a {_mm(high - low)} mm o menos, o corta un alivio en las esquinas.")
    start, end = middle + a.shift - width / 2, middle + a.shift + width / 2
    if start < low - 1e-6 or end > high + 1e-6:
        room = max(0.0, (high - low - width) / 2)
        raise Wrong(f"la pestaña se sale del canto: admite un desplazamiento de ±{_mm(room)} mm.",
                    "Baja `shift`, reduce `width` o elige otro canto.")
    tool_shape = _make_bend(sheet, side, start, end, a.angle, a.length, a.radius, bool(a.down))
    label = _bend_names(sheet, side, bool(a.down), a.angle, a.radius, start, end)
    tool = e.named(step, Drawn(tool_shape, names=label), 0.0, np.eye(4))
    overlap = _common_volume(e.body, tool)
    if overlap > 1e-5:
        raise Wrong(f"esa pestaña choca con la pieza: se solapan {_mm(overlap)} mm³.",
                    "Cambia el ángulo, el largo o el ancho; o corta un alivio en las esquinas antes de doblar.")
    e.apply(step, "add", tool)
    fold = Fold(step, side, start, end, float(a.angle), float(a.length), float(a.radius), bool(a.down))
    e.body = Body(e.body.shape, e.body.roots, replace(sheet, bends=(*sheet.bends, fold)))
    return f"Pestaña de {_mm(a.length)} mm, {_mm(a.angle)}° y radio {_mm(a.radius)} mm"


@op("relief", "Alivio redondo en una esquina, antes de doblar", [
    Field("corner", "edges", "Las dos caras que se juntan en la esquina: chapa.side[0] & chapa.side[1]", True, bare=True),
    Field("d", "size", "Diámetro del alivio redondo", True, bare=True),
], "b = sheet [60, 40] mm thickness 2 mm at [0, 0, 0]\nr = relief b.side[0] & b.side[1] d 4 mm",
    {"relief": "la cara del alivio"})
def relief(e: Engine, step: str, a: Any) -> str:
    sheet = e.body.sheet
    if sheet is None:
        raise Wrong("«relief» necesita una chapa hecha con «sheet».", "Empieza por base = sheet [ancho, fondo] thickness grosor at [0, 0, 0].")
    e.need("relief")
    if sheet.bends:
        raise Wrong("el alivio se corta en la chapa plana, antes de doblar.", "Pon `relief` antes de los `bend`.")
    edges = e.edges(a.corner)
    if len(edges) != 1:
        raise Wrong(f"esa esquina da {len(edges)} aristas y aquí va una.", "Nombra las dos caras que se juntan: chapa.side[0] & chapa.side[1].")
    edge = edges[0]
    p0, p1 = _local(sheet, tuple(edge.position_at(0))), _local(sheet, tuple(edge.position_at(1)))
    mid = (p0 + p1) / 2
    if abs(p0[0] - p1[0]) > 1e-3 or abs(p0[1] - p1[1]) > 1e-3 or abs(abs(p1[2] - p0[2]) - sheet.thickness) > 1e-3:
        raise Wrong("el alivio va en una esquina vertical de la chapa plana.", "Elige la arista donde se juntan dos cantos, como base.side[0] & base.side[1].")
    corners = [np.array((-sheet.width / 2, -sheet.depth / 2)), np.array((sheet.width / 2, -sheet.depth / 2)),
               np.array((sheet.width / 2, sheet.depth / 2)), np.array((-sheet.width / 2, sheet.depth / 2))]
    gaps = [float(np.linalg.norm(mid[:2] - c)) for c in corners]
    corner = int(np.argmin(gaps))
    if gaps[corner] > 1e-3:
        raise Wrong("esa arista no es una esquina de la chapa base.", "Usa dos cantos seguidos: base.side[0] & base.side[1].")
    if any(r.corner == corner for r in sheet.reliefs):
        raise Wrong("esa esquina ya tiene alivio.", "Quita el anterior o usa otra esquina.")
    radius = a.d / 2
    sides = _sides(sheet)
    for side in (corner, (corner - 1) % 4):
        used = sum(r.diameter / 2 for r in sheet.reliefs if _at_side(r.corner, side))
        remain = sides[side][3] - used - radius
        if remain <= 1e-6:
            raise Wrong(f"el alivio de Ø{_mm(a.d)} mm no cabe en esa esquina: ese canto mide {_mm(sides[side][3])} mm.", "Usa un alivio menor o una chapa más grande.")
    top = _world_dir(sheet, (0, 0, 1))
    corner_w = _world(sheet, (*corners[corner], 0.0))
    plane = Plane(origin=tuple(corner_w - top * RELIEF_MARGIN), z_dir=tuple(top))
    tool_shape = Solid.make_cylinder(radius, sheet.thickness + 2 * RELIEF_MARGIN, plane)
    if not solid._ok(tool_shape):
        raise Wrong("ese alivio no da un sólido sano.", "Prueba con un diámetro menor.")
    tool = e.named(step, Drawn(tool_shape, names=lambda _: ("relief",)), 0.0, np.eye(4))
    e.apply(step, "cut", tool)
    item = Relief(step, corner, float(a.d))
    e.body = Body(e.body.shape, e.body.roots, replace(sheet, reliefs=(*sheet.reliefs, item)))
    return f"Alivio de Ø{_mm(a.d)} mm en una esquina"


def _base_drawing(sheet: Sheet, prefix: str) -> Any:
    corners = [np.array((-sheet.width / 2, -sheet.depth / 2)), np.array((sheet.width / 2, -sheet.depth / 2)),
               np.array((sheet.width / 2, sheet.depth / 2)), np.array((-sheet.width / 2, sheet.depth / 2))]
    ways = [s[1][:2] for s in _sides(sheet)]
    radii = [_relief_radius(sheet, i) for i in range(4)]

    def v(p: np.ndarray) -> Vector:
        return Vector(float(p[0]), float(p[1]), 0.0)

    edges: list[Any] = []
    for i in range(4):
        start = corners[i] + ways[i] * radii[i]
        end = corners[(i + 1) % 4] - ways[i] * radii[(i + 1) % 4]
        if float(np.linalg.norm(end - start)) < 1e-7:
            raise Wrong(f"el desplegado no tiene canto en el lado {i}: los alivios se lo comen.", "Usa alivios menores.")
        edges.append(Edge.make_line(v(start), v(end)))
        j = (i + 1) % 4
        if radii[j] > 1e-9:
            middle = corners[j] + radii[j] * solid._u(-ways[i] + ways[j])
            edges.append(Edge.make_three_point_arc(v(corners[j] - ways[i] * radii[j]), v(middle), v(corners[j] + ways[j] * radii[j])))
    try:
        face = Face(Wire(edges))
    except Exception as exc:
        raise Wrong("el contorno de la chapa plana no cierra.", "Revisa los alivios y las medidas de la base.") from exc
    if face.normal_at().Z < 0:
        face = -face
    return dr._make([face], (), prefix)


def _flat_drawing(sheet: Sheet, k: float, prefix: str, step: str) -> Any:
    out = _base_drawing(sheet, prefix)
    for fold in sheet.bends:
        theta = math.radians(fold.angle)
        allowance = theta * (fold.radius + k * sheet.thickness)
        depth = allowance + fold.length
        p = [tuple(_flat_point(sheet, fold.side, fold.start, 0.0)[:2]), tuple(_flat_point(sheet, fold.side, fold.end, 0.0)[:2]),
             tuple(_flat_point(sheet, fold.side, fold.end, depth)[:2]), tuple(_flat_point(sheet, fold.side, fold.start, depth)[:2])]
        arm = dr.trace_drawing(p, f"{prefix}.arm")
        out = dr.combine_drawings("join", out, arm, prefix, step)
    if len(out.faces) != 1:
        raise Wrong("el desplegado sale en varios trozos.", "Revisa los pliegues y los alivios.")
    return out


def _contour(face: Any) -> list[dict[str, Any]]:
    segments: list[dict[str, Any]] = []
    for edge in dr._loop_edges(list(face.outer_wire().edges())):
        a, b = edge.position_at(0), edge.position_at(1)
        start, end = [round(float(a.X), 6), round(float(a.Y), 6)], [round(float(b.X), 6), round(float(b.Y), 6)]
        if edge.geom_type.name == "LINE":
            segments.append({"kind": "line", "from": start, "to": end})
        else:
            centre = edge.arc_center
            segments.append({"kind": "arc", "from": start, "to": end, "center": [round(float(centre.X), 6), round(float(centre.Y), 6)], "radius": round(float(edge.radius), 6)})
    return segments


@op("unfold", "Desplegado: contorno, pliegues y ángulos, como datos (borrador)", [
    Field("k", "number", "Factor K para este desplegado; sin él, el declarado en la chapa"),
], "b = sheet [60, 40] mm thickness 2 mm at [0, 0, 0]\np = unfold")
def unfold(e: Engine, step: str, a: Any) -> str:
    sheet = e.body.sheet
    if sheet is None:
        raise Wrong("«unfold» necesita una chapa hecha con «sheet».", "Empieza por base = sheet [ancho, fondo] thickness grosor at [0, 0, 0].")
    e.need("unfold")
    k = sheet.k if a.k is None else float(a.k)
    if not 0 <= k <= 1:
        raise Wrong(f"el factor K vale {_mm(k)} y tiene que estar entre 0 y 1.", "Usa un valor como 0.3 o 0.5.")
    prefix = step.rsplit(".", 1)[-1]
    drawing = _flat_drawing(sheet, k, prefix, step)
    face = drawing.faces[0]
    segments = _contour(face)
    box = face.bounding_box()
    lo_x, lo_y, hi_x, hi_y = float(box.min.X), float(box.min.Y), float(box.max.X), float(box.max.Y)
    folds = []
    for fold in sheet.bends:
        allowance = math.radians(fold.angle) * (fold.radius + k * sheet.thickness)
        edge_a, edge_b = _flat_point(sheet, fold.side, fold.start, 0.0), _flat_point(sheet, fold.side, fold.end, 0.0)
        line_a, line_b = _flat_point(sheet, fold.side, fold.start, allowance / 2), _flat_point(sheet, fold.side, fold.end, allowance / 2)
        folds.append({
            "step": fold.step,
            "line": [[round(float(x), 6) for x in line_a[:2]], [round(float(x), 6) for x in line_b[:2]]],
            "edge": [[round(float(x), 6) for x in edge_a[:2]], [round(float(x), 6) for x in edge_b[:2]]],
            "angle_deg": round(fold.angle, 6),
            "radius_mm": round(fold.radius, 6),
            "length_mm": round(fold.length, 6),
            "allowance_mm": round(allowance, 6),
            "direction": "down" if fold.down else "up",
        })
    data = {
        "step": step,
        "k": k,
        "thickness_mm": round(sheet.thickness, 6),
        "contour": segments,
        "bends": folds,
        "reliefs": [{"step": r.step, "corner": r.corner, "diameter_mm": round(r.diameter, 6)} for r in sheet.reliefs],
        "area_mm2": round(float(face.area), 6),
        "bounds": [round(lo_x, 6), round(lo_y, 6), round(hi_x, 6), round(hi_y, 6)],
        "size_mm": [round(hi_x - lo_x, 6), round(hi_y - lo_y, 6)],
        "draft": True,
        "note": "Borrador: depende del material y de la plegadora.",
    }
    e.data = data
    e.notes.append("El desplegado es un borrador: depende del material y de la plegadora.")
    return f"Desplegado con K {_mm(k)}: {_mm(hi_x - lo_x)} × {_mm(hi_y - lo_y)} mm y {len(folds)} pliegue{'s' if len(folds) != 1 else ''}"


__all__ = ["DEFAULT_K", "Fold", "Relief", "Sheet"]
