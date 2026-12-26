"""Si el entorno no deja lanzar Node.js, las pruebas que lo usan se saltan y lo dicen."""

from __future__ import annotations

import inspect
import shutil
import subprocess
from pathlib import Path

import pytest


def _node_can_run() -> bool:
    exe = shutil.which("node")
    if exe is None:
        return False
    try:
        done = subprocess.run([exe, "--version"], capture_output=True, timeout=10)  # noqa: S603
        return done.returncode == 0
    except (PermissionError, OSError, subprocess.SubprocessError):
        return False


def _needs_node(item: pytest.Item) -> bool:
    if Path(str(item.fspath)).name not in ("test_emulators.py", "test_mega.py"):
        return False
    try:
        source = inspect.getsource(item.obj)
    except (OSError, TypeError):
        return False
    return any(word in source for word in ("node(", "node_probe(", "probe("))


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    if _node_can_run():
        return
    mark = pytest.mark.skip(reason="este entorno no permite lanzar Node.js")
    for item in items:
        if _needs_node(item):
            item.add_marker(mark)
