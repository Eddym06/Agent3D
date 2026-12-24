"""Restricciones sobre un dibujo plano: relaciones entre sus tramos y puntos en vez de coordenadas."""

from __future__ import annotations

from typing import Any

from ..constraints import solve_drawing
from ..drawing import Drawing, place_drawing
from ..registry import Field, draw
from .draw import OF, PLACE2, _spots, prefix_of

EXAMPLE = """raw  = trace [[0, 0], [51, 2], [49, 31], [-2, 28]] mm
base = constrain raw [horizontal(side[0]), vertical(side[1]), horizontal(side[2]), vertical(side[3]), coincident(side[0].start, origin), distance(side[0], 50 mm), distance(side[1], 30 mm)]"""


@draw("constrain", "Fija relaciones entre los tramos y puntos de un dibujo plano y da la solución más cercana al dibujo escrito", [
    OF,
    Field("relations", "relations", "Lista de relaciones: horizontal, vertical, parallel, perpendicular, tangent, equal, coincident, distance, angle, radius y symmetry", True, bare=True),
    *PLACE2,
], EXAMPLE, {"side[0]": "cada tramo del borde, contando desde 0", "corner[0]": "cada esquina redondeada con un arco"})
def constrain(e: Any, step: str, a: Any) -> tuple[Drawing, str]:
    prefix = prefix_of(step)
    drawing, dof, loose_points, loose_radii = solve_drawing(a.of, a.relations, prefix)
    if dof:
        parts: list[str] = []
        if loose_points:
            shown = ", ".join(loose_points[:12]) + (f" y {len(loose_points) - 12} más" if len(loose_points) > 12 else "")
            parts.append(f"pueden moverse los puntos {shown}")
        if loose_radii:
            shown = ", ".join(loose_radii[:12]) + (f" y {len(loose_radii) - 12} más" if len(loose_radii) > 12 else "")
            parts.append(f"queda libre el radio de {shown}")
        where = "; ".join(parts) if parts else "todo el dibujo puede moverse"
        degrees = "1 grado de libertad" if dof == 1 else f"{dof} grados de libertad"
        e.notes.append(f"«{step}»: quedan {degrees}; {where}.")
    drawing = place_drawing(drawing, _spots(a), a.turn, prefix, step)
    many = "1 relación" if len(a.relations) == 1 else f"{len(a.relations)} relaciones"
    degrees = "1 grado de libertad" if dof == 1 else f"{dof} grados de libertad"
    return drawing, f"Restringe el dibujo con {many}" + (f"; quedan {degrees}" if dof else "")


__all__ = ["constrain"]
