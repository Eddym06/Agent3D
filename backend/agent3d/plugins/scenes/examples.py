"""Escenas preparadas a partir de lo que tenga el ensamble. Sirven de ejemplo y de punto de partida.

No suponen nada en silencio: lo que no sale del diseño se anota en `assumptions`.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

import numpy as np

from ...core.bus import Context
from ...core.errors import A3DError
from ...core.models import Document, Joint
from ..motion.kinematics import DOFS, Mechanism, pose_matrix
from ..motion.run import SimulateParams, simulate_
from ..motion.run import _list as list_runs
from .bake import Baker, source
from .props import base_matrix, depth_inside, size_of, unit
from .schema import Action, Key, Label, Place, Prop, SceneData, Shot

PITCH = 2.0  # mm por vuelta supuestos en un husillo

TEXT = {
    "es": {
        "clamp": "Sujetar una pieza", "clampWhat": "Se apoya la pieza entre las mordazas y se gira la palanca hasta que queda sujeta.",
        "work": "Pieza de {n} mm", "workName": "Pieza por sujetar", "drop": "Baja la pieza", "hold": "Mano que la coloca", "crank": "Mano en «{part}»",
        "turns": "{n} vueltas a la palanca", "advance": "La mordaza avanza {n} mm", "done": "Pieza sujeta",
        "pitch": "Se supone que el husillo avanza {p:g} mm por vuelta: el diseño no lo dice.",
        "size": "La pieza de {n} mm es un ejemplo: no forma parte del diseño.", "force": "No se calcula cuánto aprieta.",
        "running": "Funcionando", "runningWhat": "El mecanismo en marcha sobre una mesa, tal como lo calculó la simulación.",
        "motion": "Movimiento del mecanismo", "stroke": "Recorre {n} mm", "rev": "{n} vueltas en {s} s", 
        "show": "Sobre la mesa", "showWhat": "Una vuelta alrededor del conjunto para ver qué es y qué tamaño tiene.", "dims": "{x} × {y} × {z} mm", "person": "Persona de 1,70 m",
    },
    "en": {
        "clamp": "Clamp a part", "clampWhat": "The part rests between the jaws and the lever is turned until it is held.",
        "work": "{n} mm part", "workName": "Part to clamp", "drop": "The part comes down", "hold": "Hand placing it", "crank": "Hand on “{part}”",
        "turns": "{n} turns of the lever", "advance": "The jaw moves {n} mm", "done": "Part held",
        "pitch": "The screw is assumed to advance {p:g} mm per turn: the design does not say.",
        "size": "The {n} mm part is an example: it is not in the design.", "force": "Clamping force is not worked out.",
        "running": "Running", "runningWhat": "The mechanism at work on a table, as worked out by the simulation.",
        "motion": "Mechanism motion", "stroke": "Travels {n} mm", "rev": "{n} turns in {s} s", 
        "show": "On the table", "showWhat": "A turn around the assembly to see what it is and how big it is.", "dims": "{x} × {y} × {z} mm", "person": "Person, 1.70 m",
    },
}


def _n(v: float, language: str, digits: int = 1) -> str:
    text = f"{v:.{digits}f}".rstrip("0").rstrip(".") if digits else f"{v:.0f}"
    return text.replace(".", ",") if language == "es" else text


def build(ctx: Context, kind: str, language: str) -> tuple[str, SceneData]:
    if not ctx.doc.parts:
        raise A3DError("nothing_visible", "No hay piezas que enseñar.", hint="Importa un STEP primero.")
    say = TEXT[language]
    if kind in ("auto", "clamp"):
        ctx.job.progress(None, "Buscando qué se puede sujetar")
        if (made := clamp(ctx, say, language)) is not None:
            return "clamp", made
        if kind == "clamp":
            raise A3DError("example_unfit", "Este ensamble no parece una mordaza: hace falta una corredera con límites, dos caras enfrentadas y un giro con el mismo eje.",
                           hint="Prueba con kind = running o show, o crea la escena con scenes.create.")
    if kind == "running" or (kind == "auto" and any(j.motor and j.motor.enabled for j in ctx.doc.joints.values())):
        return "running", running(ctx, say, language)
    return "show", show(ctx, say, language)


# --- Sujetar ------------------------------------------------------------------------------------


@dataclass
class _Flat:
    part: str
    points: np.ndarray
    normal: np.ndarray
    area: float


def _flats(doc: Document, ctx: Context, axis: np.ndarray) -> list[_Flat]:
    """Zonas planas perpendiculares a un eje, con las piezas montadas. Las caras de una pieza en el mismo plano (un estriado) cuentan como una."""
    out: dict[tuple[str, bool, float], _Flat] = {}
    for part in doc.parts.values():
        m, g = pose_matrix(part.home), doc.geometries[part.geometry]
        mesh = ctx.geometry.mesh(part.geometry)
        spans = {f[0]: f for f in mesh.faces}
        for f in g.faces:
            if f.kind != "plane" or f.normal is None or f.id not in spans:
                continue
            n = m[:3, :3] @ f.normal
            if abs(abs(float(n @ axis)) - 1) > 1e-3:
                continue
            _, start, count = spans[f.id]
            p = mesh.positions[mesh.indices[start: start + count]].astype(float)
            p = p @ m[:3, :3].T + m[:3, 3]
            key = part.id, float(n @ axis) > 0, round(float(p[0] @ axis), 2)
            if old := out.get(key):
                old.points, old.area = np.concatenate([old.points, p]), old.area + f.area
            else:
                out[key] = _Flat(part.id, p, n, f.area)
    return [f for f in out.values() if f.area > 25]


def clamp(ctx: Context, say: dict[str, str], language: str) -> SceneData | None:
    doc = ctx.doc
    for j in doc.joints.values():
        if j.type == "slider" and j.limits and abs(j.axis[2]) < 0.2 and (made := _clamp(ctx, j, say, language)):
            return made
    return None


def _clamp(ctx: Context, slide: Joint, say: dict[str, str], language: str) -> SceneData | None:
    doc, axis = ctx.doc, unit(slide.axis)
    mech = Mechanism.build(doc, prefer=slide.id)
    if mech.cuts or any(slide.id == k.id for k in mech.locked):
        return None
    moving = set()
    grow = {mech.body_of[slide.child]}
    for e in mech.tree:  # Lo que cuelga de la corredera se mueve con ella.
        if e.parent in grow:
            grow.add(e.child)
    for b in grow:
        moving |= set(mech.bodies[b])
    turner = next((k for k in doc.joints.values() if k.type == "revolute" and k.child in moving and abs(abs(float(unit(k.axis) @ axis)) - 1) < 1e-3), None)
    if turner is None:
        return None
    flats = _flats(doc, ctx, axis)
    pairs = []
    for a in (f for f in flats if f.part in moving):
        for b in (f for f in flats if f.part not in moving and float(f.normal @ a.normal) < -0.99):
            gap = float((b.points[0] - a.points[0]) @ a.normal)
            sign = 1 if float(a.normal @ axis) > 0 else -1
            room = slide.limits.upper if sign > 0 else -slide.limits.lower
            if gap < 5 or room < 1:
                continue
            lo, hi = np.maximum(a.points.min(axis=0), b.points.min(axis=0)), np.minimum(a.points.max(axis=0), b.points.max(axis=0))
            side = [k for k in range(3) if abs(axis[k]) < 0.5]
            shared = float(np.prod([max(hi[k] - lo[k], 0) for k in side]))
            if shared > 50:
                pairs.append((shared / max(a.area, b.area) * math.sqrt(shared) / gap, gap, room, sign, a, b, lo, hi))
    baker = Baker(doc, ctx.geometry, SceneData(title="x", place=Place(kind="none")), {})
    lo_all, hi_all = baker.bounds(baker.home)
    for _, gap, room, sign, _a, b, lo, hi in sorted(pairs, key=lambda p: -p[0])[:12]:
        thick = float(max(1, round(gap * 0.8)))
        travel = gap - thick
        if travel > room or travel < 0.5:
            thick, travel = gap - min(room, gap * 0.2), min(room, gap * 0.2)
        k = int(np.argmax(np.abs(axis)))
        other = 1 - k
        wide = float(min((hi[other] - lo[other]) * 0.7, 66))
        # La pieza se apoya contra la mordaza quieta y descansa sobre lo que haya debajo del hueco.
        at = (lo + hi) / 2
        at[k] = b.points[0][k] - sign * thick / 2
        floor = _under(baker, at, thick * 0.4, float(lo[2]), float(lo_all[2]))
        size = np.zeros(3)
        size[k], size[other], size[2] = thick, wide, float(hi[2]) - floor + 10
        work = Prop(id="work", name=say["workName"], shape="box", size=tuple(size.tolist()), position=(float(at[0]), float(at[1]), floor))
        if _hits(baker, work) > 0.3:
            continue
        return _clamp_scene(ctx, baker, slide, turner, work, axis, k, sign, travel, thick, say, language, lo_all, hi_all, moving)
    return None


def _under(baker: Baker, at: np.ndarray, half: float, below: float, bottom: float) -> float:
    """Altura de lo primero que hay debajo de un punto."""
    best = bottom
    for i, pid in enumerate(baker.parts):
        mesh = baker.store.mesh(baker.doc.parts[pid].geometry)
        m = baker.home[i]
        p = mesh.positions.astype(float) @ m[:3, :3].T + m[:3, 3]
        t = p[mesh.triangles.astype(np.int64)]
        d1, d2 = t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]
        det = d1[:, 0] * d2[:, 1] - d1[:, 1] * d2[:, 0]
        ok = np.abs(det) > 1e-9
        for dx, dy in ((0, 0), (half, half), (-half, half), (half, -half), (-half, -half)):
            q = np.array((at[0] + dx, at[1] + dy)) - t[:, 0, :2]
            u = np.where(ok, (q[:, 0] * d2[:, 1] - q[:, 1] * d2[:, 0]) / np.where(ok, det, 1), -1)
            v = np.where(ok, (d1[:, 0] * q[:, 1] - d1[:, 1] * q[:, 0]) / np.where(ok, det, 1), -1)
            z = t[:, 0, 2] + u * d1[:, 2] + v * d2[:, 2]
            hit = ok & (u >= 0) & (v >= 0) & (u + v <= 1) & (z <= below + 1e-6)
            if hit.any():
                best = max(best, float(z[hit].max()))
    return best


def _hits(baker: Baker, p: Prop) -> float:
    m = np.linalg.inv(base_matrix(p))
    return max(depth_inside(p.shape, size_of(p), (baker.points(pid) @ baker.home[i][:3, :3].T + baker.home[i][:3, 3]) @ m[:3, :3].T + m[:3, 3])
               for i, pid in enumerate(baker.parts))


def _clamp_scene(ctx: Context, baker: Baker, slide: Joint, turner: Joint, work: Prop, axis: np.ndarray, k: int, sign: int, travel: float, thick: float,
                 say: dict[str, str], language: str, lo: np.ndarray, hi: np.ndarray, moving: set[str]) -> SceneData:
    doc = ctx.doc
    go = axis * sign  # Hacia donde aprieta
    v3 = lambda v: tuple(float(x) for x in v)  # noqa: E731
    # La palanca: lo que gira con el husillo y queda más lejos de su eje, del lado del que mira.
    mech = Mechanism.build(doc, prefer=turner.id)
    spin = mech.bodies[mech.body_of[turner.child]]
    o, e = np.array(turner.origin), unit(turner.axis)

    def radial(pid: str) -> tuple[float, float]:
        c = baker._center(pid)
        r = (c - o) - e * ((c - o) @ e)
        return round(float(np.linalg.norm(r)), 1), -float(r[1])

    knob = max(spin, key=radial)
    outward = -go if float((baker._center(knob) - (lo + hi) / 2) @ go) < 0 else go
    turns = max(1.0, travel / PITCH)
    angle = 360 * turns * (1 if float(go @ e) > 0 else -1)
    # Si la palanca barre por debajo del apoyo, el conjunto va al borde de la mesa, como se monta en un taller.
    reach = max(float(np.linalg.norm(np.cross(baker.points(p) @ baker.home[baker.index[p]][:3, :3].T + baker.home[baker.index[p]][:3, 3] - o, e), axis=1).max()) for p in spin)
    place = Place(kind="table")
    big = float(max(hi[0] - lo[0], hi[1] - lo[1]))
    if o[2] - reach < lo[2] - 0.2:
        fixed = [baker.index[p] for p in baker.parts if p not in moving]
        flo, fhi = baker.bounds(baker.home, fixed or None)
        edge = float((fhi if outward[k] > 0 else flo)[k])
        size = [max(big * 3.4, 700.0), max(big * 2.4, 480.0), 30.0]
        if k == 1:
            size[0], size[1] = size[1], size[0]
        center = edge - float(outward[k]) * size[k] / 2
        offset = [0.0, 0.0, 0.0]
        offset[k] = center - float((lo + hi)[k]) / 2
        place = Place(kind="table", size=tuple(size), offset=tuple(offset))
    spin_name = doc.parts[knob].name
    # El rótulo de las vueltas señala el extremo del eje, que no se mueve de sitio al girar.
    tip = o + outward * max(float(((baker.points(p) @ baker.home[baker.index[p]][:3, :3].T + baker.home[baker.index[p]][:3, 3] - o) @ outward).max()) for p in spin)
    crank0, crank1 = 3.0, round(3.0 + max(2.4, min(turns * 1.15, 7)), 2)
    end = round(crank1 + 2.4, 1)
    far = (0.0, 0.0, float(hi[2] - lo[2]) * 1.5 + 40)
    side = [0.0, 0.0, 0.0]
    side[1 - k] = 1.0
    toward = np.array((0.0, 0.0, 0.75)) + outward * 1.0
    toward[1 - k] += -1.15 if k == 0 else 1.15
    close = np.array((0.0, 0.0, 1.35)) + outward * 0.45
    close[1 - k] += -0.9 if k == 0 else 0.9
    return SceneData(
        title=say["clamp"], description=say["clampWhat"], duration=end, place=place, props=[work],
        actions=[
            Action(id="drop", kind="prop", prop="work", name=say["drop"], start=0.4, end=1.9, keys=[Key(t=0.4, offset=far), Key(t=1.9)]),
            Action(id="hold", kind="hand", prop="work", name=say["hold"], start=0.7, end=2.0, gesture="grip", approach=(0, 0, -1), across=v3(side)),
            Action(id="crank", kind="hand", part=knob, name=say["crank"].format(part=spin_name), start=2.8, end=round(crank1 + 0.1, 2), gesture="pinch", approach=v3(-outward),
                   across=(0, 0, 1)),
            Action(id="turn", kind="joint", joint=turner.id, name=turner.name, start=crank0, end=crank1,
                   keys=[Key(t=crank0), Key(t=crank1, value=angle)]),
            Action(id="slide", kind="joint", joint=slide.id, name=slide.name, start=crank0, end=crank1,
                   keys=[Key(t=crank0), Key(t=crank1, value=sign * travel)]),
        ],
        labels=[
            Label(id="what", text=say["work"].format(n=_n(thick, language)), prop="work", start=1.0, end=2.8),
            Label(id="lever", text=say["turns"].format(n=_n(turns, language)), part=slide.child, at=v3(tip), start=crank0, end=crank1),
            Label(id="advance", text=say["advance"].format(n=_n(travel, language)), part=slide.child, start=crank0 + 0.6, end=crank1),
            Label(id="done", text=say["done"], prop="work", start=crank1 + 0.4),
        ],
        shots=[Shot(t=0, toward=v3(toward), zoom=0.9), Shot(t=2.2, toward=v3(toward), zoom=0.9), Shot(t=crank0 + 0.4, toward=v3(toward * (1, 0.8, 0.8)), zoom=0.84),
               Shot(t=crank1, toward=v3(toward * (1, 0.8, 0.8)), zoom=0.84), Shot(t=crank1 + 1.2, toward=v3(close), focus=["work"], zoom=0.42)],
        assumptions=[say["size"].format(n=_n(thick, language)), say["pitch"].format(p=PITCH), say["force"]],
    )


# --- Funcionando --------------------------------------------------------------------------------


def running(ctx: Context, say: dict[str, str], language: str) -> SceneData:
    runs = [r for r in list_runs(ctx.app) if r["stable"] and not r["stale"] and not r["draft"] and r["duration_s"] >= 1]
    if runs:
        run, title = runs[0]["run"], runs[0]["title"]
    else:
        title = say["running"]
        run = simulate_(ctx, SimulateParams(duration=4, title=title))["run"]
    head = source(ctx.app.project.results, run).run.head
    last = float(head["summary"]["duration_s"])
    span = min(last, 12.0)
    labels, taken = [], set()
    order = sorted(head["summary"]["joints"], key=lambda j: -(j["max"] - j["min"]) * (1 if j["unit"] == "mm" else 0.02))
    for j in order:
        joint, size = ctx.doc.joints.get(j["id"]), j["max"] - j["min"]
        if joint is None or joint.child in taken or len(labels) >= 2 or not DOFS[joint.type]:
            continue
        if j["unit"] == "mm" and size > 1 and not any(x[0] == "mm" for x in labels):
            labels.append(("mm", joint.child, None, say["stroke"].format(n=_n(size, language))))
        elif j["unit"] != "mm" and size > 300 and joint.motor and not any(x[0] == "deg" for x in labels):
            # Señala el eje, sujeto a la pieza quieta: así el rótulo no da vueltas.
            labels.append(("deg", joint.parent, joint.origin, say["rev"].format(n=_n(size / 360, language), s=_n(span, language))))
        else:
            continue
        taken.add(joint.child)
    start = 0.8
    duration = round(start + span + 0.6, 1)
    return SceneData(
        title=say["running"], description=say["runningWhat"], duration=duration, place=Place(kind="table"),
        actions=[Action(id="motion", kind="simulation", run=run, name=say["motion"], start=start, end=start + span, run_end=span)],
        labels=[Label(id=f"fact_{i + 1}", text=text, part=part, at=at, start=round(start + 0.4 + i * 0.5, 2), end=start + span) for i, (_, part, at, text) in enumerate(labels)],
        shots=[Shot(t=0, toward=(1, -1.25, 0.85), zoom=0.85), Shot(t=start + span * 0.45, toward=(0.35, -1.35, 0.6), zoom=1),
               Shot(t=duration, toward=(-0.45, -1.35, 0.55), zoom=1)],
    )


# --- Enseñar ------------------------------------------------------------------------------------


def show(ctx: Context, say: dict[str, str], language: str) -> SceneData:
    baker = Baker(ctx.doc, ctx.geometry, SceneData(title="x", place=Place(kind="none")), {})
    lo, hi = baker.bounds(baker.home)
    size = hi - lo
    big = bool(size.max() > 700)
    turn = lambda a: (math.cos(math.radians(a)), math.sin(math.radians(a)), 0.55)  # noqa: E731
    main = max(ctx.doc.parts.values(), key=lambda p: ctx.doc.geometries[p.geometry].volume).id
    props: list[Prop] = []
    if big:
        props.append(Prop(id="person", name=say["person"], shape="person", position=(float(lo[0] - 450), float((lo + hi)[1] / 2), float(lo[2]))))
    return SceneData(
        title=say["show"], description=say["showWhat"], duration=8, place=Place(kind="floor" if big else "table"), props=props,
        labels=[Label(id="dims", text=say["dims"].format(**{a: _n(float(v), language, 0) for a, v in zip("xyz", size, strict=True)}), part=main, start=1.2, end=6.8)],
        shots=[Shot(t=i * 2, toward=turn(-52 - i * 90), zoom=0.85 if not big else 0.6) for i in range(5)],
    )


__all__: list[Any] = ["build"]
