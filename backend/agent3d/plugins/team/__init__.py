"""Varias IA a la vez en el mismo proyecto: quién es cada una, qué módulo hace, qué encajes respeta y cómo entrega.

`state.py` lleva quién está y vigila cada cambio; `plan.py`, el reparto que se guarda; `review.py`, la revisión al entregar.
"""

from __future__ import annotations

import time
from typing import TYPE_CHECKING, Any, Literal

from fastapi import APIRouter, Request
from pydantic import Field

from ...core.bus import Context, Params, command
from ...core.errors import A3DError
from ...core.sharing import leaves
from . import plan as sheet
from .review import inspect
from .state import COSMETIC, MAX_MEMBERS, Member, Team, _teams, forget, team_of

if TYPE_CHECKING:
    from ...core.runtime import Runtime

router = APIRouter()
STATUS = {"todo": "sin empezar", "working": "en marcha", "delivered": "entregado, falta aceptarlo", "returned": "devuelto", "accepted": "aceptado"}
RULES = ("Pon tu nombre en `as` en todas las llamadas. Cambia solo lo de tu módulo y respeta sus encajes; lo ajeno se pide con team.ask. "
         "Si una llamada dice changed_meanwhile, lee de nuevo y pon tu cambio encima. Al acabar, team.deliver.")


# Lo primero que lee quien entra con un papel. El detalle, en skill/guides/equipo.md
DUTY = {
    "workshop": ("Pon tu nombre en `as` en todas las llamadas. 1) Lee plan.md y monta ya el entorno de la Demo (scenes). 2) team.wait hasta que quien diseña te avise. "
                 "3) Prepara la fabricación (making) y los pasos de armado (steps), y compruébalos. Si el diseño cambia, rehaz solo los pasos que salgan sin comprobar. No cambias piezas: pídelo con team.ask."),
    "parts": ("Pon tu nombre en `as` en todas las llamadas. Haz el componente que falta, entero: forma, ficha con fuentes y lógica, y cómo se atornilla. "
              "Enseña la lámina antes de darlo por bueno, avisa con team.ask cuando esté y sal con team.leave. No tocas el diseño."),
}


def setup(rt: Runtime) -> None:
    team = _teams[rt] = Team(rt)
    rt.bus.gates.append(team.gate)
    rt.bus.after.append(team.after)
    rt.guards.append(team.guard)
    rt.replacing.append(team.opening)
    rt.private = team.private
    rt.closers.append(lambda: team.benches.drop(wait=True))
    rt.hub.listen(lambda e: forget(rt) if e.type == "project.opened" else None)


@router.get("")
def state(request: Request) -> dict[str, Any]:
    return team_of(request.app.state.runtime).public()


def _me(ctx: Context) -> Member:
    if not ctx.by:
        raise A3DError("team_unknown", "Falta decir quién eres.", status=409, hint="Entra con team.join y pon tu nombre en `as`.")
    return team_of(ctx.app).get(ctx.by)


def _boss(ctx: Context) -> str:
    """Quien puede repartir y aceptar: la persona o la directora. Devuelve cómo firma."""
    if ctx.actor != "agent":
        return sheet.PERSON
    if not _me(ctx).director:
        raise A3DError("reserved", "Eso solo lo hacen la directora y la persona.", status=403, hint="Pídeselo a la directora con team.ask.")
    return ctx.by or ""


def _module(ctx: Context, key: str, short: bool = False) -> dict[str, Any]:
    doc = ctx.app.project.document
    x = sheet.modules(doc)[key]
    parts = sheet.own_parts(doc, key)
    row = {"module": key, "name": x["name"], "who": x["who"], "status": x["status"], "about": STATUS[x["status"]], "problems": [p["text"] for p in x["problems"]], "note": x["note"]}
    return {**row, "parts": len(parts)} if short else {**row, "brief": x["brief"], "parts": [{"part": p, "name": doc.parts[p].name} for p in parts]}


def _brief_fits(doc: Any, key: str | None = None) -> list[dict[str, Any]]:
    return [{k: v for k, v in f.items() if v not in (None, [], "")} for f in sheet.read(doc)["fits"].values() if key is None or key in f["between"]]


class JoinParams(Params):
    name: str = Field(max_length=40, description="Nombre corto: brazo, base…")
    director: bool = Field(False, description="Reparte y acepta. Solo una")
    role: Literal["design", "workshop", "parts"] | None = Field(None, description="workshop = entorno y luego fabricación; parts = componentes que faltan")
    module: str | None = Field(None, description="Módulo libre que coges")
    back: bool = Field(False, description="Ya estabas y se cortó la conexión")


@command("team.join", "Entrar en el equipo", kind="control", examples=[{"name": "taller", "role": "workshop"}])
def join(ctx: Context, p: JoinParams) -> dict[str, Any]:
    """Entra con un nombre, que luego va en `as` en cada llamada. Úsalo solo si trabajáis varias IA a la vez. Devuelve tu encargo y sus encajes."""
    team = team_of(ctx.app)
    if p.module and (mine := sheet.modules(ctx.doc)[sheet.find(ctx.doc, p.module)])["who"] not in (None, sheet.slug(p.name)):
        raise A3DError("module_taken", f"El módulo «{p.module}» ya es de «{mine['who']}».", status=409, hint="Coge uno libre o pide a la directora que lo cambie.")
    me = team.join(p.name, p.director, p.back, ctx.app.project.revision, p.role)
    if p.module:
        key = sheet.find(ctx.doc, p.module)
        sheet.write(ctx.app, lambda plan: plan["modules"].update({key: {**plan["modules"][key], "who": me.name}}))
        team.announce()
    doc = ctx.app.project.document
    mine_ = [k for k, x in sheet.modules(doc).items() if x["who"] == me.name]
    return {"as": me.name, "director": me.director, "role": me.role, "rules": DUTY.get(me.role, RULES), "goal": sheet.read(doc)["goal"], "yours": [_module(ctx, k) for k in mine_],
            "fits": _brief_fits(doc) if me.director else [f for k in mine_ for f in _brief_fits(doc, k)], "team": [m.name for m in team.present()],
            "free_modules": [k for k, x in sheet.modules(doc).items() if x["who"] is None], "messages": team.take(me.name)}


@command("team.leave", "Salir del equipo", kind="control")
def leave(ctx: Context) -> dict[str, Any]:
    """Sales. Tu módulo y sus piezas se quedan."""
    me = _me(ctx)
    team_of(ctx.app).leave(me.name)
    return {"left": me.name}


class StatusParams(Params):
    doing: str | None = Field(None, max_length=80, description="Lo que estás haciendo, para que la persona lo lea")
    module: str | None = Field(None, description="En cuál trabajas, si llevas varios")


@command("team.status", "Ver el equipo")
def status(ctx: Context, p: StatusParams) -> dict[str, Any]:
    """Quién está, módulos con su estado, encajes y tus mensajes nuevos."""
    team = team_of(ctx.app)
    if ctx.by and (p.doing is not None or p.module):
        me = _me(ctx)
        me.doing = me.doing if p.doing is None else p.doing.strip()
        me.module = sheet.find(ctx.doc, p.module) if p.module else me.module
        team.announce()
    plan = sheet.read(ctx.doc)
    return {**team.public(), "goal": plan["goal"], "modules": [_module(ctx, k) for k in plan["modules"]], "fits": _brief_fits(ctx.doc),
            "messages": team.take(ctx.by) if ctx.by else [m for m in plan["messages"] if m["to"] == sheet.PERSON and not m["done"]]}


class PlanParams(Params):
    goal: str | None = Field(None, max_length=600, description="Qué se construye")
    modules: list[sheet.ModuleSpec] = Field([], max_length=12, description="Se añaden o cambian por su nombre")
    fits: list[sheet.FitSpec] = Field([], max_length=40, description="Encajes, antes de empezar y en mm del mundo: name, between, kind y box{at,to} | axis{at,dir,d} | holes{points,dir,d} | measure{param,value}.")
    remove: list[str] = Field([], description="Módulos o encajes que sobran, por su nombre")


@command("team.plan", "Repartir el trabajo", kind="control", examples=[
    {"modules": [{"name": "brazo", "brief": "Dos eslabones con codo", "who": "brazo"}], "fits": [{"name": "hombro", "kind": "axis", "between": ["base", "brazo"], "at": [0, 0, 60], "d": 20}]}])
def plan_(ctx: Context, p: PlanParams) -> dict[str, Any]:
    """Directora: divide en módulos, fija los encajes y di quién hace cada uno. Cada módulo, su propio diseño."""
    sender = _boss(ctx)
    doc = ctx.doc
    told: dict[str, list[str]] = {}

    def change(plan: dict[str, Any]) -> None:
        table, joins = dict(plan["modules"]), dict(plan["fits"])
        if p.goal is not None:
            plan["goal"] = p.goal.strip()
        for name in p.remove:
            key = sheet.slug(name)
            if key not in table and key not in joins:
                raise A3DError("module_not_found", f"No hay ningún módulo ni encaje «{name}».", status=404, details={"modules": list(table), "fits": list(joins)})
            table.pop(key, None)
            joins.pop(key, None)
        for m in p.modules:
            key = sheet.slug(m.name)
            if not key:
                raise A3DError("params_invalid", f"«{m.name}» no vale como nombre de módulo.", status=422)
            old = table.get(key) or {"name": m.name.strip(), "brief": "", "who": None, "parts": [], "status": "todo", "note": "", "problems": []}
            new = {**old, **({"brief": m.brief.strip()} if m.brief is not None else {}), **({"who": sheet.slug(m.who) or None} if m.who is not None else {})}
            if m.parts is not None:
                for pid in m.parts:
                    ctx.part(pid)
                    if other := next((k for k, x in table.items() if k != key and pid in x["parts"]), None):
                        table[other] = {**table[other], "parts": [x for x in table[other]["parts"] if x != pid]}
                new["parts"] = list(dict.fromkeys(m.parts))
            if new != old and new["who"] and new["who"] != sender:
                told.setdefault(new["who"], []).append(f"módulo «{new['name']}»")
            table[key] = new
        for f in p.fits:
            key = sheet.slug(f.name)
            row = {**f.model_dump(mode="json"), "between": [sheet.slug(b) for b in f.between]}
            if lost := [b for b in row["between"] if b not in table]:
                raise A3DError("module_not_found", f"El encaje «{f.name}» nombra un módulo que no existe: {', '.join(lost)}.", status=404, details={"known": list(table)})
            if joins.get(key) != row:
                for b in row["between"]:
                    if table[b]["status"] in ("delivered", "accepted"):
                        table[b] = {**table[b], "status": "working"}
                    if (who := table[b]["who"]) and who != sender:
                        told.setdefault(who, []).append(f"encaje «{f.name}»")
            joins[key] = row
        joins = {k: f for k, f in joins.items() if all(b in table for b in f["between"])}
        if len(table) > 12 or len(joins) > 40:
            raise A3DError("too_many", "Son demasiados módulos o encajes (12 y 40 como mucho).", status=422)
        plan["modules"], plan["fits"] = table, joins
        for who, what in told.items():
            sheet.message(plan, sender, who, f"Reparto al día: {', '.join(dict.fromkeys(what))}. Míralo con team.status.", kind="news")

    sheet.write(ctx.app, change)
    team = team_of(ctx.app)
    team.announce()
    now = ctx.app.project.document
    here = {m.name for m in team.present()}
    absent = sorted({x["who"] for x in sheet.modules(now).values() if x["who"]} - here)
    del doc
    return {"modules": [_module(ctx, k, short=True) for k in sheet.modules(now)], "fits": len(sheet.read(now)["fits"]), "not_here_yet": absent}


class AskParams(Params):
    to: str | None = Field(None, description="IA, módulo, «directora», «persona» o, al indicar, «todas». Vacío = dueño de `part`")
    text: str = Field(min_length=1, max_length=1000)
    part: str | None = None


def _receiver(ctx: Context, to: str | None, part: str | None) -> str:
    team, doc = team_of(ctx.app), ctx.doc
    if part:
        ctx.part(part)
    if to is None:
        m = sheet.owners(doc).get(part or "")
        to = sheet.modules(doc)[m]["who"] if m else None
    key = sheet.slug(to or sheet.DIRECTOR)
    if key in sheet.modules(doc) and key not in team.members:
        key = sheet.modules(doc)[key]["who"] or sheet.DIRECTOR
    if key == sheet.DIRECTOR and key not in team.members:
        key = next((m.name for m in team.present() if m.director), sheet.PERSON)
    if key != sheet.PERSON and key not in team.members and key not in {x["who"] for x in sheet.modules(doc).values()}:
        raise A3DError("team_unknown", f"No hay nadie que se llame «{to}».", status=404, details={"known": [*team.members, *sheet.modules(doc), sheet.PERSON]})
    return key


@command("team.ask", "Pedir algo a otra IA", kind="control", targets=lambda p: [p.part] if p.part else [], examples=[{"part": "p_1a2b3c4d", "text": "Baja el taladro 2 mm"}])
def ask(ctx: Context, p: AskParams) -> dict[str, Any]:
    """Pide un cambio en lo que no es tuyo. Le llega al dueño; su respuesta te avisa."""
    me, to = _me(ctx), _receiver(ctx, p.to, p.part)
    if to == me.name:
        raise A3DError("params_invalid", "Eso es tuyo: cámbialo tú.", status=422)
    out = sheet.write(ctx.app, lambda plan: sheet.message(plan, me.name, to, p.text, p.part))
    team_of(ctx.app).announce()
    return {"message": out["id"], "to": to}


class AnswerParams(Params):
    message: str = Field(description="Id del mensaje")
    text: str = Field(min_length=1, max_length=1000, description="Qué hiciste, o por qué no")


@command("team.answer", "Contestar", kind="control")
def answer(ctx: Context, p: AnswerParams) -> dict[str, Any]:
    """Contesta a una petición y la cierra."""
    who = ctx.by if ctx.actor == "agent" else sheet.PERSON
    if ctx.actor == "agent":
        _me(ctx)

    def change(plan: dict[str, Any]) -> None:
        for i, m in enumerate(plan["messages"]):
            if m["id"] == p.message and (m["to"] == who or ctx.actor != "agent"):
                plan["messages"] = [*plan["messages"][:i], {**m, "done": True, "reply": p.text.strip()}, *plan["messages"][i + 1:]]
                return
        raise A3DError("message_not_found", "Ese mensaje no existe o no es para ti.", status=404, details={"yours": [m["id"] for m in plan["messages"] if m["to"] == who and not m["done"]]})

    sheet.write(ctx.app, change)
    team_of(ctx.app).announce()
    return {"answered": p.message}


class DeliverParams(Params):
    module: str | None = Field(None, description="Vacío = el tuyo")
    note: str = Field("", max_length=600, description="Qué has hecho y qué falta por saber")


def _same(ctx: Context, module: str) -> None:
    """Nadie cambió el módulo mientras se revisaba."""
    parts = set(sheet.modules(ctx.doc)[module]["parts"])
    now = ctx.app.project.document
    if module not in sheet.modules(now) or set(sheet.modules(now)[module]["parts"]) != parts or sheet.read(now)["fits"] != sheet.read(ctx.doc)["fits"] or any(
            parts & set(k[1:]) and k[2:] not in COSMETIC for k in leaves(ctx.doc, now)):
        raise A3DError("changed_meanwhile", "El módulo o sus encajes cambiaron mientras se revisaban.", status=409, hint="Repite la llamada.")


def _settle(ctx: Context, module: str, status: str, problems: list[dict[str, Any]], note: str | None, to: str | None, text: str) -> None:
    sender = ctx.by if ctx.actor == "agent" else sheet.PERSON

    def change(plan: dict[str, Any]) -> None:
        old = plan["modules"][module]
        plan["modules"] = {**plan["modules"], module: {**old, "status": status, "problems": problems, "note": old["note"] if note is None else note, "at": round(time.time(), 1)}}
        if to and to != sender:
            sheet.message(plan, sender or "", to, text, kind="news")

    with ctx.app.bus.lock:
        ctx.job.check()
        _same(ctx, module)
        sheet.write(ctx.app, change)
    team_of(ctx.app).announce()


@command("team.deliver", "Entregar un módulo", kind="control", job=True, examples=[{"note": "Codo con tope a 120°"}])
def deliver(ctx: Context, p: DeliverParams) -> dict[str, Any]:
    """Entrega tu módulo. Se revisa solo: encajes, choques con los vecinos, juntas y avisos pendientes. Si falla, vuelve con el motivo. Es un borrador, no una certificación."""
    me = _me(ctx) if ctx.actor == "agent" else None
    if p.module:
        key = sheet.find(ctx.doc, p.module)
    else:
        mine = [k for k, x in sheet.modules(ctx.doc).items() if me and x["who"] == me.name and x["status"] != "accepted"]
        if len(mine) != 1:
            raise A3DError("module_not_found", "No tienes un módulo abierto." if not mine else "Tienes varios módulos: di cuál.", status=409, details={"yours": mine})
        key = mine[0]
    x = sheet.modules(ctx.doc)[key]
    if me and not me.director and x["who"] != me.name:
        raise A3DError("not_yours", f"El módulo «{x['name']}» es de «{x['who']}».", status=403)
    found = inspect(ctx, key)
    boss = next((m.name for m in team_of(ctx.app).present() if m.director), sheet.PERSON)
    good = not found["problems"]
    _settle(ctx, key, "delivered" if good else "returned", found["problems"][:20], p.note.strip(), boss if good else None, f"«{x['name']}» está entregado y pasa la revisión. Míralo y acéptalo o devuélvelo con team.review.")
    return {"draft": True, "module": key, "delivered": good, "status": "delivered" if good else "returned", **found}


class ReviewParams(Params):
    module: str
    accept: bool = Field(description="false = devolver, con `why`")
    why: str = Field("", max_length=1000)


@command("team.review", "Aceptar o devolver", kind="control", job=True)
def review(ctx: Context, p: ReviewParams) -> dict[str, Any]:
    """Directora: acepta un módulo entregado o devuélvelo con el motivo. Mira antes el conjunto con agent.look. Al aceptar se revisa otra vez."""
    _boss(ctx)
    key = sheet.find(ctx.doc, p.module)
    x = sheet.modules(ctx.doc)[key]
    if not p.accept:
        if not p.why.strip():
            raise A3DError("params_invalid", "Di en `why` qué hay que cambiar.", status=422)
        _settle(ctx, key, "returned", [{"kind": "review", "text": p.why.strip()}], None, x["who"], f"«{x['name']}» vuelve: {p.why.strip()}")
        return {"module": key, "status": "returned"}
    if x["status"] != "delivered":
        raise A3DError("not_delivered", f"«{x['name']}» no está entregado: está {STATUS[x['status']]}.", status=409, hint="Quien lo hace tiene que entregarlo con team.deliver.")
    found = inspect(ctx, key)
    good = not found["problems"]
    text = f"«{x['name']}» está aceptado." if good else f"«{x['name']}» ya no pasa la revisión: {found['problems'][0]['text']}"
    _settle(ctx, key, "accepted" if good else "returned", found["problems"][:20], None, x["who"], text)
    rest = [k for k, m in sheet.modules(ctx.app.project.document).items() if m["status"] != "accepted"]
    return {"draft": True, "module": key, "status": "accepted" if good else "returned", "pending_modules": rest, **found}


class WaitParams(Params):
    seconds: float = Field(30, ge=0, le=40)


@command("team.wait", "Esperar noticias", blocking=True)
def wait(ctx: Context, p: WaitParams) -> dict[str, Any]:
    """Espera mensajes, un cambio en los módulos o el fin de una pausa. Repite si vuelve vacío."""
    team, me = team_of(ctx.app), _me(ctx)
    table = lambda: {k: x["status"] for k, x in sheet.modules(ctx.app.project.document).items()}  # noqa: E731
    halted = lambda: team.stopped or me.paused  # noqa: E731
    was, before, end = halted(), table(), time.monotonic() + p.seconds
    me.waiting = True
    team.announce()
    try:
        while time.monotonic() < end and not ((team.inbox(me.name) and not halted()) or halted() != was or table() != before):
            with team.bell:
                team.bell.wait(min(0.5, max(end - time.monotonic(), 0.01)))
    finally:
        me.waiting, me.called = False, time.time()
        team.announce()
    return {"messages": team.take(me.name), "modules": table(), "paused": halted()}


# --- Lo que hace la persona desde la isla ----------------------------------------------------------


class PauseParams(Params):
    who: str
    on: bool = True


@command("team.pause", "Pausar una IA", kind="control", agent=False)
def pause(ctx: Context, p: PauseParams) -> dict[str, Any]:
    """Una IA en pausa puede leer, pero no cambiar nada."""
    team = team_of(ctx.app)
    team.get(p.who).paused = p.on
    team.announce()
    return {"paused": p.on}


class StopParams(Params):
    on: bool = True


@command("team.stop", "Parar a todas las IA", kind="control", agent=False)
def stop(ctx: Context, p: StopParams) -> dict[str, Any]:
    """Para a todas y cancela sus cálculos. Lo que ya estaba guardado se queda."""
    team = team_of(ctx.app)
    team.stopped = p.on
    if p.on:
        for job in ctx.app.jobs.list():
            if job.actor == "agent" and not job.finished:
                ctx.app.jobs.cancel(job.id)
    else:
        for m in team.members.values():
            m.paused = False
    team.announce()
    return {"stopped": p.on}


@command("team.tell", "Dar una indicación", kind="control", agent=False)
def tell(ctx: Context, p: AskParams) -> dict[str, Any]:
    """Un mensaje de la persona para una IA o, con `to` = todas, para el equipo."""
    team = team_of(ctx.app)
    names = [m.name for m in team.present()] if sheet.slug(p.to or "") == "todas" else [_receiver(ctx, p.to, p.part)]
    if sheet.PERSON in names:
        raise A3DError("team_unknown", "Ahora no hay ninguna IA que lo reciba.", status=409)
    for name in names:
        sheet.write(ctx.app, lambda plan, name=name: sheet.message(plan, sheet.PERSON, name, p.text, p.part, "tell"))
    team.announce()
    return {"to": names}


class DismissParams(Params):
    who: str


@command("team.dismiss", "Quitar una IA del equipo", kind="control", agent=False)
def dismiss(ctx: Context, p: DismissParams) -> dict[str, Any]:
    """Para una IA que ya no está. Su módulo y sus piezas se quedan."""
    team = team_of(ctx.app)
    team.leave(team.get(p.who).name)
    return {"left": p.who}


__all__ = ["MAX_MEMBERS", "Team", "router", "setup", "team_of"]
