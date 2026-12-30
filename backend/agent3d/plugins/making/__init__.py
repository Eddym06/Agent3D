"""Fabricación: cómo se hace cada pieza, paso a paso, desde el material en bruto. La animación la dibuja el visor; aquí solo hay datos."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import Field

from ...core.bus import Context, Params, command
from ...core.errors import A3DError
from .plan import NOTE, SUPPLY, plan, rows

Process = Literal["print", "mill", "turn", "laser", "saw"]
Way = Literal["+x", "-x", "+y", "-y", "+z", "-z"]


def data(ctx: Context) -> dict[str, Any]:
    return dict(ctx.doc.ext.get("making", {}).get("parts", {}))


class GetParams(Params):
    parts: list[str] = Field([], description="Vacío = todas; las iguales van juntas")


@command("making.get", "Leer cómo se fabrica", blocking=True, examples=[{}, {"parts": ["p_1a2b3c4d"]}])
def get(ctx: Context, p: GetParams) -> dict[str, Any]:
    """Plan de fabricación de cada pieza, deducido de su forma: `process` (print, mill, turn, laser, saw o buy) y por qué; `stock`, el material de partida (mm);
    `operations` en orden, con herramienta, lado por el que se entra y agujeros con diámetro y profundidad; `options`, qué otros procesos sirven; y `warnings`:
    caras a las que no llega la herramienta, rincones vivos, agujeros muy hondos. `proposal` es una propuesta sin confirmar: dilo así.
    Es orientativo: no conoce tolerancias, roscas ni la máquina, y no da tiempos ni precios."""
    for pid in p.parts:
        ctx.part(pid)
    found = [r for r in rows(ctx.app.project, ctx.doc) if not p.parts or set(p.parts) & set(r["parts"])]
    return {"pieces": found, "note": NOTE}


class ProcessParams(Params):
    parts: list[str] = Field(min_length=1, description="Una o varias piezas")
    process: Process = Field(description="print = imprimir, mill = fresar de un bloque, turn = tornear de barra, laser = cortar de plancha, saw = cortar de barra. Para comprarla usa guide.assign con buy")


@command("making.set_process", "Decidir el proceso", kind="edit", targets=lambda p: p.parts, examples=[{"parts": ["p_1a2b3c4d"], "process": "turn"}])
def set_process(ctx: Context, p: ProcessParams) -> dict[str, Any]:
    """Decide cómo se fabrican unas piezas y rehace sus operaciones. También actualiza la guía de construcción (imprimir, cortar o fabricar).
    Si la forma no sale con ese proceso, se niega y explica por qué: mira `options` en making.get."""
    mine = data(ctx)
    for pid in p.parts:
        part = ctx.part(pid)
        option = next(o for o in plan(ctx.app.project, ctx.doc, part)["options"] if o["process"] == p.process)
        if not option["fits"]:
            raise A3DError("process_unfit", f"«{part.name}» no se puede hacer así. {option['why']}", hint="making.get dice en `options` qué procesos sirven.")
        part.supply = SUPPLY[p.process]  # type: ignore[assignment]
        mine[pid] = {"process": p.process}
    ctx.doc.ext["making"] = {"parts": mine}
    return {"changed": len(set(p.parts)), "plan": plan(ctx.app.project, ctx.doc, ctx.part(p.parts[0]))}


class Operation(Params):
    op: Literal["mill", "drill", "turn", "print", "laser", "saw", "hand"] = Field(description="hand = trabajo a mano: roscar, lijar, pintar, pegar")
    way: Way = Field("+z", alias="from", description="Lado por el que entra la herramienta, en los ejes de `frame`")
    title: str = Field(min_length=1, max_length=80)
    note: str = Field("", max_length=600, description="Qué hacer, en frases cortas")
    tool: str = Field("", max_length=120)


class OperationsParams(Params):
    parts: list[str] = Field(min_length=1, description="Piezas iguales")
    operations: list[Operation] = Field(max_length=30, description="La lista entera, en orden. Vacía = volver a la propuesta automática")


@command("making.set_operations", "Escribir las operaciones", kind="edit", targets=lambda p: p.parts, examples=[
    {"parts": ["p_1a2b3c4d"], "operations": [{"op": "mill", "from": "+z", "title": "Fresar por arriba"}, {"op": "hand", "title": "Roscar M6", "tool": "Macho M6", "note": "Con aceite, media vuelta adelante y un cuarto atrás."}]}])
def set_operations(ctx: Context, p: OperationsParams) -> dict[str, Any]:
    """Cambia la lista de operaciones de una pieza: sus textos, el orden o pasos a mano que el plan no puede deducir (roscas, acabados). Parte de making.get.
    Los agujeros de cada operación «drill» se rellenan solos con los que se abren por ese lado. Escribe solo lo que conste."""
    mine = data(ctx)
    for pid in p.parts:
        now = plan(ctx.app.project, ctx.doc, ctx.part(pid))
        if now["process"] == "buy":
            raise A3DError("part_bought", f"«{now['name']}» se compra: no tiene operaciones.", hint="Decide antes el proceso con making.set_process.")
        mine[pid] = {"process": now["process"]} | ({"operations": [o.model_dump(by_alias=True) for o in p.operations]} if p.operations else {})
        ctx.part(pid).supply = SUPPLY[now["process"]]  # type: ignore[assignment]
    ctx.doc.ext["making"] = {"parts": mine}
    return {"changed": len(set(p.parts)), "plan": plan(ctx.app.project, ctx.doc, ctx.part(p.parts[0]))}


class ShowParams(Params):
    part: str | None = Field(None, description="Vacío = la primera que se fabrica")
    operation: int = Field(1, ge=1, description="Número de operación")
    play: bool = Field(True, description="Reproducir la animación")
    all: bool = Field(False, description="Todo seguido: cada pieza y, al acabar, el ensamblado ahí mismo")


@command("making.show", "Enseñar la fabricación", kind="session", targets=lambda p: [p.part] if p.part else [], examples=[{}, {"part": "p_1a2b3c4d", "operation": 2}, {"all": True}])
def show(ctx: Context, p: ShowParams) -> dict[str, Any]:
    """Abre el banco Fabricación en la pantalla del usuario y reproduce cómo se hace una pieza, desde el bloque en bruto. La animación es ilustrada."""
    if not ctx.doc.parts:
        raise A3DError("no_parts", "No hay piezas todavía.", hint="Importa un STEP primero.")
    if p.part:
        now = plan(ctx.app.project, ctx.doc, ctx.part(p.part))
        if not now["operations"]:
            raise A3DError("part_bought", f"«{now['name']}» se compra: no hay nada que enseñar.", hint="Elige otra pieza o decide su proceso con making.set_process.")
        if p.operation > len(now["operations"]):
            raise A3DError("operation_not_found", f"«{now['name']}» tiene {len(now['operations'])} operaciones.", status=404)
    ctx.session.mode = "making"
    ctx.emit("making.show", {"part": p.part, "operation": p.operation, "play": p.play, "all": p.all})
    return {"shown": True}
