"""La revisión de una entrega: encajes, choques, juntas y avisos pendientes. Es un borrador, no una certificación."""

from __future__ import annotations

import math
from typing import Any

import numpy as np

from ...core.bus import Context
from ...core.errors import A3DError
from ...core.models import Document, Part
from ..assembly.bounds import rotate, world_bounds
from ..assembly.collisions import CheckParams, check_collisions
from ..notes import pending
from . import plan as sheet

DEPTH = 0.1  # mm: menos que esto es contacto
JOINED = 0.5  # mm: entre piezas unidas se admite un ajuste a presión
MAX_TRAVEL = 60  # Piezas: con más, recorrer las juntas tarda demasiado
STRAIGHT = math.cos(math.radians(0.5))


def _cylinders(doc: Document, parts: list[str]) -> list[tuple[np.ndarray, np.ndarray, float]]:
    """(punto, dirección, diámetro) de cada cilindro de esas piezas, en su sitio de montaje."""
    out = []
    for pid in parts:
        p: Part = doc.parts[pid]
        for f in doc.geometries[p.geometry].faces:
            if f.kind == "cylinder" and f.axis and f.axis_origin and f.radius:
                out.append((rotate(p.home.quat, np.array(f.axis_origin)) + np.array(p.home.position), rotate(p.home.quat, np.array(f.axis)), 2 * f.radius))
    return out


def _around(cylinders: list[tuple[np.ndarray, np.ndarray, float]], at: Any, way: Any) -> list[tuple[float, float]]:
    """(separación, diámetro) de los cilindros paralelos a ese eje, del más cercano al más lejano."""
    d = np.array(way, float) / np.linalg.norm(way)
    return sorted((float(np.linalg.norm(np.cross(np.array(at, float) - o, d))), size) for o, a, size in cylinders if abs(float(a @ d)) > STRAIGHT)


def _values(ctx: Context, doc: Document, parts: list[str]) -> tuple[dict[str, float | str], list[str], list[str]]:
    """Medidas de los diseños de esas piezas, las reglas que no cumplen y los que no se pueden rehacer."""
    from ..forge import _bought, _make, designs
    from ..forge.assemblies import rules

    values: dict[str, float | str] = {}
    broken: list[str] = []
    failed: list[str] = []
    done = set()
    every = designs(doc)
    for pid in parts:
        mine = every.get(pid)
        if mine is None or mine["source"] in done:
            continue
        done.add(mine["source"])
        ctx.job.check()
        try:
            r = _make(ctx, mine["source"], mine.get("original"), bought=_bought(ctx, mine), travels=False, partial=True)
        except A3DError as exc:
            failed.append(f"El diseño de «{doc.parts[pid].name}» no se puede rehacer: {exc.message}")
            continue
        failed += [f"En el diseño de «{doc.parts[pid].name}» falla {x['what']}: {x['error']}" for x in [*getattr(r, "failed", []), *({"what": "el sitio", **c} for c in getattr(r, "clashes", []))]]
        values |= {x["name"]: x["value"] for x in r.params}
        broken += [f"«{doc.parts[pid].name}» no cumple su regla «{c['rule']}»." for c in rules(r) if not c["ok"]]
        if doc.parts[pid].geometry != mine["geometry"]:
            broken.append(f"«{doc.parts[pid].name}» se retocó por otro lado y ya no coincide con su diseño.")
    return values, broken, failed


def fits(ctx: Context, module: str) -> list[dict[str, str]]:
    """Encajes que el módulo no cumple."""
    doc, plan = ctx.doc, sheet.read(ctx.doc)
    parts = sheet.own_parts(doc, module)
    cylinders = _cylinders(doc, parts)
    out: list[dict[str, str]] = []
    values: dict[str, float | str] | None = None

    def bad(fit: dict[str, Any], text: str) -> None:
        out.append({"kind": "fit", "fit": fit["name"], "text": f"Encaje «{fit['name']}»: {text}"})

    for fit in plan["fits"].values():
        if module not in fit["between"]:
            continue
        tol = fit["tol"]
        if fit["kind"] == "box":
            low, high = world_bounds(ctx.geometry, [doc.parts[p] for p in parts], home=True)
            over = [f"{abs(v):.1f} mm por {side}{axis}" for k, axis in enumerate("xyz") for side, v in (("−", fit["at"][k] - low[k]), ("+", high[k] - fit["to"][k])) if v > tol]
            if over:
                bad(fit, f"se sale de su hueco: {', '.join(over)}.")
        elif fit["kind"] == "axis":
            near = _around(cylinders, fit["at"], fit["dir"])
            same = [d for off, d in near if off <= tol]
            if not same:
                bad(fit, f"no hay ningún cilindro en ese eje{f'; el más cercano está a {near[0][0]:.2f} mm' if near else ''}.")
            elif fit["d"] and min(abs(d - fit["d"]) for d in same) > max(tol, 0.05 * fit["d"]):
                best = min(same, key=lambda d: abs(d - fit["d"]))
                bad(fit, f"el eje mide Ø{best:.2f} mm y tiene que ser Ø{fit['d']:g}.")
        elif fit["kind"] == "holes":
            lost = []
            for point in fit["points"]:
                same = [d for off, d in _around(cylinders, point, fit["dir"]) if off <= tol]
                # Un taladro de paso es algo mayor que el tornillo y uno para roscar, algo menor.
                if not any(not fit["d"] or 0.7 * fit["d"] <= d <= 1.5 * fit["d"] for d in same):
                    lost.append("[" + ", ".join(f"{v:g}" for v in point) + "]")
            if lost:
                bad(fit, f"falta el agujero en {', '.join(lost[:4])}{f' y {len(lost) - 4} más' if len(lost) > 4 else ''}.")
        else:
            if values is None:
                values = _values(ctx, doc, parts)[0]
            got = values.get(fit["param"])
            if got is None:
                bad(fit, f"ningún diseño del módulo tiene la medida «{fit['param']}».")
            elif not isinstance(got, (int, float)) or abs(got - fit["value"]) > min(tol, 0.01):
                bad(fit, f"«{fit['param']}» vale {got} y tiene que valer {fit['value']:g}.")
    return out


def _joints(doc: Document, parts: list[str]) -> tuple[list[dict[str, str]], list[str]]:
    problems, warnings = [], []
    group = {p: p for p in parts}

    def root(p: str) -> str:
        while group[p] != p:
            p = group[p]
        return p

    outside = False
    for j in doc.joints.values():
        mine = [p for p in (j.parent, j.child) if p in group]
        if len(mine) == 2:
            group[root(mine[0])] = root(mine[1])
        elif mine:
            outside = True
        if mine and j.limits and not j.limits.lower - 1e-6 <= j.value <= j.limits.upper + 1e-6:
            problems.append({"kind": "joint", "text": f"La junta «{j.name}» está en {j.value:g}, fuera de sus topes."})
    # Lo que cuelga de una pieza de otro módulo también está sujeto.
    held = {root(p) for j in doc.joints.values() for p in (j.parent, j.child) if p in group and (j.parent not in group or j.child not in group)}
    islands: dict[str, list[str]] = {}
    for p in parts:
        islands.setdefault(root(p), []).append(p)
    if len(islands) > 1:
        main = max(islands, key=lambda k: len(islands[k]))
        loose = [doc.parts[x[0]].name for k, x in islands.items() if k != main and k not in held]
        if loose:
            problems.append({"kind": "joint", "text": f"Sin unir al resto del módulo: {', '.join(f'«{n}»' for n in loose[:5])}. Únelas con joints."})
    if not outside and len(sheet.modules(doc)) > 1:
        warnings.append("Ninguna junta une todavía este módulo con los demás.")
    return problems, warnings


def inspect(ctx: Context, module: str) -> dict[str, Any]:
    """Todo lo que se puede comprobar solo. `problems` impide entregar; `warnings` se cuentan y no lo impiden."""
    doc = ctx.doc
    parts = sheet.own_parts(doc, module)
    if not parts:
        return {"problems": [{"kind": "empty", "text": "El módulo no tiene ninguna pieza."}], "warnings": [], "checked": {"parts": 0}}
    ctx.job.progress(None, "Comprobando encajes")
    problems: list[dict[str, Any]] = [*fits(ctx, module)]
    _, broken, failed = _values(ctx, doc, parts)
    problems += [{"kind": "design", "text": t} for t in (*broken, *failed)]
    wrong, warnings = _joints(doc, parts)
    problems += wrong
    hidden = [doc.parts[p].name for p in parts if not doc.parts[p].visible]
    if hidden:
        warnings.append(f"Hay piezas ocultas: {', '.join(hidden[:5])}.")
    ctx.job.progress(None, "Buscando choques con los vecinos")
    mine, owner, plan = set(parts), sheet.owners(doc), sheet.modules(doc)
    moving = any(j.type != "fixed" and {j.parent, j.child} & mine for j in doc.joints.values())
    found = check_collisions(ctx, CheckParams(parts=parts, tolerance=DEPTH, contacts=False, include_hidden=True, travel=moving and len(doc.parts) <= MAX_TRAVEL))

    def whose(pid: str) -> str:
        m = owner.get(pid)
        return f"«{doc.parts[pid].name}»" + (f" (módulo «{plan[m]['name']}»)" if m and pid not in mine else "")

    for r in found["pairs"]:
        a, b = (r["a"], r["b"]) if r["a"] in mine else (r["b"], r["a"])
        if r["kind"] != "overlap":
            warnings.append(f"No se puede medir si {whose(a)} choca con {whose(b)}: alguna no es un sólido cerrado.")
        elif r["joined"] and r["depth"] <= JOINED:
            warnings.append(f"{whose(a)} y {whose(b)} se meten {r['depth']:.2f} mm: están unidas, puede ser el ajuste.")
        else:
            problems.append({"kind": "clash", "text": f"{whose(a)} choca con {whose(b)}: se meten {r['depth']:.2f} mm.", "parts": [a, b], "point": [round(x, 1) for x in r["point"]]})
    walk = found.get("travel")
    seen = {frozenset(p["parts"]) for p in problems if "parts" in p}
    for r in walk["clashes"] if walk else []:
        if {r["a"], r["b"]} & mine and frozenset((r["a"], r["b"])) not in seen:
            problems.append({"kind": "travel", "text": f"Al mover «{r['joint_name']}», {whose(r['a'])} choca con {whose(r['b'])} desde {r['at']:g} {r['unit']}.", "parts": [r["a"], r["b"]]})
    if moving and walk is None:
        warnings.append(f"No se recorrieron las juntas: hay más de {MAX_TRAVEL} piezas. Hazlo con parts.check_collisions y travel=true.")
    for n in pending(doc):
        if n.anchor.part in mine:
            problems.append({"kind": "pending", "text": f"Sin atender lo que pidió la persona en «{doc.parts[n.anchor.part].name}»: {n.text[:120]}"})
    who = plan[module]["who"]
    for m in sheet.read(doc)["messages"]:
        if m["kind"] == "ask" and not m["done"] and m["to"] == who:
            problems.append({"kind": "pending", "text": f"Sin contestar a «{m['from']}» (mensaje {m['id']}): {m['text'][:120]}"})
    return {"problems": problems, "warnings": list(dict.fromkeys(warnings)), "checked": {"parts": len(parts), "pairs": found["checked_pairs"], "travel": walk is not None}}
