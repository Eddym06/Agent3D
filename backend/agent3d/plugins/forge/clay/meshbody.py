"""Una pieza de malla dentro de ForgeDown: mismo `Body`, con las caras como zonas de triángulos con nombre.

Las formas exactas (un taladro, un corte plano) se triangulan muy fino y se suman o restan con manifold, que recuerda de qué cara viene cada triángulo.
Así la regla de las caras sigue valiendo: el taladro nombra su `side` y la base cortada, su plano.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, replace
from functools import cached_property
from types import SimpleNamespace
from typing import Any

import numpy as np
from manifold3d import Manifold, Mesh64
from nanocct.BRep import BRep_Tool
from nanocct.BRepMesh import BRepMesh_IncrementalMesh
from nanocct.BRepTools import BRepTools
from nanocct.TopAbs import TopAbs_Orientation
from nanocct.TopLoc import TopLoc_Location

from ....core.geometry import MeshData, _describe_face, _smooth_normals
from ....core.models import Face
from ..body import Body, Root
from ..evaluate import Wrong

# Las formas exactas se apartan de su superficie, como mucho, esto (mm) y esto (radianes entre dos facetas).
CHORD, ANGLE = 0.002, 0.05


@dataclass(frozen=True, eq=False)
class Patch:
    """Una cara de una pieza de malla. Responde a lo que ForgeDown pregunta a una cara."""

    kind: str  # plane, cylinder, cone, sphere, torus, bspline, other o skin (la piel esculpida)
    area: float = 0.0
    middle: tuple[float, ...] = (0, 0, 0)
    normal: tuple[float, ...] = (0, 0, 1)
    axis: tuple[float, ...] | None = None
    axis_origin: tuple[float, ...] | None = None
    radius: float | None = None

    @property
    def geom_type(self) -> Any:
        return SimpleNamespace(name={"plane": "PLANE", "cylinder": "CYLINDER", "cone": "CONE", "sphere": "SPHERE", "torus": "TORUS"}.get(self.kind, "BSPLINE"))

    def normal_at(self, *_: Any) -> tuple[float, ...]:
        return self.normal

    def position_at(self, *_: Any) -> tuple[float, ...]:
        return self.middle

    def center(self) -> tuple[float, ...]:
        return self.middle

    def is_same(self, other: Any) -> bool:
        return self is other


class MeshShape:
    def __init__(self, solid: Manifold, tags: np.ndarray, patches: list[Patch], info: dict[str, Any]) -> None:
        self.manifold, self.tags, self.patches, self.info = solid, tags, patches, info

    @cached_property
    def arrays(self) -> tuple[np.ndarray, np.ndarray]:
        m = self.manifold.to_mesh64()
        return np.asarray(m.vert_properties, float)[:, :3], np.asarray(m.tri_verts, np.int64)

    def faces(self) -> list[Patch]:
        """Las zonas que existen, en el orden en que se guardan en el proyecto."""
        return [p for p in self.patches if p.area > 0]

    def solids(self) -> list[Manifold]:
        return [x for x in self.manifold.decompose() if x.volume() > 1e-6]

    @property
    def volume(self) -> float:
        return float(self.manifold.volume())

    @property
    def area(self) -> float:
        return float(self.manifold.surface_area())

    def bounding_box(self, **_: Any) -> Any:
        v, _t = self.arrays
        return SimpleNamespace(min=v.min(axis=0), max=v.max(axis=0))

    def crossings(self, p: np.ndarray, d: np.ndarray) -> list[float]:
        from ...retouch import build as old

        probe = old.Mold.__new__(old.Mold)
        probe.body = self.manifold
        return probe.ray(np.asarray(p, float), np.asarray(d, float))

    def inside(self, p: np.ndarray) -> bool:
        return self.manifold.winding_number(np.asarray(p, np.float64).reshape(1, 3))[0] != 0


def _measure(shape_v: np.ndarray, tri: np.ndarray, tags: np.ndarray, patches: list[Patch]) -> list[Patch]:
    """Las zonas con su área, su centro y su normal de ahora."""
    v = shape_v[tri]
    cross = np.cross(v[:, 1] - v[:, 0], v[:, 2] - v[:, 0])
    area = np.linalg.norm(cross, axis=1) / 2
    middles = v.mean(axis=1)
    order = np.argsort(tags, kind="stable")
    starts = np.searchsorted(tags[order], np.arange(len(patches) + 1))
    out = []
    for i, p in enumerate(patches):
        mine = order[starts[i] : starts[i + 1]]
        total = float(area[mine].sum())
        if total <= 0:
            out.append(replace(p, area=0.0))
            continue
        mean = (middles[mine] * area[mine, None]).sum(axis=0) / total
        if p.kind == "plane":
            n = cross[mine].sum(axis=0)
        else:  # En una superficie curva el centro cae fuera: el triángulo más cercano a él
            j = mine[int(np.linalg.norm(middles[mine] - mean, axis=1).argmin())]
            mean, n = middles[j], cross[j]
        n = n / max(float(np.linalg.norm(n)), 1e-300)
        out.append(replace(p, area=total, middle=tuple(float(x) for x in mean), normal=tuple(float(x) for x in n)))
    return out


def build(solid: Manifold, tags: np.ndarray, patches: list[Patch], roots: list[tuple[frozenset[str], tuple[int, ...], tuple[float, ...] | None]], info: dict[str, Any]) -> Body:
    """Cuerpo nuevo. Cada raíz dice sus nombres, sus zonas (por número) y su centro de origen."""
    shape = MeshShape(solid, tags, [], info)
    v, tri = shape.arrays
    shape.info = {**info, "triangles": len(tri)}
    shape.patches = _measure(v, tri, tags, patches)
    out = []
    for names, mine, center in roots:
        faces = tuple(shape.patches[i] for i in mine if shape.patches[i].area > 0)
        out.append(Root(names, center if center is not None else faces[0].middle if faces else (0, 0, 0), faces))  # type: ignore[arg-type]
    return Body(shape, tuple(out))


def _exact(body: Body) -> tuple[Manifold, list[Patch], list[tuple[frozenset[str], tuple[int, ...], tuple[float, ...] | None]], np.ndarray]:
    """Una forma exacta, triangulada fino y con cada cara marcada."""
    BRepTools.Clean_s(body.shape.wrapped)
    BRepMesh_IncrementalMesh(body.shape.wrapped, CHORD, False, ANGLE, True)
    points, triangles, tags, patches, faces = [], [], [], [], body.shape.faces()
    offset = 0
    for i, face in enumerate(faces):
        loc = TopLoc_Location()
        poly = BRep_Tool.Triangulation_s(face.wrapped, loc)
        if poly is None:
            raise Wrong("esa forma no se pudo triangular.")
        t = loc.Transformation()
        p = np.array([(q.X(), q.Y(), q.Z()) for q in (poly.Node(k).Transformed(t) for k in range(1, poly.NbNodes() + 1))])
        tri = np.array(poly.InternalTriangles(), np.int64).reshape(-1, 3) - 1
        if face.wrapped.Orientation() == TopAbs_Orientation.TopAbs_REVERSED:
            tri = tri[:, [0, 2, 1]]
        points.append(p)
        triangles.append(tri + offset)
        tags.append(np.full(len(tri), i))
        offset += len(p)
        d = _describe_face(face)
        patches.append(Patch(d["kind"], axis=d.get("axis"), axis_origin=d.get("axis_origin"), radius=d.get("radius")))
    p, t, tag = np.vstack(points), np.vstack(triangles), np.concatenate(tags)
    # Las caras vecinas repiten los vértices de sus aristas: se unen.
    _, first, back = np.unique(np.round(p, 5), axis=0, return_index=True, return_inverse=True)
    p, t = p[first], back.reshape(-1)[t]
    keep = (t[:, 0] != t[:, 1]) & (t[:, 1] != t[:, 2]) & (t[:, 0] != t[:, 2])
    t, tag = t[keep], tag[keep]
    solid = Manifold(Mesh64(vert_properties=np.ascontiguousarray(p, np.float64), tri_verts=np.ascontiguousarray(t, np.uint64), face_id=tag.astype(np.uint64)))
    if solid.is_empty() or solid.volume() <= 0:
        raise Wrong("esa forma no se pudo convertir en una malla cerrada.", "Muévela unas centésimas o simplifícala.")
    index = {f: i for i, f in enumerate(faces)}
    roots = [(r.names, tuple(index[f] for f in r.faces if f in index), r.center) for r in body.roots]
    return solid, patches, roots, tag


def _mesh_side(body: Body) -> tuple[Manifold, list[Patch], list[tuple[frozenset[str], tuple[int, ...], tuple[float, ...] | None]], np.ndarray]:
    if not isinstance(body.shape, MeshShape):
        return _exact(body)
    s = body.shape
    index = {p: i for i, p in enumerate(s.patches)}
    v, t = s.arrays
    solid = Manifold(Mesh64(vert_properties=np.ascontiguousarray(v), tri_verts=np.ascontiguousarray(t, np.uint64), face_id=s.tags.astype(np.uint64)))
    return solid, list(s.patches), [(r.names, tuple(index[f] for f in r.faces), r.center) for r in body.roots], s.tags


def combine(op: str, a: Body, b: Body) -> Body | None:
    """Suma, resta o parte común cuando alguna de las dos es de malla."""
    info = next(x.shape.info for x in (a, b) if isinstance(x.shape, MeshShape))
    ma, pa, ra, _ = _mesh_side(a)
    mb, pb, rb, _ = _mesh_side(b)
    mb = _shifted(mb, len(pa))
    out = ma + mb if op == "add" else ma - mb if op == "cut" else ma ^ mb
    if out.is_empty() or out.volume() < 1e-6:
        return Body(None)
    tags = np.asarray(out.to_mesh64().face_id, np.int64)
    roots = [*ra, *((names, tuple(i + len(pa) for i in mine), center) for names, mine, center in rb)]
    return build(out, tags, pa + pb, roots, info)


def _shifted(solid: Manifold, by: int) -> Manifold:
    """El mismo sólido con sus zonas contadas desde `by`, para que no se confundan con las del otro."""
    m = solid.to_mesh64()
    tags = np.asarray(m.face_id, np.int64) + by
    return Manifold(Mesh64(vert_properties=np.ascontiguousarray(np.asarray(m.vert_properties, float)[:, :3]), tri_verts=np.ascontiguousarray(m.tri_verts, np.uint64), face_id=tags.astype(np.uint64)))


def mesh_data(body: Body) -> tuple[MeshData, list[Face]]:
    """La malla que se guarda en el proyecto, con sus caras. La piel esculpida se sombrea seguida aunque sean varias caras."""
    shape: MeshShape = body.shape
    v, t = shape.arrays
    names = {p: " ".join(sorted(n for r in body.roots if p in r.faces for n in r.names)) for p in shape.patches}
    order = np.argsort(shape.tags, kind="stable")
    t, tags = t[order], shape.tags[order]
    skin = np.array([p.kind == "skin" for p in shape.patches])
    group = np.where(skin, -1, np.arange(len(shape.patches)))[tags]
    key, index = np.unique(np.stack([np.repeat(group, 3), t.ravel()], 1), axis=0, return_inverse=True)
    positions = v[key[:, 1]]
    index = index.reshape(-1, 3)
    normals = _smooth_normals(positions, index)

    faces: list[Face] = []
    ranges, seen = [], {}
    starts = np.searchsorted(tags, np.arange(len(shape.patches) + 1))
    for i, p in enumerate(shape.patches):
        a, b = int(starts[i]), int(starts[i + 1])
        if a == b:
            continue
        base = "f_" + hashlib.sha1((names[p] or f"zona {i}").encode()).hexdigest()[:8]
        n = seen[base] = seen.get(base, -1) + 1
        fid = base + (f"_{n}" if n else "")
        extra = {"axis": p.axis, "axis_origin": p.axis_origin, "radius": p.radius}
        faces.append(Face(id=fid, kind="other" if p.kind == "skin" else p.kind, area=p.area, center=p.middle, normal=p.normal, **{k: x for k, x in extra.items() if x is not None}))
        ranges.append((fid, a * 3, (b - a) * 3))

    # Aristas: los bordes de las caras exactas, no las costuras de la piel.
    ends = np.sort(np.vstack([t[:, [0, 1]], t[:, [1, 2]], t[:, [2, 0]]]), axis=1)
    who = np.tile(tags, 3)
    o = np.lexsort((ends[:, 1], ends[:, 0]))
    one, two = o[0::2], o[1::2]
    line = (who[one] != who[two]) & ~(skin[who[one]] & skin[who[two]])
    segments = v[ends[one[line]]].reshape(-1, 6)
    return MeshData(positions.astype(np.float32), normals, index.ravel().astype(np.uint32), segments.astype(np.float32), ranges), faces
