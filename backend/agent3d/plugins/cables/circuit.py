"""De las conexiones de un circuito a sus cables físicos, y de ahí a los pasos de armado."""

from __future__ import annotations

from dataclasses import replace
from typing import TYPE_CHECKING, Any

import numpy as np

from ...core.bus import Context
from ...core.errors import A3DError, NotFound
from ...core.models import Anchor, Cable, CablePoint, Document, Step
from ...core.project import new_id
from ..electronics import schema
from ..motion.kinematics import Mechanism, inverse, pose_matrix
from ..motion.shapes import solid
from ..steps.propose import is_fastener
from . import path, route
from .check import NOTE, check, crossings, overlaps

if TYPE_CHECKING:
    from . import CircuitParams

BEND = 4.0  # Radio mínimo supuesto, en diámetros
COLORS = {"red": "#c2362f", "black": "#2a2d30", "orange": "#d9822b", "yellow": "#d8b52a", "blue": "#3a6fb5", "green": "#3f8f4d", "white": "#e4e6e3",
          "brown": "#7a4f32", "purple": "#7d55a8", "gray": "#8a9196"}  # Los mismos que dibuja el banco Electrónica
SAY = {"red": "rojo", "black": "negro", "orange": "naranja", "yellow": "amarillo", "blue": "azul", "green": "verde", "white": "blanco", "brown": "marrón", "purple": "morado", "gray": "gris"}


def _end(doc: Document, data: schema.Electronics, ref: str) -> tuple[str, route.End] | None:
    cid, _, pin = ref.partition(".")
    c = data.components.get(cid)
    if c is None or c.part not in doc.parts:
        return None
    spec = data.known[c.type]
    known = (spec.get("pins") or {}).get(pin)
    if not known or not known.get("at"):
        return None
    m = pose_matrix(doc.parts[c.part].pose)
    if c.pose:
        m = m @ pose_matrix(c.pose)
    out = np.array(known.get("out") or spec.get("exit") or (0, 0, 1), float)
    return c.part, route.End(m[:3, :3] @ np.array(known["at"], float) + m[:3, 3], m[:3, :3] @ out)


def _name(doc: Document, data: schema.Electronics, cid: str) -> str:
    c = data.components[cid]
    return c.name or (doc.parts[c.part].name if c.part in doc.parts else data.known[c.type]["name"])


_last: tuple[Any, route.Space] | None = None  # Lo que ocupan las piezas tarda en calcularse y no cambia de un cable a otro


def _space(ctx: Context) -> route.Space:
    global _last
    shown = list(ctx.doc.parts.values())  # También las ocultas: que no se vean no quiere decir que no estén
    key = tuple((p.id, p.geometry, tuple(p.pose.position), tuple(p.pose.quat)) for p in shown)
    if _last is None or _last[0] != key:
        meshes = []
        for p in shown:
            s, m = solid(ctx.geometry, p.geometry, "draft"), pose_matrix(p.pose)
            meshes.append((s.vertices @ m[:3, :3].T + m[:3, 3], s.faces))
        _last = key, route.Space.build(meshes, ctx.job.check)
    return replace(_last[1], laid={}, kept={}, near=None)


def lay(ctx: Context, p: CircuitParams) -> dict[str, Any]:
    doc, job = ctx.doc, ctx.job
    data = schema.load(doc)
    for w in p.wires:
        if w not in data.wires:
            raise schema.absent(w, list(data.wires), "la conexión")
    if p.after and p.after not in {s.id for s in doc.steps}:
        raise NotFound("step", p.after, [s.id for s in doc.steps])
    old = {i: w.cable for i, w in data.wires.items() if w.cable in doc.cables}
    todo = [i for i in (p.wires or data.wires) if p.redo or i not in old]
    if not todo:
        raise A3DError("nothing_to_lay", "No hay conexiones por tender.", hint="Usa `redo` para rehacerlas, o monta antes el circuito con electronics.apply.")
    ends = {i: (_end(doc, data, data.wires[i].a), _end(doc, data, data.wires[i].b)) for i in todo}
    alone = [{"wire": i, "why": "Un extremo no está unido a una pieza del montaje."} for i in todo if None in ends[i]]
    ready = sorted((i for i in todo if None not in ends[i]), key=lambda i: float(np.linalg.norm(ends[i][0][1].at - ends[i][1][1].at)))
    if not ready:
        raise A3DError("circuit_loose", "Ningún componente del circuito está unido a una pieza.", hint="Da `part` a cada componente con electronics.apply.")

    job.progress(0.02, "Mirando qué ocupan las piezas")
    space = _space(ctx)
    dropped = {old[i] for i in todo if i in old}
    for c in doc.cables.values():
        if c.id not in dropped and (line := path.of(doc, c)) is not None:
            space.laid[c.id] = (line.sample(0.4)[0], c.diameter)
    mech = Mechanism.build(doc)
    for i, w in data.wires.items():
        if i in todo or i not in old:  # También los que se tenderán otro día: su pin tiene que quedar libre
            for ref in (w.a, w.b):
                if found := _end(doc, data, ref):
                    space.keep(ref, found[1], p.diameter)
    made: dict[str, Cable] = {}
    placed = doc.model_copy(update={"cables": {k: c for k, c in doc.cables.items() if k not in dropped}})
    queue, lifted = list(ready), dict.fromkeys(ready, 0)
    while queue:
        i = queue.pop(0)
        job.check()
        job.progress(0.05 + 0.75 * len(made) / len(ready), f"Tendiendo {data.wires[i].a} a {data.wires[i].b}")
        cable, wall = _try(ctx, space, placed, mech, data, i, ends[i], p)
        if cable is None and wall:
            # Le estorba otro cable: se quita, pasa este y el otro busca después su camino.
            for j in [j for j, c in made.items() if c.id in wall and lifted[j] < 2]:
                lifted[j] += 1
                c = made.pop(j)
                placed.cables.pop(c.id)
                space.laid.pop(c.id)
                queue.append(j)
            cable, wall = _try(ctx, space, placed, mech, data, i, ends[i], p)
        if cable is None:
            names = [doc.parts[x].name if x in doc.parts else placed.cables[x].name for x in wall if x in doc.parts or x in placed.cables]
            alone.append({"wire": i, "why": f"No cabe sin meterse en «{names[0]}»." if names else "No hay hueco por donde pasar.", "fix": "Abre un paso para cables o separa las piezas."})
            continue
        made[i] = placed.cables[cable.id] = cable

    warnings = []
    for n, (i, c) in enumerate(made.items()):
        job.check()
        job.progress(0.8 + 0.18 * n / len(made), "Comprobando los cables")
        report = check(placed, ctx.geometry, c)
        if report["slack_needed"] and report["slack_needed"] > c.slack:
            c.slack = min(1.0, round(report["slack_needed"] + 0.02, 2))
            report = check(placed, ctx.geometry, c)
        warnings += [{"cable": c.id, "wire": i, **{k: x[k] for k in ("kind", "level", "message", "fix", "at") if k in x}} for x in report["warnings"]]

    def write(doc: Document) -> list[str]:
        for cid in dropped:
            doc.cables.pop(cid, None)
        for s in doc.steps:
            s.cables = [c for c in s.cables if c not in dropped]
        now = schema.load(doc)
        for i, c in made.items():
            doc.cables[c.id] = c
            now.wires[i].cable = c.id
        schema.store(doc, now)
        assumed = [c for c in doc.ext.get("cables", {}).get("assumed_radius", []) if c in doc.cables]
        doc.ext["cables"] = {**doc.ext.get("cables", {}), "assumed_radius": assumed + [c.id for c in made.values()]}
        new = _steps(doc, now, made, p.after) if p.steps and doc.steps else []
        doc.steps = [s for s in doc.steps if s.parts or s.cables]
        return new

    steps = ctx.commit(write)
    total = sum(path.cut_length(ctx.doc, c) or 0 for c in made.values())
    return {"laid": {i: c.id for i, c in made.items()}, "steps": steps, "cut_mm": total, "warnings": warnings, "alone": alone, "note": NOTE}


def _try(ctx: Context, space: route.Space, doc: Document, mech: Mechanism, data: schema.Electronics, wid: str,
         ends: tuple[tuple[str, route.End], tuple[str, route.End]], p: CircuitParams) -> tuple[Cable | None, list[str]]:
    """El cable, o None y con qué tropieza."""
    (pa, a), (pb, b) = ends
    wall: list[str] = []
    for spare in (0.3, 0.9, 1.6, 2.4):  # Si con lo justo roza algo, se busca un camino más ancho
        pts = route.find(space, a, b, p.diameter, BEND * p.diameter, spare)
        if pts is None:
            break
        cable = _cable(doc, mech, data, wid, pts, (pa, pb), p)
        line = path.of(doc, cable)
        hits = crossings(doc, ctx.geometry, cable, line) or overlaps(doc, cable, line)
        if not hits:
            route.remember(space, cable.id, pts, p.diameter)
            return cable, []
        wall = [h.get("part") or h["cable"] for h in hits]
    return None, wall


def _cable(doc: Document, mech: Mechanism, data: schema.Electronics, wid: str, pts: list[np.ndarray], owners: tuple[str, str], p: CircuitParams) -> Cable:
    """Cada extremo va con su componente. Lo de en medio, con el que menos se mueve: así la vuelta libre queda junto al otro."""
    w = data.wires[wid]
    size = [len(mech.bodies[mech.body_of[o]]) for o in owners]
    still = owners[0] if size[0] >= size[1] else owners[1]
    points = []
    for k, at in enumerate(pts):
        last = len(pts) - 1 - k
        owner = owners[0] if k == 0 else owners[1] if last == 0 else owners[0] if k == 1 and last > 1 else owners[1] if last == 1 and k > 1 else still
        m = inverse(pose_matrix(doc.parts[owner].pose))
        points.append(CablePoint(anchor=Anchor(part=owner, point=tuple(round(float(v), 3) for v in m[:3, :3] @ at + m[:3, 3])), name=w.a if k == 0 else w.b if k == len(pts) - 1 else ""))
    color = w.color if w.color.startswith("#") else COLORS.get(w.color, COLORS["gray"])
    return Cable(id=new_id("c"), name=f"{w.a} a {w.b}", kind="cable", diameter=p.diameter, min_bend_radius=BEND * p.diameter, points=points, slack=p.slack, color=color, spec="")


def _fixing(doc: Document, step: Step) -> bool:
    names = [doc.parts[p].name for p in step.parts if p in doc.parts]
    return bool(step.turns or step.cables or (names and all(is_fastener(n) for n in names)))


def _steps(doc: Document, data: schema.Electronics, made: dict[str, Cable], after: str | None) -> list[str]:
    pairs: dict[tuple[str, str], list[str]] = {}
    for i in data.wires:
        if i in made:
            a, b = (e.partition(".")[0] for e in (data.wires[i].a, data.wires[i].b))
            pairs.setdefault((a, b) if (a, b) in pairs or (b, a) not in pairs else (b, a), []).append(i)
    if after:
        at = next(k for k, s in enumerate(doc.steps) if s.id == after) + 1
    else:
        parts = {data.components[c].part for pair in pairs for c in pair}
        at = max((k for k, s in enumerate(doc.steps) if parts & set(s.parts)), default=len(doc.steps) - 1) + 1
        while at < len(doc.steps) and _fixing(doc, doc.steps[at]):  # Primero se atornilla la placa; después se cablea
            at += 1
    new = []
    for (a, b), wires in pairs.items():
        lines = [f"{SAY.get(data.wires[i].color, 'cable').capitalize()}: {data.wires[i].a.partition('.')[2]} a {data.wires[i].b.partition('.')[2]}"
                 if data.wires[i].a.startswith(f"{a}.") else
                 f"{SAY.get(data.wires[i].color, 'cable').capitalize()}: {data.wires[i].b.partition('.')[2]} a {data.wires[i].a.partition('.')[2]}" for i in wires]
        new.append(Step(id=new_id("s"), title=f"Conecta {_name(doc, data, a)} con {_name(doc, data, b)}"[:120], description=". ".join(lines) + ".", parts=[],
                        cables=[made[i].id for i in wires], duration=min(6.0, 1.6 + 0.6 * len(wires))))
    doc.steps[at:at] = new
    return [s.id for s in new]
