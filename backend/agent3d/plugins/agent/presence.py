"""Si hay una IA al otro lado y qué dice que está haciendo: lo enseña la pantalla de espera, antes de que exista la primera pieza."""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any
from weakref import WeakKeyDictionary

from pydantic import Field

from ...core.bus import Context, Params, command

if TYPE_CHECKING:
    from ...core.runtime import Runtime

CALLED = 600.0  # Segundos sin pedir nada tras los que ya no se la espera
LISTED = 60.0  # Acaba de conectarse y aún no ha pedido nada


@dataclass
class Presence:
    called: float | None = None
    listed: float | None = None
    text: str = ""

    def state(self, now: float | None = None) -> dict[str, Any]:
        now = time.monotonic() if now is None else now
        recent = self.called is not None and now - self.called < CALLED
        return {"working": recent or (self.listed is not None and now - self.listed < LISTED), "text": self.text if recent else ""}


_all: WeakKeyDictionary[Runtime, Presence] = WeakKeyDictionary()


def of(rt: Runtime) -> Presence:
    return _all.setdefault(rt, Presence())


def called(rt: Runtime) -> None:
    of(rt).called = time.monotonic()


def listed(rt: Runtime) -> None:
    of(rt).listed = time.monotonic()


def install(rt: Runtime) -> None:
    def forget(event: Any) -> None:
        if event.type == "project.opened":
            of(rt).text = ""

    rt.hub.listen(forget)


class SayParams(Params):
    text: str = Field(min_length=1, max_length=80, description="Corto y concreto: «Pensando cómo giran las ruedas»")


@command("agent.say", "Decir qué estás preparando", examples=[{"text": "Eligiendo el servo"}])
def say(ctx: Context, p: SayParams) -> dict[str, Any]:
    """Con el proyecto vacío la persona ve una pantalla de espera: pon ahí qué estás pensando. Desaparece con tu primer cambio."""
    text = " ".join(p.text.split())
    of(ctx.app).text = text
    ctx.app.hub.publish("agent.say", {"text": text}, ctx.actor)
    return {"shown": ctx.app.hub.clients > 0 and not ctx.doc.parts}
