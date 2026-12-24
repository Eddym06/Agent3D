from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier, Event, Lock

import numpy as np
import trimesh

from agent3d.plugins.motion.shapes import Solid, _decompose

WAIT = 20.0


def test_two_decompositions_at_once_do_not_share_files(rt, tmp_path):
    """Dos trabajos con la caché vacía: uno termina mientras el otro todavía lee su entrada."""
    rt.jobs.cache_dir = tmp_path / "cache"  # Vacía: la del resto de pruebas de motion es compartida.
    box = trimesh.creation.box((10, 10, 10))
    # Abierto (closed=False): obliga a descomponer.
    s = Solid(np.asarray(box.vertices, float), np.asarray(box.faces, np.int64), 1000.0, np.zeros(3), np.eye(3), False)
    both_reading, first_done, order = Barrier(2), Event(), Lock()
    arrived: list[int] = []

    class Job:
        """Ocupa el sitio del subproceso de CoACD: tiene abierta la entrada y escribe la salida."""

        def run_process(self, args, **_):
            source, partial = args[2], args[3]
            with open(source, "rb"):
                both_reading.wait(WAIT)
                with order:
                    arrived.append(1)
                    second = len(arrived) == 2
                if second:
                    assert first_done.wait(WAIT)
                np.savez(partial, excess=0.0, h0=s.vertices)
            return 0, ""

    def work() -> list[np.ndarray]:
        try:
            return _decompose(rt.jobs, s, "caja", Job())
        finally:
            first_done.set()

    with ThreadPoolExecutor(2) as pool:
        results = [f.result() for f in [pool.submit(work), pool.submit(work)]]

    for hulls in results:
        assert len(hulls) == 1
        np.testing.assert_array_equal(hulls[0], s.vertices)
    (folder,) = (rt.jobs.cache_dir / "motion").iterdir()
    assert [p.name for p in folder.iterdir()] == ["hulls.npz"]  # No quedan archivos de trabajo.


def test_decomposition_does_not_reserve_memory_per_core(rt, tmp_path):
    """Seis procesos con OpenBLAS a todos los núcleos agotaban la memoria de Windows y tumbaban el servidor."""
    rt.jobs.cache_dir = tmp_path / "cache"
    box = trimesh.creation.box((10, 10, 10))
    s = Solid(np.asarray(box.vertices, float), np.asarray(box.faces, np.int64), 1000.0, np.zeros(3), np.eye(3), False)
    seen = {}

    class Job:
        def run_process(self, args, *, env=None, **_):
            seen.update(env or {})
            np.savez(args[3], excess=0.0, h0=s.vertices)
            return 0, ""

    _decompose(rt.jobs, s, "caja", Job())
    assert seen["OPENBLAS_NUM_THREADS"] == "1"
