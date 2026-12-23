"""Agarres: dónde llega la mano, con qué abertura y qué toca cada dedo. Piezas de medida conocida."""

from __future__ import annotations

import numpy as np
import pytest
from build123d import Box, Cylinder, Pos

from agent3d.core.bus import registry
from agent3d.core.models import Part, Pose
from agent3d.plugins.hands import plan as planner


@pytest.fixture
def add(rt):
    def _add(pid, shape, pos=(0, 0, 0)):
        g = rt.project.geometry.add(shape, pid)

        def edit(doc):
            doc.geometries[g.id] = g
            pose = Pose(position=pos)
            doc.parts[pid] = Part(id=pid, name=pid, geometry=g.id, pose=pose, home=pose.model_copy())

        rt.edit("prueba", edit)

    return _add


def contacts(hand):
    return {c["digit"]: (np.array(c["point"]), np.array(c["normal"])) for c in hand["contacts"]}


def test_pinches_a_small_block_across_its_thin_side(run, add):
    add("p_bed", Box(300, 300, 10), (0, 0, -5))
    add("p_key", Box(40, 12, 30), (0, 0, 15))
    step = run("steps.create", title="Chaveta", parts=["p_key"], path=[{"position": [0, 0, 60]}], gesture="pinch")["step"]
    out = run("hands.plan", step=step)
    (hand,) = out["hands"]["p_key"]
    assert hand["style"] == "pinch" and hand["width_mm"] == pytest.approx(12, abs=0.6) and not out["warnings"]
    touch = contacts(hand)
    assert set(touch) == {"thumb", "index"}
    # Cada yema en una cara opuesta, por fuera y a la altura de arriba.
    assert abs(touch["thumb"][0][1] - touch["index"][0][1]) == pytest.approx(12, abs=0.1)
    for point, normal in touch.values():
        assert abs(point[1]) == pytest.approx(6, abs=0.05) and normal[1] * point[1] > 0 and point[2] > 15
    assert np.array(hand["approach"])[2] < 0.1  # Nunca desde debajo de la mesa.
    assert "guiada" in out["note"]


def test_long_parts_need_two_hands(run, add):
    add("p_beam", Box(220, 60, 20), (0, 0, 10))
    step = run("steps.create", title="Viga", parts=["p_beam"], path=[{"position": [0, 0, 80]}], gesture="grip")["step"]
    hands = run("hands.plan", step=step)["hands"]["p_beam"]
    assert [h["side"] for h in hands] == ["right", "left"] and {h["style"] for h in hands} == {"hold"}
    ends = [h["point"][0] for h in hands]
    assert ends == [pytest.approx(110, abs=0.1), pytest.approx(-110, abs=0.1)]  # La cámara mira desde −Y: la derecha, en +X.


def test_twist_holds_the_head_around_its_axis(run, add):
    add("p_plate", Box(60, 60, 10), (0, 0, 5))
    add("p_bolt", Pos(0, 0, 15) * Cylinder(6, 8) + Cylinder(3, 22))
    step = run("steps.create", title="Tornillo", parts=["p_bolt"], action="screw", path=[{"position": [0, 0, 40]}], turns=5, axis=[0, 0, 1], gesture="twist")["step"]
    (hand,) = run("hands.plan", step=step)["hands"]["p_bolt"]
    assert hand["style"] == "twist" and hand["width_mm"] == pytest.approx(12, abs=0.3)
    for point, normal in contacts(hand).values():
        assert np.hypot(*point[:2]) == pytest.approx(6, abs=0.1)
        assert normal[:2] @ point[:2] / 6 > 0.95


def test_press_pushes_from_behind(run, add):
    add("p_plate", Box(200, 200, 10), (0, 0, -5))
    add("p_cap", Cylinder(8, 12), (0, 0, 6))
    step = run("steps.create", title="Tapón", parts=["p_cap"], action="press", path=[{"position": [30, 0, 0]}], gesture="press")["step"]
    (hand,) = run("hands.plan", step=step)["hands"]["p_cap"]
    assert hand["style"] == "press" and hand["approach"][0] == pytest.approx(-1, abs=1e-6)
    assert contacts(hand)["index"][0] == pytest.approx([8, 0, 6], abs=0.1)
    wide = run("hands.plan", parts=["p_cap"], gesture="press")["hands"]["p_cap"][0]
    assert wide["approach"] == pytest.approx([0, 0, -1])  # Sin paso, se empuja hacia abajo.


def test_hands_stay_clear_of_what_is_already_there(run, add):
    """Con una pared a cada lado de X, la pinza se cierra en Y aunque X sea más estrecho."""
    add("p_floor", Box(200, 200, 4), (0, 0, -2))
    for i, x in enumerate((-24, 24)):
        add(f"p_wall{i}", Box(30, 200, 90), (x, 0, 45))
    add("p_block", Box(10, 24, 60), (0, 0, 30))
    hand = run("hands.plan", parts=["p_block"], gesture="pinch")["hands"]["p_block"][0]
    assert abs(hand["close"][1]) > 0.6 or hand["point"][2] > 50


def test_whole_assembly_gets_hands_in_every_step(run, prensa):
    for step in prensa.project.document.steps:
        out = run("hands.plan", step=step.id)
        assert set(out["hands"]) == set(step.parts) and all(out["hands"].values()), step.title
        assert 0.5 < out["scale"] <= 1


def test_reach_covers_every_style_and_interpolates():
    for style, (widths, rows) in planner._reach().items():
        assert rows.shape == (len(widths), 31, 4) and (rows[..., 3] > 3).all()
        assert planner.reach(style, 1e9) == pytest.approx(rows[-1])
    a, b = planner.reach("pinch", 2), planner.reach("pinch", 20)
    assert planner.reach("pinch", 11) == pytest.approx((a + b) / 2)


def test_tiny_assemblies_get_a_smaller_hand(run, add):
    add("p_gear", Cylinder(4, 3))
    out = run("hands.plan", parts=["p_gear"])
    assert out["scale"] < 0.1 and out["hands"]["p_gear"][0]["width_mm"] <= 8.1


def test_visibility_is_shared_and_preview_changes_nothing(rt, run, add):
    add("p_key", Box(40, 12, 30))
    assert run("hands.set_visible", visible=False) == {"visible": False}
    assert rt.project.session.ext["hands"] == {"visible": False}
    seen = []
    stop = rt.hub.listen(lambda e: seen.append(e.type))
    before = rt.project.revision
    out = run("hands.preview", part="p_key", gesture="uncap", actor="agent")
    stop()
    assert out["hands"][0]["style"] == "uncap" and rt.project.revision == before and "hands.preview" in seen


def test_errors_say_what_to_do(rt):
    res = rt.bus.execute("hands.plan", {})
    assert not res.ok and res.error["code"] == "nothing_given"
    assert rt.bus.execute("hands.plan", {"step": "s_no"}).error["code"] == "step_not_found"
    text = " ".join(registry.get(n).description for n in ("hands.plan", "hands.preview"))
    assert text.count("no agarre físico") == 2


def test_overview_of_every_step(run, prensa):
    out = run("hands.plan")
    steps = prensa.project.document.steps
    assert [r["step"] for r in out["steps"]] == [s.id for s in steps if s.parts]
    assert all((r["clash_mm"] is None) == (r["hands"] == 0) for r in out["steps"]) and any(r["clash_mm"] for r in out["steps"])
