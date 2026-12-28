"""El RC522 con la librería MFRC522: clave, lectura y escritura de un bloque. Programa: `tarjeta.ino`."""

from __future__ import annotations

import base64
import json
from pathlib import Path

from agent3d.plugins.electronics.schema import load
from agent3d.plugins.firmware import build

HERE = Path(__file__).parent


def test_the_library_reads_and_writes_the_card(rt, run, job, emulator):
    links = [("uno.3V3", "r.3V3"), ("uno.GND", "r.GND"), ("uno.D10", "r.SDA"), ("uno.D11", "r.MOSI"), ("uno.D12", "r.MISO"), ("uno.D13", "r.SCK")]
    run("electronics.apply", components={"uno": {"type": "arduino_uno"}, "r": {"type": "rfid_rc522", "props": {"card": 1, "uid": "04 A1 B2 C3"}}},
        wires={f"w{i}": {"from": a, "to": b} for i, (a, b) in enumerate(links)}, programs={"uno": {"files": {"main.ino": (HERE / "tarjeta.ino").read_text("utf-8")}}})
    source = build.source_of(load(rt.project.document).programs["uno"])
    report = {"source": source, "ok": True, "errors": [], "warnings": [], "size": {}, "hex": base64.b64encode((HERE / "tarjeta.uno.hex").read_bytes()).decode()}
    rt.project.results[build.key("uno")] = json.dumps(report).encode()
    job("electronics.start", gravity=False)
    run("electronics.read", seconds=0.3)

    def say(letter):
        before = len(run("electronics.read", seconds=0.05)["components"]["uno"]["serial"])
        run("firmware.send", component="uno", text=letter)
        return run("electronics.read", seconds=0.6)["components"]["uno"]["serial"][before:].split()

    assert say("r") == ["0" * 32]  # De fábrica está vacío
    written = "4167656E74334400000000000000000" + "0"  # «Agent3D»
    assert say("w") == [written]
    assert say("r") == [written]  # Y sigue ahí
    assert say("k") == ["clave", "mala"]
    assert run("electronics.read", seconds=0.1)["components"]["r"]["written"]["4"].startswith("41 67 65 6e 74 33 44 00")
