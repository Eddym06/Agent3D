"""Un sólido cuyas caras recuerdan quién las hizo. Es la pieza central de ForgeDown.

Cada cara de cada forma nace con una `Root`: sus nombres (`pie|top`, `pie|side[0]`) y su centro original. Tras cada operación se pregunta al núcleo geométrico
en qué se convirtió cada una (`Modified`, `IsDeleted`). Si una operación no lleva ese registro, se reconoce por sitio: misma superficie y un punto en común.
Ningún cuerpo se modifica: cada paso devuelve otro, y así se pueden guardar para no rehacerlos.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass, replace
from typing import Any

import numpy as np
from build123d import Compound, Face, Shape
from nanocct.Bnd import Bnd_Box
from nanocct.BRepBndLib import BRepBndLib
from nanocct.BRepBuilderAPI import BRepBuilderAPI_Transform
from nanocct.ShapeUpgrade import ShapeUpgrade_UnifySameDomain

from ..retouch import build, solid


@dataclass(frozen=True)
class Root:
    names: frozenset[str]
    center: tuple[float, float, float]
    faces: tuple[Any, ...]  # Las caras de ahora. Puede haber varias (una ranura la partió) o ninguna (desapareció)




APART = 1e-3  # mm entre dos formas para que juntarlas no necesite cuentas
sound = solid._ok  # Si es un sólido sano, con volumen


def volume(shape: Any, near: Iterable[Any] = ()) -> float:
    """El volumen de una forma. `near` son las formas de las que sale: lo que aportan las caras que siguen igual no se vuelve a sumar."""
    return shape.volume if hasattr(shape, "manifold") else solid.measured(shape, near)


@dataclass(frozen=True)
class Body:
    shape: Any  # Shape, o None si aún no hay nada
    roots: tuple[Root, ...] = ()
    sheet: Any = None  # La chapa de la que sale la pieza, si es de chapa: ops/sheet.py la define
    clay: Any = None  # El barro que se está esculpiendo, aún sin triangular (con `shape` None): clay/field.py

    @property
    def mesh(self) -> bool:
        return hasattr(self.shape, "manifold")

    @property
    def volume(self) -> float:
        return volume(self.shape) if self.shape is not None else 0.0

    def find(self, step: str, label: str | None) -> list[Root]:
        if label is None:
            return [r for r in self.roots if any(n.startswith((step + "|", step + ".")) for n in r.names)]
        full = f"{step}|{label}"
        out = [r for r in self.roots if full in r.names]
        if not out and "[0]." in full:
            # Con una sola copia no se numera: `taladro[0].side` es `taladro.side`, para que valga lo mismo con una que con seis.
            head, rest = full.split("[0].", 1)
            if not any(n.startswith(head + "[") for r in self.roots for n in r.names):
                out = [r for r in self.roots if head + ("" if head.endswith("|") else ".") + rest in r.names]
        return out

    def labels(self, step: str, alive: bool = True) -> list[str]:
        return sorted({n.split("|", 1)[1] for r in self.roots if r.faces or not alive for n in r.names if n.startswith(step + "|")})


def center(face: Any) -> tuple[float, float, float]:
    return tuple(float(x) for x in face.center())  # type: ignore[return-value]


def named(shape: Any, step: str, label: Callable[[Any], Iterable[str]] | str) -> Body:
    """Cuerpo recién hecho: cada cara con los nombres que le toquen."""
    out = []
    for f in shape.faces():
        names = [label] if isinstance(label, str) else list(label(f))
        out.append(Root(frozenset(f"{step}|{n}" for n in names), center(f), (f,)))
    return Body(shape, tuple(out))


def follow(roots: tuple[Root, ...], shape: Any, *jobs: Any) -> tuple[Root, ...]:
    """Lleva cada raíz a la forma nueva según el historial de la operación."""
    now = {f: f for f in shape.faces()}
    out = []
    for r in roots:
        got: dict[Any, None] = {}
        for f in r.faces:
            for new in _after(jobs, f):
                if new in now:
                    got[now[new]] = None
        out.append(replace(r, faces=tuple(got)))
    return tuple(out)


def _after(jobs: tuple[Any, ...], face: Any) -> list[Any]:
    for job in jobs:
        if hasattr(job, "ModifiedShape"):  # Transforma la forma entera: cada cara tiene una sola imagen
            try:
                return [Shape.cast(job.ModifiedShape(face.wrapped))]
            except Exception:
                return []
        changed = list(job.Modified(face.wrapped))
        if changed:
            return [Shape.cast(x) for x in changed]
        gone = job.IsDeleted(face.wrapped) if hasattr(job, "IsDeleted") else job.IsRemoved(face.wrapped)
        if gone:
            return []
    return [face]


def _inner_point(face: Any) -> Any:
    """Un punto que cae de verdad en la cara, aunque tenga agujeros."""
    for u, v in ((0.5, 0.5), *((a, b) for a in (0.21, 0.5, 0.83, 0.07) for b in (0.33, 0.68, 0.92, 0.06))):
        p = face.position_at(u, v)
        if face.distance_to(p) < 1e-6:
            return p
    return face.position_at(0.5, 0.5)


def inherit(roots: tuple[Root, ...], old: tuple[Root, ...], shape: Any) -> tuple[Root, ...]:
    """Para operaciones sin historial: una cara nueva es la de antes si está en la misma superficie y comparten un punto."""
    named_now = {f for r in roots for f in r.faces}
    free = [f for f in shape.faces() if f not in named_now]
    if not free:
        return roots
    spots = [(f, _inner_point(f), f.geom_type) for f in free]
    out = []
    for r, was in zip(roots, old, strict=True):
        if r.faces or not was.faces:
            out.append(r)
            continue
        got = []
        for o in was.faces:
            q = _inner_point(o)
            for f, p, sort in spots:
                if sort != o.geom_type or f in got:
                    continue
                spot = p if o.distance_to(p) < 1e-4 else q if f.distance_to(q) < 1e-4 else None
                if spot is not None and abs(float(o.normal_at(spot).dot(f.normal_at(spot)))) > 1 - 1e-5:
                    got.append(f)
        out.append(replace(r, faces=tuple(got)))
    return tuple(out)


def adopt(body: Body, shape: Any, step: str, *jobs: Any, label: str = "new") -> Body:
    """El cuerpo tras una operación que no es suma ni resta. Las caras sin dueño son de este paso."""
    roots = follow(body.roots, shape, *jobs) if jobs else tuple(replace(r, faces=()) for r in body.roots)
    if not jobs:
        now = {f: f for f in shape.faces()}
        roots = tuple(replace(r, faces=tuple(now[f] for f in old.faces if f in now)) for r, old in zip(roots, body.roots, strict=True))
    roots = inherit(roots, body.roots, shape)
    owned = {f for r in roots for f in r.faces}
    fresh = tuple(Root(frozenset([f"{step}|{label}"]), center(f), (f,)) for f in shape.faces() if f not in owned)
    return Body(shape, roots + fresh, body.sheet)


def tidy(body: Body) -> Body:
    """Une las caras que son la misma superficie, sin perder los nombres de ninguna."""
    try:
        u = ShapeUpgrade_UnifySameDomain(body.shape.wrapped, True, True, False)
        u.Build()
        if u.Shape().IsSame(body.shape.wrapped):
            return body  # No había nada que unir: vale lo que ya se midió
        shape = Shape.cast(u.Shape())
        volume(shape, (body.shape,))
        return Body(shape, follow(body.roots, shape, u.History()), body.sheet) if sound(shape) else body
    except Exception:
        return body


def combine(op: str, a: Body, b: Body, sizes: tuple[float, float] | None = None) -> Body | None:
    """Suma, resta o parte común; `sizes`, los volúmenes si ya se saben. Se calcula por dos caminos: si los volúmenes no cuadran, se repite con más tolerancia o no sale nada."""
    if a.mesh or b.mesh:
        from .clay import meshbody

        return meshbody.combine(op, a, b)
    (had, extra), close = sizes or (a.volume, b.volume), 1e-4
    for fuzzy in (0.0, 1e-4, 1e-3):
        try:
            run = build.crossed(a.shape, [b.shape], fuzzy)
            job, check = (run(op), run("cut" if op == "keep" else "keep", False)) if run is not None else (None, None)
            if job is None or check is None:
                continue
            shape, other = Shape.cast(job.Shape()), Shape.cast(check.Shape())
        except Exception:
            continue
        near = (a.shape, b.shape)
        got, rest = volume(shape, near), volume(other, near)
        want = {"add": had + extra - rest, "cut": had - rest, "keep": had - rest}[op]
        if abs(got - want) >= close * (had + (0 if op == "keep" else extra)):
            continue
        if not shape.solids():
            return Body(None)
        out = tidy(Body(shape, follow(a.roots + b.roots, shape, job), a.sheet if a.sheet is not None else b.sheet))
        if sound(out.shape):
            return out
    return None


def gather(bodies: list[Body]) -> Body | None:
    """Varias copias en un solo cuerpo sin una sola booleana, si ninguna se acerca a otra: solo hay que ponerlas en la misma bolsa. None si se tocan."""
    if any(b.mesh or b.sheet is not None for b in bodies):
        return None
    ends = []
    for b in bodies:
        box = Bnd_Box()
        BRepBndLib.Add_s(b.shape.wrapped, box, False)
        low, high = box.CornerMin(), box.CornerMax()
        ends.append(((low.X(), low.Y(), low.Z()), (high.X(), high.Y(), high.Z())))
    low, high = (np.array(x) for x in zip(*ends, strict=True))
    near = ((low[:, None] < high + APART) & (low < high[:, None] + APART)).all(axis=2)
    if near.sum() > len(bodies):  # Cada una se acerca a sí misma
        return None
    shape = Compound([s for b in bodies for s in b.shape.solids()])
    now = {f: f for f in shape.faces()}
    solid.once("_a3d_volume", shape, lambda _: sum(b.volume for b in bodies))
    solid.once("_a3d_ok", shape, lambda _: all(sound(b.shape) for b in bodies))
    return tidy(Body(shape, tuple(replace(r, faces=tuple(now[f] for f in r.faces if f in now)) for b in bodies for r in b.roots)))


def nothing_shared(a: Any, b: Any) -> bool:
    """Si el sólido exacto dice que dos formas no comparten volumen. Es un solo cálculo: hace falta otra prueba al lado, como sus mallas."""
    if hasattr(a, "manifold") or hasattr(b, "manifold"):
        return False
    got = build._boolean("keep", a, [b], 0.0)
    return got is not None and not got.solids()


def moved(body: Body, t: Any) -> Body:
    """Copia trasladada, girada o reflejada, con los mismos nombres."""
    job = BRepBuilderAPI_Transform(body.shape.wrapped, t, True)
    shape = Shape.cast(job.Shape())
    if abs(abs(t.ScaleFactor()) - 1) < 1e-12:  # Mover, girar o reflejar no cambia ni el volumen ni si está sana
        for what in ("_a3d_ok", "_a3d_volume"):
            if (got := solid.known(what, body.shape)) is not None:
                solid.once(what, shape, lambda _, got=got: got)
    now = {f: f for f in shape.faces()}
    m = np.array([[t.Value(i, j) for j in range(1, 5)] for i in range(1, 4)])
    roots = []
    for r in body.roots:
        faces = [Shape.cast(job.ModifiedShape(f.wrapped)) for f in r.faces]
        roots.append(Root(r.names, tuple(float(x) for x in m @ (*r.center, 1)), tuple(now[f] for f in faces if f in now)))
    whole = np.eye(4)
    whole[:3, :] = m
    sheet = body.sheet.moved(whole) if body.sheet is not None else None
    return Body(shape, tuple(roots), sheet)


def renamed(body: Body, change: Callable[[str], Iterable[str]]) -> Body:
    return Body(body.shape, tuple(replace(r, names=frozenset(x for n in r.names for x in change(n))) for r in body.roots), body.sheet)


__all__ = ["Body", "Face", "Root", "adopt", "center", "combine", "follow", "gather", "moved", "named", "nothing_shared", "renamed", "tidy", "volume"]
