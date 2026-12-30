"""Exportar modelos STL y 3MF: piezas en mm, una por archivo o todas juntas, mallas cerradas o avisadas."""

from __future__ import annotations

import io
import re
import struct
import zipfile
from typing import Any, Literal
from xml.sax.saxutils import escape, quoteattr

import numpy as np
from pydantic import Field
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
from scipy.spatial import cKDTree

from ...core.bus import Context, Params, command
from ...core.errors import A3DError
from ...core.models import Document, Part, Pose
from ..importer.mesh_check import edges_of
from ..motion.kinematics import pose_matrix
from .files import file_info, write_unique

DEFAULT_TOLERANCE = 0.05  # mm: cota de la cuerda; bien para una boquilla de 0,4 mm
ANGLE = 0.2  # rad
NS = "http://schemas.microsoft.com/3dmanufacturing/core/2015/02"
DEFAULT_COLOR = "#b8bec4"


class ModelParams(Params):
    format: Literal["stl", "3mf"] = Field("3mf", description="En mm")
    parts: list[str] = Field([], description="Piezas")
    in_place: bool = Field(True, description="montaje (true) o ejes propios (false)")
    on_bed: bool = Field(False, description="Listas para imprimir: tumbadas como dice print.orient y apoyadas en z = 0")
    merge: bool = Field(False, description="STL: juntas (true) o una por archivo (false)")
    name: str | None = Field(None, description="Nombre del archivo")
    tolerance_mm: float = Field(DEFAULT_TOLERANCE, ge=0.001, le=5, description="0,05 para imprimir")


@command("export.model", "Exportar STL o 3MF", kind="control", blocking=True, targets=lambda p: p.parts,
         examples=[{"format": "3mf"}, {"format": "stl", "parts": ["p_1a2b3c4d"], "merge": True}, {"format": "stl", "on_bed": True}])
def export_model(ctx: Context, p: ModelParams) -> dict[str, Any]:
    """Exporta piezas a STL o 3MF en mm, sin pisar archivos.

    3MF guarda nombres, colores y unidad; STL no: di a quien lo use que va en mm. Para imprimir, `on_bed`. Una malla abierta se avisa y se escribe igual. Mira
    `skipped`. `volume_mm3` es el de la malla y `volume_model_mm3` el exacto."""
    if p.format == "3mf" and p.merge:
        raise A3DError("params_conflict", "El 3MF siempre va en un solo archivo; `merge` solo vale para STL.", status=422,
                       hint="Quita `merge` o pide format=\"stl\".")
    for pid in p.parts:
        ctx.part(pid)
    chosen = [ctx.doc.parts[pid] for pid in dict.fromkeys(p.parts)] or list(ctx.doc.parts.values())
    if not chosen:
        raise A3DError("nothing_to_export", "No hay piezas que exportar.", status=422, hint="Abre un proyecto o importa un STEP, STL o 3MF.")
    folder = ctx.app.home / "exportes"
    extracted: dict[str, dict[str, Any] | A3DError] = {}
    ready: list[tuple[Part, dict[str, Any]]] = []
    skipped: list[dict[str, str]] = []
    warnings: list[str] = []
    open_mesh = False
    for part in chosen:
        if part.geometry not in ctx.doc.geometries:
            skipped.append({"part": part.id, "name": part.name, "reason": "Su geometría ya no está en el proyecto."})
            continue
        if part.geometry not in extracted:
            try:
                extracted[part.geometry] = _mesh_of(ctx, part.geometry, p.tolerance_mm)
            except A3DError as exc:
                extracted[part.geometry] = exc
        got = extracted[part.geometry]
        if isinstance(got, A3DError):
            skipped.append({"part": part.id, "name": part.name, "reason": got.message})
            continue
        if not got["closed"]:
            open_mesh = True
            if got["open_edges"]:
                warnings.append(f"«{part.name}» es una malla abierta ({got['open_edges']} aristas sueltas): se exporta igual, pero no encierra volumen.")
            else:
                warnings.append(f"«{part.name}» tiene {got['crowded']} aristas compartidas por más de dos caras: se exporta igual, pero no es una malla cerrada limpia.")
        elif got["mesh_volume"] < 0 and got["volume"] > 0:
            warnings.append(f"«{part.name}» tiene las caras hacia dentro: el volumen de la malla sale negativo.")
        ready.append((part, got))
    if not ready:
        details = {"skipped": skipped}
        raise A3DError("nothing_to_export", "Ninguna pieza elegida se pudo convertir en malla.", status=422,
                       hint="Revisa `skipped`: la geometría falta o no se puede mallar. Exporta un STEP o prueba otra tolerancia.", details=details)
    alone = p.format == "stl" and not p.merge
    tied = _tied(ctx, [part.id for part, _ in ready]) if p.on_bed else []
    if tied and p.format == "3mf":
        warnings.append("Hay piezas que se imprimen montadas: algunos laminadores separan las de un 3MF. En STL van juntas en un solo archivo.")
    if p.on_bed:
        poses = _on_bed(ctx, [part.id for part, _ in ready], alone)
        chosen_pose = ctx.doc.ext.get("print", {}).get("quat", {})
        warnings += [f"«{part.name}» no tiene postura de impresión elegida: va como en el montaje. Elígela con print.orient." for part, _ in ready if part.id not in chosen_pose]
    else:
        poses = {part.id: part.home if p.in_place else Pose() for part, _ in ready}
    base = p.name or (ready[0][0].name if len(ready) == 1 else ctx.doc.name)
    files: list[dict[str, Any]] = []
    if p.format == "stl":
        groups: list[list[tuple[Part, dict[str, Any]]]] = _apart(ready, tied) if alone else [ready]
        for group in groups:
            vertices, triangles = [], []
            offset = 0
            for part, got in group:
                m = pose_matrix(poses[part.id])
                v = got["vertices"] @ m[:3, :3].T + m[:3, 3]
                vertices.append(v)
                triangles.append(got["triangles"] + offset)
                offset += len(v)
            data = _stl_bytes(np.vstack(vertices), np.vstack(triangles))
            stem = base if len(groups) == 1 else (group[0][0].name if p.name is None else f"{base} - {group[0][0].name}")
            path = write_unique(folder, stem, ".stl", data)
            files.append(_file_row(path, group, poses))
    else:
        data = _3mf_bytes(ctx.doc, ready, poses)
        path = write_unique(folder, base, ".3mf", data)
        files.append(_file_row(path, ready, poses))
    unique = len({part.geometry for part, _ in ready})
    totals = _totals(ready, files, p.tolerance_mm, open_mesh, unique)
    out: dict[str, Any] = {"format": p.format, "unit": "mm", "tolerance_mm": p.tolerance_mm, "parts": len(ready),
                           "files": files, "skipped": skipped, "warnings": warnings, **totals}
    if len(files) == 1:
        out |= {k: files[0][k] for k in ("file", "url", "bytes")}
    return out


def _tied(ctx: Context, ids: list[str]) -> list[list[str]]:
    """Los mecanismos que se imprimen ya montados (print.together)."""
    from ..print import together

    return [g["parts"] for g in together.groups(ctx.doc, ids)]


def _apart(ready: list[tuple[Part, dict[str, Any]]], tied: list[list[str]]) -> list[list[tuple[Part, dict[str, Any]]]]:
    """Un archivo por pieza, salvo las que se imprimen montadas, que van en el mismo."""
    whole = {pid: n for n, g in enumerate(tied) for pid in g}
    out: dict[Any, list[tuple[Part, dict[str, Any]]]] = {}
    for item in ready:
        out.setdefault(whole.get(item[0].id, item[0].id), []).append(item)
    return list(out.values())


def _on_bed(ctx: Context, ids: list[str], alone: bool) -> dict[str, Pose]:
    """Dónde va cada pieza sobre la cama: cada una centrada en su archivo, o repartidas si comparten uno."""
    from ..print import LayoutParams, layout

    out: dict[str, Pose] = {}
    tied = _tied(ctx, ids)
    for group in [*tied, *([pid] for pid in ids if not any(pid in g for g in tied))] if alone else [ids]:
        out |= {pid: Pose(**pose) for pid, pose in layout(ctx, LayoutParams(parts=group))["poses"].items()}
    return out


def _totals(ready: list[tuple[Part, dict[str, Any]]], files: list[dict[str, Any]], tolerance: float, open_mesh: bool, unique: int) -> dict[str, Any]:
    volumes = [got["mesh_volume"] for _, got in ready if got["closed"]]
    all_brep = all(got["source"] == "brep" for _, got in ready)
    low = np.min([f["bounds"][0] for f in files], axis=0)
    high = np.max([f["bounds"][1] for f in files], axis=0)
    out: dict[str, Any] = {"triangles": sum(f["triangles"] for f in files), "closed": not open_mesh,
                           "bounds": {"min": [round(float(v), 4) + 0.0 for v in low], "max": [round(float(v), 4) + 0.0 for v in high]},
                           "size_mm": [round(float(v), 4) + 0.0 for v in high - low], "geometries": unique}
    if not open_mesh and volumes:
        out["volume_mm3"] = round(float(sum(volumes)), 3)
    if not open_mesh and all_brep and len(volumes) == len(ready):
        exact = float(sum(got["volume"] for _, got in ready))
        out["volume_model_mm3"] = round(exact, 3)
        out["volume_error_mm3"] = round(out["volume_mm3"] - exact, 3)
    if all_brep:
        out["note"] = (f"Malla en milímetros con tolerancia {tolerance:g} mm: las superficies curvas se aproximan como mucho a esa cota"
                       + (f"; el volumen de la malla menos el exacto es {out['volume_error_mm3']:g} mm³." if "volume_error_mm3" in out else "."))
    else:
        out["note"] = (f"Malla en milímetros. Las piezas que vienen de STEP se mallan con tolerancia {tolerance:g} mm; "
                       "las que vienen de malla se exportan con su malla guardada, sin volver a mallar.")
    return out


def _file_row(path: Any, group: list[tuple[Part, dict[str, Any]]], poses: dict[str, Pose]) -> dict[str, Any]:
    m = [pose_matrix(poses[part.id]) for part, _ in group]
    boxes = []
    for (_, got), x in zip(group, m, strict=True):
        v = got["vertices"] @ x[:3, :3].T + x[:3, 3]
        boxes.append((v.min(axis=0), v.max(axis=0)))
    low = np.min([b[0] for b in boxes], axis=0)
    high = np.max([b[1] for b in boxes], axis=0)
    return {**file_info(path), "parts": [part.id for part, _ in group], "names": [part.name for part, _ in group],
            "triangles": sum(len(got["triangles"]) for _, got in group), "closed": all(got["closed"] for _, got in group),
            "bounds": [[round(float(v), 4) + 0.0 for v in low], [round(float(v), 4) + 0.0 for v in high]],
            "size_mm": [round(float(v), 4) + 0.0 for v in high - low]}


def _mesh_of(ctx: Context, gid: str, tolerance_mm: float) -> dict[str, Any]:
    meta = ctx.geometry.meta(gid)
    if meta.source == "mesh":
        data = ctx.geometry.mesh(gid)
        pos = data.positions.astype(float)
        tri = data.indices.reshape(-1, 3).astype(np.int64)
        source = "mesh"
    else:
        pos, tri = _brep_mesh(ctx, gid, tolerance_mm)
        source = "brep"
    pos, tri = _weld(pos, tri, max(1e-6, min(tolerance_mm * 1e-3, 1e-3)))
    if not len(tri):
        raise A3DError("mesh_empty", f"«{meta.name or gid}» no produce ningún triángulo.", status=422, hint="Prueba con otra tolerancia o revisa la geometría.")
    e = edges_of(tri)
    open_edges = int((e.count == 1).sum())
    crowded = int((e.count > 2).sum())
    closed = open_edges == 0 and crowded == 0
    a, b, c = pos[tri[:, 0]], pos[tri[:, 1]], pos[tri[:, 2]]
    volume = float(np.einsum("ij,ij->i", a, np.cross(b, c)).sum() / 6.0)
    return {"vertices": pos, "triangles": tri, "closed": closed, "open_edges": open_edges, "crowded": crowded,
            "mesh_volume": volume, "volume": float(meta.volume), "source": source}


def _brep_mesh(ctx: Context, gid: str, tolerance_mm: float) -> tuple[np.ndarray, np.ndarray]:
    """Malla de una copia: la forma del proyecto la puede estar usando otro a la vez y OpenCascade guarda la malla dentro de ella."""
    from build123d import Shape
    from nanocct.BRep import BRep_Tool
    from nanocct.BRepBuilderAPI import BRepBuilderAPI_Copy
    from nanocct.BRepMesh import BRepMesh_IncrementalMesh
    from nanocct.TopAbs import TopAbs_Orientation
    from nanocct.TopLoc import TopLoc_Location

    with ctx.geometry._lock:
        shape = Shape.cast(BRepBuilderAPI_Copy(ctx.geometry.shape(gid).wrapped, True, False).Shape())
    BRepMesh_IncrementalMesh(shape.wrapped, float(tolerance_mm), False, ANGLE, True)
    all_vertices: list[np.ndarray] = []
    all_triangles: list[np.ndarray] = []
    offset = 0
    for face in shape.faces():
        location = TopLoc_Location()
        poly = BRep_Tool.Triangulation_s(face.wrapped, location)
        if poly is None or poly.NbTriangles() == 0:
            continue
        trsf = location.Transformation()
        vertices = np.array([(q.X(), q.Y(), q.Z()) for q in (poly.Node(i).Transformed(trsf) for i in range(1, poly.NbNodes() + 1))], float)
        triangles = np.array(poly.InternalTriangles(), dtype=np.int64).reshape(-1, 3) - 1
        if face.wrapped.Orientation() == TopAbs_Orientation.TopAbs_REVERSED:
            triangles = triangles[:, [0, 2, 1]]
        all_vertices.append(vertices)
        all_triangles.append(triangles + offset)
        offset += len(vertices)
    if not all_triangles:
        return np.zeros((0, 3)), np.zeros((0, 3), np.int64)
    return np.vstack(all_vertices), np.vstack(all_triangles)


def _weld(vertices: np.ndarray, triangles: np.ndarray, eps: float) -> tuple[np.ndarray, np.ndarray]:
    """Une vértices casi idénticos (los de las aristas compartidas tras el mallado) para que la malla cierre."""
    n = len(vertices)
    if not n:
        return vertices, triangles
    pairs = cKDTree(vertices).query_pairs(eps, output_type="ndarray")
    if len(pairs):
        graph = coo_matrix((np.ones(len(pairs), np.int8), (pairs[:, 0], pairs[:, 1])), shape=(n, n))
        _, labels = connected_components(graph, directed=False)
        first = np.full(int(labels.max()) + 1, n, np.int64)
        np.minimum.at(first, labels, np.arange(n))
        merged = vertices[first]
        triangles = labels[triangles]
    else:
        merged = vertices
    good = (triangles[:, 0] != triangles[:, 1]) & (triangles[:, 1] != triangles[:, 2]) & (triangles[:, 0] != triangles[:, 2])
    triangles = triangles[good]
    if not len(triangles):
        return merged, np.zeros((0, 3), np.int64)
    used, index = np.unique(triangles, return_inverse=True)
    return merged[used], index.reshape(-1, 3).astype(np.int64)


def _stl_bytes(vertices: np.ndarray, triangles: np.ndarray) -> bytes:
    tri = vertices[triangles]
    cross = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    size = np.linalg.norm(cross, axis=1, keepdims=True)
    normals = cross / np.where(size > 0, size, 1.0)
    record = np.zeros(len(triangles), dtype=np.dtype([("normal", "<f4", 3), ("vertices", "<f4", (3, 3)), ("attr", "<u2")]))
    record["normal"] = normals.astype("<f4")
    record["vertices"] = tri.astype("<f4")
    header = b"Agent3D UNITS=mm".ljust(80, b" ")
    return header + struct.pack("<I", len(triangles)) + record.tobytes()


def _color_of(doc: Document, part: Part) -> str:
    material = doc.materials.get(part.material) if part.material else None
    color = (part.color or (material.color if material else "") or DEFAULT_COLOR).lower()
    return color if re.fullmatch(r"#[0-9a-f]{6}", color) else DEFAULT_COLOR


def _transform(m: np.ndarray) -> str | None:
    """Transformación 3MF: cuatro filas de tres números, la última es la traslación."""
    if np.allclose(m, np.eye(4), atol=1e-12):
        return None
    values = m[:3, :4].T.reshape(-1)
    return " ".join(f"{float(v):.9g}" for v in values)


def _3mf_bytes(doc: Document, ready: list[tuple[Part, dict[str, Any]]], poses: dict[str, Pose]) -> bytes:
    groups: dict[tuple[str, str], list[tuple[Part, dict[str, Any]]]] = {}
    for part, got in ready:
        groups.setdefault((part.geometry, _color_of(doc, part)), []).append((part, got))
    colors: list[str] = []
    for part, _ in ready:
        color = _color_of(doc, part)
        if color not in colors:
            colors.append(color)
    palette = {color: i for i, color in enumerate(colors)}
    resources: list[str] = []
    resources.append('<basematerials id="1">' + "".join(f'<base name={quoteattr("Color " + str(i + 1))} displaycolor="{color}ff"/>' for i, color in enumerate(colors)) + "</basematerials>")
    objects: list[str] = []
    build: list[str] = []
    next_id = 2
    for (_, group_color), members in groups.items():
        first_part, got = members[0]
        mesh_id = next_id
        next_id += 1
        name = first_part.name
        mesh = got["vertices"], got["triangles"]
        objects.append(_mesh_object(mesh_id, name, group_color, palette, mesh))
        first_transform = _transform(pose_matrix(poses[first_part.id]))
        build.append(f'<item objectid="{mesh_id}"' + (f" transform={quoteattr(first_transform)}" if first_transform else "") + "/>")
        for part, _ in members[1:]:
            wrapper_id = next_id
            next_id += 1
            m = _transform(pose_matrix(poses[part.id]))
            component = f'<component objectid="{mesh_id}"' + (f" transform={quoteattr(m)}" if m else "") + "/>"
            objects.append(f'<object id="{wrapper_id}" type="model" name={quoteattr(part.name)}><components>{component}</components></object>')
            build.append(f'<item objectid="{wrapper_id}"/>')
    body = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        f'<model unit="millimeter" xml:lang="es-ES" xmlns="{NS}">'
        f'<metadata name="Title">{escape(doc.name[:120])}</metadata>'
        f'<resources>{"".join(resources)}{"".join(objects)}</resources>'
        f'<build>{"".join(build)}</build></model>'
    )
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", '<?xml version="1.0" encoding="UTF-8"?>'
                   '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
                   '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
                   '<Default Extension="model" ContentType="application/vnd.ms-package.3dmanufacturing-3dmodel+xml"/></Types>')
        z.writestr("_rels/.rels", '<?xml version="1.0" encoding="UTF-8"?>'
                   '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                   '<Relationship Target="/3D/3dmodel.model" Id="rel0" Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"/></Relationships>')
        z.writestr("3D/3dmodel.model", body)
    return buf.getvalue()


def _mesh_object(object_id: int, name: str, color: str, palette: dict[str, int], mesh: tuple[np.ndarray, np.ndarray]) -> str:
    vertices, triangles = mesh
    points = "".join(f'<vertex x="{float(v[0]):.9g}" y="{float(v[1]):.9g}" z="{float(v[2]):.9g}"/>' for v in vertices)
    faces = "".join(f'<triangle v1="{int(t[0])}" v2="{int(t[1])}" v3="{int(t[2])}"/>' for t in triangles)
    return (f'<object id="{object_id}" type="model" name={quoteattr(name)} pid="1" pindex="{palette[color]}">'
            f"<mesh><vertices>{points}</vertices><triangles>{faces}</triangles></mesh></object>")
