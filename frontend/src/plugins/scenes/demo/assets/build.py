"""Prepara los recursos de la demo en vivo a partir de los originales descargados (ver docs/LICENSES.md). Solo hace falta para cambiarlos.

    backend/.venv/Scripts/python frontend/src/plugins/scenes/demo/assets/build.py CARPETA

CARPETA contiene `m/<modelo>/<modelo>.gltf` y `t/<textura>_{diff,nor,arm}.jpg` y `h/<mapa>.hdr` de Poly Haven, y `right.glb` del paquete
@webxr-input-profiles/assets. Escribe:
    taller.glb           modelos en mm, Z arriba, apoyados y con la base centrada en el origen; posiciones y normales cuantizadas, texturas webp
    *.webp, taller.hdr   madera, pared e iluminación
    mano.bin             superficie de la mano (ver hands/skin.ts)
    ../../../../../../backend/agent3d/plugins/scenes/models.json   tamaño, masa y formas de choque de cada modelo
"""

from __future__ import annotations

import io
import json
import math
import struct
import sys
from pathlib import Path

import coacd
import numpy as np
import trimesh
from PIL import Image

OUT = Path(__file__).parent
REPO = OUT.parents[5]
KINDS = {5120: "i1", 5121: "u1", 5122: "<i2", 5123: "<u2", 5125: "<u4", 5126: "<f4"}
WIDTH = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT4": 16}

# nombre: (modelo, giro XYZ en grados para que quede apoyado, escala, lado de la textura, masa kg o 0 si solo decora, envolventes)
MODELS: dict[str, tuple[str, tuple[float, float, float], tuple[float, float, float], int, float, int]] = {
    "screwdriver": ("flathead_screwdriver", (0, 90, 0), (1, 1, 1), 768, 0.11, 3),
    "tape_measure": ("measuring_tape_01", (0, 0, 90), (1, 1, 1), 512, 0.24, 2),
    "tape_roll": ("medical_tape", (0, 0, 0), (1.9, 1, 1.9), 384, 0.07, 1),
    "wrench": ("combination_wrench", (0, 0, 90), (0.62, 0.62, 0.62), 512, 0.13, 4),
    "hammer": ("cross_pein_hammer", (90, 0, 90), (0.8, 0.8, 0.8), 640, 0.32, 3),
    "plane": ("hand_plane_no4", (0, 0, 0), (1, 1, 1), 640, 0, 0),
    "lamp": ("industrial_pipe_lamp", (0, 0, 0), (1.15, 1.15, 1.15), 512, 0, 0),
    "toolbox": ("metal_toolbox", (0, 0, 0), (1, 1, 1), 640, 0, 0),
    "oil_can": ("small_oil_can_01", (0, 0, 0), (0.85, 0.85, 0.85), 384, 0, 0),
    "oil_tin": ("oil_tin", (0, 0, 0), (1, 1, 1), 512, 0, 0),
    "plant": ("potted_plant_04", (0, 0, 0), (1, 1, 1), 512, 0, 0),
    "saw": ("handsaw_wood", (0, 0, 0), (1, 1, 1), 512, 0, 0),
    "adjustable": ("adjustable_wrench", (0, 0, 0), (1, 1, 1), 384, 0, 0),
    "pliers": ("pliers", (0, 0, 0), (1, 1, 1), 384, 0, 0),
    "hand_drill": ("vintage_hand_drill", (0, 0, 0), (0.8, 0.8, 0.8), 512, 0, 0),
    "hacksaw": ("rusted_hacksaw", (0, 0, 0), (0.9, 0.9, 0.9), 384, 0, 0),
}


def euler(deg):
    x, y, z = (math.radians(v) for v in deg)
    cx, sx, cy, sy, cz, sz = math.cos(x), math.sin(x), math.cos(y), math.sin(y), math.cos(z), math.sin(z)
    return (np.array([[cz, -sz, 0], [sz, cz, 0], [0, 0, 1]]) @ np.array([[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]])
            @ np.array([[1, 0, 0], [0, cx, -sx], [0, sx, cx]]))


class Gltf:
    def __init__(self, path: Path) -> None:
        raw = path.read_bytes()
        if raw[:4] == b"glTF":
            n = struct.unpack("<I", raw[12:16])[0]
            self.j, self.buffers = json.loads(raw[20:20 + n]), [raw[28 + n:]]
        else:
            self.j = json.loads(raw)
            self.buffers = [(path.parent / b["uri"]).read_bytes() for b in self.j["buffers"]]
        self.path = path

    def get(self, i: int) -> np.ndarray:
        a = self.j["accessors"][i]
        v = self.j["bufferViews"][a["bufferView"]]
        kind, w = np.dtype(KINDS[a["componentType"]]), WIDTH[a["type"]]
        start, step = v.get("byteOffset", 0) + a.get("byteOffset", 0), v.get("byteStride") or kind.itemsize * w
        raw = np.frombuffer(self.buffers[v.get("buffer", 0)], "u1", count=step * (a["count"] - 1) + kind.itemsize * w, offset=start)
        rows = np.lib.stride_tricks.as_strided(raw, (a["count"], kind.itemsize * w), (step, 1))
        return np.ascontiguousarray(rows).view(kind).reshape(-1, w)

    def world(self) -> dict[int, np.ndarray]:
        out: dict[int, np.ndarray] = {}

        def walk(i: int, m: np.ndarray) -> None:
            n = self.j["nodes"][i]
            if "matrix" in n:
                local = np.array(n["matrix"], float).reshape(4, 4).T
            else:
                x, y, z, w = n.get("rotation", (0, 0, 0, 1))
                local = np.eye(4)
                local[:3, :3] = np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                                          [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                                          [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]]) * np.array(n.get("scale", (1, 1, 1)))
                local[:3, 3] = n.get("translation", (0, 0, 0))
            out[i] = m @ local
            for c in n.get("children", []):
                walk(c, out[i])

        for r in self.j["scenes"][self.j.get("scene", 0)]["nodes"]:
            walk(r, np.eye(4))
        return out

    def image(self, texture: int) -> Image.Image:
        return Image.open(self.path.parent / self.j["images"][self.j["textures"][texture]["source"]]["uri"])


class Pack:
    """Escribe un .glb con una malla por modelo."""

    def __init__(self) -> None:
        self.blob = bytearray()
        self.j: dict = {"asset": {"version": "2.0", "generator": "Agent3D"}, "scene": 0, "scenes": [{"nodes": []}], "nodes": [], "meshes": [], "materials": [],
                        "accessors": [], "bufferViews": [], "textures": [], "images": [], "samplers": [{"wrapS": 10497, "wrapT": 10497}],
                        "extensionsUsed": ["KHR_mesh_quantization", "EXT_texture_webp"], "extensionsRequired": ["KHR_mesh_quantization", "EXT_texture_webp"]}

    def view(self, data: bytes, **more) -> int:
        while len(self.blob) % 4:
            self.blob.append(0)
        self.j["bufferViews"].append({"buffer": 0, "byteOffset": len(self.blob), "byteLength": len(data), **more})
        self.blob += data
        return len(self.j["bufferViews"]) - 1

    def accessor(self, a: np.ndarray, kind: int, shape: str, normalized=False, stride=None, **more) -> int:
        view = self.view(a.tobytes(), target=34963 if shape == "SCALAR" else 34962, **({"byteStride": stride} if stride else {}))
        self.j["accessors"].append({"bufferView": view, "componentType": kind, "count": len(a), "type": shape, **({"normalized": True} if normalized else {}), **more})
        return len(self.j["accessors"]) - 1

    def texture(self, im: Image.Image, side: int, quality: int) -> int:
        out = io.BytesIO()
        im.convert("RGB").resize((side, side), Image.Resampling.LANCZOS).save(out, "WEBP", quality=quality, method=6)
        self.j["images"].append({"bufferView": self.view(out.getvalue()), "mimeType": "image/webp"})
        self.j["textures"].append({"sampler": 0, "extensions": {"EXT_texture_webp": {"source": len(self.j["images"]) - 1}}})
        return len(self.j["textures"]) - 1

    def save(self, path: Path) -> None:
        while len(self.blob) % 4:
            self.blob.append(0)
        self.j["buffers"] = [{"byteLength": len(self.blob)}]
        head = json.dumps(self.j, separators=(",", ":")).encode()
        head += b" " * (-len(head) % 4)
        path.write_bytes(struct.pack("<4sII", b"glTF", 2, 28 + len(head) + len(self.blob)) + struct.pack("<I4s", len(head), b"JSON") + head
                         + struct.pack("<I4s", len(self.blob), b"BIN\0") + bytes(self.blob))


def models(src: Path) -> None:
    pack, table = Pack(), {}
    for name, (model, spin, scale, side, mass, pieces) in MODELS.items():
        g = Gltf(src / "m" / model / f"{model}.gltf")
        turn = euler(spin) @ np.array([[1, 0, 0], [0, 0, -1], [0, 1, 0]], float) @ np.diag(np.array(scale, float)) * 1000
        flip = np.linalg.inv(turn).T
        parts = []
        for i, m in g.world().items():
            node = g.j["nodes"][i]
            if "mesh" not in node:
                continue
            for p in g.j["meshes"][node["mesh"]]["primitives"]:
                mat = g.j["materials"][p["material"]]
                if mat.get("alphaMode") == "BLEND":
                    continue  # Cristales: no compensan una pasada transparente más.
                full = turn @ m[:3, :3]
                pos = g.get(p["attributes"]["POSITION"]) @ full.T + turn @ m[:3, 3]
                nor = g.get(p["attributes"]["NORMAL"]) @ (flip @ np.linalg.inv(m[:3, :3]).T).T
                parts.append((pos, nor / np.linalg.norm(nor, axis=1, keepdims=True), g.get(p["attributes"]["TEXCOORD_0"]).astype(float), g.get(p["indices"]).ravel().astype(np.int64), p["material"]))
        every = np.vstack([p[0] for p in parts])
        lo, hi = every.min(axis=0), every.max(axis=0)
        base = np.array([(lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2, lo[2]])
        half = float(np.abs(every - base).max())
        keep = sorted({p[4] for p in parts})
        made = {}
        for k in keep:
            mat, pbr = g.j["materials"][k], g.j["materials"][k]["pbrMetallicRoughness"]
            arm = pack.texture(g.image(pbr["metallicRoughnessTexture"]["index"]), side // 2, 72)
            item = {"name": name, "normalTexture": {"index": pack.texture(g.image(mat["normalTexture"]["index"]), side // 2, 80)},
                    "occlusionTexture": {"index": arm},
                    "pbrMetallicRoughness": {"baseColorTexture": {"index": pack.texture(g.image(pbr["baseColorTexture"]["index"]), side, 78)}, "metallicRoughnessTexture": {"index": arm}}}
            if "emissiveTexture" in mat:
                item |= {"emissiveTexture": {"index": pack.texture(g.image(mat["emissiveTexture"]["index"]), side // 2, 70)}, "emissiveFactor": [1, 1, 1]}
            if model == "potted_plant_04":
                item["doubleSided"] = True
            pack.j["materials"].append(item)
            made[k] = len(pack.j["materials"]) - 1
        prims = []
        for k in keep:
            mine = [p for p in parts if p[4] == k]
            shift = np.cumsum([0] + [len(p[0]) for p in mine])
            pos = (np.vstack([p[0] for p in mine]) - base) / half
            nor, uv = np.vstack([p[1] for p in mine]), np.vstack([p[2] for p in mine])
            idx = np.concatenate([p[3] + s for p, s in zip(mine, shift, strict=False)])
            q = np.zeros((len(pos), 4), "<i2")
            q[:, :3] = np.round(pos * 32767)
            n = np.zeros((len(pos), 4), "i1")
            n[:, :3] = np.round(nor * 127)
            wide = uv.min() < -1e-3 or uv.max() > 1 + 1e-3
            uvs = (uv.astype("<f4"), 5126, False) if wide else (np.round(np.clip(uv, 0, 1) * 65535).astype("<u2"), 5123, True)
            prims.append({"attributes": {
                "POSITION": pack.accessor(q, 5122, "VEC3", True, 8, min=(q[:, :3].min(axis=0) / 32767).tolist(), max=(q[:, :3].max(axis=0) / 32767).tolist()),
                "NORMAL": pack.accessor(n, 5120, "VEC3", True, 4), "TEXCOORD_0": pack.accessor(uvs[0], uvs[1], "VEC2", uvs[2])},
                "indices": pack.accessor(idx.astype("<u2") if len(pos) < 65536 else idx.astype("<u4"), 5123 if len(pos) < 65536 else 5125, "SCALAR"), "material": made[k]})
        pack.j["meshes"].append({"name": name, "primitives": prims})
        pack.j["nodes"].append({"name": name, "mesh": len(pack.j["meshes"]) - 1, "scale": [half] * 3})
        pack.j["scenes"][0]["nodes"].append(len(pack.j["nodes"]) - 1)
        size = (hi - lo).round(1).tolist()
        table[name] = {"size": size}
        if mass:
            tri = trimesh.Trimesh(every - base, np.concatenate([p[3] + s for p, s in zip(parts, np.cumsum([0] + [len(p[0]) for p in parts]), strict=False)]).reshape(-1, 3), process=False)
            tri.merge_vertices(digits_vertex=2)
            hulls = [tri.convex_hull.vertices] if pieces == 1 else [
                np.asarray(v) for v, _ in coacd.run_coacd(coacd.Mesh(tri.vertices, tri.faces), threshold=0.08, max_convex_hull=pieces, preprocess_resolution=60, seed=0)]
            thin = []
            for h in hulls:
                box = trimesh.PointCloud(h).convex_hull
                if len(box.vertices) > 40:  # Bastan los vértices más salientes en 40 direcciones repartidas.
                    d = trimesh.creation.icosphere(subdivisions=1).vertices
                    box = trimesh.PointCloud(box.vertices[np.unique(np.argmax(box.vertices @ d.T, axis=0))]).convex_hull
                thin.append(np.round(box.vertices, 1).tolist())
            table[name] |= {"mass": mass, "hulls": thin}
        print(f"{name:14} {size} {len(every)} vértices, {len(pack.blob) / 1e6:.2f} MB")
    pack.save(OUT / "taller.glb")
    (REPO / "backend/agent3d/plugins/scenes/models.json").write_text(json.dumps(table, separators=(",", ":")) + "\n", encoding="utf-8")


def textures(src: Path) -> None:
    def put(name: str, im: Image.Image, side: int, quality: int) -> None:
        im.resize((side, side), Image.Resampling.LANCZOS).save(OUT / name, "WEBP", quality=quality, method=6)

    t = src / "t"
    put("madera.webp", Image.open(t / "teak_veneer_diff.jpg").convert("RGB"), 2048, 72)
    put("madera_nor.webp", Image.open(t / "teak_veneer_nor.jpg").convert("RGB"), 1024, 70)
    put("madera_rug.webp", Image.open(t / "teak_veneer_arm.jpg").convert("RGB").split()[1], 1024, 60)
    put("clara.webp", Image.open(t / "cherry_veneer_diff.jpg").convert("RGB"), 768, 74)
    put("pared.webp", Image.open(t / "painted_brick_diff.jpg").convert("RGB"), 1024, 68)
    put("pared_nor.webp", Image.open(t / "painted_brick_nor.jpg").convert("RGB"), 1024, 68)
    put("pared_arm.webp", Image.open(t / "painted_brick_arm.jpg").convert("RGB"), 512, 65)


def light(src: Path, name: str) -> None:
    """Reduce el mapa HDR a la mitad promediando la luz y lo vuelve a escribir en Radiance con compresión por tramos."""
    raw = (src / "h" / f"{name}.hdr").read_bytes()
    at = raw.index(b"\n\n") + 2
    end = raw.index(b"\n", at)
    _, h, _, w = raw[at:end].split()
    h, w, p = int(h), int(w), end + 1
    rows = np.zeros((h, 4, w), "u1")
    for y in range(h):
        p += 4
        for c in range(4):
            x = 0
            while x < w:
                n = raw[p]
                if n > 128:
                    rows[y, c, x:x + n - 128], x, p = raw[p + 1], x + n - 128, p + 2
                else:
                    rows[y, c, x:x + n], x, p = np.frombuffer(raw, "u1", n, p + 1), x + n, p + 1 + n
    px = rows.transpose(0, 2, 1).astype(float)
    rgb = px[..., :3] * np.exp2(px[..., 3:] - 136)
    rgb = rgb.reshape(h // 2, 2, w // 2, 2, 3).mean(axis=(1, 3))
    m, e = np.frexp(rgb.max(axis=2))
    k = np.where(m > 0, m * 256 / np.maximum(rgb.max(axis=2), 1e-12), 0)
    px = np.dstack([np.clip(rgb * k[..., None], 0, 255), np.where(m > 0, e + 128, 0)]).astype("u1")
    out = bytearray(b"#?RADIANCE\nFORMAT=32-bit_rle_rgbe\n\n-Y %d +X %d\n" % (h // 2, w // 2))
    for row in px:
        out += bytes((2, 2, (w // 2) >> 8, (w // 2) & 255))
        for c in range(4):
            line, x = row[:, c].tolist(), 0
            while x < len(line):
                n = 1
                while x + n < len(line) and n < 127 and line[x + n] == line[x]:
                    n += 1
                if n > 2:
                    out += bytes((128 + n, line[x]))
                    x += n
                    continue
                s = x
                while x < len(line) and x - s < 128 and not (x + 2 < len(line) and line[x] == line[x + 1] == line[x + 2]):
                    x += 1
                out += bytes((x - s, *line[s:x]))
    (OUT / "taller.hdr").write_bytes(out)


if __name__ == "__main__":
    source = Path(sys.argv[1])
    models(source)
    textures(source)
    light(source, "artist_workshop")
