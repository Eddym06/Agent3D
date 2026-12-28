"""Un componente ya viene armado: nada puede atravesarlo ni meterse dentro."""

from __future__ import annotations

import base64
import json
from pathlib import Path

import pytest
from build123d import Box, Cylinder

from agent3d.plugins.electronics import solidity
from agent3d.plugins.electronics.schema import catalog, load
from agent3d.plugins.firmware import build

HERE = Path(__file__).parent


def at(x=0, y=0, z=0):
    return {"position": [x, y, z], "quat": [0, 0, 0, 1]}


def test_every_library_component_is_solid():
    sheets = [json.loads(f.read_text("utf-8")) for f in solidity.LIBRARY.glob("*/ficha.json")]
    assert len(sheets) >= 85 and all(sheet.get("solid") is True for sheet in sheets)


def test_two_components_cannot_share_their_place(rt, run):
    run("electronics.apply", components={"a": {"type": "imu_mpu6050", "pose": at()}})
    refused = rt.bus.execute("electronics.apply", {"components": {"b": {"type": "imu_mpu6050", "pose": at(5)}}})
    assert not refused.ok and refused.error["code"] == "component_overlap"
    assert list(run("electronics.get")["components"]) == ["a"]
    run("electronics.apply", components={"b": {"type": "imu_mpu6050", "pose": at(21)}})  # Canto con canto es apoyarse


def test_a_part_cannot_go_through_a_component_but_a_screw_fits_its_hole(rt, run, add):
    add("p_rod", Cylinder(1.4, 10), (-7.5, 5, 0.8))  # Por el agujero de Ø3 de la placa
    run("electronics.apply", components={"a": {"type": "imu_mpu6050", "pose": at()}})
    assert not [w for w in run("electronics.get")["warnings"] if w["code"] == "overlap"]
    add("p_wall", Box(4, 4, 4), (100, 0, 2))
    refused = rt.bus.execute("electronics.apply", {"components": {"a": {"pose": at(100)}}})
    assert not refused.ok and refused.error["code"] == "component_overlap"


def test_a_part_moved_into_a_component_is_reported(run, add):
    run("electronics.apply", components={"a": {"type": "imu_mpu6050", "pose": at()}})
    add("p_wall", Box(4, 4, 4), (0, 0, 1))
    warned = [w for w in run("electronics.get")["warnings"] if w["code"] == "overlap"]
    assert len(warned) == 1 and warned[0]["level"] == "error" and "p_wall" in warned[0]["text"]


def test_a_falling_part_rests_on_a_component(rt, run, add, job, emulator):
    add("p_block", Box(10, 10, 10), (0, 0, 60))
    program = (HERE / "encoder.ino").read_text("utf-8")
    run("electronics.apply", components={"uno": {"type": "arduino_uno", "pose": at(200)}, "cell": {"type": "battery_lipo_2s", "pose": at()}},
        programs={"uno": {"files": {"main.ino": program}}})
    source = build.source_of(load(rt.project.document).programs["uno"])
    report = {"source": source, "ok": True, "errors": [], "warnings": [], "size": {}, "hex": base64.b64encode((HERE / "encoder.uno.hex").read_bytes()).decode()}
    rt.project.results[build.key("uno")] = json.dumps(report).encode()
    job("electronics.start", gravity=True, floor=True)
    run("electronics.read", seconds=1.0)
    run("motion.live_apply")
    top = max(m.bounding_box()[5] for m in solidity.shapes("battery_lipo_2s", catalog()["battery_lipo_2s"]))
    assert rt.project.document.parts["p_block"].pose.position[2] == pytest.approx(top + 5, abs=1.0)  # Sobre la batería, no en el suelo


def test_a_part_can_be_stuck_to_a_component_without_going_into_it(rt, run, add):
    top = max(m.bounding_box()[5] for m in solidity.shapes("battery_lipo_2s", catalog()["battery_lipo_2s"]))
    add("p_cap", Box(10, 10, 4), (0, 0, top + 2))  # Apoyada justo encima
    run("electronics.apply", components={"cell": {"type": "battery_lipo_2s", "pose": at()}})
    assert not [w for w in run("electronics.get")["warnings"] if w["code"] == "overlap"]
    refused = rt.bus.execute("electronics.apply", {"components": {"cell": {"pose": at(z=0.5)}}})  # Medio milímetro dentro
    assert not refused.ok and refused.error["code"] == "component_overlap"
