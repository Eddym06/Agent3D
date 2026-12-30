"""Formas que siguen un recorrido: tubos, barridos y muelles. El eje es una línea quebrada con las curvas redondeadas."""

from __future__ import annotations

import math
from collections.abc import Callable
from typing import Any

import numpy as np
from build123d import Compound, Edge, Face, Plane, Shape, Solid, Vector, Wire

from ...retouch import build as old
from ...retouch import solid
from ..body import _inner_point, volume
from ..drawing import Drawing
from ..engine import Drawn
from ..evaluate import Wrong
from ..registry import Field, shape

ENDS = {"start": "la boca por donde empieza el recorrido", "end": "la del otro extremo", "sides": "las de fuera",
        "side[0]": "la pared de cada tramo del recorrido, contando desde 0"}
TUBE = {**ENDS, "bore": "la pared de dentro del hueco"}
MAX_TURNS = 500.0
CROSSED = "ese recorrido se cruza o se toca consigo mismo: el volumen no es sección × largo.", "Separa los tramos del recorrido o baja el radio de doblado."


def _mm(v: float) -> str:
    return f"{v:.6g}".replace(".", ",")


def _turn(points: Any, k: int) -> list[np.ndarray]:
    """Los puntos del recorrido. Un corte entra en la cara: el recorrido se mide hacia dentro."""
    return [np.array((float(x), float(y), float(k) * float(z))) for x, y, z in points]


def _spine(points: list[np.ndarray], bend: float, reach: float, what: str) -> tuple[list[Edge], bool]:
    """El eje: rectas y arcos de radio `bend` en cada quiebro. `reach` es lo que se aparta la sección del eje."""
    closed = len(points) > 3 and float(np.linalg.norm(points[-1] - points[0])) < 1e-6
    spots = points[:-1] if closed else points
    count = len(spots)
    if count < (3 if closed else 2):
        raise Wrong("un recorrido cerrado necesita tres puntos distintos.", "Da los puntos del borde y repite el primero al final.")
    for i in range(count):
        if float(np.linalg.norm(spots[(i + 1) % count] - spots[i])) < 1e-6:
            raise Wrong(f"el punto {i + 1} del recorrido cae encima del anterior.", "Quita uno de los dos.")
    before = {i: solid._u(spots[i - 1 if i else count - 1] - spots[i]) for i in range(count)}
    after = {i: solid._u(spots[(i + 1) % count] - spots[i]) for i in range(count)}
    back, arc = {}, {}
    for i in range(count) if closed else range(1, count - 1):
        half = math.acos(float(np.clip(before[i] @ after[i], -1, 1))) / 2
        if half < 1e-3:
            raise Wrong(f"el recorrido vuelve sobre sí mismo en el punto {i + 1}.", "Dos tramos seguidos no pueden ir y volver por el mismo sitio.")
        if half > math.pi / 2 - 1e-6:
            continue  # Sigue recto: ahí no hay curva
        if bend <= 0:
            raise Wrong(f"el recorrido dobla en el punto {i + 1} y no tiene radio de doblado.", f"Pon `bend` con un radio mayor que {_mm(reach)} mm, o quita ese punto.")
        if bend <= reach + 1e-9:
            raise Wrong(f"el radio de doblado de {_mm(bend)} mm no deja sitio: {what} se aparta {_mm(reach)} mm del recorrido.",
                        f"Usa un radio de doblado mayor que {_mm(reach)} mm.")
        back[i], arc[i] = bend / math.tan(half), half
    for i in range(count if closed else count - 1):
        need = back.get(i, 0.0) + back.get((i + 1) % count, 0.0)
        long = float(np.linalg.norm(spots[(i + 1) % count] - spots[i]))
        if need > long + 1e-9:
            raise Wrong(f"el radio de doblado de {_mm(bend)} mm no cabe en el tramo {i + 1}: mide {_mm(long)} mm y sus dos curvas necesitan {_mm(need)} mm.",
                        "Baja `bend` o separa los puntos del recorrido.")
    edges: list[Edge] = []
    for i in range(count if closed else count - 1):
        j = (i + 1) % count
        if i in arc:
            near, far = spots[i] + before[i] * back[i], spots[i] + after[i] * back[i]
            middle = spots[i] + solid._u(before[i] + after[i]) * (bend / math.sin(arc[i]) - bend)
            edges.append(Edge.make_three_point_arc(Vector(*near), Vector(*middle), Vector(*far)))
        head = spots[i] + after[i] * back[i] if i in back else spots[i]
        tail = spots[j] + before[j] * back[j] if j in back else spots[j]
        if float(np.linalg.norm(tail - head)) > 1e-7:
            edges.append(Edge.make_line(Vector(*head), Vector(*tail)))
    return edges, closed


def _clear(edges: list[Edge], closed: bool, reach: float, what: str) -> None:
    """El eje no puede cruzarse ni pasar a menos de su propia anchura de sí mismo."""
    wide, lengths = 2 * reach, [float(e.length) for e in edges]
    along = np.concatenate(([0.0], np.cumsum(lengths)))  # Lo recorrido hasta el principio de cada tramo
    boxes = [np.array([[*e.bounding_box().min], [*e.bounding_box().max]]) for e in edges]
    for i in range(len(edges)):
        for k in range(i + 2, len(edges)):
            if closed and i == 0 and k == len(edges) - 1:
                continue
            # Lo recorrido de un tramo al otro: si es poco, los une una curva y tocarse es lo normal.
            round_trip = along[k] - along[i + 1]
            if closed:
                round_trip = min(round_trip, along[-1] - round_trip - lengths[i] - lengths[k])
            if round_trip < math.pi * reach:
                continue
            apart = np.maximum(0.0, np.maximum(boxes[i][0] - boxes[k][1], boxes[k][0] - boxes[i][1]))
            if float(np.linalg.norm(apart)) > wide:
                continue
            gap = float(edges[i].distance_to(edges[k]))
            if gap < 1e-6:
                raise Wrong(f"el recorrido se cruza consigo mismo: el tramo {i + 1} toca al {k + 1}.", "Separa esos dos tramos del recorrido.")
            if gap < wide - 1e-6:
                raise Wrong(f"el recorrido pasa a {_mm(gap)} mm de sí mismo (tramos {i + 1} y {k + 1}) y {what} mide {_mm(wide)} mm de ancho: se tocaría.",
                            "Separa esos tramos o adelgaza la sección.")


def _across(edge: Edge) -> np.ndarray:
    """La x del contorno de frente al primer tramo: a la derecha de quien lo recorre, como en una cara."""
    w = solid._u(np.array(tuple(edge.tangent_at(0))))
    x = np.array([1.0, 0.0, 0.0]) if abs(w[2]) > 0.999 else solid._u(np.cross((0.0, 0.0, 1.0), w))
    return solid._u(x - w * float(x @ w))


def _follow(section: Face, edges: list[Edge], offset: float = 0.0, turned: float = 0.0) -> Shape:
    """Barre la sección a lo largo del eje y comprueba que el volumen sea sección × largo. Si el centro de la sección va a `offset`
    del eje, en las curvas (`turned` radianes en total) recorre algo más o algo menos.
    Ojo: un sólido que se atraviesa a sí mismo también cumple esa cuenta. De eso se encargan `_clear` y las reglas de `coil`."""
    try:
        out = Solid.sweep(section, Wire(edges))
    except Exception as exc:
        raise Wrong("ese recorrido no da un sólido sano.", "Revisa los puntos del recorrido y el radio de doblado.") from exc
    if not solid._ok(out):
        raise Wrong("ese recorrido no da un sólido sano.", "Revisa los puntos del recorrido y el radio de doblado.")
    want = float(section.area) * float(Wire(edges).length)
    if abs(volume(out) - want) > 1e-3 * want + float(section.area) * offset * turned * 1.001:
        raise Wrong(*CROSSED)
    return out


def _ring(size: float, edges: list[Edge]) -> Shape:
    """Sección redonda de diámetro `size`, de frente al principio del eje, barrida por él."""
    plane = Plane(origin=tuple(edges[0].position_at(0)), z_dir=tuple(edges[0].tangent_at(0)))
    return _follow(Face(Wire(Edge.make_circle(size / 2, plane))), edges)


def _names(edges: list[Edge], closed: bool, bore: tuple[float, float] | None = None) -> Callable[[Any], tuple[str, ...]]:
    """Nombra cada cara: `start`, `end`, `sides` y `side[i]` por tramos; con hueco, `bore` en vez de `sides`."""
    at = np.array(tuple(edges[0].position_at(0))), np.array(tuple(edges[-1].position_at(1)))
    way = solid._u(np.array(tuple(edges[0].tangent_at(0)))), solid._u(np.array(tuple(edges[-1].tangent_at(1))))

    def names(face: Any) -> tuple[str, ...]:
        spot = np.array(tuple(_inner_point(face)))
        if not closed and face.geom_type.name == "PLANE":
            normal = solid._u(np.array(tuple(face.normal_at(Vector(*spot)))))
            # Las dos bocas pueden estar en el mismo plano, como en una U: manda la que tiene su centro más cerca.
            name, (p, t) = min(zip(("start", "end"), zip(at, way, strict=True), strict=True), key=lambda x: float(np.linalg.norm(spot - x[1][0])))
            if abs(float(normal @ t)) > 1 - 1e-6 and abs(float((spot - p) @ t)) < 1e-5:
                return (name,)
        gaps = [float(e.distance_to(Vector(*spot))) for e in edges]
        i = int(np.argmin(gaps))
        if bore is not None and abs(gaps[i] - bore[0] / 2) < abs(gaps[i] - bore[1] / 2):
            return ("bore",)
        return ("sides", f"side[{i}]")

    return names


def _taper(edges: list[Edge], at: np.ndarray, radii: np.ndarray) -> Shape:
    """Sección redonda cuyo radio va de uno a otro por el eje, en proporción a lo recorrido. Cada tramo, por secciones: en un arco no hay cono exacto."""
    along, solids = 0.0, []
    for e in edges:
        long = float(e.length)
        stops = sorted({0.0, long, *(float(s - along) for s in at if 1e-6 < s - along < long - 1e-6)})
        for low, high in zip(stops[:-1], stops[1:], strict=True):
            r1, r2 = (float(np.interp(along + x, at, radii)) for x in (low, high))
            curved = e.geom_type.name == "CIRCLE"
            count = max(3, math.ceil((high - low) / long * float(e.length) / (0.35 * max(r1, r2)))) if curved else 2
            wires = []
            for s in np.linspace(low, high, min(count, 24)):
                u = s / long
                plane = Plane(origin=tuple(e.position_at(u)), x_dir=tuple(_level(e, u)), z_dir=tuple(e.tangent_at(u)))
                wires.append(Wire(Edge.make_circle(float(np.interp(along + s, at, radii)), plane)))
            solids.append(Solid.make_loft(wires, ruled=not curved))
        along += long
    out = solids[0]
    for x in solids[1:]:
        out = solid.fuse(out, x)
    return out


def _level(e: Edge, u: float) -> np.ndarray:
    """El origen de cada circunferencia, perpendicular al plano de la curva: así las secciones no se retuercen."""
    if e.geom_type.name == "CIRCLE":
        return solid._u(np.cross(tuple(e.tangent_at(0)), tuple(e.tangent_at(1))))
    return _across(e)


def _tapered(a: Any, k: int) -> Drawn:
    points = _turn(a.path, k)
    count = len(points)

    def each(values: Any, what: str) -> np.ndarray:
        if len(values) == 1:
            return np.full(count, values[0] / 2)
        if len(values) == 2:
            return np.array(values) / 2
        if len(values) != count:
            raise Wrong(f"«{what}» da {len(values)} diámetros y el recorrido tiene {count} puntos.", "Da uno, dos (principio y final) o uno por punto.")
        return np.array(values) / 2

    outer, inner = each(a.d, "d"), each(a.hole, "hole") if a.hole is not None else None
    big = float(outer.max())
    bend = 2 * big if a.bend is None else a.bend
    edges, closed = _spine(points, bend, big, "el tubo")
    if closed:
        raise Wrong("un tubo cerrado sobre sí mismo lleva un solo grosor.", "Deja abierto el recorrido, o usa un solo diámetro.")
    _clear(edges, closed, big, "el tubo")
    total = float(sum(e.length for e in edges))
    # A qué distancia del principio cae cada punto escrito: en una curva, en su mitad.
    stops, along = [0.0], 0.0
    for e in edges:
        if e.geom_type.name == "CIRCLE":
            stops.append(along + float(e.length) / 2)
        along += float(e.length)
    straight = [i for i in range(1, count - 1) if float(np.linalg.norm(np.cross(solid._u(np.subtract(points[i], points[i - 1])), solid._u(np.subtract(points[i + 1], points[i]))))) < 1e-6]
    if straight:
        stops, run, curve = [0.0], 0.0, [s for s in stops[1:]]
        for i in range(1, count - 1):
            if i in straight:
                before = stops[-1] + float(np.linalg.norm(np.subtract(points[i], points[i - 1])))
                run = min((float(e_at) for e_at in _arc_at(edges, points[i])), key=lambda s: abs(s - before))
                stops.append(run)
            else:
                stops.append(curve.pop(0))
    stops.append(total)

    def built(radii: np.ndarray, what: str) -> Shape:
        at = np.array([0.0, total]) if len(radii) == 2 else np.array(stops)
        try:
            out = _taper(edges, at, radii)
        except Exception as exc:
            raise Wrong(f"ese {what} no da un sólido sano.", "Suaviza el cambio de grosor o sube `bend`.") from exc
        s = np.unique(np.concatenate([np.linspace(0, total, 4001), at]))
        r = np.interp(s, at, radii)
        want = float(np.sum((r[1:] ** 2 + r[1:] * r[:-1] + r[:-1] ** 2) / 3 * np.diff(s)) * math.pi)
        if not solid._ok(out) or len(out.solids()) != 1 or abs(volume(out) - want) > 4e-3 * want:
            raise Wrong(f"ese {what} no da un sólido sano.", "Suaviza el cambio de grosor o sube `bend`.")
        return out

    out = built(outer, "tubo")
    if inner is None:
        return Drawn(out, names=_names(edges, closed))
    spots = np.linspace(0, total, 400)
    wide, bore = (np.interp(spots, [0.0, total] if len(r) == 2 else stops, r) for r in (outer, inner))
    if (bore >= wide - 1e-6).any():
        raise Wrong("el hueco no cabe en el tubo en algún punto del recorrido.", "El hueco tiene que ser menor que el diámetro exterior en todo el recorrido.")
    whole = solid.cut(out, built(inner, "hueco"))
    if not solid._ok(whole):
        raise Wrong("ese tubo hueco no da un sólido sano.", "Prueba con un hueco menor o un radio de doblado mayor.")
    plain = _names(edges, closed)

    def names(face: Any) -> tuple[str, ...]:
        said = plain(face)
        if said[0] != "sides":
            return said
        spot = _inner_point(face)
        gap, i = min((float(e.distance_to(spot)), i) for i, e in enumerate(edges))
        before = float(sum(e.length for e in edges[:i]))
        near = before + float(np.argmin([np.linalg.norm(np.subtract(tuple(edges[i].position_at(u)), tuple(spot))) for u in np.linspace(0, 1, 101)])) / 100 * float(edges[i].length)
        return ("bore",) if abs(gap - float(np.interp(near, spots, bore))) < abs(gap - float(np.interp(near, spots, wide))) else said

    return Drawn(whole, names=names)


def _arc_at(edges: list[Edge], point: Any) -> list[float]:
    """Lo recorrido hasta un punto que está sobre el eje."""
    out, along = [], 0.0
    for e in edges:
        long = float(e.length)
        if float(e.distance_to(Vector(*point))) < 1e-6:
            out.append(along + float(np.linalg.norm(np.subtract(tuple(e.position_at(0)), point))))
        along += long
    return out or [along]


@shape("tube", "Tubo o barra: sigue un recorrido, con las curvas redondeadas", [
    Field("path", "path", "Los puntos del recorrido", True, bare=True),
    Field("d", "widths", "Diámetro exterior: uno, dos (del principio al final) o uno por punto", True),
    Field("hole", "widths", "Diámetro del hueco, escrito como `d`. Sin él, macizo"),
    Field("bend", "length", "Radio de las curvas del recorrido. Sin él, el diámetro del tubo"),
], "asa = add tube [[0, 0, 0], [0, 0, 40], [40, 0, 40]] mm d 8 mm at [0, 0, 0]", TUBE)
def tube(a: Any, h: float, k: int) -> Drawn:
    if len(a.d) > 1 or a.hole is not None and len(a.hole) > 1:
        return _tapered(a, k)
    a.d, a.hole = a.d[0], a.hole and a.hole[0]
    if a.hole is not None and a.hole >= a.d:
        raise Wrong(f"el hueco de Ø{_mm(a.hole)} mm no cabe en un tubo de Ø{_mm(a.d)} mm.", "El hueco tiene que ser menor que el diámetro exterior.")
    bend = a.d if a.bend is None else a.bend
    edges, closed = _spine(_turn(a.path, k), bend, a.d / 2, "el tubo")
    _clear(edges, closed, a.d / 2, "el tubo")
    out = _ring(a.d, edges)
    if a.hole is None:
        return Drawn(out, names=_names(edges, closed))
    inner = _ring(a.hole, edges)
    whole = solid.cut(out, inner)
    if not solid._ok(whole):
        raise Wrong("ese tubo hueco no da un sólido sano.", "Prueba con un hueco menor o un radio de doblado mayor.")
    want = math.pi * ((a.d / 2) ** 2 - (a.hole / 2) ** 2) * float(Wire(edges).length)
    if abs(volume(whole) - want) > 1e-3 * want:
        raise Wrong(*CROSSED)
    return Drawn(whole, names=_names(edges, closed, (a.hole, a.d)))


@shape("sweep", "Barrido: un contorno, o un dibujo plano, que sigue un recorrido, como el de un tubo", [
    Field("points", "contour", "El contorno, como en profile, o un dibujo plano", True, bare=True),
    Field("path", "path", "Los puntos del recorrido", True),
    Field("bend", "length", "Radio de las curvas del recorrido. Sin él, el doble del punto más alejado del contorno"),
], "barra = add sweep [[-4, -2], [4, -2], [4, 2], [-4, 2]] mm path [[0, 0, 0], [0, 0, 30], [30, 0, 30]] mm bend 12 mm at [0, 0, 0]", ENDS)
def sweep(a: Any, h: float, k: int) -> Drawn:
    if isinstance(a.points, Drawing):
        return _flat_sweep(a.points, a.path, a.bend, k)
    reach = max(math.hypot(p[0], p[1]) for p in a.points)
    bend = 2 * reach if a.bend is None else a.bend
    edges, closed = _spine(_turn(a.path, k), bend, reach, "el contorno")
    _clear(edges, closed, reach, "el contorno")
    flat = Plane(origin=tuple(edges[0].position_at(0)), x_dir=tuple(_across(edges[0])), z_dir=tuple(edges[0].tangent_at(0)))
    section = old.outline(list(a.points)).moved(flat.location)
    offset = float(np.linalg.norm(np.array(tuple(section.center())) - np.array(tuple(edges[0].position_at(0)))))
    turned = sum(float(e.length) / bend for e in edges if e.geom_type.name == "CIRCLE")
    return Drawn(_follow(section, edges, offset, turned), names=_names(edges, closed))


def _flat_sweep(drawing: Drawing, path: Any, bend: Any, k: int) -> Drawn:
    """Un dibujo plano barrido por el recorrido. Si tiene varios trozos, cada uno da su sólido."""
    boxes = [f.bounding_box() for f in drawing.faces]
    reach = max(math.hypot(x, y) for b in boxes for x in (b.min.X, b.max.X) for y in (b.min.Y, b.max.Y))
    if reach <= 1e-9:
        raise Wrong("ese dibujo no tiene tamaño para barrerlo.")
    bend = 2 * reach if bend is None else bend
    edges, closed = _spine(_turn(path, k), bend, reach, "el contorno")
    _clear(edges, closed, reach, "el contorno")
    wire = Wire(edges)
    flat = Plane(origin=tuple(edges[0].position_at(0)), x_dir=tuple(_across(edges[0])), z_dir=tuple(edges[0].tangent_at(0)))
    sections = [f.moved(flat.location) for f in drawing.faces]
    start = np.array(tuple(edges[0].position_at(0)))
    offset = max(float(np.linalg.norm(np.array(tuple(f.center())) - start)) for f in sections)
    turned = sum(float(e.length) / bend for e in edges if e.geom_type.name == "CIRCLE")
    pieces = []
    for section in sections:
        try:
            out = Solid.sweep(section, wire)
        except Exception as exc:
            raise Wrong("ese recorrido no da un sólido sano.", "Revisa los puntos del recorrido y el radio de doblado.") from exc
        if not solid._ok(out):
            raise Wrong("ese recorrido no da un sólido sano.", "Revisa los puntos del recorrido y el radio de doblado.")
        pieces.append(out)
    whole = pieces[0] if len(pieces) == 1 else Compound(children=pieces)
    area = sum(float(f.area) for f in sections)
    want = area * float(wire.length)
    if abs(volume(whole) - want) > 1e-3 * want + area * offset * turned * 1.001:
        raise Wrong(*CROSSED)
    return Drawn(whole, names=_names(edges, closed))


@shape("coil", "Muelle: hélice de sección redonda", [
    Field("d", "size", "Diámetro exterior de la hélice", True, bare=True),
    Field("pitch", "size", "Paso, lo que sube cada vuelta", True),
    Field("turns", "number", "Cuántas vueltas da", True),
    Field("wire", "size", "Diámetro del hilo", True),
], "muelle = add coil 20 mm pitch 4 mm turns 6.5 wire 2 mm at [0, 0, 0]", ENDS)
def coil(a: Any, h: float, k: int) -> Drawn:
    if not 0 < a.turns <= MAX_TURNS:
        raise Wrong(f"`turns` tiene que ser mayor que 0 y no pasar de {MAX_TURNS:g} vueltas, y vale {a.turns:g}.")
    if a.d <= 2 * a.wire:
        raise Wrong(f"el hilo de Ø{_mm(a.wire)} mm no cabe en una hélice de Ø{_mm(a.d)} mm: se atravesaría en el centro.", f"El diámetro exterior tiene que pasar de {_mm(2 * a.wire)} mm, dos veces el hilo.")
    around = math.pi * (a.d - a.wire)
    apart = a.pitch * around / math.hypot(around, a.pitch)  # Entre espiras, medido de través al hilo: con mucha inclinación es bastante menos que el paso
    if apart <= a.wire:
        raise Wrong(f"las espiras se tocan: con hilo de Ø{_mm(a.wire)} mm el paso de {_mm(a.pitch)} mm deja {_mm(apart)} mm de un centro a otro.", "Sube `pitch` o adelgaza el hilo.")
    helix = Edge.make_helix(a.pitch, a.turns * a.pitch, (a.d - a.wire) / 2, normal=(0, 0, k))
    plane = Plane(origin=tuple(helix.position_at(0)), z_dir=tuple(helix.tangent_at(0)))
    section = Face(Wire(Edge.make_circle(a.wire / 2, plane)))
    return Drawn(_follow(section, [helix]), names=_names([helix], False))
