"""Una pasada corta del generador de diseños al azar (`fuzz.py`) y los fallos que ha encontrado."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import pytest

from agent3d.core.errors import A3DError
from agent3d.plugins.forge import engine
from agent3d.plugins.forge.clay import surfacing

_spec = importlib.util.spec_from_file_location("forge_fuzz", Path(__file__).with_name("fuzz.py"))
fuzz = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = fuzz
_spec.loader.exec_module(fuzz)


def make(body: str):
    return engine.make(f'forgedown 1\npart "Prueba" {{\n{body}\n}}')


def refused(body: str) -> str:
    with pytest.raises(A3DError) as error:
        make(body)
    assert error.value.hint or error.value.details
    return error.value.message


def test_random_designs_measure_well_or_are_refused_with_a_reason():
    out = fuzz.run(seed=7, count=64)
    assert out["issues"] == []


def test_a_draft_that_passes_its_own_tip_is_refused():
    cone = "b = add cone d 6.05 mm d2 5.06 mm h 38 mm at [0, 0, 0]\n"
    assert "se cruzarían" in refused(cone + "x = draft 41 deg faces b.sides from b.bottom")
    assert make(cone + "x = draft 2 deg faces b.sides from b.bottom").body.volume > 0


def test_a_hollow_whose_walls_cross_is_refused():
    body = """b = add revolve [[2.6068, 0], [19.17, 0], [19.17, 18.35], [0, 18.35]] mm at [0, 0, 0]
x0 = add box [4.02, 20.37, 16.07] mm at [-18.7281, -11.4562, 1.1017] mm
x1 = hollow {} mm open b.top"""
    assert "se cruzarían" in refused(body.format(7.1))


def test_a_corner_radius_cannot_be_negative():
    assert "negativo" in refused("b = add profile [[0, 0], [30, 0], [30, 20, -2], [0, 20]] mm h 5 mm at [0, 0, 0]")


def test_a_thin_sculpted_wall_does_not_fold_over_itself():
    made = make("""a = blob sphere 24.36 mm at [0, 0, 12.18] mm detail 1.0809 mm
b = carve sphere 17.9 mm at [2.1353, 0, 12.18] mm soft 0.7006 mm""")
    assert not surfacing.folded(made.body.shape.manifold)
