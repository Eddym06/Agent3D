"""Juego, pérdidas y resistencia de los dientes, contra la cuenta a mano."""

from __future__ import annotations

import math

import pytest

from agent3d.core.models import Material, Teeth
from agent3d.plugins.motion.teeth import pair


def _end(s, name):
    return next(j for j in s["joints"] if j["name"] == name)


def test_backlash_is_lost_motion_when_it_turns_back(rt, run, sim, three):
    run("joints.update", joint=three["b"], friction=0.02)  # para que la segunda se quede donde la dejan
    run("joints.couple", first=three["a"], second=three["b"], ratio=1, backlash=4)
    go = lambda *points: sim(duration=points[-1][0] + 0.3, floor=False, gravity=(0, 0, 0), targets=[{"joint": three["a"], "kind": "position", "points": [{"t": t, "value": v} for t, v in points]}])  # noqa: E731
    out = go((0, 0), (1, 30))
    assert _end(out, "a")["end"] == pytest.approx(30, abs=0.3) and _end(out, "b")["end"] == pytest.approx(28, abs=0.3)
    back = go((0, 0), (1, 30), (1.5, 27))
    assert _end(back, "b")["end"] == pytest.approx(28, abs=0.5), "dentro del juego no la mueve"
    back = go((0, 0), (1, 30), (2, 20))
    assert _end(back, "b")["end"] == pytest.approx(22, abs=0.3)
    run("joints.couple", first=three["a"], second=three["b"], ratio=1, backlash=0)
    assert _end(go((0, 0), (1, 30)), "b")["end"] == pytest.approx(30, abs=0.3)


def test_losses_make_the_motor_push_more(rt, run, sim, three):
    """Una cremallera que empuja 10 N. Con un 20 % de pérdidas, los dientes tienen que hacer 10 / 0,8 N."""
    def effort(loss):
        run("joints.couple", first=three["a"], second=three["c"], ratio=0.2, kind="rack", loss=loss)
        s = sim(duration=1.5, floor=False, gravity=(0, 0, 0), loads=[{"part": "p_c", "force": [-10, 0, 0]}],
                targets=[{"joint": three["a"], "kind": "position", "points": [{"t": 0, "value": 0}, {"t": 1.5, "value": 90}]}])
        assert _end(s, "c")["end"] > 10 and s["stable"]
        return s

    from agent3d.plugins.motion.simulate import decode

    seen = []
    for loss in (0, 0.2):
        s = effort(loss)
        run_ = decode(rt.project.results[f"motion/{s['run']}"])
        half = next(iter(run_.efforts.values()))
        seen.append(abs(sum(half[len(half) // 2:]) / len(half[len(half) // 2:])))
    by_hand = 10 * 0.2e-3 * 180 / math.pi
    assert seen[0] == pytest.approx(by_hand, rel=0.02)
    assert seen[1] == pytest.approx(by_hand / 0.8, rel=0.03)


def test_a_spur_pair_matches_the_textbook():
    """Módulo 2, 20 y 40 dientes, 10 mm de ancho y 200 N en la línea de paso, parado."""
    steel = Material(id="s", name="Acero", density=7850, young=210_000, poisson=0.3, yield_strength=350)
    r = pair(Teeth(module=2, first=20, second=40, width=10), 20, 200, 0, steel, steel)
    assert r["bending_MPa"][0] == pytest.approx(200 / (10 * 2 * 0.322), rel=0.01) and r["bending_MPa"][1] < r["bending_MPa"][0]
    # Factor elástico del acero, 189,8 √MPa, por el factor de forma de la línea de paso.
    d, u = 40, 2
    by_hand = 189.8 * math.sqrt(2 / (math.cos(math.radians(20)) * math.sin(math.radians(20)))) * math.sqrt(200 / (10 * d) * (u + 1) / u)
    assert r["contact_MPa"] == pytest.approx(by_hand, rel=0.02)
    assert r["bending_factor"] == pytest.approx(350 / r["bending_MPa"][0], rel=0.02)
    inside = pair(Teeth(module=2, first=20, second=60, width=10, ring=True), 20, 200, 0, steel, steel)
    outside = pair(Teeth(module=2, first=20, second=60, width=10), 20, 200, 0, steel, steel)
    assert inside["contact_MPa"] < outside["contact_MPa"], "en una corona los flancos se abrazan"


SOURCE = """forgedown 1
assembly "Par" {
  material pla
  piece base "Base" { b = add box [80, 40, 4] mm at [15, 0, -10] mm }
  piece a "Piñón" { g = add gear module 1 mm teeth 20 h 8 mm gap 0.1 mm at [0, 0, 0]
    e = cut cylinder d 5 mm h 8 mm at [0, 0, 0] }
  piece c "Rueda" { g = add gear module 1 mm teeth 40 h 6 mm gap 0.1 mm at [0, 0, 0]
    e = cut cylinder d 5 mm h 6 mm at [0, 0, 0] }
  place base at [0, 0, 0]
  place a at [0, 0, 0]
  mesh m = a.g c.g
  joint ja = revolute base a at [0, 0, 0] axis z
  joint jc = revolute base c at [30, 0, 0] mm axis z
  couple k = gear ja a.g jc c.g %s
}"""


def test_forgedown_takes_the_play_from_the_teeth(rt, run, sim):
    run("forge.create", source=SOURCE % "")
    (c,) = rt.project.document.couplings.values()
    assert c.backlash is None and c.loss is None and c.teeth.width == 6 and c.teeth.play == pytest.approx(0.2, abs=1e-6)
    run("project.undo")
    run("forge.create", source=SOURCE % "backlash auto loss 0.05")
    (c,) = rt.project.document.couplings.values()
    assert c.backlash == pytest.approx(math.degrees(0.2 / 20), rel=1e-3) and c.loss == 0.05
    joints = {j.name: j.id for j in rt.project.document.joints.values()}
    s = sim(duration=0.5, anchors=[p.id for p in rt.project.document.parts.values() if p.name == "Base"],
            targets=[{"joint": next(v for k, v in joints.items() if "ja" in k), "kind": "velocity", "value": 180}])
    (g,) = s["teeth"]
    assert s["stable"] and g["loss"] == 0.05 and len(g["bending_MPa"]) == 2 and g["bending_factor"] > 5


def test_what_was_set_by_hand_survives_an_edit(rt, run):
    """Cambiar el diseño no borra el juego puesto con joints.couple; si el texto dice otro, manda el texto."""
    run("forge.create", source=SOURCE % "loss 0.05")
    doc = rt.project.document
    tie = next(iter(doc.couplings.values()))
    part = next(iter(doc.parts))
    run("joints.couple", first=tie.first, second=tie.second, backlash=1.5)
    run("forge.edit", part=part, source=SOURCE.replace("6 mm", "7 mm") % "loss 0.05")
    now = rt.project.document.couplings[tie.id]
    assert now.backlash == 1.5 and now.loss == 0.05
    run("forge.edit", part=part, source=SOURCE % "backlash 0.5 deg")
    now = rt.project.document.couplings[tie.id]
    assert now.backlash == pytest.approx(0.5) and now.loss is None
