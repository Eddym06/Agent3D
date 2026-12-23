"""Colocar piezas: mover, girar, encajar por caras y volver a la posición de montaje."""

from __future__ import annotations

from typing import Any, Literal

import numpy as np
from pydantic import Field, model_validator
from scipy.spatial.transform import Rotation

from ...core.bus import Context, Params, command
from ...core.errors import A3DError, NotFound
from ...core.models import Document, Face, FaceRef, Joint, Part, Pose, Vec3
from .bounds import world_bounds
from .select import PartsParams

AXIAL = ("cylinder", "cone", "torus")


class Rigid:
    """Movimiento rígido en el mundo: x → r·x + t."""

    def __init__(self, r: Rotation | None = None, t: Any = (0.0, 0.0, 0.0)) -> None:
        self.r = r or Rotation.identity()
        self.t = np.asarray(t, float)

    @classmethod
    def about(cls, r: Rotation, pivot: Any, shift: Any = (0.0, 0.0, 0.0)) -> Rigid:
        pivot = np.asarray(pivot, float)
        return cls(r, pivot - r.apply(pivot) + np.asarray(shift, float))

    @classmethod
    def between(cls, a: Pose, b: Pose) -> Rigid:
        r = Rotation.from_quat(b.quat) * Rotation.from_quat(a.quat).inv()
        return cls(r, np.array(b.position) - r.apply(a.position))

    def point(self, p: Any) -> np.ndarray:
        return self.r.apply(np.asarray(p, float)) + self.t

    def pose(self, p: Pose) -> Pose:
        return Pose(position=_vec(self.point(p.position)), quat=tuple((self.r * Rotation.from_quat(p.quat)).as_quat().tolist()))

    def close_to(self, other: Rigid, mm: float = 1e-5) -> bool:
        return bool((self.r.inv() * other.r).magnitude() < 1e-7 and np.abs(self.t - other.t).max() < mm)


def _vec(v: Any) -> Vec3:
    return tuple(float(x) for x in v)  # type: ignore[return-value]


def _unit(v: Any, name: str) -> np.ndarray:
    a = np.asarray(v, float)
    n = np.linalg.norm(a)
    if n < 1e-9:
        raise A3DError("axis_invalid", f"`{name}` no puede ser cero.", hint="Por ejemplo [0, 0, 1].")
    return a / n


def at_home(part: Part) -> bool:
    return Rigid.between(part.home, part.pose).close_to(Rigid())


def _unlocked(ctx: Context, ids: list[str]) -> None:
    if held := [ctx.doc.parts[i].name for i in ids if ctx.doc.parts[i].locked]:
        raise A3DError("part_locked", f"«{held[0]}» está bloqueada." if len(held) == 1 else f"{len(held)} piezas están bloqueadas.",
                       hint="Desbloquéala con parts.set_locked si de verdad hay que moverla.", details=held)


def _separated(doc: Document, moved: set[str]) -> list[str]:
    """Juntas con un lado movido y el otro no: sus piezas pueden haberse separado."""
    return [j.id for j in doc.joints.values() if (j.child in moved) != (j.parent in moved)]


# --- Mover y girar ----------------------------------------------------------------------------


class MoveParams(PartsParams):
    translate: Vec3 = Field((0.0, 0.0, 0.0), description="Desplazamiento en mm, en los ejes de `space`")
    rotate_axis: Vec3 | None = Field(None, description="Eje de giro, en los ejes de `space`; se normaliza")
    rotate_deg: float = Field(0.0, description="Giro en grados alrededor de `rotate_axis`, regla de la mano derecha")
    pivot: Vec3 | None = Field(None, description="Punto del mundo por el que pasa el eje (mm); por defecto, el centro de la caja de lo movido")
    space: Literal["world", "local"] = Field("world", description="world = ejes X, Y, Z del mundo; local = ejes propios de la primera pieza")
    poses: dict[str, Pose] | None = Field(None, description="Alternativa a todo lo anterior: pose absoluta final de cada pieza, {id: {position, quat}}")

    @model_validator(mode="after")
    def _one_way(self) -> MoveParams:
        if self.poses is not None and (self.parts or self.groups or self.rotate_deg or any(self.translate)):
            raise ValueError("usa `poses`, o bien `parts` con `translate` y `rotate_deg`, pero no ambos")
        if self.rotate_deg and self.rotate_axis is None:
            raise ValueError("indica `rotate_axis` para girar")
        return self


@command("parts.move", "Mover piezas", kind="edit", targets=lambda p: list(p.poses) if p.poses else p.parts, examples=[
    {"parts": ["p_1a2b3c4d"], "translate": [0, 0, 12.5]},
    {"parts": ["p_1a2b3c4d", "p_5e6f7a8b"], "rotate_axis": [0, 0, 1], "rotate_deg": 90, "pivot": [0, 0, 0]},
    {"poses": {"p_1a2b3c4d": {"position": [10, 0, 0], "quat": [0, 0, 0, 1]}}}])
def move(ctx: Context, p: MoveParams) -> dict[str, Any]:
    """Mueve y gira piezas como un bloque rígido: primero gira alrededor de `pivot` y después desplaza. Todo es un solo paso de deshacer.

    No comprueba choques (usa parts.check_collisions) ni respeta juntas: para mover un mecanismo usa joints.set_value.
    `separated_joints` lista las juntas cuyas dos piezas ya no se movieron juntas. La posición de montaje no cambia:
    parts.reset_pose vuelve a ella y parts.set_home la sustituye por la actual.
    Para apoyar una cara en otra o meter un eje en un agujero usa parts.snap, que calcula la posición exacta.
    """
    doc = ctx.doc
    if p.poses is not None:
        if not p.poses:
            raise A3DError("nothing_given", "No has indicado ninguna pieza.", hint="Pasa al menos una pose en `poses`.")
        for pid in p.poses:
            ctx.part(pid)
        ids = list(p.poses)
        _unlocked(ctx, ids)
        for pid, pose in p.poses.items():
            doc.parts[pid].pose = pose
    else:
        ids = p.resolve(ctx)
        _unlocked(ctx, ids)
        frame = Rotation.from_quat(doc.parts[ids[0]].pose.quat) if p.space == "local" else Rotation.identity()
        shift = frame.apply(p.translate)
        turn = Rotation.identity()
        pivot = np.zeros(3)
        if p.rotate_axis is not None and p.rotate_deg:
            turn = Rotation.from_rotvec(frame.apply(_unit(p.rotate_axis, "rotate_axis")) * np.radians(p.rotate_deg))
            if p.pivot is None:
                low, high = world_bounds(ctx.geometry, [doc.parts[i] for i in ids])
                pivot = (np.array(low) + high) / 2
            else:
                pivot = np.array(p.pivot)
        rigid = Rigid.about(turn, pivot, shift)
        for pid in ids:
            doc.parts[pid].pose = rigid.pose(doc.parts[pid].pose)
    ctx.label = "Mover pieza" if len(ids) == 1 else "Mover piezas"
    low, high = world_bounds(ctx.geometry, [doc.parts[i] for i in ids])
    return {"moved": len(ids), "poses": {i: doc.parts[i].pose for i in ids[:50]}, "bounds": {"min": low, "max": high},
            "separated_joints": _separated(doc, set(ids))}


class LockParams(PartsParams):
    locked: bool = True


@command("parts.set_locked", "Bloquear piezas", kind="edit", targets=lambda p: p.parts, examples=[{"parts": ["p_1a2b3c4d"], "locked": True}])
def set_locked(ctx: Context, p: LockParams) -> dict[str, Any]:
    """Bloquea piezas para que parts.move y parts.snap no puedan moverlas por accidente, o las desbloquea."""
    ids = p.resolve(ctx)
    ctx.label = "Bloquear piezas" if p.locked else "Desbloquear piezas"
    for pid in ids:
        ctx.doc.parts[pid].locked = p.locked
    return {"changed": len(ids)}


# --- Encajar ----------------------------------------------------------------------------------


class SnapParams(Params):
    moving: FaceRef = Field(description="Cara de la pieza que se mueve")
    target: FaceRef = Field(description="Cara de otra pieza, que se queda quieta")
    along: list[str] = Field([], description="Otras piezas que se mueven con ella, por ejemplo lo que ya lleva montado")
    flip: bool = Field(False, description="Da la vuelta: caras planas mirando al mismo lado, o eje en sentido contrario")
    center: bool = Field(False, description="Además hace coincidir los centros de las dos caras")
    offset: float = Field(0.0, description="Separación en mm: hacia fuera de la cara de destino, o a lo largo del eje de destino")
    angle: float = Field(0.0, description="Giro extra en grados alrededor de la normal o del eje de destino")


def _face(ctx: Context, ref: FaceRef) -> tuple[Part, Face]:
    part = ctx.part(ref.part)
    faces = ctx.doc.geometries[part.geometry].faces
    face = next((f for f in faces if f.id == ref.face), None)
    if face is None:
        raise NotFound("face", ref.face, [f.id for f in faces])
    return part, face


def _frame(part: Part, face: Face) -> tuple[str, np.ndarray, np.ndarray]:
    """Tipo de encaje, punto y dirección de una cara en el mundo."""
    r, t = Rotation.from_quat(part.pose.quat), np.array(part.pose.position)
    if face.kind == "plane" and face.normal:
        return "plane", r.apply(face.center) + t, _unit(r.apply(face.normal), "normal")
    if face.kind in AXIAL and face.axis and face.axis_origin:
        axis, origin = _unit(r.apply(face.axis), "eje"), r.apply(face.axis_origin) + t
        return "axis", origin + axis * axis.dot(r.apply(face.center) + t - origin), axis
    raise A3DError("snap_unsupported", f"La cara de «{part.name}» no es plana ni tiene eje.",
                   hint="Elige caras de tipo plane, cylinder, cone o torus: están en project.get_state con faces=true.", details={"kind": face.kind})


def _align(a: np.ndarray, b: np.ndarray) -> Rotation:
    """Giro más corto que lleva la dirección a hasta b."""
    cross, dot = np.cross(a, b), float(np.clip(a.dot(b), -1, 1))
    n = np.linalg.norm(cross)
    if n < 1e-9:
        if dot > 0:
            return Rotation.identity()
        side = np.cross(a, [0, 0, 1] if abs(a[2]) < 0.9 else [1, 0, 0])
        return Rotation.from_rotvec(side / np.linalg.norm(side) * np.pi)
    return Rotation.from_rotvec(cross / n * np.arctan2(n, dot))


def solve_snap(ctx: Context, p: SnapParams) -> dict[str, Any]:
    a, fa = _face(ctx, p.moving)
    b, fb = _face(ctx, p.target)
    ids = list(dict.fromkeys([a.id, *p.along]))
    for pid in p.along:
        ctx.part(pid)
    if b.id in ids:
        raise A3DError("snap_same_part", "La cara de destino pertenece a una pieza que se mueve.", hint="Elige una cara de otra pieza.")
    _unlocked(ctx, ids)
    kind, from_, da = _frame(a, fa)
    other, to, db = _frame(b, fb)
    if kind != other:
        raise A3DError("snap_mismatch", "Una cara plana no encaja con una cilíndrica.",
                       hint="Combina plana con plana, o cilindro con cilindro. Para un tornillo: primero los cilindros y después la cara de apoyo.",
                       details={"moving": fa.kind, "target": fb.kind})
    if kind == "plane":
        goal = db if p.flip else -db
    else:
        near = db if da.dot(db) >= 0 else -db  # Por defecto, el sentido que menos gira la pieza.
        goal = -near if p.flip else near
    turn = Rotation.from_rotvec(db * np.radians(p.angle)) * _align(da, goal)
    gap = to - from_
    along = db * gap.dot(db)
    shift = gap if p.center else (along if kind == "plane" else gap - along)
    rigid = Rigid.about(turn, from_, shift + db * p.offset)
    out: dict[str, Any] = {
        "kind": kind, "poses": {pid: rigid.pose(ctx.doc.parts[pid].pose) for pid in ids},
        "rotated_deg": round(float(np.degrees(turn.magnitude())), 4), "shifted_mm": round(float(np.linalg.norm(rigid.point(from_) - from_)), 4),
    }
    if fa.radius and fb.radius:
        out["diameters"] = {"moving": 2 * fa.radius, "target": 2 * fb.radius, "difference": round(2 * (fb.radius - fa.radius), 4)}
    return out


_SNAPS = [{"moving": {"part": "p_1a2b3c4d", "face": "f_11aa22bb"}, "target": {"part": "p_5e6f7a8b", "face": "f_33cc44dd"}},
          {"moving": {"part": "p_1a2b3c4d", "face": "f_11aa22bb"}, "target": {"part": "p_5e6f7a8b", "face": "f_33cc44dd"}, "center": True, "offset": 0.2}]


@command("parts.snap", "Encajar piezas", kind="edit", targets=lambda p: [p.moving.part, p.target.part], examples=_SNAPS)
def snap(ctx: Context, p: SnapParams) -> dict[str, Any]:
    """Encaja una pieza en otra a partir de una cara de cada una. Mueve solo la primera (y `along`), lo mínimo necesario.

    Plana con plana: quedan en el mismo plano y enfrentadas; la pieza no se desliza de lado salvo con center=true.
    Cilindro con cilindro (también conos y toros): los ejes coinciden; la pieza no avanza por el eje salvo con center=true u `offset`.
    Los encajes se suman: para un tornillo, primero vástago con agujero y después la cara de apoyo, que conserva el eje.
    Los ids de cara salen de project.get_state con parts=[...] y faces=true; ahí están tipo, centro, normal, eje y radio.
    `diameters.difference` positivo es holgura (mm) si el destino es un agujero. Comprueba el resultado con parts.check_collisions.
    """
    out = solve_snap(ctx, p)
    for pid, pose in out["poses"].items():
        ctx.doc.parts[pid].pose = pose
    return {**out, "separated_joints": _separated(ctx.doc, set(out["poses"]))}


@command("parts.snap_preview", "Previsualizar encaje", targets=lambda p: [p.moving.part, p.target.part], examples=_SNAPS[:1])
def snap_preview(ctx: Context, p: SnapParams) -> dict[str, Any]:
    """Calcula dónde quedaría la pieza con parts.snap, sin mover nada. Mismos parámetros y resultado."""
    return solve_snap(ctx, p)


# --- Posición de montaje ----------------------------------------------------------------------


@command("parts.reset_pose", "Volver al montaje", kind="edit", targets=lambda p: p.parts, examples=[{}, {"parts": ["p_1a2b3c4d"]}])
def reset_pose(ctx: Context, p: PartsParams) -> dict[str, Any]:
    """Devuelve piezas a su posición de montaje; sin argumentos, todo el ensamble. El visor lo anima.

    Es la posición con la que se importaron, salvo que parts.set_home la cambiara. No afecta a la vista explosionada:
    para armar o desarmar en pantalla usa view.set con explode = 0 o 1.
    """
    doc = ctx.doc
    ids = p.resolve(ctx) if p.parts or p.groups else list(doc.parts)
    moved = [i for i in ids if doc.parts[i].pose != doc.parts[i].home]
    if p.parts or p.groups:
        _unlocked(ctx, moved)
    for pid in moved:
        doc.parts[pid].pose = doc.parts[pid].home.model_copy()
    for j in doc.joints.values():
        if j.value and at_home(doc.parts[j.child]) and (j.parent is None or at_home(doc.parts[j.parent])):
            j.value = 0.0
    return {"moved": len(moved), "parts": moved[:50]}


@command("parts.set_home", "Fijar como montaje", kind="edit", targets=lambda p: p.parts, examples=[{"parts": ["p_1a2b3c4d"]}, {}])
def set_home(ctx: Context, p: PartsParams) -> dict[str, Any]:
    """Toma la posición actual como posición de montaje; sin argumentos, la de todas las piezas.

    De ella parten la explosión, los pasos y las juntas. Las juntas entre piezas que se movieron juntas las acompañan;
    si una junta uniría dos piezas ya separadas se rechaza y no cambia nada.
    """
    doc = ctx.doc
    ids = p.resolve(ctx) if p.parts or p.groups else list(doc.parts)
    moves = {i: Rigid.between(doc.parts[i].home, doc.parts[i].pose) for i in ids}
    moves = {i: m for i, m in moves.items() if not m.close_to(Rigid())}
    still = Rigid()
    broken: list[Joint] = []
    for j in doc.joints.values():
        a, b = moves.get(j.parent or "", still), moves.get(j.child, still)
        if not a.close_to(b, 1e-3):
            broken.append(j)
        elif j.child in moves:
            j.origin = _vec(b.point(j.origin))
            j.axis = _vec(b.r.apply(j.axis))
            if j.axis2:
                j.axis2 = _vec(b.r.apply(j.axis2))
    if broken:
        raise A3DError("joint_would_break", f"La junta «{broken[0].name}» une piezas que ya no están en su sitio.",
                       hint="Vuelve al montaje con parts.reset_pose, incluye las dos piezas o borra la junta con joints.delete.",
                       details=[j.id for j in broken])
    for pid in moves:
        doc.parts[pid].home = doc.parts[pid].pose.model_copy()
    return {"changed": len(moves)}
