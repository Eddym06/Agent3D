"""Reparte los términos de un paso entre los campos que la operación declaró, y convierte cada valor a lo que su `kind` pide.

Aquí se añade un tipo de campo nuevo: una entrada en `registry.KINDS` y una función en `CONVERT`.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from types import SimpleNamespace
from typing import Any

from . import syntax as s
from .evaluate import Scope, Wrong, close, value
from .registry import Field
from .units import ANGLE, LENGTH, NONE, Q, kind

SCREWS = ("M2", "M2.5", "M3", "M4", "M5", "M6", "M8", "M10", "M12")
WAYS = {"x": (1, 0, 0), "y": (0, 1, 0), "z": (0, 0, 1), "-x": (-1, 0, 0), "-y": (0, -1, 0), "-z": (0, 0, -1)}
PLANES = {"xy": (0, 0, 1), "xz": (0, -1, 0), "yz": (1, 0, 0)}
BIG = 5000.0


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


def place(x: Any) -> tuple[tuple[float, ...], ...]:
    if isinstance(x, list) and x and isinstance(x[0], list):
        return tuple(tuple(length(v) for v in _list(p, (2, 3), "una lista de puntos")) for p in x)
    return (tuple(length(v) for v in _list(x, (2, 3), "[x, y] o [x, y, z]")),)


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
    return tuple(tuple(length(v) for v in _list(p, (2, 3), "un contorno: [x, y] o [x, y, radio]")) for p in x)


def path(x: Any) -> tuple[tuple[float, ...], ...]:
    if not isinstance(x, list) or not 2 <= len(x) <= 100:
        raise Wrong("un recorrido lleva de 2 a 100 puntos [x, y, z].")
    return tuple(point(p) for p in x)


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


CONVERT: dict[str, Callable[[Any], Any]] = {
    "length": length, "size": size, "angle": angle, "number": number, "count": count, "text": text, "screw": screw, "bore": bore, "point": point, "vector": point, "place": place,
    "direction": direction, "outline": outline, "path": path, "sizes2": lambda x: tuple(size(v) for v in _list(x, (2,), "[x, y]")), "sizes3": lambda x: tuple(size(v) for v in _list(x, (3,), "[x, y, z]")),
}
SYMBOLS: dict[str, Callable[[Any, Scope], Any]] = {"faces": faces, "face": faces, "edges": edges, "steps": steps}


def convert(f: Field, node: Any, scope: Scope) -> Any:
    if f.kind in SYMBOLS:
        return SYMBOLS[f.kind](node, scope)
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
    x = value(node, scope, words=f.kind in ("word", "screw", "bore", "text"))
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
            if f is None or (isinstance(t, s.Name) and t.id not in scope.values and t.id not in scope.steps and f.kind not in ("word", "screw", "bore", "steps", "edges", "text", "seat", "plane", "direction")):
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
            if "le falta la unidad" in w.message and isinstance(node, s.Bin) and node.op == "/":
                hint = f"«{s.show(node)}» divide una medida entre otra y se queda sin unidad: quítasela al divisor."
            raise Wrong(f"en «{f.name}», {w.message}", hint) from None
    if missing := [f.name for f in fields if f.required and f.name not in given]:
        raise Wrong(f"a «{word}» le falta {', '.join(missing)}.", f"Ejemplo: {example}")
    return SimpleNamespace(**{f.name: given.get(f.name, False if f.kind == "flag" else f.default) for f in fields})
