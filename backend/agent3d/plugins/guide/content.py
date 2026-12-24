"""Reúne en un solo documento lo que ya sabe el proyecto. No guarda nada: se calcula cada vez, así que siempre dice lo que hay ahora."""

from __future__ import annotations

import hashlib
import json
import time
from typing import Any

from ...core.bus import Context
from ...core.models import Document, Part, Step
from ..cables.check import check
from ..steps.bom import rows
from ..steps.status import before, part_key, statuses, step_key
from ..verify import _report as verify_report
from .suggest import suggest

KINDS = ("buy", "print", "cut", "make")
EDITION = "guide/edicion.json"
FITS = {"press": "a presión", "snap": "de clic", "turn": "de giro", "slide": "deslizante"}


def digest(value: Any) -> str:
    return hashlib.sha1(json.dumps(value, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:10]


def part_hash(p: Part) -> str:
    """Lo que obliga a volver a comprarla o hacerla si cambia. Moverla de sitio no cuenta."""
    return digest([p.geometry, p.material, p.density, p.supply])


def cable_hash(doc: Document, cid: str) -> str:
    c = doc.cables[cid]
    return digest([c.kind, c.diameter, c.slack, c.spec, [p.model_dump(exclude={"name"}) for p in c.points]])


def step_hash(doc: Document, s: Step) -> str:
    """Lo que se lee y se hace en un paso, incluido dónde queda cada pieza."""
    return digest([s.model_dump(include={"title", "description", "parts", "tool", "action", "turns", "cables", "warnings"}), step_key(s),
                   [part_key(doc, p) for p in s.parts]])


def data(doc: Document) -> dict[str, Any]:
    return doc.ext.get("guide", {})


def coupons(doc: Document) -> set[str]:
    """Las probetas de ajuste son para probar la impresora: no forman parte de lo que se construye."""
    return {p for c in doc.ext.get("fits", {}).get("coupons", []) for p in c.get("parts", [])}


def fingerprint(doc: Document) -> dict[str, Any]:
    skip = coupons(doc)
    return {
        "parts": {p.id: {"name": p.name, "hash": digest([part_hash(p), p.purchase.model_dump() if p.purchase else None])} for p in doc.parts.values() if p.id not in skip},
        "steps": {s.id: {"name": s.title, "hash": step_hash(doc, s)} for s in doc.steps},
        "cables": {c.id: {"name": c.name, "hash": digest(c.model_dump())} for c in doc.cables.values()},
        "order": [s.id for s in doc.steps],
    }


def code_of(print_: dict[str, Any]) -> str:
    return digest(print_)[:6].upper()


# --- Qué cambió desde la última copia impresa -----------------------------------------------------


def _names(items: list[str]) -> str:
    return ", ".join(f"«{n}»" for n in items[:4]) + (f" y {len(items) - 4} más" if len(items) > 4 else "")


def changes(old: dict[str, Any], new: dict[str, Any]) -> list[dict[str, Any]]:
    out = []
    words = {"parts": "Piezas", "steps": "Pasos", "cables": "Cables"}
    verbs = {"added": "añadid", "removed": "quitad", "changed": "cambiad"}
    for what in ("parts", "steps", "cables"):
        a, b = old.get(what, {}), new[what]
        found = {"added": [v["name"] for k, v in b.items() if k not in a], "removed": [v["name"] for k, v in a.items() if k not in b],
                 "changed": [v["name"] for k, v in b.items() if k in a and a[k]["hash"] != v["hash"]]}
        for how, names in found.items():
            if names:
                ending = "as" if what == "parts" else "os"
                out.append({"what": what, "how": how, "names": names, "text": f"{words[what]} {verbs[how]}{ending}: {_names(names)}."})
    kept = [[x for x in o if x in old.get("steps", {}) and x in new["steps"]] for o in (old.get("order", []), new["order"])]
    if kept[0] != kept[1]:
        out.append({"what": "steps", "how": "reordered", "names": [], "text": "Cambió el orden de los pasos."})
    return out


def edition(ctx: Context) -> dict[str, Any]:
    now = fingerprint(ctx.doc)
    out: dict[str, Any] = {"code": code_of(now), "issued": None, "stale": False, "changes": []}
    try:
        old = json.loads(ctx.app.project.results[EDITION])
        found = changes(old["content"], now)
        out |= {"issued": {"code": old["code"], "when": old["when"]}, "stale": bool(found), "changes": found}
    except (KeyError, ValueError, TypeError, AttributeError):
        pass  # Nunca se imprimió, o el archivo no se entiende.
    return out


# --- El documento ---------------------------------------------------------------------------------


def _done(marks: dict[str, str], ids: dict[str, str]) -> str:
    """none, some, all o changed (se marcó y después cambió)."""
    if any(k in marks and marks[k] != h for k, h in ids.items()):
        return "changed"
    n = sum(marks.get(k) == h for k, h in ids.items())
    return "all" if ids and n == len(ids) else "some" if n else "none"


def build(ctx: Context) -> dict[str, Any]:
    doc = ctx.doc
    skip = coupons(doc)
    marks = data(doc).get("done", {})
    numbers = {pid: i + 1 for i, s in reversed(list(enumerate(doc.steps))) for pid in s.parts}
    groups: dict[str, list[dict[str, Any]]] = {k: [] for k in (*KINDS, "undecided")}
    ids = {p for p in doc.parts if p not in skip}
    for r in rows(ctx, ids) if ids else []:
        first = doc.parts[r["parts"][0]]
        g = doc.geometries[first.geometry]
        missing = []
        if first.supply is None:
            missing.append("supply")
        if not first.material:
            missing.append("material")
        if first.supply == "buy" and not r["spec"].strip():
            missing.append("spec")
        if first.supply == "print" and not g.closed:
            missing.append("closed")
        row = {k: r[k] for k in ("name", "quantity", "material", "size_mm", "mass_g", "total_g", "assumed", "parts")}
        row |= {"supply": first.supply, "purchase": first.purchase.model_dump() if first.purchase else None, "missing": missing,
                "proposal": suggest(doc, first) if first.supply is None else None, "steps": sorted({numbers[p] for p in r["parts"] if p in numbers}),
                "issues": list(g.issues), "oriented": first.id in doc.ext.get("print", {}).get("quat", {}),
                "done": _done(marks.get("parts", {}), {p: part_hash(doc.parts[p]) for p in r["parts"]})}
        groups[first.supply or "undecided"].append(row)
    state = statuses(ctx.app.project, doc)
    steps, tools = [], {}
    from .images import image_state

    pictures = image_state(ctx.app.project, doc)
    for i, s in enumerate(doc.steps):
        listed = [{k: r[k] for k in ("name", "quantity", "parts")} for r in rows(ctx, set(s.parts))] if s.parts else []
        lost = ["tool"] if s.action == "screw" and not s.tool else []
        if s.tool and s.tool.strip():
            tools.setdefault(s.tool.strip(), []).append(i + 1)
        steps.append({"id": s.id, "number": i + 1, "title": s.title, "description": s.description, "action": s.action, "turns": s.turns, "tool": s.tool,
                      "parts": listed, "cables": [{"id": c, "name": doc.cables[c].name} for c in s.cables if c in doc.cables], "warnings": list(s.warnings), "missing": lost,
                      "check": state[s.id]["status"], "collisions": [f"«{c['part_name']}» choca con «{c['other_name']}»." for c in state[s.id].get("collisions", [])[:4]],
                      "image": pictures[s.id], "done": _done(marks.get("steps", {}), {s.id: step_hash(doc, s)})})
    placed = {p for s in doc.steps for p in s.parts}
    out = {
        "name": doc.name, "intro": data(doc).get("intro", ""), "written": time.strftime("%Y-%m-%d"),
        "summary": {"pieces": sum(r["quantity"] for g in groups.values() for r in g), "kinds": sum(len(g) for g in groups.values()), "steps": len(steps),
                    "mass_kg": round(sum(r["total_g"] for g in groups.values() for r in g) / 1000, 4), "mass_assumed": any(r["assumed"] for g in groups.values() for r in g),
                    "undecided": sum(r["quantity"] for r in groups["undecided"]), "proposed": sum(r["quantity"] for r in groups["undecided"] if r["proposal"])},
        "groups": groups, "cables": _cables(ctx, marks), "tools": [{"name": k, "steps": v} for k, v in tools.items()], "steps": steps,
        "parts_without_step": [{"id": p, "name": doc.parts[p].name} for p in doc.parts if p in ids and p not in placed],
        "fits": _fits(doc), "findings": _findings(ctx), "notes": [{"id": a.id, "text": a.text, "part": doc.parts[a.anchor.part].name if a.anchor.part in doc.parts else None}
                                                                 # Los pedidos a la IA y lo que ella anota son trabajo en curso, no algo para quien arma.
                                                                 for a in doc.annotations.values() if not a.resolved and not a.request and a.author == "human" and a.text.strip()],
        "edition": edition(ctx),
    }
    out["missing"] = _missing(out)
    return out


def _cables(ctx: Context, marks: dict[str, Any]) -> list[dict[str, Any]]:
    out, doc = [], ctx.doc
    when = {c: i + 1 for i, s in enumerate(doc.steps) for c in s.cables}
    for c in doc.cables.values():
        report = check(doc, ctx.geometry, c)
        out.append({"id": c.id, "name": c.name, "kind": c.kind, "diameter": c.diameter, "spec": c.spec, "cut_mm": report["cut_mm"], "min_bend_radius": c.min_bend_radius,
                    "warnings": [w["message"] for w in report["warnings"]], "lost": bool(report["lost_points"]), "steps": [when[c.id]] if c.id in when else [],
                    "done": _done(marks.get("cables", {}), {c.id: cable_hash(doc, c.id)})})
    return out


def _fits(doc: Document) -> list[dict[str, Any]]:
    out = []
    for m in doc.ext.get("fits", {}).get("measures", []):
        try:
            out.append({"kind": m["kind"], "name": FITS[m["kind"]], "clearance": float(m["clearance"]), "printer": str(m["printer"]), "material": str(m["material"]), "layer_height": float(m["layer_height"])})
        except (KeyError, TypeError, ValueError):
            continue
    return out


def _findings(ctx: Context) -> dict[str, Any] | None:
    """Lo que dijo la última verificación geométrica; las iguales, juntas."""
    report = verify_report(ctx)
    if report is None:
        return None
    seen: dict[tuple[str, bool], dict[str, Any]] = {}
    for f in report["findings"]:
        key = f["like"], f["accepted"]
        if key in seen:
            seen[key]["count"] += 1
        else:
            seen[key] = {"level": f["level"], "kind": f["kind"], "message": f["message"], "accepted": f["accepted"], "reason": f["reason"], "count": 1}
    return {"stale": report["stale"], "items": list(seen.values()), "note": report["note"]}


def _missing(g: dict[str, Any]) -> list[dict[str, Any]]:
    """Lo que falta por saber, agrupado. `code` es para la interfaz; `text`, para leerlo."""
    everything = [r for rs in g["groups"].values() for r in rs]

    def rows_with(code: str) -> tuple[list[str], list[str]]:
        found = [r for r in everything if code in r["missing"]]
        return [r["name"] for r in found], [p for r in found for p in r["parts"]]

    out = []
    for code, text in (("supply", "Sin decidir cómo se consigue"), ("spec", "Falta qué comprar exactamente (norma, medida, calidad)"),
                       ("material", "Sin material"), ("closed", "La malla está abierta y no se puede imprimir así")):
        names, ids = rows_with(code)
        if names:
            out.append({"code": code, "names": names, "parts": ids, "text": f"{text}: {_names(names)}."})
    if cut := [c for c in g["cables"] if c["lost"]]:
        out.append({"code": "cable", "names": [c["name"] for c in cut], "parts": [], "text": f"Cables sueltos, se borró la pieza de un punto: {_names([c['name'] for c in cut])}."})
    if guess := [c for c in g["cables"] if c["min_bend_radius"] is None]:
        out.append({"code": "cable_radius", "names": [c["name"] for c in guess], "parts": [], "text": f"Radio mínimo supuesto, falta el del fabricante: {_names([c['name'] for c in guess])}."})
    if g["steps"] and (free := [c for c in g["cables"] if not c["steps"]]):
        out.append({"code": "cable_step", "names": [c["name"] for c in free], "parts": [], "text": f"Ningún paso tiende: {_names([c['name'] for c in free])}."})
    if not g["steps"]:
        out.append({"code": "steps", "names": [], "parts": [], "text": "No hay pasos de armado: créalos con steps.propose o steps.create."})
    if lost := [s for s in g["steps"] if "tool" in s["missing"]]:
        out.append({"code": "tool", "names": [s["title"] for s in lost], "parts": [], "text": f"Falta la herramienta de: {_names([s['title'] for s in lost])}."})
    if g["steps"] and g["parts_without_step"]:
        names = [p["name"] for p in g["parts_without_step"]]
        out.append({"code": "loose", "names": names, "parts": [p["id"] for p in g["parts_without_step"]], "text": f"Ningún paso coloca: {_names(names)}."})
    if unsure := [s for s in g["steps"] if s["check"] != "ok" and s["parts"]]:
        out.append({"code": "unchecked", "names": [s["title"] for s in unsure], "parts": [],
                    "text": f"Pasos que chocan, cambiaron o no se han comprobado (steps.verify): {_names([s['title'] for s in unsure])}."})
    return out


__all__ = ["before", "build", "changes", "code_of", "coupons", "data", "digest", "edition", "fingerprint", "part_hash", "step_hash"]
