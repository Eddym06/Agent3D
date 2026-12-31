"""Piezas y grupos: visibilidad, nombre, apariencia, organización y posición sobre el plano."""

from __future__ import annotations

from typing import Any

import numpy as np
from pydantic import Field

from ...core.bus import Context, Params, command
from ...core.errors import A3DError, NotFound
from ...core.finishes import FINISHES
from ...core.models import Document, Finish, Group
from ...core.project import new_id
from . import collisions, placement  # noqa: F401  registran sus comandos
from .bounds import moved, rotate, world_bounds
from .rounds import MOST, rounds
from .select import PartsParams


def _targets(p: PartsParams) -> list[str]:
    return p.parts


# --- Visibilidad ------------------------------------------------------------------------------


class VisibleParams(PartsParams):
    visible: bool = True


@command("parts.set_visible", "Mostrar u ocultar", kind="edit", targets=_targets,
         examples=[{"parts": ["p_1a2b3c4d"], "visible": False}])
def set_visible(ctx: Context, p: VisibleParams) -> dict[str, Any]:
    """Muestra u oculta piezas. Las ocultas siguen en el ensamble."""
    ids = p.resolve(ctx)
    ctx.label = "Mostrar piezas" if p.visible else "Ocultar piezas"
    for pid in ids:
        ctx.doc.parts[pid].visible = p.visible
    if not p.visible:
        _deselect(ctx, set(ids))
    return {"changed": len(ids)}


@command("parts.isolate", "Aislar piezas", kind="edit", targets=_targets, examples=[{"parts": ["p_1a2b3c4d"]}])
def isolate(ctx: Context, p: PartsParams) -> dict[str, Any]:
    """Deja visibles solo estas piezas y oculta el resto. Se deshace con parts.show_all."""
    keep = set(p.resolve(ctx))
    for part in ctx.doc.parts.values():
        part.visible = part.id in keep
    _deselect(ctx, set(ctx.doc.parts) - keep)
    return {"visible": len(keep), "hidden": len(ctx.doc.parts) - len(keep)}


@command("parts.show_all", "Mostrar todas las piezas", kind="edit")
def show_all(ctx: Context) -> dict[str, Any]:
    """Vuelve a mostrar todas las piezas ocultas."""
    hidden = [x for x in ctx.doc.parts.values() if not x.visible]
    for part in hidden:
        part.visible = True
    return {"shown": len(hidden)}


# --- Nombre y apariencia ----------------------------------------------------------------------


class RenameParams(Params):
    part: str
    name: str = Field(min_length=1, max_length=120)


@command("parts.rename", "Renombrar pieza", kind="edit", targets=lambda p: [p.part])
def rename(ctx: Context, p: RenameParams) -> dict[str, Any]:
    """Cambia el nombre de una pieza. Si ya lo tiene otra, se numera para que siga siendo único."""
    part = ctx.part(p.part)
    base = " ".join(p.name.split())
    if not base:
        raise A3DError("name_empty", "El nombre no puede estar vacío.")
    taken = {x.name.casefold() for x in ctx.doc.parts.values() if x.id != p.part}
    name, n = base, 2
    while name.casefold() in taken:
        name, n = f"{base} ({n})", n + 1
    part.name = name
    return {"name": name}


class MaterialParams(PartsParams):
    material: str | None = Field(description="Id de un material del proyecto (project.get_state include=materials); null lo quita")
    keep_color: bool = Field(False, description="Conservar el color propio de la pieza en vez de usar el del material")


@command("parts.set_material", "Asignar material", kind="edit", targets=_targets,
         examples=[{"parts": ["p_1a2b3c4d"], "material": "aluminum"}])
def set_material(ctx: Context, p: MaterialParams) -> dict[str, Any]:
    """Asigna un material: decide la masa, la fricción, la resistencia y, salvo keep_color, el aspecto. Una pieza cuyo diseño dice cuánto pesa (`weighs`) sigue pesando eso."""
    ids = p.resolve(ctx)
    weighed = {pid for pid, v in ctx.doc.ext.get("forge", {}).get("parts", {}).items() if "weighs" in (v.get("said") or {})}
    if p.material is not None and p.material not in ctx.doc.materials:
        raise NotFound("material", p.material, list(ctx.doc.materials))
    for pid in ids:
        part = ctx.doc.parts[pid]
        part.material = p.material
        if pid not in weighed:
            part.density = None
        if not p.keep_color and p.material is not None:
            part.color = None
    same = [ctx.doc.parts[x].name for x in ids if x in weighed]
    return {"changed": len(ids), **({"weight_kept": same} if same else {})}


class ColorParams(PartsParams):
    color: str | None = Field(description="#rrggbb; null vuelve al color del material", pattern=r"^#[0-9a-fA-F]{6}$")


@command("parts.set_color", "Cambiar color", kind="edit", merge=False, targets=_targets,
         examples=[{"parts": ["p_1a2b3c4d"], "color": "#c2a14d"}])
def set_color(ctx: Context, p: ColorParams) -> dict[str, Any]:
    """Cambia el color de unas piezas sin tocar su material."""
    ids = p.resolve(ctx)
    for pid in ids:
        ctx.doc.parts[pid].color = p.color
    return {"changed": len(ids)}


class FinishParams(PartsParams):
    finish: Finish | None = Field(description="null = el de su material")


@command("parts.set_finish", "Cambiar acabado", kind="edit", merge=False, targets=_targets,
         examples=[{"parts": ["p_1a2b3c4d"], "finish": "mirror"}])
def set_finish(ctx: Context, p: FinishParams) -> dict[str, Any]:
    """Cómo se ve la superficie: espejo, goma, translúcida… Solo el aspecto: ni la masa ni la resistencia cambian, y el material sigue siendo el suyo."""
    ids = p.resolve(ctx)
    for pid in ids:
        ctx.doc.parts[pid].finish = p.finish
    ctx.label = f"Acabado {FINISHES[p.finish].name}" if p.finish else "Acabado del material"
    return {"changed": len(ids)}


class DensityParams(PartsParams):
    density: float | None = Field(description="kg/m³; null vuelve a la del material", gt=0, le=30000)


@command("parts.set_density", "Cambiar densidad", kind="edit", targets=_targets)
def set_density(ctx: Context, p: DensityParams) -> dict[str, Any]:
    """Fija una densidad propia, por ejemplo para una pieza impresa con relleno parcial. Sustituye a la del material."""
    ids = p.resolve(ctx)
    for pid in ids:
        ctx.doc.parts[pid].density = p.density
    return {"changed": len(ids)}


# --- Medidas ----------------------------------------------------------------------------------


@command("parts.inspect", "Datos de piezas", targets=_targets, examples=[{"parts": ["p_1a2b3c4d"]}, {}])
def inspect_parts(ctx: Context, p: PartsParams) -> dict[str, Any]:
    """Volumen (mm³), masa (kg), área (mm²), centro de masa y caja en el mundo (mm) de cada pieza y del conjunto.

    Sin argumentos mide todo el ensamble. La masa es null si a la pieza le falta material.
    `round` son sus tramos redondos: ejes (shaft) y agujeros (hole) con su diámetro y su largo. Para saber si un eje entra en un agujero compara esos
    diámetros, no la caja: una cabeza ancha la agranda. Con más de 40 piezas solo sale si las pides en `parts`.
    """
    ids = p.resolve(ctx) if p.parts or p.groups else list(ctx.doc.parts)
    rows, total, weighted, unknown = [], 0.0, np.zeros(3), []
    for pid in ids:
        part = ctx.doc.parts[pid]
        geo = ctx.doc.geometries[part.geometry]
        material = ctx.doc.materials.get(part.material or "")
        density = part.density or (material.density if material else None)
        mass = geo.volume * 1e-9 * density if density and geo.volume else None
        com = rotate(part.pose.quat, np.array(geo.center_of_mass)) + np.array(part.pose.position)
        low, high = world_bounds(ctx.geometry, [part])
        if mass is None:
            unknown.append(pid)
        else:
            total += mass
            weighted += com * mass
        rows.append({"id": pid, "name": part.name, "material": part.material, "volume": geo.volume, "area": geo.area,
                     "mass": mass, "center_of_mass": com.tolist(), "bounds": {"min": low, "max": high},
                     **({"round": found[:MOST]} if (p.parts or len(ids) <= 40) and (found := rounds(ctx.geometry, geo.id)) else {})})
    low, high = world_bounds(ctx.geometry, [ctx.doc.parts[i] for i in ids])
    return {
        "parts": rows,
        "total": {"count": len(ids), "mass": total if ids and len(unknown) < len(ids) else None,
                  "center_of_mass": (weighted / total).tolist() if total else None,
                  "bounds": {"min": low, "max": high}, "size": [b - a for a, b in zip(low, high, strict=True)]},
        "without_mass": unknown,
    }


# --- Quitar -----------------------------------------------------------------------------------


@command("parts.delete", "Eliminar piezas", kind="edit", targets=_targets, examples=[{"parts": ["p_1a2b3c4d"]}])
def delete(ctx: Context, p: PartsParams) -> dict[str, Any]:
    """Elimina piezas y lo que dependía de ellas: juntas, notas y su presencia en los pasos. Se puede deshacer."""
    gone = set(p.resolve(ctx))
    out = drop(ctx.doc, gone)
    _deselect(ctx, gone)
    return out


def drop(doc: Document, gone: set[str]) -> dict[str, Any]:
    """Quita piezas y lo que dependía de ellas."""
    joints = [j.id for j in doc.joints.values() if j.child in gone or j.parent in gone]
    for jid in joints:
        del doc.joints[jid]
    doc.drop_loose_couplings()
    notes = [a.id for a in doc.annotations.values() if a.anchor.part in gone]
    for aid in notes:
        del doc.annotations[aid]
    before = len(doc.steps)
    for step in doc.steps:
        if gone & set(step.parts):
            step.parts = [x for x in step.parts if x not in gone]
    doc.steps = [s for s in doc.steps if s.parts or s.cables]
    for pid in gone:
        del doc.parts[pid]
    return {"deleted": len(gone), "joints": len(joints), "annotations": len(notes), "steps": before - len(doc.steps)}


def _deselect(ctx: Context, gone: set[str]) -> None:
    sel = ctx.session.selection
    sel.parts = [x for x in sel.parts if x not in gone]
    sel.faces = [f for f in sel.faces if f.part not in gone]


# --- Posición ---------------------------------------------------------------------------------


class DropParams(Params):
    parts: list[str] = Field([], description="Piezas que apoyar; vacío = todo el ensamble")
    each: bool = Field(False, description="true apoya cada pieza por separado; false las baja juntas, sin cambiar cómo encajan")
    center: bool = Field(False, description="Además, centra en X e Y sobre el origen")


@command("parts.drop_to_plane", "Posar sobre el plano", kind="edit", targets=lambda p: p.parts,
         examples=[{}, {"parts": ["p_1a2b3c4d"], "each": True}])
def drop_to_plane(ctx: Context, p: DropParams) -> dict[str, Any]:
    """Sube o baja piezas hasta que su punto más bajo toque el plano de trabajo (Z = 0). No las gira.

    Con todo el ensamble a la vez se mueve también la posición de montaje y las juntas, así que nada se descuadra.
    Con algunas piezas, o con each=true, solo cambia su pose actual.
    """
    for pid in p.parts:
        ctx.part(pid)
    ids = list(dict.fromkeys(p.parts)) or list(ctx.doc.parts)
    if not ids:
        raise A3DError("nothing_given", "El proyecto no tiene piezas.", hint="Importa un STEP con import.step.")
    doc, moves = ctx.doc, {}
    whole = not p.each and len(ids) == len(doc.parts)
    for batch in ([[i] for i in ids] if p.each else [ids]):
        low, high = world_bounds(ctx.geometry, [doc.parts[i] for i in batch])
        offset = np.array([-(low[0] + high[0]) / 2 if p.center else 0.0, -(low[1] + high[1]) / 2 if p.center else 0.0, -low[2]])
        if np.abs(offset).max() < 1e-6:
            continue
        for pid in batch:
            part = doc.parts[pid]
            part.pose = moved(part.pose, offset)
            if whole:
                part.home = moved(part.home, offset)
            moves[pid] = offset.tolist()
        if whole:
            for joint in doc.joints.values():
                joint.origin = tuple((np.array(joint.origin) + offset).tolist())
            for note in doc.annotations.values():
                if note.anchor.part is None and note.anchor.point is not None:
                    note.anchor.point = tuple((np.array(note.anchor.point) + offset).tolist())
            for cable in doc.cables.values():
                for point in cable.points:
                    if point.anchor.part is None and point.anchor.point is not None:
                        point.anchor.point = tuple((np.array(point.anchor.point) + offset).tolist())
    return {"moved": len(moves), "offsets": dict(list(moves.items())[:50])}


# --- Grupos -----------------------------------------------------------------------------------


class GroupCreateParams(Params):
    name: str = Field(min_length=1, max_length=120)
    parts: list[str] = Field([], description="Piezas que pasan a este grupo")
    groups: list[str] = Field([], description="Grupos que pasan a este grupo")
    parent: str | None = Field(None, description="Grupo que lo contendrá; null = raíz")


@command("groups.create", "Agrupar", kind="edit", targets=lambda p: p.parts,
         examples=[{"name": "Tapa", "parts": ["p_1a2b3c4d", "p_5e6f7a8b"]}])
def group_create(ctx: Context, p: GroupCreateParams) -> dict[str, Any]:
    """Crea un grupo y mete dentro las piezas o grupos indicados. Solo organiza: no une ni mueve nada."""
    gid = new_id("g")
    ctx.doc.groups[gid] = Group(id=gid, name=p.name.strip() or "Grupo", parent=_group(ctx, p.parent))
    _move(ctx, p.parts, p.groups, gid)
    return {"id": gid}


class GroupMoveParams(Params):
    parts: list[str] = []
    groups: list[str] = []
    parent: str | None = Field(None, description="Grupo de destino; null = raíz")


@command("groups.move", "Mover a un grupo", kind="edit", targets=lambda p: p.parts)
def group_move(ctx: Context, p: GroupMoveParams) -> dict[str, Any]:
    """Cambia de grupo piezas o grupos enteros. No cambia su posición en el espacio."""
    _move(ctx, p.parts, p.groups, _group(ctx, p.parent))
    return {"moved": len(p.parts) + len(p.groups)}


class GroupRenameParams(Params):
    group: str
    name: str = Field(min_length=1, max_length=120)


@command("groups.rename", "Renombrar grupo", kind="edit")
def group_rename(ctx: Context, p: GroupRenameParams) -> None:
    """Cambia el nombre de un grupo."""
    ctx.doc.groups[_group(ctx, p.group)].name = p.name.strip() or ctx.doc.groups[p.group].name


class GroupParams(Params):
    group: str


@command("groups.dissolve", "Desagrupar", kind="edit")
def group_dissolve(ctx: Context, p: GroupParams) -> dict[str, Any]:
    """Quita el grupo y deja su contenido en el nivel superior. No elimina piezas."""
    group = ctx.doc.groups[_group(ctx, p.group)]
    released = 0
    for item in [*ctx.doc.parts.values(), *ctx.doc.groups.values()]:
        if item.parent == group.id:
            item.parent = group.parent
            released += 1
    del ctx.doc.groups[group.id]
    return {"released": released}


def _group(ctx: Context, gid: str | None) -> Any:
    if gid is not None and gid not in ctx.doc.groups:
        raise NotFound("group", gid, list(ctx.doc.groups))
    return gid


def _move(ctx: Context, parts: list[str], groups: list[str], parent: str | None) -> None:
    for pid in parts:
        ctx.part(pid).parent = parent
    for gid in groups:
        ctx.doc.groups[_group(ctx, gid)].parent = parent
