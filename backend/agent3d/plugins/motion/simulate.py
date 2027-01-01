"""Ejecuta la simulación, vigila que sea estable y resume lo que pasó.

Resultado binario A3DS (little endian), en /api/x/motion/runs/{id}:
    4 bytes  «A3DS»
    u32      versión (1 o 2)
    u32      longitud de la cabecera JSON, rellena con espacios a múltiplo de 4
    JSON     {id, times: n, parts: [id...], channels: [{joint, key, unit}...], summary: {...}, motion: {...}}
    f32[]    tiempos, s (n)
    f32[]    poses x y z qx qy qz qw en mm, por fotograma y pieza (n * piezas * 7)
    f32[]    canales por fotograma (n * canales)

La versión 2 añade, tras los canales, lo que necesita la resistencia:
    f32[]    par y fuerza de cada junta en su origen, mundo: 9 valores [px,py,pz mm, fx,fy,fz N, tx,ty,tz N*mm]
             por fotograma y junta (n * juntas * 9), en el orden de motion.joints
    f32[]    cinemática de cada cuerpo MuJoCo: 12 valores [com xyz mm mundo, a_com xyz m/s², alfa xyz rad/s², omega xyz rad/s]
             por fotograma y cuerpo (n * cuerpos * 12); el cuerpo 0 (suelo) va a cero
    El esfuerzo de cada acople, sobre su junta `first`, va en la cabecera: motion.couplings {id: [N*m o N por fotograma]}
    u32[]    offset de los contactos de cada fotograma (n + 1)
    f32[]    contactos agregados por pareja de piezas y fotograma: 11 valores
             [pieza_a, pieza_b, punto xyz mm mundo, fuerza xyz N sobre b, momento xyz N*mm respecto al punto]
             pieza_a = -1 es el suelo. El orden de las piezas es el de `parts`.
"""

from __future__ import annotations

import hashlib
import json
import math
import struct
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from typing import Any

import mujoco
import numpy as np

from ...core.errors import A3DError
from ...core.geometry import GeometryStore
from ...core.models import Document
from . import teeth
from .clutch import Control, Shift, clutches
from .kinematics import DOFS, UNIT
from .mjc import MM, Built, real_gap
from .shapes import overlap, rot, solid, touching

DEG = 180 / math.pi
PHANTOM = 0.5  # mm entre piezas reales a partir de los que un choque se considera falso
CROWD, HANDS = 200, 4  # contactos a partir de los que compensa repartir el cálculo, y entre cuántos
SAME = 0.005  # mm: moverse menos que esto respecto a la otra pieza no cambia si se atraviesan
CHANNEL_UNITS = {"force": "N", "torque": "N*m", "motor_force": "N", "motor_torque": "N*m", "energy": "J"}


@dataclass
class Load:
    part: int
    force: np.ndarray
    torque: np.ndarray
    start: float
    end: float
    at: np.ndarray  # En los ejes de la pieza, mm


@dataclass
class Stop:
    joint: str | None
    channel: str
    above: float | None
    below: float | None


@dataclass
class Plan:
    duration: float
    fps: int
    signals: dict[str, tuple[np.ndarray, np.ndarray]]  # junta -> tiempos, valores en unidades internas
    loads: list[Load] = field(default_factory=list)
    stops: list[Stop] = field(default_factory=list)
    velocities: dict[str, float] = field(default_factory=dict)  # unidades internas
    clutches: dict[str, tuple[np.ndarray, np.ndarray]] = field(default_factory=dict)  # embrague -> tiempos, cuánto se aprieta de 0 a 1
    shift: Shift | None = None


@dataclass
class Record:
    times: np.ndarray
    poses: np.ndarray
    channels: list[dict[str, str]]
    series: np.ndarray
    peaks: np.ndarray  # máximo absoluto de cada canal, mirando todos los pasos
    peak_times: np.ndarray
    contacts: list[dict[str, Any]]
    stable: bool
    reason: str | None
    stopped_by: str | None
    gap: float  # mm, apertura máxima de los lazos
    gained: float  # J ganados sin motores ni cargas
    touches: list[tuple[tuple[int, int], Any, Any]] = field(default_factory=list)  # poses en el pico de cada choque
    wrenches: np.ndarray | None = None  # (n, juntas, 9) par y fuerza vectoriales en el origen de cada junta
    kinematics: np.ndarray | None = None  # (n, cuerpos, 12) com, aceleración, alfa y omega de cada cuerpo
    contact_frames: list[Any] | None = None  # por fotograma, matriz (parejas, 11) en mm y N
    applied: list[dict[str, Any]] = field(default_factory=list)  # cargas externas de motion.simulate, en ejes de la pieza
    efforts: dict[str, list[float]] = field(default_factory=dict)  # por acople, su esfuerzo sobre la junta `first`: N·m o N por fotograma
    clutches: dict[str, dict[str, list[float]]] = field(default_factory=dict)  # por embrague y fotograma: apriete, par (N·m) y resbalón (grados/s)
    plates: dict[str, Any] = field(default_factory=dict)  # resumen de embragues y marchas



def _quat_mul(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """Producto de cuaterniones xyzw por filas."""
    ax, ay, az, aw = a.T
    bx, by, bz, bw = b.T
    return np.stack([aw * bx + ax * bw + ay * bz - az * by, aw * by - ax * bz + ay * bw + az * bx,
                     aw * bz + ax * by - ay * bx + az * bw, aw * bw - ax * bx - ay * by - az * bz], axis=1)


def _poses(b: Built) -> np.ndarray:
    r = b.data.xmat[b.part_body].reshape(-1, 3, 3)
    p = b.data.xpos[b.part_body] / MM + np.einsum("nij,nj->ni", r, b.part_offset)
    q = b.data.xquat[b.part_body][:, [1, 2, 3, 0]]
    return np.hstack([p, _quat_mul(q, b.part_quat)])


def channels_of(b: Built) -> list[dict[str, str]]:
    out = []
    for jm in b.joints:
        kinds = "r" if jm.ball else DOFS[jm.joint.type]
        for i, k in enumerate(kinds):
            tail = "" if i == 0 else str(i + 1)
            out.append({"joint": jm.joint.id, "key": f"value{tail}", "unit": UNIT[k]})
            out.append({"joint": jm.joint.id, "key": f"velocity{tail}", "unit": f"{UNIT[k]}/s"})
        out.append({"joint": jm.joint.id, "key": "force", "unit": "N"})
        out.append({"joint": jm.joint.id, "key": "torque", "unit": "N*m"})
        if jm.actuator >= 0:
            out.append({"joint": jm.joint.id, "key": "motor", "unit": "N*m" if kinds[0] == "r" else "N"})
    out.append({"joint": "", "key": "energy", "unit": "J"})
    return out


class _Reader:
    """Dónde está cada canal en los datos de MuJoCo, para leerlos todos de una vez. En un mecanismo de cien juntas, ir una a una costaba más que el paso de física."""

    def __init__(self, b: Built) -> None:
        self.balls: list[tuple[int, int, int]] = []
        slot, place, speed, scale = [], [], [], []
        body, anchor, load, act, motor = [], [], [], [], []
        n = 0
        for jm in b.joints:
            if jm.ball:
                self.balls.append((n, jm.qpos[0], jm.dof[0]))
                n += 2
            else:
                for qa, da, k in zip(jm.qpos, jm.dof, DOFS[jm.joint.type], strict=True):
                    slot.append(n)
                    place.append(qa)
                    speed.append(da)
                    scale.append(DEG if k == "r" else 1 / MM)
                    n += 2
            body.append(jm.body)
            anchor.append(jm.anchor)
            load.append(n)
            n += 2
            if jm.actuator >= 0:
                motor.append(n)
                act.append(jm.actuator)
                n += 1
        ints = lambda x: np.array(x, int)  # noqa: E731
        self.slot, self.place, self.speed, self.scale = ints(slot), ints(place), ints(speed), np.array(scale, float)
        self.body, self.anchor, self.load, self.act, self.motor = ints(body), np.array(anchor, float).reshape(-1, 3), ints(load), ints(act), ints(motor)
        self.root = b.model.body_rootid[self.body]
        self.size = n + 1


def _reader(b: Built) -> _Reader:
    if (kept := b.__dict__.get("_reader")) is None:
        kept = b.__dict__["_reader"] = _Reader(b)
    return kept


def _joint_loads(b: Built, r: _Reader) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Punto, fuerza y par que la base ejerce sobre el hijo en el origen de cada junta."""
    d = b.data
    c = d.cfrc_int[r.body]
    force = c[:, 3:]
    point = d.xpos[r.body] + np.einsum("nij,nj->ni", d.xmat[r.body].reshape(-1, 3, 3), r.anchor)
    return point, force, c[:, :3] + _cross(d.subtree_com[r.root] - point, force)


def _sample(b: Built, qpos: np.ndarray, qvel: np.ndarray, out: np.ndarray) -> None:
    """Lee todos los canales. Fuerza y par son los que la base ejerce sobre el hijo, en el origen de la junta."""
    d, r = b.data, _reader(b)
    if len(r.body):
        out[r.slot], out[r.slot + 1] = qpos[r.place] * r.scale, qvel[r.speed] * r.scale
        for n, a, v in r.balls:
            out[n] = 2 * math.atan2(math.hypot(*qpos[a + 1: a + 4]), abs(qpos[a])) * DEG
            out[n + 1] = math.hypot(*qvel[v: v + 3]) * DEG
        _, force, torque = _joint_loads(b, r)
        out[r.load], out[r.load + 1] = np.sqrt(np.einsum("ij,ij->i", force, force)), np.sqrt(np.einsum("ij,ij->i", torque, torque))
        if len(r.act):
            out[r.motor] = d.actuator_force[r.act]
    out[r.size - 1] = d.energy[0] + d.energy[1]


def _contact_frame(b: Built) -> list[list[float]]:
    """Fuerza y momento de los contactos en un fotograma, agregados por pareja de piezas y su punto de aplicación."""
    d = b.data
    adr = np.array(d.contact.efc_address[: d.ncon])
    on = np.flatnonzero(adr >= 0)
    if not len(on):
        return []
    # Con el cono elíptico, las tres primeras filas de cada contacto son ya su fuerza: normal y dos tangentes.
    local = d.efc_force[adr[on][:, None] + np.arange(3)]
    parts = b.geom_part[np.array(d.contact.geom[: d.ncon])[on]]
    real = (np.sqrt(np.einsum("ij,ij->i", local, local)) > 1e-12) & (parts.max(axis=1) >= 0)
    on, local, parts = on[real], local[real], parts[real]
    if not len(on):
        return []
    frame = np.array(d.contact.frame[: d.ncon])[on].reshape(-1, 3, 3)
    force = np.einsum("ni,nij->nj", local, frame)  # las filas de frame son los ejes del contacto; +normal empuja a geom2
    force[parts[:, 0] > parts[:, 1]] *= -1  # se guarda lo que recibe la de número mayor; el suelo, -1, va siempre delante
    point = np.array(d.contact.pos[: d.ncon])[on] / MM  # mm
    pair, many = np.sort(parts, axis=1), len(b.parts) + 2
    codes, which = np.unique((pair[:, 0] + 1) * many + pair[:, 1] + 1, return_inverse=True)
    n = len(codes)
    add = lambda v: np.column_stack([np.bincount(which, v[:, k], n) for k in range(3)])  # noqa: E731
    size = np.sqrt(np.einsum("ij,ij->i", force, force))
    total = np.bincount(which, size, n)
    middle = add(point * size[:, None]) / total[:, None]
    moment = add(_cross(point - middle[which], force))
    return np.column_stack([codes // many - 1, codes % many - 1, middle, add(force), moment]).tolist()


def _cross(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    (ax, ay, az), (bx, by, bz) = a.T, b.T
    return np.stack([ay * bz - az * by, az * bx - ax * bz, ax * by - ay * bx], axis=1)


def _frame_extra(b: Built, qvel: np.ndarray) -> tuple[np.ndarray, np.ndarray, list[list[float]]]:
    """Lo que hace falta para reconstruir las cargas de una pieza en este instante.

    El estado de MuJoCo tras `mj_step` corresponde al instante t anterior a integrar: qacc, cvel y xpos son de t;
    `qvel` es el que se copió antes de avanzar, para que la aceleración y el momento de inercia sean del mismo instante.
    """
    m, d = b.model, b.data
    wrenches, r = np.zeros((len(b.joints), 9)), _reader(b)
    if len(r.body):
        point, force, torque = _joint_loads(b, r)
        side = np.array([-1.0 if jm.flip else 1.0 for jm in b.joints])[:, None]  # al revés, el cuerpo es la base: se guarda siempre lo que recibe la hija
        wrenches[:, :3], wrenches[:, 3:6], wrenches[:, 6:9] = point / MM, side * force, side * torque * 1000.0  # N*mm
    kinematics = np.zeros((m.nbody, 12))
    jp, jr, dp, dr = (np.zeros((3, m.nv)) for _ in range(4))
    for body in range(1, m.nbody):
        point = d.xipos[body].copy()
        mujoco.mj_jacBodyCom(m, d, jp, jr, body)
        mujoco.mj_jacDot(m, d, dp, dr, point, body)
        kinematics[body, :3] = point / MM
        kinematics[body, 3:6] = jp @ d.qacc + dp @ qvel
        kinematics[body, 6:9] = jr @ d.qacc + dr @ qvel
        kinematics[body, 9:12] = jr @ qvel
    return wrenches, kinematics, _contact_frame(b)


class _Ties:
    """El esfuerzo de cada acople sobre su junta `first`, N·m o N.

    Con acoples, `_tune_motors` aplica cada motor en la junta más pesada del tren. El movimiento es el mismo, pero lo que se hacen los dientes no:
    aquí el motor vuelve a su junta y el esfuerzo de los acoples se corrige con la diferencia."""

    def __init__(self, b: Built, doc: Document | None) -> None:
        self.b, self.ids, self.rows = b, [], []
        dof = {jm.joint.id: jm.dof[0] for jm in b.joints}
        columns = []
        for tie in doc.couplings.values() if doc else ():
            if tie.first not in dof or tie.second not in dof:
                continue
            m, name = b.model, f"couple/{tie.id}"
            if (i := mujoco.mj_name2id(m, mujoco.mjtObj.mjOBJ_EQUALITY, name)) >= 0:
                ahead, factor = m.joint(int(m.eq_obj1id[i])).name.rsplit("/", 1)[0], float(m.eq_data[i, 1])  # la de delante = factor · la otra
            elif (i := mujoco.mj_name2id(m, mujoco.mjtObj.mjOBJ_TENDON, name)) >= 0:
                front, back = (int(m.tendon_adr[i]) + k for k in (0, 1))
                ahead, factor = m.joint(int(m.wrap_objid[front])).name.rsplit("/", 1)[0], -float(m.wrap_prm[back])
            else:
                continue
            self.ids.append(tie.id)
            self.rows.append(1.0 if ahead == tie.first else -factor)
            column = np.zeros(m.nv)
            if not (tie.backlash or tie.loss):  # En esos, el motor se queda en su junta y no hay nada que corregir
                column[dof[tie.first]], column[dof[tie.second]] = 1.0, -(factor if ahead == tie.first else 1 / factor)
            columns.append(column)
        self.back = np.linalg.pinv(np.array(columns).T) if columns else None

    def read(self) -> dict[str, float]:
        if self.back is None:
            return {}
        d = self.b.data
        out = [self.b.tie_force(tid) * scale for tid, scale in zip(self.ids, self.rows, strict=True)]
        moved = d.qfrc_actuator.copy()
        for jm in self.b.joints:
            if jm.actuator >= 0:
                moved[jm.dof[0]] -= d.actuator_force[jm.actuator]
        return dict(zip(self.ids, (np.array(out) + self.back @ moved).tolist(), strict=True))


def simulate(b: Built, plan: Plan, tick: Callable[[float, float], None], doc: Document | None = None) -> Record:
    m, d = b.model, b.data
    dt = float(m.opt.timestep)
    steps = max(1, round(plan.duration / dt))
    frames = max(2, round(plan.duration * plan.fps) + 1)
    marks = np.round(np.linspace(0, steps, frames)).astype(int)
    channels = channels_of(b)
    column = {(c["joint"], c["key"]): i for i, c in enumerate(channels)}
    now = np.zeros(len(channels))
    peak, peak_time = np.zeros(len(channels)), np.zeros(len(channels))
    times, poses, series = [], [], []
    wrenches, kinematics, contact_frames = [], [], []
    ties = _Ties(b, doc)
    efforts: dict[str, list[float]] = {k: [] for k in ties.ids}
    pairs: dict[tuple[int, int], dict[str, float]] = {}
    signals = [(jm.actuator, *plan.signals[jm.joint.id]) for jm in b.joints if jm.joint.id in plan.signals]
    for jm in b.joints:
        if jm.joint.id in plan.velocities:
            d.qvel[jm.dof[0]] = plan.velocities[jm.joint.id]
    passive = not signals and not plan.loads
    control = Control(b, plan.clutches, plan.shift) if b.clutches else None
    stable, reason, stopped, gap, gained, first_energy = True, None, None, 0.0, 0.0, None
    kinetic = 0.0
    mark = 0
    if d.ncon > CROWD:
        b.share(HANDS)
    if b.steady is not None:
        for act, ts, vs in signals:
            d.ctrl[act] = np.interp(0.0, ts, vs)
        _push(b, plan, 0.0)
        b.steady.start(m, d)
    size = max(float(m.stat.extent), 0.01)
    # Cálculo limpio en el instante t para guardar fuerzas y aceleraciones: tras mj_step, qvel ya es el del paso siguiente
    # y rnePostConstraint daría un par algo desfasado. Se rehace el forward en el mismo MjData y se devuelve la integración a su sitio.
    effort_now: dict[str, float] = {}

    def snapshot(qpos_now: np.ndarray, qvel_now: np.ndarray) -> tuple[np.ndarray, np.ndarray, list[list[float]], np.ndarray]:
        post_qpos, post_qvel = d.qpos.copy(), d.qvel.copy()
        warm = d.qacc_warmstart.copy()
        d.qpos[:], d.qvel[:] = qpos_now, qvel_now
        mujoco.mj_forward(m, d)
        mujoco.mj_rnePostConstraint(m, d)
        w, kin, contacts = _frame_extra(b, qvel_now)
        pose_now = _poses(b)
        effort_now.update(ties.read())
        d.qpos[:], d.qvel[:] = post_qpos, post_qvel
        d.qacc_warmstart[:] = warm
        return w, kin, contacts, pose_now

    for step in range(steps + 1):
        t = step * dt
        for act, ts, vs in signals:
            d.ctrl[act] = np.interp(t, ts, vs)
        _push(b, plan, t)
        if control:
            control.before(t)
        qpos, qvel = d.qpos.copy(), d.qvel.copy()
        if step < steps:
            b.step()
            m, d = b.model, b.data
        else:
            mujoco.mj_forward(m, d)
        # Tras mj_step, posiciones de cuerpos, contactos y fuerzas corresponden al instante t, antes de integrar.
        if not np.isfinite(d.qacc).all() or not np.isfinite(d.qpos).all():
            stable, reason = False, "aparecieron valores no numéricos"
        elif any(d.warning[i].number for i in (mujoco.mjtWarning.mjWARN_BADQPOS, mujoco.mjtWarning.mjWARN_BADQVEL,
                                               mujoco.mjtWarning.mjWARN_BADQACC)):
            stable, reason = False, "las velocidades se dispararon"
        elif np.abs(d.cvel[1:, 3:]).max(initial=0) > 1e3 or np.abs(d.xpos).max() > 1e3 + 100 * size:
            stable, reason = False, "alguna pieza salió despedida"
        if not stable:
            break
        if control:
            control.after(t, dt, qvel)
        mujoco.mj_rnePostConstraint(m, d)
        _sample(b, qpos, qvel, now)
        better = np.abs(now) > np.abs(peak)
        peak[better], peak_time[better] = now[better], t
        e = float(now[-1])
        first_energy = e if first_energy is None else first_energy
        kinetic = max(kinetic, float(d.energy[1]))
        gained = max(gained, e - first_energy)
        for x, y in b.welds:
            gap = max(gap, float(np.linalg.norm(d.xpos[x] - d.xpos[y])) / MM)
        if d.ncon:
            _contacts(b, pairs, t)
        if mark < frames and step >= marks[mark]:
            nw, kin, cts, pose_now = snapshot(qpos, qvel)
            while mark < frames and step >= marks[mark]:
                mark += 1
                if control:
                    control.keep()
                times.append(t)
                poses.append(pose_now)
                series.append(now.copy())
                wrenches.append(nw)
                kinematics.append(kin)
                contact_frames.append(cts)
                for k, v in effort_now.items():
                    efforts[k].append(v)
            tick(step / steps, t)
        for s in plan.stops:
            v = now[column[s.joint or "", s.channel]]
            if (s.above is not None and v > s.above) or (s.below is not None and v < s.below):
                name = next((j.joint.name for j in b.joints if j.joint.id == s.joint), "")
                word = f"superó {s.above:g}" if s.above is not None and v > s.above else f"bajó de {s.below:g}"
                stopped = f"«{name}» ({s.channel}) {word} en t = {t:.3f} s"
        if stopped:
            if times[-1] != t:
                if control:
                    control.keep()
                nw, kin, cts, pose_now = snapshot(qpos, qvel)
                times.append(t)
                poses.append(pose_now)
                series.append(now.copy())
                wrenches.append(nw)
                kinematics.append(kin)
                contact_frames.append(cts)
                for k, v in effort_now.items():
                    efforts[k].append(v)
            break
    if len(times) < 2:
        raise A3DError("simulation_diverged", f"La simulación falló nada más empezar: {reason or 'sin datos'}.",
                       hint="Revisa piezas solapadas, límites y ganancias de motores, o prueba en modo borrador.")
    return Record(np.array(times), np.array(poses), channels, np.array(series), peak, peak_time, _contact_list(b, pairs, dt),
                  stable, reason, stopped, gap, gained if passive and gained > 0.02 * kinetic + 1e-9 else 0.0,
                  [(k, *c["pose"]) for k, c in pairs.items() if "pose" in c],
                  np.array(wrenches) if wrenches else np.zeros((0, len(b.joints), 9)),
                  np.array(kinematics) if kinematics else np.zeros((0, b.model.nbody, 12)),
                  contact_frames,
                  [{"part": int(x.part), "force": x.force.tolist(), "torque": x.torque.tolist(),
                    "at": x.at.tolist(), "start": float(x.start), "end": float(x.end)} for x in plan.loads], efforts,
                  control.series if control else {}, control.report() if control else {})


def _push(b: Built, plan: Plan, t: float) -> None:
    """Las cargas externas de este instante."""
    if not plan.loads:
        return
    d = b.data
    d.xfrc_applied[:] = 0
    for load in plan.loads:
        if load.start <= t <= load.end:
            body = b.part_body[load.part]
            r = d.xmat[body].reshape(3, 3)
            point = d.xpos[body] + r @ ((b.part_offset[load.part] + rot(b.part_quat[load.part]) @ load.at) * MM)
            d.xfrc_applied[body, :3] += load.force
            d.xfrc_applied[body, 3:] += load.torque + np.cross(point - d.xipos[body], load.force)


def _contacts(b: Built, pairs: dict[tuple[int, int], dict[str, float]], t: float) -> None:
    d = b.data
    n = d.ncon
    adr = np.array(d.contact.efc_address[:n])
    on = adr >= 0
    if not on.any():
        return
    force = d.efc_force[adr[on]]
    pushes = force > 0
    if not pushes.any():
        return
    part = np.sort(b.geom_part[np.array(d.contact.geom[:n])[on][pushes]], axis=1)
    many = len(b.parts) + 2
    codes, first, which = np.unique((part[:, 0] + 1) * many + part[:, 1] + 1, return_index=True, return_inverse=True)
    sums = np.bincount(which.ravel(), force[pushes])
    totals = {(int(codes[i]) // many - 1, int(codes[i]) % many - 1): float(sums[i]) for i in np.argsort(first)}
    for key, f in totals.items():
        if (c := pairs.get(key)) is None:
            c = pairs[key] = {"peak": 0.0, "at": t, "first": t, "last": t, "steps": 0, "sum": 0.0}
        if f > c["peak"]:
            c["peak"], c["at"] = f, t
            if key[0] >= 0:
                c["pose"] = [_pose(b, i) for i in key]
        c["last"], c["steps"], c["sum"] = t, c["steps"] + 1, c["sum"] + f


def _pose(b: Built, i: int) -> tuple[np.ndarray, np.ndarray]:
    """Giro y posición (mm) de una pieza ahora."""
    r = b.data.xmat[b.part_body[i]].reshape(3, 3)
    return r @ rot(b.part_quat[i]), b.data.xpos[b.part_body[i]] / MM + r @ b.part_offset[i]


def phantoms(doc: Document, store: GeometryStore, b: Built, rec: Record, least: float = PHANTOM) -> list[tuple[str, str, float]]:
    """Choques que solo existen entre las formas simplificadas: en su peor momento, las piezas reales no se tocan."""
    out = []
    for (x, y), pa, pb in rec.touches:
        a, c = b.parts[x], b.parts[y]
        gap = real_gap(store, (doc.parts[a].geometry, *pa), (doc.parts[c].geometry, *pb))
        if gap > least:
            out.append((a, c, gap))
    return out


def crossings(doc: Document, store: GeometryStore, rec: Record, parts: list[str], pairs: Iterable[tuple[str, str]]) -> list[tuple[str, str, float]]:
    """De las parejas sin choque calculado, cuáles se atraviesan de verdad y cuándo empiezan (s).
    Lo que ya se solapaba al empezar (roscas, ajustes a presión) no cuenta."""
    out = []
    frames = np.unique(np.linspace(0, len(rec.times) - 1, min(len(rec.times), 60)).astype(int))
    index = {p: i for i, p in enumerate(parts)}
    for a, c in pairs:
        i, k = index[a], index[c]
        ga, gc = doc.parts[a].geometry, doc.parts[c].geometry
        # Mientras una no se mueva respecto a la otra, la respuesta es la misma: en un conjunto unido casi todo va junto y basta mirar una vez.
        size = float(np.abs(solid(store, gc).vertices).max())
        base = seen = None
        for f in frames:
            pa, pb = ((g, rot(q[3:]), q[:3].astype(float)) for g, q in ((ga, rec.poses[f, i]), (gc, rec.poses[f, k])))
            here = pa[1].T @ pb[1], pa[1].T @ (pb[2] - pa[2])
            if seen is not None and np.abs(here[0] - seen[0]).max() * 3 * size + np.abs(here[1] - seen[1]).max() * 2 < SAME:
                continue
            seen = here
            found = overlap(store, pa, pb) if touching(store, pa, pb) else None
            depth = found[1] if found else 0.0
            base = depth if base is None else base
            if depth > base + PHANTOM:
                out.append((a, c, float(rec.times[f])))
                break
    return out


def _contact_list(b: Built, pairs: dict[tuple[int, int], dict[str, float]], dt: float) -> list[dict[str, Any]]:
    out = []
    for (x, y), c in sorted(pairs.items(), key=lambda kv: -kv[1]["peak"]):
        out.append({"a": None if x < 0 else b.parts[x], "b": b.parts[y], "peak_force_N": _r(c["peak"]), "peak_at_s": _r(c["at"]),
                    "mean_force_N": _r(c["sum"] / c["steps"]), "first_s": _r(c["first"]), "last_s": _r(c["last"]),
                    "contact_time_s": _r(c["steps"] * dt)})
    return out


def _r(v: float, digits: int = 4) -> float:
    return float(f"{float(v):.{digits}g}")


def summarize(doc: Document, b: Built, rec: Record, *, draft: bool, notes: list[str]) -> dict[str, Any]:
    """Resumen legible: es lo que leen la persona y la IA. Las series completas van aparte."""
    warnings = list(b.notes) + notes
    end = float(rec.times[-1])
    if not rec.stable:
        warnings.insert(0, f"INESTABLE: {rec.reason} en t ≈ {end:.3f} s. Lo posterior no se calculó y lo anterior no es de fiar.")
    if rec.gap > 0.1:
        warnings.append(f"Los lazos del mecanismo llegaron a abrirse {rec.gap:.2f} mm: revisa ejes y orígenes de sus juntas.")
    if rec.gained:
        warnings.append(f"El conjunto ganó {rec.gained:.3g} J sin motores ni cargas; la precisión es baja, prueba con un paso menor.")
    if times := rec.plates.get("hunting"):
        warnings.append(f"La caja cambió de sentido {times} veces, subiendo y bajando de marcha: separa más `up` y `down`, o dale más par o tiempo.")
    joints = []
    last = rec.series[max(0, int(len(rec.series) * 0.95)):]
    for jm in b.joints:
        idx = {c["key"]: i for i, c in enumerate(rec.channels) if c["joint"] == jm.joint.id}
        v = rec.series[:, idx["value"]]
        item: dict[str, Any] = {
            "id": jm.joint.id, "name": jm.joint.name, "type": jm.joint.type, "unit": rec.channels[idx["value"]]["unit"],
            "start": _r(v[0]), "end": _r(v[-1]), "min": _r(v.min()), "max": _r(v.max()),
            "peak_force_N": _r(rec.peaks[idx["force"]]), "peak_force_at_s": _r(rec.peak_times[idx["force"]]),
            "peak_torque_Nm": _r(rec.peaks[idx["torque"]]), "peak_torque_at_s": _r(rec.peak_times[idx["torque"]]),
            "end_force_N": _r(last[:, idx["force"]].mean()), "end_torque_Nm": _r(last[:, idx["torque"]].mean()),
        }
        if "value2" in idx:
            item["second_end"] = _r(rec.series[-1, idx["value2"]])
        if "motor" in idx:
            item["peak_motor"] = _r(rec.peaks[idx["motor"]])
            item["motor_unit"] = rec.channels[idx["motor"]]["unit"]
            top = float(b.model.actuator_forcerange[jm.actuator, 1]) if b.model.actuator_forcelimited[jm.actuator] else math.inf
            if abs(rec.peaks[idx["motor"]]) >= top * 0.999:
                item["motor_saturated"] = True
                warnings.append(f"El motor de «{jm.joint.name}» llegó a su esfuerzo máximo ({top:g} {item['motor_unit'].replace('*', '·')}): "
                                "puede que no alcance su objetivo.")
        lim = jm.joint.limits
        if lim and jm.joint.type != "ball":
            tol = 0.01 * max(lim.upper - lim.lower, 1e-6)
            if v[0] > lim.lower + tol and v.min() <= lim.lower + tol:
                item["hit_limit"] = "lower"
            elif v[0] < lim.upper - tol and v.max() >= lim.upper - tol:
                item["hit_limit"] = "upper"
        joints.append(item)
    final = []
    q0, q1 = rec.poses[0], rec.poses[-1]
    for i, pid in enumerate(b.parts):
        moved = float(np.linalg.norm(q1[i, :3] - q0[i, :3]))
        turned = 2 * math.degrees(math.acos(min(1.0, abs(float(q0[i, 3:] @ q1[i, 3:])))))
        if moved > 0.05 or turned > 0.05:
            final.append({"part": pid, "name": doc.parts[pid].name, "position": [round(float(x), 2) for x in q1[i, :3]],
                          "quat": [round(float(x), 5) for x in q1[i, 3:]], "moved_mm": _r(moved), "turned_deg": _r(turned)})
    final.sort(key=lambda x: -x["moved_mm"])
    contacts = [{**c, "names": ["Suelo" if c["a"] is None else doc.parts[c["a"]].name, doc.parts[c["b"]].name]} for c in rec.contacts[:20]]
    if rec.contacts:
        warnings.append("Los picos de contacto dependen de la rigidez supuesta: úsalos como orden de magnitud.")
    return {
        "stable": rec.stable, "draft": draft, "duration_s": _r(end), "stopped_by": rec.stopped_by,
        "total_mass_kg": _r(sum(b.mass.values())), "joints": joints, "parts": final[:60], "parts_moved": len(final),
        **rec.plates,
        **({"teeth": gears} if (gears := teeth.review(doc, rec)) else {}),
        "contacts": contacts, "contacts_total": len(rec.contacts), "warnings": warnings,
        "ignored_contacts": len(b.ignored),
        "contact_error_mm": _r(b.contact_error_mm, 3) if b.contact_error_mm is not None else None,
        "approximate_contacts": b.approximate_contacts,
    }


def design_key(doc: Document) -> str:
    """Huella de lo que afecta a una simulación: si cambia, el resultado guardado está desfasado."""
    parts = [(p.id, p.geometry, p.home.model_dump(), p.density, p.material) for p in doc.parts.values()]
    joints = [j.model_dump(exclude={"value", "name"} | (set() if j.spring else {"spring"})) for j in doc.joints.values()] + [
        {k: v for k, v in c.model_dump(exclude={"name", "teeth"}).items() if v is not None or k not in ("backlash", "loss")} for c in doc.couplings.values()]
    used = {p.material for p in doc.parts.values()}
    materials = [(m.id, m.density, m.friction) for m in doc.materials.values() if m.id in used]
    held = [{k: v for k, v in c.items() if k != "name"} for c in clutches(doc).values()]
    return hashlib.sha256(json.dumps([parts, joints, materials, *([held] if held else [])], sort_keys=True).encode()).hexdigest()[:16]


def encode(run_id: str, title: str, key: str, created: float, params: dict[str, Any], b: Built, rec: Record,
           summary: dict[str, Any]) -> bytes:
    n = len(rec.times)
    joints = [jm.joint.id for jm in b.joints]
    nb = int(b.model.nbody)
    wrenches = rec.wrenches if rec.wrenches is not None else np.zeros((n, len(joints), 9), "<f4")
    kinematics = rec.kinematics if rec.kinematics is not None else np.zeros((n, nb, 12), "<f4")
    offsets = np.zeros(n + 1, "<u4")
    flat: list[list[float]] = []
    for i, items in enumerate(rec.contact_frames or []):
        flat.extend([list(map(float, row)) for row in items])
        offsets[i + 1] = len(flat)
    contacts = np.array(flat, "<f4").reshape(-1, 11) if flat else np.zeros((0, 11), "<f4")
    head = json.dumps({
        "id": run_id, "title": title, "design": key, "created": created, "params": params, "times": n,
        "parts": b.parts, "channels": rec.channels, "summary": summary,
        "motion": {"joints": joints, "part_body": [int(x) for x in b.part_body], "bodies": nb, "contacts": len(contacts),
                   "applied": rec.applied, "couplings": {k: [_r(x, 7) for x in v] for k, v in rec.efforts.items()},
                   **({"clutches": rec.clutches} if rec.clutches else {}),
                   "units": {"joints": "mm,N,N*mm", "bodies": "mm,(m/s^2),(rad/s^2),(rad/s)", "contacts": "mm,N,N*mm"}},
    }, ensure_ascii=False, separators=(",", ":")).encode()
    head += b" " * (-len(head) % 4)
    return b"".join([b"A3DS", struct.pack("<II", 2, len(head)), head, rec.times.astype("<f4").tobytes(),
                     rec.poses.astype("<f4").tobytes(), rec.series.astype("<f4").tobytes(),
                     np.asarray(wrenches, "<f4").tobytes(), np.asarray(kinematics, "<f4").tobytes(),
                     offsets.tobytes(), contacts.tobytes()])


@dataclass
class Run:
    head: dict[str, Any]
    times: np.ndarray
    poses: np.ndarray
    series: np.ndarray
    version: int = 1
    wrenches: np.ndarray | None = None  # (n, juntas, 9)
    kinematics: np.ndarray | None = None  # (n, cuerpos, 12)
    contact_frames: list[np.ndarray] | None = None  # por fotograma, (parejas, 11)
    part_body: np.ndarray | None = None  # cuerpo de cada pieza de head["parts"]
    joint_ids: list[str] | None = None
    contact_durations: dict[tuple[int, int], float] | None = None
    applied: list[dict[str, Any]] = field(default_factory=list)
    efforts: dict[str, list[float]] = field(default_factory=dict)  # por acople; vacío en las simulaciones anteriores a guardarlo


def header(raw: bytes) -> tuple[dict[str, Any], int]:
    try:
        if raw[:4] != b"A3DS":
            raise ValueError("firma")
        version, size = struct.unpack_from("<II", raw, 4)
        if version not in (1, 2):
            raise ValueError("versión")
        head = json.loads(raw[12: 12 + size])
        n, p, c = int(head["times"]), len(head["parts"]), len(head["channels"])
        base = 12 + size + 4 * n * (1 + 7 * p + c)
        if version == 1:
            if len(raw) != base:
                raise ValueError("tamaño")
            return head, 12 + size
        meta = head["motion"]
        nj, nb = len(meta["joints"]), int(meta["bodies"])
        at = base + 4 * n * (nj * 9 + nb * 12)
        if len(raw) < at + 4 * (n + 1):
            raise ValueError("tamaño")
        offsets = np.frombuffer(raw, "<u4", n + 1, offset=at).astype(np.int64)
        if int(offsets[0]) != 0 or (np.diff(offsets) < 0).any() or int(offsets[-1]) != int(meta.get("contacts", offsets[-1])):
            raise ValueError("contactos")
        if len(raw) != at + 4 * (n + 1) + 4 * 11 * int(offsets[-1]):
            raise ValueError("tamaño")
        return head, 12 + size
    except (ValueError, KeyError, TypeError, struct.error, IndexError) as exc:
        raise A3DError("run_invalid", "La simulación guardada está dañada.", hint="Vuelve a simular.", details=str(exc)) from exc


def decode(raw: bytes) -> Run:
    head, at = header(raw)
    n, p, c = head["times"], len(head["parts"]), len(head["channels"])
    base = at + 4 * n * (1 + 7 * p + c)
    data = np.frombuffer(raw, "<f4", offset=at)
    times = data[:n]
    poses = data[n: n + n * p * 7].reshape(n, p, 7)
    series = data[n + n * p * 7: n + n * p * 7 + n * c].reshape(n, c)
    version = struct.unpack_from("<I", raw, 4)[0]
    if version == 1:
        return Run(head, times, poses, series, version=1)
    meta = head["motion"]
    nj, nb = len(meta["joints"]), int(meta["bodies"])
    wrenches = np.frombuffer(raw, "<f4", n * nj * 9, base).reshape(n, nj, 9)
    at2 = base + 4 * n * nj * 9
    kinematics = np.frombuffer(raw, "<f4", n * nb * 12, at2).reshape(n, nb, 12)
    at3 = at2 + 4 * n * nb * 12
    offsets = np.frombuffer(raw, "<u4", n + 1, offset=at3)
    k = int(offsets[-1])
    records = np.frombuffer(raw, "<f4", k * 11, at3 + 4 * (n + 1)).reshape(-1, 11)
    frames = [records[int(offsets[i]): int(offsets[i + 1])] for i in range(n)]
    return Run(head, times, poses, series, version=2, wrenches=wrenches, kinematics=kinematics, contact_frames=frames,
               part_body=np.array(meta["part_body"], int), joint_ids=list(meta["joints"]),
               applied=list(meta.get("applied", [])),
               efforts={k: v for k, v in meta.get("couplings", {}).items() if len(v) == n})


def reduce_series(t: np.ndarray, v: np.ndarray, points: int) -> list[list[float]]:
    """Menos puntos sin perder la forma ni los picos (Largest Triangle Three Buckets)."""
    n = len(t)
    if n <= points:
        return [[_r(a, 5), _r(b, 5)] for a, b in zip(t, v, strict=True)]
    edges = np.linspace(1, n - 1, points - 1).astype(int)
    keep, a = [0], 0
    for i in range(points - 2):
        lo, hi = edges[i], max(edges[i + 1], edges[i] + 1)
        nlo, nhi = (edges[i + 1], max(edges[i + 2], edges[i + 1] + 1)) if i + 2 < len(edges) else (n - 1, n)
        ct, cv = t[nlo:nhi].mean(), v[nlo:nhi].mean()
        area = np.abs((t[a] - ct) * (v[lo:hi] - v[a]) - (t[a] - t[lo:hi]) * (cv - v[a]))
        a = lo + int(np.argmax(area))
        keep.append(a)
    # El máximo absoluto se incluye siempre.
    keep = sorted({*keep, n - 1, int(np.argmax(np.abs(v)))})
    return [[_r(t[i], 5), _r(v[i], 5)] for i in keep]
