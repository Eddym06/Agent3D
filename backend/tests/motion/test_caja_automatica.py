"""El ejemplo de la caja automática sigue siendo lo que dice: sus medidas, sus pares y las simulaciones que guarda."""

from __future__ import annotations

import importlib.util
import math
import sys

import pytest

from agent3d.core.runtime import REPO

HOME = REPO / "examples" / "caja-automatica"


@pytest.fixture
def sizes(monkeypatch):
    monkeypatch.syspath_prepend(str(HOME))
    spec = importlib.util.spec_from_file_location("medidas", HOME / "medidas.py")
    module = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, "medidas", module)
    spec.loader.exec_module(module)
    return module


def test_the_torque_of_a_clutch_is_the_textbook_one(sizes):
    """Una cara muy estrecha de 50 mm de radio con 100 N y 0,1 de roce da 0,5 N·m; y a cada embrague le sobra."""
    assert sizes.disc_torque(1, 49.99, 50.01, 100, 0.1) == pytest.approx(0.5, rel=1e-4)
    for name, need in sizes.NEED.items():
        assert sizes.clutch(name)["par_Nm"] > 1.9 * need * sizes.TIN


def test_the_saved_gearbox_keeps_its_ratios(run, sizes):
    run("project.open", path=str(HOME / "caja-automatica.a3d"), discard=True)
    assert {c["name"]: c["torque"] for c in run("joints.list")["clutches"]} == {
        "Embrague de avance": pytest.approx(sizes.clutch("avance")["par_Nm"], abs=0.01), "Embrague directo y de atrás": pytest.approx(sizes.clutch("directo")["par_Nm"], abs=0.01),
        "Freno intermedio": pytest.approx(sizes.clutch("intermedio")["par_Nm"], abs=0.01), "Freno bajo y de atrás": pytest.approx(sizes.clutch("bajo")["par_Nm"], abs=0.01)}
    saved = {r["title"]: run("motion.get_result", run=r["run"]) for r in run("motion.list_runs")}
    for gear, ratio in sizes.RATIO.items():
        got = saved[f"Marcha {gear}"]
        assert got["stable"] and not got["contacts"] and not got["passed_through"]
        assert got["gears"][0]["ratio"] == pytest.approx(ratio, rel=1e-3)
    auto = saved["Cambio automático N-1-2-3"]
    assert [g["gear"] for g in auto["gears"]] == ["N", "1", "2", "3"] and not auto.get("hunting")
    assert all(math.isclose(g["ratio"], sizes.RATIO[g["gear"]], rel_tol=1e-3) for g in auto["gears"][1:])


def test_the_written_forge_is_the_one_of_the_generator(sizes, monkeypatch):
    before = (HOME / "caja.forge").read_text("utf-8")
    written = {}
    monkeypatch.setattr("pathlib.Path.write_text", lambda self, text, *a, **k: written.setdefault(self.name, text))
    spec = importlib.util.spec_from_file_location("generar", HOME / "generar.py")
    spec.loader.exec_module(importlib.util.module_from_spec(spec))
    assert written["caja.forge"] == before
