"""Choques entre piezas: volumen común exacto sobre las mallas y distancia cuando no lo hay."""

from __future__ import annotations

import math
from typing import Any

import fcl
import numpy as np
from manifold3d import Manifold, ManifoldError, Mesh
from pydantic import Field

from ...core import remember
from ...core.bus import Context, command
from ...core.errors import A3DError
from ...core.geometry import QUALITY, MeshData
from ...core.models import Document, Geometry
from .bounds import rotate
from .select import PartsParams

MAX_PAIRS = 500
ONLY_HERE = "Solo se miró la posición actual. Para saber si choca al moverse, repite con `travel` = true: recorre todas las juntas en una llamada."


class CheckParams(PartsParams):
    against: list[str] = Field([], description="Contra qué piezas comprobar `parts`; vacío = contra todas las demás")
    tolerance: float = Field(0.05, ge=0, le=10, description="mm. Hasta esta separación o profundidad es contacto; más hondo es choque")
    include_hidden: bool = Field(False, description="Incluir las piezas ocultas")
    contacts: bool = Field(True, description="Devolver también los pares que solo se tocan")
    travel: bool = Field(False, description="Mover además cada junta de tope a tope, sin tocar el proyecto, y decir desde qué valor choca")


def deflection(g: Geometry, quality: str) -> float:
    """Cuánto puede apartarse la malla de la superficie real, en mm."""
    return max(math.dist(g.bbox_min, g.bbox_max) * QUALITY[quality][0], 1e-4)


def _solid(mesh: MeshData) -> Manifold | None:
    """Sólido cerrado a partir de la malla por caras: une los vértices repetidos en las aristas."""
    p = mesh.positions.astype(np.float64)
    step = max(float(np.ptp(p, axis=0).max()) * 1e-6, 1e-6)
    _, first, inverse = np.unique(np.round(p / step).astype(np.int64), axis=0, return_index=True, return_inverse=True)
    tri = inverse.reshape(-1)[mesh.triangles.astype(np.int64)]
    tri = tri[(tri[:, 0] != tri[:, 1]) & (tri[:, 1] != tri[:, 2]) & (tri[:, 0] != tri[:, 2])]
    try:
        body = Manifold(Mesh(p[first].astype(np.float32), tri.astype(np.uint32)))
        return body if body.volume() > 0 else None
    except ManifoldError:
        return None  # Superficie abierta o malla con grietas.


def _tree(positions: np.ndarray, triangles: np.ndarray) -> fcl.BVHModel:
    model = fcl.BVHModel()
    model.beginModel(len(positions), len(triangles))
    model.addSubModel(positions, triangles)
    model.endModel()
    return model


def _triangles(body: Manifold) -> tuple[np.ndarray, np.ndarray]:
    mesh = body.to_mesh()
    return np.asarray(mesh.vert_properties)[:, :3].astype(float), np.asarray(mesh.tri_verts).astype(np.int64)


def _thickness(p: np.ndarray, t: np.ndarray, samples: int = 240) -> float:
    """Diámetro de la mayor esfera que cabe dentro de la malla: su grosor en el punto más grueso.

    Desde puntos repartidos por la superficie se cruza el sólido en perpendicular; la esfera se centra a mitad de camino.
    """
    a, e1, e2 = p[t[:, 0]], p[t[:, 1]] - p[t[:, 0]], p[t[:, 2]] - p[t[:, 0]]
    normal = np.cross(e1, e2)
    size = np.linalg.norm(normal, axis=1)
    keep = size > 1e-12
    if not keep.any():
        return 0.0
    a, e1, e2, normal, size = a[keep], e1[keep], e2[keep], normal[keep] / size[keep, None], size[keep]
    rng = np.random.default_rng(0)
    share = np.cumsum(size) / size.sum()
    pick = np.searchsorted(share, (np.arange(samples) + 0.5) / samples).clip(0, len(size) - 1)
    u, v = rng.random((2, samples))
    flip = u + v > 1
    u[flip], v[flip] = 1 - u[flip], 1 - v[flip]
    start = a[pick] + u[:, None] * e1[pick] + v[:, None] * e2[pick]
    tree = fcl.CollisionObject(_tree(p, t))
    best = 0.0
    for origin, ray in zip(start, -normal[pick], strict=True):
        h = np.cross(ray, e2)
        det = (e1 * h).sum(axis=1)
        ahead = np.abs(det) > 1e-12
        inv, s = 1 / det[ahead], origin - a[ahead]
        q = np.cross(s, e1[ahead])
        x, y, far = (s * h[ahead]).sum(axis=1) * inv, q @ ray * inv, (e2[ahead] * q).sum(axis=1) * inv
        hit = far[(x >= -1e-9) & (y >= -1e-9) & (x + y <= 1 + 1e-9) & (far > 1e-7)]
        if len(hit) and hit.min() > best:  # Ninguna esfera es mayor que la cuerda que la contiene.
            probe = fcl.CollisionObject(fcl.Sphere(1e-6), fcl.Transform(origin + ray * hit.min() / 2))
            best = max(best, 2 * (float(fcl.distance(probe, tree)) + 1e-6))
    return best


def _separation(a: Manifold, b: Manifold, p: np.ndarray, t: np.ndarray, volume: float, limit: float) -> float | None:
    """Lo mínimo que hay que mover `a` en línea recta para que deje de meterse en `b`, si basta con `limit` mm.

    Prueba los ejes del mundo y las normales de las caras mayores de la zona común.
    """
    normal = np.cross(p[t[:, 1]] - p[t[:, 0]], p[t[:, 2]] - p[t[:, 0]])
    size = np.linalg.norm(normal, axis=1)
    ways = [np.array(w, float) for w in np.vstack([np.eye(3), -np.eye(3)])]
    for i in np.argsort(-size)[:60]:
        if size[i] > 0 and len(ways) < 18 and all(normal[i] / size[i] @ w < 0.999 for w in ways):
            ways += [normal[i] / size[i], -normal[i] / size[i]]

    def clear(way: np.ndarray, mm: float) -> bool:
        return (a.translate(tuple(way * mm)) ^ b).volume() <= volume * 1e-3

    best = None
    for way in ways:
        low, high = 0.0, best or limit
        if not clear(way, high):
            continue
        while high - low > max(high * 1e-3, 1e-4):
            middle = (low + high) / 2
            low, high = (low, middle) if clear(way, middle) else (middle, high)
        best = high
    return best


def _depth(a: Manifold, b: Manifold, common: Manifold, volume: float) -> float:
    """Cuánto se meten una en otra: lo que hay que separarlas o, si están encajadas (un eje en su anillo), el grosor del solape."""
    p, t = _triangles(common)
    thick = _thickness(p, t)
    return _separation(a, b, p, t, volume, 2 * thick) or thick


class Checker:
    """Guarda por geometría lo que cuesta construir; las piezas repetidas lo comparten."""

    def __init__(self, ctx: Context) -> None:
        self.doc: Document = ctx.doc
        self.store = ctx.geometry
        self._solids: dict[tuple[str, str], Manifold | None] = {}
        self._bvhs: dict[str, fcl.BVHModel] = {}

    def solid(self, pid: str, quality: str) -> Manifold | None:
        part = self.doc.parts[pid]
        key = (part.geometry, quality)
        if key not in self._solids:
            self._solids[key] = _solid(self.store.mesh(part.geometry, quality))
        body = self._solids[key]
        if body is None:
            return None
        m = np.eye(4)[:3]
        m[:, :3] = rotate(part.pose.quat, np.eye(3)).T
        m[:, 3] = part.pose.position
        return body.transform(m)

    def surface(self, pid: str) -> fcl.CollisionObject:
        part = self.doc.parts[pid]
        if part.geometry not in self._bvhs:
            mesh = self.store.mesh(part.geometry)
            self._bvhs[part.geometry] = _tree(mesh.positions.astype(float), mesh.triangles.astype(np.int64))
        x, y, z, w = part.pose.quat
        return fcl.CollisionObject(self._bvhs[part.geometry], fcl.Transform(np.array([w, x, y, z]), np.array(part.pose.position)))

    def overlap(self, a: str, b: str, quality: str) -> tuple[float, float, list[float]] | None:
        """(volumen, profundidad, centro) de lo que comparten; None si alguna no es un sólido cerrado."""
        sa, sb = self.solid(a, quality), self.solid(b, quality)
        if sa is None or sb is None:
            return None
        common = sa ^ sb
        volume = common.volume()
        if common.is_empty() or volume <= 1e-9:
            return 0.0, 0.0, []
        low, high = np.array(common.bounding_box()[:3]), np.array(common.bounding_box()[3:])
        return volume, _depth(sa, sb, common, volume), ((low + high) / 2).tolist()

    def gap(self, a: str, b: str) -> tuple[float, list[float]]:
        """Separación mínima entre superficies (0 si se cruzan) y dónde está."""
        oa, ob = self.surface(a), self.surface(b)
        hit = fcl.CollisionResult()
        if fcl.collide(oa, ob, fcl.CollisionRequest(num_max_contacts=1, enable_contact=True), hit):
            return 0.0, hit.contacts[0].pos.tolist() if hit.contacts else []
        near = fcl.DistanceResult()
        d = fcl.distance(oa, ob, fcl.DistanceRequest(enable_nearest_points=True), near)
        return max(float(d), 0.0), ((np.array(near.nearest_points[0]) + np.array(near.nearest_points[1])) / 2).tolist()

    def pair(self, a: str, b: str, tolerance: float) -> dict[str, Any] | None:
        """Cómo están esas dos piezas, o None si no llegan a tocarse. Se recuerda mientras no cambien ellas ni su sitio."""
        doc, pa, pb = self.doc, self.doc.parts[a], self.doc.parts[b]
        key = (*remember.placed(self.store, pa.geometry, pa.pose), *remember.placed(self.store, pb.geometry, pb.pose), float(tolerance))
        row = remember.recall("pareja", key, lambda: self._pair(a, b, tolerance))
        return row and {"a": a, "b": b, "a_name": pa.name, "b_name": pb.name, "joined": any({j.parent, j.child} == {a, b} for j in doc.joints.values()), **row}

    def _pair(self, a: str, b: str, tolerance: float) -> dict[str, Any] | None:
        doc = self.doc
        ga, gb = (doc.geometries[doc.parts[x].geometry] for x in (a, b))
        quality = "normal"
        found = self.overlap(a, b, quality)
        if found and found[1] > 0 and found[1] < tolerance + 2 * (deflection(ga, quality) + deflection(gb, quality)):
            # Un eje en su agujero puede «chocar» solo por las facetas: se repite con malla fina antes de acusar.
            quality = "fine"
            found = self.overlap(a, b, quality) or found
        out = {"accuracy": round(deflection(ga, quality) + deflection(gb, quality), 4)}
        if found and found[1] > tolerance:
            return {**out, "kind": "overlap", "volume": round(found[0], 4), "depth": round(found[1], 4), "gap": 0.0, "point": found[2]}
        gap, point = self.gap(a, b)
        if found and found[1] > 0:
            return {**out, "kind": "contact", "volume": round(found[0], 4), "depth": round(found[1], 4), "gap": 0.0, "point": found[2]}
        if found is None and gap == 0:
            # Sin volumen no se sabe cuánto se meten: se avisa para que alguien lo mire.
            return {**out, "kind": "touching_surface", "volume": None, "depth": None, "gap": 0.0, "point": point}
        if gap <= tolerance:
            return {**out, "kind": "contact", "volume": 0.0, "depth": 0.0, "gap": round(gap, 4), "point": point}
        return None


@command("parts.check_collisions", "Buscar choques", job=True, targets=lambda p: p.parts, examples=[
    {}, {"parts": ["p_1a2b3c4d"], "tolerance": 0.02}, {"parts": ["p_1a2b3c4d"], "against": ["p_5e6f7a8b"], "contacts": False}, {"travel": True}])
def check_collisions(ctx: Context, p: CheckParams) -> dict[str, Any]:
    """Busca piezas que se meten unas en otras en su posición actual. Sin `parts` revisa todas las visibles entre sí.
    Para saber si algo abre, cierra o gira sin chocar usa `travel` = true: no pruebes posiciones una a una.

    Cada par de `pairs`, del más grave al más leve, trae `kind`:
    overlap = choque: comparten `volume` (mm³) y se meten `depth` (mm), más que `tolerance`.
    `depth` es lo que habría que separarlas en línea recta; si una encaja dentro de otra, como un eje en su anillo, el grosor del solape.
    contact = se tocan o casi (`gap`, mm): lo normal entre piezas apoyadas.
    touching_surface = se cruzan, pero una no es un sólido cerrado y no se puede medir cuánto.
    `joined` indica que las une una junta; un solape ahí suele ser un ajuste o una rosca simplificada. `point` es dónde mirar (mm, mundo).
    Se calcula sobre mallas: es aproximado, con `accuracy` mm de error posible, y no certifica nada.
    Con `travel`, `travel.clashes` dice qué choca, con qué junta y desde qué valor (`at`; `depth`, lo que se mete ahí; `also`, otras juntas que llevan al mismo choque). Las juntas se mueven una a una, en 17 posiciones, y
    nada queda movido ni guardado. `travel.ranges` = hasta dónde llegó cada una. `travel.clear` = null si algo no se pudo recorrer.
    Devuelve un trabajo: espera a que termine para leer el resultado.
    """
    doc = ctx.doc
    chosen = p.resolve(ctx) if p.parts or p.groups else list(doc.parts)
    for pid in p.against:
        ctx.part(pid)
    if p.against and not (p.parts or p.groups):
        raise A3DError("params_invalid", "`against` necesita `parts`.", hint="Indica en `parts` qué piezas quieres comprobar.")

    def shown(pid: str) -> bool:
        return p.include_hidden or doc.parts[pid].visible

    first = [i for i in chosen if shown(i)]
    second = [i for i in (p.against or list(doc.parts)) if shown(i)]
    ids = list(dict.fromkeys(first + second))
    checker = Checker(ctx)
    ctx.job.progress(0.0, "Buscando piezas cercanas")
    boxes = {}
    for pid in ids:
        ctx.job.check()
        part = doc.parts[pid]
        q = rotate(part.pose.quat, ctx.geometry.mesh(part.geometry).positions.astype(float)) + np.array(part.pose.position)
        boxes[pid] = (q.min(axis=0) - p.tolerance, q.max(axis=0) + p.tolerance)
    near: list[tuple[str, str]] = []
    seen: set[frozenset[str]] = set()
    low, high = np.array([boxes[i][0] for i in second]), np.array([boxes[i][1] for i in second])
    for a in first:
        for k in np.nonzero((boxes[a][0] <= high).all(axis=1) & (low <= boxes[a][1]).all(axis=1))[0] if second else []:
            pair = frozenset((a, second[k]))
            if len(pair) == 2 and pair not in seen:
                seen.add(pair)
                near.append((a, second[k]))
    pairs = []
    for n, (a, b) in enumerate(near):
        ctx.job.progress(n / len(near), f"Comparando {n + 1} de {len(near)}")
        if row := checker.pair(a, b, p.tolerance):
            pairs.append(row)
    order = {"overlap": 0, "touching_surface": 1, "contact": 2}
    pairs.sort(key=lambda r: (order[r["kind"]], -(r["depth"] or 0)))
    counts = {k: sum(r["kind"] == k for r in pairs) for k in order}
    listed = [r for r in pairs if p.contacts or r["kind"] != "contact"]
    return {"pairs": listed[:MAX_PAIRS], "truncated": len(listed) > MAX_PAIRS, "overlaps": counts["overlap"], "contacts": counts["contact"],
            "touching_surfaces": counts["touching_surface"], "checked_parts": len(ids), "checked_pairs": len(near), "tolerance": p.tolerance,
            "approximate": True, **({"travel": _travel(ctx, p, chosen)} if p.travel else {"only_here": ONLY_HERE} if any(j.type != "fixed" for j in doc.joints.values()) else {})}


def _travel(ctx: Context, p: CheckParams, chosen: list[str]) -> dict[str, Any]:
    from ..checks.sweep import walk  # Aquí dentro: los requisitos ya importan este módulo.

    doc, tick = ctx.doc, ctx.job.progress
    only = set(chosen) if p.parts or p.groups else None
    ranges: dict[str, tuple[float, float]] = {}
    clashes, notes, moved = walk(doc, ctx.geometry, None, only, max(p.tolerance, 0.1), lambda f: tick(f, "Recorriendo las juntas"), ranges)
    if p.against:
        clashes = [c for c in clashes if {c.a, c.b} & set(p.against)]
    rows = [{"joint": c.joint, "joint_name": doc.joints[c.joint].name, "at": c.value, "unit": c.unit, "a": c.a, "b": c.b, "a_name": doc.parts[c.a].name,
             "b_name": doc.parts[c.b].name, "depth": c.depth, "point": c.point} for c in clashes]
    # En un mecanismo, la misma pareja choca al mover cualquiera de sus juntas: una fila y las demás al lado.
    seen: dict[frozenset[str], dict[str, Any]] = {}
    for r in rows:
        first = seen.setdefault(frozenset((r["a"], r["b"])), r)
        if first is not r:
            first.setdefault("also", []).append({k: r[k] for k in ("joint", "joint_name", "at", "unit")})
    rows = list(seen.values())
    return {"clear": False if rows else None if notes or not moved else True, "clashes": rows[:50], "joints_moved": [j.name for j in moved], "ranges": {doc.joints[j].name: v for j, v in ranges.items() if v != (-180.0, 180.0)}, "notes": notes}
