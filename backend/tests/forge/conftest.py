from __future__ import annotations

import sys

import pytest


def _subprocess_blocked() -> bool:
    """True si el proceso está bajo el guardia que impide lanzar otros programas.

    Es el caso de la copia de trabajo de la persona que usa el guardia; fuera de ella no se salta nada.
    """
    try:
        sys.audit("subprocess.Popen")
    except PermissionError:
        return True
    return False


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    if not _subprocess_blocked():
        return
    for item in items:
        if item.name == "test_same_text_same_mesh_in_another_process":
            item.add_marker(pytest.mark.skip(reason="El guardia de esta copia no deja lanzar otro proceso para comparar la malla."))
