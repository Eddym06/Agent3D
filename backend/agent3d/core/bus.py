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
    edit     cambia el documento, se puede deshacer modifica ctx.doc, que es una copia: se calcula sin candado y se junta al guardar
    control  administra proyecto o historial        usa ctx.app
Un `edit` lento no frena a nadie, y por eso puede ejecutarse dos veces: fuera de ctx.doc y ctx.session no debe dejar rastro.
Con blocking=True se ejecuta fuera del candado: para esperar algo (una captura, un trabajo) sin frenar a los demás.
Con job=True se ejecuta en segundo plano sobre una copia; usa ctx.job y, para aplicar, ctx.commit().
"""

from __future__ import annotations

import inspect
import logging
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, Literal

from pydantic import BaseModel, ConfigDict, ValidationError

from .errors import A3DError, NotFound
from .jobs import JobContext
from .models import Actor, CommandResponse, Document, Session
from .project import clone_document
from .sharing import WHO, merge, name_of

if TYPE_CHECKING:
    from .runtime import Runtime

log = logging.getLogger("agent3d.bus")
Kind = Literal["query", "session", "edit", "control"]
QUICK = 0.3  # s. Un cambio más rápido que esto se repite con el candado puesto si alguien se adelantó
TRIES = 3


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
    download: bool = False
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
            blocking: bool = False, download: bool = False, examples: list[dict[str, Any]] | None = None) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
    """Registra un comando. `confirm` es el motivo por el que la IA debe pedir permiso antes. `download`: el trabajo baja archivos y va en su propia fila."""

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
                                 confirm=confirm, agent=agent, targets=targets, merge=merge, blocking=blocking, download=download,
                                 examples=examples or [], plugin=plugin))
        return fn

    return wrap


class Context:
    def __init__(self, app: Runtime, spec: CommandSpec, actor: Actor, doc: Document, session: Session) -> None:
        self.app = app
        self.project = app.project  # El que estaba abierto al empezar
        self.spec = spec
        self.actor = actor
        self.by = WHO.get() if actor == "agent" else None  # Nombre de la IA, si trabaja en equipo
        self.doc = doc
        self.session = session
        self.label = spec.title
        self._job: JobContext | None = None
        self.held: list[tuple[str, dict[str, Any] | None]] | None = None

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
        with self.app.bus.lock:
            if self.app.project is not self.project:
                raise A3DError("project_changed", "Se abrió otro proyecto mientras se calculaba.", status=409, hint="No se ha cambiado nada. Lee el proyecto de nuevo.")
            return self.app.edit(label or self.label, fn, self.actor, history)

    def emit(self, type_: str, data: dict[str, Any] | None = None) -> None:
        if self.held is not None:
            self.held.append((type_, data))  # Un cambio que aún puede rechazarse no se anuncia
        else:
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
        # Lo mismo, pero pueden impedir el comando con A3DError.
        self.gates: list[Callable[[CommandSpec, Params, Actor, str | None], None]] = []
        # Tras un comando que salió bien: (spec, params, resultado, autor, nombre, revisión que leyó).
        self.after: list[Callable[[CommandSpec, Params, Any, Actor, str | None, int], None]] = []
        # Tras calcular un cambio y antes de guardarlo, en el mismo paso de deshacer: (contexto, documento de antes, resultado).
        self.finish: list[Callable[[Context, Document, Any], None]] = []
        self._turns: dict[tuple[str, str | None], threading.RLock] = {}
        self._turns_lock = threading.Lock()

    def _turn(self, actor: Actor) -> threading.RLock:
        """Los cambios de un mismo autor van uno detrás de otro. Se toma siempre antes que el candado, nunca al revés."""
        with self._turns_lock:
            return self._turns.setdefault((actor, WHO.get() if actor == "agent" else None), threading.RLock())

    def execute(self, name: str, raw: dict[str, Any] | None = None, *, actor: Actor = "human",
                confirmed: bool = False, client: str | None = None, by: str | None = None) -> CommandResponse:
        """`by` es el nombre de la IA. Sin él vale el de la llamada en curso, si este comando lo lanza otro."""
        token = WHO.set((by or WHO.get()) if actor == "agent" else WHO.get())
        try:
            return self._execute(name, raw, actor, confirmed, client)
        finally:
            WHO.reset(token)

    def _execute(self, name: str, raw: dict[str, Any] | None, actor: Actor, confirmed: bool, client: str | None) -> CommandResponse:
        app = self.app
        by = WHO.get() if actor == "agent" else None
        try:
            spec = registry.get(name)
            params = _validate(spec, raw or {})
            for gate in self.gates:
                gate(spec, params, actor, by)
            if spec.confirm and actor == "agent" and not confirmed:
                raise A3DError("confirmation_required", spec.confirm, status=409,
                               hint="Pregunta al usuario y repite la llamada con confirmed=true si acepta.")
            for hook in self.before:
                try:
                    hook(spec, params, actor)
                except Exception:
                    log.exception("Falló un aviso previo a %s", name)
            job = result = None
            seen = app.project.revision  # Lo que se lea es, como poco, de esta revisión
            if spec.job:
                with self.lock:
                    ctx = Context(app, spec, actor, clone_document(app.project.document),
                                  app.session_of(by).model_copy(deep=True))

                def run(jc: JobContext) -> Any:
                    ctx._job = jc
                    out = _plain(spec.fn(ctx, params))
                    self._told(spec, params, out, actor, by, seen)
                    return out

                job = app.jobs.start(spec.name, spec.title, run, actor=actor, by=by, size=_size(ctx.doc, spec, params),
                                     draft=bool(getattr(params, "draft", False)), download=spec.download)
            elif spec.blocking:
                result = self._run(spec, params, actor)
            elif spec.kind == "edit":
                result = self._edit(spec, params, actor)
            elif spec.kind == "control":
                with self._turn(actor), self.lock:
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
        if job is None:
            self._told(spec, params, result, actor, by, seen)
        if spec.kind != "query":
            targets = spec.targets(params) if spec.targets else []
            app.hub.publish("command.done", {"command": spec.name, "title": spec.title, "targets": targets,
                                             "client": client}, actor)
        return CommandResponse(ok=True, command=spec.name, revision=app.project.revision, result=result, job=job)

    def _told(self, spec: CommandSpec, params: Params, result: Any, actor: Actor, by: str | None, seen: int) -> None:
        for hook in self.after:
            try:
                hook(spec, params, result, actor, by, seen)
            except Exception:
                log.exception("Falló un aviso posterior a %s", spec.name)

    def _edit(self, spec: CommandSpec, params: Params, actor: Actor) -> Any:
        """Calcula sobre una copia, sin candado, y lo pone solo para guardar.

        Si mientras tanto alguien cambió el proyecto: un cambio rápido se repite con el candado puesto, como si hubiera llegado después;
        uno lento se junta con el ajeno si tocan cosas distintas, y si no, se vuelve a calcular. Tras varios intentos se rechaza."""
        app = self.app
        if self.lock._is_owned():  # type: ignore[attr-defined]  # Dentro de otro comando: ya es su turno
            return self._edit_now(spec, params, actor)
        found: list[Any] = []
        with self._turn(actor):
            for _ in range(TRIES):
                with self.lock:
                    project, base, view = app.project, app.project.document, app.session_of(WHO.get() if actor == "agent" else None)
                began = time.perf_counter()
                ctx, result = self._try(spec, params, actor, base, view)
                took = time.perf_counter() - began
                with self.lock:
                    if app.project is not project:
                        raise A3DError("project_changed", "Se abrió otro proyecto mientras se calculaba.", status=409, hint="No se ha cambiado nada. Lee el proyecto de nuevo.")
                    if project.document is base:
                        return self._keep(spec, ctx, result, actor, ctx.doc, view)
                    if took < QUICK:
                        return self._edit_now(spec, params, actor)
                    joined, found = merge(base, ctx.doc, project.document, clone_document)
                    if joined is not None:
                        return self._keep(spec, ctx, result, actor, joined, view)
                    now = project.document
            raise A3DError("changed_meanwhile", f"Mientras se calculaba, alguien cambió {name_of(found[0], now)}.", status=409,
                           hint="No se ha cambiado nada. Léelo otra vez y repite.", details={"changed": [name_of(k, now) for k in found[:8]]})

    def _edit_now(self, spec: CommandSpec, params: Params, actor: Actor) -> Any:
        view = self.app.session_of(WHO.get() if actor == "agent" else None)
        ctx, result = self._try(spec, params, actor, self.app.project.document, view)
        return self._keep(spec, ctx, result, actor, ctx.doc, view)

    def _try(self, spec: CommandSpec, params: Params, actor: Actor, base: Document, view: Session) -> tuple[Context, Any]:
        ctx = Context(self.app, spec, actor, clone_document(base), view.model_copy(deep=True))
        ctx.held = []
        result = spec.fn(ctx, params)
        for hook in self.finish:
            hook(ctx, base, result)
        return ctx, _plain(result)

    def _keep(self, spec: CommandSpec, ctx: Context, result: Any, actor: Actor, after: Document, view: Session) -> Any:
        self.app.save(ctx.label, after, actor, merge=spec.merge)
        for type_, data in ctx.held or []:
            self.app.hub.publish(type_, data, actor)
        self.app.set_session(ctx.session, actor, view)
        return result

    def _run(self, spec: CommandSpec, params: Params, actor: Actor) -> Any:
        project = self.app.project
        view = self.app.session_of(WHO.get() if actor == "agent" else None)
        if spec.kind == "session":
            session = view.model_copy(deep=True)
            result = _plain(spec.fn(Context(self.app, spec, actor, project.document, session), params))
            self.app.set_session(session, actor, view)
            return result
        return _plain(spec.fn(Context(self.app, spec, actor, project.document, view), params))


DETAIL = {"draft": 0.25, "coarse": 0.25, "normal": 1.0, "medium": 1.0, "fine": 6.0}


def _size(doc: Document, spec: CommandSpec, params: Params) -> float:
    """Lo grande que es un trabajo, para recordar cuánta memoria pidió otro parecido: las caras de sus piezas y la finura pedida."""
    try:
        mine = {x for x in (spec.targets(params) if spec.targets else []) if x in doc.parts} or doc.parts
        faces = sum(len(doc.geometries[doc.parts[p].geometry].faces) for p in mine)
        return (1.0 + faces) * DETAIL.get(str(getattr(params, "quality", "normal")), 1.0) * (0.25 if getattr(params, "draft", False) else 1.0)
    except (KeyError, AttributeError, TypeError):
        return 1.0


def _plain(value: Any) -> Any:
    if isinstance(value, BaseModel):
        return value.model_dump()
    if isinstance(value, dict):
        return {k: _plain(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_plain(v) for v in value]
    return value
