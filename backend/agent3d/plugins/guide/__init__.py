"""Guía de construcción: qué comprar, imprimir y cortar, con qué herramientas y en qué orden. Se calcula siempre a partir del proyecto."""

from __future__ import annotations

import json
import time
from typing import Any, Literal

from fastapi import APIRouter, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import Response
from pydantic import Field

from ...core.bus import Context, Params, command
from ...core.errors import A3DError
from ...core.models import Purchase
from . import images, text
from .content import EDITION, build, code_of, coupons, data, fingerprint, part_hash, step_hash
from .suggest import suggest

router = APIRouter()
Supply = Literal["buy", "print", "cut", "make"]


@command("guide.get", "Leer la guía de construcción")
def get(ctx: Context) -> dict[str, Any]:
    """La guía de construcción en datos: `groups` (buy, print, cut, make, undecided) con cantidades, material, medidas de la caja (mm) y masa (g); `cables`;
    `tools`; `steps` en orden; `fits` y `findings` que ya constan; `missing`, lo que falta por saber; y `edition`, si la copia impresa quedó desfasada.
    Se calcula en el momento con lo que hay en el proyecto. `proposal` es una propuesta automática sin confirmar: dilo así.
    Para leerla de corrido usa guide.read."""
    return build(ctx)


@command("guide.read", "Leer la guía en texto")
def read(ctx: Context) -> dict[str, Any]:
    """La guía entera como un texto en Markdown: compra, impresión, corte, herramientas, pasos, avisos y lo que falta por decidir.
    Es la forma más corta de saber cómo se fabrica y se monta el proyecto. Casillas: [x] hecho, [-] en parte, [!] cambió después de marcarlo."""
    return {"text": text.render(build(ctx))}


# --- Cómo se consigue cada pieza ------------------------------------------------------------------


class AssignParams(Params):
    parts: list[str] = Field(min_length=1, description="Una o varias piezas")
    supply: Supply | None = Field(description="buy = comprar hecha, print = imprimir, cut = cortar de plancha, barra o tubo, make = otro proceso (mecanizar, doblar, encargar); null = volver a «sin decidir»")


@command("guide.assign", "Decidir cómo se consigue", kind="edit", targets=lambda p: p.parts, examples=[
    {"parts": ["p_1a2b3c4d", "p_5e6f7a8b"], "supply": "buy"}, {"parts": ["p_9c0d1e2f"], "supply": "print"}])
def assign(ctx: Context, p: AssignParams) -> dict[str, Any]:
    """Decide si unas piezas se compran, se imprimen, se cortan o se hacen de otro modo. Acepta muchas a la vez. Con «buy» no hace falta material."""
    for pid in p.parts:
        ctx.part(pid).supply = p.supply
    return {"changed": len(set(p.parts)), "supply": p.supply}


class ProposeParams(Params):
    parts: list[str] = Field([], description="Vacío = todas las que no se han decidido")


def _suggestions(ctx: Context, parts: list[str]) -> list[dict[str, Any]]:
    for pid in parts:
        ctx.part(pid)
    skip = coupons(ctx.doc)
    out = []
    for part in ctx.doc.parts.values():
        if part.supply is None and part.id not in skip and (not parts or part.id in parts) and (found := suggest(ctx.doc, part)):
            out.append({"part": part.id, "name": part.name, **found})
    return out


@command("guide.propose", "Proponer cómo se consigue", examples=[{}])
def propose(ctx: Context, p: ProposeParams) -> dict[str, Any]:
    """Propone cómo conseguir las piezas sin decidir, con su motivo: por el nombre (tornillos = comprar), el material (plásticos = imprimir) o la forma
    (grosor constante = cortar). No cambia nada. `without_proposal` son las que no dan pistas. Se aplican con guide.accept, o con guide.assign si no estás de acuerdo."""
    found = _suggestions(ctx, p.parts)
    known = {x["part"] for x in found}
    skip = coupons(ctx.doc)
    left = [{"part": x.id, "name": x.name} for x in ctx.doc.parts.values() if x.supply is None and x.id not in known and x.id not in skip and (not p.parts or x.id in p.parts)]
    return {"proposals": found, "without_proposal": left}


@command("guide.accept", "Aceptar las propuestas", kind="edit", targets=lambda p: p.parts, examples=[{}, {"parts": ["p_1a2b3c4d"]}])
def accept(ctx: Context, p: ProposeParams) -> dict[str, Any]:
    """Convierte en decisión las propuestas de guide.propose: todas, o solo las de `parts`. Las piezas ya decididas no cambian. Se puede deshacer."""
    found = _suggestions(ctx, p.parts)
    if not found:
        raise A3DError("nothing_proposed", "No hay ninguna propuesta que aceptar.", hint="Decide las piezas con guide.assign.")
    for x in found:
        ctx.doc.parts[x["part"]].supply = x["supply"]
    return {"accepted": len(found), "proposals": found}


class PurchaseParams(Params):
    parts: list[str] = Field(min_length=1, description="Piezas iguales que se compran con el mismo dato")
    spec: str | None = Field(None, max_length=300, description="Lo que basta para comprarla: «Tornillo ISO 4762 M6×40, 8.8, cincado»")
    supplier: str | None = Field(None, max_length=120, description="Solo si alguien lo ha dicho; no lo inventes")
    reference: str | None = Field(None, max_length=120, description="Referencia del proveedor o del fabricante")
    url: str | None = Field(None, max_length=500, description="Enlace http o https. Texto vacío lo quita")


@command("guide.set_purchase", "Datos de compra", kind="edit", targets=lambda p: p.parts, examples=[
    {"parts": ["p_1a2b3c4d", "p_5e6f7a8b"], "spec": "Tornillo ISO 4762 M6×40, 8.8, cincado"}])
def set_purchase(ctx: Context, p: PurchaseParams) -> dict[str, Any]:
    """Anota cómo comprar unas piezas y las marca como «comprar». Cambia solo los campos enviados; un texto vacío lo borra.
    Escribe únicamente datos que consten: nunca precios, existencias ni tiendas supuestas."""
    fields = {k: getattr(p, k) for k in p.model_fields_set - {"parts"} if getattr(p, k) is not None}
    if not fields:
        raise A3DError("nothing_given", "No has indicado ningún dato de compra.", hint="Por ejemplo `spec`.")
    bad = fields.get("url")
    if bad and not bad.startswith(("https://", "http://")):
        raise A3DError("params_invalid", "El enlace debe empezar por https:// o http://.", status=422)
    for pid in p.parts:
        part = ctx.part(pid)
        new = Purchase.model_validate({**(part.purchase.model_dump() if part.purchase else {}), **{k: v.strip() for k, v in fields.items()}})
        part.purchase = new if any(new.model_dump().values()) else None
        part.supply = "buy"
    return {"changed": len(set(p.parts)), "purchase": ctx.doc.parts[p.parts[0]].purchase}


# --- Texto, casillas, imágenes y edición impresa --------------------------------------------------


class IntroParams(Params):
    text: str = Field(max_length=4000, description="Lo que hay que saber antes de empezar. Vacío lo quita")


@command("guide.set_intro", "Escribir la introducción", kind="edit", examples=[{"text": "Lima los bordes de las piezas cortadas antes de montar."}])
def set_intro(ctx: Context, p: IntroParams) -> dict[str, Any]:
    """Texto libre al principio de la guía: qué es, precauciones, preparativos."""
    ctx.doc.ext["guide"] = {**data(ctx.doc), "intro": p.text.strip()}
    return {"intro": p.text.strip()}


class MarkParams(Params):
    parts: list[str] = Field([], description="Piezas ya compradas, impresas o cortadas")
    steps: list[str] = Field([], description="Pasos ya montados")
    cables: list[str] = Field([], description="Cables ya cortados")
    done: bool = Field(True, description="false quita la marca")


@command("guide.mark", "Marcar como hecho", kind="edit", examples=[{"parts": ["p_1a2b3c4d"]}, {"steps": ["s_1a2b3c4d"], "done": False}])
def mark(ctx: Context, p: MarkParams) -> dict[str, Any]:
    """Marca lo que ya está en la mesa: piezas conseguidas, cables cortados o pasos montados. Se guarda cómo era en ese momento, así que
    si el diseño cambia después la guía avisa («changed») de que quizá haya que repetirlo. Márcalo solo si la persona dice que está hecho."""
    doc = ctx.doc
    if not (p.parts or p.steps or p.cables):
        raise A3DError("nothing_given", "No has indicado qué marcar.", hint="Usa `parts`, `steps` o `cables`.")
    steps = {s.id: s for s in doc.steps}
    for pid in p.parts:
        ctx.part(pid)
    if lost := [x for x in p.steps if x not in steps] + [x for x in p.cables if x not in doc.cables]:
        raise A3DError("not_found", f"No existe «{lost[0]}».", status=404)
    from .content import cable_hash

    now = {"parts": {x: part_hash(doc.parts[x]) for x in p.parts}, "steps": {x: step_hash(doc, steps[x]) for x in p.steps}, "cables": {x: cable_hash(doc, x) for x in p.cables}}
    alive = {"parts": doc.parts, "steps": steps, "cables": doc.cables}
    old = data(doc).get("done", {})
    marks = {}
    for what, new in now.items():
        kept = {k: v for k, v in old.get(what, {}).items() if k in alive[what] and k not in new}
        marks[what] = {**kept, **(new if p.done else {})}
    doc.ext["guide"] = {**data(doc), "done": marks}
    ctx.label = "Marcar como hecho" if p.done else "Quitar la marca de hecho"
    return {"marked": sum(map(len, now.values())), "done": p.done}


class IllustrateParams(Params):
    steps: list[str] = Field([], description="Pasos que redibujar aunque estén al día; vacío = los que no tienen imagen o cambiaron")
    again: bool = Field(False, description="Redibuja todos")


@command("guide.illustrate", "Crear las imágenes de los pasos", kind="control", job=True, examples=[{}, {"again": True}])
def illustrate(ctx: Context, p: IllustrateParams) -> dict[str, Any]:
    """Dibuja una imagen por paso para la guía: la pieza que entra, en color, y lo ya montado, en gris. La hace el visor si hay una ventana abierta
    en el banco Armar; si no, el servidor. Se guardan con el proyecto y la guía avisa cuando dejan de corresponder al diseño."""
    if not ctx.doc.steps:
        raise A3DError("no_steps", "Todavía no hay pasos de armado.", hint="Créalos con steps.propose o steps.create.")
    if lost := [x for x in p.steps if x not in {s.id for s in ctx.doc.steps}]:
        raise A3DError("step_not_found", f"No existe el paso «{lost[0]}».", status=404)
    return images.illustrate(ctx, p.steps or None, p.again)


@command("guide.issue", "Registrar la copia impresa", kind="control")
def issue(ctx: Context) -> dict[str, Any]:
    """Anota que se imprimió o entregó la guía tal como está ahora. Desde entonces, guide.get dice en `edition` si el diseño cambió y qué,
    para no construir con un papel viejo. El código de edición sale también en el papel."""
    content = fingerprint(ctx.doc)
    code, when = code_of(content), time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    project = ctx.app.project
    project.results[EDITION] = json.dumps({"code": code, "when": when, "content": content}, ensure_ascii=False).encode()
    project.touch()
    ctx.app.publish_project(ctx.actor)
    ctx.emit("guide.changed", {"issued": code})
    return {"code": code, "when": when}


@command("guide.show", "Enseñar la guía", kind="session")
def show(ctx: Context) -> dict[str, Any]:
    """Abre la guía de construcción en la pantalla del usuario, en el banco Armar, lista para leer o imprimir."""
    if not ctx.doc.parts:
        raise A3DError("no_parts", "No hay piezas todavía.", hint="Importa un STEP primero.")
    ctx.session.mode = "steps"
    ctx.emit("guide.show")
    return {"shown": True}


# --- Imágenes ---------------------------------------------------------------------------------------


@router.get("/images/{sid}.jpg")
def image(sid: str, request: Request) -> Response:
    return Response(images.read(request.app.state.runtime, sid), media_type="image/jpeg", headers={"Cache-Control": "no-cache"})


@router.post("/images/{token}")
async def receive(token: str, request: Request) -> None:
    if int(request.headers.get("content-length") or 0) > 40_000_000:
        raise A3DError("file_too_large", "La imagen es demasiado grande.", status=413)
    await run_in_threadpool(images.receive, token, await request.body())
