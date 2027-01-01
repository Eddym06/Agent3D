"""Un conjunto de ForgeDown en el proyecto: cada `piece` es una pieza normal y cada `joint`, una junta normal.

En `ext.forge`: `parts[pid]` lleva además `set`, `piece` y `at` (su sitio según el diseño); `sets[id]` guarda el texto, una vez para todas, y qué
junta es cada unión. `designs()` se lo devuelve a cada pieza, así que el resto de la aplicación no necesita saber que nacieron juntas.
"""

from __future__ import annotations

from collections.abc import Collection
from typing import Any

import numpy as np

from ...core.bus import Context
from ...core.errors import A3DError
from ...core.models import Coupling, Document, Geometry, Group, Joint, Limits, Part, Teeth
from ...core.project import new_id
from ..motion.joints import refresh_values
from ..motion.kinematics import inverse, matrix_pose, pose_matrix
from . import advice, engine, unfinished
from .margins import rules  # noqa: F401


def members(mine: dict[str, dict[str, Any]], sid: str) -> dict[str, str]:
    """Pieza del diseño → pieza del proyecto."""
    return {str(v["piece"]): pid for pid, v in mine.items() if v.get("set") == sid}


def piece_of(r: engine.AssemblyResult, name: str) -> engine.PieceOut:
    if found := next((p for p in r.pieces if p.name == name), None):
        return found
    why = unfinished.reasons(r, name)
    raise A3DError("piece_failed", f"«{name}» no sale con el texto de ahora: el proyecto conserva su última forma buena.", status=409,
                   hint=" ".join(x["error"] for x in why)[:600] or "Arregla antes lo que falló en el conjunto.", details={"failed": r.failed[:20]})


def _outer(r: engine.AssemblyResult) -> np.ndarray:
    """Medidas del conjunto. La caja justa de una forma girada es lenta: solo se calcula en las piezas que pueden asomar por fuera."""
    if any(p.body.mesh for p in r.pieces):
        box = r.body.shape.bounding_box()
        return np.array([*box.max]) - np.array([*box.min])  # Una pieza esculpida trae una caja sin «size»
    corners = [engine.travel.corners_of(p.body.shape) @ p.matrix[:3, :3].T + p.matrix[:3, 3] for p in r.pieces]
    lows, highs = np.array([c.min(axis=0) for c in corners]), np.array([c.max(axis=0) for c in corners])  # seguro que caben aquí
    low, high, left = np.full(3, np.inf), np.full(3, -np.inf), set(range(len(r.pieces)))
    while left:
        over = {k: float(max((low - lows[k]).max(), (highs[k] - high).max())) for k in left}
        k = max(left, key=lambda n: (over[n], float((highs[n] - lows[n]).max())))
        if over[k] <= 0:
            break
        left.discard(k)
        box = engine._placed_shape(r.pieces[k].body, r.pieces[k].matrix).bounding_box()
        low, high = np.minimum(low, tuple(box.min)), np.maximum(high, tuple(box.max))
    return high - low


def told(r: engine.AssemblyResult, shapes: dict[str, Geometry], ids: dict[str, str] | None = None) -> dict[str, Any]:
    """Lo que se cuenta de un conjunto, con cada pieza por su nombre."""
    pieces = [{"piece": p.name, "name": p.label, **({"part": ids[p.name]} if ids and p.name in ids else {}), "position": [round(float(x), 3) for x in p.matrix[:3, 3]],
               "size": [round(b - a, 3) for a, b in zip(shapes[p.name].bbox_min, shapes[p.name].bbox_max, strict=True)], "volume_mm3": round(p.body.volume, 2), "steps": p.steps,
               **({"mesh": dict(p.body.shape.info)} if p.body.mesh else {}), **({"params": p.params} if p.params else {})} for p in r.pieces]
    size = _outer(r)
    said = [{k: v for k, v in {"name": j.name, "type": j.type, "parent": j.parent, "child": j.child,
                                "limits": list(j.limits) if j.limits else None, "limits2": list(j.limits2) if j.limits2 else None,
                                "motor": j.motor.model_dump(exclude_none=True) if j.motor else None, "spring": j.spring.model_dump() if j.spring else None}.items() if v is not None} for j in r.joints]
    out: dict[str, Any] = {**unfinished.told(r), "size": [round(float(v), 3) for v in size], "volume_mm3": round(sum(p.body.volume for p in r.pieces), 2), "params": r.params, "pieces": pieces,
                           "joints": said}
    if r.fits:
        out["fits"] = [{"name": f.name, "kind": f.kind, "shaft": f.shaft_piece, "hole": f.hole_piece, "clearance": round(f.clearance, 4), "diameter": round(2 * f.shaft_radius, 4)} for f in r.fits]
    if r.couplings:
        out["couplings"] = [{k: v for k, v in {"name": c.name, "kind": c.kind, "first": c.first, "second": c.second, "ratio": round(c.ratio, 9),
                                                   "pitch": round(c.pitch, 4) if c.pitch is not None else None,
                                                   "backlash": c.backlash and round(c.backlash, 5), "loss": c.loss, "play_mm": c.teeth and c.teeth["play"]}.items() if v is not None} for c in r.couplings]
    if r.meshes:
        out["meshes"] = [{"name": m.name, "first": f"{m.first_piece}.{m.first_gear}", "second": f"{m.second_piece}.{m.second_gear}",
                          "distance": round(m.distance, 4), "rotation_deg": round(m.rotation_deg, 4)} for m in r.meshes]
    if checks := rules(r):
        out |= {"checks": checks, "checks_ok": all(c["ok"] for c in checks)}
    if r.clears:
        still = {j.name for j in r.joints if j.type == "fixed"}  # su valor es siempre cero: con cien tornillos taparían lo demás
        out["clears"] = [_without(c.to_dict(), still) for c in r.clears]
    if r.reaches:
        out["reaches"] = [_without(x.to_dict(), {j.name for j in r.joints if j.type == "fixed"}) for x in r.reaches]
    if r.skipped:
        out["skipped"] = r.skipped
    warnings = list(r.notes) + advice.rubs(r)
    for c in r.clears:
        if c.note not in warnings:
            warnings.append(c.note)
    for x in r.reaches:
        if x.note not in warnings:
            warnings.append(x.note)
    if any(j.type == "ball" and j.limits for j in r.joints):
        warnings.append("Los topes de una rótula solo frenan en la física, y como un cono: cuenta el de arriba.")
    return out | {"warnings": warnings}


def _without(told: dict[str, Any], names: set[str]) -> dict[str, Any]:
    """Quita de las posiciones (`values`, `at`…) las uniones que no se mueven."""
    def clean(k: str, v: Any) -> Any:
        if isinstance(v, dict) and (k in ("values", "at") or k.endswith("_values")):
            return {n: x for n, x in v.items() if n not in names}
        return [_without(x, names) if isinstance(x, dict) else x for x in v] if isinstance(v, list) else v
    return {k: clean(k, v) for k, v in told.items()}


def _joint(j: engine.JointOut, jid: str, ids: dict[str, str], shift: np.ndarray, was: Joint | None, had: Collection[str] = ()) -> Joint:
    """La junta de una unión. Lo que el diseño no dice (motor, muelle, rozamiento) se conserva, salvo lo que decía la última vez
    (`had`): si se borró del texto, se va."""
    spot, axis = shift[:3, :3] @ np.array(j.origin) + shift[:3, 3], shift[:3, :3] @ np.array(j.axis)
    said = {"name": j.name, "type": j.type, "parent": ids[j.parent], "child": ids[j.child], "origin": tuple(float(x) for x in spot), "axis": tuple(float(x) for x in axis),
            "limits": Limits(lower=j.limits[0], upper=j.limits[1]) if j.limits else None,
            "limits2": Limits(lower=j.limits2[0], upper=j.limits2[1]) if j.limits2 else None}
    if j.motor is not None:
        said["motor"] = j.motor.model_copy(update={"enabled": bool(was and was.motor and was.motor.enabled)})
    if j.spring is not None:
        said["spring"] = j.spring
    said |= {k: None for k in had if k not in said}
    kept = was.model_dump(exclude={*said, "id", "value"}) if was and was.type == j.type else {}
    return Joint(id=jid, **said, **kept)


def _links(doc: Document, r: engine.AssemblyResult, ids: dict[str, str], shifts: dict[str, np.ndarray], known: dict[str, str], had: dict[str, list[str]] | None = None) -> dict[str, str]:
    """Pone, cambia y quita las juntas para que sean las del diseño."""
    out: dict[str, str] = {}
    for j in r.joints:
        jid = known.get(j.name) or new_id("j")
        doc.joints[jid] = _joint(j, jid, ids, shifts[j.parent], doc.joints.get(jid), (had or {}).get(j.name, []))
        out[j.name] = jid
    for name, jid in known.items():
        if name in out:
            continue
        if unfinished.held(name, r.lost) and jid in doc.joints and {doc.joints[jid].parent, doc.joints[jid].child} <= set(ids.values()):
            out[name] = jid  # Su pieza falló: la junta de antes espera con ella
        else:
            doc.joints.pop(jid, None)
    doc.drop_loose_couplings()
    return out


def _ties(doc: Any, r: engine.AssemblyResult, joints: dict[str, str], known: dict[str, str], said: dict[str, list[float | None]]) -> dict[str, str]:
    """Los acoples del diseño, entre las juntas del proyecto. Devuelve nombre en el texto → acople.
    `said` es el juego y las pérdidas que puso el texto la última vez: lo que ya no coincide se cambió a mano y se respeta."""
    out = {}
    for c in r.couplings:
        cid = known.get(c.name) or new_id("k")
        backlash, loss = c.backlash, c.loss
        if (old := doc.couplings.get(cid)) is not None:
            before = said.get(c.name, [None, None])
            backlash = old.backlash if backlash == before[0] else backlash
            loss = old.loss if loss == before[1] else loss
        doc.couplings[cid] = Coupling(id=cid, name=c.name, kind=c.kind, first=joints[c.first], second=joints[c.second], ratio=c.ratio,
                                      radius=c.radius, pressure=c.pressure, backlash=backlash, loss=loss, teeth=Teeth(**c.teeth) if c.teeth else None)
        out[c.name] = cid
    for name, cid in known.items():
        if name in out:
            continue
        if unfinished.held(name, r.lost) and cid in doc.couplings and {doc.couplings[cid].first, doc.couplings[cid].second} <= set(joints.values()):
            out[name] = cid
        else:
            doc.couplings.pop(cid, None)
    return out


def _said(r: engine.AssemblyResult) -> dict[str, list[float | None]]:
    return {c.name: [c.backlash, c.loss] for c in r.couplings if c.backlash is not None or c.loss is not None}


def _drives(r: engine.AssemblyResult, before: dict[str, list[str]] | None = None, joints: dict[str, str] | None = None) -> dict[str, list[str]]:
    """Qué uniones llevan motor o muelle en el texto. Las que esperan a una pieza que falló conservan lo que decían."""
    now = {j.name: [k for k in ("motor", "spring") if getattr(j, k) is not None] for j in r.joints}
    waiting = {k: v for k, v in (before or {}).items() if k not in now and k in (joints or {})}
    return {k: v for k, v in {**waiting, **now}.items() if v}


def create(ctx: Context, source: str, r: engine.AssemblyResult, shapes: dict[str, Geometry], dress: Any) -> tuple[dict[str, dict[str, Any]], str, dict[str, Any]]:
    """Piezas, juntas y grupo nuevos. Devuelve lo que hay que recordar de cada pieza, el conjunto y sus juntas."""
    doc, sid, gid = ctx.doc, new_id("fa"), new_id("g")
    doc.groups[gid] = Group(id=gid, name=r.name[:120])
    mine: dict[str, dict[str, Any]] = {}
    for p in r.pieces:
        mine |= _add(ctx, source, sid, gid, p, shapes[p.name], np.eye(4), dress)
    ids = members(mine, sid)
    joints = _links(doc, r, ids, {n: np.eye(4) for n in ids}, {})
    return mine, sid, {"group": gid, "joints": joints, "couplings": _ties(doc, r, joints, {}, {}), "said": _said(r), "drives": _drives(r), **unfinished.record(r)}


def _add(ctx: Context, source: str, sid: str, gid: str | None, p: engine.PieceOut, g: Geometry, shift: np.ndarray, dress: Any) -> dict[str, dict[str, Any]]:
    pid, home = new_id("p"), matrix_pose(shift @ p.matrix)
    ctx.doc.geometries[g.id] = g
    ctx.doc.parts[pid] = Part(id=pid, name=p.label[:120], geometry=g.id, parent=gid if gid in ctx.doc.groups else None, home=home, pose=home.model_copy())
    said, _ = dress(ctx, ctx.doc.parts[pid], p.label, p.settings)
    return {pid: {"said": said, "source": source, "geometry": g.id, "original": None, "set": sid, "piece": p.name, "at": matrix_pose(p.matrix).model_dump(mode="json")}}


def edit(ctx: Context, source: str, r: engine.AssemblyResult, shapes: dict[str, Geometry], mine: dict[str, dict[str, Any]], sid: str, kept: dict[str, Any], dress: Any,
         swap: Any) -> tuple[dict[str, dict[str, Any]], dict[str, Any], dict[str, Any]]:
    """Lleva el proyecto al diseño nuevo. Una pieza sigue siendo la misma mientras conserve su nombre en el texto; lo que se le
    haya movido a mano, a ella o al conjunto entero, se respeta. La que ahora falla se queda con su última forma buena. `swap` cambia la forma de una pieza y lleva lo que apuntaba a sus caras."""
    from ..assembly import drop

    doc, ids, warnings, suspects = ctx.doc, members(mine, sid), [], []
    names = {p.name for p in r.pieces}
    waiting = {name: pid for name, pid in ids.items() if name not in names and unfinished.held(name, r.lost)}
    if gone := {pid for name, pid in ids.items() if name not in names and name not in waiting}:
        drop(doc, gone)
        ctx.session.selection.parts = [x for x in ctx.session.selection.parts if x not in gone]
        ctx.session.selection.faces = [x for x in ctx.session.selection.faces if x.part not in gone]
    shifts = {name: pose_matrix(doc.parts[pid].home) @ inverse(pose_matrix(_pose(mine[pid]["at"]))) for name, pid in ids.items() if name in names}
    # Una pieza nueva acompaña a las que ya estaban.
    common = next(iter(shifts.values()), np.eye(4))
    out: dict[str, dict[str, Any]] = {pid: {**mine[pid], "source": source} for pid in waiting.values()}
    moved = False
    by_hand: dict[str, list[str]] = {}
    for p in r.pieces:
        g = shapes[p.name]
        if p.name not in shifts:
            shifts[p.name] = common
            out |= _add(ctx, source, sid, kept.get("group"), p, g, common, dress)
            moved = True
            continue
        pid = ids[p.name]
        was = ctx.geometry.meta(doc.parts[pid].geometry)
        home = matrix_pose(shifts[p.name] @ p.matrix)
        moved |= not np.allclose(pose_matrix(home), pose_matrix(doc.parts[pid].home), atol=1e-6)
        doc.parts[pid].home = home
        if g.id != was.id:
            done = swap(ctx, pid, was, g)
            if done["references_lost"]:
                warnings.append(f"En «{p.label}», alguna medida, nota o estudio apuntaba a una cara que ya no está.")
            suspects += done["suspect_joints"]
        said, by_hand[p.label] = dress(ctx, doc.parts[pid], p.label, p.settings, mine[pid].get("said"))
        out[pid] = {**mine[pid], "said": said, "source": source, "geometry": g.id, "at": matrix_pose(p.matrix).model_dump(mode="json")}
    before = {name: doc.joints[jid].model_dump(exclude={"value"}) for name, jid in kept.get("joints", {}).items() if jid in doc.joints}
    ids = members(out, sid)
    joints = _links(doc, r, ids, shifts, kept.get("joints", {}), kept.get("drives"))
    ours = set(joints.values())
    ties = {k: doc.couplings[v].ratio for k, v in kept.get("couplings", {}).items() if v in doc.couplings}
    couplings = _ties(doc, r, joints, kept.get("couplings", {}), kept.get("said", {}))
    moved |= ties != {k: doc.couplings[v].ratio for k, v in couplings.items()}
    if moved or before != {name: doc.joints[jid].model_dump(exclude={"value"}) for name, jid in joints.items()}:
        for pid in ids.values():
            doc.parts[pid].pose = doc.parts[pid].home.model_copy()
    refresh_values(doc)
    # Las del conjunto ya están donde dice el diseño: solo interesan las que puso otra persona.
    suspects = list({s["joint"]: s for s in suspects if s["joint"] in doc.joints and s["joint"] not in ours}.values())
    if suspects:
        warnings.append("Alguna junta ya no coincide con ningún agujero o eje de la pieza.")
    kept = {k: v for k, v in kept.items() if k != "pending"}
    return out, {**kept, "joints": joints, "couplings": couplings, "said": _said(r), "drives": _drives(r, kept.get("drives"), joints), **unfinished.record(r, list(waiting))}, {"warnings": warnings, "by_hand": by_hand, **({"suspect_joints": suspects} if suspects else {})}


def _pose(at: dict[str, Any]) -> Any:
    from ...core.models import Pose
    return Pose.model_validate(at)


def same_kind(was: bool, now: bool) -> None:
    if was != now:
        raise A3DError("design_kind", "Un diseño de una pieza no pasa a conjunto, ni al revés.", status=422, hint="Crea el nuevo con forge.create y borra el de ahora si sobra.")
