"""Sumar, restar, taladrar y copiar."""

from __future__ import annotations

import math
from typing import Any

import numpy as np
from build123d import Plane, Shape, Solid, Vector
from nanocct.gp import gp_Ax1, gp_Dir, gp_Pnt, gp_Trsf, gp_Vec

from ...retouch import build as old
from ...retouch import solid
from ...retouch.build import SCREWS
from .. import bind as b
from ..body import Body, moved, named, renamed, sound
from ..engine import MAX_COPIES, Drawn, Engine
from ..evaluate import Wrong
from ..registry import PLACE, SHAPES, Entry, Field, op
from .shapes import through

TIMES = " ({} veces)"


def _mm(v: float) -> str:
    return f"{v:.6g}".replace(".", ",")


def _solid(e: Engine, step: str, a: Any, shape: Entry, mode: str) -> str:
    if mode == "add" and e.body.sheet is not None:
        t = e.body.sheet.thickness
        raise Wrong(f"esta pieza es una chapa de {t:g} mm y no se le suman formas de otro grosor.", "Haz las pestañas con «bend»; los agujeros y recortes van con «hole» o «cut».")
    where, on_face = e.seat(a)
    inward = mode == "cut" and on_face
    high = a.size[2] if shape.name == "box" else getattr(a, "h", None)
    has_h = shape.name == "box" or shape.get("h") is not None
    if has_h and high is None and mode == "add":
        raise Wrong("falta `h`, el alto.", f"Ejemplo: {shape.example}")
    bodies, made = [], {}
    for n, m in enumerate(where):
        k, m = (-1 if inward else 1), m.copy()
        m[:3, 3] += m[:3, 2] * k * a.lift
        long = high if high is not None else e.reach(m[:3, 3])
        try:
            drawn: Drawn = made.get(long) or (through(shape, a, long) if has_h and high is None and not inward else shape.run(a, long, k))
            made[long] = drawn  # Las copias son la misma forma en otro sitio
        except Wrong:
            raise
        except old.A3DError:
            raise
        except Exception as exc:
            raise Wrong("esa forma no da un sólido sano.", "Revisa las medidas y el orden de los puntos.") from exc
        if e.beside is not None and mode == "add" and not a.lift:  # Una base plana sobre una curva se hunde lo justo para que no quede en el aire
            rail, spots, face = e.beside
            box = drawn.shape.bounding_box()
            half = abs(math.cos(math.radians(a.turn))) * max(abs(box.min.X), abs(box.max.X)) + abs(math.sin(math.radians(a.turn))) * max(abs(box.min.Y), abs(box.max.Y))
            m[:3, 3] -= m[:3, 2] * rail.drop(m, spots[n], half, face)
        if a.center and high is not None:
            m[:3, 3] -= m[:3, 2] * k * high / 2
        if not sound(drawn.shape):
            raise Wrong("esa forma no da un sólido sano.", "Revisa las medidas y el orden de los puntos.")
        bodies.append(e.named(step, drawn, k * long if has_h else 0.0, m))
        if drawn.route is not None:
            e.route, e.rail = drawn.route, drawn.rail.moved(m) if e.rail is None else e.rail
    e.notes += [f"«{step}»: {x}" for x in drawn.notes]
    tool = e.merge(e.many(step, bodies))
    change = e.apply(step, mode, tool)
    if mode == "cut" and high is not None and not e.body.mesh and -change < 0.25 * tool.volume:  # Que un corte asome por fuera es normal; que casi no toque, un error
        e.notes.append(f"«{step}»: solo el {math.floor(-100 * change / tool.volume)} % de lo que se quita cae dentro de la pieza.")
    return f"{ {'add': 'Suma', 'cut': 'Quita', 'keep': 'Deja solo'}[mode]}: {NAMES.get(shape.name, shape.name)}{f" {drawn.said}" if drawn.said else ""}" + (TIMES.format(len(bodies)) if len(bodies) > 1 else "")


MORE = [*PLACE, Field("center", "flag", "La mitad a cada lado de su base")]


# Cómo se le cuenta cada forma a la persona. Una que no esté sale con el nombre del lenguaje.
NAMES = {"box": "caja", "cylinder": "cilindro", "cone": "cono", "sphere": "esfera", "prism": "prisma", "slot": "ranura", "profile": "contorno", "revolve": "torneado", "loft": "transición", "ovals": "forma por óvalos", "text": "texto", "tube": "tubo", "sweep": "barrido", "coil": "muelle", "strand": "pieza alargada", "gear": "engranaje", "heightmap": "mapa de alturas", "thicken": "superficie con grosor", "screw": "tornillo", "nut": "tuerca", "washer": "arandela", "insert": "inserto"}


@op("add", "Suma una forma. La primera línea de una pieza es un add", MORE, "pie = add box [40, 60, 5] mm at [0, 0, 0]")
def add(e: Engine, step: str, a: Any, shape: Entry) -> str:
    return _solid(e, step, a, shape, "add")


@op("cut", "Quita una forma. Sobre una cara entra; sin `h` atraviesa todo", MORE, "pie = add box [40, 60, 5] mm at [0, 0, 0]\nhueco = cut box [20, 30, 2] mm on pie.top")
def cut(e: Engine, step: str, a: Any, shape: Entry) -> str:
    return _solid(e, step, a, shape, "cut")


@op("keep", "Deja solo lo que cae dentro de la forma", MORE, "pie = add box [40, 60, 5] mm at [0, 0, 0]\nredondo = keep cylinder d 44 mm h 20 mm at [0, 0, 0]")
def keep(e: Engine, step: str, a: Any, shape: Entry) -> str:
    return _solid(e, step, a, shape, "keep")


def _skin(shape: Any, at: np.ndarray, into: np.ndarray, center: float, radius: float) -> tuple[float, float]:
    """Hasta dónde entrar en una piel curva para que la boca entera quede dentro: el punto más hondo de su borde, y cuánto material asoma por encima."""
    side = np.cross(into, np.eye(3)[int(np.abs(into).argmin())])
    side /= np.linalg.norm(side)
    other, deep, high = np.cross(into, side), center, center
    for w in np.linspace(0, 2 * math.pi, 16, endpoint=False):
        rim = [t for t in shape.crossings(at + radius * (math.cos(w) * side + math.sin(w) * other), into) if t > 0]
        if rim and min(rim) - center < 2 * radius:  # Si no, ese lado cae fuera de la pieza
            deep, high = max(deep, min(rim)), min(high, min(rim))
    return deep, deep - high


@op("hole", "Agujero. M4 = de paso, el tornillo entra holgado; M4 tap = para roscarle el tornillo; o un diámetro. Sin `depth` atraviesa la primera pared", [
    Field("d", "bore", "M4 (paso holgado) o un diámetro", True, bare=True), *PLACE[:3], Field("depth", "size", "Hondura"), Field("all", "flag", "Atraviesa todas las paredes, no solo la primera"),
    Field("tap", "flag", "Diámetro para roscar"), Field("insert", "flag", "Para inserto térmico"), Field("nut", "flag", "Con hueco para la tuerca en la entrada"),
    Field("counterbore", "flag", "Con alojamiento para cabeza Allen"), Field("countersink", "flag", "Avellanado a 90°")],
    "pie = add box [40, 60, 5] mm at [0, 0, 0]\ntornillos = hole M4 on pie.top at row([-12 mm, 0], [12 mm, 0], 2)", {"side": "la pared", "end": "el fondo, si no atraviesa", "seat": "el alojamiento de la cabeza o la tuerca"})
def hole(e: Engine, step: str, a: Any) -> str:
    e.need("hole")
    a.turn = 0.0
    where, on_face = e.seat(a)
    if not on_face and a.dir is None:
        raise Wrong("falta `on` (la cara donde entra) o `dir` (hacia dónde entra).")
    kinds = [k for k in ("tap", "insert", "nut", "counterbore", "countersink") if getattr(a, k)]
    if len(kinds) > 1:
        raise Wrong(f"no pueden ir juntos: {', '.join(kinds)}.")
    how = kinds[0] if kinds else ""
    if how and not isinstance(a.d, str):
        raise Wrong(f"«{how}» necesita una rosca, como M4.")
    size, depth, seat, what = (a.d if not isinstance(a.d, str) else SCREWS[a.d][0]), a.depth, None, ""
    if isinstance(a.d, str):
        if how == "tap":
            size = old.TAP[a.d]
        elif how == "insert":
            if a.d not in old.INSERT:
                raise Wrong(f"no hay medida de inserto para {a.d}.", f"Hay de {', '.join(old.INSERT)}.")
            size, deep = old.INSERT[a.d]
            depth = depth or deep + 1
            e.notes.append(f"Medida habitual de un inserto térmico {a.d} (Ø{_mm(size)}): comprueba la ficha del tuyo.")
        elif how == "counterbore":
            seat = ("counterbore", SCREWS[a.d][1], SCREWS[a.d][2])
        elif how == "countersink":
            seat = ("countersink", round(2.24 * float(a.d[1:]) + size - float(a.d[1:]), 2), 90.0)
        what = f"{ {'tap': 'para roscar', 'insert': 'para inserto', 'nut': 'con tuerca'}.get(how, 'para')} {a.d}"
    if isinstance(a.d, str) and not how and depth:
        e.notes.append(f"«{step}» es un agujero de paso para {a.d} (Ø{_mm(size)}) y no atraviesa. Si el tornillo rosca ahí, ponle tap, o insert en plástico; si lo hace en una tuerca, así está bien.")
    bodies = []
    for m in where:
        at, into = m[:3, 3], -m[:3, 2] if on_face else m[:3, 2]
        above = 0.0
        marks = e.body.shape.crossings(at, into) if e.body.mesh else solid.crossings(e.body.shape, at, into)
        if a.all and marks:
            marks = [*[t for t in marks if t < -1e-2], max(marks)]
        if not on_face and not a.all and marks and min(marks) > 1e-2:  # Empieza fuera de la pieza: el taladro entra donde la encuentra
            first, above = _skin(e.body.shape, at, into, min(marks), (seat[1] if seat else size) / 2) if e.body.mesh else (min(marks), 0.0)
            m = m.copy()
            m[:3, 3] = at = at + into * first
            marks = [t - first for t in marks]
            if e.body.mesh:
                entry = np.linalg.inv(e.local)[:3] @ [*at, 1]
                e.notes.append(f"«{step}» entra en la piel en [{', '.join(f'{round(float(x), 2) + 0.0:g}' for x in entry)}] mm.")
        try:
            inside = e.body.shape.inside if e.body.mesh else lambda p: solid.inside(e.body.shape, p)
            tools, _, out = solid.drill(marks, inside(at + into * 1e-2), at, into, size, depth, seat)
        except old.A3DError as exc:
            if exc.code == "not_on_surface":
                raise Wrong(f"en {[round(float(x), 2) + 0.0 for x in np.linalg.inv(e.local)[:3] @ [*at, 1]]} no hay material que taladrar.", "`at` con `on` se cuenta desde el centro de esa cara, no desde el origen.") from None
            raise

        def label(f: Any, axis: Any = into, through_: bool = out) -> list[str]:
            if f.geom_type.name != "PLANE":
                return ["side"]
            return ["end"] if not through_ and float(np.array(tuple(f.normal_at())) @ axis) > 0.9 else ["mouth"]

        parts = [named(tools[0], step, label), *(named(t, step, "seat") for t in tools[1:])]
        if above:  # Lo que la piel sube por un lado de la boca
            lid = Solid.make_cylinder((seat[1] if seat else size) / 2, above + 0.5, Plane(origin=tuple(at), z_dir=tuple(-into)))
            parts.append(named(lid, step, "seat" if seat else "side"))
        if how == "nut":
            across, thick = old.NUT[a.d]
            pocket = Solid.extrude(old.outline(old._polygon(6, across + 0.3)), Vector(0, 0, thick + 0.3))
            q = m.copy()
            q[:3, 2], q[:3, 1] = into, np.cross(into, m[:3, 0])
            parts.append(named(old._place(pocket, q), step, "seat"))
        bodies.append(e.merge(parts))
    e.apply(step, "cut", e.merge(e.many(step, bodies)))
    return f"Agujero {what or 'Ø' + _mm(size)}" + (f", {_mm(depth)} de hondo" if depth else "") + (TIMES.format(len(bodies)) if len(bodies) > 1 else "")


# --- Copias -----------------------------------------------------------------------------------------


def _copies(e: Engine, step: str, which: tuple[str, ...] | None, moves: list[Any], verb: str) -> str:
    """Repite lo que hicieron esos pasos. La copia 1 es la primera nueva; el original no se vuelve a hacer."""
    if which is None:
        if e.body.mesh:
            raise Wrong("una pieza esculpida no se copia entera.", "Para la simetría usa `mirror x` al esculpir.")
        whole = renamed(Body(e.body.shape, e.body.roots), lambda n: (f"{step}|" + n.split("|", 1)[1],))
        sets = [("add", whole)]
    else:
        sets = []
        for w in which:
            mine = [t for k, ts in e.tools.items() if k == w or k.startswith(w + ".") for t in ts]
            if not mine:
                raise Wrong(f"«{w}» no se puede copiar: solo valen add, cut, hole, sus copias y componentes.", "Copia primero y redondea después, todo de una vez.")
            sets += [(t.mode, renamed(t.body, lambda n: (f"{step}|" + n.split("|", 1)[1],))) for t in mine]
    if len(moves) * len(sets) > MAX_COPIES:
        raise Wrong(f"son {len(moves) * len(sets)} copias: el máximo es {MAX_COPIES}.")
    for mode, body in sets:
        if mode == "keep":
            raise Wrong("un keep no se puede copiar.")
        copies = [renamed(moved(body, t), lambda n, k=k: (n, n.replace("|", f"|[{k}].", 1)) if "|[" not in n else (n,)) for k, t in enumerate(moves, 1)]
        e.apply(step, mode, e.merge(copies))
    return f"{verb} {', '.join(which) if which else 'toda la pieza'} ({len(moves)} {'copia' if len(moves) == 1 else 'copias'})"


WHICH = Field("steps", "steps", "Qué pasos se copian, unidos con +", True, bare=True)
NAMED = {"[1].top": "las caras de cada copia, con su número desde 1", "top": "la misma cara en todas las copias"}


@op("repeat", "Copia pasos en línea. `count` incluye el original", [WHICH, Field("by", "vector", "Separación entre una y la siguiente", True), Field("count", "count", "Cuántos en total", True)],
    "pie = add box [60, 30, 5] mm at [0, 0, 0]\nranura = cut box [4, 20, 2] mm on pie.top at [-24, 0] mm\nmas = repeat ranura by [8, 0, 0] mm count 7", NAMED)
def repeat(e: Engine, step: str, a: Any) -> str:
    if a.count < 2:
        return "Una sola: no hay nada que copiar"
    v, moves = e.local[:3, :3] @ np.array(a.by), []
    for k in range(1, a.count):
        t = gp_Trsf()
        t.SetTranslation(gp_Vec(*map(float, v * k)))
        moves.append(t)
    return _copies(e, step, a.steps, moves, "Repite")


@op("spin", "Copia pasos alrededor de un eje. `count` incluye el original", [WHICH, Field("count", "count", "Cuántos en total", True), Field("about", "direction", "Dirección del eje", default=(0, 0, 1)),
    Field("at", "point", "Un punto del eje", default=(0.0, 0.0, 0.0)), Field("angle", "angle", "Ángulo que ocupan todas", default=360.0)],
    "disco = add cylinder d 60 mm h 5 mm at [0, 0, 0]\ntaladro = hole 5 mm on disco.top at [22, 0] mm\nmas = spin taladro count 6", NAMED)
def spin(e: Engine, step: str, a: Any) -> str:
    if a.count < 2:
        return "Una sola: no hay nada que copiar"
    axis = gp_Ax1(gp_Pnt(*map(float, e.p(a.at))), gp_Dir(*map(float, e.d(a.about))))
    each, moves = a.angle / (a.count if abs(abs(a.angle) - 360) < 1e-9 else a.count - 1), []
    for k in range(1, a.count):
        t = gp_Trsf()
        t.SetRotation(axis, math.radians(each * k))
        moves.append(t)
    return _copies(e, step, a.steps, moves, "Gira")


@op("mirror", "Copia pasos, o toda la pieza con `all`, al otro lado de un plano", [WHICH, Field("across", "plane", "xy, xz o yz", True), Field("shift", "length", "Mueve el plano en su dirección", default=0.0)],
    "pie = add box [60, 30, 5] mm at [0, 0, 0]\noreja = add cylinder d 10 mm h 12 mm on pie.top at [20, 0] mm\notra = mirror oreja across yz", NAMED)
def mirror(e: Engine, step: str, a: Any) -> str:
    n = np.array(b.PLANES[a.across.name], float)
    return _copies(e, step, a.steps, [old._mirror(e.p(n * a.shift), e.d(n))], "Refleja")


__all__ = ["SHAPES", "Shape"]
