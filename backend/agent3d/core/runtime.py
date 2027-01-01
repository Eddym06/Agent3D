"""Une proyecto, bus, eventos y trabajos. Hay un Runtime por servidor."""

from __future__ import annotations

import importlib
import logging
import os
import pkgutil
import re
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from . import memory, remember
from .bus import Bus
from .errors import A3DError
from .events import EventHub
from .jobs import JobManager
from .models import Actor, AppState, Document, Session
from .project import Project, check_document, clone_document
from .rescue import Rescue
from .sharing import WHO, Leaves, leaves
from .shelf import MB, Shelf

log = logging.getLogger("agent3d")
REPO = Path(__file__).resolve().parents[3]


@dataclass
class Change:
    """Un cambio a punto de guardarse. `after` es una copia que un guardián puede completar."""

    before: Document
    after: Document
    leaves: Leaves
    actor: Actor
    by: str | None
    label: str
    history: bool = True
    undoing: bool = False


class Runtime:
    def __init__(self, home: Path | None = None) -> None:
        self.home = Path(home or os.environ.get("AGENT3D_HOME") or Path.home() / "Agent3D").resolve()
        for sub in ("proyectos", "subidas", "exportes", "cache"):
            (self.home / sub).mkdir(parents=True, exist_ok=True)
        extra = [Path(p) for p in os.environ.get("AGENT3D_ROOTS", "").split(os.pathsep) if p]
        self.roots = [self.home, (REPO / "examples").resolve(), *(p.resolve() for p in extra)]
        self.hub = EventHub()
        self.jobs = JobManager(self.hub, self.home / "cache")
        memory.ledger.open(self.home / "cache" / "memoria.json")
        self.shelf = Shelf(self.home / "cache" / "formas.db")
        self.answers = remember.shelf = Shelf(self.home / "cache" / "calculos.db", 512 * MB)
        self.project = Project()
        self.bus = Bus(self)
        self.guards: list[Callable[[Change], None]] = []  # Miran cada cambio antes de guardarlo y pueden rechazarlo con A3DError
        self.replacing: list[Callable[[Actor, str | None], None]] = []  # Lo mismo antes de abrir otro proyecto
        self.private: Callable[[str | None], set[str] | None] = lambda by: None  # Qué parte de la vista es solo de esa IA; None = nada
        self.views: dict[str, dict[str, Any]] = {}  # Lo que cada IA ve distinto de la vista compartida
        self.routers: dict[str, Any] = {}
        self.mounts: dict[str, Any] = {}  # Aplicaciones ASGI de los plugins, por ruta
        self.lifespans: list[Callable[[], Any]] = []  # Contextos asíncronos que viven con el servidor
        self.closers: list[Callable[[], Any]] = []  # Lo que cada plugin suelta al cerrar
        self.plugin_errors: dict[str, str] = {}
        self.rescue = Rescue(self)
        self._load_plugins()

    def _load_plugins(self) -> None:
        """Importa agent3d.plugins.*. Un plugin roto se anota y no impide arrancar.

        Cada plugin puede exponer `router` (FastAPI, montado en /api/x/<plugin>) y `setup(runtime)`.
        """
        from .. import plugins

        for info in sorted(pkgutil.iter_modules(plugins.__path__), key=lambda i: i.name):
            try:
                module = importlib.import_module(f"{plugins.__name__}.{info.name}")
                if router := getattr(module, "router", None):
                    self.routers[info.name] = router
                if setup := getattr(module, "setup", None):
                    setup(self)
            except Exception as exc:
                log.exception("No se pudo cargar el plugin %s", info.name)
                self.plugin_errors[info.name] = f"{type(exc).__name__}: {exc}"

    # --- Estado -----------------------------------------------------------------------------

    def state(self) -> AppState:
        with self.bus.lock:
            p = self.project
            return AppState(revision=p.revision, document=p.document, session=p.session, history=p.history,
                            path=str(p.path) if p.path else None, dirty=p.dirty, jobs=self.jobs.list())

    def _project_info(self) -> dict[str, Any]:
        p = self.project
        return {"revision": p.revision, "history": p.history.model_dump(), "dirty": p.dirty,
                "path": str(p.path) if p.path else None}

    def publish_document(self, patch: dict[str, Any], actor: Actor) -> None:
        if patch:
            self.hub.publish("document.patch", {"patch": patch, **self._project_info()}, actor)

    def publish_project(self, actor: Actor) -> None:
        self.hub.publish("project.info", self._project_info(), actor)

    def session_of(self, by: str | None) -> Session:
        """La vista tal como la tiene esa IA: la compartida, con lo que es solo suyo."""
        shared = self.project.session
        if not by or not (own := self.views.get(by)):
            return shared
        view = shared.model_copy(update=own)
        parts = self.project.document.parts
        if any(x not in parts for x in [*view.selection.parts, *(f.part for f in view.selection.faces)]):
            view.selection = view.selection.model_copy(update={"parts": [x for x in view.selection.parts if x in parts], "faces": [f for f in view.selection.faces if f.part in parts]})
        return view

    def set_session(self, session: Session, actor: Actor, base: Session | None = None) -> None:
        """Guarda lo que cambió respecto a `base` (por defecto, la vista compartida). Lo privado de una IA no lo ven los demás."""
        with self.bus.lock:
            old = (base or self.project.session).model_dump()
            patch = {k: v for k, v in session.model_dump().items() if v != old[k]}
            by = WHO.get() if actor == "agent" else None
            if by and (mine := self.private(by)) is not None and (own := {k for k in patch if k in mine}):
                self.views[by] = {**self.views.get(by, {}), **{k: getattr(session, k) for k in own}}
                patch = {k: v for k, v in patch.items() if k not in own}
            if patch:
                self.project.session = self.project.session.model_copy(update={k: getattr(session, k) for k in patch})
                self.hub.publish("session.patch", {"patch": patch}, actor)

    def edit(self, label: str, fn: Callable[[Document], Any], actor: Actor = "system", history: bool = True) -> Any:
        with self.bus.lock:
            work = clone_document(self.project.document)
            result = fn(work)
            self.save(label, work, actor, history=history)
            return result

    def save(self, label: str, after: Document, actor: Actor, *, merge: bool = False, history: bool = True, reverts: str | None = None) -> dict[str, Any]:
        """El único sitio por el que el documento cambia. Con el candado puesto."""
        before = self.project.document
        if self.guards and history:
            check_document(after)
            change = Change(before, after, leaves(before, after), actor, WHO.get() if actor == "agent" else None, label, history, reverts is not None)
            if change.leaves:
                for guard in self.guards:
                    guard(change)
        patch = self.project.commit(label, after, merge=merge, actor=actor, reverts=reverts) if history else self.project.cache(after)
        self.publish_document(patch, actor)
        return patch

    def rewind(self, actor: Actor, by: str | None = None, *, redo: bool = False) -> str:
        """Deshace o rehace solo lo de un autor. Es un cambio más, firmado por quien lo pide."""
        with self.bus.lock:
            whose: Actor = "agent" if by else actor
            change, after = self.project.undo_own(whose, by, redo=redo)
            self.save(change.label, after, actor, reverts=change.id)
            return change.label

    def replace_project(self, project: Project, actor: Actor) -> None:
        for check in self.replacing:
            check(actor, WHO.get() if actor == "agent" else None)
        check_document(project.document)
        with self.bus.lock:
            self.jobs.cancel_calculations()
            project.revision = project.saved_revision = self.project.revision + 1
            project.shared = self.project.shared
            self.project = project
            self.views.clear()
        self.hub.publish("project.opened", {"state": self.state().model_dump()}, actor)

    # --- Rutas ------------------------------------------------------------------------------

    def remote(self, path: Path) -> bool:
        """Una carpeta de red que nadie ha permitido. Se mira antes de tocarla: solo preguntar por ella puede tardar mucho."""
        return path.drive.startswith("\\\\") and (".." in path.parts or not any(path.is_relative_to(r) for r in self.roots))

    def resolve(self, raw: str, *, suffixes: tuple[str, ...], exists: bool = True, base: str = "proyectos") -> Path:
        """Ruta segura: solo dentro de las carpetas permitidas y con la extensión esperada."""
        if "\0" in raw:  # En Linux ni siquiera se puede preguntar por ella
            raise A3DError("file_name", "Un nombre de archivo no puede llevar caracteres de control.", hint="Usa letras, números, espacios y guiones.")
        path = self.home / base / raw  # Si es absoluta, se queda con ella
        if self.remote(path) or not any((path := path.resolve()).is_relative_to(r) for r in self.roots):
            raise A3DError("path_forbidden", "Esa ruta está fuera de las carpetas permitidas.", status=403,
                           hint="Sube el archivo o añade su carpeta a la variable AGENT3D_ROOTS.",
                           details={"allowed": [str(r) for r in self.roots]})
        if path.suffix.lower() not in suffixes:
            raise A3DError("file_type", f"Se esperaba un archivo {' o '.join(suffixes)}.")
        if not exists and (bad := re.findall(r'[<>:"|?*\x00-\x1f]', path.name)):  # «caja:1» se guardaría dentro de otro archivo, sin verse
            raise A3DError("file_name", f"Un nombre de archivo no puede llevar {' '.join(dict.fromkeys(b if b.isprintable() else 'caracteres de control' for b in bad))}.", hint="Usa letras, números, espacios y guiones.")
        if exists and not path.is_file():
            same = [str(f) for r in self.roots for f in list(r.rglob(path.name))[:5]] if path.name else []
            raise A3DError("file_not_found", f"No existe el archivo «{path.name}» en esa ruta.", status=404,
                           hint="Usa la ruta completa que devuelve project.list_files.", details={"candidates": same[:5]})
        return path

    def close(self) -> None:
        for closer in self.closers:
            closer()
        self.jobs.shutdown()
        self.rescue.close()
        self.shelf.close()
        self.answers.close()
        if remember.shelf is self.answers:
            remember.shelf = None
