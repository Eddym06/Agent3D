"""Un poste con un brazo de 0,1 kg en una junta, un Uno, un servo y una pantalla. El programa ya va compilado en `banco.uno.hex`."""

from __future__ import annotations

import base64
import copy
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
from build123d import Box, Pos

from agent3d.core.errors import A3DError
from agent3d.core.models import Joint, Limits, Part, Pose
from agent3d.core.runtime import REPO
from agent3d.plugins.electronics import spice
from agent3d.plugins.electronics.schema import load
from agent3d.plugins.firmware import build, runner
from agent3d.plugins.motion.live import _open

HERE = Path(__file__).parent
FILES = {"main.ino": (HERE / "banco.ino").read_text("utf-8"), "pantalla.h": (REPO / "examples/electronica-servo/pantalla.h").read_text("utf-8")}
CIRCUIT = {
    "components": {"uno": {"type": "arduino_uno"}, "servo": {"type": "servo_sg90", "drives": {"joint": "j_arm", "offset": -90}},
                   "lcd": {"type": "lcd1602_i2c"}},
    "wires": {"v1": {"from": "uno.5V", "to": "servo.VCC"}, "g1": {"from": "uno.GND", "to": "servo.GND"}, "s1": {"from": "uno.D9", "to": "servo.SIG"},
              "v2": {"from": "uno.5V", "to": "lcd.VCC"}, "g2": {"from": "uno.GND.2", "to": "lcd.GND"},
              "sda": {"from": "uno.A4", "to": "lcd.SDA"}, "scl": {"from": "uno.A5", "to": "lcd.SCL"}},
}


@pytest.fixture
def circuit():
    return copy.deepcopy(CIRCUIT)


@pytest.fixture
def files():
    return dict(FILES)


def pytest_collection_modifyitems(items):
    """El guardián de algunos entornos no deja lanzar scripts/componente.py; esa prueba se salta y se dice."""
    try:
        subprocess.run([sys.executable, "-c", "pass"], check=False, timeout=10, capture_output=True)
    except (PermissionError, OSError):
        for item in items:
            if "test_model_sheet_and_mounting_agree" in item.nodeid:
                item.add_marker(pytest.mark.skip(reason="este entorno no deja lanzar scripts/componente.py para comprobar el modelo"))


@pytest.fixture(scope="session")
def _shapes(tmp_path_factory):
    return tmp_path_factory.mktemp("formas")


@pytest.fixture(autouse=True)
def _tidy(rt, _shapes):
    rt.jobs.cache_dir = _shapes
    yield
    if rt in _open:
        _open[rt].end("prueba")


@pytest.fixture
def emulator():
    try:
        runner.node()
    except Exception as exc:
        if os.environ.get("AGENT3D_NEED_EMULATORS"):
            raise
        pytest.skip(str(exc))


@pytest.fixture
def ngspice():
    try:
        return spice.find()
    except A3DError as exc:
        pytest.skip(exc.message)


@pytest.fixture
def add(rt):
    def _add(pid, shape, pos=(0, 0, 0), density=1000.0):
        g = rt.project.geometry.add(shape, pid)

        def edit(doc):
            doc.geometries[g.id] = g
            pose = Pose(position=pos)
            doc.parts[pid] = Part(id=pid, name=pid, geometry=g.id, pose=pose, home=pose.model_copy(), density=density)

        rt.edit("prueba", edit)
        return pid

    return _add


@pytest.fixture
def job(rt, run):
    def _job(name, **params):
        info = rt.jobs.wait(run(name, **params).id, 200)
        assert info.status == "done", info.error
        return info.result

    return _job


@pytest.fixture
def fail(rt):
    def _fail(name, **params):
        res = rt.bus.execute(name, params)
        if res.job:
            info = rt.jobs.wait(res.job.id, 200)
            assert info.status == "failed", info
            return info.error
        assert not res.ok, res.result
        return res.error

    return _fail


@pytest.fixture
def arm(rt, add):
    """Brazo de 100 mm que gira en horizontal: el servo a 90° lo deja en 0°."""
    add("p_post", Box(20, 20, 60), pos=(0, 0, 30))
    add("p_arm", Pos(45, 0, 0) * Box(100, 10, 5), pos=(0, 0, 65))

    def edit(doc):
        doc.joints["j_arm"] = Joint(id="j_arm", name="Brazo", type="revolute", parent="p_post", child="p_arm", origin=(0, 0, 62.5), axis=(0, 0, 1),
                                    limits=Limits(lower=-90, upper=90))

    rt.edit("junta", edit)


@pytest.fixture
def grabar(rt):
    """Da por compilado el programa del proyecto con el binario de las pruebas."""

    def _burn(cid="uno"):
        p = load(rt.project.document).programs[cid]
        assert p.files == FILES
        report = {"source": build.source_of(p), "ok": True, "errors": [], "warnings": [], "size": {},
                  "hex": base64.b64encode((HERE / "banco.uno.hex").read_bytes()).decode()}
        rt.project.results[build.key(cid)] = json.dumps(report).encode()

    return _burn


@pytest.fixture
def bench(emulator, arm, run, job, grabar):
    """El montaje completo, encendido y con el programa ya en marcha."""
    out = run("electronics.apply", **CIRCUIT, programs={"uno": {"files": FILES}})
    assert out["warnings"] == [], out["warnings"]
    grabar()
    job("electronics.start", anchors=["p_post"])
    return run("electronics.read", seconds=0.6)
