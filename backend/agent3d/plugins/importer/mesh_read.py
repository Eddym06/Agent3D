"""Lee STL y 3MF sin interpretar nada: cuerpos con sus vértices en las unidades del archivo.

Un archivo ajeno puede venir dañado o hecho para agotar la memoria, así que todo tiene tope y el XML no admite entidades.
"""

from __future__ import annotations

import posixpath
import struct
import zipfile
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from xml.parsers import expat

import numpy as np

from ...core.errors import A3DError

MAX_TRIANGLES = 4_000_000
MAX_FILE = 600_000_000
MAX_XML = 1_200_000_000  # Descomprimido, sumando todos los modelos del 3MF
MAX_ENTRIES = 5000
MAX_ITEMS = 5000
UNITS_3MF = {"micron": "um", "millimeter": "mm", "centimeter": "cm", "inch": "in", "foot": "ft", "meter": "m"}
IDENTITY = np.eye(4)


@dataclass
class Body:
    """Un cuerpo del archivo. `matrix` lleva de sus coordenadas a las del archivo, en las mismas unidades."""

    name: str
    vertices: np.ndarray  # (n, 3) float64
    faces: np.ndarray  # (m, 3) int64
    color: str | None = None
    matrix: np.ndarray = field(default_factory=lambda: IDENTITY.copy())
    source: int = 0  # Cuerpos con el mismo número comparten forma


@dataclass
class Content:
    kind: str  # stl | 3mf
    bodies: list[Body]
    unit: str | None = None  # Solo si el archivo lo dice
    title: str = ""
    notes: Counter[str] = field(default_factory=Counter)


def _too_many() -> A3DError:
    return A3DError("mesh_too_large", f"La malla tiene más de {MAX_TRIANGLES // 1_000_000} millones de triángulos.",
                    hint="Redúcela en tu programa de malla, o expórtala desde el CAD con menos calidad o en STEP.")


def _bad(message: str, details: Any = None) -> A3DError:
    return A3DError("mesh_invalid", message, hint="Vuelve a exportarlo y prueba otra vez.", details=details)


def read(path: Path, tick: Callable[[], None] = lambda: None) -> Content:
    size = path.stat().st_size
    if not size:
        raise _bad(f"«{path.name}» está vacío.")
    if size > MAX_FILE:
        raise A3DError("mesh_too_large", f"«{path.name}» ocupa {size / 1e6:.0f} MB; el máximo es {MAX_FILE // 1_000_000} MB.",
                       hint="Redúcelo en tu programa de malla.")
    out = _read_3mf(path, tick) if path.suffix.lower() == ".3mf" else _read_stl(path)
    if not out.bodies:
        raise A3DError("mesh_empty", f"«{path.name}» no contiene ninguna superficie.")
    return out


# --- STL ----------------------------------------------------------------------------------------


def _soup(corners: np.ndarray, notes: Counter[str]) -> tuple[np.ndarray, np.ndarray]:
    """De triángulos sueltos a vértices compartidos (solo los idénticos)."""
    ok = np.isfinite(corners).all(axis=(1, 2)) & (np.abs(corners) < 1e9).all(axis=(1, 2))
    notes["not_finite"] += int((~ok).sum())
    flat = corners[ok].reshape(-1, 3).astype(np.float32) + 0.0  # +0.0 iguala -0 y 0
    vertices, index = np.unique(flat, axis=0, return_inverse=True)
    return vertices.astype(float), index.reshape(-1, 3).astype(np.int64)


def _read_stl(path: Path) -> Content:
    raw = path.read_bytes()
    out = Content("stl", [])
    count = struct.unpack_from("<I", raw, 80)[0] if len(raw) >= 84 else 0
    # Muchos STL binarios también empiezan por «solid»: manda el tamaño.
    binary = len(raw) >= 84 and (len(raw) == 84 + 50 * count or not (raw.lstrip()[:5].lower() == b"solid" and b"facet" in raw[:4096].lower()))
    if binary:
        fits = (len(raw) - 84) // 50
        if not fits:
            raise _bad(f"«{path.name}» no es un STL, o está cortado.")
        if count > MAX_TRIANGLES:
            raise _too_many()
        if count > fits:
            out.notes["truncated"] += 1
        data = np.frombuffer(raw, np.dtype([("n", "<f4", 3), ("v", "<f4", (3, 3)), ("a", "<u2")]), min(count, fits), 84)
        out.unit = _unit_in(raw[:80])
        v, f = _soup(data["v"].astype(float), out.notes)
        if len(f):
            out.bodies.append(Body(path.stem, v, f))
        return out
    name, rows = "", []
    blocks: list[tuple[str, list[bytes]]] = []
    for line in raw.splitlines():
        word = line.split(None, 1)
        key = word[0].lower() if word else b""
        if key == b"vertex":
            rows.append(word[1])
            if len(rows) > MAX_TRIANGLES * 3:
                raise _too_many()
        elif key == b"solid":
            name, rows = word[1].decode("utf-8", "replace").strip() if len(word) > 1 else "", []
            blocks.append((name, rows))
            out.unit = out.unit or _unit_in(line)
    if not raw.rstrip().lower().split(b"\n")[-1].strip().startswith(b"endsolid"):
        out.notes["truncated"] += 1
    named = len({n for n, _ in blocks if n}) == len(blocks) > 1
    for i, (title, lines) in enumerate(blocks):
        try:
            values = np.array(b" ".join(lines[: len(lines) // 3 * 3]).split(), dtype=float)
            v, f = _soup(values.reshape(-1, 3, 3), out.notes)
        except ValueError as exc:
            raise _bad(f"«{path.name}» tiene números ilegibles.", str(exc)[:200]) from exc
        if len(f):
            out.bodies.append(Body(title if named else path.stem if len(blocks) == 1 else f"{path.stem} {i + 1}", v, f, source=i))
    return out


def _unit_in(text: bytes) -> str | None:
    """Algunos programas escriben «UNITS=mm» en la cabecera."""
    low = text.lower().replace(b" ", b"")
    at = low.find(b"units=")
    if at < 0:
        return None
    return next((u for u in ("mm", "cm", "um", "in", "ft", "m") if low[at + 6:].startswith(u.encode())), None)


# --- 3MF ----------------------------------------------------------------------------------------


@dataclass
class _Object:
    name: str = ""
    kind: str = "model"
    pid: str | None = None
    pindex: int = 0
    vertices: list[float] = field(default_factory=list)
    triangles: list[int] = field(default_factory=list)
    components: list[tuple[str | None, str, np.ndarray]] = field(default_factory=list)
    mesh: tuple[np.ndarray, np.ndarray] | None = None
    source: int = 0


@dataclass
class _Model:
    unit: str = "millimeter"
    objects: dict[str, _Object] = field(default_factory=dict)
    items: list[tuple[str | None, str, np.ndarray]] = field(default_factory=list)
    colors: dict[str, list[str]] = field(default_factory=dict)
    title: str = ""
    extensions: list[str] = field(default_factory=list)


def _matrix(text: str | None) -> np.ndarray:
    """12 números por filas, con el vector a la izquierda: se traspone a la forma habitual."""
    m = np.eye(4)
    if text:
        v = [float(x) for x in text.split()]
        if len(v) != 12 or not np.isfinite(v).all():
            raise _bad("El 3MF tiene una transformación mal escrita.", text[:200])
        m[:3, :] = np.array(v).reshape(4, 3).T
    return m


def _parse(chunks: Any, on_start: Callable[[str, dict[str, str]], None], on_end: Callable[[str, str], None], where: str) -> None:
    """Lectura por trozos, sin DTD ni entidades y sin construir un árbol: una malla grande tiene millones de elementos."""
    parser = expat.ParserCreate()
    text: list[str] = []

    def refuse(*_: Any) -> None:
        raise A3DError("xml_forbidden", "El 3MF declara un DTD o entidades, y eso no se admite.", hint="Un 3MF normal no lo necesita.")

    def start(tag: str, attrs: dict[str, str]) -> None:
        text.clear()
        on_start(tag.rpartition(":")[2], attrs)

    def data(s: str) -> None:
        if len(text) < 50 and not s.isspace():
            text.append(s[:300])

    parser.StartDoctypeDeclHandler = parser.EntityDeclHandler = refuse
    parser.StartElementHandler, parser.CharacterDataHandler = start, data
    parser.EndElementHandler = lambda tag: on_end(tag.rpartition(":")[2], "".join(text).strip())
    try:
        for chunk in chunks:
            parser.Parse(chunk, False)
        parser.Parse(b"", True)
    except expat.ExpatError as exc:
        raise _bad(f"«{where}», dentro del 3MF, no es un XML válido.", str(exc)) from exc
    except (KeyError, ValueError, IndexError) as exc:
        raise _bad(f"«{where}», dentro del 3MF, está incompleto.", str(exc)[:200]) from exc


class _Reader:
    def __init__(self, path: Path, tick: Callable[[], None]) -> None:
        self.tick, self.spent = tick, 0
        try:
            self.zip = zipfile.ZipFile(path)
        except (zipfile.BadZipFile, OSError) as exc:
            raise _bad(f"«{path.name}» no es un 3MF válido.", str(exc)) from exc
        if len(self.zip.namelist()) > MAX_ENTRIES:
            raise _bad("El 3MF tiene demasiados archivos dentro.")
        self.names = {n.casefold().lstrip("/"): n for n in self.zip.namelist()}
        self.triangles = 0

    def has(self, name: str) -> bool:
        return name.casefold().lstrip("/") in self.names

    def chunks(self, name: str) -> Any:
        """Cuenta lo que sale de verdad, no lo que la cabecera del ZIP dice."""
        try:
            with self.zip.open(self.names[name.casefold().lstrip("/")]) as f:
                while part := f.read(1 << 20):
                    self.spent += len(part)
                    if self.spent > MAX_XML:
                        raise A3DError("mesh_too_large", "El 3MF ocupa demasiado al descomprimirlo.")
                    self.tick()
                    yield part
        except (zipfile.BadZipFile, zipfile.LargeZipFile, RuntimeError, NotImplementedError, OSError, EOFError, zipfile.zlib.error) as exc:
            raise _bad("El 3MF está dañado o cifrado.", str(exc)[:200]) from exc

    def root(self) -> str:
        found: list[str] = []

        def start(tag: str, a: dict[str, str]) -> None:
            if tag == "Relationship" and a.get("Type", "").endswith("/3dmodel"):
                found.append(a.get("Target", ""))

        if self.has("_rels/.rels"):
            _parse(self.chunks("_rels/.rels"), start, lambda *_: None, "_rels/.rels")
        for name in [*found, "3D/3dmodel.model"]:
            if self.has(name):
                return posixpath.normpath(name.lstrip("/"))
        raise _bad("El 3MF no contiene ningún modelo.")

    def model(self, name: str) -> _Model:
        out, group, current = _Model(), [""], [_Object()]
        meta = [""]

        def start(tag: str, a: dict[str, str]) -> None:
            obj = current[0]
            if tag == "vertex":
                obj.vertices += (float(a["x"]), float(a["y"]), float(a["z"]))
                if len(obj.vertices) > MAX_TRIANGLES * 9:
                    raise _too_many()
            elif tag == "triangle":
                obj.triangles += (int(a["v1"]), int(a["v2"]), int(a["v3"]))
                self.triangles += 1
                if self.triangles > MAX_TRIANGLES:
                    raise _too_many()
            elif tag == "model":
                out.unit = a.get("unit", "millimeter")
                out.extensions = a.get("requiredextensions", "").split()
            elif tag == "object":
                current[0] = _Object(a.get("name", ""), a.get("type", "model"), a.get("pid"), int(a.get("pindex") or 0))
                out.objects[a["id"]] = current[0]
            elif tag in ("component", "item"):
                path = next((v for k, v in a.items() if k.rpartition(":")[2] == "path"), None)
                (obj.components if tag == "component" else out.items).append((path, a["objectid"], _matrix(a.get("transform"))))
            elif tag in ("basematerials", "colorgroup"):
                group[0] = a["id"]
                out.colors[a["id"]] = []
            elif tag in ("base", "color"):
                out.colors.setdefault(group[0], []).append(a.get("displaycolor") or a.get("color") or "")
            elif tag == "metadata":
                meta[0] = a.get("name", "")

        def end(tag: str, text: str) -> None:
            if tag == "metadata" and meta[0] == "Title":
                out.title = text[:120]

        _parse(self.chunks(name), start, end, name)
        return out

    def names_from_slicer(self) -> dict[str, str]:
        """Bambu Studio y OrcaSlicer guardan el nombre de cada objeto en un archivo aparte."""
        out: dict[str, str] = {}
        inside = [""]

        def start(tag: str, a: dict[str, str]) -> None:
            if tag == "object":
                inside[0] = a.get("id", "")
            elif tag == "part":
                inside[0] = a.get("id", "")
            elif tag == "metadata" and a.get("key") == "name" and inside[0] and a.get("value"):
                out.setdefault(inside[0], a["value"][:120])

        if self.has("Metadata/model_settings.config"):
            try:
                _parse(self.chunks("Metadata/model_settings.config"), start, lambda *_: None, "model_settings.config")
            except A3DError:
                return {}  # Solo son nombres.
        return out


def _hex(color: str) -> str | None:
    c = color.strip().lower()[:7]
    return c if len(c) == 7 and c[0] == "#" and all(x in "0123456789abcdef" for x in c[1:]) else None


def _read_3mf(path: Path, tick: Callable[[], None]) -> Content:
    reader = _Reader(path, tick)
    with reader.zip:
        main = reader.root()
        models = {main: reader.model(main)}
        names = reader.names_from_slicer()
        root = models[main]
        if root.unit not in UNITS_3MF:
            raise _bad(f"El 3MF usa una unidad desconocida: «{root.unit[:40]}».")
        out = Content("3mf", [], UNITS_3MF[root.unit], root.title)
        if set(root.extensions) - {"p", "m"}:
            out.notes["extensions"] += 1
        serial = [0]

        def place(where: str, ref: str | None, oid: str, m: np.ndarray, label: str, stack: tuple[tuple[str, str], ...]) -> None:
            file = posixpath.normpath(ref.lstrip("/")) if ref else where
            if (file, oid) in stack or len(stack) > 24:
                raise _bad("El 3MF tiene objetos que se contienen a sí mismos.")
            if file not in models:
                if not reader.has(file) or len(models) > 500:
                    raise _bad(f"Al 3MF le falta «{file[:120]}».")
                models[file] = reader.model(file)
            model = models[file]
            if oid not in model.objects:
                raise _bad(f"El 3MF usa el objeto {oid[:20]}, que no existe.")
            obj = model.objects[oid]
            if obj.kind not in ("model", "surface", "solidsupport", "support", "other"):
                raise _bad(f"El 3MF tiene un tipo de objeto desconocido: {obj.kind[:40]}.")
            if obj.kind in ("support", "solidsupport", "other"):
                out.notes["skipped"] += 1
                return
            name = obj.name or names.get(oid, "") or label
            if obj.components:
                for sub, child, local in obj.components:
                    place(file, sub, child, m @ local, name, (*stack, (file, oid)))
                return
            if not obj.triangles:
                return
            if obj.mesh is None:
                v = np.array(obj.vertices, float).reshape(-1, 3)
                f = np.array(obj.triangles, np.int64).reshape(-1, 3)
                if f.min() < 0 or f.max() >= len(v):
                    raise _bad("El 3MF tiene triángulos que apuntan a vértices que no existen.")
                v2, f2 = _soup(v[f], out.notes)
                obj.mesh, obj.vertices, obj.triangles = (v2, f2), [], [1]
                serial[0] += 1
                obj.source = serial[0]
            if len(out.bodies) >= MAX_ITEMS:
                raise A3DError("mesh_too_large", f"El 3MF coloca más de {MAX_ITEMS} objetos.")
            palette = model.colors.get(obj.pid or "", [])
            color = _hex(palette[obj.pindex]) if 0 <= obj.pindex < len(palette) else None
            if len(obj.mesh[1]):
                out.bodies.append(Body(name, *obj.mesh, color=color, matrix=m, source=obj.source))

        for ref, oid, m in root.items:
            place(main, ref, oid, m, "", ())
        if not root.items:  # Sin sección «build»: se toman los objetos que nadie usa como parte de otro.
            used = {c for o in root.objects.values() for _, c, _ in o.components}
            for oid in root.objects:
                if oid not in used:
                    place(main, None, oid, IDENTITY, "", ())
    return out
