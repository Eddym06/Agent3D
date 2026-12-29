"""El cursor del agente llega al objetivo antes de que la acción se ejecute.

El servidor anuncia la intención y espera un momento a que algún navegador confirme que el cursor llegó.
Sin navegadores, o si tarda demasiado, sigue adelante: la animación nunca bloquea el trabajo.
"""

from __future__ import annotations

import os
import threading
import uuid
from typing import TYPE_CHECKING

from ...core.bus import CommandSpec, Params

if TYPE_CHECKING:
    from ...core.models import Actor
    from ...core.runtime import Runtime

WRITES = {"source", "text", "code", "title", "description", "replace", "new", "insert", "with", "name", "reply", "spec"}  # Lo que la persona ve escribirse
MOST = 20_000  # Letras que viajan a la pantalla como mucho


def writing(spec: CommandSpec, params: Params) -> list[dict[str, str]]:
    """Los textos que lleva la orden: un diseño, un programa, los datos de un paso. La pantalla los enseña escribiéndose."""
    if spec.kind == "query":
        return []
    out: list[dict[str, str]] = []
    room = MOST

    def walk(key: str, value: object, open_: bool) -> None:
        nonlocal room
        if isinstance(value, str):
            if open_ and value.strip() and room > 0:
                out.append({"name": key, "text": value[:room]})
                room -= len(value)
        elif isinstance(value, dict):
            for k, v in value.items():
                walk(str(k), v, k in WRITES or key == "files")
        elif isinstance(value, list):
            for v in value[:60]:
                walk(key, v, False)

    walk("", params.model_dump(exclude_unset=True), False)
    # Un nombre suelto ya lo dice el cursor.
    return out if any(w["name"] not in ("name", "title") for w in out) or len(out) > 1 else []


_waiting: dict[str, threading.Event] = {}
_hidden: dict[str, int] = {}


def install(rt: Runtime) -> None:
    limit = float(os.environ.get("AGENT3D_CURSOR_WAIT", 1.2))

    def before(spec: CommandSpec, params: Params, actor: Actor) -> None:
        if actor != "agent" or spec.name in ("agent.look", "agent.say", "jobs.wait", "jobs.get"):
            return
        targets = [t for t in (spec.targets(params) if spec.targets else []) if t in rt.project.document.parts]
        data = {"id": uuid.uuid4().hex[:10], "command": spec.name, "title": spec.title, "kind": spec.kind,
                "targets": targets[:50], "writes": writing(spec, params)}
        wait = spec.kind != "query" and rt.hub.clients > 0 and limit > 0
        event = threading.Event()
        if wait:
            _waiting[data["id"]] = event
        try:
            rt.hub.publish("agent.intent", {**data, "wait": wait}, actor)
            if wait:
                event.wait(limit)
        finally:
            _waiting.pop(data["id"], None)
            _hidden.pop(data["id"], None)

    rt.bus.before.append(before)


def arrived(rt: Runtime, intent: str, hidden: bool = False) -> None:
    """Una ventana oculta no enseña el cursor a nadie: solo cuenta si todas lo están."""
    event = _waiting.get(intent)
    if event is None:
        return
    if hidden:
        _hidden[intent] = _hidden.get(intent, 0) + 1
        if _hidden[intent] < rt.hub.clients:
            return
    event.set()
