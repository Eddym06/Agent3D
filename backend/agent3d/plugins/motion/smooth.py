"""Formas de choque lisas para piezas sueltas: la misma pieza sin los agujeros por los que la otra no cabe.

Una placa con dos taladros son veinte trozos convexos; dos apiladas, cuatrocientas parejas para decir que dos planos se tocan. Si lo
que tiene enfrente es bastante más ancho que el agujero no puede entrar en él, y taparlo deja un solo trozo y el mismo apoyo. Lo único
que cambia es una esquina que cayera justo en la boca: se hundiría menos de un radio. Por eso solo se usa entre piezas sueltas y nunca
entre las de un mecanismo, donde un pasador en su agujero es justo lo que importa.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from threading import Lock
from typing import TYPE_CHECKING

import manifold3d
import numpy as np

from ...core.geometry import GeometryStore
from .prismatic import _basis, _prismatic
from .shapes import Solid, _cache_folder, solid

if TYPE_CHECKING:
    from ...core.jobs import JobContext, JobManager

ROOM = 1.25  # lo que entra en un agujero ha de ser al menos esta parte más ancho que él para darlo por imposible
_lock = Lock()


@dataclass
class Smooth:
    hulls: list[np.ndarray] | None  # None: las de siempre ya valen, no tenía nada que tapar
    plug: float  # mm: diámetro del mayor agujero tapado
    blunt: float  # mm: por un agujero más estrecho que esto no entra ningún trozo de la pieza


def fits_none(a: Smooth, b: Smooth) -> bool:
    """¿Ninguna de las dos puede entrar en lo que se le tapó a la otra?"""
    return b.blunt >= ROOM * a.plug and a.blunt >= ROOM * b.plug


def _ways() -> np.ndarray:
    i = np.arange(160) + 0.5
    polar, turn = np.arccos(1 - i / 160), np.pi * (1 + 5 ** 0.5) * i  # media esfera: al revés da la misma sombra
    return np.column_stack([np.cos(turn) * np.sin(polar), np.sin(turn) * np.sin(polar), np.cos(polar)])


WAYS = _ways()


def blunt(hulls: list[np.ndarray]) -> float:
    """Diámetro del agujero más estrecho por el que pasaría de punta alguno de los trozos: el de su sombra menor."""
    turn = np.linspace(0, np.pi, 12, endpoint=False)
    least = math.inf
    for h in hulls:
        edges = np.linalg.svd(h - h.mean(axis=0), full_matrices=False)[2]
        for way in (WAYS, edges):
            frames = np.array([_basis(w)[:2] for w in way])  # dos ejes de la sombra por dirección
            flat = np.einsum("nij,kj->nki", frames, h)
            span = np.ptp(flat[..., 0, None] * np.cos(turn) + flat[..., 1, None] * np.sin(turn), axis=1)
            least = min(least, float(span.max(axis=1).min()))
    return least


def _bores(store: GeometryStore, gid: str, s: Solid) -> list[tuple[float, np.ndarray, np.ndarray, float, float]]:
    """Taladros redondos y completos de bocas planas: radio, eje, un punto del eje y dónde empieza y acaba."""
    out = []
    for f in store.meta(gid).faces:
        if f.kind != "cylinder" or not (f.axis and f.axis_origin and f.radius and f.normal):
            continue
        axis, at = np.array(f.axis, float), np.array(f.axis_origin, float)
        if float((np.array(f.center) - at) @ np.array(f.normal)) > 0:
            continue  # es un eje, no un agujero
        rel = s.vertices - at
        along = rel @ axis
        ring = np.abs(np.linalg.norm(rel - along[:, None] * axis, axis=1) - f.radius) < 0.01
        tall = f.area / (2 * math.pi * f.radius)
        middle = float((np.array(f.center) - at) @ axis)
        low, high = middle - tall / 2, middle + tall / 2
        inside = ring & (along > low - 0.02) & (along < high + 0.02)
        ends = along[inside]
        # Con bocas planas y la vuelta entera, la malla del agujero solo tiene puntos en sus dos bordes, repartidos en redondo.
        if len(ends) < 12 or not (np.minimum(np.abs(ends - low), np.abs(ends - high)) < 0.02).all():
            continue
        u = _basis(axis)[:2]
        turn = np.sort(np.arctan2(*(rel[inside] @ u.T).T))
        if np.diff(turn, append=turn[0] + 2 * np.pi).max() > 0.8:
            continue
        out.append((float(f.radius), axis, at, low, high))
    return out


def _find(store: GeometryStore, gid: str, s: Solid, job: JobContext | None) -> Smooth | None:
    if not s.closed or s.manifold is None:
        return None
    plain = _prismatic(s, job=job)
    if plain is not None and len(plain[0]) == 1:
        return Smooth(None, 0.0, blunt(plain[0]))
    bores = sorted(_bores(store, gid, s), key=lambda b: -b[0])
    for i, big in enumerate(bores):
        if i and bores[i - 1][0] == big[0]:
            continue
        plugs = []
        for r, axis, at, low, high in bores[i:]:
            basis = _basis(axis)
            place = np.column_stack([basis.T, at + axis * low])
            plugs.append(manifold3d.Manifold.cylinder(high - low, r + 0.01, quality=96).transform(place))
        body = s.manifold + manifold3d.Manifold.batch_boolean(plugs, manifold3d.OpType.Add)
        mesh = body.to_mesh()
        vertices, faces = np.asarray(mesh.vert_properties, float)[:, :3], np.asarray(mesh.tri_verts, np.int64)
        whole = Solid(vertices, faces, float(body.volume()), s.com, s.inertia, True)
        found = _prismatic(whole, job=job)
        if found is None:
            continue
        thick = blunt(found[0])
        if thick >= ROOM * 2 * big[0]:
            return Smooth(found[0], 2 * big[0], thick)
    return None if plain is None else Smooth(None, 0.0, blunt(plain[0]))


def smooth(jobs: JobManager, store: GeometryStore, gid: str, job: JobContext | None = None) -> Smooth | None:
    """La forma lisa de una geometría, o None si no es prismática. Queda en la caché de siempre."""
    s = solid(store, gid, "draft")
    if "smooth" in s.__dict__:
        return s.__dict__["smooth"]
    target = _cache_folder(jobs, jobs.cache_key("smooth", 1, s.digest)) / "smooth.npz"
    with _lock:
        if target.exists():
            with np.load(target) as data:
                hulls = [data[k] for k in data.files if k.startswith("h")]
                plug, thick = data["size"]
            out = None if thick <= 0 else Smooth(hulls or None, float(plug), float(thick))
        else:
            out = _find(store, gid, s, job)
            half = target.with_suffix(".tmp.npz")
            np.savez(half, size=np.array([out.plug, out.blunt] if out else [0.0, 0.0]), **{f"h{i}": h for i, h in enumerate(out.hulls or [])} if out else {})
            half.replace(target)
    s.__dict__["smooth"] = out
    return out


def smooth_parts(jobs: JobManager, store: GeometryStore, gids: list[str], job: JobContext | None = None) -> dict[str, Smooth]:
    out = {}
    for gid in dict.fromkeys(gids):
        if job:
            job.check()
        if (found := smooth(jobs, store, gid, job)) is not None:
            out[gid] = found
    return out
