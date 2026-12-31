"""Lo que va de una pieza a otra las sigue cuando se mueven a mano.

El texto dice por qué caras pasa una manguera; si alguien mueve la bomba en el visor, el texto no cambia pero la manguera sí tiene que cambiar. Se rehace
en el mismo paso que el movimiento, así que deshacer lo devuelve todo. En `ext.forge.sets[id]`: `routes` son las piezas con recorrido y `shifted`, cuánto se
ha apartado cada una de las demás de su sitio en el texto cuando se hizo la forma de ahora. No sigue a una junta mientras gira: es una forma fija.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import numpy as np

from ...core.bus import Context
from ...core.errors import A3DError
from ...core.models import Document
from ..motion.kinematics import inverse, pose_matrix
from . import assemblies, unfinished

Shifts = dict[str, np.ndarray]


def unpack(kept: dict[str, Any]) -> Shifts:
    return {k: np.array(v, float).reshape(4, 4) for k, v in kept.get("shifted", {}).items()}


def _pack(shifts: Shifts) -> dict[str, list[float]]:
    return {k: [round(float(x), 9) for x in m.reshape(-1)] for k, m in sorted(shifts.items())}


def follow(ctx: Context, base: Document, result: Any, make: Callable[..., Any], store: Callable[..., Any], designs: Callable[..., Any], sets: Callable[..., Any], keep: Callable[..., Any]) -> None:
    """Tras un cambio del proyecto y antes de guardarlo. Si una pieza no puede seguir a la otra, conserva su forma y se avisa: mover nunca falla por esto."""
    from ..retouch import _set

    if ctx.spec.merge or not any("routes" in x for x in sets(ctx.doc).values()):
        return
    all_, warnings, news = designs(ctx.doc), [], {}
    for sid, kept in sets(ctx.doc).items():
        ids = assemblies.members(all_, sid)
        routes = [n for n in kept.get("routes", []) if n in ids]
        moved = {n for n, pid in ids.items() if pid not in base.parts or base.parts[pid].pose != ctx.doc.parts[pid].pose}
        if not routes or not moved:
            continue
        # De cada pieza, cuánto se apartó de su sitio en el texto, visto desde la primera con recorrido: mover todo a la vez no cambia nada
        off = {n: pose_matrix(ctx.doc.parts[pid].pose) @ inverse(pose_matrix(assemblies._pose(all_[pid]["at"]))) for n, pid in ids.items()}
        still, before = inverse(off[routes[0]]), unpack(kept)
        now = {n: still @ m if n in moved or routes[0] in moved else before.get(n, np.eye(4)) for n, m in off.items()}
        now = {n: m for n, m in now.items() if not np.allclose(m, np.eye(4), atol=1e-7)}
        if _pack(now) == _pack(before):
            continue
        try:
            r = make(ctx, all_[ids[routes[0]]], now)
        except A3DError as e:
            names = ", ".join(f"«{ctx.doc.parts[ids[n]].name}»" for n in routes)
            warnings.append(f"{names} conserva su forma de antes: no puede seguir a lo que se movió. {e.message}")
            continue
        if not (made := {x.name: x for x in r.pieces}).keys() & set(routes):
            names = ", ".join(f"«{ctx.doc.parts[ids[n]].name}»" for n in routes)
            warnings.append(f"{names} conserva su forma de antes: no puede seguir a lo que se movió. {unfinished.reasons(r, routes[0])[0]['error']}")
            if "pending" in kept:  # Ya fallaba por su texto: al arreglarlo tiene que salir donde está todo ahora
                news[sid] = {k: v for k, v in kept.items() if k != "shifted"} | ({"shifted": _pack(now)} if now else {})
            continue
        for name in routes:
            pid, part = ids[name], ctx.doc.parts[ids[name]]
            if name not in made:
                warnings.append(f"«{part.name}» conserva su forma de antes: no puede seguir a lo que se movió. {unfinished.reasons(r, name)[0]['error']}")
                continue
            if part.geometry != all_[pid]["geometry"]:
                warnings.append(f"«{part.name}» se retocó por otro lado y no sigue a lo que se movió. Con forge.edit y drift se pone al día.")
                continue
            piece = made[name]
            if (g := store(ctx, piece.body, piece.label)).id != part.geometry:
                _set(ctx, pid, ctx.geometry.meta(part.geometry), g)
                all_[pid] = {**all_[pid], "geometry": g.id}
        warnings += r.crossed
        news[sid] = {k: v for k, v in kept.items() if k != "shifted"} | ({"shifted": _pack(now)} if now else {})
    if news:
        keep(ctx.doc, all_, news)
    if warnings and isinstance(result, dict):
        result["warnings"] = [*result.get("warnings", []), *dict.fromkeys(warnings)]
