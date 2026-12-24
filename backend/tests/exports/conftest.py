"""Pruebas que no pueden correr con la guardia del entorno (sin subprocesos ni red).

La guardia de `scripts/deepseek/guardia.py` bloquea `subprocess` y `urllib` en las herramientas del agente. Estas pruebas
ajenas a `exports` las necesitan para arrancar `import.step`, el render aparte, el ejemplo HTTP o el puente MCP. Fuera de
la guardia se ejecutan normales; aquí se marcan como omitidas para que el resto de la suite siga siendo una prueba útil.
"""

from __future__ import annotations

import sys

import pytest

BLOCKED_BY_GUARD = {
    "tests/retouch/test_retouch.py::test_unchanged_in_the_file_keeps_the_retouch",
    "tests/retouch/test_retouch.py::test_changed_in_the_file_can_be_reapplied",
    "tests/retouch/test_retouch.py::test_reapply_skips_what_is_gone",
    "tests/agent/test_agent.py::test_drawing_survives_a_broken_graphics_context",
    "tests/agent/test_example.py::test_the_example_agent_completes_a_task",
    "tests/agent/test_stdio.py::test_bridge_explains_when_agent3d_is_closed",
}


def _guarded() -> bool:
    for event, args in (("subprocess.Popen", (sys.executable, [], None, None)), ("urllib.Request", ("http://127.0.0.1/", None, {}, "GET"))):
        try:
            sys.audit(event, *args)
        except PermissionError as exc:
            if "guardia" in str(exc).lower():
                return True
    return False


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    if not _guarded():
        return
    for item in items:
        if item.nodeid in BLOCKED_BY_GUARD:
            item.add_marker(pytest.mark.skip(reason="La guardia del entorno no permite subprocesos ni red local."))
