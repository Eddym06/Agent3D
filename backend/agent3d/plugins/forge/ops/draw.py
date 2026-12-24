"""Dibujos planos: formas en 2D, cómo se combinan y cómo se levantan con add, cut y keep."""

from __future__ import annotations

from typing import Any

import numpy as np
from build123d import Vector

from ..body import _inner_point
from ..drawing import (
    Drawing,
    capsule_drawing,
    centered,
    circle_drawing,
    combine_drawings,
    dxf_drawing,
    extrude_of,
    fillet_drawing,
    offset_drawing,
    place_drawing,
    polygon_drawing,
    rect_drawing,
    svg_drawing,
    trace_drawing,
)
from ..engine import Drawn
from ..registry import Entry, Field, draw
from .shapes import H

PLACE2 = (
    Field("at", "spot", "Centro, en los ejes del dibujo; una lista lo repite. Por defecto [0, 0]"),
    Field("turn", "angle", "Giro sobre su origen", default=0.0),
)
OF = Field("of", "drawing", "El dibujo plano", True, bare=True)
BOTH = (Field("first", "drawing", "Un dibujo", True, bare=True), Field("second", "drawing", "El otro dibujo", True, bare=True))
FLAT = {"side[0]": "cada tramo del borde, contando desde 0", "corner[0]": "cada esquina redondeada con un arco"}


def _mm(v: float) -> str:
    return f"{v:.6g}".replace(".", ",")


def prefix_of(step: str) -> str:
    """El nombre del paso dentro de su bloque: es lo que llevan delante los nombres de sus tramos."""
    return step.rsplit(".", 1)[-1]


def _spots(a: Any) -> tuple[tuple[float, float], ...]:
    return tuple(a.at) if a.at else ((0.0, 0.0),)


def raised(drawing: Drawing, high: float, direction: int) -> Drawn:
    """El dibujo levantado `high` mm hacia +z o −z, con el nombre de cada tramo en su pared."""
    shape = extrude_of(drawing, high, direction)
    single = len(drawing.edges) == 1

    def name_it(face: Any) -> tuple[str, ...]:
        if face.geom_type.name == "PLANE":
            normal = float(face.normal_at().Z)
            if abs(normal) > 0.999:
                return ("end",) if (normal > 0) == (direction > 0) else ("start",)
        spot = np.array(tuple(_inner_point(face)), float)
        here = Vector(float(spot[0]), float(spot[1]), 0)
        best: tuple[float, frozenset[str]] | None = None
        for edge, labels in drawing.edges:
            box = edge.bounding_box()
            if box.min.X - 1e-3 > spot[0] or spot[0] > box.max.X + 1e-3 or box.min.Y - 1e-3 > spot[1] or spot[1] > box.max.Y + 1e-3:
                continue
            gap = float(edge.distance_to(here))
            if best is None or gap < best[0]:
                best = (gap, labels)
        names = sorted(best[1]) if best is not None and best[0] < 1e-3 else []
        return (*names, "sides", *(["side"] if single else []))

    return Drawn(shape, names=name_it)


def entry_for(name: str) -> Entry:
    """La forma que se usa tras add, cut o keep cuando lo que sigue es un dibujo plano."""
    return Entry(name, "shape", "Un dibujo plano levantado con `h`", (OF, H), f"placa = add {name} h 5 mm at [0, 0, 0]", {}, lambda a, h, k: raised(a.of, h, k))


# --- Formas ------------------------------------------------------------------------------------------


@draw("rect", "Rectángulo. Con `r` redondea sus esquinas", [Field("size", "sizes2", "[ancho, alto]", True, bare=True), Field("r", "size", "Radio de las cuatro esquinas"), *PLACE2],
      "base = rect [80, 50] mm r 4 mm at [0, 0]", {**FLAT, "side[0]": "delante, derecha, detrás e izquierda, de 0 a 3"})
def rect(e: Any, step: str, a: Any) -> tuple[Drawing, str]:
    prefix = prefix_of(step)
    drawing = place_drawing(rect_drawing(a.size[0], a.size[1], a.r or 0.0, prefix), _spots(a), a.turn, prefix, step)
    return drawing, f"Rectángulo de {_mm(a.size[0])} × {_mm(a.size[1])} mm"


@draw("circle", "Círculo", [Field("d", "size", "Diámetro", True, bare=True), *PLACE2], "hueco = circle d 8 mm at [20, 0] mm", {"side[0]": "su único tramo"})
def circle(e: Any, step: str, a: Any) -> tuple[Drawing, str]:
    prefix = prefix_of(step)
    drawing = place_drawing(circle_drawing(a.d, prefix), _spots(a), a.turn, prefix, step)
    return drawing, f"Círculo de Ø{_mm(a.d)} mm"


@draw("polygon", "Polígono regular, por su medida entre caras opuestas", [Field("sides", "count", "Cuántos lados", True), Field("across", "size", "Medida entre caras opuestas", True), *PLACE2],
      "tuerca = polygon sides 6 across 20 mm", FLAT)
def polygon(e: Any, step: str, a: Any) -> tuple[Drawing, str]:
    prefix = prefix_of(step)
    drawing = place_drawing(polygon_drawing(a.sides, a.across, prefix), _spots(a), a.turn, prefix, step)
    return drawing, f"Polígono de {a.sides} lados, {_mm(a.across)} mm entre caras"


@draw("capsule", "Ranura de puntas redondas", [Field("length", "size", "Largo total, con las puntas", True), Field("width", "size", "Ancho", True), *PLACE2],
      "ranura = capsule length 30 mm width 8 mm at [10, 0] mm", {"side[0]": "delante, punta derecha, detrás y punta izquierda, de 0 a 3"})
def capsule(e: Any, step: str, a: Any) -> tuple[Drawing, str]:
    prefix = prefix_of(step)
    drawing = place_drawing(capsule_drawing(a.length, a.width, prefix), _spots(a), a.turn, prefix, step)
    return drawing, f"Ranura de {_mm(a.length)} × {_mm(a.width)} mm"


@draw("trace", "Trazado de rectas y arcos: un tercer valor en un punto redondea su esquina", [Field("points", "outline", "Los puntos [x, y], recorriendo el borde", True, bare=True), *PLACE2],
      "pieza = trace [[0, 0], [60, 0], [60, 20, 6], [20, 20], [20, 50], [0, 50]] mm", FLAT)
def trace(e: Any, step: str, a: Any) -> tuple[Drawing, str]:
    prefix = prefix_of(step)
    drawing = place_drawing(trace_drawing(list(a.points), prefix), _spots(a), a.turn, prefix, step)
    return drawing, f"Trazado de {len(a.points)} puntos"


@draw("svg", "Contorno de un trazado SVG: el texto de su atributo `d`, o un SVG entero con sus figuras", [Field("data", "content", "El texto del trazado o del SVG. Una medida sin unidad es 1 mm; se ve como en pantalla, con su y hacia abajo", True, bare=True), Field("center", "flag", "Pone el centro del dibujo en `at`, en vez de su propio origen"), *PLACE2],
      'marca = svg "M 0 0 L 30 0 A 8 8 0 0 1 30 16 L 0 16 Z" at [0, 0]', FLAT)
def svg(e: Any, step: str, a: Any) -> tuple[Drawing, str]:
    prefix = prefix_of(step)
    drawing = centered(svg_drawing(a.data, prefix)) if a.center else svg_drawing(a.data, prefix)
    drawing = place_drawing(drawing, _spots(a), a.turn, prefix, step)
    return drawing, f"Trazado SVG de {len(drawing.edges)} tramos"


@draw("dxf", "Contorno de un DXF de texto, dado por su contenido: LINE, ARC, CIRCLE, LWPOLYLINE, POLYLINE, ELLIPSE y SPLINE", [Field("data", "content", "El texto del archivo DXF", True, bare=True), Field("center", "flag", "Pone el centro del dibujo en `at`, en vez de su propio origen"), *PLACE2],
      "contorno = dxf contenido", FLAT)
def dxf(e: Any, step: str, a: Any) -> tuple[Drawing, str]:
    prefix = prefix_of(step)
    drawing = dxf_drawing(a.data, prefix, e.notes.append)
    drawing = centered(drawing) if a.center else drawing
    drawing = place_drawing(drawing, _spots(a), a.turn, prefix, step)
    return drawing, f"Contorno DXF de {len(drawing.edges)} tramos"


# --- Combinar ----------------------------------------------------------------------------------------


@draw("join", "Une dos dibujos planos en uno", [*BOTH, *PLACE2], "cuerpo = rect [80, 50] mm\noreja = circle d 30 mm at [40, 0] mm\nforma = join cuerpo oreja", FLAT)
def join(e: Any, step: str, a: Any) -> tuple[Drawing, str]:
    prefix = prefix_of(step)
    drawing = combine_drawings("join", a.first, a.second, prefix, step)
    drawing = place_drawing(drawing, _spots(a), a.turn, prefix, step)
    return drawing, "Une dos dibujos"


@draw("minus", "Resta un dibujo plano a otro", [*BOTH, *PLACE2], "forma = rect [80, 50] mm\ntaladro = circle d 10 mm at [20, 0] mm\nhuecos = minus forma taladro", FLAT)
def minus(e: Any, step: str, a: Any) -> tuple[Drawing, str]:
    prefix = prefix_of(step)
    drawing = combine_drawings("minus", a.first, a.second, prefix, step)
    if abs(drawing.area - a.first.area) < 1e-6:
        e.notes.append(f"«{step}»: lo que quitas no toca el dibujo, que queda igual.")
    drawing = place_drawing(drawing, _spots(a), a.turn, prefix, step)
    return drawing, "Resta un dibujo"


@draw("common", "Deja solo lo que dos dibujos planos tienen en común", [*BOTH, *PLACE2], "forma = rect [80, 50] mm\nplantilla = circle d 40 mm\ncruce = common forma plantilla", FLAT)
def common(e: Any, step: str, a: Any) -> tuple[Drawing, str]:
    prefix = prefix_of(step)
    drawing = combine_drawings("common", a.first, a.second, prefix, step)
    drawing = place_drawing(drawing, _spots(a), a.turn, prefix, step)
    return drawing, "Deja lo común de dos dibujos"


@draw("fillet", "Redondea las esquinas de un dibujo plano. Con `concave`, las de dentro", [OF, Field("size", "size", "Radio de las esquinas", True, bare=True),
      Field("concave", "flag", "Redondea los rincones de dentro en vez de los de fuera"), *PLACE2], "cuerpo = rect [80, 50] mm\nsuave = fillet cuerpo 4 mm", {**FLAT, "corner[0]": "cada arco nuevo"})
def fillet(e: Any, step: str, a: Any) -> tuple[Drawing, str]:
    prefix = prefix_of(step)
    drawing = fillet_drawing(a.of, a.size, bool(a.concave), prefix, step)
    drawing = place_drawing(drawing, _spots(a), a.turn, prefix, step)
    return drawing, f"Redondea las esquinas con {_mm(a.size)} mm"


@draw("offset", "Aparta el borde de un dibujo plano: + hacia fuera, − hacia dentro. Las esquinas de fuera toman arcos del radio", [OF,
      Field("by", "length", "Cuánto se aparta el borde: + hacia fuera, − hacia dentro", True, bare=True), *PLACE2], "cuerpo = rect [80, 50] mm\nmayor = offset cuerpo by 2 mm", FLAT)
def offset(e: Any, step: str, a: Any) -> tuple[Drawing, str]:
    prefix = prefix_of(step)
    drawing = offset_drawing(a.of, a.by, prefix, step)
    if any(edge.geom_type.name not in ("LINE", "CIRCLE") for edge, _ in a.of.edges):
        e.notes.append(f"«{step}»: el desplazamiento de curvas que no son rectas ni círculos es aproximado.")
    drawing = place_drawing(drawing, _spots(a), a.turn, prefix, step)
    return drawing, f"Desplaza el borde {_mm(a.by)} mm"


__all__ = ["entry_for", "raised"]
