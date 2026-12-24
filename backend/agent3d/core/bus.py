"""Bus único de comandos. Botones, atajos, MCP y function calling pasan todos por aquí.

Un comando es una función decorada:

    class MoveParams(Params):
        parts: list[str] = Field(description="Piezas a mover")

    @command("parts.move", "Mover piezas", kind="edit")
    def move(ctx: Context, p: MoveParams) -> dict:
        '''Descripción que leerá la IA.'''
        ctx.doc.parts[...]...

kind:
    query    solo lee                              ctx.doc y ctx.session son de lectura
    session  cambia la vista, no se deshace         modifica ctx.session
    edit     cambia el documento, se puede deshacer modifica ctx.doc
    control  administra proyecto o historial        usa ctx.app
Con blocking=True se ejecuta fuera del candado: para esperar algo (una captura, un trabajo) sin frenar a los demás.
Con job=True se ejecuta en segundo plano sobre una copia; usa ctx.job y, para aplicar, ctx.commit().
"""

from __future__ import annotations

import inspect
import logging
import threading
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, Literal

from pydantic import BaseModel, ConfigDict, ValidationError

from .errors import A3DError, NotFound
from .jobs import JobContext
from .models import Actor, CommandResponse, Document, Session
from .project import clone_document

if TYPE_CHECKING:
    from .runtime import Runtime

log = logging.getLogger("agent3d.bus")
Kind = Literal["query", "session", "edit", "control"]


class Params(BaseModel):
    """Base de los parámetros de un comando. Rechaza campos desconocidos."""

    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


@dataclass
class CommandSpec:
    name: str
    title: str
    description: str
    params: type[Params]
    fn: Callable[[Context, Any], Any]
    kind: Kind = "query"
    job: bool = False
    confirm: str | None = None
    agent: bool = True
    targets: Callable[[Any], list[str]] | None = None
    merge: bool = False
    blocking: bool = False
    examples: list[dict[str, Any]] = field(default_factory=list)
    plugin: str = ""

    @property
    def tool_name(self) -> str:
        return self.name.replace(".", "_")

    def schema(self) -> dict[str, Any]:
        return self.params.model_json_schema()

    def describe(self) -> dict[str, Any]:
        return {
            "name": self.name, "tool": self.tool_name, "title": self.title, "description": self.description,
            "kind": self.kind, "job": self.job, "confirm": self.confirm, "agent": self.agent,
            "plugin": self.plugin, "params": self.schema(), "examples": self.examples,
        }


class CommandRegistry:
    def __init__(self) -> None:
        self._specs: dict[str, CommandSpec] = {}

    def add(self, spec: CommandSpec) -> None:
        old = self._specs.get(spec.name)
        if old and old.plugin != spec.plugin:
            raise RuntimeError(f"Comando duplicado: {spec.name} ({old.plugin} y {spec.plugin})")
        self._specs[spec.name] = spec

    def get(self, name: str) -> CommandSpec:
        spec = self._specs.get(name) or next((s for s in self._specs.values() if s.tool_name == name), None)
        if spec is None:
            raise NotFound("command", name, sorted(self._specs))
        return spec

    def all(self) -> list[CommandSpec]:
        return sorted(self._specs.values(), key=lambda s: s.name)


registry = CommandRegistry()


def command(name: str, title: str, *, kind: Kind = "query", job: bool = False, confirm: str | None = None,
            agent: bool = True, targets: Callable[[Any], list[str]] | None = None, merge: bool = False,
            blocking: bool = False, examples: list[dict[str, Any]] | None = None) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
    """Registra un comando. `confirm` es el motivo por el que la IA debe pedir permiso antes."""

    def wrap(fn: Callable[..., Any]) -> Callable[..., Any]:
        hints = inspect.get_annotations(fn, eval_str=True)
        args = list(inspect.signature(fn).parameters)
        params = hints.get(args[1]) if len(args) > 1 else Params
        if not (isinstance(params, type) and issubclass(params, Params)):
            raise TypeError(f"{name}: el segundo argumento debe heredar de Params")
        doc = inspect.getdoc(fn)
        if not doc:
            raise TypeError(f"{name}: falta la descripción (docstring)")
        module = fn.__module__.split(".")
        if blocking and kind in ("edit", "session"):
            raise TypeError(f"{name}: blocking no puede modificar el proyecto; usa ctx.app.bus.execute")
        plugin = module[module.index("plugins") + 1] if "plugins" in module else "core"
        registry.add(CommandSpec(name=name, title=title, description=doc, params=params,
                                 fn=fn if len(args) > 1 else lambda ctx, _: fn(ctx), kind=kind, job=job,
                                 confirm=confirm, agent=agent, targets=targets, merge=merge, blocking=blocking,
                                 examples=examples or [], plugin=plugin))
        return fn

    return wrap


class Context:
    def __init__(self, app: Runtime, spec: CommandSpec, actor: Actor, doc: Document, session: Session) -> None:
        self.app = app
        self.spec = spec
        self.actor = actor
        self.doc = doc
        self.session = session
        self.label = spec.title
        self._job: JobContext | None = None

    @property
    def job(self) -> JobContext:
        if self._job is None:
            raise RuntimeError(f"{self.spec.name} no se declaró con job=True")
        return self._job

    @property
    def geometry(self) -> Any:
        return self.app.project.geometry

    def part(self, pid: str) -> Any:
        if pid not in self.doc.parts:
            raise NotFound("part", pid, list(self.doc.parts))
        return self.doc.parts[pid]

    def commit(self, fn: Callable[[Document], Any], label: str | None = None, history: bool = True) -> Any:
        """Desde un trabajo: aplica un cambio al documento vigente, como un paso que se puede deshacer.
        Con `history=False` es una copia de trabajo que se rehace sola: ni se deshace ni deja el proyecto sin guardar."""
        return self.app.edit(label or self.label, fn, self.actor, history)

    def emit(self, type_: str, data: dict[str, Any] | None = None) -> None:
        self.app.hub.publish(type_, data, self.actor)

    def run(self, name: str, **params: Any) -> Any:
        """Lógica de otro comando sobre la misma copia de trabajo, dentro del mismo paso de deshacer."""
        spec = registry.get(name)
        if spec.job:
            raise RuntimeError("Un trabajo no se puede anidar")
        return spec.fn(self, _validate(spec, params))


def _validate(spec: CommandSpec, raw: dict[str, Any]) -> Params:
    try:
        return spec.params.model_validate(raw)
    except ValidationError as exc:
        errors = [{"at": ".".join(map(str, e["loc"])) or "(raíz)", "error": e["msg"]} for e in exc.errors()[:20]]
        first = errors[0]
        raise A3DError("params_invalid", f"Parámetro no válido en {spec.name}: {first['at']}: {first['error']}",
                       hint="Revisa el esquema del comando en /api/commands.", status=422, details=errors) from exc


class Bus:
    def __init__(self, app: Runtime) -> None:
        self.app = app
        self.lock = threading.RLock()
        # Se llaman antes de ejecutar, fuera del candado: (spec, params, actor). Sirven para el cursor del agente.
        self.before: list[Callable[[CommandSpec, Params, Actor], None]] = []

    def execute(self, name: str, raw: dict[str, Any] | None = None, *, actor: Actor = "human",
                confirmed: bool = False, client: str | None = None) -> CommandResponse:
        app = self.app
        try:
            spec = registry.get(name)
            params = _validate(spec, raw or {})
            if spec.confirm and actor == "agent" and not confirmed:
                raise A3DError("confirmation_required", spec.confirm, status=409,
                               hint="Pregunta al usuario y repite la llamada con confirmed=true si acepta.")
            for hook in self.before:
                try:
                    hook(spec, params, actor)
                except Exception:
                    log.exception("Falló un aviso previo a %s", name)
            job = result = None
            if spec.job:
                with self.lock:
                    ctx = Context(app, spec, actor, clone_document(app.project.document),
                                  app.project.session.model_copy(deep=True))

                def run(jc: JobContext) -> Any:
                    ctx._job = jc
                    return _plain(spec.fn(ctx, params))

                job = app.jobs.start(spec.name, spec.title, run, actor=actor,
                                     draft=bool(getattr(params, "draft", False)))
            elif spec.blocking:
                result = self._run(spec, params, actor)
            else:
                with self.lock:
                    result = self._run(spec, params, actor)
        except A3DError as exc:
            app.hub.publish("command.failed", {"command": name, "error": exc.to_dict(), "client": client}, actor)
            return CommandResponse(ok=False, command=name, revision=app.project.revision, error=exc.to_dict())
        except Exception as exc:
            log.exception("Falló %s", name)
            err = A3DError("internal", "Ocurrió un error inesperado.", hint="Revisa el registro del servidor.",
                           status=500, details=f"{type(exc).__name__}: {exc}").to_dict()
            app.hub.publish("command.failed", {"command": name, "error": err, "client": client}, actor)
            return CommandResponse(ok=False, command=name, revision=app.project.revision, error=err)
        if spec.kind != "query":
            targets = spec.targets(params) if spec.targets else []
            app.hub.publish("command.done", {"command": spec.name, "title": spec.title, "targets": targets,
                                             "client": client}, actor)
        return CommandResponse(ok=True, command=spec.name, revision=app.project.revision, result=result, job=job)

    def _run(self, spec: CommandSpec, params: Params, actor: Actor) -> Any:
        project = self.app.project
        if spec.kind == "edit":
            work = clone_document(project.document)
            session = project.session.model_copy(deep=True)
            ctx = Context(self.app, spec, actor, work, session)
            result = _plain(spec.fn(ctx, params))
            patch = project.commit(ctx.label, work, merge=spec.merge)
            self.app.publish_document(patch, actor)
            self.app.set_session(session, actor)
            return result
        if spec.kind == "session":
            session = project.session.model_copy(deep=True)
            result = _plain(spec.fn(Context(self.app, spec, actor, project.document, session), params))
            self.app.set_session(session, actor)
            return result
        return _plain(spec.fn(Context(self.app, spec, actor, project.document, project.session), params))


def _plain(value: Any) -> Any:
    if isinstance(value, BaseModel):
        return value.model_dump()
    if isinstance(value, dict):
        return {k: _plain(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_plain(v) for v in value]
    return value
