"""Vista compartida: selección, cámara, apariencia y banco de trabajo. No entra en el historial."""

from __future__ import annotations

import math
from typing import Any, Literal

import numpy as np
from pydantic import Field

from ..core.bus import Context, Params, command
from ..core.errors import A3DError, NotFound
from ..core.models import Camera, FaceRef, SectionPlane, Selection
from .assembly.bounds import world_bounds
from .assembly.explode import seen_box

Environment = Literal["studio", "granite", "workshop", "blueprint", "night"]
# Hacia dónde está la cámara, vista desde la pieza. X es la derecha, -Y el frente, Z arriba.
VIEWS = {
    "iso": (1, -1.25, 0.85), "iso_back": (-1, 1.25, 0.85), "front": (0, -1, 0), "back": (0, 1, 0),
    "right": (1, 0, 0), "left": (-1, 0, 0), "top": (0, -1e-4, 1), "bottom": (0, -1e-4, -1),
}
View = Literal["iso", "iso_back", "front", "back", "right", "left", "top", "bottom"]


class ViewParams(Params):
    mode: str | None = Field(None, description="Banco: assemble, motion, making, steps, strength, review, electronics, demo o produce (preparar los archivos para la máquina)")
    camera: Camera | None = None
    environment: Environment | None = Field(
        None, description="studio = fotografía neutra; granite = mesa de metrología; workshop = luz cálida de taller; "
        "blueprint = plano técnico; night = oscuro con contraluz")
    finish: Literal["solid", "color"] | None = Field(None, description="solid = gris uniforme; color = materiales")
    edges: bool | None = None
    shadows: bool | None = None
    grid: bool | None = Field(None, description="Cuadrícula del plano de trabajo (Z = 0)")
    explode: float | None = Field(None, ge=0, le=1, description="0 = armado, 1 = separado del todo")
    section: SectionPlane | None = Field(None, description="Para cortar es más cómodo view.section")


# Los de `modes` en los plugins de la interfaz.
BENCHES = ("assemble", "review", "making", "motion", "steps", "electronics", "produce", "strength", "demo")


@command("view.set", "Cambiar la vista", kind="session", examples=[{"explode": 0.6}, {"finish": "solid", "edges": True}])
def set_view(ctx: Context, p: ViewParams) -> None:
    """Cambia cualquier aspecto de la vista. Solo se modifican los campos enviados."""
    if p.mode is not None and p.mode not in (*BENCHES, "print"):  # `print` es el nombre antiguo de `produce`
        raise A3DError("params_invalid", f"No existe el banco «{p.mode[:40]}».", status=422, hint=f"Usa uno de estos: {', '.join(BENCHES)}.")
    for name in p.model_fields_set:
        value = getattr(p, name)
        if value is not None:
            setattr(ctx.session, name, value)


class SelectParams(Params):
    parts: list[str] = []
    faces: list[FaceRef] = []
    op: Literal["set", "add", "remove", "toggle"] = "set"


@command("view.select", "Seleccionar", kind="session", targets=lambda p: p.parts + [f.part for f in p.faces],
         examples=[{"parts": ["p_1a2b3c4d"]}, {}])
def select(ctx: Context, p: SelectParams) -> dict[str, Any]:
    """Selecciona piezas o caras. Sin argumentos, limpia la selección."""
    for pid in p.parts:
        ctx.part(pid)
    for f in p.faces:
        known = [x.id for x in ctx.doc.geometries[ctx.part(f.part).geometry].faces]
        if f.face not in known:
            raise NotFound("face", f.face, known)

    def merge(current: list[Any], given: list[Any]) -> list[Any]:
        unique: list[Any] = []
        for g in given:
            if g not in unique:
                unique.append(g)
        if p.op == "set":
            return unique
        if p.op == "add":
            return current + [g for g in unique if g not in current]
        if p.op == "remove":
            return [c for c in current if c not in unique]
        return [c for c in current if c not in unique] + [g for g in unique if g not in current]

    old = ctx.session.selection
    parts = list(dict.fromkeys(p.parts)) if p.op == "set" else merge(old.parts, p.parts)
    faces = merge(old.faces, p.faces)
    if len(faces) > 500:
        raise A3DError("too_many", "No se pueden seleccionar más de 500 caras a la vez.")
    ctx.session.selection = Selection(parts=parts, faces=faces)
    return ctx.session.selection.model_dump()


# --- Cámara -----------------------------------------------------------------------------------


class LookParams(Params):
    view: View | None = Field(None, description="Vista con nombre; si falta, se conserva la dirección actual")
    parts: list[str] = Field([], description="Piezas que encuadrar; vacío = todas las visibles")
    projection: Literal["perspective", "orthographic"] | None = None


@command("view.look", "Encuadrar", kind="session", targets=lambda p: p.parts,
         examples=[{"view": "iso"}, {"parts": ["p_1a2b3c4d"]}, {"view": "top", "projection": "orthographic"}])
def look(ctx: Context, p: LookParams) -> dict[str, Any]:
    """Mueve la cámara que ve el usuario: encuadra unas piezas o todo, desde una vista estándar o la dirección actual.

    Para mirar tú sin mover la cámara del usuario usa agent.look.
    """
    chosen = [ctx.part(i) for i in p.parts] or [x for x in ctx.doc.parts.values() if x.visible]
    if not chosen:
        raise A3DError("nothing_visible", "No hay ninguna pieza visible que encuadrar.", hint="Muéstralas con parts.show_all.")
    # Despiezado ocupa más que armado: se encuadra lo que se ve.
    low, high = seen_box(ctx.doc, chosen, ctx.session.explode) if ctx.session.explode > 0 else (np.array(v) for v in world_bounds(ctx.geometry, chosen))
    cam = ctx.session.camera.model_copy(deep=True)
    center = (low + high) / 2
    radius = max(float(np.linalg.norm(high - low)) / 2, 0.5)
    direction = np.array(VIEWS[p.view], float) if p.view else np.array(cam.position) - np.array(cam.target)
    length = float(np.linalg.norm(direction))
    direction = direction / length if length > 1e-9 else np.array((0.0, -1.0, 0.0))
    distance = radius * 1.12 / math.sin(math.radians(cam.fov) / 2)
    cam.position, cam.target = tuple((center + direction * distance).tolist()), tuple(center.tolist())
    cam.up = (0.0, 0.0, 1.0)
    if p.projection:
        cam.projection = p.projection
    ctx.session.camera = cam
    return cam.model_dump()


# --- Sección ----------------------------------------------------------------------------------


class SectionParams(Params):
    enabled: bool = True
    axis: Literal["x", "y", "z"] | None = Field(None, description="Eje perpendicular al corte")
    normal: tuple[float, float, float] | None = Field(None, description="Normal de un corte inclinado; tiene prioridad sobre `axis`")
    position: float | None = Field(None, ge=0, le=1, description="Lugar del corte a lo largo del ensamble visible: 0.5 = por la mitad")
    offset: float | None = Field(None, description="Distancia exacta al origen a lo largo de la normal, mm; tiene prioridad sobre `position`")
    flip: bool = Field(False, description="Ver el otro lado")
    cap: bool | None = Field(None, description="Rellenar las piezas cortadas")


@command("view.section", "Cortar la vista", kind="session",
         examples=[{"axis": "y", "position": 0.5}, {"axis": "x", "offset": 12.5}, {"enabled": False}])
def section(ctx: Context, p: SectionParams) -> dict[str, Any]:
    """Corta la vista con un plano para mirar dentro. Se oculta el lado hacia el que apunta la normal. No modifica las piezas."""
    plane = ctx.session.section.model_copy(deep=True)
    plane.enabled = p.enabled
    if p.cap is not None:
        plane.cap = p.cap
    n = np.array(p.normal, float) if p.normal else np.eye(3)["xyz".index(p.axis)] if p.axis else np.array(plane.normal, float)
    size = float(np.linalg.norm(n))
    if size < 1e-9:
        raise A3DError("normal_invalid", "La normal del corte no puede ser cero.")
    n /= size
    if p.offset is not None:
        at = p.offset
    elif p.position is not None or p.axis or p.normal:
        shown = [x for x in ctx.doc.parts.values() if x.visible]
        low, high = (np.array(v) for v in world_bounds(ctx.geometry, shown))
        corners = [np.where(np.array([i & 1, i & 2, i & 4]) > 0, high, low) @ n for i in range(8)]
        at = min(corners) + (max(corners) - min(corners)) * (0.5 if p.position is None else p.position)
    else:
        at = plane.offset
    if p.flip:
        n, at = -n, -at
    plane.normal, plane.offset = tuple(n.tolist()), float(at)
    ctx.session.section = plane
    return plane.model_dump()
