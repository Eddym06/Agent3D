from __future__ import annotations

import os
import shutil
from pathlib import Path

import pytest

from agent3d.core.runtime import Runtime

SAMPLE = Path(__file__).parent / "data" / "prensa" / "prensa.a3d"
os.environ["AGENT3D_ROOTS"] = os.pathsep.join(filter(None, (os.environ.get("AGENT3D_ROOTS"), str(SAMPLE.parents[1]))))


@pytest.fixture
def rt(tmp_path: Path):
    runtime = Runtime(tmp_path / "home")
    yield runtime
    runtime.close()


@pytest.fixture
def run(rt):
    """Ejecuta un comando y falla con el mensaje si no sale bien. Devuelve el resultado."""

    def _run(name: str, /, actor: str = "human", **params):
        res = rt.bus.execute(name, params, actor=actor)
        assert res.ok, res.error
        return res.job if res.job else res.result

    return _run


@pytest.fixture
def prensa(rt, run):
    """Runtime con la prensa de ejemplo abierta."""
    run("project.open", path=str(SAMPLE))
    return rt


@pytest.fixture
def prensa_file(tmp_path: Path) -> Path:
    return Path(shutil.copy(SAMPLE, tmp_path / "copia.a3d"))
