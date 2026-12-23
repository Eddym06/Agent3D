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

_waiting: dict[str, threading.Event] = {}
_hidden: dict[str, int] = {}


def install(rt: Runtime) -> None:
    limit = float(os.environ.get("AGENT3D_CURSOR_WAIT", 1.2))

    def before(spec: CommandSpec, params: Params, actor: Actor) -> None:
        if actor != "agent" or spec.name in ("agent.look", "jobs.wait", "jobs.get"):
            return
        targets = [t for t in (spec.targets(params) if spec.targets else []) if t in rt.project.document.parts]
        data = {"id": uuid.uuid4().hex[:10], "command": spec.name, "title": spec.title, "kind": spec.kind,
                "targets": targets[:50]}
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
