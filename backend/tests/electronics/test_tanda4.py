"""PCA9685, PN532, nRF24L01 y receptor infrarrojo, cada uno con su librería de verdad. Programas: `nfc_servos.ino` y `radio_mando.ino`."""

from __future__ import annotations

import base64
import json
from pathlib import Path

import pytest

from agent3d.plugins.electronics.schema import load
from agent3d.plugins.firmware import build

HERE = Path(__file__).parent


@pytest.fixture
def board(rt, run, job, emulator):
    def _board(sketch, components, links):
        wires = {f"w{i}": {"from": a, "to": b} for i, (a, b) in enumerate(links)}
        run("electronics.apply", components={"uno": {"type": "arduino_uno"}, **components}, wires=wires,
            programs={"uno": {"files": {"main.ino": (HERE / f"{sketch}.ino").read_text("utf-8")}}})
        source = build.source_of(load(rt.project.document).programs["uno"])
        report = {"source": source, "ok": True, "errors": [], "warnings": [], "size": {}, "hex": base64.b64encode((HERE / f"{sketch}.uno.hex").read_bytes()).decode()}
        rt.project.results[build.key("uno")] = json.dumps(report).encode()
        job("electronics.start", gravity=False)

        def read(seconds=0.3):
            return run("electronics.read", seconds=seconds)["components"]

        def say(letter, seconds=0.5):
            """Lo que la placa contesta a una letra."""
            before = len(read(0.001)["uno"]["serial"])
            if letter:
                run("firmware.send", component="uno", text=letter)
            return read(seconds)["uno"]["serial"][before:].split()

        read()
        read.say = say
        return read

    return _board


def bus(cid):
    return [("uno.A4", f"{cid}.SDA"), ("uno.A5", f"{cid}.SCL"), ("uno.5V", f"{cid}.VCC"), ("uno.GND", f"{cid}.GND")]


def servos():
    links = [*bus("p"), ("f.POS", "p.V+_TERM"), ("f.NEG", "p.GND_TERM"), ("p.PWM3", "s.SIG"), ("p.V+", "s.VCC"), ("p.GND2", "s.GND")]
    return {"p": {"type": "pca9685"}, "s": {"type": "servo_sg90"}, "f": {"type": "supply", "props": {"volts": 5, "amps": 2}}}, links


def test_the_pca9685_moves_a_servo_on_its_channel(board):
    do = board("nfc_servos", *servos())
    do.say("0", 1.0)
    low = do()["s"]
    assert low["pulse_us"] == pytest.approx(1000, abs=10)
    do.say("9", 1.0)
    high = do()["s"]
    assert high["pulse_us"] == pytest.approx(2000, abs=10) and high["angle_deg"] > low["angle_deg"] + 60
    do.say("o", 0.5)
    assert not do()["s"]["signal"]


def nfc(card):
    return {"n": {"type": "nfc_pn532", "props": {"card": card, "uid": "12 34 56 78"}}}, bus("n")


def test_the_pn532_reads_and_writes_a_card(board):
    do = board("nfc_servos", *nfc(1))
    assert do.say("v") == ["32010607"]
    assert do.say("l") == ["0x12", "0x34", "0x56", "0x78"]
    assert do.say("e", 1.0) == ["Hola", "Agent3D"]
    assert do.say("k", 1.0) == ["cerrado"]
    assert do()["n"]["written"]["4"].startswith("48 6f 6c 61")


def test_the_pn532_finds_nothing_without_a_card(board):
    do = board("nfc_servos", *nfc(0))
    assert do.say("l", 1.0) == ["nada"]


def radio(props):
    links = [("uno.3V3", "r.VCC"), ("uno.GND", "r.GND"), ("uno.D9", "r.CE"), ("uno.D10", "r.CSN"), ("uno.D11", "r.MOSI"), ("uno.D12", "r.MISO"), ("uno.D13", "r.SCK")]
    return {"r": {"type": "nrf24l01_pa", "props": props}}, links


def test_the_radio_sends_and_receives(board, run):
    do = board("radio_mando", *radio({}))
    assert do()["uno"]["serial"].split()[0] == "radio"
    assert do.say("s") == ["enviado"] and do()["r"]["sent"] == ["hola"]
    run("electronics.apply", components={"r": {"props": {"send": "adios"}}})
    assert "rx:adios" in do(0.5)["uno"]["serial"].split()


def test_the_radio_loses_the_message_with_nobody_there(board):
    do = board("radio_mando", *radio({"peer": 0}))
    assert do.say("s", 1.0) == ["perdido"]


def test_irremote_reads_the_keys_of_the_remote(board, run):
    chips, links = radio({})  # El programa también lleva la radio: sin ella leería basura por SPI, como pasaría de verdad
    do = board("radio_mando", {"i": {"type": "ir_receiver"}, **chips}, [("uno.D2", "i.S"), ("uno.5V", "i.VCC"), ("uno.GND", "i.GND"), *links])
    for key in (69, 12):
        run("electronics.apply", components={"i": {"props": {"key": key}}})
        assert f"ir:0:{key}" in do(0.5)["uno"]["serial"].split()
