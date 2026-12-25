"""joints.reach: llevar un punto o una cara de una pieza a un destino, con topes, acoples y lazos cerrados.

La cinemática es la de `kinematics.py`: el mecanismo se representa por su árbol de juntas y sus lazos; las juntas que
cierran un lazo se calculan con `_error`, igual que al mover una junta con `joints.set_value`. El buscador prueba
varias posiciones de partida deterministas y se queda con las soluciones distintas que encuentra. No es un solucionador
simbólico: en mecanismos con infinitas soluciones (un brazo redundante sin orientación) devuelve las que encontró y
elige la más cercana a la posición actual.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

import numpy as np
from pydantic import Field, model_validator

from ...core.bus import Context, Params, command
from ...core.errors import A3DError, NotFound
from ...core.geometry import QUALITY
from ...core.models import Document, FaceRef, Joint, Quat, Vec3
from .kinematics import (
    DOFS,
    UNIT,
    WORLD,
    Mechanism,
    _error,
    limits_of,
    measure,
    pose_matrix,
    rotvec,
)
from .shapes import overlap, rot, solid, touching

DEFAULT_TOL_MM = 0.05
DEFAULT_TOL_DEG = 0.05
CONSTRAINT_TOL = 1e-3  # mm o su equivalente en la escala de los lazos
DEDUPE_DEG, DEDUPE_MM = 0.05, 0.01
LIMIT_TOL = 1e-3
MAX_SEEDS_OPEN = 24  # posiciones de partida para cadenas largas
MORE_SEEDS = 72  # las que se añaden antes de decir que no llega
HALTON_BASES = (2, 3, 5, 7, 11, 13, 17, 19, 23, 29, 31, 37)
COLLISION_TOL_MM = 0.05


class ReachPoint(Params):
    target: Vec3 = Field(description="Destino en el mundo, mm")
    orientation: Quat | None = Field(None, description="Orientación de la pieza en el mundo, [x, y, z, w]")

    @model_validator(mode="before")
    @classmethod
    def _from_vector(cls, value: Any) -> Any:
        """Acepta también [x, y, z] como atajo de un punto sin orientación."""
        if isinstance(value, (list, tuple)) and len(value) == 3 and all(isinstance(x, (int, float)) for x in value):
            return {"target": list(value)}
        return value


class ReachParams(Params):
    part: str | None = Field(None, description="Pieza que se sigue; puede faltar si `face` trae su pieza")
    point: Vec3 | None = Field(None, description="Punto a seguir, mm, en ejes de la pieza (como sus caras)")
    face: str | FaceRef | None = Field(None, description="Cara cuyo centro se sigue: id o {part, face}")
    target: Vec3 | None = Field(None, description="Destino en el mundo, mm; o usa `path`")
    orientation: Quat | None = Field(None, description="Orientación de la pieza en el mundo, [x, y, z, w]")
    path: list[ReachPoint] | None = Field(None, min_length=1, max_length=200, description="Varios destinos seguidos, sin saltos")
    tolerance_mm: float = Field(DEFAULT_TOL_MM, ge=0, le=1000, description="Error de posición admitido, mm")
    tolerance_deg: float = Field(DEFAULT_TOL_DEG, ge=0, le=180, description="Error de orientación admitido, grados")
    avoid: bool = Field(False, description="Comprobar choques en la solución y el camino; aproximado")
    collision_tolerance_mm: float = Field(COLLISION_TOL_MM, ge=0, le=100, description="Solape que ya es choque, mm")
    preview: bool = Field(False, description="true = no mueve nada; false = mueve como joints.set_value")


@dataclass
class Var:
    joint: Joint
    index: int
    kind: str
    lower: float | None
    upper: float | None
    current: float


@dataclass
class Candidate:
    x: np.ndarray
    values: dict[str, list[float]]  # valores visibles, plegados cerca de la referencia
    t: dict[int, np.ndarray]
    point: np.ndarray
    error_mm: float
    error_deg: float
    loop_mm: float
    loop_deg: float
    coupling_error: float
    limits_ok: bool
    valid_constraints: bool
    distance: float = 0.0
    distance_deg: float = 0.0
    distance_mm: float = 0.0
    collisions: list[dict[str, Any]] | None = None


class Problem:
    """Un punto de una pieza y la parte del mecanismo que lo puede mover."""

    def __init__(self, doc: Document, mech: Mechanism, part_id: str, local_point: np.ndarray, target: np.ndarray,
                 orientation: np.ndarray | None) -> None:
        self.doc, self.mech = doc, mech
        self.part = doc.parts[part_id]
        self.body = mech.body_of[part_id]
        if self.body == WORLD:
            raise A3DError("reach_fixed", f"«{self.part.name}» está unida al suelo: no se puede mover.",
                           status=422, hint="Quita la unión fija o elige una pieza móvil.", details={"part": part_id})
        self.home = pose_matrix(self.part.home)
        self.local_point = np.array(local_point, float)
        self.target = np.array(target, float)
        self.orientation = orientation

        # Juntas del árbol desde la raíz hasta el cuerpo seguido: solo estas pueden moverlo.
        path: list[Any] = []
        b = self.body
        while b in mech._incoming:
            e = mech._incoming[b]
            path.append(e)
            b = e.parent
        path.reverse()
        if not path:
            raise A3DError("reach_fixed", f"«{self.part.name}» es la pieza de referencia de su mecanismo y no se mueve.",
                           status=422, hint="Elige una pieza móvil o crea una junta que la mueva.",
                           details={"part": part_id})
        self.path = path
        self.path_ids = {e.joint.id for e in path}
        self.path_edge = {e.joint.id: e for e in path}

        main = mech.component[self.body]
        active_comps: set[int] = {main}
        active_joints: set[str] = set(self.path_ids)
        cuts_by_comp: dict[int, list[Joint]] = {}
        for cut in mech.cuts:
            comp = mech.component[mech.body_of[cut.child]]
            cuts_by_comp.setdefault(comp, []).append(cut)

        def add_cuts(comp: int) -> bool:
            changed = False
            for cut in cuts_by_comp.get(comp, []):
                if cut.id not in active_joints:
                    active_joints.add(cut.id)
                    changed = True
                for jid in mech._loop(cut):
                    if jid not in active_joints:
                        active_joints.add(jid)
                        changed = True
            return changed

        for comp in list(active_comps):
            add_cuts(comp)
        changed = True
        while changed:
            changed = False
            for cp in doc.couplings.values():
                if cp.first in active_joints or cp.second in active_joints:
                    for jid in (cp.first, cp.second):
                        if jid not in doc.joints:
                            continue
                        if jid not in active_joints:
                            active_joints.add(jid)
                            changed = True
                        j = doc.joints[jid]
                        comp = mech.component[mech.body_of[j.child]]
                        if comp != WORLD and comp not in active_comps:
                            active_comps.add(comp)
                            changed = True
                            add_cuts(comp)
        self.active_comps = sorted(active_comps)
        self.active_joints = active_joints
        self.all_tree = [e for e in mech.tree if mech.component[e.child] in active_comps]
        self.current_tree = {e.joint.id: mech.values(e.joint) for e in self.all_tree}
        self.active_tree = [e for e in self.all_tree if e.joint.id in active_joints]
        self.active_cuts = [c for c in mech.cuts if mech.component[mech.body_of[c.child]] in active_comps]
        self.active_couplings = [c for c in doc.couplings.values() if c.first in active_joints and c.second in active_joints
                                 and c.first in doc.joints and c.second in doc.joints]
        self.coupled_joints = {x for c in self.active_couplings for x in (c.first, c.second)}

        self.vars: list[Var] = []
        for e in sorted(self.active_tree, key=lambda x: x.joint.id):
            j = e.joint
            vals = self.current_tree[j.id]
            lims = limits_of(j)
            for i, kind in enumerate(DOFS[j.type]):
                lim = lims[i] if i < len(lims) else None
                self.vars.append(Var(j, i, kind, lim.lower if lim else None, lim.upper if lim else None, float(vals[i])))
        if not self.vars:
            raise A3DError("reach_fixed", f"No hay juntas móviles que lleven «{self.part.name}».",
                           status=422, hint="Comprueba las juntas del mecanismo con joints.list.", details={"part": part_id})
        self.var_keys = [(v.joint.id, v.index) for v in self.vars]
        self.lower = np.array([-np.inf if v.lower is None else v.lower for v in self.vars])
        self.upper = np.array([np.inf if v.upper is None else v.upper for v in self.vars])
        self.initial = np.array([v.current for v in self.vars])
        # Escala para mezclar milímetros y radianes en un mismo residuo.
        origins = [np.array(j.origin, float) for j in doc.joints.values() if j.type != "fixed"]
        span = 0.0
        if origins:
            arr = np.array(origins)
            span = float(np.linalg.norm(arr[:, None, :] - arr[None, :, :], axis=2).max())
        self.arm = max(50.0, span)
        self.simple = not self.active_cuts and not self.active_couplings and all(
            v.joint.type in ("revolute", "slider") for v in self.vars)

    # --- Valores y evaluación -----------------------------------------------------------------

    def _q(self, x: np.ndarray) -> dict[str, list[float]]:
        q = {jid: list(vals) for jid, vals in self.current_tree.items()}
        for col, (jid, i) in enumerate(self.var_keys):
            q[jid][i] = float(x[col])
        return q

    def _forward(self, q: dict[str, list[float]]) -> dict[int, np.ndarray]:
        t: dict[int, np.ndarray] = {}
        for comp in self.active_comps:
            t.update(self.mech.forward(comp, q))
        return t

    def intermediate(self, x0: np.ndarray, x1: np.ndarray, alpha: float) -> dict[int, np.ndarray] | None:
        """Poses a medio camino entre dos configuraciones, cerrando lazos y acoples si los hay."""
        q = self._q(x0 + (x1 - x0) * alpha)
        if self.active_cuts or self.active_couplings:
            for comp in self.active_comps:
                cuts = [k for k in self.active_cuts if self.mech.component[self.mech.body_of[k.child]] == comp]
                if cuts or any(self.mech.component[self.mech.body_of[self.doc.joints[c.first].child]] == comp
                               or self.mech.component[self.mech.body_of[self.doc.joints[c.second].child]] == comp
                               for c in self.active_couplings):
                    if not self.mech._close(comp, q, cuts, {}):
                        return None
        return self._forward(q)

    def _joint_values(self, q: dict[str, list[float]], t: dict[int, np.ndarray]) -> tuple[dict[str, list[float]], dict[str, list[float]]]:
        """Valores de todas las juntas activas (árbol y lazos), y de los lazos por separado."""
        values = {jid: list(vals) for jid, vals in q.items() if jid in self.active_joints}
        cut_values = {}
        for cut in self.active_cuts:
            rel = self.mech.relative(cut, t)
            vals = measure(cut, rel, cut.value)
            values[cut.id] = vals
            cut_values[cut.id] = vals
        return values, cut_values

    def evaluate(self, x: np.ndarray, use_orientation: bool = True) -> tuple[np.ndarray, dict[str, Any]]:
        q = self._q(x)
        t = self._forward(q)
        values, cut_values = self._joint_values(q, t)
        pmat = t[self.body] @ self.home
        point = pmat[:3, :3] @ self.local_point + pmat[:3, 3]
        res = [point - self.target]
        rot_err = np.zeros(3)
        if self.orientation is not None and use_orientation:
            rot_err = rotvec(self.orientation @ pmat[:3, :3].T)
            res.append(rot_err * self.arm)
        loop_mm = loop_deg = 0.0
        for cut in self.active_cuts:
            rel = self.mech.relative(cut, t)
            err = _error(cut, rel)
            res.append(err[:3])
            res.append(err[3:] * self.arm)
            loop_mm = max(loop_mm, float(np.linalg.norm(err[:3])))
            loop_deg = max(loop_deg, math.degrees(float(np.linalg.norm(err[3:]))))
            lims = limits_of(cut)
            vals = cut_values[cut.id]
            for i, kind in enumerate(DOFS[cut.type]):
                lim = lims[i] if i < len(lims) else None
                if lim is None or i >= len(vals):
                    continue
                v = vals[i]
                viol = lim.lower - v if v < lim.lower else v - lim.upper if v > lim.upper else 0.0
                scale = 1.0 if kind == "t" else math.radians(1) * self.arm
                res.append(np.array([viol * scale * 20.0]))
        for cp in self.active_couplings:
            j2 = self.doc.joints[cp.second]
            v1, v2 = values.get(cp.first), values.get(cp.second)
            if v1 is None or v2 is None:
                continue
            scale = 1.0 if DOFS[j2.type][0] == "t" else math.radians(1) * self.arm
            res.append(np.array([(v2[0] - cp.ratio * v1[0]) * scale]))
        res = np.concatenate(res)
        return res, {"q": q, "t": t, "values": values, "cut_values": cut_values, "point": point,
                     "pmat": pmat, "rot_err": rot_err, "loop_mm": loop_mm, "loop_deg": loop_deg}

    def status(self, res: np.ndarray, use_orientation: bool) -> tuple[float, float, float]:
        pos = float(np.linalg.norm(res[:3]))
        k = 3
        deg = 0.0
        if self.orientation is not None and use_orientation:
            deg = math.degrees(float(np.linalg.norm(res[3:6])) / self.arm)
            k = 6
        rest = float(np.abs(res[k:]).max()) if len(res) > k else 0.0
        return pos, deg, rest

    def _analytic_jacobian(self, state: dict[str, Any], use_orientation: bool) -> np.ndarray:
        rows = 6 if self.orientation is not None and use_orientation else 3
        J = np.zeros((rows, len(self.vars)))
        p = state["point"]
        for col, (jid, _) in enumerate(self.var_keys):
            e = self.path_edge.get(jid)
            if e is None:
                continue
            j = self.doc.joints[jid]
            parent = state["t"].get(e.parent)
            if parent is None:
                continue
            sign = -1.0 if e.flip else 1.0
            a = np.array(j.axis, float)
            a /= max(float(np.linalg.norm(a)), 1e-12)
            if j.type == "revolute":
                axis = parent[:3, :3] @ a * sign
                origin = parent[:3, :3] @ np.array(j.origin, float) + parent[:3, 3]
                J[:3, col] = np.cross(axis, p - origin) * math.radians(1)
                if rows == 6:
                    J[3:6, col] = -axis * (math.radians(1) * self.arm)
            elif j.type == "slider":
                J[:3, col] = parent[:3, :3] @ a * sign
        return J

    def clip(self, x: np.ndarray) -> np.ndarray:
        out = x.copy()
        for i, v in enumerate(self.vars):
            if v.lower is not None and out[i] < v.lower:
                out[i] = v.lower
            if v.upper is not None and out[i] > v.upper:
                out[i] = v.upper
        return out

    def jacobian(self, x: np.ndarray, res: np.ndarray, state: dict[str, Any], use_orientation: bool) -> np.ndarray:
        if self.simple:
            return self._analytic_jacobian(state, use_orientation)
        J = np.zeros((len(res), len(self.vars)))
        h = 1e-4
        for col, v in enumerate(self.vars):
            if v.upper is not None and x[col] + h > v.upper:
                if v.lower is not None and x[col] - h < v.lower:
                    continue
                xp = x.copy()
                xp[col] -= h
                rp, _ = self.evaluate(xp, use_orientation)
                J[:, col] = (res - rp) / h
            else:
                xp = x.copy()
                xp[col] += h
                rp, _ = self.evaluate(xp, use_orientation)
                J[:, col] = (rp - res) / h
        return J

    def optimize(self, seed: np.ndarray, use_orientation: bool = True, max_iter: int = 70,
                 solve_mm: float = 1e-3, solve_deg: float = 1e-3) -> tuple[np.ndarray, np.ndarray, dict[str, Any]]:
        x = self.clip(np.array(seed, float))
        res, state = self.evaluate(x, use_orientation)
        cost = float(res @ res)
        lam = 1e-3
        for _ in range(max_iter):
            pos, deg, rest = self.status(res, use_orientation)
            if pos <= solve_mm and deg <= solve_deg and rest <= CONSTRAINT_TOL:
                break
            J = self.jacobian(x, res, state, use_orientation)
            g = J.T @ res
            # Una junta en su tope que querría seguir más allá se deja quieta en este paso: si no, arrastra a las demás a un sitio falso.
            stuck = ((x <= self.lower + 1e-9) & (g > 0)) | ((x >= self.upper - 1e-9) & (g < 0))
            J = np.where(stuck, 0.0, J)
            g = np.where(stuck, 0.0, g)
            A = J.T @ J
            diag = np.diag(A)
            improved = False
            for _ in range(12):
                damp = lam * (np.diag(np.maximum(diag, 1e-9)) + 1e-9 * np.eye(len(self.vars)))
                try:
                    step = np.linalg.solve(A + damp, -g)
                except np.linalg.LinAlgError:
                    break
                xn = self.clip(x + step)
                rn, sn = self.evaluate(xn, use_orientation)
                cn = float(rn @ rn)
                if cn < cost - 1e-14 or (cn <= cost and np.linalg.norm(step) > 1e-12 and np.allclose(xn, x + step)):
                    x, res, state, cost = xn, rn, sn, cn
                    lam = max(lam / 3, 1e-10)
                    improved = True
                    break
                lam = min(lam * 6, 1e12)
            if not improved:
                break
            if np.linalg.norm(step) < 1e-9:
                break
        return x, res, state

    # --- Soluciones ---------------------------------------------------------------------------

    @staticmethod
    def _periodic(j: Joint, i: int) -> bool:
        return j.type != "ball" and DOFS[j.type][i] == "r"

    @staticmethod
    def _near_angle(v: float, ref: float, lower: float | None, upper: float | None) -> float:
        k = round((ref - v) / 360.0)
        best = v + 360.0 * k
        if lower is not None and upper is not None:
            lo = math.ceil((lower - v) / 360.0)
            hi = math.floor((upper - v) / 360.0)
            if lo <= hi:
                k = min(max(k, lo), hi)
                best = v + 360.0 * k
        return best

    def _fold_x(self, x: np.ndarray, reference: dict[str, list[float]] | None) -> np.ndarray:
        out = x.copy()
        for col, v in enumerate(self.vars):
            if not self._periodic(v.joint, v.index) or v.joint.id in self.coupled_joints:
                continue
            ref = (reference or {}).get(v.joint.id)
            r = float(ref[v.index]) if ref and v.index < len(ref) else v.current
            out[col] = self._near_angle(float(x[col]), r, v.lower, v.upper)
        return out

    def _fold(self, values: dict[str, list[float]], reference: dict[str, list[float]] | None) -> dict[str, list[float]]:
        out = {}
        ref = reference or {}
        for jid, vals in values.items():
            j = self.doc.joints[jid]
            lims = limits_of(j)
            row = []
            for i, v in enumerate(vals):
                r = ref.get(jid, [v] * len(vals))[i] if jid in ref else (j.value if i == 0 else v)
                if self._periodic(j, i) and jid not in self.coupled_joints:
                    lim = lims[i] if i < len(lims) else None
                    v = self._near_angle(float(v), float(r), lim.lower if lim else None, lim.upper if lim else None)
                row.append(float(v))
            out[jid] = row
        return out

    def _distance(self, values: dict[str, list[float]], reference: dict[str, list[float]]) -> tuple[float, float, float]:
        deg2 = mm2 = 0.0
        for jid, vals in values.items():
            j = self.doc.joints[jid]
            ref = reference.get(jid)
            if ref is None:
                continue
            for i, v in enumerate(vals):
                if i >= len(ref):
                    continue
                d = float(v) - float(ref[i])
                if self._periodic(j, i):
                    d = (d + 180.0) % 360.0 - 180.0
                    deg2 += d * d
                else:
                    mm2 += d * d
        return math.sqrt(deg2 + mm2), math.sqrt(deg2), math.sqrt(mm2)

    def _candidate(self, x: np.ndarray, state: dict[str, Any], reference: dict[str, list[float]] | None) -> Candidate:
        xf = self._fold_x(x, reference)
        if abs(xf - x).max() > 1e-12:
            x = xf
            _, state = self.evaluate(x, use_orientation=self.orientation is not None)
        values, _ = self._joint_values(state["q"], state["t"])
        folded = self._fold(values, reference)
        pos_err = float(np.linalg.norm(state["point"] - self.target))
        if self.orientation is not None:
            rot_err = rotvec(self.orientation @ state["pmat"][:3, :3].T)
            deg_err = math.degrees(float(np.linalg.norm(rot_err)))
        else:
            deg_err = 0.0
        limits_ok = True
        for jid, vals in values.items():
            j = self.doc.joints[jid]
            for i, lim in enumerate(limits_of(j)):
                if lim is None or i >= len(vals):
                    continue
                if vals[i] < lim.lower - LIMIT_TOL or vals[i] > lim.upper + LIMIT_TOL:
                    limits_ok = False
        coupling_error = 0.0
        for cp in self.active_couplings:
            v1, v2 = values.get(cp.first), values.get(cp.second)
            if v1 is None or v2 is None:
                continue
            j2 = self.doc.joints[cp.second]
            scale = 1.0 if DOFS[j2.type][0] == "t" else math.radians(1) * self.arm
            coupling_error = max(coupling_error, abs(v2[0] - cp.ratio * v1[0]) * scale)
        return Candidate(x.copy(), folded, state["t"], state["point"], pos_err, deg_err,
                         state["loop_mm"], state["loop_deg"], coupling_error, limits_ok,
                         limits_ok and state["loop_mm"] <= 1e-2 and state["loop_deg"] <= 1e-2 and coupling_error <= 1e-2)

    def _same(self, a: dict[str, list[float]], b: dict[str, list[float]]) -> bool:
        if a.keys() != b.keys():
            return False
        for jid in a:
            j = self.doc.joints[jid]
            for i, (va, vb) in enumerate(zip(a[jid], b[jid], strict=False)):
                d = float(va) - float(vb)
                if self._periodic(j, i):
                    d = (d + 180.0) % 360.0 - 180.0
                    if abs(d) > DEDUPE_DEG:
                        return False
                elif abs(d) > DEDUPE_MM:
                    return False
        return True

    def seeds(self, reference: dict[str, list[float]] | None = None) -> list[np.ndarray]:
        base = self.clip(self.initial.copy())
        out = [base]
        n = len(self.vars)
        dist = float(np.linalg.norm(self.target - (self._forward(self._q(base))[self.body] @ self.home)[:3, 3]))
        levels: list[list[float]] = []
        for i, v in enumerate(self.vars):
            ref = float(base[i])
            if v.lower is not None and v.upper is not None:
                if abs(v.upper - v.lower) < 1e-12:
                    levels.append([v.lower])
                elif n <= 3:
                    steps = 4 if n <= 2 else 2
                    levels.append([v.lower + (v.upper - v.lower) * k / steps for k in range(steps + 1)])
                else:
                    levels.append([])
            elif n <= 2:
                scale = max(50.0, dist)
                if v.kind == "t":
                    levels.append([ref - scale, ref - scale / 2, ref, ref + scale / 2, ref + scale])
                else:
                    levels.append([ref + off for off in (-180.0, -90.0, 0.0, 90.0, 180.0)])
            elif v.kind == "t":
                scale = max(50.0, dist)
                levels.append([ref - scale, ref, ref + scale])
            else:
                levels.append([ref + off for off in (-120.0, 0.0, 120.0)])
        if n <= 3:
            # Producto cartesiano determinista.
            acc = [np.zeros(0)]
            for i in range(n):
                acc = [np.concatenate([a, [val]]) for a in acc for val in levels[i]]
            for row in acc:
                cand = np.array(row, float)
                if not any(np.allclose(cand, old, atol=1e-9) for old in out):
                    out.append(cand)
        else:
            for cand in self._spread(1, min(MAX_SEEDS_OPEN, 6 + 3 * n), dist):
                if not any(np.allclose(cand, old, atol=1e-9) for old in out):
                    out.append(cand)
        return out

    def _spread(self, first: int, count: int, dist: float) -> list[np.ndarray]:
        """Posiciones repartidas por todo el recorrido de las juntas, siempre las mismas (sucesión de Halton)."""
        base = self.clip(self.initial.copy())
        out = []
        for k in range(first, first + count):
            row = []
            for i, v in enumerate(self.vars):
                u = _halton(k, HALTON_BASES[i % len(HALTON_BASES)])
                if v.lower is not None and v.upper is not None:
                    row.append(v.lower + u * (v.upper - v.lower))
                elif v.kind == "t":
                    row.append(base[i] + (u - 0.5) * 2 * max(50.0, dist))
                else:
                    row.append(base[i] + (u - 0.5) * 360.0)
            out.append(self.clip(np.array(row, float)))
        return out

    def solve_all(self, reference: dict[str, list[float]] | None = None, use_orientation: bool = True,
                  tolerance_mm: float = DEFAULT_TOL_MM, tolerance_deg: float = DEFAULT_TOL_DEG) -> list[Candidate]:
        seeds = self.seeds(reference)
        tried = len(seeds)
        # Las de más solo se usan si las primeras no llegan, y basta con que llegue una.
        seeds += self._spread(MAX_SEEDS_OPEN + 1, MORE_SEEDS, self.arm)
        found: list[Candidate] = []
        relax_mm = max(1e-4, tolerance_mm * 0.05)
        relax_deg = max(1e-4, tolerance_deg * 0.05)
        for k, seed in enumerate(seeds):
            if k >= tried and found:
                break
            x, res, state = self.optimize(seed, use_orientation=use_orientation, max_iter=70,
                                          solve_mm=relax_mm, solve_deg=relax_deg)
            cand = self._candidate(x, state, reference)
            pos, deg, rest = self.status(res, use_orientation)
            reached = cand.error_mm <= tolerance_mm + 1e-6 and (self.orientation is None or not use_orientation or cand.error_deg <= tolerance_deg + 1e-6)
            if reached and cand.valid_constraints and rest <= max(CONSTRAINT_TOL * 10, 1e-2):
                if not any(self._same(cand.values, other.values) for other in found):
                    found.append(cand)
        return found

    def best_effort(self, reference: dict[str, list[float]] | None, use_orientation: bool = True) -> Candidate:
        """La configuración factible más cercana al destino, aunque no llegue."""
        seeds = self.seeds(reference)
        best: Candidate | None = None
        for seed in seeds:
            x, _, state = self.optimize(seed, use_orientation=use_orientation, max_iter=90, solve_mm=1e-5, solve_deg=1e-5)
            cand = self._candidate(x, state, reference)
            if not cand.valid_constraints:
                continue
            key = (cand.error_mm, cand.error_deg)
            if best is None or key < (best.error_mm, best.error_deg):
                best = cand
        if best is None:
            # Si ni siquiera se pudo cerrar el mecanismo, se devuelve el punto actual sin inventar nada.
            base = self.clip(self.initial.copy())
            _, state = self.evaluate(base, use_orientation)
            best = self._candidate(base, state, reference)
        return best

    def active_limits(self, candidate: Candidate, use_orientation: bool = True) -> list[dict[str, Any]]:
        """Topes de junta que impiden acercarse más: están en el borde y moverse hacia dentro no mejora."""
        x = candidate.x
        res0, _ = self.evaluate(x, use_orientation)
        cost0 = float(res0 @ res0)
        out = []
        h = 1e-3
        for col, v in enumerate(self.vars):
            for side, bound in (("lower", v.lower), ("upper", v.upper)):
                if bound is None or abs(x[col] - bound) > 2e-3:
                    continue
                inward = x.copy()
                inward[col] += h if side == "lower" else -h
                inward = self.clip(inward)
                if abs(inward[col] - x[col]) < 1e-9:
                    continue
                res1, _ = self.evaluate(inward, use_orientation)
                # Que apartarse del tope no ayude no basta: pasarlo tiene que acercar de verdad. En un brazo estirado del todo, los
                # topes de la pinza no son el motivo.
                slope = (res1 - res0) / (inward[col] - x[col])
                gain = float(slope @ res0) ** 2 / max(float(slope @ slope), 1e-12)
                if float(res1 @ res1) >= cost0 - 1e-9 and gain > 0.05 * cost0:
                    out.append({"joint": v.joint.id, "name": v.joint.name, "side": side, "value": round(float(x[col]), 4),
                                "limit": round(float(bound), 4), "unit": UNIT[v.kind]})
        for cut in self.active_cuts:
            vals = candidate.values.get(cut.id)
            if vals is None:
                continue
            for i, lim in enumerate(limits_of(cut)):
                if lim is None or i >= len(vals):
                    continue
                near_low = abs(vals[i] - lim.lower) <= 2e-3
                near_high = abs(vals[i] - lim.upper) <= 2e-3
                if near_low or near_high:
                    out.append({"joint": cut.id, "name": cut.name, "side": "lower" if near_low else "upper",
                                "value": round(float(vals[i]), 4), "limit": round(float(lim.lower if near_low else lim.upper), 4),
                                "unit": UNIT[DOFS[cut.type][i]]})
        # Sin duplicados.
        seen = set()
        unique = []
        for row in out:
            key = (row["joint"], row["side"])
            if key not in seen:
                seen.add(key)
                unique.append(row)
        return unique


def _halton(index: int, base: int) -> float:
    f, r = 1.0, 0.0
    i = index
    while i > 0:
        f /= base
        r += f * (i % base)
        i //= base
    return r


# --- Choques ----------------------------------------------------------------------------------


class Collision:
    """Comprueba cambios de solape respecto a la posición inicial, con las mallas de `shapes.py`."""

    def __init__(self, doc: Document, mech: Mechanism, store: Any, tolerance: float) -> None:
        self.doc, self.mech, self.store, self.tol = doc, mech, store, tolerance
        self.ids = [pid for pid, part in doc.parts.items() if part.visible and solid(store, part.geometry).closed]
        self.skipped = [pid for pid, part in doc.parts.items() if part.visible and pid not in self.ids]
        self.different = [(a, b) for i, a in enumerate(self.ids) for b in self.ids[i + 1:]
                          if mech.body_of[a] != mech.body_of[b]]
        self.home = {pid: pose_matrix(doc.parts[pid].home) for pid in self.ids}
        self.bounds = {pid: solid(store, doc.parts[pid].geometry).hull for pid in self.ids}
        self.current = {pid: pose_matrix(doc.parts[pid].pose) for pid in self.ids}
        self.base = {pair: self._depth(pair, self.current) for pair in self.different}
        self.accuracy = 0.0
        for pid in self.ids:
            g = doc.geometries[doc.parts[pid].geometry]
            diag = math.dist(g.bbox_min, g.bbox_max)
            self.accuracy = max(self.accuracy, diag * QUALITY["normal"][0])
        self.pairs = len(self.different)

    def _placed(self, pid: str, pose: dict[str, np.ndarray]) -> tuple[str, np.ndarray, np.ndarray]:
        m = pose[pid]
        return self.doc.parts[pid].geometry, m[:3, :3], m[:3, 3]

    def _depth(self, pair: tuple[str, str], pose: dict[str, np.ndarray]) -> tuple[float | None, list[float] | None]:
        a, b = pair
        pa, pb = self._placed(a, pose), self._placed(b, pose)
        if not touching(self.store, pa, pb):
            return None, None
        found = overlap(self.store, pa, pb)
        if found is None:
            return float("inf"), None
        return float(found[1]), [float(x) for x in found[2]]

    def _boxes(self, pid: str, pose: dict[str, np.ndarray]) -> tuple[np.ndarray, np.ndarray]:
        m = pose[pid]
        pts = self.bounds[pid] @ m[:3, :3].T + m[:3, 3]
        return pts.min(axis=0) - self.tol, pts.max(axis=0) + self.tol

    def check(self, t: dict[int, np.ndarray]) -> list[dict[str, Any]]:
        pose = dict(self.current)
        for pid in self.ids:
            body = self.mech.body_of[pid]
            if body in t:
                pose[pid] = t[body] @ self.home[pid]
        boxes = {pid: self._boxes(pid, pose) for pid in self.ids}
        out = []
        touched = 0
        for pair in self.different:
            a, b = pair
            if not ((boxes[a][0] <= boxes[b][1]).all() and (boxes[b][0] <= boxes[a][1]).all()):
                continue
            touched += 1
            depth, point = self._depth(pair, pose)
            if depth is None:
                continue
            base = self.base[pair][0]
            base_depth = 0.0 if base in (None, float("inf")) else base
            if base == float("inf"):
                continue
            if depth > base_depth + self.tol:
                out.append({"a": a, "b": b, "a_name": self.doc.parts[a].name, "b_name": self.doc.parts[b].name,
                            "depth_mm": None if depth == float("inf") else round(depth, 4),
                            "point": None if point is None else [round(x, 3) for x in point]})
        self.last_touched = touched
        return out


# --- Comando ----------------------------------------------------------------------------------


def _resolve_source(ctx: Context, p: ReachParams) -> tuple[str, np.ndarray]:
    face_id = None
    if isinstance(p.face, FaceRef):
        face_id = p.face.face
        if p.part is None:
            p_part = p.face.part
        elif p.face.part != p.part:
            raise A3DError("params_invalid", "La cara y la pieza no son la misma.", status=422,
                           hint="Pasa `face` de `part` o quita `part`.")
        else:
            p_part = p.part
    elif isinstance(p.face, str):
        p_part = p.part
        face_id = p.face
    else:
        p_part = p.part
    if p_part is None:
        raise A3DError("params_invalid", "Falta la pieza.", status=422, hint="Indica `part`, o un `face` con su pieza.")
    part = ctx.part(p_part)
    if p.point is not None and face_id is not None:
        raise A3DError("params_invalid", "Elige un punto o una cara, no los dos.", status=422,
                       hint="Quita `point` o `face`.")
    if p.point is None and face_id is None:
        raise A3DError("params_invalid", "Falta el punto o la cara que seguir.", status=422,
                       hint="Indica `point` en mm locales, o `face` con el id de una cara.")
    if face_id is not None:
        faces = ctx.doc.geometries[part.geometry].faces
        face = next((f for f in faces if f.id == face_id), None)
        if face is None:
            raise NotFound("face", face_id, [f.id for f in faces])
        return p_part, np.array(face.center, float)
    return p_part, np.array(p.point, float)


def _orientation(value: Quat | None) -> np.ndarray | None:
    if value is None:
        return None
    q = np.array(value, float)
    n = float(np.linalg.norm(q))
    if not np.isfinite(n) or n < 1e-9:
        raise A3DError("params_invalid", "La orientación no puede ser un cuaternión cero.", status=422,
                       hint="Usa un cuaternión unitario [x, y, z, w].")
    return rot(q / n)


def _joints_payload(problem: Problem, values: dict[str, list[float]]) -> tuple[dict[str, float], list[dict[str, Any]]]:
    primary: dict[str, float] = {}
    rows = []
    for jid in sorted(values):
        j = problem.doc.joints[jid]
        vals = values[jid]
        primary[jid] = round(float(vals[0]), 6) + 0.0
        rows.append({"id": jid, "name": j.name, "type": j.type, "value": round(float(vals[0]), 6) + 0.0,
                     "unit": UNIT[DOFS[j.type][0]] if DOFS[j.type] else "",
                     "values": [round(float(v), 6) + 0.0 for v in vals],
                     "units": [UNIT[k] for k in DOFS[j.type]]})
    return primary, rows


def _collision_note(collision: Collision | None, checked: bool) -> dict[str, Any]:
    if not checked or collision is None:
        return {"checked": False, "approximate": True,
                "note": "No se comprobaron choques. Pon avoid=true para mirarlos en la solución y en el camino."}
    out = {"checked": True, "approximate": True, "pairs": collision.pairs, "accuracy_mm": round(collision.accuracy, 4),
           "note": "Se miraron las mallas de las piezas visibles en las posiciones calculadas. No encontrar un choque no demuestra "
                   "que no lo haya: las mallas son aproximadas y el recorrido se muestrea."}
    if collision.skipped:
        out["skipped_open_meshes"] = collision.skipped[:20]
        out["note"] += f" Se omitieron {len(collision.skipped)} pieza(s) de malla abierta: no se puede medir si chocan."
    return out


def _closest_error(problem: Problem, cand: Candidate, reference: dict[str, list[float]] | None,
                   index: int | None = None) -> A3DError:
    limits = problem.active_limits(cand, use_orientation=True)
    if limits:
        names = ", ".join(f"«{x['name']}» ({x['side']}, {x['value']:g} {x['unit']})" for x in limits[:4])
        reason = f"Lo impide el tope de {names}."
        hint = "Cambia el destino, acerca el alcance con otra junta o amplía el tope con joints.update."
    elif problem.active_cuts:
        reason = "Lo impide el cierre del lazo del mecanismo."
        hint = "El destino queda fuera de lo que permite el lazo; elige otro punto o revisa las juntas."
    else:
        reason = "El mecanismo no da más de sí: ningún tope de junta lo frena, le falta largo."
        hint = "Acerca el destino, acerca la base o alarga el mecanismo."
    closest_values = {k: round(float(v[0]), 4) for k, v in cand.values.items()}
    details = {
        "closest": {"point": [round(float(x), 4) + 0.0 for x in cand.point], "error_mm": round(cand.error_mm, 4),
                    "error_deg": round(cand.error_deg, 4), "values": closest_values},
        "closest_point": [round(float(x), 4) + 0.0 for x in cand.point],
        "closest_values": closest_values,
        "error_mm": round(cand.error_mm, 4), "error_deg": round(cand.error_deg, 4),
        "blocked_by": limits, "limits": limits, "reason": reason,
    }
    if index is not None:
        details["index"] = index
    message = f"No encontré cómo llegar a ese destino: lo más cerca que queda es a {cand.error_mm:.4g} mm y {cand.error_deg:.4g}°. {reason}"
    return A3DError("reach_unreachable", message, status=422, hint=hint, details=details)


def _slerp(a: np.ndarray, b: np.ndarray, t: float) -> np.ndarray:
    """Interpola dos cuaterniones unitarios [x, y, z, w]."""
    dot = float(a @ b)
    if dot < 0:
        b, dot = -b, -dot
    if dot > 0.9995:
        q = a + t * (b - a)
        return q / np.linalg.norm(q)
    theta = math.acos(max(-1.0, min(1.0, dot)))
    s = math.sin(theta)
    return (math.sin((1 - t) * theta) / s) * a + (math.sin(t * theta) / s) * b


def _follow(problem: Problem, previous: Candidate, prev_target: np.ndarray, prev_orientation: np.ndarray | None,
            target: np.ndarray, orientation: np.ndarray | None, steps: int, tolerance_mm: float,
            tolerance_deg: float, collision: Collision | None = None, segment_index: int = 0) -> tuple[Candidate | None, float | None, list[dict[str, Any]]]:
    """Sigue el tramo desde `previous` sin cambiar de rama. Devuelve (candidato, fracción donde falla, choques vistos)."""
    x0 = previous.x.copy()
    use_orientation = orientation is not None
    problem.target, problem.orientation = target, orientation
    solve_mm = max(1e-4, tolerance_mm * 0.05)
    solve_deg = max(1e-4, tolerance_deg * 0.05)
    # Primero se intenta el destino directo desde la solución anterior: si converge, se ha seguido esa rama.
    x, res, state = problem.optimize(x0, use_orientation=use_orientation, max_iter=50, solve_mm=solve_mm, solve_deg=solve_deg)
    pos, deg, rest = problem.status(res, use_orientation)
    cols: list[dict[str, Any]] = []
    if pos <= tolerance_mm + 1e-5 and (not use_orientation or deg <= tolerance_deg + 1e-5) and rest <= max(CONSTRAINT_TOL * 10, 1e-2):
        cand = problem._candidate(x, state, previous.values)
        if cand.valid_constraints:
            if collision is not None:
                x = cand.x
                n = int(max(4, min(30, math.ceil(max(float(np.linalg.norm(x - x0)), 1.0) / 3.0))))
                for k in range(1, n + 1):
                    frac = k / n
                    t_mid = problem.intermediate(x0, x, frac)
                    if t_mid is None:
                        continue
                    for item in collision.check(t_mid):
                        cols.append({"index": segment_index, "fraction": round(frac, 4), **item})
            return cand, None, cols

    # Si el salto era grande, se prueba paso a paso por la recta del destino.
    qa = qb = None
    if prev_orientation is not None and orientation is not None:
        qa, qb = _matrix_to_quat(prev_orientation), _matrix_to_quat(orientation)
    x = x0
    for k in range(1, steps + 1):
        f = k / steps
        tgt = prev_target + (target - prev_target) * f
        ori_tgt = orientation
        if use_orientation and prev_orientation is not None and orientation is not None:
            ori_tgt = rot(_slerp(qa, qb, f))
        problem.target, problem.orientation = tgt, ori_tgt
        x, res, state = problem.optimize(x, use_orientation=use_orientation, max_iter=35, solve_mm=solve_mm, solve_deg=solve_deg)
        pos, deg, rest = problem.status(res, use_orientation)
        if pos > tolerance_mm + 1e-5 or (use_orientation and deg > tolerance_deg + 1e-5) or rest > max(CONSTRAINT_TOL * 10, 1e-2):
            problem.target, problem.orientation = target, orientation
            return None, (k - 1) / steps, cols
        cand = problem._candidate(x, state, previous.values)
        if not cand.valid_constraints:
            problem.target, problem.orientation = target, orientation
            return None, (k - 1) / steps, cols
        x = cand.x
        if collision is not None:
            for item in collision.check(state["t"]):
                cols.append({"index": segment_index, "fraction": round(f, 4), **item})
    problem.target, problem.orientation = target, orientation
    cand = problem._candidate(x, state, previous.values)
    return cand, None, cols


@command("joints.reach", "Llevar un punto a un sitio", kind="edit", merge=True, examples=[
    {"part": "p_brazo", "point": [120, 0, 0], "target": [80, 60, 0]},
    {"part": "p_brazo", "point": [120, 0, 0], "path": [[80, 0, 0], [40, 40, 0]], "avoid": True, "preview": True}
])
def reach(ctx: Context, p: ReachParams) -> dict[str, Any]:
    """Lleva un punto o el centro de una cara de una pieza a un destino del mundo, moviendo las juntas con la cinemática
    de joints.set_value: respeta topes, acoples y lazos y prueba posiciones de partida deterministas. Devuelve `values`
    (valor principal por junta, grados o mm), `joints`, `error_mm`, `error_deg`, `solutions` y `chosen` (la más cercana
    a la actual). Si no llega, falla con `reach_unreachable` (422) y da el punto más cercano y el tope en `details`.
    Con `path` encadena destinos y dice en `jumps` dónde salta; con `avoid` mira choques en la solución y el camino
    (aproximado sobre mallas: no encontrar uno no demuestra que no lo haya). `preview` no mueve nada; sin él queda
    como un paso deshacible."""
    source, local_point = _resolve_source(ctx, p)
    orientation = _orientation(p.orientation)
    has_target = p.target is not None
    has_path = p.path is not None
    if has_target == has_path:
        raise A3DError("params_invalid", "Indica `target` o `path`, uno de los dos.", status=422,
                       hint="Para un destino usa target; para varios, path.")
    if p.path is not None:
        for row in p.path:
            if len(row.target) != 3:
                raise A3DError("params_invalid", "Cada punto del camino necesita un destino de tres coordenadas.", status=422)
    ctx.part(source)
    doc = ctx.doc
    mech = Mechanism.build(doc)
    if has_target:
        problem = Problem(doc, mech, source, local_point, np.array(p.target, float), orientation)
        current_values = {jid: mech.values(doc.joints[jid]) for jid in problem.active_joints
                          if jid in doc.joints and doc.joints[jid].type != "fixed"}
        collision = Collision(doc, mech, ctx.geometry, p.collision_tolerance_mm) if p.avoid else None
        found = problem.solve_all(current_values, use_orientation=orientation is not None,
                                  tolerance_mm=p.tolerance_mm, tolerance_deg=p.tolerance_deg)
        if not found:
            best = problem.best_effort(current_values, use_orientation=orientation is not None)
            if (best.valid_constraints and best.error_mm <= p.tolerance_mm + 1e-3
                    and (orientation is None or best.error_deg <= p.tolerance_deg + 1e-3)):
                found = [best]
            else:
                raise _closest_error(problem, best, current_values)
        chosen, distance_info = _choose(problem, found, current_values, collision)
        values = chosen.values
        primary, rows = _joints_payload(problem, values)
        changed, moved = _apply(ctx, problem, chosen, p.preview)
        collisions = chosen.collisions or []
        result = {
            "reached": True, "target": [round(float(x), 4) + 0.0 for x in p.target],
            "point": [round(float(x), 4) + 0.0 for x in chosen.point],
            "error_mm": round(chosen.error_mm, 6) + 0.0, "error_deg": round(chosen.error_deg, 6) + 0.0,
            "solutions": len(found), "chosen": distance_info, "why": distance_info["why"],
            "values": primary, "all_values": values, "joints": rows,
            "preview": p.preview, "moved_parts": moved, "would_move": changed,
            "clear": (not collisions) if p.avoid else None,
            "collisions": collisions, "collision_check": _collision_note(collision, p.avoid),
        }
        if p.avoid:
            result["collision_check"]["touched_pairs"] = getattr(collision, "last_touched", 0)
        ctx.label = f"Llevar «{doc.parts[source].name}»"
        return result

    # Camino con varios destinos.
    rows_out: list[dict[str, Any]] = []
    candidates: list[Candidate] = []
    jumps: list[dict[str, Any]] = []
    all_collisions: list[dict[str, Any]] = []
    collision = Collision(doc, mech, ctx.geometry, p.collision_tolerance_mm) if p.avoid else None
    reference = {jid: mech.values(doc.joints[jid]) for jid in mech.doc.joints
                 if doc.joints[jid].type != "fixed"}
    prev_cand: Candidate | None = None
    prev_target: np.ndarray | None = None
    prev_orientation: np.ndarray | None = None
    first_problem: Problem | None = None
    for index, row in enumerate(p.path or []):
        target = np.array(row.target, float)
        ori = _orientation(row.orientation)
        problem = Problem(doc, mech, source, local_point, target, ori)
        if first_problem is None:
            first_problem = problem
        found = problem.solve_all(reference, use_orientation=ori is not None,
                                  tolerance_mm=p.tolerance_mm, tolerance_deg=p.tolerance_deg)
        if not found:
            best = problem.best_effort(reference, use_orientation=ori is not None)
            if (best.valid_constraints and best.error_mm <= p.tolerance_mm + 1e-3
                    and (ori is None or best.error_deg <= p.tolerance_deg + 1e-3)):
                found = [best]
            else:
                raise _closest_error(problem, best, reference, index=index)
        if prev_cand is None or prev_target is None:
            chosen, dist_info = _choose(problem, found, reference, collision)
            continuous = True
            jump = None
        else:
            dist = float(np.linalg.norm(target - prev_target))
            ang = 0.0
            if prev_orientation is not None and ori is not None:
                q1, q2 = _matrix_to_quat(prev_orientation), _matrix_to_quat(ori)
                ang = math.degrees(2 * math.acos(min(1.0, abs(float(q1 @ q2)))))
            steps = int(max(1, min(60, max(math.ceil(dist / 3.0), math.ceil(ang / 3.0)))))
            cont, failed_at, path_cols = _follow(problem, prev_cand, prev_target, prev_orientation, target, ori, steps,
                                                 p.tolerance_mm, p.tolerance_deg, collision, index)
            # El optimizador pudo cambiar target/orientation durante el tramo.
            problem.target, problem.orientation = target, ori
            if cont is not None and cont.valid_constraints:
                chosen = cont
                if not any(problem._same(chosen.values, other.values) for other in found):
                    found.append(chosen)
                dist_info = _chosen_info(problem, chosen, reference, len(found), 0, "continuous_from_previous")
                continuous = True
                jump = None
            else:
                chosen, dist_info = _choose(problem, found, reference, collision)
                continuous = False
                jump = {"index": index, "between": [index - 1, index], "fraction": round(failed_at or 0.0, 4),
                        "target": [round(float(x), 4) + 0.0 for x in target],
                        "distance": round(chosen.distance, 4),
                        "reason": "No hay un camino continuo desde la solución anterior; se ha pasado a la más cercana."}
                jumps.append(jump)
        if collision is not None:
            if continuous and prev_cand is not None:
                cols = path_cols
            else:
                cols = collision.check(chosen.t)
                for item in cols:
                    item["index"] = index
                    item["fraction"] = 1.0 if prev_cand is None else None
            first: dict[tuple[int, str, str], dict[str, Any]] = {}
            for item in cols:
                key = (int(item.get("index", index)), item["a"], item["b"])
                old = first.get(key)
                if old is None or (item.get("fraction") is not None and (old.get("fraction") is None or item["fraction"] < old["fraction"])):
                    first[key] = item
            cols = list(first.values())
            chosen.collisions = cols
            for item in cols:
                all_collisions.append({"index": item.get("index"), "fraction": item.get("fraction"),
                                       **{k: v for k, v in item.items() if k not in ("index", "fraction")}})
        else:
            chosen.collisions = []
        primary, joint_rows = _joints_payload(problem, chosen.values)
        row_out = {
            "index": index, "target": [round(float(x), 4) + 0.0 for x in target],
            "point": [round(float(x), 4) + 0.0 for x in chosen.point],
            "error_mm": round(chosen.error_mm, 6) + 0.0, "error_deg": round(chosen.error_deg, 6) + 0.0,
            "solutions": len(found), "chosen": dist_info, "why": dist_info["why"], "values": primary,
            "all_values": chosen.values, "joints": joint_rows, "continuous": continuous, "jump": jump,
            "collisions": chosen.collisions,
        }
        rows_out.append(row_out)
        candidates.append(chosen)
        reference = chosen.values
        prev_cand, prev_target, prev_orientation = chosen, target, ori
    final = candidates[-1]
    changed, moved = _apply(ctx, first_problem or problem, final, p.preview)
    primary, _ = _joints_payload(problem, final.values)
    result = {
        "reached": True, "path": rows_out, "count": len(rows_out),
        "error_mm": max(r["error_mm"] for r in rows_out), "error_deg": max(r["error_deg"] for r in rows_out),
        "solutions": [r["solutions"] for r in rows_out],
        "continuous": not jumps, "jumps": jumps,
        "values": primary, "all_values": final.values,
        "preview": p.preview, "moved_parts": moved, "would_move": changed,
        "clear": (not all_collisions) if p.avoid else None,
        "collisions": all_collisions, "collision_check": _collision_note(collision, p.avoid),
    }
    if p.avoid:
        result["collision_check"]["touched_pairs"] = getattr(collision, "last_touched", 0)
    ctx.label = f"Llevar «{doc.parts[source].name}»"
    return result


def _matrix_to_quat(r: np.ndarray) -> np.ndarray:
    """Cuaternión [x, y, z, w] de una matriz de giro."""
    from .shapes import quat
    return np.array(quat(r), float)


def _chosen_info(problem: Problem, cand: Candidate, reference: dict[str, list[float]], total: int, index: int, why: str) -> dict[str, Any]:
    d, dd, dm = problem._distance(cand.values, reference)
    return {"why": why, "distance": round(d, 4), "distance_deg": round(dd, 4), "distance_mm": round(dm, 4),
            "solutions_considered": total, "index": index}


def _choose(problem: Problem, found: list[Candidate], reference: dict[str, list[float]],
            collision: Collision | None) -> tuple[Candidate, dict[str, Any]]:
    for cand in found:
        if collision is not None:
            cand.collisions = collision.check(cand.t)
        else:
            cand.collisions = []
        cand.distance, cand.distance_deg, cand.distance_mm = problem._distance(cand.values, reference)
    pool = found
    avoided = False
    if collision is not None:
        clear = [c for c in found if not c.collisions]
        if clear:
            if len(clear) != len(found):
                avoided = True
            pool = clear
    order = sorted(range(len(found)), key=lambda i: (found[i].distance, found[i].error_mm, found[i].error_deg))
    pool_ids = {id(c) for c in pool}
    ordered_pool = [i for i in order if id(found[i]) in pool_ids]
    best_i = ordered_pool[0]
    best = found[best_i]
    why = "closest_to_current"
    if avoided:
        why = "closest_to_current_without_collision"
    info = _chosen_info(problem, best, reference, len(found), best_i, why)
    if avoided:
        info["avoided_colliding_solutions"] = len(found) - len(pool)
    return best, info


def _apply(ctx: Context, problem: Problem, cand: Candidate, preview: bool) -> tuple[list[str], list[str]]:
    """Mueve el documento como joints.set_value: aplica la transformación y deja los valores al día."""
    if preview:
        # Se calcula qué piezas cambiarían sin tocar el documento.
        changed = []
        for body, d in cand.t.items():
            for pid in problem.mech.bodies[body]:
                part = ctx.doc.parts[pid]
                pose = d @ pose_matrix(part.home)
                if np.abs(pose - pose_matrix(part.pose)).max() > 1e-7:
                    changed.append(pid)
        return sorted(set(changed)), []
    moved = problem.mech.apply(cand.t)
    for jid, vals in cand.values.items():
        if jid in ctx.doc.joints:
            ctx.doc.joints[jid].value = round(float(vals[0]), 6) + 0.0
    from .joints import refresh_values
    refresh_values(ctx.doc)
    return moved, moved
