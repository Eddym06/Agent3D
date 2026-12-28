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


def test_shapes_are_kept_even_when_refining_never_ends(tmp_path, monkeypatch):
    """Una rueda no acababa nunca de afinarse: su resultado no se guardaba y cada arranque volvía a calcularla entera."""
    import contextlib
    import types

    import numpy as np

    from agent3d.core.errors import A3DError
    from agent3d.core.jobs import JobManager
    from agent3d.plugins.motion import shapes

    monkeypatch.setattr(shapes, "_prismatic", lambda *a, **k: None)
    calls = []

    def run_process(args, **k):
        calls.append(args)
        np.savez(args[3], h0=np.eye(4, 3))
        raise A3DError("process_timeout", "Se acabó el tiempo")

    box = np.array([[x, y, z] for x in (0, 1) for y in (0, 1) for z in (0, 1)], float)
    piece = lambda: shapes.Solid(box, np.array([[0, 1, 3], [4, 5, 7]]), 0.1, np.zeros(3), np.eye(3), True)  # noqa: E731
    jobs = types.SimpleNamespace(cache_dir=tmp_path, cache_key=JobManager.cache_key.__get__(object()))
    jobs.cache_path = lambda plugin, key: ((tmp_path / plugin / key).mkdir(parents=True, exist_ok=True), tmp_path / plugin / key)[1]
    job = types.SimpleNamespace(run_process=run_process, check=lambda: None)
    with contextlib.suppress(KeyError):
        first = shapes._decompose(jobs, piece(), "Rueda", job)
    again = shapes._decompose(jobs, piece(), "Rueda", job)
    assert len(calls) == 1 and len(first) == len(again) == 1


def test_shapes_get_ready_while_designing(tmp_path):
    import time

    from agent3d.core.runtime import Runtime
    from agent3d.plugins.motion import warm

    rt = Runtime(tmp_path / "h")
    source = '''forgedown 1
assembly "Bisagra" {
  material pla
  piece a "Fija" { c = add box [20, 20, 5] mm at [0, 0, 0]
    h = cut cylinder d 6 mm h 20 mm at [0, 0, -5] mm }
  piece b "Móvil" { c = add box [20, 20, 5] mm at [0, 0, 0] }
  place a at [0, 0, 0]
  place b at [0, 0, 10] mm
  joint j = revolute a b at [0, 0, 5] mm axis z
}'''
    warmer = warm.Warmer(rt)
    try:
        assert rt.bus.execute("forge.create", {"source": source}, actor="agent").ok
        end = time.time() + 40
        ready = lambda: [s for s in warm.convex_parts.__globals__["_cache"].get(rt.project.geometry, {}).values() if "coacd" in s.hulls]  # noqa: E731
        while len(ready()) < 2 and time.time() < end:
            time.sleep(0.2)
        assert len(ready()) == 2
        assert not [j for j in rt.jobs.list() if j.command == "motion.warm"]  # Nadie lo pidió: no se enseña
    finally:
        warmer.close()
