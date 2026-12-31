"""Por dónde va una pieza alargada: rectas, arcos y curvas suaves seguidas, con su largo, su radio y hacia dónde mira en cada punto.

Aquí no hay sólidos ni núcleo de CAD: solo cuentas. La curva suave es la de `core/curves.py`, la misma de los cables, y las esquinas redondeadas salen de
`ops/sweeps.py`, como en `tube` y `sweep`. El sólido se hace en `strands.py`.
"""

from __future__ import annotations

import itertools
import math
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from typing import Any

import numpy as np
from scipy.interpolate import PchipInterpolator
from scipy.optimize import brentq
from scipy.spatial import cKDTree

from ...core.curves import Curve
from .evaluate import Wrong

GAUSS_X, GAUSS_W = np.polynomial.legendre.leggauss(6)
FINE = 2e-4  # mm: lo que puede apartarse la superficie de la forma pedida
Z = np.array((0.0, 0.0, 1.0))


def mm(v: float) -> str:
    return f"{v:.4g}".replace(".", ",") if abs(v) < 1000 else f"{v:.0f}"


def spot(p: Any) -> str:
    return "[" + ", ".join(f"{round(float(x), 1) + 0.0:g}" for x in p) + "]"


def unit(v: Any) -> np.ndarray:
    v = np.asarray(v, float)
    n = float(np.linalg.norm(v))
    if n < 1e-12:
        raise Wrong("hay dos puntos del recorrido en el mismo sitio.", "Quita uno de los dos.")
    return v / n


def spin(v: np.ndarray, axis: np.ndarray, angle: Any) -> np.ndarray:
    """`v` girado `angle` radianes alrededor de `axis`. Con varios ángulos, una fila por cada uno."""
    a = np.atleast_1d(np.asarray(angle, float))[:, None]
    out = v * np.cos(a) + np.cross(axis, v) * np.sin(a) + axis * float(axis @ v) * (1 - np.cos(a))
    return out if np.ndim(angle) else out[0]


# --- Los tramos -------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Line:
    a: np.ndarray
    b: np.ndarray

    @property
    def end(self) -> float:
        return float(np.linalg.norm(self.b - self.a))

    @property
    def breaks(self) -> np.ndarray:
        return np.array((0.0, self.end))

    def at(self, t: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        way = (self.b - self.a) / self.end
        return self.a + way * t[:, None], np.tile(way, (len(t), 1)), np.zeros((len(t), 3))


@dataclass(frozen=True)
class Arc:
    center: np.ndarray
    out: np.ndarray  # del centro al principio
    axis: np.ndarray
    angle: float

    @property
    def radius(self) -> float:
        return float(np.linalg.norm(self.out))

    @property
    def end(self) -> float:
        return self.angle

    @property
    def breaks(self) -> np.ndarray:
        return np.array((0.0, self.angle))

    def at(self, t: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        r = spin(self.out, self.axis, t)
        return self.center + r, np.cross(self.axis, r), -r


@dataclass(frozen=True)
class Bow:
    """Un trozo seguido de una curva suave: sus tramos de `first` a `last`."""

    curve: Curve
    first: int
    last: int

    @property
    def breaks(self) -> np.ndarray:
        return np.concatenate(([0.0], np.cumsum(self.curve.h[self.first : self.last])))

    @property
    def end(self) -> float:
        return float(self.breaks[-1])

    def at(self, t: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        breaks = self.breaks
        k = np.clip(np.searchsorted(breaks, t, side="right") - 1, 0, len(breaks) - 2)
        out = [np.zeros((len(t), 3)) for _ in range(3)]
        for i in np.unique(k):
            mine = k == i
            h = self.curve.h[self.first + i]
            for o, v in zip(out, self.curve.at(self.first + int(i), np.clip((t[mine] - breaks[i]) / h, 0, 1)), strict=True):
                o[mine] = v
        return out[0], out[1], out[2]


Span = Line | Arc | Bow


@dataclass
class Track:
    """Un tramo con sus paradas: dónde está, hacia dónde va y cómo se dobla en cada una."""

    span: Span
    t: np.ndarray
    s: np.ndarray  # lo recorrido desde el principio de la pieza
    at: np.ndarray
    speed: np.ndarray  # mm recorridos por unidad de t
    way: np.ndarray
    bend: np.ndarray  # vector de curvatura: mira al centro y mide 1/radio
    x: np.ndarray = field(default_factory=lambda: np.zeros((0, 3)))  # ejes del perfil
    y: np.ndarray = field(default_factory=lambda: np.zeros((0, 3)))
    phi: np.ndarray = field(default_factory=lambda: np.zeros(0))  # giro del perfil sobre el eje que no se retuerce
    rigid: bool = False  # recta o arco sin torsión ni cambio de medida: su superficie es exacta


def track(span: Span, t: np.ndarray, start: float) -> Track:
    at, d1, d2 = span.at(t)
    speed = np.linalg.norm(d1, axis=1)
    if float(speed.min()) < 1e-6:
        raise Wrong(f"la curva se para en {spot(at[int(speed.argmin())])}: ahí haría un pico.", "Separa los puntos de esa zona.")
    way = d1 / speed[:, None]
    bend = (d2 - way * np.einsum("ij,ij->i", d2, way)[:, None]) / (speed**2)[:, None]
    long = np.zeros(len(t))
    if isinstance(span, Bow):
        mid, half = (t[1:] + t[:-1]) / 2, (t[1:] - t[:-1]) / 2
        at_gauss = (mid[:, None] + half[:, None] * GAUSS_X).ravel()
        v = np.linalg.norm(span.at(at_gauss)[1], axis=1).reshape(len(mid), -1)
        long[1:] = np.cumsum(v @ GAUSS_W * half)
    else:
        long = t * (span.radius if isinstance(span, Arc) else 1.0)
    return Track(span, t, start + long, at, speed, way, bend)


@dataclass
class Route:
    spans: list[Span]
    closed: bool
    stops: np.ndarray  # lo recorrido hasta cada cosa escrita en `through`
    notes: list[str] = field(default_factory=list)
    tracks: list[Track] = field(default_factory=list)

    @property
    def length(self) -> float:
        return float(self.tracks[-1].s[-1])

    def tightest(self) -> tuple[float, np.ndarray] | None:
        """El radio más pequeño y dónde está. None si todo es recto."""
        best = None
        for x in self.tracks:
            k = np.linalg.norm(x.bend, axis=1)
            i = int(k.argmax())
            if k[i] > 1e-7 and (best is None or k[i] > best[0]):
                best = float(k[i]), x.at[i]
        return (1 / best[0], best[1]) if best else None

    def all(self, what: str) -> np.ndarray:
        return np.concatenate([getattr(x, what) for x in self.tracks])


def _grid(span: Span, most: float, least: int = 1) -> np.ndarray:
    """Las paradas de un tramo: entre dos no gira más de `most` radianes."""
    out: list[np.ndarray] = []
    breaks = span.breaks
    for a, b in itertools.pairwise(breaks):
        many = max(least, 1 if isinstance(span, Line) else math.ceil(span.end / most) if isinstance(span, Arc) else 4)
        if isinstance(span, Bow):
            probe = track(span, np.linspace(a, b, 25), 0.0)
            turn = float(np.sum(np.arccos(np.clip(np.einsum("ij,ij->i", probe.way[1:], probe.way[:-1]), -1, 1))))
            many = max(many, math.ceil(2 * turn / most))
        out.append(np.linspace(a, b, many + 1)[:-1])
    return np.concatenate([*out, breaks[-1:]])


def laid(spans: list[Span], closed: bool, stops: list[tuple[int, float]], most: float = math.radians(10), least: Callable[[Span], int] = lambda _: 1) -> Route:
    """El recorrido con sus paradas. `stops` dice en qué tramo y en qué punto de él cae cada cosa escrita."""
    tracks, start = [], 0.0
    for x in spans:
        tracks.append(track(x, _grid(x, most, least(x)), start))
        start = float(tracks[-1].s[-1])
    out = Route(spans, closed, np.array([float(np.interp(t, tracks[i].t, tracks[i].s)) for i, t in stops]))
    out.tracks = tracks
    return out


# --- Por puntos -------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Knot:
    """Un sitio por el que se pasa. `way` es la dirección que lleva ahí; `to`, el otro extremo si lo cruza recto, como un agujero."""

    at: np.ndarray
    way: np.ndarray | None = None
    to: np.ndarray | None = None
    free: bool = False  # al fijar el largo se puede mover


def _handle(way: np.ndarray, chord: np.ndarray, pull: float) -> np.ndarray:
    """La salida en una dirección dada: tanto más larga cuanto más se aparta de adonde va, que es lo que da la curva más abierta."""
    half = math.acos(float(np.clip(way @ unit(chord), -1, 1))) / 2
    return way * float(np.clip(1 / max(math.cos(half) ** 2, 1 / 3) * pull, 0.35, 12))


def _sag(a: np.ndarray, z: np.ndarray, toward: np.ndarray, half: float) -> np.ndarray:
    """La mitad del arco de `a` a `z` que se aparta de la cuerda hacia `toward` y gira 2·`half`."""
    chord = z - a
    e = toward - chord * float(toward @ chord) / float(chord @ chord)
    size = float(np.linalg.norm(e))
    middle = (a + z) / 2
    return middle if size < 1e-9 * float(np.linalg.norm(chord)) else middle + e / size * float(np.linalg.norm(chord)) / 2 * math.tan(min(half, 2.1) / 2)


def rounded(p: np.ndarray, out: np.ndarray | None = None, into: np.ndarray | None = None, closed: bool = False) -> tuple[np.ndarray, int]:
    """Añade puntos entre los dados, en la mitad de los arcos que pasan por cada tres seguidos. Así tres puntos, o cuatro de un lazo, dan un círculo
    de verdad y no una curva parecida. Devuelve también cuántos hay ahora por cada tramo."""
    each = 1
    angle = lambda u, v: math.acos(float(np.clip(u @ v / (np.linalg.norm(u) * np.linalg.norm(v)), -1, 1)))  # noqa: E731
    for _ in range(3):
        chords = np.diff(p, axis=0)
        turns = [angle(a, b) for a, b in itertools.pairwise([*chords, chords[0]] if closed else chords)]
        turns += [2 * angle(chords[k], v) for k, v in ((0, out), (-1, into)) if v is not None]
        if not turns or max(turns) < math.radians(20):
            break
        n, rows = len(p) - 1, []
        for i in range(n):
            a, z = p[i], p[i + 1]
            before, after = (p[i - 1] if i else p[-2] if closed else None), (p[i + 2] if i + 2 <= n else p[1] if closed else None)
            mids = []
            if i == 0 and out is not None:
                mids.append(_sag(a, z, out, angle(out, z - a)))
            elif before is not None:
                mids.append(_sag(a, z, (a + z) / 2 - before, angle(a - before, z - before)))
            if i == n - 1 and into is not None:
                mids.append(_sag(a, z, -into, angle(into, z - a)))
            elif after is not None:
                mids.append(_sag(a, z, (a + z) / 2 - after, angle(a - after, z - after)))
            rows += [a, np.mean(mids, axis=0) if mids else (a + z) / 2]
        p, each = np.array([*rows, p[-1]]), each * 2
    return p, each


def _bow(points: list[np.ndarray], out: np.ndarray | None, into: np.ndarray | None, pull: float, held: bool = False) -> tuple[list[Span], np.ndarray]:
    """La curva por esos puntos, y en qué parte de ella cae cada uno. `held`: su largo está pedido, y lo dan sus dos salidas."""
    p = np.array(points)
    h = np.linalg.norm(np.diff(p, axis=0), axis=1)
    if (h < 1e-6).any():
        raise Wrong(f"el recorrido pasa dos veces seguidas por {spot(p[int(h.argmin())])}.", "Quita uno de los dos puntos.")
    way = unit(p[-1] - p[0])
    straight = all(float(unit(q - p[0]) @ way) > 1 - 1e-12 for q in p[1:]) and all(v is None or float(v @ way) > 1 - 1e-12 for v in (out, into)) and bool((np.diff(p @ way) > 0).all())
    if straight:
        return [Line(p[0], p[-1])], np.linalg.norm(p - p[0], axis=1)
    each = 1
    if not held or (out is None and into is None):
        p, each = rounded(p, out, into)
    ends = (None if out is None else _handle(out, p[1] - p[0], pull), None if into is None else _handle(into, p[-1] - p[-2], pull))
    made = Bow(Curve(p, list(range(len(p))), ends=ends), 0, len(p) - 1)
    return [made], made.breaks[::each]


def smooth(knots: list[Knot], closed: bool, pull: float = 1.0, held: bool = False) -> tuple[list[Span], list[tuple[int, float]]]:
    """Una curva suave que pasa por todos. Donde un punto obliga a una dirección o a un tramo recto, la curva se parte y sigue sin esquina."""
    turned = next((i for i, k in enumerate(knots) if k.way is not None), None)
    if closed and turned is None:
        if len(knots) < 3:
            raise Wrong("un recorrido cerrado necesita tres puntos distintos.", "Da los puntos del contorno, sin repetir el primero.")
        p = np.array([k.at for k in knots] + [knots[0].at])
        if (np.linalg.norm(np.diff(p, axis=0), axis=1) < 1e-6).any():
            raise Wrong("dos puntos seguidos del recorrido caen en el mismo sitio.", "Con `closed` no se repite el primero.")
        p, each = rounded(p, closed=True)
        c, half = Curve(p, list(range(len(p))), closed=True), len(knots) // 2
        pair = [Bow(c, 0, half * each), Bow(c, half * each, len(p) - 1)]  # En dos: una cara no puede morderse la cola
        return pair, [(0, float(pair[0].breaks[i * each])) if i < half else (1, float(pair[1].breaks[(i - half) * each])) for i in range(len(knots))]
    ring = knots if not closed else [*knots[turned:], *knots[: turned + 1]]  # type: ignore[index]
    spans: list[Span] = []
    stops: list[tuple[int, float]] = [(0, 0.0)] * len(ring)

    def straight(i: int) -> None:
        if (to := ring[i].to) is not None:
            spans.append(Line(ring[i].at, to))
            stops[i] = len(spans) - 1, spans[-1].end / 2

    straight(0)
    first = 0
    for i, k in enumerate(ring):
        if not i or (k.way is None and i < len(ring) - 1):
            continue
        a = ring[first]
        group = [a.at if a.to is None else a.to, *(x.at for x in ring[first + 1 : i + 1])]
        made, inside = _bow(group, a.way, k.way, pull, held)
        for j in range(first + 1, i + 1):
            stops[j] = len(spans), float(inside[j - first])
        spans += made
        if not (closed and i == len(ring) - 1):
            straight(i)
        first = i
    if closed:
        stops = [stops[(i - turned) % len(knots)] for i in range(len(knots))]  # type: ignore[operator]
    return spans, stops


def oriented(knots: list[Knot], closed: bool) -> list[Knot]:
    """Los agujeros y las caras del medio no tienen un sentido: se cruzan por el lado que deja el recorrido más corto."""
    ask = [i for i, k in enumerate(knots) if k.to is not None or (k.way is not None and (closed or 0 < i < len(knots) - 1))]

    def flip(k: Knot) -> Knot:
        return replace(k, at=k.at if k.to is None else k.to, to=None if k.to is None else k.at, way=None if k.way is None else -k.way)

    def cost(row: list[Knot]) -> float:
        total, pairs = 0.0, list(itertools.pairwise([*row, row[0]] if closed else row))
        for a, b in pairs:
            gap = b.at - (a.at if a.to is None else a.to)
            d = float(np.linalg.norm(gap))
            total += d
            for v in (a.way, b.way):
                if v is not None and d > 1e-9:
                    total += d * (1 - float(v @ gap) / d) / 2  # Salir hacia atrás obliga a dar la vuelta
        return total

    best = list(knots)
    for _ in range(3):
        before = cost(best)
        for i in ask:
            other = [flip(k) if j == i else k for j, k in enumerate(best)]
            if cost(other) < cost(best) - 1e-9:
                best = other
        if cost(best) > before - 1e-9:
            break
    return best


def cornered(edges: list[Any], knots: int, points: list[np.ndarray], closed: bool) -> tuple[list[Span], list[tuple[int, float]]]:
    """Rectas y arcos ya calculados por `sweeps._spine`, como tramos. Cada punto escrito cae en la mitad de su curva."""
    spans: list[Span] = []
    for e in edges:
        a, b = (np.array(tuple(e.position_at(u)), float) for u in (0, 1))
        if e.geom_type.name == "LINE":
            spans.append(Line(a, b))
            continue
        center = np.array(tuple(e.arc_center), float)
        out, way = a - center, np.array(tuple(e.tangent_at(0)), float)
        spans.append(Arc(center, out, unit(np.cross(out, way)), float(e.length) / float(np.linalg.norm(out))))
    middles = [x.at(np.array((0.0, x.end / 2, x.end)))[0] for x in spans]
    stops = []
    for p in points[:knots]:
        near = min(((float(np.linalg.norm(m[j] - p)), i, j) for i, m in enumerate(middles) for j in ((1,) if isinstance(spans[i], Arc) else (0, 2))), key=lambda q: q[0])
        inside = next(((i, float((p - x.a) @ unit(x.b - x.a))) for i, x in enumerate(spans) if isinstance(x, Line)
                       and float(np.linalg.norm(np.cross(p - x.a, unit(x.b - x.a)))) < 1e-6 and -1e-6 <= float((p - x.a) @ unit(x.b - x.a)) <= x.end + 1e-6), None)
        stops.append(inside if inside is not None else (near[1], spans[near[1]].end * near[2] / 2))
    return spans, stops


# --- Alrededor de poleas ----------------------------------------------------------------------------


@dataclass(frozen=True)
class Wheel:
    """Un cilindro que se rodea; con radio 0, un punto por el que se pasa. `back`: por fuera del lazo, como un tensor."""

    center: np.ndarray
    radius: float
    axis: np.ndarray | None = None
    back: bool = False
    text: str = ""


def around(wheels: list[Wheel], closed: bool, clear: float) -> tuple[list[Span], list[tuple[int, float]]]:
    """Una banda tensa que rodea cada cilindro y va recta de uno a otro, tangente a los dos. `clear` es lo que se aparta su eje de la cara del cilindro."""
    axis = unit(next((w.axis for w in wheels if w.axis is not None), Z))
    axis = axis if axis[int(np.abs(axis).argmax())] > 0 else -axis
    for w in wheels:
        if w.axis is not None and abs(float(unit(w.axis) @ axis)) < 1 - 1e-6:
            raise Wrong(f"los ejes de {wheels[0].text or 'la primera polea'} y {w.text} no son paralelos.", "Un recorrido rodea cilindros con el eje en la misma dirección.")
    high = float(next((w for w in wheels if w.axis is not None), wheels[0]).center @ axis)
    for w in wheels:
        if w.axis is None and abs(float(w.center @ axis) - high) > 1e-3:
            raise Wrong(f"el punto {spot(w.center)} no está en el plano de las poleas: le faltan {mm(high - float(w.center @ axis))} mm a lo largo de su eje.", "Ponlo a la altura del centro de la primera.")
    helper = np.array((1.0, 0, 0)) if abs(axis[0]) < 0.9 else np.array((0.0, 1, 0))
    e1 = unit(helper - axis * float(helper @ axis))
    e2 = np.cross(axis, e1)
    flat = np.array([(float(w.center @ e1), float(w.center @ e2)) for w in wheels])
    n = len(wheels)
    if not closed and (wheels[0].radius > 0 or wheels[-1].radius > 0):
        raise Wrong("un recorrido abierto empieza y acaba en un punto o en una cara, no rodeando una polea.", "Añade los dos extremos, o ciérralo con `closed`.")
    size = np.array([w.radius + clear if w.radius > 0 else 0.0 for w in wheels])
    if closed:
        nx = np.roll(flat, -1, axis=0)
        if n < 2:
            raise Wrong("una banda cerrada rodea al menos dos poleas.")
        area = float(np.sum(flat[:, 0] * nx[:, 1] - nx[:, 0] * flat[:, 1]))
        order = 1.0 if area >= -1e-9 else -1.0
        tries = [np.array([order * (-1 if w.back else 1) for w in wheels])]
    else:
        inner = [i for i, w in enumerate(wheels) if w.radius > 0]
        if len(inner) > 8:
            raise Wrong(f"son {len(inner)} poleas en un recorrido abierto: el máximo es 8.")
        tries = []
        for pick in itertools.product((1.0, -1.0), repeat=len(inner)):
            side = np.ones(n)
            side[inner] = pick
            side[[i for i in inner if wheels[i].back]] *= -1
            tries.append(side)
    pairs = [(i, (i + 1) % n) for i in range(n if closed else n - 1)]
    best, reason = None, None
    for side in tries:
        r = size * side
        normals, ok = [], True
        for i, j in pairs:
            d = flat[j] - flat[i]
            long = float(np.linalg.norm(d))
            if abs(r[j] - r[i]) >= long - 1e-9:
                ok, reason = False, (i, j, long, abs(r[j] - r[i]))
                break
            # La recta deja cada centro a su radio, a la izquierda si se rodea en positivo: D·n = r_j − r_i
            c, a = (r[j] - r[i]) / long, math.atan2(d[1], d[0])
            t = a - math.asin(c)
            normals.append((math.cos(t), math.sin(t)))
        if not ok:
            continue
        total, turns = 0.0, {}
        ways = np.array(normals)
        for m in range(n):
            before, after = (ways[m - 1], ways[m]) if closed else (ways[m - 1] if m else None, ways[m] if m < n - 1 else None)
            if before is None or after is None:
                continue
            a = math.atan2(before[0] * after[1] - before[1] * after[0], float(before @ after))
            if size[m] > 0:
                a = a % (2 * math.pi) if side[m] > 0 else -((-a) % (2 * math.pi))
                a = 0.0 if abs(abs(a) - 2 * math.pi) < 1e-9 else a
                total += abs(a) * size[m]
            turns[m] = a
        for k, (i, j) in enumerate(pairs):
            total += float((flat[j] - flat[i]) @ ways[k])
        if best is None or total < best[0]:
            best = total, side, ways, turns
    if best is None:
        i, j, long, need = reason  # type: ignore[misc]
        raise Wrong(f"«{wheels[i].text}» y «{wheels[j].text}» están a {mm(long)} mm y la banda necesita más de {mm(need)} mm para pasar entre ellas.", "Sepáralas o usa cilindros más pequeños.")
    _, side, ways, turns = best
    plane = axis * high

    def world(q: np.ndarray) -> np.ndarray:
        return plane + e1 * q[0] + e2 * q[1]

    def touch(i: int, w: np.ndarray) -> np.ndarray:
        left = np.array((-w[1], w[0]))
        return flat[i] - left * size[i] * side[i]

    spans: list[Span] = []
    stops: list[tuple[int, float]] = []
    for m in range(n):
        if not closed and m in (0, n - 1):
            stops.append((0, 0.0) if m == 0 else (len(spans) - 1, spans[-1].end))
        elif size[m] <= 0:
            if abs(turns[m]) > 1e-6:
                raise Wrong(f"el recorrido dobla en seco en {spot(wheels[m].center)}.", "Entre poleas, un punto intermedio se escribe con su radio: around([x, y, z] mm, 5 mm).")
            stops.append((len(spans), 0.0))
        elif abs(turns[m]) < 1e-6:
            raise Wrong(f"el recorrido pasa por «{wheels[m].text}» sin apoyarse en él.", "Muévelo hacia el recorrido o quítalo.")
        else:
            c, a = world(flat[m]), world(touch(m, ways[m - 1]))
            stops.append((len(spans), abs(turns[m]) / 2))
            spans.append(Arc(c, a - c, axis if turns[m] > 0 else -axis, abs(turns[m])))
        if closed or m < n - 1:
            i, j = pairs[m]
            spans.append(Line(world(touch(i, ways[m])), world(touch(j, ways[m]))))
    return spans, stops


# --- Largo pedido y caída ---------------------------------------------------------------------------


def hung(a: np.ndarray, b: np.ndarray, long: float, down: np.ndarray) -> list[Span]:
    """Lo que cuelga entre dos puntos por su peso: una catenaria, sin rigidez. Es una forma aproximada."""
    gap = b - a
    drop = float(gap @ down)
    side = gap - down * drop
    wide = float(np.linalg.norm(side))
    if long <= float(np.linalg.norm(gap)) + 1e-6:
        raise Wrong(f"con {mm(long)} mm no llega: entre los extremos hay {mm(float(np.linalg.norm(gap)))} mm. Faltan {mm(float(np.linalg.norm(gap)) - long)} mm.", "Sube `length` o acerca los extremos.")
    if wide < 1e-3 * long:
        raise Wrong("los dos extremos están uno encima de otro: no se sabe hacia dónde colgaría.", "Sepáralos un poco en horizontal, o da los puntos del recorrido.")
    e = side / wide
    goal = math.sqrt(long**2 - drop**2)
    c = brentq(lambda q: math.sinh(q) / q - goal / wide, 1e-6, 700) if goal / wide > 1 + 1e-12 else 1e-6
    p = wide / (2 * c)
    x0 = wide / 2 + p * math.atanh(drop / long)  # el punto más bajo, desde `a` (con `drop` hacia abajo)
    # En arco: x recorrido repartido por igual a lo largo
    s0 = p * math.sinh(-x0 / p)
    s = np.linspace(s0, s0 + long, max(13, min(49, math.ceil(long / p) * 6 + 7)))
    x = p * np.arcsinh(s / p)
    y = p * np.cosh(x / p)
    pts = [a + e * float(u) - down * float(v) for u, v in zip(x + x0, y - y[0], strict=True)]
    pts[-1] = b
    ways = [unit(e * p - down * float(v)) for v in (s[0], s[-1])]
    return _bow(pts, ways[0], ways[1], 1.0, True)[0]


def fitted(make: Callable[[float], Route], goal: float, close: float = 1e-4) -> tuple[Route, float]:
    """Ajusta la curva entre sus extremos hasta que mida `goal`. `make(pull)` la hace más tensa o más suelta; con 1, como está escrita."""
    seen: list[tuple[float, float]] = []

    def off(pull: float) -> float:
        got = make(pull).length - goal
        seen.append((pull, got))
        return got

    base = off(1.0)
    if abs(base) <= close:
        return make(1.0), 1.0
    steps = np.linspace(1, 0, 11)[1:] if base > 0 else np.geomspace(1, 12, 16)[1:]
    before = (1.0, base)
    for pull in steps:
        try:
            now = (float(pull), off(float(pull)))
        except Wrong:
            break
        if now[1] * base <= 0:
            pull = brentq(lambda q: make(q).length - goal, before[0], now[0], xtol=1e-9)
            return make(float(pull)), float(pull)
        before = now
    closest = min(seen, key=lambda q: abs(q[1]))
    if closest[1] > 0:
        raise Wrong(f"no se puede dejar en {mm(goal)} mm: lo más corto que pasa por ahí mide {mm(goal + closest[1])} mm. Faltan {mm(closest[1])} mm.", "Sube `length`, acerca los extremos o quita puntos intermedios.")
    raise Wrong(f"no se puede dejar en {mm(goal)} mm: estirando la curva se llega a {mm(goal + closest[1])} mm. Sobran {mm(-closest[1])} mm.", "Baja `length`, separa los extremos o da un punto intermedio más apartado.")


# --- Hacia dónde mira -------------------------------------------------------------------------------


def _transport(x: Track, start: np.ndarray) -> np.ndarray:
    """Lleva un eje a lo largo del tramo sin que se retuerza."""
    if isinstance(x.span, Line):
        return np.tile(start, (len(x.t), 1))
    if isinstance(x.span, Arc):
        return spin(start, x.span.axis, x.t)
    fine = np.concatenate([np.linspace(a, b, 5)[:-1] for a, b in itertools.pairwise(x.t)] + [x.t[-1:]])
    at, d1, _ = x.span.at(fine)
    way = d1 / np.linalg.norm(d1, axis=1)[:, None]
    out = np.zeros_like(at)
    out[0] = r = start
    for i in range(len(fine) - 1):  # Doble reflexión (Wang y otros, 2008)
        v1 = at[i + 1] - at[i]
        c1 = float(v1 @ v1)
        rl, tl = r - 2 / c1 * float(v1 @ r) * v1, way[i] - 2 / c1 * float(v1 @ way[i]) * v1
        v2 = way[i + 1] - tl
        c2 = float(v2 @ v2)
        r = rl if c2 < 1e-30 else rl - 2 / c2 * float(v2 @ rl) * v2
        r = unit(r - way[i + 1] * float(r @ way[i + 1]))
        out[i + 1] = r
    return out[::4]


def level(way: np.ndarray) -> np.ndarray:
    """La x del perfil de frente a la primera dirección, horizontal: a la derecha de quien mira la boca, como en `sweep`."""
    x = np.array((1.0, 0, 0)) if abs(way[2]) > 0.999 else unit(np.cross(Z, way))
    return unit(x - way * float(x @ way))


def aimed(route: Route, wide: bool, up: Any, edge: bool, twist: np.ndarray | None, fold: int, steady: bool, strict: bool = False) -> None:
    """Pone los ejes del perfil en cada parada. Sin `up`, una cinta (`wide`) dobla por su lado fácil y un dibujo tiene su y hacia fuera del plano del recorrido.
    `up` puede ser también una función por tramo, si lo que mira arriba cambia por el camino. `fold` es cuántas veces se repite el perfil en una vuelta (0 = redondo) y `steady`, si sus medidas no cambian."""
    axis = level(route.tracks[0].way[0])
    for x in route.tracks:
        x.x = _transport(x, axis)
        x.y = np.cross(x.way, x.x)
        axis = unit(x.x[-1] - x.way[-1] * float(x.x[-1] @ x.way[-1]))
    s, way, x0, y0, bend = (route.all(k) for k in ("s", "way", "x", "y", "bend"))
    total = route.length
    if up is not None:
        if isinstance(up, list):
            up = np.concatenate([f(x.t) for f, x in zip(up, route.tracks, strict=True)])
        side = up - way * np.einsum("ij,ij->i", way, np.broadcast_to(up, way.shape))[:, None]
        size = np.linalg.norm(side, axis=1)
        if float(size.min()) < math.sin(math.radians(8)):
            i = int(size.argmin())
            raise Wrong(f"en {spot(route.all('at')[i])} el recorrido va casi en la dirección de `up` y ahí no se sabe hacia dónde mirar.", "Elige un `up` que no siga el recorrido, o quítalo.")
        phi = np.unwrap(np.arctan2(-np.einsum("ij,ij->i", side, x0), np.einsum("ij,ij->i", side, y0)))
        # `up` es la y del perfil: y = −sen φ·x0 + cos φ·y0
    else:
        k = np.linalg.norm(bend, axis=1)
        ds = np.gradient(s) if len(s) > 2 else np.ones(len(s))
        b = np.cross(way, bend)  # perpendicular al plano en que dobla
        angle = np.arctan2(np.einsum("ij,ij->i", b, y0), np.einsum("ij,ij->i", b, x0))
        mean = np.sum(k * np.abs(ds) * np.exp(2j * angle))
        lean = float(np.angle(mean)) / 2 if abs(mean) > 1e-6 else None
        if lean is None:
            lean = 0.0 if wide else math.pi / 2  # Recto: tumbado, mirando arriba
        out = math.cos(lean) * x0[0] + math.sin(lean) * y0[0]
        lean += math.pi if next(out[c] for c in (2, 0, 1) if abs(out[c]) > 1e-6) < 0 else 0.0  # De los dos sentidos, siempre el mismo
        phi = np.full(len(s), lean if wide else lean - math.pi / 2)
    if edge:
        phi = phi + math.pi / 2
    if twist is not None:
        phi = phi + (np.radians(twist[0]) * s / total if len(twist) == 1 else np.radians(steps(route, twist)(s)))
    if route.closed and fold:
        end = np.cos(phi[-1]) * x0[-1] + np.sin(phi[-1]) * y0[-1]
        begin = (np.cos(phi[0]) * x0[0] + np.sin(phi[0]) * y0[0], -np.sin(phi[0]) * x0[0] + np.cos(phi[0]) * y0[0])
        off = math.atan2(float(end @ begin[1]), float(end @ begin[0]))
        turn = 2 * math.pi / fold
        rest = (off + turn / 2) % turn - turn / 2
        if strict and abs(rest) > math.radians(30):
            raise Wrong(f"al cerrarse, la torsión deja los dos extremos {mm(abs(math.degrees(rest)))}° girados uno respecto del otro.", f"En un recorrido cerrado, `twist` es un múltiplo de {mm(math.degrees(turn))} deg.")
        phi = phi - rest * s / total
    i = 0
    for x in route.tracks:
        x.phi = phi[i : i + len(x.t)]
        i += len(x.t)
        c, n = np.cos(x.phi)[:, None], np.sin(x.phi)[:, None]
        x.x, x.y = c * x.x + n * x.y, c * x.y - n * x.x
        x.rigid = steady and not isinstance(x.span, Bow) and float(np.ptp(x.phi)) < 1e-9


def trimmed(route: Route, head: float, tail: float) -> Route:
    """El mismo recorrido, sin sus primeros `head` mm ni sus últimos `tail`: lo que ocupan unos extremos redondeados. Lo recorrido se sigue contando igual."""
    low, high = head, route.length - tail
    out = Route(route.spans, False, route.stops)
    for x in route.tracks:
        a, b = max(low, float(x.s[0])), min(high, float(x.s[-1]))
        if b - a < 1e-6:
            continue
        if a <= x.s[0] and b >= x.s[-1]:
            out.tracks.append(x)
            continue
        ta, tb = (float(np.interp(q, x.s, x.t)) for q in (a, b))
        gap = 1e-3 * (tb - ta)
        t = np.concatenate(([ta], x.t[(x.t > ta + gap) & (x.t < tb - gap)], [tb]))
        new = track(x.span, t, 0.0)
        new.s = np.interp(t, x.t, x.s)
        new.phi, new.rigid = np.interp(t, x.t, x.phi), x.rigid
        if x.rigid and isinstance(x.span, Arc):
            new.x, new.y = spin(x.x[0], x.span.axis, t), spin(x.y[0], x.span.axis, t)
            new.span = replace(x.span, out=spin(x.span.out, x.span.axis, ta), angle=tb - ta)
            new.t = t - ta
        else:
            side = np.stack([np.interp(t, x.t, x.x[:, c]) for c in range(3)], axis=1)
            side -= new.way * np.einsum("ij,ij->i", side, new.way)[:, None]
            new.x = side / np.linalg.norm(side, axis=1)[:, None]
            new.y = np.cross(new.way, new.x)
            if x.rigid and isinstance(x.span, Line):
                new.span, new.t = Line(new.at[0], new.at[-1]), t - ta
        out.tracks.append(new)
    return out


def steps(route: Route, values: np.ndarray) -> Callable[[np.ndarray], np.ndarray]:
    """Un valor por cada punto escrito, o uno al principio y otro al final, que cambia sin saltos entre ellos."""
    at = np.array((0.0, route.length)) if len(values) == 2 and len(route.stops) != 2 else route.stops
    values = np.asarray(values, float)
    if route.closed and len(at) > 1 and len(at) == len(route.stops):
        order = np.argsort(at)
        at, values = at[order], values[order]
        long = route.length
        at, values = np.concatenate((at - long, at, at + long)), np.tile(values, 3)
    if len(at) == 2:
        return lambda s: np.interp(s, at, values)
    return PchipInterpolator(at, values)


# --- Lo que no cabe ---------------------------------------------------------------------------------


def folded(route: Route, outline: Callable[[np.ndarray], np.ndarray]) -> tuple[float, np.ndarray, float] | None:
    """Dónde se dobla más de lo que admite el perfil: (parte del perfil que sí cabría, sitio, radio ahí). `outline(s)` da su borde en cada parada."""
    worst = None
    for x in route.tracks:
        edge = outline(x.s)
        need = np.max(edge[:, :, 0] * np.einsum("ij,ij->i", x.bend, x.x)[:, None] + edge[:, :, 1] * np.einsum("ij,ij->i", x.bend, x.y)[:, None], axis=1)
        i = int(need.argmax())
        if need[i] > 0.999 and (worst is None or need[i] > worst[0]):
            worst = float(need[i]), x.at[i], 1 / float(np.linalg.norm(x.bend[i]))
    return (0.99 / worst[0], worst[1], worst[2]) if worst else None


def dense(route: Route, step: float, limit: int = 5000) -> dict[str, np.ndarray]:
    """El recorrido con paradas seguidas, para mirar si se toca."""
    step = max(step, route.length / limit)
    rows: dict[str, list[np.ndarray]] = {k: [] for k in ("s", "at", "way", "x", "y")}
    for n, x in enumerate(route.tracks):
        many = max(2, math.ceil((x.s[-1] - x.s[0]) / step))
        mouth = not route.closed and n == len(route.tracks) - 1
        t = np.interp(np.linspace(x.s[0], x.s[-1], many + 1)[: None if mouth else -1], x.s, x.t)
        at, d1, _ = x.span.at(t)
        way = d1 / np.linalg.norm(d1, axis=1)[:, None]
        side = np.stack([np.interp(t, x.t, x.x[:, c]) for c in range(3)], axis=1)
        side -= way * np.einsum("ij,ij->i", side, way)[:, None]
        side /= np.linalg.norm(side, axis=1)[:, None]
        for k, v in zip(rows, (np.interp(t, x.t, x.s), at, way, side, np.cross(way, side)), strict=True):
            rows[k].append(v)
    return {k: np.concatenate(v) for k, v in rows.items()}


def crossed(route: Route, outline: Callable[[np.ndarray], np.ndarray], thin: float, circle: bool) -> tuple[np.ndarray, float, float] | None:
    """Si la pieza se mete en sí misma: (dónde, separación entre los dos pasos, parte del perfil que sí cabría). `circle`: el perfil es redondo."""
    d = dense(route, max(thin / 6, route.length / 4000))
    s, at = d["s"], d["at"]
    many, long = len(s), route.length
    edge = outline(s)
    reach = float(np.linalg.norm(edge, axis=2).max())
    step = float(np.diff(s).max()) if many > 1 else long
    pairs = cKDTree(at).query_pairs(2 * reach + step, output_type="ndarray")
    if not len(pairs):
        return None
    along = np.abs(s[pairs[:, 0]] - s[pairs[:, 1]])
    if route.closed:
        along = np.minimum(along, long - along)
    apart = np.linalg.norm(at[pairs[:, 0]] - at[pairs[:, 1]], axis=1)
    # Vecinos en la misma curva: lo recorrido es poco más que la distancia. De que no se doblen de más se ocupa `folded`
    pairs = pairs[(along > 3 * step) & (along > 1.3 * apart)]
    if not len(pairs):
        return None
    if circle:
        size = np.linalg.norm(edge, axis=2).max(axis=1)

        def hits(scale: float) -> np.ndarray:
            return pairs[_discs(d, pairs, size * scale * (1 - 1e-6), step)]
    else:
        hits = _outlines(d, edge, pairs, step, reach, route.closed)
    bad = hits(1.0)
    if not len(bad):
        return None
    gap = np.linalg.norm(at[bad[:, 0]] - at[bad[:, 1]], axis=1)
    k = int(gap.argmin())
    low, high = 0.0, 1.0
    if gap[k] > 1.5 * step:
        for _ in range(8):
            mid = (low + high) / 2
            low, high = (low, mid) if len(hits(mid)) else (mid, high)
    return (at[bad[k, 0]] + at[bad[k, 1]]) / 2, float(gap[k]), low


def _discs(d: dict[str, np.ndarray], pairs: np.ndarray, size: np.ndarray, step: float) -> np.ndarray:
    """Qué parejas de secciones redondas se cortan. Dos discos se tocan si coinciden sus trozos de la recta común a sus planos."""
    i, j = pairs[:, 0], pairs[:, 1]
    wi, wj, gap = d["way"][i], d["way"][j], d["at"][j] - d["at"][i]
    cross = np.cross(wi, wj)
    bent = np.linalg.norm(cross, axis=1)
    level = bent < 1e-3  # Paralelas: solo si están en el mismo plano
    flat = np.abs(np.einsum("ij,ij->i", gap, wi)) < step / 2
    line = cross / np.where(level, 1, bent)[:, None]
    # De cada centro a la recta común, dentro de su propio plano
    toward_i, toward_j = np.cross(line, wi), np.cross(line, wj)
    hi = np.einsum("ij,ij->i", gap, wj) / np.where(level, 1, np.einsum("ij,ij->i", toward_i, wj))
    hj = -np.einsum("ij,ij->i", gap, wi) / np.where(level, 1, np.einsum("ij,ij->i", toward_j, wi))
    chord = np.sqrt(np.maximum(size[i] ** 2 - hi**2, 0)) + np.sqrt(np.maximum(size[j] ** 2 - hj**2, 0))
    meet = (np.abs(hi) < size[i]) & (np.abs(hj) < size[j]) & (np.abs(np.einsum("ij,ij->i", gap, line)) < chord)
    return np.where(level, flat & (np.linalg.norm(gap, axis=1) < size[i] + size[j]), meet)


def _outlines(d: dict[str, np.ndarray], edge: np.ndarray, pairs: np.ndarray, step: float, reach: float, closed: bool) -> Callable[[float], np.ndarray]:
    """Qué parejas de secciones cualesquiera se cortan: si el borde de una entra en la rodaja de la otra."""
    at, many = d["at"], len(d["s"])
    pairs = np.concatenate((pairs, pairs[:, ::-1]))
    nxt = np.arange(1, many + 1) % many if closed else np.minimum(np.arange(1, many + 1), many - 1)

    def hits(scale: float) -> np.ndarray:
        found = []
        for part in np.array_split(pairs, max(1, len(pairs) * edge.shape[1] // 2_000_000 + 1)):
            i, j = part[:, 0], part[:, 1]
            rim = np.concatenate((np.zeros((len(part), 1, 2)), edge[j] * scale), axis=1)
            q = at[j][:, None] + rim[:, :, :1] * d["x"][j][:, None] + rim[:, :, 1:] * d["y"][j][:, None]
            a = np.einsum("nmk,nk->nm", q - at[i][:, None], d["way"][i])
            b = np.einsum("nmk,nk->nm", q - at[nxt[i]][:, None], d["way"][nxt[i]])
            slab = (a >= 0) & (b < 0) & (np.linalg.norm(q - at[i][:, None], axis=2) < reach * scale + 2 * step)
            if not slab.any():
                continue
            n, m = np.nonzero(slab)
            local = q[n, m] - at[i[n]] - d["way"][i[n]] * a[n, m][:, None]
            u, v = np.einsum("ij,ij->i", local, d["x"][i[n]]), np.einsum("ij,ij->i", local, d["y"][i[n]])
            inside = _within(np.stack((u, v), axis=1), edge[i[n]] * scale * 0.998)
            found.append(part[n[inside]])
        return np.concatenate(found) if found else np.zeros((0, 2), int)

    return hits


def _within(q: np.ndarray, ring: np.ndarray) -> np.ndarray:
    """Qué puntos caen dentro de su contorno (uno por punto)."""
    nxt = np.roll(ring, -1, axis=1)
    y, x = q[:, 1][:, None], q[:, 0][:, None]
    cross = (ring[:, :, 1] > y) != (nxt[:, :, 1] > y)
    with np.errstate(divide="ignore", invalid="ignore"):
        at = ring[:, :, 0] + (y - ring[:, :, 1]) * (nxt[:, :, 0] - ring[:, :, 0]) / (nxt[:, :, 1] - ring[:, :, 1])
    return np.sum(cross & (x < at), axis=1) % 2 == 1


# --- Sobre una pieza ya hecha -----------------------------------------------------------------------

SIDES = {"over": (1, 1), "side": (1, 1), "sides": (1, 1), None: (1, 1), "under": (1, -1), "edge": (0, 1)}  # cara → eje del perfil y sentido


@dataclass(frozen=True)
class Rail:
    """El recorrido de una pieza larga ya hecha, para poner cosas a lo largo de ella: dónde pasa, sus ejes y lo que sobresale el perfil."""

    s: np.ndarray
    at: np.ndarray
    way: np.ndarray
    x: np.ndarray
    y: np.ndarray
    far: np.ndarray  # (n, 4): hasta dónde llega el perfil en +x, −x, +y, −y
    closed: bool
    runs: tuple[tuple[int, int, Any], ...]  # cada tramo: de qué parada a cuál y, si es exacto, su recta o su arco
    core: Rail | None = None  # lo mismo sin los extremos redondeados o en punta
    marks: tuple[np.ndarray, ...] = ()  # los sitios escritos en `through`, uno a uno
    frame: np.ndarray | None = None  # de los ejes en que está escrito a los de la pieza

    FACES = frozenset(SIDES)

    @property
    def length(self) -> float:
        return float(self.s[-1])

    def moved(self, m: np.ndarray) -> Rail:
        r, t = m[:3, :3], m[:3, 3]
        go = lambda p: p @ r.T + t  # noqa: E731
        spans = tuple((i, j, Line(go(q.a), go(q.b)) if isinstance(q, Line) else Arc(go(q.center), q.out @ r.T, q.axis @ r.T, q.angle) if isinstance(q, Arc) else None) for i, j, q in self.runs)
        return Rail(self.s, go(self.at), self.way @ r.T, self.x @ r.T, self.y @ r.T, self.far, self.closed, spans, None if self.core is None else self.core.moved(m),
                    tuple(go(p) for p in self.marks), None if self.frame is None else m @ self.frame)

    def off(self, face: str | None, back: bool = False) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        """De una cara: hacia dónde mira en cada parada, el eje que la cruza de lado a lado y a qué distancia del recorrido está."""
        axis, sign = SIDES[face]
        sign = -sign if back else sign
        out = (self.x, self.y)[axis] * sign
        return out, np.cross(out, self.way), self.far[:, 2 * axis + (sign < 0)]

    def spot(self, s: float, across: float, face: str | None) -> np.ndarray:
        """Ejes de algo puesto en esa cara, a `s` del principio: x a lo largo, z hacia fuera."""
        n, _, high = self.off(face)
        i = int(np.clip(np.searchsorted(self.s, s, side="right") - 1, 0, len(self.s) - 2))
        while self.s[i + 1] - self.s[i] < 1e-9 and i > 0:  # Donde se juntan dos tramos la parada está repetida
            i -= 1
        h = float(self.s[i + 1] - self.s[i])
        t = float(np.clip((s - self.s[i]) / h, 0, 1))
        a, b, u, v = self.at[i], self.at[i + 1], self.way[i] * h, self.way[i + 1] * h
        p = (2 * t**3 - 3 * t**2 + 1) * a + (t**3 - 2 * t**2 + t) * u + (3 * t**2 - 2 * t**3) * b + (t**3 - t**2) * v
        way = unit((6 * t**2 - 6 * t) * (a - b) + (3 * t**2 - 4 * t + 1) * u + (3 * t**2 - 2 * t) * v)
        z = n[i] * (1 - t) + n[i + 1] * t
        z = unit(z - way * float(z @ way))
        m = np.eye(4)
        m[:3, 0], m[:3, 1], m[:3, 2] = way, np.cross(z, way), z
        m[:3, 3] = p + z * float(high[i] * (1 - t) + high[i + 1] * t) + m[:3, 1] * across
        return m

    def drop(self, m: np.ndarray, s: float, half: float, face: str | None) -> float:
        """Cuánto hay que hundir algo de base plana y `half` a cada lado para que no quede en el aire en una curva."""
        ends = [self.spot(q, 0.0, face)[:3, 3] for q in ((s - half) % self.length, (s + half) % self.length)] if self.closed else [self.spot(float(np.clip(q, 0, self.length)), 0.0, face)[:3, 3] for q in (s - half, s + half)]
        return max(0.0, *(float((m[:3, 3] - e) @ m[:3, 2]) for e in ends))


def rail(route: Route, outline: Callable[[np.ndarray], np.ndarray], core: Route | None = None) -> Rail:
    rows: list[list[np.ndarray]] = []
    runs, start = [], 0
    for x in route.tracks:
        if isinstance(x.span, Arc) and x.rigid:  # Solo guarda sus dos extremos
            t = np.linspace(0, x.span.angle, max(2, math.ceil(x.span.angle / math.radians(8)) + 1))
            at, d1, _ = x.span.at(t)
            row = [x.s[0] + t * x.span.radius, at, d1 / x.span.radius, spin(x.x[0], x.span.axis, t), spin(x.y[0], x.span.axis, t)]
        else:
            row = [x.s, x.at, x.way, x.x, x.y]
        edge = outline(row[0])
        row.append(np.stack((edge[:, :, 0].max(axis=1), -edge[:, :, 0].min(axis=1), edge[:, :, 1].max(axis=1), -edge[:, :, 1].min(axis=1)), axis=1))
        rows.append(row)
        runs.append((start, start + len(row[0]) - 1, x.span if x.rigid and not isinstance(x.span, Bow) else None))
        start += len(row[0])
    s, at, way, x_, y, far = (np.concatenate([r[k] for r in rows]) for k in range(6))
    return Rail(s, at, way, x_, y, far, route.closed, tuple(runs), None if core is None else rail(core, outline))


def beside(rail: Rail, face: str | None, shift: float, back: bool, sit: float) -> tuple[list[Span], list[Callable[[np.ndarray], np.ndarray]]]:
    """El recorrido que va por encima de una cara: sus tramos y, de cada uno, hacia dónde mira. `sit` es lo que baja su propio perfil."""
    rail = rail.core or rail  # Una franja llega hasta donde empieza la punta
    out, side, high = rail.off(face, back)
    at = rail.at + out * (high + sit)[:, None] + side * shift
    spans: list[Span] = []
    ups: list[Callable[[np.ndarray], np.ndarray]] = []
    for i, j, span in rail.runs:
        steady = float(np.ptp(high[i : j + 1])) < 1e-9
        if isinstance(span, Line) and steady:
            spans.append(Line(at[i], at[j]))
            ups.append(lambda t, n=out[i]: np.tile(n, (len(t), 1)))
        elif isinstance(span, Arc) and steady:
            center = span.center + span.axis * float((at[i] - span.center) @ span.axis)
            if float((at[i] - center) @ span.out) <= 1e-6:
                raise Wrong(f"por dentro de la curva, en {spot(rail.at[i])}, no cabe otra pieza.", "Ponla por fuera, o hazla más fina.")
            spans.append(Arc(center, at[i] - center, span.axis, span.angle))
            ups.append(lambda t, n=out[i], axis=span.axis: spin(n, axis, t))
        else:
            keep = [i, *(k for k in range(i + 1, j + 1) if float(np.linalg.norm(at[k] - at[k - 1])) > 1e-9)]
            if any(float((at[q] - at[p]) @ rail.way[p]) <= 0 for p, q in itertools.pairwise(keep)):
                raise Wrong(f"por dentro de la curva, en {spot(rail.at[i])}, no cabe otra pieza.", "Ponla por fuera, o hazla más fina.")
            bow = Bow(Curve(at[keep], list(range(len(keep))), ends=(rail.way[i], rail.way[j])), 0, len(keep) - 1)
            spans.append(bow)
            ups.append(lambda t, n=out[keep], b=bow.breaks: np.stack([np.interp(t, b, n[:, c]) for c in range(3)], axis=1))
    return spans, ups
