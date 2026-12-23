"""Resultado de la última comprobación. Viaja con el proyecto en resultados/steps/verify.json y se compara con el diseño actual."""

from __future__ import annotations

import hashlib
import json
from typing import Any

from ...core.models import Document, Step
from ...core.project import Project

KEY = "steps/verify.json"


def _hash(value: Any) -> str:
    return hashlib.sha1(json.dumps(value, sort_keys=True).encode()).hexdigest()[:12]


def part_key(doc: Document, pid: str) -> str:
    p = doc.parts[pid]
    return _hash([p.geometry, [round(v, 4) for v in p.home.position], [round(v, 6) for v in p.home.quat]])


def step_key(step: Step) -> str:
    return _hash(step.model_dump(include={"parts", "path", "turns", "axis", "action"}))


def before(doc: Document, step: Step) -> list[str]:
    """Piezas ya colocadas cuando empieza un paso."""
    out: list[str] = []
    for s in doc.steps:
        if s.id == step.id:
            break
        out += [p for p in s.parts if p not in out]
    return [p for p in out if p not in step.parts]


def record(doc: Document, step: Step, clashes: list[dict[str, Any]]) -> dict[str, Any]:
    return {"step": step_key(step), "own": {p: part_key(doc, p) for p in step.parts},
            "placed": {p: part_key(doc, p) for p in before(doc, step)}, "collisions": clashes}


def load(project: Project) -> dict[str, Any]:
    try:
        data = json.loads(project.results[KEY])
        return data["steps"] if isinstance(data["steps"], dict) else {}
    except (KeyError, ValueError, TypeError):
        return {}


def statuses(project: Project, doc: Document) -> dict[str, dict[str, Any]]:
    saved, out = load(project), {}
    for s in doc.steps:
        old = saved.get(s.id)
        try:
            out[s.id] = _one(doc, s, old) if old else {"status": "unverified"}
        except (KeyError, TypeError, AttributeError):  # Archivo ajeno o dañado: como si no se hubiera comprobado.
            out[s.id] = {"status": "unverified"}
    return out


def _one(doc: Document, s: Step, old: dict[str, Any]) -> dict[str, Any]:
    why = []
    if old["step"] != step_key(s):
        why.append("El paso se editó.")
    now = set(before(doc, s))
    known = {**old["own"], **old["placed"]}
    changed = [p for p in [*s.parts, *now] if p in known and known[p] != part_key(doc, p)]
    if changed:
        why.append("Cambiaron de forma o de sitio: " + ", ".join(f"«{doc.parts[p].name}»" for p in changed[:5]) + ".")
    if now != set(old["placed"]):
        why.append("Antes de este paso ya no están puestas las mismas piezas.")
    if why:
        return {"status": "stale", "why": why}
    if old["collisions"]:
        return {"status": "collides", "collisions": [c for c in old["collisions"] if c["other"] in doc.parts]}
    return {"status": "ok"}
