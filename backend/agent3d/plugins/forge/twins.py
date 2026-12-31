"""La pieza en espejo de otra: `piece derecha "Derecha" mirror izquierda across yz`.

No tiene pasos propios: su forma y su sitio salen de la original cada vez que se hace el conjunto, y por eso cambia con ella. Un reflejo no es un giro, así que
no basta con colocar otra copia: la forma se refleja en sus propios ejes y su sitio, en los del conjunto. Las dos reflexiones juntas dejan un sitio normal.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import replace
from typing import Any

import numpy as np
from nanocct.gp import gp_Ax2, gp_Dir, gp_Pnt, gp_Trsf

from ..retouch import solid
from .body import Body, Root, moved
from .evaluate import Wrong

SIDE = {"yz": 0, "xz": 1, "xy": 2}  # Qué coordenada cambia de signo


def across(plane: str, shift: float = 0.0) -> np.ndarray:
    """La reflexión en un plano, como matriz. `shift` lo mueve hacia donde mira ese plano: xz mira a −Y."""
    out, k = np.eye(4), SIDE[plane]
    out[k, k] = -1.0
    out[k, 3] = 2 * (-shift if plane == "xz" else shift)
    return out


def flipped(body: Body, plane: str) -> Body:
    """El cuerpo reflejado en su propio origen, con los mismos nombres de cara. Se guarda con la forma: si la original no cambia, la gemela es la misma."""
    shape = body.shape
    table = shape.__dict__.setdefault("_a3d_twins", {}) if hasattr(shape, "manifold") else solid.once("_a3d_twins", shape, lambda _: {})
    if (kept := table.get(plane)) is not None and kept[0] is body.roots:
        return kept[1]
    m = across(plane)
    if hasattr(shape, "manifold"):
        other = shape.mirrored(SIDE[plane])
        now = dict(zip(map(id, shape.patches), other.patches, strict=True))
        out = Body(other, tuple(Root(r.names, tuple(float(x) for x in m[:3, :3] @ r.center), tuple(now[id(f)] for f in r.faces)) for r in body.roots))
    else:
        t = gp_Trsf()
        t.SetMirror(gp_Ax2(gp_Pnt(0, 0, 0), gp_Dir(*(float(k == SIDE[plane]) for k in range(3)))))
        out = moved(body, t)
    table[plane] = (body.roots, out)
    return out


def _point(m: np.ndarray, q: Iterable[float]) -> tuple[float, ...]:
    return tuple(float(x) for x in m[:3, :3] @ np.array(tuple(q), float))


def _gear(gear: Any, m: np.ndarray) -> Any:
    """Una rueda se refleja dejando su primer diente en su sitio; una cremallera, sus dientes hacia fuera. Un diente inclinado cambia de mano."""
    own = np.diag((-1.0, 1.0, 1.0, 1.0) if gear.kind == "rack" else (1.0, -1.0, 1.0, 1.0))
    frames = tuple(tuple(float(x) for x in (m @ np.array(f, float).reshape(4, 4) @ own).ravel()) for f in gear.frames)
    return replace(gear, frames=frames, helix=-gear.helix)


def twin(name: str, label: str, plane: str, was: Any, words: set[str]) -> Any:
    """La pieza `was` en espejo. `words` son las operaciones con las que se hizo, para avisar de lo que un espejo cambia de verdad."""
    if was.settings.get("supply") == "buy" or was.bought is not None:
        raise Wrong(f"«{was.name}» es una pieza comprada: no la venden en espejo.", "Pon otra igual con place y una lista de puntos en at.")
    m = across(plane)
    notes = []
    if words & {"thread", "screw", "nut"}:
        notes.append(f"«{label}» es un espejo: sus roscas quedan a izquierdas, y un tornillo normal no entra. Añade la rosca aparte si va atornillada.")
    if "text" in words:
        notes.append(f"«{label}» es un espejo: su texto se lee al revés.")
    if was.flat:
        notes.append(f"«{label}» no trae desplegado propio: es el de «{was.label}» con la chapa vuelta del otro lado.")
    mounts = {k: replace(v, origin=_point(m, v.origin), direction=_point(m, v.direction), centers=tuple(_point(m, c) for c in v.centers)) for k, v in was.mounts.items()}
    return replace(was, name=name, label=label, body=flipped(was.body, plane), matrix=np.eye(4), settings=dict(was.settings), params=[], checks=[], notes=notes, skipped=[], reused=0,
                   steps=[{"name": "espejo", "op": "mirror", "text": f"Espejo de «{was.label}» ({plane})", "of": was.name}],
                   flat={}, mounts=mounts, copied=[], gears=[_gear(g, m) for g in was.gears], rails={}, strands={})  # Su recorrido se cambia en la original


def place(plane: str, shift: float, matrix: np.ndarray) -> np.ndarray:
    """Dónde va la gemela de una pieza colocada en `matrix`."""
    return across(plane, shift) @ matrix @ across(plane)


__all__ = ["across", "flipped", "place", "twin"]
