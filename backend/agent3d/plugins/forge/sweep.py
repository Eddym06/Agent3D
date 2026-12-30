"""Mallas que se cruzan: la cuenta que más se repite al recorrer un movimiento, sola en este archivo para poder repartirla.

`travel.py` la usa aquí mismo y, si son muchas parejas, también en unos pocos procesos pequeños (unos 60 MB cada uno) que ejecutan este archivo.
Por eso no importa nada de Agent3D ni del núcleo de CAD. Cada pareja da lo mismo se calcule donde se calcule.
"""

from __future__ import annotations

import contextlib
import itertools
import logging
import os
import pickle
import subprocess
import sys
import threading
from collections.abc import Iterator
from dataclasses import dataclass
from typing import Any

import fcl
import manifold3d as mf
import numpy as np

log = logging.getLogger("agent3d.forge")
SHALLOW = 0.01  # mm: meterse menos que esto es apoyarse, y no se mide
WORKERS = min(4, max(1, (os.cpu_count() or 2) // 3))
WORTH = 1500  # Con menos parejas no compensa arrancar procesos
BLOCK = 250  # Parejas por encargo
PATIENCE = 90.0  # Segundos sin respuesta para dar por colgado a uno
KEEP = 45.0  # segundos que esperan los procesos por si hay otro recorrido


@dataclass
class Mesh:
    vertices: np.ndarray
    triangles: np.ndarray
    bvh: fcl.BVHModel
    manifold: mf.Manifold | None
    corners: np.ndarray
    error: float
    inner: fcl.BVHModel | None = None  # La misma, encogida SHALLOW: se hace la primera vez que hace falta
    plain: bool = True  # Su sólido sale de `vertices` y `triangles`: otro proceso puede rehacerlo igual


def tree(vertices: np.ndarray, triangles: np.ndarray) -> fcl.BVHModel:
    model = fcl.BVHModel()
    model.beginModel(len(vertices), len(triangles))
    model.addSubModel(vertices, triangles.astype(np.int64))
    model.endModel()
    return model


def solid_of(points: np.ndarray, tris: np.ndarray) -> mf.Manifold | None:
    if not len(tris):
        return None
    try:
        candidate = mf.Manifold(mf.Mesh(vert_properties=points.astype(np.float32), tri_verts=tris.astype(np.uint32)))
        return candidate if candidate.status() == mf.Error.NoError and candidate.volume() > 0 else None
    except Exception:
        return None


def _inner(mesh: Mesh) -> fcl.BVHModel:
    """La pieza con todas sus caras hacia dentro. Si otra no llega a ella, lo que comparten está a menos de SHALLOW de la superficie."""
    if mesh.inner is None:
        v, tri = mesh.vertices, mesh.triangles
        normal = np.cross(v[tri[:, 1]] - v[tri[:, 0]], v[tri[:, 2]] - v[tri[:, 0]])
        normal /= np.maximum(np.linalg.norm(normal, axis=1, keepdims=True), 1e-30)
        # Cada vértice va a donde sus caras, desplazadas, se vuelven a cortar
        square, side = np.zeros((len(v), 3, 3)), np.zeros((len(v), 3))
        for k in range(3):
            np.add.at(square, tri[:, k], normal[:, :, None] * normal[:, None, :])
            np.add.at(side, tri[:, k], normal)
        move = -SHALLOW * np.einsum("nij,nj->ni", np.linalg.pinv(square, rcond=1e-3, hermitian=True), side)
        size = np.linalg.norm(move, axis=1, keepdims=True)
        mesh.inner = tree(v + move * np.minimum(1.0, 4 * SHALLOW / np.maximum(size, 1e-30)), tri)
    return mesh.inner


def only_touching(mesh_a: Mesh, mesh_b: Mesh, a: Any, b: Any) -> bool:
    """De dos que se tocan: si solo se apoyan. Se encoge la de menos triángulos."""
    small, spot, other = (mesh_a, a, b) if len(mesh_a.triangles) <= len(mesh_b.triangles) else (mesh_b, b, a)
    if small.manifold is None:
        return False
    core = fcl.CollisionObject(_inner(small), fcl.Transform(spot.getRotation(), spot.getTranslation()))
    return not fcl.collide(core, other, fcl.CollisionRequest(), fcl.CollisionResult())


def gap_between(objects: tuple[Any, Any]) -> tuple[float, np.ndarray | None]:
    result = fcl.DistanceResult()
    gap = float(fcl.distance(objects[0], objects[1], fcl.DistanceRequest(enable_nearest_points=True), result))
    point = None
    if result.nearest_points:
        points = [np.array(p, float) for p in result.nearest_points]
        point = (points[0] + points[1]) / 2 if len(points) >= 2 else points[0]
    return max(gap, 0.0), point


def placed(mesh: Mesh, world: np.ndarray) -> fcl.CollisionObject:
    return fcl.CollisionObject(mesh.bvh, fcl.Transform(world[:3, :3], world[:3, 3]))


def pair(a: Mesh, b: Mesh, wa: np.ndarray, wb: np.ndarray, oa: Any, ob: Any, far: bool) -> tuple[bool, float, float, np.ndarray | None] | None:
    """(se tocan, volumen común o distancia, grosor medio, punto). Con `far`, None si no se tocan: cuánto les separa no hace falta."""
    if not fcl.collide(oa, ob, fcl.CollisionRequest(), fcl.CollisionResult()):
        if far:
            return None
        gap, point = gap_between((oa, ob))
        return False, gap, 0.0, point
    if only_touching(a, b, oa, ob):
        return True, 0.0, 0.0, None
    try:
        if a.manifold is None or b.manifold is None:
            raise ValueError
        common = a.manifold.transform(np.hstack([wa[:3, :3], wa[:3, 3].reshape(3, 1)])) ^ b.manifold.transform(np.hstack([wb[:3, :3], wb[:3, 3].reshape(3, 1)]))
        volume, area = float(common.volume()), float(common.surface_area())
    except Exception:
        volume = area = 0.0
    if volume <= 1e-9 or area <= 1e-9:
        return True, 0.0, 0.0, gap_between((oa, ob))[1]
    box = common.bounding_box()
    return True, volume, 2 * volume / area, (np.array(box[:3], float) + np.array(box[3:], float)) / 2


# --- Reparto --------------------------------------------------------------------------------------

Task = tuple[int, int, np.ndarray, np.ndarray]  # Malla, malla y sus sitios


class Helpers:
    """Los procesos que ayudan. Se guardan un rato por si hay que recorrer otra vez, y se cierran solos."""

    def __init__(self, args: list[str] | None = None, most: int = WORKERS) -> None:
        self.args, self.most = args or [sys.executable, "-I", __file__], most
        self.idle: list[subprocess.Popen[bytes]] = []
        self.lock, self.timer = threading.Lock(), None  # type: ignore[var-annotated]

    def _new(self) -> subprocess.Popen[bytes]:
        return subprocess.Popen(self.args, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,  # noqa: S603 - este mismo archivo
                                env={**os.environ, "OPENBLAS_NUM_THREADS": "1"}, creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)

    def warm(self) -> None:
        """Los arranca ya, para que estén listos cuando haga falta."""
        try:
            with self.lock:
                while len(self.idle) < self.most:
                    self.idle.append(self._new())
        except OSError:
            return
        self._later()

    def take(self) -> subprocess.Popen[bytes]:
        with self.lock:
            while self.idle:
                if (proc := self.idle.pop()).poll() is None:
                    return proc
        return self._new()

    def give(self, proc: subprocess.Popen[bytes]) -> None:
        with self.lock:
            keep = len(self.idle) < self.most
            if keep:
                self.idle.append(proc)
        if not keep:
            self.drop(proc)
        self._later()

    @contextlib.contextmanager
    def watch(self, proc: subprocess.Popen[bytes], seconds: float) -> Iterator[None]:
        """Si el proceso no contesta en ese tiempo se cierra, y a quien esperaba le llega como un fallo: uno colgado no puede parar a todo Agent3D."""
        timer = threading.Timer(seconds, proc.kill)
        timer.daemon = True
        timer.start()
        try:
            yield
        finally:
            timer.cancel()

    def drop(self, proc: subprocess.Popen[bytes]) -> None:
        proc.kill()
        proc.communicate()

    def _later(self) -> None:
        with self.lock:
            if self.timer is not None:
                self.timer.cancel()
            self.timer = threading.Timer(KEEP, self.clear)
            self.timer.daemon = True
            self.timer.start()

    def clear(self) -> None:
        with self.lock:
            gone, self.idle = self.idle, []
        for proc in gone:
            self.drop(proc)


HELPERS = Helpers()


class Crew:
    """Calcula parejas de antemano en unos procesos, en el orden en que se van a pedir. Lo que falle se dice, y se hace en casa."""

    def __init__(self, meshes: list[Mesh], tasks: list[Task]) -> None:
        packed = [tasks[k:k + BLOCK] for k in range(0, len(tasks), BLOCK)]
        self.blocks = [([(i, j) for i, j, _, _ in b], np.array([(wi, wj) for _, _, wi, wj in b])) for b in packed]
        self.done: list[list[Any] | None] = [None] * len(self.blocks)
        self.ready = [threading.Event() for _ in self.blocks]
        self.turn, self.stop, self.lock = itertools.count(), False, threading.Lock()
        self.alive = min(WORKERS, len(self.blocks))
        first = pickle.dumps([(m.vertices, m.triangles, m.corners, m.error) for m in meshes], protocol=5)
        for _ in range(self.alive):
            threading.Thread(target=self._serve, args=(first,), daemon=True).start()

    def _serve(self, first: bytes) -> None:
        proc, sane = None, False
        try:
            proc = HELPERS.take()
            assert proc.stdin is not None and proc.stdout is not None
            with HELPERS.watch(proc, PATIENCE):
                proc.stdin.write(first)
            while not self.stop and (k := next(self.turn)) < len(self.blocks):
                with HELPERS.watch(proc, PATIENCE):
                    pickle.dump(self.blocks[k], proc.stdin, protocol=5)
                    proc.stdin.flush()
                    self.done[k] = pickle.load(proc.stdout)  # noqa: S301 - lo escribe este mismo archivo
                self.ready[k].set()
            proc.stdin.flush()
            sane = True
        except Exception:  # Lo que no se pudo traer se hace en casa
            log.debug("Un ayudante no pudo con sus parejas", exc_info=True)
        finally:
            with self.lock:
                self.alive -= 1
                if not self.alive:  # Nadie más va a contestar
                    for e in self.ready:
                        e.set()
            if proc is not None:
                (HELPERS.give if sane else HELPERS.drop)(proc)

    def get(self, n: int) -> tuple[bool, Any]:
        """(si se calculó, el resultado) de la pareja número n."""
        k, i = divmod(n, BLOCK)
        self.ready[k].wait()
        got = self.done[k]
        return (True, got[i]) if got is not None else (False, None)

    def close(self) -> None:
        self.stop = True


def _work() -> None:
    """Lo que hace cada proceso: recibe unas mallas (una lista) o parejas de ellas (una tupla), y contesta a lo segundo."""
    from_, to = sys.stdin.buffer, sys.stdout.buffer
    meshes: list[Mesh] = []
    while True:
        try:
            got = pickle.load(from_)  # noqa: S301 - lo manda Agent3D
        except EOFError:
            return
        if isinstance(got, list):
            meshes = [Mesh(v, t, tree(v, t), solid_of(v, t), corners, error) for v, t, corners, error in got]
            continue
        pickle.dump([pair(meshes[i], meshes[j], wi, wj, placed(meshes[i], wi), placed(meshes[j], wj), True) for (i, j), (wi, wj) in zip(*got, strict=True)], to, protocol=5)
        to.flush()


if __name__ == "__main__":
    _work()
