"""GPS, Bluetooth y lector RFID en la placa emulada. Programa: `enlaces.ino` (usa TinyGPSPlus si está instalada)."""

from __future__ import annotations

import base64
import json
from pathlib import Path

import pytest

from agent3d.plugins.electronics.schema import load
from agent3d.plugins.firmware import build

HERE = Path(__file__).parent
FILES = {"main.ino": (HERE / "enlaces.ino").read_text("utf-8")}


@pytest.fixture
def board(rt, run, job, emulator):
    def _board(components, links):
        wires = {f"w{i}": {"from": a, "to": b} for i, (a, b) in enumerate(links)}
        out = run("electronics.apply", components={"uno": {"type": "arduino_uno"}, **components}, wires=wires, programs={"uno": {"files": FILES}})
        source = build.source_of(load(rt.project.document).programs["uno"])
        report = {"source": source, "ok": True, "errors": [], "warnings": [], "size": {}, "hex": base64.b64encode((HERE / "enlaces.uno.hex").read_bytes()).decode()}
        rt.project.results[build.key("uno")] = json.dumps(report).encode()
        job("electronics.start", gravity=False)

        def do(letter="", seconds=0.2):
            if letter:
                run("firmware.send", component="uno", text=letter)
            return run("electronics.read", seconds=seconds)["components"]

        def say(letter, seconds=0.5):
            before = len(do()["uno"]["serial"])
            return do(letter, seconds)["uno"]["serial"][before:].split()

        do.warnings, do.say = [w["code"] for w in out["warnings"]], say
        do.set = lambda cid, **props: run("electronics.apply", components={cid: {"props": props}})
        do()
        return do

    return _board


def test_a_real_library_reads_the_gps(board):
    links = [("uno.5V", "g.VCC"), ("uno.GND", "g.GND"), ("uno.D4", "g.TX")]
    do = board({"g": {"type": "gps_neo6m", "props": {"lat": -12.0464, "lon": -77.0428}}}, links)
    ok, lat, lon, good = do.say("g", 4.0)
    assert ok == "si" and float(lat) == pytest.approx(-12.0464, abs=1e-4) and float(lon) == pytest.approx(-77.0428, abs=1e-4) and int(good) >= 2


def test_bluetooth_goes_both_ways(board):
    links = [("uno.5V", "b.VCC"), ("uno.GND", "b.GND"), ("uno.D2", "b.TXD"), ("uno.D3", "b.RXD")]
    do = board({"b": {"type": "bluetooth_hc05"}}, links)
    do.set("b", send="adios")
    do(seconds=0.3)
    assert do.say("b") == ["adios"]
    assert do()["b"]["received"] == "hola"


def test_the_rfid_reader_finds_a_card(board):
    links = [("uno.3V3", "r.3V3"), ("uno.GND", "r.GND"), ("uno.D10", "r.SDA"), ("uno.D11", "r.MOSI"), ("uno.D12", "r.MISO"), ("uno.D13", "r.SCK")]
    do = board({"r": {"type": "rfid_rc522"}}, links)
    assert do.say("r") == ["92", "nada"]
    do.set("r", card=1, uid="04 A1 B2 C3")
    do()
    assert do.say("r") == ["92", "4A1B2C3", "8"]
