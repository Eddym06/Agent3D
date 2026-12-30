"""Lo básico: una sola descarga con los emuladores y los programas de resistencia que falten."""

from __future__ import annotations

import threading
import time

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


# --- Por adelantado ---------------------------------------------------------------------------


@pytest.fixture
def ahead(rt, monkeypatch):
    """`agent3d serve` en marcha, sin red. Devuelve lo que se manda bajar."""
    asked: list[tuple[str, dict]] = []
    real = rt.bus.execute

    def execute(name, raw=None, **how):
        if name in ("basics.install", "firmware.install_tools"):
            assert how == {"actor": "system", "confirmed": True}
            asked.append((name, raw))
        return real(name, raw, **how)

    monkeypatch.setattr(rt.bus, "execute", execute)
    return asked


def until(what, seconds=10.0):
    end = time.monotonic() + seconds
    while not what() and time.monotonic() < end:
        time.sleep(0.02)
    assert what()


def test_the_basics_come_alone_unless_the_person_said_no(bare, rt, ahead):
    basics.start(rt)
    until(lambda: any(j.finished for j in rt.jobs.list()))
    assert ahead == [("basics.install", {"auto": True})] and not (rt.home / basics.DECLINED).exists()  # Sin red no es un no
    (rt.home / "herramientas").mkdir(exist_ok=True)
    (rt.home / basics.DECLINED).write_text("no")
    basics.start(rt)
    time.sleep(0.3)
    assert len(ahead) == 1


def test_cancelling_the_basics_is_remembered(bare, rt, ahead, monkeypatch):
    def slow(self, name, *_, **__):
        self.count(name, 0)
        while True:
            self.job.check()
            time.sleep(0.02)

    monkeypatch.setattr(basics.Downloads, "fetch", slow)
    basics.start(rt)
    until(lambda: any(j.status == "running" for j in rt.jobs.list()))
    rt.jobs.cancel(rt.jobs.list()[0].id)
    until((rt.home / basics.DECLINED).exists)


def test_the_compiler_comes_when_the_board_is_placed(bare, rt, ahead, monkeypatch):
    monkeypatch.setattr(basics, "missing", lambda home: [])
    monkeypatch.setattr(basics.arduino, "find", lambda *_: None)
    basics.start(rt)
    kit = {"uno": {"type": "arduino_uno"}, "esp": {"type": "esp32_c3_supermini"}, "cam": {"type": "esp32_cam"}, "stm": {"type": "stm32_bluepill"}, "pi": {"type": "chip_rp2040"}, "r4": {"type": "arduino_uno_r4_wifi"}}
    assert rt.bus.execute("electronics.apply", {"components": kit}).ok
    until(lambda: len(ahead) == 5)
    want = [{}, {"esp32": True, "chip": "esp32c3"}, {"esp32": True, "chip": "esp32"}, {"stm32": True}, {"pico": True}]
    assert sorted(map(str, (p for _, p in ahead))) == sorted(map(str, want))  # La R4 no la ejecutamos: no se baja nada
    assert rt.bus.execute("electronics.apply", {"components": {"uno2": {"type": "arduino_uno"}}}).ok
    time.sleep(0.3)
    assert len(ahead) == 5


def test_compiling_waits_for_what_is_coming(rt, monkeypatch):
    chain = object()
    here = {"compiler": None}
    jobs = iter([{"j1"}, {"j1"}, {"j1", "j2"}, {"j2"}])
    monkeypatch.setattr(basics.arduino, "find", lambda *_: here["compiler"])

    def coming(_):
        now = next(jobs, set())
        if "j1" not in now:
            here["compiler"] = chain
        return now

    monkeypatch.setattr(basics.arduino, "coming", coming)
    monkeypatch.setattr("agent3d.plugins.firmware.build.compile_", lambda got, code, job: {"ok": got is chain, "errors": [], "hex": None})
    rt.bus.execute("electronics.apply", {"components": {"uno": {"type": "arduino_uno"}}, "programs": {"uno": {"files": {"main.ino": "void setup() {}\nvoid loop() {}\n"}}}})
    done = rt.jobs.wait(rt.bus.execute("firmware.compile", {}).job.id, 20)
    assert done.status == "done" and done.result["ok"], done.error


def test_downloads_go_one_at_a_time_and_leave_room_for_the_rest(bare, rt, monkeypatch):
    """Dos placas nuevas a la vez necesitan el mismo arduino-cli: bajarlo dos veces sobre el mismo archivo fallaba."""
    inside, most, go = [0], [0], threading.Event()

    def slow(home, job, *_):
        inside[0] += 1
        most[0] = max(most[0], inside[0])
        go.wait(10)
        inside[0] -= 1

    monkeypatch.setattr(basics.arduino, "install_pico", slow)
    monkeypatch.setattr(basics.arduino, "install_esp", slow)
    asked = [rt.bus.execute("firmware.install_tools", p).job.id for p in ({"pico": True}, {"esp32": True}, {"pico": True}, {"esp32": True})]
    assert rt.jobs.wait(rt.jobs.start("prueba", "Un cálculo", lambda job: 7).id, 5).result == 7  # Con cuatro descargas pedidas
    go.set()
    assert [rt.jobs.wait(j, 10).status for j in asked] == ["done"] * 4 and most == [1]


def test_changing_project_stops_the_calculations_but_not_the_downloads(rt):
    """Abrir un proyecto en el primer arranque cancelaba la descarga, y Agent3D anotaba que lo había hecho la persona."""
    go = threading.Event()

    def work(job):
        while not go.wait(0.01):
            job.check()

    kept, dropped = rt.jobs.start("basics.install", "Bajar", work, download=True), rt.jobs.start("motion.simulate", "Física", work)
    assert rt.bus.execute("project.new", {"name": "Otro", "discard": True}).ok
    assert rt.jobs.wait(dropped.id, 10).status == "cancelled"
    go.set()
    assert rt.jobs.wait(kept.id, 10).status == "done"
