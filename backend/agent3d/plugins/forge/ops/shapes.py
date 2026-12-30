"""Formas para add, cut y keep. Se dibujan con la base en z=0, centradas, y crecen hacia k·z."""

from __future__ import annotations

import math
from types import SimpleNamespace
from typing import Any

import manifold3d
import numpy as np
from build123d import Axis, Compound, Edge, Face, Location, Plane, Solid, Vector, Wire
from scipy.interpolate import CubicSpline, make_interp_spline

from ...retouch import build as old
from ...retouch import solid
from ..drawing import Drawing
from ..engine import Drawn
from ..evaluate import Wrong
from ..registry import Entry, Field, shape

H = Field("h", "size", "Alto, o hondura en un corte. Un corte sin h atraviesa todo")
SIDES = {"start": "la base, donde se apoya", "end": "la del otro extremo (en un corte, el fondo)", "sides": "todas las de alrededor"}
FLAT = {**SIDES, "side[0]": "cada lado, contando desde 0", "corner[0]": "cada esquina redondeada"}


def _raised(points: Any, h: float, k: int) -> Drawn:
    return Drawn(Solid.extrude(old.outline(list(points)), Vector(0, 0, k * h)), tuple(tuple(p) for p in points))


def _old(kind: str, h: float, k: int, **fields: Any) -> Any:
    names = ("size", "r", "d", "d2", "sides", "across", "length", "width", "points", "points2", "angle", "text", "font")
    return old._solid(SimpleNamespace(shape=kind, **{n: fields.get(n) for n in names}), h, k < 0)  # type: ignore[arg-type]


@shape("box", "Caja. El tercer valor es el alto", [Field("size", "sizes3", "[x, y, alto]", True, bare=True), Field("r", "size", "Radio de las cuatro esquinas verticales")],
       "pie = add box [40, 60, 5] mm at [0, 0, 0]", {**FLAT, "side[0]": "delante, derecha, detrás e izquierda, de 0 a 3"})
def box(a: Any, h: float, k: int) -> Drawn:
    x, y, _ = a.size
    if a.r and 2 * a.r > min(x, y) + 1e-9:
        raise Wrong(f"el radio {a.r:g} mm no cabe: el lado menor mide {min(x, y):g} mm.")
    return _raised(old._rect(x, y, a.r or 0), h, k)


@shape("cylinder", "Cilindro", [Field("d", "size", "Diámetro", True, bare=True), H], "eje = add cylinder d 8 mm h 30 mm at [0, 0, 0]", {**SIDES, "side": "la pared redonda"})
def cylinder(a: Any, h: float, k: int) -> Drawn:
    return Drawn(_old("cylinder", h, k, d=a.d))


@shape("cone", "Cono, o tronco de cono con d2 > 0", [Field("d", "size", "Diámetro de la base", True), Field("d2", "length", "Diámetro del otro extremo", default=0.0), H],
       "punta = add cone d 20 mm d2 8 mm h 15 mm at [0, 0, 0]", {**SIDES, "side": "la pared inclinada"})
def cone(a: Any, h: float, k: int) -> Drawn:
    if a.d2 < 0:
        raise Wrong("`d2` no puede ser negativo.")
    return Drawn(_old("cone", h, k, d=a.d, d2=a.d2))


@shape("sphere", "Esfera, con el centro en su sitio", [Field("d", "size", "Diámetro", True, bare=True)], "bola = add sphere 20 mm at [0, 0, 10] mm", {"sides": "su superficie", "side": "lo mismo"})
def sphere(a: Any, h: float, k: int) -> Drawn:
    return Drawn(_old("sphere", h, k, d=a.d))


@shape("prism", "Prisma regular", [Field("sides", "count", "Cuántos lados", True), Field("across", "size", "Medida entre caras opuestas", True), H], "tuerca = add prism sides 6 across 13 mm h 6 mm at [0, 0, 0]", FLAT)
def prism(a: Any, h: float, k: int) -> Drawn:
    if not 3 <= a.sides <= 60:
        raise Wrong("un prisma lleva de 3 a 60 lados.")
    return _raised(old._polygon(a.sides, a.across), h, k)


@shape("slot", "Barra de puntas redondas; en un corte, una ranura", [Field("length", "size", "Largo total, con las puntas", True), Field("width", "size", "Ancho", True), H],
       "bloque = add box [40, 20, 6] mm at [0, 0, 0]\nranura = cut slot length 20 mm width 5 mm on bloque.top", FLAT)
def slot(a: Any, h: float, k: int) -> Drawn:
    if a.length <= a.width + 1e-6:
        raise Wrong("`length` es el largo total y tiene que ser mayor que `width`.")
    return _raised(old._rect(a.length, a.width, a.width / 2), h, k)


@shape("profile", "Contorno levantado. Un tercer valor redondea esa esquina", [Field("points", "outline", "Los puntos, recorriendo el borde", True, bare=True), H, Field("smooth", "flag", "Pasa por los puntos con una sola curva suave cerrada")],
       "perfil = add profile [[0, 0], [30, 0], [30, 5], [5, 5, 3], [5, 30], [0, 30]] mm h 20 mm on xz", {**FLAT, "side[0]": "el lado del punto 0 al 1, y así"})
def profile(a: Any, h: float, k: int) -> Drawn:
    if a.smooth:
        return Drawn(Solid.extrude(smooth_outline(a.points), Vector(0, 0, k * h)))
    return _raised(a.points, h, k)


def smooth_outline(points: Any) -> Face:
    """La cara que encierra una curva cerrada, sin picos, que pasa por todos los puntos."""
    if any(len(p) > 2 and p[2] for p in points):
        raise Wrong("en un contorno `smooth` los puntos no llevan radio: la curva ya pasa suave por todos.", "Escribe solo [x, y].")
    p = np.array([q[:2] for q in points], float)
    if np.allclose(p[0], p[-1]):
        p = p[:-1]
    if len(p) < 3 or np.linalg.norm(p - np.roll(p, 1, axis=0), axis=1).min() < 1e-3:
        raise Wrong("un contorno `smooth` lleva al menos tres puntos, y ninguno repetido.")
    line = smooth_points(p, 24)
    size = _turning(line)
    flat = manifold3d.CrossSection([line if size > 0 else line[::-1]])  # Donde se cruza, un lazo sale al revés y no cuenta
    if abs(flat.area() - abs(size)) > 1e-4 * abs(size) or flat.num_contour() != 1:
        raise Wrong("esa curva se cruza consigo misma.", "Da los puntos en orden, recorriendo el borde, y más juntos donde gira más.")
    # La interpolación periódica del núcleo deja un quiebro de curvatura en el primer punto: se le da la curva ya resuelta
    curve, t = _closed(p)
    ends = curve(0.0, 1)
    spline = make_interp_spline(t, np.vstack([p, p[:1]]), k=3, bc_type=([(1, ends)], [(1, ends)]))
    face = Face(Wire([Edge.make_bspline([(float(x), float(y), 0.0) for x, y in spline.c], spline.t.tolist(), 3)]))
    return face if face.normal_at().Z > 0 else -face


def _turning(line: np.ndarray) -> float:
    """Área con signo: positiva si el contorno gira a izquierdas."""
    x, y = line.T
    return float((x * np.roll(y, -1) - y * np.roll(x, -1)).sum() / 2)


def smooth_points(p: np.ndarray, each: int) -> np.ndarray:
    """Puntos de la curva de `smooth`, `each` por tramo: la cúbica cerrada que gasta en cada tramo lo que mide su cuerda."""
    curve, t = _closed(p)
    return curve(np.concatenate([np.linspace(a, b, each, endpoint=False) for a, b in zip(t, t[1:], strict=False)]))


def _closed(p: np.ndarray) -> tuple[Any, np.ndarray]:
    ring = np.vstack([p, p[:1]])
    t = np.concatenate([[0.0], np.cumsum(np.linalg.norm(np.diff(ring, axis=0), axis=1))])
    return CubicSpline(t, ring, bc_type="periodic"), t


@shape("revolve", "Torneado: un contorno [radio, alto], o un dibujo plano, que gira sobre su eje", [Field("points", "contour", "Los puntos [radio, alto], o un dibujo plano", True, bare=True), Field("angle", "angle", "Cuánto gira", default=360.0)],
       "pomo = add revolve [[0, 0], [12, 0], [15, 10, 3], [0, 20]] mm at [0, 0, 0]", {"sides": "todas"})
def revolve(a: Any, h: float, k: int) -> Drawn:
    if not 0 < a.angle <= 360:
        raise Wrong("`angle` va de 0 a 360 deg.")
    if isinstance(a.points, Drawing):
        return _turned(a.points, a.angle, k)
    return Drawn(_old("revolve", h, k, points=list(a.points), angle=a.angle))


def _turned(drawing: Drawing, angle: float, k: int) -> Drawn:
    """El dibujo plano, con x = radio e y = alto, girando sobre el eje Z."""
    if min(float(f.bounding_box().min.X) for f in drawing.faces) < -1e-9:
        raise Wrong("en «revolve» el radio no puede ser negativo.", "Dibuja el contorno a la derecha de su eje: x es el radio e y el alto.")
    plane = Plane((0, 0, 0), x_dir=(1, 0, 0), z_dir=(0, -k, 0))
    pieces = []
    for face in drawing.faces:
        try:
            pieces.append(Solid.revolve(face.moved(plane.location), angle, Axis.Z))
        except Exception:
            raise Wrong("ese dibujo no se puede tornear.", "Revisa que no toque el eje de forma rara y que el ángulo no sea cero.") from None
    out = pieces[0] if len(pieces) == 1 else Compound(children=pieces)
    if not solid._ok(out):
        raise Wrong("ese dibujo no da un sólido sano al girar.", "Revisa el contorno y su sitio respecto del eje.")
    return Drawn(out)


@shape("loft", "Transición de varios contornos, con guías", [
    Field("points", "contours", "Contorno de la base", True),
    Field("to", "contours", "Contorno o contornos del otro extremo", True),
    Field("levels", "levels", "Altura de cada contorno de `to`; la última es h"),
    Field("guides", "guides", "Caminos [x, y, z] de guía, de abajo arriba"),
    H,
], "tolva = add loft points [[-20, -20], [20, -20], [20, 20], [-20, 20]] mm to [[-8, -8], [8, -8], [8, 8], [-8, 8]] mm h 30 mm at [0, 0, 0]", SIDES)
def loft(a: Any, h: float, k: int) -> Drawn:
    base, corners = a.points, a.to
    if len(base) != 1:
        raise Wrong("`points` es un solo contorno, el de la base.")
    if (len(corners) == 1 and a.levels is None and a.guides is None and not isinstance(base[0], Drawing) and not isinstance(corners[0], Drawing)
            and len(base[0]) >= 3 and len(corners[0]) >= 3):
        return Drawn(_old("loft", h, k, points=list(base[0]), points2=list(corners[0])))
    from .surfaces import loft_solid

    return Drawn(loft_solid([base[0], *corners], h, a.levels, a.guides, k))


@shape("ovals", "Piel lisa por óvalos a varias alturas: mango, botella", [
    Field("of", "ovals", "Cada óvalo: [altura, ancho x, ancho y], o con su centro, [altura, ancho x, ancho y, x, y]", True, bare=True),
], "mango = add ovals [[0, 30, 24], [90, 32, 26]] mm at [0, 0, 0]", {**SIDES, "side": "la piel"})
def ovals(a: Any, h: float, k: int) -> Drawn:
    from ..clay.field import ovals_at

    turns = np.linspace(0, 2 * math.pi, 25)[:-1]
    # Óvalos intermedios de la misma curva que usa `blob ovals`: así la piel no se sale entre dos alturas y las dos formas son la misma.
    levels = np.unique(np.concatenate([np.linspace(low[0], high[0], 7) for low, high in zip(a.of[:-1], a.of[1:], strict=True)]))
    if all(q[1:] == a.of[0][1:] for q in a.of):
        levels = np.array([a.of[0][0], a.of[-1][0]])
    wires = []
    for z, (x, y, cx, cy) in zip(levels, ovals_at(a.of, levels)[0], strict=True):
        # Con los mismos puntos en todas y no con elipses: así la piel no se retuerce cuando el ancho mayor cambia de lado.
        wires.append(Wire([Edge.make_spline([Vector(cx + x * math.cos(t), cy + y * math.sin(t), k * float(z)) for t in turns], periodic=True)]))
    try:
        out = Solid.make_loft(wires, ruled=False)
    except Exception as exc:
        raise Wrong("esos óvalos no dan un sólido sano.", "Sepáralos más o cambia el ancho poco a poco.") from exc
    if not solid._ok(out):
        raise Wrong("esos óvalos no dan un sólido sano.", "Sepáralos más o cambia el ancho poco a poco.")
    ends = {"start": k * a.of[0][0], "end": k * a.of[-1][0]}

    def names(face: Any) -> tuple[str, ...]:
        if face.geom_type.name == "PLANE":
            return (min(ends, key=lambda n: abs(ends[n] - float(face.center().Z))),)
        return ("sides", "side")

    return Drawn(out, names=names)


@shape("text", "Letras en relieve, o grabadas con cut", [Field("say", "text", "Lo que dice", True, bare=True), Field("size", "size", "Alto de las mayúsculas", True), Field("font", "text", "Tipo de letra", default="Arial"), H],
       'placa = add box [50, 20, 3] mm at [0, 0, 0]\nrotulo = add text "AGENT" size 6 mm h 1 mm on placa.top', {"sides": "los bordes de las letras", "end": "su cara de arriba"})
def text(a: Any, h: float, k: int) -> Drawn:
    return Drawn(_old("text", h, k, text=a.say, size=a.size, font=a.font))


def through(shape: Entry, a: Any, h: float) -> Drawn:
    """La misma forma, a los dos lados de su base: un corte que atraviesa todo desde un plano."""
    drawn = shape.run(a, 2 * h, 1)
    return Drawn(drawn.shape.moved(Location((0, 0, -h))), drawn.segments, drawn.names)


__all__ = ["Compound", "Plane", "through"]
