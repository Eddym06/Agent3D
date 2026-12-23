"""El ejemplo de la barrera: abre sin arrancar nada, está al día y hace lo que dice su pantalla."""

from __future__ import annotations

import time

import pytest

from agent3d.core.runtime import REPO
from agent3d.plugins.electronics.schema import load
from agent3d.plugins.motion.live import _open

FOLDER = REPO / "examples" / "electronica-servo"


@pytest.fixture
def example(rt, run):
    run("project.open", path=str(FOLDER / "electronica-servo.a3d"))
    return rt


def test_opens_quietly_and_is_current(example, run):
    """Si cambian main.ino o pantalla.h hay que volver a ejecutar build.py."""
    assert example not in _open and not example.jobs.list()
    out = run("electronics.get")
    assert out["builds"]["uno"]["ok"] and not out["warnings"] and not out["running"]
    for name, text in load(example.project.document).programs["uno"].files.items():
        assert text == (FOLDER / name).read_text("utf-8")


def test_barrier_opens_and_a_hand_can_stop_it(emulator, example, run, job):
    job("electronics.start")
    began = time.perf_counter()
    out = run("electronics.read", seconds=5)
    print(f"\nPlaca y física juntas: {5 / (time.perf_counter() - began):.2f} veces el tiempo real")
    assert out["during"]["servo"]["angle_max"] == pytest.approx(90, abs=1) and "Barrera abierta" in out["components"]["uno"]["serial"]
    assert any(s.startswith("Barrera abierta") for s in out["during"]["lcd"]["screens"])
    run("firmware.send", component="uno", text="cerrar")
    out = run("electronics.read", seconds=2)
    assert out["components"]["lcd"]["lines"] == ["Barrera cerrada", "Angulo:   0°"]
    assert next(j for j in out["joints"] if j["id"] == "j_arm")["value"] == pytest.approx(0, abs=1)
    # Una mano sujeta el brazo por la punta mientras el servo intenta subirlo.
    run("motion.live_pull", part="p_arm", point=[70, 30, 62], by=[0, 0, 0], strength=30, seconds=0, hold=True)
    run("firmware.send", component="uno", text="abrir")
    servo = run("electronics.read", seconds=2.5)["components"]["servo"]
    print("\nSujeto con la mano:", servo)
    assert servo["stalled"] and servo["angle_deg"] < 20 and servo["current_mA"] > 600
    run("motion.live_release")
    assert run("electronics.read", seconds=1)["components"]["servo"]["angle_deg"] == pytest.approx(90, abs=1)
