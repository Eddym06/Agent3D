"""Choques y alcance de un conjunto de ForgeDown en todo el movimiento de sus uniones.

Se busca sobre mallas con un error de teselado conocido y se confirma con el sólido exacto. El recorrido es por
muestreo: no encontrar un choque no demuestra que no exista, y el resultado lo dice siempre. El tiempo se corta
para no bloquear el diseño; si se corta, también se dice.
"""

from __future__ import annotations

import itertools
import math
import threading
import time
from collections import OrderedDict
from collections.abc import Sequence
from contextvars import ContextVar
from dataclasses import dataclass, replace
from typing import Any

import fcl
import numpy as np
from build123d import Location, Shape
from nanocct.BRep import BRep_Tool
from nanocct.BRepBuilderAPI import BRepBuilderAPI_Copy, BRepBuilderAPI_MakeVertex
from nanocct.BRepExtrema import BRepExtrema_DistShapeShape
from nanocct.BRepMesh import BRepMesh_IncrementalMesh
from nanocct.gp import gp_Pnt, gp_Trsf
from nanocct.TopAbs import TopAbs_Orientation
from nanocct.TopLoc import TopLoc_Location

from ...core.geometry import placed_nodes, tight_box
from ..retouch.build import _boolean
from .body import Body, combine, nothing_shared
from .body import volume as volume_of
from .clay import meshbody
from .evaluate import Wrong
from .sweep import HELPERS, WORTH, Crew, Mesh, gap_between, only_touching, pair, solid_of, tree  # noqa: F401

EXACT_VOLUME = 1e-4  # mm³: el mismo tope que el montaje (`_check_overlaps`)
DEFAULT_TIME = 15.0  # segundos; deja margen al tope de 20 s de un conjunto grande
HALTON_PRIMES = (2, 3, 5, 7, 11, 13, 17, 19, 23, 29, 31, 37, 41, 43, 47)
MAX_CLOUD = 2000
ONE_CLASH: ContextVar[bool] = ContextVar("one_clash", default=False)  # al probar márgenes basta con saber si choca: se para en el primero confirmado
SWEEP = 41  # Posiciones de cada unión por separado: en una vuelta entera, una cada 9°


def _round(value: Any, digits: int = 4) -> Any:
    if isinstance(value, float):
        return round(value, digits)
    if isinstance(value, (list, tuple)):
        return [_round(x, digits) for x in value]
    if isinstance(value, dict):
        return {k: _round(v, digits) for k, v in value.items()}
    return value


def _trsf(m: np.ndarray) -> gp_Trsf:
    t = gp_Trsf()
    t.SetValues(*[float(m[i, j]) for i in range(3) for j in range(4)])
    return t


def _placed(shape: Any, m: np.ndarray) -> Any:
    return shape.moved(Location(_trsf(m)))


def _about(axis: np.ndarray, degrees: float) -> np.ndarray:
    """Giro de `degrees` alrededor de `axis` (right-hand)."""
    a = float(degrees) * math.pi / 180.0
    c, s = math.cos(a), math.sin(a)
    x, y, z = (float(v) for v in axis)
    return np.array(
        [
            [c + x * x * (1 - c), x * y * (1 - c) - z * s, x * z * (1 - c) + y * s],
            [y * x * (1 - c) + z * s, c + y * y * (1 - c), y * z * (1 - c) - x * s],
            [z * x * (1 - c) - y * s, z * y * (1 - c) + x * s, c + z * z * (1 - c)],
        ],
        float,
    )


def _halton(index: int, base: int) -> float:
    f, r = 1.0, 0.0
    while index > 0:
        f /= base
        r += f * (index % base)
        index //= base
    return r


def _clamp(value: float, low: float, high: float) -> float:
    return min(max(float(value), low), high)


@dataclass
class Degree:
    """Un grado de libertad escalar de una unión: el giro de una revolute o el avance de una slider."""

    joint: str
    kind: str  # turn | slide
    low: float
    high: float
    unit: str  # deg | mm


@dataclass
class ClashOut:
    """Un choque confirmado: pareja, valores de las uniones, cuánto se meten y dónde."""

    a: str
    b: str
    values: dict[str, Any]  # Valores en el primer contacto (el ángulo calculado a mano)
    onset_depth_mm: float
    depth_mm: float  # Lo máximo confirmado en ese choque
    volume_mm3: float
    point: list[float]
    deepest: dict[str, Any]
    confirmed: bool = True
    unit: str = "mm"

    def to_dict(self) -> dict[str, Any]:
        return _round(
            {
                "a": self.a,
                "b": self.b,
                "values": self.values,
                "at": self.values,
                "onset_depth_mm": self.onset_depth_mm,
                "depth_mm": self.depth_mm,
                "max_depth_mm": self.depth_mm,
                "volume_mm3": self.volume_mm3,
                "point": self.point,
                "deepest": self.deepest,
                "confirmed": self.confirmed,
                "unit": self.unit,
            }
        )


@dataclass
class ClearOut:
    """Resultado de una regla `clear`: choques, holgura mínima, posiciones y si se cortó por tiempo."""

    name: str
    ok: bool
    positions: int
    clashes: list[ClashOut]
    clearance: float | None
    clearance_pair: list[str] | None
    clearance_point: list[float] | None
    clearance_values: dict[str, Any] | None
    min_required: float | None
    truncated: bool
    seconds: float
    note: str
    label: str = ""
    mesh_error_mm: float = 0.0

    @property
    def clearance_mm(self) -> float | None:
        return self.clearance

    def to_dict(self) -> dict[str, Any]:
        return _round(
            {
                "name": self.name,
                "ok": self.ok,
                "positions": self.positions,
                "clashes": [c.to_dict() for c in self.clashes],
                "clearance_mm": self.clearance,
                "clearance": self.clearance,
                "clearance_pair": self.clearance_pair,
                "clearance_point": self.clearance_point,
                "clearance_values": self.clearance_values,
                "min_mm": self.min_required,
                "truncated": self.truncated,
                "seconds": self.seconds,
                "mesh_error_mm": self.mesh_error_mm,
                "approximate": True,
                "note": self.note,
                **({"why": self.label} if self.label else {}),
            }
        )


@dataclass
class ReachOut:
    """Resultado de una regla `reach`: caja o nube de puntos de una cara y si llega a un punto."""

    name: str
    ok: bool
    mode: str
    piece: str
    step: str
    face: str
    box_min: list[float] | None
    box_max: list[float] | None
    points: list[list[float]] | None
    target: list[float] | None
    reaches: bool | None
    distance_mm: float | None
    point: list[float] | None
    values: dict[str, Any] | None
    tolerance_mm: float
    positions: int
    truncated: bool
    seconds: float
    note: str
    label: str = ""
    mesh_error_mm: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        box = {"min": self.box_min, "max": self.box_max} if self.box_min is not None and self.box_max is not None else None
        return _round(
            {
                "name": self.name,
                "ok": self.ok,
                "mode": self.mode,
                "piece": self.piece,
                "step": self.step,
                "face": self.face,
                "box": box,
                "box_min": self.box_min,
                "box_max": self.box_max,
                "points": self.points,
                "target": self.target,
                "reaches": self.reaches,
                "distance_mm": self.distance_mm,
                "point": self.point,
                "values": self.values,
                "tolerance_mm": self.tolerance_mm,
                "positions": self.positions,
                "truncated": self.truncated,
                "seconds": self.seconds,
                "mesh_error_mm": self.mesh_error_mm,
                "approximate": True,
                "note": self.note,
                **({"why": self.label} if self.label else {}),
            }
        )


class _Budget:
    def __init__(self, seconds: float, started: float) -> None:
        self.deadline = started + seconds
        self.truncated = False

    def expired(self) -> bool:
        if time.monotonic() > self.deadline:
            self.truncated = True
            return True
        return False


class Motion:
    """Cinemática de un conjunto de ForgeDown: árbol de uniones y desplazamiento de cada pieza."""

    def __init__(self, pieces: list[Any], joints: list[Any], couplings: Sequence[Any] = ()) -> None:
        self.pieces = {p.name: p for p in pieces}
        self.order = [p.name for p in pieces]
        self.index = {name: i for i, name in enumerate(self.order)}
        self.joints = list(joints)
        self.joint_by_name = {j.name: j for j in self.joints}
        self.parent_joint: dict[str, Any] = {}
        self.children: dict[str, list[Any]] = {name: [] for name in self.order}
        self.degrees: list[Degree] = []
        self.joint_dofs: dict[str, list[tuple[int, str]]] = {}
        self.notes: list[str] = []
        for j in self.joints:
            if j.parent not in self.pieces or j.child not in self.pieces:
                raise Wrong(f"la unión «{j.name}» apunta a una pieza que no está en el conjunto.", "Revisa las piezas de la unión.")
            if j.child in self.parent_joint:
                raise Wrong(
                    f"la pieza «{j.child}» tiene dos uniones por encima («{self.parent_joint[j.child].name}» y «{j.name}»).",
                    "Una pieza solo se mueve respecto de una base; quita una de esas uniones.",
                )
            self.parent_joint[j.child] = j
            self.children[j.parent].append(j)
            dofs: list[tuple[int, str]] = []
            if j.type == "ball":
                self.notes.append(f"«{j.name}» es una rótula: se recorre solo un giro alrededor de su eje; las otras dos direcciones no se miran.")
            if j.type in ("revolute", "cylindrical", "ball"):
                if j.limits is not None:
                    low, high = float(j.limits[0]), float(j.limits[1])
                elif j.type == "ball":
                    low, high = -180.0, 180.0
                    self.notes.append(f"«{j.name}» es una rótula sin topes: se recorrió un giro de −180 a 180° alrededor de su eje.")
                else:
                    low, high = -180.0, 180.0
                    self.notes.append(f"«{j.name}» no tiene topes: se recorrió de −180 a 180°.")
                dofs.append((len(self.degrees), "turn"))
                self.degrees.append(Degree(j.name, "turn", low, high, "deg"))
            if j.type == "slider":
                if j.limits is None:
                    self.notes.append(f"«{j.name}» desliza sin topes: no se recorrió su avance.")
                else:
                    low, high = float(j.limits[0]), float(j.limits[1])
                    dofs.append((len(self.degrees), "slide"))
                    self.degrees.append(Degree(j.name, "slide", low, high, "mm"))
            if j.type == "cylindrical" and j.limits2 is not None:
                low, high = float(j.limits2[0]), float(j.limits2[1])
                dofs.append((len(self.degrees), "slide"))
                self.degrees.append(Degree(j.name, "slide", low, high, "mm"))
            if dofs:
                self.joint_dofs[j.name] = dofs
        self._check_tree()
        self._tie(couplings)
        self.low = np.array([d.low for d in self.degrees], float)
        self.high = np.array([d.high for d in self.degrees], float)
        self.home = np.clip(np.zeros(len(self.degrees), float), self.low, self.high) if self.degrees else np.zeros(0)
        self.mount = {name: np.array(p.matrix, float) for name, p in self.pieces.items()}
        self.axes = {j.name: np.array(j.axis, float) for j in self.joints}
        self.origins = {j.name: np.array(j.origin, float) for j in self.joints}
        self.rigid = self._rigid_groups()

    def _tie(self, couplings: Sequence[Any]) -> None:
        """Las uniones acopladas se mueven juntas: solo cuenta como libre una de cada grupo, y su recorrido es el que admiten todas."""
        size = len(self.degrees)
        speed = np.eye(size)  # Cuánto se mueve cada grado por cada unidad de los libres
        lead = list(range(size))
        for c in couplings:
            if c.first not in self.joint_dofs or c.second not in self.joint_dofs:
                continue
            a, z = self.joint_dofs[c.first][0][0], self.joint_dofs[c.second][0][0]
            if lead[a] == lead[z]:
                continue  # El lenguaje ya comprobó que el lazo cuadra
            # Lo que seguía al grupo de la segunda pasa a seguir al de la primera
            keep, drop = lead[a], lead[z]
            k = speed[a, keep] * c.ratio / speed[z, drop]
            for i in range(size):
                if lead[i] == drop:
                    speed[i, keep], speed[i, drop], lead[i] = speed[i, drop] * k, 0.0, keep
        free = sorted(set(lead))
        spans = self.degrees
        self.degrees = []
        for x in free:
            low, high = -math.inf, math.inf
            for i in range(size):
                if lead[i] == x:
                    ends = sorted((spans[i].low / speed[i, x], spans[i].high / speed[i, x]))
                    low, high = max(low, ends[0]), min(high, ends[1])
            if low > high:
                raise Wrong(f"los topes de «{spans[x].joint}» y los de las uniones acopladas a ella no dejan ninguna posición en común.", "Revisa los topes o la relación.")
            self.degrees.append(Degree(spans[x].joint, spans[x].kind, low, high, spans[x].unit))
        self.speed = speed[:, free] if size else np.zeros((0, 0))

    def _check_tree(self) -> None:
        state: dict[str, int] = {}

        def visit(name: str) -> None:
            state[name] = 1
            for j in self.children.get(name, []):
                if state.get(j.child) == 1:
                    raise Wrong(
                        f"las uniones forman un ciclo alrededor de «{j.child}»: no se pueden mover todas a la vez.",
                        "Quita esa unión del conjunto o compruébalo con las juntas del proyecto.",
                    )
                if not state.get(j.child):
                    visit(j.child)
            state[name] = 2

        for name in self.order:
            if not state.get(name):
                visit(name)

    def _rigid_groups(self) -> dict[str, int]:
        parent = {name: name for name in self.order}

        def find(x: str) -> str:
            while parent[x] != x:
                parent[x] = parent[parent[x]]
                x = parent[x]
            return x

        for j in self.joints:
            if j.type == "fixed":
                a, b = find(j.parent), find(j.child)
                if a != b:
                    parent[b] = a
        roots: dict[str, int] = {}
        out = {}
        for name in self.order:
            r = find(name)
            if r not in roots:
                roots[r] = len(roots)
            out[name] = roots[r]
        return out

    def _joint_values(self, x: np.ndarray) -> dict[str, list[float]]:
        every = self.speed @ x
        return {name: [float(every[i]) for i, _ in dofs] for name, dofs in self.joint_dofs.items()}

    def _joint_matrix(self, j: Any, values: list[float]) -> np.ndarray:
        r = np.eye(3)
        t = np.zeros(3)
        axis = self.axes[j.name]
        dofs = self.joint_dofs.get(j.name, [])
        for (_, kind), value in zip(dofs, values, strict=True):
            if kind == "turn":
                r = _about(axis, value)
            else:
                t = t + axis * float(value)
        m = np.eye(4)
        m[:3, :3] = r
        origin = self.origins[j.name]
        m[:3, 3] = t + origin - r @ origin
        return m

    def _all_joint_matrices(self, x: np.ndarray) -> dict[str, np.ndarray]:
        values = self._joint_values(x)
        return {j.name: self._joint_matrix(j, values.get(j.name, [])) for j in self.joints}

    def deltas(self, x: np.ndarray) -> dict[str, np.ndarray]:
        mats = self._all_joint_matrices(x)
        out = {name: np.eye(4) for name in self.order}
        visited: set[str] = set()

        def walk(name: str) -> None:
            visited.add(name)
            for j in self.children.get(name, []):
                out[j.child] = out[name] @ mats[j.name]
                walk(j.child)

        for name in self.order:
            if name not in self.parent_joint:
                walk(name)
        if len(visited) != len(self.order):
            raise Wrong("no se pudo recorrer el árbol de uniones del conjunto.", "Revisa que cada pieza tenga una sola base.")
        return out

    def delta_of(self, piece: str, x: np.ndarray) -> np.ndarray:
        chain = []
        name = piece
        while name in self.parent_joint:
            j = self.parent_joint[name]
            chain.append(j)
            name = j.parent
        if not chain:
            return np.eye(4)
        values = self._joint_values(x)
        out = np.eye(4)
        for j in reversed(chain):
            out = out @ self._joint_matrix(j, values.get(j.name, []))
        return out

    def world(self, deltas: dict[str, np.ndarray]) -> np.ndarray:
        return np.array([deltas[name] @ self.mount[name] for name in self.order], float)

    def world_of(self, piece: str, x: np.ndarray) -> np.ndarray:
        return self.delta_of(piece, x) @ self.mount[piece]

    def values(self, x: np.ndarray) -> dict[str, Any]:
        values = self._joint_values(x)
        out: dict[str, Any] = {}
        for j in self.joints:
            dofs = self.joint_dofs.get(j.name, [])
            if not dofs:
                out[j.name] = 0.0
                continue
            vals = values.get(j.name, [])
            if len(vals) == 1:
                out[j.name] = round(float(vals[0]), 4)
            else:
                out[j.name] = {kind: round(float(v), 4) for (_, kind), v in zip(dofs, vals, strict=True)}
        return out

    def base_samples(self) -> list[np.ndarray]:
        """Primero cada grado por separado y sus extremos; después combinaciones repartidas y repetibles."""
        d = len(self.degrees)
        if d == 0:
            return [np.zeros(0)]
        out: list[np.ndarray] = []
        seen: set[tuple[float, ...]] = set()

        def add(x: np.ndarray) -> None:
            key = tuple(round(float(v), 9) for v in x)
            if key not in seen:
                seen.add(key)
                out.append(x.copy())

        home = self.home
        add(np.zeros(d))
        for i in range(d):
            low, high = float(self.low[i]), float(self.high[i])
            if abs(high - low) < 1e-12:
                values = [low]
            else:
                values = [float(home[i]), low, high]
                values += [float(v) for v in np.linspace(low, high, SWEEP)[1:-1]]
            for value in dict.fromkeys(round(v, 9) for v in values):
                x = home.copy()
                x[i] = value
                add(x)
        if d >= 2:
            if d <= 5:
                for corner in itertools.product((0.0, 1.0), repeat=d):
                    x = np.array([self.low[i] + corner[i] * (self.high[i] - self.low[i]) for i in range(d)], float)
                    add(x)
            count = 160
            for k in range(1, count + 1):
                x = np.array(
                    [self.low[i] + _halton(k, HALTON_PRIMES[i % len(HALTON_PRIMES)]) * (self.high[i] - self.low[i]) for i in range(d)],
                    float,
                )
                add(x)
        return out


# --- Mallas y distancias ----------------------------------------------------------------------------


class Recent:
    """Lo último que se calculó sobre unas formas, para no repetirlo si el diseño cambia en otra parte. Las formas se reconocen por ser el
    mismo objeto (los pasos sin cambios lo devuelven): se guardan con el resultado para que su identidad no pueda pasar a otra."""

    def __init__(self, size: int) -> None:
        self.size, self.kept, self.lock = size, OrderedDict(), threading.Lock()

    def get(self, key: Any) -> Any:
        with self.lock:
            if key not in self.kept:
                return None
            self.kept.move_to_end(key)
            return self.kept[key][0]

    def put(self, key: Any, value: Any, shapes: Sequence[Any]) -> Any:
        with self.lock:
            self.kept[key] = (value, tuple(shapes))
            while len(self.kept) > self.size:
                self.kept.popitem(last=False)
        return value


MESHES = Recent(300)
FINES = Recent(100)
FINE, FINER = 0.01, 0.003  # mm: con la segunda se ve una holgura de 0,02 mm, la de unos engranajes ajustados
BOXES = Recent(600)
CLEARS = Recent(60)


def corners_of(shape: Any) -> np.ndarray:
    """Las ocho esquinas de su caja justa."""
    if (known := BOXES.get(id(shape))) is not None:
        return known
    box = shape.bounding_box(optimal=True) if hasattr(shape, "manifold") else tight_box(shape)
    return BOXES.put(id(shape), np.array([(x, y, z) for x in (box.min.X, box.max.X) for y in (box.min.Y, box.max.Y) for z in (box.min.Z, box.max.Z)], float), [shape])


def mesh_of(shape: Any) -> Mesh:
    return MESHES.get(id(shape)) or MESHES.put(id(shape), _new_mesh(shape), [shape])


def fine_mesh_of(shape: Any) -> Mesh:
    """La misma malla mucho más cerca de la forma exacta: para dos piezas tan juntas que con la de siempre no se sabe si se tocan.
    Una forma muy curva se queda a una centésima: más fina serían cientos de miles de triángulos."""
    usual = mesh_of(shape)
    if usual.error <= FINE or not usual.plain:
        return usual
    if (known := FINES.get(id(shape))) is not None:
        return known
    mesh = _new_mesh(shape, FINER if len(usual.triangles) < 15_000 else FINE)
    return FINES.put(id(shape), mesh, [shape])


def _weld(vertices: np.ndarray, triangles: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    if len(vertices) == 0 or len(triangles) == 0:
        return vertices, triangles
    step = max(float(np.ptp(vertices, axis=0).max()) * 1e-6, 1e-6)
    _, first, inverse = np.unique(np.round(vertices / step).astype(np.int64), axis=0, return_index=True, return_inverse=True)
    tri = inverse.reshape(-1)[triangles.astype(np.int64)]
    keep = (tri[:, 0] != tri[:, 1]) & (tri[:, 1] != tri[:, 2]) & (tri[:, 0] != tri[:, 2])
    return vertices[first].astype(float), tri[keep].astype(np.int64)


def _triangles(shape: Any, error: float) -> tuple[np.ndarray, np.ndarray]:
    """Triángulos que no se apartan de la forma más de `error` mm. `shape.mesh` no vale: toma ese número como parte del largo de cada arista."""
    BRepMesh_IncrementalMesh(shape.wrapped, error, False, 0.25, True)
    points, tris, offset = [], [], 0
    for face in shape.faces():
        loc = TopLoc_Location()
        poly = BRep_Tool.Triangulation_s(face.wrapped, loc)
        if poly is None:
            continue
        corners = np.array(poly.InternalTriangles()).reshape(-1, 3) + (offset - 1)
        points.append(placed_nodes(poly, loc.Transformation()))
        tris.append(corners[:, [0, 2, 1]] if face.wrapped.Orientation() == TopAbs_Orientation.TopAbs_REVERSED else corners)
        offset += poly.NbNodes()
    return np.concatenate(points) if points else np.zeros((0, 3)), np.concatenate(tris).astype(int) if tris else np.zeros((0, 3), int)


def _new_mesh(shape: Any, error: float | None = None) -> Mesh:
    corners = corners_of(shape)
    diagonal = float(np.linalg.norm(corners[-1] - corners[0]))
    error = error or max(0.01, min(0.08, diagonal * 0.0008))
    if hasattr(shape, "manifold"):  # Una pieza esculpida ya es su malla
        points, tris = shape.arrays
        return Mesh(points, tris, tree(points, tris), shape.manifold, corners, 0.01, plain=False)
    try:
        points, tris = _triangles(Shape.cast(BRepBuilderAPI_Copy(shape.wrapped).Shape()), error)
    except Exception:
        points, tris = _triangles(shape, error)
    points, tris = _weld(points, tris)
    return Mesh(points, tris, tree(points, tris), solid_of(points, tris), corners, error)


def _aabbs(meshes: list[Mesh], worlds: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    rotations, spots = worlds[:, :3, :3], worlds[:, :3, 3]
    corners = np.stack([m.corners for m in meshes], axis=0)
    world_corners = np.einsum("nij,nkj->nki", rotations, corners) + spots[:, None, :]
    return world_corners.min(axis=1), world_corners.max(axis=1)


def _box_gaps(los: np.ndarray, his: np.ndarray, first: np.ndarray, second: np.ndarray) -> np.ndarray:
    a_lo, a_hi, b_lo, b_hi = los[first], his[first], los[second], his[second]
    gaps = np.maximum(0.0, np.maximum(a_lo - b_hi, b_lo - a_hi))
    return np.linalg.norm(gaps, axis=1)


def _apart(meshes: list[Mesh], worlds: np.ndarray, first: np.ndarray, second: np.ndarray) -> np.ndarray:
    """De unas parejas cuyas cajas del mundo se cruzan, cuáles están separadas si se mira la caja de cada una en sus propios ejes."""
    corners = np.stack([m.corners for m in meshes])
    low, high = corners.min(axis=1), corners.max(axis=1)
    out = np.zeros(len(first), bool)
    for one, two in ((first, second), (second, first)):
        turn = worlds[one, :3, :3]
        # Las esquinas de la segunda, vistas desde los ejes de la primera
        seen = np.einsum("nij,nkj->nki", worlds[two, :3, :3], corners[two]) + worlds[two, None, :3, 3] - worlds[one, None, :3, 3]
        seen = np.einsum("nji,nkj->nki", turn, seen)
        out |= ((seen.min(axis=1) > high[one] + 1e-6) | (seen.max(axis=1) < low[one] - 1e-6)).any(axis=1)
    return out


def _relative(worlds: np.ndarray, first: np.ndarray, second: np.ndarray) -> list[bytes]:
    """De cada pareja, cómo está una pieza respecto a la otra."""
    turn = worlds[first, :3, :3].transpose(0, 2, 1)
    rest = np.concatenate([worlds[second, :3, :3], (worlds[second, :3, 3] - worlds[first, :3, 3])[:, :, None]], axis=2)
    return [m.tobytes() for m in np.round(turn @ rest, 7) + 0.0]


def _to_look(meshes: list[Mesh], worlds: np.ndarray, first: np.ndarray, second: np.ndarray) -> tuple[np.ndarray, list[bytes]]:
    """Las parejas que en esta posición podrían tocarse, y cómo están una respecto a otra."""
    need = np.flatnonzero(_box_gaps(*_aabbs(meshes, worlds), first, second) < 1e-9)
    if len(need):
        need = need[~_apart(meshes, worlds, first[need], second[need])]
    return need, _relative(worlds, first[need], second[need])


def placed_objects(meshes: list[Mesh], worlds: np.ndarray) -> list[fcl.CollisionObject]:
    return [fcl.CollisionObject(mesh.bvh, fcl.Transform(world[:3, :3], world[:3, 3])) for mesh, world in zip(meshes, worlds, strict=True)]


def _mesh_overlap(mesh_a: Mesh, mesh_b: Mesh, world_a: np.ndarray, world_b: np.ndarray, objects: tuple[Any, Any]) -> tuple[bool, float, float, np.ndarray | None]:
    """(se tocan, volumen, grosor medio, centro) sobre las mallas."""
    oa, ob = objects
    hit = fcl.collide(oa, ob, fcl.CollisionRequest(), fcl.CollisionResult())
    if not hit:
        return False, 0.0, 0.0, None
    if mesh_a.manifold is None or mesh_b.manifold is None:
        result = fcl.DistanceResult()
        fcl.distance(oa, ob, fcl.DistanceRequest(enable_nearest_points=True), result)
        point = np.mean([np.array(p, float) for p in result.nearest_points], axis=0) if result.nearest_points else None
        return True, 0.0, 0.0, point
    ta = mesh_a.manifold.transform(np.hstack([world_a[:3, :3], world_a[:3, 3].reshape(3, 1)]))
    tb = mesh_b.manifold.transform(np.hstack([world_b[:3, :3], world_b[:3, 3].reshape(3, 1)]))
    try:
        common = ta ^ tb
        volume = float(common.volume())
        area = float(common.surface_area())
    except Exception:
        return True, 0.0, 0.0, None
    if volume <= 1e-9 or area <= 1e-9:
        return True, 0.0, 0.0, None
    box = common.bounding_box()
    center = (np.array(box[:3], float) + np.array(box[3:], float)) / 2
    return True, volume, 2 * volume / area, center


def mesh_gap(objects: Sequence[Any]) -> float:
    return gap_between((objects[0], objects[1]))[0]


def _exact_intersection(shape_a: Any, shape_b: Any, sizes: tuple[float, float] | None = None) -> tuple[float, float, list[float]] | None:
    """(volumen, grosor medio, centro) del solape exacto; None si el núcleo no lo puede calcular."""
    try:
        got = combine("keep", Body(shape_a), Body(shape_b), sizes)
    except Exception:
        return None
    if got is None:
        return None
    if got.shape is None:
        return 0.0, 0.0, []
    if got.mesh:
        bits = meshbody.shared(got)
        if not bits:
            return 0.0, 0.0, []
        deep = max(bits, key=lambda x: x.volume() / x.surface_area())
        ends = np.array(deep.bounding_box(), float)
        return sum(x.volume() for x in bits), 2 * deep.volume() / deep.surface_area(), [float(x) for x in (ends[:3] + ends[3:]) / 2]
    volume = float(got.volume)
    if volume <= 1e-9:
        return 0.0, 0.0, []
    area = float(got.shape.area)
    depth = 2 * volume / area if area > 1e-12 else 0.0
    box = got.shape.bounding_box()
    center = [(box.min.X + box.max.X) / 2, (box.min.Y + box.max.Y) / 2, (box.min.Z + box.max.Z) / 2]
    return volume, depth, [float(x) for x in center]


def _exact_distance(shape_a: Any, shape_b: Any) -> tuple[float, list[float]] | None:
    try:
        found = BRepExtrema_DistShapeShape(shape_a.wrapped, shape_b.wrapped)
        if not found.IsDone() or not found.NbSolution():
            return None
        p, q = found.PointOnShape1(1), found.PointOnShape2(1)
        a, b = np.array((p.X(), p.Y(), p.Z())), np.array((q.X(), q.Y(), q.Z()))
        return float(found.Value()), [float(x) for x in (a + b) / 2]
    except Exception:
        return None


def _exact_distance_point(shape: Any, point: tuple[float, float, float]) -> tuple[float, list[float]] | None:
    try:
        vertex = BRepBuilderAPI_MakeVertex(gp_Pnt(*point)).Vertex()
        found = BRepExtrema_DistShapeShape(shape.wrapped, vertex)
        if not found.IsDone() or not found.NbSolution():
            return None
        p = found.PointOnShape1(1)
        return float(found.Value()), [float(p.X()), float(p.Y()), float(p.Z())]
    except Exception:
        return None


# --- Regla clear ----------------------------------------------------------------------------------


REFINED = 6  # parejas alrededor de las que se busca con detalle


def _note_for(positions: int, truncated: bool, seconds: float, error: float, extra: list[str]) -> str:
    said = [f"Aproximado: se miraron {positions} posiciones (mallas con error hasta {error:.3g} mm) y los choques se confirman con el sólido exacto.",
            "No encontrar un choque no demuestra que no exista en todo el movimiento."]
    if truncated:
        said.insert(0, f"Se cortó por tiempo a los {seconds:.2f} s: el resultado está incompleto.")
    said.extend(extra)
    return " ".join(said)


def clear_run(
    name: str,
    pieces: list[Any],
    joints: list[Any],
    fits: list[Any],
    min_required: float | None,
    time_limit: float,
    label: str = "",
    couplings: Sequence[Any] = (),
) -> ClearOut:
    """Como `_clear_run`, pero si nada de lo que se mueve ha cambiado devuelve lo que ya salió. Un resultado cortado por tiempo no se guarda."""
    key = (ONE_CLASH.get(), min_required, repr(joints), repr(fits), repr(couplings), tuple((p.name, id(p.body.shape), np.round(p.matrix, 9).tobytes()) for p in pieces))
    if (known := CLEARS.get(key)) is not None:
        return replace(known, name=name, label=label, clashes=list(known.clashes))
    out = _clear_run(name, pieces, joints, fits, min_required, time_limit, label, couplings)
    if not out.truncated:
        CLEARS.put(key, out, [p.body.shape for p in pieces])
    return replace(out, clashes=list(out.clashes))


def _clear_run(
    name: str,
    pieces: list[Any],
    joints: list[Any],
    fits: list[Any],
    min_required: float | None,
    time_limit: float,
    label: str = "",
    couplings: Sequence[Any] = (),
) -> ClearOut:
    started = time.monotonic()
    budget = _Budget(time_limit, started)
    brief = ONE_CLASH.get()
    motion = Motion(pieces, joints, couplings)
    notes = list(motion.notes)
    meshes_by_shape: dict[int, Mesh] = {}
    meshes = []
    for piece in pieces:
        key = id(piece.body.shape)
        if key not in meshes_by_shape:
            meshes_by_shape[key] = mesh_of(piece.body.shape)
        meshes.append(meshes_by_shape[key])
    distinct = {id(m): m for m in meshes}
    slot = [list(distinct).index(id(m)) for m in meshes]
    max_error = max((m.error for m in meshes), default=0.0)
    moving_pairs = [
        (i, j)
        for i in range(len(pieces))
        for j in range(i + 1, len(pieces))
        if motion.rigid[pieces[i].name] != motion.rigid[pieces[j].name]
    ]
    all_pairs = list(itertools.combinations(range(len(pieces)), 2))
    pair_first = np.array([a for a, _ in moving_pairs], int)
    pair_second = np.array([b for _, b in moving_pairs], int)
    touch_pairs = {frozenset((j.parent, j.child)) for j in joints} | {frozenset((f.shaft_piece, f.hole_piece)) for f in fits}
    # Dos dientes que engranan están siempre a punto de tocarse: se miran, pero no son la holgura del conjunto
    geared = {frozenset((motion.joint_by_name[c.first].child, motion.joint_by_name[c.second].child)) for c in couplings if c.kind in ("gear", "rack", "screw")}
    positions: set[tuple[float, ...]] = set()

    def mark(x: np.ndarray) -> None:
        positions.add(tuple(round(float(v), 7) for v in x))

    def pair_key(a: int, b: int) -> tuple[int, int]:
        return (a, b) if a < b else (b, a)

    info: dict[tuple[int, int], dict[str, Any]] = {}

    def ensure(i: int, j: int) -> dict[str, Any]:
        key = pair_key(i, j)
        if key not in info:
            info[key] = {
                "min_score": math.inf,
                "best_config": None,
                "best_point": None,
                "deepest_score": -math.inf,
                "deepest_config": None,
                "deepest_volume": 0.0,
                "deepest_depth": 0.0,
                "deepest_point": None,
                "nonclash_gap": math.inf,
                "nonclash_config": None,
                "baseline_depth": 0.0,
                "baseline_gap": math.inf,
                "permanent": False,
                "collide": False,
            }
        return info[key]

    # --- Posición de montaje: referencia de lo que ya se toca y de la holgura inicial ---------------
    mount_x = np.zeros(len(motion.degrees), float)
    mark(mount_x)
    worlds0 = motion.world(motion.deltas(mount_x))
    los0, his0 = _aabbs(meshes, worlds0)
    objs0 = placed_objects(meshes, worlds0)
    global_best_gap = math.inf

    def reach_of_interest() -> float:
        """Solo se afinan las REFINED parejas más cercanas a chocar: una holgura mayor que la última de ellas no cambia nada."""
        scores = [state["min_score"] for state in info.values() if not state["permanent"]]
        return math.inf if len(scores) < REFINED else float(np.partition(np.array(scores), REFINED - 1)[REFINED - 1])

    ordered = np.array(all_pairs, int).reshape(-1, 2)
    boxes0 = _box_gaps(los0, his0, ordered[:, 0], ordered[:, 1])
    limit = math.inf
    for n, p in enumerate(np.argsort(boxes0, kind="stable")):
        i, j = int(ordered[p, 0]), int(ordered[p, 1])
        key = pair_key(i, j)
        if n % 50 == 0:
            limit = reach_of_interest()
        if boxes0[p] > max(limit, global_best_gap, 2 * max_error, 0.01):
            # Más lejos que todo lo que se va a mirar: basta con saber que está al menos a esa distancia.
            state = ensure(i, j)
            state["baseline_gap"] = state["min_score"] = state["nonclash_gap"] = float(boxes0[p])
            state["best_config"], state["nonclash_config"] = mount_x.copy(), mount_x.copy()
            state["best_point"] = (los0[i] + his0[i] + los0[j] + his0[j]) / 4
            continue
        state = ensure(i, j)
        a, b = pieces[i].name, pieces[j].name
        collide, volume, depth, point = _mesh_overlap(meshes[i], meshes[j], worlds0[i], worlds0[j], (objs0[i], objs0[j]))
        if collide:
            gap = 0.0
            state["baseline_depth"] = depth
        else:
            gap, point = gap_between((objs0[i], objs0[j]))
            if point is None:
                point = (los0[i] + his0[i] + los0[j] + his0[j]) / 4
        state["baseline_gap"] = gap
        state["permanent"] = frozenset((a, b)) in geared or frozenset((a, b)) in touch_pairs and gap <= max(0.01, meshes[i].error + meshes[j].error)
        score = gap if not collide else -max(depth - state["baseline_depth"], 0.0)
        state["min_score"] = score
        state["best_config"] = mount_x.copy()
        state["best_point"] = point
        if not collide:
            state["nonclash_gap"] = gap
            state["nonclash_config"] = mount_x.copy()
        if not state["permanent"] and gap < global_best_gap:
            global_best_gap = gap

    # --- Muestreo -----------------------------------------------------------------------------------
    def exact_shapes(i: int, j: int, x: np.ndarray) -> tuple[Any, Any]:
        wi = motion.world_of(pieces[i].name, x)
        wj = motion.world_of(pieces[j].name, x)
        return _placed(pieces[i].body.shape, wi), _placed(pieces[j].body.shape, wj)

    sizes: dict[int, float] = {}  # Mover una pieza no cambia su volumen

    def exact_at(i: int, j: int, x: np.ndarray) -> tuple[float, float, list[float]] | None:
        for k in (i, j):
            if k not in sizes:
                sizes[k] = pieces[k].body.volume
        if meshes[i].manifold is not None and meshes[j].manifold is not None and meshes[i].plain and meshes[j].plain:
            spot = np.array([motion.world_of(pieces[i].name, x), motion.world_of(pieces[j].name, x)])
            objs = placed_objects([meshes[i], meshes[j]], spot)
            if fcl.collide(*objs, fcl.CollisionRequest(), fcl.CollisionResult()) and only_touching(meshes[i], meshes[j], *objs) and nothing_shared(*exact_shapes(i, j, x)):
                return 0.0, 0.0, []  # Lo dicen las mallas y el sólido exacto: no hace falta la cuenta larga
        return _exact_intersection(*exact_shapes(i, j, x), (sizes[i], sizes[j]))

    def surely_crossing(i: int, j: int, x: np.ndarray) -> bool:
        """Si chocan con seguridad: lo dicen a la vez las mallas y un cálculo exacto suelto, sin medir cuánto."""
        shapes = exact_shapes(i, j, x)
        if meshes[i].manifold is None or meshes[j].manifold is None or hasattr(shapes[0], "manifold") or hasattr(shapes[1], "manifold"):
            return False
        spot = np.array([motion.world_of(pieces[i].name, x), motion.world_of(pieces[j].name, x)])
        found = pair(meshes[i], meshes[j], *spot, *placed_objects([meshes[i], meshes[j]], spot), True)
        if found is None or found[1] <= EXACT_VOLUME:
            return False
        common = _boolean("keep", shapes[0], [shapes[1]], 0.0)
        return common is not None and bool(common.solids()) and volume_of(common) > EXACT_VOLUME

    seen_rel: dict[tuple[int, int], dict[bytes, bool]] = {}  # sitios de cada pareja ya vistos y si se miraron sin distancia
    sure = False
    samples = motion.base_samples()
    spots: dict[int, np.ndarray] = {}
    look: dict[int, tuple[np.ndarray, list[bytes]]] = {}
    asked: dict[tuple[int, int], int] = {}
    crew = None
    if len(moving_pairs) and all(m.plain for m in meshes) and max(reach_of_interest(), global_best_gap) <= 1e-9:
        # Ya hay piezas tocándose: de aquí en adelante solo importa cuáles chocan, así que se sabe de antemano qué parejas se van a mirar.
        tasks, viewed = [], set()
        for config_id, x in enumerate(samples):
            if budget.expired():
                break
            worlds = spots[config_id] = motion.world(motion.deltas(x))
            if config_id == 0:
                continue  # La de montaje ya se miró
            look[config_id] = need, heres = _to_look(meshes, worlds, pair_first, pair_second)
            for p, here in zip(need.tolist(), heres, strict=True):
                if (p, here) not in viewed:
                    viewed.add((p, here))
                    asked[config_id, p] = len(tasks)
                    i, j = moving_pairs[p]
                    tasks.append((slot[i], slot[j], worlds[i], worlds[j]))
        crew = Crew(list(distinct.values()), tasks) if len(tasks) >= WORTH else None
    for config_id, x in enumerate(samples):
        if budget.expired() or sure:
            break
        key_x = tuple(round(float(v), 7) for v in x)
        if key_x in positions:
            continue
        mark(x)
        worlds = spots[config_id] if config_id in spots else motion.world(motion.deltas(x))
        objs = None
        if len(moving_pairs):
            limit = max(reach_of_interest(), global_best_gap)
            if config_id in look:
                need, heres = look[config_id]
            elif limit <= 1e-9:  # Solo importa si chocan: fuera las que se ven separadas en sus propios ejes
                need, heres = _to_look(meshes, worlds, pair_first, pair_second)
            else:
                gaps = _box_gaps(*_aabbs(meshes, worlds), pair_first, pair_second)
                need = np.flatnonzero((gaps == 0.0) | (gaps < global_best_gap + 1e-9))
                heres = _relative(worlds, pair_first[need], pair_second[need])
            for p, here in zip(need.tolist(), heres, strict=True):
                if budget.expired():
                    break
                i, j = int(pair_first[p]), int(pair_second[p])
                state = info[pair_key(i, j)]
                far = limit <= 1e-9
                # Cómo está una respecto a la otra: al mover una sola unión, casi todas las parejas siguen igual que antes.
                before = seen_rel.setdefault((i, j), {})
                if here in before and (far or not before[here]):
                    continue  # Ya se miró así: no puede dar nada nuevo
                known, found = crew.get(asked[config_id, p]) if crew is not None and (config_id, p) in asked else (False, None)
                if not known:
                    if objs is None:
                        objs = placed_objects(meshes, worlds)
                    found = pair(meshes[i], meshes[j], worlds[i], worlds[j], objs[i], objs[j], far)
                before[here] = far
                if found is None:
                    continue
                collide, gap_or_volume, depth, point = found
                if collide:
                    excess = max(depth - state["baseline_depth"], 0.0)
                    score = -excess
                    gap = 0.0
                    if score < state["min_score"] - 1e-9:
                        state["min_score"] = score
                        state["best_config"] = x.copy()
                        state["best_point"] = point
                    if excess > state["deepest_score"]:
                        state["deepest_score"] = excess
                        state["deepest_config"] = x.copy()
                        state["deepest_depth"] = depth
                        state["deepest_volume"] = gap_or_volume
                        state["deepest_point"] = point
                        if brief and excess > meshes[i].error + meshes[j].error + 0.01:
                            real = exact_at(i, j, x)
                            sure = real is not None and real[0] > EXACT_VOLUME
                            if sure:
                                break
                    state["collide"] = True
                else:
                    gap = gap_or_volume
                    score = gap
                    if gap < state["nonclash_gap"]:
                        state["nonclash_gap"] = gap
                        state["nonclash_config"] = x.copy()
                    if score < state["min_score"] - 1e-9:
                        state["min_score"] = score
                        state["best_config"] = x.copy()
                        state["best_point"] = point
                if not state["permanent"] and gap < global_best_gap:
                    global_best_gap = gap
        if budget.expired():
            break

    if crew is not None:
        crew.close()

    # --- Afinar alrededor de lo más cercano a chocar ------------------------------------------------
    def evaluate_pair_pair(i: int, j: int, x: np.ndarray) -> tuple[float, float, float, np.ndarray | None, bool]:
        mark(x)
        di, dj = motion.delta_of(pieces[i].name, x), motion.delta_of(pieces[j].name, x)
        wi, wj = di @ motion.mount[pieces[i].name], dj @ motion.mount[pieces[j].name]
        meshes_ij = [meshes[i], meshes[j]]
        worlds_ij = np.array([wi, wj], float)
        objs = placed_objects(meshes_ij, worlds_ij)
        state = info[pair_key(i, j)]
        collide, volume, depth, point = pair(meshes[i], meshes[j], wi, wj, objs[0], objs[1], False)
        if collide:
            excess = max(depth - state["baseline_depth"], 0.0)
            score = -excess
            gap = 0.0
        else:
            gap, point = gap_between((objs[0], objs[1]))
            score = gap
        return score, gap, volume if collide else 0.0, point, collide

    def update_state(i: int, j: int, x: np.ndarray, score: float, gap: float, collision: bool, point: np.ndarray | None, volume: float, depth: float = 0.0) -> None:
        state = info[pair_key(i, j)]
        if score < state["min_score"] - 1e-9:
            state["min_score"] = score
            state["best_config"] = x.copy()
            state["best_point"] = point
        if collision:
            state["collide"] = True
            excess = max(-score, 0.0)
            if excess > state["deepest_score"]:
                state["deepest_score"] = excess
                state["deepest_config"] = x.copy()
                state["deepest_depth"] = depth
                state["deepest_volume"] = volume
                state["deepest_point"] = point
        else:
            if gap < state["nonclash_gap"]:
                state["nonclash_gap"] = gap
                state["nonclash_config"] = x.copy()

    def pattern_search(i: int, j: int, start: np.ndarray, rounds: int = 7) -> None:
        if len(motion.degrees) == 0:
            return
        state = info[pair_key(i, j)]
        best_x = start.copy()
        best_score = state["min_score"] if np.allclose(best_x, state["best_config"], atol=1e-9) else evaluate_pair_pair(i, j, best_x)[0]
        span = motion.high - motion.low
        steps = np.maximum(0.1 * span, 1e-6)
        minimum = np.maximum(0.002 * span, 1e-7)
        for _ in range(rounds):
            if budget.expired():
                break
            improved = False
            for k in range(len(motion.degrees)):
                if steps[k] <= minimum[k]:
                    continue
                for sign in (1.0, -1.0):
                    if budget.expired():
                        break
                    x = best_x.copy()
                    x[k] = _clamp(x[k] + sign * steps[k], float(motion.low[k]), float(motion.high[k]))
                    if abs(x[k] - best_x[k]) < 1e-12:
                        continue
                    score, gap, volume, point, collision = evaluate_pair_pair(i, j, x)
                    depth = 0.0
                    if collision:
                        depth = info[pair_key(i, j)]["baseline_depth"] + max(-score, 0.0)
                    update_state(i, j, x, score, gap, collision, point, volume, depth)
                    if score < best_score - 1e-7:
                        best_score, best_x = score, x
                        improved = True
                        if score < -(meshes[i].error + meshes[j].error + 0.01):
                            return
            if not improved:
                steps *= 0.5
                if np.all(steps <= minimum):
                    break

    ranked = sorted(
        ((state["min_score"], key) for key, state in info.items() if state["best_config"] is not None and (state["min_score"] < 0 or not state["permanent"])),
        key=lambda item: item[0],
    )
    for score, (i, j) in ranked[:REFINED]:
        if budget.expired() or sure:
            break
        if brief and score < -(meshes[i].error + meshes[j].error + 0.01):
            continue  # Ya choca de sobra: buscar dónde más no cambia la respuesta
        state = info[(i, j)]
        if state["best_config"] is None or len(motion.degrees) == 0:
            continue
        pattern_search(i, j, state["best_config"])
    if budget.expired():
        notes.append("Se agotó el tiempo afinando alrededor de lo más cercano a chocar.")

    # --- Confirmar con el sólido exacto y acotar el primer contacto ---------------------------------
    def lerp(a: np.ndarray, b: np.ndarray, t: float) -> np.ndarray:
        return a + (b - a) * t

    clashes: list[ClashOut] = []
    confirmed_keys: set[tuple[int, int]] = set()

    def confirm(i: int, j: int, x_bad: np.ndarray, volume_bad: float, depth_bad: float, center_bad: list[float]) -> None:
        state = info[pair_key(i, j)]
        good_candidates = []
        if state["nonclash_config"] is not None:
            good_candidates.append((state["nonclash_gap"], state["nonclash_config"]))
        good_candidates.append((0.0, mount_x))
        x_good = mount_x if brief else None
        for _, candidate in [] if brief else sorted(good_candidates, key=lambda item: item[0]):
            if np.allclose(candidate, x_bad, atol=1e-12):
                continue
            result = exact_at(i, j, candidate)
            if result is not None and result[0] <= EXACT_VOLUME:
                x_good = candidate
                break
        if x_good is None:
            x_good = mount_x
        t_good, t_bad = 0.0, 1.0
        bad_result: tuple[float, float, list[float]] | None = (volume_bad, depth_bad, center_bad)
        for _ in range(0 if brief else 12):
            if budget.expired():
                break
            t_mid = (t_good + t_bad) / 2
            x_mid = lerp(x_good, x_bad, t_mid)
            if surely_crossing(i, j, x_mid):
                t_bad, bad_result = t_mid, None
                continue
            result = exact_at(i, j, x_mid)
            if result is None:
                notes.append(f"No se pudo confirmar el sólido exacto entre «{pieces[i].name}» y «{pieces[j].name}» al acotar el choque.")
                break
            if result[0] > EXACT_VOLUME:
                t_bad, bad_result = t_mid, result
            else:
                t_good = t_mid
        x_onset = lerp(x_good, x_bad, t_bad)
        if bad_result is None:  # Se sabía que chocaba, pero no cuánto
            bad_result = exact_at(i, j, x_onset)
        onset_depth = bad_result[1] if bad_result is not None else depth_bad
        deepest_values = motion.values(x_bad)
        clash = ClashOut(
            pieces[i].name,
            pieces[j].name,
            motion.values(x_onset),
            onset_depth,
            depth_bad,
            volume_bad,
            [float(v) for v in (center_bad if center_bad else (state["deepest_point"] or [0.0, 0.0, 0.0]))],
            {"values": deepest_values, "depth_mm": depth_bad, "volume_mm3": volume_bad},
        )
        clashes.append(clash)
        confirmed_keys.add(pair_key(i, j))

    mesh_margin_extra = 0.01
    required = sorted(
        ((state["min_score"], key) for key, state in info.items() if state["min_score"] < -(meshes[key[0]].error + meshes[key[1]].error + mesh_margin_extra)),
        key=lambda item: item[0],
    )
    for _score, (i, j) in required:
        if budget.expired() or brief and clashes:
            break
        state = info[(i, j)]
        x_bad = state["deepest_config"] if state["deepest_config"] is not None else state["best_config"]
        if x_bad is None:
            continue
        result = exact_at(i, j, x_bad)
        if result is None:
            notes.append(f"No se pudo confirmar con el sólido exacto el choque entre «{pieces[i].name}» y «{pieces[j].name}» que vio la malla.")
            continue
        volume, depth, center = result
        if volume <= EXACT_VOLUME:
            continue
        confirm(i, j, x_bad, volume, depth, center)

    # Candidatos rozando: la malla puede ver menos de lo que hay por su error. Se confirman unos pocos.
    near = sorted(
        (
            (state["min_score"], key)
            for key, state in info.items()
            if key not in confirmed_keys and not state["permanent"] and state["min_score"] < meshes[key[0]].error + meshes[key[1]].error + mesh_margin_extra
        ),
        key=lambda item: item[0],
    )
    for _, (i, j) in near[:6]:
        if budget.expired() or brief and clashes:
            break
        state = info[(i, j)]
        x_bad = state["deepest_config"] if state["deepest_config"] is not None else state["best_config"]
        if x_bad is None:
            continue
        result = exact_at(i, j, x_bad)
        if result is None:
            continue
        volume, depth, center = result
        if volume > EXACT_VOLUME:
            confirm(i, j, x_bad, volume, depth, center)

    # --- Holgura mínima -----------------------------------------------------------------------------
    clearance: float | None = None
    clearance_pair: list[str] | None = None
    clearance_point: list[float] | None = None
    clearance_values: dict[str, Any] | None = None
    if clashes:
        first = min(clashes, key=lambda c: -c.depth_mm)
        clearance, clearance_pair, clearance_point, clearance_values = 0.0, [first.a, first.b], first.point, first.values
    else:
        candidates = [
            (state["min_score"], key, state)
            for key, state in info.items()
            if not state["permanent"] and state["best_config"] is not None and state["min_score"] > -1e-9
        ]
        if candidates:
            score, (i, j), state = min(candidates, key=lambda item: item[0])
            x = state["best_config"]
            wi, wj = motion.world_of(pieces[i].name, x), motion.world_of(pieces[j].name, x)
            exact_gap = _exact_distance(_placed(pieces[i].body.shape, wi), _placed(pieces[j].body.shape, wj))
            if exact_gap is not None:
                clearance, point = exact_gap
                clearance_point = point
            else:
                clearance = max(0.0, float(score))
                clearance_point = None if state["best_point"] is None else [float(v) for v in state["best_point"]]
            clearance_pair = [pieces[i].name, pieces[j].name]
            clearance_values = motion.values(x)
            if clearance < 0:
                clearance = 0.0
        else:
            for key, state in info.items():
                if state["best_config"] is None or state["permanent"]:
                    continue
                score = state["min_score"]
                if score > 0:
                    continue
                i, j = key
                x = state["best_config"]
                wi, wj = motion.world_of(pieces[i].name, x), motion.world_of(pieces[j].name, x)
                exact_gap = _exact_distance(_placed(pieces[i].body.shape, wi), _placed(pieces[j].body.shape, wj))
                if exact_gap is not None:
                    clearance, point = exact_gap
                    clearance = max(0.0, clearance)
                    clearance_pair = [pieces[i].name, pieces[j].name]
                    clearance_point = point
                    clearance_values = motion.values(x)
                    break
                elif clearance is None or score < clearance:
                    clearance = 0.0 if score <= 0 else float(score)
                    clearance_pair = [pieces[i].name, pieces[j].name]
                    clearance_point = None if state["best_point"] is None else [float(v) for v in state["best_point"]]
                    clearance_values = motion.values(x)

    truncated = budget.truncated
    seconds = time.monotonic() - started
    ok = not clashes and not truncated and (min_required is None or (clearance is not None and clearance >= min_required - 1e-6))
    note = _note_for(len(positions), truncated, seconds, max_error, notes)
    return ClearOut(name, ok, len(positions), clashes, clearance, clearance_pair, clearance_point, clearance_values, min_required, truncated, seconds, note, label, max_error)


# --- Regla reach ----------------------------------------------------------------------------------


def _face_mesh(face: Any, shape: Any) -> tuple[np.ndarray, np.ndarray, float]:
    if hasattr(shape, "manifold"):
        return (*shape.zone(face), 0.01)
    box = face.bounding_box()
    diagonal = float(np.linalg.norm([box.max.X - box.min.X, box.max.Y - box.min.Y, box.max.Z - box.min.Z]))
    error = max(0.01, min(0.08, diagonal * 0.0008))
    try:
        fresh = Shape.cast(BRepBuilderAPI_Copy(face.wrapped).Shape())
        vertices, triangles = fresh.tessellate(error, 0.25)
    except Exception:
        vertices, triangles = face.tessellate(error, 0.25)
    points = np.array([[v.X, v.Y, v.Z] for v in vertices], float)
    tris = np.array(triangles, int)
    return points, tris, error


def _face_cloud_points(points: np.ndarray, tris: np.ndarray, count: int) -> np.ndarray:
    """Puntos repartidos por la cara, de forma repetible."""
    if len(points) == 0:
        return np.zeros((0, 3))
    if len(tris) == 0:
        return points[:count]
    tri = points[tris]
    areas = 0.5 * np.linalg.norm(np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]), axis=1)
    total = float(areas.sum())
    if total <= 1e-12:
        return points[:count]
    cumulative = np.cumsum(areas) / total
    out = []
    for k in range(max(1, count)):
        u, v = _halton(k + 1, 2), _halton(k + 1, 3)
        if u + v > 1:
            u, v = 1 - u, 1 - v
        pick = min(int(np.searchsorted(cumulative, _halton(k + 1, 5))), len(tri) - 1)
        a, b, c = tri[pick]
        out.append(a + u * (b - a) + v * (c - a))
    return np.array(out, float)


def reach_run(
    name: str,
    piece: Any,
    face: Any,
    step: str,
    face_text: str,
    motion: Motion,
    mode: str,
    samples: int,
    target: tuple[float, float, float] | None,
    tolerance: float,
    time_limit: float,
    label: str = "",
) -> ReachOut:
    started = time.monotonic()
    budget = _Budget(time_limit, started)
    fpoints, ftris, error = _face_mesh(face, piece.body.shape)
    notes: list[str] = list(motion.notes)
    configs = motion.base_samples()
    positions: set[tuple[float, ...]] = set()

    def mark(x: np.ndarray) -> None:
        positions.add(tuple(round(float(v), 7) for v in x))

    def face_world(x: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        world = motion.world_of(piece.name, x)
        return world[:3, :3], world[:3, 3]

    def transformed_points(x: np.ndarray) -> np.ndarray:
        rotation, spot = face_world(x)
        return fpoints @ rotation.T + spot

    box_lo = np.full(3, math.inf)
    box_hi = np.full(3, -math.inf)
    box_configs = [None, None, None, None, None, None]
    cloud_collect: list[np.ndarray] = []
    per_config_cloud = max(1, samples // max(1, len(configs)))
    cloud_base = _face_cloud_points(fpoints, ftris, per_config_cloud) if mode == "cloud" else None

    def update_box(x: np.ndarray) -> None:
        nonlocal box_lo, box_hi, box_configs
        pts = transformed_points(x)
        if len(pts) == 0:
            return
        lo, hi = pts.min(axis=0), pts.max(axis=0)
        for k in range(3):
            if lo[k] < box_lo[k]:
                box_lo[k] = float(lo[k])
                box_configs[k * 2] = x.copy()
            if hi[k] > box_hi[k]:
                box_hi[k] = float(hi[k])
                box_configs[k * 2 + 1] = x.copy()

    # Distancia a un punto: esfera fcl contra la malla de la cara (en ejes locales de la pieza)
    face_bvh = tree(fpoints, ftris) if len(ftris) else None
    face_object = fcl.CollisionObject(face_bvh) if face_bvh is not None else None

    def point_gap(x: np.ndarray, target_point: np.ndarray) -> tuple[float, np.ndarray | None]:
        if face_object is None:
            return math.inf, None
        rotation, spot = face_world(x)
        local = rotation.T @ (target_point - spot)
        sphere = fcl.CollisionObject(fcl.Sphere(1e-6), fcl.Transform(local))
        result = fcl.DistanceResult()
        gap = max(float(fcl.distance(sphere, face_object, fcl.DistanceRequest(enable_nearest_points=True), result)), 0.0)
        point = None
        if result.nearest_points:
            candidates = [np.array(p, float) for p in result.nearest_points]
            best = min(candidates, key=lambda p: abs(float(np.linalg.norm(p - local)) - gap))
            point = rotation @ best + spot
        return gap, point

    best_target = (math.inf, None, None)
    target_point = np.array(target, float) if target is not None else None
    if len(motion.degrees) == 0:
        configs = [np.zeros(0)]
    for _config_id, x in enumerate(configs):
        if budget.expired():
            break
        key_x = tuple(round(float(v), 7) for v in x)
        if key_x in positions:
            continue
        mark(x)
        update_box(x)
        if mode == "cloud" and cloud_base is not None:
            rotation, spot = face_world(x)
            cloud_collect.append(cloud_base @ rotation.T + spot)
        if target_point is not None:
            gap, point = point_gap(x, target_point)
            if gap < best_target[0] - 1e-9:
                best_target = (gap, x.copy(), point)

    # Afinar la caja: cada extremo se busca alrededor de la posición que lo dio
    if len(motion.degrees) and box_lo[0] < math.inf:
        span = motion.high - motion.low
        steps0 = np.maximum(0.1 * span, 1e-6)
        minimum = np.maximum(0.002 * span, 1e-7)
        for axis_index in range(6):
            if budget.expired():
                break
            sign = -1.0 if axis_index % 2 == 0 else 1.0
            start = box_configs[axis_index]
            if start is None:
                continue
            best_x, best_v = start.copy(), (box_lo if sign < 0 else box_hi)[axis_index // 2]
            steps = steps0.copy()
            for _ in range(6):
                if budget.expired():
                    break
                improved = False
                for k in range(len(motion.degrees)):
                    if steps[k] <= minimum[k]:
                        continue
                    for direction in (1.0, -1.0):
                        x = best_x.copy()
                        x[k] = _clamp(x[k] + direction * steps[k], float(motion.low[k]), float(motion.high[k]))
                        if abs(x[k] - best_x[k]) < 1e-12:
                            continue
                        mark(x)
                        pts = transformed_points(x)
                        value = float(pts[:, axis_index // 2].min() if sign < 0 else pts[:, axis_index // 2].max())
                        if (value - best_v) * sign > 1e-7:
                            best_v, best_x = value, x
                            if sign < 0:
                                box_lo[axis_index // 2] = value
                            else:
                                box_hi[axis_index // 2] = value
                            improved = True
                if not improved:
                    steps *= 0.5
                    if np.all(steps <= minimum):
                        break

    # Afinar la distancia al punto dado
    if target_point is not None and len(motion.degrees):
        span = motion.high - motion.low
        steps = np.maximum(0.1 * span, 1e-6)
        minimum = np.maximum(0.002 * span, 1e-7)
        best_gap, best_x, best_point = best_target
        if best_x is not None:
            for _ in range(7):
                if budget.expired():
                    break
                improved = False
                for k in range(len(motion.degrees)):
                    if steps[k] <= minimum[k]:
                        continue
                    for direction in (1.0, -1.0):
                        x = best_x.copy()
                        x[k] = _clamp(x[k] + direction * steps[k], float(motion.low[k]), float(motion.high[k]))
                        if abs(x[k] - best_x[k]) < 1e-12:
                            continue
                        mark(x)
                        gap, point = point_gap(x, target_point)
                        if gap < best_gap - 1e-7:
                            best_gap, best_x, best_point = gap, x, point
                            improved = True
                            if gap <= tolerance * 0.25:
                                break
                if not improved:
                    steps *= 0.5
                    if np.all(steps <= minimum):
                        break
            best_target = (best_gap, best_x, best_point)

    positions_count = len(positions)
    point_cloud = None
    if mode == "cloud":
        if cloud_collect:
            collected = np.vstack(cloud_collect)
            if len(collected) > samples:
                idx = np.linspace(0, len(collected) - 1, samples).astype(int)
                collected = collected[idx]
            point_cloud = [[float(v) for v in row] for row in collected[:MAX_CLOUD]]
            if len(collected) > MAX_CLOUD:
                notes.append(f"La nube se recortó a {MAX_CLOUD} puntos.")
        else:
            point_cloud = []

    reaches = None
    distance = None
    closest_point = None
    closest_values = None
    if target_point is not None:
        if best_target[1] is not None:
            best_gap, best_x, best_point = best_target
            rotation, spot = face_world(best_x)
            moved_face = _placed(face, np.block([[rotation, spot.reshape(3, 1)], [np.zeros((1, 3)), np.ones((1, 1))]]))
            exact = _exact_distance_point(moved_face, tuple(float(v) for v in target_point))
            if exact is not None:
                distance, closest_point = exact
            else:
                distance = float(best_gap)
                closest_point = None if best_point is None else [float(v) for v in best_point]
            closest_values = motion.values(best_x)
        else:
            distance = None
        reaches = distance is not None and distance <= tolerance + 1e-9
    truncated = budget.truncated
    seconds = time.monotonic() - started
    ok = (not truncated) and (True if target is None else bool(reaches))
    note = _note_for(positions_count, truncated, seconds, error, notes)
    if target is None:
        note += " El alcance se mide sobre la malla de la cara; la caja y la nube son aproximadas."
    else:
        note += " Que no llegue en las posiciones miradas no demuestra que no llegue en todo el movimiento."
    box_min = None if box_lo[0] == math.inf else [float(v) for v in box_lo]
    box_max = None if box_hi[0] == -math.inf else [float(v) for v in box_hi]
    return ReachOut(
        name,
        ok,
        mode,
        piece.name,
        step,
        face_text,
        box_min,
        box_max,
        point_cloud,
        None if target is None else [float(v) for v in target],
        reaches,
        distance,
        closest_point,
        closest_values,
        float(tolerance),
        positions_count,
        truncated,
        seconds,
        note,
        label,
        error,
    )


__all__ = ["ClashOut", "ClearOut", "DEFAULT_TIME", "Degree", "Motion", "ReachOut", "clear_run", "reach_run"]
