"""Cableado físico: por dónde va cada cable o manguera, cuánto mide y si cabe. No describe conexiones eléctricas."""

from __future__ import annotations

from typing import Any, Literal

import numpy as np
from pydantic import Field

from ...core.bus import Context, Params, command
from ...core.errors import A3DError, NotFound
from ...core.models import Anchor, Cable, CablePoint, Document, Step, Vec3
from ...core.project import new_id
from ..motion.kinematics import inverse, pose_matrix
from . import path
from .check import NOTE, check, crossings, facts, overlaps

Kind = Literal["cable", "hose", "tube"]
NAMES = {"cable": "Cable", "hose": "Manguera", "tube": "Tubo"}
USUAL = {"cable": 4.0, "hose": 6.0, "tube": 6.0}  # Radio mínimo supuesto, en diámetros. Se marca siempre como supuesto.


class PointIn(Params):
    """Un punto del recorrido, pegado a una pieza para seguirla cuando se mueva."""

    part: str | None = Field(None, description="Pieza a la que va pegado; vacío = fijo en el mundo")
    point: Vec3 | None = Field(None, description="mm, en los ejes propios de la pieza. Alternativa: `at`, o solo `face` para usar su centro")
    at: Vec3 | None = Field(None, description="mm, en el mundo, con la pieza donde está ahora")
    face: str | None = Field(None, description="Cara sobre la que está")
    rest: bool = Field(False, description="El punto está sobre la superficie: se levanta medio diámetro para que el cable quede apoyado y no enterrado")
    clamp: bool = Field(False, description="Hay una sujeción: por ahí el cable no corre")
    name: str = Field("", max_length=80)


def _get(doc: Document, cid: str) -> Cable:
    if cid not in doc.cables:
        raise NotFound("cable", cid, list(doc.cables))
    return doc.cables[cid]


def _normal(ctx: Context, gid: str, p: np.ndarray, face: str | None) -> np.ndarray:
    """Normal exterior del triángulo más cercano a un punto de la superficie."""
    mesh = ctx.geometry.mesh(gid)
    tri = mesh.triangles
    if face:
        tri = next((tri[a // 3 : (a + n) // 3] for f, a, n in mesh.faces if f == face and n), tri)
    a, b, c = (mesh.positions[tri[:, k]].astype(float) for k in range(3))
    n = np.cross(b - a, c - a)
    size = np.linalg.norm(n, axis=1)
    ok = size > 1e-12
    a, b, c, n = a[ok], b[ok], c[ok], n[ok] / size[ok, None]
    # Punto más cercano de cada triángulo: la proyección si cae dentro; si no, el de su borde.
    flat = p - ((p - a) * n).sum(axis=1)[:, None] * n
    inside = np.all([(np.cross(q - o, flat - o) * n).sum(axis=1) >= -1e-9 for o, q in ((a, b), (b, c), (c, a))], axis=0)
    edge = np.full(len(a), np.inf)
    for o, q in ((a, b), (b, c), (c, a)):
        e = q - o
        k = np.clip(((p - o) * e).sum(axis=1) / (e * e).sum(axis=1), 0, 1)
        edge = np.minimum(edge, np.linalg.norm(o + k[:, None] * e - p, axis=1))
    far = np.where(inside, np.linalg.norm(flat - p, axis=1), edge)
    return n[int(np.argmin(far))]


def _point(ctx: Context, p: PointIn, diameter: float) -> CablePoint:
    if p.part is None:
        spot = p.at or p.point
        if spot is None or p.face:
            raise A3DError("point_missing", "A un punto le falta su sitio.", hint="Da `part` con `point`, `at` o `face`, o solo `at` para un punto fijo en el mundo.")
        return CablePoint(anchor=Anchor(point=spot), clamp=p.clamp, name=p.name.strip())
    part = ctx.part(p.part)
    g = ctx.doc.geometries[part.geometry]
    face = next((f for f in g.faces if f.id == p.face), None) if p.face else None
    if p.face and face is None:
        raise NotFound("face", p.face, [f.id for f in g.faces])
    if p.at is not None:
        m = inverse(pose_matrix(part.pose))
        spot = m[:3, :3] @ np.array(p.at) + m[:3, 3]
    elif p.point is not None:
        spot = np.array(p.point, float)
    elif face:
        spot = np.array(face.center, float)
    else:
        raise A3DError("point_missing", f"Falta el sitio del punto en «{part.name}».", hint="Da `point`, `at` o `face`.")
    if p.rest:
        spot = spot + _normal(ctx, g.id, spot, p.face) * diameter / 2
    return CablePoint(anchor=Anchor(part=part.id, face=p.face, point=tuple(round(float(v), 4) for v in spot)), clamp=p.clamp, name=p.name.strip())


def _solid(ctx: Context, c: Cable) -> None:
    """Las leyes de los cables: por una parte sólida no se pasa, y dos cables no ocupan el mismo sitio."""
    line = path.of(ctx.doc, c)
    if line is None or path.lost(ctx.doc, c):
        return
    hits = crossings(ctx.doc, ctx.geometry, c, line)
    if hits:
        x = hits[0]
        raise A3DError("cable_through_part", f"«{c.name}» no puede atravesar «{x['part_name']}»: ahí la pieza es sólida.",
                       hint="Rodéala con más puntos, pásalo por un agujero o ábrele uno. Manda el recorrido entero en `points`; lay_circuit lo busca solo.",
                       details={"crosses": [{k: h[k] for k in ("part", "part_name", "at", "from_mm", "to_mm")} for h in hits[:5]]})
    over = overlaps(ctx.doc, c, line)
    if over:
        raise A3DError("cable_overlap", f"«{c.name}» no puede meterse dentro de «{over[0]['cable_name']}».", hint="Sepáralos para que vayan lado a lado, o haz que compartan la punta si es un empalme.",
                       details={"overlaps": [{k: h[k] for k in ("cable", "cable_name", "at", "depth_mm")} for h in over[:5]]})


def _assumed(doc: Document) -> list[str]:
    return [c for c in doc.ext.get("cables", {}).get("assumed_radius", []) if c in doc.cables]


def _mark(doc: Document, cid: str, assumed: bool) -> None:
    left = [c for c in _assumed(doc) if c != cid] + ([cid] if assumed else [])
    if left or "cables" in doc.ext:
        doc.ext["cables"] = {**doc.ext.get("cables", {}), "assumed_radius": left}


def _step_of(doc: Document, cid: str) -> Step | None:
    return next((s for s in doc.steps if cid in s.cables), None)


def describe(ctx: Context, c: Cable) -> dict[str, Any]:
    doc, step = ctx.doc, _step_of(ctx.doc, c.id)
    points = []
    for i, p in enumerate(c.points):
        at = path.place(doc, p)
        points.append({"index": i, "part": p.anchor.part, "part_name": doc.parts[p.anchor.part].name if p.anchor.part in doc.parts else None, "point": p.anchor.point,
                       "at": [round(float(v), 3) for v in at] if at is not None else None, "clamp": p.clamp, "name": p.name, "lost": at is None})
    return {"id": c.id, "name": c.name, "kind": c.kind, "diameter_mm": c.diameter, "min_bend_radius_mm": c.min_bend_radius, "assumed_radius": c.id in _assumed(doc),
            "slack": c.slack, "color": c.color, "spec": c.spec, "step": step.id if step else None, **facts(doc, c), "points": points}


# --- Crear y cambiar ----------------------------------------------------------------------------


class CreateParams(Params):
    points: list[PointIn] = Field(min_length=2, max_length=200, description="Del origen al destino. El cable pasa por todos con una curva suave")
    diameter: float = Field(gt=0, le=500, description="Diámetro exterior, mm")
    name: str = Field("", max_length=120)
    kind: Kind = Field("cable", description="cable, hose = manguera, tube = tubo")
    min_bend_radius: float | None = Field(None, gt=0, le=5000, description="Radio mínimo de curvatura al eje, mm, de la hoja del fabricante. Vacío = se supone (4 diámetros en cables, 6 en mangueras y tubos) y queda marcado como supuesto")
    slack: float = Field(0.05, ge=0, le=1, description="Holgura que se añade a la longitud: 0.05 = 5 %")
    color: str = Field("#2b2f33", pattern=r"^#[0-9a-fA-F]{6}$")
    spec: str = Field("", max_length=300, description="Tipo o referencia para comprarlo. No lo inventes")
    step: str | None = Field(None, description="Paso de armado en que se tiende")


@command("cables.create", "Trazar cable", kind="edit", targets=lambda p: [x.part for x in p.points if x.part], examples=[
    {"name": "Cable del motor", "diameter": 5, "min_bend_radius": 25, "points": [
        {"part": "p_1a2b3c4d", "face": "f_11aa22bb"}, {"part": "p_5e6f7a8b", "at": [40, 0, 62], "rest": True, "clamp": True}, {"part": "p_9c0d1e2f", "point": [0, 0, 8]}]}])
def create(ctx: Context, p: CreateParams) -> dict[str, Any]:
    """Traza un cable, una manguera o un tubo por puntos pegados a las piezas: las sigue cuando se mueven. Es solo el recorrido físico, sin conexiones
    eléctricas. No puede atravesar una parte sólida: rodéala o pásalo por un hueco. Tampoco meterse en otro cable: van lado a lado o comparten la punta. Los ids de cara están en project.get_state con faces=true. Devuelve longitud y radio menor (mm), calculados, y el largo de corte con holgura.
    Después usa cables.check: dice si se dobla de más, atraviesa una pieza o alguna junta lo estira."""
    cid = new_id("c")
    n = sum(c.kind == p.kind for c in ctx.doc.cables.values()) + 1
    cable = Cable(id=cid, name=p.name.strip() or f"{NAMES[p.kind]} {n}", kind=p.kind, diameter=p.diameter, min_bend_radius=p.min_bend_radius or USUAL[p.kind] * p.diameter,
                  points=[_point(ctx, x, p.diameter) for x in p.points], slack=p.slack, color=p.color, spec=p.spec.strip())
    if path.of(ctx.doc, cable) is None:
        raise A3DError("cable_short", "Todos los puntos están en el mismo sitio.", hint="Separa el origen y el destino.")
    _solid(ctx, cable)
    ctx.doc.cables[cid] = cable
    _mark(ctx.doc, cid, p.min_bend_radius is None)
    if p.step:
        _lay(ctx, cid, p.step)
    return describe(ctx, cable)


class UpdateParams(Params):
    cable: str
    name: str | None = Field(None, min_length=1, max_length=120)
    kind: Kind | None = None
    diameter: float | None = Field(None, gt=0, le=500, description="mm")
    min_bend_radius: float | None = Field(None, gt=0, le=5000, description="mm")
    slack: float | None = Field(None, ge=0, le=1, description="0.05 = 5 %")
    color: str | None = Field(None, pattern=r"^#[0-9a-fA-F]{6}$")
    spec: str | None = Field(None, max_length=300)
    points: list[PointIn] | None = Field(None, min_length=2, max_length=200, description="Sustituye el recorrido entero")


@command("cables.update", "Editar cable", kind="edit", examples=[{"cable": "c_1a2b3c4d", "min_bend_radius": 30, "slack": 0.1}])
def update(ctx: Context, p: UpdateParams) -> dict[str, Any]:
    """Cambia solo los campos enviados de un cable. Para tocar un punto suelto usa cables.set_point."""
    c = _get(ctx.doc, p.cable)
    data = {k: getattr(p, k) for k in p.model_fields_set - {"cable", "points"} if getattr(p, k) is not None}
    new = Cable.model_validate({**c.model_dump(), **data})
    if p.points:
        new.points = [_point(ctx, x, new.diameter) for x in p.points]
    if p.points or new.diameter > c.diameter:
        _solid(ctx, new)
    ctx.doc.cables[c.id] = new
    if p.min_bend_radius is not None:
        _mark(ctx.doc, c.id, False)
    return describe(ctx, new)


class PointParams(PointIn):
    cable: str
    index: int = Field(ge=0, description="Punto, desde 0")


def _index(c: Cable, i: int) -> int:
    if i >= len(c.points):
        raise A3DError("point_not_found", f"«{c.name}» tiene {len(c.points)} puntos.", status=404, hint=f"El último es el {len(c.points) - 1}.")
    return i


@command("cables.set_point", "Mover punto del cable", kind="edit", targets=lambda p: [p.part] if p.part else [], examples=[
    {"cable": "c_1a2b3c4d", "index": 1, "at": [40, 0, 70]}, {"cable": "c_1a2b3c4d", "index": 1, "clamp": True}])
def set_point(ctx: Context, p: PointParams) -> dict[str, Any]:
    """Cambia un punto: lo lleva a otro sitio (`at`, `point` o `face`), a otra pieza (`part`), o solo pone o quita su sujeción (`clamp`) o su nombre.
    Lo que no se envía no cambia; sin `part`, sigue en la suya. `part` null con `at` lo deja fijo en el mundo."""
    c = _get(ctx.doc, p.cable)
    i, sent = _index(c, p.index), p.model_fields_set
    old = c.points[i]
    new = old.model_copy(deep=True)
    if sent & {"point", "at", "face", "part"}:
        data = p.model_dump(include=set(PointIn.model_fields))
        if "part" not in sent:
            data["part"] = old.anchor.part
            if data["part"] is not None and data["part"] not in ctx.doc.parts:
                raise A3DError("point_lost", f"El punto {i + 1} perdió su pieza.", hint="Indica en `part` a cuál va ahora.")
        new = _point(ctx, PointIn.model_validate(data), c.diameter)
    c.points[i] = new.model_copy(update={"clamp": p.clamp if "clamp" in sent else old.clamp, "name": p.name.strip() if "name" in sent else old.name})
    if sent & {"point", "at", "face", "part"}:
        _solid(ctx, c)
    return describe(ctx, c)


class AddPointParams(PointIn):
    cable: str
    index: int | None = Field(None, ge=0, description="Posición que ocupará, desde 0. Vacío = entre los dos puntos más cercanos")


@command("cables.add_point", "Añadir punto al cable", kind="edit", targets=lambda p: [p.part] if p.part else [], examples=[
    {"cable": "c_1a2b3c4d", "part": "p_5e6f7a8b", "at": [20, 10, 62], "rest": True}])
def add_point(ctx: Context, p: AddPointParams) -> dict[str, Any]:
    """Añade un punto por el que pasa el cable, por ejemplo para rodear una pieza o apoyarlo en ella."""
    c = _get(ctx.doc, p.cable)
    if len(c.points) >= 200:
        raise A3DError("too_many", "El cable ya tiene 200 puntos, el máximo.")
    new = _point(ctx, PointIn.model_validate(p.model_dump(include=set(PointIn.model_fields))), c.diameter)
    c.points.insert(min(p.index, len(c.points)) if p.index is not None else _between(ctx.doc, c, new), new)
    _solid(ctx, c)
    return describe(ctx, c)


def _between(doc: Document, c: Cable, new: CablePoint) -> int:
    """Donde menos alarga el cable, sin cambiar los extremos."""
    at, spots = path.place(doc, new), [path.place(doc, x) for x in c.points]
    costs = [(float(np.linalg.norm(a - at) + np.linalg.norm(b - at) - np.linalg.norm(a - b)), i + 1) for i, (a, b) in enumerate(zip(spots, spots[1:], strict=False)) if a is not None and b is not None]
    return min(costs)[1] if costs else len(c.points) - 1


class RemovePointParams(Params):
    cable: str
    index: int = Field(ge=0, description="Punto, desde 0")


@command("cables.remove_point", "Quitar punto del cable", kind="edit", examples=[{"cable": "c_1a2b3c4d", "index": 2}])
def remove_point(ctx: Context, p: RemovePointParams) -> dict[str, Any]:
    """Quita un punto del recorrido. Tienen que quedar al menos dos."""
    c = _get(ctx.doc, p.cable)
    i = _index(c, p.index)
    if len(c.points) <= 2:
        raise A3DError("cable_short", "Un cable necesita al menos dos puntos.", hint="Mueve el punto o borra el cable.")
    del c.points[i]
    _solid(ctx, c)
    return describe(ctx, c)


class DeleteParams(Params):
    cables: list[str] = Field(min_length=1)


@command("cables.delete", "Borrar cable", kind="edit", examples=[{"cables": ["c_1a2b3c4d"]}])
def delete(ctx: Context, p: DeleteParams) -> dict[str, Any]:
    """Borra cables y los quita de sus pasos. Un paso que solo tendía ese cable también se borra. Se puede deshacer."""
    gone = {_get(ctx.doc, c).id for c in p.cables}
    for s in ctx.doc.steps:
        s.cables = [c for c in s.cables if c not in gone]
    ctx.doc.steps = [s for s in ctx.doc.steps if s.parts or s.cables]
    for c in gone:
        del ctx.doc.cables[c]
        _mark(ctx.doc, c, False)
    return {"deleted": len(gone)}


# --- En qué paso se tiende ----------------------------------------------------------------------


def _lay(ctx: Context, cid: str, sid: str | None) -> None:
    ids = {s.id for s in ctx.doc.steps}
    if sid is not None and sid not in ids:
        raise NotFound("step", sid, list(ids))
    for s in ctx.doc.steps:
        s.cables = [c for c in s.cables if c != cid]
        if s.id == sid:
            s.cables = [*s.cables, cid]
    ctx.doc.steps = [s for s in ctx.doc.steps if s.parts or s.cables]


class LayParams(Params):
    cable: str
    step: str | None = Field(None, description="Paso existente en que se tiende. Vacío = crea un paso propio al final")
    remove: bool = Field(False, description="Solo lo quita del paso en que está")


@command("cables.set_step", "Poner el cable en un paso", kind="edit", examples=[{"cable": "c_1a2b3c4d", "step": "s_1a2b3c4d"}, {"cable": "c_1a2b3c4d"}])
def set_step(ctx: Context, p: LayParams) -> dict[str, Any]:
    """Dice en qué paso de armado se tiende un cable: aparece en ese paso, en la animación y en la guía. Un cable está en un solo paso."""
    c = _get(ctx.doc, p.cable)
    sid = p.step
    if p.remove:
        sid = None
    elif sid is None:
        verb = {"cable": "Tiende", "hose": "Coloca", "tube": "Coloca"}[c.kind]
        step = Step(id=new_id("s"), title=f"{verb} «{c.name}»", parts=[], cables=[], duration=2.0)
        ctx.doc.steps.append(step)
        for s in ctx.doc.steps:
            s.cables = [x for x in s.cables if x != c.id]
        step.cables = [c.id]
        ctx.doc.steps = [s for s in ctx.doc.steps if s.parts or s.cables]
        return {"cable": c.id, "step": step.id}
    _lay(ctx, c.id, sid)
    return {"cable": c.id, "step": sid}


# --- Todo el cableado de un circuito -------------------------------------------------------------


class CircuitParams(Params):
    wires: list[str] = Field([], description="Conexiones del circuito que se tienden. Vacío = todas las que no tienen cable")
    diameter: float = Field(1.5, gt=0.3, le=10, description="Diámetro exterior, mm")
    slack: float = Field(0.08, ge=0, le=1, description="Holgura mínima; donde una junta lo estira, se sube sola")
    steps: bool = Field(True, description="Los reparte en pasos de armado, uno por cada par de componentes")
    after: str | None = Field(None, description="Paso tras el que van. Vacío = cuando ya están todos los componentes atornillados")
    redo: bool = Field(False, description="Rehace también los que ya estaban tendidos")


@command("cables.lay_circuit", "Cablear el circuito", kind="edit", job=True, examples=[{}, {"wires": ["w1", "w2"]}])
def lay_circuit(ctx: Context, p: CircuitParams) -> dict[str, Any]:
    """Tiende los cables de verdad de las conexiones del circuito: salen de cada pin con su color, rodean las piezas, pasan por los huecos y van por lo más escondido.
    Los componentes tienen que ser piezas del montaje. Es un recorrido propuesto: míralo y arréglalo con set_point.
    `warnings` son los avisos de cables.check; `alone`, las que no tienen por dónde pasar: ábreles un hueco y repite."""
    from .circuit import lay

    return lay(ctx, p)


# --- Leer ---------------------------------------------------------------------------------------


@command("cables.list", "Listar cables")
def list_(ctx: Context) -> dict[str, Any]:
    """Cables con sus puntos (`at` = mm en el mundo ahora mismo), longitud actual, radio menor, largo de corte (`cut_mm`: longitud montado más holgura)
    y puntos perdidos porque se borró su pieza. Para los avisos usa cables.check."""
    return {"cables": [describe(ctx, c) for c in ctx.doc.cables.values()]}


class CheckParams(Params):
    cables: list[str] = Field([], description="Vacío = todos")


@command("cables.check", "Comprobar cables", blocking=True, examples=[{}, {"cables": ["c_1a2b3c4d"]}])
def check_(ctx: Context, p: CheckParams) -> dict[str, Any]:
    """Avisos de cada cable, del más grave al más leve, con dónde mirar (`at`, mm) y qué hacer (`fix`):
    lost = se borró la pieza de un punto; bend = se dobla por debajo de su radio mínimo; crosses = atraviesa una pieza (postura actual); overlaps = se mete dentro de otro cable;
    stretch = una junta lo estira en algún punto de su recorrido (`missing_mm`); slack = lo afloja mucho; bend_moving = una junta lo dobla de más.
    `slack_needed` es la holgura mínima para que ninguna junta lo estire (0.08 = 8 %). Que no haya avisos no garantiza que el cable aguante."""
    doc = ctx.doc
    chosen = [_get(doc, c) for c in p.cables] or list(doc.cables.values())
    out = [{"id": c.id, "name": c.name, **check(doc, ctx.geometry, c)} for c in chosen]
    return {"cables": out, "warnings": sum(len(x["warnings"]) for x in out), "note": NOTE}


class ShowParams(Params):
    cable: str


@command("cables.show", "Enseñar un cable", kind="session", examples=[{"cable": "c_1a2b3c4d"}])
def show(ctx: Context, p: ShowParams) -> dict[str, Any]:
    """Lleva al usuario al banco Ensamblar y le abre un cable, resaltado y encuadrado."""
    c = _get(ctx.doc, p.cable)
    ctx.session.mode = "assemble"
    ctx.emit("cables.show", {"cable": c.id})
    return {"cable": c.id, "name": c.name}


__all__ = ["check", "facts", "path"]
