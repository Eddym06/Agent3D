"""Reparte los términos de un paso entre los campos que la operación declaró, y convierte cada valor a lo que su `kind` pide.

Aquí se añade un tipo de campo nuevo: una entrada en `registry.KINDS` y una función en `CONVERT`.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, replace
from types import SimpleNamespace
from typing import Any

from . import syntax as s
from .constraints import parse_relations
from .drawing import Drawing
from .evaluate import Every, Scope, Wrong, close, value
from .registry import Field
from .units import ANGLE, LENGTH, NONE, UNITS, Q, kind

SCREWS = ("M2", "M2.5", "M3", "M4", "M5", "M6", "M8", "M10", "M12")
WAYS = {"x": (1, 0, 0), "y": (0, 1, 0), "z": (0, 0, 1), "-x": (-1, 0, 0), "-y": (0, -1, 0), "-z": (0, 0, -1)}
PLANES = {"xy": (0, 0, 1), "xz": (0, -1, 0), "yz": (1, 0, 0)}
BIG = 5000.0
MAX_SPOTS = 400


@dataclass(frozen=True)
class Faces:
    """Caras por su nombre: (paso completo, nombre de cara o None = todas las suyas)."""

    of: tuple[tuple[str, str | None], ...]
    text: str


@dataclass(frozen=True)
class Edges:
    """Parejas de caras; se juntan las aristas de todas. (None, None) = todas las de la pieza; (a, None) = todas las de a."""

    of: tuple[tuple[Faces | None, Faces | None], ...]
    text: str


@dataclass(frozen=True)
class PlaneRef:
    name: str


@dataclass(frozen=True)
class Ask:
    """Un sitio de un recorrido que se nombra: una cara, un agujero o un paso. El motor lo busca. `at`: en qué punto de esa cara, desde su centro."""

    node: Any
    text: str
    at: tuple[float, float] | None = None


@dataclass(frozen=True)
class Round:
    """Un cilindro que un recorrido rodea: por su cara, o por su centro y su radio."""

    node: Any
    at: tuple[float, ...] | None
    radius: float | None
    back: bool
    text: str


@dataclass(frozen=True)
class Beside:
    """El recorrido de otra pieza larga, por encima de una de sus caras: una franja o un filo."""

    node: Any
    shift: float  # hacia un lado
    back: bool  # el canto contrario
    text: str


# --- Referencias ------------------------------------------------------------------------------------


def step_of(node: Any, scope: Scope) -> tuple[str, str | None]:
    """`pie`, `pie.top`, `pie.side[2]`, `patas[1].top`, `caja.tapa.top` (un paso de dentro de un componente)."""
    text, trail = s.show(node), []
    while isinstance(node, (s.Attr, s.Index)):
        if isinstance(node, s.Attr):
            trail.append(node.name)
        else:
            i = value(node.at, scope)
            if not isinstance(i, Q) or i.d != NONE or i.v != int(i.v) or i.v < 0:
                raise Wrong(f"en «{text}» el índice tiene que ser un número entero.")
            trail.append(f"[{int(i.v)}]")
        node = node.of
    if not isinstance(node, s.Name):
        raise Wrong(f"«{text}» no es una cara ni un paso.", "Se escriben nombre.cara, como pie.top.")
    if node.id not in scope.steps:
        if node.id in scope.skipped:
            raise Wrong(f"«{node.id}» no se ha hecho: su condición «when» no se cumple.", "Pon la misma condición a los pasos que dependen de él.")
        if node.id in scope.drawings:
            raise Wrong(f"«{node.id}» es un dibujo plano, no una cara.", "Sus tramos son caras de la pieza al levantarlo: paso.<dibujo>.side[0].")
        raise Wrong(f"no hay ningún paso anterior llamado «{node.id}».{close(node.id, scope.steps)}")
    trail.reverse()
    full = scope.steps[node.id]
    while trail and f"{full}.{trail[0]}" in scope.steps.values():
        full = f"{full}.{trail.pop(0)}"
    label = "".join(t if t.startswith("[") or not k else f".{t}" for k, t in enumerate(trail)) or None
    return full, label


def faces(node: Any, scope: Scope) -> Faces:
    if isinstance(node, s.List) and node.items:  # [a.top, b.top] vale igual que a.top + b.top
        return Faces(tuple(x for n in node.items for x in faces(n, scope).of), s.show(node))
    if isinstance(node, s.Bin) and node.op == "+":
        a, b = faces(node.a, scope), faces(node.b, scope)
        return Faces(a.of + b.of, s.show(node))
    return Faces((step_of(node, scope),), s.show(node))


def edges(node: Any, scope: Scope) -> Edges:
    if isinstance(node, s.Name) and node.id == "all":
        return Edges(((None, None),), "all")
    if isinstance(node, s.List) and node.items:
        return Edges(tuple(x for n in node.items for x in edges(n, scope).of), s.show(node))
    if isinstance(node, s.Bin) and node.op == "+":
        return Edges(edges(node.a, scope).of + edges(node.b, scope).of, s.show(node))
    if isinstance(node, s.Bin) and node.op == "&":
        return Edges(((faces(node.a, scope), faces(node.b, scope)),), s.show(node))
    return Edges(((faces(node, scope), None),), s.show(node))


def steps(node: Any, scope: Scope) -> tuple[str, ...] | None:
    if isinstance(node, s.Name) and node.id == "all":
        return None
    if isinstance(node, s.Bin) and node.op == "+":
        return (steps(node.a, scope) or ()) + (steps(node.b, scope) or ())
    full, label = step_of(node, scope)
    if label:
        raise Wrong(f"aquí va un paso entero, no «{s.show(node)}».")
    return (full,)


def first_name(node: Any) -> str | None:
    while isinstance(node, (s.Attr, s.Index)):
        node = node.of
    return node.id if isinstance(node, s.Name) else None


def route(node: Any, scope: Scope) -> tuple[Any, ...]:
    """Por dónde pasa una pieza alargada: puntos, `Ask` y `Round`."""
    if not isinstance(node, s.List):
        return path(value(node, scope))
    out: list[Any] = []
    if any(isinstance(t, s.Call) and t.name == "along" for t in node.items):
        if len(node.items) > 1:
            raise Wrong("along es el recorrido entero: no lleva nada más.", "Escribe solo through [along(correa.banda.over)].")
        return (_beside(node.items[0], scope),)
    for t in node.items:
        if isinstance(t, s.Call) and t.name == "around":
            out.append(_round(t, scope, node.unit))
        elif isinstance(t, s.Call) and t.name == "spot":
            out.append(_spot(t, scope, node.unit))
        elif isinstance(t, (s.Attr, s.Index)) and not (isinstance(t, s.Index) and first_name(t) in scope.values) or isinstance(t, s.Name) and t.id not in scope.values:
            out.append(Ask(t, s.show(t)))
        else:
            x = value(in_mm(replace(t, unit=node.unit) if isinstance(t, s.List) and t.unit is None and node.unit else t), scope)
            out += [point(p) for p in x] if isinstance(x, list) and x and isinstance(x[0], list) else [point(x)]
    if not 2 <= len(out) <= 100:
        raise Wrong("un recorrido lleva de 2 a 100 puntos.", "Ejemplo: through [[0, 0, 0], [40, 0, 25], [80, 0, 0]] mm")
    return tuple(out)


def _round(call: s.Call, scope: Scope, unit: str | None) -> Round:
    args, text = list(call.args), s.show(call.args[0]) if call.args else ""
    back = bool(args) and isinstance(args[-1], s.Name) and args[-1].id == "back"
    args = args[:-1] if back else args
    how = "Escribe around(polea.rueda.side), around([x, y, z] mm, 10 mm), o con «, back» para pasar por fuera, como un tensor."
    if len(args) == 1 and isinstance(args[0], (s.Attr, s.Index, s.Name)):
        return Round(args[0], None, None, back, text)
    if len(args) == 2:
        at = replace(args[0], unit=unit) if isinstance(args[0], s.List) and args[0].unit is None and unit else args[0]
        return Round(None, point(value(in_mm(at), scope)), size(value(args[1], scope)), back, text)
    raise Wrong("around lleva la cara redonda de una polea, o un centro y un radio.", how)


def _spot(call: s.Call, scope: Scope, unit: str | None) -> Ask:
    args, how = call.args, "Ejemplo: spot(caja.tapa.top, [15, 10] mm), con las dos medidas desde el centro de la cara, como en `at`."
    if len(args) != 2 or not isinstance(args[0], (s.Attr, s.Index, s.Name)):
        raise Wrong("spot lleva una cara plana y en qué punto de ella.", how)
    at = value(in_mm(replace(args[1], unit=unit) if isinstance(args[1], s.List) and args[1].unit is None and unit else args[1]), scope)
    if not isinstance(at, list) or len(at) != 2:
        raise Wrong("el punto de spot son dos medidas.", how)
    return Ask(args[0], s.show(args[0]), (length(at[0]), length(at[1])))


def _beside(call: s.Call, scope: Scope) -> Beside:
    args, text = list(call.args), s.show(call.args[0]) if call.args else ""
    back = len(args) > 1 and isinstance(args[-1], s.Name) and args[-1].id == "back"
    args = args[:-1] if back else args
    if not 1 <= len(args) <= 2 or not isinstance(args[0], (s.Attr, s.Index)):
        raise Wrong("along lleva una cara de otra pieza larga y, si quieres, cuánto se aparta del centro.", "Ejemplo: along(correa.banda.over, 5 mm). El otro canto: along(correa.banda.edge, back).")
    return Beside(args[0], length(value(args[1], scope)) if len(args) > 1 else 0.0, back, text)


def _path(node: Any, scope: Scope, what: str) -> tuple[str, list[str]]:
    """`servo`, `servo.tornillos`, `pinza.servo.tornillos`: el nombre base y sus tramos."""
    text, trail = s.show(node), []
    while isinstance(node, (s.Attr, s.Index)):
        if isinstance(node, s.Attr):
            trail.append(node.name)
        else:
            i = value(node.at, scope)
            if not isinstance(i, Q) or i.d != NONE or i.v != int(i.v) or i.v < 0:
                raise Wrong(f"en «{text}» el índice tiene que ser un número entero.")
            trail.append(f"[{int(i.v)}]")
        node = node.of
    if not isinstance(node, s.Name):
        raise Wrong(f"«{text}» no es {what}.")
    trail.reverse()
    return node.id, trail


def piece(node: Any, scope: Scope) -> str:
    """El nombre de una pieza anterior del conjunto, tal como se declara."""
    base, trail = _path(node, scope, "el nombre de una pieza")
    return base + "".join(t if t.startswith("[") else f".{t}" for t in trail)


def mount(node: Any, scope: Scope) -> tuple[str, str]:
    """`servo.tornillos` → (pieza, punto de montaje)."""
    base, trail = _path(node, scope, "un punto de montaje: pieza.punto")
    if not trail or trail[-1].startswith("["):
        raise Wrong(f"«{s.show(node)}» no nombra un punto de montaje.", "Escribe pieza.punto, como servo.tornillos.")
    return base + "".join(t if t.startswith("[") else f".{t}" for t in trail[:-1]), trail[-1]


# --- Valores ----------------------------------------------------------------------------------------


def _measure(x: Any, dims: Any, unit: str, what: str) -> float:
    if not isinstance(x, Q):
        raise Wrong(f"aquí va {what}.")
    if x.d != dims and not (x.v == 0 and x.d == NONE):
        if x.d == NONE:
            raise Wrong(f"a {x} le falta la unidad.", f"Escribe {x} {unit}. En una lista vale al final: [0, 10, 5] mm.")
        raise Wrong(f"aquí va {what}, no {kind(x.d)} ({x}).")
    return float(x.v)


def length(x: Any) -> float:
    v = _measure(x, LENGTH, "mm", "una longitud")
    if abs(v) > BIG:
        raise Wrong(f"{x} se sale de lo admitido: hasta {BIG:g} mm.")
    return v


def size(x: Any) -> float:
    v = length(x)
    if v <= 0:
        raise Wrong(f"la medida tiene que ser mayor que 0 y vale {x}.")
    return v


def angle(x: Any) -> float:
    return _measure(x, ANGLE, "deg", "un ángulo")


def number(x: Any) -> float:
    if not isinstance(x, Q) or x.d != NONE:
        raise Wrong("aquí va un número sin unidad.")
    return x.v


def count(x: Any) -> int:
    v = number(x)
    if abs(v - round(v)) > 1e-9 or not 1 <= v <= 2000:
        raise Wrong(f"aquí va un número entero de 1 en adelante, no {v:g}.", "Con una división usa floor(…).")
    return round(v)


def _list(x: Any, sizes: tuple[int, ...], what: str) -> list[Any]:
    if not isinstance(x, list) or len(x) not in sizes:
        raise Wrong(f"aquí va {what}.")
    return x


def point(x: Any) -> tuple[float, ...]:
    return tuple(length(v) for v in _list(x, (3,), "un punto [x, y, z]"))


def place(x: Any) -> Any:
    if isinstance(x, Every):
        return x
    if isinstance(x, list) and x and isinstance(x[0], list):
        return tuple(tuple(length(v) for v in _list(p, (2, 3), "una lista de puntos")) for p in x)
    return (tuple(length(v) for v in _list(x, (2, 3), "[x, y] o [x, y, z]")),)


def widths(x: Any) -> tuple[float, ...]:
    rows = x if isinstance(x, list) else [x]
    if not 1 <= len(rows) <= 100:
        raise Wrong("aquí va un diámetro o de 2 a 100 en una lista.")
    return tuple(size(v) for v in rows)


def angles(x: Any) -> tuple[float, ...]:
    rows = x if isinstance(x, list) else [x]
    if not 1 <= len(rows) <= 100:
        raise Wrong("aquí va un ángulo o una lista de ángulos.")
    return tuple(angle(v) for v in rows)


def shares(x: Any) -> tuple[float, ...]:
    """Partes de un largo: 0 es un extremo y 1, el otro."""
    rows = x if isinstance(x, list) else [x]
    out = tuple(number(v) for v in rows)
    if not 1 <= len(out) <= 60 or any(not 0 <= v <= 1 for v in out):
        raise Wrong("aquí va una parte del largo, de 0 a 1, o una lista.", "El 71 % se escribe 0.71.")
    return out


def ovals(x: Any) -> tuple[tuple[float, ...], ...]:
    if not isinstance(x, list) or not 2 <= len(x) <= 60:
        raise Wrong("aquí van de 2 a 60 óvalos [altura, ancho x, ancho y].")
    out = [tuple(length(v) for v in _list(p, (3, 5), "un óvalo [altura, ancho x, ancho y], o con su centro: [altura, ancho x, ancho y, x, y]")) for p in x]
    for i, p in enumerate(out):
        if min(p[1:3]) <= 0:
            raise Wrong(f"el óvalo {i + 1} tiene un ancho que no es mayor que 0.")
        if i and p[0] - out[i - 1][0] < 0.01:
            raise Wrong(f"el óvalo {i + 1} no está más alto que el anterior.", "Van de abajo arriba.")
    return tuple(out)


def direction(x: Any) -> tuple[float, ...]:
    if isinstance(x, str) and x in WAYS:
        return WAYS[x]
    v = tuple(q.v if isinstance(q, Q) else 0.0 for q in _list(x, (3,), "x, y, z, -x, -y, -z o [x, y, z]"))
    if sum(q * q for q in v) < 1e-12:
        raise Wrong("la dirección no puede ser cero.")
    return v


def outline(x: Any) -> tuple[tuple[float, ...], ...]:
    if not isinstance(x, list) or not 3 <= len(x) <= 400:
        raise Wrong("un contorno lleva de 3 a 400 puntos.")
    out = [tuple(length(v) for v in _list(p, (2, 3), "un contorno: [x, y] o [x, y, radio]")) for p in x]
    for i, p in enumerate(out):
        if len(p) > 2 and p[2] < 0:
            raise Wrong(f"el radio de la esquina {i + 1} no puede ser negativo.")
    return tuple(out)


def path(x: Any) -> tuple[tuple[float, ...], ...]:
    if not isinstance(x, list) or not 2 <= len(x) <= 100:
        raise Wrong("un recorrido lleva de 2 a 100 puntos [x, y, z].")
    return tuple(point(p) for p in x)


def spot(x: Any) -> tuple[tuple[float, float], ...]:
    """[x, y] o una lista de puntos: dónde se pone un dibujo plano."""
    if not isinstance(x, list) or not x:
        raise Wrong("aquí va [x, y] o una lista de [x, y].")
    rows = x if isinstance(x[0], list) else [x]
    if len(rows) > MAX_SPOTS:
        raise Wrong(f"son {len(rows)} copias: el máximo es {MAX_SPOTS}.")
    return tuple(tuple(length(v) for v in _list(p, (2,), "[x, y]")) for p in rows)  # type: ignore[return-value]


def contour(x: Any) -> Any:
    """Un contorno de puntos o un dibujo plano."""
    return x if isinstance(x, Drawing) else outline(x)


def _one_contour(x: Any) -> Any:
    """Un contorno: un dibujo plano, una lista de [x, y, radio] o un solo punto [x, y]."""
    if isinstance(x, Drawing):
        return x
    if not isinstance(x, list) or not x:
        raise Wrong("un contorno lleva de 3 a 400 puntos [x, y], o es un solo punto [x, y].")
    if all(isinstance(v, Q) for v in x):
        return (tuple(length(v) for v in _list(x, (2,), "un punto [x, y]")),)
    if not isinstance(x[0], list):
        raise Wrong("un contorno se escribe con puntos [x, y].")
    if len(x) == 1:
        return (tuple(length(v) for v in _list(x[0], (2,), "un punto [x, y]")),)
    return outline(x)


def contours_value(x: Any) -> tuple[Any, ...]:
    """Uno o varios contornos ya calculados, en una tupla inmutable."""
    if isinstance(x, Drawing):
        return (x,)
    if not isinstance(x, list) or not x:
        raise Wrong("aquí va un contorno o una lista de contornos.")
    if all(isinstance(v, Q) for v in x):
        return (_one_contour(x),)
    if all(isinstance(v, list) and all(isinstance(q, Q) for q in v) for v in x):
        return (outline(x),)
    return tuple(_one_contour(c) for c in x)


def _contours(node: Any, scope: Scope) -> tuple[Any, ...]:
    """Contornos escritos como lista de puntos o como nombres de dibujos planos."""
    if isinstance(node, s.Name):
        if node.id in scope.drawings:
            return (scope.drawings[node.id],)
        if node.id in scope.skipped:
            raise Wrong(f"«{node.id}» no se ha hecho: su condición «when» no se cumple.", "Pon la misma condición a los pasos que dependen de él.")
        return contours_value(value(node, scope))
    if isinstance(node, s.List) and any(isinstance(t, s.Name) and t.id in scope.drawings for t in node.items):
        if node.unit is not None:
            raise Wrong("en una lista con dibujos, pon la unidad en cada contorno de puntos.")
        out = []
        for t in node.items:
            if isinstance(t, s.Name) and t.id in scope.drawings:
                out.append(scope.drawings[t.id])
            elif isinstance(t, s.Name) and t.id in scope.skipped:
                raise Wrong(f"«{t.id}» no se ha hecho: su condición «when» no se cumple.", "Pon la misma condición a los pasos que dependen de él.")
            else:
                out.append(_one_contour(value(t, scope)))
        return tuple(out)
    return contours_value(value(node, scope))


def guides(x: Any) -> tuple[tuple[tuple[float, ...], ...], ...]:
    """Caminos [x, y, z] de guía: una lista de caminos."""
    if not isinstance(x, list) or not x or not isinstance(x[0], list) or not x[0] or not isinstance(x[0][0], list):
        raise Wrong("las guías son una lista de caminos [[x, y, z], …].")
    if len(x) > 20:
        raise Wrong("hacen falta como mucho 20 guías.")
    paths = []
    for path_ in x:
        if not isinstance(path_, list) or not 2 <= len(path_) <= 100:
            raise Wrong("cada guía lleva de 2 a 100 puntos [x, y, z].")
        paths.append(tuple(point(p) for p in path_))
    return tuple(paths)


def levels(x: Any) -> tuple[float, ...]:
    """Alturas de los contornos, de menor a mayor."""
    if not isinstance(x, list) or not x:
        raise Wrong("`levels` es una lista de alturas, una por contorno.")
    out = tuple(length(v) for v in x)
    if any(b <= a + 1e-9 for a, b in zip((0.0, *out), out, strict=False)):
        raise Wrong("`levels` tiene que subir desde 0, de menor a mayor.")
    return out


def heights(x: Any) -> tuple[tuple[float, ...], ...]:
    """Rejilla de alturas: filas (y) por columnas (x)."""
    if not isinstance(x, list) or not 2 <= len(x) <= 60:
        raise Wrong("la rejilla necesita de 2 a 60 filas de alturas.")
    rows, many = [], None
    for row in x:
        if not isinstance(row, list) or not 2 <= len(row) <= 60:
            raise Wrong("cada fila de la rejilla lleva de 2 a 60 alturas.")
        if many is None:
            many = len(row)
        elif len(row) != many:
            raise Wrong(f"las filas de la rejilla miden distinto: {len(row)} y {many}.")
        rows.append(tuple(length(v) for v in row))
    if len(rows) * many > 1600:
        raise Wrong("la rejilla pasa de 1600 alturas: usa menos puntos.")
    return tuple(rows)


def screw(x: Any) -> str:
    if x not in SCREWS:
        raise Wrong("aquí va una rosca métrica.", f"Hay {', '.join(SCREWS)}.")
    return x


def bore(x: Any) -> Any:
    return screw(x) if isinstance(x, str) else size(x)


def text(x: Any) -> str:
    if not isinstance(x, str) or not 1 <= len(x) <= 200:
        raise Wrong("aquí va un texto entre comillas.")
    return x


def content(x: Any) -> str:
    """Un texto largo: el trazado de un SVG o el contenido de un DXF."""
    if not isinstance(x, str):
        raise Wrong("aquí va un texto entre comillas.")
    if not x:
        raise Wrong("el texto está vacío.", "Pega el trazado o el contenido del archivo.")
    if len(x) > 2_000_000:
        raise Wrong("ese texto pasa de 2 000 000 caracteres.")
    return x


CONVERT: dict[str, Callable[[Any], Any]] = {
    "length": length, "size": size, "angle": angle, "number": number, "count": count, "text": text, "content": content, "screw": screw, "bore": bore, "point": point, "vector": point, "place": place,
    "direction": direction, "outline": outline, "path": path, "spot": spot, "contour": contour,
    "guides": guides, "levels": levels, "heights": heights, "widths": widths, "angles": angles, "shares": shares, "ovals": ovals,
    "sizes2": lambda x: tuple(size(v) for v in _list(x, (2,), "[x, y]")), "sizes3": lambda x: tuple(size(v) for v in _list(x, (3,), "[x, y, z]")),
}
SYMBOLS: dict[str, Callable[[Any, Scope], Any]] = {"faces": faces, "face": faces, "edges": edges, "steps": steps, "relations": parse_relations, "contours": _contours, "route": route,
                                                    "piece": piece, "mount": mount}
LISTED = {"point", "vector", "place", "sizes2", "sizes3", "spot", "widths", "outline", "path"}  # Aquí un número sin unidad son milímetros, si va en una lista
DRAW_KINDS_NAMED = ("drawing", "contour", "contours", "surface", "spot", "word", "screw", "bore", "text", "content", "seat", "plane", "direction", "piece", "mount")


def _drawing(node: Any, scope: Scope) -> Any:
    if isinstance(node, s.Name) and node.id in scope.drawings:
        return scope.drawings[node.id]
    if isinstance(node, s.Name):
        if node.id in scope.skipped:
            raise Wrong(f"«{node.id}» no se ha hecho: su condición «when» no se cumple.", "Pon la misma condición a los pasos que dependen de él.")
        if node.id in scope.values:
            raise Wrong(f"«{node.id}» no es un dibujo plano.", "Un dibujo se hace con rect, circle, polygon, capsule, trace, svg, dxf, join, minus, common, fillet u offset.")
        raise Wrong(f"no existe el dibujo «{node.id}».{close(node.id, scope.drawings)}", f"Los dibujos se hacen antes: {', '.join(scope.drawings) or 'todavía no hay ninguno'}.")
    raise Wrong(f"aquí va un dibujo plano, no «{s.show(node)}».", "Nombra un dibujo anterior, como base.")


def _surface(node: Any, scope: Scope) -> Any:
    if isinstance(node, s.Name) and node.id in scope.surfaces:
        return scope.surfaces[node.id]
    if isinstance(node, s.Name):
        if node.id in scope.skipped:
            raise Wrong(f"«{node.id}» no se ha hecho: su condición «when» no se cumple.", "Pon la misma condición a los pasos que dependen de él.")
        if node.id in scope.drawings:
            raise Wrong(f"«{node.id}» es un dibujo plano, no una superficie.", "Las superficies se hacen con skin.")
        if node.id in scope.values:
            raise Wrong(f"«{node.id}» no es una superficie.", "Una superficie se hace con skin, por ejemplo piel = skin [base, boca] h 20 mm.")
        raise Wrong(f"no existe la superficie «{node.id}».{close(node.id, scope.surfaces)}", f"Las superficies se hacen antes: {', '.join(scope.surfaces) or 'todavía no hay ninguna'}.")
    raise Wrong(f"aquí va una superficie, no «{s.show(node)}».", "Nombra una superficie anterior, como piel.")


def in_mm(node: Any) -> Any:
    """Los números escritos sin unidad dentro de una lista de medidas son milímetros: [40, 20, 12]. Lo calculado no se toca: ahí una unidad que falta es un error."""
    if not isinstance(node, s.List) or node.unit is not None:
        return node
    def one(x: Any) -> Any:
        if isinstance(x, s.Num):
            return replace(x, unit="mm") if x.unit is None else x
        if isinstance(x, s.Neg) and isinstance(x.a, s.Num):
            return replace(x, a=one(x.a))
        return in_mm(x)
    return replace(node, items=tuple(one(x) for x in node.items))


def convert(f: Field, node: Any, scope: Scope) -> Any:
    if f.kind in SYMBOLS:
        return SYMBOLS[f.kind](node, scope)
    if f.kind == "drawing":
        return _drawing(node, scope)
    if f.kind == "surface":
        return _surface(node, scope)
    if f.kind in ("seat", "plane"):
        if isinstance(node, s.Name) and node.id in PLANES:
            return PlaneRef(node.id)
        if f.kind == "plane":
            raise Wrong("aquí va un plano: xy, xz o yz.")
        return faces(node, scope)
    if f.kind == "direction" and isinstance(node, s.Neg) and isinstance(node.a, s.Name) and f"-{node.a.id}" in WAYS:
        return WAYS[f"-{node.a.id}"]
    if f.kind == "direction" and isinstance(node, s.Name) and node.id in WAYS and node.id not in scope.values:
        return WAYS[node.id]
    if f.kind == "contour" and isinstance(node, s.Name):
        if node.id in scope.drawings:
            return scope.drawings[node.id]
        if node.id in scope.skipped:
            raise Wrong(f"«{node.id}» no se ha hecho: su condición «when» no se cumple.", "Pon la misma condición a los pasos que dependen de él.")
    if f.kind == "word" and isinstance(node, s.Name) and node.id in f.words:
        return node.id  # Aunque haya una medida que se llame igual
    if f.kind in LISTED:
        node = in_mm(node)
    x = value(node, scope, words=f.kind in ("word", "screw", "bore", "text", "content"))
    if f.kind == "word":
        if x not in f.words:
            raise Wrong(f"«{s.show(node)}» no vale: usa {', '.join(f.words)}.")
        return x
    return CONVERT[f.kind](x)


def bind(word: str, terms: list[Any], fields: tuple[Field, ...], scope: Scope, example: str) -> SimpleNamespace:
    """Términos → campos. Un nombre que coincide con un campo lo abre; lo demás va a los campos `bare`, en orden."""
    table, given, i = {f.name: f for f in fields}, {}, 0
    bare = [f for f in fields if f.bare]
    while i < len(terms):
        t = terms[i]
        i += 1
        f = table.get(t.id) if isinstance(t, s.Name) else None
        if f is None:
            f = next((b for b in bare if b.name not in given), None)
            if f is None or (isinstance(t, s.Name) and t.id not in scope.values and t.id not in scope.steps and f.kind not in ("steps", "edges", *DRAW_KINDS_NAMED)):
                if isinstance(t, s.Name) and t.id in UNITS:
                    raise Wrong(f"sobra «{t.id}»: una medida con nombre o una fórmula ya lleva su unidad.", "La unidad solo va pegada a un número o a una lista: 5 mm, [0, 10] mm.")
                extra = close(t.id, table) if isinstance(t, s.Name) else ""
                raise Wrong(f"«{word}» no sabe qué hacer con «{s.show(t)}».{extra}", f"Campos: {', '.join(table)}. Ejemplo: {example}")
            node = t
        elif f.kind == "flag":
            node = None
        else:
            if i >= len(terms):
                raise Wrong(f"falta el valor de «{f.name}».", f"Ejemplo: {example}")
            node = terms[i]
            i += 1
        if f.name in given:
            raise Wrong(f"«{f.name}» está dos veces.")
        try:
            given[f.name] = True if node is None else convert(f, node, scope)
        except Wrong as w:
            hint = w.hint
            if isinstance(t, s.Name) and t.id == f.name and t.id in scope.values and isinstance(node, s.Name) and node.id in table:
                # `hole d on c.top` con una medida llamada d: la palabra abrió el campo, no dio el valor
                raise Wrong(f"«{t.id}» es aquí el nombre de un campo de «{word}», y tu medida se llama igual.", f"Escribe {word} {t.id} {t.id} {node.id} …, o ponle a la medida otro nombre, como {t.id}_eje.") from None
            if "le falta la unidad" in w.message and isinstance(node, s.Bin) and node.op == "/":
                hint = f"«{s.show(node)}» divide una medida entre otra y se queda sin unidad: quítasela al divisor."
            raise Wrong(f"en «{f.name}», {w.message}", hint) from None
    if missing := [f.name for f in fields if f.required and f.name not in given]:
        raise Wrong(f"a «{word}» le falta {', '.join(missing)}.", f"Ejemplo: {example}")
    return SimpleNamespace(**{f.name: given.get(f.name, False if f.kind == "flag" else f.default) for f in fields})
