"""Choques entre piezas: volumen común exacto sobre las mallas y distancia cuando no lo hay."""

from __future__ import annotations

import math
from typing import Any

import fcl
import numpy as np
from manifold3d import Manifold, ManifoldError, Mesh
from pydantic import Field

from ...core.bus import Context, command
from ...core.errors import A3DError
from ...core.geometry import QUALITY, MeshData
from ...core.models import Document, Geometry
from .bounds import rotate
from .select import PartsParams

MAX_PAIRS = 500


class CheckParams(PartsParams):
    against: list[str] = Field([], description="Contra qué piezas comprobar `parts`; vacío = contra todas las demás")
    tolerance: float = Field(0.05, ge=0, le=10, description="mm. Hasta esta separación o profundidad es contacto; más hondo es choque")
    include_hidden: bool = Field(False, description="Incluir las piezas ocultas")
    contacts: bool = Field(True, description="Devolver también los pares que solo se tocan")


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


def _bvh(mesh: MeshData) -> fcl.BVHModel:
    model = fcl.BVHModel()
    model.beginModel(len(mesh.positions), len(mesh.triangles))
    model.addSubModel(mesh.positions.astype(float), mesh.triangles.astype(np.int64))
    model.endModel()
    return model


def _thickness(body: Manifold, volume: float, area: float) -> float:
    """Profundidad de un solape: su lado más corto si es compacto; su grosor medio si es una lámina curva, como un anillo."""
    hull = body.hull()
    if hull.volume() > 0 and volume / hull.volume() > 0.85:
        mesh = hull.to_mesh()
        p = np.asarray(mesh.vert_properties)[:, :3].astype(float)
        t = np.asarray(mesh.tri_verts)
        n = np.cross(p[t[:, 1]] - p[t[:, 0]], p[t[:, 2]] - p[t[:, 0]])
        size = np.linalg.norm(n, axis=1)
        big = np.argsort(-size)[:200]
        big = big[size[big] > 0]
        along = p @ (n[big] / size[big, None]).T
        return float(np.ptp(along, axis=0).min())
    return 2 * volume / area  # Lámina de área A y espesor e: volumen = A·e, superficie = 2A.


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
            self._bvhs[part.geometry] = _bvh(self.store.mesh(part.geometry))
        x, y, z, w = part.pose.quat
        return fcl.CollisionObject(self._bvhs[part.geometry], fcl.Transform(np.array([w, x, y, z]), np.array(part.pose.position)))

    def overlap(self, a: str, b: str, quality: str) -> tuple[float, float, list[float]] | None:
        """(volumen, profundidad, centro) de lo que comparten; None si alguna no es un sólido cerrado."""
        sa, sb = self.solid(a, quality), self.solid(b, quality)
        if sa is None or sb is None:
            return None
        common = sa ^ sb
        volume, area = common.volume(), common.surface_area()
        if common.is_empty() or volume <= 1e-9 or area <= 0:
            return 0.0, 0.0, []
        low, high = np.array(common.bounding_box()[:3]), np.array(common.bounding_box()[3:])
        return volume, _thickness(common, volume, area), ((low + high) / 2).tolist()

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
        doc = self.doc
        ga, gb = (doc.geometries[doc.parts[x].geometry] for x in (a, b))
        quality = "normal"
        found = self.overlap(a, b, quality)
        if found and found[1] > 0 and found[1] < tolerance + 2 * (deflection(ga, quality) + deflection(gb, quality)):
            # Un eje en su agujero puede «chocar» solo por las facetas: se repite con malla fina antes de acusar.
            quality = "fine"
            found = self.overlap(a, b, quality) or found
        out = {"a": a, "b": b, "a_name": doc.parts[a].name, "b_name": doc.parts[b].name,
               "joined": any({j.parent, j.child} == {a, b} for j in doc.joints.values()),
               "accuracy": round(deflection(ga, quality) + deflection(gb, quality), 4)}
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
    {}, {"parts": ["p_1a2b3c4d"], "tolerance": 0.02}, {"parts": ["p_1a2b3c4d"], "against": ["p_5e6f7a8b"], "contacts": False}])
def check_collisions(ctx: Context, p: CheckParams) -> dict[str, Any]:
    """Busca piezas que se meten unas en otras en su posición actual. Sin `parts` revisa todas las visibles entre sí.

    Cada par de `pairs`, del más grave al más leve, trae `kind`:
    overlap = choque: comparten `volume` (mm³) con `depth` aproximada (mm), mayor que `tolerance`.
    contact = se tocan o casi: separación `gap` (mm) o solape dentro de la tolerancia. Es lo normal entre piezas apoyadas.
    touching_surface = se cruzan, pero una no es un sólido cerrado y no se puede medir cuánto.
    `joined` indica que las une una junta; un solape ahí suele ser un ajuste o una rosca simplificada. `point` es dónde mirar (mm, mundo).
    Se calcula sobre mallas: `accuracy` es el error posible en mm. Es una comprobación geométrica aproximada, no una certificación.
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
            "approximate": True}
