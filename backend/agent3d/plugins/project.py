"""Proyecto, historial y trabajos."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from pydantic import Field

from ..core.bus import Context, Params, command
from ..core.errors import A3DError
from ..core.project import Project, clone_document, keep_plan


class NewParams(Params):
    name: str = Field("Sin título", min_length=1, max_length=120)
    discard: bool = Field(False, description="Descartar los cambios sin guardar del proyecto abierto")


def _guard_unsaved(ctx: Context, discard: bool) -> None:
    if ctx.app.project.dirty and not discard:
        raise A3DError("unsaved_changes", "El proyecto abierto tiene cambios sin guardar.", status=409,
                       hint="Guárdalo con project.save o repite con discard=true si el usuario acepta perderlos.")


@command("project.new", "Nuevo proyecto", kind="control")
def new(ctx: Context, p: NewParams) -> dict[str, Any]:
    """Crea un proyecto vacío y cierra el actual."""
    _guard_unsaved(ctx, p.discard)
    project = Project()
    project.document.name = p.name
    ctx.app.replace_project(project, ctx.actor)
    return {"id": project.document.id}


class OpenParams(Params):
    path: str = Field(description="Archivo .a3d; relativo a la carpeta de proyectos o absoluto dentro de lo permitido")
    discard: bool = Field(False, description="Descartar los cambios sin guardar del proyecto abierto")


@command("project.open", "Abrir proyecto", kind="control", examples=[{"path": "prensa.a3d"}])
def open_(ctx: Context, p: OpenParams) -> dict[str, Any]:
    """Abre un proyecto .a3d. Devuelve un resumen de lo que contiene."""
    _guard_unsaved(ctx, p.discard)
    path = ctx.app.resolve(p.path, suffixes=(".a3d",))
    ctx.app.replace_project(Project.load(path, ctx.app.shelf), ctx.actor)
    d, damaged = ctx.app.project.document, ctx.app.project.damaged
    return {"name": d.name, "parts": len(d.parts), "joints": len(d.joints), "steps": len(d.steps),
            **({"damaged": damaged, "note": "Estos datos venían dañados y no se han cargado; lo demás está entero. El archivo no se ha tocado."} if damaged else {})}


class SaveParams(Params):
    path: str | None = Field(None, description="Destino .a3d; si falta, usa la ruta actual o el nombre del proyecto")
    overwrite: bool = Field(False, description="Permite reemplazar otro archivo que ya existe")


@command("project.save", "Guardar proyecto", kind="control")
def save(ctx: Context, p: SaveParams) -> dict[str, Any]:
    """Guarda el proyecto en un archivo .a3d. Sin `path` usa el suyo; un ejemplo de Agent3D o un proyecto nuevo se guarda como copia en la carpeta del usuario."""
    project = ctx.app.project
    if p.path:
        path = ctx.app.resolve(p.path, suffixes=(".a3d",), exists=False)
    elif project.path and project.path.is_relative_to(ctx.app.home):
        path = project.path
    else:
        # Los ejemplos del repositorio no se sobrescriben: se guarda una copia en la carpeta del usuario.
        slug = re.sub(r"[^\w\- ]+", "", project.document.name).strip() or "proyecto"
        path = ctx.app.home / "proyectos" / f"{slug}.a3d"
    if path.exists() and path != project.path and not p.overwrite:
        raise A3DError("file_exists", f"Ya existe «{path.name}».", status=409,
                       hint="Elige otro nombre o repite con overwrite=true.", details={"path": str(path)})
    from .versions import autosave

    autosave(ctx)
    project.save(path, ctx.app.shelf)
    ctx.app.publish_project(ctx.actor)
    return {"path": str(path), "bytes": path.stat().st_size}


class RecoverParams(Params):
    id: str | None = Field(None, description="Qué copia. Vacío = solo ver las que hay")
    drop: bool = Field(False, description="Borrarla en vez de abrirla. Pregunta antes al usuario")
    discard: bool = Field(False, description="Descartar los cambios sin guardar del proyecto abierto")


@command("project.recover", "Recuperar trabajo", kind="control", blocking=True, examples=[{}, {"id": "r_1a2b3c4d"}])
def recover(ctx: Context, p: RecoverParams) -> dict[str, Any]:
    """Lo que quedó sin guardar cuando Agent3D se cerró de golpe. Se abre como proyecto sin archivo: `original` es el suyo y no se toca; guárdalo con project.save."""
    rescue = ctx.app.rescue
    if p.id is None:
        return {"copies": rescue.list()}
    if p.drop:
        rescue.drop(p.id)
    else:
        _guard_unsaved(ctx, p.discard)
        about = next((c for c in rescue.list() if c["id"] == p.id), None)
        ctx.app.replace_project(rescue.load(p.id), ctx.actor)
        rescue.copy()  # La copia vieja solo se borra cuando ya hay otra
        rescue.drop(p.id)
        ctx.emit("project.recovered")
        return {**(about or {}), "copies": rescue.list()}
    ctx.emit("project.recovered")
    return {"copies": rescue.list()}


class RenameParams(Params):
    name: str = Field(min_length=1, max_length=120)


@command("project.rename", "Renombrar proyecto", kind="edit")
def rename(ctx: Context, p: RenameParams) -> dict[str, str]:
    """Cambia el nombre del proyecto."""
    ctx.doc.name = p.name.strip() or ctx.doc.name
    return {"name": ctx.doc.name}


class UndoParams(Params):
    of: str | None = Field(None, description="Con un equipo de IA: deshacer lo último de esa IA")


@command("project.undo", "Deshacer", kind="control")
def undo(ctx: Context, p: UndoParams) -> dict[str, Any]:
    """Deshace el último cambio del documento. Con varias IA a la vez, solo el último tuyo."""
    if ctx.app.project.shared:
        return {"undone": ctx.app.rewind(ctx.actor, p.of or ctx.by)}
    label, patch = ctx.app.project.undo()
    ctx.app.publish_document(patch, ctx.actor)
    return {"undone": label}


@command("project.redo", "Rehacer", kind="control")
def redo(ctx: Context) -> dict[str, Any]:
    """Rehace el último cambio deshecho."""
    if ctx.app.project.shared and not ctx.app.project._redo:
        return {"redone": ctx.app.rewind(ctx.actor, ctx.by, redo=True)}
    label, patch = ctx.app.project.redo()
    ctx.app.publish_document(patch, ctx.actor)
    return {"redone": label}


class CheckpointParams(Params):
    name: str = Field(min_length=1, max_length=80, description="Nombre corto, por ejemplo «antes de engrosar la base»")


@command("project.checkpoint", "Guardar punto de control", kind="control")
def checkpoint(ctx: Context, p: CheckpointParams) -> dict[str, Any]:
    """Recuerda el estado actual con un nombre para poder volver a él. Dura mientras el proyecto siga abierto; para conservarlo usa versions.save."""
    points = ctx.app.project.checkpoints
    points.pop(p.name, None)
    points[p.name] = ctx.app.project.document
    while len(points) > 30:
        points.pop(next(iter(points)))
    return {"checkpoints": list(points)}


@command("project.restore", "Volver a un punto de control", kind="control")
def restore(ctx: Context, p: CheckpointParams) -> dict[str, Any]:
    """Vuelve a un punto de control. Se puede deshacer, así que sirve para comparar dos variantes."""
    project = ctx.app.project
    if p.name not in project.checkpoints:
        raise A3DError("checkpoint_not_found", f"No hay un punto de control «{p.name}».", status=404,
                       details={"known": list(project.checkpoints)})
    patch = ctx.app.save(f"Volver a «{p.name}»", keep_plan(clone_document(project.checkpoints[p.name]), project.document), ctx.actor)
    return {"changed": sorted(patch)}


class StateParams(Params):
    include: list[str] = Field(
        ["parts", "joints", "steps"],
        description="Secciones: parts, groups, joints, steps, materials, geometries, annotations, cables, session, ext",
    )
    parts: list[str] | None = Field(None, description="Limitar a estas piezas")
    faces: bool = Field(False, description="Incluir las caras de cada geometría; úsalo con `parts` acotado")


@command("project.get_state", "Leer el proyecto", examples=[{}, {"include": ["parts"], "parts": ["p_1a2b3c4d"], "faces": True}])
def get_state(ctx: Context, p: StateParams) -> dict[str, Any]:
    """Lee el proyecto abierto: piezas, juntas, pasos, materiales y vista. Empieza por aquí."""
    d = ctx.doc
    valid = {"parts", "groups", "joints", "steps", "materials", "geometries", "annotations", "cables", "session", "ext"}
    if bad := set(p.include) - valid:
        raise A3DError("params_invalid", f"Secciones desconocidas: {', '.join(sorted(bad))}.", details=sorted(valid))
    out: dict[str, Any] = {"name": d.name, "revision": ctx.app.project.revision, "units": d.units.model_dump(),
                           "counts": {k: len(getattr(d, k)) for k in ("parts", "groups", "joints", "steps")}}
    chosen = [ctx.part(i) for i in p.parts] if p.parts is not None else list(d.parts.values())
    geos = {x.geometry for x in chosen}
    if lost := ctx.app.rescue.list():
        out["recoverable"] = {"copies": lost, "note": "Trabajo que no se guardó. Díselo al usuario y pregúntale si lo abre o lo descarta (project.recover)."}
    if "parts" in p.include:
        out["parts"] = [
            {**x.model_dump(exclude={"home"}), "at_home": x.pose == x.home,
             "size": [round(b - a, 4) for a, b in zip(d.geometries[x.geometry].bbox_min, d.geometries[x.geometry].bbox_max, strict=True)]}
            for x in chosen
        ]
    if "geometries" in p.include or p.faces:
        skip = set() if p.faces else {"faces"}
        out["geometries"] = [d.geometries[g].model_dump(exclude=skip) for g in sorted(geos)]
    for key in ("groups", "joints", "materials", "annotations", "cables"):
        if key in p.include:
            out[key] = [v.model_dump() for v in getattr(d, key).values()]
    if "joints" in p.include and d.couplings:
        out["couplings"] = [c.model_dump() for c in d.couplings.values()]
    if "steps" in p.include:
        out["steps"] = [s.model_dump() for s in d.steps]
    if "session" in p.include:
        out["session"] = ctx.session.model_dump()
    if "ext" in p.include:
        out["ext"] = d.ext
    return out


SIGNS = {".a3d": b"PK", ".3mf": b"PK", ".step": b"ISO-10303-21", ".stp": b"ISO-10303-21"}


def _plausible(f: Path) -> bool:
    """Una subida que no se pudo abrir se queda en el disco: sin esto volvería a ofrecerse como reciente."""
    sign = SIGNS.get(f.suffix.lower())
    try:
        with f.open("rb") as h:
            head = h.read(4096)
    except OSError:
        return False
    return bool(head) and (sign is None or sign in head)


@command("project.list_files", "Listar archivos", blocking=True)
def list_files(ctx: Context) -> list[dict[str, Any]]:
    """Lista los proyectos .a3d, los STEP y las mallas STL y 3MF que se pueden abrir, los más recientes primero.

    `kind` dice cómo: project con project.open, step con import.step y mesh con import.mesh."""
    found: list[Path] = []
    for root in ctx.app.roots:
        for sub in ([root / "proyectos", root / "subidas"] if root == ctx.app.home else [root]):
            for pattern in ("*.a3d", "*.step", "*.stp", "*.stl", "*.3mf"):
                found += list(sub.rglob(pattern))[:500]
    files = [{"path": str(f), "name": f.name, "kind": {".a3d": "project", ".stl": "mesh", ".3mf": "mesh"}.get(f.suffix.lower(), "step"),
              "bytes": f.stat().st_size, "modified": f.stat().st_mtime,
              "sample": not f.is_relative_to(ctx.app.home)} for f in set(found) if _plausible(f)]
    return sorted(files, key=lambda f: -f["modified"])[:200]


class JobParams(Params):
    job: str = Field(description="Id del trabajo, por ejemplo job_1a2b3c4d5e")


class WaitParams(JobParams):
    timeout: float = Field(30, ge=0, le=120, description="Segundos máximos de espera")


@command("jobs.get", "Consultar trabajo")
def job_get(ctx: Context, p: JobParams) -> dict[str, Any]:
    """Estado, progreso y resultado de un trabajo en segundo plano."""
    return ctx.app.jobs.get(p.job).model_dump()


@command("jobs.wait", "Esperar trabajo", blocking=True, examples=[{"job": "job_1a2b3c4d5e", "timeout": 60}])
def job_wait(ctx: Context, p: WaitParams) -> dict[str, Any]:
    """Espera a que termine un trabajo, hasta `timeout` segundos. Al acabar devuelve lo mismo que habría devuelto la herramienta que lo lanzó, o su error.
    Si sigue en curso, `result` es null y `job` trae el progreso: repite."""
    return ctx.app.jobs.wait(p.job, p.timeout).model_dump()


@command("jobs.list", "Listar trabajos")
def job_list(ctx: Context) -> list[dict[str, Any]]:
    """Trabajos recientes y su estado, sin resultados."""
    return [j.model_dump(exclude={"result"}) for j in ctx.app.jobs.list()]


@command("jobs.cancel", "Cancelar trabajo", kind="control")
def job_cancel(ctx: Context, p: JobParams) -> dict[str, Any]:
    """Pide a un trabajo que se detenga."""
    return ctx.app.jobs.cancel(p.job).model_dump()
