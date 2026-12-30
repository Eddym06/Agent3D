"""Mirar la memoria antes de un cálculo grande: caber, esperar turno, soltar lo guardado o negarse."""

import threading
import time

import pytest

from agent3d.core import memory
from agent3d.core.errors import A3DError
from agent3d.plugins.fea import fast, solver


@pytest.fixture
def left(monkeypatch):
    now = {"gb": 4.0}
    monkeypatch.setattr(memory, "free", lambda: now["gb"])
    monkeypatch.setattr(memory, "cleaners", [])
    return now


def test_the_real_figure_makes_sense():
    assert 0.05 < memory.free() < 2048


def test_it_refuses_before_starting_and_says_how_much(left):
    with pytest.raises(A3DError) as caught, memory.room(6):
        pytest.fail("no debía empezar")
    assert caught.value.code == "low_memory" and "6,0 GB" in caught.value.message and "3,5" in caught.value.message
    with memory.room(0.1), memory.room(3):
        pass


def test_what_can_be_recalculated_is_dropped_first(left):
    memory.cleaners.append(lambda: left.update(gb=9.0))
    with memory.room(6):
        assert left["gb"] == 9.0


def test_two_big_ones_take_turns(left):
    order, inside = [], threading.Event()

    def first():
        with memory.room(3):
            inside.set()
            time.sleep(0.3)
            order.append("primero")

    t = threading.Thread(target=first)
    t.start()
    inside.wait(5)
    with memory.room(3):
        order.append("segundo")
    t.join()
    assert order == ["primero", "segundo"] and not memory._taken


def test_estimates_cover_what_was_measured():
    """Picos medidos en un Windows 11: el propio, 0,34 GB con 16 137 nodos; CalculiX, 0,31 con 4710 y 0,55 con 16 137."""
    assert fast.GB_PER_NODE * 16137 > 0.34
    assert solver.needs(4710) > 0.31 and 0.55 < solver.needs(16137) < 1.0
