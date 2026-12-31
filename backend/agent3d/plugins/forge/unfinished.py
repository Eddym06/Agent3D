"""Un conjunto a medias: qué piezas no salieron, qué espera por ellas y qué se corta.

Se guarda en `ext.forge.sets[id].pending`, solo mientras falte algo. La interfaz lo lee de ahí, con la misma regla que `pending`.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

import numpy as np

from ...core.models import Document, Pose
from ..motion.kinematics import inverse, pose_matrix

if TYPE_CHECKING:
    from ...core.bus import CommandSpec, Params
    from .engine import AssemblyResult

MOST = 60  # Fallos que se guardan y se cuentan
# Lo que saca o prueba el conjunto como si estuviera entero: su respuesta avisa de lo que falta.
WHOLE = {"export.model", "export.outline", "shape.export", "print.check", "print.slice", "print.explore", "print.simulate", "print.open", "motion.simulate", "scenes.demo",
         "fea.solve", "fea.buckling", "fea.modes", "cnc.mill_program", "cnc.laser_program", "steps.bom", "guide.get", "guide.read", "guide.illustrate", "guide.issue"}


def held(name: str, lost: dict[str, str]) -> bool:
    """¿Este nombre del diseño no salió por un fallo? También una copia suya (`pata[2]`) o una pieza de un subconjunto (`pinza.dedo`)."""
    return any(name == x or name.startswith((f"{x}[", f"{x}.")) for x in lost)


def reasons(r: AssemblyResult, name: str) -> list[dict[str, Any]]:
    """Los fallos que explican por qué no está esa pieza."""
    first = next((why for x, why in r.lost.items() if held(name, {x: why})), None)
    return [x for x in r.failed if x["what"] == first] or r.failed


def told(r: AssemblyResult) -> dict[str, Any]:
    """Lo primero que se cuenta de un conjunto a medias. Vacío si está entero."""
    if not (r.failed or r.clashes):
        return {}
    said = [f"{len(r.failed)} {'fallo' if len(r.failed) == 1 else 'fallos'}"] if r.failed else []
    said += [f"{len(r.clashes)} {'pareja de piezas que se corta' if len(r.clashes) == 1 else 'parejas de piezas que se cortan'}"] if r.clashes else []
    return {"incomplete": f"Conjunto incompleto: {' y '.join(said)}. {len(r.pieces)} piezas creadas. Arregla todo junto con forge.edit; lo que salió bien se conserva.",
            **({"failed": r.failed[:MOST]} if r.failed else {}), **({"omitted": r.omitted[:MOST]} if r.omitted else {}), **({"overlaps": r.clashes[:MOST]} if r.clashes else {}), **({"known": r.known} if r.known else {})}


def record(r: AssemblyResult, waiting: list[str] | None = None) -> dict[str, Any]:
    """Lo que se guarda con el conjunto."""
    if not (r.failed or r.clashes):
        return {}
    return {"pending": {"failed": r.failed[:MOST], "omitted": r.omitted[:MOST], "overlaps": r.clashes[:MOST], "waiting": waiting or []}}


def worse(r: AssemblyResult, before: dict[str, Any] | None) -> bool:
    """¿Falla o se corta algo que antes no?"""
    was = before or {}
    return bool({x["what"] for x in r.failed} - {x["what"] for x in was.get("failed", [])} or {tuple(x["pieces"]) for x in r.clashes} - {tuple(x["pieces"]) for x in was.get("overlaps", [])})


def pending(doc: Document) -> dict[str, dict[str, Any]]:
    """De cada conjunto a medias, lo que le falta. Un choque deja de contar si falta una de sus piezas o si alguien las separó a mano."""
    kept = doc.ext.get("forge", {})
    out = {}
    jointed = {x for j in doc.joints.values() for x in (j.parent, j.child)}
    for sid, one in kept.get("sets", {}).items():
        if not (now := one.get("pending")):
            continue
        mine = {v["piece"]: (doc.parts[pid], v["at"]) for pid, v in kept.get("parts", {}).items() if v.get("set") == sid and pid in doc.parts}
        clashes = [x for x in now.get("overlaps", []) if all(n in mine for n in x["pieces"]) and not _apart(*(mine[n] for n in x["pieces"]), jointed)]
        if now.get("failed") or clashes:
            out[sid] = {**now, "overlaps": clashes, "group": one.get("group"), "parts": [p.id for p, _ in mine.values()]}
    return out


def _apart(a: tuple[Any, dict[str, Any]], b: tuple[Any, dict[str, Any]], jointed: set[str | None]) -> bool:
    """¿Una de las dos ya no está, respecto de la otra, donde dice el diseño? Si llevan juntas cuenta su sitio de partida: moverse es lo suyo."""
    spot = [pose_matrix(p.home if {a[0].id, b[0].id} & jointed else p.pose) for p in (a[0], b[0])]
    now, said = (inverse(x) @ y for x, y in ((spot[0], spot[1]), (pose_matrix(Pose.model_validate(a[1])), pose_matrix(Pose.model_validate(b[1])))))
    return not np.allclose(now, said, atol=1e-4)


def notes(doc: Document, parts: list[str] | None = None) -> list[str]:
    """Un aviso por cada conjunto a medias; con `parts`, solo los de esas piezas."""
    out = []
    for one in pending(doc).values():
        if parts and not set(parts) & set(one["parts"]):
            continue
        group = doc.groups.get(one["group"] or "")
        names = list(dict.fromkeys(x["what"] for x in one["failed"])) + [f"«{a}» y «{b}» se cortan" for a, b in (x["pieces"] for x in one["overlaps"])]
        out.append(f"El conjunto{f' «{group.name}»' if group else ''} está incompleto: {', '.join(names[:4])}{f' y {len(names) - 4} más' if len(names) > 4 else ''}. Lo que sale de aquí no es el diseño entero; arréglalo antes con forge.edit.")
    return out


def warn(doc: Document, spec: CommandSpec, params: Params, result: Any) -> None:
    """Pone el aviso lo primero en la respuesta de lo que trata el conjunto como si estuviera entero."""
    if spec.name in WHOLE and isinstance(result, dict) and (found := notes(doc, (spec.targets(params) if spec.targets else None) or None)):
        rest = dict(result)
        result.clear()
        result.update({"incomplete": " ".join(found), **rest})
