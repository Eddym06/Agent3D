"""Tornillos, tuercas y arandelas de catálogo como formas de ForgeDown."""

from __future__ import annotations

import math

import pytest

from agent3d.core.errors import A3DError
from agent3d.plugins.forge import engine
from agent3d.plugins.forge.ops import fasteners
from agent3d.plugins.retouch import build as old


def part(line: str):
    return engine.make(f'forgedown 1\npart "T" {{\n  t = add {line} at [0, 0, 0]\n}}')


def box(r):
    b = r.body.shape.bounding_box(optimal=True)
    return b.min, b.max


@pytest.mark.parametrize("size", ["M2", "M2.5", "M3", "M4", "M5", "M6", "M8", "M10", "M12"])
def test_screw_nut_and_washer_exist_in_every_size(size):
    low, high = box(part(f"screw {size} length 20 mm"))
    wide, tall, *_ = fasteners.SOCKET[size]
    assert low.Z == pytest.approx(-20, abs=1e-4) and high.Z == pytest.approx(tall, abs=1e-4) and high.X - low.X == pytest.approx(wide, abs=1e-3)
    assert part(f"nut {size}").body.shape.is_valid and part(f"washer {size}").body.shape.is_valid


@pytest.mark.parametrize("size", list(old.INSERT))
def test_an_insert_sits_flush_and_fits_its_own_hole(size):
    wide, deep = old.INSERT[size]
    r = part(f"insert {size}")
    low, high = box(r)
    assert high.Z == pytest.approx(0, abs=1e-4) and low.Z == pytest.approx(-deep, abs=1e-4) and high.X - low.X == pytest.approx(wide, abs=0.02)
    assert r.body.shape.is_valid and len(r.body.shape.solids()) == 1


@pytest.mark.parametrize("head", ["socket", "button", "flat", "hex", "none"])
def test_heads_seat_at_the_origin_and_faces_have_names(head):
    r = part(f"screw M5 length 16 mm head {head}")
    low, high = box(r)
    assert r.body.shape.is_valid and len(r.body.shape.solids()) == 1 and low.Z == pytest.approx(-16, abs=1e-4)
    assert (high.Z < 1e-4) == (head in ("flat", "none"))
    names = {n.split("|")[1] for root in r.body.roots for n in root.names}
    assert {"end", "side", "top"} <= names and ("seat" in names) == (head not in ("flat", "none"))


def test_tapped_shank_is_the_tap_drill():
    thin, full = part("screw M3 length 10 mm tapped").body.volume, part("screw M3 length 10 mm").body.volume
    assert full - thin == pytest.approx(math.pi / 4 * (3**2 - 2.5**2) * 10, rel=1e-3)


def test_errors_say_what_there_is():
    with pytest.raises(A3DError) as e:
        part("screw M2 length 8 mm head flat")
    assert "M3" in str(e.value.hint or e.value.message)
    with pytest.raises(A3DError):
        part("screw M8 length 4 mm head flat")


BOLTED = '''forgedown 1
assembly "Atornillado" {
  material pla
  piece base "Base" {
    c = add box [30, 30, 5] mm at [0, 0, 0]
    p = hole M4 on c.top
  }
  piece tornillo "Tornillo M4x12" { t = add screw M4 length 12 mm at [0, 0, 0] }
  piece tuerca "Tuerca M4" { t = add nut M4 at [0, 0, 0] }
  piece arandela "Arandela M4" { t = add washer M4 at [0, 0, 0] }
  place base at [0, 0, 0]
  place arandela at [0, 0, 5] mm
  place tornillo at [0, 0, 5.8] mm
  place tuerca at [0, 0, -3.2] mm
}'''


def test_bolted_joint_does_not_clash_and_is_bought_steel():
    r = engine.make_assembly(BOLTED)
    said = {p.name: p.settings for p in r.pieces}
    assert said["base"]["material"] == "pla" and said["base"].get("supply") != "buy"
    assert all(said[x]["material"] == "steel" and said[x]["supply"] == "buy" for x in ("tornillo", "tuerca", "arandela"))
    with pytest.raises(A3DError) as e:  # en un agujero más estrecho, la rosca sí choca…
        engine.make_assembly(BOLTED.replace("hole M4 on c.top", "hole d 3.3 mm on c.top"))
    assert "se cortan" in e.value.message
    engine.make_assembly(BOLTED.replace("hole M4 on c.top", "hole d 3.3 mm on c.top").replace("length 12 mm", "length 12 mm tapped"))  # …salvo con tapped
