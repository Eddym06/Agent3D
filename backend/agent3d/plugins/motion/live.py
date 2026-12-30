"""Física en vivo: la simulación corre mientras alguien agarra piezas, tira de ellas o acciona juntas.

El cálculo vive en un hilo propio y no toca el documento; motion.live_apply deja las piezas donde están.
Persona e IA usan los mismos comandos: arrastrar con el puntero es motion.live_pull con `seconds: 0` y `hold: true`.
Con alguien mirando va a tiempo real; sin nadie, solo avanza lo que pide cada orden, tan rápido como pueda.

/api/x/motion/live (WebSocket, solo de ida):
    texto    {"type": "start", ...}, {"type": "state", ...} unas 8 veces por segundo y {"type": "end", "reason"}
    binario  f32[12]: t, ritmo, fuerza de la mano (N), quién tira (0 nadie, 1 persona, 2 IA), punto agarrado (mm, 3),
                      adónde lo llevan (mm, 3), 1 si la mano no puede más, reserva
             f32[]: poses x y z qx qy qz qw en mm, en el orden de `parts`
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import math
import threading
import time
import weakref
from collections.abc import AsyncIterator, Callable
from dataclasses import dataclass, field
from typing import Any, Literal, Protocol

import mujoco
import numpy as np
from fastapi import WebSocket, WebSocketDisconnect
from pydantic import Field

from ...core.bus import Context, Params, command
from ...core.errors import A3DError, Cancelled
from ...core.jobs import JobContext
from ...core.models import Actor, Document, Motor, Pose, Vec3
from ...core.project import new_id
from .joints import get_joint, refresh_values
from .kinematics import DOFS, UNIT, Mechanism, chain, limits_of
from .mjc import MM, Built, Coupling, Extra, build, moved_inertia, real_gap
from .shapes import close as close_book
from .shapes import convex_parts, overlap, solid, touching
from .simulate import PHANTOM, _contacts, _pose, _poses, _r, _sample, channels_of
from .smooth import smooth_parts

log = logging.getLogger("agent3d.motion")
STEP = 1e-3  # s
QUIET = 1e-4  # m/s y rad/s: por debajo, durante SETTLE segundos, el conjunto está parado y deja de calcularse
SETTLE = 0.3
TICK = 1 / 60
IDLE = 600.0  # s sin nadie mirando ni dando órdenes antes de cerrarse
HAND = 150.0  # N: lo que tira una mano sin esfuerzo extraordinario
EFFORT = {"r": 5.0, "t": 300.0}  # N·m y N: tope de una junta accionada si su motor no dice otro
SCREW = 1500.0  # N que transmite como mucho una rosca de escena antes de patinar
LINK_STEPS = 5  # pasos de física entre dos llamadas a los acoplamientos
_open: weakref.WeakKeyDictionary[Any, Live] = weakref.WeakKeyDictionary()
_starting: weakref.WeakKeyDictionary[Any, Starting] = weakref.WeakKeyDictionary()  # la que se está preparando
_asked: weakref.WeakKeyDictionary[Any, int] = weakref.WeakKeyDictionary()  # cuántas veces se ha pedido encenderla


@dataclass(eq=False)
class Starting:
    job: JobContext
    replaced: bool = False


@dataclass
class Grip:
    part: str
    body: int
    local: np.ndarray  # punto agarrado en el marco del cuerpo, m
    actor: Actor
    strength: float
    goal: np.ndarray | None = None  # m, en el mundo; None si es una fuerza constante
    force: np.ndarray | None = None  # N
    until: float = math.inf  # s de simulación
    insist: np.ndarray = field(default_factory=lambda: np.zeros(3))  # N que se suman mientras el punto no llega
    applied: float = 0.0
    peak: float = 0.0
    steady: np.ndarray | None = None  # giro (3x3) que la mano intenta conservar en un objeto suelto


@dataclass
class Drive:
    goal: float  # unidades internas
    now: float
    rate: float  # por segundo
    lean: float = 0.0  # lo que se pasa de la meta para apretar de verdad cuando algo la frena


@dataclass
class Snapshot:
    seq: int = 0
    frame: bytes = b""
    state: dict[str, Any] = field(default_factory=dict)


@dataclass
class Meter:
    """Cifra que se lee en vivo, además de las de las juntas."""

    id: str
    kind: str  # joint, speed, effort, contact, pull
    joint: str | None = None
    scale: float = 1.0
    offset: float = 0.0
    a: frozenset[str] = frozenset()
    b: frozenset[str] = frozenset()


class Link(Protocol):
    """Algo de fuera que avanza a la par que la física: lee juntas y les da órdenes. Se llama con `cond` tomado, así que no
    puede tardar ni lanzar excepciones: lo que le falle lo cuenta en su estado."""

    name: str

    def tick(self, live: Live, now: float, until: float) -> None:
        """Está todo en el instante `now` (s de simulación) y la física va a avanzar hasta `until`."""

    def reset(self, live: Live) -> None: ...

    def state(self) -> dict[str, Any]: ...

    def close(self) -> None: ...


@dataclass
class Staging:
    """Lo que se añade a la física: objetos, roscas, cifras, a qué altura está la mesa y acoplamientos con otros programas."""

    scene: str = ""
    extras: list[Extra] = field(default_factory=list)
    couplings: list[Coupling] = field(default_factory=list)
    meters: list[Meter] = field(default_factory=list)
    floor: float | None = None  # mm
    links: list[Link] = field(default_factory=list)


def _place_key(doc: Document) -> str:
    """Si esto cambia, lo que se ve en vivo ya no corresponde al documento."""
    parts = [(p.id, p.geometry, p.home.model_dump(), p.pose.model_dump(), p.density, p.material) for p in doc.parts.values()]
    return json.dumps([parts, [j.model_dump(exclude={"name"}) for j in doc.joints.values()]], sort_keys=True)


class Live:
    def __init__(self, app: Any, doc: Document, built: Built, notes: list[str], active: dict[str, Motor],
                 staging: Staging | None = None) -> None:
        self.staging = staging
        self.names = {**{p.id: p.name for p in doc.parts.values()}, **{x.id: x.name for x in (staging.extras if staging else [])}}
        m = built.model
        self.screws = [(i, (int(m.jnt_qposadr[m.eq_obj1id[i]]), int(m.jnt_qposadr[m.eq_obj2id[i]]))) for i in range(m.neq) if m.eq_type[i] == mujoco.mjtEq.mjEQ_JOINT]
        self.meters = {m.id: 0.0 for m in staging.meters} if staging else {}
        self.on: set[str] = set()  # botones de la escena que están accionados
        self.links = staging.links if staging else []
        self.cycle: Any = None  # el movimiento seguido de una demo (scenes.demo.Cycle)
        self.led: dict[str, str] = {}  # juntas que mueve un acoplamiento, y su nombre
        self.beat = 0
        self.calm = 0.0  # segundos que lleva todo quieto
        self.still: bytes | None = None  # con qué órdenes se quedó quieto; mientras no cambien, no hay nada que calcular
        self.resting: dict[tuple[int, int], float] = {}  # contactos de lo que está dormido: siguen apoyados aunque no se calculen
        # Lo que se queda quieto se duerme hasta que algo lo toca. Una cifra de contacto necesita la fuerza de verdad en todo momento.
        if not any(x.kind == "contact" for x in (staging.meters if staging else [])):
            m.opt.enableflags |= int(mujoco.mjtEnableBit.mjENBL_SLEEP)
        self.app, self.doc, self.b, self.notes, self.active = app, doc, built, notes, active
        self.id = new_id("live")
        self.project, self.known, self.key = app.project, app.project.document, _place_key(doc)
        self.outdated = _place_key(self.known) != self.key  # Otra IA cambió algo mientras se preparaba
        self.cond = threading.Condition(threading.RLock())
        self.viewers = 0
        self.paused = False
        self.ended: str | None = None
        self.turn_asked = 0  # qué petición de encendido fue: una más vieja que acabe tarde no la sustituye
        self.applying = False  # las piezas se están dejando como en vivo: el cambio de diseño es suyo
        self.broken: str | None = None
        self.grips: dict[Actor, Grip] = {}
        self.drives: dict[str, Drive] = {}
        self.busy_until = 0.0
        self.rate = 1.0
        self.touched = time.monotonic()
        self.snap = Snapshot()
        self.pairs: dict[tuple[int, int], dict[str, float]] = {}
        self.real: set[tuple[int, int]] = set()
        self.passed: dict[tuple[str, str], float] = {}
        self.depth: dict[tuple[str, str], float] = {}
        self.turn = 0
        self.channels = channels_of(built)
        self.now = np.zeros(len(self.channels))
        self.index = {p: i for i, p in enumerate(built.parts)}
        self.jm = {j.joint.id: j for j in built.joints}
        self.gains = self._gains()
        self.home = built.data.qpos.copy()
        self._arm()
        self._publish()
        self.thread = threading.Thread(target=self._loop, name="agent3d-live", daemon=True)
        self.thread.start()

    # --- Motores ----------------------------------------------------------------------------

    def _gains(self) -> dict[str, tuple[float, float]]:
        m, d = self.b.model, self.b.data
        full = np.zeros((m.nv, m.nv))
        mujoco.mj_fullM(m, d, full)
        omega = min(150.0, 0.15 / STEP)
        return {jid: (inertia * omega**2, 2 * inertia * omega) for jid, inertia in moved_inertia(self.b, full).items() if jid in self.jm}

    def _unit(self, jid: str) -> float:
        return math.radians(1) if DOFS[self.jm[jid].joint.type][0] == "r" else MM

    def _mute(self, jid: str) -> None:
        a = self.jm[jid].actuator
        self.b.model.actuator_gainprm[a, 0] = 0
        self.b.model.actuator_biasprm[a, :3] = 0
        self.b.steady.drop(jid)
        self.b.data.ctrl[a] = 0
        self.drives.pop(jid, None)

    def _hold(self, jid: str, goal: float, seconds: float, effort: float) -> None:
        m, d, jm = self.b.model, self.b.data, self.jm[jid]
        kp, kv = self.gains[jid]
        a, value = jm.actuator, float(d.qpos[jm.qpos[0]])
        m.actuator_gaintype[a], m.actuator_biastype[a] = mujoco.mjtGain.mjGAIN_FIXED, mujoco.mjtBias.mjBIAS_AFFINE
        m.actuator_gainprm[a, 0] = kp
        m.actuator_biasprm[a, 1:3] = [-kp, -kv]  # El primero lo lleva `steady`: si ya aguantaba una carga, la sigue aguantando
        self.b.steady.add(jid, effort < 1e8)
        m.actuator_forcelimited[a], m.actuator_forcerange[a] = 1, [-effort, effort]
        old = self.drives.get(jid)
        old = old if old and math.isfinite(old.goal) else None
        start = old.now if old else value
        self.drives[jid] = Drive(goal, start, abs(goal - start) / max(seconds, 0.05) + 1e-9)

    def lead(self, link: Link, jid: str, value: float, speed: float, effort: float) -> None:
        """Un acoplamiento lleva una junta hacia `value` (grados o mm) sin pasar de esa velocidad (por segundo) ni de ese esfuerzo."""
        self._hold(jid, value * self._unit(jid), 1.0, effort)
        self.b.steady.drop(jid)  # Quien lleva la junta ya trae su modelo de motor, con lo que gasta
        self.b.model.actuator_biasprm[self.jm[jid].actuator, 0] = 0
        self.drives[jid].rate = speed * self._unit(jid)
        self.led[jid] = link.name

    def feel(self, jid: str) -> tuple[float, float]:
        """Dónde está una junta (grados o mm) y qué esfuerzo hace su motor (N·m o N)."""
        jm = self.jm[jid]
        return float(self.b.data.qpos[jm.qpos[0]]) / self._unit(jid), float(self.b.data.actuator_force[jm.actuator])

    def pace(self, jid: str) -> float:
        """A qué velocidad va una junta, en unidades internas por segundo."""
        return float(self.b.data.qvel[self.jm[jid].dof[0]])

    def spin(self, jid: str, speed: float, effort: float, slope: float | None = None) -> None:
        """Gira o avanza sin parar a una velocidad (unidades internas por segundo), con el esfuerzo limitado. `slope`: cuánto
        esfuerzo pierde por cada unidad de velocidad; sin él, el que mejor la mantiene."""
        m, a, kv = self.b.model, self.jm[jid].actuator, self.gains[jid][1] if slope is None else slope
        self._mute(jid)
        m.actuator_gaintype[a], m.actuator_biastype[a] = mujoco.mjtGain.mjGAIN_FIXED, mujoco.mjtBias.mjBIAS_AFFINE
        m.actuator_gainprm[a, 0] = kv
        m.actuator_biasprm[a, :3] = [0, 0, -kv]
        if slope is None:
            self.b.steady.add(jid, effort < 1e8)
        m.actuator_forcelimited[a], m.actuator_forcerange[a] = 1, [-effort, effort]
        self.b.data.ctrl[a] = speed

    def _arm(self) -> None:
        """Al empezar solo trabajan los motores que la persona dejó activados en sus juntas."""
        for jid, jm in self.jm.items():
            if jm.actuator < 0:
                continue
            self._mute(jid)
            motor = self.active.get(jid)
            if motor is None:
                continue
            unit = self._unit(jid)
            effort = motor.max_force or 1e9
            if motor.kind == "position":
                self._hold(jid, motor.target * unit, 0.4, effort)
                continue
            m, a, kv = self.b.model, jm.actuator, self.gains[jid][1] if motor.damping is None else motor.damping
            speed = motor.kind == "velocity"
            m.actuator_gainprm[a, 0] = kv if speed else 1.0
            m.actuator_biasprm[a, :3] = [0, 0, -kv if speed else 0]
            m.actuator_forcelimited[a], m.actuator_forcerange[a] = 1, [-effort, effort]
            self.b.data.ctrl[a] = motor.target * (unit if speed else 1.0)
            if speed and motor.damping is None:
                self.b.steady.add(jid, effort < 1e8)

    # --- Bucle ------------------------------------------------------------------------------

    def _loop(self) -> None:
        due = time.perf_counter()
        try:
            while self.ended is None:
                with self.cond:
                    self._check_document()
                    if self.ended is not None:
                        break
                    t = float(self.b.data.time)
                    work = t < self.busy_until - 1e-9
                    if self.paused or self.broken or not (self.viewers or work):
                        if not self.viewers and time.monotonic() - self.touched > IDLE:
                            self.end("idle")
                            break
                        self.cond.wait(0.1 if self.viewers else 0.5)
                        due = time.perf_counter()
                        continue
                    begun = time.perf_counter()
                    self._go(max(1, round(TICK / STEP)))
                    self._publish()
                    spent = time.perf_counter() - begun
                    watched = self.viewers > 0
                    self.cond.notify_all()
                if watched:
                    self.rate += (min(1.0, TICK / max(spent, 1e-6)) - self.rate) * 0.1
                    due += TICK
                    late = time.perf_counter() - due
                    if late > 0.1:
                        due = time.perf_counter()  # Va a cámara lenta antes que acumular retraso.
                    # Siempre se suelta un instante: si no, una orden no llegaría a entrar.
                    time.sleep(max(0.0005, -late))
        except Exception:
            log.exception("La física en vivo se detuvo")
            self.end("error")

    def _check_document(self) -> None:
        if self.app.project is not self.project:
            self.end("project")
        elif self.app.project.document is not self.known:
            self.known = self.app.project.document
            if _place_key(self.known) != self.key:
                if self.project.shared:
                    self.outdated = True  # Con varias IA, el cambio de una no apaga la prueba de otra: sigue con el diseño con que empezó
                else:
                    self.end("applied" if self.applying else "changed")

    def end(self, reason: str) -> None:
        with self.cond:
            if self.ended is None:
                self.ended = reason
                for link in self.links:
                    link.close()
                self.cond.notify_all()
                self.app.hub.publish("motion.live", {"live": None, "reason": reason})
                # Cada sesión reserva 256 MB para MuJoCo: cerrada, no puede quedarse en el registro.
                if _open.get(self.app) is self:
                    del _open[self.app]

    def _orders(self) -> bytes:
        """Todo lo que puede poner en marcha algo parado."""
        m, d = self.b.model, self.b.data
        goals = np.array([(self.jm[j].actuator, x.goal, x.now) for j, x in self.drives.items()], float)
        return b"".join(x.tobytes() for x in (goals, d.qpos, d.ctrl, m.actuator_gainprm, m.actuator_biasprm, m.actuator_forcerange, m.eq_data))

    def _go(self, steps: int) -> None:
        """Avanza el tiempo. Si nada se mueve y nadie ha pedido nada, solo pasa el reloj."""
        d = self.b.data
        if self.cycle is not None:
            self.cycle.tick(self)
        if self.still is not None:
            if not self.grips and self._orders() == self.still:
                self.beat += steps
                d.time += steps * STEP
                self._lean_on(float(d.time))
                return
            self.still, self.calm = None, 0.0
        before = d.ctrl.copy()
        self._advance(steps)
        d = self.b.data
        self._lean_on(float(d.time))
        # Un motor de velocidad o un acoplamiento pueden cambiar de idea en cualquier momento: con ellos no se para nunca.
        held = {self.jm[j].actuator for j in self.drives}
        busy = self.broken or self.grips or self.links or any(v and a not in held for a, v in enumerate(d.ctrl.tolist()))
        busy = busy or any(x.now != x.goal for x in self.drives.values()) or np.abs(d.ctrl - before).max(initial=0) > 1e-7
        self.calm = 0.0 if busy or np.abs(d.qvel).max(initial=0) > QUIET else self.calm + steps * STEP
        if self.calm > SETTLE:
            self.still = self._orders()

    def _lean_on(self, t: float) -> None:
        """Lo dormido sigue apoyado donde estaba, aunque el cálculo ya no lo repase."""
        b, d = self.b, self.b.data
        awake = lambda i: i >= 0 and int(d.body_awake[b.part_body[i]]) == int(mujoco.mjtSleepState.mjS_AWAKE)  # noqa: E731
        for key in list(self.resting):
            if self.still is None and any(awake(i) for i in key):
                del self.resting[key]
            else:
                f = self.resting[key]
                c = self.pairs.setdefault(key, {"peak": f, "at": t, "first": t, "last": t, "steps": 1, "sum": f})
                c["last"] = t
        for key, c in self.pairs.items():
            if "false" not in c and key not in self.resting and t - c["last"] < 2 * STEP and c["steps"]:
                self.resting[key] = c["sum"] / c["steps"]

    def _advance(self, steps: int) -> None:
        m, d = self.b.model, self.b.data
        for _ in range(steps):
            if self.links and self.beat % LINK_STEPS == 0:
                for link in self.links:
                    link.tick(self, self.beat * STEP, (self.beat + LINK_STEPS) * STEP)
            self.beat += 1
            for jid, x in self.drives.items():
                x.now += float(np.clip(x.goal - x.now, -x.rate * STEP, x.rate * STEP))
                jm = self.jm[jid]
                m_kp, top, now = float(m.actuator_gainprm[jm.actuator, 0]), float(m.actuator_forcerange[jm.actuator, 1]), float(d.qpos[jm.qpos[0]])
                if m_kp > 0 and x.now == x.goal:  # Ha llegado el mando pero no la junta: aprieta hasta su tope.
                    reach = 1.05 * top / m_kp
                    x.lean = float(np.clip(x.lean + (x.goal - now) * 12 * STEP, -reach, reach))
                d.ctrl[jm.actuator] = x.now + x.lean
            d.xfrc_applied[:] = 0
            for who, g in list(self.grips.items()):
                if d.time >= g.until - 1e-9:
                    del self.grips[who]
                    continue
                self._tug(g)
            try:
                self.b.step()
            except A3DError as exc:  # demasiadas piezas amontonadas de golpe
                self.broken = exc.message
                self.grips.clear()
                return
            m, d = self.b.model, self.b.data
            if m.neq:
                self._slip()
            if d.ncon:
                _contacts(self.b, self.pairs, float(d.time))
            if not np.isfinite(d.qacc).all() or np.abs(d.cvel[1:, 3:]).max(initial=0) > 1e3 or np.abs(d.xpos).max() > 1e3:
                self.broken = "Alguna pieza salió despedida o el cálculo dejó de ser estable."
                self.grips.clear()
                return
        self._doubt()

    def _slip(self) -> None:
        """Una rosca multiplica la fuerza de la palanca por cientos; sin tope, un tirón corriente haría atravesarse las piezas. Pasado SCREW, patina."""
        m, d = self.b.model, self.b.data
        for i, at in self.screws:
            row = np.flatnonzero((d.efc_type[:d.ne] == mujoco.mjtConstraint.mjCNSTR_EQUALITY) & (d.efc_id[:d.ne] == i))
            slide = m.jnt_type[m.eq_obj2id[i]] == mujoco.mjtJoint.mjJNT_SLIDE and m.jnt_type[m.eq_obj1id[i]] == mujoco.mjtJoint.mjJNT_HINGE
            scale = abs(float(m.eq_data[i, 1])) if slide else 1.0  # par en el giro -> fuerza en la corredera
            if len(row) and abs(d.efc_force[row[0]]) * scale > SCREW:
                m.eq_data[i, 0] = d.qpos[at[0]] - m.qpos0[at[0]] - m.eq_data[i, 1] * (d.qpos[at[1]] - m.qpos0[at[1]])

    def _point(self, g: Grip) -> np.ndarray:
        d = self.b.data
        return d.xpos[g.body] + d.xmat[g.body].reshape(3, 3) @ g.local

    def _tug(self, g: Grip) -> None:
        """Un muelle crítico entre la mano y el punto agarrado, con la fuerza limitada: firme, pero sin sacudidas."""
        m, d = self.b.model, self.b.data
        point = self._point(g)
        if g.force is not None:
            push = g.force
        else:
            jac = np.zeros((3, m.nv))
            mujoco.mj_jac(m, d, jac, None, point, g.body)
            half = np.zeros((3, m.nv))
            mujoco.mj_solveM(m, d, half, jac)
            ease = float(np.linalg.eigvalsh(jac @ half.T)[-1])
            if ease < 1e-9:
                return
            mass = 1 / ease
            omega = float(np.clip(math.sqrt(4000.0 / mass), 40.0, 250.0))
            # Si algo la retiene, la mano va apretando hasta su tope; con el muelle solo, de una pieza ligera apenas tiraría.
            g.insist += 0.05 * mass * omega**3 * (g.goal - point) * STEP
            g.insist *= min(1.0, g.strength / max(float(np.linalg.norm(g.insist)), 1e-9))
            push = mass * (omega**2 * (g.goal - point) - 2 * omega * (jac @ d.qvel)) + g.insist
        size = float(np.linalg.norm(push))
        if size > g.strength:
            push, size = push * (g.strength / size), g.strength
        g.applied, g.peak = size, max(g.peak, size)
        d.xfrc_applied[g.body, :3] += push
        d.xfrc_applied[g.body, 3:] += np.cross(point - d.xipos[g.body], push)
        if m.body_dofnum[g.body] == 6:  # Suelta en el aire, una pieza colgada de un dedo no debe quedarse girando.
            turn = d.xmat[g.body].reshape(3, 3)
            spin = turn @ d.qvel[m.body_dofadr[g.body] + 3: m.body_dofadr[g.body] + 6]
            mean = float(m.body_inertia[g.body].mean())
            if g.steady is None:
                d.xfrc_applied[g.body, 3:] -= 15 * mean * spin
            else:  # Con los dedos alrededor, además, casi no gira: un muelle de muñeca con el par limitado.
                off = g.steady @ turn.T
                lean = np.array([off[2, 1] - off[1, 2], off[0, 2] - off[2, 0], off[1, 0] - off[0, 1]]) / 2
                twist = mean * (30.0**2 * lean - 2 * 30.0 * spin)
                d.xfrc_applied[g.body, 3:] += twist * min(1.0, 2.5 / max(float(np.linalg.norm(twist)), 1e-9))

    def _doubt(self) -> None:
        """Contrasta con la geometría real los choques aproximados y los contactos que guía una junta."""
        b, geo = self.b, self.project.geometry
        for (x, y), c in self.pairs.items():
            if x < 0 or y >= len(self.doc.parts) or (x, y) in self.real or "pose" not in c:
                continue
            a, k = b.parts[x], b.parts[y]
            if b.mech.component[b.mech.body_of[a]] != b.mech.component[b.mech.body_of[k]]:
                self.real.add((x, y))
                continue
            pa, pb = c["pose"]  # type: ignore[index]
            if real_gap(geo, (self.doc.parts[a].geometry, *pa), (self.doc.parts[k].geometry, *pb)) > PHANTOM:
                m = b.model
                if b.near is not None:
                    b.near.forget(b.data, *(int(np.flatnonzero(b.geom_part == i)[0]) for i in (x, y)))
                for i in range(m.npair) if b.near is None else ():
                    if {int(b.geom_part[m.pair_geom1[i]]), int(b.geom_part[m.pair_geom2[i]])} == {x, y}:
                        m.pair_gap[i] = 1e3  # Nunca llega a contar como contacto.
                c["false"] = 1.0
            self.real.add((x, y))
        self.turn += 1
        if not b.guided or self.turn % 6:
            return
        pair = b.guided[(self.turn // 6) % len(b.guided)]
        if pair in self.passed:
            return
        placed = [(self.doc.parts[p].geometry, *_pose(b, self.index[p])) for p in pair]
        found = overlap(geo, *placed) if touching(geo, *placed) else None
        depth = found[1] if found else 0.0
        if depth > self.depth.setdefault(pair, depth) + PHANTOM:
            self.passed[pair] = float(b.data.time)

    # --- Lo que se ve -----------------------------------------------------------------------

    def _publish(self) -> None:
        b, d = self.b, self.b.data
        seq = self.snap.seq + 1
        g = next(iter(self.grips.values()), None)
        who = 0.0 if g is None else 2.0 if g.actor == "agent" else 1.0
        at = self._point(g) / MM if g else np.zeros(3)
        goal = at if g is None else g.goal / MM if g.goal is not None else at + g.force  # Una fuerza se dibuja a 1 mm por N
        head = np.array([d.time, self.rate, g.applied if g else 0, who, *at, *goal, g is not None and g.goal is not None and g.applied >= g.strength * 0.999, 0], "<f4")
        frame = head.tobytes() + _poses(b).astype("<f4").tobytes()
        state = self.snap.state
        if seq % 8 == 1 or self.paused or self.broken:
            state = self.state()
        self.snap = Snapshot(seq, frame, state)

    def state(self) -> dict[str, Any]:
        b, d = self.b, self.b.data
        if self.broken is None:
            mujoco.mj_rnePostConstraint(b.model, d)
            _sample(b, d.qpos, d.qvel, self.now)
        col = {(c["joint"], c["key"]): i for i, c in enumerate(self.channels)}
        joints = []
        for jid, jm in self.jm.items():
            kinds = "r" if jm.ball else DOFS[jm.joint.type]
            item: dict[str, Any] = {"id": jid, "name": self.doc.joints[jid].name, "value": _r(self.now[col[jid, "value"]]), "unit": UNIT[kinds[0]],
                                    "force_N": _r(self.now[col[jid, "force"]]), "torque_Nm": _r(self.now[col[jid, "torque"]])}
            if jid in self.drives:
                top = float(b.model.actuator_forcerange[jm.actuator, 1])
                item |= {"goal": _r(self.drives[jid].goal / self._unit(jid)), "motor": _r(d.actuator_force[jm.actuator]),
                         "saturated": bool(abs(d.actuator_force[jm.actuator]) >= top * 0.999)}
            joints.append(item)
        now = float(d.time)
        name = lambda i: "Suelo" if i < 0 else self.names[b.parts[i]]  # noqa: E731
        touching_now = sorted(((k, c) for k, c in self.pairs.items() if now - c["last"] < 0.05 and "false" not in c), key=lambda kc: -kc[1]["peak"])
        out: dict[str, Any] = {
            "live": self.id, "time_s": _r(now), "paused": self.paused, **({"outdated": "El diseño cambió después de encender: esta prueba sigue con el de antes."} if self.outdated else {}), "joints": joints,
            "contacts": [{"a": None if x < 0 else b.parts[x], "b": b.parts[y], "names": [name(x), name(y)], "peak_force_N": _r(c["peak"])}
                         for (x, y), c in touching_now[:8]],
            "pulling": [{"part": g.part, "actor": g.actor, "force_N": _r(g.applied), "peak_force_N": _r(g.peak),
                         "at_limit": g.applied >= g.strength * 0.999} for g in self.grips.values()],
            "passed_through": [{"a": a, "b": c, "names": [self.doc.parts[a].name, self.doc.parts[c].name], "first_s": _r(t)}
                               for (a, c), t in self.passed.items()],
        }
        if self.broken:
            out["broken"] = self.broken
        if self.staging and self.staging.scene:
            out |= {"meters": self._read(), "on": sorted(self.on), "playing": self.cycle is not None and self.cycle.playing}
        if self.links:
            out["links"] = {link.name: link.state() for link in self.links}
        return out

    def _read(self) -> dict[str, float]:
        """Cifras de la escena, algo suavizadas para que se puedan leer."""
        b, d = self.b, self.b.data
        for m in self.staging.meters if self.staging else []:
            v = 0.0
            if m.kind == "contact":
                for i in range(d.ncon):
                    c = d.contact[i]
                    if c.efc_address < 0:
                        continue
                    x, y = (b.parts[k] if k >= 0 else "" for k in (int(b.geom_part[g]) for g in c.geom))
                    if (x in m.a and y in m.b) or (x in m.b and y in m.a):
                        v += max(float(d.efc_force[c.efc_address]), 0.0)
            elif m.kind == "pull":
                v = max((g.applied for g in self.grips.values()), default=0.0)
            elif m.joint in self.jm:
                jm = self.jm[m.joint]
                unit = self._unit(m.joint)
                if m.kind == "effort":
                    v = abs(float(d.actuator_force[jm.actuator])) if jm.actuator >= 0 else 0.0
                else:
                    v = float(d.qvel[jm.dof[0]] if m.kind == "speed" else d.qpos[jm.qpos[0]]) / unit
                v = v * m.scale + m.offset
            old = self.meters[m.id]
            self.meters[m.id] = v if m.kind == "joint" or abs(v - old) > 0.5 * max(abs(v), abs(old)) else old + (v - old) * 0.35
        return {k: _r(v) for k, v in self.meters.items()}

    def start_info(self) -> dict[str, Any]:
        joints = []
        for jid, jm in self.jm.items():
            if jm.actuator < 0:
                continue
            j = jm.joint
            lim = limits_of(j)[0]
            joints.append({"id": jid, "name": self.doc.joints[jid].name, "unit": UNIT[DOFS[j.type][0]],
                           "lower": lim.lower if lim else None, "upper": lim.upper if lim else None})
        return {"live": self.id, "parts": self.b.parts, "joints": joints,
                "fixed": [p for p, b in zip(self.b.parts, self.b.part_body, strict=True) if b == 0 or self.b.model.body_dofnum[b] == 0 and self.b.model.body_parentid[b] == 0],
                "notes": self.notes, "scene": self.staging.scene or None if self.staging else None,
                "contact_error_mm": self.b.contact_error_mm, "approximate_contacts": self.b.approximate_contacts}

    # --- Órdenes ----------------------------------------------------------------------------

    def order(self, fn: Callable[[], Any], seconds: float = 0.0) -> dict[str, Any]:
        """Aplica una orden y, si pide tiempo, espera a que ese tiempo pase en la simulación."""
        with self.cond:
            if self.ended is not None:
                raise _closed()
            if self.broken and seconds:
                raise A3DError("live_broken", self.broken, hint="Vuelve a empezar con motion.live_control y action=reset.")
            self.touched = time.monotonic()
            if seconds > 0:
                self.paused = False
                self.pairs.clear()
            before = _poses(self.b)
            fn()
            if seconds <= 0:
                self._publish()
                self.cond.notify_all()
                return {}
            goal = float(self.b.data.time) + seconds
            self.busy_until = max(self.busy_until, goal)
            self.cond.notify_all()
            limit = time.monotonic() + 20 + 30 * seconds
            while self.b.data.time < goal - 1e-9 and self.ended is None and self.broken is None and not self.paused:
                self.cond.wait(0.5)
                if time.monotonic() > limit:
                    raise A3DError("live_slow", "El conjunto es demasiado pesado para calcularlo en vivo.", hint="Usa motion.simulate.")
            if self.ended is not None:
                raise _closed()
            after = _poses(self.b)
            moved = [{"part": p, "name": self.names[p], "moved_mm": _r(np.linalg.norm(after[i, :3] - before[i, :3])),
                      "turned_deg": _r(2 * math.degrees(math.acos(min(1.0, abs(float(before[i, 3:] @ after[i, 3:]))))))}
                     for i, p in enumerate(self.b.parts)]
            moved = sorted((x for x in moved if x["moved_mm"] > 0.05 or x["turned_deg"] > 0.05), key=lambda x: -x["moved_mm"])
            return {**self.state(), "moved": moved[:20], "moved_total": len(moved)}

    def grab(self, part: str, actor: Actor, point: Vec3 | None, to: Vec3 | None, by: Vec3 | None, force: Vec3 | None,
             strength: float, seconds: float, hold: bool, steady: bool = False) -> None:
        i = self.index[part]
        body = int(self.b.part_body[i])
        if body == 0 or (self.b.model.body_parentid[body] == 0 and self.b.model.body_dofnum[body] == 0):
            raise A3DError("part_fixed", f"«{self.names[part]}» está fija al suelo: no se puede tirar de ella.",
                           hint="Tira de una pieza que se mueva.")
        d = self.b.data
        r, base = d.xmat[body].reshape(3, 3), d.xpos[body]
        old = self.grips.get(actor)
        if old and old.part == part and point is None:
            g = old
        else:
            if point is None and part not in self.doc.parts:
                where = d.xipos[body].copy()
            elif point is None:
                gr, gp = _pose(self.b, i)
                where = (gr @ solid(self.project.geometry, self.doc.parts[part].geometry).com + gp) * MM
            else:
                where = np.array(point, float) * MM
            g = Grip(part, body, r.T @ (where - base), actor, strength, steady=r.copy() if steady else None)
        g.strength, g.force, g.goal = strength, None, None
        if force is not None:
            g.force = np.array(force, float)
            g.strength = max(strength, float(np.linalg.norm(g.force)))
        else:
            g.goal = np.array(to, float) * MM if to is not None else self._point(g) + np.array(by or (0, 0, 0), float) * MM
        g.until = math.inf if hold else float(d.time) + seconds
        self.grips = {**{k: v for k, v in self.grips.items() if k != actor}, actor: g}
        if part not in self.doc.parts:
            return
        # Mandar sobre una pieza suelta el accionamiento manual de su propio mecanismo, no el de los demás ni los motores del proyecto.
        mine = self.b.mech.component[self.b.mech.body_of[part]]
        for jid in list(self.drives):
            if jid not in self.active and jid not in self.led and self.b.mech.component[self.b.mech.body_of[self.jm[jid].joint.child]] == mine and mine != 0:
                self._mute(jid)

    def reset(self) -> None:
        d = self.b.data
        mujoco.mj_resetData(self.b.model, d)
        for i, _ in self.screws:
            self.b.model.eq_data[i, 0] = 0
        d.qpos[:] = self.home
        self.grips.clear()
        self.drives.clear()
        self.pairs.clear()
        self.passed.clear()
        self.on.clear()
        self.led.clear()
        self.resting.clear()
        self.cycle = None
        self.broken, self.busy_until, self.beat, self.still, self.calm = None, 0.0, 0, None, 0.0
        self._arm()
        mujoco.mj_forward(self.b.model, d)
        for link in self.links:
            link.reset(self)


def _closed() -> A3DError:
    return A3DError("live_closed", "No hay física en vivo en marcha.", status=409, hint="Empieza con motion.live_start.")


def current(app: Any) -> Live:
    live = _open.get(app)
    if live is None or live.ended is not None:
        raise _closed()
    return live


class StartParams(Params):
    gravity: bool = True
    floor: bool = Field(True, description="Suelo horizontal con fricción, bajo la pieza más baja o en 0")
    motors: bool = Field(True, description="Usar los motores activados de las juntas")
    anchors: list[str] = Field([], description="Piezas clavadas en el sitio, sin crear juntas")
    draft: bool = Field(False, description="Formas de choque simplificadas: más fluido y menos exacto")


LIVE_BENCHES = ("motion", "electronics", "demo")  # pantallas que enseñan la física en vivo


@command("motion.live_start", "Probar en vivo", kind="control", job=True, targets=lambda p: p.anchors, examples=[{}, {"anchors": ["p_base"]}])
def live_start(ctx: Context, p: StartParams) -> dict[str, Any]:
    """Arranca la física en vivo desde la posición actual: el conjunto queda «encendido» y se le puede tirar de las piezas
    (motion.live_pull) o accionar sus juntas (motion.live_drive) y ver qué pasa, sin planear antes toda la simulación.
    Úsala para explorar: si algo agarra, se cae, se atasca o vuelve a su sitio. Para medir un pico, guardar gráficas o comparar,
    usa motion.simulate. El documento no cambia y se cierra sola si se edita el diseño. Sin nadie mirando, el tiempo solo avanza
    con tus órdenes. Es una estimación con cuerpos rígidos: nada se dobla ni se rompe, así que no demuestra resistencia."""
    return launch(ctx, p)


def launch(ctx: Context, p: StartParams, stage: Callable[[Document], Staging] | None = None) -> dict[str, Any]:
    """Monta el modelo y lo pone en marcha. `stage` añade los objetos de una escena de demostración.
    Solo se prepara una a la vez: pedir otra detiene la anterior, que si no ocuparía un hueco de trabajo para nada."""
    app, this = ctx.app, Starting(ctx.job)
    with app.bus.lock:
        mine = _asked[app] = _asked.get(app, 0) + 1
        if before := _starting.get(app):
            before.replaced = True
            before.job._cancel.set()
        _starting[app] = this
    try:
        return _launch(ctx, p, stage, mine)
    except Cancelled:
        if this.replaced:
            raise _replaced() from None
        raise
    finally:
        with app.bus.lock:
            if _starting.get(app) is this:
                del _starting[app]


def _replaced() -> A3DError:
    return A3DError("live_replaced", "Mientras se preparaba se encendió otra física en vivo, que es la que sigue.", status=409,
                    hint="Usa la que está en marcha o enciéndela otra vez.")


def _launch(ctx: Context, p: StartParams, stage: Callable[[Document], Staging] | None, mine: int) -> dict[str, Any]:
    from .run import ROUGH, _lowest

    doc, store, job, app = ctx.doc, ctx.geometry, ctx.job, ctx.app
    project = app.project
    staging = stage(doc) if stage else None
    linked = bool(staging and staging.links)  # Un acoplamiento tiene sentido aunque no haya nada que mover.
    if not doc.parts and not linked:
        raise A3DError("nothing_to_simulate", "No hay piezas que simular.", hint="Importa un STEP primero.")
    for pid in p.anchors:
        ctx.part(pid)
    job.progress(None, "Preparando formas de choque")
    hulls = convex_parts(app.jobs, store, [x.geometry for x in doc.parts.values()], draft=p.draft, job=job,
                         names={x.geometry: x.name for x in reversed(doc.parts.values())})
    job.progress(None, "Montando el modelo físico")
    mech = Mechanism.build(doc, anchors=p.anchors)
    locked = {k.id for k in mech.locked}
    # Todas las juntas llevan un motor dormido, para poder accionarlas sin volver a montar el modelo.
    motors = {j.id: Motor() for j in doc.joints.values() if j.type not in ("fixed", "ball") and j.id not in locked}
    active = {j.id: j.motor for j in doc.joints.values() if p.motors and j.id in motors and j.motor and j.motor.enabled}
    floor = min(0.0, _lowest(doc, store)) if p.floor else None
    if staging and staging.floor is not None:
        floor = staging.floor
    plains = {} if p.draft else smooth_parts(app.jobs, store, [x.geometry for x in doc.parts.values()], job)
    make = lambda: build(doc, store, hulls, dt=STEP, gravity=(0, 0, -9.81 if p.gravity else 0), floor=floor, anchors=p.anchors, motors=motors, check=job.check, plains=plains,  # noqa: E731
                         extras=staging.extras if staging else (), couplings=staging.couplings if staging else ())
    try:
        built = make()
    except A3DError as exc:
        if exc.code != "too_many_pairs" or p.draft:
            raise
        hulls, plains = {g: [solid(store, g, "draft").hull] for g in hulls}, {}
        built = make()
        built.notes.append(ROUGH)
    if p.draft and built.false_start:
        # Las envolventes empiezan metidas una en otra donde las piezas no se tocan (unos dedos alrededor de un objeto): se calcula su forma.
        hulls |= convex_parts(app.jobs, store, [doc.parts[x].geometry for x in sorted(built.false_start)], draft=False, job=job)
        built = make()
    if built.model.nbody < 2 and not linked:
        raise A3DError("nothing_moves", "Todas las piezas están fijas: no hay nada que mover.",
                       hint="Quita algún anclaje o cambia una unión fija por otra junta.")
    notes = built.notes + sorted({n for x in doc.parts.values() for n in solid(store, x.geometry, "draft").notes})
    with app.bus.lock:
        if app.project is not project or (not project.shared and _place_key(app.project.document) != _place_key(doc)):
            raise A3DError("project_changed", "El diseño cambió mientras se preparaba.", hint="Vuelve a intentarlo.")
        old = _open.get(app)
        if old and old.turn_asked > mine:
            raise _replaced()
        if old:
            old.end("replaced")
        live = _open[app] = Live(app, doc, built, notes, active, staging)
        live.turn_asked = mine
        if not staging and app.project.session.mode not in LIVE_BENCHES and app.project.session.mode == ctx.session.mode:
            # Quien la empieza suele ser la IA: quien mira tiene que verla, salvo que se haya ido a otra cosa mientras tanto.
            session = app.project.session.model_copy(deep=True)
            session.mode = "motion"
            app.set_session(session, ctx.actor)
    ctx.emit("motion.live", {"live": live.id})
    return {**live.start_info(), "seconds_per_step": STEP}


class PullParams(Params):
    part: str
    point: Vec3 | None = Field(None, description="Por dónde se agarra: punto en el mundo, mm. Si falta, su centro de masa (o donde ya estaba agarrada)")
    to: Vec3 | None = Field(None, description="Llevar ese punto hasta aquí, mm en el mundo")
    by: Vec3 | None = Field(None, description="O desplazarlo esto, mm")
    force: Vec3 | None = Field(None, description="O empujar con esta fuerza constante, N en el mundo")
    strength: float = Field(HAND, gt=0, le=20000, description="Fuerza máxima de la mano al llevarla, N")
    seconds: float = Field(1.0, ge=0, le=20, description="s que dura. La respuesta llega al terminar; con 0, al instante")
    hold: bool = Field(False, description="Seguir sujetando después, hasta motion.live_release")
    steady: bool = Field(False, description="Conservar además el giro que tenía al agarrarla, como con los dedos alrededor. Solo en objetos y piezas sueltas")


@command("motion.live_pull", "Tirar de una pieza", kind="control", blocking=True, targets=lambda p: [p.part], examples=[
    {"part": "p_jaw", "by": [-20, 0, 0], "seconds": 1}, {"part": "p_block", "force": [0, 0, 30], "seconds": 2}])
def live_pull(ctx: Context, p: PullParams) -> dict[str, Any]:
    """Agarra una pieza en la física en vivo y tira de ella, como haría una mano: hacia un punto (`to`), un desplazamiento (`by`)
    o con una fuerza constante (`force`); da solo uno. Devuelve cuánto se movió cada pieza, los contactos con su pico de fuerza,
    las juntas y la fuerza que hizo falta. Si `pulling` dice `at_limit`, la mano no pudo más: algo la frena.
    `passed_through` son piezas que se atraviesan: en la realidad el movimiento acabaría ahí."""
    live = current(ctx.app)
    if p.part not in live.index:
        ctx.part(p.part)  # Da el error de siempre si no existe.
    if sum(x is not None for x in (p.to, p.by, p.force)) != 1:
        raise A3DError("params_invalid", "Da uno solo: `to`, `by` o `force`.", status=422)
    if p.seconds == 0 and not p.hold:
        raise A3DError("params_invalid", "Con `seconds: 0` hace falta `hold: true`; si no, no llegaría a tirar.", status=422)
    act = lambda: live.grab(p.part, ctx.actor, p.point, p.to, p.by, p.force, p.strength, p.seconds, p.hold, p.steady)  # noqa: E731
    held: list[Grip] = []

    def go() -> None:
        act()
        held.append(live.grips[ctx.actor])

    out = live.order(go, p.seconds)
    return {**out, "peak_pull_N": _r(held[0].peak)} if out else out


@command("motion.live_release", "Soltar la pieza", kind="control", blocking=True)
def live_release(ctx: Context) -> dict[str, Any]:
    """Suelta la pieza que estabas sujetando en la física en vivo."""
    live = current(ctx.app)
    live.order(lambda: live.grips.pop(ctx.actor, None))
    return {"released": True}


class DriveParams(Params):
    joint: str
    value: float | None = Field(None, description="Adónde llevarla: grados o mm. null la deja libre")
    seconds: float = Field(1.0, ge=0, le=20, description="s que tarda; con 0 responde al instante y sigue moviéndose")
    max_force: float | None = Field(None, gt=0, description="Tope de esfuerzo, N·m en giros o N en avances. Por defecto el de su motor, o 5 N·m y 300 N")


@command("motion.live_drive", "Accionar una junta en vivo", kind="control", blocking=True, examples=[{"joint": "j_jaw", "value": -20, "seconds": 2, "max_force": 400}])
def live_drive(ctx: Context, p: DriveParams) -> dict[str, Any]:
    """Lleva una junta a un valor con esfuerzo limitado en la física en vivo, y la mantiene ahí apretando: sirve para cerrar una
    mordaza sobre una pieza y luego tirar de ella. Si choca antes de llegar se queda empujando (`saturated`). Responde como motion.live_pull."""
    live = current(ctx.app)
    j = get_joint(live.doc, p.joint)
    if p.joint not in live.jm or live.jm[p.joint].actuator < 0:
        raise A3DError("joint_motor", f"«{j.name}» no se puede accionar.", hint="Usa una junta de giro o de avance que se mueva.")
    tied = [k for k in chain(live.doc, p.joint) if k in live.jm]
    if led := next((live.led[k] for k in (p.joint, *tied) if k in live.led), None):
        raise A3DError("joint_led", f"«{j.name}» la mueve ahora «{led}».", hint="Tira de la pieza con motion.live_pull.")
    lim = limits_of(j)[0]
    if p.value is not None and lim and not lim.lower - 1e-6 <= p.value <= lim.upper + 1e-6:
        raise A3DError("joint_limit", f"«{j.name}» solo va de {lim.lower:g} a {lim.upper:g}.", details={"min": lim.lower, "max": lim.upper})

    def act() -> None:
        for k in tied:  # Las acopladas la siguen: si además las sujetara un motor, se pelearían
            if k in live.drives:
                live._mute(k)
        if p.value is None:
            live._mute(p.joint)
            return
        effort = p.max_force or (j.motor.max_force if j.motor else None) or EFFORT[DOFS[j.type][0]]
        live._hold(p.joint, p.value * live._unit(p.joint), p.seconds or 0.2, effort)

    return live.order(act, p.seconds)


class WaitParams(Params):
    seconds: float = Field(0, ge=0, le=20, description="Deja pasar antes este tiempo simulado, s")


@command("motion.live_read", "Leer la física en vivo", blocking=True)
def live_read(ctx: Context, p: WaitParams) -> dict[str, Any]:
    """Cómo está el conjunto ahora mismo en la física en vivo: juntas con su esfuerzo, contactos y piezas agarradas.
    Con `seconds` deja correr el tiempo antes, por ejemplo para ver si algo se cae al soltarlo."""
    live = current(ctx.app)
    if p.seconds:
        return live.order(lambda: None, p.seconds)
    with live.cond:
        return live.state()


class ControlParams(Params):
    action: Literal["pause", "resume", "reset", "stop"]


@command("motion.live_control", "Pausar, reiniciar o cerrar la física en vivo", kind="control", blocking=True, examples=[{"action": "reset"}])
def live_control(ctx: Context, p: ControlParams) -> dict[str, Any]:
    """pause y resume detienen y reanudan el tiempo; reset vuelve al punto de partida con todo suelto; stop la cierra y las piezas
    vuelven a verse como en el documento. Para conservar donde están, antes motion.live_apply."""
    if p.action == "stop" and (starting := _starting.get(ctx.app)):  # También la que todavía se prepara.
        starting.job._cancel.set()
        if ctx.app not in _open:
            return {"live": None}
    live = current(ctx.app)
    if p.action == "stop":
        live.end("stopped")
        return {"live": None}

    def act() -> None:
        live.paused = p.action == "pause"
        if p.action == "reset":
            live.reset()

    live.order(act)
    return {"live": live.id, "paused": live.paused}


@command("motion.live_apply", "Dejar las piezas como en vivo", kind="edit")
def live_apply(ctx: Context) -> dict[str, Any]:
    """Deja las piezas donde están ahora en la física en vivo y la cierra. Se puede deshacer."""
    live = current(ctx.app)
    if live.outdated:
        raise A3DError("project_changed", "El diseño cambió desde que se encendió esta prueba.", status=409, hint="Enciéndela otra vez y repite.")
    with live.cond:
        poses = _poses(live.b)
    for pid, q in zip(live.b.parts, poses, strict=True):  # Los objetos de escena no son del documento.
        if pid in ctx.doc.parts:
            ctx.doc.parts[pid].pose = Pose(position=tuple(q[:3].tolist()), quat=tuple(q[3:].tolist()))
    refresh_values(ctx.doc)
    # Se cierra cuando el cambio ya está guardado: si se rechaza o hay que repetirlo, las piezas siguen en vivo.
    live.applying = True
    ctx.emit("motion.applied", {"live": live.id})
    return {"parts": len(live.b.parts)}


async def stream(ws: WebSocket) -> None:
    from ...api.app import trusted

    if not trusted(ws.headers):
        await ws.close(4403)
        return
    await ws.accept()
    live = _open.get(ws.app.state.runtime)
    if live is None or live.ended is not None:
        await ws.close(4404)
        return
    with live.cond:
        live.viewers += 1
        live.touched = time.monotonic()
        live.cond.notify_all()
    gone = asyncio.ensure_future(ws.receive())
    seen, told = 0, None
    try:
        await ws.send_text(json.dumps({"type": "start", **live.start_info()}, ensure_ascii=False))
        while live.ended is None and not gone.done():
            snap = live.snap
            if snap.seq != seen:
                seen = snap.seq
                await ws.send_bytes(snap.frame)
                if snap.state is not told:
                    told = snap.state
                    await ws.send_text(json.dumps({"type": "state", **told}, ensure_ascii=False))
            await asyncio.sleep(0.006)
        if live.ended is not None and not gone.done():
            await ws.send_text(json.dumps({"type": "end", "reason": live.ended}))
            await ws.close()
    except (WebSocketDisconnect, RuntimeError):
        pass
    finally:
        gone.cancel()
        with contextlib.suppress(asyncio.CancelledError, WebSocketDisconnect, RuntimeError):
            await gone
        with live.cond:
            live.viewers -= 1
            live.touched = time.monotonic()
            for who in [w for w in live.grips if w == "human" and live.viewers == 0]:
                del live.grips[who]  # Se cerró la ventana con una pieza en la mano.


def setup(app: Any) -> None:
    from . import warm

    warm.install(app)

    def applied(event: Any) -> None:
        if event.type == "motion.applied" and (live := _open.get(app)) and live.id == event.data["live"]:
            live.end("applied")

    app.hub.listen(applied)

    def close() -> None:
        if live := _open.get(app):
            live.end("closed")

    @contextlib.asynccontextmanager
    async def closing() -> AsyncIterator[None]:
        yield
        close()

    app.lifespans.append(closing)
    app.closers.append(close)
    app.closers.append(lambda: close_book(app.jobs))
