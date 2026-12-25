"""Prepara los objetos, materiales y cielos de los entornos a partir de sus originales. Solo hace falta para añadirlos o cambiarlos.

    backend/.venv/Scripts/python scripts/biblioteca.py CARPETA [id …]     # sin id, todos los de la receta
    … --salida OTRA                                                       # a otra carpeta, para probar sin tocar nada

Lee `scripts/biblioteca.json` y `modelos/objetos/ID/receta.json`, las recetas: de dónde sale cada cosa y qué hacerle. `from` se busca en CARPETA (originales descargados,
fuera del repositorio) y, si no está, en el repositorio (`modelos/…`, hechos aquí). Vale un .gltf o .glb de cualquier sitio.

Un modelo sale igual venga de donde venga: en mm, Z arriba, apoyado y con la base centrada en el origen, con sus caras y texturas reducidas
(frontend/src/plugins/scenes/library/models/ID.glb), y su ficha con tamaño, masa y formas de choque
(backend/agent3d/plugins/scenes/library/models/ID.json). Medidas y formas se miden; el resto de la ficha lo pone la receta (`card`).
"""

from __future__ import annotations

import argparse
import io
import json
import math
import struct
import subprocess
import tempfile
from pathlib import Path
from typing import Any

import numpy as np
import trimesh
from PIL import Image, ImageEnhance
from scipy.spatial import ConvexHull

REPO = Path(__file__).resolve().parents[1]
SHAPES = REPO / "frontend/src/plugins/scenes/library"
CARDS = REPO / "backend/agent3d/plugins/scenes/library"
KINDS = {5120: "i1", 5121: "u1", 5122: "<i2", 5123: "<u2", 5125: "<u4", 5126: "<f4"}
WIDTH = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT4": 16}
MAX_FACES = 24000
MAX_KB = 1200  # Por modelo, para que un lugar no pase de 6 MB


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
        im = self.j["images"][self.j["textures"][texture]["source"]]
        if "uri" in im:
            return Image.open(self.path.parent / im["uri"])
        v = self.j["bufferViews"][im["bufferView"]]
        at = v.get("byteOffset", 0)
        return Image.open(io.BytesIO(self.buffers[v.get("buffer", 0)][at:at + v["byteLength"]]))


class Pack:
    """Escribe un .glb con una sola malla y tantas partes como materiales."""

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

    def texture(self, im: Image.Image, side: int, quality: int, alpha: bool = False) -> int:
        out = io.BytesIO()
        k = min(1.0, side / max(im.size))  # Nunca se amplía.
        im.convert("RGBA" if alpha else "RGB").resize((max(1, round(im.width * k)), max(1, round(im.height * k))), Image.Resampling.LANCZOS).save(out, "WEBP", quality=quality, method=6)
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


def material(g: Gltf, pack: Pack, index: int, side: int) -> int:
    """Copia el material tal cual y sustituye sus texturas por otras reducidas. Vale para cualquiera: con mapas, solo con colores, luminoso o recortado."""
    done: dict[tuple[int, bool], int] = {}

    def walk(x: Any, key: str, cut: bool) -> Any:
        if isinstance(x, dict) and key.endswith("Texture") and "index" in x:
            color = key in ("baseColorTexture", "emissiveTexture")
            source = g.j["textures"][x["index"]]["source"]
            if (source, color) not in done:
                done[source, color] = pack.texture(g.image(x["index"]), side if color else side // 2, 78, cut and key == "baseColorTexture")
            return {**{k: v for k, v in x.items() if k != "extensions"}, "index": done[source, color]}
        if isinstance(x, dict):
            return {k: walk(v, k, cut) for k, v in x.items()}
        return x

    m = g.j["materials"][index]
    pack.j["extensionsUsed"] = sorted({*pack.j["extensionsUsed"], *m.get("extensions", {})})
    pack.j["materials"].append(walk(m, "", m.get("alphaMode", "OPAQUE") != "OPAQUE"))
    return len(pack.j["materials"]) - 1


def reduce(pos: np.ndarray, faces: np.ndarray, most: int) -> np.ndarray:
    if len(faces) <= most:
        return faces
    with tempfile.TemporaryDirectory() as tmp:
        at, tri, out = (Path(tmp) / n for n in ("p", "i", "o"))
        at.write_bytes(pos.astype("<f4").tobytes())
        tri.write_bytes(faces.astype("<u4").tobytes())
        subprocess.run(["node", str(Path(__file__).with_suffix(".mjs")), str(at), str(tri), str(most), str(out)], check=True, capture_output=True, text=True)
        return np.frombuffer(out.read_bytes(), "<u4").reshape(-1, 3).astype(np.int64)


def hulls(points: np.ndarray, faces: np.ndarray, pieces: int) -> list[list[list[float]]]:
    """Envolventes convexas para la física: se corta una y otra vez por el plano que deja menos aire dentro."""
    tri = trimesh.Trimesh(points, faces, process=False)
    cloud = np.vstack([points, trimesh.sample.sample_surface(tri, 6000, seed=0)[0]])
    volume = lambda p: ConvexHull(p, qhull_options="QJ").volume if len(p) > 8 else math.inf  # noqa: E731
    parts = [cloud]
    while len(parts) < pieces:
        best: tuple[float, int, int, float] | None = None
        for n, p in enumerate(parts):
            whole, lo, hi = volume(p), p.min(axis=0), p.max(axis=0)
            for axis in range(3):
                for t in np.linspace(0.08, 0.92, 22):
                    at = lo[axis] + (hi[axis] - lo[axis]) * t
                    side = p[:, axis] < at
                    gain = whole - volume(p[side]) - volume(p[~side])
                    if best is None or gain > best[0]:
                        best = (gain, n, axis, at)
        assert best is not None
        _, n, axis, at = best
        p = parts.pop(n)
        parts += [p[p[:, axis] < at], p[p[:, axis] >= at]]
    spread = trimesh.creation.icosphere(subdivisions=1).vertices  # Bastan los puntos más salientes en 42 direcciones.
    thin = [trimesh.PointCloud(p[np.unique(np.argmax(p @ spread.T, axis=0))]).convex_hull.vertices for p in parts]
    # Lo que toca la mesa se guarda aparte: sin sus apoyos, el objeto cojea o se vuelca.
    ring = np.array([[math.cos(a), math.sin(a)] for a in np.arange(16) * math.pi / 8])
    out = []
    for p, h in zip(parts, thin, strict=True):
        foot = p[p[:, 2] < cloud[:, 2].min() + 0.6]
        if len(foot):
            keep = foot[np.unique(np.argmax(foot[:, :2] @ ring.T, axis=0))]
            h = np.vstack([h, np.column_stack([keep[:, :2], np.full(len(keep), cloud[:, 2].min())])])
        out.append(np.round(h, 1).tolist())
    return out


def find(src: Path, what: str) -> Path:
    for root in (src, REPO):
        if (root / what).is_file():
            return root / what
    raise SystemExit(f"No encuentro {what} ni en {src} ni en el repositorio.")


def model(src: Path, name: str, r: dict[str, Any], shapes: Path, cards: Path) -> None:
    """`from` y, si hace falta: `mm` (el original ya está en mm y Z arriba), `spin` grados XYZ, `scale`, `only` (nodos que se separan del conjunto),
    `side` de la textura, `faces` como mucho, `hulls` envolventes, `glass` (conservar cristales) y `card`, lo que no se puede medir
    (o lo que se sabe mejor: con `shapes` ahí, no se calculan envolventes)."""
    old = cards / "models" / f"{name}.json"
    if old.is_file() and json.loads(old.read_text(encoding="utf-8"))["origin"] != r["card"]["origin"]:
        raise SystemExit(f"«{name}» ya es otro objeto de la biblioteca: usa otro nombre.")
    g, pack = Gltf(find(src, r["from"])), Pack()
    scale = np.array(r.get("scale", 1), float) * np.ones(3)
    turn = euler(r.get("spin", (0, 0, 0))) @ (np.eye(3) if r.get("mm") else np.array([[1, 0, 0], [0, 0, -1], [0, 1, 0]], float) * 1000) @ np.diag(scale)
    flip = np.linalg.inv(turn).T
    groups: dict[int, list[tuple[np.ndarray, ...]]] = {}
    only = r.get("only")
    for i, m in g.world().items():
        node = g.j["nodes"][i]
        if "mesh" not in node or (only and node.get("name") not in only):
            continue
        for p in g.j["meshes"][node["mesh"]]["primitives"]:
            mat, a = g.j["materials"][p["material"]], p["attributes"]
            if mat.get("alphaMode") == "BLEND" and not r.get("glass"):
                continue  # Cristales: no compensan una pasada transparente más.
            pos = g.get(a["POSITION"]) @ (turn @ m[:3, :3]).T + turn @ m[:3, 3]
            nor = g.get(a["NORMAL"]) @ (flip @ np.linalg.inv(m[:3, :3]).T).T
            nor = nor / np.maximum(np.linalg.norm(nor, axis=1, keepdims=True), 1e-9)
            uv = g.get(a["TEXCOORD_0"]).astype(float) if "TEXCOORD_0" in a else np.zeros((len(pos), 2))
            paint = None
            if "COLOR_0" in a:
                paint = g.get(a["COLOR_0"]).astype(float) / {5121: 255, 5123: 65535}.get(g.j["accessors"][a["COLOR_0"]]["componentType"], 1)
                paint = np.hstack([paint, np.ones((len(paint), 4 - paint.shape[1]))])
            faces = g.get(p["indices"]).ravel().astype(np.int64) if "indices" in p else np.arange(len(pos))
            groups.setdefault(p["material"], []).append((pos, nor, uv, faces, paint))
    if not groups:
        names = sorted(n.get("name", "?") for n in g.j["nodes"] if "mesh" in n)
        raise SystemExit(f"{name}: no queda nada que preparar. Partes del original: {', '.join(names)}")
    joined = {}
    for k, mine in groups.items():
        shift = np.cumsum([0] + [len(p[0]) for p in mine])
        paint = np.vstack([p[4] if p[4] is not None else np.ones((len(p[0]), 4)) for p in mine]) if any(p[4] is not None for p in mine) else None
        joined[k] = [*(np.vstack([p[c] for p in mine]) for c in range(3)), np.concatenate([p[3] + s for p, s in zip(mine, shift, strict=False)]).reshape(-1, 3), paint]
    before, most = sum(len(v[3]) for v in joined.values()), r.get("faces", MAX_FACES)
    for v in joined.values():
        v[3] = reduce(v[0], v[3], max(8, int(most * len(v[3]) / before)) if before > most else len(v[3]))
        used, back = np.unique(v[3], return_inverse=True)
        v[:] = [v[0][used], v[1][used], v[2][used], back.reshape(-1, 3), None if v[4] is None else v[4][used]]
    every = np.vstack([v[0] for v in joined.values()])
    lo, hi = every.min(axis=0), every.max(axis=0)
    base = np.array([(lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2, lo[2]])
    half = float(np.abs(every - base).max())
    prims = []
    for k, (pos, nor, uv, faces, paint) in joined.items():
        made = material(g, pack, k, r.get("side", 512))
        q, n = np.zeros((len(pos), 4), "<i2"), np.zeros((len(pos), 4), "i1")
        q[:, :3], n[:, :3] = np.round((pos - base) / half * 32767), np.round(nor * 127)
        wide = uv.min() < -1e-3 or uv.max() > 1 + 1e-3
        uvs = (uv.astype("<f4"), 5126, False) if wide else (np.round(np.clip(uv, 0, 1) * 65535).astype("<u2"), 5123, True)
        small = len(pos) < 65536
        prims.append({"attributes": {
            "POSITION": pack.accessor(q, 5122, "VEC3", True, 8, min=(q[:, :3].min(axis=0) / 32767).tolist(), max=(q[:, :3].max(axis=0) / 32767).tolist()),
            "NORMAL": pack.accessor(n, 5120, "VEC3", True, 4), "TEXCOORD_0": pack.accessor(uvs[0], uvs[1], "VEC2", uvs[2]),
            **({} if paint is None else {"COLOR_0": pack.accessor(np.round(np.clip(paint, 0, 1) * 255).astype("u1"), 5121, "VEC4", True, 4)})},
            "indices": pack.accessor(faces.ravel().astype("<u2" if small else "<u4"), 5123 if small else 5125, "SCALAR"), "material": made})
    pack.j["meshes"].append({"name": name, "primitives": prims})
    pack.j["nodes"].append({"name": name, "mesh": 0, "scale": [half] * 3})
    pack.j["scenes"][0]["nodes"].append(0)
    pack.save(shapes / "models" / f"{name}.glb")

    shift = np.cumsum([0] + [len(v[0]) for v in joined.values()])
    solid = np.vstack([v[3] + s for v, s in zip(joined.values(), shift, strict=False)])
    card = {**r["card"], "size": (hi - lo).round(1).tolist()}
    if "shapes" not in card and (pieces := r.get("hulls", 1)):
        card["shapes"] = [{"kind": "hull", "points": h} for h in hulls(every - base, solid, pieces)]
    write(cards / "models" / f"{name}.json", card)
    kb = (shapes / "models" / f"{name}.glb").stat().st_size / 1000
    print(f"{name:20} {card['size']} mm  {before} → {len(solid)} caras  {kb:.0f} kB" + ("   PESA DEMASIADO: baja `side` o `faces`" if kb > MAX_KB else ""))


def write(path: Path, card: dict[str, Any]) -> None:
    """Ficha legible: una línea por dato."""
    path.write_text("{\n" + ",\n".join(f'  "{k}": {json.dumps(v, ensure_ascii=False)}' for k, v in card.items()) + "\n}\n", encoding="utf-8")


def surface(src: Path, name: str, r: dict[str, Any], shapes: Path) -> None:
    """Color, relieve y ARM (sombra, rugosidad y metal) de `from`_{diff,nor,arm}.jpg."""
    side = r.get("side", 1024)
    for ending, out, size, quality in (("diff", "", side, 72), ("nor", "_nor", side, 70), ("arm", "_arm", side // 2, 65)):
        im = Image.open(find(src, f"{r['from']}_{ending}.jpg")).convert("RGB")
        if r.get("turn"):  # La veta tiene que ir a lo largo de la imagen; el relieve gira con ella.
            im = im.transpose(Image.Transpose.ROTATE_90)
            if ending == "nor":
                x, y, z = im.split()
                im = Image.merge("RGB", (y.point(lambda v: 255 - v), x, z))
        if ending == "diff" and "color" in r:
            im = ImageEnhance.Color(im).enhance(r["color"])
        if ending == "diff" and "gain" in r:  # Aclarar un color: el tinte de la ficha solo puede oscurecer.
            im = im.point(lambda v: min(255, round(v * r["gain"])))
        im.resize((size, size), Image.Resampling.LANCZOS).save(shapes / "materials" / f"{name}{out}.webp", "WEBP", quality=quality, method=6)
    print(f"{name:20} {sum(f.stat().st_size for f in (shapes / 'materials').glob(name + '*.webp')) / 1000:.0f} kB")


def light(src: Path, name: str, r: dict[str, Any], shapes: Path) -> None:
    """Reduce el mapa HDR hasta `side` de ancho promediando la luz y lo vuelve a escribir en Radiance con compresión por tramos."""
    raw = find(src, r["from"]).read_bytes()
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
    k = max(1, w // r.get("side", 512))
    h, w = h // k, w // k
    rgb = rgb[:h * k, :w * k].reshape(h, k, w, k, 3).mean(axis=(1, 3))
    grey = (rgb @ [0.2126, 0.7152, 0.0722])[..., None]  # `color` por debajo de 1 quita dominantes: una habitación cálida lo tiñe todo.
    rgb = np.maximum(grey + (rgb - grey) * r.get("color", 1), 0)
    m, e = np.frexp(rgb.max(axis=2))
    k = np.where(m > 0, m * 256 / np.maximum(rgb.max(axis=2), 1e-12), 0)
    px = np.dstack([np.clip(rgb * k[..., None], 0, 255), np.where(m > 0, e + 128, 0)]).astype("u1")
    out = bytearray(b"#?RADIANCE\nFORMAT=32-bit_rle_rgbe\n\n-Y %d +X %d\n" % (h, w))
    for row in px:
        out += bytes((2, 2, w >> 8, w & 255))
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
    (shapes / "skies" / f"{name}.hdr").write_bytes(out)
    print(f"{name:20} {w}×{h}  {len(out) / 1000:.0f} kB")


def main() -> None:
    cli = argparse.ArgumentParser(description="Prepara objetos, materiales y cielos para los entornos.")
    cli.add_argument("carpeta", type=Path)
    cli.add_argument("ids", nargs="*")
    cli.add_argument("--salida", type=Path)
    cli.add_argument("--receta", type=Path, default=Path(__file__).with_suffix(".json"))
    a = cli.parse_args()
    shapes, cards = (a.salida, a.salida / "fichas") if a.salida else (SHAPES, CARDS)
    for d in (shapes / "models", shapes / "materials", shapes / "skies", cards / "models"):
        d.mkdir(parents=True, exist_ok=True)
    recipe = {"models": {}, **json.loads(a.receta.read_text(encoding="utf-8"))}
    for own in sorted((REPO / "modelos/objetos").glob("*/receta.json")):  # Lo hecho aquí lleva su receta al lado.
        recipe["models"][own.parent.name] = {"from": f"modelos/objetos/{own.parent.name}/modelo.glb", "mm": True, **json.loads(own.read_text(encoding="utf-8"))}
    known = {k for part in recipe.values() for k in part}
    if missing := set(a.ids) - known:
        raise SystemExit(f"No están en la receta: {', '.join(sorted(missing))}")
    wanted = lambda part: ((k, r) for k, r in recipe.get(part, {}).items() if not a.ids or k in a.ids)  # noqa: E731
    for k, r in wanted("models"):
        model(a.carpeta, k, r, shapes, cards)
    for k, r in wanted("materials"):
        surface(a.carpeta, k, r, shapes)
    for k, r in wanted("skies"):
        light(a.carpeta, k, r, shapes)


if __name__ == "__main__":
    main()
