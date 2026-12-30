"""Un ayudante que deja de contestar no puede parar a Agent3D: lo suyo se hace en casa."""

import sys
import time

from agent3d.plugins.forge import builders, engine, sweep
from agent3d.plugins.forge.sweep import Helpers

MUTE = "import sys, time\ntime.sleep(600)"


def test_a_piece_is_made_here_when_the_helper_hangs(monkeypatch):
    monkeypatch.setenv("AGENT3D_BUILDERS", "1")
    pool = Helpers([sys.executable, "-c", MUTE], 2)
    for name, value in (("HELPERS", pool), ("MAX", 2), ("COLD", 0.0), ("PATIENCE", 1.0)):
        monkeypatch.setattr(builders, name, value)
    pieces = "".join(f'  piece p{i} "P{i}" {{ b = add box [{10 + i}, 10, 5] mm at [0, 0, 0] }}\n' for i in range(6))
    places = "".join(f"  place p{i} at [{30 * i}, 0, 0] mm\n" for i in range(6))
    began = time.monotonic()
    out = engine.make_assembly(f'forgedown 1\nassembly "A" {{\n{pieces}{places}}}', cache=engine.Cache())
    assert len(out.pieces) == 6 and time.monotonic() - began < 30
    assert out.pieces[5].body.shape.volume == 15 * 10 * 5
    assert list(builders.errands("json:dumps", [1, 2, 3], 0.01, 1)) == [(0, None), (1, None), (2, None)]
    assert not pool.idle


def test_pairs_come_back_unmade_when_the_helper_hangs(monkeypatch):
    monkeypatch.setattr(sweep, "PATIENCE", 1.0)
    monkeypatch.setattr(sweep, "HELPERS", Helpers([sys.executable, "-c", MUTE], 1))
    monkeypatch.setattr(sweep, "WORKERS", 1)
    began = time.monotonic()
    assert sweep.Crew([], [(0, 0, None, None)]).get(0) == (False, None)
    assert time.monotonic() - began < 20


def test_a_point_on_a_plane_keeps_its_third_coordinate():
    """`on yz at [-27, 0, 0]` se quedaba en x = 0 sin decirlo."""
    r = engine.make('forgedown 1\npart "A" {\n  a = add box [10, 10, 10] mm on yz at [-27, 0, 0] mm\n}')
    assert abs(r.body.shape.bounding_box().min.X + 27) < 1e-6
    r = engine.make('forgedown 1\npart "A" {\n  a = add box [40, 40, 10] mm at [0, 0, 0]\n  b = add cylinder d 5 mm h 5 mm on a.top at [3, 0, 2] mm\n}')
    assert abs(r.body.shape.bounding_box().max.Z - 15) < 1e-6 and any("8 mm" in n and "lift" in n for n in r.notes)


def test_a_hole_may_start_outside_the_part():
    r = engine.make('forgedown 1\npart "A" {\n  a = add box [40, 20, 10] mm at [0, 0, 0]\n  h = hole 5 mm at [30, 0, 5] mm dir [-1, 0, 0] depth 10 mm\n}')
    assert abs(r.body.shape.volume - (8000 - 3.14159265 * 2.5**2 * 10)) < 30
