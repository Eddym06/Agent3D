"""Manos animadas que acompañan a los pasos de armado. Son una guía visual: no calculan fuerza ni agarre."""

from __future__ import annotations

from typing import Any

import numpy as np
from pydantic import Field

from ...core.bus import Context, Params, command
from ...core.errors import A3DError
from ...core.models import Gesture
from ..steps.edit import get_step
from . import plan as planner

NOTE = "Animación guiada: enseña por dónde cogerla. No calcula fuerza, rozamiento ni si una mano real cabe o sostiene el peso."
GESTURES = ("pinch = pinzar con dos dedos; grip = sujetar; twist = girar entre los dedos; press = presionar; uncap = destapar; "
            "none = se elige según la pieza")


def _hands(ctx: Context, pids: list[str], step: Any, gesture: str) -> dict[str, Any]:
    doc, cam = ctx.doc, ctx.session.camera
    eye = np.array(cam.position) - np.array(cam.target)
    if not eye.any():
        eye = np.array((1.0, -1.25, 0.85))
    scale = planner.scale_of(doc, ctx.geometry)
    together = step is not None and step.action not in ("screw", "press", "snap")
    out: dict[str, Any] = {}
    chosen = pids
    if together and len(pids) > 1:
        # Cuando entran varias a la vez solo hay dos manos: van a las mayores.
        chosen = sorted(pids, key=lambda p: -float(np.prod(np.subtract(doc.geometries[doc.parts[p].geometry].bbox_max,
                                                                       doc.geometries[doc.parts[p].geometry].bbox_min))))[:2]
    for i, pid in enumerate(chosen):
        side = "left" if together and i == 1 else "right"
        hands = planner.plan(doc, ctx.geometry, pid, step, gesture, eye, scale, side)
        if together and len(chosen) > 1:
            hands = hands[:1]
        out[pid] = [h.out(scale) for h in hands]
    return {"scale": round(scale, 3), "hands": out}


class PlanParams(Params):
    step: str | None = Field(None, description="Paso de armado; si falta, usa `parts` tal como están montadas. Sin ninguno de los dos, resumen de todos los pasos")
    parts: list[str] = Field([], max_length=40, description="Limitar a estas piezas; vacío = todas las del paso")
    gesture: Gesture | None = Field(None, description=f"Probar otro gesto sin cambiar el paso. {GESTURES}")


@command("hands.plan", "Cómo cogen las manos", blocking=True, targets=lambda p: p.parts, examples=[{}, {"step": "s_1a2b3c4d"}, {"parts": ["p_1a2b3c4d"], "gesture": "pinch"}])
def show_plan(ctx: Context, p: PlanParams) -> dict[str, Any]:
    """Dónde pone la animación las manos en un paso: cuántas, por qué lado llegan, qué abertura hace falta (`width_mm`) y qué toca cada dedo,
    en mm del mundo y con la pieza en su sitio. Es animación guiada, no agarre físico: no calcula fuerza ni estabilidad. `clash_mm` es cuánto
    se metería la mano dibujada en lo ya montado (aproximado): hasta 8 mm es un roce normal del dibujo; por encima hay aviso y puede que tampoco quepa una
    mano de verdad. `scale` es el tamaño con que se dibuja la mano frente a una de adulto (menos de 1 en conjuntos pequeños): si es menor que 1, una mano real
    ocupa más. Sin parámetros devuelve `steps`, un resumen de cada paso con su peor `clash_mm`.
    Para cambiar el gesto de un paso usa steps.update con `gesture`."""
    step = get_step(ctx.doc, p.step) if p.step else None
    for pid in p.parts:
        ctx.part(pid)
    pids = [x for x in (step.parts if step else p.parts) if not p.parts or x in p.parts]
    if not pids and step is None and ctx.doc.steps:
        return _overview(ctx, p.gesture)
    if not pids:
        raise A3DError("nothing_given", "Indica un paso, o las piezas que cogen las manos.", hint="Todavía no hay pasos: créalos con steps.propose, o da `parts`." if not ctx.doc.steps else None)
    return _plan(ctx, pids, step, p.gesture or (step.gesture if step else "none"))


def _overview(ctx: Context, gesture: str | None) -> dict[str, Any]:
    rows, scale = [], 1.0
    for i, step in enumerate(ctx.doc.steps):
        if not step.parts:
            continue
        plan = _plan(ctx, step.parts, step, gesture or step.gesture)
        scale, hands = plan["scale"], [h for found in plan["hands"].values() for h in found]
        rows.append({"step": step.id, "number": i + 1, "title": step.title, "gesture": plan["gesture"], "hands": len(hands),
                     "clash_mm": max((h["clash_mm"] for h in hands), default=None), "warnings": plan["warnings"]})
    return {"scale": scale, "steps": rows, "note": NOTE}


def _plan(ctx: Context, pids: list[str], step: Any, gesture: str) -> dict[str, Any]:
    out = _hands(ctx, pids, step, gesture)
    lost = [ctx.doc.parts[k].name for k, hands in out["hands"].items() if not hands]
    tight = [ctx.doc.parts[k].name for k, hands in out["hands"].items() if hands and max(h["clash_mm"] for h in hands) > 8]
    several = lambda n: f"«{n[0]}»" + (f" y {len(n) - 1} más" if len(n) > 1 else "")  # noqa: E731
    warnings = []
    if lost:
        warnings.append(f"No se encontró por dónde coger {several(lost)}: se ve sin manos.")
    if tight:
        warnings.append(f"Hay poco sitio alrededor de {several(tight)}: la mano dibujada roza lo ya montado.")
    return {"step": step.id if step else None, "gesture": gesture, **out, "warnings": warnings, "note": NOTE}


class VisibleParams(Params):
    visible: bool


@command("hands.set_visible", "Mostrar u ocultar las manos", kind="session", examples=[{"visible": False}])
def set_visible(ctx: Context, p: VisibleParams) -> dict[str, Any]:
    """Enseña u oculta las manos animadas del banco Armar. Son una guía visual sincronizada con los pasos, no una simulación de agarre."""
    ctx.session.ext = {**ctx.session.ext, "hands": {**ctx.session.ext.get("hands", {}), "visible": p.visible}}
    return {"visible": p.visible}


class PreviewParams(Params):
    part: str
    gesture: Gesture = Field("none", description=GESTURES)


@command("hands.preview", "Enseñar un gesto", kind="session", targets=lambda p: [p.part], examples=[{"part": "p_1a2b3c4d", "gesture": "twist"}])
def preview(ctx: Context, p: PreviewParams) -> dict[str, Any]:
    """Enseña una vez, sobre una pieza donde está montada, cómo la coge una mano con ese gesto. No mueve la pieza ni cambia el proyecto.
    Es animación guiada, no agarre físico. Sirve para elegir el `gesture` de un paso antes de guardarlo."""
    ctx.part(p.part)
    out = _hands(ctx, [p.part], None, p.gesture)
    hands = out["hands"][p.part]
    if not hands:
        raise A3DError("no_grasp", f"No se encontró por dónde coger «{ctx.doc.parts[p.part].name}» con ese gesto.", hint="Prueba con grip o press.")
    ctx.emit("hands.preview", {"part": p.part, "gesture": p.gesture, "hands": hands})
    return {"part": p.part, "gesture": p.gesture, "hands": hands, "note": NOTE}
