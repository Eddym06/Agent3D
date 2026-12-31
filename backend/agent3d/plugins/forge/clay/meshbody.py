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
from build123d import Shape
from manifold3d import Error, Manifold, Mesh64
from nanocct.BRep import BRep_Tool
from nanocct.BRepBuilderAPI import BRepBuilderAPI_Copy
from nanocct.BRepMesh import BRepMesh_IncrementalMesh
from nanocct.BRepTools import BRepTools
from nanocct.TopAbs import TopAbs_Orientation
from nanocct.TopLoc import TopLoc_Location

from ....core.geometry import MeshData, _describe_face, _smooth_normals, placed_nodes
from ....core.models import Face
from ..body import Body, Root
from ..evaluate import Wrong

# Las formas exactas se apartan de su superficie, como mucho, esto (mm) y esto (radianes entre dos facetas).
CHORD, ANGLE = 0.002, 0.05
# Dos superficies que se tocan, trianguladas por separado, se cruzan en una lámina así de fina: es contacto, no un choque.
TOUCH = 3 * CHORD


class Corner(np.ndarray):
    """Una esquina de una caja: se usa como lista de números o con X, Y y Z, como en las formas exactas."""

    def __new__(cls, spot: Any) -> Corner:
        return np.asarray(spot, float).view(cls)

    X, Y, Z = (property(lambda self, i=i: float(self[i])) for i in range(3))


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
    low: tuple[float, ...] = (0, 0, 0)
    high: tuple[float, ...] = (0, 0, 0)

    def bounding_box(self, **_: Any) -> Any:
        return SimpleNamespace(min=Corner(self.low), max=Corner(self.high))

    @property
    def axis_of_rotation(self) -> Any:
        if self.axis is None or self.axis_origin is None:
            raise Wrong("esa cara no tiene eje.", "Usa una cara plana o la pared de un cilindro.")
        return SimpleNamespace(position=self.axis_origin, direction=self.axis)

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

    def __getstate__(self) -> dict[str, Any]:
        return {"arrays": self.arrays, "tags": self.tags, "patches": self.patches, "info": self.info}

    def __setstate__(self, kept: dict[str, Any]) -> None:
        """Vuelve del disco o de otro proceso con los triángulos en el mismo orden, que es el de sus zonas y el de su id."""
        self.__dict__.update(kept)
        v, t = kept["arrays"]
        self.manifold = Manifold(Mesh64(vert_properties=np.ascontiguousarray(v), tri_verts=np.ascontiguousarray(t, np.uint64), face_id=self.tags.astype(np.uint64)))
        if self.manifold.status() != Error.NoError:
            raise ValueError("la malla guardada no es un sólido")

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
        return SimpleNamespace(min=Corner(v.min(axis=0)), max=Corner(v.max(axis=0)))

    def zone(self, face: Patch) -> tuple[np.ndarray, np.ndarray]:
        """Los vértices y los triángulos de una cara."""
        v, t = self.arrays
        mine = t[self.tags == next(i for i, p in enumerate(self.patches) if p is face)]
        used, index = np.unique(mine, return_inverse=True)
        return v[used], index.reshape(-1, 3)

    def mirrored(self, side: int) -> MeshShape:
        """La misma pieza al otro lado de x = 0, y = 0 o z = 0. Las caras y los triángulos salen en el mismo orden."""
        sign = np.ones(3)
        sign[side] = -1.0
        v, tri = self.arrays
        out = Manifold(Mesh64(vert_properties=np.ascontiguousarray(v * sign), tri_verts=np.ascontiguousarray(tri[:, ::-1], np.uint64), face_id=self.tags.astype(np.uint64)))

        def turn(q: Any) -> tuple[float, ...]:
            return tuple(float(x) for x in np.array(q, float) * sign)

        patches = []
        for p in self.patches:
            a, b = np.array(p.low, float) * sign, np.array(p.high, float) * sign
            patches.append(replace(p, middle=turn(p.middle), normal=turn(p.normal), axis=turn(p.axis) if p.axis else None, axis_origin=turn(p.axis_origin) if p.axis_origin else None,
                                   low=tuple(np.minimum(a, b)), high=tuple(np.maximum(a, b))))
        return MeshShape(out, np.asarray(out.to_mesh64().face_id, np.int64), patches, dict(self.info))

    def moved(self, place: Any) -> MeshShape:
        """La misma pieza en otro sitio, como `Shape.moved`. Las caras salen en el mismo orden."""
        t = place.wrapped.Transformation()
        m = np.array([[t.Value(i, j) for j in range(1, 5)] for i in range(1, 4)])
        r, spot = m[:, :3], m[:, 3]
        v, tri = self.arrays
        out = Manifold(Mesh64(vert_properties=np.ascontiguousarray(v @ r.T + spot), tri_verts=np.ascontiguousarray(tri, np.uint64), face_id=self.tags.astype(np.uint64)))
        turn, put = lambda q: tuple(float(x) for x in r @ q), lambda q: tuple(float(x) for x in r @ q + spot)
        patches = []
        for p in self.patches:
            corners = np.array([(x, y, z) for x in (p.low[0], p.high[0]) for y in (p.low[1], p.high[1]) for z in (p.low[2], p.high[2])]) @ r.T + spot
            patches.append(replace(p, middle=put(p.middle), normal=turn(p.normal), axis=turn(p.axis) if p.axis else None, axis_origin=put(p.axis_origin) if p.axis_origin else None,
                                   low=tuple(corners.min(axis=0)), high=tuple(corners.max(axis=0))))
        return MeshShape(out, np.asarray(out.to_mesh64().face_id, np.int64), patches, self.info)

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
        ends = v[mine].reshape(-1, 3)
        out.append(replace(p, area=total, low=tuple(float(x) for x in ends.min(axis=0)), high=tuple(float(x) for x in ends.max(axis=0)), middle=tuple(float(x) for x in mean), normal=tuple(float(x) for x in n)))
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
    # Sobre una copia: la pieza puede ser de otro (una comprada, la de al lado en un conjunto) y no se le toca su malla.
    copy = Shape.cast(BRepBuilderAPI_Copy(body.shape.wrapped, False, False).Shape())
    BRepTools.Clean_s(copy.wrapped)
    BRepMesh_IncrementalMesh(copy.wrapped, CHORD, False, ANGLE, True)
    points, triangles, tags, patches, faces = [], [], [], [], body.shape.faces()
    offset = 0
    for i, face in enumerate(copy.faces()):
        loc = TopLoc_Location()
        poly = BRep_Tool.Triangulation_s(face.wrapped, loc)
        if poly is None:
            raise Wrong("esa forma no se pudo triangular.")
        t = loc.Transformation()
        p = placed_nodes(poly, t)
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


def shared(body: Body) -> list[Manifold]:
    """Los trozos que de verdad comparten dos piezas cuando alguna es de malla, sin las láminas de dos caras que solo se tocan."""
    return [x for x in body.shape.manifold.decompose() if x.volume() > 1e-4 and 2 * x.volume() / max(x.surface_area(), 1e-12) > TOUCH]


class Gathered:
    """Varias piezas puestas juntas cuando alguna es de malla: lo que se pregunta a un conjunto entero."""

    manifold = None  # No hay un sólido único

    def __init__(self, shapes: list[Any]) -> None:
        self.shapes = shapes

    def faces(self) -> list[Any]:
        return [f for x in self.shapes for f in x.faces()]

    def solids(self) -> list[Any]:
        return [y for x in self.shapes for y in x.solids()]

    @property
    def volume(self) -> float:
        return float(sum(x.volume for x in self.shapes))

    @property
    def area(self) -> float:
        return float(sum(x.area for x in self.shapes))

    def bounding_box(self, *_: Any, **how: Any) -> Any:
        boxes = [x.bounding_box(**how) for x in self.shapes]
        return SimpleNamespace(min=Corner(np.min([[*b.min] for b in boxes], axis=0)), max=Corner(np.max([[*b.max] for b in boxes], axis=0)))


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
