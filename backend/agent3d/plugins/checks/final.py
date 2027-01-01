"""Prueba final: junta lo que ya sabe mirar cada parte de Agent3D y contesta una sola cosa: sí, no o no se pudo mirar.

No calcula nada por su cuenta. Cada apartado acaba en `pass`, `fail`, `unknown` (no se pudo mirar) o `skip` (no hace falta aquí). Un `unknown` nunca cuenta
como aprobado: con uno solo, la respuesta ya no puede ser que sí.
"""

from __future__ import annotations

import hashlib
import json
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import Any, Literal, get_args

from pydantic import Field

from ...core.bus import Context, Params, command
from ...core.errors import A3DError
from ...core.models import Document
from .. import forge, verify
from .. import print as printing
from ..fea.buckling import BucklingParams, buckling
from ..fea.run import SolveParams, solve
from ..fea.study import studies
from ..forge import unfinished
from ..motion.hold import HoldParams, hold
from ..motion.kinematics import DOFS
from ..print import orca, slicing
from ..steps import verify as steps
from . import Function, NoClash, RunParams, Strength, _mm, _more, items, quick, run, slow

KEY = "checks/final.json"
Section = Literal["geometry", "movement", "strength", "requirements", "assembly", "print"]
SECTIONS: tuple[str, ...] = get_args(Section)
NAMES = {"geometry": "Choques y paredes", "movement": "Movimiento", "strength": "Resistencia y pandeo", "requirements": "Requisitos", "assembly": "Montaje", "print": "Impresión"}
NOTE = ("Une comprobaciones aproximadas y solo de lo que se dice aquí: no mira electrónica, programa, calor, fatiga, golpes ni uso indebido. No es una certificación; "
        "antes de fiarte, haz la pieza y pruébala.")

Row = dict[str, Any]


def _row(status: str, text: str, notes: list[str] | None = None, **extra: Any) -> Row:
    return {"status": status, "text": text, "notes": [*dict.fromkeys(notes or [])][:12], **extra}


def _list(texts: list[str], many: int = 3) -> str:
    return " ".join(texts[:many]) + (f" Y {len(texts) - many} más." if len(texts) > many else "")


def waived(doc: Document) -> dict[str, str]:
    kept = doc.ext.get("checks", {}).get("not_needed", {})
    return {k: str(v) for k, v in kept.items() if k in SECTIONS} if isinstance(kept, dict) else {}


def _print(doc: Document) -> str:
    """Huella de lo que puede cambiar la respuesta. Dónde están ahora las piezas también: los choques se miran ahí."""
    ext = {k: doc.ext.get(k) for k in ("fea", "forge", "print", "verify")} | {"checks": doc.ext.get("checks", {}).get("items")}
    parts = [p.model_dump(mode="json", exclude={"name", "color", "visible", "locked"}) for p in doc.parts.values()]
    joints = [j.model_dump(mode="json", exclude={"name", "value"}) for j in doc.joints.values()]
    rest = [[c.model_dump(mode="json", exclude={"name"}) for c in doc.couplings.values()], [s.model_dump(mode="json") for s in doc.steps]]
    return hashlib.sha256(json.dumps([ext, parts, joints, rest], sort_keys=True, default=str).encode()).hexdigest()[:16]


def last(ctx: Context, doc: Document) -> dict[str, Any] | None:
    """La última prueba final, con `stale` si el diseño cambió después. Lo que se quitó o se volvió a poner desde entonces ya cuenta."""
    try:
        kept, skip = json.loads(ctx.app.project.results[KEY]), waived(doc)
        rows = [_waived(r["id"], skip[r["id"]]) if r["id"] in skip else {"id": r["id"], "name": r["name"], **_row("unknown", "Aún no se ha mirado: repite la prueba.")} if r.get("waived") else r for r in kept["sections"]]
        return {**kept, **_verdict(rows), "stale": kept.pop("design") != _print(doc)}
    except (KeyError, ValueError, TypeError, AttributeError):
        return None


def _waived(key: str, why: str) -> Row:
    return {"id": key, "name": NAMES[key], **_row("skip", f"No hace falta: {why}", waived=True)}


def _verdict(rows: list[Row]) -> dict[str, Any]:
    count = {s: sum(r["status"] == s for r in rows) for s in ("pass", "fail", "unknown", "skip")}
    answer = "no" if count["fail"] else "unknown" if count["unknown"] or not count["pass"] else "yes"
    names = lambda s: ", ".join(r["name"].lower() for r in rows if r["status"] == s)  # noqa: E731
    text = {"no": f"No: falla {names('fail')}.", "unknown": f"No se puede decir que sí: falta mirar {names('unknown') or 'todo'}.", "yes": "Sí: pasa todo lo que se miró."}[answer]
    return {"answer": answer, "text": text, "sections": rows, "counts": count}


# --- Apartados ----------------------------------------------------------------------------------------

def _geometry(ctx: Context, _: bool) -> Row:
    seen = verify.run(ctx, verify.RunParams(include_hidden=True))
    open_ = [f for f in seen["findings"] if not f["accepted"]]
    bad = [f for f in open_ if f["kind"] == "interference" or f["kind"] == "thin_wall" and f["level"] == "high"]
    notes = [f["message"] for f in open_ if f not in bad and f["level"] != "low"]
    if bad:
        return _row("fail", _list([f["message"] for f in bad]), [f["fix"] for f in bad] + notes, parts=sorted({p for f in bad for p in f["parts"]})[:20], needs="verify.accept")
    if seen["skipped"]:
        return _row("unknown", f"No se pudieron medir las paredes de {_list([f'«{x["name"]}».' for x in seen['skipped']])}", notes)
    return _row("pass", "Nada se mete en nada y no hay paredes demasiado finas." if not notes else f"Nada se mete en nada. Hay {_more(len(notes), 'aviso', 'avisos')}.", notes)


def _movement(ctx: Context, _: bool) -> Row:
    doc = ctx.doc
    if not any(DOFS[j.type] for j in doc.joints.values()):
        return _row("skip", "No hay juntas que se muevan.")
    got = slow(ctx, doc, NoClash(), lambda f: ctx.job.progress(f))
    notes, weak, tight = list(got.get("notes", [])), [], []
    try:
        for r in hold(ctx, HoldParams())["joints"]:
            if (margin := r.get("margin")) is not None and margin < 2:
                (weak if margin < 1 else tight).append(f"«{r['name']}»")
    except A3DError as e:
        notes.append(e.message)
    if not any(isinstance(i["rule"], Function) for i in items(doc).values()):
        notes.append("Nadie ha escrito qué trabajo tiene que hacer. Con una prueba de función se simula y se comprueba.")
    if tight:
        notes.append(f"Motor justo, con menos del doble de la fuerza que hace falta: {', '.join(tight[:6])}.")
    if got["status"] == "fail":
        return _row("fail", got["text"], notes, parts=got.get("parts", []))
    if weak:
        return _row("fail", f"El motor no puede con el peso y los muelles en la peor postura: {', '.join(weak[:6])}.", notes)
    return _row(got["status"], got["text"], [*notes, "Cada junta se mueve sola y despacio: no cuenta golpes ni velocidad. Eso lo dice motion.simulate."])


def _strength(ctx: Context, calculate: bool) -> Row:
    doc = ctx.doc
    every = studies(doc)
    if not every:
        return _row("unknown", "No hay ningún estudio: no se sabe qué fuerza tiene que aguantar.", needs="fea.create_study")
    asked = {s: [i["rule"] for i in items(doc).values() if isinstance(i["rule"], Strength) and i["rule"].study == s] for s in every}
    rows: list[Row] = []
    for n, (sid, study) in enumerate(every.items()):
        rules = asked[sid]
        rule = Strength(study=sid, min_factor=max((r.min_factor for r in rules), default=1.0), max_move_mm=min((r.max_move_mm for r in rules if r.max_move_mm), default=None))
        with _share(ctx, n / len(every), (n + 1) / len(every)):
            try:
                got = quick(ctx, doc, rule)
                if calculate and got.get("needs") == "fea.solve":
                    with _share(ctx, 0, 0.7):
                        solve(ctx, SolveParams(study=sid))
                    got = quick(ctx, doc, rule)
                if calculate and got.get("needs") == "fea.buckling":
                    with _share(ctx, 0.7, 1):
                        buckling(ctx, BucklingParams(study=sid))
                    got = quick(ctx, doc, rule)
            except A3DError as e:
                got = {"status": "unknown", "text": f"{e.message} {e.hint or ''}".strip()}
        if got["status"] == "pass" and not rules:
            got = {"status": "unknown", "text": f"{got['text']} Pero nadie ha dicho qué factor hace falta.", "needs": "checks.add"}
        rows.append({"study": sid, "name": study.name, **{k: got[k] for k in ("status", "text", "needs") if got.get(k)}})
    return _worst(rows)


def _requirements(ctx: Context, _: bool) -> Row:
    """Los requisitos escritos con checks.add y lo que pide el texto de cada diseño: must, clear, reach y que salga entero."""
    rows: list[Row] = [{"name": "Diseño a medias", "status": "fail", "text": x, "needs": "forge.edit"} for x in unfinished.notes(ctx.doc)]
    rows += [{"part": r["part"], "name": r["name"], "status": "unknown" if r["ok"] is None else "pass" if r["ok"] else "fail", "text": r["text"], **({} if r["ok"] else {"needs": "forge.edit"})}
             for r in forge.rules(ctx)]
    if items(ctx.doc):
        rows += [{"check": r["id"], "name": r["name"], **{k: r[k] for k in ("status", "text", "needs") if r.get(k)}} for r in run(ctx, RunParams())["checks"]]
    if not rows:
        return _row("unknown", "No hay requisitos escritos: no se sabe qué tiene que cumplir.", needs="checks.add")
    return _worst(rows)


def _worst(rows: list[Row]) -> Row:
    """Un apartado con varios renglones vale lo que el peor de ellos."""
    for status in ("fail", "unknown"):
        if hit := [r for r in rows if r["status"] == status]:
            needs = next((r["needs"] for r in hit if r.get("needs")), None)
            return _row(status, _list([f"{r['name']}: {r['text']}" for r in hit]), rows=rows, **({"needs": needs} if needs else {}))
    return _row("pass", f"{rows[0]['name']}: {rows[0]['text']}" if len(rows) == 1 else f"Se cumplen los {len(rows)}.", rows=rows)


def _assembly(ctx: Context, _: bool) -> Row:
    doc = ctx.doc
    if len(doc.parts) < 2:
        return _row("skip", "Es una sola pieza.")
    if not doc.steps:
        return _row("unknown", "No hay pasos de montaje: no se sabe si las piezas entran.", needs="steps.propose")
    seen = steps.verify(ctx, steps.VerifyParams())
    if seen["colliding"]:
        hits = [f"En «{x['title']}», «{c['part_name']}» choca con «{c['other_name']}»." for x in seen["colliding"] for c in x["collisions"][:1]]
        return _row("fail", _list(hits), seen["warnings"])
    blind = list(seen["warnings"])
    if loose := seen["parts_without_step"]:
        blind.append(f"Sin paso de montaje: {', '.join(f'«{x["name"]}»' for x in loose[:8])}{' y más' if len(loose) > 8 else ''}.")
    if blind:
        return _row("unknown", _list(blind), blind[3:], needs="steps.update")
    return _row("pass", f"Las piezas entran en los {seen['checked']} pasos sin chocar." if seen["checked"] > 1 else "Las piezas entran sin chocar.", ["No mira si caben la mano ni la herramienta."])


def _printing(ctx: Context, _: bool) -> Row:
    try:
        chosen = printing._parts(ctx, [])
    except A3DError as e:
        if e.code != "nothing_to_print":
            raise
        return _row("skip", "No hay piezas que se impriman.")
    recipe = {**slicing.remembered(ctx.app.home), **slicing.saved(ctx)}
    nozzle, printer = slicing.nozzle(ctx)
    bed = None
    if recipe.get("printer") and (exe := orca.find(ctx.app.home)):
        try:
            bed = orca.bed_of(dict(orca.flat(str(exe), "machine", recipe["printer"])))
        except A3DError:
            pass  # Un perfil que ya no está: se sigue con la cama supuesta y se dice
    seen = printing.check_(ctx, printing.CheckParams(parts=chosen, nozzle=nozzle, layer_height=recipe.get("layer_height") or 0.2, **({"bed": tuple(bed)} if bed else {})))
    bad, notes, doubt = [], [], []
    for r in [*seen["parts"].values(), *({"name": "Montadas", "warnings": g["warnings"]} for g in seen.get("together", []))]:
        for w in r["warnings"]:
            text = f"«{r['name']}»: {w['message']}"
            if w["level"] != "high":
                notes.append(text)
            elif w["code"] in ("overhang", "unstable") and recipe.get("supports") is not False:
                notes.append(f"{text} Llévala con soportes.")
            elif w["code"] == "too_big" and not bed:
                doubt.append(text)
            else:
                bad.append(text)
    if not printer:
        notes.append("No hay impresora elegida: se supone una boquilla de 0,4 mm.")
    if not bed:
        notes.append("No se sabe el tamaño de la cama: se supone de 256 × 256 × 256 mm.")
    if guessed := [r["name"] for r in seen["parts"].values() if r["material_assumed"]]:
        notes.append(f"Sin plástico elegido, contadas como PLA: {', '.join(f'«{x}»' for x in guessed[:6])}.")
    if bad:
        return _row("fail", _list(bad), notes)
    if doubt:
        return _row("unknown", _list(doubt), notes, needs="print.setup")
    return _row("pass", f"Se {'puede' if len(chosen) == 1 else 'pueden'} imprimir {_more(len(chosen), 'pieza', 'piezas')}, con una boquilla de {_mm(nozzle)} mm.", notes)


LOOK: dict[str, tuple[Callable[[Context, bool], Row], float]] = {  # Con cuánto tarda cada uno, para la barra
    "geometry": (_geometry, 2), "movement": (_movement, 2), "strength": (_strength, 4), "requirements": (_requirements, 2), "assembly": (_assembly, 2), "print": (_printing, 1)}


@contextmanager
def _share(ctx: Context, low: float, high: float) -> Iterator[None]:
    """Lo que avance aquí dentro mueve solo su trozo de la barra."""
    real = ctx.job.progress
    ctx.job.progress = lambda f, message=None: real(None if f is None else low + (high - low) * min(max(float(f), 0.0), 1.0), message)  # type: ignore[method-assign]
    try:
        yield
    finally:
        ctx.job.progress = real  # type: ignore[method-assign]


class FinalParams(Params):
    calculate: bool = Field(True, description="false = no calcula la resistencia que falte, que puede tardar minutos")


@command("checks.final", "Prueba final", kind="control", job=True, examples=[{}, {"calculate": False}])
def final(ctx: Context, p: FinalParams) -> dict[str, Any]:
    """Dice si el diseño está listo: `answer` yes, no o unknown (algo no se pudo mirar; no es un sí: di qué falta).
    Junta choques, movimiento, resistencia, requisitos, montaje e impresión. Hazla al terminar; `needs` es el comando que resuelve lo que falta."""
    doc, app, project = ctx.doc, ctx.app, ctx.app.project
    if not doc.parts:
        raise A3DError("nothing_to_check", "No hay piezas que probar.", hint="Importa o diseña algo primero.")
    started, skip, rows, done = time.monotonic(), waived(doc), [], 0.0
    total = sum(w for k, (_, w) in LOOK.items() if k not in skip) or 1
    design = _print(doc)
    for key, (look, weight) in LOOK.items():
        if key in skip:
            rows.append(_waived(key, skip[key]))
            continue
        with _share(ctx, done / total, (done + weight) / total):
            ctx.job.progress(0, NAMES[key])
            try:
                row = look(ctx, p.calculate)
            except A3DError as e:  # Un apartado que no se puede mirar no tumba los demás
                row = _row("unknown", f"{e.message} {e.hint or ''}".strip())
        done += weight
        rows.append({"id": key, "name": NAMES[key], **row})
    out = {**_verdict(rows), "at": time.time(), "seconds": round(time.monotonic() - started, 1), "note": NOTE}
    with app.bus.lock:
        if app.project is not project:
            raise A3DError("project_changed", "Se abrió otro proyecto mientras se comprobaba.", hint="Vuelve a comprobar.")
        project.results[KEY] = json.dumps({**out, "design": design}, ensure_ascii=False).encode()
        project.touch()
        stale = design != _print(project.document)
    app.publish_project(ctx.actor)
    ctx.emit("checks.finished", {"final": out["answer"]})
    return {**out, "stale": stale}


class NotNeededParams(Params):
    section: Section = Field(description="Apartado de la prueba final")
    why: str | None = Field(None, max_length=300, description="Por qué. null = volver a mirarlo")


@command("checks.not_needed", "Quitar un apartado de la prueba final", kind="edit", examples=[{"section": "strength", "why": "Es un adorno, no lleva peso"}, {"section": "strength"}])
def not_needed(ctx: Context, p: NotNeededParams) -> dict[str, Any]:
    """Quita de la prueba final un apartado que este diseño no necesita. Solo si lo dice la persona, nunca para que salga que sí."""
    now = waived(ctx.doc)
    if p.why is None or not p.why.strip():
        now.pop(p.section, None)
    else:
        now[p.section] = p.why.strip()
    ctx.doc.ext["checks"] = {**ctx.doc.ext.get("checks", {}), "not_needed": now}
    ctx.label = f"{'Quitar de' if p.section in now else 'Volver a poner en'} la prueba final: {NAMES[p.section].lower()}"
    return {"not_needed": now}
