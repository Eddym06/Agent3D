"""Requisitos del diseño: se escriben antes de calcular, se guardan con el proyecto y se vuelven a mirar tras cada cambio.

Cada uno acaba en `pass`, `fail` o `unknown`. Si no se puede medir o el cálculo está desfasado es `unknown`, nunca `pass`.
Los rápidos (peso, tamaño, resistencia ya calculada) se leen al momento; los que miden geometría o simulan se calculan con checks.run y
caducan cuando cambia el diseño.
"""

from __future__ import annotations

import hashlib
import json
import math
import time
from typing import Annotated, Any, Literal

import numpy as np
from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, ValidationError

from ...core.bus import Context, Params, command
from ...core.errors import A3DError
from ...core.models import Document
from ...core.project import new_id
from ..assembly.bounds import world_bounds
from ..assembly.collisions import CheckParams, check_collisions
from ..fea.run import listing
from ..fea.study import studies
from ..fits import stack
from ..motion.kinematics import DOFS
from ..motion.mjc import part_mass
from ..motion.simulate import design_key
from ..verify.gaps import Shapes, between
from ..verify.walls import walls_of
from . import function
from .function import Function
from .sweep import walk

KEY = "checks/informe.json"
MAX = 60
SEARCH = 25.0  # mm: más lejos de esto, la holgura se da por «más de 25»


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class Clearance(Model):
    """Holgura mínima entre dos piezas, donde están ahora."""

    kind: Literal["clearance"] = "clearance"
    a: str
    b: str
    min_mm: float = Field(gt=0, le=20, description="mm por lado")


class NoClash(Model):
    """Ninguna pieza se mete en otra, ni quieta ni en todo el recorrido de las juntas."""

    kind: Literal["no_clash"] = "no_clash"
    joints: list[str] | None = Field(None, description="Juntas que recorrer de tope a tope, una a una. null = todas las que tengan recorrido; [] = solo la posición actual")
    parts: list[str] = Field([], description="Mirar solo parejas con alguna de estas piezas; vacío = todas")
    tolerance_mm: float = Field(0.1, ge=0, le=5, description="Meterse menos que esto cuenta como contacto")


class Wall(Model):
    """Pared mínima de una pieza."""

    kind: Literal["wall"] = "wall"
    part: str
    min_mm: float = Field(gt=0, le=50)


class Mass(Model):
    """Peso máximo de unas piezas o de todo."""

    kind: Literal["mass"] = "mass"
    parts: list[str] = Field([], description="Vacío = todo el conjunto")
    max_kg: float = Field(gt=0)


class Size(Model):
    """Caber en una caja, por ejemplo la de la impresora."""

    kind: Literal["size"] = "size"
    parts: list[str] = Field([], description="Vacío = todo el conjunto, montado")
    max_mm: tuple[float, float, float] = Field(description="Largo, ancho y alto. Se prueba en cualquier orden de ejes")


class Strength(Model):
    """Factor de resistencia mínimo y, si se quiere, deformación máxima de un estudio."""

    kind: Literal["strength"] = "strength"
    study: str
    min_factor: float = Field(gt=0, le=100, description="Elígelo antes de calcular y no lo bajes para que salga")
    max_move_mm: float | None = Field(None, gt=0)


class Assembles(Model):
    """Que el mecanismo monte aunque cada pieza salga con su error de fabricación."""

    kind: Literal["assembles"] = "assembles"
    parts: list[str] = Field([], description="Vacío = todo el conjunto")
    min_percent: float = Field(99, gt=0, le=100, description="De cada cien conjuntos, cuántos entran")
    position_mm: float | None = Field(None, ge=0, le=2, description="Como `position` en fits.stack")
    size_mm: float | None = Field(None, ge=0, le=2, description="Como `size` en fits.stack")


Rule = Annotated[Clearance | NoClash | Wall | Mass | Size | Strength | Assembles | Function, Field(discriminator="kind")]
RULE: TypeAdapter[Any] = TypeAdapter(Rule)
SLOW = ("clearance", "no_clash", "wall", "assembles", "function")


def items(doc: Document) -> dict[str, dict[str, Any]]:
    out = {}
    for k, v in doc.ext.get("checks", {}).get("items", {}).items():
        try:
            out[k] = {"id": k, "name": str(v["name"]), "why": str(v.get("why", "")), "author": v.get("author", "human"), "rule": RULE.validate_python(v["rule"])}
        except (ValidationError, KeyError, TypeError):
            continue  # De otra versión o estropeado: no impide abrir el proyecto.
    return out


def _save(doc: Document, every: dict[str, dict[str, Any]]) -> None:
    doc.ext["checks"] = {**doc.ext.get("checks", {}), "items": {k: {"name": v["name"], "why": v["why"], "author": v["author"], "rule": v["rule"].model_dump(mode="json")} for k, v in every.items()}}


def _mm(v: float) -> str:
    return f"{v:.3g}".replace(".", ",") if abs(v) < 1 else f"{v:.2f}".rstrip("0").rstrip(".").replace(".", ",")


def _more(n: int, one: str, many: str) -> str:
    return f"{n} {one if n == 1 else many}"


def _refs(rule: Any) -> tuple[list[str], list[str]]:
    if isinstance(rule, Function):
        return function.refs(rule)
    parts = [getattr(rule, k) for k in ("a", "b", "part") if hasattr(rule, k)] + list(getattr(rule, "parts", []))
    return parts, list(getattr(rule, "joints", None) or [])


def _name(doc: Document, rule: Any) -> str:
    n = lambda p: doc.parts[p].name if p in doc.parts else "?"  # noqa: E731
    who = lambda ps: "todo el conjunto" if not ps else n(ps[0]) if len(ps) == 1 else f"{len(ps)} piezas"  # noqa: E731
    match rule:
        case Clearance():
            return f"{n(rule.a)} y {n(rule.b)}, a {_mm(rule.min_mm)} mm o más"
        case NoClash():
            return "Sin choques donde están" if rule.joints == [] else "Sin choques en todo el recorrido"
        case Wall():
            return f"{n(rule.part)}, pared de {_mm(rule.min_mm)} mm o más"
        case Mass():
            return f"Peso de {who(rule.parts)}, {_mm(rule.max_kg)} kg como mucho"
        case Size():
            return f"{who(rule.parts)[0].upper()}{who(rule.parts)[1:]} cabe en {' × '.join(map(_mm, rule.max_mm))} mm"
        case Function():
            return function.name_of(rule)
        case Assembles():
            return f"{who(rule.parts)[0].upper()}{who(rule.parts)[1:]} monta en {_mm(rule.min_percent)} de cada 100"
        case _:
            s = studies(doc).get(rule.study)
            return f"{s.name if s else 'Estudio'}, factor {_mm(rule.min_factor)} o más"


def _key(doc: Document, rule: Any) -> str:
    """Lo que, si cambia, obliga a volver a medir este requisito."""
    if isinstance(rule, Wall):
        geo = doc.parts[rule.part].geometry if rule.part in doc.parts else None
        rows: Any = [geo]
    elif isinstance(rule, Function):  # Parte siempre del montaje: dónde estén ahora las piezas no cuenta
        rows = design_key(doc)
    else:
        ids = [rule.a, rule.b] if isinstance(rule, Clearance) else list(doc.parts)
        rows = [(p, doc.parts[p].geometry, doc.parts[p].home.model_dump(), doc.parts[p].pose.model_dump()) for p in ids if p in doc.parts]
        if isinstance(rule, Assembles):  # El error depende de cómo se hace cada pieza
            rows.append([(p.id, p.supply, p.material) for p in doc.parts.values()])
        if isinstance(rule, NoClash):
            rows.append([(j.id, j.type, j.parent, j.child, j.origin, j.axis, j.axis2, j.limits and j.limits.model_dump()) for j in doc.joints.values()])
    return hashlib.sha256(json.dumps([rule.model_dump(mode="json"), rows], sort_keys=True).encode()).hexdigest()[:16]


Answer = dict[str, Any]


def _answer(status: str, text: str, **extra: Any) -> Answer:
    return {"status": status, "text": text, **extra}


def _missing(doc: Document, rule: Any) -> str | None:
    parts, joints = _refs(rule)
    if any(p not in doc.parts for p in parts):
        return "Falta una pieza que ya no está en el proyecto."
    if any(j not in doc.joints for j in joints):
        return "Falta una junta que ya no está en el proyecto."
    if isinstance(rule, Strength) and rule.study not in studies(doc):
        return "El estudio de resistencia se borró."
    return None


def _counts(row: dict[str, Any]) -> bool:
    """Vale para contestar. Una pieza de malla siempre sale como borrador, porque su forma es aproximada, pero con calidad normal su cifra sirve."""
    return not row["draft"] or row.get("quality") in ("normal", "fine")


def quick(ctx: Context, doc: Document, rule: Any) -> Answer:
    """Los que se contestan al momento."""
    store = ctx.app.project.geometry
    if isinstance(rule, Mass):
        ids = rule.parts or list(doc.parts)
        rows = [part_mass(doc, store, p) for p in ids]
        total, blind = sum(m for m, _ in rows), [doc.parts[p].name for p, (_, known) in zip(ids, rows, strict=True) if not known]
        if blind:
            return _answer("unknown", f"No se sabe el peso: sin material {', '.join(f'«{x}»' for x in blind[:4])}{' y más' if len(blind) > 4 else ''}.")
        return _answer("pass" if total <= rule.max_kg else "fail", f"Pesa {_mm(total)} kg.", value=round(total, 5), limit=rule.max_kg, unit="kg")
    if isinstance(rule, Size):
        ids = rule.parts or list(doc.parts)
        low, high = world_bounds(store, [doc.parts[p] for p in ids], home=True)
        size = np.array(high) - np.array(low)
        over = np.sort(size) - np.sort(np.array(rule.max_mm))
        return _answer("pass" if (over <= 1e-6).all() else "fail", f"Mide {' × '.join(_mm(float(v)) for v in size)} mm" + ("." if (over <= 1e-6).all() else f": se pasa {_mm(float(over.max()))} mm."),
                       value=[round(float(v), 3) for v in size], limit=list(rule.max_mm), unit="mm")
    study = studies(doc)[rule.study]
    every = [r for r in listing(ctx.app) if r["study"] == study.id]
    done = [r for r in every if r.get("kind", "stress") == "stress"]
    good = next((r for r in done if not r["stale"] and _counts(r)), None)
    if good is None:
        why = "Solo hay un borrador: calcula con calidad normal." if any(not r["stale"] for r in done) else "El último cálculo es de antes del cambio: vuelve a calcular." if done else "Todavía no se ha calculado."
        return _answer("unknown", why, needs="fea.solve", study=study.id)
    if good["factor"] is None:
        return _answer("unknown", "El material no tiene un límite con el que comparar.", study=study.id)
    weak, soft = good["factor"] < rule.min_factor, rule.max_move_mm is not None and good["max_displacement"] > rule.max_move_mm
    bends = next((r["load_factor"] for r in every if r.get("kind") == "buckling" and not r["stale"] and _counts(r) and r.get("load_factor")), None)
    if bends is not None and bends < rule.min_factor and not weak:
        return _answer("fail", f"Factor {_mm(good['factor'])}, pero se doblaría de lado con {_mm(bends)} veces la carga. Es una estimación, no una prueba.",
                       value=bends, limit=rule.min_factor, unit="", study=study.id, result=good["result"], estimate=True)
    if bends is None and not weak and not soft and good.get("may_buckle_at", math.inf) < rule.min_factor:
        return _answer("unknown", f"Factor {_mm(good['factor'])}, pero es fina y va comprimida: podría doblarse de lado antes. Calcula el pandeo.", needs="fea.buckling", study=study.id)
    return _answer("fail" if weak or soft else "pass", f"Factor {_mm(good['factor'])}, se mueve {_mm(good['max_displacement'])} mm. {'Con la forma aproximada por una malla: es' if good['draft'] else 'Es'} una estimación, no una prueba.",
                   value=good["factor"], limit=rule.min_factor, unit="", study=study.id, result=good["result"], estimate=True)


def slow(ctx: Context, doc: Document, rule: Any, tick: Any, label: str = "Prueba de función") -> Answer:
    store = ctx.geometry
    name = lambda p: doc.parts[p].name  # noqa: E731
    if isinstance(rule, Function):
        try:
            return function.test(ctx, doc, rule, label, tick)
        except A3DError as e:  # Una prueba que ya no se puede hacer no tumba las demás
            if e.code in ("cancelled", "project_changed"):
                raise
            return _answer("unknown", f"{e.message} {e.hint or ''}".strip())
    if isinstance(rule, Wall):
        geo = doc.geometries[doc.parts[rule.part].geometry]
        if not geo.closed or geo.volume <= 0:
            return _answer("unknown", "No es un sólido cerrado: no se puede medir la pared.")
        _, least = walls_of(store, geo.id, rule.min_mm)
        if least is None:
            return _answer("unknown", "No se pudo medir el espesor.")
        return _answer("pass" if least >= rule.min_mm - 1e-3 else "fail", f"La pared más fina mide {_mm(least)} mm.", value=round(least, 3), limit=rule.min_mm, unit="mm", parts=[rule.part])
    if isinstance(rule, Assembles):
        found = stack.study(doc, store, set(rule.parts) or None, {"position": rule.position_mm, "size": rule.size_mm}, 300, tick)["chains"]
        if not found:
            return _answer("unknown", "No hay ejes dentro de agujeros con los que sumar tolerancias.")
        bad = found[0]
        good, need = bad["assembles_percent"] >= rule.min_percent, bad["extra_clearance_mm"]["99"]
        tail = "" if good or not bad["critical_fits"] else f" Falta abrir {_mm(need)} mm por lado, sobre todo {bad['critical_fits'][0]['name']}."
        return _answer("pass" if good else "fail", f"Montarían {_mm(bad['assembles_percent'])} de cada 100.{tail} Es una estimación.", value=bad["assembles_percent"], limit=rule.min_percent, unit="%",
                       parts=bad["parts"][:20], margin=-need, estimate=True)
    if isinstance(rule, Clearance):
        pairs = check_collisions(ctx, CheckParams(parts=[rule.a], against=[rule.b], tolerance=0.02, include_hidden=True))["pairs"]
        deep = [r for r in pairs if (r["depth"] or 0) > 0.02 or r["kind"] == "touching_surface"]
        if deep:
            return _answer("fail", f"Se meten {_mm(deep[0]['depth'] or 0)} mm una en otra.", value=-(deep[0]["depth"] or 0), limit=rule.min_mm, unit="mm", parts=[rule.a, rule.b], point=deep[0]["point"])
        reach = min(SEARCH, rule.min_mm * 4)
        gaps = between(Shapes(doc, store), rule.a, rule.b, reach)
        if not gaps:
            return _answer("pass", f"Quedan más de {_mm(reach)} mm.", value=reach, limit=rule.min_mm, unit="mm", parts=[rule.a, rule.b])
        g = gaps[0]
        return _answer("pass" if g.gap >= rule.min_mm - max(1e-4, 0 if g.exact else g.accuracy) else "fail", f"Quedan {_mm(max(g.gap, 0))} mm por lado{'' if g.exact else f', ± {_mm(g.accuracy)}'}.",
                       value=round(g.gap, 4), limit=rule.min_mm, unit="mm", parts=[rule.a, rule.b], point=[round(float(v), 3) for v in g.point])
    only = set(rule.parts) or None
    found = check_collisions(ctx, CheckParams(parts=rule.parts, tolerance=rule.tolerance_mm, include_hidden=True, contacts=False))["pairs"]
    hard = [r for r in found if (r["depth"] or 0) > rule.tolerance_mm]
    if hard:
        r = hard[0]
        return _answer("fail", f"«{r['a_name']}» y «{r['b_name']}» se meten {_mm(r['depth'])} mm sin mover nada" + (f", y {_more(len(hard) - 1, 'pareja', 'parejas')} más." if len(hard) > 1 else "."),
                       value=round(r["depth"], 3), limit=rule.tolerance_mm, unit="mm", parts=[r["a"], r["b"]], point=r["point"])
    clashes, notes, chosen = walk(doc, store, rule.joints, only, rule.tolerance_mm, tick)
    if clashes:
        c = clashes[0]
        unit = "°" if DOFS[doc.joints[c.joint].type][0] == "r" else " mm"
        return _answer("fail", f"«{name(c.a)}» y «{name(c.b)}» chocan al llevar «{doc.joints[c.joint].name}» a {_mm(c.value)}{unit}" + (f", y hay {_more(len(clashes) - 1, 'choque', 'choques')} más." if len(clashes) > 1 else "."),
                       parts=[c.a, c.b], point=c.point, joint=c.joint, at=c.value, notes=notes,
                       clashes=[{"joint": x.joint, "a": x.a, "b": x.b, "at": x.value, "depth_mm": x.depth} for x in clashes[:20]])
    if notes and not chosen:
        return _answer("unknown", notes[0], notes=notes)
    many = f"Nada choca al recorrer {len(chosen)} junta{'s' if len(chosen) != 1 else ''} de tope a tope, una a una." if chosen else "Nada choca donde están las piezas."
    return _answer("unknown" if any("no se comprobó" in x for x in notes) else "pass", many, notes=notes)


def _stored(ctx: Context) -> dict[str, Any]:
    try:
        return dict(json.loads(ctx.app.project.results.get(KEY, b"{}")))
    except (ValueError, TypeError):
        return {}


def report(ctx: Context, doc: Document | None = None) -> dict[str, Any]:
    doc = doc or ctx.app.project.document
    kept, out = _stored(ctx), []
    for i in items(doc).values():
        rule = i["rule"]
        row = {"id": i["id"], "name": i["name"] or _name(doc, rule), "why": i["why"], "author": i["author"], "rule": rule.model_dump(mode="json", exclude={"motion", "run"})}
        if gone := _missing(doc, rule):
            row |= _answer("unknown", gone)
        elif rule.kind not in SLOW:
            row |= quick(ctx, doc, rule)
        else:
            old = kept.get(i["id"])
            if old is None:
                row |= _answer("unknown", "Sin comprobar.", needs="checks.run")
            elif old["key"] != _key(doc, rule):
                row |= _answer("unknown", "El diseño cambió desde la última vez: vuelve a comprobar.", needs="checks.run", before=old["answer"]["status"])
            else:
                row |= old["answer"]
        out.append(row)
    from .final import last

    return {"checks": out, "final": last(ctx, doc), "counts": {s: sum(r["status"] == s for r in out) for s in ("pass", "fail", "unknown")},
            "note": "Cumplir estos requisitos no demuestra que el diseño sea seguro: solo se miró lo que está escrito aquí."}


class AddParams(Params):
    rule: Rule = Field(description="Qué se exige; `kind` decide los demás campos")
    name: str = Field("", max_length=120, description="Vacío = se redacta solo")
    why: str = Field("", max_length=300, description="De dónde sale: quién lo pidió o qué evita")


@command("checks.add", "Añadir un requisito", kind="edit", examples=[
    {"rule": {"kind": "no_clash"}, "why": "La mandíbula recorre todo el husillo"}, {"rule": {"kind": "clearance", "a": "p_1a2b3c4d", "b": "p_5e6f7a8b", "min_mm": 0.3}},
    {"rule": {"kind": "strength", "study": "st_1a2b3c4d", "min_factor": 3, "max_move_mm": 0.5}}, {"rule": {"kind": "mass", "max_kg": 2.5}}])
def add(ctx: Context, p: AddParams) -> dict[str, Any]:
    """Escribe algo que el diseño tiene que cumplir. Queda guardado con el proyecto y se vuelve a mirar después de cada cambio.
    Apunta los requisitos del usuario en cuanto los diga, antes de calcular: así el resultado no influye en el listón.
    Si se mueve, escribe también su trabajo con `function`. Compruébalos con checks.run."""
    every = items(ctx.doc)
    if len(every) >= MAX:
        raise A3DError("too_many_checks", f"Hay {MAX} requisitos, el máximo.", hint="Quita alguno con checks.remove.")
    rule = _validate(ctx, p.rule)
    cid = new_id("rq")
    every[cid] = {"name": p.name.strip(), "why": p.why.strip(), "author": ctx.actor, "rule": rule}
    _save(ctx.doc, every)
    return {"id": cid, "name": p.name.strip() or _name(ctx.doc, rule)}


def _validate(ctx: Context, rule: Any, old: Any = None) -> Any:
    if isinstance(rule, Function):
        rule = function.fill(ctx, rule, old)
    parts, joints = _refs(rule)
    for pid in parts:
        ctx.part(pid)
    for j in joints:
        if j not in ctx.doc.joints:
            raise A3DError("joint_not_found", f"No existe la junta «{j}».", status=404, details={"known": list(ctx.doc.joints)[:50]})
        if ctx.doc.joints[j].type in ("fixed", "ball"):
            raise A3DError("params_invalid", f"«{ctx.doc.joints[j].name}» no tiene un recorrido que comprobar.", status=422)
    if isinstance(rule, Clearance) and rule.a == rule.b:
        raise A3DError("params_invalid", "La holgura es entre dos piezas distintas.", status=422)
    if isinstance(rule, Strength) and rule.study not in studies(ctx.doc):
        raise A3DError("study_not_found", "No existe ese estudio.", status=404, hint="Mira fea.list_studies.", details={"known": list(studies(ctx.doc))})
    return rule


class UpdateParams(Params):
    check: str
    rule: Rule | None = None
    name: str | None = Field(None, max_length=120)
    why: str | None = Field(None, max_length=300)


@command("checks.update", "Cambiar un requisito", kind="edit", examples=[{"check": "rq_1a2b3c4d", "rule": {"kind": "mass", "max_kg": 3}, "why": "El cliente acepta 3 kg"}])
def update(ctx: Context, p: UpdateParams) -> dict[str, Any]:
    """Cambia un requisito. Aflojarlo porque no se cumple es decisión del usuario: pregúntale antes y escribe el motivo en `why`."""
    every = items(ctx.doc)
    old = _get(every, p.check)
    if p.rule is not None:
        old["rule"] = _validate(ctx, p.rule, old["rule"])
    old["name"] = old["name"] if p.name is None else p.name.strip()
    old["why"] = old["why"] if p.why is None else p.why.strip()
    _save(ctx.doc, every)
    return {"id": p.check, "name": old["name"] or _name(ctx.doc, old["rule"])}


def _get(every: dict[str, dict[str, Any]], cid: str) -> dict[str, Any]:
    if cid not in every:
        raise A3DError("check_not_found", "Ese requisito no existe.", status=404, hint="Mira checks.list.", details={"known": list(every)})
    return every[cid]


class RemoveParams(Params):
    check: str


@command("checks.remove", "Quitar un requisito", kind="edit")
def remove(ctx: Context, p: RemoveParams) -> dict[str, Any]:
    """Quita un requisito. Se puede deshacer. No lo quites porque falle: díselo al usuario."""
    every = items(ctx.doc)
    _get(every, p.check)
    del every[p.check]
    _save(ctx.doc, every)
    return {"removed": p.check}


@command("checks.list", "Leer los requisitos")
def list_(ctx: Context) -> dict[str, Any]:
    """Requisitos del diseño con su estado: pass (se cumple), fail (no) o unknown (sin medir, desfasado o no se puede saber).
    `text` dice lo medido y `needs` qué comando falta para saberlo. Un unknown nunca se cuenta como cumplido."""
    return report(ctx)


class RunParams(Params):
    checks: list[str] = Field([], description="Solo estos; vacío = todos los que haya que volver a medir")
    force: bool = Field(False, description="Volver a medir también los que siguen al día")


@command("checks.run", "Comprobar los requisitos", kind="control", job=True, examples=[{}])
def run(ctx: Context, p: RunParams) -> dict[str, Any]:
    """Mide los requisitos pendientes o desfasados y devuelve todos con su estado. Hazlo después de cada cambio del diseño.
    no_clash mueve cada junta de tope a tope en 17 posiciones con la geometría real y acota dónde empieza el choque; las juntas se
    mueven una a una, no todas a la vez, y un roce muy breve entre dos posiciones puede escaparse.
    `function` simula y da en `expect` lo medido en cada condición; si falla, `run` es la simulación, para verla.
    La resistencia no se calcula aquí: si sale unknown con `needs: fea.solve`, lánzala con ese estudio."""
    doc, app, project = ctx.doc, ctx.app, ctx.app.project
    every, kept = items(doc), _stored(ctx)
    for c in p.checks:
        _get(every, c)
    todo = [i for i in every.values() if (not p.checks or i["id"] in p.checks) and i["rule"].kind in SLOW and not _missing(doc, i["rule"])
            and (p.force or kept.get(i["id"], {}).get("key") != _key(doc, i["rule"]))]
    fresh = {}
    for n, i in enumerate(todo):
        label = i["name"] or _name(doc, i["rule"])
        ctx.job.progress(n / len(todo), label)
        real = ctx.job.progress
        ctx.job.progress = lambda *_: None  # type: ignore[method-assign]  # Los pasos internos no mueven esta barra
        try:
            def tick(f: float, n: int = n, label: str = label, real: Any = real) -> None:
                ctx.job.check()
                real((n + f) / len(todo), label)

            fresh[i["id"]] = {"key": _key(doc, i["rule"]), "answer": slow(ctx, doc, i["rule"], tick, label), "at": time.time()}
        finally:
            ctx.job.progress = real  # type: ignore[method-assign]
    with app.bus.lock:
        if app.project is not project:
            raise A3DError("project_changed", "Se abrió otro proyecto mientras se comprobaba.", hint="Vuelve a comprobar.")
        now = items(project.document)
        project.results[KEY] = json.dumps({k: v for k, v in {**_stored(ctx), **fresh}.items() if k in now}, ensure_ascii=False).encode()
        project.touch()
        out = report(ctx)
    app.publish_project(ctx.actor)
    ctx.emit("checks.finished", {"counts": out["counts"]})
    return {**out, "measured": len(fresh)}


from . import final  # noqa: E402, F401  Usa lo de arriba y registra la prueba final
