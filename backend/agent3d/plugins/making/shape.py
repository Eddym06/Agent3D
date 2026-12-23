"""Lee la forma de una pieza como la leería un taller: desde qué lados se alcanza, qué agujeros tiene, si es de torno o de plancha."""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from functools import lru_cache

import numpy as np

from ...core.geometry import GeometryStore, MeshData
from ...core.models import Face, Geometry
from ..guide.suggest import stock

DIRS = {"+x": (1, 0, 0), "-x": (-1, 0, 0), "+y": (0, 1, 0), "-y": (0, -1, 0), "+z": (0, 0, 1), "-z": (0, 0, -1)}
SAMPLES, GRID = 160_000, 130
REACHED = 0.004  # Fracción de superficie que se da por perdida en el muestreo


@dataclass
class Hole:
    face: str
    diameter: float
    depth: float
    at: tuple[float, float, float]  # Boca, en el marco de fabricación
    way: str  # Lado por el que se entra
    through: bool


@dataclass
class Reading:
    """Todo en el «marco de fabricación»: ejes alineados con las caras principales de la pieza."""

    turn: np.ndarray  # 3×3, de coordenadas de la pieza a las del marco
    low: np.ndarray
    high: np.ndarray
    ways: list[str]  # Lados desde los que hay que entrar, en orden
    missed: float  # Fracción de superficie a la que no llega una herramienta recta
    missed_faces: list[str]
    holes: list[Hole]
    round_share: float  # 1 = todo el exterior es de revolución
    axis: np.ndarray | None  # Eje de torno, en coordenadas de la pieza
    axis_at: np.ndarray | None
    radius: float  # Radio máximo alrededor de ese eje
    sheet: float | None  # Grosor, si es una plancha
    bar: float | None  # Largo, si es un perfil recto
    corners: list[str] = field(default_factory=list)  # Caras con esquinas interiores vivas que una fresa redonda no deja


def _unit(v) -> np.ndarray:
    v = np.asarray(v, float)
    return v / np.linalg.norm(v)


def _frame(z: np.ndarray, faces: list[Face]) -> np.ndarray:
    """Marco con Z dada y X según la mayor cara plana perpendicular. Devuelve la matriz pieza → marco."""
    areas: dict[tuple[float, ...], float] = {}
    for f in faces:
        if f.kind == "plane" and f.normal and abs(np.dot(f.normal, z)) < 1e-3:
            n = np.array(f.normal)
            n = n if n[int(np.argmax(np.abs(n)))] > 0 else -n
            key = tuple(np.round(n, 3) + 0.0)
            areas[key] = areas.get(key, 0) + f.area
    if areas:
        x = np.array(max(areas, key=areas.__getitem__))
    else:
        x = np.eye(3)[int(np.argmin(np.abs(z)))]
    x = _unit(x - z * np.dot(x, z))
    return np.array([x, np.cross(z, x), z])


def _main_normal(faces: list[Face]) -> np.ndarray:
    areas: dict[tuple[float, ...], float] = {}
    for f in faces:
        if f.kind == "plane" and f.normal:
            key = tuple(np.round(f.normal, 3) + 0.0)
            areas[key] = areas.get(key, 0) + f.area
    if not areas:
        return np.array([0.0, 0, 1])
    top = max(areas.values())
    # A igualdad de tamaño, la que ya mira hacia arriba: así la pieza se enseña como la ve su dueño.
    return _unit(max((k for k, a in areas.items() if a > 0.9 * top), key=lambda k: (k[2], k[1], k[0])))


def _coaxial(f: Face, axis: np.ndarray, at: np.ndarray, size: float) -> bool:
    def near(p) -> bool:
        d = np.asarray(p, float) - at
        return float(np.linalg.norm(d - axis * np.dot(d, axis))) < 1e-3 * size + 1e-3

    if f.kind == "sphere":
        return f.axis_origin is not None and near(f.axis_origin)
    return f.axis is not None and f.axis_origin is not None and abs(np.dot(_unit(f.axis), axis)) > 0.9999 and near(f.axis_origin)


def _outside(f: Face) -> bool:
    """¿La cara curva mira hacia fuera de su eje?"""
    if f.normal is None or f.axis is None or f.axis_origin is None:
        return True
    out = np.subtract(f.center, f.axis_origin)
    axis = _unit(f.axis)
    return float(np.dot(out - axis * np.dot(out, axis), f.normal)) > -1e-9


def _revolved(g: Geometry, size: float) -> tuple[float, np.ndarray | None, np.ndarray | None]:
    axes: list[tuple[float, np.ndarray, np.ndarray]] = [
        (f.area, _unit(f.axis), np.array(f.axis_origin, float)) for f in g.faces if f.kind in ("cylinder", "cone", "torus") and f.axis and f.axis_origin]
    best: tuple[float, np.ndarray | None, np.ndarray | None] = (0.0, None, None)
    for _, axis, at in sorted(axes, key=lambda a: -a[0])[:8]:
        good = bad = 0.0
        for f in g.faces:
            if f.kind == "plane" and f.normal and abs(np.dot(f.normal, axis)) > 0.9999:
                continue
            if f.kind in ("cylinder", "cone", "torus", "sphere"):
                if _coaxial(f, axis, at, size):
                    good += f.area
                    continue
                if f.kind != "sphere" and not _outside(f):
                    continue  # Un agujero de través no impide tornear
            bad += f.area
        share = good / (good + bad) if good + bad else 0.0
        if share > best[0] + 1e-6:
            best = (share, axis, at)
    return best


def _sample(mesh: MeshData) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Puntos repartidos por la superficie, con su normal y el número de cara."""
    tri = mesh.positions[mesh.triangles].astype(float)
    cross = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    area = np.linalg.norm(cross, axis=1)
    rng = np.random.default_rng(1)
    pick = rng.choice(len(tri), SAMPLES, p=area / area.sum())
    u, v = rng.random((2, SAMPLES))
    flip = u + v > 1
    u[flip], v[flip] = 1 - u[flip], 1 - v[flip]
    a, b, c = tri[pick].transpose(1, 0, 2)
    owner = np.zeros(len(tri), int)
    for i, (_, start, count) in enumerate(mesh.faces):
        owner[start // 3 : (start + count) // 3] = i
    return a + u[:, None] * (b - a) + v[:, None] * (c - a), cross[pick] / area[pick, None], owner[pick]


def _reach(p: np.ndarray, n: np.ndarray, d: np.ndarray, size: float) -> np.ndarray:
    """¿Qué puntos ve una herramienta recta que baja en la dirección −d?"""
    side = np.eye(3)[int(np.argmin(np.abs(d)))]
    x = _unit(np.cross(side, d))
    y = np.cross(d, x)
    cell = size / GRID
    flat, h = p @ np.array([x, y]).T, p @ d
    low = flat.min(0) - 4 * cell
    shape = tuple(np.ceil((flat.max(0) - low) / cell).astype(int) + 5)
    top = np.full(shape, -np.inf)
    at = ((flat - low) / cell).astype(int)
    np.maximum.at(top, (at[:, 0], at[:, 1]), h)
    # Se mira un poco por fuera de la superficie: en una pared vertical, la columna de aire que tiene al lado.
    off = p + n * 1.6 * cell
    look = ((off @ np.array([x, y]).T - low) / cell).astype(int)
    return (n @ d > -0.02) & (top[look[:, 0], look[:, 1]] <= off @ d + 0.6 * cell)


def _holes(g: Geometry, mesh: MeshData, turn: np.ndarray, points: np.ndarray, size: float) -> list[Hole]:
    spans = {name: mesh.positions[np.unique(mesh.indices[start : start + count])] for name, start, count in mesh.faces}
    groups: list[dict] = []
    for f in g.faces:
        if f.kind != "cylinder" or not f.radius or not f.axis or not f.axis_origin or _outside(f) or f.id not in spans:
            continue
        axis = _unit(f.axis)
        along = spans[f.id] @ axis
        for h in groups:
            if abs(h["r"] - f.radius) < 1e-3 and _coaxial(f, h["axis"], h["at"], size) and along.min() <= h["high"] + 0.05 and along.max() >= h["low"] - 0.05:
                h |= {"area": h["area"] + f.area, "low": min(h["low"], along.min()), "high": max(h["high"], along.max())}
                break
        else:
            groups.append({"id": f.id, "r": f.radius, "axis": axis, "at": np.array(f.axis_origin, float), "area": f.area, "low": along.min(), "high": along.max()})
    out = []
    for h in groups:
        depth = float(h["high"] - h["low"])
        if h["area"] < 0.7 * 2 * math.pi * h["r"] * depth:
            continue  # Un cuarto de cilindro es un redondeo, no un agujero
        axis, at = h["axis"], h["at"] - h["axis"] * np.dot(h["at"], h["axis"])
        away = points - at
        near = np.linalg.norm(away - np.outer(away @ axis, axis), axis=1) < 0.6 * h["r"]
        along = points[near] @ axis
        up, down = not (along > h["high"] + 0.02).any(), not (along < h["low"] - 0.02).any()
        local = turn @ axis
        k = int(np.argmax(np.abs(local)))
        if abs(local[k]) < 0.999 or not (up or down):
            continue
        # Pasante: se entra por el lado que mira hacia arriba, o hacia fuera.
        positive = local[k] > 0
        use_high = up if up != down else positive
        mouth = turn @ (at + axis * (h["high"] if use_high else h["low"]))
        out.append(Hole(h["id"], round(2 * h["r"], 3), round(depth, 3), tuple(np.round(mouth, 4).tolist()), ("+" if use_high == positive else "-") + "xyz"[k], bool(up and down)))
    return out


def _sharp(store: GeometryStore, g: Geometry, ways: list[np.ndarray]) -> list[str]:
    """Rincones interiores en ángulo vivo, paralelos a la herramienta: una fresa redonda siempre deja ahí un radio."""
    if g.source != "brep":
        return []
    try:
        faces = store.shape(g.id).faces()
        if len(faces) != len(g.faces):
            return []
        seen: dict[object, list[int]] = {}
        edges: dict[object, object] = {}
        for i, f in enumerate(faces):
            if g.faces[i].kind == "plane":
                for e in f.edges():
                    seen.setdefault(e, []).append(i)
                    edges[e] = e
        found: set[str] = set()
        for key, (*pair,) in ((k, v) for k, v in seen.items() if len(v) == 2):
            e = edges[key]
            a, b = g.faces[pair[0]], g.faces[pair[1]]
            middle, way = np.array(tuple(e @ 0.5)), np.array(tuple(e % 0.5))  # type: ignore[operator]
            na, nb = np.array(a.normal), np.array(b.normal)
            concave = float(np.dot(np.array(a.center) - middle, nb)) > 1e-3 and float(np.dot(np.array(b.center) - middle, na)) > 1e-3
            # Si una herramienta entra perpendicular a alguna de las dos caras, el rincón lo hace la punta plana de la fresa.
            if concave and not any(max(np.dot(na, d), np.dot(nb, d)) > 0.999 for d in ways) and any(abs(np.dot(way, d)) > 0.999 for d in ways):
                found |= {a.id, b.id}
        return sorted(found)
    except Exception:  # noqa: BLE001  Es un aviso de más, no puede impedir el plan
        return []


def read(store: GeometryStore, g: Geometry) -> Reading:
    return _read(store, g.id, g.model_dump_json())


@lru_cache(maxsize=256)
def _read(store: GeometryStore, gid: str, raw: str) -> Reading:
    g = Geometry.model_validate_json(raw)
    mesh = store.mesh(gid, "normal")
    size = float(np.linalg.norm(np.subtract(g.bbox_max, g.bbox_min)))
    p, n, owner = _sample(mesh)
    share, axis, at = _revolved(g, size)
    turn = _frame(_main_normal(g.faces), g.faces)
    points, points_n = p @ turn.T, n @ turn.T
    holes = _holes(g, mesh, turn, p, size)
    left, ways = np.ones(len(p), bool), []
    for h in holes:  # Los agujeros los hace la broca: no cuentan para decidir los lados de fresado
        k = "xyz".index(h.way[1])
        away = points - np.array(h.at)
        inside = -away[:, k] * (1 if h.way[0] == "+" else -1)
        left &= ~((np.linalg.norm(np.delete(away, k, 1), axis=1) < 0.505 * h.diameter) & (inside > -0.02) & (inside < h.depth + 0.02))
    reach = {k: _reach(p, n, turn.T @ np.array(d, float), size) for k, d in DIRS.items()}
    while left.mean() > REACHED and len(ways) < 6:
        # Pesa más lo que queda de cara a la herramienta que lo que solo se repasa de lado, y a igualdad, la cara grande.
        gain = {k: float(((left & r) * (0.4 + 0.6 * (points_n @ np.array(DIRS[k], float) > 0.5))).mean()) + (0.05 if k == "+z" else 0.04 if k == "-z" else 0)
                for k, r in reach.items() if k not in ways}
        way = max(gain, key=gain.__getitem__)
        if (left & reach[way]).mean() < REACHED:
            break
        ways.append(way)
        left &= ~reach[way]
    for h in holes:
        if h.way not in ways:
            other = ("-" if h.way[0] == "+" else "+") + h.way[1]
            if h.through and other in ways:
                at = list(h.at)
                k = "xyz".index(h.way[1])
                at[k] -= h.depth if h.way[0] == "+" else -h.depth
                h.way, h.at = other, tuple(round(v, 4) for v in at)
            else:
                ways.append(h.way)
    # Una cara pequeña puede no merecer otra postura y aun así tener acceso: solo falta la que nadie ve.
    for r in reach.values():
        left &= ~r
    names = [name for name, _, _ in mesh.faces]
    totals, lost = np.bincount(owner, minlength=len(names)), np.bincount(owner[left], minlength=len(names))
    missed = [names[i] for i in np.nonzero(lost > np.maximum(0.25 * totals, 12))[0]]
    away = (mesh.positions - at) if axis is not None else None
    kind = stock(g)
    return Reading(
        turn=turn, low=points.min(0), high=points.max(0), ways=ways or ["+z"], missed=float(left.mean()) if missed else 0.0, missed_faces=missed,
        holes=holes, round_share=share, axis=axis, axis_at=at,
        radius=float(np.linalg.norm(away - np.outer(away @ axis, axis), axis=1).max()) if away is not None else 0.0,
        sheet=kind[1] if kind and kind[0] == "sheet" else None, bar=kind[1] if kind and kind[0] == "bar" else None,
        corners=_sharp(store, g, [turn.T @ np.array(DIRS[w], float) for w in ways]))
