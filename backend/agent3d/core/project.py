"""Proyecto abierto: documento, sesión, historial y lectura/escritura del formato .a3d."""

from __future__ import annotations

import io
import json
import math
import os
import re
import tempfile
import time
import uuid
import zipfile
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any, Literal

from build123d import Compound, Shape, export_step, import_step
from pydantic import ValidationError

from .. import __version__
from .errors import A3DError
from .geometry import GeometryStore, MeshData
from .materials import default_materials
from .models import SCHEMA_VERSION, Document, Geometry, HistoryInfo, Manifest, Model, Session

DICT_SECTIONS = ("geometries", "groups", "parts", "materials", "joints", "couplings", "annotations", "cables", "ext")
MAX_ENTRY = 1_500_000_000
MAX_TOTAL = 3_000_000_000
MAX_ENTRIES = 20_000
_ENTRY = re.compile(
    r"^(manifest\.json|geometria\.step|anotaciones/[\w.\-]+|mallas/[\w.\-]+\.a3dm|versiones/[\w.\-]+\.json|resultados/[\w.\-]+(/[\w.\-]+)*)$"
)


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:8]}"


def clone_document(doc: Document) -> Document:
    """Copia de trabajo. Las geometrías son inmutables, así que solo se copia su diccionario."""
    copy = doc.model_copy()
    for section in ("groups", "parts", "materials", "joints", "couplings", "annotations", "cables"):
        setattr(copy, section, {k: v.model_copy(deep=True) for k, v in getattr(doc, section).items()})
    copy.geometries = dict(doc.geometries)
    copy.steps = [s.model_copy(deep=True) for s in doc.steps]
    copy.ext = json.loads(json.dumps(doc.ext))
    return copy


def diff_document(old: Document, new: Document) -> dict[str, Any]:
    """Cambios por sección: {parts: {set: {...}, remove: [...]}, steps: [...], name: ...}"""
    patch: dict[str, Any] = {}
    for section in DICT_SECTIONS:
        a, b = getattr(old, section), getattr(new, section)
        changed = {k: v for k, v in b.items() if k not in a or (a[k] is not v and a[k] != v)}
        removed = [k for k in a if k not in b]
        if changed or removed:
            patch[section] = {
                "set": {k: v.model_dump() if hasattr(v, "model_dump") else v for k, v in changed.items()},
                "remove": removed,
            }
    if old.steps != new.steps:
        patch["steps"] = [s.model_dump() for s in new.steps]
    for field in ("id", "name"):
        if getattr(old, field) != getattr(new, field):
            patch[field] = getattr(new, field)
    return patch


def check_document(doc: Document) -> None:
    """Integridad referencial. Se ejecuta tras cada cambio y al abrir archivos."""

    def bad(what: str, **details: Any) -> A3DError:
        return A3DError("document_invalid", what, details=details,
                        hint="El cambio se descartó; el documento no se modificó.")

    for section in ("geometries", "groups", "parts", "materials", "joints", "couplings", "annotations", "cables"):
        for key, value in getattr(doc, section).items():
            if key != value.id:
                raise bad(f"El identificador «{key}» no coincide con su contenido.", section=section)
    for g in doc.groups.values():
        seen, cur = {g.id}, g.parent
        while cur is not None:
            if cur in seen:
                raise bad(f"El grupo «{g.name}» se contiene a sí mismo.", group=g.id)
            if cur not in doc.groups:
                raise bad(f"El grupo «{g.name}» apunta a un grupo que no existe.", group=g.id, parent=cur)
            seen.add(cur)
            cur = doc.groups[cur].parent
    for p in doc.parts.values():
        if p.geometry not in doc.geometries:
            raise bad(f"La pieza «{p.name}» no tiene geometría.", part=p.id, geometry=p.geometry)
        if p.parent is not None and p.parent not in doc.groups:
            raise bad(f"La pieza «{p.name}» está en un grupo que no existe.", part=p.id, parent=p.parent)
        if p.material is not None and p.material not in doc.materials:
            raise bad(f"La pieza «{p.name}» usa un material que no existe.", part=p.id, material=p.material)
    for j in doc.joints.values():
        for ref in (j.parent, j.child):
            if ref is not None and ref not in doc.parts:
                raise bad(f"La junta «{j.name}» une una pieza que no existe.", joint=j.id, part=ref)
        if j.parent == j.child:
            raise bad(f"La junta «{j.name}» une una pieza consigo misma.", joint=j.id)
    for c in doc.couplings.values():
        if c.first == c.second or c.first not in doc.joints or c.second not in doc.joints:
            raise bad(f"El acople «{c.name}» apunta a una junta que no existe.", coupling=c.id)
        if not math.isfinite(c.ratio) or c.ratio == 0:
            raise bad(f"El acople «{c.name}» no tiene una relación válida.", coupling=c.id)
    ids = [s.id for s in doc.steps]
    if len(ids) != len(set(ids)):
        raise bad("Hay pasos de armado con el mismo identificador.")
    for s in doc.steps:
        missing = [p for p in s.parts if p not in doc.parts]
        if missing:
            raise bad(f"El paso «{s.title}» usa piezas que no existen.", step=s.id, parts=missing)
        if lost := [c for c in s.cables if c not in doc.cables]:
            raise bad(f"El paso «{s.title}» usa cables que no existen.", step=s.id, cables=lost)


class Version(Model):
    """Copia con nombre del documento. Se guarda en el .a3d, fuera del historial de deshacer."""

    id: str
    name: str
    note: str = ""
    author: Literal["human", "agent", "system"] = "human"
    auto: bool = False
    created: str
    document: Document


@dataclass
class _Change:
    label: str
    before: Document
    after: Document


class Project:
    def __init__(self) -> None:
        self.document = Document(id=new_id("doc"), name="Sin título", materials=default_materials())
        self.session = Session()
        self.geometry = GeometryStore()
        self.path: Path | None = None
        self.revision = 0
        self.saved_revision = 0
        self.results: dict[str, bytes] = {}
        self.checkpoints: dict[str, Document] = {}
        self.versions: dict[str, Version] = {}  # De la más antigua a la más reciente
        self._touched = False
        self._undo: list[_Change] = []
        self._redo: list[_Change] = []
        self._step: tuple[tuple[str, ...], bytes] | None = None

    @property
    def dirty(self) -> bool:
        return self._touched or self.revision != self.saved_revision

    def touch(self) -> None:
        """Hay algo que guardar aunque el documento no haya cambiado."""
        self._touched = True

    @property
    def history(self) -> HistoryInfo:
        return HistoryInfo(
            can_undo=bool(self._undo),
            can_redo=bool(self._redo),
            undo_label=self._undo[-1].label if self._undo else None,
            redo_label=self._redo[-1].label if self._redo else None,
        )

    def commit(self, label: str, after: Document, *, merge: bool = False) -> dict[str, Any]:
        """Sustituye el documento. `merge` une el cambio con el anterior si tiene la misma etiqueta."""
        check_document(after)
        patch = diff_document(self.document, after)
        if not patch:
            return patch
        if merge and self._undo and self._undo[-1].label == label:
            self._undo[-1].after = after
        else:
            self._undo.append(_Change(label, self.document, after))
            del self._undo[:-200]
        self._redo.clear()
        self.document = after
        self.revision += 1
        return patch

    def cache(self, after: Document) -> dict[str, Any]:
        """Sustituye el documento con datos que se pueden rehacer solos: no entra en el historial ni deja el proyecto sin guardar."""
        check_document(after)
        patch = diff_document(self.document, after)
        if not patch:
            return patch
        clean = self.revision == self.saved_revision
        self.document = after
        self.revision += 1
        if clean:
            self.saved_revision = self.revision
        return patch

    def undo(self) -> tuple[str, dict[str, Any]]:
        if not self._undo:
            raise A3DError("nothing_to_undo", "No hay nada que deshacer.")
        change = self._undo.pop()
        self._redo.append(change)
        return change.label, self._swap(change.before)

    def redo(self) -> tuple[str, dict[str, Any]]:
        if not self._redo:
            raise A3DError("nothing_to_redo", "No hay nada que rehacer.")
        change = self._redo.pop()
        self._undo.append(change)
        return change.label, self._swap(change.after)

    def _swap(self, target: Document) -> dict[str, Any]:
        patch = diff_document(self.document, target)
        self.document = target
        self.revision += 1
        return patch

    # --- .a3d -------------------------------------------------------------------------------

    def _step_bytes(self, ids: tuple[str, ...]) -> bytes:
        if self._step and self._step[0] == ids:
            return self._step[1]
        children = []
        for gid in ids:
            wrapped = self.geometry.shape(gid).wrapped
            child = Compound(wrapped) if wrapped.ShapeType().name == "TopAbs_COMPOUND" else Shape.cast(wrapped)
            child.label = gid
            children.append(child)
        root = Compound(label="agent3d", children=children)
        buf = io.BytesIO()
        if not export_step(root, buf):
            raise A3DError("step_write_failed", "OpenCascade no pudo escribir la geometría.", status=500)
        self._step = (ids, buf.getvalue())
        return self._step[1]

    def save(self, path: Path) -> None:
        doc = clone_document(self.document)
        # Un plugin puede pedir que se guarden otras formas: ext[plugin]["geometries"].
        used = {p.geometry for p in doc.parts.values()} | {g for v in doc.ext.values() for g in v.get("geometries", [])}
        doc.geometries = {k: v for k, v in doc.geometries.items() if k in used}
        old = {k: g for v in self.versions.values() for k, g in v.document.geometries.items() if k not in doc.geometries}
        manifest = Manifest(
            generator=f"Agent3D {__version__}",
            saved=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            document=doc,
            view=self.session.model_dump(exclude={"selection"}),
        )
        path.parent.mkdir(parents=True, exist_ok=True)
        # Se escribe aparte y se renombra: un fallo a medias nunca daña el archivo anterior.
        fd, tmp = tempfile.mkstemp(suffix=".tmp", dir=path.parent)
        try:
            with os.fdopen(fd, "wb") as raw, zipfile.ZipFile(raw, "w", zipfile.ZIP_DEFLATED, compresslevel=5) as z:
                z.writestr("manifest.json", manifest.model_dump_json(indent=1))
                if old:
                    z.writestr("versiones/geometrias.json", json.dumps({k: g.model_dump() for k, g in old.items()}))
                for v in self.versions.values():
                    # Las geometrías se comparten: cada versión solo guarda sus ids.
                    data = v.model_dump()
                    data["document"]["geometries"] = {}
                    data["geometries"] = sorted(v.document.geometries)
                    z.writestr(f"versiones/{v.id}.json", json.dumps(data, ensure_ascii=False))
                if every := {**doc.geometries, **old}:
                    if ids := tuple(sorted(k for k, g in every.items() if g.source == "brep")):
                        z.writestr("geometria.step", self._step_bytes(ids))
                    for gid in sorted(every):
                        z.writestr(f"mallas/{gid}.a3dm", self.geometry.mesh(gid).encode())
                for name, data in self.results.items():
                    z.writestr(f"resultados/{name}", data)
            os.replace(tmp, path)
        except BaseException:
            Path(tmp).unlink(missing_ok=True)
            raise
        self.path = path
        self.saved_revision = self.revision
        self._touched = False

    @classmethod
    def load(cls, path: Path) -> Project:
        try:
            with zipfile.ZipFile(path) as z:
                return cls._load(z, path)
        except zipfile.BadZipFile as exc:
            raise A3DError("a3d_corrupt", "El archivo no es un proyecto .a3d válido o está dañado.",
                           hint="Prueba con una copia anterior o vuelve a importar el STEP.") from exc

    @classmethod
    def _load(cls, z: zipfile.ZipFile, path: Path) -> Project:
        infos = [i for i in z.infolist() if not i.is_dir()]
        if len(infos) > MAX_ENTRIES or sum(i.file_size for i in infos) > MAX_TOTAL:
            raise A3DError("a3d_too_large", "El proyecto supera el tamaño máximo admitido.")
        names = set()
        for i in infos:
            if not _ENTRY.match(i.filename) or ".." in PurePosixPath(i.filename).parts or i.file_size > MAX_ENTRY:
                raise A3DError("a3d_unsafe", "El proyecto contiene archivos no permitidos.",
                               details={"entry": i.filename[:200]})
            names.add(i.filename)
        if "manifest.json" not in names:
            raise A3DError("a3d_corrupt", "Falta manifest.json dentro del proyecto.")
        try:
            data = json.loads(z.read("manifest.json"))
            version = data.get("version") if isinstance(data, dict) else None
            if isinstance(version, int) and version > SCHEMA_VERSION:
                raise A3DError("a3d_newer", "El proyecto se guardó con una versión más nueva de Agent3D.",
                               hint="Actualiza Agent3D para abrirlo.")
            manifest = Manifest.model_validate(data)
        except (json.JSONDecodeError, UnicodeDecodeError) as exc:
            raise A3DError("a3d_corrupt", "manifest.json no se puede leer.") from exc
        except ValidationError as exc:
            raise A3DError("a3d_invalid", "manifest.json no cumple el formato.",
                           details=[{"at": ".".join(map(str, e["loc"])), "error": e["msg"]} for e in exc.errors()[:20]]) from exc
        doc = manifest.document
        check_document(doc)
        project = cls()
        try:
            stored = {n: json.loads(z.read(n)) for n in sorted(names) if n.startswith("versiones/")}
            old = {k: Geometry.model_validate(g) for k, g in stored.pop("versiones/geometrias.json", {}).items()}
        except (ValueError, AttributeError) as exc:
            raise A3DError("a3d_invalid", "Las versiones guardadas no cumplen el formato.", details=str(exc)[:500]) from exc
        every = {**old, **doc.geometries}
        for gid, meta in every.items():
            if gid != meta.id:
                raise A3DError("a3d_invalid", "Hay una geometría con el identificador cambiado.", details={"geometry": gid})
            if meta.source == "mesh":
                if f"mallas/{gid}.a3dm" not in names:
                    raise A3DError("a3d_corrupt", "Falta una malla dentro del proyecto.", details={"missing": gid})
                every[gid] = project.geometry.add_mesh(MeshData.decode(z.read(f"mallas/{gid}.a3dm")), meta=meta)
        if exact := {k: g for k, g in every.items() if g.source == "brep"}:
            if "geometria.step" not in names:
                raise A3DError("a3d_corrupt", "Falta geometria.step dentro del proyecto.")
            step = z.read("geometria.step")
            with tempfile.TemporaryDirectory() as tmp:
                file = Path(tmp) / "g.step"
                file.write_bytes(step)
                try:
                    root = import_step(file)
                except Exception as exc:
                    raise A3DError("step_invalid", "La geometría guardada no se puede leer.", details=str(exc)) from exc
            shapes = {s.label: s for s in ([root] if root.label in exact else root.children)}
            missing = [g for g in exact if g not in shapes]
            if missing:
                raise A3DError("a3d_corrupt", "Faltan geometrías en geometria.step.", details={"missing": missing[:20]})
            for gid, meta in exact.items():
                every[gid] = project.geometry.add(_detach(shapes[gid]), meta=meta)
        doc.geometries = {k: every[k] for k in doc.geometries}
        try:
            for data in stored.values():
                ids = data.pop("geometries")
                version = Version.model_validate(data)
                version.document.geometries = {k: every[k] for k in ids}
                check_document(version.document)
                project.versions[version.id] = version
        except (ValueError, KeyError, TypeError, AttributeError, A3DError) as exc:
            raise A3DError("a3d_invalid", "Las versiones guardadas no cumplen el formato.", details=str(exc)[:500]) from exc
        project.versions = dict(sorted(project.versions.items(), key=lambda kv: kv[1].created))
        for name in names:
            if name.startswith("resultados/"):
                project.results[name.removeprefix("resultados/")] = z.read(name)
        project.document = doc
        try:
            project.session = Session.model_validate(manifest.view)
        except ValidationError:
            project.session = Session()  # La vista es prescindible: se abre con la predeterminada.
        project.path = path
        return project


def _detach(shape: Shape) -> Shape:
    shape.parent = None
    return shape


__all__ = ["Project", "MeshData", "check_document", "clone_document", "diff_document", "new_id"]
