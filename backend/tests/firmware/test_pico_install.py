"""El compilador de la Pico: qué se dice que falta, que se pide lo justo y que el de la persona no se toca."""

from __future__ import annotations

import pytest
from test_esp32_install import away  # noqa: F401

from agent3d.core.errors import A3DError
from agent3d.plugins.firmware import arduino, pico, runner


def install(rt, **params):
    return rt.jobs.wait(rt.bus.execute("firmware.install_tools", {"pico": True, **params}).job.id, 30)


def test_the_error_says_what_to_download(away, rt):  # noqa: F811
    err = arduino.missing(arduino.PICO, "rp2040:rp2040:rpipico", rt.home)
    assert err.code == "pico_missing" and "pico=true" in err.hint and err.details["download"]["params"] == {"pico": True}
    assert [p["name"] for p in err.details["download"]["packages"]] == [pico.COMPILER, pico.SUPPORT, pico.EMULATOR]
    with pytest.raises(A3DError) as only:
        runner.raspberry(["rp2040:rp2040:rpipico"])
    assert only.value.code == "pico_missing"


def test_a_failed_download_leaves_nothing_installed(away, rt):  # noqa: F811
    done = install(rt)
    assert done.status == "failed" and done.error["code"] == "download_failed" and away == [pico.LOCK["parts"][0]["url"]]
    assert not pico.ready() and arduino.find(rt.home, arduino.PICO) is None


def test_whoever_has_the_support_keeps_using_it(away, rt, monkeypatch):  # noqa: F811
    monkeypatch.setattr(arduino.Toolchain, "cores", lambda self, need=arduino.AVR: {arduino.PICO: "5.0.0"})
    monkeypatch.setattr(pico, "emulator_ready", lambda: True)
    done = install(rt)
    assert done.status == "done" and away == [] and not pico.root().exists() and arduino.find(rt.home, arduino.PICO).origin == "path"
