"""Versiones del proyecto: historial con nombre, comparación y vuelta atrás. Viajan dentro del .a3d."""

from __future__ import annotations

import math
from datetime import UTC, datetime
from typing import Any

from pydantic import Field

from ...core.bus import Context, Params, command
from ...core.errors import A3DError, NotFound
from ...core.models import Document, Part
from ...core.project import Version, clone_document, keep_plan, new_id

CURRENT = "actual"
MAX_AUTO, MAX_NAMED = 20, 100


def _get(ctx: Context, vid: str) -> Version:
    versions = ctx.app.project.versions
    if vid not in versions:
        raise A3DError("version_not_found", f"No existe la versión «{vid}».", status=404, hint="Consulta los ids con versions.list.",
                       details={"known": list(versions)[-50:]})
    return versions[vid]


def _doc(ctx: Context, vid: str) -> tuple[str, Document]:
    if vid == CURRENT:
        return "Ahora", ctx.app.project.document
    v = _get(ctx, vid)
    return v.name, v.document


def _row(v: Version) -> dict[str, Any]:
    return {**v.model_dump(exclude={"document"}), "parts": len(v.document.parts), "joints": len(v.document.joints), "steps": len(v.document.steps)}


def _changed(ctx: Context) -> None:
    ctx.app.project.touch()
    ctx.app.publish_project(ctx.actor)
    ctx.emit("versions.changed")


def store(ctx: Context, name: str, note: str = "", *, auto: bool = False) -> Version:
    versions = ctx.app.project.versions
    v = Version(id=new_id("v"), name=name, note=note, auto=auto, author=ctx.actor, document=ctx.app.project.document,
                created=datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%S.%fZ"))
    versions[v.id] = v
    for old in [k for k, x in versions.items() if x.auto][:-MAX_AUTO]:
        del versions[old]
    return v


def autosave(ctx: Context) -> None:
    """Lo llama project.save: cada guardado con cambios deja una versión automática."""
    project = ctx.app.project
    last = next(reversed(project.versions.values()), None)
    if project.document.parts and (last is None or last.document != project.document):
        store(ctx, "Guardado", auto=True)
        ctx.emit("versions.changed")


class SaveParams(Params):
    name: str = Field(min_length=1, max_length=80, description="Qué tiene de particular, por ejemplo «Base de 14 mm»")
    note: str = Field("", max_length=1000, description="Por qué se guarda o qué se probó")


@command("versions.save", "Guardar versión", kind="control", examples=[{"name": "Base de 14 mm", "note": "Antes de aligerar"}])
def save(ctx: Context, p: SaveParams) -> dict[str, Any]:
    """Guarda una copia con nombre del proyecto entero. No se pierde al deshacer ni al cerrar, siempre que después se guarde el proyecto con project.save.

    Úsala antes de un cambio importante y al alcanzar un resultado que merezca la pena. Para una prueba rápida basta project.checkpoint.
    """
    named = sum(not v.auto for v in ctx.app.project.versions.values())
    if named >= MAX_NAMED:
        raise A3DError("too_many_versions", f"Ya hay {MAX_NAMED} versiones con nombre.", hint="Borra las que no sirvan con versions.delete.")
    v = store(ctx, p.name.strip() or "Versión", p.note.strip())
    _changed(ctx)
    return _row(v)


@command("versions.list", "Listar versiones")
def list_(ctx: Context) -> list[dict[str, Any]]:
    """Versiones guardadas, la más reciente primero. `auto` = creada sola al guardar el proyecto; de esas se conservan las 20 últimas."""
    return [_row(v) for v in reversed(ctx.app.project.versions.values())]


class VersionParams(Params):
    version: str = Field(description="Id de versión, por ejemplo v_1a2b3c4d")


@command("versions.restore", "Restaurar versión", kind="edit", examples=[{"version": "v_1a2b3c4d"}])
def restore(ctx: Context, p: VersionParams) -> dict[str, Any]:
    """Devuelve el proyecto al contenido de una versión. Es un cambio más: project.undo lo revierte y el resto de versiones se conservan."""
    v = _get(ctx, p.version)
    ctx.label = f"Restaurar «{v.name}»"
    out = compare_docs(ctx.doc, v.document)
    copy = keep_plan(clone_document(v.document), ctx.doc)
    for field in type(copy).model_fields:
        if field != "id":
            setattr(ctx.doc, field, getattr(copy, field))
    # La comparación deja de tener sentido: lo de ahora ya es esa versión.
    ctx.session.ext = {k: x for k, x in ctx.session.ext.items() if k != "versions"}
    return {"restored": v.name, "summary": out["summary"]}


class RenameParams(VersionParams):
    name: str | None = Field(None, min_length=1, max_length=80)
    note: str | None = Field(None, max_length=1000)


@command("versions.edit", "Editar versión", kind="control")
def edit(ctx: Context, p: RenameParams) -> dict[str, Any]:
    """Cambia el nombre o la nota de una versión. Ponerle nombre a una automática hace que se conserve."""
    v = _get(ctx, p.version)
    if p.name is not None:
        v.name, v.auto = p.name.strip() or v.name, False
    if p.note is not None:
        v.note = p.note.strip()
    _changed(ctx)
    return _row(v)


@command("versions.delete", "Borrar versión", kind="control", confirm="Borrar una versión no se puede deshacer. ¿La borro?")
def delete(ctx: Context, p: VersionParams) -> dict[str, Any]:
    """Borra una versión para siempre. No afecta al proyecto actual."""
    v = _get(ctx, p.version)
    del ctx.app.project.versions[p.version]
    if (ctx.session.ext.get("versions") or {}).get("base") == p.version:
        ctx.app.bus.execute("versions.show", {"version": None}, actor=ctx.actor)
    _changed(ctx)
    return {"deleted": v.name}


# --- Comparar ----------------------------------------------------------------------------------


def _mass(doc: Document, part: Part) -> float | None:
    density = part.density or (doc.materials[part.material].density if part.material else None)
    return doc.geometries[part.geometry].volume * 1e-9 * density if density else None


def _moved(a: Part, b: Part) -> tuple[float, float]:
    dot = min(1.0, abs(sum(x * y for x, y in zip(a.pose.quat, b.pose.quat, strict=True))))
    return math.dist(a.pose.position, b.pose.position), math.degrees(2 * math.acos(dot))


def _part_changes(old: Document, new: Document, a: Part, b: Part) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    if a.geometry != b.geometry:
        ga, gb = old.geometries[a.geometry], new.geometries[b.geometry]
        size = [[round(h - lo, 3) for lo, h in zip(g.bbox_min, g.bbox_max, strict=True)] for g in (ga, gb)]
        out.append({"what": "shape", "size": size, "volume": [round(ga.volume, 3), round(gb.volume, 3)]})
    mm, deg = _moved(a, b)
    if mm > 1e-4 or deg > 1e-3:
        out.append({"what": "moved", "mm": round(mm, 4), "deg": round(deg, 3)})
    for what in ("name", "material", "density", "color", "finish", "visible", "supply", "purchase"):
        if getattr(a, what) != getattr(b, what):
            out.append({"what": what, "from": getattr(a, what), "to": getattr(b, what)})
    return out


def _section(old: dict[str, Any], new: dict[str, Any], name: Any) -> dict[str, list[str]]:
    return {"added": [name(v) for k, v in new.items() if k not in old], "removed": [name(v) for k, v in old.items() if k not in new],
            "changed": [name(v) for k, v in new.items() if k in old and old[k] != v]}


def compare_docs(old: Document, new: Document) -> dict[str, Any]:
    ids = [k for k in new.parts if k in old.parts]
    changed = [{"part": k, "name": new.parts[k].name, "changes": c} for k in ids if (c := _part_changes(old, new, old.parts[k], new.parts[k]))]
    added = [{"part": k, "name": p.name} for k, p in new.parts.items() if k not in old.parts]
    removed = [{"part": k, "name": p.name} for k, p in old.parts.items() if k not in new.parts]
    masses = [[_mass(d, p) for p in d.parts.values()] for d in (old, new)]
    others = {
        "joints": _section(old.joints, new.joints, lambda v: v.name), "materials": _section(old.materials, new.materials, lambda v: v.name),
        "steps": _section({s.id: s for s in old.steps}, {s.id: s for s in new.steps}, lambda v: v.title),
        "annotations": _section(old.annotations, new.annotations, lambda v: v.text[:80]), "cables": _section(old.cables, new.cables, lambda v: v.name),
        "couplings": _section(old.couplings, new.couplings, lambda v: v.name),
    }
    order = [s.id for s in old.steps if s.id in {x.id for x in new.steps}] != [s.id for s in new.steps if s.id in {x.id for x in old.steps}]
    others = {k: v for k, v in others.items() if any(v.values())}
    count = {"added": len(added), "removed": len(removed), "changed": len(changed), "other": sum(len(x) for v in others.values() for x in v.values())}
    return {
        "summary": {**count, "same": not any(count.values()) and not order and old.ext == new.ext and old.name == new.name},
        "added": added, "removed": removed, "changed": changed, **others, "steps_reordered": order,
        "settings_changed": sorted(k for k in {*old.ext, *new.ext} if old.ext.get(k) != new.ext.get(k)),
        "mass_kg": [round(sum(x for x in m if x is not None), 6) for m in masses],
        "parts_without_mass": [sum(x is None for x in m) for m in masses],
    }


class CompareParams(Params):
    base: str = Field(description="Versión de partida")
    against: str = Field(CURRENT, description="Versión con la que se compara; «actual» = el proyecto como está ahora")


@command("versions.compare", "Comparar versiones", examples=[{"base": "v_1a2b3c4d"}, {"base": "v_1a2b3c4d", "against": "v_5e6f7a8b"}])
def compare(ctx: Context, p: CompareParams) -> dict[str, Any]:
    """Diferencias de `base` a `against`: piezas añadidas, quitadas y cambiadas (forma, posición, material…), juntas, pasos y masa total.

    Las piezas se emparejan por id. Si se reimportó un STEP como proyecto nuevo, los ids cambian y todo saldrá como añadido y quitado.
    `mass_kg` es [base, against] y no cuenta las piezas sin material (`parts_without_mass`). Para verlo en 3D usa versions.show.
    """
    (a, old), (b, new) = _doc(ctx, p.base), _doc(ctx, p.against)
    return {"base": a, "against": b, **compare_docs(old, new)}


class ShowParams(Params):
    version: str | None = Field(description="Versión que se superpone a la actual; null cierra la comparación")
    blend: float = Field(0.5, ge=0, le=1, description="0 = solo la versión, 1 = solo lo actual, 0.5 = ambas")


@command("versions.show", "Comparar en 3D", kind="session", examples=[{"version": "v_1a2b3c4d"}, {"version": None}])
def show(ctx: Context, p: ShowParams) -> dict[str, Any]:
    """Superpone una versión al proyecto actual en el visor. Las piezas iguales se atenúan; lo quitado, lo añadido y lo cambiado se distingue por color.

    Rojo: solo estaba en la versión. Verde: es nuevo. Ámbar: dónde o cómo era lo que cambió. Cambia al banco Ensamblar.
    Mira el resultado con agent.look y ciérralo con version = null al terminar.
    """
    ext = {k: v for k, v in ctx.session.ext.items() if k != "versions"}
    if p.version is None:
        ctx.session.ext = ext
        return {"showing": None}
    v = _get(ctx, p.version)
    ctx.session.ext = {**ext, "versions": {"base": v.id, "blend": p.blend}}
    ctx.session.mode = "assemble"  # Los demás bancos dibujan lo suyo sobre las piezas.
    return {"showing": v.name, "summary": compare_docs(v.document, ctx.doc)["summary"]}


# --- Lectura para el visor ----------------------------------------------------------------------


def setup(runtime: Any) -> None:
    from fastapi import APIRouter

    router = APIRouter()

    @router.get("/{vid}/parts")
    def parts(vid: str) -> dict[str, Any]:
        with runtime.bus.lock:
            v = runtime.project.versions.get(vid)
            if v is None:
                raise NotFound("version", vid, list(runtime.project.versions))
            now = runtime.project.document
            diff = compare_docs(v.document, now)
            return {"name": v.name, "parts": {k: {"geometry": p.geometry, "pose": p.pose.model_dump(), "name": p.name, "visible": p.visible}
                                              for k, p in v.document.parts.items()},
                    "added": [x["part"] for x in diff["added"]], "removed": [x["part"] for x in diff["removed"]],
                    # Solo lo que se ve distinto: cambiar un nombre no mueve nada en la escena.
                    # Mismo sitio y forma, otro material o color: no hay nada de antes que dibujar encima, pero sí algo que señalar.
                    "altered": [x["part"] for x in diff["changed"] if all(c["what"] not in ("shape", "moved") for c in x["changes"])],
                    "changed": [x["part"] for x in diff["changed"] if any(c["what"] in ("shape", "moved") for c in x["changes"])]}

    runtime.routers["versions"] = router
