"""Lo que nombra un recorrido, convertido en sitios: caras, agujeros y ranuras de esta pieza o de otras del conjunto, y poleas."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import numpy as np

from ...retouch import solid
from .. import bind as b
from ..engine import frame
from ..evaluate import Scope, Wrong
from ..routes import SIDES, Knot, Rail, Wheel


@dataclass(frozen=True)
class Found:
    """Unas caras y cómo pasar de sus ejes a los del recorrido."""

    faces: tuple[Any, ...]
    center: tuple[float, float, float]
    whole: bool  # se nombró un paso entero, sin cara
    matrix: np.ndarray
    text: str
    rail: Any = None  # el recorrido de la pieza larga a la que pertenece, en sus ejes
    label: str | None = None


@dataclass(frozen=True)
class Along:
    """Lo que sigue a otra pieza larga: su recorrido, por qué cara y cuánto se aparta del centro."""

    rail: Rail
    face: str
    shift: float
    back: bool


def _spots(face: Any) -> np.ndarray:
    return np.array([tuple(e.position_at(u)) for e in face.edges() for u in (0, 0.25, 0.5, 0.75, 1)], float)


def _go(m: np.ndarray, q: Any) -> np.ndarray:
    return m[:3, :3] @ np.asarray(q, float) + m[:3, 3]


def _axis(got: Found) -> tuple[np.ndarray, np.ndarray, float, float, float]:
    """El eje de un cilindro: un punto, su dirección, dónde empieza y acaba, y su radio."""
    first = got.faces[0]
    axis = first.axis_of_rotation
    at, way = np.array(tuple(axis.position), float), solid._u(np.array(tuple(axis.direction), float))
    for f in got.faces[1:]:
        q, w = np.array(tuple(f.axis_of_rotation.position), float), np.array(tuple(f.axis_of_rotation.direction), float)
        if abs(abs(float(w @ way)) - 1) > 1e-6 or float(np.linalg.norm(np.cross(q - at, way))) > 1e-3:
            raise Wrong(f"«{got.text}» son varios cilindros con ejes distintos.", "Elige uno con un paso «cara = face near [x, y, z] mm» en su pieza, y usa ese nombre.")
    along = np.concatenate([(_spots(f) - at) @ way for f in got.faces])
    return at, way, float(along.min()), float(along.max()), float(first.radius) if first.geom_type.name == "CYLINDER" else 0.0


ROUND = ("CYLINDER", "CONE", "TORUS", "SPHERE")


def flat(got: Found) -> tuple[np.ndarray, np.ndarray]:
    """El centro y la normal de una cara plana, aunque otro paso la haya partido en trozos del mismo plano."""
    n = solid._u(np.array(tuple(got.faces[0].normal_at()), float))
    p = np.array(tuple(got.faces[0].position_at(0.5, 0.5)), float)
    if any(float(np.array(tuple(f.normal_at())) @ n) < 1 - 1e-6 or abs(float((np.array(tuple(f.position_at(0.5, 0.5))) - p) @ n)) > 1e-3 for f in got.faces[1:]):
        raise Wrong(f"«{got.text}» son varias caras en planos distintos.", "Elige una con un paso «cara = face near [x, y, z] mm» en su pieza, y usa ese nombre.")
    c = np.array(got.center)
    return c - n * float((c - p) @ n), n


def knot(got: Found, first: bool, last: bool, at: tuple[float, float] | None = None) -> Knot:
    if at is not None and (got.whole or {f.geom_type.name for f in got.faces} != {"PLANE"}):
        raise Wrong(f"«{got.text}» no es una cara plana.", "spot señala un punto de una cara plana, como caja.tapa.top. A un agujero se va por su nombre, sin spot.")
    if got.whole:
        spots = np.concatenate([_spots(f) for f in got.faces])
        return Knot(_go(got.matrix, (spots.min(axis=0) + spots.max(axis=0)) / 2))
    kinds = {f.geom_type.name for f in got.faces}
    if kinds == {"PLANE"}:
        c, n = flat(got)
        if at is not None:
            c = (frame(c, n, np.eye(3), 0) @ [*at, 0, 1])[:3]
            if min(f.distance_to(tuple(c)) for f in got.faces) > 1e-3:
                raise Wrong(f"el punto [{at[0]:.4g}, {at[1]:.4g}] mm cae fuera de «{got.text}».", "Las dos medidas salen del centro de la cara; tiene que caer sobre ella, no en un agujero.")
        way = got.matrix[:3, :3] @ n
        return Knot(_go(got.matrix, c), -way if last and not first else way)
    if kinds <= {"CYLINDER", "CONE"}:
        at, way, low, high, _ = _axis(got)
        return Knot(_go(got.matrix, at + way * low), got.matrix[:3, :3] @ way, _go(got.matrix, at + way * high))
    raise Wrong(f"«{got.text}» no es una cara plana ni un agujero.", "El recorrido sale o entra de frente en una cara plana, cruza un agujero por su eje, o pasa por el centro de un paso entero.")


def settle(items: tuple[Any, ...], find: Callable[[Any], Found], back: np.ndarray) -> tuple[Any, ...]:
    """Cambia cada nombre por su sitio. `back` lleva a los ejes en que está escrito el recorrido."""
    out: list[Any] = []
    for i, x in enumerate(items):
        first, last = i == 0, i == len(items) - 1
        if isinstance(x, b.Beside):
            got = find(x.node)
            face = (got.label or "").split(".")[-1]
            if got.rail is None or face not in SIDES:
                raise Wrong(f"«{x.text}» no es una cara de una pieza larga.", "along sigue a una pieza hecha con strand: along(correa.banda.over), under, edge o side.")
            out.append(Along(got.rail.moved(back @ got.matrix), face, x.shift, x.back))
        elif isinstance(x, b.Ask):
            k = knot(find(x.node), first, last, x.at)
            out.append(Knot(_go(back, k.at), None if k.way is None else back[:3, :3] @ k.way, None if k.to is None else _go(back, k.to)))
        elif isinstance(x, b.Round):
            if x.node is None:
                assert x.radius is not None and x.at is not None
                out.append(Wheel(np.array(x.at), x.radius, None, x.back, x.text))
                continue
            got = find(x.node)
            if got.whole or {f.geom_type.name for f in got.faces} != {"CYLINDER"}:
                raise Wrong(f"«{x.text}» no es un cilindro: around rodea una polea o un eje.", "Nombra su cara redonda, como polea.rueda.side.")
            at, way, low, high, radius = _axis(got)
            m = back @ got.matrix
            out.append(Wheel(_go(m, at + way * (low + high) / 2), radius, m[:3, :3] @ way, x.back, x.text))
        else:
            out.append(Knot(np.array(x, float), free=True))
    return tuple(out)


def scoped(engine: Any, scope: Scope) -> Callable[[Any], Found]:
    """Busca una cara: primero en los pasos de esta pieza y, dentro de un conjunto, en las piezas ya colocadas."""
    def find(node: Any) -> Found:
        base = b.first_name(node)
        if base in scope.steps or engine.anchors is None:
            ref = b.faces(node, scope)
            roots = engine.roots(ref)
            return Found(tuple(f for r in roots for f in r.faces), roots[0].center, ref.of[0][1] is None, np.eye(4), ref.text, engine.rails.get(ref.of[0][0]), ref.of[0][1])
        return engine.anchors(node)
    return find
