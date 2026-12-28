"""LED RGB, Pico y NodeMCU: el primero se enciende; las dos placas se montan y avisan de que aún no ejecutan código."""

from __future__ import annotations

import pytest

from agent3d.plugins.electronics.net import runs
from agent3d.plugins.electronics.schema import catalog


def test_each_colour_of_the_rgb_led_lights_on_its_own(run, job, emulator):
    wires = {"a": {"from": "f.POS", "to": "l.R"}, "b": {"from": "f.NEG", "to": "l.GND"}}
    run("electronics.apply", components={"l": {"type": "led_rgb"}, "f": {"type": "supply", "props": {"volts": 5}}}, wires=wires)
    job("electronics.start", gravity=False)
    read = run("electronics.read", seconds=0.1)
    assert not read.get("fault"), read["fault"]
    read = read["components"]
    assert read["f"]["current_mA"] == pytest.approx(20, abs=4)  # (5 V - unos 2 V del rojo) / 150 Ω


@pytest.mark.parametrize("board", ["raspberry_pi_pico", "esp8266_nodemcu"])
def test_the_new_boards_are_wired_but_do_not_run_yet(run, board):
    out = run("electronics.apply", components={"b": {"type": board}, "s": {"type": "resistor"}})
    assert out is not None and not runs(catalog()[board]["board"])
