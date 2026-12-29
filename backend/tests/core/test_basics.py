"""Lo básico: una sola descarga con los emuladores y los programas de resistencia que falten."""

from __future__ import annotations

import pytest

from agent3d.core.errors import A3DError
from agent3d.plugins import basics
from agent3d.plugins.fea import tools as fea
from agent3d.plugins.firmware import pico, stm32, tools

ALL = [tools.ESP, stm32.EMULATOR, pico.EMULATOR, fea.TITLE]


@pytest.fixture
def bare(monkeypatch, tmp_path):
    """Un equipo sin nada y sin red. Devuelve lo que se pide."""
    asked: list[str] = []

    def fetch(self, name, *_, **__):
        self.count(name, 0)
        asked.append(name)
        raise A3DError("download_failed", "Sin red.")

    monkeypatch.setattr(tools, "base", lambda: tmp_path)
    monkeypatch.setattr(fea, "find", lambda home, name: None)
    monkeypatch.setattr(basics.Downloads, "fetch", fetch)
    return asked


def install(rt):
    return rt.jobs.wait(rt.bus.execute("basics.install", {}).job.id, 30)


def test_says_what_is_missing_and_asks_first(bare, rt):
    said = rt.bus.execute("basics.status", {}).result["missing"]
    assert [x["name"] for x in said] == ALL and 60 < sum(x["mb"] for x in said) <= basics.MB
    res = rt.bus.execute("basics.install", {}, actor="agent")
    assert res.error["code"] == "confirmation_required" and "MB" in res.error["message"] and bare == []


def test_a_failure_is_told_and_nothing_is_marked_as_ready(bare, rt):
    done = install(rt)
    assert done.status == "failed" and done.error["code"] == "download_failed" and bare == [tools.ESP]
    assert [i.name for i in done.download.items] == ALL and not tools.installed()


def test_only_the_missing_ones(bare, rt, monkeypatch):
    for module, ready in ((tools, "installed"), (tools, "stm_installed"), (pico, "emulator_ready")):
        monkeypatch.setattr(module, ready, lambda *_: True)
    done = install(rt)
    assert [i.name for i in done.download.items] == [fea.TITLE] and bare == [fea.TITLE]
    monkeypatch.setattr(fea, "find", lambda home, name: True)
    assert rt.bus.execute("basics.status", {}).result == {"missing": []} and install(rt).result == {"installed": []}
