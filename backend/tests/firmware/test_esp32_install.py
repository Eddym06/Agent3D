"""El compilador de ESP32 recortado: qué se queda, que solo baje lo de un chip y que el de la persona no se toque."""

from __future__ import annotations

import io
import zipfile

import pytest

from agent3d.core.errors import A3DError
from agent3d.plugins.electronics.net import esp
from agent3d.plugins.firmware import arduino, esp32, runner, tools, trimmed

X, R = "lib/gcc/xtensa-esp-elf/14.2.0/", "riscv32-esp-elf/lib/"


@pytest.mark.parametrize("name", [
    "bin/xtensa-esp32-elf-g++.exe", "bin/xtensa-esp32s3-elf-gcc.exe", "bin/xtensa-esp-elf-gcc-ar.exe", "lib/xtensa_esp32s3.so", "libexec/gcc/xtensa-esp-elf/14.2.0/cc1plus.exe",
    "libexec/gcc/xtensa-esp-elf/14.2.0/liblto_plugin.dll", X + "esp32/no-rtti/libgcc.a", X + "esp32/crtbegin.o", X + "include/stdint.h", "xtensa-esp-elf/lib/esp32/psram/no-rtti/libstdc++.a",
    "xtensa-esp-elf/lib/nano.specs", "xtensa-esp-elf/include/c++/14.2.0/vector", R + "rv32imc_zicsr_zifencei/ilp32/no-rtti/libc.a", R + "rv32imafc_zicsr_zifencei/ilp32f/no-rtti/libc.a", "share/licenses/picolibc/COPYING.picolibc", "share/licenses/gcc/COPYING.RUNTIME"])
def test_what_compiling_needs_stays(name):
    assert esp32.keeps_gcc(name)


@pytest.mark.parametrize("name", [
    "bin/xtensa-esp32s2-elf-gcc.exe", "bin/libstdc++-6.dll", "bin/riscv32-esp-elf-lto-dump.exe", "lib/xtensa_esp8266.so", "picolibc/include/stdio.h", X + "esp32s2/no-rtti/libgcc.a",
    X + "esp32/libgcc.a", "xtensa-esp-elf/lib/esp32/psram/libstdc++.a", R + "libc.a", R + "no-rtti/libc.a", R + "rv32imac_zicsr_zifencei/ilp32/no-rtti/libc.a",
    "share/xtensa-esp-elf-ct-ng.config.bz2", "share/gcc-14.2.0/python/a.py", "libexec/gcc/xtensa-esp-elf/14.2.0/install-tools/fixinc.sh"])
def test_the_rest_goes(name):
    assert not esp32.keeps_gcc(name)


def test_the_board_support_keeps_only_our_boards():
    keep = esp32.keeps_core
    assert keep("cores/esp32/main.cpp") and keep("variants/doitESP32devkitV1/pins_arduino.h") and keep("libraries/WiFi/src/WiFi.h") and keep("tools/partitions/default.csv") and keep("boards.txt")
    assert not any(map(keep, ("variants/esp32c6/pins_arduino.h", "libraries/WiFi/examples/a/a.ino", "tools/ide-debug/svd/esp32.svd")))


@pytest.mark.parametrize(("board", "chip"), [("esp32doit-devkit-v1", "esp32"), ("esp32cam", "esp32"), ("esp32s3", "esp32s3"), ("esp32c3", "esp32c3"), ("esp32p4", "esp32p4"), ("m5stack_cores3", None)])
def test_which_chip_a_board_has(board, chip):
    assert esp32.chip_of("esp32:esp32:" + board) == chip
    assert chip is None or esp("esp32:esp32:" + board) is esp("esp32:esp32:" + chip)


@pytest.fixture
def away(monkeypatch, tmp_path):
    """Hay arduino-cli, pero sin soporte de ESP32 y sin red."""
    asked: list[str] = []

    def fetch(self, name, url, *_, **__):
        self.count(name, 0)
        asked.append(url)
        raise A3DError("download_failed", "Sin red.")

    monkeypatch.setattr(arduino, "candidates", lambda home: [arduino.Toolchain(tmp_path / "arduino-cli.exe", "path")])
    monkeypatch.setattr(arduino.Toolchain, "cores", lambda self, need=arduino.AVR: {})
    monkeypatch.setattr(tools, "base", lambda: tmp_path)
    monkeypatch.setattr(trimmed, "supported", lambda: True)
    monkeypatch.setattr(arduino.Downloads, "fetch", fetch)
    return asked


def have(*parts):
    for part in parts:
        (esp32.root() / esp32.PACKAGES / part["to"] / part.get("needs", "")).mkdir(parents=True)


def install(rt, **params):
    return rt.jobs.wait(rt.bus.execute("firmware.install_tools", {"esp32": True, **params}).job.id, 30)


@pytest.mark.parametrize(("chip", "family"), [("esp32", "xtensa"), ("esp32s3", "xtensa"), ("esp32c3", "riscv"), ("esp32p4", "riscv")])
def test_without_the_trimmed_one_it_offers_the_official(away, rt, chip, family):
    done = install(rt, chip=chip)
    d, lock = done.error["details"], esp32.LOCK["compilers"][family]
    assert done.error["code"] == "trimmed_unavailable" and "permiso" in done.error["hint"]
    assert d["retry_with"] == {"esp32": True, "chip": chip, "official": True} and d["mb"] > 5 * d["usual_mb"]
    assert away == [lock["trimmed"]["url"]] and [i.state for i in done.download.items] == ["failed", "waiting", "waiting", "waiting"]
    assert install(rt, **{k: v for k, v in d["retry_with"].items() if k != "esp32"}).error["code"] == "download_failed" and away[-1] == lock["official"]["url"]


def test_a_second_chip_only_brings_what_it_lacks(away, rt):
    have(esp32.LOCK["compilers"]["xtensa"], esp32.LOCK["esptool"], esp32.LOCK["core"], esp32.CHIPS["esp32"]["libs"])
    assert esp32.ready("esp32") and not esp32.ready("esp32s3") and not esp32.ready(None)
    assert [n for n, _ in esp32.items("esp32s3")] == ["Bibliotecas de ESP32-S3"]
    assert [n for n, _ in esp32.items("esp32c3")] == [esp32.COMPILER, "Bibliotecas de ESP32-C3"]


def test_ours_counts_only_for_the_chips_it_has(away, rt, monkeypatch):
    have(esp32.LOCK["compilers"]["xtensa"], esp32.LOCK["esptool"], esp32.LOCK["core"], esp32.CHIPS["esp32"]["libs"])
    monkeypatch.setattr(arduino.Toolchain, "cores", lambda self, need=arduino.AVR: {arduino.ESPRESSIF: "3.3.11"} if self.origin == "esp32" else {})
    assert arduino.find(rt.home, arduino.ESPRESSIF, "esp32:esp32:esp32cam").origin == "esp32"
    assert arduino.find(rt.home, arduino.ESPRESSIF, "esp32:esp32:esp32s3") is None and arduino.find(rt.home, arduino.ESPRESSIF, "esp32:esp32:esp32p4") is None
    assert set(rt.bus.execute("firmware.tools", {}).result["esp32_downloads"]) == {"esp32s3", "esp32c3", "esp32p4"}


def test_whoever_has_the_compiler_keeps_using_it(away, rt, monkeypatch):
    monkeypatch.setattr(arduino.Toolchain, "cores", lambda self, need=arduino.AVR: {arduino.ESPRESSIF: "3.2.0"})
    monkeypatch.setattr(tools, "installed", lambda dest=None: True)
    done = install(rt, chip="esp32c3")
    assert done.status == "done" and away == [] and [i.name for i in done.download.items] == [tools.ESP] and not esp32.root().exists()


def test_the_error_says_what_to_download(away, rt):
    err = arduino.missing(arduino.ESPRESSIF, "esp32:esp32:esp32s3", rt.home)
    assert err.code == "esp32_missing" and "chip=esp32s3" in err.hint and err.details["download"]["params"] == {"esp32": True, "chip": "esp32s3"}
    assert [p["name"] for p in err.details["download"]["packages"]] == [esp32.COMPILER, "Bibliotecas de ESP32-S3", esp32.SUPPORT, tools.ESP]
    assert arduino.missing(arduino.ESPRESSIF, "esp32:esp32:esp32c6", rt.home).code == "esp32_compiler_missing"  # Ese no lo ejecutamos: el de Arduino IDE
    with pytest.raises(A3DError) as only:
        runner.espressif(["esp32:esp32:esp32c3"])
    assert only.value.details["download"]["params"]["chip"] == "esp32c3"


def test_the_beginning_of_a_zip_is_enough(tmp_path):
    raw = io.BytesIO()
    with zipfile.ZipFile(raw, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("esptool/esptool.exe", b"MZ" * 900)
        z.writestr("esptool/LICENSE", "GPL")
        z.writestr("esptool/otro.exe", b"x" * 900)
    cut = zipfile.ZipFile(raw).getinfo("esptool/otro.exe").header_offset
    part = tmp_path / "a.zip"
    part.write_bytes(raw.getvalue()[:cut])
    esp32._unzip_head(part, tmp_path / "out", ["esptool.exe", "LICENSE"])
    assert (tmp_path / "out/esptool.exe").read_bytes() == b"MZ" * 900 and sorted(p.name for p in (tmp_path / "out").iterdir()) == ["LICENSE", "esptool.exe"] and not part.exists()
    part.write_bytes(raw.getvalue()[:40])
    with pytest.raises(A3DError):
        esp32._unzip_head(part, tmp_path / "otro", ["esptool.exe", "LICENSE"])


def test_the_lock_is_complete():
    lock = esp32.LOCK
    for p in [p for c in lock["compilers"].values() for p in (c["trimmed"], c["official"])] + [c["libs"] for c in lock["chips"].values()] + [lock["esptool"], lock["core"]]:
        assert p["url"].startswith("https://github.com/") and p["size"] > 0 and len(p["sha256"]) == 64
    assert all(c["disk_mb"] > 0 for c in lock["chips"].values()) and esp32._parts("esp32")[-1][1] is lock["core"], "el soporte va el último"
