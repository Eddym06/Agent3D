"""El montaje en los dos formatos que abren los móviles: GLB (Android y la página) y USDZ (iPhone). Metros y con Y arriba."""

from __future__ import annotations

import io
import json
import struct
import zipfile
from typing import Any

import numpy as np
from manifold3d import triangulate

from ...core.finishes import look_of
from ...core.models import Document, Pose

INK = ((0.012, 0.016, 0.02), 0.85, 0.1, 1.0)  # El color de lo grabado con láser


def _linear(color: str) -> tuple[float, ...]:
    c = np.array([int(color[i : i + 2], 16) for i in (1, 3, 5)]) / 255
    return tuple(round(float(v), 5) for v in np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4))


def _mark(mark: dict[str, Any]) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Un nombre grabado, como malla plana un pelo por encima de su cara."""
    x, y, at = (np.array(mark[k], float) for k in ("right", "up", "origin"))
    z = np.cross(x, y)
    points, index, n = [], [], 0
    for loops in mark["shapes"]:
        loops = [np.array(q, float) for q in loops]
        index.append(np.asarray(triangulate(loops)).reshape(-1, 3) + n)
        points += loops
        n += sum(map(len, loops))
    p = np.vstack(points)
    p = at + z * 0.1 + p[:, :1] * x + p[:, 1:] * y
    return p.astype(np.float32), np.tile(z, (len(p), 1)).astype(np.float32), np.vstack(index).astype(np.uint32).ravel()


def gather(doc: Document, geometry: Any) -> dict[str, Any]:
    """Mallas, materiales y piezas visibles, sin repetir las iguales."""
    meshes: dict[str, tuple[np.ndarray, np.ndarray, np.ndarray]] = {}
    looks: dict[tuple[Any, ...], int] = {}
    parts = []
    marks = [m for m in (doc.ext.get("cnc") or {}).get("marks") or []]
    for part in doc.parts.values():
        if not part.visible:
            continue
        material = doc.materials.get(part.material or "")
        own = look_of(part, material)
        look = (_linear(own.color), own.roughness, own.metalness, own.opacity)
        if part.geometry not in meshes:
            m = geometry.mesh(part.geometry)
            meshes[part.geometry] = (np.asarray(m.positions, np.float32), np.asarray(m.normals, np.float32), np.asarray(m.indices, np.uint32))
        pieces = [(part.geometry, looks.setdefault(look, len(looks)))]
        for m in marks:
            if m["part"] == part.id and m["geometry"] == part.geometry:
                meshes[m["id"]] = _mark(m)
                pieces.append((m["id"], looks.setdefault(INK, len(looks))))
        parts.append({"id": part.id, "position": list(part.pose.position), "quat": list(part.pose.quat), "pieces": pieces})
    return {"meshes": meshes, "looks": list(looks), "parts": parts}


def add_cables(scene: dict[str, Any], doc: Document, where: dict[str, list[float]]) -> None:
    """Los cables como tubos ya puestos, para los visores que solo enseñan una figura quieta."""
    from ..cables.path import of
    from ..motion.kinematics import pose_matrix

    moved = {k: pose_matrix(Pose(position=tuple(v[:3]), quat=tuple(v[3:]))) for k, v in where.items()}
    looks = scene["looks"]
    for c in doc.cables.values():
        line = of(doc, c, moved=moved)
        own = [p.anchor.part for p in c.points if p.anchor.part]
        if line is None or (own and not any(p in where for p in own)):
            continue
        look = (_linear(c.color), 0.55, 0.0, 1.0)
        if look not in looks:
            looks.append(look)
        key = f"cable {c.id}"
        scene["meshes"][key] = _tube(line.sample(max(c.diameter, 1.5))[0], c.diameter / 2)
        scene["parts"].append({"id": key, "position": [0, 0, 0], "quat": [0, 0, 0, 1], "pieces": [(key, looks.index(look))]})


def _tube(p: np.ndarray, radius: float, around: int = 10) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Un tubo que no se retuerce: cada anillo endereza el anterior."""
    t = np.gradient(p, axis=0)
    t /= np.maximum(np.linalg.norm(t, axis=1, keepdims=True), 1e-9)
    side = np.eye(3)[int(np.argmin(np.abs(t[0])))]
    a = np.linspace(0, 2 * np.pi, around, endpoint=False)
    normals = np.empty((len(p), around, 3))
    for i, d in enumerate(t):
        side = side - d * (side @ d)
        side /= np.linalg.norm(side)
        normals[i] = np.cos(a)[:, None] * side + np.sin(a)[:, None] * np.cross(d, side)
    ring, j = np.arange(len(p) - 1)[:, None] * around, np.arange(around)
    q, r = ring + j, ring + (j + 1) % around
    faces = np.stack([q, r, q + around, r, r + around, q + around], axis=-1)
    return (p[:, None] + normals * radius).reshape(-1, 3).astype(np.float32), normals.reshape(-1, 3).astype(np.float32), faces.astype(np.uint32).ravel()


def glb(scene: dict[str, Any]) -> bytes:
    blob, views, accessors, places = bytearray(), [], [], {}

    def put(a: np.ndarray, target: int, kind: str, code: int, **more: Any) -> int:
        views.append({"buffer": 0, "byteOffset": len(blob), "byteLength": a.nbytes, "target": target})
        blob.extend(a.tobytes())
        accessors.append({"bufferView": len(views) - 1, "componentType": code, "count": a.size if kind == "SCALAR" else len(a), "type": kind, **more})
        return len(accessors) - 1

    for key, (p, n, i) in scene["meshes"].items():
        places[key] = ({"POSITION": put(p, 34962, "VEC3", 5126, min=p.min(0).tolist(), max=p.max(0).tolist()), "NORMAL": put(n, 34962, "VEC3", 5126)}, put(i, 34963, "SCALAR", 5125))
    meshes, known, nodes = [], {}, []
    for part in scene["parts"]:
        key = tuple(part["pieces"])
        if key not in known:
            known[key] = len(meshes)
            meshes.append({"primitives": [{"attributes": places[g][0], "indices": places[g][1], "material": look} for g, look in key]})
        nodes.append({"name": part["id"], "mesh": known[key], "translation": part["position"], "rotation": part["quat"]})
    s = 0.5**0.5
    nodes.append({"name": "agent3d", "scale": [0.001] * 3, "rotation": [-s, 0, 0, s], "children": list(range(len(nodes)))})
    doc = {"asset": {"version": "2.0", "generator": "Agent3D"}, "scene": 0, "scenes": [{"nodes": [len(nodes) - 1]}], "nodes": nodes, "meshes": meshes, "accessors": accessors, "bufferViews": views,
           "materials": [{"doubleSided": True, **({"alphaMode": "BLEND"} if a < 1 else {}), "pbrMetallicRoughness": {"baseColorFactor": [*c, a], "roughnessFactor": r, "metallicFactor": m}} for c, r, m, a in scene["looks"]],
           "buffers": [{"byteLength": len(blob)}]}
    text = json.dumps(doc, separators=(",", ":")).encode()
    text += b" " * (-len(text) % 4)
    return struct.pack("<4sIIII", b"glTF", 2, 28 + len(text) + len(blob), len(text), 0x4E4F534A) + text + struct.pack("<II", len(blob), 0x004E4942) + bytes(blob)


def _rows(a: np.ndarray, digits: int) -> str:
    return ", ".join(f"({x:.{digits}f}, {y:.{digits}f}, {z:.{digits}f})" for x, y, z in a.tolist())


def usdz(scene: dict[str, Any]) -> bytes:
    """Un USD de texto dentro de un ZIP sin comprimir con cada archivo alineado a 64 bytes, como pide el formato."""
    names = {key: f"M{k}" for k, key in enumerate(scene["meshes"])}
    out = ['#usda 1.0\n(\n    defaultPrim = "Root"\n    metersPerUnit = 1\n    upAxis = "Y"\n)\n',
           'def Xform "Root" (\n    prepend apiSchemas = ["Preliminary_AnchoringAPI"]\n)\n{\n    uniform token preliminary:anchoring:type = "plane"\n    uniform token preliminary:planeAnchoring:alignment = "horizontal"\n']
    out.append('    def Scope "Looks"\n    {\n')
    for k, (c, r, m, a) in enumerate(scene["looks"]):
        out.append(f'        def Material "L{k}"\n        {{\n            token outputs:surface.connect = </Root/Looks/L{k}/S.outputs:surface>\n            def Shader "S"\n            {{\n'
                   f'                uniform token info:id = "UsdPreviewSurface"\n                color3f inputs:diffuseColor = ({c[0]}, {c[1]}, {c[2]})\n                float inputs:roughness = {r}\n                float inputs:metallic = {m}\n'
                   + (f'                float inputs:opacity = {a}\n' if a < 1 else "")
                   + '                token outputs:surface\n            }\n        }\n')
    out.append('    }\n    def Xform "Model"\n    {\n        float xformOp:rotateX = -90\n        float3 xformOp:scale = (0.001, 0.001, 0.001)\n        uniform token[] xformOpOrder = ["xformOp:rotateX", "xformOp:scale"]\n')
    for k, part in enumerate(scene["parts"]):
        x, y, z, w = part["quat"]
        px, py, pz = part["position"]
        out.append(f'        def Xform "P{k}"\n        {{\n            double3 xformOp:translate = ({px}, {py}, {pz})\n            quatf xformOp:orient = ({w}, {x}, {y}, {z})\n            uniform token[] xformOpOrder = ["xformOp:translate", "xformOp:orient"]\n')
        for g, look in part["pieces"]:
            p, n, i = scene["meshes"][g]
            out.append(f'            def Mesh "{names[g]}" (\n                prepend apiSchemas = ["MaterialBindingAPI"]\n            )\n            {{\n                uniform bool doubleSided = 1\n                uniform token subdivisionScheme = "none"\n                rel material:binding = </Root/Looks/L{look}>\n'
                       f'                int[] faceVertexCounts = [{", ".join(["3"] * (len(i) // 3))}]\n                int[] faceVertexIndices = [{", ".join(map(str, i.tolist()))}]\n'
                       f'                point3f[] points = [{_rows(p, 3)}]\n                normal3f[] normals = [{_rows(n, 3)}] (\n                    interpolation = "vertex"\n                )\n            }}\n')
        out.append("        }\n")
    out.append("    }\n}\n")
    file, name, body = io.BytesIO(), "model.usda", "".join(out).encode()
    with zipfile.ZipFile(file, "w", zipfile.ZIP_STORED) as z:
        info = zipfile.ZipInfo(name, (2026, 1, 1, 0, 0, 0))
        info.extra = struct.pack("<HH", 0x1986, 64 - 30 - len(name) - 4) + bytes(64 - 30 - len(name) - 4)
        z.writestr(info, body)
    return file.getvalue()
