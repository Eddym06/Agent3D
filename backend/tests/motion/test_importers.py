from __future__ import annotations

import json
import math

import pytest
from build123d import Box, Pos

URDF = """<?xml version="1.0" ?>
<robot name="brazo">
  <link name="base_link"/><link name="Hombro_v1_1"/><link name="codo_1"/>
  <joint name="Rev1" type="revolute">
    <origin xyz="0 0 0.05" rpy="0 0 1.5707963267948966"/><parent link="base_link"/><child link="Hombro_v1_1"/>
    <axis xyz="1.0 0.0 0.0"/><limit lower="-1.5707963" upper="0.7853982" effort="10" velocity="1"/><dynamics damping="0.02" friction="0.1"/>
  </joint>
  <joint name="Sli2" type="prismatic">
    <origin xyz="0.1 0 0" rpy="0 0 0"/><parent link="Hombro_v1_1"/><child link="codo_1"/>
    <axis xyz="0 1 0"/><limit lower="0" upper="0.03" effort="1" velocity="1"/><mimic joint="Rev1"/>
  </joint>
</robot>"""


@pytest.fixture
def arm(rt, add):
    add("p_1", Box(20, 20, 20), pos=(0, 0, 50), name="Hombro v1 (1)")
    add("p_2", Pos(0, 0, 0) * Box(20, 20, 20), pos=(0, 100, 50), name="Codo")

    def write(name, text):
        path = rt.home / "subidas" / name
        path.write_text(text, encoding="utf-8")
        return str(path)

    return write


def test_urdf_becomes_joints_in_world_mm_and_degrees(rt, run, arm):
    out = run("joints.import", path=arm("brazo.urdf", URDF))
    assert out["imported"] == 2 and not out["skipped"] and any("mimic" in w for w in out["warnings"])
    rev, sli = rt.project.document.joints.values()
    assert rev.parent is None and rev.origin == pytest.approx((0, 0, 50)) and rev.axis == pytest.approx((0, 1, 0))
    assert (rev.limits.lower, rev.limits.upper) == pytest.approx((-90, 45), abs=1e-4) and (rev.damping, rev.friction) == (0.02, 0.1)
    # El marco del hijo está girado 90°: su X es la Y del mundo y su Y es -X.
    assert sli.origin == pytest.approx((0, 100, 50)) and sli.axis == pytest.approx((-1, 0, 0)) and sli.limits.upper == pytest.approx(30)
    run("joints.set_value", joint=rev.id, value=45)
    assert rt.project.document.parts["p_2"].pose.position[1] == pytest.approx(100)
    run("project.undo"), run("project.undo")
    assert not rt.project.document.joints


@pytest.mark.parametrize("text", [
    '<!DOCTYPE robot [<!ENTITY x SYSTEM "file:///c:/windows/win.ini">]><robot><joint name="&x;"/></robot>',
    '<!DOCTYPE robot SYSTEM "http://127.0.0.1:9/x.dtd"><robot/>',
])
def test_xml_with_entities_is_refused(arm, fail, text):
    assert fail("joints.import", path=arm("malo.urdf", text))["code"] == "xml_forbidden"


@pytest.mark.parametrize("name, text, code", [
    ("a.urdf", "<robot><joint", "urdf_invalid"), ("a.urdf", "<sdf/>", "urdf_invalid"), ("a.urdf", "<robot/>", "nothing_imported"),
    ("a.urdf", '<robot><joint name="a" type="fixed"><parent link="x"/><child link="y"/></joint>'
               '<joint name="b" type="fixed"><parent link="y"/><child link="x"/></joint></robot>', "urdf_invalid"),
    ("a.json", "[]", "json_invalid"), ("a.json", '{"format":"agent3d.joints","version":2,"joints":[]}', "json_version"),
    ("a.json", '{"format":"agent3d.joints","version":1,"joints":[{"name":"x"}]}', "json_invalid"),
])
def test_bad_files_are_explained(arm, fail, name, text, code):
    assert fail("joints.import", path=arm(name, text))["code"] == code


def test_json_with_unknown_names_can_be_mapped(rt, run, arm):
    data = {"format": "agent3d.joints", "version": 1, "joints": [
        {"name": "Giro", "type": "revolute", "parent": None, "child": "HOMBRO_V1_1", "origin": [0, 0, 50], "axis": [0, 0, 1]},
        {"name": "Avance", "type": "slider", "parent": "Hombro v1 (1)", "child": "Pieza rara", "origin": [0, 900, 50], "axis": [0, 1, 0]}]}
    path = arm("juntas.json", json.dumps(data))
    out = run("joints.import", path=path)
    assert out["imported"] == 1 and out["skipped"][0]["unmatched"] == "Pieza rara"
    out = run("joints.import", path=path, map={"Pieza rara": "p_2"})
    assert out["imported"] == 1 and "igual" in out["skipped"][0]["reason"] and any("lejos" in w for w in out["warnings"])
    assert run("joints.import", path=path, replace=True)["imported"] == 1 and len(rt.project.document.joints) == 1
    assert math.isclose(next(iter(rt.project.document.joints.values())).origin[2], 50)
