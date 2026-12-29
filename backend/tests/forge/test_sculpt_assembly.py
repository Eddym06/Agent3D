"""Piezas esculpidas dentro de un conjunto: se colocan, encajan, giran y chocan por sus caras exactas."""

from __future__ import annotations

import math
import pathlib

import numpy as np
import pytest

from agent3d.core.errors import A3DError
from agent3d.plugins.forge import engine

ROOT = pathlib.Path(__file__).parents[3]
GRIPPER = (ROOT / "examples" / "forgedown" / "pinza_organica.forge").read_text("utf-8")


def knob(shaft: str, extra: str = "", turn: str = "") -> str:
    """Un pomo esculpido con su base plana y un taladro de 8 mm, puesto en un eje."""
    return f"""forgedown 1
assembly "Pomo" {{
  piece base "Base" {{
    placa = add box [60, 40, 5] mm at [0, 0, -5 mm]
    eje = add cylinder d {shaft} h 12 mm on placa.top
  }}
  piece pomo "Pomo" {{
    bola = blob ellipsoid [34, 24, 30] mm at [6, 0, 12] mm detail 0.8 mm
    plano = cut box [80, 80, 20] mm at [0, 0, -20 mm]
    paso = cut cylinder d 8 mm h 13 mm at [0, 0, -1 mm]
  }}
  place base at [0, 0, 0]
  place pomo on base.placa.top {turn}
  joint giro = revolute base pomo on pomo.paso.side
  {extra}
}}"""


def test_a_sculpted_piece_is_placed_and_turns_by_its_exact_faces():
    out = engine.make_assembly(knob("7.6 mm", "fit f = base.eje.side in pomo.paso.side kind turn clearance 0.2 mm", "turn 90 deg").replace("  piece base", "  must size.z < 40 mm\n  piece base", 1))
    piece = next(p for p in out.pieces if p.name == "pomo")
    assert piece.body.mesh and any("«Pomo»" in n and "STEP" in n for n in out.notes)
    # Asimétrico: el pomo se sale 6 mm hacia su X, que girado 90° es la Y
    box = piece.body.shape.moved(engine.Location(engine.transform(piece.matrix))).bounding_box()
    assert [*box.min, *box.max] == pytest.approx([-12, -11, 0, 12, 23, 27], abs=0.15)
    joint = out.joints[0]
    assert np.allclose(joint.origin[:2], 0, atol=1e-6) and abs(joint.axis[2]) == pytest.approx(1)
    assert out.fits[0].actual_clearance == pytest.approx(0.2, abs=1e-9)
    assert out.checks[0]["ok"] and out.body.volume == pytest.approx(sum(p.body.volume for p in out.pieces))


def test_flush_contact_is_not_a_clash_but_a_tenth_too_thick_is():
    """El eje del mismo diámetro que el agujero toca en toda la pared: dos triangulaciones distintas se cruzan unas milésimas y eso no es chocar."""
    engine.make_assembly(knob("8 mm"))
    with pytest.raises(A3DError) as caught:
        engine.make_assembly(knob("8.1 mm"))
    assert "se cortan" in caught.value.message


def test_two_sculpted_pieces_that_overlap_are_refused():
    source = """forgedown 1
assembly "x" {
  piece a { c = blob sphere 20 mm }
  piece b { c = blob sphere 20 mm }
  place a at [0, 0, 0]
  place b at [GAP, 0, 0] mm
}"""
    assert len(engine.make_assembly(source.replace("GAP", "20.2")).pieces) == 2
    with pytest.raises(A3DError) as caught:
        engine.make_assembly(source.replace("GAP", "18"))
    assert "se cortan" in caught.value.message


def test_the_sweep_sees_a_sculpted_piece_and_reach_follows_its_faces():
    post = 'piece poste "Poste" { c = add cylinder d 4 mm h 20 mm at [0, 20.5 mm, 0] }\n  place base'
    text = knob("7.6 mm", "place poste at [0, 0, 0]\n  joint quieto = fixed base poste\n  clear libre = time 10 s\n  reach punta = pomo.bola box").replace("place base", post, 1)
    out = engine.make_assembly(text)
    hit = out.clears[0].clashes[0]
    # La punta del pomo llega a 23 mm del eje: toca el poste alrededor de 90°
    assert {hit.a, hit.b} == {"pomo", "poste"} and 45 < hit.values["giro"] < 135
    assert out.reaches[0].box_max[0] == pytest.approx(23, abs=0.2) and out.reaches[0].box_min[1] == pytest.approx(-23, abs=0.2)


def test_what_needs_exact_faces_still_says_so():
    pocket = """forgedown 1
assembly "x" {
  piece a { c = blob sphere 20 mm }
  piece b {
    c = add box [40, 40, 40] mm at [0, 0, -20 mm]
    h = pocket a clearance 0.3 mm
  }
  place a at [0, 0, 0]
  place b at [60, 0, 0] mm
}"""
    with pytest.raises(A3DError) as caught:
        engine.make(pocket)
    assert "esculpida" in caught.value.message
    with pytest.raises(A3DError) as caught:
        engine.make('forgedown 1\nassembly "x" {\n piece a { c = blob sphere 20 mm\n r = blob sphere 4 mm at [40, 0, 0] mm }\n place a at [0, 0, 0]\n}')
    assert "trozos sueltos" in caught.value.message


def test_the_gripper_opens_free_and_its_copies_share_the_shape():
    out = engine.make_assembly(GRIPPER)
    right, left = (next(p for p in out.pieces if p.name == n) for n in ("derecho", "izquierdo"))
    assert right.body.shape is left.body.shape and out.shared == [["derecho", "izquierdo"]]
    free = out.clears[0]
    assert free.ok and free.clearance == pytest.approx(0.2, abs=0.005)
    assert math.isclose(free.clearance_values["giro_der"], free.clearance_values["giro_izq"])


def test_the_project_keeps_a_gripper_with_sculpted_fingers(run):
    made = run("forge.create", source=GRIPPER)
    fingers = [x for x in made["pieces"] if "mesh" in x]
    assert len(fingers) == 2 and len(made["parts"]) == 3 and len(made["joint_ids"]) == 2
    pid = fingers[0]["part"]
    edited = run("forge.edit", part=pid, params={"largo": 80})
    longer = next(x for x in edited["pieces"] if x["part"] == pid)
    assert longer["size"][1] > fingers[0]["size"][1] + 8
    seen = run("forge.glimpse", part=pid, params={"largo": 65})
    assert seen["mesh"] and "clear libre" in seen["skipped"]
    assert run("forge.read", part=pid)["in_sync"]


def test_looking_at_piece_after_piece_calculates_the_set_once(run, monkeypatch):
    """Quien mira va pulsando piezas: en un conjunto grande cada pulsación costaba casi un segundo."""
    made = run("forge.create", source=GRIPPER)
    real, times = engine.make, []
    monkeypatch.setattr(engine, "make", lambda *a, **k: (times.append(1), real(*a, **k))[1])
    seen = [run("forge.read", part=pid, faces=True) for pid in made["parts"]]
    again = [run("forge.read", part=pid, faces=True) for pid in made["parts"]]
    assert len(times) == 1 and seen == again
    run("forge.edit", part=made["parts"][0], params={"largo": 80})
    times.clear()
    assert {x["name"]: x["value"] for x in run("forge.read", part=made["parts"][0])["params"]}["largo"] == 80 and len(times) == 1
