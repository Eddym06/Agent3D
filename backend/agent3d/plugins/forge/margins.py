"""Probar un diseño con otras medidas, aquí o en un ayudante: cada caso es suelto, así que se hacen varios a la vez."""

from __future__ import annotations

import os
import time
from collections.abc import Callable, Iterator
from typing import Any

from ...core.errors import A3DError
from . import engine

HEAVY = 1.2  # GB que llega a ocupar un ayudante que rehace un diseño entero
SECONDS = 45.0  # Los que no quepan en este rato quedan para otra llamada


def rules(r: engine.Result | engine.AssemblyResult) -> list[dict[str, Any]]:
    """Todo lo que el diseño pide que se cumpla; lo de una pieza dice de cuál es."""
    if isinstance(r, engine.Result):
        return r.checks
    return r.checks + [{**c, "piece": p.name} for p in r.pieces for c in p.checks]


def verdict(make: Callable[[], engine.Result | engine.AssemblyResult], one_clash: bool = False) -> dict[str, Any]:
    """Qué pasó con un caso: `error` si no se pudo construir, y las reglas que no cumple."""
    brief = engine.travel.ONE_CLASH.set(one_clash)
    try:
        return {"rules": [c["rule"] for c in rules(make()) if not c["ok"]]}
    except A3DError as e:
        return {"error": e.message, "hint": e.hint}
    finally:
        engine.travel.ONE_CLASH.reset(brief)


def trial(task: tuple[str, dict[str, Any], dict[str, float], bool]) -> dict[str, Any]:
    """Un caso en un ayudante. Aquí no se abren más procesos: ya hay varios trabajando."""
    source, params, density, travels = task
    os.environ["AGENT3D_BUILDERS"] = "0"
    engine.CACHE.size = 80  # Con lo de un par de casos basta: guardar todos llenaría la memoria
    engine.travel.WORTH, engine.travel.HELPERS.most = 10**12, 0
    return verdict(lambda: engine.make(source, params, None, lambda m: density[m.strip().lower()], travels=travels), one_clash=travels)


def each(cases: list[Any], here: Callable[[Any], dict[str, Any]], away: Callable[[list[Any], float], Iterator[tuple[int, Any]] | None]) -> Iterator[tuple[int, dict[str, Any]]]:
    """Da (cuál, resultado) según salen. El primero se hace aquí y dice cuánto cuesta; con eso se decide si los demás compensan fuera."""
    if not cases:
        return
    began = time.monotonic()
    yield 0, here(cases[0])
    crew = away(cases[1:], time.monotonic() - began) if len(cases) > 2 else None
    if crew is None:
        yield from ((i, here(cases[i])) for i in range(1, len(cases)))
        return
    try:
        for i, got in crew:
            yield i + 1, got if got is not None else here(cases[i + 1])
    finally:
        crew.close()  # type: ignore[attr-defined]
