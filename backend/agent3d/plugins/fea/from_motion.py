"""Resistencia a partir de una simulación: de las fuerzas de cada junta a la tensión de cada pieza.

La física del movimiento ya deja cada cuerpo en equilibrio. Aquí se reparte ese equilibrio pieza a pieza:
juntas con su fuerza y su par vectoriales, contactos con su punto, peso e inercia punto a punto del volumen.
Como las cargas ya se equilibran, no se inventa una sujeción: se fijan los seis grados de libertad sobrantes
en tres puntos de reacción casi nula y se comprueba que la reacción sea pequeña. Si el desequilibrio pasa
del 2 %, no se da un factor como bueno.
"""

from __future__ import annotations

import math
import shutil
import tempfile
import time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
from pydantic import Field
from scipy.spatial import cKDTree

from ...core.bus import Context, Params, command
from ...core.errors import A3DError, Cancelled
from ...core.materials import ELASTOMERS, family
from ...core.models import Document, Geometry
from ...core.project import new_id
from ..motion.kinematics import inverse, pose_matrix
from ..motion.mjc import part_mass
from ..motion.run import _raw as motion_raw
from ..motion.shapes import solid
from ..motion.simulate import decode
from ..print.check import rotation
from . import drives as driving
from . import mesh as msh
from . import paths as load_paths
from . import results, solver, tools
from .run import (
    Quality,
    _mesh,
    _sig,
    peak,
    prune,
    sharp_nodes,
    tensors,
    von_mises,
)
from .study import usable

GRAVITY = np.array([0.0, 0.0, -9.81])
MOST = 12  # piezas que se calculan si no se dice cuáles
TOL = 0.02  # 2 % de desequilibrio máximo para dar un factor

# --- Pequeñas utilidades ----------------------------------------------------------------------


def _pose_matrix(position: Any, quat: Any) -> tuple[np.ndarray, np.ndarray]:
    return rotation(quat), np.asarray(position, float)


def _load(kind: str, name: str, point: np.ndarray, force: np.ndarray, torque: np.ndarray, **more: Any) -> dict[str, Any]:
    return {"kind": kind, "name": name, "point": np.asarray(point, float), "force": np.asarray(force, float),
            "torque": np.asarray(torque, float), **more}


def _norm(v: np.ndarray) -> float:
    return float(np.linalg.norm(v))


def _perp(a: np.ndarray) -> np.ndarray:
    e = np.eye(3)[int(np.argmin(np.abs(a)))]
    v = np.cross(a, e)
    n = float(np.linalg.norm(v))
    return v / n if n > 1e-15 else np.array([1.0, 0.0, 0.0])


def _round(v: Any, digits: int = 4) -> list[float]:
    return [round(float(x), digits) + 0.0 for x in v]


# --- La simulación y la geometría de sus piezas ------------------------------------------------


@dataclass
class PartInfo:
    pid: str
    part: Any
    geo: Geometry
    solid: Any
    mass: float
    density: float  # kg/m³ usada por la física
    known_density: bool
    com_local: np.ndarray  # mm
    inertia_local: np.ndarray  # kg·m² respecto al centro de masa, ejes locales
    home_inv: np.ndarray
    home_R: np.ndarray
    home_pos: np.ndarray
    diagonal: float
    radius: float  # longitud característica para comparar pares con fuerzas, mm


def _part_info(ctx: Context, doc: Document, pid: str) -> PartInfo:
    part = doc.parts[pid]
    geo = doc.geometries[part.geometry]
    s = solid(ctx.geometry, part.geometry)
    mass, known = part_mass(doc, ctx.geometry, pid)
    material = doc.materials.get(part.material or "")
    density = part.density or (material.density if material else None) or 1000.0
    inertia = s.inertia * (mass / s.volume) * 1e-6 if s.volume > 1e-9 else np.zeros((3, 3))
    home_R, home_pos = rotation(part.home.quat), np.asarray(part.home.position, float)
    home_inv = inverse(pose_matrix(part.home))
    diag = math.dist(geo.bbox_min, geo.bbox_max)
    return PartInfo(pid, part, geo, s, mass, float(density), known, np.asarray(geo.center_of_mass, float),
                    (inertia + inertia.T) / 2, home_inv, home_R, home_pos, diag, max(0.25 * diag, 1.0))


# --- Cargas por parte y por instante ----------------------------------------------------------


def _net_external(loads: list[dict[str, Any]]) -> tuple[np.ndarray, np.ndarray]:
    force, moment = np.zeros(3), np.zeros(3)
    for item in loads:
        force += item["force"]
        moment += item["torque"] + np.cross(item["point"], item["force"])
    return force, moment


def _frame_loads(doc: Document, run: Any, frame: int, info: dict[str, PartInfo], paths: load_paths.Paths,
                 joint_meta: list[tuple[Any, str | None, str, int]], drives: list[driving.Drive]) -> tuple[dict[str, list[dict[str, Any]]], dict[str, tuple[np.ndarray, np.ndarray]]]:
    run_parts = run.head["parts"]
    poses: dict[str, tuple[np.ndarray, np.ndarray]] = {}
    loads: dict[str, list[dict[str, Any]]] = {pid: [] for pid in run_parts if pid in doc.parts}
    for i, pid in enumerate(run_parts):
        if pid in doc.parts:
            R, pos = _pose_matrix(run.poses[frame, i, :3], run.poses[frame, i, 3:])
            poses[pid] = (R, pos)
    params = run.head.get("params") or {}
    g = np.asarray(params.get("gravity", GRAVITY), float)
    # Peso e inercia de cada pieza, con la aceleración de su centro de masas.
    for i, pid in enumerate(run_parts):
        if pid not in loads:
            continue
        R, pos = poses[pid]
        it = info[pid]
        body_idx = int(run.part_body[i])
        kin = run.kinematics[frame, body_idx] if run.kinematics is not None else np.zeros(12)
        body_com, a_body, alpha, omega = kin[:3], kin[3:6], kin[6:9], kin[9:12]
        part_com = R @ it.com_local + pos
        if body_idx > 0:
            r_m = (part_com - body_com) * 1e-3
            a_com = a_body + np.cross(alpha, r_m) + np.cross(omega, np.cross(omega, r_m))
            inertia_world = R @ it.inertia_local @ R.T
            moment = -(inertia_world @ alpha + np.cross(omega, inertia_world @ omega)) * 1000.0
        else:
            a_com, moment = np.zeros(3), np.zeros(3)
        force = it.mass * (g - a_com)
        loads[pid].append(_load("body", "Peso e inercia", part_com, force, moment, body=True))
    # Lo que se hacen dientes, correas y roscas, en su sitio; su junta deja de cargar con ello.
    relief: dict[str, tuple[np.ndarray, np.ndarray]] = {}
    for d in drives:
        turn, move = _since_home(poses, info, d.base) if d.base else (np.eye(3), np.zeros(3))
        spot, end, force, twist = d.on_first(float(run.efforts[d.id][frame]))
        axis, centers = turn @ d.axis, [turn @ x + move for x in d.centers]
        for own, (pid, jid, side, at, sign) in enumerate(zip(d.parts, d.joints, d.signs, (spot, end), (1, -1), strict=True)):
            at, f, m = turn @ at + move, sign * (turn @ force), sign * (turn @ twist)
            loads[pid].append(_load("drive", f"{driving.WHAT[d.kind]} de «{d.name}»", at, f, m, drive=d, own=own, axis=axis, centers=centers))
            was = relief.get(jid, (np.zeros(3), np.zeros(3)))
            relief[jid] = was[0] - side * f, was[1] - side * (m + np.cross(at, f))
    # Juntas móviles: la simulación guarda la fuerza de la base sobre la pieza hija.
    for j, parent, child, jindex in joint_meta:
        row = run.wrenches[frame, jindex] if run.wrenches is not None else np.zeros(9)
        point, force, torque = np.asarray(row[:3], float), np.asarray(row[3:6], float), np.asarray(row[6:9], float)
        if j.id in relief:
            force, torque = force + relief[j.id][0], torque + relief[j.id][1] - np.cross(point, relief[j.id][0])
        if j.id in paths.joints:
            turn_c, turn_p = _since_home(poses, info, child)[0], None if parent is None else _since_home(poses, info, parent)[0]
            for bond, at, f, m in load_paths.split_joint(paths, j.id, turn_c.T @ force, turn_c.T @ torque):
                spot, f, m = point + turn_c @ (at - np.asarray(j.origin, float)), turn_c @ f, turn_c @ m
                if bond.a in loads:
                    loads[bond.a].append(_load("joint", j.name, spot, f, m, joint=j.id, side="child", bond=bond, sign=1))
                if bond.b in loads and turn_p is not None:
                    loads[bond.b].append(_load("joint", j.name, spot, -f, -m, joint=j.id, side="parent", bond=bond, sign=-1))
            continue
        if child in loads:
            loads[child].append(_load("joint", j.name, point, force, torque, joint=j.id, side="child"))
        if parent is not None and parent in loads:
            loads[parent].append(_load("joint", j.name, point, -force, -torque, joint=j.id, side="parent"))
    # Cargas externas declaradas en motion.simulate (por ejemplo, un peso colgado en la punta).
    now_s = float(run.times[frame])
    for item in run.applied:
        idx = int(item.get("part", -1))
        if idx < 0 or idx >= len(run_parts) or not (float(item.get("start", 0.0)) <= now_s <= float(item.get("end", 1e9))):
            continue
        pid = run_parts[idx]
        if pid not in loads or pid not in poses:
            continue
        R, pos = poses[pid]
        point = R @ np.asarray(item["at"], float) + pos
        loads[pid].append(_load("external", "Carga externa", point, np.asarray(item["force"], float),
                                np.asarray(item["torque"], float)))
    # Contactos, con su punto y su momento respecto a ese punto.
    if run.contact_frames is not None:
        for row in run.contact_frames[frame]:
            a_idx, b_idx = int(round(float(row[0]))), int(round(float(row[1])))
            if b_idx < 0 or b_idx >= len(run_parts):
                continue
            pid_b = run_parts[b_idx]
            pid_a = run_parts[a_idx] if a_idx >= 0 and a_idx < len(run_parts) else None
            point, force, torque = np.asarray(row[2:5], float), np.asarray(row[5:8], float), np.asarray(row[8:11], float)
            name_a = "el suelo" if pid_a is None else f"«{doc.parts[pid_a].name}»"
            name = f"Contacto con {name_a}"
            if pid_b in loads:
                loads[pid_b].append(_load("contact", name, point, force, torque, other=pid_a))
            if pid_a is not None and pid_a in loads:
                loads[pid_a].append(_load("contact", f"Contacto con «{doc.parts[pid_b].name}»", point, -force, -torque, other=pid_b))
    # Lo que se transmiten las piezas de un mismo cuerpo, por donde se tocan.
    nets = {pid: _net_external(items) for pid, items in loads.items()}
    for group in paths.groups:
        turn, move = _since_home(poses, info, group.nodes[0])
        origin = turn @ group.origin + move
        local = {x: (turn.T @ nets[x][0], turn.T @ (nets[x][1] - np.cross(origin, nets[x][0]))) for x in group.nodes}
        passed, held = load_paths.inner(group, local)
        for bond, at, f, m in passed:
            spot, f, m = turn @ at + move, turn @ f, turn @ m
            for me, other, sign in ((bond.a, bond.b, 1), (bond.b, bond.a, -1)):
                name = f"Unión con «{doc.parts[other].name}»"
                loads[me].append(_load("fixed_joint", name, spot, sign * f, sign * m, joint=bond.joint, side="child" if sign > 0 else "parent",
                                       bond=bond if bond.points is not None else None, sign=sign))
        for pid, (f, m) in held.items():
            jid = paths.ground.get(pid)
            if jid is not None:
                loads[pid].append(_load("fixed_joint", f"Junta fija «{doc.joints[jid].name}»", origin, turn @ f, turn @ m, joint=jid, side="child"))
    return loads, poses


def _since_home(poses: dict[str, tuple[np.ndarray, np.ndarray]], info: dict[str, PartInfo], pid: str) -> tuple[np.ndarray, np.ndarray]:
    """Giro y avance de una pieza desde el conjunto montado."""
    R, pos = poses[pid]
    turn = R @ info[pid].home_R.T
    return turn, pos - turn @ info[pid].home_pos


def _load_score(items: list[dict[str, Any]], origin: np.ndarray, radius: float) -> tuple[float, float]:
    total = contact = 0.0
    for item in items:
        moment = item["torque"] + np.cross(item["point"] - origin, item["force"])
        score = _norm(item["force"]) + _norm(moment) / radius
        total += score
        if item["kind"] == "contact":
            contact += score
    return total, contact


# --- Instantes: lo que de verdad carga cada pieza ---------------------------------------------


def _contact_durations(run: Any) -> dict[tuple[int, int], float]:
    run_parts = run.head["parts"]
    index = {pid: i for i, pid in enumerate(run_parts)}
    out: dict[tuple[int, int], float] = {}
    for item in (run.head.get("summary") or {}).get("contacts", []):
        a, b = item.get("a"), item.get("b")
        if b not in index:
            continue
        if a is None:
            key = (-1, index[b])
        elif a in index:
            key = tuple(sorted((index[a], index[b])))  # type: ignore[assignment]
        else:
            continue
        out[key] = float(item.get("contact_time_s", 0.0))
    return out


def _choose_instants(series: np.ndarray, contact: np.ndarray, times: np.ndarray, run: Any, instants: int) -> tuple[list[dict[str, Any]], dict[str, Any] | None]:
    n = len(series)
    if n == 0:
        return [], None
    dt_physics = float((run.head.get("params") or {}).get("timestep_ms", 1.0 if (run.head.get("summary") or {}).get("draft") else 0.5)) * 1e-3
    durations = _contact_durations(run)
    active_pair_count: dict[tuple[int, int], int] = defaultdict(int)
    active_here: list[list[tuple[int, int]]] = [[] for _ in range(n)]
    if run.contact_frames is not None:
        for f, rows in enumerate(run.contact_frames):
            for row in rows:
                key = (int(round(float(row[0]))), int(round(float(row[1]))))
                active_here[f].append(key)
                active_pair_count[key] += 1
    spikes: set[int] = set()
    for f in range(n):
        value = float(series[f])
        if value <= 1e-12:
            continue
        share = float(contact[f]) / value
        if share < 0.5:
            continue
        prev = float(series[f - 1]) if f > 0 else 0.0
        nxt = float(series[f + 1]) if f + 1 < n else 0.0
        if value >= 1.5 * max(prev, nxt, 1e-12):
            spikes.add(f)
            continue
        for key in active_here[f]:
            duration = durations.get(key)
            if duration is not None and duration <= 2 * dt_physics and active_pair_count[key] <= 1:
                spikes.add(f)
                break
    min_gap = max(1, int(round(n / 30)))

    def top(pool: list[int], count: int) -> list[int]:
        chosen: list[int] = []
        for f in sorted(pool, key=lambda x: (-float(series[x]), x)):
            if all(abs(f - g) >= min_gap for g in chosen):
                chosen.append(f)
                if len(chosen) >= count:
                    break
        return chosen

    sustained = [f for f in range(n) if f not in spikes and series[f] > 0]
    peaks = [f for f in range(n) if f in spikes and series[f] > 0]
    if not sustained and not peaks:
        return [{"frame": 0, "kind": "sostenido", "index": 0.0, "time_s": float(times[0])}], None
    if peaks and sustained and instants >= 2:
        pick_s = top(sustained, instants - 1)
        pick_p = top(peaks, 1)
    else:
        pick_s = top(sustained, instants)
        pick_p = top(peaks, max(0, instants - len(pick_s)))
        if not pick_s and not pick_p:
            pick_p = top(peaks, instants)
    out = [{"frame": f, "kind": "sostenido" if f not in spikes else "pico",
            "index": float(series[f]), "time_s": float(times[f])} for f in [*pick_s, *pick_p]]
    out.sort(key=lambda x: -x["index"])
    best = int(np.argmax(series))
    detected: dict[str, Any] = {"frame": best, "time_s": float(times[best]), "index": float(series[best]),
                                "kind": "pico" if best in spikes else "sostenido"}
    if peaks:
        worst_spike = max(peaks, key=lambda f: float(series[f]))
        detected["worst_spike"] = {"frame": worst_spike, "time_s": float(times[worst_spike]), "index": float(series[worst_spike])}
    return out, detected


# --- Caras reales para juntas y contactos -----------------------------------------------------


def _match_joint_faces(geo: Geometry, point: np.ndarray, axis: np.ndarray | None, joint_type: str,
                       toward: np.ndarray | None = None, diagonal: float = 1.0) -> tuple[list[int], str, str]:
    tol = max(0.4, 0.01 * diagonal)
    cylinders, planes, spheres = [], [], []
    for i, f in enumerate(geo.faces):
        center = np.asarray(f.center, float)
        if f.kind == "cylinder" and f.axis and f.axis_origin and f.radius:
            ax = np.asarray(f.axis, float)
            n_ax = float(np.linalg.norm(ax))
            if n_ax < 1e-9:
                continue
            ax /= n_ax
            aligned = axis is None or joint_type == "ball" or abs(float(ax @ axis)) > 0.98
            if not aligned:
                continue
            ao = np.asarray(f.axis_origin, float)
            w = point - ao
            d_line = _norm(w - (w @ ax) * ax)
            if d_line > tol:
                continue
            h_est = f.area / (2 * math.pi * f.radius)
            axial = abs(float((point - center) @ ax))
            if axial > h_est + tol:
                continue
            cylinders.append((d_line + 0.05 * axial, i))
        elif f.kind == "plane" and f.normal:
            normal = np.asarray(f.normal, float)
            n_n = float(np.linalg.norm(normal))
            if n_n < 1e-9:
                continue
            normal /= n_n
            plane_dist = abs(float((point - center) @ normal))
            center_dist = _norm(point - center)
            if plane_dist <= tol and center_dist <= max(4 * tol, 0.3 * diagonal):
                if joint_type == "planar" and axis is not None and abs(float(normal @ axis)) < 0.9:
                    continue
                score = plane_dist + 0.25 * center_dist - 1e-5 * min(f.area, 10_000.0)
                if axis is not None and joint_type not in ("fixed", "ball") and abs(float(normal @ axis)) > 0.9:
                    score -= 0.2 * tol
                planes.append((score, i))
        elif f.kind == "sphere":
            center_s = np.asarray(f.axis_origin if f.axis_origin is not None else f.center, float)
            if _norm(point - center_s) <= tol:
                spheres.append((0.0, i))
    if joint_type == "planar":
        if planes:
            planes.sort()
            best = planes[0][0]
            chosen = sorted({i for score, i in planes if score <= best + 1e-6})
            return chosen, "plane", "asiento plano"
    elif cylinders:
        cylinders.sort()
        best = cylinders[0][0]
        chosen = sorted({i for score, i in cylinders if score <= best + tol})
        return chosen, "cylinder", "cilindro coaxial"
    if planes and joint_type != "planar":
        planes.sort()
        best = planes[0][0]
        return [planes[0][1]], "plane", "asiento plano"
    if spheres:
        return [spheres[0][1]], "sphere", "asiento esférico"
    if joint_type == "fixed" and toward is not None and float(np.linalg.norm(toward)) > 1e-9:
        direction = toward / float(np.linalg.norm(toward))
        center_l = np.asarray(geo.center_of_mass, float)
        candidates = []
        for i, f in enumerate(geo.faces):
            if f.kind != "plane" or not f.normal:
                continue
            n = np.asarray(f.normal, float)
            n_n = float(np.linalg.norm(n))
            if n_n < 1e-9:
                continue
            n /= n_n
            align = float(n @ direction)
            if align < 0.5:
                continue
            proj = float((np.asarray(f.center, float) - center_l) @ direction)
            candidates.append((align + 0.1 * proj / max(diagonal, 1e-9), i))
        if candidates:
            candidates.sort(reverse=True)
            return [candidates[0][1]], "plane", "cara hacia la otra pieza"
    return [], "none", ""


def _contact_tree(mesh: msh.TetMesh) -> tuple[np.ndarray, np.ndarray, np.ndarray, cKDTree]:
    tris = mesh.tris[:, :3]
    a, b, c = (mesh.nodes[tris[:, k]] for k in range(3))
    centroids = (a + b + c) / 3
    normals = np.cross(b - a, c - a)
    normals /= np.maximum(np.linalg.norm(normals, axis=1, keepdims=True), 1e-30)
    return centroids, normals, mesh.tri_face, cKDTree(centroids)


def _match_contact_face(geo: Geometry, point: np.ndarray, force: np.ndarray, tree_data: tuple[np.ndarray, np.ndarray, np.ndarray, cKDTree],
                        diagonal: float) -> tuple[list[int], str, str]:
    centroids, normals, owners, tree = tree_data
    if not len(centroids):
        return [], "none", ""
    k = min(12, len(centroids))
    _, ids = tree.query(point, k=k)
    ids = np.atleast_1d(ids)
    unit = force / max(float(np.linalg.norm(force)), 1e-12)
    dist = np.linalg.norm(centroids[ids] - point, axis=1)
    align = -np.einsum("ij,j->i", normals[ids], unit)  # la fuerza sobre la pieza apunta hacia dentro
    score = dist + 0.01 * diagonal * (1.0 - np.clip(align, -1.0, 1.0))
    best = int(ids[int(np.argmin(score))])
    return [int(owners[best])], "contact", f"cara de contacto «{geo.faces[int(owners[best])].id}»"


# --- Cargas nodales: caras, volumen y sujeción mínima ------------------------------------------


def _volume_forces(nodes: np.ndarray, tets: np.ndarray, R: np.ndarray, pos: np.ndarray, kin: np.ndarray,
                   gravity: np.ndarray, density: float) -> tuple[np.ndarray, float]:
    """Fuerza por volumen con la aceleración de cada punto: peso menos inercia (d'Alembert)."""
    big, small = msh._G
    x = nodes[tets]
    out = np.zeros((len(nodes), 3))
    volume = 0.0
    a_body, alpha, omega = kin[3:6], kin[6:9], kin[9:12]
    for r, s, t in ((small, small, small), (big, small, small), (small, big, small), (small, small, big)):
        q = 1 - r - s - t
        shape = np.array([q * (2 * q - 1), r * (2 * r - 1), s * (2 * s - 1), t * (2 * t - 1),
                          4 * q * r, 4 * r * s, 4 * s * q, 4 * q * t, 4 * r * t, 4 * s * t])
        jac = np.einsum("na,mnb->mab", msh.shape_gradients(r, s, t), x)
        dv = np.abs(np.linalg.det(jac)) / 24.0
        volume += float(dv.sum())
        xg = np.einsum("n,mnd->md", shape, x)
        xw = xg @ R.T + pos
        r_m = (xw - kin[:3]) * 1e-3
        a_w = a_body + np.cross(alpha, r_m) + np.cross(omega, np.cross(omega, r_m))
        acc_local = (gravity[None, :] - a_w) @ R
        per_mm3 = density * 1e-9 * acc_local
        np.add.at(out, tets, dv[:, None, None] * shape[None, :, None] * per_mm3[:, None, :])
    return out, volume


def _patch_tris(mesh: msh.TetMesh, info: PartInfo, item: dict[str, Any], tree_data: tuple[np.ndarray, np.ndarray, np.ndarray, cKDTree]) -> np.ndarray:
    """Triángulos de la malla que quedan bajo el apoyo: cerca de sus muestras y mirando hacia donde miran ellas."""
    centroids, normals, _, _ = tree_data
    bond = item["bond"]
    points = (bond.points - info.home_pos) @ info.home_R
    facing = item["sign"] * bond.normals @ info.home_R
    lean = 5.0  # mm que «aleja» mirar al revés
    skin, spots = np.hstack([centroids, normals * lean]), np.hstack([points, facing * lean])
    near = cKDTree(spots).query(skin, distance_upper_bound=bond.reach + 0.5 * lean * 0.2)[0]
    return np.union1d(np.flatnonzero(np.isfinite(near)), np.unique(cKDTree(skin).query(spots)[1]))


def _apply_wrench(forces: np.ndarray, mesh: msh.TetMesh, face_indices: list[int],
                  force_local: np.ndarray, moment_origin_local: np.ndarray, picked: np.ndarray | None = None) -> bool:
    """Reparte fuerza y par en las caras elegidas. Devuelve False si el par no se puede repartir."""
    rows = [mesh.tris[picked]] if picked is not None else [mesh.face_tris(i) for i in face_indices if len(mesh.face_tris(i))]
    if not rows:
        return False
    tris = np.vstack(rows)
    shape, points, _, area = msh.surface_quadrature(mesh.nodes, tris)
    total_area = float(area.sum())
    if total_area <= 1e-15:
        return False
    density = area[..., None] * (force_local / total_area)
    forces += msh.nodal(shape, density, tris, len(mesh.nodes))
    center = np.einsum("kq,kqd->d", area, points) / total_area
    couple = moment_origin_local - np.cross(center, force_local)
    if float(np.linalg.norm(couple)) > 1e-9:
        r = points - center
        inertia = np.einsum("kq,kq->", area, (r * r).sum(axis=2)) * np.eye(3) - np.einsum("kqa,kqb,kq->ab", r, r, area)
        spin = np.linalg.lstsq(inertia, couple, rcond=1e-8)[0]
        if not np.isfinite(spin).all() or float(np.linalg.norm(inertia @ spin - couple)) > 0.05 * float(np.linalg.norm(couple)):
            return False
        density_m = np.cross(spin[None, None, :], r) * area[..., None]
        forces += msh.nodal(shape, density_m, tris, len(mesh.nodes))
    return True


def _assemble_loads(mesh: msh.TetMesh, info: PartInfo, loads: list[dict[str, Any]], pose: tuple[np.ndarray, np.ndarray],
                    poses: dict[str, tuple[np.ndarray, np.ndarray]], doc: Document, infos: dict[str, PartInfo],
                    body_kin: np.ndarray, gravity: np.ndarray, warnings: list[str], assumptions: list[str]) -> tuple[np.ndarray, list[dict[str, Any]], float, bool]:
    """Fuerzas nodales de una pieza en un instante. Devuelve (fuerzas, caras usadas, volumen, completa)."""
    pid = info.pid
    geo = info.geo
    R, pos = pose
    faces = np.zeros((len(mesh.nodes), 3))
    used: list[dict[str, Any]] = []
    tree_data = None
    complete = True
    for item in loads:
        kind = item["kind"]
        if kind == "body":
            continue
        if _norm(item["force"]) <= 1e-10 and _norm(item["torque"]) <= 1e-7:
            continue
        point_l = R.T @ (item["point"] - pos)
        force_l = R.T @ item["force"]
        torque_l = R.T @ item["torque"]  # N*mm respecto al punto
        moment_origin = torque_l + np.cross(point_l, force_l)
        if kind == "drive":
            if tree_data is None:
                tree_data = _contact_tree(mesh)
            picked, where = driving.pick(item, tree_data[0], tree_data[1], R, pos, item["own"])
            if not _apply_wrench(faces, mesh, [], force_l, moment_origin, picked):
                warnings.append(f"No se pudo repartir en «{info.part.name}» lo que recibe por «{item['name']}».")
                complete = False
                continue
            assumptions.append(driving.SAID[item["drive"].kind])
            owners = sorted({int(x) for x in mesh.tri_face[picked] if x >= 0})
            used.append({"source": item["name"], "kind": "acople", "faces": [geo.faces[i].id for i in owners][:12], "match": "contact", "detail": where})
        elif item.get("bond") is not None:
            if tree_data is None:
                tree_data = _contact_tree(mesh)
            picked = _patch_tris(mesh, info, item, tree_data)
            if not _apply_wrench(faces, mesh, [], force_l, moment_origin, picked):
                warnings.append(f"No se pudo repartir en «{info.part.name}» lo que recibe por «{item['name']}».")
                complete = False
                continue
            owners = sorted({int(x) for x in mesh.tri_face[picked] if x >= 0})
            used.append({"source": item["name"], "kind": "junta fija" if kind == "fixed_joint" else "junta", "joint": item.get("joint"),
                         "faces": [geo.faces[i].id for i in owners][:12], "match": "contact", "detail": "donde se tocan las dos piezas"})
        elif kind in ("joint", "fixed_joint"):
            jid = item.get("joint")
            j = doc.joints.get(jid) if jid else None
            if j is None:
                warnings.append(f"La junta «{item['name']}» ya no existe en el documento.")
                complete = False
                continue
            axis_l = None
            if j.type != "fixed":
                child_id = j.child
                if child_id in poses and child_id in infos:
                    Rc, _ = poses[child_id]
                    axis_w = (Rc @ infos[child_id].home_R.T) @ np.asarray(j.axis, float)
                    v = R.T @ axis_w
                    n = float(np.linalg.norm(v))
                    if n > 1e-12:
                        axis_l = v / n
            other = j.parent if pid == j.child else j.child
            toward = None
            if other is not None and other in poses and other in infos:
                Ro, po = poses[other]
                other_com = Ro @ infos[other].com_local + po
                part_com = R @ info.com_local + pos
                toward = R.T @ (other_com - part_com)
            chosen, category, detail = _match_joint_faces(geo, point_l, axis_l, j.type, toward, info.diagonal)
            if not chosen:
                warnings.append(
                    f"No se encontró en «{info.part.name}» una cara que case con la junta «{j.name}»: no se aplica su carga ni se elige un sitio inventado.")
                complete = False
                continue
            if category == "cylinder":
                assumptions.append("La fuerza y el par de una junta sobre un agujero o eje se reparten por toda la cara cilíndrica; un eje real aprieta solo un lado.")
            if not _apply_wrench(faces, mesh, chosen, force_l, moment_origin):
                warnings.append(f"No se pudo repartir el par de la junta «{j.name}» en las caras de «{info.part.name}».")
                complete = False
                continue
            used.append({"source": j.name, "kind": "junta fija" if j.type == "fixed" else "junta", "joint": j.id,
                         "faces": [geo.faces[i].id for i in chosen], "match": category, "detail": detail})
        elif kind in ("contact", "external"):
            if tree_data is None:
                tree_data = _contact_tree(mesh)
            chosen, category, detail = _match_contact_face(geo, point_l, force_l, tree_data, info.diagonal)
            if not chosen:
                warnings.append(f"No se encontró cara de «{info.part.name}» para una carga en ({point_l[0]:.1f}, {point_l[1]:.1f}, {point_l[2]:.1f}) mm.")
                complete = False
                continue
            if not _apply_wrench(faces, mesh, chosen, force_l, moment_origin):
                warnings.append(f"No se pudo repartir el par de una carga en «{info.part.name}».")
                complete = False
                continue
            used.append({"source": item["name"], "kind": "carga" if kind == "external" else "contacto",
                         "faces": [geo.faces[i].id for i in chosen], "match": category, "detail": detail})
            if kind == "external":
                assumptions.append("Una carga externa se reparte por la cara más cercana a su punto de aplicación; si el punto real está en el interior o en un borde, el reparto es aproximado.")
    # Peso e inercia repartidos por el volumen, con la aceleración de cada punto.
    geometric_volume = float(geo.volume)
    if len(mesh.tets):
        volume_forces, mesh_volume = _volume_forces(mesh.nodes, mesh.tets, R, pos, body_kin, gravity, info.density)
        faces += volume_forces
        volume = mesh_volume
    else:
        volume = geometric_volume
    if not complete:
        warnings.append(f"La pieza «{info.part.name}» está incompleta: falta alguna cara donde aplicar una carga.")
    return faces, used, volume, complete


def _teeth_size(scenes: list[tuple[dict[str, list[dict[str, Any]]], dict[str, tuple[np.ndarray, np.ndarray]]]], pid: str, size: float) -> list[msh.Refine]:
    """Malla más fina en los dientes que trabajan: con la de la pieza entera, un diente cabría en un elemento."""
    out = []
    for loads, poses in scenes:
        R, pos = poses[pid]
        for item in loads[pid]:
            if item["kind"] == "drive" and _norm(item["force"]) > 1e-9 and (found := driving.refine_at(item)) and found[1] < size:
                out.append(msh.Refine((found[0] - pos) @ R, found[1], found[2], True))
    return out


def _pick_constraints(mesh: msh.TetMesh, forces: np.ndarray) -> dict[int, np.ndarray]:
    """Tres puntos de reacción casi nula que fijan los seis movimientos de sólido rígido (método 3-2-1)."""
    nodes = mesh.nodes
    mag = np.linalg.norm(forces, axis=1)
    n = len(nodes)
    if n < 4:
        raise A3DError("mesh_failed", "La malla es demasiado pequeña para calcular.", hint="Prueba otra calidad.")
    threshold = max(float(np.quantile(mag, 0.25)), 1e-12 * float(mag.max() + 1e-30), 1e-12)
    quiet = np.nonzero(mag <= threshold)[0]
    if len(quiet) < 6:
        quiet = np.argsort(mag)[: min(n, max(6, n // 10))]
    quiet = np.asarray(quiet, dtype=int)
    pts = nodes[quiet]
    center = pts.mean(axis=0)
    a_idx = int(quiet[int(np.argmax(np.linalg.norm(pts - center, axis=1)))])
    dist_a = np.linalg.norm(nodes[quiet] - nodes[a_idx], axis=1)
    b_idx = int(quiet[int(np.argmax(dist_a))])
    ab = nodes[b_idx] - nodes[a_idx]
    ab_len = float(np.linalg.norm(ab))
    if ab_len < 1e-9:
        b_idx = int(quiet[int(np.argmax(np.linalg.norm(nodes[quiet] - center, axis=1)))])
        ab = nodes[b_idx] - nodes[a_idx]
        ab_len = float(np.linalg.norm(ab))
    dist_line = np.linalg.norm(np.cross(nodes[quiet] - nodes[a_idx], ab), axis=1) / max(ab_len, 1e-12)
    c_idx = int(quiet[int(np.argmax(dist_line))])
    if c_idx in (a_idx, b_idx) or float(dist_line.max()) <= 1e-9 * max(1.0, float(np.linalg.norm(np.ptp(nodes, axis=0)))):
        # Si los nodos tranquilos son casi una recta, se busca en toda la malla el más alejado de la recta.
        all_dist = np.linalg.norm(np.cross(nodes - nodes[a_idx], ab), axis=1) / max(ab_len, 1e-12)
        c_idx = int(np.argmax(all_dist))
    e_ab = ab / max(ab_len, 1e-12)
    e1 = _perp(e_ab)
    e2 = np.cross(e_ab, e1)
    normal = np.cross(nodes[b_idx] - nodes[a_idx], nodes[c_idx] - nodes[a_idx])
    n_norm = float(np.linalg.norm(normal))
    if n_norm < 1e-12:
        normal = _perp(e_ab)
    else:
        normal /= n_norm
    constraints = {
        a_idx: np.eye(3),
        b_idx: np.vstack([e1, e2]),
        c_idx: np.array([normal]),
    }
    # Comprobación de que los seis movimientos de sólido rígido quedan bloqueados.
    center_c = nodes[[a_idx, b_idx, c_idx]].mean(axis=0)
    rows = []
    for node, raw in constraints.items():
        for d in raw:
            rows.append(np.r_[d, np.cross(nodes[node] - center_c, d)])
    s = np.linalg.svd(np.array(rows), compute_uv=False)
    if len(s) < 6 or s[-1] < 1e-7 * max(float(s[0]), 1e-12):
        raise A3DError("not_held", "No se encontraron tres puntos de reacción bien separados en la pieza.",
                       hint="Prueba otra calidad de malla o revisa que la pieza tenga volumen.")
    return constraints


# --- Una cuenta resuelta ----------------------------------------------------------------------


def _spot(mesh: msh.TetMesh, geo: Geometry, owner: np.ndarray, value: peak, R: np.ndarray, pos: np.ndarray, unit: str) -> dict[str, Any]:
    x = mesh.nodes[value.node]
    face = int(owner[value.node])
    return {"value": _sig(value.value), "unit": unit, "point": _round(x),
            "world_point": _round(R @ x + pos), "face": geo.faces[face].id if face >= 0 else None}


def _solve_candidate(ccx: Path, mesh: msh.TetMesh, geo: Geometry, material: Any, info: PartInfo,
                     constraints: dict[int, np.ndarray], forces: np.ndarray, loads: list[dict[str, Any]],
                     faces_used: list[dict[str, Any]], pose: tuple[np.ndarray, np.ndarray],
                     instant: dict[str, Any], work: Path, job: Any, gamma: tuple[float, float], label: str,
                     quality: str, clipped: bool, draft_warnings: list[str], extra_warnings: list[str],
                     extra_assumptions: list[str], run: Any, weight: float, gravity: np.ndarray,
                     mesh_volume: float) -> dict[str, Any]:
    R, pos = pose
    case = solver.Problem(mesh.nodes, mesh.tets, constraints=constraints, forces=forces,
                          young=material.young, poisson=material.poisson, model="linear")
    found = solver.solve(ccx, case, work, job, share=gamma, label=label)
    frame = found.frames[-1]
    if frame.stress is None:
        raise A3DError("solver_failed", "El cálculo de la resistencia no llegó a dar tensiones.",
                       hint="Prueba otra calidad o revisa las cargas.", details={"log": (found.log or "")[-800:]})
    vm = von_mises(frame.stress)
    held_nodes = np.fromiter(constraints.keys(), np.int64, len(constraints))
    risky = np.union1d(held_nodes, sharp_nodes(mesh))
    far = cKDTree(mesh.nodes[risky]).query(mesh.nodes)[0] if len(risky) else np.full(len(mesh.nodes), np.inf)
    clear = far > 1.5 * mesh.size
    top, away, move = peak(vm), peak(vm, clear), peak(np.linalg.norm(frame.displacement, axis=1))
    assert top and move
    owner = np.full(len(mesh.nodes), -1)
    owner[mesh.tris] = mesh.tri_face[:, None]
    warnings = list(draft_warnings) + list(extra_warnings)
    assumptions = [
        "Estimación de cuerpos rígidos llevada a una pieza elástica: orienta el diseño y no certifica el resultado.",
        "Pieza maciza, de material uniforme e igual en todas direcciones.",
        "Las fuerzas y pares de juntas y contactos se reparten por toda la cara elegida; un eje o un pasador real aprieta solo un lado.",
        "El peso y la propia inercia se reparten por el volumen con la aceleración de cada punto, no solo con la del centro de masas.",
        "Los seis grados de libertad sobrantes se fijan en puntos de reacción casi nula; no son una sujeción real.",
        *extra_assumptions,
    ]
    reason = None
    if not clear[top.node]:
        near_fix = cKDTree(mesh.nodes[held_nodes]).query(mesh.nodes[top.node])[0] <= 1.5 * mesh.size
        reason = "fixture" if near_fix else "corner"
        warnings.append("El máximo está en el borde de uno de los puntos de reacción: ese pico es en parte del modelo y crece al afinar la malla. Mira también el valor lejos de él."
                        if near_fix else
                        "El máximo está en una esquina viva hacia dentro: en teoría ahí la tensión es infinita y el número depende de la malla. Un radio en esa esquina la baja de verdad.")
    error = float(frame.error[top.node]) if frame.error is not None else None
    if error and error > 25 and reason is None:
        warnings.append(f"La malla es gruesa donde está el máximo (error estimado {error:.0f} %): repite con más calidad.")
    # Equilibrio: las cargas deben sumar cero; la reacción en los puntos fijos debe ser casi nula.
    residual = frame.force - forces if frame.force is not None else None
    load_scale = float(np.linalg.norm(forces, axis=1).sum())
    zero_load = load_scale < 1e-6  # N: caída libre o equilibrio perfecto; el residuo numérico no es carga
    net_force = forces.sum(axis=0)
    net_moment = np.cross(mesh.nodes, forces).sum(axis=0)
    diag = max(info.diagonal, 1e-9)
    if not zero_load:
        eq_force = 100.0 * float(np.linalg.norm(net_force)) / load_scale
        eq_moment = 100.0 * (float(np.linalg.norm(net_moment)) / (0.5 * diag)) / load_scale
        eq_pct = max(eq_force, eq_moment)
    else:
        eq_force = eq_moment = eq_pct = 0.0
    reactions = []
    max_reaction = 0.0
    if residual is not None:
        for node in sorted(constraints):
            vec = residual[node]
            mag = float(np.linalg.norm(vec))
            max_reaction = max(max_reaction, mag)
            reactions.append({"node": int(node), "name": "Punto de reacción",
                              "point": _round(mesh.nodes[node]), "world_point": _round(R @ mesh.nodes[node] + pos),
                              "force": _round(R @ vec, 4), "magnitude": _sig(mag)})
    reaction_pct = 100.0 * max_reaction / load_scale if not zero_load else 0.0
    if eq_pct > 2:
        warnings.insert(0, f"Las cargas de «{info.part.name}» no se equilibran: falta un {eq_pct:.1f} % "
                           f"(fuerza {_sig(float(np.linalg.norm(net_force)))} N, momento {_sig(float(np.linalg.norm(net_moment)) / 1000)} N·m). "
                           "No se da un factor como bueno.")
    if reaction_pct > 2:
        warnings.insert(0, f"La reacción en los puntos de apoyo no es casi nula: es un {reaction_pct:.1f} % de la carga. "
                           "El resultado no es fiable.")
    # Factor de seguridad
    factor = away_factor = None
    basis = None
    if family(material.id) in ELASTOMERS:
        assumptions.append("Es un material muy elástico: este cálculo lineal no sirve para grandes estiramientos y no se da un factor.")
    elif material.yield_strength:
        basis = "yield"
        factor = material.yield_strength / top.value if top.value else None
        away_factor = material.yield_strength / away.value if away and away.value else None
    elif material.ultimate_strength:
        basis = "ultimate"
        main = np.linalg.eigvalsh(tensors(frame.stress))[:, 2]
        worst_tension = float(main.max())
        calm = float(main[clear].max()) if clear.any() else 0.0
        factor = material.ultimate_strength / worst_tension if worst_tension > 0 else None
        away_factor = material.ultimate_strength / calm if calm > 0 else None
        warnings.append(f"{material.name} se rompe sin avisar: no tiene límite elástico, así que el factor compara la mayor tracción con la rotura.")
    else:
        warnings.append(f"«{material.name}» no tiene límite elástico ni resistencia: no se puede dar un factor.")
    if factor is not None and factor < 1 and basis == "yield":
        warnings.append("Se supera el límite elástico: la pieza se deformaría de forma permanente y el cálculo lineal deja de valer. "
                        "La aproximación de cuerpos rígidos no capta el reparto posterior.")
    if zero_load:
        warnings.insert(0, f"«{info.part.name}» está en caída libre o sin carga neta: la tensión es casi cero y no se da un factor.")
        factor = away_factor = None
    if eq_pct > 2 or reaction_pct > 2:
        factor = away_factor = None
    strength = {"yield": material.yield_strength, "ultimate": material.ultimate_strength, "basis": basis}
    is_mesh = geo.source == "mesh"
    # Carga dominante en el instante: la que más pesa con fuerza y par respecto al tamaño de la pieza.
    dominant = None
    dominant_score = -1.0
    sources = []
    for item in loads:
        moment_origin = item["torque"] + np.cross(item["point"] - pos, item["force"])
        score = _norm(item["force"]) + _norm(moment_origin) / info.radius
        entry = {"kind": item["kind"], "name": item["name"], "force_N": _round(item["force"], 3),
                 "torque_Nm": _round(item["torque"] / 1000.0, 4), "magnitude_N": _sig(_norm(item["force"])),
                 "torque_magnitude_Nm": _sig(_norm(item["torque"]) / 1000.0), "score_N": _sig(score)}
        if "joint" in item:
            entry["joint"] = item["joint"]
        sources.append(entry)
        if score > dominant_score:
            dominant_score, dominant = score, {"kind": item["kind"], "name": item["name"],
                                               "force_N": entry["force_N"], "magnitude_N": entry["magnitude_N"],
                                               "torque_Nm": entry["torque_Nm"], "torque_magnitude_Nm": entry["torque_magnitude_Nm"],
                                               **({"joint": item["joint"]} if "joint" in item else {})}
    if clipped:
        warnings.append("La malla se ha limitado para que quepa en memoria: los detalles pequeños quedan peor resueltos.")
    if quality == "draft":
        warnings.append("Calculado con calidad borrador: la malla es gruesa y las cifras son orientativas.")
    summary = {
        "origin": "motion", "motion_run": run.head["id"], "run_title": run.head.get("title", ""),
        "study": None, "title": f"{info.part.name} · {run.head.get('title', 'movimiento')}",
        "estimate": "Cuerpos rígidos llevados a una pieza elástica: es una estimación y no certifica el diseño.", "certifies": False,
        "part": info.pid, "part_name": info.part.name, "material": material.id, "material_name": material.name,
        "model": "linear", "quality": quality, "draft": quality == "draft" or is_mesh,
        **({"draft_reason": "Pieza de malla triangular: la forma es aproximada y las tensiones en sus cantos y uniones dependen de la malla."} if is_mesh else {}),
        "max_von_mises": {**_spot(mesh, geo, owner, top, R, pos, "MPa"), "mesh_dependent": reason is not None, "why": reason},
        "max_away": _spot(mesh, geo, owner, away, R, pos, "MPa") if away else None,
        "max_displacement": _spot(mesh, geo, owner, move, R, pos, "mm"),
        "strength": strength,
        "factor": _sig(factor, 3) if factor is not None else None,
        "factor_away": _sig(away_factor, 3) if away_factor is not None and away else None,
        "max_stretch_percent": None,
        "applied": _round(R @ net_force, 3), "applied_scale_N": _sig(load_scale), "weight": _sig(weight),
        "reactions": reactions, "equilibrium_error_percent": round(eq_pct, 4),
        "equilibrium": {"force_error_N": _sig(float(np.linalg.norm(net_force))),
                        "moment_error_Nm": _sig(float(np.linalg.norm(net_moment)) / 1000.0),
                        "force_error_percent": round(eq_force, 4), "moment_error_percent": round(eq_moment, 4),
                        "reaction_max_N": _sig(max_reaction), "reaction_percent": round(reaction_pct, 4)},
        "plastic": None, "layers": None, "convergence": None, "mesh": msh.summary(mesh),
        "mesh_error_percent": round(error, 1) if error is not None else None,
        "instant": {**instant, "time_s": round(float(instant["time_s"]), 5)},
        "time_s": round(float(instant["time_s"]), 5),
        "dominant_load": dominant, "loads": sources, "faces_used": faces_used,
        "mass_kg": _sig(info.mass), "volume_mm3": _sig(mesh_volume),
        "simulation_stable": bool((run.head.get("summary") or {}).get("stable", True)),
        "solver": "agent3d" if found.own else "calculix",
        "warnings": warnings, "assumptions": assumptions,
        "physical_test": "Repite la simulación con otro paso y la resistencia con más calidad; si el factor cambia poco, la tendencia es fiable. "
                         "Ensaya con una carga creciente y mide la flecha: debe volver a cero al descargar.",
    }
    # Datos para guardar el resultado A3DR
    summary["_mesh"] = mesh
    summary["_frame"] = frame
    summary["_vm"] = vm
    summary["_clear"] = clear
    return summary


# --- Comando ----------------------------------------------------------------------------------


class FromMotionParams(Params):
    run: str | None = Field(None, description="Id de la simulación guardada; vacío = la última")
    parts: list[str] | None = Field(None, description="Vacío = las propias con más carga")
    instants: int = Field(3, ge=1, le=8, description="Cuántos de los peores instantes de cada pieza")
    quality: Quality = Field("normal", description="draft = rápido y aproximado; fine puede tardar minutos")


@command("fea.from_motion", "Resistencia desde una simulación", kind="control", job=True, targets=lambda p: p.parts or [], examples=[
    {"run": "run_1a2b3c4d", "quality": "draft", "instants": 2}, {"parts": ["p_brazo"], "instants": 1}])
def from_motion(ctx: Context, p: FromMotionParams) -> dict[str, Any]:
    """Qué pieza sufre más en un movimiento: calcula su resistencia con las fuerzas de una simulación de motion.simulate. Cuenta juntas,
    contactos, peso e inercia del mismo instante. No hace falta sujetar nada. Devuelve las piezas de peor a mejor con su factor, tensión
    máxima (MPa) y dónde, cuánto se dobla (mm), el instante y las fuerzas que recibe; cada una queda guardada para fea.show.
    `equilibrium_error_percent` dice si las fuerzas cuadran: por encima del 2 % no hay factor. Lee `warnings`: qué no se pudo calcular y qué
    reparto es orientativo. Es una estimación con cuerpos rígidos, no certifica nada."""
    doc, job, project = ctx.doc, ctx.job, ctx.app.project
    started = time.monotonic()
    raw = motion_raw(ctx.app, p.run)
    run = decode(raw)
    if run.version < 2 or run.wrenches is None or run.kinematics is None or run.part_body is None:
        raise A3DError("run_old", "La simulación guardada es de una versión anterior y no tiene las fuerzas en vector ni las aceleraciones.",
                       status=422, hint="Repite la simulación con motion.simulate y vuelve a calcular con fea.from_motion.")
    from ..motion.simulate import design_key as motion_design
    if run.head.get("design") != motion_design(doc):
        raise A3DError("run_stale", "El diseño cambió después de esa simulación: las fuerzas y las piezas ya no son las mismas.",
                       status=422, hint="Repite la simulación con motion.simulate sobre el diseño actual.")
    run_parts = list(run.head["parts"])
    for pid in run_parts:
        if pid not in doc.parts:
            raise A3DError("run_stale", f"La pieza «{pid}» de la simulación ya no está en el proyecto.",
                           status=422, hint="Repite la simulación con motion.simulate.")
    if len(run.part_body) != len(run_parts):
        raise A3DError("run_invalid", "La simulación guardada tiene piezas y cuerpos que no casan.", hint="Repite la simulación.")
    # Piezas pedidas
    global_warnings: list[str] = list((run.head.get("summary") or {}).get("warnings", []))
    if not (run.head.get("summary") or {}).get("stable", True):
        global_warnings.append("La simulación terminó inestable: los instantes posteriores al fallo no existen y los últimos no son de fiar.")
    info = {pid: _part_info(ctx, doc, pid) for pid in run_parts}
    moving = [doc.joints[x] for x in run.joint_ids or [] if x in doc.joints]
    job.progress(0.0, "Buscando por dónde se tocan las piezas")
    paths = load_paths.build(doc, run_parts, run.part_body, info, moving, list((run.head.get("params") or {}).get("anchors") or []))
    drives, unplaced = driving.find(doc, run_parts, run.part_body, info, run.efforts)
    global_warnings += unplaced
    if p.parts is not None:
        requested: list[str] = []
        for pid in p.parts:
            if pid not in doc.parts:
                raise A3DError("part_not_found", f"La pieza «{pid}» no existe.", status=404, details={"known": list(doc.parts)})
            if pid not in run_parts:
                raise A3DError("part_not_simulated", f"La pieza «{pid}» no estaba en la simulación.", status=422,
                               hint="Repite la simulación con todas las piezas que quieras calcular.", details={"simulated": run_parts})
            if pid in requested:
                global_warnings.append(f"La pieza «{doc.parts[pid].name}» estaba repetida en la lista: se calcula una vez.")
            else:
                requested.append(pid)
    else:
        requested = []
    # Nombres repetidos y geometrías compartidas: se distinguen por id, sin mezclarlas.
    by_name: dict[str, list[str]] = defaultdict(list)
    by_geo: dict[str, list[str]] = defaultdict(list)
    for pid in (requested or run_parts):
        by_name[doc.parts[pid].name].append(pid)
        by_geo[doc.parts[pid].geometry].append(pid)
    for name, ids in by_name.items():
        if len(ids) > 1:
            global_warnings.append(f"Hay {len(ids)} piezas con el mismo nombre «{name}»: se calculan por separado, por id.")
    for _geo_id, ids in by_geo.items():
        if len(ids) > 1:
            global_warnings.append(f"Varias piezas comparten geometría ({', '.join(doc.parts[x].name for x in ids[:5])}): "
                                   "cada una se calcula con sus propias cargas.")
    # Preparación común y carga por fotograma
    joint_meta = []
    for jindex, jid in enumerate(run.joint_ids or []):
        j = doc.joints.get(jid)
        if j is None:
            raise A3DError("run_stale", f"La junta «{jid}» de la simulación ya no existe.", status=422, hint="Repite la simulación.")
        joint_meta.append((j, j.parent, j.child, jindex))
    n_frames = len(run.times)
    n_parts = len(run_parts)
    index_series = np.zeros((n_frames, n_parts))
    contact_series = np.zeros((n_frames, n_parts))
    part_pos = {pid: i for i, pid in enumerate(run_parts)}
    for frame in range(n_frames):
        if frame % 20 == 0:
            job.check()
        loads, poses = _frame_loads(doc, run, frame, info, paths, joint_meta, drives)
        for pid, items in loads.items():
            pos = poses[pid][1]
            total, contact = _load_score(items, pos, info[pid].radius)
            index_series[frame, part_pos[pid]] = total
            contact_series[frame, part_pos[pid]] = contact
    if not requested:
        maxima = index_series.max(axis=0)
        limit = max(float(maxima.max(initial=0.0)) * 1e-4, 1e-9)
        loaded = [run_parts[i] for i in np.argsort(-maxima, kind="stable") if maxima[i] > limit]
        own = [x for x in loaded if doc.parts[x].supply != "buy" and x not in paths.clamped]
        requested = (own or loaded)[:MOST]
        if left := [x for x in loaded if x not in requested]:
            global_warnings.append(f"Se calculan las {len(requested)} piezas propias con más carga. Sin calcular, {len(left)}: compradas, sujetas o menos cargadas. Pídelas con `parts`.")
        if not requested:
            requested = list(run_parts)
    # Materiales y geometrías que no se pueden calcular: aviso, no invención.
    gmsh, ccx = tools.require(ctx.app.home)
    work = Path(tempfile.mkdtemp(prefix="a3d-fea-", dir=ctx.app.home / "cache"))
    entries: list[dict[str, Any]] = []
    batch = new_id("lote")  # las piezas de este cálculo se guardan, se enseñan y se borran juntas

    def prepared(pi: int, pid: str) -> tuple[Any, ...]:
        """Los instantes de una pieza, sus cargas y su malla. No depende de las demás: se hacen varias a la vez."""
        geo, pos = info[pid].geo, part_pos[pid]
        draft_warnings: list[str] = []
        draft_assumptions: list[str] = []
        if geo.source == "mesh":
            draft_warnings.append("La pieza es una malla de triángulos: la forma es aproximada, no viene de superficies exactas. Las tensiones altas "
                                  "en cantos y uniones de la malla son orientativas y crecen al afinar. Toma el resultado como borrador, no como certificación.")
            draft_assumptions.append("Geometría de malla triangular: las zonas son aproximadas y el contorno no es exacto como en un STEP.")
            job.info.draft = True
            surface = msh.mesh_surface(geo, ctx.geometry.mesh(geo.id, "fine"), job)
            size, clipped = msh.mesh_element_size(surface, p.quality, None)
            msh.check_mesh_thin(surface, size, p.quality, job)
        else:
            size, clipped = msh.element_size(geo, p.quality, None)
        # Elegir los instantes de esta pieza por su carga real.
        candidates, spike = _choose_instants(index_series[:, pos], contact_series[:, pos], run.times, run, p.instants)
        folder = work / f"parte-{pi}"
        shutil.rmtree(folder, ignore_errors=True)
        folder.mkdir(parents=True)
        mesh, scenes = None, []
        if candidates:
            scenes = [_frame_loads(doc, run, int(x["frame"]), info, paths, joint_meta, drives) for x in candidates]
            refine = _teeth_size(scenes, pid, size) or None
            try:
                mesh = _mesh(gmsh, ctx, geo, p.quality, folder, size, refine, None)
            except A3DError as exc:
                if exc.code != "mesh_failed":
                    raise
                size *= 0.5  # Una cara diminuta que con elementos grandes se cruza suele salir con otros más finos
                mesh = _mesh(gmsh, ctx, geo, p.quality, folder, size, refine, None)
        return size, clipped, candidates, spike, scenes, mesh, draft_warnings, draft_assumptions, folder

    def ready(pid: str) -> bool:
        m = doc.materials.get(doc.parts[pid].material or "")
        return pid not in paths.clamped and m is not None and bool(m.young) and m.poisson is not None

    pool = ThreadPoolExecutor(3, thread_name_prefix="mallas")
    ahead = {pid: pool.submit(prepared, pi, pid) for pi, pid in enumerate(requested) if ready(pid)}
    try:
        total_parts = len(requested)
        for pi, pid in enumerate(requested):
            try:
                job.check()
                job.progress(pi / max(total_parts, 1), f"Preparando «{doc.parts[pid].name}»")
                it = info[pid]
                part = it.part
                geo = it.geo
                base_warnings: list[str] = []
                if pid in paths.several:
                    base_warnings.append("La fuerza tiene varios caminos entre esta pieza y sus vecinas: se reparte por el área en que se tocan, sin contar el apriete de los tornillos.")
                entry: dict[str, Any] = {"part": pid, "name": part.name, "complete": False, "result": None,
                                         "factor": None, "max_von_mises": None, "max_displacement": None,
                                         "time_s": None, "instant": None, "dominant_load": None,
                                         "equilibrium_error_percent": None, "warnings": base_warnings, "assumptions": []}
                try:
                    usable(doc, part, ctx.geometry)
                except A3DError as exc:
                    if exc.code in ("mesh_open", "brep_missing", "not_one_solid"):
                        raise
                    raise
                material = doc.materials.get(part.material or "")
                if pid in paths.clamped:
                    entry["warnings"] = [*base_warnings, f"«{part.name}» está sujeta con `anchors`, que no dice por dónde: únela al suelo con una junta fija o calcúlala con un estudio."]
                    entries.append(entry)
                    continue
                if material is None:
                    entry["warnings"] = [*base_warnings, f"«{part.name}» no tiene material asignado: no se calcula ni se inventa uno."]
                    entries.append(entry)
                    continue
                if not material.young or material.poisson is None:
                    entry["warnings"] = [*base_warnings,
                                         f"A «{material.name}» le falta el módulo de Young o el de Poisson: no se calcula su resistencia."]
                    entries.append(entry)
                    continue
                job.progress(pi / max(total_parts, 1), f"Mallando «{part.name}»")
                try:
                    made = ahead[pid].result()
                except A3DError as exc:
                    if exc.code != "out_of_memory":
                        raise
                    made = prepared(pi, pid)  # Mallando varias a la vez puede faltar memoria: otra vez, a solas
                size, clipped, candidates, detected_peak, scenes, mesh, draft_warnings, draft_assumptions, part_work = made
                if detected_peak:
                    entry["detected_peak"] = detected_peak
                if mesh is None:
                    entry["warnings"] = [*base_warnings, f"No hay instantes que calcular para «{part.name}»."]
                    entries.append(entry)
                    continue
                progress_floor = pi / max(total_parts, 1)
                progress_span = 1.0 / max(total_parts, 1)
                params = run.head.get("params") or {}
                g = np.asarray(params.get("gravity", GRAVITY), float)
                # Construir las cargas nodales de cada instante y elegir los puntos de reacción una sola vez.
                built: list[dict[str, Any]] = []
                mag_sum = np.zeros((len(mesh.nodes), 3))
                for cand, (loads, poses) in zip(candidates, scenes, strict=True):
                    job.check()
                    pose = poses[pid]
                    body_idx = int(run.part_body[part_pos[pid]])
                    kin = run.kinematics[int(cand["frame"]), body_idx] if run.kinematics is not None else np.zeros(12)
                    w = list(base_warnings)
                    a = list(draft_assumptions)
                    forces, faces_used, volume, complete = _assemble_loads(mesh, it, loads[pid], pose, poses, doc, info, kin, g, w, a)
                    mag_sum += np.abs(forces)
                    built.append({"cand": cand, "loads": loads[pid], "poses": poses, "pose": pose, "kin": kin,
                                  "forces": forces, "faces_used": faces_used, "volume": volume,
                                  "warnings": w, "assumptions": a, "complete": complete})
                constraints = _pick_constraints(mesh, mag_sum)
                evaluated: list[dict[str, Any]] = []
                for k, item in enumerate(built):
                    job.check()
                    cand = item["cand"]
                    if not item["complete"]:
                        evaluated.append({"instant": cand, "complete": False, "summary": None, "warnings": item["warnings"]})
                        continue
                    frac0 = progress_floor + (0.10 + 0.85 * k / max(len(built), 1)) * progress_span
                    frac1 = progress_floor + (0.10 + 0.85 * (k + 1) / max(len(built), 1)) * progress_span
                    label = f"Calculando «{part.name}» en t = {cand['time_s']:.2f} s".replace(".", ",")
                    summary = _solve_candidate(
                        ccx.path, mesh, geo, material, it, constraints, item["forces"], item["loads"], item["faces_used"],
                        item["pose"], cand, part_work, job, (frac0, frac1), label, p.quality, clipped,
                        draft_warnings, item["warnings"], item["assumptions"], run,
                        it.mass * float(np.linalg.norm(g)), g, item["volume"])
                    evaluated.append({"instant": cand, "complete": True, "summary": summary, "warnings": summary["warnings"]})
                # El peor instante sostenido manda; un pico de un solo paso se informa aparte.
                sustained = [x for x in evaluated if x["complete"] and x["instant"]["kind"] == "sostenido"]
                chosen = max(sustained, key=lambda x: x["summary"]["max_von_mises"]["value"]) if sustained else None
                if chosen is None:
                    complete_any = [x for x in evaluated if x["complete"]]
                    chosen = max(complete_any, key=lambda x: x["summary"]["max_von_mises"]["value"]) if complete_any else None
                if chosen is None:
                    entry["warnings"] = [f"No se pudo completar ningún instante de «{part.name}».", *built[0]["warnings"]]
                    entries.append(entry)
                    continue
                summary = chosen["summary"]
                peaks = [x for x in evaluated if x["complete"] and x["instant"]["kind"] == "pico"]
                if peaks and chosen["instant"]["kind"] == "sostenido":
                    worst_peak = max(peaks, key=lambda x: x["summary"]["max_von_mises"]["value"])
                    if worst_peak["summary"]["max_von_mises"]["value"] > summary["max_von_mises"]["value"]:
                        summary["warnings"].append(
                            f"En t = {worst_peak['instant']['time_s']:.3f} s hay un pico de choque de un solo paso con "
                            f"{worst_peak['summary']['max_von_mises']['value']:g} MPa; no se usa para ordenar porque no es fiable.")
                summary["evaluated_instants"] = [
                    {"frame": int(x["instant"]["frame"]), "time_s": round(float(x["instant"]["time_s"]), 5),
                     "kind": x["instant"]["kind"], "index": round(float(x["instant"]["index"]), 4),
                     "complete": x["complete"],
                     **({"max_von_mises": x["summary"]["max_von_mises"]["value"], "factor": x["summary"]["factor"]} if x["complete"] else {})}
                    for x in evaluated
                ]
                if chosen["instant"]["kind"] == "pico":
                    summary["warnings"].insert(0, "El peor instante calculado es el pico de un choque de un solo paso: la cifra es orientativa y no fiable.")
                elif detected_peak and detected_peak.get("worst_spike"):
                    spike = detected_peak["worst_spike"]
                    evaluated_frames = {int(x["instant"]["frame"]) for x in evaluated}
                    if int(spike["frame"]) not in evaluated_frames:
                        summary["warnings"].append(
                            f"Se detectó un pico de choque de un solo paso en t = {spike['time_s']:.3f} s (índice {spike['index']:.3g}); "
                            "no se ha usado para ordenar porque no es fiable.")
                # Guardar el A3DR del peor instante de esta pieza.
                mesh_s, frame, vm, clear = summary.pop("_mesh"), summary.pop("_frame"), summary.pop("_vm"), summary.pop("_clear")
                fields = [("von_mises", "MPa", vm), ("displacement", "mm", np.linalg.norm(frame.displacement, axis=1))]
                rid, created = new_id("res"), time.time()
                design_tag = motion_design(doc)
                head = {"id": rid, "title": summary["title"], "created": created, "design": design_tag,
                        "definition": {"origin": "motion", "part": pid, "run": run.head["id"], "time_s": summary["time_s"]},
                        "geometry": geo.id, "summary": summary, "worst": _worst_for(mesh_s, frame, clear),
                        "motion_run": run.head["id"], "batch": batch}
                raw_result = results.encode(head, mesh_s.nodes, frame.displacement, fields, mesh_s.tris, mesh_s.tri_face, [f.id for f in geo.faces])
                with ctx.app.bus.lock:
                    if ctx.app.project is not project:
                        raise A3DError("project_changed", "Se abrió otro proyecto mientras se calculaba.", hint="Vuelve a calcular.")
                    project.results[results.PREFIX + rid] = raw_result
                    prune(ctx.app)
                    project.touch()
                ctx.app.publish_project(ctx.actor)
                entry = {**entry, **{k: v for k, v in summary.items() if k not in ("_mesh", "_frame", "_vm", "_clear")},
                         "part": pid, "name": part.name, "result": rid, "complete": True}
                entries.append(entry)
                job.progress(progress_floor + progress_span, f"«{part.name}» calculada")
            except A3DError as exc:
                if len(requested) == 1 or isinstance(exc, Cancelled):
                    raise
                entries.append({"part": pid, "name": doc.parts[pid].name, "complete": False, "result": None, "factor": None, "max_von_mises": None,
                                "max_displacement": None, "time_s": None, "instant": None, "dominant_load": None, "equilibrium_error_percent": None,
                                "warnings": [f"No se pudo calcular: {exc.message}", *([exc.hint] if exc.hint else [])], "assumptions": []})
    finally:
        pool.shutdown(wait=True, cancel_futures=True)
        shutil.rmtree(work, ignore_errors=True)
    # Ordenar de peor a mejor: menor factor primero; sin factor o incompletas, al final.
    def order_key(e: dict[str, Any]) -> tuple[int, float]:
        if e.get("complete") and e.get("factor") is not None:
            return (0, float(e.get("factor_away") or e["factor"]))  # el pico de un borde depende de la malla: no ordena
        stress = (e.get("max_von_mises") or {}).get("value") if isinstance(e.get("max_von_mises"), dict) else None
        if e.get("complete") and stress is not None:
            return (1, -float(stress))
        return (2, 0.0)

    entries.sort(key=order_key)
    solvers = sorted({e.get("solver") for e in entries if e.get("solver")})
    best = entries[0].get("result") if entries else None
    if best:
        with ctx.app.bus.lock:
            session = project.session.model_copy(deep=True)
            several = sum(1 for e in entries if e.get("result")) > 1
            session.ext["fea"] = {**session.ext.get("fea", {}), "result": best, "kind": "stress", "all": several, "field": "von_mises", "visible": True}
            if ctx.app.project is project:
                ctx.app.set_session(session, ctx.actor)
    ctx.emit("fea.finished", {"result": best})
    return {
        "run": run.head["id"], "title": run.head.get("title", ""), "quality": p.quality,
        "draft": p.quality == "draft" or any(e.get("draft") for e in entries),
        "instants": p.instants, "parts": entries, "warnings": global_warnings,
        "seconds": round(time.monotonic() - started, 2),
        "tools": {"gmsh": gmsh.version, **({"solver": solvers[0] if len(solvers) == 1 else solvers} if solvers else {})},
        "estimate": "Cuerpos rígidos llevados a una pieza elástica: es una estimación, no certifica el diseño.", "certifies": False,
    }


def _worst_for(mesh: msh.TetMesh, frame: solver.Frame, clear: np.ndarray) -> list[list[float]]:
    stress = frame.stress[clear] if clear.any() else frame.stress
    main = np.linalg.eigvalsh(tensors(stress))[:, 2]
    top = np.argsort(-main)[: max(1, len(main) // 50)]
    return [[float(f"{v:.4g}") for v in row] for row in stress[top[:: max(1, len(top) // 24)]]]


__all__ = ["from_motion"]
