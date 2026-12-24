"""Une proyecto, bus, eventos y trabajos. Hay un Runtime por servidor."""

from __future__ import annotations

import importlib
import logging
import os
import pkgutil
from collections.abc import Callable
from pathlib import Path
from typing import Any

from .bus import Bus
from .errors import A3DError
from .events import EventHub
from .jobs import JobManager
from .models import Actor, AppState, Document, Session
from .project import Project, check_document, clone_document

log = logging.getLogger("agent3d")
REPO = Path(__file__).resolve().parents[3]


class Runtime:
    def __init__(self, home: Path | None = None) -> None:
        self.home = Path(home or os.environ.get("AGENT3D_HOME") or Path.home() / "Agent3D").resolve()
        for sub in ("proyectos", "subidas", "exportes", "cache"):
            (self.home / sub).mkdir(parents=True, exist_ok=True)
        extra = [Path(p) for p in os.environ.get("AGENT3D_ROOTS", "").split(os.pathsep) if p]
        self.roots = [self.home, (REPO / "examples").resolve(), *(p.resolve() for p in extra)]
        self.hub = EventHub()
        self.jobs = JobManager(self.hub, self.home / "cache")
        self.project = Project()
        self.bus = Bus(self)
        self.routers: dict[str, Any] = {}
        self.mounts: dict[str, Any] = {}  # Aplicaciones ASGI de los plugins, por ruta
        self.lifespans: list[Callable[[], Any]] = []  # Contextos asíncronos que viven con el servidor
        self.closers: list[Callable[[], Any]] = []  # Lo que cada plugin suelta al cerrar
        self.plugin_errors: dict[str, str] = {}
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

    def set_session(self, session: Session, actor: Actor) -> None:
        old = self.project.session.model_dump()
        patch = {k: v for k, v in session.model_dump().items() if v != old[k]}
        if patch:
            self.project.session = session
            self.hub.publish("session.patch", {"patch": patch}, actor)

    def edit(self, label: str, fn: Callable[[Document], Any], actor: Actor = "system", history: bool = True) -> Any:
        with self.bus.lock:
            work = clone_document(self.project.document)
            result = fn(work)
            patch = self.project.commit(label, work) if history else self.project.cache(work)
            self.publish_document(patch, actor)
            return result

    def replace_project(self, project: Project, actor: Actor) -> None:
        check_document(project.document)
        with self.bus.lock:
            for job in self.jobs.list():
                if not job.finished:
                    self.jobs.cancel(job.id)
            project.revision = project.saved_revision = self.project.revision + 1
            self.project = project
        self.hub.publish("project.opened", {"state": self.state().model_dump()}, actor)

    # --- Rutas ------------------------------------------------------------------------------

    def resolve(self, raw: str, *, suffixes: tuple[str, ...], exists: bool = True, base: str = "proyectos") -> Path:
        """Ruta segura: solo dentro de las carpetas permitidas y con la extensión esperada."""
        path = Path(raw)
        path = (path if path.is_absolute() else self.home / base / path).resolve()
        if not any(path.is_relative_to(r) for r in self.roots):
            raise A3DError("path_forbidden", "Esa ruta está fuera de las carpetas permitidas.", status=403,
                           hint="Sube el archivo o añade su carpeta a la variable AGENT3D_ROOTS.",
                           details={"allowed": [str(r) for r in self.roots]})
        if path.suffix.lower() not in suffixes:
            raise A3DError("file_type", f"Se esperaba un archivo {' o '.join(suffixes)}.")
        if exists and not path.is_file():
            same = [str(f) for r in self.roots for f in list(r.rglob(path.name))[:5]] if path.name else []
            raise A3DError("file_not_found", f"No existe el archivo «{path.name}» en esa ruta.", status=404,
                           hint="Usa la ruta completa que devuelve project.list_files.", details={"candidates": same[:5]})
        return path

    def close(self) -> None:
        for closer in self.closers:
            closer()
        self.jobs.shutdown()
