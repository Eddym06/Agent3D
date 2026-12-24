"""Engranajes: rueda recta de perfil de evolvente, corona interior y cremallera.

El flanco de cada diente es la evolvente exacta del círculo base, aproximada por tramos rectos que se apartan de ella menos que `TOL` mm,
siempre del lado en que el diente queda más estrecho: así dos ruedas engranadas no se muerden. En la rueda, por debajo del círculo base el
flanco baja en recta hasta el fondo; la punta y el fondo son arcos exactos. En la cremallera los flancos son rectos y no hay aproximación.
Es geometría para prototipos: no se comprueba ninguna norma ni la resistencia, la carga o el desgaste del diente.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from build123d import Edge, Face, Plane, Solid, Vector, Wire

from ...retouch import solid
from ..body import _inner_point
from ..engine import Drawn
from ..evaluate import Wrong
from ..registry import Field, func, shape
from ..units import ANGLE, LENGTH, NONE, Q, kind

TOL = 0.005  # mm: lo que se aparta como mucho cada tramo recto de la evolvente exacta
ADDENDUM, DEDENDUM = 1.0, 1.25  # En módulos: lo que sube la punta y lo que baja el fondo
MIN_TEETH, MAX_TEETH = 4, 200
FACES = {"start": "la base, donde se apoya", "end": "la cara de arriba (en un corte, el fondo)", "sides": "los flancos, las puntas y el fondo entre dientes", "bore": "la pared del agujero del eje"}


def _num(v: float) -> str:
    return f"{v:.4g}".replace(".", ",")


def _inv(angle: float) -> float:
    """Función de evolvente: tan(angle) − angle. Es lo que gira el radio al subir por la evolvente."""
    return math.tan(angle) - angle


def _pressure(radius: float, base: float) -> float:
    """El ángulo de presión a esa altura: el de la evolvente que pasa por ese radio."""
    return math.acos(max(-1.0, min(1.0, base / radius)))


def _angle_of_involute(target: float) -> float:
    """El ángulo cuya función de evolvente vale `target`, entre 0 y 90°."""
    low, high = 0.0, math.pi / 2 - 1e-6
    if target >= _inv(high):
        return high
    for _ in range(80):
        middle = (low + high) / 2
        if _inv(middle) < target:
            low = middle
        else:
            high = middle
    return (low + high) / 2


@dataclass(frozen=True)
class Wheel:
    """Una rueda vista de frente: sus círculos y la media cuña de sus dientes a cada altura, en radianes."""

    module: float
    teeth: int
    pressure: float  # en radianes
    gap: float
    shift: float
    pitch: float
    base: float
    tip: float
    root: float
    half_pitch: float
    half_base: float
    half_tip: float
    half_root: float
    start: float  # El primer radio del que sale la evolvente: el base, o el fondo si es mayor

    @property
    def step(self) -> float:
        return 2 * math.pi / self.teeth


def _half_pitch(module: float, teeth: int, alpha: float, gap: float, shift: float) -> float:
    """La media cuña del diente en el círculo de paso."""
    return (math.pi / 2 + 2 * shift * math.tan(alpha)) / teeth - gap / (module * teeth)


def _half_tip(module: float, teeth: int, alpha: float, gap: float, shift: float) -> float:
    """La media cuña de la punta: si es 0 o menos, el diente se acaba antes de su altura."""
    base = module * teeth / 2 * math.cos(alpha)
    return _half_pitch(module, teeth, alpha, gap, shift) + _inv(alpha) - _inv(_pressure(module * (teeth / 2 + ADDENDUM + shift), base))


def _half_root(module: float, teeth: int, alpha: float, gap: float, shift: float) -> float:
    """La media cuña del diente en el fondo: la del círculo base si el fondo queda por dentro de él."""
    base, root = module * teeth / 2 * math.cos(alpha), module * (teeth / 2 - DEDENDUM + shift)
    return _half_pitch(module, teeth, alpha, gap, shift) + _inv(alpha) - (0.0 if base >= root else _inv(_pressure(root, base)))


def _fits(module: float, teeth: int, alpha: float, gap: float, shift: float) -> bool:
    """¿Ese desplazamiento da un diente con evolvente, grosor, punta y hueco en el fondo?"""
    base, pitch = module * teeth / 2 * math.cos(alpha), module * teeth / 2
    tip, root = module * (teeth / 2 + ADDENDUM + shift), module * (teeth / 2 - DEDENDUM + shift)
    return (pitch * _half_pitch(module, teeth, alpha, gap, shift) > 0 and tip > max(base, root) + 1e-4 * module
            and tip * 2 * _half_tip(module, teeth, alpha, gap, shift) > 1e-4 and root * (2 * math.pi / teeth - 2 * _half_root(module, teeth, alpha, gap, shift)) > 1e-4)


def _floor(teeth: int, alpha: float) -> float:
    """El desplazamiento por debajo del cual la punta del diente queda dentro del círculo base y no hay evolvente."""
    return (teeth / 2) * (math.cos(alpha) - 1) - ADDENDUM


def _least(teeth: int, alpha: float) -> float:
    """El menor desplazamiento con el que aún hay diente: el que evita el socavado, o menos si sobra."""
    return max(ADDENDUM - teeth * math.sin(alpha) ** 2 / 2, _floor(teeth, alpha) + 2e-4, -math.pi / (4 * math.tan(alpha)) + 1e-5)


def _until(ok: Callable[[float], bool], low: float, high: float) -> float:
    """El punto donde `ok` deja de valer, sabiendo que vale en `low` y no vale en `high`."""
    for _ in range(60):
        middle = (low + high) / 2
        if ok(middle):
            low = middle
        else:
            high = middle
    return low


def _first_teeth(alpha: float) -> int:
    """Con qué número de dientes y el menor desplazamiento posible aún hay diente."""
    return next((teeth for teeth in range(MIN_TEETH, MAX_TEETH + 1) if _fits(1.0, teeth, alpha, 0.0, _least(teeth, alpha))), MAX_TEETH)


def wheel(module: float, teeth: int, pressure: float, gap: float, shift: float) -> Wheel:
    """Las medidas de la rueda, o `Wrong` si ese diente no se puede dibujar sin socavarse, cruzarse o desaparecer."""
    alpha = math.radians(pressure)
    if not 0.5 <= pressure <= 80.0:
        raise Wrong(f"el ángulo de presión de {_num(pressure)}° no vale.", "Tiene que quedar entre 0,5 y 80 grados.")
    if not MIN_TEETH <= teeth <= MAX_TEETH:
        raise Wrong(f"una rueda lleva de {MIN_TEETH} a {MAX_TEETH} dientes, y se piden {teeth}.")
    if gap < 0:
        raise Wrong(f"la holgura de {_num(gap)} mm es negativa: los dientes se tocarían más que sin ella.", "Pon `gap` a 0 o más.")
    pitch, base = module * teeth / 2, module * teeth / 2 * math.cos(alpha)
    tip, root = module * (teeth / 2 + ADDENDUM + shift), module * (teeth / 2 - DEDENDUM + shift)
    thin, floor, need, low = -math.pi / (4 * math.tan(alpha)), _floor(teeth, alpha), ADDENDUM - teeth * math.sin(alpha) ** 2 / 2, _least(teeth, alpha)
    if not _fits(module, teeth, alpha, 0.0, low):
        raise Wrong(f"con {teeth} dientes y {_num(pressure)}° no hay rueda: no queda diente con evolvente ni con el desplazamiento que evita el socavado.",
                    f"Usa al menos {_first_teeth(alpha)} dientes con {_num(pressure)}° de presión.")
    if shift <= thin:
        raise Wrong(f"con {_num(shift)} de desplazamiento el diente no tiene grosor en el círculo de paso.", f"Sube `shift` por encima de {_num(thin)}.")
    if shift <= floor:
        raise Wrong(f"con {_num(shift)} de desplazamiento la punta de los dientes queda por dentro del círculo base: no hay evolvente.", f"Sube `shift` por encima de {_num(floor)}.")
    room = module * (math.pi / 2 + 2 * shift * math.tan(alpha))
    if gap >= room:
        raise Wrong(f"con {_num(gap)} mm de holgura el diente desaparece en el círculo de paso: ahí queda en {_num(room - gap)} mm.", f"Baja `gap` por debajo de {_num(room)} mm.")
    if shift < need - 1e-9:
        raise Wrong(f"con {teeth} dientes y {_num(pressure)}° de presión el diente quedaría socavado: la evolvente no llega al fondo.",
                    f"Sube `shift` a {_num(need)} (desplazamiento de perfil, en módulos) o usa al menos {math.ceil(2 * ADDENDUM / math.sin(alpha) ** 2 - 1e-9)} dientes.")
    if not _fits(module, teeth, alpha, gap, shift):
        what = "el diente acaba en punta antes de su altura" if tip * 2 * _half_tip(module, teeth, alpha, gap, shift) <= 1e-4 else "los dientes se tocan en el fondo"
        hint = f"Baja `shift` a {_num(_until(lambda s: _fits(module, teeth, alpha, gap, s), low, shift))} o menos."
        if _fits(module, teeth, alpha, 0.0, shift):
            hint = f"Baja `gap` por debajo de {_num(_until(lambda g: _fits(module, teeth, alpha, g, shift), 0.0, gap))} mm, o `shift` a {_num(_until(lambda s: _fits(module, teeth, alpha, gap, s), low, shift))} o menos."
        raise Wrong(f"{what}: con {_num(shift)} de desplazamiento y {_num(gap)} mm de holgura el perfil se cruzaría.", hint)
    half_base = _half_pitch(module, teeth, alpha, gap, shift) + _inv(alpha)
    start = max(base, root)
    return Wheel(module, teeth, alpha, gap, shift, pitch, base, tip, root, _half_pitch(module, teeth, alpha, gap, shift), half_base,
                 half_base - _inv(_pressure(tip, base)), half_base - _inv(_pressure(start, base)), start)


def _rolls(first: float, last: float, base: float, tol: float) -> list[float]:
    """Los valores del parámetro de la evolvente que la aproximan con tramos rectos de flecha menor que `tol`."""
    def point(t: float) -> tuple[float, float]:
        return base * (math.cos(t) + t * math.sin(t)), base * (math.sin(t) - t * math.cos(t))

    def gap(a: float, b: float) -> float:
        """La flecha del tramo recto: lo más que se aparta de él la evolvente. Cerca del círculo base la curva es muy cerrada, así que se mira en tres puntos."""
        (x0, y0), (x1, y1) = point(a), point(b)
        dx, dy, size = x1 - x0, y1 - y0, math.hypot(x1 - x0, y1 - y0)
        if size < 1e-12:
            return 0.0
        out = 0.0
        for k in (0.25, 0.5, 0.75):
            xm, ym = point(a + (b - a) * k)
            out = max(out, abs((xm - x0) * dy - (ym - y0) * dx) / size)
        return out

    out, todo = [first], [(first, last, 0)]
    while todo:
        a, b, depth = todo.pop()
        if depth >= 30 or gap(a, b) <= tol:
            out.append(b)
            continue
        middle = (a + b) / 2
        todo += [(middle, b, depth + 1), (a, middle, depth + 1)]
    return out


def outline(wheel: Wheel, tol: float = TOL) -> Wire:
    """El contorno de la rueda: por diente, el fondo, el flanco que sube, la punta, el flanco que baja y la vuelta al fondo."""
    def polar(radius: float, angle: float) -> Vector:
        return Vector(radius * math.cos(angle), radius * math.sin(angle), 0)

    def turn(point: Vector, angle: float) -> Vector:
        c, s = math.cos(angle), math.sin(angle)
        return Vector(point.X * c - point.Y * s, point.X * s + point.Y * c, 0)

    rolls = _rolls(math.tan(_pressure(wheel.start, wheel.base)), math.tan(_pressure(wheel.tip, wheel.base)), wheel.base, tol)
    flank = [Vector(wheel.base * (math.cos(t) + t * math.sin(t)), wheel.base * (math.sin(t) - t * math.cos(t)), 0) for t in rolls]
    mirror = [Vector(p.X, -p.Y, 0) for p in flank]
    edges: list[Any] = []
    for i in range(wheel.teeth):
        middle = i * wheel.step
        if wheel.root < wheel.base - 1e-12:
            edges.append(Edge.make_line(polar(wheel.root, middle - wheel.half_root), polar(wheel.start, middle - wheel.half_base)))
        edges += [Edge.make_line(turn(p, middle - wheel.half_base), turn(q, middle - wheel.half_base)) for p, q in zip(flank, flank[1:], strict=False)]
        edges.append(Edge.make_circle(wheel.tip, Plane((0, 0, 0)), math.degrees(middle - wheel.half_tip), math.degrees(middle + wheel.half_tip)))
        edges += [Edge.make_line(turn(p, middle + wheel.half_base), turn(q, middle + wheel.half_base)) for p, q in zip(mirror[::-1], mirror[-2::-1], strict=False)]
        if wheel.root < wheel.base - 1e-12:
            edges.append(Edge.make_line(polar(wheel.start, middle + wheel.half_base), polar(wheel.root, middle + wheel.half_root)))
        edges.append(Edge.make_circle(wheel.root, Plane((0, 0, 0)), math.degrees(middle + wheel.half_root), math.degrees(middle + wheel.step - wheel.half_root)))
    return Wire(edges)


def body_of(wheel: Wheel, high: float, direction: int, bore: float | None, tol: float = TOL) -> Any:
    """La rueda levantada `high` mm hacia `direction` (1 o −1), con su agujero, si lo lleva."""
    wire = outline(wheel, tol)
    try:
        face = Face(wire)
        face = face if face.normal_at().Z > 0 else -face
        body = Solid.extrude(face, Vector(0, 0, direction * high))
        if bore is not None:
            low = min(0.0, direction * high) - 1.0
            body = solid.cut(body, Solid.make_cylinder(bore / 2, high + 2.0, Plane((0, 0, low))))
    except Exception as exc:
        raise Wrong("ese engranaje no da un sólido sano.", "Revisa el módulo, los dientes, el ángulo de presión y la holgura.") from exc
    if not solid._ok(body):
        raise Wrong("ese engranaje no da un sólido sano.", "Revisa el módulo, los dientes, el ángulo de presión y la holgura.")
    return body


# --- Corona interior ---------------------------------------------------------------------------------


@dataclass(frozen=True)
class Ring:
    """Una corona interior vista de frente: los dientes miran al centro; la punta es el círculo de dentro y el fondo el de fuera."""

    module: float
    teeth: int
    pressure: float  # en radianes
    gap: float
    pitch: float
    base: float
    tip: float  # El de dentro: donde acaba el diente
    root: float  # El de fuera: el fondo entre dientes
    outer: float  # El diámetro de fuera de la corona
    half_pitch: float
    half_tip: float
    half_root: float

    @property
    def step(self) -> float:
        return 2 * math.pi / self.teeth


def ring(module: float, teeth: int, pressure: float, gap: float, outer: float) -> Ring:
    """Las medidas de la corona interior, o `Wrong` si ese diente no se puede dibujar."""
    alpha = math.radians(pressure)
    if not 0.5 <= pressure <= 80.0:
        raise Wrong(f"el ángulo de presión de {_num(pressure)}° no vale.", "Tiene que quedar entre 0,5 y 80 grados.")
    if not MIN_TEETH <= teeth <= MAX_TEETH:
        raise Wrong(f"una corona lleva de {MIN_TEETH} a {MAX_TEETH} dientes, y se piden {teeth}.")
    if gap < 0:
        raise Wrong(f"la holgura de {_num(gap)} mm es negativa: los dientes se tocarían más que sin ella.", "Pon `gap` a 0 o más.")
    pitch, base = module * teeth / 2, module * teeth / 2 * math.cos(alpha)
    tip, root = pitch - ADDENDUM * module, pitch + DEDENDUM * module
    if tip <= base + 1e-4 * module:
        raise Wrong(f"con {teeth} dientes la punta de la corona queda por dentro del círculo base: la evolvente no llega tan adentro.",
                    f"Usa al menos {math.ceil(2 * ADDENDUM / (1 - math.cos(alpha)) - 1e-9)} dientes con {_num(pressure)}° de presión.")
    if outer <= 2 * root:
        raise Wrong(f"el diámetro de fuera Ø{_num(outer)} mm no deja pared: el fondo de los dientes está a Ø{_num(2 * root)} mm.", f"Usa `outer` mayor que Ø{_num(2 * root)} mm.")
    half_pitch = math.pi / (2 * teeth) - gap / (module * teeth)
    half_tip = half_pitch - _inv(alpha) + _inv(_pressure(tip, base))
    half_root = half_pitch - _inv(alpha) + _inv(_pressure(root, base))
    room = module * (math.pi / 2 - teeth * (_inv(alpha) - _inv(_pressure(tip, base))))
    if half_pitch * 2 * pitch <= 0 or half_tip * 2 * tip <= 1e-4:
        raise Wrong(f"con {_num(gap)} mm de holgura el diente de la corona desaparece en la punta: ahí queda en {_num(half_tip * 2 * tip)} mm.", f"Baja `gap` por debajo de {_num(room)} mm.")
    if 2 * half_root >= 2 * math.pi / teeth:
        floor_gap = module * (teeth * (_inv(_pressure(root, base)) - _inv(alpha)) - math.pi / 2)
        raise Wrong(f"los dientes se tocan en el fondo: con {_num(gap)} mm de holgura no queda hueco entre uno y otro.", f"Sube `gap` por encima de {_num(floor_gap + 1e-4)} mm.")
    return Ring(module, teeth, alpha, gap, pitch, base, tip, root, outer, half_pitch, half_tip, half_root)


def ring_outline(crown: Ring, tol: float = TOL) -> Wire:
    """El contorno del hueco de la corona: por diente, la punta, el flanco que sube, el fondo y el flanco que baja.
    Los tramos rectos llevan media tolerancia hacia el diente, para que el diente nunca quede más gordo que la evolvente exacta."""
    def rot(point: tuple[float, float], angle: float) -> Vector:
        c, s = math.cos(angle), math.sin(angle)
        return Vector(point[0] * c - point[1] * s, point[0] * s + point[1] * c, 0)

    rolls = _rolls(math.tan(_pressure(crown.tip, crown.base)), math.tan(_pressure(crown.root, crown.base)), crown.base, tol / 2)
    points: list[tuple[float, float]] = []
    for i, t in enumerate(rolls):
        x, y = crown.base * (math.cos(t) + t * math.sin(t)), crown.base * (math.sin(t) - t * math.cos(t))
        if 0 < i < len(rolls) - 1:
            x, y = x + tol / 2 * math.sin(t), y - tol / 2 * math.cos(t)
        points.append((x, y))
    edges: list[Any] = []
    for k in range(crown.teeth):
        middle = k * crown.step
        edges.append(Edge.make_circle(crown.tip, Plane((0, 0, 0)), math.degrees(middle - crown.half_tip), math.degrees(middle + crown.half_tip)))
        going_up = middle + crown.half_pitch - _inv(crown.pressure)
        edges += [Edge.make_line(rot(p, going_up), rot(q, going_up)) for p, q in zip(points, points[1:], strict=False)]
        edges.append(Edge.make_circle(crown.root, Plane((0, 0, 0)), math.degrees(middle + crown.half_root), math.degrees(middle + crown.step - crown.half_root)))
        coming_down = middle + crown.step - crown.half_pitch + _inv(crown.pressure)
        edges += [Edge.make_line(rot((p[0], -p[1]), coming_down), rot((q[0], -q[1]), coming_down)) for p, q in zip(points[::-1], points[-2::-1], strict=False)]
    return Wire(edges)


def crown_body(crown: Ring, high: float, direction: int, tol: float = TOL) -> Any:
    """La corona levantada `high` mm hacia `direction`: un disco fuera y el hueco dentado quitado de dentro."""
    wire = ring_outline(crown, tol)
    try:
        face = Face(wire)
        face = face if face.normal_at().Z > 0 else -face
        hole = Solid.extrude(face, Vector(0, 0, high + 2.0)).moved(Plane((0, 0, min(0.0, direction * high) - 1.0)).location)
        body = solid.cut(Solid.make_cylinder(crown.outer / 2, high, Plane((0, 0, min(0.0, direction * high)))), hole)
    except Exception as exc:
        raise Wrong("esa corona no da un sólido sano.", "Revisa el módulo, los dientes, el ángulo de presión y la holgura.") from exc
    if not solid._ok(body):
        raise Wrong("esa corona no da un sólido sano.", "Revisa el módulo, los dientes, el ángulo de presión y la holgura.")
    return body


# --- Cremallera --------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Rack:
    """Una cremallera vista de frente: la línea de paso es el eje X, los dientes suben hacia +Y y el cuerpo baja hacia −Y."""

    module: float
    teeth: int
    pressure: float  # en radianes
    gap: float
    back: float  # Lo que baja el cuerpo por debajo del fondo de los dientes
    length: float
    half: float  # Media anchura del diente en la línea de paso
    top: float  # Altura de la punta: +un módulo
    floor: float  # Altura del fondo: −1,25 módulos
    tip_half: float  # Media anchura de la punta
    root_half: float  # Media anchura en el fondo

    @property
    def pitch(self) -> float:
        return math.pi * self.module


def rack(module: float, teeth: int, pressure: float, gap: float, back: float) -> Rack:
    """Las medidas de la cremallera, o `Wrong` si ese diente no se puede dibujar."""
    alpha = math.radians(pressure)
    if not 0.5 <= pressure <= 80.0:
        raise Wrong(f"el ángulo de presión de {_num(pressure)}° no vale.", "Tiene que quedar entre 0,5 y 80 grados.")
    if not 1 <= teeth <= MAX_TEETH:
        raise Wrong(f"una cremallera lleva de 1 a {MAX_TEETH} dientes, y se piden {teeth}.")
    if gap < 0:
        raise Wrong(f"la holgura de {_num(gap)} mm es negativa: los dientes se tocarían más que sin ella.", "Pon `gap` a 0 o más.")
    pitch = math.pi * module
    half = (pitch / 2 - gap) / 2
    if half <= 0:
        raise Wrong(f"con {_num(gap)} mm de holgura el diente desaparece en la línea de paso.", f"Baja `gap` por debajo de {_num(pitch / 2)} mm.")
    tip_half, root_half = half - ADDENDUM * module * math.tan(alpha), half + DEDENDUM * module * math.tan(alpha)
    if tip_half * 2 <= 1e-4:
        room, least = module * (math.pi / 2 - 2 * ADDENDUM * math.tan(alpha)), math.degrees(math.atan(math.pi / 4))
        raise Wrong(f"el diente de la cremallera acaba en punta: con {_num(pressure)}° de presión y {_num(gap)} mm de holgura la punta mide {_num(tip_half * 2)} mm.",
                    f"Baja `gap` por debajo de {_num(room)} mm." if room > 0 else f"Con {_num(pressure)}° los flancos se inclinan más que el diente: baja el ángulo de presión por debajo de {_num(least)}°.")
    if root_half >= pitch / 2:
        need = 2 * (DEDENDUM * module * math.tan(alpha) - pitch / 4)
        raise Wrong(f"los dientes se tocan en el fondo: con {_num(gap)} mm de holgura no queda hueco entre uno y otro.", f"Sube `gap` por encima de {_num(need)} mm, o baja el ángulo de presión.")
    return Rack(module, teeth, alpha, gap, back, teeth * pitch, half, ADDENDUM * module, -DEDENDUM * module, tip_half, root_half)


def rack_outline(bar: Rack) -> Wire:
    """El contorno de la cremallera: el cuerpo de abajo y, encima, los dientes con sus flancos rectos."""
    half = bar.length / 2
    low = bar.floor - bar.back
    points = [(-half, low), (-half, bar.floor)]
    for k in range(bar.teeth):
        middle = -half + (k + 0.5) * bar.pitch
        points += [(middle - bar.root_half, bar.floor), (middle - bar.tip_half, bar.top), (middle + bar.tip_half, bar.top), (middle + bar.root_half, bar.floor)]
    points += [(half, bar.floor), (half, low)]
    edges = [Edge.make_line(Vector(a[0], a[1], 0), Vector(b[0], b[1], 0)) for a, b in zip(points, [*points[1:], points[0]], strict=True)]
    return Wire(edges)


def rack_body(bar: Rack, high: float, direction: int) -> Any:
    """La cremallera levantada `high` mm hacia `direction`."""
    try:
        face = Face(rack_outline(bar))
        face = face if face.normal_at().Z > 0 else -face
        body = Solid.extrude(face, Vector(0, 0, direction * high))
    except Exception as exc:
        raise Wrong("esa cremallera no da un sólido sano.", "Revisa el módulo, los dientes, el ángulo de presión y la holgura.") from exc
    if not solid._ok(body):
        raise Wrong("esa cremallera no da un sólido sano.", "Revisa el módulo, los dientes, el ángulo de presión y la holgura.")
    return body


def _names(high: float, direction: int, bore: float | None, outer: float | None, root: float) -> Callable[[Any], tuple[str, ...]]:
    """start y end en las caras planas, bore en la pared del agujero, outer en la de fuera de la corona y sides en lo demás."""
    def names(face: Any) -> tuple[str, ...]:
        if face.geom_type.name == "PLANE":
            z = float(face.center().Z)
            if abs(z) < 1e-6:
                return ("start",)
            if abs(z - direction * high) < 1e-6:
                return ("end",)
        if face.geom_type.name == "CYLINDER" and (bore is not None or outer is not None):
            spot = _inner_point(face)
            radius = math.hypot(spot.X, spot.Y)
            if outer is not None and abs(radius - outer / 2) < abs(radius - root):
                return ("outer", "sides")
            if bore is not None and abs(radius - bore / 2) < abs(radius - root):
                return ("bore",)
        return ("sides",)

    return names


@shape("gear", "Engranaje de evolvente para prototipos: el flanco se aparta de la curva menos de 0,005 mm y el diámetro de paso es `module` por `teeth`. "
       "Con `rack` es cremallera, con `internal` corona interior y `shift` evita el socavado", [
    Field("module", "size", "Módulo: el diámetro de paso es el módulo por los dientes", True),
    Field("teeth", "count", "Cuántos dientes", True),
    Field("h", "size", "Ancho: lo que mide de largo el diente. En un corte, sin h atraviesa todo"),
    Field("pressure", "angle", "Ángulo de presión", default=20.0),
    Field("gap", "length", "Holgura: lo que se estrecha cada diente en el círculo de paso, la mitad por cada flanco", default=0.0),
    Field("shift", "number", "Desplazamiento de perfil, en módulos: con pocos dientes evita el socavado", default=0.0),
    Field("bore", "size", "Diámetro del agujero del eje. Sin él, maciza"),
    Field("internal", "flag", "Corona interior: los dientes miran al centro y `outer` es su diámetro de fuera"),
    Field("outer", "size", "Diámetro de fuera de una corona interior"),
    Field("rack", "flag", "Cremallera: la línea de paso es el eje X y los dientes miran a +Y"),
    Field("back", "size", "Cremallera: alto del cuerpo bajo el fondo de los dientes. Sin él, dos módulos"),
], "rueda = add gear module 2 mm teeth 20 h 8 mm bore 6 mm at [0, 0, 0]", {**FACES, "outer": "la pared de fuera de una corona interior"})
def gear(a: Any, h: float, k: int) -> Drawn:
    if a.rack and a.internal:
        raise Wrong("`rack` y `internal` no pueden ir juntos: una cremallera no es una corona.")
    if a.rack:
        if abs(a.shift) > 1e-12 or a.bore is not None or a.outer is not None:
            raise Wrong("una cremallera no lleva `shift`, `bore` ni `outer`.", "Quita esos campos, o quita `rack`.")
        bar = rack(a.module, a.teeth, a.pressure, a.gap, 2 * a.module if a.back is None else a.back)
        return Drawn(rack_body(bar, h, k), names=_names(h, k, None, None, 0.0))
    if a.internal:
        if abs(a.shift) > 1e-12 or a.bore is not None or a.back is not None:
            raise Wrong("una corona interior no lleva `shift`, `bore` ni `back`.", "Quita esos campos, o quita `internal`.")
        if a.outer is None:
            raise Wrong("una corona interior necesita `outer`, su diámetro de fuera.", f"Por ejemplo, outer {_num(a.module * a.teeth + 6 * a.module)} mm.")
        crown = ring(a.module, a.teeth, a.pressure, a.gap, a.outer)
        return Drawn(crown_body(crown, h, k), names=_names(h, k, None, a.outer, crown.root))
    if a.outer is not None or a.back is not None:
        raise Wrong("`outer` es para la corona interior (con `internal`) y `back` para la cremallera (con `rack`).", "Quita el que sobra, o pon `internal` o `rack`.")
    wheel_ = wheel(a.module, a.teeth, a.pressure, a.gap, a.shift)
    if a.bore is not None and a.bore >= 2 * wheel_.root:
        raise Wrong(f"el agujero de Ø{_num(a.bore)} mm no cabe: el fondo de los dientes está a Ø{_num(2 * wheel_.root)} mm.",
                    f"Usa un agujero menor que Ø{_num(2 * wheel_.root)} mm.")
    return Drawn(body_of(wheel_, h, k, a.bore), names=_names(h, k, a.bore, None, wheel_.root))


# --- Distancia entre ejes ----------------------------------------------------------------------------


def _length(q: Any, what: str) -> float:
    if not isinstance(q, Q) or (q.d != LENGTH and not (q.v == 0 and q.d == NONE)):
        raise Wrong(f"{what} tiene que ser una longitud, no {kind(q.d) if isinstance(q, Q) else 'un texto'}.")
    return float(q.v)


def _whole(q: Any, what: str) -> int:
    if not isinstance(q, Q) or q.d != NONE or abs(q.v - round(q.v)) > 1e-9 or not MIN_TEETH <= round(q.v) <= MAX_TEETH:
        raise Wrong(f"{what} tiene que ser un número entero de {MIN_TEETH} a {MAX_TEETH}.")
    return round(q.v)


def _plain(q: Any, what: str) -> float:
    if not isinstance(q, Q) or q.d != NONE:
        raise Wrong(f"{what} tiene que ser un número sin unidad.")
    return float(q.v)


def _degrees(q: Any, what: str) -> float:
    if not isinstance(q, Q) or q.d != ANGLE:
        raise Wrong(f"{what} tiene que ser un ángulo, como 20 deg.")
    return float(q.v)


def _distance(module: float, first: int, second: int, alpha: float, shift: float) -> float | None:
    """La distancia de trabajo con ese desplazamiento total; None si no hay ángulo de trabajo."""
    nominal = module * (first + second) / 2
    if abs(shift) < 1e-12:
        return nominal
    target = _inv(alpha) + 2 * math.tan(alpha) * shift / (first + second)
    if target <= 0:
        return None
    return nominal * math.cos(alpha) / math.cos(_angle_of_involute(target))


def _clear(module: float, first: int, second: int, alpha: float, shift_a: float, shift_b: float) -> float:
    """Lo que sobra entre la punta de una rueda y el fondo de la otra; si es 0 o menos, se cortan."""
    distance = _distance(module, first, second, alpha, shift_a + shift_b)
    if distance is None:
        return -1.0
    tip_a, root_a = module * (first / 2 + ADDENDUM + shift_a), module * (first / 2 - DEDENDUM + shift_a)
    tip_b, root_b = module * (second / 2 + ADDENDUM + shift_b), module * (second / 2 - DEDENDUM + shift_b)
    return min(distance - tip_a - root_b, distance - tip_b - root_a)


@func("axis_distance", "Distancia entre los ejes de dos ruedas exteriores que engranan, con sus desplazamientos de perfil si los llevan", "axis_distance(2 mm, 20, 40)")
def axis_distance(module: Any, first: Any, second: Any, shift_a: Any = Q(0.0), shift_b: Any = Q(0.0), pressure: Any = Q(20.0, ANGLE)) -> Q:
    size = _length(module, "el módulo")
    if size <= 0:
        raise Wrong("el módulo tiene que ser mayor que 0.")
    teeth_a, teeth_b = _whole(first, "los dientes de la primera rueda"), _whole(second, "los dientes de la segunda rueda")
    alpha = math.radians(_degrees(pressure, "el ángulo de presión"))
    x_a, x_b = _plain(shift_a, "el desplazamiento de la primera rueda"), _plain(shift_b, "el desplazamiento de la segunda rueda")
    wheel(size, teeth_a, math.degrees(alpha), 0.0, x_a)
    wheel(size, teeth_b, math.degrees(alpha), 0.0, x_b)
    distance = _distance(size, teeth_a, teeth_b, alpha, x_a + x_b)
    if distance is None:
        raise Wrong(f"con {_num(x_a + x_b)} de desplazamiento entre las dos no hay ángulo de trabajo: los dientes se atraviesan.", "Sube el desplazamiento o ponlo a 0.")
    if (room := _clear(size, teeth_a, teeth_b, alpha, x_a, x_b)) <= 0:
        low, high = 0.0, 1.0
        for _ in range(60):
            middle = (low + high) / 2
            if _clear(size, teeth_a, teeth_b, alpha, x_a * middle, x_b * middle) > 1e-6:
                low = middle
            else:
                high = middle
        raise Wrong(f"a {_num(distance)} mm la punta de una rueda toca el fondo de la otra: se cortan {_num(-room)} mm.",
                    f"Baja los desplazamientos: con {_num(x_a * low)} y {_num(x_b * low)} queda holgura.")
    return Q(distance, LENGTH)
