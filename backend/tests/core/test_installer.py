"""El instalador de Windows: lo que se puede comprobar sin construirlo entero (tarda minuto y medio y ocupa 270 MB)."""

from __future__ import annotations

import importlib.util
import os
import subprocess

import pytest

from agent3d.core.runtime import REPO
from agent3d.plugins.firmware import tools

SCRIPT = REPO / "scripts" / "instalador" / "construir.py"


@pytest.fixture(scope="module")
def script():
    spec = importlib.util.spec_from_file_location("construir", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_only_real_gpl_is_rejected(script):
    for bad in ("GPL-3.0-or-later", "AGPL-3.0", "GNU General Public License v2 (GPLv2)"):
        assert script.GPL.search(bad), bad
    for good in ("LGPL-2.1-only WITH OCCT-exception-1.0", "GNU Lesser General Public License v3", "MIT", "MPL-2.0"):
        assert not script.GPL.search(good), good


@pytest.mark.skipif(os.name != "nt", reason="Solo en Windows")
def test_program_compiles_and_refuses_to_delete_what_it_did_not_create(script, tmp_path):
    if not script.CSC.is_file():
        pytest.skip("Sin .NET Framework")
    exe = script.program(tmp_path, "0.0.1")
    (tmp_path / "mio.txt").write_text("mío")
    done = subprocess.run([str(exe), "/desinstalar", "/silencioso"], capture_output=True, timeout=60)
    assert done.returncode == 1 and (tmp_path / "mio.txt").is_file()


def test_tools_outside_the_repository_live_with_the_projects(monkeypatch, tmp_path):
    """Al actualizar se cambia la carpeta del programa entera: lo descargado no puede estar dentro."""
    monkeypatch.setattr(tools, "REPO", tmp_path / "app")
    monkeypatch.setenv("AGENT3D_HOME", str(tmp_path / "casa"))
    assert tools.folder().parent == (tmp_path / "casa" / "herramientas").resolve()
