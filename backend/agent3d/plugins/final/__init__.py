"""Prueba final: mueve, revisa requisitos, resistencia, pandeo, montaje e impresión, y contesta «sí», «no» o «no se pudo mirar».

No calcula nada nuevo: llama a los comandos de siempre, aprovecha lo que siga al día y junta sus respuestas. Lo que no se pudo medir nunca cuenta
como bueno. Cada apartado está en `look.py`.
"""

from __future__ import annotations

import hashlib
import json
import time
from typing import Any

from pydantic import Field

from ...core.bus import Context, Params, command
from ...core.errors import A3DError
from ...core.models import Document
from . import look

KEY = "final/informe.json"
NOTE = ("Es una estimación con lo que está escrito en el proyecto, no un certificado: nada se ha fabricado ni cargado de verdad. "
        "Los riesgos para las personas van aparte, en safety.review, y la electrónica no se mira.")
WEIGHT = {"pass": 0, "none": 0, "unknown": 1, "fail": 2}
THE = {"movement": "el movimiento", "requirements": "los requisitos", "strength": "la resistencia", "buckling": "el pandeo", "assembly": "el montaje", "print": "la impresión"}


class RunParams(Params):
    min_factor: float = Field(2, ge=1, le=100, description="Factor de resistencia que se exige a un estudio sin requisito propio (checks.add, kind strength)")
    bed: tuple[float, float, float] | None = Field(None, description="Cama de la impresora, mm. Vacío = 256 × 256 × 256, supuesta")
    force: bool = Field(False, description="Repetir también lo que sigue al día")


def design_key(doc: Document) -> str:
    """Huella de todo lo que mira la prueba. El nombre, el color y la vista no cuentan."""
    parts = [(p.id, p.geometry, p.home.model_dump(), p.pose.model_dump(), p.material, p.density, p.supply, p.visible) for p in doc.parts.values()]
    joints = [j.model_dump(exclude={"name"}) for j in doc.joints.values()] + [c.model_dump(exclude={"name"}) for c in doc.couplings.values()]
    steps = [s.model_dump(include={"id", "parts", "path", "turns", "axis"}) for s in doc.steps]
    used = {p.material for p in doc.parts.values()}
    rest = [m.model_dump() for m in doc.materials.values() if m.id in used], [doc.ext.get(k) for k in ("checks", "fea", "forge", "print", "safety", "verify")]
    return hashlib.sha256(json.dumps([parts, joints, steps, rest], sort_keys=True, default=str).encode()).hexdigest()[:16]


def verdict(rows: list[look.Row]) -> tuple[str, str]:
    """La respuesta y su frase. Manda lo peor: con algo que no cumple es «no»; con algo sin mirar, no se sabe."""
    worst = max((r.status for r in rows), key=WEIGHT.__getitem__)
    if all(r.status == "none" for r in rows):
        return "unknown", "No se pudo mirar: en este proyecto no hay nada que comprobar."
    bad, blind = ([THE[r.stage] for r in rows if r.status == s] for s in ("fail", "unknown"))
    if worst == "fail":
        many = len(bad) > 1 or bad == [THE["requirements"]]
        return "no", (f"No: fallan {_and(bad)}." if many else f"No: falla {_and(bad)}.") + (f" Sin poder mirar: {_and(blind)}." if blind else "")
    if worst == "unknown":
        return "unknown", f"No se pudo mirar todo. Falta: {_and(blind)}."
    return "yes", "Sí: cumple todo lo que se comprobó."


def _and(names: list[str]) -> str:
    return names[0] if len(names) == 1 else f"{', '.join(names[:-1])} y {names[-1]}"


@command("final.run", "Prueba final", kind="control", job=True, examples=[{}, {"min_factor": 3, "bed": [220, 220, 250]}])
def run(ctx: Context, p: RunParams) -> dict[str, Any]:
    """La última comprobación antes de dar un diseño por terminado, en una sola respuesta: `answer` = yes, no o unknown (no se pudo mirar).
    Mueve las juntas de tope a tope y con sus motores, y revisa requisitos (checks y las reglas del diseño), resistencia, pandeo, montaje e impresión.
    `stages` dice de cada uno pass, fail, unknown o none (no aplica), con `why`, y `needs`: el comando que lo arregla o que falta para saberlo (`could` solo lo mejora).
    Aprovecha los cálculos que siguen al día, también tu última motion.simulate; no cambia el diseño ni descarga nada.
    Un unknown no es un sí: complétalo o cuéntaselo al usuario tal cual, y nunca digas que el diseño es seguro."""
    doc, project = ctx.doc, ctx.app.project
    if not doc.parts:
        raise A3DError("no_parts", "No hay piezas que probar.", hint="Importa un STEP o diseña una pieza primero.")
    began, old = time.monotonic(), {} if p.force else _stored(ctx)
    desk = look.Desk(ctx, p.min_factor, p.bed, p.force, old.get("kept", {}))
    rows = desk.all()
    answer, text = verdict(rows)
    report = {"created": time.time(), "design": design_key(doc), "answer": answer, "text": text, "stages": [r.told() for r in rows],
              "limits": {"min_factor": p.min_factor, "bed": p.bed}, "kept": desk.kept, "note": NOTE, "seconds": round(time.monotonic() - began, 1)}
    with ctx.app.bus.lock:
        if ctx.app.project is not project:
            raise A3DError("project_changed", "Se abrió otro proyecto mientras se hacía la prueba.", hint="Repítela.")
        project.results[KEY] = json.dumps(report, ensure_ascii=False).encode()
        project.touch()
    ctx.app.publish_project(ctx.actor)
    ctx.emit("final.finished", {"answer": answer})
    return _present(project.document, report)


def _stored(ctx: Context) -> dict[str, Any]:
    try:
        out = json.loads(ctx.app.project.results.get(KEY, b"{}"))
        return out if isinstance(out, dict) else {}
    except (ValueError, TypeError):
        return {}  # Un archivo dañado se trata como si no se hubiera probado


def _present(doc: Document, report: dict[str, Any]) -> dict[str, Any]:
    return {**{k: v for k, v in report.items() if k not in ("kept", "design")}, "stale": design_key(doc) != report["design"]}


@command("final.get_report", "Leer la prueba final")
def get_report(ctx: Context) -> dict[str, Any]:
    """La última prueba de final.run, guardada con el proyecto. `stale` = el diseño cambió después: no vale, repítela. `report` es null si nunca se hizo."""
    report = _stored(ctx)
    try:
        return {"report": _present(ctx.doc, report) if report else None}
    except KeyError:
        return {"report": None}
