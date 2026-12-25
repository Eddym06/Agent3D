"""Revisión de riesgos: contexto declarado más reglas sobre geometría, juntas y materiales. Nunca dice que algo es seguro."""

from __future__ import annotations

import hashlib
import json
import time
from typing import Any

from pydantic import Field

from ...core.bus import Context, Params, command, registry
from ...core.errors import A3DError
from ...core.models import Document
from ...core.project import Project
from . import rules

KEY = "safety/informe.json"
NOTE = ("Lista de riesgos posibles, no un certificado. Que un riesgo no aparezca no significa que no exista: estas reglas solo ven la geometría, las juntas, "
        "los materiales y lo que hayas contado. Decide con pruebas físicas y, si alguien puede hacerse daño, con un profesional.")
CONTEXT: dict[str, Any] = {"use": "", "carries_load": None, "load_n": None, "holds_people": None, "children": None, "min_age": None, "fixed": None, "food": None, "outdoors": None, "max_temp": None}


class ContextParams(Params):
    use: str | None = Field(None, max_length=400, description="Para qué es y quién lo usa, en una frase")
    carries_load: bool | None = Field(None, description="¿Aguanta peso o fuerza?")
    load_n: float | None = Field(None, ge=0, le=1e7, description="Carga prevista, N")
    holds_people: bool | None = Field(None, description="¿Sostiene a una persona, o alguien queda debajo?")
    children: bool | None = Field(None, description="¿Lo usan niños o está a su alcance?")
    min_age: float | None = Field(None, ge=0, le=99, description="Edad mínima prevista, años")
    fixed: bool | None = Field(None, description="¿Va atornillado o fijado a algo?")
    food: bool | None = Field(None, description="¿Toca alimentos?")
    outdoors: bool | None = Field(None, description="¿Está a la intemperie?")
    max_temp: float | None = Field(None, ge=-60, le=2000, description="Temperatura máxima, °C")


def context(doc: Document) -> dict[str, Any]:
    raw = (doc.ext.get("safety") or {}).get("context") or {}
    try:  # Puede venir de un archivo ajeno.
        return {**CONTEXT, **{k: v for k, v in ContextParams.model_validate(raw).model_dump().items() if v is not None}}
    except ValueError:
        return dict(CONTEXT)


def _notes(doc: Document) -> dict[str, dict[str, str]]:
    raw = (doc.ext.get("safety") or {}).get("notes")
    return {k: v for k, v in raw.items() if isinstance(v, dict)} if isinstance(raw, dict) else {}


@command("safety.set_context", "Contar cómo se usará", kind="edit", examples=[{"use": "Soporte de pared para una bici", "carries_load": True, "load_n": 150, "children": False}])
def set_context(ctx: Context, p: ContextParams) -> dict[str, Any]:
    """Guarda cómo se usará el objeto: es lo que decide qué riesgos importan. Solo cambia lo que envíes; null vuelve a «no se sabe».
    Pregúntaselo al usuario y escribe lo que él diga: no lo supongas. Devuelve lo que sabes y lo que falta preguntar."""
    now = {**context(ctx.doc), **{k: getattr(p, k) for k in p.model_fields_set}}
    now["use"] = now["use"] or ""
    ctx.doc.ext["safety"] = {**(ctx.doc.ext.get("safety") or {}), "context": {k: v for k, v in now.items() if v not in (None, "")}}
    return {"context": now, "questions": rules.questions(now, ctx.doc)}


def design_key(project: Project) -> str:
    doc = project.document
    parts = [(p.id, p.geometry, p.material, p.density, p.supply, p.visible, [round(v, 3) for v in (*p.home.position, *p.home.quat)]) for p in doc.parts.values()]
    joints = [j.model_dump(exclude={"value", "name"}) for j in doc.joints.values()] + [c.model_dump(exclude={"name"}) for c in doc.couplings.values()]
    return hashlib.sha256(json.dumps([parts, joints, context(doc), sorted(k for k in project.results if k.startswith("fea/"))], sort_keys=True, default=str).encode()).hexdigest()[:16]


@command("safety.review", "Revisar riesgos", kind="control", job=True)
def review(ctx: Context) -> dict[str, Any]:
    """Busca riesgos para las personas en el diseño: piezas que un niño puede tragar, dedos atrapados al mover una junta, vuelcos, filos, piezas impresas que cargan,
    calor, alimentos, falta de cálculos. Cada uno trae `why`, en qué se basa (`basis`), qué falta por saber (`unknown`), qué prueba física haría falta (`test`) y qué
    hacer (`action`). `questions` es lo que conviene preguntar al usuario y guardar con safety.set_context; `not_checked`, lo que no se pudo mirar.
    Nunca digas que el diseño es seguro, tampoco si la lista sale vacía: di qué se miró y qué falta."""
    doc, store, job, project = ctx.doc, ctx.geometry, ctx.job, ctx.app.project
    if not doc.parts:
        raise A3DError("no_parts", "No hay piezas que revisar.", hint="Importa un STEP primero.")
    c, gaps = context(doc), rules.blind(doc)
    job.progress(0.05, "Mirando qué se mueve")
    found = rules.moving(doc, store, c, job.check, gaps)
    job.progress(0.7, "Mirando tamaños, filos y apoyo")
    found += rules.small_parts(doc, store, c) + rules.tipping(doc, store, c) + rules.edges(doc, store, c)
    job.progress(0.9, "Mirando materiales y cálculos")
    known = {s.name for s in registry.all()}
    done = ctx.app.bus.execute("fea.list_results", {}, actor=ctx.actor).result if "fea.list_results" in known else []
    found += rules.strength(doc, c, [r for r in done or [] if r.get("kind", "stress") == "stress"]) + rules.surroundings(doc, c) + rules.loose(doc)
    found.sort(key=lambda r: rules.ORDER[r["level"]])
    report = {"created": time.time(), "design": design_key(project), "context": c, "risks": found, "not_checked": gaps, "note": NOTE}
    with ctx.app.bus.lock:
        if ctx.app.project is not project:
            raise A3DError("project_changed", "Se abrió otro proyecto mientras se revisaba.", hint="Vuelve a revisar.")
        project.results[KEY] = json.dumps(report, ensure_ascii=False).encode()
        project.touch()
    ctx.app.publish_project(ctx.actor)
    ctx.emit("safety.finished", {"risks": len(found)})
    return _present(project, report)


def _present(project: Project, report: dict[str, Any]) -> dict[str, Any]:
    doc = project.document
    notes = _notes(doc)
    risks = [{**r, "handled": r["id"] in notes, "note": str(notes.get(r["id"], {}).get("note", "")), "by": notes.get(r["id"], {}).get("by")} for r in report["risks"]]
    return {**report, "risks": risks, "open": sum(not r["handled"] for r in risks), "questions": rules.questions(context(doc), doc), "stale": design_key(project) != report["design"]}


def _report(ctx: Context) -> dict[str, Any] | None:
    raw = ctx.app.project.results.get(KEY)
    try:
        return _present(ctx.app.project, json.loads(raw)) if raw else None
    except (ValueError, KeyError, TypeError, AttributeError):
        return None


@command("safety.get_report", "Leer la revisión de riesgos")
def get_report(ctx: Context) -> dict[str, Any]:
    """Última revisión de safety.review, guardada con el proyecto, y el contexto de uso declarado. `stale` = el diseño o el contexto cambiaron después.
    `report` es null si nunca se ha revisado."""
    c = context(ctx.doc)
    return {"report": _report(ctx), "context": c, "questions": rules.questions(c, ctx.doc)}


class NoteParams(Params):
    risk: str = Field(description="Id del riesgo")
    note: str = Field("", max_length=500, description="Qué se hizo o se decidió, por ejemplo «Probado con 300 N sin deformarse»")
    handled: bool = Field(True, description="false lo vuelve a poner pendiente")


@command("safety.note", "Anotar un riesgo", kind="edit", examples=[{"risk": "r_1a2b3c4d5e", "note": "Se añadió una tapa sobre la bisagra"}])
def note(ctx: Context, p: NoteParams) -> dict[str, Any]:
    """Anota qué se hizo con un riesgo y lo pasa a atendidos. Atendido no es seguro: el riesgo sigue en el informe con la nota.
    La IA solo debe usarlo con lo que el usuario haya dicho o hecho, nunca para vaciar la lista."""
    report, notes = _report(ctx), dict(_notes(ctx.doc))
    known = [r["id"] for r in report["risks"]] if report else []
    if p.risk not in known and p.risk not in notes:
        raise A3DError("risk_not_found", "Ese riesgo no está en la última revisión.", status=404, hint="Mira safety.get_report.", details={"known": known[:50]})
    if p.handled:
        if not p.note.strip():
            raise A3DError("note_needed", "Escribe qué se hizo o se decidió: sin eso no queda constancia.", status=422)
        notes[p.risk] = {"note": p.note.strip(), "by": ctx.actor}
    else:
        notes.pop(p.risk, None)
    ctx.doc.ext["safety"] = {**(ctx.doc.ext.get("safety") or {}), "notes": notes}
    return {"risk": p.risk, "handled": p.handled}
