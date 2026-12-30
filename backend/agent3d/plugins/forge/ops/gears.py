"""Engranajes: rueda de perfil de evolvente (recta, helicoidal o en espiga), corona interior, cremallera y cónico recto.

El flanco de cada diente es una sola curva que pasa por puntos exactos de la evolvente del círculo base y se aparta de ella menos que `TOL` mm:
una cara por flanco, que se calcula y se ve mejor que muchos tramos rectos. En la rueda, por debajo del círculo base el flanco baja en recta
hasta el fondo; la punta y el fondo son arcos exactos. En la cremallera los flancos son rectos y no hay aproximación.
En un helicoidal el mismo contorno gira al subir: `module` y `pressure` son los del plano de giro, así que las distancias entre ejes no cambian.
El cónico lleva evolvente esférica: dos ruedas con el mismo vértice engranan con relación exacta, igual que dos rectas con ejes paralelos.
Es geometría para prototipos: no se comprueba ninguna norma ni la resistencia, la carga o el desgaste del diente.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from build123d import Axis, Edge, Face, Location, Plane, Shape, Solid, Vector, Wire
from nanocct.BRepBuilderAPI import BRepBuilderAPI_Sewing

from ...retouch import solid
from ...retouch.build import _boolean
from ..body import _inner_point
from ..engine import Drawn
from ..evaluate import Wrong
from ..registry import Field, func, shape
from ..units import ANGLE, LENGTH, NONE, Q, kind

TOL = 0.002  # mm: lo que se aparta como mucho el flanco de la evolvente exacta, medido en las pruebas hasta módulo 10
KNOTS = 12  # Tramos entre los puntos exactos por los que pasa cada flanco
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


def _flank(first: float, last: float, base: float) -> list[tuple[float, float]]:
    """Puntos exactos de la evolvente que sale del eje X, de un ángulo de presión a otro. A pasos iguales del ángulo que se desenrolla:
    así hay más puntos cerca del círculo base, donde la curva es más cerrada."""
    low, high = math.tan(first), math.tan(last)
    rolls = [low + (high - low) * i / KNOTS for i in range(KNOTS + 1)]
    return [(base * (math.cos(t) + t * math.sin(t)), base * (math.sin(t) - t * math.cos(t))) for t in rolls]


def _curve(points: list[tuple[float, float]], angle: float) -> Any:
    """El flanco girado a su sitio, en una sola curva."""
    c, s = math.cos(angle), math.sin(angle)
    return Edge.make_spline([Vector(x * c - y * s, x * s + y * c, 0) for x, y in points])


def outline(wheel: Wheel) -> Wire:
    """El contorno de la rueda: por diente, el fondo, el flanco que sube, la punta, el flanco que baja y la vuelta al fondo."""
    def polar(radius: float, angle: float) -> Vector:
        return Vector(radius * math.cos(angle), radius * math.sin(angle), 0)

    flank = _flank(_pressure(wheel.start, wheel.base), _pressure(wheel.tip, wheel.base), wheel.base)
    mirror = [(x, -y) for x, y in flank[::-1]]
    edges: list[Any] = []
    for i in range(wheel.teeth):
        middle = i * wheel.step
        if wheel.root < wheel.base - 1e-12:
            edges.append(Edge.make_line(polar(wheel.root, middle - wheel.half_root), polar(wheel.start, middle - wheel.half_base)))
        edges.append(_curve(flank, middle - wheel.half_base))
        edges.append(Edge.make_circle(wheel.tip, Plane((0, 0, 0)), math.degrees(middle - wheel.half_tip), math.degrees(middle + wheel.half_tip)))
        edges.append(_curve(mirror, middle + wheel.half_base))
        if wheel.root < wheel.base - 1e-12:
            edges.append(Edge.make_line(polar(wheel.start, middle + wheel.half_base), polar(wheel.root, middle + wheel.half_root)))
        edges.append(Edge.make_circle(wheel.root, Plane((0, 0, 0)), math.degrees(middle + wheel.half_root), math.degrees(middle + wheel.step - wheel.half_root)))
    return Wire(edges)


def _sewn(faces: list[Any]) -> Any:
    """Un sólido con esas caras, cosidas por sus bordes comunes. Construir así una rueda cuesta una fracción de cortarla o sumarla."""
    job = BRepBuilderAPI_Sewing(1e-5)
    for f in faces:
        job.Add(f.wrapped)
    job.Perform()
    shell = Shape.cast(job.SewedShape())
    if job.NbFreeEdges() or len(shell.shells()) != 1 or len(shell.faces()) != len(faces):
        raise ValueError("las caras no cierran")
    body = Solid(shell.shells()[0])
    return body if body.volume > 0 else Solid(shell.shells()[0].wrapped.Reversed())


def _wall(radius: float, high: float, direction: int = 1, turn: float = 360) -> Any:
    """La pared de un cilindro. Su eje mira siempre a +z: las uniones que se apoyan en ella toman de ahí su sentido."""
    bar = Solid.make_cylinder(radius, high, Plane((0, 0, min(0.0, direction * high))), turn)
    return next(f for f in bar.faces() if f.geom_type.name == "CYLINDER")


def _raise(wire: Wire, high: float, direction: int, helix: float, radius: float, double: bool, round_: float | None = None, outside: bool = False) -> Any:
    """El contorno levantado. Con `helix` (grados en el radio `radius`, positivo a derechas) gira al subir; `double` vuelve a mitad de altura.
    `round_` es el radio de un cilindro del mismo eje: un agujero o, con `outside`, la pared de fuera y entonces el contorno es el hueco."""
    circle = Wire([Edge.make_circle(round_)]) if round_ is not None else None

    def flat(outline: Wire, ring: Wire | None) -> Any:
        if ring is None:
            return Face(outline)
        return Face(ring, [outline]) if outside else Face(outline, [ring])

    face = Face(wire)
    if abs(helix) < 1e-9:
        body = Solid.extrude(face if face.normal_at().Z > 0 else -face, Vector(0, 0, direction * high))
        if circle is None:
            return body
        level = [f for f in body.faces() if f.geom_type.name == "PLANE" and abs(f.normal_at().Z) > 0.5]
        return _sewn([*(f for f in body.faces() if f not in level), _wall(round_, high, direction),
                      *(flat(f.outer_wire(), circle.moved(Location((0, 0, f.center().Z)))) for f in level)])
    part = high / 2 if double else high
    turn = math.degrees(part * math.tan(math.radians(helix)) / radius)
    body = Solid.extrude_linear_with_rotation(face if face.normal_at().Z > 0 else -face, (0, 0, 0), (0, 0, direction * part), turn)
    if not double and round_ is None:
        return body
    ends = {round(abs(float(f.center().Z)) / part): f for f in body.faces() if f.geom_type.name == "PLANE"}
    flanks = [f for f in body.faces() if f.geom_type.name != "PLANE"]
    if len(ends) != 2:
        raise ValueError("faltan las caras de los extremos")
    if double:
        middle = Plane.XY.offset(direction * part)
        flanks += [f.mirror(middle) for f in flanks]
        ends[1] = ends[0].mirror(middle)
    if circle is not None:
        flanks.append(_wall(round_, high, direction))
        ends = {k: flat(f.outer_wire(), circle.moved(Location((0, 0, f.center().Z)))) for k, f in ends.items()}
    return _sewn([*flanks, *ends.values()])


def _helix(angle: float) -> None:
    if abs(angle) > 45:
        raise Wrong(f"una hélice de {_num(angle)}° es demasiado: los dientes casi no empujan.", "Usa entre 10 y 30 grados; con ejes paralelos, 20 va bien.")


def body_of(wheel: Wheel, high: float, direction: int, bore: float | None, helix: float = 0.0, double: bool = False) -> Any:
    """La rueda levantada `high` mm hacia `direction` (1 o −1), con su agujero, si lo lleva."""
    wire = outline(wheel)
    try:
        body = _raise(wire, high, direction, helix, wheel.pitch, double, bore / 2 if bore is not None else None)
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


def ring_outline(crown: Ring) -> Wire:
    """El contorno del hueco de la corona: por diente, la punta, el flanco que sube, el fondo y el flanco que baja."""
    flank = _flank(_pressure(crown.tip, crown.base), _pressure(crown.root, crown.base), crown.base)
    mirror = [(x, -y) for x, y in flank[::-1]]
    edges: list[Any] = []
    for k in range(crown.teeth):
        middle = k * crown.step
        edges.append(Edge.make_circle(crown.tip, Plane((0, 0, 0)), math.degrees(middle - crown.half_tip), math.degrees(middle + crown.half_tip)))
        going_up = middle + crown.half_pitch - _inv(crown.pressure)
        edges.append(_curve(flank, going_up))
        edges.append(Edge.make_circle(crown.root, Plane((0, 0, 0)), math.degrees(middle + crown.half_root), math.degrees(middle + crown.step - crown.half_root)))
        coming_down = middle + crown.step - crown.half_pitch + _inv(crown.pressure)
        edges.append(_curve(mirror, coming_down))
    return Wire(edges)


def crown_body(crown: Ring, high: float, direction: int, helix: float = 0.0, double: bool = False) -> Any:
    """La corona levantada `high` mm hacia `direction`: redonda por fuera y dentada por dentro."""
    wire = ring_outline(crown)
    try:
        body = _raise(wire, high, direction, helix, crown.pitch, double, crown.outer / 2, True)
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


# --- Cónico recto -------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Cone:
    """Una rueda cónica: su vértice está en el eje, a `apex` mm de la base, y todo el diente apunta a él. Ángulos en radianes, medidos desde el eje."""

    module: float  # En el extremo de fuera
    teeth: int
    mate: int
    axes: float  # Ángulo entre los dos ejes
    pressure: float
    gap: float
    width: float  # Largo del diente
    pitch: float  # Ángulo del cono de paso
    base: float
    tip: float
    root: float
    length: float  # Del vértice al extremo de fuera, por el cono de paso
    apex: float
    half_pitch: float  # Media cuña del diente en el cono de paso, en giro alrededor del eje


def cone_angle(teeth: int, mate: int, axes: float) -> float:
    """El ángulo del cono de paso de la primera rueda, para dos ejes que se cruzan a `axes` radianes."""
    return math.atan2(math.sin(axes), mate / teeth + math.cos(axes))


def _climb(angle: float, base: float) -> float:
    """Cuánto gira la evolvente esférica desde el cono base hasta ese ángulo: lo desenrollado, menos lo que se adelanta el punto de tangencia."""
    if angle <= base:
        return 0.0
    rolled = math.acos(max(-1.0, min(1.0, math.cos(angle) / math.cos(base))))
    return rolled / math.sin(base) - math.acos(max(-1.0, min(1.0, math.tan(base) / math.tan(angle))))


def cone(module: float, teeth: int, mate: int, axes: float, pressure: float, gap: float, width: float, back: float) -> Cone:
    """Las medidas de la rueda cónica, o `Wrong` si ese diente no se puede dibujar."""
    alpha, between = math.radians(pressure), math.radians(axes)
    if not 5 <= pressure <= 40:
        raise Wrong(f"el ángulo de presión de {_num(pressure)}° no vale en un cónico.", "Tiene que quedar entre 5 y 40 grados.")
    for n in (teeth, mate):
        if not MIN_TEETH <= n <= MAX_TEETH:
            raise Wrong(f"una rueda cónica lleva de {MIN_TEETH} a {MAX_TEETH} dientes, y se piden {n}.")
    if not 20 <= axes <= 150:
        raise Wrong(f"los ejes a {_num(axes)}° no valen para dos cónicos.", "Tienen que cruzarse a entre 20 y 150 grados; casi siempre son 90.")
    if gap < 0:
        raise Wrong(f"la holgura de {_num(gap)} mm es negativa: los dientes se tocarían más que sin ella.", "Pon `gap` a 0 o más.")
    pitch = cone_angle(teeth, mate, between)
    length = module * teeth / 2 / math.sin(pitch)
    tip, root = pitch + math.atan(ADDENDUM * module / length), pitch - math.atan(DEDENDUM * module / length)
    if tip >= math.radians(88):
        raise Wrong(f"con {teeth} dientes frente a {mate} y ejes a {_num(axes)}° la rueda sale casi plana y no se puede dibujar.", "Baja la relación o el ángulo entre ejes.")
    if root <= math.radians(1):
        raise Wrong(f"con {teeth} dientes frente a {mate} no queda cuerpo bajo los dientes.", "Usa más dientes en esta rueda.")
    if width > length / 2 + 1e-9:
        raise Wrong(f"un diente de {_num(width)} mm de largo llega demasiado cerca del vértice, que está a {_num(length)} mm.", f"Usa `h` de {_num(length / 3)} mm (lo normal, un tercio) y nunca más de {_num(length / 2)} mm.")
    # Socavado: como en una recta con los dientes que tendría el cono abierto
    least = 2 * ADDENDUM / math.sin(alpha) ** 2
    if teeth / math.cos(pitch) < least - 1e-9:
        need = next((n for n in range(teeth, MAX_TEETH + 1) if n / math.cos(cone_angle(n, max(1, round(mate * n / teeth)), between)) >= least), None)
        raise Wrong(f"con {teeth} dientes y {_num(pressure)}° de presión el diente quedaría socavado.",
                    (f"Usa al menos {need} dientes con esa relación" if need else "Usa más dientes") + ", o sube `pressure` a 25 deg.")
    base = math.asin(math.cos(alpha) * math.sin(pitch))
    half = math.pi / (2 * teeth) - gap / (module * teeth)
    if half + _climb(pitch, base) - _climb(tip, base) <= 1e-3 / (module * teeth):
        raise Wrong(f"con {_num(gap)} mm de holgura el diente acaba en punta antes de su altura.", "Baja `gap`.")
    # El fondo del diente en el extremo de fuera queda a `back` de la base.
    apex = back + length * math.cos(pitch) + DEDENDUM * module * math.sin(pitch)
    return Cone(module, teeth, mate, between, alpha, gap, width, pitch, base, tip, root, length, apex, half)


def _blank(c: Cone) -> list[tuple[float, float]]:
    """La silueta de la rueda sin tallar, en radio y altura: base, cono de atrás, punta, frente y centro."""
    def spot(along: float, up: float) -> tuple[float, float]:
        scale = along / c.length
        r, z = along * math.sin(c.pitch), c.apex - along * math.cos(c.pitch)
        return r + up * scale * math.cos(c.pitch), z + up * scale * math.sin(c.pitch)

    low, high = -DEDENDUM * c.module, ADDENDUM * c.module
    heel, toe = c.length, c.length - c.width
    return [(0.0, 0.0), (spot(heel, low)[0], 0.0), spot(heel, low), spot(heel, high), spot(toe, high), spot(toe, low), (0.0, spot(toe, low)[1])]


def _gap_wire(c: Cone, along: float) -> Wire:
    """El hueco entre dos dientes, cortado por el plano perpendicular a la línea de paso que está a `along` mm del vértice."""
    lean, turn = c.pitch, math.pi / c.teeth
    side, up = Vector(0, 1, 0), Vector(math.cos(lean), 0, math.sin(lean))
    straight = Vector(math.sin(lean), 0, -math.cos(lean))

    def spot(angle: float, around: float) -> Vector:
        ray = Vector(math.sin(angle) * math.cos(around), math.sin(angle) * math.sin(around), -math.cos(angle))
        ray = ray * (along / ray.dot(straight))
        return Vector(ray.dot(side) * side.X + ray.dot(up) * up.X + straight.X * along, ray.dot(side), ray.dot(up) * up.Z + straight.Z * along + c.apex)

    # Desde el centro del hueco hasta el flanco del diente vecino, a cada altura
    room = turn - c.half_pitch - _climb(c.pitch, c.base)
    start = max(c.base, c.root)
    over = min(c.tip + (c.tip - c.pitch) * 0.25, math.radians(89))
    angles = [start + (over - start) * (i / KNOTS) ** 1.5 for i in range(KNOTS + 1)]
    right = [spot(x, room + _climb(x, c.base)) for x in angles]
    left = [spot(x, -room - _climb(x, c.base)) for x in angles]
    low = room + _climb(c.root, c.base)
    edges = [Edge.make_spline(right), Edge.make_line(right[-1], left[-1]), Edge.make_spline(left[::-1])]
    if c.root < c.base - 1e-9:
        a, b = spot(c.root, -low), spot(c.root, low)
        return Wire([*edges, Edge.make_line(left[0], a), _bottom(spot, c.root, low), Edge.make_line(b, right[0])])
    return Wire([*edges, _bottom(spot, c.root, low)])


def _bottom(spot: Callable[[float, float], Vector], root: float, low: float) -> Any:
    return Edge.make_spline([spot(root, low * (i / 3 - 1)) for i in range(7)])


def cone_body(c: Cone, bore: float | None) -> Any:
    try:
        # Una sola porción, de medio diente a medio diente, con su hueco. Las demás son la misma girada: se cosen y se quitan las juntas.
        hollow = 0.0 if bore is None else bore / 2
        points = [Vector(max(r, hollow), 0, z) for r, z in _blank(c)]
        step = 360.0 / c.teeth
        slice_ = Solid.revolve(Face(Wire.make_polygon(points, close=True)), step, Axis.Z)
        # Un hueco es una pirámide con la punta en el vértice: basta una regla entre dos cortes semejantes
        tool = Solid.loft([_gap_wire(c, (c.length - c.width) * 0.6), _gap_wire(c, c.length * 1.35)], True)
        slice_ = _boolean("cut", slice_, [tool.rotate(Axis.Z, step / 2)], 0.0)
        faces = []
        for f in slice_.faces():
            q = f.center()
            if f.geom_type.name == "PLANE" and abs(f.normal_at().Z) < 1e-6 and min(abs(q.Y), abs(q.Y * math.cos(math.radians(step)) - q.X * math.sin(math.radians(step)))) < 1e-6:
                continue
            if hollow and f.geom_type.name == "CYLINDER" and abs(f.radius - hollow) < 1e-6:
                f = _wall(hollow, points[-1].Z, 1, step)
            faces.append(f)
        body = solid._tidy(_sewn([f.rotate(Axis.Z, i * step) for i in range(c.teeth) for f in faces]))
        found = body.solids()
        if len(found) != 1:
            raise ValueError(f"{len(found)} trozos")
        body = found[0]
    except Exception as exc:
        raise Wrong("ese cónico no da un sólido sano.", "Revisa los dientes, el largo `h` y la holgura.") from exc
    if not solid._ok(body):
        raise Wrong("ese cónico no da un sólido sano.", "Revisa los dientes, el largo `h` y la holgura.")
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


@shape("gear", "Engranaje de evolvente; diámetro de paso = `module` por `teeth`. "
       "`rack` cremallera, `internal` corona, `helix` helicoidal, `bevel` cónico; `shift` evita el socavado", [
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
    Field("back", "size", "Cremallera o cónico: alto del cuerpo bajo el fondo de los dientes. Sin él, dos módulos"),
    Field("helix", "angle", "Ángulo de la hélice; + a derechas, − a izquierdas. Dos ruedas exteriores llevan signos contrarios; corona y piñón, el mismo", default=0.0),
    Field("herringbone", "flag", "Con `helix`: en espiga, media altura a cada lado. No empuja a lo largo del eje"),
    Field("bevel", "count", "Cónico: cuántos dientes tiene la otra rueda. `h` es el largo del diente y `module`, el de fuera"),
    Field("axes", "angle", "Cónico: ángulo entre los dos ejes", default=90.0),
], "rueda = add gear module 2 mm teeth 20 h 8 mm bore 6 mm at [0, 0, 0]", {**FACES, "outer": "la pared de fuera de una corona interior"})
def gear(a: Any, h: float, k: int) -> Drawn:
    if a.herringbone and abs(a.helix) < 1e-9:
        raise Wrong("`herringbone` necesita el ángulo de la hélice.", "Añade helix 25 deg.")
    if a.bevel is not None:
        if a.rack or a.internal or a.outer is not None or abs(a.shift) > 1e-12 or abs(a.helix) > 1e-9:
            raise Wrong("un cónico no lleva `rack`, `internal`, `outer`, `shift` ni `helix`.", "Quita esos campos, o quita `bevel`.")
        if k < 0:
            raise Wrong("un cónico se añade, no se corta.", "Usa add gear … bevel …")
        shape_ = cone(a.module, a.teeth, a.bevel, a.axes, a.pressure, a.gap, h, 2 * a.module if a.back is None else a.back)
        front, top = _blank(shape_)[-2]
        if a.bore is not None and a.bore >= 2 * front:
            raise Wrong(f"el agujero de Ø{_num(a.bore)} mm no cabe: delante, el fondo de los dientes está a Ø{_num(2 * front)} mm.", f"Usa un agujero menor que Ø{_num(2 * front)} mm.")
        return Drawn(cone_body(shape_, a.bore), names=_names(top, 1, a.bore, None, front))
    if abs(a.axes - 90.0) > 1e-9:
        raise Wrong("`axes` es para un cónico.", "Añade bevel con los dientes de la otra rueda, o quita `axes`.")
    _helix(a.helix)
    if a.rack and a.internal:
        raise Wrong("`rack` y `internal` no pueden ir juntos: una cremallera no es una corona.")
    if a.rack:
        if abs(a.shift) > 1e-12 or a.bore is not None or a.outer is not None or abs(a.helix) > 1e-9:
            raise Wrong("una cremallera no lleva `shift`, `bore`, `outer` ni `helix`.", "Quita esos campos, o quita `rack`.")
        bar = rack(a.module, a.teeth, a.pressure, a.gap, 2 * a.module if a.back is None else a.back)
        return Drawn(rack_body(bar, h, k), names=_names(h, k, None, None, 0.0))
    if a.internal:
        if abs(a.shift) > 1e-12 or a.bore is not None or a.back is not None:
            raise Wrong("una corona interior no lleva `shift`, `bore` ni `back`.", "Quita esos campos, o quita `internal`.")
        if a.outer is None:
            raise Wrong("una corona interior necesita `outer`, su diámetro de fuera.", f"Por ejemplo, outer {_num(a.module * a.teeth + 6 * a.module)} mm.")
        crown = ring(a.module, a.teeth, a.pressure, a.gap, a.outer)
        return Drawn(crown_body(crown, h, k, a.helix, a.herringbone), names=_names(h, k, None, a.outer, crown.root))
    if a.outer is not None or a.back is not None:
        raise Wrong("`outer` es para la corona interior (con `internal`) y `back` para la cremallera (con `rack`) y el cónico (con `bevel`).", "Quita el que sobra, o pon lo que falta.")
    wheel_ = wheel(a.module, a.teeth, a.pressure, a.gap, a.shift)
    if a.bore is not None and a.bore >= 2 * wheel_.root:
        raise Wrong(f"el agujero de Ø{_num(a.bore)} mm no cabe: el fondo de los dientes está a Ø{_num(2 * wheel_.root)} mm.",
                    f"Usa un agujero menor que Ø{_num(2 * wheel_.root)} mm.")
    return Drawn(body_of(wheel_, h, k, a.bore, a.helix, a.herringbone), names=_names(h, k, a.bore, None, wheel_.root))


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


@func("ring_pinion", "Con cuántos dientes como mínimo gira un piñón sin desplazamiento dentro de una corona interior", "ring_pinion(60)")
def ring_pinion(teeth: Any, pressure: Any = Q(20.0, ANGLE)) -> Q:
    """La punta de la corona no puede tocar el flanco del piñón por debajo de su círculo base."""
    count, alpha = _whole(teeth, "los dientes de la corona"), math.radians(_degrees(pressure, "el ángulo de presión"))
    crown = ring(1.0, count, math.degrees(alpha), 0.0, 2.0 * count)
    return Q(float(math.ceil(count - 2 * math.sqrt(crown.tip**2 - crown.base**2) / math.sin(alpha) - 1e-9)))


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
