"""Los seis apartados de la prueba final. Cada uno llama a los comandos que ya existen y resume su respuesta en una fila."""

from __future__ import annotations

import hashlib
import json
import logging
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from ...core.bus import Context, registry
from ...core.errors import A3DError
from ...core.project import clone_document
from .. import checks, forge, safety, verify
from .. import print as printing
from ..fea import tools
from ..fea.study import describe, studies
from ..forge import unfinished
from ..motion.simulate import design_key as motion_key
from ..print.check import best_orientations
from ..steps.status import statuses

log = logging.getLogger("agent3d.final")
# Lo que se arregla girando la pieza, y lo que se arregla con soportes o con un borde
POSTURE = {"overhang", "unstable", "contact"}
HELD = {"overhang", "unstable"}
STOP = {"project_changed", "cancelled"}  # Estos fallos no son de un apartado: cortan la prueba

TITLE = "Prueba final"


@dataclass
class Row:
    """Un apartado. `why` son los motivos de que no cumpla o no se sepa; `notes`, lo que conviene saber aunque cumpla.
    `needs` son los comandos que lo arreglan o que faltan para saberlo; `could`, los que solo lo mejoran."""

    stage: str
    name: str
    status: str = "pass"  # pass, fail, unknown o none (no aplica)
    text: str = ""
    why: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    needs: list[dict[str, Any]] = field(default_factory=list)
    could: list[dict[str, Any]] = field(default_factory=list)

    def say(self, status: str, text: str, do: str | None = None, **params: Any) -> None:
        """Apunta un motivo. Lo peor manda: un «no» no lo tapa un «no se sabe»."""
        if status != "pass" and self.status != "fail":
            self.status = status
        (self.why if status in ("fail", "unknown") else self.notes).append(text)
        if do:
            need = {"do": do, **({"with": params} if params else {})}
            mine = self.could if status == "pass" else self.needs
            if need not in mine:
                mine.append(need)

    def told(self) -> dict[str, Any]:
        text = self.why[0] + (f" Y {len(self.why) - 1} más." if len(self.why) > 1 else "") if self.why else self.text
        out = {"stage": self.stage, "name": self.name, "status": self.status, "text": text}
        return out | {k: v[:20] for k in ("why", "notes", "needs", "could") if (v := getattr(self, k)) and (k != "why" or len(v) > 1)}


class Slice:
    """El trabajo de la prueba, prestado a un comando: su avance ocupa solo un tramo de la barra."""

    def __init__(self, job: Any, low: float, high: float) -> None:
        self._job, self._low, self._high = job, low, high

    def __getattr__(self, name: str) -> Any:
        return getattr(self._job, name)

    def progress(self, fraction: float | None, message: str | None = None) -> None:
        self._job.progress(None if fraction is None else self._low + (self._high - self._low) * min(max(fraction, 0.0), 1.0), message)


class Desk:
    def __init__(self, ctx: Context, min_factor: float, bed: tuple[float, float, float] | None, force: bool, kept: dict[str, Any]) -> None:
        self.ctx, self.doc, self.min_factor, self.bed, self.force = ctx, ctx.doc, min_factor, bed, force
        self.was, self.kept = kept, {}  # type: dict[str, Any], dict[str, Any]
        self.span = (0.0, 1.0)

    def ask(self, name: str, **params: Any) -> Any:
        """Otro comando, aquí mismo: esperar a un trabajo aparte dejaría la prueba ocupando un sitio que ese trabajo puede necesitar."""
        self.ctx.job.check()
        spec = registry.get(name)
        inner = Context(self.ctx.app, spec, self.ctx.actor, clone_document(self.doc), self.ctx.session.model_copy(deep=True))
        inner._job = Slice(self.ctx.job, *self.span)  # type: ignore[assignment]
        return spec.fn(inner, spec.params.model_validate(params))

    def all(self) -> list[Row]:
        # Primero la resistencia: los requisitos la leen ya calculada.
        order: list[tuple[str, str, float, Callable[[Row], None]]] = [
            ("strength", "Resistencia", 0.35, self.strength), ("buckling", "Pandeo", 0.1, self.buckling), ("requirements", "Requisitos", 0.15, self.requirements),
            ("movement", "Movimiento", 0.2, self.movement), ("assembly", "Montaje", 0.15, self.assembly), ("print", "Impresión", 0.05, self.printing)]
        rows, at = {}, 0.0
        for stage, name, share, look in order:
            row = rows[stage] = Row(stage, name)
            self.span = at, at + share
            self.ctx.job.progress(at, name)
            try:
                look(row)
            except A3DError as exc:
                if exc.code in STOP:
                    raise
                row.say("unknown", " ".join(x for x in (exc.message, exc.hint) if x))
            except Exception:  # Un apartado roto no se lleva por delante a los demás, y tampoco cuenta como bueno
                log.exception("Prueba final: %s", stage)
                row.say("unknown", "Este apartado falló de forma inesperada: mira el registro del servidor.")
            at += share
        return [rows[k] for k in ("movement", "requirements", "strength", "buckling", "assembly", "print")]

    # --- Movimiento --------------------------------------------------------------------------------

    def movement(self, row: Row) -> None:
        doc = self.doc
        if not any(j.type != "fixed" for j in doc.joints.values()):
            row.status, row.text = "none", "No hay juntas que se muevan."
            return
        poses = [(p.id, p.pose.model_dump()) for p in doc.parts.values()]
        key = f"{motion_key(doc)}/{hash_of(poses)}"
        old = self.was.get("walk") or {}
        if old.get("key") == key:
            found = old["answer"]
        else:
            tick = Slice(self.ctx.job, *self.span)
            found = checks.slow(self.ctx, doc, checks.NoClash(), lambda f: tick.progress(f / 2, "Moviendo las juntas"))
        self.kept["walk"] = {"key": key, "answer": found}
        row.text = found["text"]
        if found["status"] != "pass":
            said = [found["text"]] if found["status"] == "fail" else found.get("notes") or [found["text"]]
            for text in said:
                row.say(found["status"], text, "joints.update" if found["status"] == "unknown" else None)
        else:
            for text in found.get("notes") or []:
                row.say("pass", text)
        self.physics(row)

    def physics(self, row: Row) -> None:
        """Con motores: la última simulación buena, o una nueva con los motores de las juntas."""
        doc = self.doc
        run = next((r for r in self.ask("motion.list_runs") if not r["stale"] and not r["draft"] and not (self.force and r["title"] == TITLE)), None)
        if run is not None:
            seen = self.ask("motion.get_result", run=run["run"])
        elif any(j.motor and j.motor.enabled for j in doc.joints.values()):
            seen = self.ask("motion.simulate", title=TITLE)
        else:
            row.say("pass", "Sin motores ni simulación guardada: se movió cada junta a mano, sin fuerzas.", "motion.simulate")
            return
        if not seen["stable"]:
            row.say("unknown", "La simulación con física no fue estable: no dice nada fiable.", "motion.simulate", timestep_ms=0.25)
            return
        for x in seen.get("passed_through") or []:
            row.say("fail", f"«{x['names'][0]}» y «{x['names'][1]}» se atraviesan al moverse, desde {x['first_s']:g} s.")
        spent = {j["name"] for j in seen["joints"] if j.get("motor_saturated")}
        for text in seen["warnings"]:
            if "no alcanzó su objetivo" not in text:
                continue
            weak = any(f"«{n}»" in text for n in spent)
            row.say("fail" if weak else "unknown", text, "motion.simulate" if not weak else None)
        for x in seen.get("teeth") or []:
            if x.get("warning"):
                row.say("fail" if min(v for k in ("bending_factor", "contact_factor") if (v := x[k]) is not None) < 1 else "pass", x["warning"])
        if row.status == "pass":
            row.text += f" Se simuló con física durante {_n(seen['duration_s'])} s."

    # --- Requisitos --------------------------------------------------------------------------------

    def requirements(self, row: Row) -> None:
        for text in unfinished.notes(self.doc):
            row.say("fail", text, "forge.edit")
        rows = self.ask("checks.run", force=self.force)["checks"] if checks.items(self.doc) else []
        for r in rows:
            if r["status"] != "pass":
                row.say(r["status"], f"{r['name']}: {r['text']}", r.get("needs"), **({"study": r["study"]} if r.get("needs") and r.get("study") else {}))
        rules = forge.rules(self.ctx)
        for r in rules:
            if r["ok"] is None:
                row.say("unknown", r["text"], "forge.edit")
            elif not r["ok"]:
                row.say("fail", f"{r['text']}.", "forge.fix")
        total = len(rows) + sum(r["ok"] is not None for r in rules)
        if not total and row.status == "pass":
            row.say("unknown", "Nadie ha escrito qué tiene que cumplir el diseño.", "checks.add")
        row.text = f"Se cumple el único que hay: {rows[0]['name'] if rows else rules[0]['text']}." if total == 1 and row.status == "pass" else f"Se cumplen los {total}."

    # --- Resistencia y pandeo ----------------------------------------------------------------------

    def needed(self, study: str) -> tuple[float, float | None]:
        """Lo que se exige a un estudio: su requisito más duro o, si no tiene, el factor de la prueba."""
        mine = [i["rule"] for i in checks.items(self.doc).values() if i["rule"].kind == "strength" and i["rule"].study == study]
        moves = [r.max_move_mm for r in mine if r.max_move_mm is not None]
        return max((r.min_factor for r in mine), default=self.min_factor), min(moves, default=None)

    def fresh(self, study: str, kind: str) -> dict[str, Any] | None:
        return next((r for r in self.ask("fea.list_results") if r["study"] == study and r["kind"] == kind and not r["stale"] and (not r["draft"] or r["quality"] in ("normal", "fine"))), None)

    def loaded(self, row: Row) -> bool:
        """¿Hay estudios? Si no, dice por qué no se mira."""
        if studies(self.doc):
            return True
        said = safety.context(self.doc)
        if said["carries_load"] is False and not said["holds_people"]:
            row.status, row.text = "none", "Se dijo que no aguanta peso ni fuerza."
        else:
            row.say("unknown", "Nadie ha dicho qué fuerzas aguanta: falta un estudio de resistencia, o anotar que no carga peso.", "fea.create_study")
        return False

    def solve(self, row: Row, study: Any, kind: str, name: str) -> dict[str, Any] | None:
        """El cálculo al día de ese estudio; si no lo hay, lo hace. Sin Gmsh ni CalculiX no lo intenta."""
        if not self.force and (found := self.fresh(study.id, kind)):
            return found
        try:
            tools.require(self.ctx.app.home)
        except A3DError as exc:
            row.say("unknown", f"«{study.name}»: {exc.message}", "fea.install_tools")
            return None
        try:
            self.ask(name, study=study.id, quality="normal")
        except A3DError as exc:
            if exc.code in STOP:
                raise
            row.say("unknown", " ".join(x for x in (f"«{study.name}»: {exc.message}", exc.hint) if x), name, study=study.id)
            return None
        return self.fresh(study.id, kind)

    def strength(self, row: Row) -> None:
        if not self.loaded(row):
            return
        doc, lowest = self.doc, None
        for s in studies(doc).values():
            if missing := describe(doc, s)["missing"]:
                row.say("unknown", f"«{s.name}»: {' '.join(missing)}", "fea.update_study", study=s.id)
                continue
            if (r := self.solve(row, s, "stress", "fea.solve")) is None:
                continue
            need, most = self.needed(s.id)
            if r["factor"] is None:
                row.say("unknown", f"«{s.name}»: el material no tiene un límite con el que comparar.")
                continue
            if r["factor"] < need:
                row.say("fail", f"«{s.name}»: factor {_n(r['factor'])} y se pide {_n(need)}.", "forge.fix" if s.part in forge.designs(doc) else None)
            if most is not None and r["max_displacement"] > most:
                row.say("fail", f"«{s.name}»: se mueve {_n(r['max_displacement'])} mm y se admiten {_n(most)}.")
            lowest = r["factor"] if lowest is None else min(lowest, r["factor"])
        inside = {x for s in studies(doc).values() for x in (s.part, *s.joined)}
        if (left := [p.name for p in doc.parts.values() if p.supply != "buy" and p.id not in inside]):
            row.say("pass", f"{len(left)} {'pieza no tiene' if len(left) == 1 else 'piezas no tienen'} estudio y no se miró cuánto aguantan: {_some(left)}.")
        if lowest is not None:
            row.text = f"El factor más bajo es {_n(lowest)}."

    def buckling(self, row: Row) -> None:
        if not self.loaded(row):
            return
        lowest = None
        for s in studies(self.doc).values():
            if (r := self.fresh(s.id, "stress")) is None:
                row.say("unknown", f"«{s.name}»: antes hace falta calcular su resistencia.", "fea.solve", study=s.id)
                continue
            need = self.needed(s.id)[0]
            bends = self.fresh(s.id, "buckling")
            if bends is None and (r.get("may_buckle_at") is None or r["may_buckle_at"] >= need):
                continue  # Nada fino va comprimido hasta ahí: lo mira fea.solve
            if (bends := self.solve(row, s, "buckling", "fea.buckling")) is None:
                continue
            if (factor := bends.get("load_factor")) is None:
                continue  # Con esa carga no pandea
            if factor < need:
                row.say("fail", f"«{s.name}»: se doblaría de lado con {_n(factor)} veces la carga y se piden {_n(need)}.")
            lowest = factor if lowest is None else min(lowest, factor)
        row.text = f"La primera se doblaría de lado con {_n(lowest)} veces su carga. Una pieza real pandea antes." if lowest is not None else "Ninguna pieza calculada es fina y va comprimida como para doblarse de lado."

    # --- Montaje -----------------------------------------------------------------------------------

    def assembly(self, row: Row) -> None:
        doc = self.doc
        built = [set(g["parts"]) for g in doc.ext.get("print", {}).get("together", [])]  # Salen ya montadas de la impresora
        if len(doc.parts) - sum(len(g) - 1 for g in built) < 2:
            row.status, row.text = "none", "Es una sola pieza." if len(doc.parts) == 1 else "Sale ya montado de la impresora."
            return
        self.crossing(row)
        if not doc.steps:
            self.entry(row, built)
            return
        now = statuses(self.ctx.app.project, doc)
        if self.force or (todo := [k for k, v in now.items() if v["status"] in ("unverified", "stale")]):
            told = self.ask("steps.verify", **({} if self.force else {"steps": todo}))
            for text in told["warnings"]:
                row.say("unknown" if text.startswith("Sin volumen") else "pass", text)
            now = statuses(self.ctx.app.project, doc)
        for s in doc.steps:
            for c in (now[s.id].get("collisions") or [])[:1]:
                row.say("fail", f"Paso «{s.title}»: «{c['part_name']}» choca con «{c['other_name']}» al entrar.", "steps.update", step=s.id)
        used = {x for s in doc.steps for x in s.parts}
        used |= {x for g in built if g & used for x in g}
        if left := [p.name for p in doc.parts.values() if p.visible and p.id not in used]:
            row.say("unknown", f"No tienen paso de montaje: {_some(left)}.", "steps.create")
        row.text = f"Los {len(doc.steps)} pasos se hacen sin choques." if len(doc.steps) > 1 else "El único paso se hace sin choques."

    def crossing(self, row: Row) -> None:
        """Piezas que ocupan el mismo sitio ya montadas."""
        report = None if self.force else verify._report(self.ctx)
        if report is None or report["stale"] or report["limits"]["tolerance"] > 0.05 or set(report["checked"]) != {p.id for p in self.doc.parts.values() if p.visible}:
            self.ask("verify.run")
            report = verify._report(self.ctx)
        for f in report["findings"] if report else []:
            if f["kind"] != "interference" or f["accepted"]:
                continue
            if f["level"] == "high":
                row.say("fail", f["message"])
            else:
                row.say("unknown", f"{f['message']} Si es a presión y a propósito, la persona tiene que darlo por bueno.", "verify.accept", finding=f["id"])

    def entry(self, row: Row, built: list[set[str]]) -> None:
        """Sin pasos escritos: ¿hay un orden en que todo entre?"""
        doc = self.doc
        old, key = self.was.get("entry") or {}, hash_of([(p.id, p.geometry, p.home.model_dump(), p.visible) for p in doc.parts.values()])
        stuck = old["stuck"] if old.get("key") == key else [x["id"] for x in self.ask("steps.propose", apply=False)["stuck"]]
        self.kept["entry"] = {"key": key, "stuck": stuck}
        if stuck := [x for x in stuck if not any(x in g for g in built)]:
            row.say("unknown", f"No se encontró por dónde entra en línea recta: {_some([doc.parts[x].name for x in stuck])}.", "steps.propose")
        row.say("pass", "No hay pasos de montaje guardados.", "steps.propose")
        row.text = "Todas las piezas tienen por dónde entrar."

    # --- Impresión ---------------------------------------------------------------------------------

    def printing(self, row: Row) -> None:
        doc = self.doc
        if not self.ask("print.parts")["included"]:
            row.status, row.text = "none", "Ninguna pieza se imprime."
            return
        seen = self.ask("print.check", **({"bed": self.bed} if self.bed else {}))
        recipe, chosen = doc.ext.get("print", {}).get("recipe", {}), doc.ext.get("print", {}).get("quat", {})
        propped, turned = [], []
        for pid, r in seen["parts"].items():
            grave = {w["code"]: w for w in r["warnings"] if w["level"] == "high"}
            if set(grave) & POSTURE and pid not in chosen:  # Nadie ha dicho cómo se apoya: ¿hay una postura buena?
                other = self.turned(pid, r["material"], tuple(seen["bed"]))
                if len(other) < len(grave):
                    grave = other
                    turned.append(pid)
            for code, w in grave.items():
                if code in HELD and recipe.get("supports") is not False:
                    propped.append(pid)
                elif code == "warping" and recipe.get("brim"):
                    row.say("pass", f"«{r['name']}»: {w['message']} Lleva borde.")
                else:
                    row.say("fail", " ".join(x for x in (f"«{r['name']}»: {w['message']}", w["fix"]) if x))
        for g in seen.get("together", []):
            for w in g["warnings"]:
                if w["level"] == "high":
                    row.say("fail", " ".join(x for x in (w["message"], w["fix"]) if x))
        name = lambda ids: _some([doc.parts[x].name for x in dict.fromkeys(ids)])  # noqa: E731
        if turned:
            row.say("pass", f"Hay que girarlas para imprimir: {name(turned)}.", "print.orient", parts=turned)
        if propped:
            row.say("pass", f"Necesitan soportes: {name(propped)}.", *([] if recipe.get("supports") else ["print.setup"]), **({} if recipe.get("supports") else {"supports": True}))
        for text in (seen.get("bed_note"), seen.get("advice")):
            if text:
                row.say("pass", text)
        n = len(seen["parts"])
        row.text = ("La pieza se puede imprimir" if n == 1 else f"Las {n} piezas se pueden imprimir") + (" con soportes." if propped else ".") + " Se miró la forma, sin laminar."

    def turned(self, pid: str, material: str, bed: tuple[float, float, float]) -> dict[str, dict[str, Any]]:
        """Lo grave que queda en la mejor postura."""
        quat = best_orientations(printing._solid(self.ctx, pid), 45, 0.2, 1)[0]["quat"]
        found = printing.reviewed(self.ctx, pid, quat, material=material, nozzle=0.4, layer=0.2, limit=45, bed=bed)
        return {w["code"]: w for w in found["warnings"] if w["level"] == "high"}


def hash_of(value: Any) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, default=str).encode()).hexdigest()[:16]


def _n(v: float) -> str:
    return f"{v:.3g}".replace(".", ",")


def _some(names: list[str]) -> str:
    return ", ".join(f"«{x}»" for x in names[:5]) + (f" y {len(names) - 5} más" if len(names) > 5 else "")
