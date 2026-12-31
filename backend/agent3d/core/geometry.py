"""Geometría B-Rep inmutable, mallas por cara e identificadores estables.

Formato binario de malla A3DM (little endian), servido en /api/geometry/{id}/mesh:
    4 bytes  «A3DM»
    u32      versión (1)
    u32      longitud de la cabecera JSON, rellena con espacios a múltiplo de 4
    JSON     {vertices, indices, edges, faces: [[faceId, primerIndice, cantidad], ...]}
    f32[]    posiciones xyz (vertices*3)
    f32[]    normales  xyz (vertices*3)
    u32[]    índices (indices)
    f32[]    aristas: segmentos xyz-xyz (edges*6)
"""

from __future__ import annotations

import hashlib
import io
import json
import math
import struct
import threading
import time
import uuid
from dataclasses import dataclass
from typing import Any

import numpy as np
from build123d import Shape
from build123d.topology.utils import downcast
from nanocct.BinTools import BinTools, BinTools_FormatVersion
from nanocct.BRep import BRep_Builder, BRep_Tool
from nanocct.BRepAdaptor import BRepAdaptor_Curve
from nanocct.BRepGProp import BRepGProp
from nanocct.BRepLib import BRepLib_ToolTriangulatedShape
from nanocct.BRepMesh import BRepMesh_IncrementalMesh
from nanocct.BRepTools import BRepTools
from nanocct.GCPnts import GCPnts_TangentialDeflection
from nanocct.gp import gp_TrsfForm
from nanocct.GProp import GProp_GProps
from nanocct.TopAbs import TopAbs_Orientation
from nanocct.TopLoc import TopLoc_Location
from nanocct.TopoDS import TopoDS_Compound, TopoDS_Iterator, TopoDS_Shape

from .errors import A3DError, NotFound
from .models import Face, Geometry

QUALITY = {"draft": (0.004, 0.6), "normal": (0.0012, 0.3), "fine": (0.0003, 0.12)}
_KINDS = {
    "PLANE": "plane",
    "CYLINDER": "cylinder",
    "CONE": "cone",
    "SPHERE": "sphere",
    "TORUS": "torus",
    "BSPLINE": "bspline",
    "BEZIER": "bspline",
}


@dataclass
class MeshData:
    positions: np.ndarray  # (n, 3) float32
    normals: np.ndarray  # (n, 3) float32
    indices: np.ndarray  # (m*3,) uint32
    edges: np.ndarray  # (k, 6) float32
    faces: list[tuple[str, int, int]]  # id, primer índice, cantidad

    @property
    def triangles(self) -> np.ndarray:
        return self.indices.reshape(-1, 3)

    def encode(self) -> bytes:
        head = json.dumps(
            {
                "vertices": len(self.positions),
                "indices": len(self.indices),
                "edges": len(self.edges),
                "faces": self.faces,
            },
            separators=(",", ":"),
        ).encode()
        head += b" " * (-len(head) % 4)
        return b"".join(
            [
                b"A3DM",
                struct.pack("<II", 1, len(head)),
                head,
                self.positions.astype("<f4").tobytes(),
                self.normals.astype("<f4").tobytes(),
                self.indices.astype("<u4").tobytes(),
                self.edges.astype("<f4").tobytes(),
            ]
        )

    @staticmethod
    def decode(raw: bytes) -> MeshData:
        try:
            if raw[:4] != b"A3DM":
                raise ValueError("firma")
            version, size = struct.unpack_from("<II", raw, 4)
            if version != 1:
                raise ValueError("versión")
            head = json.loads(raw[12 : 12 + size])
            nv, ni, ne = head["vertices"], head["indices"], head["edges"]
            pos = 12 + size
            if min(nv, ni, ne) < 0 or len(raw) != pos + nv * 24 + ni * 4 + ne * 24:
                raise ValueError("tamaño")
            p = np.frombuffer(raw, "<f4", nv * 3, pos).reshape(-1, 3)
            n = np.frombuffer(raw, "<f4", nv * 3, pos + nv * 12).reshape(-1, 3)
            i = np.frombuffer(raw, "<u4", ni, pos + nv * 24)
            e = np.frombuffer(raw, "<f4", ne * 6, pos + nv * 24 + ni * 4).reshape(-1, 6)
            if ni and i.max() >= nv:
                raise ValueError("índices")
            return MeshData(p, n, i, e, [(str(a), int(b), int(c)) for a, b, c in head["faces"]])
        except (ValueError, KeyError, TypeError, struct.error) as exc:
            raise A3DError("mesh_invalid", "La malla guardada está dañada.", details=str(exc)) from exc


def _vec(v: Any) -> tuple[float, float, float]:
    return (float(v.X), float(v.Y), float(v.Z))


def _mass(solid: Any) -> tuple[float, tuple[float, float, float]]:
    """Volumen y centro de masa de un sólido, en un solo cálculo."""
    props = GProp_GProps()
    BRepGProp.VolumeProperties_s(solid.wrapped, props)
    c = props.CentreOfMass()
    return float(props.Mass()), (c.X(), c.Y(), c.Z())


def _describe_face(face: Any) -> dict[str, Any]:
    kind = _KINDS.get(face.geom_type.name, "other")
    out: dict[str, Any] = {"kind": kind, "area": float(face.area)}
    u0, u1, v0, v1 = BRepTools.UVBounds_s(face.wrapped)
    try:
        from build123d import CenterOf

        # En superficies curvas el centro de masa cae fuera: se usa un punto sobre la superficie.
        center = face.center(CenterOf.MASS) if kind == "plane" else face.position_at(0.5, 0.5)
        out["center"] = _vec(center)
        out["normal"] = _vec(face.normal_at(center))
    except Exception:
        out["center"] = _vec(face.bounding_box().center())
        out["normal"] = None
    if kind in ("cylinder", "cone", "torus", "sphere"):
        adaptor = face.geom_adaptor()
        try:
            surf = {
                "cylinder": lambda: adaptor.Cylinder(),
                "cone": lambda: adaptor.Cone(),
                "torus": lambda: adaptor.Torus(),
                "sphere": lambda: adaptor.Sphere(),
            }[kind]()
            loc = surf.Location()
            out["axis_origin"] = (loc.X(), loc.Y(), loc.Z())
            if kind != "sphere":
                d = surf.Axis().Direction()
                out["axis"] = (d.X(), d.Y(), d.Z())
            if kind in ("cylinder", "sphere"):
                out["radius"] = float(surf.Radius())
        except Exception:
            pass  # La cara sigue siendo seleccionable sin estos datos.
    return out


def _signature(d: dict[str, Any], scale: float) -> str:
    """Huella geométrica: la cara conserva el id si la pieza se reimporta sin tocarla."""
    step = max(scale * 1e-4, 1e-3)

    def r(x: float, s: float) -> int:
        return int(math.floor(x / s + 0.5))

    parts = [d["kind"], r(math.sqrt(max(d["area"], 0)), step)]
    parts += [r(c, step) for c in d["center"]]
    parts += [r(c, 1e-2) for c in (d.get("normal") or (0, 0, 0))]
    return hashlib.sha1(repr(parts).encode()).hexdigest()[:8]


def tight_box(shape: Shape) -> Any:
    """La caja justa de una forma, calculada una sola vez: es lo más lento de medirla. Vale mientras la forma sea la misma."""
    known = shape.__dict__.get("_a3d_box")
    if known is None or known[0] is not shape.wrapped:
        known = shape.__dict__["_a3d_box"] = (shape.wrapped, shape.bounding_box())
    return known[1]


def _face_table(shape: Shape, previous: list[Face] | None) -> list[Face]:
    faces = shape.faces()
    described = [_describe_face(f) for f in faces]
    if previous and len(previous) == len(described):
        # Al reabrir un proyecto se conservan los ids guardados; se emparejan por cercanía.
        old_c = np.array([f.center for f in previous])
        old_a = np.array([f.area for f in previous])
        free = np.ones(len(previous), bool)
        table = []
        for i, d in enumerate(described):
            cost = np.linalg.norm(old_c - np.array(d["center"]), axis=1)
            cost = cost + np.sqrt(np.abs(old_a - d["area"]))
            cost[~free] = np.inf
            j = i if free[i] and cost[i] <= cost.min() + 1e-6 else int(np.argmin(cost))
            free[j] = False
            table.append(Face(id=previous[j].id, **d))
        return table
    bb = tight_box(shape).size
    scale = max(bb.X, bb.Y, bb.Z, 1e-3)
    seen: dict[str, int] = {}
    table = []
    for d in described:
        base = _signature(d, scale)
        n = seen.get(base, 0)
        seen[base] = n + 1
        table.append(Face(id=f"f_{base}" + (f"_{n}" if n else ""), **d))
    return table


def _smooth_normals(p: np.ndarray, tri: np.ndarray) -> np.ndarray:
    n = np.zeros_like(p, dtype=np.float64)
    fn = np.cross(p[tri[:, 1]] - p[tri[:, 0]], p[tri[:, 2]] - p[tri[:, 0]])
    for i in range(3):
        n[:, i] = np.bincount(tri.T.ravel(), np.tile(fn[:, i], 3), len(p))
    length = np.linalg.norm(n, axis=1, keepdims=True)
    return (n / np.where(length < 1e-20, 1, length)).astype(np.float32)


def _exact_normals(face: Any, poly: Any, trsf: Any, p: np.ndarray, tri: np.ndarray) -> np.ndarray:
    """La dirección de la superficie de verdad en cada vértice. La media de los triángulos se tuerce hasta 27° en el borde de un canto redondeado,
    donde solo hay triángulos a un lado: con un acabado brillante, el reflejo salía dentado."""
    mean = _smooth_normals(p, tri)
    BRepLib_ToolTriangulatedShape.ComputeNormals_s(face, poly)
    if not poly.HasNormals():
        return mean
    n = np.array(poly.InternalNormals(), dtype=np.float32).reshape(-1, 3)
    if trsf.Form() != gp_TrsfForm.gp_Identity:
        n = n @ np.array([[trsf.Value(i, j) for j in range(1, 4)] for i in range(1, 4)], dtype=np.float32).T
    along = (n * mean).sum(1)
    if np.median(along) < 0:  # La cara mira al revés que su superficie
        n, along = -n, -along
    lost = ~(along > 0.5)  # La punta de un cono o un pliegue no tienen una dirección clara
    n[lost] = mean[lost]
    return n


def placed_nodes(poly: Any, trsf: Any) -> np.ndarray:
    """Los vértices de la malla de una cara, en su sitio. De una vez: punto a punto es lo más lento de sacar una malla."""
    p = np.array(poly.InternalNodes(), dtype=np.float64)
    if trsf.Form() == gp_TrsfForm.gp_Identity:
        return p
    m = np.array([[trsf.Value(i, j) for j in range(1, 5)] for i in range(1, 4)])
    return p @ m[:, :3].T + m[:, 3]


def tessellate(shape: Shape, faces: list[Face], quality: str = "normal", *, rough: bool = False) -> MeshData:
    rel, ang = QUALITY[quality]
    size = (shape.bounding_box(optimal=False) if rough else tight_box(shape)).size
    diag = max(math.sqrt(size.X**2 + size.Y**2 + size.Z**2), 1e-3)
    tol = max(diag * rel, 1e-4)
    BRepTools.Clean_s(shape.wrapped)
    BRepMesh_IncrementalMesh(shape.wrapped, tol, False, ang, True)
    ps, ns, idx, ranges = [], [], [], []
    offset = start = 0
    for meta, face in zip(faces, shape.faces(), strict=True):
        loc = TopLoc_Location()
        poly = BRep_Tool.Triangulation_s(face.wrapped, loc)
        if poly is None or poly.NbTriangles() == 0:
            ranges.append((meta.id, start, 0))
            continue
        trsf = loc.Transformation()
        p = placed_nodes(poly, trsf).astype(np.float32)
        tri = np.array(poly.InternalTriangles(), dtype=np.int64).reshape(-1, 3) - 1
        if face.wrapped.Orientation() == TopAbs_Orientation.TopAbs_REVERSED:
            tri = tri[:, [0, 2, 1]]
        ps.append(p)
        ns.append(_exact_normals(face.wrapped, poly, trsf, p, tri))
        idx.append((tri + offset).astype(np.uint32).ravel())
        ranges.append((meta.id, start, tri.size))
        offset += len(p)
        start += tri.size
    if not ps:
        raise A3DError("mesh_empty", "La geometría no produce ninguna superficie visible.")
    segs = []
    for edge in shape.edges():
        try:
            curve = BRepAdaptor_Curve(edge.wrapped)
            pts = GCPnts_TangentialDeflection(curve, ang, tol)
            line = np.array(
                [(q.X(), q.Y(), q.Z()) for q in (pts.Value(i) for i in range(1, pts.NbPoints() + 1))],
                dtype=np.float32,
            )
        except Exception:
            continue  # Aristas degeneradas (polos de esferas): no se dibujan.
        if len(line) > 1:
            segs.append(np.hstack([line[:-1], line[1:]]))
    return MeshData(
        np.vstack(ps),
        np.vstack(ns),
        np.concatenate(idx),
        np.vstack(segs) if segs else np.zeros((0, 6), np.float32),
        ranges,
    )


def write_shapes(shapes: list[Any]) -> bytes:
    """Formas del núcleo (`.wrapped`) juntas y exactas, sin su malla. Lo que compartían entre ellas lo siguen compartiendo al leerlas."""
    builder, whole = BRep_Builder(), TopoDS_Compound()
    builder.MakeCompound(whole)
    for s in shapes:
        builder.Add(whole, s)
    return bytes(BinTools.Write_s(whole, False, False, BinTools_FormatVersion.BinTools_FormatVersion_VERSION_4))


def read_shapes(raw: bytes) -> list[Any]:
    whole, out = TopoDS_Shape(), []
    BinTools.Read_s(whole, io.BytesIO(raw))
    it = TopoDS_Iterator(whole)
    while it.More():
        s = it.Value()  # Siempre el mismo objeto: hay que quedarse con una copia
        out.append(downcast(s.Oriented(s.Orientation())))
        it.Next()
    return out


def prepare(shape: Shape) -> None:
    """Mide una forma y saca su malla antes de registrarla, donde se haya hecho. `GeometryStore.add` lo aprovecha."""
    table = _face_table(shape, None)
    if table:
        shape.__dict__["_a3d_ready"] = (shape.wrapped, {"faces": table, "masses": [_mass(s) for s in shape.solids()], "area": float(shape.area), "mesh": tessellate(shape, table)})
        BRepTools.Clean_s(shape.wrapped)  # La malla ya va aparte


class GeometryStore:
    """Formas y mallas por id de geometría. Las formas nunca se modifican una vez añadidas."""

    _MESH_MAX_BYTES = 96 * 1024 * 1024  # 96 MB LRU para mallas teseladas (se pueden reteselar desde _shapes)

    def __init__(self) -> None:
        from collections import OrderedDict
        self._mine = uuid.uuid4().hex  # Con qué almacén se registró una forma: no se guarda el almacén, que lo mantendría vivo
        self._shapes: dict[str, Shape] = {}
        self._meta: dict[str, Geometry] = {}
        self._meshes: OrderedDict[tuple[str, str], MeshData] = OrderedDict()
        self._mesh_bytes = 0
        self._raw: dict[str, MeshData] = {}  # Geometrías que solo existen como malla
        self._lock = threading.RLock()
        self._seen: dict[str, float] = {}  # Cuándo se usó cada una por última vez

    @staticmethod
    def _mesh_size(m: MeshData) -> int:
        return int(m.positions.nbytes + m.normals.nbytes + m.indices.nbytes + m.edges.nbytes)

    def _store_mesh(self, key: tuple[str, str], mesh: MeshData) -> None:
        old = self._meshes.pop(key, None)
        if old is not None:
            self._mesh_bytes -= self._mesh_size(old)
        self._meshes[key] = mesh
        self._mesh_bytes += self._mesh_size(mesh)
        while self._mesh_bytes > self._MESH_MAX_BYTES and len(self._meshes) > 1:
            _, evicted = self._meshes.popitem(last=False)
            self._mesh_bytes -= self._mesh_size(evicted)

    def add(self, shape: Shape, name: str = "", *, meta: Geometry | None = None) -> Geometry:
        """Registra una forma en sus coordenadas locales. `meta` conserva ids al reabrir."""
        with self._lock:
            # La misma forma vuelve en cada cambio de un conjunto, una por pieza que sigue igual: ya se sabe cuál es.
            kept = shape.__dict__.get("_a3d_geometry")
            if meta is None and kept is not None and kept[0] is shape.wrapped and kept[2] == self._mine and kept[1] in self._meta:
                self._seen[kept[1]] = time.monotonic()
                return self._meta[kept[1]]
            ready = shape.__dict__.get("_a3d_ready") if meta is None else None
            ready = ready[1] if ready is not None and ready[0] is shape.wrapped else None
            table = ready["faces"] if ready else _face_table(shape, meta.faces if meta else None)
            if not table:
                raise A3DError(
                    "geometry_empty",
                    f"«{name or 'sin nombre'}» no contiene caras.",
                    hint="Comprueba que el STEP incluya sólidos o superficies, no solo curvas.",
                )
            box = tight_box(shape)
            masses = ready["masses"] if ready else [_mass(s) for s in shape.solids()]
            volume = float(sum(v for v, _ in masses))
            if masses and volume > 0:
                com = tuple(sum(c[k] * v for v, c in masses) / volume for k in range(3))
            else:
                com = _vec(box.center())
            better = shape.__dict__.get("_a3d_volume")  # Quien la hizo ya la midió con más cuidado: con caras de spline, el cálculo rápido se aparta
            if better is not None and better[0] is shape.wrapped and volume > 0:
                volume = better[1]
            if meta:
                gid = meta.id
            else:
                key = repr([(f.id, round(f.area, 3)) for f in table]).encode()
                gid = "g_" + hashlib.sha1(key).hexdigest()[:10]
                area = ready["area"] if ready else float(shape.area)
                # Medido queda: si se guarda en disco o vuelve con otro objeto, no se repite. La malla no, que ocupa.
                mesh = ready.get("mesh") if ready else None
                shape.__dict__["_a3d_ready"] = (shape.wrapped, {"faces": table, "masses": masses, "area": area})
                shape.__dict__["_a3d_geometry"] = (shape.wrapped, gid, self._mine)
                if gid in self._meta:
                    self._seen[gid] = time.monotonic()
                    return self._meta[gid]
            geometry = Geometry(
                id=gid,
                name=meta.name if meta else name,
                bbox_min=_vec(box.min),
                bbox_max=_vec(box.max),
                volume=max(volume, 0.0),
                area=float(shape.area) if meta else area,
                center_of_mass=com,  # type: ignore[arg-type]
                solids=len(masses),
                faces=table,
            )
            self._shapes[gid] = shape
            shape.__dict__["_a3d_geometry"] = (shape.wrapped, gid, self._mine)
            self._seen[gid] = time.monotonic()
            self._meta[gid] = geometry
            if not meta and mesh is not None:
                self._store_mesh((gid, "normal"), mesh)
            geometry.triangles = len(self.mesh(gid).triangles)
            return geometry

    def restore(self, shape: Shape, meta: Geometry, mesh: MeshData) -> Geometry:
        """Pone en su sitio una geometría que ya se midió en este equipo. Solo para lo que guardó `pack`."""
        with self._lock:
            self._shapes[meta.id], self._meta[meta.id] = shape, meta
            shape.__dict__["_a3d_geometry"] = (shape.wrapped, meta.id, self._mine)
            self._seen[meta.id] = time.monotonic()
            self._store_mesh((meta.id, "normal"), mesh)
            return meta

    def pack(self, ids: list[str]) -> bytes:
        """Formas exactas, medidas y mallas, para `unpack`: leerlas así es muchas veces más rápido que leer un STEP y volver a medir."""
        shapes = write_shapes([self.shape(g).wrapped for g in ids])
        parts = [json.dumps([self.meta(g).model_dump(mode="json") for g in ids]).encode(), shapes, *(self.mesh(g).encode() for g in ids)]
        return struct.pack(f"<I{len(parts)}Q", len(parts), *map(len, parts)) + b"".join(parts)

    def unpack(self, raw: bytes) -> dict[str, Geometry]:
        count = struct.unpack_from("<I", raw)[0]
        at, parts = 4 + 8 * count, []
        for size in struct.unpack_from(f"<{count}Q", raw, 4):
            parts.append(raw[at:at + size])
            at += size
        metas = [Geometry.model_validate(g) for g in json.loads(parts[0])]
        shapes = [Shape.cast(s) for s in read_shapes(parts[1])]
        return {m.id: self.restore(s, m, MeshData.decode(b)) for m, s, b in zip(metas, shapes, parts[2:], strict=True)}

    def glimpse(self, shape: Shape) -> tuple[MeshData, list[float]]:
        """Malla ligera y medidas de una forma que solo se va a mirar un momento: no se guarda ni tiene id."""
        with self._lock:
            blank = [Face(id=str(i), kind="other", area=0, center=(0, 0, 0)) for i in range(len(shape.faces()))]
            mesh = tessellate(shape, blank, "normal", rough=True)
            return mesh, [round(float(v), 2) for v in np.ptp(mesh.positions, axis=0)]

    def add_mesh(self, mesh: MeshData, name: str = "", *, faces: list[Face] | None = None, closed: bool = True,
                 issues: list[str] | None = None, meta: Geometry | None = None) -> Geometry:
        """Registra una malla importada (STL, 3MF). No tiene B-Rep: `shape` la rechaza y `mesh` devuelve siempre la misma.

        `mesh.faces` son las zonas detectadas y `faces` su descripción, con los mismos ids y en el mismo orden.
        """
        with self._lock:
            if not len(mesh.indices):
                raise A3DError("mesh_empty", "La geometría no produce ninguna superficie visible.")
            if meta:
                geometry = meta.model_copy()
            else:
                gid = "g_" + hashlib.sha1(mesh.positions.astype("<f4").tobytes() + mesh.indices.astype("<u4").tobytes()).hexdigest()[:10]
                if gid in self._meta:
                    self._seen[gid] = time.monotonic()
                    return self._meta[gid]
                if [f.id for f in faces or []] != [f[0] for f in mesh.faces]:
                    raise ValueError("`faces` y `mesh.faces` deben describir las mismas zonas")
                tri = mesh.positions[mesh.triangles].astype(float)
                cross = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
                low, high = mesh.positions.min(axis=0), mesh.positions.max(axis=0)
                v = np.einsum("ij,ij->i", tri[:, 0] - low, np.cross(tri[:, 1] - low, tri[:, 2] - low)) / 6
                volume = float(v.sum()) if closed else 0.0
                com = (low + high) / 2
                if volume > 0:
                    com = low + ((tri - low).sum(axis=1) / 4 * v[:, None]).sum(axis=0) / volume
                geometry = Geometry(id=gid, name=name, bbox_min=tuple(low.tolist()), bbox_max=tuple(high.tolist()), volume=max(volume, 0.0),
                                    area=float(np.linalg.norm(cross, axis=1).sum() / 2), center_of_mass=tuple(com.tolist()),
                                    solids=1 if volume > 0 else 0, triangles=len(tri), faces=faces or [], source="mesh", closed=closed,
                                    issues=issues or [])
            self._meta[geometry.id] = geometry
            self._seen[geometry.id] = time.monotonic()
            self._raw[geometry.id] = mesh
            return geometry

    def shape(self, gid: str) -> Shape:
        if gid in self._raw:
            raise A3DError("brep_missing", f"«{self._meta[gid].name or gid}» es una malla: no tiene superficies exactas.",
                           hint="Para esta operación importa la pieza en STEP.", details={"geometry": gid})
        if gid not in self._shapes:
            raise NotFound("geometry", gid)
        self._seen[gid] = time.monotonic()
        return self._shapes[gid]

    def meta(self, gid: str) -> Geometry:
        if gid not in self._meta:
            raise NotFound("geometry", gid)
        self._seen[gid] = time.monotonic()
        return self._meta[gid]

    def mesh(self, gid: str, quality: str = "normal") -> MeshData:
        if quality not in QUALITY:
            raise A3DError("quality_invalid", f"Calidad desconocida: {quality}.", hint="draft, normal o fine")
        if gid in self._raw:
            return self._raw[gid]
        with self._lock:
            key = (gid, quality)
            if key in self._meshes:
                self._meshes.move_to_end(key)
                return self._meshes[key]
            m = tessellate(self.shape(gid), self.meta(gid).faces, quality)
            self._store_mesh(key, m)
            return m

    def put_mesh(self, gid: str, mesh: MeshData, quality: str = "normal") -> None:
        with self._lock:
            self._store_mesh((gid, quality), mesh)

    def sweep(self, keep: set[str], idle: float = 600.0) -> int:
        """Suelta las formas que ya no usa nadie. Las tocadas hace poco se quedan: puede haber un cálculo a medias con ellas."""
        now = time.monotonic()
        with self._lock:
            gone = {g for g in self._meta if g not in keep and now - self._seen.get(g, 0.0) >= idle}
            for table in (self._meta, self._shapes, self._raw, self._seen):
                for g in gone:
                    table.pop(g, None)  # type: ignore[attr-defined]
            for key in [k for k in self._meshes if k[0] in gone]:
                evicted = self._meshes.pop(key)
                self._mesh_bytes -= self._mesh_size(evicted)
        return len(gone)

    def has(self, gid: str) -> bool:
        return gid in self._meta

    def ids(self) -> list[str]:
        return [*self._shapes, *self._raw]
