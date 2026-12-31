"""Mover a mano una pieza por la que pasa un recorrido lo rehace, en el mismo paso de deshacer."""

from __future__ import annotations

import numpy as np
import pytest

from agent3d.plugins.forge import designs, sets
from agent3d.plugins.motion.kinematics import pose_matrix

HOSE = """forgedown 1
assembly "Manguera" {
  material petg
  param sep = 120 mm in 80..200
  piece bomba "Bomba" { c = add box [40, 40, 40] mm at [0, 0, 0]
    boca = add tube [[0, 0, 0], [0, 0, 15]] mm d 12 mm hole 8 mm on c.top }
  piece filtro "Filtro" { c = add box [40, 40, 40] mm at [0, 0, 0]
    boca = add tube [[0, 0, 0], [0, 0, 15]] mm d 12 mm hole 8 mm on c.right }
  piece manguera "Manguera" { material rubber
    m = add strand tube d 12 mm wall 2 mm through [bomba.boca.end, filtro.boca.end] }
  piece poste "Poste" { c = add box [10, 10, 60] mm at [0, 0, 0] }
  place bomba at [0, 0, 0]
  place poste at [40, 60, 60] mm
  place filtro at [sep, 0, 90 mm] turn 180 deg
}"""


def ids(rt):
    return {v["piece"]: k for k, v in designs(rt.project.document).items()}


def ends(rt) -> np.ndarray:
    """Centro, en el mundo, de las dos bocas de la manguera."""
    part = rt.project.document.parts[ids(rt)["manguera"]]
    m = pose_matrix(part.pose)
    flat = [f for f in rt.project.document.geometries[part.geometry].faces if f.kind == "plane"]
    assert len(flat) == 2
    return np.array(sorted((m[:3, :3] @ f.center + m[:3, 3]).round(3).tolist() for f in flat))


@pytest.fixture
def hose(rt, run):
    run("forge.create", source=HOSE)
    return rt


def shape(rt):
    return rt.project.document.parts[ids(rt)["manguera"]].geometry


def test_a_moved_piece_takes_the_end_with_it(hose, run):
    was, first = ends(hose), shape(hose)
    assert np.allclose(was, [[0, 0, 55], [85, 0, 110]], atol=0.01)
    run("parts.move", parts=[ids(hose)["filtro"]], translate=[30, 10, 20])
    assert np.allclose(ends(hose), [[0, 0, 55], [115, 10, 130]], atol=0.01)
    run("project.undo")
    assert shape(hose) == first and np.allclose(ends(hose), was)
    run("project.redo")
    assert np.allclose(ends(hose), [[0, 0, 55], [115, 10, 130]], atol=0.01)
    run("parts.reset_pose")
    assert shape(hose) == first and "shifted" not in next(iter(sets(hose.project.document).values()))


def test_moving_everything_or_the_hose_itself(hose, run):
    first = shape(hose)
    run("parts.move", parts=list(ids(hose).values()), translate=[0, 0, 50], rotate_axis=[0, 0, 1], rotate_deg=90)
    assert shape(hose) == first
    was = ends(hose)
    run("parts.move", parts=[ids(hose)["manguera"]], translate=[0, 25, 0])
    assert np.allclose(ends(hose), was, atol=0.01)  # Sigue entre sus dos bocas


def test_the_design_can_still_change_after_a_move(hose, run):
    run("parts.move", parts=[ids(hose)["filtro"]], translate=[0, 40, 0])
    run("parts.set_home", parts=list(ids(hose).values()))
    run("forge.edit", part=ids(hose)["bomba"], params={"sep": 150})
    assert np.allclose(ends(hose), [[0, 0, 55], [115, 40, 110]], atol=0.01)


def test_it_lasts_after_saving(hose, run):
    run("parts.move", parts=[ids(hose)["filtro"]], translate=[0, 40, 0])
    was = ends(hose)
    run("project.save", path="m.a3d")
    run("project.open", path="m.a3d")
    assert np.allclose(ends(hose), was)
    read = run("forge.read", part=ids(hose)["manguera"])
    assert "sep = 120 mm" in read["source"]
    run("parts.move", parts=[ids(hose)["bomba"]], translate=[0, 40, 0])
    assert np.allclose(ends(hose), [[0, 40, 55], [85, 40, 110]], atol=0.01)


def test_a_move_it_cannot_follow_is_not_refused(hose, run):
    first = shape(hose)
    out = run("parts.move", parts=[ids(hose)["filtro"]], translate=[-84, 0, -54])
    assert shape(hose) == first and "conserva su forma" in out["warnings"][0]
    run("parts.reset_pose")
    assert "warnings" not in run("parts.move", parts=[ids(hose)["poste"]], translate=[0, -30, 0])
    out = run("parts.move", parts=[ids(hose)["poste"]], translate=[0, -30, 0])
    assert shape(hose) == first and "Con lo que se movió a mano" in out["warnings"][0] and "«poste»" in out["warnings"][0]
