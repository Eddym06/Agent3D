"""Tornillería métrica de catálogo, con las medidas nominales de su norma y la rosca lisa. Es para montar y pesar, no para imprimir."""

from __future__ import annotations

import math
from collections.abc import Callable
from typing import Any

from build123d import Location, Solid, Vector

from ...retouch import build as old
from ..engine import Drawn
from ..evaluate import Wrong
from ..registry import Field, shape
from .shapes import _old

# Cabeza: diámetro (o entrecaras) y alto; después, la llave y su hondura.
SOCKET = {"M2": (3.8, 2, 1.5, 1), "M2.5": (4.5, 2.5, 2, 1.1), "M3": (5.5, 3, 2.5, 1.3), "M4": (7, 4, 3, 2), "M5": (8.5, 5, 4, 2.5), "M6": (10, 6, 5, 3), "M8": (13, 8, 6, 4),
          "M10": (16, 10, 8, 5), "M12": (18, 12, 10, 6)}  # ISO 4762
BUTTON = {"M3": (5.7, 1.65, 2, 1.04), "M4": (7.6, 2.2, 2.5, 1.3), "M5": (9.5, 2.75, 3, 1.56), "M6": (10.5, 3.3, 4, 2.08), "M8": (14, 4.4, 5, 2.6), "M10": (17.5, 5.5, 6, 3.12),
          "M12": (21, 6.6, 8, 4.16)}  # ISO 7380-1
FLAT = {"M3": (5.54, 1.86, 2, 1.1), "M4": (7.53, 2.48, 2.5, 1.5), "M5": (9.43, 3.1, 3, 1.9), "M6": (11.34, 3.72, 4, 2.2), "M8": (15.24, 4.96, 5, 3), "M10": (19.22, 6.2, 6, 3.6),
        "M12": (23.12, 7.44, 8, 4.3)}  # ISO 10642
HEX = {"M2": (4, 1.4), "M2.5": (5, 1.7), "M3": (5.5, 2), "M4": (7, 2.8), "M5": (8, 3.5), "M6": (10, 4), "M8": (13, 5.3), "M10": (16, 6.4), "M12": (18, 7.5)}  # ISO 4017
SET = {"M2": 0.9, "M2.5": 1.3, "M3": 1.5, "M4": 2, "M5": 2.5, "M6": 3, "M8": 4, "M10": 5, "M12": 6}  # ISO 4026, sin cabeza
LOCK = {"M3": 4, "M4": 5, "M5": 5, "M6": 6, "M8": 8, "M10": 10, "M12": 12}  # DIN 985, alto
WASHER = {"M2": (2.2, 5, 0.3), "M2.5": (2.7, 6, 0.5), "M3": (3.2, 7, 0.5), "M4": (4.3, 9, 0.8), "M5": (5.3, 10, 1), "M6": (6.4, 12, 1.6), "M8": (8.4, 16, 1.6), "M10": (10.5, 20, 2),
          "M12": (13, 24, 2.5)}  # ISO 7089

SCREW = Field("size", "screw", "Rosca", True, bare=True)


def _of(table: dict[str, Any], size: str, what: str) -> Any:
    if size not in table:
        raise Wrong(f"no hay {what} de {size}.", f"Hay {', '.join(table)}.")
    return table[size]


def _hexagon(across: float, h: float, z: float) -> Any:
    return Solid.extrude(old.outline(list(old._polygon(6, across))), Vector(0, 0, h)).moved(Location((0, 0, z)))


def _turned(points: list[tuple[float, float]]) -> Any:
    return _old("revolve", 0, 1, points=points, angle=360.0)


def _names(top: float, seat: float, tip: float) -> Callable[[Any], tuple[str, ...]]:
    """Las caras planas por su altura y las demás por de qué lado del apoyo quedan."""

    def say(face: Any) -> tuple[str, ...]:
        box = face.bounding_box()
        low, high = box.min.Z, box.max.Z
        if high - low < 1e-6:
            for at, name in ((tip, "end"), (top, "top"), (seat, "seat")):
                if abs(low - at) < 1e-6:
                    return (name,)
            return ("drive",)
        return ("head",) if low > seat - 1e-6 else ("side",)

    return say


@shape("screw", "Tornillo métrico comprado, rosca lisa. Su sitio es donde apoya la cabeza; la caña entra hacia abajo (flat y none: a ras)", [
    SCREW,
    Field("length", "size", "Largo bajo la cabeza; en flat y none, el total", True),
    Field("head", "word", "Cabeza: Allen cilíndrica, abombada, avellanada, hexagonal o sin cabeza", words=("socket", "button", "flat", "hex", "none"), default="socket"),
    Field("tapped", "flag", "Caña con el diámetro del agujero de roscar, para que quepa en un agujero roscado o piloto sin contar como choque"),
], "tornillo = add screw M4 length 12 mm at [0, 0, 0]", {"seat": "donde apoya la cabeza", "top": "arriba de la cabeza", "head": "el contorno de la cabeza", "side": "la caña", "end": "la punta", "drive": "el fondo de la llave"})
def screw(a: Any, h: float, k: int) -> Drawn:
    d = float(a.size[1:])
    r = (old.TAP[a.size] if a.tapped else d) / 2
    if a.head in ("flat", "none"):
        if a.head == "none":
            key, deep, top = _of(SET, a.size, "prisionero"), min(d * 0.6, a.length * 0.6), [(r, 0.0)]
            under = 0.0
        else:
            wide, under, key, deep = _of(FLAT, a.size, "tornillo avellanado")
            rim = under - (wide - d) / 2
            top = [(wide / 2, 0.0), (wide / 2, -rim), (r, -rim - (wide / 2 - r))]
            under = rim + wide / 2 - r
        if a.length <= under + 0.2:
            raise Wrong(f"con {a.length:g} mm no queda caña: la cabeza ocupa {under:g} mm.")
        body = _turned([(0.0, 0.0), *top, (r, -a.length), (0.0, -a.length)])
        out = body - _hexagon(key, deep + 1, -deep)
        return Drawn(out.solids()[0], names=_names(0.0, 1.0 if a.head == "none" else -under, -a.length))
    if a.head == "hex":
        across, high = _of(HEX, a.size, "tornillo hexagonal")
        out = _hexagon(across, high, 0) + _old("cylinder", a.length, -1, d=2 * r)
    else:
        wide, high, key, deep = _of(SOCKET if a.head == "socket" else BUTTON, a.size, "tornillo de esa cabeza")
        slope = [(wide / 2, high)] if a.head == "socket" else [(wide / 2, high * 0.25), (wide * 0.32, high)]
        out = _turned([(0.0, high), *reversed(slope), (wide / 2, 0.0), (r, 0.0), (r, -a.length), (0.0, -a.length)]) - _hexagon(key, deep + 1, high - deep)
    return Drawn(out.solids()[0], names=_names(high, 0.0, -a.length))


@shape("nut", "Tuerca hexagonal comprada, con el agujero liso al diámetro de la rosca", [SCREW, Field("lock", "flag", "Autoblocante, más alta")], "tuerca = add nut M4 at [0, 0, 0]",
       {"start": "la base", "end": "la de arriba", "sides": "las de la llave", "bore": "el agujero"})
def nut(a: Any, h: float, k: int) -> Drawn:
    across, high = _of(old.NUT, a.size, "tuerca")
    if a.lock:
        high = _of(LOCK, a.size, "tuerca autoblocante")
    d = float(a.size[1:])
    out = _hexagon(across, high, 0) - _old("cylinder", high, 1, d=d)
    return Drawn(out.solids()[0], names=_ring(high, d / 2))


@shape("insert", "Inserto metálico roscado para plástico, comprado; se mete en caliente en un `hole … insert`. Su sitio es la boca del agujero, a ras, y entra hacia abajo", [SCREW],
       "inserto = add insert M3 at [0, 0, 0]", {"start": "la cara plana, a ras", "end": "la de dentro", "sides": "el moleteado", "bore": "el agujero"})
def insert(a: Any, h: float, k: int) -> Drawn:
    wide, deep = _of(old.INSERT, a.size, "inserto")
    d, r = float(a.size[1:]), wide / 2
    waist, ring = max(r - 0.35, d / 2 + 0.2), min(0.6, deep * 0.12)
    # Moleteado hasta el diámetro del agujero, no más: al meterlo se funde en el plástico y no debe contar como choque.
    teeth = [(rr * math.cos(i * math.pi / 14), rr * math.sin(i * math.pi / 14)) for i in range(28) for rr in ((r if i % 2 else r - 0.18),)]
    band = (deep - ring) * 0.36
    body = _old("cylinder", deep, 1, d=2 * waist)
    for z in (deep - ring - band, deep * 0.12):
        body += Solid.extrude(old.outline(teeth), Vector(0, 0, band)).moved(Location((0, 0, z)))
    body += _old("cylinder", ring, 1, d=wide).moved(Location((0, 0, deep - ring)))
    out = (body - _old("cylinder", deep, 1, d=d)).moved(Location((0, 0, -deep)))

    def say(face: Any) -> tuple[str, ...]:
        box = face.bounding_box()
        if box.max.Z - box.min.Z < 1e-6:
            return ("start",) if abs(box.min.Z) < 1e-6 else ("end",) if abs(box.min.Z + deep) < 1e-6 else ("sides",)
        return ("bore",) if math.isclose(getattr(face, "radius", None) or 0.0, d / 2, abs_tol=1e-6) else ("sides",)

    return Drawn(out.solids()[0], names=say)


@shape("washer", "Arandela plana comprada", [SCREW], "arandela = add washer M4 at [0, 0, 0]", {"start": "la base", "end": "la de arriba", "sides": "el canto", "bore": "el agujero"})
def washer(a: Any, h: float, k: int) -> Drawn:
    inner, outer, high = _of(WASHER, a.size, "arandela")
    out = _old("cylinder", high, 1, d=outer) - _old("cylinder", high, 1, d=inner)
    return Drawn(out.solids()[0], names=_ring(high, inner / 2))


def _ring(high: float, bore: float) -> Callable[[Any], tuple[str, ...]]:
    def say(face: Any) -> tuple[str, ...]:
        box = face.bounding_box()
        if box.max.Z - box.min.Z < 1e-6:
            return ("start",) if abs(box.min.Z) < 1e-6 else ("end",)
        return ("bore",) if math.isclose(getattr(face, "radius", None) or 0.0, bore, abs_tol=1e-6) else ("sides",)

    return say
