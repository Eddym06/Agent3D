"""Datos sólidos de cada geometría: malla soldada, masa, inercia, envolventes convexas y modelos de choque.

Lo comparten `motion` y `steps`. Las geometrías son inmutables, así que todo se guarda mientras viva el proyecto.
Unidades internas: mm.
"""

from __future__ import annotations

import hashlib
import json
import logging
import sys
import tempfile
import time
import weakref
from collections import defaultdict
from collections.abc import Iterable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from functools import cached_property
from pathlib import Path
from threading import Lock
from types import SimpleNamespace
from typing import TYPE_CHECKING, Any

import fcl
import manifold3d
import numpy as np
import trimesh
from nanocct.BRepGProp import BRepGProp
from nanocct.GProp import GProp_GProps

from ...core import memory
from ...core.errors import A3DError
from ...core.geometry import GeometryStore
from ...core.shelf import Shelf
from .layers import layered
from .prismatic import PRISM_ERROR, _prismatic

if TYPE_CHECKING:
    from ...core.jobs import JobContext, JobManager

log = logging.getLogger("agent3d.motion")
COACD_OPTIONS: dict[str, Any] = {
    "thresholds": [0.15, 0.05], "preprocess_mode": "off", "resolution": 500, "quick": 60, "mcts_nodes": 10, "mcts_iterations": 10,
    "mcts_max_depth": 1, "max_ch_vertex": 48, "decimate": True, "max_convex_hull": 48, "seed": 0,
}
COACD_TIMEOUT = 90.0
REFINE = 12.0  # s para afinar una descomposición que ya vale: en una rueda no acababa nunca
CONVEX = 0.985  # una pieza que llena esta parte de su envolvente se da por convexa
SHARE = 0.6  # parte de la barra de progreso que ocupan las formas de choque cuando hay que calcularlas


@dataclass
class Solid:
    vertices: np.ndarray  # (n, 3) float64, soldados
    faces: np.ndarray  # (m, 3) int64
    volume: float  # mm³
    com: np.ndarray  # mm
    inertia: np.ndarray  # (3, 3) mm⁵ con densidad 1, respecto al centro de masa
    closed: bool  # False: superficie abierta, masa estimada con su envolvente
    hulls: dict[str, list[np.ndarray]] = field(default_factory=dict)
    hulls_error: dict[str, float] = field(default_factory=dict)  # mm: apartamiento máximo de la partición
    notes: list[str] = field(default_factory=list)

    @cached_property
    def lo(self) -> np.ndarray:
        return self.vertices.min(axis=0)

    @cached_property
    def hi(self) -> np.ndarray:
        return self.vertices.max(axis=0)

    @cached_property
    def hull(self) -> np.ndarray:
        """Vértices de la envolvente convexa."""
        try:
            return np.asarray(trimesh.convex.convex_hull(self.vertices).vertices, float)
        except Exception:
            # Una chapa plana no tiene envolvente con volumen: se le da un grosor mínimo.
            return np.vstack([self.vertices - 0.05, self.vertices + 0.05])

    @cached_property
    def bvh(self) -> fcl.BVHModel:
        model = fcl.BVHModel()
        model.beginModel(len(self.vertices), len(self.faces))
        model.addSubModel(self.vertices, self.faces)
        model.endModel()
        return model

    @cached_property
    def manifold(self) -> manifold3d.Manifold | None:
        """Sólido para calcular intersecciones exactas. None si la malla no es cerrada."""
        try:
            m = manifold3d.Manifold(manifold3d.Mesh(self.vertices.astype(np.float32), self.faces.astype(np.uint32)))
        except manifold3d.ManifoldError:  # Superficie abierta
            return None
        return m if m.status() == manifold3d.Error.NoError and m.volume() > 0 else None

    @cached_property
    def digest(self) -> str:
        h = hashlib.sha1(np.round(self.vertices, 3).astype("<f4").tobytes())
        h.update(self.faces.astype("<u4").tobytes())
        return h.hexdigest()[:16]


_cache: weakref.WeakKeyDictionary[GeometryStore, dict[tuple[str, str], Solid]] = weakref.WeakKeyDictionary()
_cache_lock = Lock()  # crear la carpeta de caché a la vez desde varios hilos puede fallar en Windows
_turns: defaultdict[str, Lock] = defaultdict(Lock)  # por forma: quien la necesita espera a quien ya la calcula
_coacd_lock = Lock()  # si no se puede lanzar el proceso, CoACD se usa aquí mismo sin dos a la vez


def forget() -> None:
    """Las mallas soldadas y sus árboles de choque se rehacen en milisegundos; las particiones están en el disco."""
    _cache.clear()


memory.cleaners.append(forget)


def _cache_folder(jobs: JobManager, key: str) -> Path:
    with _cache_lock:
        return jobs.cache_path("motion", key)

# OpenBLAS reserva memoria por cada núcleo al arrancar: con 22 eran 1,4 GB por proceso, y seis a la vez agotaban la de Windows, que
# entonces tumba el servidor con un «stack overflow» engañoso. CoACD no usa OpenBLAS: con un hilo tarda y da lo mismo con 0,06 GB.
LEAN = {"OPENBLAS_NUM_THREADS": "1"}


def weld(positions: np.ndarray, triangles: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    mesh = trimesh.Trimesh(positions.astype(float), triangles.astype(np.int64), process=False)
    mesh.merge_vertices(digits_vertex=4)
    mesh.update_faces(mesh.nondegenerate_faces())
    mesh.remove_unreferenced_vertices()
    return np.asarray(mesh.vertices, float), np.asarray(mesh.faces, np.int64)


def solid(store: GeometryStore, gid: str, quality: str = "normal") -> Solid:
    known = _cache.setdefault(store, {})
    if (gid, quality) in known:
        return known[gid, quality]
    for old in [k for k in known if not store.has(k[0])]:
        known.pop(old, None)
    data = store.mesh(gid, quality)
    vertices, faces = weld(data.positions, data.triangles)
    meta = store.meta(gid)
    if meta.solids and meta.volume > 0:
        if meta.source == "mesh":  # STL o 3MF: no hay B-Rep que integrar
            body = trimesh.Trimesh(vertices, faces, process=False)
            inertia = np.asarray(body.moment_inertia, float) / float(body.density)
        else:
            props = GProp_GProps()
            BRepGProp.VolumeProperties_s(store.shape(gid).wrapped, props)
            m = props.MatrixOfInertia()
            inertia = np.array([[m.Value(i, j) for j in (1, 2, 3)] for i in (1, 2, 3)], float)
        out = Solid(vertices, faces, meta.volume, np.array(meta.center_of_mass, float), inertia, True)
        # La inercia ha de ser físicamente posible: con caras mal orientadas OpenCascade puede dar valores negativos.
        w = np.linalg.eigvalsh((inertia + inertia.T) / 2)
        if not (np.isfinite(inertia).all() and w[0] > 0 and w[0] + w[1] >= w[2] * (1 - 1e-6)):
            _from_hull(out)
    else:
        out = Solid(vertices, faces, 0.0, np.zeros(3), np.zeros((3, 3)), False)
        _from_hull(out)
    known[gid, quality] = out
    return out


def _from_hull(s: Solid) -> None:
    hull = trimesh.convex.convex_hull(s.hull)
    s.volume = max(float(hull.volume), 1e-3)
    s.com = np.asarray(hull.center_mass, float)
    s.inertia = np.asarray(hull.moment_inertia, float) / float(hull.density)
    s.closed = False


def convex_parts(jobs: JobManager, store: GeometryStore, gids: Iterable[str], *, draft: bool,
                 job: JobContext | None = None, names: dict[str, str] | None = None, gentle: bool = False) -> dict[str, list[np.ndarray]]:
    """Envolventes convexas (vértices en mm) por geometría. En borrador, una sola por pieza. `names` son los que ve quien espera.
    `gentle`: sin prisa, cediendo el procesador."""
    gids = list(dict.fromkeys(gids))
    solids = {}
    for i, g in enumerate(gids):
        if job and (g, "draft") not in _cache.get(store, {}):
            job.progress(None, f"Midiendo las piezas: {i + 1} de {len(gids)}")
        solids[g] = solid(store, g, "draft")
    if draft:
        return {g: [s.hull] for g, s in solids.items()}
    ahead(jobs, store, solids, job, gentle)
    pending = [g for g in gids if "coacd" not in solids[g].hulls]
    busy, lock = list(pending), Lock()

    def say() -> None:
        # La primera vez puede tardar: se dice qué pieza falta, para que no parezca parado.
        if job and busy:
            done = len(pending) - len(busy)
            job.progress(SHARE * done / len(pending), f"Formas de choque: {done} de {len(pending)} piezas (solo la primera vez). Calculando «{(names or {}).get(busy[0]) or store.meta(busy[0]).name}»")

    def work(gid: str) -> None:
        s = solids[gid]
        turn = _turns[s.digest]
        while not turn.acquire(timeout=0.2):
            if job:
                job.check()
        try:
            if "coacd" not in s.hulls:
                s.hulls["coacd"] = _decompose(jobs, s, store.meta(gid).name, job, gentle)
        finally:
            turn.release()
        with lock:
            busy.remove(gid)
            say()

    if pending:
        say()
        with ThreadPoolExecutor(min(2 if gentle else 6, len(pending))) as pool:
            for future in [pool.submit(work, g) for g in pending]:
                future.result()
    return {g: s.hulls["coacd"] for g, s in solids.items()}


def ahead(jobs: JobManager, store: GeometryStore, solids: dict[str, Solid], job: JobContext | None, gentle: bool = False) -> None:
    """Con muchas piezas nuevas, sus particiones se hacen a la vez en los procesos que ayudan a fabricar. Quedan guardadas, y luego se encuentran hechas."""
    new = {s.digest: g for g, s in solids.items() if "coacd" not in s.hulls and s.closed and len(s.faces)}
    if len(new) < 2:
        return
    names = {d: smooth_key(jobs, solids[g]) for d, g in new.items()}
    there = _book(jobs).known(list(names.values()))
    todo = [new[d] for d, k in names.items() if k not in there]
    from ..forge.builders import errands

    fields = ("kind", "axis", "axis_origin", "radius", "normal", "center", "area")
    work = [(s.vertices, s.faces, s.volume, s.com, s.inertia, [{k: getattr(f, k) for k in fields} for f in store.meta(g).faces if f.kind == "cylinder"])
            for g in todo for s in (solids[g],)]
    results = errands("agent3d.plugins.motion.shapes:partitions", work, 0.08, 1 if gentle else None)
    for done, (i, got) in enumerate(results or (), 1):
        if job:
            job.progress(SHARE * done / len(work), f"Formas de choque: {done} de {len(work)} piezas (solo la primera vez).")
        if got is None:
            continue
        s = solids[todo[i]]
        keep(jobs, _prism_key(jobs, s), *got["prism"])
        if "layers" in got:
            keep(jobs, _layers_key(jobs, s), *got["layers"])
        keep(jobs, smooth_key(jobs, s), *got["smooth"])


def partitions(x: tuple[Any, ...]) -> dict[str, Any]:
    """Lo mismo que harían `_decompose` y `smooth`, en un proceso aparte y con todo lo que necesita a mano."""
    from .smooth import find, flat

    *body, faces = x
    s = Solid(*body, True)
    out: dict[str, Any] = {"prism": ([], 0.0)}
    if s.manifold is not None:
        out["prism"] = _prismatic(s, PRISM_ERROR) or ([], 0.0)
        s.hulls["coacd"] = out["prism"][0]
        if out["prism"][0]:
            s.hulls_error["prism"] = out["prism"][1]
        elif s.volume < float(trimesh.convex.convex_hull(s.hull).volume) * CONVEX:
            out["layers"] = layered(s, None) or ([], 1.0)
    out["smooth"] = flat(find([SimpleNamespace(**f) for f in faces], s, None))
    return out


def _prism_key(jobs: JobManager, s: Solid) -> str:
    return jobs.cache_key("prism", 2, s.digest, PRISM_ERROR)


def _layers_key(jobs: JobManager, s: Solid) -> str:
    return jobs.cache_key("layers", 2, s.digest)


def smooth_key(jobs: JobManager, s: Solid) -> str:
    return jobs.cache_key("smooth", 1, s.digest)


def _decompose(jobs: JobManager, s: Solid, name: str, job: JobContext | None, gentle: bool = False) -> list[np.ndarray]:
    hull_volume = float(trimesh.convex.convex_hull(s.hull).volume)
    if s.closed and s.volume >= hull_volume * CONVEX:
        s.hulls_error["prism"] = 0.0
        return [s.hull]  # Ya es convexa salvo detalles menores.
    prepared = _prismatic_cached(jobs, s, job)
    if prepared is not None:
        return prepared
    if s.closed and s.manifold is not None and (hulls := _layered_cached(jobs, s, job)):
        return hulls
    options = {**COACD_OPTIONS, "preprocess_mode": "off" if s.manifold is not None else "on",
               "preprocess_resolution": 30}
    folder = _cache_folder(jobs, jobs.cache_key("coacd", 2, s.digest, options))
    target = folder / "hulls.npz"
    if target.exists():
        return _load(target) or [s.hull]
    # Cada intento usa sus propios archivos: dos trabajos pueden descomponer la misma pieza a la vez.
    with tempfile.TemporaryDirectory(dir=folder, ignore_cleanup_errors=True) as tmp:
        source, partial = Path(tmp) / "mesh.npz", Path(tmp) / "partial.npz"
        np.savez(source, v=s.vertices, f=s.faces, volume=s.volume)
        args = [sys.executable, str(Path(__file__).with_name("_coacd.py")), str(source), str(partial), json.dumps(options)]
        try:
            if job is None:
                raise A3DError("no_job", "La descomposición solo se calcula dentro de un trabajo.")
            try:
                # La primera pasada es rápida y ya vale; se sigue afinando mientras mejore.
                late = lambda: partial.exists() and time.time() - partial.stat().st_mtime > REFINE  # noqa: E731
                _, text = job.run_process(args, cwd=folder, timeout=COACD_TIMEOUT, env=LEAN, enough=late, gentle=gentle)
            except OSError as exc:
                # Si el sistema no deja lanzar procesos, se descompone en este mismo proceso, de uno en uno.
                log.warning("No se pudo lanzar CoACD para %s (%s): se descompone en este proceso.", name, exc)
                from . import _coacd

                with _coacd_lock:
                    if job is not None:
                        job.check()
                    _coacd.decompose(str(source), str(partial), json.dumps(options))
                text = ""
            if not partial.exists():
                raise A3DError("coacd_failed", "La descomposición convexa falló.", details=text[-500:])
        except A3DError as exc:
            if exc.code == "cancelled":
                raise
            if not (partial.exists() and _readable(partial)):  # Si se acabó el tiempo afinando, vale lo que ya había, y se guarda.
                log.warning("CoACD no pudo con %s: %s", name, exc.message)
                s.notes.append(f"«{name}» choca con su envolvente convexa: la descomposición no terminó.")
                return [s.hull]
        hulls = _load(partial)
        try:
            if not target.exists():
                partial.replace(target)
        except OSError:  # Otro trabajo la publicó a la vez y Windows no deja sustituirla mientras se lee.
            if not target.exists():
                raise
    return hulls or [s.hull]


def _prismatic_cached(jobs: JobManager, s: Solid, job: JobContext | None) -> list[np.ndarray] | None:
    """Partición convexa exacta de una pieza prismática, guardada en el equipo. None si no lo es."""
    if not s.closed or s.manifold is None:
        return None
    key = _prism_key(jobs, s)
    kept = recall(jobs, key)
    if kept is None:
        kept = _prismatic(s, PRISM_ERROR, job=job) or ([], 0.0)  # También se apunta que no lo es: averiguarlo cuesta lo mismo
        keep(jobs, key, *kept)
    if not kept[0]:
        return None
    s.hulls_error["prism"] = float(kept[1])
    return kept[0]


def _layered_cached(jobs: JobManager, s: Solid, job: JobContext | None) -> list[np.ndarray] | None:
    """Partición por capas, aproximada. Si una forma no se deja, se apunta para no repetir el intento."""
    key = _layers_key(jobs, s)
    kept = recall(jobs, key)
    if kept is None:
        kept = layered(s, job) or ([], 1.0)
        keep(jobs, key, *kept)
    return kept[0] or None


_books: dict[Path, Shelf] = {}


def _book(jobs: JobManager) -> Shelf:
    """Las formas de choque van juntas en una base: con doscientas piezas distintas, crear sus archivos tardaba más que calcularlas."""
    with _cache_lock:
        if jobs.cache_dir not in _books:
            _books[jobs.cache_dir] = Shelf(Path(jobs.cache_dir) / "choques.db", 96 * 1024 * 1024)
        return _books[jobs.cache_dir]


def close(jobs: JobManager) -> None:
    with _cache_lock:
        book = _books.pop(jobs.cache_dir, None)
    if book is not None:
        book.close()


def keep(jobs: JobManager, key: str, hulls: list[np.ndarray], *numbers: float) -> None:
    head = np.array([len(numbers), *(len(h) for h in hulls)], "<i4")
    body = np.concatenate([np.array(numbers, float), *(np.asarray(h, float).ravel() for h in hulls)])
    _book(jobs).put(key, len(head).to_bytes(4, "little") + head.tobytes() + body.astype("<f8").tobytes())


def recall(jobs: JobManager, key: str) -> tuple[list[np.ndarray], *tuple[float, ...]] | None:
    raw = _book(jobs).get(key)
    if raw is None:
        return None
    n = int.from_bytes(raw[:4], "little")
    many, *sizes = np.frombuffer(raw, "<i4", n, 4).tolist()
    body = np.frombuffer(raw, "<f8", offset=4 + 4 * n).copy()
    ends = many + 3 * np.cumsum(sizes, dtype=int)
    return [body[e - 3 * k: e].reshape(-1, 3) for e, k in zip(ends.tolist(), sizes, strict=True)], *body[:many].tolist()


def _load(path: Path) -> list[np.ndarray]:
    with np.load(path) as data:
        return [data[k] for k in data.files if k not in ("excess", "error")]


Placed = tuple[str, np.ndarray, np.ndarray]  # geometría, giro (3x3) y posición (mm)


def touching(store: GeometryStore, a: Placed, b: Placed) -> bool:
    """¿Se cortan las superficies reales? Rápido, pero no dice cuánto."""
    oa, ob = (fcl.CollisionObject(solid(store, g).bvh, fcl.Transform(r, p)) for g, r, p in (a, b))
    return fcl.collide(oa, ob, fcl.CollisionRequest(), fcl.CollisionResult()) > 0


def overlap(store: GeometryStore, a: Placed, b: Placed) -> tuple[float, float, np.ndarray] | None:
    """Volumen común de dos piezas: (mm³, espesor medio en mm, centro). None si no comparten volumen o no son sólidos.

    El espesor medio es 2·V/S: en un roce fino (rosca, ajuste) da su profundidad real; en un choque franco se queda corto."""
    ma, mb = (solid(store, g).manifold for g, _, _ in (a, b))
    if ma is None or mb is None:
        return None
    ta, tb = (m.transform(np.hstack([r, np.reshape(p, (3, 1))])) for m, (_, r, p) in ((ma, a), (mb, b)))
    common = ta ^ tb
    volume, area = float(common.volume()), float(common.surface_area())
    if volume <= 1e-6 or area <= 1e-9:
        return None
    box = common.bounding_box()
    return volume, 2 * volume / area, (np.array(box[:3]) + np.array(box[3:])) / 2


def _readable(path: Path) -> bool:
    try:
        with np.load(path) as data:
            return any(k not in ("excess", "error") and len(data[k]) for k in data.files)
    except Exception:
        return False


# --- Rotaciones: cuaternión [x, y, z, w] <-> matriz ------------------------------------------


def rot(q: Iterable[float]) -> np.ndarray:
    x, y, z, w = q
    return np.array([
        [1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
        [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
        [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)],
    ])


def quat(r: np.ndarray) -> tuple[float, float, float, float]:
    t = np.trace(r)
    if t > 0:
        s = 2 * np.sqrt(t + 1)
        q = ((r[2, 1] - r[1, 2]) / s, (r[0, 2] - r[2, 0]) / s, (r[1, 0] - r[0, 1]) / s, s / 4)
    else:
        i = int(np.argmax(np.diag(r)))
        j, k = (i + 1) % 3, (i + 2) % 3
        s = 2 * np.sqrt(max(1 + r[i, i] - r[j, j] - r[k, k], 1e-18))
        v = [0.0] * 3
        v[i], v[j], v[k] = s / 4, (r[j, i] + r[i, j]) / s, (r[k, i] + r[i, k]) / s
        q = (*v, (r[k, j] - r[j, k]) / s)
    n = float(np.linalg.norm(q))
    return tuple(float(c / n) for c in q)  # type: ignore[return-value]
