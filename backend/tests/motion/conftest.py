from __future__ import annotations

import pytest
from build123d import Box, Cylinder

from agent3d.core.models import Part, Pose


@pytest.fixture(scope="session")
def _shapes(tmp_path_factory):
    return tmp_path_factory.mktemp("formas")


@pytest.fixture(autouse=True)
def _shared_cache(rt, _shapes):
    """Las formas de choque se calculan una vez para todas las pruebas."""
    rt.jobs.cache_dir = _shapes


@pytest.fixture
def add(rt):
    """add("p_a", forma, pos=(x, y, z), density=…): mete una pieza en el proyecto abierto."""

    def _add(pid, shape, pos=(0, 0, 0), quat=(0, 0, 0, 1), density=7850.0, material=None, name=None):
        g = rt.project.geometry.add(shape, pid)

        def edit(doc):
            doc.geometries[g.id] = g
            pose = Pose(position=pos, quat=quat)
            doc.parts[pid] = Part(id=pid, name=name or pid, geometry=g.id, pose=pose, home=pose.model_copy(),
                                  density=density, material=material)

        rt.edit("prueba", edit)
        return pid

    return _add


@pytest.fixture
def sim(rt, run):
    """Simula y devuelve el resumen."""

    def _sim(**params):
        job = run("motion.simulate", **params)
        info = rt.jobs.wait(job.id, 120)
        assert info.status == "done", info.error
        return info.result

    return _sim


@pytest.fixture
def fail(rt):
    """Ejecuta algo que debe fallar y devuelve el error."""

    def _fail(name, **params):
        res = rt.bus.execute(name, params)
        if res.job:
            info = rt.jobs.wait(res.job.id, 60)
            assert info.status == "failed", info
            return info.error
        assert not res.ok, res.result
        return res.error

    return _fail


@pytest.fixture
def three(add, run):
    """Una base y tres piezas: dos giran y una avanza."""
    add("p_base", Box(300, 100, 5), pos=(0, 0, -10))
    run("joints.create", type="fixed", child="p_base")
    ids = {}
    for name, x in (("a", -100), ("b", 0)):
        add(f"p_{name}", Cylinder(20, 10), pos=(x, 0, 0))
        ids[name] = run("joints.create", type="revolute", parent="p_base", child=f"p_{name}", origin=[x, 0, 0], axis=[0, 0, 1], name=name)["joint"]["id"]
    add("p_c", Box(20, 20, 10), pos=(100, 0, 0))
    ids["c"] = run("joints.create", type="slider", parent="p_base", child="p_c", origin=[100, 0, 0], axis=[1, 0, 0], name="c")["joint"]["id"]
    return ids
