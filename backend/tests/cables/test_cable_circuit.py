"""Los cables de verdad de un circuito: por huecos, sin atravesar nada y sin meterse unos en otros."""

from __future__ import annotations

import numpy as np
import pytest
import trimesh
from build123d import Box, Cylinder, Pos

from agent3d.core.models import Part, Pose, Step
from agent3d.plugins.cables import path, route


def _mesh(box):
    return np.asarray(box.vertices, float), np.asarray(box.faces, int)


def _wall(hole):
    """Un tabique de 4 mm que cierra el paso, con un hueco cuadrado o sin él."""
    size, wide = 60, 8
    if not hole:
        return [_mesh(trimesh.creation.box((4, size, size)))]
    side = (size - wide) / 2
    out = []
    for w, h, y, z in ((side, size, -(wide + side) / 2, 0), (side, size, (wide + side) / 2, 0), (wide, side, 0, -(wide + side) / 2), (wide, side, 0, (wide + side) / 2)):
        b = trimesh.creation.box((4, w, h))
        b.apply_translation((0, y, z))
        out.append(_mesh(b))
    return out


def test_it_uses_the_hole_instead_of_the_long_way_round():
    space = route.Space.build(_wall(hole=True))
    a, b = route.End(np.array([-12.0, 8, 5]), np.array([1.0, 0, 0])), route.End(np.array([12.0, 8, 5]), np.array([-1.0, 0, 0]))
    pts = route.find(space, a, b, 1.5, 6)
    line, _ = path.curve(pts).sample(0.5)
    inside = line[np.abs(line[:, 0]) < 2]
    assert len(inside) and np.abs(inside[:, 1:]).max() < 4 - 0.75
    assert np.allclose(line[0], a.at) and np.allclose(line[-1], b.at)


def test_two_cables_go_side_by_side():
    space = route.Space.build(_wall(hole=True))
    lines = []
    for k in range(3):
        a, b = route.End(np.array([-12.0, 0, 2.54 * k]), np.array([-1.0, 0, 0])), route.End(np.array([12.0, 0, 2.54 * k]), np.array([1.0, 0, 0]))
        pts = route.find(space, a, b, 1.5, 6)
        route.remember(space, str(k), pts, 1.5)
        lines.append(path.curve(pts).sample(0.3)[0])
    for i in range(3):
        for j in range(i):
            assert np.linalg.norm(lines[i][:, None] - lines[j][None], axis=2).min() > 1.5 * 0.85


@pytest.fixture
def bench(rt, run):
    def _bench(plate):
        shapes = {"p_uno": (Pos(0, 0, 0.8) * Box(68, 53, 1.6), (0, 0, 20)), "p_ojo": (Pos(0, 0, 0.6) * Box(45, 20, 1.2), (0, 0, -20)), "p_base": (plate, (0, 0, 0))}
        made = {k: (rt.project.geometry.add(s, k), at) for k, (s, at) in shapes.items()}

        def edit(doc):
            for k, (g, at) in made.items():
                doc.geometries[g.id] = g
                pose = Pose(position=at)
                doc.parts[k] = Part(id=k, name=k, geometry=g.id, pose=pose, home=pose.model_copy(), material="abs")
            doc.steps = [Step(id=f"s_{k}", title=k, parts=[k]) for k in shapes]

        rt.edit("prueba", edit)
        run("electronics.apply", components={"uno": {"type": "arduino_uno", "part": "p_uno"}, "ojo": {"type": "hc_sr04", "part": "p_ojo"}},
            wires={"v": {"from": "uno.5V", "to": "ojo.VCC"}, "g": {"from": "uno.GND", "to": "ojo.GND"}, "t": {"from": "uno.D9", "to": "ojo.TRIG", "color": "blue"}})

    return _bench


def _lay(rt, **params):
    res = rt.bus.execute("cables.lay_circuit", params)
    assert res.ok, res.error
    job = rt.jobs.wait(res.job.id, 60)
    return job


def test_the_whole_circuit_gets_its_cables_and_steps(rt, run, bench):
    bench(Pos(0, 0, 0) * Box(90, 70, 3) - Pos(38, 0, 0) * Cylinder(5, 10))
    out = _lay(rt).result
    assert set(out["laid"]) == {"v", "g", "t"} and not out["alone"]
    assert not [w for w in run("cables.check")["cables"] for w in w["warnings"] if w["kind"] in ("crosses", "overlaps")]
    doc = rt.project.document
    assert doc.ext["electronics"]["wires"]["t"]["cable"] == out["laid"]["t"] and doc.cables[out["laid"]["t"]].color == "#3a6fb5"
    step = next(s for s in doc.steps if s.id == out["steps"][0])
    assert len(out["steps"]) == 1 and len(step.cables) == 3 and "Azul: D9 a TRIG" in step.description and doc.steps[2] is step
    assert _lay(rt).error["code"] == "nothing_to_lay"
    again = _lay(rt, redo=True).result
    assert len(rt.project.document.cables) == 3 and set(again["laid"].values()).isdisjoint(out["laid"].values())
    run("project.undo")
    assert set(rt.project.document.cables) == set(out["laid"].values())


def test_a_hidden_part_is_still_in_the_way(rt, run, bench):
    bench(Pos(0, 0, 0) * Box(90, 70, 3) - Pos(38, 0, 0) * Cylinder(5, 10))
    run("parts.set_visible", parts=["p_base"], visible=False)
    out = _lay(rt).result
    assert len(out["laid"]) == 3
    run("parts.set_visible", parts=["p_base"], visible=True)
    assert not [w for c in run("cables.check")["cables"] for w in c["warnings"] if w["kind"] == "crosses"]
    run("parts.set_visible", parts=["p_base"], visible=False)
    res = rt.bus.execute("cables.create", {"name": "por el medio", "points": [{"part": "p_uno", "at": [0, 0, 19]}, {"part": "p_ojo", "at": [0, 0, -18]}], "diameter": 1.5})
    assert not res.ok and res.error["code"] == "cable_through_part"


def test_cables_go_in_after_the_board_is_screwed_down(rt, run, bench):
    bench(Pos(0, 0, 0) * Box(90, 70, 3) - Pos(38, 0, 0) * Cylinder(5, 10))
    parts = {}
    for name, x in (("Tuerca M3", 60), ("Tornillo M3x8", 70)):
        g = rt.project.geometry.add(Cylinder(2, 4), name)
        parts[name] = (g, x)

    def edit(doc):
        for k, (name, (g, x)) in enumerate(parts.items()):
            doc.geometries[g.id] = g
            pose = Pose(position=(x, 0, 60))
            doc.parts[f"p_f{k}"] = Part(id=f"p_f{k}", name=name, geometry=g.id, pose=pose, home=pose.model_copy())
        at = next(i for i, s in enumerate(doc.steps) if s.id == "s_p_ojo") + 1
        doc.steps[at:at] = [Step(id="s_nut", title="Mete la tuerca", parts=["p_f0"]), Step(id="s_screw", title="Atornilla", parts=["p_f1"], turns=6)]

    rt.edit("tornillos", edit)
    _lay(rt)
    order = [s.id if not s.cables else "cables" for s in rt.project.document.steps]
    assert order.index("cables") == order.index("s_screw") + 1
