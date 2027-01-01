"""Proyecto abierto: documento, sesión, historial y lectura/escritura del formato .a3d."""

from __future__ import annotations

import copy
import hashlib
import io
import json
import logging
import math
import os
import re
import tempfile
import time
import uuid
import zipfile
import zlib
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any, Literal

from build123d import Compound, Shape, export_step, import_step
from pydantic import ValidationError

from .. import __version__
from .errors import A3DError
from .geometry import GeometryStore, MeshData
from .materials import default_materials
from .models import SCHEMA_VERSION, Actor, Document, Geometry, HistoryInfo, Manifest, Model, Session
from .sharing import WHO, Key, Leaves, Touch, apply, clashes, head, leaves, name_of
from .shelf import Shelf

log = logging.getLogger("agent3d.project")

DICT_SECTIONS = ("geometries", "groups", "parts", "materials", "joints", "couplings", "annotations", "cables", "ext")
MAX_ENTRY = 1_500_000_000
MAX_TOTAL = 3_000_000_000
MAX_ENTRIES = 20_000
_ENTRY = re.compile(
    r"^(manifest\.json|geometria\.step|anotaciones/[\w.\-]+|mallas/[\w.\-]+\.a3dm|versiones/[\w.\-]+\.json|resultados/[\w.\-]+(/[\w.\-]+)*)$"
)


# Archivos de un plugin que solo se guardan si el documento, o alguna versión, los usa. Prefijo → los que usa un documento.
FILES: dict[str, Callable[[Document], set[str]]] = {}


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:8]}"


def clone_document(doc: Document) -> Document:
    """Copia de trabajo. Las geometrías son inmutables, así que solo se copia su diccionario."""
    new = doc.model_copy()
    for section in ("groups", "parts", "materials", "joints", "couplings", "annotations", "cables"):
        setattr(new, section, {k: v.model_copy(deep=True) for k, v in getattr(doc, section).items()})
    new.geometries = dict(doc.geometries)
    new.steps = [s.model_copy(deep=True) for s in doc.steps]
    new.ext = json.loads(json.dumps(doc.ext))
    return new


# Qué clase de datos guarda cada plugin en `ext`. Un archivo tocado a mano o a medias puede traer otra cosa.
_EXT: dict[str, dict[str, type]] = {
    "fea": {"studies": list}, "checks": {"items": dict}, "scenes": {"items": dict, "demos": dict, "places": dict},
    "print": {"include": dict, "quat": dict, "recipe": dict, "straight": dict}, "measure": {"items": dict}, "making": {"parts": dict},
    "retouch": {"parts": dict}, "forge": {"parts": dict, "sets": dict, "geometries": list}, "fits": {"coupons": list, "measures": list},
    "verify": {"accepted": dict}, "cnc": {"marks": list}, "panels": {"items": list}, "notes": {"then": dict, "suggestions": list}, "cables": {"assumed_radius": list},
    "importer": {"sources": dict, "up": dict}, "gestures": {"steps": dict, "library": dict},
    "photos": {"items": dict},
}


ANOTHER = "Prueba con una copia anterior o vuelve a importar el STEP."


def mend_ext(doc: Document) -> list[str]:
    """Quita de `ext` lo que no se puede leer, para que lo demás del proyecto se abra y funcione. Devuelve qué quitó."""
    lost = []
    for name, value in doc.ext.items():
        for key, kind in _EXT.get(name, {}).items():
            if key in value and not isinstance(value[key], kind):
                del value[key]
                lost.append(f"{name}.{key}")
    return lost


def used_geometries(doc: Document) -> set[str]:
    """Las de las piezas y las que un plugin pide guardar en ext[plugin]["geometries"]."""
    return {p.geometry for p in doc.parts.values()} | {g for v in doc.ext.values() if isinstance(v, dict) for g in v.get("geometries") or []}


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
    actor: Actor = "system"
    by: str | None = None
    id: str = ""
    reverts: str | None = None  # Deshace (o rehace) ese otro cambio
    known: Leaves | None = None

    def changes(self) -> Leaves:
        if self.known is None:
            self.known = leaves(self.before, self.after)
        return self.known


def keep_plan(target: Document, current: Document) -> Document:
    """El reparto del trabajo entre varias IA no es diseño: volver atrás no lo cambia."""
    if target.ext.get("team") == current.ext.get("team"):
        return target
    out = target.model_copy()
    out.ext = {k: v for k, v in target.ext.items() if k != "team"}
    if "team" in current.ext:
        out.ext["team"] = current.ext["team"]
    return out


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
        self.damaged: list[str] = []  # Lo que venía dañado en el archivo y no se pudo leer
        self.shared = False  # Con varias IA a la vez, cada cual deshace lo suyo
        self.touched: dict[Key, dict[Key, Touch]] = {}  # Quién tocó por última vez cada hoja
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
        if self.shared:
            last, again = self._own("human", None), self._own_undone("human", None)
            return HistoryInfo(can_undo=last is not None, can_redo=again is not None, undo_label=last.label if last else None, redo_label=again.label if again else None)
        return HistoryInfo(
            can_undo=bool(self._undo),
            can_redo=bool(self._redo),
            undo_label=self._undo[-1].label if self._undo else None,
            redo_label=self._redo[-1].label if self._redo else None,
        )

    def commit(self, label: str, after: Document, *, merge: bool = False, actor: Actor = "system", reverts: str | None = None) -> dict[str, Any]:
        """Sustituye el documento. `merge` une el cambio con el anterior si tiene la misma etiqueta y el mismo autor."""
        check_document(after)
        # Una forma que dejó de usarse sale del documento; la guardan el historial y las versiones.
        used = used_geometries(after)
        after.geometries = {k: g for k, g in after.geometries.items() if k in used or k not in self.document.geometries}
        patch = diff_document(self.document, after)
        if not patch:
            return patch
        by, last = WHO.get() if actor == "agent" else None, self._undo[-1] if self._undo else None
        if merge and last and (last.label, last.actor, last.by, last.reverts) == (label, actor, by, None) and last.after is self.document:
            last.after, last.known = after, None
        else:
            self._undo.append(_Change(label, self.document, after, actor, by, new_id("u"), reverts))
            del self._undo[:-200]
        self._redo.clear()
        self._replace(after, label, actor, by)
        if self.revision % 25 == 0:
            self.tidy()
        return patch

    def tidy(self, idle: float = 600.0) -> int:
        """Suelta de la memoria las formas a las que ya no se puede volver."""
        docs = [self.document, *self.checkpoints.values(), *(v.document for v in self.versions.values()), *(d for c in (*self._undo, *self._redo) for d in (c.before, c.after))]
        return self.geometry.sweep({g for d in docs for g in d.geometries}, idle)

    def _replace(self, after: Document, label: str, actor: Actor, by: str | None) -> None:
        before, self.document = self.document, after
        self.revision += 1
        touch = Touch(self.revision, actor, by, label, time.time())
        for key in leaves(before, after):
            self.touched.setdefault(head(key), {})[key] = touch

    def cache(self, after: Document) -> dict[str, Any]:
        """Sustituye el documento con datos que se pueden rehacer solos: no entra en el historial ni deja el proyecto sin guardar."""
        check_document(after)
        patch = diff_document(self.document, after)
        if not patch:
            return patch
        clean = self.revision == self.saved_revision
        self._replace(after, "", "system", None)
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
        target = keep_plan(target, self.document)
        patch = diff_document(self.document, target)
        self._replace(target, "Deshacer", "human", None)
        return patch

    # --- Deshacer lo propio -----------------------------------------------------------------

    def _live(self) -> set[str]:
        """Cambios que siguen puestos: nadie los ha deshecho, o se deshicieron y se rehicieron."""
        out: set[str] = set()
        dead: set[str] = set()
        for c in reversed(self._undo):
            if c.id not in dead:
                out.add(c.id)
                if c.reverts:
                    dead.add(c.reverts)
        return out

    def _own(self, actor: Actor, by: str | None) -> _Change | None:
        live = self._live()
        return next((c for c in reversed(self._undo) if (c.actor, c.by) == (actor, by) and c.reverts is None and c.id in live), None)

    def _own_undone(self, actor: Actor, by: str | None) -> _Change | None:
        """El que se deshizo el último, si después no se hizo otra cosa."""
        live, table = self._live(), {c.id: c for c in self._undo}
        for c in reversed(self._undo):
            if (c.actor, c.by) != (actor, by) or c.id not in live:
                continue
            if c.reverts is None:
                return None
            if (first := table.get(c.reverts)) and first.reverts is None:
                return c
        return None

    def undo_own(self, actor: Actor, by: str | None, *, redo: bool = False) -> tuple[_Change, Document]:
        """El documento sin el último cambio de ese autor (con `redo`, con el último que deshizo). No lo aplica.
        Falla si alguien cambió después lo mismo o se apoyó en ello."""
        change = self._own_undone(actor, by) if redo else self._own(actor, by)
        if change is None:
            raise A3DError("nothing_to_redo" if redo else "nothing_to_undo", "No hay nada tuyo que rehacer." if redo else "No hay nada tuyo que deshacer.", status=409,
                           hint="Con varias IA a la vez, cada una deshace solo lo suyo.")
        mine, live = {k: (after, before) for k, (before, after) in change.changes().items()}, self._live()
        later = self._undo[self._undo.index(change) + 1:]
        now = leaves(change.after, self.document)
        for c in reversed(later):
            if (c.actor, c.by) == (actor, by) or c.id not in live or not (found := clashes(mine, c.changes())):
                continue
            if all(k in mine and k not in now for k in found):
                continue  # Lo tocaron, pero ahora está como quedó entonces
            who = f"«{c.by}»" if c.by else "la persona" if c.actor == "human" else "otra IA"
            raise A3DError("built_on_top", f"No se deshace «{change.label}»: después, {who} cambió {name_of(found[0], self.document, c.after)} («{c.label}»).", status=409,
                           hint="No se ha cambiado nada. Pide a quien lo hizo que lo quite antes, o cambia lo tuyo hacia delante.", details={"by": c.by or c.actor, "label": c.label})
        out = clone_document(self.document)
        out.geometries.update({k: v for d in (change.before, change.after) for k, v in d.geometries.items() if k not in out.geometries})
        apply(out, mine)
        try:
            check_document(out)
        except A3DError as exc:
            raise A3DError("built_on_top", f"No se deshace «{change.label}»: hay algo que depende de ello. {exc.message}", status=409, hint="No se ha cambiado nada.") from exc
        return change, keep_plan(out, self.document)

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

    def photo(self) -> Project:
        """El proyecto tal como está ahora, para escribirlo sin parar a nadie. Los documentos no se modifican: se sustituyen."""
        twin = copy.copy(self)
        twin.versions, twin.results = dict(self.versions), dict(self.results)
        return twin

    def save(self, path: Path, shelf: Shelf | None = None) -> None:
        doc = clone_document(self.document)
        used = used_geometries(doc)
        doc.geometries = {k: v for k, v in doc.geometries.items() if k in used}
        old = {k: g for v in self.versions.values() for k, g in v.document.geometries.items() if k not in doc.geometries}
        manifest = Manifest(
            generator=f"Agent3D {__version__}",
            saved=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            document=doc,
            view=self.session.model_dump(exclude={"selection"}),
        )
        # Se escribe aparte y se renombra: un fallo a medias nunca daña el archivo anterior.
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            fd, tmp = tempfile.mkstemp(suffix=".tmp", dir=path.parent)
        except OSError as exc:
            raise _unwritten(path, exc) from exc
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
                every = {**doc.geometries, **old}
                if every:
                    if ids := tuple(sorted(k for k, g in every.items() if g.source == "brep")):
                        z.writestr("geometria.step", self._step_bytes(ids))
                    for gid in sorted(every):
                        z.writestr(f"mallas/{gid}.a3dm", self.geometry.mesh(gid).encode())
                docs = [doc, *(v.document for v in self.versions.values())]
                for name, data in self.results.items():
                    if (uses := next((f for prefix, f in FILES.items() if name.startswith(prefix)), None)) and not any(name in uses(d) for d in docs):
                        continue  # Lo que se quitó no viaja dentro del archivo
                    z.writestr(f"resultados/{name}", data)
            os.replace(tmp, path)
        except BaseException as exc:
            Path(tmp).unlink(missing_ok=True)
            if isinstance(exc, OSError):  # Disco lleno, archivo abierto en otro programa, sin permiso
                raise _unwritten(path, exc) from exc
            raise
        self.path = path
        self.saved_revision = self.revision
        self._touched = False
        if every and self._step:
            _shelve(self, shelf, self._step[1], {k: g for k, g in every.items() if g.source == "brep"})

    @classmethod
    def load(cls, path: Path, shelf: Shelf | None = None) -> Project:
        """`shelf` guarda en el equipo lo ya leído: abrir otra vez el mismo proyecto no vuelve a interpretar su STEP."""
        try:
            with zipfile.ZipFile(path) as z:
                return cls._load(z, path, shelf)
        except (zipfile.BadZipFile, zlib.error, EOFError, NotImplementedError) as exc:
            raise A3DError("a3d_corrupt", "El archivo no es un proyecto .a3d válido o está dañado.", hint=ANOTHER) from exc
        except OSError as exc:
            raise A3DError("a3d_unreadable", f"No se puede leer «{path.name}»: {exc.strerror or exc}.", hint="Mira si lo tiene abierto otro programa o si falta permiso, y repite.") from exc

    @classmethod
    def _load(cls, z: zipfile.ZipFile, path: Path, shelf: Shelf | None = None) -> Project:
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
            raise A3DError("a3d_corrupt", "Falta manifest.json dentro del proyecto.", hint=ANOTHER)
        try:
            data = json.loads(z.read("manifest.json"))
            version = data.get("version") if isinstance(data, dict) else None
            if isinstance(version, int) and version > SCHEMA_VERSION:
                raise A3DError("a3d_newer", "El proyecto se guardó con una versión más nueva de Agent3D.",
                               hint="Actualiza Agent3D para abrirlo.", details={"format": version, "reads_up_to": SCHEMA_VERSION})
            manifest = Manifest.model_validate(data)
        except (json.JSONDecodeError, UnicodeDecodeError) as exc:
            raise A3DError("a3d_corrupt", "manifest.json no se puede leer.", hint=ANOTHER) from exc
        except ValidationError as exc:
            errors = exc.errors()
            details = [{"at": ".".join(map(str, e["loc"])), "error": e["msg"]} for e in errors[:20]]
            if all(e["type"] == "extra_forbidden" for e in errors):  # Nada está mal: solo hay campos de más, como en un proyecto hecho mientras se desarrollaba
                raise A3DError("a3d_newer", "El proyecto trae datos que esta versión de Agent3D no conoce.",
                               hint="Lo normal es que se guardara con una más nueva: actualiza Agent3D para abrirlo.", details=details) from exc
            raise A3DError("a3d_invalid", "manifest.json no cumple el formato.", details=details) from exc
        doc = manifest.document
        damaged = mend_ext(doc)
        check_document(doc)
        for key, m in default_materials().items():
            doc.materials.setdefault(key, m)  # Los que se añadieron al catálogo después de guardarlo
        project = cls()
        # Una versión antigua o un resultado estropeados no impiden abrir el diseño: se dejan fuera y se dice cuáles.
        stored, old = {}, {}
        for n in sorted(names):
            if not n.startswith("versiones/"):
                continue
            try:
                if n == "versiones/geometrias.json":
                    old = {k: Geometry.model_validate(g) for k, g in json.loads(z.read(n)).items()}
                else:
                    stored[n] = json.loads(z.read(n))
            except (ValueError, AttributeError, zipfile.BadZipFile, zlib.error, EOFError):
                damaged.append(n)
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
                raise A3DError("a3d_corrupt", "Falta geometria.step dentro del proyecto.", hint=ANOTHER)
            step = z.read("geometria.step")
            if (ready := _unshelve(project, shelf, step, exact)) is not None:
                every.update(ready)
                exact = {}
        if exact:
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
            _shelve(project, shelf, step, exact)
        doc.geometries = {k: every[k] for k in doc.geometries}
        for n, data in stored.items():
            try:
                ids = data.pop("geometries")
                version = Version.model_validate(data)
                version.document.geometries = {k: every[k] for k in ids}
                check_document(version.document)
                project.versions[version.id] = version
            except (ValueError, KeyError, TypeError, AttributeError, A3DError):
                damaged.append(n)
        project.versions = dict(sorted(project.versions.items(), key=lambda kv: kv[1].created))
        for name in names:
            if name.startswith("resultados/"):
                try:
                    project.results[name.removeprefix("resultados/")] = z.read(name)
                except (zipfile.BadZipFile, zlib.error, EOFError):
                    damaged.append(name)
        project.document = doc
        project.damaged = damaged
        project._touched = bool(damaged)
        try:
            project.session = Session.model_validate(manifest.view)
        except ValidationError:
            project.session = Session()  # La vista es prescindible: se abre con la predeterminada.
        project.path = path
        return project


def _unwritten(path: Path, exc: OSError) -> A3DError:
    return A3DError("save_failed", f"No se pudo guardar «{path.name[:80]}»: {exc.strerror or exc}.", status=409,
                    hint="Tu trabajo sigue abierto. Prueba con otro nombre o en otra carpeta, y mira si queda sitio en el disco o si otro programa tiene abierto el archivo.")


def _shelf_name(step: bytes, exact: dict[str, Geometry]) -> str:
    return Shelf.name("project", hashlib.sha1(step).hexdigest(), json.dumps([exact[k].model_dump(mode="json") for k in sorted(exact)]))


def _shelve(project: Project, shelf: Shelf | None, step: bytes, exact: dict[str, Geometry]) -> None:
    if shelf is None or len(exact) < 8:  # Con pocas piezas, leer el STEP ya es inmediato
        return
    try:
        name = _shelf_name(step, exact)
        if name not in shelf:
            shelf.put(name, project.geometry.pack(sorted(exact)))
    except Exception:
        log.debug("No se pudo guardar lo leído", exc_info=True)


def _unshelve(project: Project, shelf: Shelf | None, step: bytes, exact: dict[str, Geometry]) -> dict[str, Geometry] | None:
    if shelf is None or len(exact) < 8:
        return None
    try:
        raw = shelf.get(_shelf_name(step, exact))
        return project.geometry.unpack(raw) if raw else None
    except Exception:
        log.warning("Lo guardado de este proyecto no se pudo leer; se lee el STEP", exc_info=True)
        return None


def _detach(shape: Shape) -> Shape:
    shape.parent = None
    return shape


__all__ = ["Project", "MeshData", "check_document", "clone_document", "diff_document", "new_id"]
