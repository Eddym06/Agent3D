"""El compilador recortado: qué se queda, qué se dice cuando no se puede bajar y que el de la persona no se toca."""

from __future__ import annotations

import pytest

from agent3d.core.errors import A3DError
from agent3d.plugins.firmware import arduino, stm32, tools, trimmed

GCC = "lib/gcc/arm-none-eabi/14.2.1/"


@pytest.mark.parametrize("name", [
    "bin/arm-none-eabi-g++.exe", "bin/libgmp-10.dll", "libexec/gcc/arm-none-eabi/14.2.1/cc1plus.exe", GCC + "thumb/v7-m/nofp/libgcc.a", "arm-none-eabi/lib/thumb/v7e-m+fp/hard/libc.a", GCC + "include/stdint.h",
    "arm-none-eabi/lib/thumb/v7-m/nofp/libstdc++_nano.a", "arm-none-eabi/lib/nano.specs", "arm-none-eabi/include/c++/14.2.1/vector",
    "arm-none-eabi/include/c++/14.2.1/arm-none-eabi/thumb/v7-m/nofp/bits/c++config.h", "distro-info/licenses/gdb-15.2/COPYING", "README.md"])
def test_what_compiling_needs_stays(name):
    assert stm32.keeps_gcc(name)


@pytest.mark.parametrize("name", [
    "arm-none-eabi/lib/thumb/v7e-m+fp/softfp/libc.a", "arm-none-eabi/lib/thumb/v7e-m/nofp/libc.a", "arm-none-eabi/lib/arm/v5te/hard/libc.a", GCC + "thumb/v7/nofp/libgcc.a", "bin/arm-none-eabi-gdb.exe", "bin/python312.dll",
    "libexec/gcc/arm-none-eabi/14.2.1/f951.exe", "share/man/man1/gcc.1", "lib/libisl.a", "include/gmp.h"])
def test_the_rest_goes(name):
    assert not stm32.keeps_gcc(name)


def test_only_the_two_families_of_the_pills():
    keep = stm32.keeps_core
    assert keep("system/Drivers/STM32F1xx_HAL_Driver/Src/a.c") and keep("system/Drivers/CMSIS/Device/ST/STM32F1xx/Include/a.h") and keep("variants/STM32F1xx/a.h")
    assert keep("system/Drivers/STM32F4xx_HAL_Driver/Src/a.c") and keep("variants/STM32F4xx/a.h")
    assert keep("cores/arduino/main.cpp") and keep("License.md") and keep("libraries/SrcWrapper/src/stm32/analog.cpp")
    assert not any(map(keep, ("system/Drivers/STM32F3xx_HAL_Driver/Src/a.c", "variants/STM32WB0x/a.h", "system/Drivers/CMSIS/Device/ST/STM32H7xx/a.h", "variants/STM32L0xx/a.h", "system/STM32F0xx/a.h", "docs/a.png")))


@pytest.fixture
def away(monkeypatch, tmp_path):
    """Hay arduino-cli, pero sin soporte de STM32 y sin red."""
    chain = arduino.Toolchain(tmp_path / "arduino-cli.exe", "path")
    asked: list[str] = []

    def fetch(self, name, url, *_):
        self.count(name, 0)
        asked.append(url)
        raise A3DError("download_failed", "Sin red.")

    monkeypatch.setattr(arduino, "candidates", lambda home: [chain])
    monkeypatch.setattr(arduino.Toolchain, "cores", lambda self, need=arduino.AVR: {})
    monkeypatch.setattr(tools, "base", lambda: tmp_path)
    monkeypatch.setattr(trimmed, "supported", lambda: True)
    monkeypatch.setattr(arduino.Downloads, "fetch", fetch)
    return asked


def test_without_the_trimmed_one_it_offers_the_official(away, rt):
    info = rt.jobs.wait(rt.bus.execute("firmware.install_tools", {"stm32": True}).job.id, 30)
    d = info.error["details"]
    assert info.error["code"] == "trimmed_unavailable" and "official=true" in info.error["hint"] and "permiso" in info.error["hint"]
    assert d["retry_with"] == {"stm32": True, "official": True} and d["mb"] > 5 * d["usual_mb"] and d["disk_mb"] == stm32.LOCK["disk_mb"]
    assert away == [stm32.LOCK["trimmed"]["url"]] and [i.state for i in info.download.items] == ["failed", "waiting", "waiting"]
    info = rt.jobs.wait(rt.bus.execute("firmware.install_tools", d["retry_with"]).job.id, 30)
    assert info.error["code"] == "download_failed" and away[-1] == stm32.LOCK["official"]["url"]


def test_whoever_has_the_compiler_keeps_using_it(away, rt, monkeypatch):
    monkeypatch.setattr(arduino.Toolchain, "cores", lambda self, need=arduino.AVR: {arduino.STM: "2.9.0"} if self.origin == "path" else {})
    monkeypatch.setattr(tools, "stm_installed", lambda: True)
    info = rt.jobs.wait(rt.bus.execute("firmware.install_tools", {"stm32": True}).job.id, 30)
    assert info.status == "done" and away == [] and [i.name for i in info.download.items] == [stm32.EMULATOR]


def test_what_came_before_the_black_pill_is_not_enough_for_it(tmp_path):
    """Quien ya tenía lo de la Blue Pill la sigue compilando; al poner una Black Pill, se baja lo que falta."""
    black = f"{stm32.F4}:pnum=BLACKPILL_F411CE"
    (tmp_path / stm32.PACKAGES / "hardware/stm32" / stm32.LOCK["core"] / "variants/STM32F1xx").mkdir(parents=True)
    assert stm32.ready(tmp_path) and not stm32.ready(tmp_path, black)
    (tmp_path / stm32.PACKAGES / "hardware/stm32" / stm32.LOCK["core"] / "variants/STM32F4xx").mkdir()
    (tmp_path / stm32.PACKAGES / "tools/xpack-arm-none-eabi-gcc" / stm32.LOCK["gcc"] / "arm-none-eabi/lib/thumb/v7e-m+fp/hard").mkdir(parents=True)
    assert stm32.ready(tmp_path, black)


def test_the_lock_is_complete():
    lock = stm32.LOCK
    for p in (lock["trimmed"], lock["official"], *lock["parts"]):
        assert p["url"].startswith("https://github.com/") and p["size"] > 0 and len(p["sha256"]) == 64
    assert lock["parts"][-1]["to"].startswith("hardware/"), "el soporte va el último: mientras falte, no se da por instalado"
