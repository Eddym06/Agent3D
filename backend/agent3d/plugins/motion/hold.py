"""Cuánto esfuerzo pide cada junta para sostener lo que cuelga de ella: peso de las piezas, cargas y muelles, quieto. No es una simulación."""

from __future__ import annotations

import math
from typing import Any

import numpy as np
from pydantic import Field

from ...core.bus import Context, Params, command
from ...core.errors import A3DError
from ...core.models import Vec3
from .kinematics import DOFS, WORLD, Mechanism, chain, limits_of, pose_matrix
from .mjc import DEFAULT_DENSITY, part_mass
from .shapes import solid

G = 9.81
SAMPLES = 400
PRIMES = (2, 3, 5, 7, 11, 13, 17, 19, 23, 29)


class HeldMass(Params):
    part: str = Field(description="Pieza que la lleva")
    mass: float = Field(gt=0, description="kg")
    point: Vec3 | None = Field(None, description="mm del mundo, en la postura actual; vacío = su centro de masas")


class HoldParams(Params):
    loads: list[HeldMass] = Field([], max_length=20, description="Lo que lleva encima, además de su peso")
    worst: bool = Field(True, description="Busca también la peor postura")


def _halton(n: int, base: int) -> float:
    out, f = 0.0, 1.0
    while n:
        f /= base
        out += f * (n % base)
        n //= base
    return out


class _Statics:
    def __init__(self, ctx: Context, loads: list[HeldMass]) -> None:
        self.doc, self.mech = ctx.doc, Mechanism.build(ctx.doc)
        doc, mech = self.doc, self.mech
        self.notes: list[str] = []
        self.unknown: list[str] = []
        self.mass: dict[int, float] = {}
        self.moment: dict[int, np.ndarray] = {}  # masa · centro, mm, con las piezas en `home`
        for pid, part in doc.parts.items():
            m, known = part_mass(doc, ctx.geometry, pid)
            if not known:
                self.unknown.append(part.name)
            home = pose_matrix(part.home)
            self._add(mech.body_of[pid], m, home[:3, :3] @ solid(ctx.geometry, part.geometry).com + home[:3, 3])
        self.loaded = 0.0
        for x in loads:
            part = ctx.part(x.part)
            home, pose = pose_matrix(part.home), pose_matrix(part.pose)
            local = solid(ctx.geometry, part.geometry).com if x.point is None else np.linalg.solve(pose, [*x.point, 1.0])[:3]
            self._add(mech.body_of[x.part], x.mass, home[:3, :3] @ local + home[:3, 3])
        looped = {j.id for j in doc.joints.values() if mech.in_loop(j)}
        if looped:
            self.notes.append(f"No se calculan las juntas de un lazo cerrado, donde el peso se reparte: {', '.join(doc.joints[x].name for x in sorted(looped)[:6])}. Usa motion.simulate.")
        self.edges = [e for e in mech.tree if e.joint.id not in looped and e.joint.type != "ball" and DOFS[e.joint.type]]
        below: dict[int, list[int]] = {}
        for e in reversed(mech.tree):
            below.setdefault(e.child, [e.child])
            below.setdefault(e.parent, [e.parent]).extend(below[e.child])
        self.below = below
        self.now = {e.joint.id: mech.values(e.joint) for e in mech.tree}

    def _add(self, body: int, m: float, at: np.ndarray) -> None:
        self.mass[body] = self.mass.get(body, 0.0) + m
        self.moment[body] = self.moment.get(body, np.zeros(3)) + m * at

    def efforts(self, q: dict[str, list[float]]) -> dict[str, float]:
        """Lo que tiene que hacer cada junta (N·m o N, con signo) para que nada se mueva, contando las que lleva acopladas."""
        t: dict[int, np.ndarray] = {}
        for c in self.mech.roots:
            t |= self.mech.forward(c, q)
        own = {}
        for e in self.edges:
            j = e.joint
            frame = t[self.mech.body_of[j.parent]]
            axis = frame[:3, :3] @ np.array(j.axis, float)
            axis /= np.linalg.norm(axis)
            origin = frame[:3, :3] @ np.array(j.origin, float) + frame[:3, 3]
            m = sum(self.mass.get(b, 0.0) for b in self.below[e.child])
            s = sum((t[b][:3, :3] @ self.moment[b] + t[b][:3, 3] * self.mass[b] for b in self.below[e.child] if b in self.mass), np.zeros(3))
            weight = np.array([0.0, 0.0, -m * G])
            load = float(np.cross((s - m * origin) / 1000, [0.0, 0.0, -G]) @ axis) if DOFS[j.type][0] == "r" else float(weight @ axis)
            own[j.id] = load if e.flip else -load
            if j.spring:  # Para estar quieta hay que vencer también a su muelle
                own[j.id] += j.spring.stiffness * (q[j.id][0] - j.spring.rest)
        unit = lambda k: math.pi / 180 if DOFS[self.doc.joints[k].type][0] == "r" else 1e-3  # noqa: E731
        return {k: v + sum(own[o] * r * unit(o) / unit(k) for o, r in chain(self.doc, k).items() if o in own) for k, v in own.items()}

    def postures(self) -> tuple[list[str], Any]:
        """Juntas que se pueden mover por su cuenta, y una función que da la postura completa de unos valores entre 0 y 1."""
        tied: set[str] = set()
        free = []
        for e in self.mech.tree:
            lim = limits_of(e.joint)[0] if DOFS[e.joint.type] and e.joint.type != "ball" else None
            if lim is None or e.joint.id in tied or self.mech.in_loop(e.joint):
                continue
            free.append((e.joint.id, lim.lower, lim.upper))
            tied |= set(chain(self.doc, e.joint.id))

        def posture(u: np.ndarray) -> dict[str, list[float]] | None:
            q = {k: list(v) for k, v in self.now.items()}
            for (jid, low, high), x in zip(free, u, strict=True):
                q[jid][0] = low + (high - low) * float(x)
                for other, ratio in chain(self.doc, jid).items():
                    if other in q:
                        q[other][0] = q[jid][0] * ratio
                        lim = limits_of(self.doc.joints[other])[0]
                        if lim and not lim.lower - 1e-6 <= q[other][0] <= lim.upper + 1e-6:
                            return None
            return q

        return [f[0] for f in free], posture


@command("joints.hold", "Esfuerzo para sostenerse", examples=[{}, {"loads": [{"part": "p_dedo", "mass": 0.1}]}])
def hold(ctx: Context, p: HoldParams) -> dict[str, Any]:
    """Par (N·m) o fuerza (N) que pide cada junta para sostener quieto lo que cuelga de ella, con las masas reales, sus muelles y las cargas de
    `loads`. Sirve para elegir motores sin simular. `now` es la postura actual; `worst`, la peor entre los topes, y
    `worst_at`, cuál. `margin`: cuántas veces le sobra al motor ahí. No cuenta aceleraciones ni rozamiento."""
    if not ctx.doc.parts:
        raise A3DError("nothing_to_simulate", "No hay piezas.", hint="Importa o diseña algo primero.")
    s = _Statics(ctx, p.loads)
    if not s.edges:
        raise A3DError("nothing_moves", "No hay juntas que sostener.", status=422, hint="Une las piezas con juntas móviles.")
    now = s.efforts(s.now)
    names, posture = s.postures()
    worst = {k: (abs(v), v, s.now) for k, v in now.items()}

    def look(u: np.ndarray) -> dict[str, float] | None:
        q = posture(u)
        if q is None:
            return None
        got = s.efforts(q)
        for k, v in got.items():
            if abs(v) > worst[k][0] + 1e-12:
                worst[k] = (abs(v), v, q)
                best[k] = u
        return got

    best: dict[str, np.ndarray] = {}
    if p.worst and names:
        for n in range(1, SAMPLES + 1):
            u = np.array([_halton(n, PRIMES[i % len(PRIMES)]) for i in range(len(names))])
            look(np.round(u) if n % 4 == 0 else u)  # una de cada cuatro, en los extremos
        for k in list(best):
            step = 0.1
            while step > 0.002:
                was = worst[k][0]
                for i in range(len(names)):
                    for sign in (1, -1):
                        u = best[k].copy()
                        u[i] = min(1.0, max(0.0, u[i] + sign * step))
                        look(u)
                if worst[k][0] <= was * (1 + 1e-6):
                    step /= 2
    rows, short = [], []
    r = lambda v: 0.0 if abs(v) < 1e-6 else float(f"{v:.4g}")  # noqa: E731
    for e in s.edges:
        j = e.joint
        size, value, q = worst[j.id]
        row = {"id": j.id, "name": j.name, "unit": "N*m" if DOFS[j.type][0] == "r" else "N", "now": r(now[j.id])}
        if p.worst:
            row["worst"] = r(value)
            if size > 1e-6:
                row["worst_at"] = {s.doc.joints[k].name: round(q[k][0], 1) for k in names}
        if j.motor and j.motor.max_force:
            row["motor_max"] = j.motor.max_force
            if size > 1e-6:
                row["margin"] = r(j.motor.max_force / size)
                if row["margin"] < 2:
                    short.append(f"«{j.name}» ({row['margin']:g})")
        rows.append(row)
    if s.unknown:
        s.notes.append(f"Sin material, se usan {DEFAULT_DENSITY:.0f} kg/m³: {', '.join(s.unknown[:6])}{'…' if len(s.unknown) > 6 else ''}.")
    if short:
        s.notes.append(f"Con margen menor de 2, justo para moverse: {', '.join(short)}.")
    if s.mech.body_of[None] == WORLD and len(s.mech.bodies[WORLD]) == 0:
        roots = [s.doc.parts[s.mech.bodies[b][0]].name for b in s.mech.roots.values() if s.mech.bodies[b]]
        s.notes.append(f"Nada está sujeto al suelo: se supone fija la pieza de base ({', '.join(roots[:3])}).")
    return {"joints": rows, "total_mass_kg": r(sum(s.mass.values())), "positions": SAMPLES if p.worst and names else 1,
            "notes": [*s.notes, "Solo pesos y muelles en reposo: sin aceleración ni rozamiento. La peor postura se busca por muestreo."]}
