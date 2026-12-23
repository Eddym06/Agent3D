from __future__ import annotations

import pytest

from agent3d.core.models import Part, Pose
from agent3d.core.runtime import REPO, Runtime
from agent3d.plugins.fea import tools


@pytest.fixture(scope="session")
def _tools():
    """Las pruebas de cálculo real se saltan si no están los programas: en el CI no están."""
    home = REPO / ".home"
    if not all(tools.find(home, n) for n in ("gmsh", "ccx")):
        pytest.skip("Faltan Gmsh y CalculiX: ejecuta fea.install_tools")


@pytest.fixture
def add(rt: Runtime):
    """Mete una forma de build123d en el proyecto como pieza."""

    def _add(shape, pid="p_pieza", material="steel", pose: Pose | None = None, name="Pieza"):
        geo = rt.project.geometry.add(shape, name)

        def put(doc):
            doc.geometries[geo.id] = geo
            doc.parts[pid] = Part(id=pid, name=name, geometry=geo.id, material=material, pose=pose or Pose(), home=pose or Pose())

        rt.edit("Añadir", put)
        return geo

    return _add


@pytest.fixture
def face():
    def _face(geo, axis: int, sign: int, kind="plane") -> str:
        """La cara plana más extrema en esa dirección."""
        found = [f for f in geo.faces if f.kind == kind and f.normal and f.normal[axis] * sign > 0.99]
        return max(found, key=lambda f: f.center[axis] * sign).id

    return _face


@pytest.fixture
def job(rt, run):
    def _job(name: str, **params):
        info = rt.jobs.wait(run(name, **params).id, 600)
        assert info.status == "done", info.error
        return info.result

    return _job
