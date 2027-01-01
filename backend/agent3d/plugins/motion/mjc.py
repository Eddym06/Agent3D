"""Del documento a MuJoCo. Aquí, y solo aquí, se pasa de mm a m, de grados a radianes y de xyzw a wxyz.

- Cada grupo de piezas unidas por juntas fijas es un cuerpo, con la masa y la inercia de su geometría real.
- El marco de cada cuerpo nace en su centro de masa, alineado con el mundo y con las piezas en `home`.
- Un lazo se cierra partiendo el cuerpo en dos mitades iguales que se sueldan entre sí: una cuelga del árbol y la
  otra, de la junta que cierra. Así esa junta conserva sus límites, motor, fricción y lectura de esfuerzos.
- Los choques se declaran por parejas de formas convexas. Entre piezas de un mismo mecanismo que ya se tocan al
  empezar se anulan las formas que están en contacto (ese contacto lo describe la junta) y se conservan las demás:
  la caña de un husillo no roza su agujero, pero su cabeza sí choca con el soporte al llegar.
"""

from __future__ import annotations

import itertools
import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from typing import Any

import fcl
import mujoco
import numpy as np

from ...core.errors import A3DError
from ...core.geometry import GeometryStore
from ...core.models import Document, Joint, Motor
from . import clutch, nearby, smooth
from .kinematics import DOFS, WORLD, Mechanism, axes, chain, limits_of, measure, pose_matrix
from .shapes import quat, rot, solid

MM = 1e-3
DEFAULT_DENSITY = 1000.0
DEFAULT_FRICTION = 0.5
TOUCH = 0.15  # mm: más cerca que esto, dos piezas del mismo mecanismo se consideran en contacto
CAPTURE = 0.5  # mm: holgura por lado con la que una pieza todavía va guiada por otra
NEAR = 0.6  # mm: holgura bajo la que se anulan dos formas de piezas en contacto; cubre el error de la descomposición
ALWAYS_APART = 0.02  # mm: separación que se pide para dar dos formas por imposibles de tocarse al girar
WIDE = 4.0  # mm: piezas más cerca que esto cuentan al calcular cuántas parejas habrá que vigilar
MAX_PAIRS = 4_000  # con más parejas de formas, solo se vigilan las que están cerca (nearby.py)
OUTER = {"cylindrical": (1, 0), "pin_slot": (1, 0), "planar": (0, 1, 2)}  # del más externo al más interno


@dataclass
class JointMap:
    joint: Joint
    body: int
    ball: bool
    qpos: list[int]  # en el orden de DOFS
    dof: list[int]
    anchor: np.ndarray  # punto de la junta en el marco del cuerpo, m
    actuator: int = -1
    flip: bool = False


@dataclass
class Extra:
    """Objeto de escena que entra en la física sin ser una pieza del documento. Medidas en mm, en sus propios ejes."""

    id: str
    name: str
    shapes: list[tuple[str, Any, tuple[float, float, float]]]  # ("box", lados), ("cylinder", (radio, alto)), ("sphere", radio) u ("hull", puntos); y su centro
    position: tuple[float, float, float]
    quat: tuple[float, float, float, float]
    mass: float = 0.0  # kg; 0 = clavado al mundo
    friction: float = DEFAULT_FRICTION


@dataclass
class Coupling:
    """Rosca: el giro avanza `pitch` mm de la corredera por vuelta (con signo)."""

    slide: str
    turn: str
    pitch: float


CATCH_UP = 0.01  # s que tarda un motor en compensar lo que no se sabe de antemano (rozamiento, choques, lo que empuja otro motor)


def pace(dt: float) -> float:
    """rad/s: lo deprisa que responde un motor sin ganancias puestas a mano."""
    return min(300.0, 0.15 / dt)


class Steady:
    """Hace que cada motor cumpla lo pedido con carga encima, como el controlador de un servo de verdad.

    La ganancia sola sale de la inercia: con piezas ligeras es tan blanda que un peso de nada se lo lleva, por mucha fuerza que le sobre.
    Aquí el motor suma lo que ya se sabe que le empuja (peso, cargas) y, si tiene un esfuerzo máximo, va midiendo lo que le falta.
    Va en el término constante del motor, así que el tope de esfuerzo sigue mandando."""

    def __init__(self, b: Built, full: np.ndarray) -> None:
        m, nv = b.model, b.model.nv
        self.dt = float(m.opt.timestep)
        self.at = {jm.joint.id: jm for jm in b.joints}
        self.row = {jid: i for i, jid in enumerate(self.at)}
        self.on: dict[int, tuple[int, int, bool]] = {}  # actuador -> fila, grado de libertad, si tiene tope de esfuerzo
        seen = moved_inertia(b, full)
        unit = lambda k: math.radians(1) if DOFS[self.at[k].joint.type][0] == "r" else MM  # noqa: E731
        self.pull, self.inertia = np.zeros((len(self.at), nv)), np.ones(len(self.at))
        rest = np.zeros((1, nv))
        for jid, i in self.row.items():
            dof = self.at[jid].dof[0]
            self.pull[i, dof] = 1.0
            for o, r in chain(b.mech.doc, jid).items():
                if o in self.at:
                    self.pull[i, self.at[o].dof[0]] = r * unit(o) / unit(jid)
            # Si la base también se mueve, el motor nota menos inercia que la de su pieza.
            unitary = np.zeros((1, nv))
            unitary[0, dof] = 1.0
            mujoco.mj_solveM(m, b.data, rest, unitary)
            free = 1 / max(float(rest[0, dof]), 1e-12)
            self.inertia[i] = seen[jid] * min(1.0, free / max(float(full[dof, dof]), 1e-9))
        # Midiendo deprisa una carga mucho mayor que su propio eje, el motor se pasaría de largo y volvería: tarda más cuanto más puede arrastrar.
        heavier = dragged(b, full, seen)
        self.catch = np.array([max(CATCH_UP, heavier[jid] / pace(self.dt)) for jid in self.at])
        self.extra = np.zeros(len(self.at))
        # En un mecanismo cerrado, parte de la carga la lleva el otro lado: no se sabe de antemano y hay que medirla.
        self.closed = bool(b.welds)
        self._pack()

    def _pack(self) -> None:
        self.act = np.array(list(self.on), int)
        rows = np.array([v[0] for v in self.on.values()], int)
        self.dof, self.limited = np.array([v[1] for v in self.on.values()], int), np.array([v[2] for v in self.on.values()], bool)
        self.rows, self.w, self.mass = rows, self.pull[rows], self.inertia[rows]

    def add(self, jid: str, limited: bool) -> None:
        jm = self.at[jid]
        new = self.row[jid], jm.dof[0], limited
        if self.on.get(jm.actuator) != new:
            self.on[jm.actuator] = new
            self.extra[self.row[jid]] = 0.0
            self._pack()

    def drop(self, jid: str) -> None:
        if self.on.pop(self.at[jid].actuator, None) is not None:
            self._pack()

    def start(self, m: mujoco.MjModel, d: mujoco.MjData) -> None:
        """Al empezar ya aguanta lo que tiene encima."""
        if len(self.act) and not self.closed:
            mujoco.mj_forward(m, d)
            m.actuator_biasprm[self.act, 0] = -(self.w @ (d.qfrc_smooth - d.qfrc_actuator))

    def after(self, m: mujoco.MjModel, d: mujoco.MjData) -> None:
        if not len(self.act):
            return
        known = self.w @ (d.qfrc_smooth - d.qfrc_actuator)
        most = np.where(self.limited, np.inf, 3 * np.abs(known) if self.closed else 0.0)  # Sin tope de esfuerzo, contra un choque empujaría sin fin
        if self.closed:
            known = np.zeros_like(known)
        missing = d.actuator_force[self.act] + known - self.mass * d.qacc[self.dof]
        extra = self.extra[self.rows]
        extra = np.clip(extra + np.minimum(0.5, self.dt / self.catch[self.rows]) * (missing - extra), -most, most)
        if np.isfinite(extra).all() and np.isfinite(known).all():
            self.extra[self.rows] = extra
            m.actuator_biasprm[self.act, 0] = extra - known


@dataclass
class Built:
    model: mujoco.MjModel
    data: mujoco.MjData
    mech: Mechanism
    parts: list[str]
    part_body: np.ndarray  # cuerpo MuJoCo de cada pieza
    part_offset: np.ndarray  # (n, 3) posición de home respecto al marco del cuerpo, mm
    part_quat: np.ndarray  # (n, 4) cuaternión de home, xyzw
    joints: list[JointMap]
    welds: list[tuple[int, int]]  # mitades que deben coincidir
    geom_part: np.ndarray  # índice de pieza por geom; -1 = suelo
    mass: dict[str, float]
    notes: list[str] = field(default_factory=list)
    ignored: list[tuple[str, str]] = field(default_factory=list)
    extras: int = 0  # los últimos de `parts` son objetos de escena
    guided: list[tuple[str, str]] = field(default_factory=list)  # piezas en contacto unidas por una junta móvil
    contact_error_mm: float | None = None  # apartamiento máximo de las formas de choque prismáticas
    approximate_contacts: list[str] = field(default_factory=list)  # piezas que chocan con formas CoACD, sin cota
    spec: mujoco.MjSpec | None = None
    threads: int = 0  # entre cuántos se reparte el cálculo de cada paso
    losses: list[tuple[str, int, float, float]] = field(default_factory=list)  # acople, grado de libertad, parte que se pierde y rozamiento propio de su junta
    clutches: list[clutch.Plate] = field(default_factory=list)  # embragues y frenos
    steady: Steady | None = None  # los motores que compensan su carga
    near: nearby.Nearby | None = None  # en conjuntos grandes, quien elige qué parejas se miran
    false_start: set[str] = field(default_factory=set)  # piezas cuyas formas simplificadas empiezan metidas en otra que en realidad no tocan

    def step(self) -> None:
        """Un paso de física, con las parejas cercanas al día. Puede cambiar `model` y `data` por otros mayores."""
        if self.near is not None:
            try:
                self.near.watch(self.data)
            except nearby.Full:
                self.refresh()
        try:
            mujoco.mj_step(self.model, self.data)
        except mujoco.FatalError as exc:
            if "out of memory" not in str(exc):
                raise
            raise nearby.too_many(self.data.ncon, "contactos") from exc
        if self.steady is not None:
            self.steady.after(self.model, self.data)
        for tid, dof, part, own in self.losses:
            # Lo que rozan los dientes crece con lo que se empujan: como rozamiento seco en la junta que recibe, que también frena parado.
            self.model.dof_frictionloss[dof] = own + part * abs(self.tie_force(tid))

    def tie_force(self, tid: str) -> float:
        """Lo que hace un acople sobre la junta que va delante, N·m o N, con su signo."""
        m, d = self.model, self.data
        i = mujoco.mj_name2id(m, mujoco.mjtObj.mjOBJ_TENDON, f"couple/{tid}")
        if i >= 0:
            row = np.flatnonzero((d.efc_type == mujoco.mjtConstraint.mjCNSTR_LIMIT_TENDON) & (d.efc_id == i))
            return float(d.efc_force[row].sum()) * (1.0 if d.ten_length[i] < 0 else -1.0)
        i = mujoco.mj_name2id(m, mujoco.mjtObj.mjOBJ_EQUALITY, f"couple/{tid}")
        row = np.flatnonzero((d.efc_type[:d.ne] == mujoco.mjtConstraint.mjCNSTR_EQUALITY) & (d.efc_id[:d.ne] == i))
        return float(d.efc_force[row[0]]) if i >= 0 and len(row) else 0.0


    def refresh(self) -> None:
        """Rehace la lista de parejas cercanas, con más sitio si hace falta."""
        while self.near is not None:
            try:
                return self.near.refresh(self.data)
            except nearby.Full:
                self.grow()

    def share(self, threads: int) -> None:
        """Reparte el cálculo: cada grupo de piezas que se tocan se resuelve aparte. Da lo mismo que de uno en uno."""
        self.threads = threads
        mujoco.mju_threadpool(self.data, threads)

    def grow(self) -> None:
        """Más huecos para parejas, sin perder el estado ni lo que se le cambió al modelo desde que se montó."""
        near, spec, old, data = self.near, self.spec, self.model, self.data
        assert near is not None and spec is not None
        have = len(near.slots)
        like = spec.pair("near/0")
        for i in range(have, min(max(2 * have, near.found.shape[1] * 3 // 2), nearby.SLOTS)):
            one = spec.add_pair(name=f"near/{i}", geomname1="idle/0", geomname2="idle/1", condim=like.condim)
            one.solref, one.solreffriction, one.solimp, one.friction = like.solref, like.solreffriction, like.solimp, like.friction
        model = spec.compile()
        for name in dir(old):
            if name.startswith(("_", "pair_", "name")) or not isinstance(value := getattr(old, name), np.ndarray):
                continue
            if (mine := getattr(model, name)).shape == value.shape and value.size:
                mine[...] = value
        for name in dir(old.opt):
            if not name.startswith("_"):
                setattr(model.opt, name, getattr(old.opt, name))
        fresh, kind = mujoco.MjData(model), mujoco.mjtState.mjSTATE_INTEGRATION
        state = np.zeros(mujoco.mj_stateSize(old, kind))
        mujoco.mj_getState(old, data, state, kind)
        mujoco.mj_setState(model, fresh, state, kind)
        fresh.qacc_warmstart[:] = data.qacc_warmstart
        mujoco.mj_kinematics(model, fresh)
        self.model, self.data = model, fresh
        near.model, near.slots, near.used = model, np.array([i for i in range(model.npair) if model.pair(i).name.startswith("near/")], int), 0
        if self.threads:
            self.share(self.threads)


def wxyz(q: tuple[float, ...]) -> list[float]:
    return [q[3], q[0], q[1], q[2]]


def part_mass(doc: Document, store: GeometryStore, pid: str) -> tuple[float, bool]:
    """Masa en kg y si la densidad es conocida."""
    part = doc.parts[pid]
    material = doc.materials.get(part.material or "")
    density = part.density or (material.density if material else None)
    return solid(store, part.geometry).volume * 1e-9 * (density or DEFAULT_DENSITY), density is not None


def _friction(doc: Document, pid: str) -> float:
    m = doc.materials.get(doc.parts[pid].material or "")
    return m.friction if m else DEFAULT_FRICTION


def body_props(doc: Document, store: GeometryStore, pids: list[str]) -> tuple[float, np.ndarray, np.ndarray]:
    """Masa (kg), centro (mm) e inercia en el centro (kg·m²) de un grupo rígido, con las piezas en `home`."""
    items = []
    for pid in pids:
        part, s = doc.parts[pid], solid(store, doc.parts[pid].geometry)
        h = pose_matrix(part.home)
        m, _ = part_mass(doc, store, pid)
        items.append((m, h[:3, :3] @ s.com + h[:3, 3], h[:3, :3] @ (s.inertia * (m / s.volume)) @ h[:3, :3].T))
    mass = sum(i[0] for i in items)
    com = sum((i[0] * i[1] for i in items), np.zeros(3)) / mass
    inertia = np.zeros((3, 3))
    for m, c, i in items:
        d = c - com
        inertia += i + m * ((d @ d) * np.eye(3) - np.outer(d, d))
    return mass, com, (inertia + inertia.T) / 2 * MM * MM


def _add_joint(body: mujoco.MjsBody, j: Joint, com: np.ndarray, flip: bool, dt: float) -> None:
    sign = -1.0 if flip else 1.0
    anchor = ((np.array(j.origin) - com) * MM).tolist()
    hard = [2 * dt, 1.0]
    common = {"damping": [j.damping, 0, 0], "frictionloss": j.friction, "solref_friction": hard,
              "solimp_friction": [0.95, 0.99, 1e-3, 0.5, 2]}
    if j.type == "ball":
        item = body.add_joint(name=f"{j.id}/0", type=mujoco.mjtJoint.mjJNT_BALL, pos=anchor, **common)
        if j.limits:
            item.limited, item.range = 1, [0, math.radians(max(j.limits.upper, 1e-3))]
            item.solref_limit = hard
        return
    kinds, ax, lim = DOFS[j.type], axes(j), limits_of(j)
    order = OUTER.get(j.type, (0,))
    for i in reversed(order) if flip else order:
        spin = kinds[i] == "r"
        unit = math.radians(1) if spin else MM
        item = body.add_joint(name=f"{j.id}/{i}", pos=anchor, axis=(ax[i] * sign).tolist(),
                              type=mujoco.mjtJoint.mjJNT_HINGE if spin else mujoco.mjtJoint.mjJNT_SLIDE, **common)
        if lim[i]:
            item.limited, item.range = 1, [lim[i].lower * unit, lim[i].upper * unit]
            item.solref_limit, item.solimp_limit = hard, [0.95, 0.99, 1e-4, 0.5, 2]
        if j.spring and i == 0:
            if lim[i]:  # La precarga de un muelle empuja siempre contra el tope: con el de las demás, una pieza de 2 g se le mete medio milímetro
                item.solimp_limit = [0.9995, 0.9999, 1e-4, 0.5, 2]
            item.stiffness, item.springref = [j.spring.stiffness / unit, 0, 0], j.spring.rest * unit


def _calm_springs(b: Built) -> None:
    """Un muelle muy duro en una pieza de gramos oscila más deprisa que el paso de cálculo y saltaría por los aires: se frena lo justo para que no pase, y se dice."""
    sprung = [jm for jm in b.joints if jm.joint.spring and not jm.ball]
    if not sprung:
        return
    dt = float(b.model.opt.timestep)
    full = np.zeros((b.model.nv, b.model.nv))
    mujoco.mj_fullM(b.model, b.data, full)
    seen, stiff = moved_inertia(b, full), []
    for jm in sprung:
        dof = jm.dof[0]
        k = float(b.model.jnt_stiffness[b.model.dof_jntid[dof]])
        if k * dt**2 > 0.1 * seen[jm.joint.id]:
            b.model.dof_damping[dof] += k * dt
            stiff.append(f"«{jm.joint.name}»")
    if stiff:
        b.notes.append(f"Muelle muy duro para lo poco que pesa lo que mueve: {', '.join(stiff[:6])}. Vibra más deprisa que el paso de cálculo y se ha amortiguado: dónde acaba y con cuánta fuerza, vale; cómo rebota, no.")


def _touching(doc: Document, store: GeometryStore, a: str, b: str, pose: dict[str, np.ndarray]) -> bool:
    """¿Las mallas reales están a menos de TOUCH mm?"""
    oa, ob = (fcl.CollisionObject(solid(store, doc.parts[p].geometry).bvh, fcl.Transform(pose[p][:3, :3], pose[p][:3, 3]))
              for p in (a, b))
    if fcl.collide(oa, ob, fcl.CollisionRequest(), fcl.CollisionResult()):
        return True
    return fcl.distance(oa, ob, fcl.DistanceRequest(), fcl.DistanceResult()) < TOUCH


def _captured(doc: Document, store: GeometryStore, a: str, b: str, pose: dict[str, np.ndarray]) -> bool:
    """¿Va una encajada en la otra, con pared a los dos lados a menos de CAPTURE mm? (Un pivote en su ranura, un diente en su hueco.)
    Lo que solo toca por un lado, como una leva y su seguidor, no lo está: puede apartarse."""
    ga, gb = (solid(store, doc.parts[p].geometry).bvh for p in (a, b))
    fixed = fcl.CollisionObject(gb, fcl.Transform(pose[b][:3, :3], pose[b][:3, 3]))
    rot, at = pose[a][:3, :3], pose[a][:3, 3]

    def hits(offset: np.ndarray) -> bool:
        return bool(fcl.collide(fcl.CollisionObject(ga, fcl.Transform(rot, at + offset)), fixed, fcl.CollisionRequest(), fcl.CollisionResult()))

    # Si se tocan justo, se separan una pizca antes de mirar: deslizar a ras de una cara no es tener pared delante.
    start = np.zeros(3)
    if hits(start):
        ways = (np.array(v, float) for v in itertools.product((-1, 0, 1), repeat=3) if any(v))
        start = next((o for v in ways if not hits(o := rot @ (v / np.linalg.norm(v)) * TOUCH)), None)
        if start is None:
            return True
    return any(hits(start + rot[:, k] * CAPTURE) and hits(start - rot[:, k] * CAPTURE) for k in range(3))


def real_gap(store: GeometryStore, a: tuple[str, np.ndarray, np.ndarray], b: tuple[str, np.ndarray, np.ndarray]) -> float:
    """Distancia (mm) entre las superficies reales de dos geometrías (id, giro, posición); 0 si se cortan."""
    oa, ob = (fcl.CollisionObject(solid(store, g).bvh, fcl.Transform(r, p)) for g, r, p in (a, b))
    if fcl.collide(oa, ob, fcl.CollisionRequest(), fcl.CollisionResult()):
        return 0.0
    return max(0.0, float(fcl.distance(oa, ob, fcl.DistanceRequest(), fcl.DistanceResult())))


def _swept_boxes(doc: Document, mech: Mechanism, poses: dict[str, np.ndarray], pids: list[str],
                 hulls: dict[str, list[np.ndarray]]) -> dict[str, list[tuple[np.ndarray, np.ndarray]] | None]:
    """Caja que barre cada envolvente si la pieza solo gira alrededor de un eje fijo o corre entre topes, o None si puede ir a cualquier sitio."""
    edges = {e.child: e for e in mech.tree}
    out: dict[str, list[tuple[np.ndarray, np.ndarray]] | None] = {}
    for pid in pids:
        body = mech.body_of[pid]
        motion: tuple[np.ndarray, np.ndarray] | None = None
        if body == WORLD:
            motion = (np.zeros(3), np.zeros(3))  # fija
        elif (e := edges.get(body)) is not None and WORLD in (mech.body_of[e.joint.parent], mech.body_of[e.joint.child]):
            if e.joint.type == "revolute":
                axis = np.array(e.joint.axis, float)
                axis /= np.linalg.norm(axis)
                motion = (axis, np.array(e.joint.origin, float))
            elif e.joint.type == "slider" and e.joint.limits is not None:
                # Corredera con topes: la caja se alarga la carrera entera hacia los dos lados, esté donde esté ahora.
                reach = np.abs(np.array(e.joint.axis, float) / np.linalg.norm(e.joint.axis)) * (e.joint.limits.upper - e.joint.limits.lower + 1.0)
                rot, pos = poses[pid][:3, :3], poses[pid][:3, 3]
                moved = [hull @ rot.T + pos for hull in hulls[doc.parts[pid].geometry]]
                out[pid] = [(p.min(axis=0) - reach, p.max(axis=0) + reach) for p in moved]
                continue
        if motion is None:
            out[pid] = None
            continue
        axis, origin = motion
        boxes = []
        rot, pos = poses[pid][:3, :3], poses[pid][:3, 3]
        for hull in hulls[doc.parts[pid].geometry]:
            points = hull @ rot.T + pos
            if not axis.any():
                boxes.append((points.min(axis=0), points.max(axis=0)))
                continue
            rel = points - origin
            along = rel @ axis
            radial = np.linalg.norm(rel - along[:, None] * axis, axis=1)
            base = origin + along[:, None] * axis
            spread = np.sqrt(np.maximum(0.0, 1.0 - axis * axis))
            boxes.append(((base - radial[:, None] * spread).min(axis=0), (base + radial[:, None] * spread).max(axis=0)))
        out[pid] = boxes
    return out


def _names(doc: Document, pids: list[str], limit: int = 6) -> str:
    text = ", ".join(f"«{doc.parts[p].name}»" for p in pids[:limit])
    return text + (f" y {len(pids) - limit} más" if len(pids) > limit else "")


def build(doc: Document, store: GeometryStore, hulls: dict[str, list[np.ndarray]], *, dt: float,
          gravity: tuple[float, float, float], floor: float | None, anchors: list[str],
          motors: dict[str, Motor], skip: frozenset[tuple[str, str]] = frozenset(), extras: Sequence[Extra] = (),
          couplings: Sequence[Coupling] = (), check: Callable[[], None] = lambda: None, plains: dict[str, smooth.Smooth] | None = None) -> Built:
    """`skip` son parejas de piezas cuyos choques no se calculan; `extras`, objetos de escena que no están en el documento.
    `check` se llama a menudo y lanza si ya no hace falta seguir. `plains`, las formas lisas que valen entre piezas sueltas (smooth.py)."""
    plains = plains or {}
    mech = Mechanism.build(doc, anchors=anchors)
    notes: list[str] = []
    if mech.locked:
        notes.append("Estas juntas unen piezas que ya son un solo cuerpo y no hacen nada: "
                     + ", ".join(f"«{j.name}»" for j in mech.locked) + ".")
    masses, unknown = {}, []
    for pid in doc.parts:
        masses[pid], known = part_mass(doc, store, pid)
        if not known:
            unknown.append(pid)
        if not solid(store, doc.parts[pid].geometry).closed:
            notes.append(f"«{doc.parts[pid].name}» no es un sólido cerrado: su masa se estima con su envolvente.")
    if unknown:
        notes.append(f"Sin material asignado, se usan {DEFAULT_DENSITY:.0f} kg/m³: {_names(doc, unknown)}.")

    # Las piezas arrancan donde las juntas dicen, no donde alguien las dejó.
    start: dict[int, np.ndarray] = {}
    values: dict[str, list[float]] = {e.joint.id: mech.values(e.joint) for e in mech.tree}
    for c in mech.roots:
        start |= mech.forward(c, values)
    for k in mech.cuts:
        values[k.id] = measure(k, mech.relative(k, start), k.value)
        gap = mech.detached(k)
        if gap and (gap[0] > 0.5 or gap[1] > 0.5):
            raise A3DError("loop_open", f"El mecanismo no cierra en «{k.name}»: faltan {gap[0]:.2f} mm y {gap[1]:.2f}°.",
                           hint="Usa joints.reset para volver a la posición de montaje, o corrige el origen y el eje de la junta.",
                           details={"joint": k.id, "gap_mm": gap[0], "gap_deg": gap[1]})
    apart = [e.joint for e in mech.tree if mech.detached(e.joint)] + [
        j for j in doc.joints.values() if j.type == "fixed" and mech.detached(j)]
    if apart:
        notes.append("Había piezas separadas de su junta; la simulación empieza con ellas en su sitio: "
                     + ", ".join(f"«{j.name}»" for j in apart[:6]) + ".")
    for j in doc.joints.values():
        for v, lim, kind in zip(values.get(j.id, []), limits_of(j), DOFS[j.type], strict=False):
            if lim and not lim.lower - 1e-3 <= v <= lim.upper + 1e-3:
                unit = "°" if kind == "r" else " mm"
                raise A3DError("joint_out_of_limits", f"«{j.name}» empieza en {v:.4g}{unit}, fuera de sus límites "
                               f"({lim.lower:g} a {lim.upper:g}).", hint="Muévela dentro de los límites o amplíalos.",
                               details={"joint": j.id, "value": v})

    spec = mujoco.MjSpec()
    spec.compiler.degree = False
    opt = spec.option
    opt.timestep, opt.gravity = dt, list(gravity)
    opt.integrator = mujoco.mjtIntegrator.mjINT_IMPLICITFAST
    # Con Newton, dos ruedas dentadas con muchas formas convexas en contacto hacen saltar el solver; PGS lo lleva bien.
    opt.solver, opt.cone, opt.impratio = mujoco.mjtSolver.mjSOL_NEWTON, mujoco.mjtCone.mjCONE_ELLIPTIC, 50
    opt.iterations, opt.tolerance = 100, 1e-10
    # Sin reinicio automático: si algo diverge hay que decirlo, no taparlo.
    opt.disableflags = int(mujoco.mjtDisableBit.mjDSBL_AUTORESET)
    opt.enableflags = int(mujoco.mjtEnableBit.mjENBL_ENERGY)
    spec.memory = 256 * 1024 * 1024

    props = {i: body_props(doc, store, pids) for i, pids in enumerate(mech.bodies) if pids and i != WORLD}
    com = {WORLD: np.zeros(3), **{i: p[1] for i, p in props.items()}}
    # La junta que cierra un lazo se cuelga de su base y se suelda a su hijo; si el hijo es el suelo, al revés.
    closing = []
    for k in mech.cuts:
        a, b = mech.body_of[k.parent], mech.body_of[k.child]
        closing.append((k, a, b, False) if b != WORLD else (k, b, a, True))
    share = {i: 1.0 / (1 + sum(b == i for _, _, b, _ in closing)) for i in props}
    nodes: dict[int, mujoco.MjsBody] = {WORLD: spec.worldbody}

    def inertial(node: mujoco.MjsBody, i: int) -> None:
        m, _, inertia = props[i]
        k = share[i]
        node.mass, node.explicitinertial, node.ipos = m * k, True, [0, 0, 0]
        node.fullinertia = [inertia[0, 0] * k, inertia[1, 1] * k, inertia[2, 2] * k,
                            inertia[0, 1] * k, inertia[0, 2] * k, inertia[1, 2] * k]

    free = []
    for c, root in mech.roots.items():
        if root != WORLD:
            node = spec.worldbody.add_body(name=f"b{root}", pos=(com[root] * MM).tolist())
            node.add_freejoint(name=f"free{root}")
            inertial(node, root)
            nodes[root] = node
            free.append(root)
        for e in mech.tree:
            if mech.component[e.child] != c:
                continue
            node = nodes[e.parent].add_body(name=f"b{e.child}", pos=((com[e.child] - com[e.parent]) * MM).tolist())
            _add_joint(node, e.joint, com[e.child], e.flip, dt)
            inertial(node, e.child)
            nodes[e.child] = node
    for n, (k, a, b, flip) in enumerate(closing):
        node = nodes[a].add_body(name=f"c{n}", pos=((com[b] - com[a]) * MM).tolist())
        _add_joint(node, k, com[b], flip, dt)
        inertial(node, b)
        weld = spec.add_equality(name=f"w{n}", type=mujoco.mjtEq.mjEQ_WELD, objtype=mujoco.mjtObj.mjOBJ_BODY,
                                 name1=f"b{b}", name2=f"c{n}")
        weld.data = [0, 0, 0, 0, 0, 0, 1, 0, 0, 0, 1, 0]
        weld.solref, weld.solimp = [2 * dt, 1], [0.99, 0.999, 1e-4, 0.5, 2]

    # --- Choques ---
    pids = list(doc.parts)
    count = {p: len(hulls[doc.parts[p].geometry]) for p in pids}
    poses = {p: start[mech.body_of[p]] @ pose_matrix(doc.parts[p].home) for p in pids}
    boxes = {}
    for p in pids:
        check()
        v = solid(store, doc.parts[p].geometry).hull @ poses[p][:3, :3].T + poses[p][:3, 3]
        boxes[p] = v.min(axis=0), v.max(axis=0)
    sweeps = _swept_boxes(doc, mech, poses, pids, hulls)
    prism_error = {pid: solid(store, doc.parts[pid].geometry, "draft").hulls_error.get("prism") for pid in pids}
    for gid in dict.fromkeys(doc.parts[p].geometry for p in pids):
        for i, h in [*enumerate(hulls[gid]), ("hull", solid(store, gid).hull)]:
            mesh = spec.add_mesh(name=f"{gid}/{i}")
            mesh.uservert = (h * MM).ravel().tolist()
            mesh.inertia = mujoco.mjtMeshInertia.mjMESH_INERTIA_SHELL
    for pid in pids:
        part, i = doc.parts[pid], mech.body_of[pid]
        for n in range(count[pid]):
            nodes[i].add_geom(name=f"{pid}/{n}", type=mujoco.mjtGeom.mjGEOM_MESH, meshname=f"{part.geometry}/{n}",
                              pos=((np.array(part.home.position) - com[i]) * MM).tolist(), quat=wxyz(part.home.quat),
                              contype=0, conaffinity=0)
        if floor is not None and i != WORLD:  # Contra un plano basta la envolvente, y es exacta.
            nodes[i].add_geom(name=f"{pid}/floor", type=mujoco.mjtGeom.mjGEOM_MESH, meshname=f"{part.geometry}/hull",
                              pos=((np.array(part.home.position) - com[i]) * MM).tolist(), quat=wxyz(part.home.quat),
                              contype=0, conaffinity=0)
    # El contacto de MuJoCo acopla deslizar con separarse: con la misma rigidez en ambos sentidos, una pieza que resbala
    # da saltitos. Una referencia tangencial más blanda lo evita a cambio de una deriva de décimas de mm por segundo.
    # El 0,9998 importa al apretar piezas de pocos gramos: con 0,99, un taco de 14 g entre mordazas a 200 N se hundía 4 mm.
    contact = {"condim": 3, "solref": [8 * dt, 1.0], "solreffriction": [0.05, 1.0], "solimp": [0.95, 0.9998, 1e-4, 0.5, 2]}
    touching: set[tuple[str, str]] = set()
    guided: list[tuple[str, str]] = []
    loose_fit: list[tuple[str, str]] = []
    # Dos ruedas que engranan: sus dientes hechos de formas convexas se atascarían. Lo que las liga es el acople.
    meshed = {frozenset(mech.body_of[doc.joints[x].child] for x in (c.first, c.second)) for c in doc.couplings.values() if c.kind in ("gear", "rack", "screw")}
    hinged = {frozenset((mech.body_of[j.parent], mech.body_of[j.child])) for j in doc.joints.values()}
    # Dos cuerpos que solo giran uno respecto al otro: lo que está a distinta altura o a distinto radio del eje no se toca nunca.
    axles = _axles(mech)
    rings: dict[tuple[str, str], np.ndarray] = {}  # la misma pieza se compara con todas las del otro cuerpo
    of = np.array([mech.body_of[p] for p in pids], int)
    whole = np.array([mech.component[b] for b in of.tolist()], int)
    one, two = np.triu_indices(len(pids), 1)
    away = of[one] != of[two]
    if skip:
        place = {p: i for i, p in enumerate(pids)}
        away &= ~np.isin(one * len(pids) + two, [place[a] * len(pids) + place[b] for a, b in skip if a in place and b in place])
    one, two = one[away], two[away]
    ties = np.minimum(of[one], of[two]) * len(mech.bodies) + np.maximum(of[one], of[two])
    keyed = lambda pairs: [min(k) * len(mech.bodies) + max(k) for k in pairs if len(k) == 2]  # noqa: E731
    lows, highs = (np.array([boxes[p][k] for p in pids]).reshape(-1, 3) for k in (0, 1))
    linked = whole[one] == whole[two]
    near = (lows[one] - CAPTURE <= highs[two]).all(axis=1) & (lows[two] - CAPTURE <= highs[one]).all(axis=1) & linked
    swept, geared = np.array([sweeps[p] is not None for p in pids], bool), np.isin(ties, keyed(meshed))
    # En un conjunto de cientos casi ninguna pareja necesita mirarse de cerca: solo las de un mismo mecanismo que se tocan o que giran sobre un eje.
    dropped, apart = np.zeros(len(one), bool), {}
    # Las que no se encuentran ni con la pieza entera se quitan de golpe; forma a forma solo se miran las que quedan.
    away = _never_whole(sweeps, pids, one, two) | _never_turning(axles, mech, ties, one, two, lows, highs)
    away &= ~near & ~geared
    away |= _never_lathe(doc, store, axles, mech, ties, pids, poses, one, two, away | geared, check)
    for t in np.flatnonzero(~away & (geared | near | (swept[one] & swept[two]) | np.isin(ties, keyed(axles)))).tolist():
        check()
        a, b = pids[one[t]], pids[two[t]]
        if geared[t]:
            guided.append((a, b))
            dropped[t] = True
            continue
        if near[t] and _sleeved(doc, a, b, poses):
            # Un eje que atraviesa su agujero sin junta directa (el husillo en su soporte): las formas aproximadas nunca dejan
            # el agujero del todo limpio y lo atascarían. También se comprueba al final con la geometría real.
            guided.append((a, b))
            dropped[t] = True
            continue
        if near[t] and _touching(doc, store, a, b, poses):
            if frozenset((mech.body_of[a], mech.body_of[b])) in hinged:
                # Guía y carro: la junta ya describe ese contacto. Se comprueba al final si se atraviesan.
                touching.add((a, b))
                guided.append((a, b))
                dropped[t] = True
                continue
            # Dos piezas que se tocan de lado (dientes, leva, trinquete) sí se empujan: no se anula su contacto.
        if near[t] and (prism_error[a] is None or prism_error[b] is None) and _captured(doc, store, a, b, poses):
            # Con formas aproximadas la holgura se cierra y la pieza se atasca contra una pared que no existe: la guía su junta.
            # También se comprueba al final con la geometría real.
            guided.append((a, b))
            loose_fit.append((a, b))
            dropped[t] = True
            continue
        never = _never_meet(sweeps[a], sweeps[b])
        if (axle := axles.get(frozenset((mech.body_of[a], mech.body_of[b])))) is not None:
            for x in (a, b):
                if (x, axle.id) not in rings:
                    rings[x, axle.id] = _rings(doc, x, poses, hulls, axle)
            turning = _apart_turning(rings[a, axle.id], rings[b, axle.id])
            never = turning if never is None else never | turning
        if never is not None:
            apart[t] = never
    keep = np.flatnonzero(~dropped)
    paired = {pids[i] for i in np.unique(np.concatenate([one[keep], two[keep]])).tolist()}
    sizes = np.array([count[p] for p in pids], int)
    meets = sizes[one] * sizes[two]
    meets[away] = 0
    for t, never in apart.items():
        meets[t] -= int(never.sum())
    exact = np.array([prism_error[p] is not None for p in pids], bool)
    # Entre piezas sueltas, sin los agujeros por los que la otra no cabe.
    light = np.zeros(len(one), bool)
    plain = [plains.get(doc.parts[p].geometry) for p in pids]
    slim = np.array([len(x.hulls) if x and x.hulls else n for x, n in zip(plain, sizes.tolist(), strict=True)], int)
    if any(x and x.hulls for x in plain):
        plug, blunt = (np.array([getattr(x, k) if x else v for x in plain]) for k, v in (("plug", math.inf), ("blunt", 0.0)))
        light = ~linked & (blunt[two] >= smooth.ROOM * plug[one]) & (blunt[one] >= smooth.ROOM * plug[two]) & (slim[one] * slim[two] < meets)
        light[dropped | away] = False
        meets[light] = (slim[one] * slim[two])[light]
    keep = keep[meets[keep] > 0]
    pairs = int(meets[keep].sum())
    many_hulls = bool((~light & (sizes[one] >= 4) & (sizes[two] >= 4) & exact[one] & exact[two])[keep].any())
    lighter = {int(i) for i in np.unique(np.concatenate([one[light], two[light]])) if (x := plain[i]) and x.hulls}
    for gid in dict.fromkeys(doc.parts[pids[i]].geometry for i in sorted(lighter)):
        for n, h in enumerate(plains[gid].hulls or []):
            mesh = spec.add_mesh(name=f"{gid}/s{n}")
            mesh.uservert = (h * MM).ravel().tolist()
            mesh.inertia = mujoco.mjtMeshInertia.mjMESH_INERTIA_SHELL
    for i in sorted(lighter):
        part, body = doc.parts[pids[i]], int(of[i])
        for n in range(slim[i]):
            nodes[body].add_geom(name=f"{pids[i]}/s{n}", type=mujoco.mjtGeom.mjGEOM_MESH, meshname=f"{part.geometry}/s{n}",
                                 pos=((np.array(part.home.position) - com[body]) * MM).tolist(), quat=wxyz(part.home.quat), contype=0, conaffinity=0)
    rubs = np.array([_friction(doc, p) for p in pids], float)
    listed = Listed(pids, one[keep], two[keep], np.sqrt(rubs[one] * rubs[two])[keep], light[keep], lighter, sizes, slim,
                    {i: apart[t] for i, t in enumerate(keep.tolist()) if t in apart})
    # Los objetos de una escena cuentan igual: una llave en la mesa son miles de parejas con las que casi nunca coincide.
    around = _extra_pairs(doc, extras, count, {p for p in pids if mech.body_of[p] == WORLD})
    pairs += sum(m * n for _, m, _, n, _ in around)
    crowded = pairs > MAX_PAIRS
    if crowded:
        # Dos planos no chocan entre sí: ocupan los huecos libres sin costar nada.
        for name in ("idle/0", "idle/1"):
            spec.worldbody.add_geom(name=name, type=mujoco.mjtGeom.mjGEOM_PLANE, size=[1, 1, 0.1], contype=0, conaffinity=0)
        # MuJoCo recorre todos los huecos en cada paso, llenos o vacíos: se ponen los que se esperan, con holgura; si faltan, `grow` añade.
        close = (lows[listed.one] - WIDE <= highs[listed.two]).all(axis=1) & (lows[listed.two] - WIDE <= highs[listed.one]).all(axis=1)
        some = max(nearby.LEAST, 2 * int(meets[keep][close].sum()) + sum(m * n for _, m, _, n, _ in around) // 20)
        for i in range(min(pairs, some, nearby.SLOTS)):
            spec.add_pair(name=f"near/{i}", geomname1="idle/0", geomname2="idle/1", **contact).friction = list(nearby.SLIDING)
    else:
        for t in range(len(listed.one)):
            (a, m, x), (b, n, y), mu, never = listed.side(listed.one, t), listed.side(listed.two, t), float(listed.mu[t]), listed.never.get(t)
            for i, k in itertools.product(range(m), range(n)):
                if never is None or not never[i, k]:
                    spec.add_pair(name=f"{a}|{b}|{i}|{k}", geomname1=f"{a}/{x}{i}", geomname2=f"{b}/{y}{k}", **contact).friction = [mu, mu, 0.005, 0.0001, 0.0001]
    if loose_fit:
        notes.append("Estas piezas van encajadas con holgura y su forma de choque es aproximada, así que se mueven por sus juntas sin empujarse entre sí: "
                     + "; ".join(f"«{doc.parts[x].name}» y «{doc.parts[y].name}»" for x, y in loose_fit[:6])
                     + (f" y {len(loose_fit) - 6} parejas más" if len(loose_fit) > 6 else "")
                     + ". Si una debe mover a la otra (dos ruedas que engranan), declara su acople.")
    if many_hulls:
        # Con Newton, dos ruedas dentadas hechas de muchas formas convexas en contacto hacen saltar el solver; PGS lo lleva bien.
        opt.solver = mujoco.mjtSolver.mjSOL_PGS
    if floor is not None:
        spec.worldbody.add_geom(name="floor", type=mujoco.mjtGeom.mjGEOM_PLANE, size=[10, 10, 0.1],
                                pos=[0, 0, floor * MM], contype=0, conaffinity=0)
        for pid in pids:
            if mech.body_of[pid] == WORLD:
                continue
            if (swept := sweeps[pid]) is not None and min(float(low[2]) for low, _ in swept) >= floor - 0.01:
                continue  # Va sobre un eje fijo y nunca baja del suelo: no apoya su peso en él, y rozarlo a ras la frenaría sin motivo.
            mu = _friction(doc, pid)
            pair = spec.add_pair(name=f"floor|{pid}", geomname1="floor", geomname2=f"{pid}/floor", **contact)
            pair.friction = [mu, mu, 0.005, 0.0001, 0.0001]

    _add_extras(spec, extras, floor is not None, contact, [] if crowded else around)
    dead = {j.id for j in mech.locked}
    losses: list[tuple[str, str, float, float]] = []
    for tie in doc.couplings.values():
        if tie.first in dead or tie.second in dead:
            continue
        lead, led = (math.radians(1) if DOFS[doc.joints[x].type][0] == "r" else MM for x in (tie.first, tie.second))
        # MuJoCo calcula la rigidez sin contar la relación: escrita con la junta que menos se mueve delante (un dedo que avanza 7 mm por
        # radián de un piñón de gramos), el acople sería de goma y la rueda patinaría. Delante va siempre la que más se mueve.
        one, two, ratio = tie.second, tie.first, tie.ratio * led / lead
        if 0 < abs(ratio) < 1:
            one, two, ratio = two, one, 1 / ratio
        if tie.loss:
            losses.append((tie.id, tie.second, 1.0 if one == tie.second else abs(ratio), tie.loss))
        if tie.backlash:
            # Con juego no van pegadas: solo se empujan al llegar a uno de los dos lados del hueco.
            half = tie.backlash * led / 2 * (1.0 if one == tie.second else abs(ratio))
            play = spec.add_tendon(name=f"couple/{tie.id}", limited=1, range=[-half, half])
            play.wrap_joint(f"{one}/0", 1.0)
            play.wrap_joint(f"{two}/0", -ratio)
            play.solref_limit, play.solimp_limit = [2 * dt, 1], [0.9999, 0.9999, 1e-4, 0.5, 2]
            continue
        eq = spec.add_equality(name=f"couple/{tie.id}", type=mujoco.mjtEq.mjEQ_JOINT, name1=f"{one}/0", name2=f"{two}/0")
        eq.data = [0, ratio, *[0] * 10]
        eq.solref, eq.solimp = [2 * dt, 1], [0.9999, 0.9999, 1e-4, 0.5, 2]
    for c in couplings:
        eq = spec.add_equality(name=f"screw/{c.turn}", type=mujoco.mjtEq.mjEQ_JOINT, name1=f"{c.slide}/0", name2=f"{c.turn}/0")
        eq.data = [0, c.pitch * MM / (2 * math.pi), *[0] * 10]
        # MuJoCo pesa el error con la inercia del husillo sin contar el paso, que es diminuto: sin la mayor rigidez posible la rosca sería de goma.
        eq.solref, eq.solimp = [2 * dt, 1], [0.9999, 0.9999, 1e-4, 0.5, 2]

    clutch.add_tendons(spec, doc, mech, dt)
    for jid, motor in motors.items():
        act = spec.add_actuator(name=jid, target=f"{jid}/0", trntype=mujoco.mjtTrn.mjTRN_JOINT)
        if motor.max_force:
            act.forcelimited, act.forcerange = 1, [-motor.max_force, motor.max_force]
    try:
        model = spec.compile()
    except ValueError as exc:
        if "allocate" in str(exc):
            raise A3DError("out_of_memory", "Al equipo le faltó memoria para esta simulación.", hint="Cierra otros programas y repite.", details=str(exc)[:200]) from exc
        raise A3DError("model_invalid", "MuJoCo no acepta este ensamble.", hint="Revisa piezas muy finas o sin volumen.",
                       details=str(exc)[:500]) from exc

    data = mujoco.MjData(model)
    maps = []
    entries = [(e.joint, f"b{e.child}", com[e.child], e.flip) for e in mech.tree] + [
        (k, f"c{n}", com[b], flip) for n, (k, _, b, flip) in enumerate(closing)]
    for j, body, center, flip in entries:
        ids = [model.joint(f"{j.id}/{i}").id for i in range(1 if j.type == "ball" else len(DOFS[j.type]))]
        jm = JointMap(j, model.body(body).id, j.type == "ball", [int(model.jnt_qposadr[i]) for i in ids],
                      [int(model.jnt_dofadr[i]) for i in ids], (np.array(j.origin) - center) * MM, flip=flip)
        if j.id in motors:
            jm.actuator = model.actuator(j.id).id
        if jm.ball:
            r = mech.relative(j, start)[:3, :3]
            data.qpos[jm.qpos[0]: jm.qpos[0] + 4] = wxyz(quat(r.T if flip else r))
        else:
            for adr, v, kind in zip(jm.qpos, values[j.id], DOFS[j.type], strict=True):
                data.qpos[adr] = v * (math.radians(1) if kind == "r" else MM)
        maps.append(jm)
    for root in free:
        adr = model.jnt_qposadr[model.joint(f"free{root}").id]
        t = start[root]
        data.qpos[adr: adr + 3] = (t[:3, :3] @ com[root] + t[:3, 3]) * MM
        data.qpos[adr + 3: adr + 7] = wxyz(quat(t[:3, :3]))
    mujoco.mj_forward(model, data)

    geom_part = np.full(model.ngeom, -1)
    for i, pid in enumerate(pids):
        for n in range(count[pid]):
            geom_part[model.geom(f"{pid}/{n}").id] = i
        for n in range(slim[i] if i in lighter else 0):
            geom_part[model.geom(f"{pid}/s{n}").id] = i
        if floor is not None and mech.body_of[pid] != WORLD:
            geom_part[model.geom(f"{pid}/floor").id] = i
    for k, x in enumerate(extras):
        for n in range(len(x.shapes)):
            geom_part[model.geom(f"{x.id}/{n}").id] = len(pids) + k
        masses[x.id] = x.mass
    errors, approximate = [], []
    for pid in sorted(paired):
        error = prism_error[pid]
        if error is None:
            approximate.append(doc.parts[pid].name)
        else:
            errors.append(error)
    # Los cuerpos de los objetos nacen en sus propios ejes; `body_ipos` dice dónde cae su centro de masa.
    built = Built(
        model, data, mech, [*pids, *(x.id for x in extras)],
        np.array([0 if mech.body_of[p] == WORLD else model.body(f"b{mech.body_of[p]}").id for p in pids] + [model.body(x.id).id for x in extras], int),
        np.array([np.array(doc.parts[p].home.position) - com[mech.body_of[p]] for p in pids] + [(0, 0, 0)] * len(extras)).reshape(-1, 3),
        np.array([doc.parts[p].home.quat for p in pids] + [(0, 0, 0, 1)] * len(extras)).reshape(-1, 4),
        maps, [(model.body(f"b{b}").id, model.body(f"c{n}").id) for n, (_, _, b, _) in enumerate(closing)],
        geom_part, masses, notes, guided=guided, extras=len(extras), spec=spec,
        contact_error_mm=max(errors) if errors else None, approximate_contacts=sorted(set(approximate)))
    if crowded:
        built.near = _nearby(model, listed, count, around)
        built.refresh()
        model, data = built.model, built.data
        mujoco.mj_forward(model, data)
    off = _nested_pairs(built, doc, store, touching)
    if off:
        banned = {tuple(int(g) for g in (model.pair_geom1[i], model.pair_geom2[i])) for i in off if model.pair(i).name.startswith("near/")}
        for i in off:
            if not model.pair(i).name.startswith("near/"):
                spec.delete(spec.pair(model.pair(i).name))
        built.model = spec.compile()
        built.data = mujoco.MjData(built.model)
        built.data.qpos[:] = data.qpos
        mujoco.mj_forward(built.model, built.data)
        if crowded:
            built.near = _nearby(built.model, listed, count, around)
            built.near.banned = banned
            guided = set(built.guided)
            built.near.drop({i for i, (a, b) in enumerate(zip(listed.one.tolist(), listed.two.tolist(), strict=True)) if (pids[a], pids[b]) in guided})
            built.refresh()
        mujoco.mj_forward(built.model, built.data)
    _tune_motors(built, motors, dt)
    _calm_springs(built)
    at = {jm.joint.id: jm.dof[0] for jm in maps}
    built.clutches = clutch.plates(doc, built.model)
    built.losses = [(tid, at[j], arm * lost, float(built.model.dof_frictionloss[at[j]])) for tid, j, arm, lost in losses if j in at]
    return built


def _rings(doc: Document, pid: str, poses: dict[str, np.ndarray], hulls: dict[str, list[np.ndarray]], axle: Joint) -> np.ndarray:
    """Por cada forma, el anillo que barre al girar alrededor del eje: radio menor, radio mayor, altura menor y altura mayor (mm)."""
    axis = np.array(axle.axis, float) / np.linalg.norm(axle.axis)
    side = np.linalg.svd(axis[None])[2][1:]  # dos direcciones perpendiculares al eje
    out = []
    for hull in hulls[doc.parts[pid].geometry]:
        rel = hull @ poses[pid][:3, :3].T + poses[pid][:3, 3] - np.array(axle.origin, float)
        flat, along = rel @ side.T, rel @ axis
        far = np.linalg.norm(flat, axis=1)
        # El radio menor es lo que dista del eje su sombra convexa. Cualquier dirección da una cota segura: se prueban las de sus puntos y 32 más.
        turn = np.linspace(0, 2 * np.pi, 32, endpoint=False)
        ways = np.vstack([flat[far > 1e-9] / far[far > 1e-9, None], np.column_stack([np.cos(turn), np.sin(turn)])])
        out.append((max(0.0, float((ways @ flat.T).min(axis=1).max())), float(far.max()), float(along.min()), float(along.max())))
    return np.array(out).reshape(-1, 4)


def _never_whole(sweeps: dict[str, list[tuple[np.ndarray, np.ndarray]] | None], pids: list[str], one: np.ndarray, two: np.ndarray) -> np.ndarray:
    """Qué parejas de piezas tienen cajas barridas que no se cruzan nunca, mirando la pieza entera."""
    everywhere = (np.full(3, -np.inf), np.full(3, np.inf))
    whole = [everywhere if (s := sweeps[p]) is None else (np.min([lo for lo, _ in s], axis=0), np.max([hi for _, hi in s], axis=0)) for p in pids]
    lo, hi = (np.array([w[k] for w in whole]).reshape(-1, 3) for k in (0, 1))
    return ~((lo[one] - 1e-4 <= hi[two]) & (lo[two] - 1e-4 <= hi[one])).all(axis=1)


def _axles(mech: Mechanism) -> dict[frozenset[int], Joint]:
    """Las parejas de cuerpos que solo giran uno respecto al otro, con su eje: unidas por un giro o por varios sobre la misma línea,
    como los tambores de una caja de cambios."""
    out = {frozenset((mech.body_of[e.joint.parent], mech.body_of[e.joint.child])): e.joint for e in mech.tree if e.joint.type == "revolute"}
    lines: list[tuple[np.ndarray, np.ndarray, Joint, list[tuple[int, int]]]] = []
    for e in mech.tree:
        if e.joint.type != "revolute":
            continue
        axis, origin = np.array(e.joint.axis, float) / np.linalg.norm(e.joint.axis), np.array(e.joint.origin, float)
        ends = (mech.body_of[e.joint.parent], mech.body_of[e.joint.child])
        for way, point, _, edges in lines:
            if np.linalg.norm(np.cross(way, axis)) < 1e-6 and np.linalg.norm(np.cross(origin - point, way)) < 1e-4:
                edges.append(ends)
                break
        else:
            lines.append((axis, origin, e.joint, [ends]))
    for _, _, joint, edges in lines:
        groups: list[set[int]] = []
        for ends in edges:
            joined = [g for g in groups if g & set(ends)]
            groups = [g for g in groups if not g & set(ends)] + [set(ends).union(*joined)]
        for g in groups:
            for pair in itertools.combinations(sorted(g), 2):
                out.setdefault(frozenset(pair), joint)
    return out


def _lathe(points: np.ndarray, triangles: np.ndarray, axis: np.ndarray, origin: np.ndarray) -> np.ndarray:
    """Por cada triángulo de la malla real, el anillo que barre al girar: radio menor, radio mayor, altura menor y altura mayor (mm), sin repetir."""
    rel = points - origin
    along = rel @ axis
    flat = (rel - along[:, None] * axis)[triangles]  # (n, 3 vértices, 3)
    far = np.linalg.norm(flat, axis=2)
    close = np.full(len(triangles), np.inf)
    for i in range(3):  # lo que dista del eje cada lado del triángulo
        a, side = flat[:, i], flat[:, (i + 1) % 3] - flat[:, i]
        t = np.clip(-(a * side).sum(axis=1) / np.maximum((side * side).sum(axis=1), 1e-12), 0, 1)
        close = np.minimum(close, np.linalg.norm(a + t[:, None] * side, axis=1))
    # Si el eje pasa por dentro del triángulo, el radio menor es cero.
    turn = [(np.cross(flat[:, i], flat[:, (i + 1) % 3]) @ axis) for i in range(3)]
    close[np.all([x >= 0 for x in turn], axis=0) | np.all([x <= 0 for x in turn], axis=0)] = 0.0
    high = along[triangles]
    grid = 100.0  # a la centésima y siempre hacia fuera: una pieza de torno queda en unas decenas de anillos
    low, top = np.floor(np.column_stack([close, high.min(axis=1)]) * grid), np.ceil(np.column_stack([far.max(axis=1), high.max(axis=1)]) * grid)
    return np.unique(np.column_stack([low[:, 0], top[:, 0], low[:, 1], top[:, 1]]), axis=0) / grid


def _never_lathe(doc: Document, store: GeometryStore, axles: dict[frozenset[int], Joint], mech: Mechanism, ties: np.ndarray, pids: list[str],
                 poses: dict[str, np.ndarray], one: np.ndarray, two: np.ndarray, done: np.ndarray, check: Callable[[], None]) -> np.ndarray:
    """Qué parejas que solo giran sobre un eje común no se tocan en ninguna vuelta, mirando el perfil de la malla real y no la forma simplificada.
    Discos metidos en un tambor, casquillos, anillos: su holgura es menor que el error de las formas de choque, que los atascarían."""
    out = np.zeros(len(one), bool)
    seen: dict[tuple[str, str], np.ndarray] = {}
    for pair, axle in axles.items():
        if len(pair) != 2:
            continue
        here = np.flatnonzero((ties == min(pair) * len(mech.bodies) + max(pair)) & ~done)
        axis, origin = np.array(axle.axis, float) / np.linalg.norm(axle.axis), np.array(axle.origin, float)
        for t in here.tolist():
            check()
            rings = []
            for pid in (pids[one[t]], pids[two[t]]):
                if (pid, axle.id) not in seen:
                    mesh = solid(store, doc.parts[pid].geometry)
                    seen[pid, axle.id] = _lathe(mesh.vertices @ poses[pid][:3, :3].T + poses[pid][:3, 3], mesh.faces, axis, origin)
                rings.append(seen[pid, axle.id])
            a, b = rings
            out[t] = len(a) * len(b) <= 4_000_000 and bool(_apart_turning(a, b).all())
    return out


def _never_turning(axles: dict[frozenset[int], Joint], mech: Mechanism, ties: np.ndarray, one: np.ndarray, two: np.ndarray,
                   lows: np.ndarray, highs: np.ndarray) -> np.ndarray:
    """Qué parejas unidas por un giro no se tocan en ninguna vuelta, con la esfera que envuelve cada pieza."""
    out = np.zeros(len(one), bool)
    middle, size = (lows + highs) / 2, np.linalg.norm(highs - lows, axis=1) / 2
    for pair, axle in axles.items():
        if len(pair) != 2:
            continue
        here = np.flatnonzero(ties == min(pair) * len(mech.bodies) + max(pair))
        axis = np.array(axle.axis, float) / np.linalg.norm(axle.axis)
        rel = middle - np.array(axle.origin, float)
        along = rel @ axis
        far = np.linalg.norm(rel - along[:, None] * axis, axis=1)
        a, b = one[here], two[here]
        room = size[a] + size[b] + 1.0  # las formas de choque aproximadas pueden sobresalir un poco de la pieza
        out[here] = (np.abs(far[a] - far[b]) > room) | (np.abs(along[a] - along[b]) > room)
    return out


def _apart_turning(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """Qué parejas de formas no se tocan en ninguna vuelta."""
    x, y = a[:, None], b[None]
    return ((x[..., 0] > y[..., 1] + ALWAYS_APART) | (y[..., 0] > x[..., 1] + ALWAYS_APART)
            | (x[..., 2] > y[..., 3] + ALWAYS_APART) | (y[..., 2] > x[..., 3] + ALWAYS_APART))


def _never_meet(a: list[tuple[np.ndarray, np.ndarray]] | None, b: list[tuple[np.ndarray, np.ndarray]] | None) -> np.ndarray | None:
    """Qué parejas de formas tienen cajas barridas que no se cruzan nunca. None si alguna pieza puede ir a cualquier sitio."""
    if a is None or b is None:
        return None
    lo_a, hi_a = (np.array([box[k] for box in a])[:, None] for k in (0, 1))
    lo_b, hi_b = (np.array([box[k] for box in b])[None] for k in (0, 1))
    return ~((lo_a - 1e-4 <= hi_b) & (lo_b - 1e-4 <= hi_a)).all(axis=2)


@dataclass
class Listed:
    """Las parejas de piezas que pueden chocar, por su número. `light` son las que usan la forma lisa (smooth.py)."""

    pids: list[str]
    one: np.ndarray
    two: np.ndarray
    mu: np.ndarray
    light: np.ndarray
    lighter: set[int]  # piezas que llevan además su forma lisa
    sizes: np.ndarray
    slim: np.ndarray
    never: dict[int, np.ndarray]  # parejas de formas que no se tocan nunca, si se sabe de alguna

    def side(self, which: np.ndarray, t: int) -> tuple[str, int, str]:
        """Pieza, cuántas formas pone y cómo empiezan sus nombres."""
        i = int(which[t])
        return (self.pids[i], int(self.slim[i]), "s") if self.light[t] and i in self.lighter else (self.pids[i], int(self.sizes[i]), "")


def _nearby(model: mujoco.MjModel, listed: Listed, count: dict[str, int],
            around: list[tuple[str, int, str, int, float]]) -> nearby.Nearby:
    # Las formas de una pieza van seguidas.
    first = np.array([model.geom(f"{p}/0").id for p in listed.pids], int)
    slim = np.array([model.geom(f"{p}/s0").id if i in listed.lighter else first[i] for i, p in enumerate(listed.pids)], int)
    slots = [i for i in range(model.npair) if model.pair(i).name.startswith("near/")]
    sides = [(np.where(listed.light, slim[w], first[w]), np.where(listed.light, listed.slim[w], listed.sizes[w])) for w in (listed.one, listed.two)]
    at = {p: int(model.geom(f"{p}/0").id) for p in {p for x in around for p in (x[0], x[2])}}
    more = np.array([(at[a], n, at[b], k) for a, n, b, k, _ in around], int).reshape(-1, 4)
    groups = nearby.Groups(*(np.concatenate([x, more[:, i]]) for i, x in enumerate((*sides[0], *sides[1]))),
                           np.concatenate([listed.mu, [x[4] for x in around]]), listed.never)
    return nearby.Nearby(model, slots, (int(model.geom("idle/0").id), int(model.geom("idle/1").id)), groups, rolling=len(listed.one))


def _extra_pairs(doc: Document, extras: Sequence[Extra], count: dict[str, int], fixed: set[str]) -> list[tuple[str, int, str, int, float]]:
    """Con qué puede chocar cada objeto suelto: pieza u objeto, cuántas formas tiene, el objeto, las suyas y el rozamiento."""
    out = []
    for i, x in enumerate(extras):
        out += [(p, n, x.id, len(x.shapes), math.sqrt(_friction(doc, p) * x.friction)) for p, n in count.items() if x.mass > 0 or p not in fixed]
        out += [(o.id, len(o.shapes), x.id, len(x.shapes), math.sqrt(o.friction * x.friction)) for o in extras[:i] if x.mass > 0 or o.mass > 0]
    return out


def _add_extras(spec: mujoco.MjSpec, extras: Sequence[Extra], floor: bool, contact: dict[str, Any], around: list[tuple[str, int, str, int, float]]) -> None:
    """Un cuerpo libre (o fijo) por objeto, con sus choques contra el suelo y contra lo que diga `around`."""
    kinds = {"box": mujoco.mjtGeom.mjGEOM_BOX, "cylinder": mujoco.mjtGeom.mjGEOM_CYLINDER, "sphere": mujoco.mjtGeom.mjGEOM_SPHERE, "hull": mujoco.mjtGeom.mjGEOM_MESH}

    def pair(a: str, b: str, mu: float) -> None:
        item = spec.add_pair(name=f"{a}|{b}", geomname1=a, geomname2=b, **{**contact, "condim": 6})
        item.friction = [mu, mu, *nearby.ROLLING[2:]]

    for x in extras:
        node = spec.worldbody.add_body(name=x.id, pos=(np.array(x.position) * MM).tolist(), quat=wxyz(x.quat))
        if x.mass > 0:
            node.add_freejoint(name=f"free/{x.id}")
        for n, (kind, size, center) in enumerate(x.shapes):
            more: dict[str, Any] = {}
            if kind == "hull":
                mesh = spec.add_mesh(name=f"{x.id}/{n}")
                mesh.uservert = (np.array(size, float) * MM).ravel().tolist()
                more["meshname"] = mesh.name
            else:
                more["size"] = {"box": lambda s: [v / 2 * MM for v in s], "cylinder": lambda s: [s[0] * MM, s[1] / 2 * MM, 0], "sphere": lambda s: [s * MM, 0, 0]}[kind](size)
            node.add_geom(name=f"{x.id}/{n}", type=kinds[kind], pos=(np.array(center, float) * MM).tolist(), contype=0, conaffinity=0,
                          mass=max(x.mass, 1e-6) / len(x.shapes), **more)
            if floor and x.mass > 0:
                pair("floor", f"{x.id}/{n}", x.friction)
    for a, m, b, n, mu in around:
        for i, k in itertools.product(range(m), range(n)):
            pair(f"{a}/{i}", f"{b}/{k}", mu)


def _sleeved(doc: Document, a: str, b: str, poses: dict[str, np.ndarray]) -> bool:
    """¿Una de las dos es un eje metido en un agujero de la otra, con el mismo centro y poca holgura?"""

    def cylinders(pid: str) -> list[tuple[np.ndarray, np.ndarray, float, bool]]:
        m, out = poses[pid], []
        for f in doc.geometries[doc.parts[pid].geometry].faces:
            if f.kind == "cylinder" and f.axis and f.axis_origin and f.radius and f.normal:
                o = np.array(f.axis_origin)
                shaft = float((np.array(f.center) - o) @ np.array(f.normal)) > 0
                out.append((m[:3, :3] @ o + m[:3, 3], m[:3, :3] @ np.array(f.axis), f.radius, shaft))
        return out

    mine, theirs = cylinders(a), cylinders(b)
    for o, d, r, shaft in mine:
        for o2, d2, r2, shaft2 in theirs:
            if shaft == shaft2 or abs(float(d @ d2)) < 0.9999 or np.linalg.norm(np.cross(o2 - o, d)) > 0.1:
                continue
            inner, outer = (r, r2) if shaft else (r2, r)
            if -0.3 <= outer - inner <= max(0.5, 0.1 * inner):
                return True
    return False


def _nested_pairs(b: Built, doc: Document, store: GeometryStore, touching: set[tuple[str, str]]) -> list[int]:
    """Parejas de formas que empiezan en contacto dentro de un mecanismo o clavadas entre sí: harían saltar el ensamble."""
    model, data = b.model, b.data
    off: set[int] = set()
    clash: set[tuple[str, str]] = set()
    parts = [(int(b.geom_part[x]), int(b.geom_part[y])) for x, y in zip(model.pair_geom1, model.pair_geom2, strict=True)]
    where = {(int(x), int(y)): i for i, (x, y) in enumerate(zip(model.pair_geom1, model.pair_geom2, strict=True))}
    segment = np.zeros(6)
    for i, (x, y) in enumerate(parts):
        if min(x, y) < 0 or (b.parts[min(x, y)], b.parts[max(x, y)]) not in touching:
            continue
        if mujoco.mj_geomDistance(model, data, int(model.pair_geom1[i]), int(model.pair_geom2[i]), 2 * NEAR * MM, segment) < NEAR * MM:
            off.add(i)
    sunk: set[str] = set()
    for i in range(data.ncon):
        c = data.contact[i]
        if c.dist >= -0.05 * MM:
            continue
        pa, pb = sorted(int(b.geom_part[g]) for g in c.geom)
        if pa < 0:
            sunk.add(b.parts[pb])
            continue
        pair = where.get((int(c.geom[0]), int(c.geom[1])), where.get((int(c.geom[1]), int(c.geom[0])), -1))
        off.add(pair)
        clash.add((b.parts[pa], b.parts[pb]))
    sunk -= {p for p in sunk if p not in doc.parts}
    if sunk:
        raise A3DError("floor_overlap", f"Estas piezas empiezan por debajo del suelo: {_names(doc, sorted(sunk))}.",
                       hint="Baja el suelo con floor_z o quítalo con floor=false.")
    clash = {c for c in clash if c[0] in doc.parts and c[1] in doc.parts}
    # Guía y carro: si sus formas aproximadas ya empiezan metidas, también se estorbarían en el resto del recorrido. Los lleva su
    # junta, y al final se comprueba con la geometría real que no se atraviesan.
    hinged = {frozenset((b.mech.body_of[j.parent], b.mech.body_of[j.child])) for j in doc.joints.values()}
    led = {(x, y) for x, y in clash if frozenset((b.mech.body_of[x], b.mech.body_of[y])) in hinged}
    b.guided += sorted(led - set(b.guided))
    if led:
        off |= {i for i, (x, y) in enumerate(parts) if min(x, y) >= 0 and (b.parts[min(x, y)], b.parts[max(x, y)]) in led}
    b.ignored = sorted(touching | clash)
    loose = [(x, y) for x, y in sorted(clash)
             if b.mech.component[b.mech.body_of[x]] != b.mech.component[b.mech.body_of[y]]]
    if loose:
        b.notes.append("Estas piezas empiezan metidas una en otra, así que se ignora el contacto en esa zona: "
                       + "; ".join(f"«{doc.parts[x].name}» y «{doc.parts[y].name}»" for x, y in loose[:6]) + ".")
    tight = [(x, y) for x, y in sorted(clash)
             if (x, y) not in loose and (x, y) not in touching and (x, y) not in led]
    if tight:
        b.notes.append("Estas piezas del mismo mecanismo empiezan metidas una en otra y no se empujarán por ahí: "
                       + "; ".join(f"«{doc.parts[x].name}» y «{doc.parts[y].name}»" for x, y in tight[:6]) + ".")
    where_is = lambda p: (doc.parts[p].geometry, *_real_pose(b, p))  # noqa: E731
    b.false_start = {p for x, y in clash if real_gap(store, where_is(x), where_is(y)) > 0 for p in (x, y)}
    return sorted(off - {-1})


def _real_pose(b: Built, pid: str) -> tuple[np.ndarray, np.ndarray]:
    """Giro y posición (mm) de una pieza ahora."""
    i = b.parts.index(pid)
    r = b.data.xmat[b.part_body[i]].reshape(3, 3)
    return r @ rot(b.part_quat[i]), b.data.xpos[b.part_body[i]] / MM + r @ b.part_offset[i]


def moved_inertia(b: Built, full: np.ndarray) -> dict[str, float]:
    """Inercia (o masa) que ve el motor de cada junta en su grado principal, con lo que arrastra por los acoples."""
    at = {jm.joint.id: jm for jm in b.joints}
    own = {k: max(float(full[jm.dof[0], jm.dof[0]]), 1e-9) for k, jm in at.items()}
    unit = lambda k: math.radians(1) if DOFS[at[k].joint.type][0] == "r" else MM  # noqa: E731
    return {k: own[k] + sum(own[o] * (r * unit(o) / unit(k)) ** 2 for o, r in chain(b.mech.doc, k).items() if o in own) for k in own}


def dragged(b: Built, full: np.ndarray, seen: dict[str, float]) -> dict[str, float]:
    """Cuántas veces su propia inercia puede acabar moviendo cada junta cuando le aprieten un embrague. Sin embragues, 1."""
    dof, out = {jm.joint.id: jm.dof[0] for jm in b.joints}, dict.fromkeys(seen, 1.0)
    for c in clutch.clutches(b.mech.doc).values():
        way = clutch.spin(b.mech, c["a"], c["b"], c["name"])
        for jid in way:
            out[jid] = max(out[jid], 1 + sum(float(full[dof[o], dof[o]]) for o in way if o != jid) / seen[jid])
    return out


def _tune_motors(b: Built, motors: dict[str, Motor], dt: float) -> None:
    """Ganancias. Si no se dan, salen de la inercia que ve cada junta, para que el motor sea rígido pero estable."""
    model, data = b.model, b.data
    full = np.zeros((model.nv, model.nv))
    mujoco.mj_fullM(model, data, full)
    omega = pace(dt)
    seen = moved_inertia(b, full)
    at = {jm.joint.id: jm for jm in b.joints}
    unit = lambda k: math.radians(1) if DOFS[at[k].joint.type][0] == "r" else MM  # noqa: E731
    b.steady = Steady(b, full)
    for jm in b.joints:
        if jm.actuator < 0:
            continue
        motor, a = motors[jm.joint.id], jm.actuator
        # Con acoples, el motor empuja la junta del tren que más inercia pone. Es lo mismo con acoples rígidos, y su freno no se aplica a
        # una pieza de gramos que arrastra kilos, que oscilaría. `gear` deja posición, esfuerzo y topes en la medida de su propia junta.
        ways = {jm.joint.id: 1.0} | {o: r * unit(o) / unit(jm.joint.id) for o, r in chain(b.mech.doc, jm.joint.id, rigid=True).items() if o in at and not at[o].ball}
        heavy = max(ways, key=lambda o: full[at[o].dof[0], at[o].dof[0]] * ways[o] ** 2)
        if heavy != jm.joint.id:
            model.actuator_trnid[a, 0] = model.dof_jntid[at[heavy].dof[0]]
            model.actuator_gear[a, 0] = 1 / ways[heavy]
        inertia = seen[jm.joint.id]
        model.actuator_gaintype[a] = mujoco.mjtGain.mjGAIN_FIXED
        model.actuator_biastype[a] = mujoco.mjtBias.mjBIAS_AFFINE
        kp = kv = 0.0
        if motor.kind == "position":
            kp = motor.stiffness if motor.stiffness is not None else inertia * omega**2
            kv = motor.damping if motor.damping is not None else 2 * math.sqrt(kp * inertia)
            model.actuator_gainprm[a, 0] = kp
        elif motor.kind == "velocity":
            kv = motor.damping if motor.damping is not None else inertia * omega * 2
            model.actuator_gainprm[a, 0] = kv
        else:
            model.actuator_gainprm[a, 0] = 1.0
        model.actuator_biasprm[a, :3] = [0, -kp, -kv]
        # Con la rigidez o el freno puestos a mano, se quiere un motor que ceda justo eso.
        if (motor.kind == "position" and motor.stiffness is None) or (motor.kind == "velocity" and motor.damping is None):
            b.steady.add(jm.joint.id, motor.max_force is not None)
