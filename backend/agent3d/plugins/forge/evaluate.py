"""Calcula fórmulas. No hay bucles, archivos ni nombres de Python: abrir un diseño ajeno no ejecuta nada."""

from __future__ import annotations

import difflib
import math
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from . import syntax as s
from .registry import FUNCS, func
from .units import ANGLE, LENGTH, NONE, Q, kind, parse

MAX_ITEMS = 2000


class Wrong(Exception):
    """Un valor que no se puede calcular. Quien lo recoge le pone la línea."""

    def __init__(self, message: str, hint: str | None = None) -> None:
        super().__init__(message)
        self.message, self.hint = message, hint


@dataclass
class Scope:
    values: dict[str, Any] = field(default_factory=dict)
    steps: dict[str, str] = field(default_factory=dict)  # Nombre en este bloque -> nombre completo del paso
    skipped: set[str] = field(default_factory=set)  # Pasos que un `when` dejó fuera
    drawings: dict[str, Any] = field(default_factory=dict)  # Dibujos planos por su nombre
    surfaces: dict[str, Any] = field(default_factory=dict)  # Superficies abiertas por su nombre


def close(name: str, options: Any) -> str:
    near = difflib.get_close_matches(name, list(options), 1, 0.6)
    return f" ¿Querías decir «{near[0]}»?" if near else ""


def _same(a: Q, b: Q, doing: str) -> None:
    if a.d != b.d and not (a.v == 0 and a.d == NONE) and not (b.v == 0 and b.d == NONE):
        bare = next((x for x in (a, b) if x.d == NONE), None)
        raise Wrong(f"no se puede {doing} {kind(a.d)} ({a}) y {kind(b.d)} ({b}).", f"Ponle unidad: {bare} mm." if bare else None)


def _pair(a: Any, b: Any, f: Callable[[Any, Any], Any]) -> Any:
    """Listas: punto con punto, o un punto con todos los de una lista."""
    la, lb = isinstance(a, list), isinstance(b, list)
    if la and lb:
        da, db = bool(a) and isinstance(a[0], list), bool(b) and isinstance(b[0], list)
        if da and not db:
            return [_pair(x, b, f) for x in a]
        if db and not da:
            return [_pair(a, x, f) for x in b]
        if len(a) != len(b):
            raise Wrong(f"las listas miden distinto: {len(a)} y {len(b)}.")
        return [_pair(x, y, f) for x, y in zip(a, b, strict=True)]
    if la:
        return [_pair(x, b, f) for x in a]
    if lb:
        return [_pair(a, x, f) for x in b]
    if not isinstance(a, Q) or not isinstance(b, Q):
        raise Wrong("esa cuenta necesita números.")
    return f(a, b)


def _add(a: Q, b: Q, sign: int) -> Q:
    _same(a, b, "sumar" if sign > 0 else "restar")
    return Q(a.v + sign * b.v, a.d if a.d != NONE else b.d)


def _mul(a: Q, b: Q) -> Q:
    return Q(a.v * b.v, tuple(x + y for x, y in zip(a.d, b.d, strict=True)))  # type: ignore[arg-type]


def _div(a: Q, b: Q) -> Q:
    if b.v == 0:
        raise Wrong("hay una división entre cero.")
    return Q(a.v / b.v, tuple(x - y for x, y in zip(a.d, b.d, strict=True)))  # type: ignore[arg-type]


COMPARE = {"<": lambda a, b: a < b - 1e-9, ">": lambda a, b: a > b + 1e-9, "<=": lambda a, b: a <= b + 1e-6, ">=": lambda a, b: a >= b - 1e-6, "==": lambda a, b: abs(a - b) <= 1e-6, "!=": lambda a, b: abs(a - b) > 1e-6}


def value(node: Any, scope: Scope, words: bool = False) -> Any:
    """`words`: un nombre que no existe vale por sí mismo (M4, print, xy)."""
    match node:
        case s.Num(v, unit):
            if unit is None:
                return Q(v)
            k, d = parse(unit)
            return Q(v * k, d)
        case s.Text(v):
            return v
        case s.Name(name):
            if name in scope.values:
                return scope.values[name]
            if name in scope.drawings:
                raise Wrong(f"«{name}» es un dibujo plano, no un valor.", "Úsalo con add, cut, keep, revolve, sweep o para combinar dibujos.")
            if name in scope.surfaces:
                raise Wrong(f"«{name}» es una superficie, no un valor.", "Dale grosor con «thicken», por ejemplo add thicken piel by 2 mm.")
            if name == "pi":
                return Q(math.pi)
            if name in ("true", "false"):
                return name == "true"
            if words:
                return name
            if name in scope.steps:
                raise Wrong(f"«{name}» es un paso, no una medida.")
            raise Wrong(f"no existe «{name}».{close(name, scope.values)}", "Las medidas se definen antes de usarlas, con param o let.")
        case s.List(items, unit):
            out = [value(x, scope, words) for x in items]
            if unit:
                k, d = parse(unit)
                give = lambda x: [give(y) for y in x] if isinstance(x, list) else Q(x.v * k, d) if isinstance(x, Q) and x.d == NONE else x  # noqa: E731
                out = give(out)
            return out
        case s.Index(of, at):
            a, i = value(of, scope), value(at, scope)
            if not isinstance(a, list) or not isinstance(i, Q) or i.d != NONE or i.v != int(i.v):
                raise Wrong(f"«{s.show(node)}» necesita una lista y un número entero.")
            if not 0 <= i.v < len(a):
                raise Wrong(f"«{s.show(of)}» tiene {len(a)} valores y se pide el {int(i.v)}.", "Se cuentan desde 0.")
            return a[int(i.v)]
        case s.Attr(of, name):
            a = value(of, scope)
            if isinstance(a, dict) and name in a:
                return a[name]
            raise Wrong(f"no existe «{s.show(node)}».")
        case s.Neg(a):
            return _pair(Q(-1), value(a, scope), _mul)
        case s.Call(name, args):
            entry = FUNCS.get(name)
            if entry is None:
                raise Wrong(f"no existe la función «{name}».{close(name, FUNCS)}", f"Hay: {', '.join(sorted(FUNCS))}.")
            given = [value(x, scope) for x in args]
            try:
                out = entry.run(*given)
            except TypeError:
                raise Wrong(f"«{name}» se usa así: {entry.example}.") from None
            if isinstance(out, list) and len(out) > MAX_ITEMS:
                raise Wrong(f"«{name}» da más de {MAX_ITEMS} valores.")
            return out
        case s.Bin(op, x, y):
            if op == "&":
                raise Wrong("«&» solo sirve para elegir aristas entre caras.")
            words = op in ("==", "!=")  # talla == M8: M8 vale por sí mismo
            a, b = value(x, scope, words), value(y, scope, words)
            if words and isinstance(a, str) != isinstance(b, str):
                raise Wrong(f"no se puede comparar «{s.show(x)}» con «{s.show(y)}».{close(a if isinstance(a, str) else str(b), scope.values)}")
            if op in COMPARE:
                if isinstance(a, str) and isinstance(b, str) and op in ("==", "!="):
                    return (a == b) == (op == "==")
                if not isinstance(a, Q) or not isinstance(b, Q):
                    raise Wrong(f"no se puede comparar «{s.show(x)}» con «{s.show(y)}».")
                _same(a, b, "comparar")
                return bool(COMPARE[op](a.v, b.v))
            out = _pair(a, b, {"+": lambda p, q: _add(p, q, 1), "-": lambda p, q: _add(p, q, -1), "*": _mul, "/": _div}[op])
            if isinstance(out, Q) and not math.isfinite(out.v):
                raise Wrong("esa cuenta no da un número.")
            return out
    raise Wrong(f"no se entiende «{s.show(node)}».")


# --- Funciones --------------------------------------------------------------------------------------


def _num(q: Any, what: str = "un número") -> Q:
    if not isinstance(q, Q):
        raise Wrong(f"aquí va {what}.")
    return q


def _radians(q: Any) -> float:
    q = _num(q, "un ángulo")
    if q.d != ANGLE:
        raise Wrong(f"aquí va un ángulo, no {kind(q.d)}.", "Escribe 30 deg.")
    return math.radians(q.v)


def _whole(q: Any, low: int = 1) -> int:
    q = _num(q)
    if q.d != NONE or abs(q.v - round(q.v)) > 1e-9 or not low <= q.v <= MAX_ITEMS:
        raise Wrong(f"aquí va un número entero de {low} en adelante, no {q}.")
    return round(q.v)


for _name, _fn in (("sin", math.sin), ("cos", math.cos), ("tan", math.tan)):
    func(_name, f"{_name} de un ángulo", f"{_name}(30 deg)")(lambda a, f=_fn: Q(f(_radians(a))))
for _name, _fn in (("asin", math.asin), ("acos", math.acos), ("atan", math.atan)):
    def _arc(a: Any, f: Any = _fn) -> Q:
        a = _num(a)
        try:
            return Q(math.degrees(f(a.v)), ANGLE)
        except ValueError:
            raise Wrong(f"no existe el ángulo de {a}.") from None
    func(_name, f"Ángulo cuyo {_name[1:]} es ese número", f"{_name}(0.5)")(_arc)
for _name, _fn, _doc in (("floor", math.floor, "hacia abajo"), ("ceil", math.ceil, "hacia arriba"), ("round_to", round, "al más cercano")):
    func(_name, f"Redondea {_doc} a un múltiplo del segundo valor (por defecto 1)", f"{_name}(largo / paso)" if _name != "round_to" else "round_to(largo, 5 mm)")(
        lambda a, step=Q(1), f=_fn: Q(f(_div(_num(a), _num(step)).v + (0 if f is round else 1e-9 if f is math.floor else -1e-9)) * step.v, step.d))


@func("atan2", "Ángulo de la recta que sube `y` por cada `x`", "atan2(alto, fondo)")
def _atan2(y: Any, x: Any) -> Q:
    _same(_num(y), _num(x), "comparar")
    return Q(math.degrees(math.atan2(y.v, x.v)), ANGLE)


@func("sqrt", "Raíz cuadrada", "sqrt(ancho*ancho + fondo*fondo)")
def _sqrt(a: Any) -> Q:
    a = _num(a)
    if a.v < 0 or any(x % 2 for x in a.d):
        raise Wrong(f"no se puede sacar la raíz de {a}.")
    return Q(math.sqrt(a.v), tuple(x // 2 for x in a.d))  # type: ignore[arg-type]


@func("abs", "Valor sin signo", "abs(a - b)")
def _abs(a: Any) -> Q:
    return Q(abs(_num(a).v), a.d)


def _extreme(name: str, f: Any) -> None:
    def run(*given: Any) -> Q:
        items = given[0] if len(given) == 1 and isinstance(given[0], list) else list(given)
        if not items:
            raise Wrong(f"«{name}» necesita algún valor.")
        for x in items:
            _same(_num(items[0]), _num(x), "comparar")
        return f(items, key=lambda q: q.v)
    func(name, "El menor de varios valores" if name == "min" else "El mayor de varios valores", f"{name}(ancho / 4, 8 mm)")(run)


_extreme("min", min)
_extreme("max", max)


@func("pick", "Un valor u otro según una condición", "pick(alto > 50 mm, 6 mm, 4 mm)")
def _pick(condition: Any, yes: Any, no: Any) -> Any:
    if not isinstance(condition, bool):
        raise Wrong("lo primero en «pick» es una comparación, como alto > 50 mm.")
    return yes if condition else no


@func("len", "Cuántos valores tiene una lista", "len(puntos)")
def _len(a: Any) -> Q:
    if not isinstance(a, list):
        raise Wrong("«len» necesita una lista.")
    return Q(len(a))


@func("row", "Puntos en línea, con los dos extremos", "row([-20 mm, 0], [20 mm, 0], 3)")
def _row(a: Any, b: Any, count: Any) -> list[Any]:
    n = _whole(count)
    if not isinstance(a, list) or not isinstance(b, list):
        raise TypeError
    if n == 1:
        return [_pair(_pair(a, b, lambda p, q: _add(p, q, 1)), Q(0.5), _mul)]
    gap = _pair(b, a, lambda p, q: _add(p, q, -1))
    return [_pair(a, _pair(gap, Q(k / (n - 1)), _mul), lambda p, q: _add(p, q, 1)) for k in range(n)]


@func("grid", "Puntos en filas y columnas, centrados: cuántos y qué separación", "grid([3, 2], [20 mm, 15 mm])")
def _grid(count: Any, step: Any) -> list[Any]:
    if not isinstance(count, list) or not isinstance(step, list) or len(count) != 2 or len(step) != 2:
        raise TypeError
    nx, ny = _whole(count[0]), _whole(count[1])
    if nx * ny > MAX_ITEMS:
        raise Wrong(f"son {nx * ny} puntos: el máximo es {MAX_ITEMS}.")
    return [[Q((i - (nx - 1) / 2) * _num(step[0]).v, step[0].d), Q((j - (ny - 1) / 2) * _num(step[1]).v, step[1].d)] for j in range(ny) for i in range(nx)]


@func("ring", "Puntos en un círculo centrado: RADIO, cuántos y ángulo del primero", "ring(d/2 - 8 mm, 6, 30 deg)")
def _ring(radius: Any, count: Any, start: Any = Q(0, ANGLE)) -> list[Any]:
    n, r, a = _whole(count), _num(radius, "un radio").v, _radians(start)
    return [[Q(r * math.cos(a + 2 * math.pi * k / n), radius.d), Q(r * math.sin(a + 2 * math.pi * k / n), radius.d)] for k in range(n)]


@dataclass(frozen=True)
class Every:
    """Sitios repartidos a lo largo de una pieza larga: tantos, o uno cada tantos mm."""

    count: int | None = None
    pitch: float | None = None


@func("every", "Reparte a lo largo de una pieza larga (strand), con `on` en una de sus caras: cada cuánto, o cuántos", "every(5 mm)")
def _every(step: Any) -> Every:
    q = _num(step)
    if q.d == LENGTH:
        if q.v <= 0:
            raise Wrong("every lleva una separación mayor que 0, o cuántos.")
        return Every(pitch=q.v)
    return Every(count=_whole(step))


__all__ = ["LENGTH", "Every", "Scope", "Wrong", "close", "value"]
