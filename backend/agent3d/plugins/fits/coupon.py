"""Probetas: una placa con huecos escalonados y la pieza que se prueba en ellos. Se imprimen tal como están modeladas.

Cada hueco se reconoce por sus puntos: uno en el primero, dos en el segundo… y la esquina cortada queda junto al primero.
"""

from __future__ import annotations

import math

from build123d import Axis, Box, Cylinder, Part, Plane, Polygon, Pos, Rectangle, Rot, chamfer, extrude

THICK = 6.0  # placa, mm
HOOK = 0.8  # saliente del gancho


def _solid(shape: object) -> Part:
    return shape if isinstance(shape, Part) else Part(shape.wrapped)  # type: ignore[attr-defined]


def _dots(n: int, x: float, y: float, pitch: float = 2.6) -> Part:
    """n hoyuelos en filas de cuatro como mucho, centrados en x."""
    out = Part()
    for k in range(n):
        row, col = divmod(k, 4)
        width = min(n - 4 * row, 4)
        out += Pos(x + (col - (width - 1) / 2) * pitch, y - row * pitch, THICK) * Cylinder(0.8, 1.6)
    return out


def plate(kind: str, size: float, values: list[float]) -> Part:
    """Placa con un hueco por holgura (mm por lado)."""
    hole = size + 2 * max(values)
    pitch, depth = max(hole + 5, 13.0), hole + 17
    length = pitch * len(values) + 3
    body = Pos(0, 0, THICK / 2) * Box(length, depth, THICK)
    y = depth / 2 - hole / 2 - 4
    for i, c in enumerate(values):
        x = (i - (len(values) - 1) / 2) * pitch
        if kind == "snap":
            wide, high = size + 2 * c, _arm(size) + 2 * c
            body -= Pos(x, y, THICK / 2) * Box(wide, high, THICK * 2)
        elif kind == "slide":
            body -= Pos(x, y, THICK / 2) * Box(size + 2 * c, size + 2 * c, THICK * 2)
        else:
            body -= Pos(x, y, THICK / 2) * Cylinder(size / 2 + c, THICK * 2)
        body -= _dots(i + 1, x, y - hole / 2 - 4.2)
    corner = body.edges().filter_by(Axis.Z).sort_by(lambda e: (e.center().X, -e.center().Y))[0]
    return _solid(chamfer(corner, 4))


def _arm(size: float) -> float:
    """Grosor de la lengüeta: flexible sin romperse al primer clic."""
    return max(1.6, round(size * 0.2, 1))


def tester(kind: str, size: float) -> Part:
    """Lo que se mete en los huecos, con mango. Medida exacta `size`: la holgura la pone la placa."""
    if kind == "snap":
        # Tumbada sobre la cama: las capas van a lo largo de la lengüeta y no se separan al doblarla.
        arm, reach = _arm(size), THICK + 0.3
        outline = Polygon((-9, -5), (0, -5), (0, 0), (reach + 3.2, 0), (reach + 3.2, arm * 0.7), (reach + 0.9, arm + HOOK), (reach, arm + HOOK), (reach, arm), (0, arm), (0, arm + 5), (-9, arm + 5), align=None)
        return _solid(extrude(outline, size))
    grip = Pos(0, 0, 2.5) * (Cylinder(size / 2 + 4, 5) if kind != "slide" else Box(size + 8, size + 8, 5))
    long = THICK + 10
    if kind == "slide":
        shaft = extrude(Plane.XY.offset(5) * Rectangle(size, size), long)
        shaft = chamfer(shaft.faces().sort_by(Axis.Z)[-1].edges(), 0.6)
        shaft = chamfer(shaft.edges().filter_by(Axis.Z), 0.4)
    else:
        shaft = Pos(0, 0, 5 + long / 2) * Cylinder(size / 2, long)
        shaft = chamfer(shaft.faces().sort_by(Axis.Z)[-1].edges(), 0.6)
        if kind == "turn":  # Una marca en el mango para ver que gira.
            grip -= Pos(size / 2 + 4, 0, 2.5) * Rot(0, 0, 45) * Box(2, 2, 6)
    return _solid(grip + shaft)


def steps(center: float, count: int, step: float, lowest: float) -> list[float]:
    """Holguras escalonadas alrededor de la recomendada, sin bajar de `lowest`."""
    start = max(center - step * (count // 2), lowest)
    return [round(math.floor(start / step + 0.5) * step + i * step, 3) for i in range(count)]
