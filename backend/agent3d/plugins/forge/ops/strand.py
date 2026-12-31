"""Pieza alargada: un perfil que sigue un recorrido. Bandas, hilos, cuerdas, mangueras, juntas, asas y molduras.

Quien diseña dice el perfil, por dónde pasa y las medidas. El recorrido se calcula en `routes.py` y el sólido en `strands.py`; aquí se juntan y se dice
qué no cabe y qué sí cabría. Es una forma fija: ni se estira ni se mueve como goma o cuerda de verdad.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass, replace
from typing import Any

import numpy as np

from ...retouch import solid
from .. import bind as b
from ..body import volume
from ..drawing import Drawing
from ..engine import Drawn
from ..evaluate import Wrong
from ..registry import Field, shape
from ..routes import (
    Bow,
    Knot,
    Line,
    Route,
    Span,
    Wheel,
    aimed,
    around,
    beside,
    cornered,
    crossed,
    fitted,
    folded,
    hung,
    laid,
    mm,
    oriented,
    rail,
    smooth,
    spot,
    steps,
    trimmed,
    unit,
)
from ..strands import Dims, Profile, arc, centered, disc, drawn, line, pace, poly, solid_of, tipped
from .strand_ref import Along
from .sweeps import _spine

KINDS: dict[str, tuple[str, tuple[str, ...]]] = {  # Qué es y qué medidas pide
    "round": ("Redondo macizo", ("d",)), "tube": ("Hueco", ("d", "wall")), "flat": ("Cinta con los cantos redondeados", ("wide", "thick")), "oval": ("Ovalado", ("wide", "thick")),
    "square": ("Cuadrado", ("wide",)), "rect": ("Rectangular", ("wide", "thick")), "hex": ("Hexagonal, entre caras", ("wide",)), "dshape": ("En D: base plana y lomo redondo", ("wide", "high")),
    "channel": ("En U", ("wide", "high", "wall")), "angle": ("En L", ("wide", "high", "wall")), "rope": ("Cuerda de cabos torcidos", ("d",)),
}
ENDS = ("flat", "round", "point")
SIZES = ("d", "wide", "thick", "high", "wall")
MOST_STATIONS = 6000


# --- El perfil --------------------------------------------------------------------------------------


def profile_of(a: Any) -> Profile:
    if isinstance(a.profile, Drawing):
        if a.kind is not None:
            raise Wrong(f"lleva dos perfiles: «{a.kind}» y un dibujo.", "Deja solo `profile` con el dibujo, o quita `profile`.")
        if extra := [k for k in SIZES if getattr(a, k) is not None]:
            raise Wrong(f"un dibujo ya trae sus medidas: sobra «{extra[0]}».", "Cambia el tamaño en el dibujo.")
        loops = drawn(a.profile)
        area, c = a.profile.area, a.profile.shape.center()
        return Profile("profile", (("one", (1.0,)),), lambda _: loops, drawn=(area, float(c.X), float(c.Y)))
    if a.kind is None:
        raise Wrong("falta el perfil.", f"Uno de {', '.join(KINDS)}, o profile con el nombre de un dibujo plano. Ejemplo: add strand round d 3 mm through [[0, 0, 0], [40, 0, 0]] mm")
    what, need = KINDS[a.kind]
    for k in need:
        if getattr(a, k) is None:
            raise Wrong(f"al perfil {a.kind} le falta «{k}».", f"{a.kind} lleva {', '.join(need)}.")
    for k in SIZES:
        if getattr(a, k) is not None and k not in need:
            raise Wrong(f"el perfil {a.kind} no lleva «{k}».", f"{a.kind} lleva {', '.join(need)}.")
    if a.r is not None and a.kind not in ("flat", "rect", "square"):
        raise Wrong(f"el perfil {a.kind} no lleva «r».", "El radio de los cantos es de flat, rect y square.")
    if a.kind != "rope" and (a.strands is not None or a.pitch is not None):
        raise Wrong(f"«{'strands' if a.strands is not None else 'pitch'}» es de una cuerda, y el perfil es {a.kind}.", "Usa strand rope d 8 mm strands 3 pitch 25 mm.")
    dims = tuple((k, tuple(getattr(a, k))) for k in need)
    low = {k: min(v) for k, v in dims}
    return MAKERS[a.kind](a, dims, low)


def _flat(a: Any, dims: Any, low: dict[str, float]) -> Profile:
    t = low.get("thick", low["wide"])
    small = min(low["wide"], t)
    r = a.r if a.r is not None else t / 4 if a.kind == "flat" else 0.0
    if r < 0 or r > small / 2 + 1e-9:
        raise Wrong(f"un canto de radio {mm(r)} mm no cabe en {mm(small)} mm.", f"`r` llega hasta {mm(small / 2)} mm, la mitad del lado corto.")
    whole = r > t / 2 - 1e-9
    if whole and (len({v for k, v in dims if k == "thick"}) and any(k == "thick" and len(set(v)) > 1 for k, v in dims)):
        r, whole = 0.96 * t / 2, False
    if whole and low["wide"] < t * (1 + 1e-6):
        return replace(_round(a, (("d", dims[0][1]),), {"d": low["wide"]}), kind=a.kind)
    names = ("under", "edge", "over", "edge")

    def make(d: Dims) -> Any:
        from ..strands import _boxed
        return (_boxed(d["wide"], d.get("thick", d["wide"]), r, names, whole),)
    return Profile(a.kind, dims, make, wide=a.kind != "square", fold=4 if a.kind == "square" else 2)


def _round(a: Any, dims: Any, low: dict[str, float]) -> Profile:
    return Profile("round", dims, lambda d: (disc(d["d"], "side"),), fold=0)


def _tube(a: Any, dims: Any, low: dict[str, float]) -> Profile:
    if 2 * max(a.wall) >= low["d"] - 1e-6:
        raise Wrong(f"con una pared de {mm(max(a.wall))} mm no queda hueco en Ø{mm(low['d'])} mm.", f"La pared tiene que ser menor que {mm(low['d'] / 2)} mm; si va macizo, usa round.")
    return Profile("tube", dims, lambda d: (disc(d["d"], "side"), disc(d["d"] - 2 * d["wall"], "bore")), fold=0)


def _oval(a: Any, dims: Any, low: dict[str, float]) -> Profile:
    def make(d: Dims) -> Any:
        w, t, o = d["wide"] / 2, d["thick"] / 2, 0 * d["wide"]
        return ((arc(o, o, w, t, 0, math.pi, "side", "over"), arc(o, o, w, t, math.pi, 2 * math.pi, "side", "under")),)
    return Profile("oval", dims, make, wide=True, fold=2)


def _hex(a: Any, dims: Any, low: dict[str, float]) -> Profile:
    def make(d: Dims) -> Any:
        r = d["wide"] / math.sqrt(3)
        return (poly([(r * math.cos(math.radians(60 * i)), r * math.sin(math.radians(60 * i))) for i in range(6)], {i: f"side[{i}]" for i in range(6)}),)
    return Profile("hex", dims, make, fold=6)


def _dshape(a: Any, dims: Any, low: dict[str, float]) -> Profile:
    d = dict(dims)
    ratio = [(h / w) for w in d["wide"] for h in d["high"]]
    if min(ratio) < 0.5 - 1e-9 < max(ratio) - 1e-9:
        raise Wrong("en una D que cambia de medida, el alto tiene que pasar siempre de la mitad del ancho, o nunca.", "Con `high` igual a medio `wide` sale medio círculo.")
    if max(ratio) <= 0.5 + 1e-9:
        if len(set(np.round(ratio, 9))) > 1:
            raise Wrong("una D rebajada no puede cambiar de proporción a lo largo.", "Cambia `wide` y `high` a la vez, o usa un alto mayor que medio ancho.")
        q = ratio[0]
        rho = (q**2 + 0.25) / (2 * q)  # radio por unidad de ancho
        half = math.asin(min(1.0, 0.5 / rho))

        def low_d(x: Dims) -> Any:
            w = x["wide"]
            return ((line((-w / 2, 0 * w), (w / 2, 0 * w), "under"), arc(0 * w, w * (q - rho), w * rho, w * rho, math.pi / 2 - half, math.pi / 2 + half, "over")),)
        return Profile("dshape", dims, centered(low_d))

    def high_d(x: Dims) -> Any:
        w, h = x["wide"], x["high"]
        r = w / 2
        return ((line((-r, 0 * r), (r, 0 * r), "under"), line((r, 0 * r), (r, h - r), "edge"), arc(0 * r, h - r, r, r, 0, math.pi, "over"), line((-r, h - r), (-r, 0 * r), "edge")),)
    return Profile("dshape", dims, centered(high_d))


def _channel(a: Any, dims: Any, low: dict[str, float]) -> Profile:
    if 2 * max(a.wall) >= low["wide"] - 1e-6 or max(a.wall) >= low["high"] - 1e-6:
        raise Wrong(f"con una pared de {mm(max(a.wall))} mm no queda canal en {mm(low['wide'])} × {mm(low['high'])} mm.", "Baja `wall` o sube `wide` y `high`.")

    def make(d: Dims) -> Any:
        w, h, t = d["wide"] / 2, d["high"], d["wall"]
        o = 0 * w
        return (poly([(-w, o), (w, o), (w, h), (w - t, h), (w - t, t), (-w + t, t), (-w + t, h), (-w, h)], {0: "under", 1: "edge", 4: "floor", 7: "edge"}),)
    return Profile("channel", dims, centered(make))


def _angle(a: Any, dims: Any, low: dict[str, float]) -> Profile:
    if max(a.wall) >= min(low["wide"], low["high"]) - 1e-6:
        raise Wrong(f"con una pared de {mm(max(a.wall))} mm no queda ángulo en {mm(low['wide'])} × {mm(low['high'])} mm.", "Baja `wall`.")

    def make(d: Dims) -> Any:
        w, h, t = d["wide"], d["high"], d["wall"]
        o = 0 * w
        return (poly([(o, o), (w, o), (w, t), (t, t), (t, h), (o, h)], {0: "under", 5: "back"}),)
    return Profile("angle", dims, centered(make))


def _rope(a: Any, dims: Any, low: dict[str, float]) -> Profile:
    n = 3 if a.strands is None else a.strands
    if not 2 <= n <= 12:
        raise Wrong(f"una cuerda lleva de 2 a 12 cabos, y pide {n}.")
    high = max(dims[0][1])
    pitch = 3.5 * high if a.pitch is None else a.pitch
    if pitch < 1.5 * high:
        raise Wrong(f"con un paso de {mm(pitch)} mm los cabos de una cuerda de Ø{mm(high)} mm irían casi de través.", f"`pitch` tiene que pasar de {mm(1.5 * high)} mm; lo habitual es de 3 a 4 veces el diámetro.")
    # Cabos que se meten un 4 % uno en otro: una sola pieza, y lo de dentro queda macizo.
    ring = 0.96 / math.sin(math.pi / n)
    share = ring / (1 + ring)  # del centro al eje de un cabo, por unidad de radio

    def make(d: Dims) -> Any:
        big = d["d"] / 2
        rho, r = big * share, big * (1 - share)
        cut = math.pi / n + math.acos(min(1.0, 0.96))
        sides = []
        for i in range(n):
            m = 2 * math.pi * i / n
            sides.append(arc(rho * math.cos(m), rho * math.sin(m), r, r, m - math.pi / 2 - math.pi / n + (cut - math.pi / n), m + math.pi / 2 + math.pi / n - (cut - math.pi / n), f"side[{i}]"))
        return (tuple(sides),)
    return Profile("rope", dims, make, fold=n, twist=2 * math.pi / pitch, said=f"{n} cabos, una vuelta cada {mm(pitch)} mm")


MAKERS: dict[str, Callable[[Any, Any, dict[str, float]], Profile]] = {
    "round": _round, "tube": _tube, "flat": _flat, "rect": _flat, "square": _flat, "oval": _oval, "hex": _hex, "dshape": _dshape, "channel": _channel, "angle": _angle, "rope": _rope}


# --- El recorrido -----------------------------------------------------------------------------------


@dataclass(frozen=True)
class Plan:
    """Lo que hace falta para trazar el recorrido otra vez, más tenso o más suelto."""

    items: tuple[Any, ...]  # Knot o Wheel
    closed: bool
    bend: float | None
    hang: float | None
    held: bool = False  # el largo está pedido


def _pulled(knots: list[Knot], closed: bool, pull: float) -> list[Knot]:
    """Los puntos libres, más cerca (0) o más lejos (más de 1) de la línea que une los fijos."""
    if pull == 1:
        return knots
    fixed = [i for i, k in enumerate(knots) if not k.free]
    at = [k.at for k in knots]
    if not fixed:
        center = np.mean(at, axis=0)
        return [replace(k, at=center + (k.at - center) * pull) for k in knots]
    n, out = len(knots), list(knots)
    for i, k in enumerate(knots):
        if not k.free:
            continue
        before = max((f for f in fixed if f < i), default=fixed[-1] - n if closed else fixed[0])
        after = min((f for f in fixed if f > i), default=fixed[0] + n if closed else fixed[-1])
        a, z = knots[before % n], knots[after % n]
        way = [a.at if a.to is None else a.to, *(at[j % n] for j in range(before + 1, after)), z.at]
        run = np.concatenate(([0.0], np.cumsum(np.linalg.norm(np.diff(np.array(way), axis=0), axis=1))))
        base = way[0] + (way[-1] - way[0]) * run[i - before] / run[-1]
        out[i] = replace(k, at=base + (k.at - base) * pull)
    return out


def trace(plan: Plan, pull: float, clear: float) -> tuple[list[Span], list[tuple[int, float]]]:
    if any(isinstance(x, Wheel) for x in plan.items):
        return around([x if isinstance(x, Wheel) else Wheel(x.at, 0.0) for x in plan.items], plan.closed, clear)
    knots = _pulled(list(plan.items), plan.closed, pull)
    if plan.hang is not None:
        a, z = knots[0], knots[-1]
        spans = hung(a.at, z.at, plan.hang, np.array((0.0, 0.0, -1.0)))
        return spans, [(0, 0.0), (0, spans[-1].end)]
    if plan.bend is not None:
        points = [p for k in knots for p in ((k.at,) if k.to is None else (k.at, k.to))]
        ring = [*points, points[0]] if plan.closed else points
        edges, _ = _spine(ring, plan.bend, 0.0, "el perfil")
        return cornered(edges, len(points), points, plan.closed)
    return smooth(oriented(knots, plan.closed), plan.closed, pull, plan.held)


def _planned(a: Any, k: int) -> Plan:
    items: list[Any] = []
    for x in a.through:
        turned = np.array((1.0, 1.0, float(k)))
        items.append(replace(x, center=x.center * turned) if isinstance(x, Wheel) else replace(x, at=x.at * turned))
    closed = a.closed
    if not closed and len(items) > 3 and all(isinstance(x, Knot) for x in (items[0], items[-1])) and float(np.linalg.norm(items[0].at - items[-1].at)) < 1e-6:
        items, closed = items[:-1], True  # Repetir el primer punto también lo cierra, como en tube
    if len(items) < 2 and not closed:
        raise Wrong("un recorrido necesita al menos dos puntos.")
    wheels = any(isinstance(x, Wheel) for x in items)
    if wheels:
        for name, on in (("bend", a.bend is not None), ("hang", a.hang), ("length", a.length is not None), ("twist", a.twist is not None)):
            if on:
                raise Wrong(f"«{name}» no va con around: una banda tensa entre poleas ya tiene su forma.", "Para otro largo, mueve una polea; la respuesta dice cuánto mide.")
    else:
        fixed = (0, len(items) - 1)
        items = [replace(x, free=x.free and (closed or i not in fixed)) for i, x in enumerate(items)]
    if a.hang:
        if a.length is None:
            raise Wrong("«hang» necesita `length`, lo que mide lo que cuelga.", "Ejemplo: hang length 240 mm.")
        if closed or len(items) != 2:
            raise Wrong("«hang» cuelga entre dos extremos, sin puntos intermedios.", "Da solo el principio y el final en `through`.")
        if a.bend is not None:
            raise Wrong("«hang» no lleva bend: la curva la da su peso.")
    if a.bend is not None and a.bend <= 0:
        raise Wrong("«bend» tiene que ser mayor que 0.")
    return Plan(tuple(items), closed, a.bend, a.length if a.hang else None, a.length is not None)


def _sizes(route: Route, p: Profile, items: int) -> Callable[[np.ndarray], Dims]:
    made = {}
    for name, values in p.dims:
        if len(set(values)) == 1:
            made[name] = lambda s, v=values[0]: np.full(len(np.atleast_1d(s)), v)
            continue
        if len(values) not in ((items,) if route.closed else (2, items)):
            raise Wrong(f"«{name}» da {len(values)} medidas y el recorrido tiene {items} puntos.", "Da una sola o una por punto." if route.closed else "Da una sola, una por punto, o dos: la del principio y la del final.")
        made[name] = steps(route, np.array(values))
    return lambda s: {k: np.asarray(f(np.atleast_1d(s)), float) for k, f in made.items()}


# --- La forma ---------------------------------------------------------------------------------------


@shape("strand", "Pieza alargada: un perfil que sigue un recorrido. Banda, hilo, cuerda, manguera, junta, asa, moldura. Forma fija: no se estira", [
    Field("kind", "word", "El perfil: " + "; ".join(f"{k} ({', '.join(v[1])})" for k, v in KINDS.items()), bare=True, words=tuple(KINDS)),
    Field("through", "route", "Por dónde pasa, con una curva suave. En un conjunto, también caras y agujeros de otras piezas (pieza.paso.cara) y around(pieza.paso.cara) para rodear una polea", True),
    Field("profile", "drawing", "En vez de un perfil de la lista, un dibujo plano: su [0, 0] va por el recorrido, x a la derecha e y arriba"),
    Field("d", "widths", "Diámetro. Como todas estas medidas: una, dos (principio y final) o una por punto"),
    Field("wide", "widths", "Ancho"), Field("thick", "widths", "Grosor"), Field("high", "widths", "Alto"), Field("wall", "widths", "Pared"),
    Field("r", "length", "Radio de los cantos de flat, rect y square"),
    Field("strands", "count", "Cabos de la cuerda. Sin él, 3"), Field("pitch", "size", "Lo que avanza la cuerda en una vuelta"),
    Field("closed", "flag", "Cierra el recorrido sobre su primer punto"),
    Field("bend", "length", "Rectas con esquinas de este radio, en vez de una curva"),
    Field("up", "direction", "Hacia dónde mira el lado ancho (la y del perfil). Sin él, una cinta dobla por su lado fácil"),
    Field("edge", "flag", "De canto: el perfil girado 90°"),
    Field("twist", "angles", "Torsión: el total, o una por punto"),
    Field("length", "size", "Largo que debe medir: la curva se adapta entre sus extremos"),
    Field("head", "word", "Cómo empieza: recto, redondeado o en punta. Cuenta en el largo", default="flat", words=ENDS), Field("tail", "word", "Cómo acaba", default="flat", words=ENDS),
    Field("hang", "flag", "Cuelga entre dos extremos con ese `length`. Aproximado"),
], "correa = add strand flat wide 20 mm thick 2 mm through [[0, 0, 0], [40, 0, 25], [80, 0, 0]] mm", {
    "start": "la boca por donde empieza", "end": "la del otro extremo", "sides": "las de fuera", "bore": "la pared de dentro de tube",
    "over": "el lado ancho que mira a `up`", "under": "el contrario", "edge": "los cantos", "side[0]": "cada lado de un dibujo, un hex o una cuerda"})
def strand(a: Any, h: float, k: int) -> Drawn:
    p = profile_of(a)
    if isinstance(a.through[0], Along):
        return _along(a, p)
    plan = _planned(a, k)
    most = p.most
    rim = most.outline()[0]
    reach = float(np.linalg.norm(rim, axis=1).max())
    clear = float(np.abs(rim[:, 1] if p.wide or not a.edge else rim[:, 0]).max())
    plain = p.steady and a.twist is None and not p.twist
    if a.twist is not None and len(a.twist) not in (1, len(plan.items)):
        raise Wrong(f"«twist» da {len(a.twist)} ángulos y el recorrido tiene {len(plan.items)} puntos.", "Da uno, el total, o uno por punto.")

    def lay(pull: float, fine: bool = False) -> Route:
        spans, stops = trace(plan, pull, clear)
        if not fine:
            return laid(spans, plan.closed, stops, math.radians(20))
        rate = p.twist + (math.radians(float(np.max(np.abs(np.diff([0.0, *a.twist]))))) if a.twist is not None else 0.0) / max(sum(_long(x) for x in spans) / max(1, len(plan.items) - 1), 1e-9)

        def least(x: Span) -> int:
            if plain and not plan.closed:
                return 1
            turns = rate * _long(x) / pace(reach, 1) / max(1, len(x.breaks) - 1)
            around_ = x.angle / pace(x.radius + reach, 1) if not isinstance(x, (Bow, Line)) else 0
            return max(1 if plain else 6 if p.steady else 4 * len(plan.items), math.ceil(turns), math.ceil(around_))
        many = sum(least(x) * (len(x.breaks) - 1) for x in spans)
        if many > MOST_STATIONS:
            raise Wrong("son demasiadas vueltas para un solo sólido.", "Sube `pitch`, acorta la pieza o hazla con round.")
        out = laid(spans, plan.closed, stops, pace(reach, 1), least)
        twist = np.array(a.twist) if a.twist is not None else None
        if p.twist:
            rope = math.degrees(p.twist * out.length)
            twist = np.array((rope,)) if twist is None else twist
        aimed(out, p.wide, None if a.up is None else unit(np.array(a.up, float) * (1, 1, k)), a.edge, twist, p.fold, plain, strict=a.twist is not None)
        return out

    notes = []
    pull = 1.0
    if a.length is not None and not a.hang:
        _, pull = fitted(lay, a.length)
        if plan.closed and not any(not x.free for x in plan.items):
            much = mm(abs(pull - 1) * 100)
            notes.append(f"Para medir {mm(a.length)} mm, el recorrido es un {much} % más grande: ya no pasa justo por los puntos dados." if pull > 1 else
                         f"Para medir {mm(a.length)} mm, el recorrido es un {much} % más pequeño: ya no pasa justo por los puntos dados.")
        elif abs(pull - 1) > 1e-6 and any(x.free for x in plan.items):
            notes.append(f"Para medir {mm(a.length)} mm, la curva se ha movido: ya solo pasa justo por los extremos.")
    route = lay(pull, True)
    for _ in range(3):  # Un perfil que no es simétrico: se mira qué lado queda contra la polea y se vuelve a trazar
        inner = _inward(route, rim) if any(isinstance(x, Wheel) for x in plan.items) else None
        if inner is None or abs(inner - clear) < 1e-9:
            break
        clear = inner
        route = lay(pull, True)
    sizes = _sizes(route, p, len(plan.items))

    def outline(s: np.ndarray) -> np.ndarray:
        return np.broadcast_to(rim, (len(s), *rim.shape)) if p.steady else p.at(sizes(s)).outline()

    made = _made(a, p, route, sizes, outline, rim, notes, tuple(x.center if isinstance(x, Wheel) else x.at if x.to is None else (x.at + x.to) / 2 for x in plan.items))
    return replace(made, rail=replace(made.rail, frame=np.diag((1.0, 1.0, float(k), 1.0))))


def _made(a: Any, p: Profile, route: Route, sizes: Callable[[np.ndarray], Dims], outline: Callable[[np.ndarray], np.ndarray], rim: np.ndarray, notes: list[str],
          marks: tuple[np.ndarray, ...] = ()) -> Drawn:
    """El sólido, con sus extremos, y lo que se cuenta de él."""
    _fits(route, p, outline, rim)
    ends = _ends(a, p, route, outline)
    core = trimmed(route, *ends) if ends else None
    made = solid_of(core or route, p, sizes)
    if core is not None:
        made = tipped(made, core, p, sizes, (a.head, a.tail))
    if not solid._ok(made.shape) or abs(volume(made.shape) - made.volume) > 3e-3 * made.volume:
        raise Wrong("ese recorrido no da un sólido sano.", "Suaviza el recorrido: menos puntos, más separados, o un cambio de medida más gradual.")
    tight = route.tightest()
    facts = {"length_mm": round(route.length, 3), "min_radius_mm": round(tight[0], 3) if tight else None, **({"min_radius_at": [round(float(v), 2) for v in tight[1]]} if tight else {}),
             "closed": route.closed, "strain": 0.0 if p.kind == "rope" else round(_strain(route, outline), 6)}  # Los cabos de una cuerda resbalan al doblarla
    if a.hang:
        facts["draft"] = True
        notes.append("La caída es aproximada: cuelga como un hilo sin rigidez, y no cambia si se mueve. Tómala como borrador.")
    said = f"({NAMES[p.kind]}{', ' + p.said if p.said else ''}). Largo {mm(route.length)} mm, " + (f"radio mínimo {mm(tight[0])} mm" if tight else "recto")
    return Drawn(made.shape, names=made.names, notes=tuple(notes), said=said, route=facts, rail=replace(rail(route, outline, core), marks=marks, frame=np.eye(4)))


def _along(a: Any, p: Profile) -> Drawn:
    """Una franja o un filo: el recorrido de otra pieza larga, apoyado en una de sus caras."""
    for name, on in (("bend", a.bend is not None), ("hang", a.hang), ("length", a.length is not None), ("twist", a.twist is not None), ("up", a.up is not None), ("edge", a.edge), ("closed", a.closed)):
        if on:
            raise Wrong(f"«{name}» no va con along: el recorrido es el de la otra pieza.", "Cambia la otra pieza, o da los puntos.")
    it: Along = a.through[0]
    if not p.steady:
        raise Wrong("una franja que cambia de medida no va con along.", "Usa una sola medida.")
    rim = p.most.outline()[0]
    spans, ups = beside(it.rail, it.face, it.shift, it.back, float(-rim[:, 1].min()))
    plain = not p.twist
    reach = float(np.linalg.norm(rim, axis=1).max())

    def least(x: Span) -> int:
        many = _long(x) * p.twist / pace(reach, 1) / max(1, len(x.breaks) - 1)
        return max(1, math.ceil(many), 1 if plain or isinstance(x, (Bow, Line)) else math.ceil(x.angle / pace(x.radius + reach, 1)))
    route = laid(spans, it.rail.closed, [(0, 0.0), (len(spans) - 1, spans[-1].end)], pace(reach, 1), least)
    aimed(route, p.wide, ups, False, np.array((math.degrees(p.twist * route.length),)) if p.twist else None, p.fold, plain)
    return _made(a, p, route, _sizes(route, p, 2), lambda s: np.broadcast_to(rim, (len(s), *rim.shape)), rim, [])


def _ends(a: Any, p: Profile, route: Route, outline: Callable[[np.ndarray], np.ndarray]) -> tuple[float, float] | None:
    """Lo que ocupa cada extremo redondeado o en punta: medio ancho de lo que mide ahí."""
    if a.head == a.tail == "flat":
        return None
    if route.closed:
        raise Wrong("un recorrido cerrado no tiene extremos.", "Quita `head` y `tail`.")
    if p.kind not in ("round", "flat", "oval", "square", "rect", "hex", "dshape"):
        raise Wrong(f"el perfil {p.kind} acaba en corte recto.", "Redondeado o en punta: round, flat, oval, square, rect, hex y dshape.")
    out = []
    for how, end, sign in ((a.head, 0.0, 1), (a.tail, route.length, -1)):
        e = 0.0
        for _ in range(4 if how != "flat" else 0):
            e = float(np.abs(outline(np.array([end + sign * e]))[0][:, 0]).max())
        out.append(e)
    if sum(out) > 0.95 * route.length:
        raise Wrong(f"los extremos ocupan {mm(sum(out))} mm y la pieza mide {mm(route.length)} mm.", "Alárgala o déjalos rectos.")
    return out[0], out[1]


NAMES = {"round": "redondo", "tube": "tubo", "flat": "cinta", "oval": "ovalado", "square": "cuadrado", "rect": "rectangular", "hex": "hexagonal", "dshape": "en D", "channel": "en U", "angle": "en L",
         "rope": "cuerda", "profile": "perfil propio"}


def _long(x: Span) -> float:
    return float(x.curve.lengths()[x.first : x.last].sum()) if isinstance(x, Bow) else x.end if isinstance(x, Line) else x.angle * x.radius


def _inward(route: Route, rim: np.ndarray) -> float:
    """Lo que sobresale el perfil hacia el centro de las poleas."""
    out = 0.0
    for x in route.tracks:
        if (size := float(np.linalg.norm(x.bend[0]))) > 1e-9:
            into = x.bend[0] / size
            out = max(out, float(np.max(rim[:, 0] * float(into @ x.x[0]) + rim[:, 1] * float(into @ x.y[0]))))
    return out


def _strain(route: Route, outline: Callable[[np.ndarray], np.ndarray]) -> float:
    """Lo que se estiraría la fibra de fuera si una pieza recta se doblara hasta esta forma."""
    worst = 0.0
    for x in route.tracks:
        edge = outline(x.s)
        far = np.max(np.abs(edge[:, :, 0] * np.einsum("ij,ij->i", x.bend, x.x)[:, None] + edge[:, :, 1] * np.einsum("ij,ij->i", x.bend, x.y)[:, None]), axis=1)
        worst = max(worst, float(far.max()))
    return worst


def _smaller(p: Profile, share: float) -> str:
    """Las medidas del perfil que sí cabrían."""
    if p.drawn is not None:
        return f"el dibujo al {math.floor(share * 100)} %"
    return ", ".join(f"{k} {mm(math.floor(max(v) * share * 100) / 100)} mm" for k, v in p.dims)


def _fits(route: Route, p: Profile, outline: Callable[[np.ndarray], np.ndarray], rim: np.ndarray) -> None:
    if (bad := folded(route, outline)) is not None:
        share, at, radius = bad
        raise Wrong(f"la curva es demasiado cerrada en {spot(at)}: ahí tiene {mm(radius)} mm de radio y el perfil necesita {mm(radius / share * 0.99)} mm o más.",
                    f"Abre la curva en ese punto, o adelgaza el perfil: cabría con {_smaller(p, share)}.")
    if len(route.tracks) == 1 and isinstance(route.tracks[0].span, Line):
        return
    thin = float(min(np.ptp(rim[:, 0]), np.ptp(rim[:, 1])))
    if (hit := crossed(route, outline, thin, p.fold == 0)) is not None:
        at, gap, share = hit
        if share < 0.02:
            raise Wrong(f"el recorrido se cruza consigo mismo en {spot(at)}.", "Separa los dos pasos por ahí: súbele la z a uno de ellos.")
        raise Wrong(f"se mete en sí misma en {spot(at)}: los dos pasos están a {mm(gap)} mm.", f"Sepáralos, o adelgaza el perfil: cabría con {_smaller(p, share)}.")


def lasting(facts: dict[str, Any], material: str | None) -> str | None:
    """Si doblarla en ese material la dejaría marcada o la rompería. None si no se sabe o si aguanta."""
    from ....core.materials import CATALOG, family

    m = CATALOG.get(family(material) or "")
    if not m or not m.young or not m.yield_strength or not facts.get("min_radius_mm") or not facts.get("strain"):
        return None
    limit = m.yield_strength / m.young
    if facts["strain"] <= limit:
        return None
    need = facts["min_radius_mm"] * facts["strain"] / limit
    return (f"Radio {mm(facts['min_radius_mm'])} mm: si esta pieza se hace recta y se dobla al montarla, en {m.name} hacen falta {mm(need)} mm o más para que no quede marcada ni se rompa. "
            "Fabricada ya con esa curva no hay problema.")


__all__ = ["b", "lasting", "strand"]
