"""Grabar nombres: el sitio, el programa, la simulación y la marca que queda en la pieza. Y el cambio de herramienta y el refrigerante del centro vertical."""

from __future__ import annotations

import json

import numpy as np
import pytest
from build123d import Box, Pos

from agent3d.core.errors import A3DError
from agent3d.core.models import Part, Pose
from agent3d.plugins.cnc.engrave import strokes
from agent3d.plugins.cnc.program import CHANGE, parse


@pytest.fixture
def plate(rt):
    """Placa de 120 × 60 × 8 con un hueco grande a la izquierda: el sitio liso está a la derecha."""
    geo = rt.project.geometry.add(Box(120, 60, 8) - Pos(-30, 0, 2) * Box(50, 50, 8), "Placa")

    def put(doc):
        doc.geometries[geo.id] = geo
        doc.parts["p"] = Part(id="p", name="Placa", geometry=geo.id, material="aluminum", pose=Pose(), home=Pose())

    rt.edit("Añadir", put)
    return "p"


def go(rt, job):
    done = rt.jobs.wait(job.id, 120)
    return done.result if done.status == "done" else done.error


def test_engrave_finds_the_flat_place_and_stays_on_the_part(rt, run, plate):
    out = go(rt, run("cnc.engrave", part=plate, text="AGENT3D", height=5, side="+z"))
    x, y, z = out["center"]
    assert x > 0 and abs(z - 4) < 1e-3
    marks = rt.project.document.ext["cnc"]["marks"]
    assert [m["text"] for m in marks] == ["AGENT3D"]
    flat = np.vstack([np.array(q) for s in marks[0]["shapes"] for q in s])
    world = np.array(marks[0]["origin"]) + flat @ np.array([marks[0]["right"], marks[0]["up"]])
    assert world[:, 0].min() > -5 and world[:, 0].max() < 60 and np.abs(world[:, 1]).max() < 30  # Todo en liso
    assert np.ptp(flat[:, 0]) == pytest.approx(out["size_mm"][0], abs=0.1)
    now = run("cnc.machine", at_s=out["time_s"])
    assert now["doing"] in ("cut", "rapid")
    run("cnc.engrave_remove", mark=out["mark"])
    assert rt.project.document.ext["cnc"]["marks"] == []


def test_engrave_only_burns_the_letters(rt, run, plate):
    out = go(rt, run("cnc.engrave", part=plate, text="I", height=20, line=2, side="+z", depth=0.2))
    raw = next((rt.home / "cache" / "fresadora").glob(f"{out['simulation']}.a3dc")).read_bytes()
    head = json.loads(raw[12 : 12 + int.from_bytes(raw[8:12], "little")])
    assert head["start"] is True
    # Palo de 20 de alto y 2 de ancho con dos remates de 6,67: unos 71 mm².
    assert head["events"] * head["cell"] ** 2 == pytest.approx(20 * 2 + 2 * 6.67 * 2 + np.pi + 1, rel=0.12)


def test_engrave_says_when_it_does_not_fit(rt, run, plate):
    error = go(rt, run("cnc.engrave", part=plate, text="NOMBRE MUY LARGO", height=12, side="+z"))
    assert error.code == "engrave_no_room" if hasattr(error, "code") else "engrave_no_room" in str(error)


def test_letters():
    lines, wide = strokes("Ñandú 3", 6)
    assert wide > 25 and max(q[:, 1].max() for q in lines) > 6
    with pytest.raises(A3DError):
        strokes("漢", 6)


def test_change_and_coolant():
    p = parse("G21 G90\nT1 M6\nS3000 M3\nM8\nG0 X0 Y0 Z5\nG1 Z-1 F100\nT2 M6\nS2000 M3\nG0 X1\nM7\nG1 X5\nM9\nG1 X6\nM30", 50, change_s=6)
    kinds = p.moves[:, 3].astype(int).tolist()
    k = kinds.index(CHANGE)
    assert p.changes == 1 and p.seconds[k] == 6 and p.moves[k, 6] == 2 and p.moves[k, 5] == 0
    assert p.coolant.tolist() == [1, 1, 0, 0, 2, 0]
    assert (parse("T1 M6\nG0 X0\nT2 M6\nG0 X1\nM30", 50).moves[:, 3] != CHANGE).all()


def test_part_placed_the_other_way_round(rt, run, tmp_path):
    """La mesa la pondría al revés de como la dibujó el programa: se prueba girada y casa."""
    geo = rt.project.geometry.add(Box(60, 40, 10) - Pos(15, 0, 3) * Box(16, 16, 4), "Lado")

    def put(doc):
        doc.geometries[geo.id] = geo
        doc.parts["q"] = Part(id="q", name="Lado", geometry=geo.id, material="aluminum", pose=Pose(), home=Pose())

    rt.edit("Añadir", put)
    path = "\n".join(f"G1 X{15 + x} Y{y} F900" for x, y in [(6, -6), (6, 6), (-6, 6), (-6, -6), (6, -6), (2, -2), (2, 2), (-2, 2), (-2, -2), (2, -2)])
    file = rt.home / "subidas" / "lado.nc"
    file.write_text(f"(T1 D=4. - flat end mill)\nG21 G90\nT1 M6\nS8000 M3\nG0 X15 Y0 Z5\nG1 Z-4 F200\n{path}\nG0 Z5\nM30\n", "utf-8")
    out = go(rt, run("cnc.simulate", file=str(file), part="q", side="+z", stock=[60, 40, 10], zero="top_center", grip=0))
    assert out["turn"] == 180 and out["match"]["gouge_mm3"] < 20 and out["match"]["left_mm3"] < 100
    fixed = go(rt, run("cnc.simulate", file=str(file), part="q", side="+z", stock=[60, 40, 10], zero="top_center", grip=0, turn=0))
    assert fixed["turn"] == 0 and fixed["match"]["gouge_max_mm"] > 3
