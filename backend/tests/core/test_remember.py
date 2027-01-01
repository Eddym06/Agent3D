"""Lo ya calculado no se repite, pero un cambio de verdad nunca recibe lo de antes."""

from __future__ import annotations

from types import SimpleNamespace

import numpy as np
import pytest

from agent3d.core import remember
from agent3d.core.models import Pose
from agent3d.core.runtime import Runtime
from agent3d.plugins.assembly import collisions
from agent3d.plugins.fea import buckling
from agent3d.plugins.verify import walls
from tests.conftest import SAMPLE


@pytest.fixture
def made(monkeypatch):
    """Los cálculos que de verdad se hacen, por tipo."""
    done: list[str] = []
    for name in ("recall", "recall_arrays"):
        real = getattr(remember, name)

        def spy(kind, key, make, real=real):
            return real(kind, key, lambda: (done.append(kind), make())[1])

        monkeypatch.setattr(remember, name, spy)
    return done


def _ask(rt, name, **params):
    res = rt.bus.execute(name, params)
    assert res.ok, res.error
    out = rt.jobs.wait(res.job.id, 120).result if res.job else res.result
    assert out is not None
    return {k: v for k, v in out.items() if k not in ("seconds", "created")}


ALL = (("verify.run", {"include_hidden": True, "min_clearance": 0.3}), ("parts.check_collisions", {"travel": True}), ("steps.verify", {}))


def test_same_answers_cold_warm_and_without_memory(tmp_path, made):
    answers = []
    for home in ("uno", "uno", "dos"):
        rt = Runtime(tmp_path / home)
        if home == "dos":
            remember.shelf = None
        try:
            _ask(rt, "project.open", path=str(SAMPLE))
            made.clear()
            answers.append([_ask(rt, n, **p) for n, p in ALL])
            kinds = set(made)
        finally:
            rt.close()
        assert remember.shelf is None, "al cerrar no queda nada apuntando a la base cerrada"
        if len(answers) == 1:
            assert {"pareja", "huecos", "paredes", "paso"} <= kinds
        elif len(answers) == 2:
            assert not kinds, f"al abrirlo otra vez no se repite nada, y se repitió {kinds}"
    assert answers[0] == answers[1] == answers[2]


def test_only_the_pairs_of_what_moved_are_measured_again(prensa, run, made):
    _ask(prensa, "verify.run", include_hidden=True)
    doc = prensa.project.document
    near = len([k for k in made if k == "pareja"])
    made.clear()
    pid = list(doc.parts)[-1]
    with_it = [b for b in doc.parts if b != pid]
    run("parts.move", parts=[pid], translate=[0, 0, 0.01])
    again = _ask(prensa, "verify.run", include_hidden=True)
    pairs = made.count("pareja")
    assert 0 < pairs <= len(with_it) and pairs < near
    assert "paredes" not in made, "mover no cambia el grosor"
    remember_was, remember.shelf = remember.shelf, None
    try:
        assert _ask(prensa, "verify.run", include_hidden=True) == again, "lo mezclado es igual que medirlo todo"
    finally:
        remember.shelf = remember_was


def test_every_ingredient_counts(prensa, made):
    store, doc = prensa.project.geometry, prensa.project.document
    a, b = list(doc.parts)[:2]
    checker = collisions.Checker(SimpleNamespace(doc=doc, geometry=store))
    checker.pair(a, b, 0.01)
    checker.pair(a, b, 0.01)
    assert made.count("pareja") == 1
    checker.pair(a, b, 0.02)
    doc.parts[b].pose = Pose(position=[9, 9, 9], quat=doc.parts[b].pose.quat)
    checker.pair(a, b, 0.01)
    assert made.count("pareja") == 3, "otra tolerancia u otro sitio es otra cuenta"
    gid = doc.parts[a].geometry
    for limit in (1.0, 1.0, 1.5):
        walls.walls_of(store, gid, limit)
    assert made.count("paredes") == 2


def test_the_mark_sees_what_the_id_rounds():
    """Dos formas con el mismo id y una medida que difiere en la última cifra no son la misma."""
    mesh = SimpleNamespace(positions=np.zeros((3, 3), np.float32), indices=np.arange(3, dtype=np.uint32), faces=[("f", 0, 1)])

    class Meta:
        def __init__(self, area):
            self.area = area

        def model_dump_json(self, **_):
            return repr(self.area)

    class Store:
        def __init__(self, area):
            self.one = Meta(area)

        def meta(self, _):
            return self.one

        def mesh(self, _):
            return mesh

    one, two, same = Store(1.0), Store(1.0 + 1e-12), Store(1.0)
    assert remember.mark(one, "g") != remember.mark(two, "g")
    assert remember.mark(one, "g") == remember.mark(same, "g")
    before = remember.mark(one, "g")
    one.one = Meta(2.0)
    assert remember.mark(one, "g") != before, "una forma cambiada en el sitio se vuelve a mirar"


def test_numbers_come_back_exact_and_errors_are_not_kept(rt):
    hard = [0.1 + 0.2, 1e-300, -0.0, 2 / 3, float("inf")]
    assert remember.recall("x", (1,), lambda: hard) == remember.recall("x", (1,), lambda: 0) == hard
    table = {"u": np.random.default_rng(0).random((40, 3)), "n": np.arange(4, dtype=np.int32)}
    remember.recall_arrays("t", (table["u"],), lambda: table)
    back = remember.recall_arrays("t", (table["u"],), dict)
    assert all(np.array_equal(back[k], v) and back[k].dtype == v.dtype for k, v in table.items())
    other = table["u"].copy()
    other[7, 1] = np.nextafter(other[7, 1], 2)
    assert remember.recall_arrays("t", (other,), dict) == {}, "un solo número distinto en la última cifra ya es otro caso"
    with pytest.raises(ZeroDivisionError):
        remember.recall("mal", (1,), lambda: 1 / 0)
    assert remember.recall("mal", (1,), lambda: "bien") == "bien"


def test_a_change_in_the_program_forgets(rt, monkeypatch):
    assert remember.recall("x", (1,), lambda: "viejo") == "viejo"
    monkeypatch.setattr(remember, "_stamp", lambda: "otro programa")
    assert remember.recall("x", (1,), lambda: "nuevo") == "nuevo"


def test_a_broken_file_is_ignored(tmp_path):
    (tmp_path / "home" / "cache").mkdir(parents=True)
    (tmp_path / "home" / "cache" / "calculos.db").write_bytes(b"nada que ver" * 900)
    rt = Runtime(tmp_path / "home")
    try:
        assert remember.recall("x", (1,), lambda: 3) == 3
    finally:
        rt.close()


def test_a_foreign_calculix_buckles_with_one_thread(tmp_path, monkeypatch):
    """El 2.21 de Debian, con 3 hilos o más, da factores falsos y distintos cada vez."""
    asked = []
    monkeypatch.setattr(buckling.modal, "run_calculix", lambda *_, threads, **__: asked.append(threads) or (0, "", True))
    monkeypatch.setattr(buckling, "_parse_dat", lambda _: [1.0])
    monkeypatch.setattr(buckling.modal, "read_shape_blocks", lambda *_: [(1.0, np.zeros((1, 3)))])
    for end in ("dat", "frd"):
        (tmp_path / f"p.{end}").touch()
    for source in ("system", "env", "agent3d"):
        tool = buckling.tools.Tool(tmp_path / "ccx", "2.21", source)
        buckling._launch(tool, SimpleNamespace(nodes=np.zeros((1, 3))), tmp_path, None, (0, 1), "", "p")
    assert asked == [1, 1, None]
