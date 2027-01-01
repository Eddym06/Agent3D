"""steps.verify: recorre cada trayectoria con la geometría real y dice qué choca, dónde y cuánto."""

from __future__ import annotations

import json
import math
from typing import Any

import numpy as np
from pydantic import Field

from ...core import remember
from ...core.bus import Context, Params, command
from ...core.errors import A3DError
from ...core.models import Document, Step
from ..motion.shapes import solid
from .clash import Clash, Scene
from .edit import get_step
from .spring import squeezed
from .status import KEY, before, load, record
from .trajectory import length, pose_at, windows

TOLERANCE = 0.3
MAX_SAMPLES = 240


def samples(doc: Document, step: Step, step_mm: float) -> np.ndarray:
    n = max(2, math.ceil(length(step) / step_mm))
    if step.turns:
        n = max(n, math.ceil(step.turns * 12 / 0.6))
    # El final (fase 1) no se mira aquí: lo que se solapa ya montado se informa aparte.
    return np.linspace(0, 1, min(n, MAX_SAMPLES) + 1)[:-1]


def sweep(scene: Scene, step: Step, pid: str, placed: list[str], step_mm: float, check: Any) -> list[dict[str, Any]]:
    """Peor choque de una pieza contra cada una de las ya colocadas."""
    doc = scene.doc
    phases = samples(doc, step, step_mm)
    if not placed or not len(phases):
        return []
    at = [pose_at(doc, step, pid, float(u)) for u in phases]
    turn, move = np.array([r for r, _ in at]), np.array([p for _, p in at])
    # Las cajas, todas a la vez: casi ninguna pieza está cerca casi nunca.
    body = solid(scene.store, doc.parts[pid].geometry)
    center, half = turn @ ((body.lo + body.hi) / 2) + move, np.abs(turn) @ ((body.hi - body.lo) / 2)
    low, high = (np.array(x) for x in zip(*(scene.home_box(o) for o in placed), strict=True))
    near = ~((center + half)[:, None] < low).any(axis=2) & ~(high < (center - half)[:, None]).any(axis=2)
    found: list[tuple[int, int, Clash, int]] = []
    for n, other in enumerate(placed):
        mine = np.flatnonzero(near[:, n])
        if not len(mine):
            continue
        check()

        def look(other: str = other, mine: np.ndarray = mine) -> list[Any] | None:
            """[primera posición en que choca, peor posición, su choque]"""
            first, worst = None, None
            for k in mine.tolist():
                check()
                if (c := scene.clash(pid, turn[k], move[k], other)) is None:
                    continue
                first = k if first is None else first
                if worst is None or c.volume > worst[1].volume:
                    worst = k, c
            return worst and [first, worst[0], {**vars(worst[1]), "other": "", "at": np.asarray(worst[1].at).tolist()}]

        key = (remember.placed(scene.store, doc.parts[pid].geometry, doc.parts[pid].home), remember.placed(scene.store, doc.parts[other].geometry, doc.parts[other].home),
               mine, turn[mine], move[mine], float(scene.tolerance))
        if got := remember.recall("paso", key, look):
            found.append((got[0], n, Clash(**{**got[2], "other": other, "at": np.array(got[2]["at"])}), got[1]))
    found.sort(key=lambda x: x[:2])
    worst = {c.other: (c, float(phases[k])) for _, _, c, k in found}
    first = {c.other: float(phases[f]) for f, _, c, _ in found}
    end = pose_at(doc, step, pid, 1.0)[1]
    out = []
    for other, (c, u) in worst.items():
        left = float(np.linalg.norm(pose_at(doc, step, pid, u)[1] - end))
        out.append({"part": pid, "part_name": doc.parts[pid].name, "other": other, "other_name": doc.parts[other].name,
                    "depth_mm": round(c.depth, 2), "volume_mm3": round(c.volume, 1), "at": [round(float(v), 1) for v in c.at],
                    "phase": round(u, 3), "first_phase": round(first[other], 3), "distance_to_go_mm": round(left, 1)})
    return sorted(out, key=lambda x: -x["volume_mm3"])


def eased(scene: Scene, step: Step, pid: str, hit: list[dict[str, Any]], step_mm: float, check: Any) -> dict[str, Any] | None:
    """Si es un anillo elástico y se monta a presión, cuánto hay que cerrarlo o abrirlo para que pase. None si ni así."""
    doc = scene.doc
    if step.action != "snap" or not hit:
        return None
    for change, stress, body in squeezed(doc, doc.parts[pid], solid(scene.store, doc.parts[pid].geometry)):
        for u in samples(doc, step, step_mm):
            check()
            r, p = pose_at(doc, step, pid, float(u))
            if any(scene.meets(body, r, p, c["other"]) for c in hit):
                break
        else:
            return {"part": pid, "part_name": doc.parts[pid].name, "radius_change_mm": round(change, 2), "stress_MPa": round(stress),
                    "yield_MPa": doc.materials[doc.parts[pid].material or ""].yield_strength}
    return None


class VerifyParams(Params):
    steps: list[str] | None = Field(None, description="Pasos que comprobar; si falta, todos")
    tolerance_mm: float = Field(TOLERANCE, ge=0, le=5, description="Solape medio que se admite como ajuste u holgura de la malla")
    step_mm: float = Field(1.5, ge=0.2, le=20, description="Avance entre comprobaciones; lo más fino que eso puede escaparse")


@command("steps.verify", "Comprobar pasos", kind="control", job=True, examples=[{}, {"steps": ["s_1a2b3c4d"], "step_mm": 0.5}])
def verify(ctx: Context, p: VerifyParams) -> dict[str, Any]:
    """Recorre la trayectoria de cada paso contra las piezas colocadas antes y dice cuáles chocan, dónde (`at`, mm en el mundo),
    cuánto (`depth_mm`, `volume_mm3`) y a qué distancia del final. El solape que las piezas ya tienen montadas (roscas sin
    dibujar, ajustes a presión) se descuenta y se lista en `assembled_overlaps`. Un anillo elástico con acción snap se prueba cerrado o
    abierto lo que admiten su corte y su material: `elastic_rings` dice cuánto y con qué tensión. Límites: mira posiciones cada `step_mm`, usa
    mallas con error de décimas y no comprueba si caben la mano o la herramienta. No modifica los pasos."""
    doc, job, project = ctx.doc, ctx.job, ctx.app.project
    if not doc.steps:
        raise A3DError("no_steps", "Todavía no hay pasos que comprobar.", hint="Créalos con steps.propose o steps.create.")
    todo = [get_step(doc, s) for s in p.steps] if p.steps else list(doc.steps)
    scene = Scene(doc, ctx.geometry, p.tolerance_mm)
    results: dict[str, dict[str, Any]] = {}
    bent: list[dict[str, Any]] = []
    fits: dict[tuple[str, str], dict[str, Any]] = {}
    total = max(sum(len(s.parts) for s in todo), 1)
    done = 0
    for s in todo:
        placed = before(doc, s)
        clashes: list[dict[str, Any]] = []
        turn = len({w[1] for w in windows(s)}) > 1
        for i, pid in enumerate(s.parts):
            job.progress(done / total, s.title)
            against = placed + (s.parts[:i] if turn else [])
            hit = sweep(scene, s, pid, against, p.step_mm, job.check)
            if ring := eased(scene, s, pid, hit, p.step_mm, job.check):
                bent.append(ring)
            else:
                clashes += hit
            for other in against:
                if (t := scene.rest(pid, other)) > p.tolerance_mm:
                    fits[pid, other] = {"a": pid, "b": other, "names": [doc.parts[pid].name, doc.parts[other].name], "thickness_mm": round(t, 2)}
            done += 1
        results[s.id] = record(doc, s, clashes)
    with ctx.app.bus.lock:
        if ctx.app.project is not project:
            raise A3DError("project_changed", "Se abrió otro proyecto mientras se comprobaba.", hint="Vuelve a comprobar.")
        ids = {s.id for s in project.document.steps}
        merged = {k: v for k, v in {**load(project), **results}.items() if k in ids}
        project.results[KEY] = json.dumps({"tolerance_mm": p.tolerance_mm, "steps": merged}, ensure_ascii=False).encode()
        project.touch()
    ctx.app.publish_project(ctx.actor)
    ctx.emit("steps.verified", {"steps": list(results)})
    used = {x for s in doc.steps for x in s.parts}
    opened = sorted({doc.parts[x].name for s in todo for x in [*s.parts, *before(doc, s)] if solid(ctx.geometry, doc.parts[x].geometry).manifold is None})
    warnings = []
    if opened:
        warnings.append("Sin volumen cerrado, así que sus choques no se pudieron medir: " + ", ".join(f"«{n}»" for n in opened[:8]) + ".")
    if empty := [s.title for s in todo if s.parts and length(s) == 0]:
        warnings.append("Sin trayectoria; solo se sabe que aparecen en su sitio: " + ", ".join(f"«{n}»" for n in empty[:8]) + ".")
    bad = [{"step": s.id, "index": doc.steps.index(s), "title": s.title, "collisions": results[s.id]["collisions"][:6]}
           for s in todo if results[s.id]["collisions"]]
    blind = {s.id for s in todo if s.parts and length(s) == 0 and before(doc, s)} - {x["step"] for x in bad}
    return {"checked": len(todo), "ok": len(todo) - len(bad) - len(blind), **({"without_path": len(blind)} if blind else {}), "colliding": bad, "assembled_overlaps": list(fits.values())[:20],
            **({"elastic_rings": bent} if bent else {}),
            "parts_without_step": [{"id": x.id, "name": x.name} for x in doc.parts.values() if x.id not in used][:40],
            "tolerance_mm": p.tolerance_mm, "step_mm": p.step_mm, "warnings": warnings}
