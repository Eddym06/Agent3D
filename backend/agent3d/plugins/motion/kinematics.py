"""Cinemática del ensamble: qué se mueve con qué, y dónde queda todo al mover una junta.

Idea central: cada cuerpo tiene un «desplazamiento» T, la transformación en el mundo que lleva sus piezas de `home`
a su pose (pose = T · home). Una junta fija el desplazamiento relativo del hijo respecto a la base:
    D(q) = Traslación(t) · Giro(alrededor del origen de la junta)
con el origen y los ejes expresados en el mundo con las piezas en `home`. Así, q = 0 es siempre la pose de referencia.

frontend/src/plugins/motion/kinematics.ts hace el mismo cálculo para que arrastrar sea inmediato; si cambias uno,
cambia el otro (tests/motion/test_kinematics.py y kinematics.test.ts comparten parity.json).
"""

from __future__ import annotations

import math
from collections import defaultdict
from dataclasses import dataclass, field

import numpy as np

from ...core.errors import A3DError
from ...core.models import Document, Joint, Limits, Pose
from .shapes import quat, rot

# Grados de libertad por tipo, en el orden de `values`: r = giro (grados), t = avance (mm).
DOFS: dict[str, str] = {"fixed": "", "revolute": "r", "slider": "t", "cylindrical": "rt", "pin_slot": "rt",
                        "planar": "ttr", "ball": "rrr"}
UNIT = {"r": "deg", "t": "mm"}
TOL_MM, TOL_DEG = 0.05, 0.05
WORLD = 0


def perpendicular(a: np.ndarray) -> np.ndarray:
    e = np.eye(3)[int(np.argmin(np.abs(a)))]
    v = np.cross(a, e)
    return v / np.linalg.norm(v)


def axes(j: Joint) -> list[np.ndarray]:
    """Eje de cada grado de libertad, en el orden de DOFS."""
    a = np.array(j.axis, float)
    if j.type == "pin_slot":
        return [a, np.array(j.axis2, float) if j.axis2 else perpendicular(a)]
    if j.type == "planar":
        e = np.array(j.axis2, float) if j.axis2 else perpendicular(a)
        e = e - a * (a @ e)
        e /= np.linalg.norm(e)
        return [e, np.cross(a, e), a]
    if j.type == "ball":
        e = perpendicular(a)
        return [a, e, np.cross(a, e)]
    return [a] * len(DOFS[j.type])


def limits_of(j: Joint) -> list[Limits | None]:
    if j.type == "ball":
        return [None] * 3
    return [j.limits, j.limits2, None][: len(DOFS[j.type])]


def about(axis: np.ndarray, angle: float) -> np.ndarray:
    s = math.sin(angle / 2)
    return rot((*(axis * s), math.cos(angle / 2)))


def rotvec(r: np.ndarray) -> np.ndarray:
    q = np.array(quat(r))
    if q[3] < 0:
        q = -q
    n = float(np.linalg.norm(q[:3]))
    return q[:3] * (2 * math.atan2(n, q[3]) / n) if n > 1e-12 else 2 * q[:3]


def pose_matrix(p: Pose) -> np.ndarray:
    m = np.eye(4)
    m[:3, :3], m[:3, 3] = rot(p.quat), p.position
    return m


def matrix_pose(m: np.ndarray) -> Pose:
    return Pose(position=tuple(float(v) for v in m[:3, 3]), quat=quat(m[:3, :3]))


def inverse(m: np.ndarray) -> np.ndarray:
    out = np.eye(4)
    out[:3, :3] = m[:3, :3].T
    out[:3, 3] = -m[:3, :3].T @ m[:3, 3]
    return out


def displacement(j: Joint, q: list[float]) -> np.ndarray:
    """D(q). Giros en grados y avances en mm."""
    kinds, ax, o = DOFS[j.type], axes(j), np.array(j.origin, float)
    if j.type == "ball":
        v = sum((a * math.radians(x) for a, x in zip(ax, q, strict=True)), np.zeros(3))
        n = float(np.linalg.norm(v))
        r = about(v / n, n) if n > 1e-12 else np.eye(3)
        t = np.zeros(3)
    else:
        r, t = np.eye(3), np.zeros(3)
        for kind, a, x in zip(kinds, ax, q, strict=True):
            if kind == "r":
                r = about(a, math.radians(x))
            else:
                t = t + a * x
    m = np.eye(4)
    m[:3, :3], m[:3, 3] = r, t + o - r @ o
    return m


def measure(j: Joint, d: np.ndarray, near: float | None = None) -> list[float]:
    """Valores de la junta más próximos a un desplazamiento relativo. `near` elige la vuelta del giro principal."""
    kinds, ax, o = DOFS[j.type], axes(j), np.array(j.origin, float)
    t = d[:3, :3] @ o + d[:3, 3] - o
    if j.type == "ball":
        v = rotvec(d[:3, :3])
        return [math.degrees(float(v @ a)) for a in ax]
    out = []
    x, y, z, w = quat(d[:3, :3])
    for kind, a in zip(kinds, ax, strict=True):
        if kind == "t":
            out.append(float(t @ a))
            continue
        angle = math.degrees(2 * math.atan2(float(np.array([x, y, z]) @ a), w))
        angle = (angle + 180) % 360 - 180
        if near is not None:
            angle += 360 * round((near - angle) / 360)
        out.append(angle)
    return out


def separation(j: Joint, d: np.ndarray, q: list[float] | None = None) -> tuple[float, float]:
    """Cuánto se aparta un desplazamiento de lo que la junta permite: (mm en el origen, grados)."""
    e = _error(j, d, q)
    return float(np.linalg.norm(e[:3])), math.degrees(float(np.linalg.norm(e[3:])))


def _error(j: Joint, d: np.ndarray, q: list[float] | None = None) -> np.ndarray:
    o = np.array(j.origin, float)
    e = inverse(displacement(j, measure(j, d) if q is None else q)) @ d
    return np.concatenate([e[:3, :3] @ o + e[:3, 3] - o, rotvec(e[:3, :3])])


def chain(doc: Document, joint: str, rigid: bool = False) -> dict[str, float]:
    """Juntas que se mueven con esta por los acoples, y cuánto avanza cada una (grados o mm) por cada grado o mm suyo. `rigid`: solo por los acoples
    sin juego ni pérdidas, donde empujar una es exactamente empujar la otra."""
    out, queue = {joint: 1.0}, [joint]
    while queue:
        here = queue.pop()
        for c in doc.couplings.values():
            if here in (c.first, c.second) and not (rigid and (c.backlash or c.loss)):
                other, k = (c.second, c.ratio) if here == c.first else (c.first, 1 / c.ratio)
                if other not in out:
                    out[other] = out[here] * k
                    queue.append(other)
    del out[joint]
    return out


@dataclass
class Edge:
    joint: Joint
    parent: int  # cuerpo más cercano a la raíz
    child: int
    flip: bool  # True si el cuerpo hijo del árbol es la base de la junta


@dataclass
class Mechanism:
    """Cuerpos (piezas unidas por juntas fijas), árbol de juntas y lazos. El cuerpo 0 es el suelo."""

    doc: Document
    bodies: list[list[str]]
    body_of: dict[str | None, int]
    tree: list[Edge]  # de la raíz hacia fuera
    cuts: list[Joint]  # juntas que cierran lazos
    locked: list[Joint]  # juntas entre piezas ya unidas rígidamente
    component: list[int]  # componente de cada cuerpo
    roots: dict[int, int]
    _incoming: dict[int, Edge] = field(default_factory=dict)

    @classmethod
    def build(cls, doc: Document, *, prefer: str | None = None, anchors: list[str] | None = None) -> Mechanism:
        """`prefer` obliga a que esa junta esté en el árbol. `anchors` fija esas piezas al suelo."""
        group: dict[str | None, str | None] = {None: None, **{p: p for p in doc.parts}}

        def find(x: str | None) -> str | None:
            while group[x] != x:
                group[x] = group[group[x]]
                x = group[x]
            return x

        def unite(a: str | None, b: str | None) -> None:
            ra, rb = find(a), find(b)
            if rb is None:  # El suelo siempre queda como representante.
                ra, rb = rb, ra
            if ra != rb:
                group[rb] = ra

        for a in anchors or []:
            unite(None, a)
        for j in doc.joints.values():
            if j.type == "fixed":
                unite(j.parent, j.child)
        index: dict[str | None, int] = {None: WORLD}
        bodies: list[list[str]] = [[]]
        body_of: dict[str | None, int] = {None: WORLD}
        for p in doc.parts:
            r = find(p)
            if r not in index:
                index[r] = len(bodies)
                bodies.append([])
            body_of[p] = index[r]
            bodies[index[r]].append(p)

        moving = [j for j in doc.joints.values() if j.type != "fixed"]
        locked = [j for j in moving if body_of[j.parent] == body_of[j.child]]
        moving = [j for j in moving if body_of[j.parent] != body_of[j.child]]
        # Se corta por las bisagras sin motor ni límites: es lo que mejor se resuelve después.
        tied = {x for c in doc.couplings.values() for x in (c.first, c.second)}
        rank = {j.id: -1 if j.id == prefer else 0 if j.motor or j.limits or j.id in tied else 1 if j.type != "revolute" else 2 for j in moving}
        comp = list(range(len(bodies)))

        def top(i: int) -> int:
            while comp[i] != i:
                i = comp[i]
            return i

        links: dict[int, list[Joint]] = defaultdict(list)
        cuts = []
        for j in sorted(moving, key=lambda j: rank[j.id]):
            a, b = body_of[j.parent], body_of[j.child]
            if top(a) == top(b):
                cuts.append(j)
                continue
            comp[max(top(a), top(b))] = min(top(a), top(b))
            links[a].append(j)
            links[b].append(j)
        component = [top(i) for i in range(len(bodies))]
        children = {body_of[j.child] for j in moving}
        members: dict[int, list[int]] = defaultdict(list)
        for i, c in enumerate(component):
            members[c].append(i)

        def size(i: int) -> float:
            return sum(doc.geometries[doc.parts[p].geometry].volume for p in bodies[i])

        roots, tree, seen = {}, [], set()
        for c, ids in members.items():
            # La raíz es el suelo o, si no lo hay, un cuerpo que no cuelga de nadie: el más grande.
            root = WORLD if WORLD in ids else min(ids, key=lambda i: (i in children, -size(i), i))
            roots[c] = root
            queue = [root]
            seen.add(root)
            while queue:
                here = queue.pop(0)
                for j in links[here]:
                    a, b = body_of[j.parent], body_of[j.child]
                    other = b if a == here else a
                    if other in seen:
                        continue
                    seen.add(other)
                    tree.append(Edge(j, here, other, flip=other == a))
                    queue.append(other)
        out = cls(doc, bodies, body_of, tree, cuts, locked, component, roots)
        out._incoming = {e.child: e for e in tree}
        return out

    # --- Estado actual ----------------------------------------------------------------------

    def current(self, body: int) -> np.ndarray:
        if body == WORLD:
            return np.eye(4)
        p = self.doc.parts[self.bodies[body][0]]
        return pose_matrix(p.pose) @ inverse(pose_matrix(p.home))

    def relative(self, j: Joint, t: dict[int, np.ndarray] | None = None) -> np.ndarray:
        a, b = self.body_of[j.parent], self.body_of[j.child]
        ta, tb = (self.current(a), self.current(b)) if t is None else (t[a], t[b])
        return inverse(ta) @ tb

    def values(self, j: Joint) -> list[float]:
        return measure(j, self.relative(j), j.value)

    def detached(self, j: Joint) -> tuple[float, float] | None:
        """Separación (mm, grados) si las piezas no están donde la junta permite."""
        if j.type == "fixed":
            a, b = (np.eye(4) if p is None else pose_matrix(self.doc.parts[p].pose) @ inverse(pose_matrix(self.doc.parts[p].home))
                    for p in (j.parent, j.child))
            mm, deg = separation(j, inverse(a) @ b)
        else:
            mm, deg = separation(j, self.relative(j))
        return (mm, deg) if mm > TOL_MM or deg > TOL_DEG else None

    def in_loop(self, j: Joint) -> bool:
        return any(j.id == c.id or j.id in self._loop(c) for c in self.cuts)

    def _path(self, body: int) -> set[str]:
        """Juntas desde la raíz hasta ese cuerpo."""
        out = set()
        while body in self._incoming:
            out.add(self._incoming[body].joint.id)
            body = self._incoming[body].parent
        return out

    def _loop(self, cut: Joint) -> set[str]:
        return self._path(self.body_of[cut.parent]) ^ self._path(self.body_of[cut.child])

    # --- Mover ------------------------------------------------------------------------------

    def forward(self, component: int, q: dict[str, list[float]], only: set[str] | None = None) -> dict[int, np.ndarray]:
        """Dónde queda cada cuerpo. `only` limita la cuenta a esas juntas."""
        root = self.roots[component]
        t = {root: self.current(root)}
        for e in self.tree:
            if e.parent in t and (only is None or e.joint.id in only):
                d = displacement(e.joint, q[e.joint.id])
                t[e.child] = t[e.parent] @ (inverse(d) if e.flip else d)
        return t

    def solve(self, joint: Joint, target: list[float]) -> tuple[dict[int, np.ndarray], dict[str, list[float]]]:
        """Lleva una junta a `target` y arrastra todo lo demás: cierra los lazos y mueve las juntas acopladas, también en otros
        mecanismos. Requiere build(prefer=joint.id)."""
        first = self.component[self.body_of[joint.child]]
        goals: dict[int, dict[str, list[float]]] = {first: {joint.id: list(target)}}
        t: dict[int, np.ndarray] = {}
        q: dict[str, list[float]] = {}
        self._follow({joint.id: list(target)}, goals, set())
        done: set[int] = set()
        while waiting := [c for c in goals if c not in done]:
            c = waiting[0]
            done.add(c)
            more, values = self._solve(c, goals[c], joint)
            t |= more
            q |= values
            self._follow(values, goals, done)
        return t, q

    def _follow(self, known: dict[str, list[float]], goals: dict[int, dict[str, list[float]]], done: set[int]) -> None:
        """Apunta en `goals` a dónde llevan los acoples a las demás juntas, partiendo de las que ya tienen valor."""
        joints = self.doc.joints
        locked = {j.id for j in self.locked}
        queue = [(k, v[0]) for k, v in known.items()]
        seen = set(known)
        while queue:
            here, value = queue.pop()
            for c in self.doc.couplings.values():
                if here not in (c.first, c.second):
                    continue
                other = c.second if here == c.first else c.first
                if other in seen or other not in joints or other in locked:
                    continue
                seen.add(other)
                there = c.ratio * value if here == c.first else value / c.ratio
                queue.append((other, there))
                comp = self.component[self.body_of[joints[other].child]]
                if comp not in done:
                    goals.setdefault(comp, {}).setdefault(other, [there, *self.values(joints[other])[1:]])

    def _solve(self, c: int, goals: dict[str, list[float]], lead: Joint) -> tuple[dict[int, np.ndarray], dict[str, list[float]]]:
        """Un solo mecanismo, con todas las juntas de `goals` en su sitio."""
        edges = [e for e in self.tree if self.component[e.child] == c]
        cuts = [k for k in self.cuts if self.component[self.body_of[k.child]] == c]
        q = {e.joint.id: self.values(e.joint) for e in edges}
        start = {k: q[k] if k in q else self.values(self.doc.joints[k]) for k in goals}
        if not cuts:
            q |= {k: list(v) for k, v in goals.items()}
            return self.forward(c, q), q
        # Con lazos se avanza poco a poco para no saltar a la otra forma de montar el mecanismo.
        between = lambda x: {k: [a + (b - a) * x for a, b in zip(start[k], v, strict=True)] for k, v in goals.items()}  # noqa: E731
        span = max((abs(b - a) / 4.0 for k, v in goals.items() for a, b in zip(start[k], v, strict=True)), default=0.0)
        steps = max(1, min(90, math.ceil(span)))
        for i in range(1, steps + 1):
            good = {k: list(v) for k, v in q.items()}
            if not self._close(c, q, cuts, between(i / steps)):
                low, high = (i - 1) / steps, i / steps  # Se acota hasta dónde llega de verdad
                for _ in range(7):
                    middle = (low + high) / 2
                    q = {k: list(v) for k, v in good.items()}
                    low, high, good = (middle, high, q) if self._close(c, q, cuts, between(middle)) else (low, middle, good)
                if lead.id not in goals:
                    raise A3DError("joint_unreachable", f"El mecanismo que sigue a «{lead.name}» no llega a ese valor.", hint="Prueba un valor intermedio.", details={"joint": lead.id})
                joint, reached = lead, between(low)[lead.id][0]
                raise A3DError(
                    "joint_unreachable", f"El mecanismo no llega a ese valor de «{joint.name}».",
                    hint=f"Llega al menos hasta {reached:.4g} {'°' if DOFS[joint.type][0] == 'r' else 'mm'}. Prueba un valor intermedio.",
                    details={"joint": joint.id, "reached": round(reached, 3)})
        t = self.forward(c, q)
        for k in cuts:
            q[k.id] = measure(k, self.relative(k, t), k.value)
        return t, q

    def _close(self, c: int, q: dict[str, list[float]], cuts: list[Joint], goals: dict[str, list[float]]) -> bool:
        """Gauss-Newton amortiguado sobre las juntas libres hasta que los lazos cierran y los acoples se cumplen. `goals` son las
        juntas con valor pedido."""
        loose = {k.id: k for k in cuts}
        frozen = goals.keys() - loose.keys()
        pins = {k: v[0] for k, v in goals.items() if k in loose}
        q |= {k: list(goals[k]) for k in frozen}
        ties = [x for x in self.doc.couplings.values() if x.first in q.keys() | loose.keys() and x.second in q.keys() | loose.keys() and not {x.first, x.second} <= goals.keys()]
        # Un tornillo que solo cuelga del mecanismo no ayuda a cerrarlo: fuera de la cuenta.
        useful = set().union(*(self._loop(k) for k in cuts), *({x.first, x.second} for x in ties))
        needed = set().union(*(self._path(self.body_of[x]) for k in cuts for x in (k.parent, k.child)))
        free = [(e.joint.id, i) for e in self.tree if e.joint.id in useful and e.joint.id in q and e.joint.id not in frozen
                for i in range(len(DOFS[e.joint.type]))]
        kinds = {e.joint.id: DOFS[e.joint.type] for e in self.tree}
        arm = max((float(np.linalg.norm(np.array(k.origin) - np.array(e.joint.origin))) for k in cuts for e in self.tree
                   if self.component[e.child] == c), default=50.0) or 50.0

        def residual() -> np.ndarray:
            t = self.forward(c, q, needed)
            out = [_error(k, self.relative(k, t)) for k in cuts]
            loops = [np.concatenate([e[:3], e[3:] * arm]) for e in out]
            main = lambda x: measure(loose[x], self.relative(loose[x], t), loose[x].value)[0] if x in loose else q[x][0]  # noqa: E731
            tied = [(main(x.second) - x.ratio * main(x.first)) * (1.0 if DOFS[self.doc.joints[x.second].type][0] == "t" else math.radians(1) * arm) for x in ties]
            tied += [(main(k) - v) * (1.0 if DOFS[loose[k].type][0] == "t" else math.radians(1) * arm) for k, v in pins.items()]
            return np.concatenate([*loops, np.array(tied)])

        r, damp = residual(), 1e-6
        for _ in range(40):
            if np.abs(r).max() < 1e-5:
                return True
            if not free:
                return False
            jac = np.zeros((len(r), len(free)))
            for col, (jid, i) in enumerate(free):
                h = 1e-4
                q[jid][i] += h
                jac[:, col] = (residual() - r) / h
                q[jid][i] -= h
            # Escala: un grado en el brazo del mecanismo pesa como su arco en mm.
            scale = np.array([1.0 if kinds[jid][i] == "t" else math.degrees(1) / arm for jid, i in free])
            js = jac * scale
            step = np.linalg.solve(js.T @ js + damp * np.eye(len(free)), -js.T @ r) * scale
            for (jid, i), s in zip(free, step, strict=True):
                q[jid][i] += float(s)
            new = residual()
            if new @ new > r @ r:
                for (jid, i), s in zip(free, step, strict=True):
                    q[jid][i] -= float(s)
                damp = max(damp * 10, 1e-4)
                if damp > 1e8:
                    return False
            else:
                r, damp = new, max(damp / 10, 1e-9)
        return bool(np.abs(r).max() < 1e-3)

    def mobility(self, component: int) -> int:
        """Grados de libertad reales en la pose de referencia (juntas del árbol menos lo que quitan los lazos)."""
        cuts = [k for k in self.cuts if self.component[self.body_of[k.child]] == component]
        edges = [e for e in self.tree if self.component[e.child] == component]
        q = {e.joint.id: [0.0] * len(DOFS[e.joint.type]) for e in edges}
        cols = []
        for e in edges:
            for i in range(len(q[e.joint.id])):
                got = []
                for h in (0.05, -0.05):
                    q[e.joint.id][i] = h
                    t = self.forward(component, q)
                    got.append(np.concatenate([_error(k, self.relative(k, t)) * [1, 1, 1, 50, 50, 50] for k in cuts]) if cuts else np.zeros(1))
                q[e.joint.id][i] = 0.0
                cols.append((got[0] - got[1]) / 0.1)
        if not cols:
            return 0
        s = np.linalg.svd(np.array(cols), compute_uv=False)
        return len(cols) - int((s > 1e-4 * max(s[0], 1e-9)).sum())

    def apply(self, t: dict[int, np.ndarray]) -> list[str]:
        """Escribe las poses en el documento. Devuelve las piezas que cambiaron."""
        moved = []
        for body, d in t.items():
            for pid in self.bodies[body]:
                part = self.doc.parts[pid]
                pose = matrix_pose(d @ pose_matrix(part.home))
                if not same_pose(pose, part.pose):
                    part.pose = pose
                    moved.append(pid)
        return moved


def same_pose(a: Pose, b: Pose, mm: float = 1e-6, unit: float = 1e-9) -> bool:
    return (max(abs(x - y) for x, y in zip(a.position, b.position, strict=True)) <= mm
            and abs(abs(sum(x * y for x, y in zip(a.quat, b.quat, strict=True))) - 1) <= unit)
