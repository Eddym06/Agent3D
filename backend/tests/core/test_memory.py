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


# --- Lo que aprende ---


@pytest.fixture
def ledger(tmp_path, monkeypatch):
    new = memory.Ledger()
    new.open(tmp_path / "memoria.json")
    monkeypatch.setattr(memory, "ledger", new)
    return new


def test_it_measures_what_a_program_and_its_children_ask_for(rt, ledger):
    """El lanzador de Python del entorno abre otro proceso: cuenta la familia entera."""
    import sys

    def work(job):
        code, _ = job.run_process([sys.executable, "-c", "x = bytearray(400 << 20); print(len(x))"], cwd=rt.home)
        return code

    info = rt.jobs.wait(rt.jobs.start("prueba.grande", "Grande", work, size=100).id, 60)
    assert info.result == 0
    ((size, gb),) = ledger.rows["prueba.grande"]
    assert size == 100 and 0.38 < gb < 0.75
    assert ledger.guess("prueba.grande", 110) == pytest.approx(1.1 * gb)
    assert ledger.guess("prueba.grande", 800) == pytest.approx(8.8 * gb), "ocho veces mayor: se supone que crece igual"
    assert ledger.guess("otra", 100) is None


def test_a_program_left_behind_is_closed_with_its_job(rt, ledger, tmp_path):
    import sys

    mark = tmp_path / "vivo"
    child = f"import time\ntime.sleep(3)\nopen({str(mark)!r}, 'w').close()"
    code = f"import subprocess, sys\nsubprocess.Popen([sys.executable, '-c', {child!r}])"
    rt.jobs.wait(rt.jobs.start("prueba.suelto", "Suelto", lambda job: job.run_process([sys.executable, "-c", code], cwd=tmp_path)[0]).id, 60)
    time.sleep(4)
    assert sys.platform != "win32" or not mark.exists()


def test_the_second_time_it_trusts_what_it_saw(left, ledger):
    ledger.note("lam", 6.0, 0.9)
    with memory.room(6, kind="lam"):  # la primera estimación no cabía; lo medido, sí, aunque se le baja como mucho a la cuarta parte
        pass
    ledger.note("lam", 1.0, 3.9)
    with pytest.raises(A3DError) as caught, memory.room(1, kind="lam"):
        pytest.fail("ya se sabe que no cabe")
    assert caught.value.details["needs_gb"] == 4.0


def test_a_broken_or_lost_record_starts_over(tmp_path):
    file = tmp_path / "memoria.json"
    for text in ("{", "[1]", '{"a": 3}', '{"a": [["x", 1]]}', '{"a": [[1, -2], [5, 1]]}'):
        file.write_text(text, "utf-8")
        new = memory.Ledger()
        new.open(file)
        assert new.guess("nada", 5) is None
        new.note("b", 2, 1.0)
        again = memory.Ledger()
        again.open(file)
        assert again.guess("b", 2) == pytest.approx(1.1)
    file.unlink()
    new.note("b", 4, 1.0)
    assert file.exists()


def test_a_job_that_was_big_frees_what_it_can_but_never_refuses(left, ledger):
    dropped = []
    memory.cleaners.append(lambda: dropped.append(1))
    ledger.note("prueba.x", 10, 20.0)
    with memory.job_room("prueba.x", 10):
        assert dropped
    dropped.clear()
    with memory.job_room("prueba.pequeño", 10):
        assert not dropped
