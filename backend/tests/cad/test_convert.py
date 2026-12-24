"""Del CAD al proyecto, con un programa de mentira en lugar de SolidWorks."""

import json
import math

import numpy as np
import pytest
from build123d import Box, Compound, Pos, export_step
from test_mates import X, Y, end, mate, part

from agent3d.plugins import cad
from agent3d.plugins.cad.mates import ANGLE, COINCIDENT, CONCENTRIC

FAKE = '''import shutil, sys
from pathlib import Path
print("@@read", flush=True)
here = Path(__file__).parent
if (here / "roto").exists():
    print("@!no_open 1024", flush=True); sys.exit(3)
for n in ("modelo.step", "crudo.json"):
    shutil.copy(here / n, sys.argv[2])
'''


@pytest.fixture
def fake(tmp_path, monkeypatch, rt):
    """Una base de 100 × 10 × 100 con el alto en Y, y un brazo que gira en X con topes de −30° a 60°."""
    folder = tmp_path / "falso"
    folder.mkdir()
    base, arm = Pos(0, 5, 0) * Box(100, 10, 100), Pos(0, 30, 0) * Box(10, 40, 10)
    base.label, arm.label = "base", "brazo"
    export_step(Compound(label="maquina", children=[base, arm]), str(folder / "modelo.step"))
    steel = {"material": "db/alloy", "color": "#102030", "density": 7700, "mass": 0.77}
    raw = {"name": "maquina", "version": "34", "config": "Default", "mass": 0.77 + 0.004 * 7.7, "materials": {"db/alloy": {"name": "Alloy Steel", "EX": 2.1e11, "NUXY": 0.28, "DENS": 7700, "SIGYLD": 6.2e8, "SIGXT": 7.2e8}},
           "components": [part("base-1", (0, 5, 0), fixed=True, **steel), part("brazo-1", (0, 30, 0), **steel)],
           "mates": [mate(CONCENTRIC, *[end(c, "cylinder", (0, 12, 0), X) for c in ("base-1", "brazo-1")]), mate(COINCIDENT, *[end(c, "plane", (0, 12, 0), X) for c in ("base-1", "brazo-1")]),
                     mate(ANGLE, end("base-1", "plane", (0, 0, 0), Y), end("brazo-1", "plane", (0, 0, 0), (0, 0, 1)), span=(math.radians(60), math.radians(150)))]}
    (folder / "crudo.json").write_text(json.dumps(raw))
    (folder / "worker.py").write_text(FAKE)
    monkeypatch.setattr(cad, "WORKER", folder / "worker.py")
    monkeypatch.setattr(cad, "_installed", lambda: True)
    monkeypatch.setattr(cad, "_running", set)
    source = rt.home / "subidas" / "maquina.sldasm"
    source.parent.mkdir(parents=True, exist_ok=True)
    source.write_bytes(b"x")
    return folder, str(source)


def finish(rt, res):
    assert res.ok, res.error
    return rt.jobs.wait(res.job.id, 60)


def test_brings_everything(rt, fake):
    job = finish(rt, rt.bus.execute("cad.convert", {"path": fake[1]}))
    assert job.status == "done", job.error
    out, doc = job.result, rt.project.document
    parts = {p.name: p for p in doc.parts.values()}
    assert set(parts) == {"base", "brazo"} and out["check"]["parts_in_place"] == "2 de 2"
    assert out["check"]["mass_kg"] == pytest.approx(out["check"]["cad_mass_kg"], rel=1e-3)
    m = doc.materials[parts["brazo"].material]
    assert m.id == "steel_hard__alloy_steel" and (m.young, m.poisson, m.yield_strength) == (210000, 0.28, 620) and parts["base"].color == "#102030"
    # De pie: lo que en el CAD era Y ahora es Z, también en las juntas.
    assert np.allclose(parts["brazo"].pose.position, (0, 0, 30), atol=1e-6)
    j = next(x for x in doc.joints.values() if x.type == "revolute")
    assert np.allclose(np.abs(j.axis), X, atol=1e-6) and np.allclose(j.origin, (0, 0, 12), atol=1e-6)
    assert (j.limits.lower, j.limits.upper) in [(pytest.approx(-30), pytest.approx(60)), (pytest.approx(-60), pytest.approx(30))]
    assert json.loads(open(out["manifest"], encoding="utf-8").read())["up"] == "y"
    # La versión siguiente se pone de pie igual, sin repetirlo.
    again = finish(rt, rt.bus.execute("import.step", {"path": out["step"], "mode": "revise"}))
    assert again.status == "done", again.error
    assert np.allclose(next(p for p in rt.project.document.parts.values() if p.name == "brazo").pose.position, (0, 0, 30), atol=1e-6)


def test_up_axis_can_be_said_otherwise(rt, fake):
    assert finish(rt, rt.bus.execute("cad.convert", {"path": fake[1], "up": "z"})).status == "done"
    assert np.allclose(next(p for p in rt.project.document.parts.values() if p.name == "brazo").pose.position, (0, 30, 0), atol=1e-6)


def test_says_why_not(rt, fake, monkeypatch):
    (fake[0] / "roto").touch()
    job = finish(rt, rt.bus.execute("cad.convert", {"path": fake[1]}))
    assert job.status == "failed" and job.error["code"] == "cad_open"
    monkeypatch.setattr(cad, "_running", lambda: {1})
    assert finish(rt, rt.bus.execute("cad.convert", {"path": fake[1]})).error["code"] == "cad_busy"
    monkeypatch.setattr(cad, "_installed", lambda: False)
    assert finish(rt, rt.bus.execute("cad.convert", {"path": fake[1]})).error["code"] == "cad_missing"


def test_only_allowed_folders(rt, fake, tmp_path):
    outside = tmp_path / "fuera.sldasm"
    outside.write_bytes(b"x")
    assert finish(rt, rt.bus.execute("cad.convert", {"path": str(outside)})).error["code"] == "path_forbidden"


def test_find_lists_assemblies(rt, run, fake):
    out = run("cad.find", query="maquina")
    assert [f["name"] for f in out["files"]] == ["maquina"] and out["solidworks"]


def test_screws_arrive_fixed_and_the_arm_still_turns(rt, fake):
    raw = json.loads((fake[0] / "crudo.json").read_text())
    base, arm, bolt = Pos(0, 5, 0) * Box(100, 10, 100), Pos(0, 30, 0) * Box(10, 40, 10), Pos(40, 12, 0) * Box(4, 4, 4)
    base.label, arm.label, bolt.label = "base", "brazo", "hex bolt"
    export_step(Compound(label="maquina", children=[base, arm, bolt]), str(fake[0] / "modelo.step"))
    raw["components"].append(part("hex bolt-1", (40, 12, 0)))
    raw["mates"] += [mate(CONCENTRIC, *[end(c, "cylinder", (40, 0, 0), Y) for c in ("base-1", "hex bolt-1")]), mate(COINCIDENT, *[end(c, "plane", (40, 10, 0), Y) for c in ("base-1", "hex bolt-1")])]
    (fake[0] / "crudo.json").write_text(json.dumps(raw))
    out = finish(rt, rt.bus.execute("cad.convert", {"path": fake[1]})).result
    assert out["joints"]["revolute"] == 1 and any("Tornillería" in n for n in out["notes"])
    out = finish(rt, rt.bus.execute("cad.convert", {"path": fake[1], "fix_hardware": False, "discard": True})).result
    assert out["joints"]["revolute"] == 2
