"""Calcula una escena: dónde está cada pieza, objeto y mano en cada fotograma, qué es simulado y qué no, y qué no cuadra.

Es la única fuente: el visor solo reproduce estos fotogramas y la IA consulta los mismos. Nunca cambia el documento.

Resultado binario A3SC (little endian), en /api/x/scenes/{id}/frames:
    4 bytes  «A3SC»
    u32      versión (1)
    u32      longitud de la cabecera JSON, rellena con espacios a múltiplo de 4
    JSON     lo que devuelve scenes.get, más {times: n, bodies: [id...]}: piezas, objetos y manos
    f32[]    x y z qx qy qz qw en mm, por fotograma y cuerpo (n * cuerpos * 7), a 30 fotogramas por segundo
"""

from __future__ import annotations

import json
import math
import struct
from dataclasses import dataclass
from typing import Any

import numpy as np

from ...core.errors import A3DError, NotFound
from ...core.geometry import GeometryStore
from ...core.models import Camera, Document, Pose
from ...core.project import clone_document
from ..hands.plan import Body
from ..motion.joints import get_joint
from ..motion.kinematics import DOFS, Mechanism, about, inverse, limits_of, pose_matrix
from ..motion.shapes import quat, rot
from ..motion.simulate import Run, decode, design_key
from .props import OPEN, base_matrix, depth_inside, grasp, size_of, triangles, unit
from .schema import Action, Key, Place, SceneData

FPS = 30
TOUCH = 0.6  # mm que puede meterse una pieza en un objeto sin que se avise: es el orden del error de la malla


@dataclass
class Source:
    """Simulación de la que sale un movimiento, y en qué estado está."""

    raw: bytes | None
    status: str  # ok, copy (se borró, queda la copia de la escena), missing
    run: Run | None = None

    def __post_init__(self) -> None:
        if self.raw is not None:
            try:
                self.run = decode(self.raw)
            except A3DError:
                self.status = "missing"


def source(results: dict[str, bytes], run: str | None) -> Source:
    if raw := results.get(f"motion/{run}"):
        return Source(raw, "ok")
    if raw := results.get(f"scenes/{run}"):
        return Source(raw, "copy")
    return Source(None, "missing")


def _ease(k: float, how: str) -> float:
    k = min(max(k, 0.0), 1.0)
    return k if how == "linear" else k * k * (3 - 2 * k)


def _at(keys: list[Key], t: float, ease: str) -> tuple[float, np.ndarray, float]:
    """Valor, desplazamiento y giro en un instante. Fuera de los puntos se queda en el más cercano."""
    if t <= keys[0].t:
        k = keys[0]
        return k.value, np.array(k.offset, float), k.turn
    for a, b in zip(keys, keys[1:], strict=False):
        if t < b.t:
            k = _ease((t - a.t) / (b.t - a.t), ease)
            return a.value + (b.value - a.value) * k, np.array(a.offset) + (np.array(b.offset) - np.array(a.offset)) * k, a.turn + (b.turn - a.turn) * k
    k = keys[-1]
    return k.value, np.array(k.offset, float), k.turn


def _push(offset: np.ndarray, turn: float, axis: Any, center: np.ndarray) -> np.ndarray:
    m = np.eye(4)
    m[:3, :3] = about(unit(axis), math.radians(turn))
    m[:3, 3] = center + offset - m[:3, :3] @ center
    return m


def _matrices(poses: np.ndarray) -> np.ndarray:
    out = np.tile(np.eye(4), (len(poses), 1, 1))
    for i, p in enumerate(poses):
        out[i, :3, :3], out[i, :3, 3] = rot(p[3:]), p[:3]
    return out


def _run_at(run: Run, t: float) -> np.ndarray:
    """Poses de la simulación en un instante, interpoladas."""
    i = int(np.clip(np.searchsorted(run.times, t, side="right") - 1, 0, len(run.times) - 1))
    a = run.poses[i].astype(float)
    if i + 1 >= len(run.times):
        return a
    k = float(np.clip((t - run.times[i]) / max(float(run.times[i + 1] - run.times[i]), 1e-9), 0, 1))
    b = run.poses[i + 1].astype(float)
    flip = np.where((a[:, 3:] * b[:, 3:]).sum(axis=1) < 0, -1.0, 1.0)[:, None]
    q = a[:, 3:] * (1 - k) + b[:, 3:] * flip * k
    return np.hstack([a[:, :3] * (1 - k) + b[:, :3] * k, q / np.linalg.norm(q, axis=1, keepdims=True)])


class Baker:
    def __init__(self, doc: Document, store: GeometryStore, scene: SceneData, results: dict[str, bytes]) -> None:
        self.doc, self.store, self.scene = doc, store, scene
        self.parts = list(doc.parts)
        self.index = {p: i for i, p in enumerate(self.parts)}
        self.times = np.arange(max(2, round(scene.duration * FPS) + 1)) / FPS
        self.sources = {a.id: source(results, a.run) for a in scene.actions if a.kind == "simulation"}
        self.warnings: list[str] = []
        self.home = np.array([pose_matrix(doc.parts[p].home) for p in self.parts]) if self.parts else np.zeros((0, 4, 4))
        self._points: dict[str, np.ndarray] = {}

    def points(self, pid: str) -> np.ndarray:
        """Puntos de una pieza en sus ejes: vértices y otros repartidos por la superficie (un eje largo solo tiene vértices en las puntas)."""
        gid = self.doc.parts[pid].geometry
        if gid not in self._points:
            mesh = self.store.mesh(gid)
            v = np.unique(np.round(mesh.positions.astype(float), 3), axis=0)
            spread = Body(mesh.positions.astype(float)[mesh.triangles.astype(np.int64)], 2500).samples[0]
            self._points[gid] = np.concatenate([v[:: max(1, len(v) // 4000)], spread])
        return self._points[gid]

    def warn(self, text: str) -> None:
        if text not in self.warnings:
            self.warnings.append(text)

    # --- Piezas -----------------------------------------------------------------------------

    def move_parts(self) -> np.ndarray:
        """(fotogramas, piezas, 4, 4). Parte siempre del ensamble montado, no de donde estén ahora las piezas."""
        s, doc = self.scene, clone_document(self.doc)
        out = np.tile(self.home, (len(self.times), 1, 1, 1))
        sims = sorted((a for a in s.actions if a.kind == "simulation" and self.sources[a.id].run), key=lambda a: a.start)
        joints: dict[str, list[Action]] = {}
        for a in s.actions:
            if a.kind == "joint" and a.joint in doc.joints:
                joints.setdefault(a.joint, []).append(a)
        for j in doc.joints.values():
            j.value = 0.0
        mechs = {j: Mechanism.build(doc, prefer=j) for j in joints}
        last: tuple[Any, ...] | None = None
        for f, t in enumerate(self.times):
            now: list[Any] = []
            sim = next((a for a in reversed(sims) if a.start <= t + 1e-9), sims[0] if sims else None)
            if sim:
                run = self.sources[sim.id].run
                end = sim.run_end if sim.run_end is not None else float(run.times[-1])
                at = sim.run_start + (end - sim.run_start) * min(max((t - sim.start) / (sim.end - sim.start), 0), 1)
                now.append((sim.id, round(at, 6)))
            values: dict[str, float] = {}
            for jid, actions in joints.items():
                actions.sort(key=lambda a: a.start)
                a = next((x for x in reversed(actions) if x.start <= t + 1e-9), None) or (actions[0] if not sims else None)
                if a:
                    values[jid] = _at(a.keys, t, a.ease)[0]
            now.append(tuple(values.items()))
            if (key := tuple(now)) == last:
                out[f] = out[f - 1]
                continue
            last = key
            frame = self.home.copy()
            if sim:
                poses = _matrices(_run_at(run, at))
                for i, pid in enumerate(run.head["parts"]):
                    if pid in self.index:
                        frame[self.index[pid]] = poses[i]
            if values:
                self._put(doc, frame)
                for jid, v in values.items():
                    self._drive(doc, mechs[jid], jid, v)
                frame = np.array([pose_matrix(doc.parts[p].pose) for p in self.parts])
            out[f] = frame
        for a in s.actions:
            if a.kind != "parts":
                continue
            ids = [self.index[p] for p in a.parts if p in self.index]
            if not ids:
                continue
            center = np.mean([self._center(self.parts[i]) for i in ids], axis=0)
            for f, t in enumerate(self.times):
                _, offset, turn = _at(a.keys, t, a.ease)
                out[f, ids] = _push(offset, turn, a.axis, center) @ out[f, ids]
        return out

    def _center(self, pid: str) -> np.ndarray:
        g = self.doc.geometries[self.doc.parts[pid].geometry]
        return (self.home[self.index[pid]] @ [*((np.array(g.bbox_min) + np.array(g.bbox_max)) / 2), 1])[:3]

    def _put(self, doc: Document, frame: np.ndarray) -> None:
        for i, pid in enumerate(self.parts):
            doc.parts[pid].pose = Pose(position=tuple(frame[i, :3, 3].tolist()), quat=quat(frame[i, :3, :3]))

    def _drive(self, doc: Document, mech: Mechanism, jid: str, value: float) -> None:
        j = doc.joints[jid]
        try:
            t, q = mech.solve(j, [value, *mech.values(j)[1:]])
        except A3DError as exc:
            self.warn(f"«{j.name}» no llega a {value:.4g}: {exc.message} La animación se queda donde puede.")
            return
        mech.apply(t)
        for k, v in q.items():  # La próxima medida del giro parte de aquí: así cuenta vueltas enteras.
            doc.joints[k].value = v[0]

    # --- Objetos y manos --------------------------------------------------------------------

    def move_props(self, parts: np.ndarray) -> np.ndarray:
        s, out = self.scene, np.zeros((len(self.times), len(self.scene.props), 4, 4))
        for i, p in enumerate(s.props):
            base = base_matrix(p)
            center = base[:3, 3] + base[:3, :3] @ (0, 0, size_of(p)[2] / 2)
            actions = sorted((a for a in s.actions if a.kind == "prop" and a.prop == p.id), key=lambda a: a.start)
            for f, t in enumerate(self.times):
                m = base
                moves = [a for a in actions if a.keys]
                a = next((x for x in reversed(moves) if x.start <= t + 1e-9), moves[0] if moves else None)
                if a:
                    _, offset, turn = _at(a.keys, t, a.ease)
                    m = _push(offset, turn, a.axis, center) @ m
                for a in actions:
                    if a.part in self.index and t >= a.start:
                        k = self.index[a.part]
                        m = parts[self.frame(min(t, a.end)), k] @ inverse(parts[self.frame(a.start), k]) @ m
                out[f, i] = m
        return out

    def frame(self, t: float) -> int:
        return int(np.clip(round(t * FPS), 0, len(self.times) - 1))

    def hands(self, parts: np.ndarray, props: np.ndarray) -> tuple[list[dict[str, Any]], np.ndarray]:
        """Agarres, y cuánto se ha movido cada mano desde que agarró."""
        s = self.scene
        wanted = [(a.id, a.name, a.start, a.end, a.part, a.prop, a.gesture, a.approach, a.across, a.turns, False) for a in s.actions if a.kind == "hand"]
        if s.place.kind == "hand" and s.place.part:
            wanted.insert(0, ("place", "", 0.0, s.duration, s.place.part, None, "grip", None, None, True, True))
        ids = {p.id: i for i, p in enumerate(s.props)}
        found, moves = [], []
        for hid, name, start, end, part, prop, gesture, approach, across, turns, still in wanted:
            f0 = self.frame(start)
            if part is not None:
                if part not in self.index:
                    continue
                track = parts[:, self.index[part]]
                local = self.store.mesh(self.doc.parts[part].geometry)
                tri = (local.positions.astype(float) @ track[f0, :3, :3].T + track[f0, :3, 3])[local.triangles.astype(np.int64)]
                label = self.doc.parts[part].name
            else:
                if prop not in ids:
                    continue
                track, p = props[:, ids[prop]], s.props[ids[prop]]
                tri, label = triangles(p, track[f0]), p.name or p.shape
            way = approach if approach is not None else self._approach(tri, parts[f0], label, gesture)
            g, width = grasp(tri, gesture, unit(way), None if across is None else np.array(across, float))
            if g is None:
                self.warn(f"No se encontró por dónde coger «{label}»: esa mano no se ve.")
                continue
            if width > OPEN + 12:
                self.warn(f"«{label}» mide {width:.0f} mm entre pulgar y dedos: una mano real abarca unos {OPEN:.0f} mm. Prueba otra dirección en `across`.")
            at, move = np.array(g["point"]), np.zeros((len(self.times), 4, 4))
            back = inverse(track[f0])
            for f, t in enumerate(self.times):
                m = track[self.frame(min(max(t, start), end))] @ back
                if not turns:
                    shift = (m @ [*at, 1])[:3] - at
                    m = np.eye(4)
                    m[:3, 3] = shift
                move[f] = m
            found.append({"id": hid, "name": name, "start": start, "end": end, "still": still, "grasp": g})
            moves.append(move)
        return found, np.stack(moves, axis=1) if moves else np.zeros((len(self.times), 0, 4, 4))

    def _approach(self, tri: np.ndarray, parts: np.ndarray, label: str, gesture: str) -> np.ndarray:
        """Desde fuera del conjunto hacia la pieza, mejor desde arriba."""
        boxes = [self._box(i, parts) for i in range(len(self.parts))]
        lo, hi = np.min([b[0] for b in boxes], axis=0), np.max([b[1] for b in boxes], axis=0)
        p = tri.reshape(-1, 3)
        a, b = p.min(axis=0), p.max(axis=0)
        best = min(((-1.0 if k == 2 and side > 0 else 0.0) + float((hi[k] - b[k]) if side > 0 else (a[k] - lo[k])) / 10 + (2.0 if k == 2 and side < 0 else 0.0), k, side)
                   for k in range(3) for side in (1, -1))
        way = np.zeros(3)
        way[best[1]] = -best[2]
        return way

    def _box(self, i: int, parts: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        p = self.points(self.parts[i]) @ parts[i, :3, :3].T + parts[i, :3, 3]
        return p.min(axis=0), p.max(axis=0)

    # --- Alrededor --------------------------------------------------------------------------

    def bounds(self, parts: np.ndarray, ids: list[int] | None = None) -> tuple[np.ndarray, np.ndarray]:
        chosen = ids or [i for i, p in enumerate(self.parts) if self.doc.parts[p].visible] or list(range(len(self.parts)))
        boxes = [self._box(i, parts) for i in chosen]
        return (np.min([b[0] for b in boxes], axis=0), np.max([b[1] for b in boxes], axis=0)) if boxes else (np.full(3, -50.0), np.full(3, 50.0))

    def place(self, parts: np.ndarray) -> dict[str, Any]:
        """Apoyo ya resuelto: `center` es el centro de la cara que toca el objeto y `normal`, hacia dónde mira."""
        p: Place = self.scene.place
        lo, hi = self.bounds(parts[0])
        c, size, offset = (lo + hi) / 2, hi - lo, np.array(p.offset, float)
        if p.kind in ("none", "hand"):
            return {"kind": p.kind}
        if p.kind == "wall":
            k, sign = {"back": (1, 1), "front": (1, -1), "left": (0, -1), "right": (0, 1)}[p.side]
            normal = np.zeros(3)
            normal[k] = -sign
            at = c.copy()
            at[k] = hi[k] if sign > 0 else lo[k]
            wide = float(max(size) * 5)
            return {"kind": "wall", "center": (at + offset).tolist(), "normal": normal.tolist(), "size": list(p.size or (max(wide, 900.0), max(wide * 0.7, 700.0), 40.0))}
        at = np.array((c[0], c[1], lo[2]))
        big = float(max(size[0], size[1]))
        auto = (max(big * 3.4, 700.0), max(big * 2.4, 480.0), 30.0) if p.kind == "table" else (max(big * 12, 3000.0), max(big * 12, 3000.0), 1.0)
        return {"kind": p.kind, "center": (at + offset).tolist(), "normal": [0, 0, 1], "size": list(p.size or auto)}

    def shots(self, parts: np.ndarray, props: np.ndarray) -> list[dict[str, Any]]:
        out = []
        ids = {p.id: i for i, p in enumerate(self.scene.props)}
        for s in sorted(self.scene.shots, key=lambda s: s.t) or [None]:
            if s is not None and s.camera is not None:
                out.append({"t": s.t, "camera": s.camera.model_dump()})
                continue
            f = self.frame(s.t if s else 0)
            chosen = [self.index[x] for x in s.focus if x in self.index] if s else []
            boxes = [self.bounds(parts[f], chosen)] if chosen or not (s and any(x in ids for x in s.focus)) else []
            for x in s.focus if s else []:
                if x in ids:
                    v = triangles(self.scene.props[ids[x]], props[f, ids[x]]).reshape(-1, 3)
                    boxes.append((v.min(axis=0), v.max(axis=0)))
            lo, hi = np.min([b[0] for b in boxes], axis=0), np.max([b[1] for b in boxes], axis=0)
            center, radius, fov = (lo + hi) / 2, max(float(np.linalg.norm(hi - lo)) / 2, 0.5), 35.0
            away = unit(s.toward if s else (1, -1.25, 0.85)) * radius * 1.15 / math.sin(math.radians(fov) / 2) / (s.zoom if s else 1)
            out.append({"t": s.t if s else 0.0, "camera": Camera(position=tuple((center + away).tolist()), target=tuple(center.tolist()), fov=fov).model_dump()})
        return out

    def labels(self, parts: np.ndarray, props: np.ndarray) -> list[dict[str, Any]]:
        """Cada rótulo con el cuerpo al que acompaña y su punto en los ejes de ese cuerpo."""
        out = []
        ids = {p.id: i for i, p in enumerate(self.scene.props)}
        for x in self.scene.labels:
            item = {"id": x.id, "text": x.text, "start": x.start, "end": x.end if x.end is not None else self.scene.duration, "body": None, "point": None}
            m = None
            if x.part in self.index:
                m, item["body"] = parts[0, self.index[x.part]], x.part
                lo, hi = self._box(self.index[x.part], parts[0])
            elif x.prop in ids:
                m, item["body"] = props[0, ids[x.prop]], x.prop
                v = triangles(self.scene.props[ids[x.prop]], m).reshape(-1, 3)
                lo, hi = v.min(axis=0), v.max(axis=0)
            if x.at is not None or m is not None:
                at = np.array(x.at, float) if x.at is not None else np.array(((lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2, hi[2]))
                item["point"] = [round(float(v), 3) for v in (at if m is None else (inverse(m) @ [*at, 1])[:3])]
            out.append(item)
        return out

    def clashes(self, parts: np.ndarray, props: np.ndarray, place: dict[str, Any]) -> None:
        """Avisa si una pieza se mete en un objeto o en el apoyo. Mira puntos de la superficie de las piezas cada 1/6 s: es aproximado."""
        s, frames = self.scene, range(0, len(self.times), 5)
        solids: list[tuple[str, str, np.ndarray, Any, float, float]] = []
        for i, p in enumerate(s.props):
            solids.append((f"el objeto «{p.name or p.id}»", p.shape, size_of(p), lambda f, i=i: props[f, i], p.start, p.end if p.end is not None else s.duration))
        if place["kind"] in ("table", "wall", "floor"):
            w, d, h = place["size"]
            m = np.eye(4)
            if place["kind"] == "wall":
                n = np.array(place["normal"])
                m[:3, :3] = np.column_stack([np.cross((0, 0, 1), n), (0, 0, 1), n])
            m[:3, 3] = np.array(place["center"]) - m[:3, 2] * h
            size = np.array((w, d, h if place["kind"] != "floor" else 1000.0))
            if place["kind"] == "floor":
                m[2, 3] = place["center"][2] - 1000.0
            solids.append(({"table": "la mesa", "wall": "la pared", "floor": "el suelo"}[place["kind"]], "box", size, lambda f, m=m: m, 0.0, s.duration))
        for name, shape, size, matrix, start, end in solids:
            reach = float(np.linalg.norm(size))
            for i, pid in enumerate(self.parts):
                if not self.doc.parts[pid].visible:
                    continue
                worst, when, last = 0.0, 0.0, None
                for f in frames:
                    if not start - 1e-9 <= self.times[f] <= end + 1e-9:
                        continue
                    rel = inverse(matrix(f)) @ parts[f, i]
                    if last is not None and np.abs(rel - last).max() < 1e-6:
                        continue
                    last = rel
                    v = self.points(pid)
                    if np.linalg.norm(rel[:3, 3]) - float(np.abs(v).max()) * 2 > reach:
                        continue
                    deep = depth_inside(shape, size, v @ rel[:3, :3].T + rel[:3, 3])
                    if deep > worst:
                        worst, when = deep, float(self.times[f])
                if worst > TOUCH:
                    self.warn(f"«{self.doc.parts[pid].name}» se mete {worst:.1f} mm en {name} hacia t = {when:.1f} s.")

    # --- Todo junto -------------------------------------------------------------------------

    def bake(self, design: str | None = None) -> tuple[dict[str, Any], np.ndarray]:
        s, key = self.scene, design_key(self.doc)
        parts = self.move_parts()
        props = self.move_props(parts)
        hands, carried = self.hands(parts, props)
        place = self.place(parts) if self.parts else {"kind": "none"}
        if self.parts:
            self.clashes(parts, props, place)
        elements = [element(self.doc, s, a, self.sources.get(a.id), key) for a in s.actions]
        for e in elements:
            for w in e["problems"]:
                self.warn(w)
        if design and design != key and not any(e.get("source", {}).get("stale") for e in elements):
            self.warn("El diseño cambió desde que se hizo esta escena: se enseña con el diseño de ahora. Revísala.")
        if s.place.kind == "hand" and s.place.part not in self.index:
            self.warn("La pieza por la que se sostenía ya no existe: se ve sin mano.")
        head = {**s.model_dump(), "basis": overall(elements), "actions": elements, "place": place, "hands": hands,
                "labels": self.labels(parts, props), "shots": self.shots(parts, props), "warnings": self.warnings,
                "props": [{**p.model_dump(), "size": size_of(p).tolist(), "end": p.end if p.end is not None else s.duration} for p in s.props],
                "changed": bool(design and design != key), "fps": FPS}
        bodies = [*self.parts, *(p.id for p in s.props), *(f"hand:{h['id']}" for h in hands)]
        m = np.concatenate([parts, props, carried], axis=1)
        out = np.zeros((len(self.times), len(bodies), 7), np.float32)
        out[..., :3] = m[..., :3, 3]
        for b in range(len(bodies)):
            before = None
            for f in range(len(self.times)):
                if f and np.array_equal(m[f, b, :3, :3], m[f - 1, b, :3, :3]):
                    out[f, b, 3:] = out[f - 1, b, 3:]
                    continue
                q = np.array(quat(m[f, b, :3, :3]))
                if before is not None and q @ before < 0:
                    q = -q
                out[f, b, 3:] = before = q
        head["bodies"] = bodies
        return head, out


def element(doc: Document, s: SceneData, a: Action, src: Source | None, key: str) -> dict[str, Any]:
    """Una acción con su procedencia: esto es lo que ven la persona y la IA."""
    out: dict[str, Any] = {**a.model_dump(), "title": a.name or _name(doc, s, a),
                           "basis": "simulated" if a.kind == "simulation" else "illustrated", "problems": []}
    bad = out["problems"]
    for pid in [*a.parts, *([a.part] if a.part else [])]:
        if pid not in doc.parts:
            bad.append(f"«{out['title']}» usaba una pieza que ya no existe.")
    if a.joint and a.joint not in doc.joints:
        bad.append(f"«{out['title']}» movía una junta que ya no existe: no se ve.")
    if a.kind != "simulation":
        return out
    out["source"] = {"run": a.run, "status": src.status, "title": None, "stale": False}
    if src.run is None:
        bad.append("La simulación de la que salía este movimiento se borró: esas piezas no se mueven. Vuelve a simular y cámbiala.")
        return out
    head = src.run.head
    end = a.run_end if a.run_end is not None else float(src.run.times[-1])
    out["source"] |= {"title": head["title"], "stale": head["design"] != key, "draft": head["summary"]["draft"], "stable": head["summary"]["stable"],
                   "from": a.run_start, "to": end, "speed": round((end - a.run_start) / (a.end - a.start), 3)}
    if out["source"]["stale"]:
        bad.append(f"El diseño cambió después de «{head['title']}»: ese movimiento es del diseño anterior. Vuelve a simular.")
    if src.status == "copy":
        bad.append(f"«{head['title']}» ya no está en la lista de simulaciones: se enseña la copia que guardó la escena.")
    if not head["summary"]["stable"]:
        bad.append(f"«{head['title']}» se volvió inestable: ese movimiento no es de fiar.")
    if head["summary"]["draft"]:
        bad.append(f"«{head['title']}» es un borrador: movimiento aproximado.")
    return out


def _name(doc: Document, s: SceneData, a: Action) -> str:
    part = lambda p: doc.parts[p].name if p in doc.parts else "una pieza borrada"  # noqa: E731
    prop = next((p.name or p.id for p in s.props if p.id == a.prop), "un objeto")
    if a.kind == "joint":
        return doc.joints[a.joint].name if a.joint in doc.joints else "Junta borrada"
    if a.kind == "simulation":
        return "Movimiento del mecanismo"
    if a.kind == "parts":
        return part(a.parts[0]) + (f" y {len(a.parts) - 1} más" if len(a.parts) > 1 else "")
    if a.kind == "hand":
        return f"Mano en {part(a.part) if a.part else prop}"
    return prop


def overall(elements: list[dict[str, Any]]) -> str:
    kinds = {e["basis"] for e in elements}
    return "static" if not kinds else "mixed" if len(kinds) > 1 else next(iter(kinds))


def encode(head: dict[str, Any], frames: np.ndarray) -> bytes:
    raw = json.dumps({**head, "times": len(frames)}, ensure_ascii=False, separators=(",", ":")).encode()
    raw += b" " * (-len(raw) % 4)
    return b"".join([b"A3SC", struct.pack("<II", 1, len(raw)), raw, frames.astype("<f4").tobytes()])


def check(doc: Document, scene: SceneData, results: dict[str, bytes]) -> None:
    """Al escribir se exige que todo exista y sea posible; después, lo que falte se avisa sin romper la escena."""
    props = [p.id for p in scene.props]
    names = [*props, *(a.id for a in scene.actions), *(x.id for x in scene.labels)]
    if len(set(names)) < len(names):
        raise A3DError("params_invalid", "Hay dos elementos con el mismo id en la escena.", details={"ids": names})
    if clash := set(props) & set(doc.parts):
        raise A3DError("params_invalid", "Un objeto no puede llevar el id de una pieza.", details={"ids": sorted(clash)})

    def part(pid: str | None) -> None:
        if pid is not None and pid not in doc.parts:
            raise NotFound("part", pid, list(doc.parts))

    def prop(pid: str | None) -> None:
        if pid is not None and pid not in props:
            raise A3DError("prop_not_found", f"No hay ningún objeto «{pid}» en la escena.", status=404, details={"known": props})

    part(scene.place.part)
    if scene.place.kind == "hand" and not scene.place.part:
        raise A3DError("params_invalid", "Para sostenerlo con una mano indica por qué pieza se coge, en `place.part`.")
    for a in scene.actions:
        for pid in [*a.parts, a.part]:
            part(pid)
        prop(a.prop)
        if a.end > scene.duration + 1e-6:
            raise A3DError("params_invalid", f"Una acción acaba en {a.end:g} s y la escena dura {scene.duration:g} s.", hint="Alarga `duration` o acorta la acción.")
        if a.kind == "joint":
            _check_joint(doc, a)
        if a.kind == "simulation":
            src = source(results, a.run)
            if src.run is None:
                raise A3DError("run_not_found", "Esa simulación no existe.", status=404, hint="Lanza una con motion.simulate o mira motion.list_runs.",
                               details={"known": [k.removeprefix("motion/") for k in results if k.startswith("motion/")]})
            last = float(src.run.times[-1])
            if a.run_start >= (a.run_end if a.run_end is not None else last) or (a.run_end or 0) > last + 0.05:
                raise A3DError("params_invalid", f"Ese tramo no existe: la simulación dura {last:.2f} s.")
    sims = [a for a in scene.actions if a.kind == "simulation"]
    for a in scene.actions:
        if a.kind == "joint" and any(b.start < a.end and a.start < b.end for b in sims):
            raise A3DError("params_invalid", "Una junta no puede moverse a la vez por animación y por simulación: no se sabría qué es real.",
                           hint="Pon la acción de la junta antes o después de la simulación.", details={"action": a.id})
    for x in scene.labels:
        part(x.part)
        prop(x.prop)
    for s in scene.shots:
        for x in s.focus:
            if x not in props:
                part(x)


def _check_joint(doc: Document, a: Action) -> None:
    j = get_joint(doc, a.joint)
    if not DOFS[j.type]:
        raise A3DError("joint_fixed", f"«{j.name}» es una unión fija: no se mueve.")
    if lim := limits_of(j)[0]:
        lo, hi = min(k.value for k in a.keys), max(k.value for k in a.keys)
        if lo < lim.lower - 1e-6 or hi > lim.upper + 1e-6:
            raise A3DError("joint_limit", f"La animación saca «{j.name}» de sus límites ({lim.lower:g} a {lim.upper:g}).", details={"joint": j.id, "min": lo, "max": hi})


__all__ = ["FPS", "Baker", "check", "encode", "source"]
