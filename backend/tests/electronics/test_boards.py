"""Qué placas ejecutan programa, y qué se dice de las que todavía no."""

from __future__ import annotations

import pytest

from agent3d.plugins.electronics.net import RUNS
from agent3d.plugins.electronics.schema import catalog, load

BLINK = {"files": {"main.ino": "void setup() {}\nvoid loop() {}\n"}}
BOARDS = [k for k, v in catalog().items() if v["kind"] == "board"]


@pytest.mark.parametrize("kind", BOARDS)
def test_each_board_compiles_for_itself_and_says_if_it_cannot_run(run, fail, rt, kind):
    out = run("electronics.apply", components={"b": {"type": kind}}, programs={"b": BLINK})
    board = load(rt.project.document).programs["b"].board
    assert board == catalog()[kind]["board"]
    can = board in RUNS
    assert ("cannot_run" in [w["code"] for w in out["warnings"]]) is not can
    if not can:
        assert fail("electronics.start")["code"] == "cannot_run"


def test_real_order_of_the_pins():
    """Contra las tablas de los fabricantes: los pines, desde el extremo del USB (o de la tarjeta, en la CAM)."""
    def row(kind, side):
        pins = [(p["at"][0], k) for k, p in catalog()[kind]["pins"].items() if p["at"][1] * side > 0]
        return [k.removeprefix("GPIO").rstrip("0123456789") or k.removeprefix("GPIO") for _, k in sorted(pins)]

    assert row("arduino_nano", 1)[-1] == "D" and catalog()["arduino_nano"]["pins"]["D13"]["at"][0] < 0 < catalog()["arduino_nano"]["pins"]["VIN"]["at"][0]
    assert row("esp32_c3_supermini", 1)[3:] == ["4", "3", "2", "1", "0"]
    assert row("esp32_p4_wifi6", -1) == "52 51 GND 31 30 29 28 GND 50 49 5 4 GND 3 2 8 7 GND 24 25".split()
    assert row("esp32_s3_devkitc", 1)[2:19] == "14 13 12 11 10 9 46 3 8 18 17 16 15 7 6 5 4".split()
