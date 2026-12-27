"""Medir: distancias, ángulos, radios, áreas y longitudes entre caras, aristas, puntos, ejes y centros."""

from __future__ import annotations

import time
from typing import Any, Literal

import numpy as np
from pydantic import Field

from ...core.bus import Context, Params, command
from ...core.errors import A3DError, NotFound
from ...core.models import Document, EntityRef, Vec3
from ...core.project import new_id
from ..assembly.bounds import rotate
from .compute import TITLE, Lost, find_edge, take
from .edges import edges

Kind = Literal["auto", "distance", "angle", "radius", "area", "length", "position"]
REFS = ("Una o dos entidades. Cada una es una pieza y UNA cosa suya: `face`, `edge` o `point` (mm, local a la pieza). `use` elige qué tomar: "
        "surface = la superficie o la arista en sí; axis = su eje (cilindros, círculos, rectas); center = su centro. Para la distancia "
        "entre dos agujeros usa axis en ambos")
KINDS = ("auto = con dos, distance; con una, radius si es redonda, area si es otra cara, length si es otra arista. "
         "distance = la mínima, mm; angle = la abertura entre las dos, grados; radius = radio y diámetro")


class TakeParams(Params):
    refs: list[EntityRef] = Field(min_length=1, max_length=2, description=REFS)
    kind: Kind = Field("auto", description=KINDS)


def _targets(p: Any) -> list[str]:
    return [r.part for r in p.refs]


def _items(doc: Document) -> dict[str, dict[str, Any]]:
    return doc.ext.get("measure", {}).get("items", {})


def _get(doc: Document, mid: str) -> dict[str, Any]:
    items = _items(doc)
    if mid not in items:
        raise NotFound("measure", mid, list(items))
    return items[mid]


@command("measure.take", "Medir", targets=_targets, examples=[
    {"refs": [{"part": "p_1a2b3c4d", "face": "f_9c8b7a6d", "use": "axis"}, {"part": "p_1a2b3c4d", "face": "f_5e4f3a2b", "use": "axis"}]},
    {"refs": [{"part": "p_1a2b3c4d", "edge": "e_0f1e2d3c"}]}])
def measure(ctx: Context, p: TakeParams) -> dict[str, Any]:
    """Mide sin guardar nada, con las piezas donde están ahora. Devuelve `value` y `unit` (mm, mm2 o deg), los puntos del mundo entre los que se
    mide y `exact`: true si sale de la geometría exacta, false si es sobre una malla (STL, 3MF). La distancia es la mínima en línea recta entre
    las dos entidades; si son paralelas añade `parallel_mm`, la separación perpendicular. Los ids de caras y aristas salen de measure.entities.
    Para dejar la cota a la vista usa measure.add."""
    return take(ctx.doc, ctx.geometry, p.kind, p.refs)


class AddParams(TakeParams):
    name: str = Field("", max_length=80, description="Nombre corto; vacío = se pone solo")


@command("measure.add", "Guardar medida", kind="edit", targets=_targets, examples=[
    {"name": "Entre ejes", "refs": [{"part": "p_1a2b3c4d", "face": "f_9c8b7a6d", "use": "axis"}, {"part": "p_1a2b3c4d", "face": "f_5e4f3a2b", "use": "axis"}]}])
def add(ctx: Context, p: AddParams) -> dict[str, Any]:
    """Mide y deja la cota dibujada en la escena y guardada en el proyecto. Se recalcula sola cuando las piezas se mueven; si la cara o la
    arista desaparece, la medida se conserva marcada como perdida (`status` = lost). Se puede deshacer."""
    result = take(ctx.doc, ctx.geometry, p.kind, p.refs)
    items = dict(_items(ctx.doc))
    if len(items) >= 500:
        raise A3DError("too_many", "Hay 500 medidas guardadas. Borra alguna antes de añadir más.")
    names = {m["name"] for m in items.values()}
    base = "Diámetro" if result["kind"] == "radius" else TITLE[result["kind"]]
    name = p.name.strip() or next(f"{base} {n}" for n in range(1, len(items) + 2) if f"{base} {n}" not in names)
    snaps = []
    for r in p.refs:
        e = find_edge(ctx.geometry, ctx.part(r.part).geometry, r.edge) if r.edge else None
        snaps.append(e.snap() if e else None)
    mid = new_id("m")
    items[mid] = {"id": mid, "name": name, "kind": result["kind"], "refs": [r.model_dump() for r in p.refs], "snaps": snaps,
                  "last": {"value": result["value"], "unit": result["unit"], "of": result["of"]}, "visible": True,
                  "author": "agent" if ctx.actor == "agent" else "human", "created": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
    ctx.doc.ext["measure"] = {**ctx.doc.ext.get("measure", {}), "items": items}
    return {"id": mid, "name": name, "status": "ok", **result}


@command("measure.list", "Ver medidas")
def list_(ctx: Context) -> dict[str, Any]:
    """Medidas guardadas, calculadas con las piezas donde están ahora. `status` = lost si ya no existe algo de lo que medían: `why` dice qué y
    `last` es el último valor que tuvo."""
    out = []
    for m in _items(ctx.doc).values():
        item = {k: m[k] for k in ("id", "name", "visible", "author")}
        try:
            refs = [EntityRef.model_validate(r) for r in m["refs"]]
            item |= {"status": "ok", "refs": m["refs"], **take(ctx.doc, ctx.geometry, m["kind"], refs, m["snaps"])}
        except Lost as exc:
            item |= {"status": "lost", "refs": m["refs"], "kind": m["kind"], "why": exc.message, "last": m["last"], "of": m["last"]["of"]}
        except A3DError as exc:
            item |= {"status": "lost", "refs": m["refs"], "kind": m["kind"], "why": exc.message, "last": m["last"], "of": m["last"]["of"]}
        out.append(item)
    return {"measures": out, "lost": sum(x["status"] == "lost" for x in out)}


class UpdateParams(Params):
    measure: str
    name: str | None = Field(None, min_length=1, max_length=80)
    visible: bool | None = Field(None, description="Dibujar la cota en la escena")


@command("measure.update", "Editar medida", kind="edit", examples=[{"measure": "m_1a2b3c4d", "visible": False}])
def update(ctx: Context, p: UpdateParams) -> dict[str, Any]:
    """Cambia el nombre de una medida o si su cota se ve en la escena. No cambia lo que mide."""
    m = _get(ctx.doc, p.measure)
    if p.name is not None:
        m["name"] = p.name.strip() or m["name"]
    if p.visible is not None:
        m["visible"] = p.visible
    return {"id": p.measure, "name": m["name"], "visible": m["visible"]}


class DeleteParams(Params):
    measures: list[str] = Field(description="Ids; vacío = todas")


@command("measure.delete", "Borrar medidas", kind="edit", examples=[{"measures": ["m_1a2b3c4d"]}])
def delete(ctx: Context, p: DeleteParams) -> dict[str, Any]:
    """Borra medidas guardadas. Se puede deshacer."""
    for mid in p.measures:
        _get(ctx.doc, mid)
    items = _items(ctx.doc)
    gone = p.measures or list(items)
    ctx.doc.ext["measure"] = {**ctx.doc.ext.get("measure", {}), "items": {k: v for k, v in items.items() if k not in gone}}
    return {"deleted": len(set(gone))}


def _middle(f: Any) -> Any:
    """En lo que tiene eje, el punto del eje: el que sirve para poner ahí un tornillo. La cara guarda uno de su pared."""
    if f.kind in ("cylinder", "cone") and f.axis and f.axis_origin:
        a, o = np.array(f.axis), np.array(f.axis_origin)
        return o + a * float((np.array(f.center) - o) @ a)
    return f.axis_origin if f.kind in ("sphere", "torus") and f.axis_origin else f.center


class EntitiesParams(Params):
    part: str
    what: Literal["faces", "edges", "both"] = "both"
    kinds: list[str] = Field([], description="Solo estos tipos: plane, cylinder, cone, sphere, torus, bspline; line, circle, ellipse, curve")
    near: Vec3 | None = Field(None, description="Ordena por cercanía a este punto del mundo, mm")
    limit: int = Field(60, ge=1, le=400)


@command("measure.entities", "Listar caras y aristas", targets=lambda p: [p.part], examples=[{"part": "p_1a2b3c4d", "kinds": ["cylinder", "circle"]}])
def entities(ctx: Context, p: EntitiesParams) -> dict[str, Any]:
    """Caras y aristas de una pieza que se pueden medir, con su id, tipo, tamaño y dónde están ahora en el mundo (mm). De mayor a menor, o por
    cercanía si das `near`. `center` de un agujero, un cilindro o un cono está en su eje. Con estos ids se llama a measure.take, measure.add y a las notas."""
    part = ctx.part(p.part)
    g, offset = ctx.doc.geometries[part.geometry], np.array(part.pose.position)
    at = lambda v: [round(float(x), 4) + 0.0 for x in rotate(part.pose.quat, np.array(v, float)) + offset]  # noqa: E731
    way = lambda v: [round(float(x), 4) + 0.0 for x in rotate(part.pose.quat, np.array(v, float))]  # noqa: E731
    out: list[tuple[float, dict[str, Any]]] = []
    if p.what != "edges":
        for f in g.faces:
            row: dict[str, Any] = {"face": f.id, "kind": f.kind, "area_mm2": round(f.area, 4), "center": at(_middle(f))}
            if f.kind == "plane" and f.normal:
                row["normal"] = way(f.normal)
            if f.axis:
                row["axis"] = way(f.axis)
            if f.radius:
                row["diameter_mm"] = round(f.radius * 2, 4)
            out.append((f.area**0.5, row))
    if p.what != "faces":
        for e in edges(ctx.geometry, part.geometry).values():
            row = {"edge": e.id, "kind": e.kind, "length_mm": round(e.length, 4), "center": at(e.center if e.center is not None else e.mid)}
            if e.axis is not None:
                row["axis" if e.kind == "circle" else "direction"] = way(e.axis)
            if e.radius:
                row["diameter_mm"] = round(e.radius * 2, 4)
            out.append((e.length, row))
    rows = [x for x in out if not p.kinds or x[1]["kind"] in p.kinds]
    rows.sort(key=(lambda x: float(np.linalg.norm(np.array(x[1]["center"]) - np.array(p.near)))) if p.near else (lambda x: -x[0]))
    return {"part": p.part, "exact": g.source == "brep", "total": len(rows), "entities": [x[1] for x in rows[: p.limit]]}


def setup(runtime: Any) -> None:
    from fastapi import APIRouter

    global router
    router = APIRouter()

    @router.get("/edges/{gid}")
    def table(gid: str) -> list[dict[str, Any]]:
        """Aristas en coordenadas locales, para señalarlas en el visor."""
        flat = lambda v: None if v is None else [round(float(x), 5) for x in np.ravel(v)]  # noqa: E731
        return [{"id": e.id, "kind": e.kind, "line": flat(e.line), "center": flat(e.center), "closed": e.closed} for e in edges(runtime.project.geometry, gid).values()]

    runtime.routers["measure"] = router
