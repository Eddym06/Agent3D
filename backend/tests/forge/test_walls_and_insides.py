"""Paredes demasiado finas, caras de dentro de un vaciado, muelles en el texto y una medida que se llama como un campo."""

import pytest

from agent3d.core.errors import A3DError
from agent3d.plugins.forge import engine


def part(*lines, material="petg"):
    return "\n".join(["forgedown 1", 'part "Caja" {', f"  material {material}", *(f"  {x}" for x in lines), "}"])


BOX = "c = add box [40, 30, 20] mm at [0, 0, 0]"


def thin(out):
    return [w for w in out["warnings"] if "pared de" in w]


def test_a_printed_wall_too_thin_is_said_without_asking(run):
    bad = thin(run("forge.create", source=part(BOX, "h = hollow 0.4 mm open c.top"), preview=True))
    assert len(bad) == 1 and "0,4 mm" in bad[0]
    assert not thin(run("forge.create", source=part(BOX, "h = hollow 1.2 mm open c.top"), preview=True))
    assert not thin(run("forge.create", source=part(BOX, "h = hollow 0.4 mm open c.top", material="steel"), preview=True))
    ruled = run("forge.create", source=part(BOX, "h = hollow 0.4 mm open c.top", 'must wall >= 0.4 mm "es una lámina"'), preview=True)
    assert not thin(ruled) and ruled["checks_ok"]


def test_the_tip_of_a_letter_is_not_a_thin_wall(run):
    assert not thin(run("forge.create", source=part("c = add box [60, 20, 3] mm at [0, 0, 0]", 't = cut text "A3D" size 7 mm h 0.6 mm on c.top'), preview=True))


@pytest.mark.parametrize(("steps", "wall"), [
    ((BOX, "h = hollow 1.5 mm open c.top"), 1.5),
    (("c = add cylinder d 24 mm h 30 mm at [0, 0, 0]", "a = hole 21.6 mm on c.end"), 1.2),
    (("c = add sphere d 30 mm at [0, 0, 0]", "h = hollow 1.2 mm"), 1.2)])
def test_must_wall_measures_the_real_wall_also_when_round(steps, wall):
    r = engine.make(part(*steps, f"must wall >= {wall} mm", f"must wall >= {wall + 0.02} mm"))
    assert [c["ok"] for c in r.checks] == [True, False]
    assert r.checks[0]["value"] == f"{wall} mm"


def test_in_an_assembly_the_warning_names_the_piece_and_the_rule_takes_the_thinnest(run):
    source = f'''forgedown 1
assembly "Dos" {{
  material petg
  must wall >= 1 mm "todas"
  piece a "Gruesa" {{ {BOX} }}
  piece b "Fina" {{
    {BOX}
    h = hollow 0.5 mm open c.top
  }}
  place a at [0, 0, 0]
  place b at [60, 0, 0] mm
}}'''
    out = run("forge.create", source=source, preview=True)
    assert out["checks"][0]["value"] == "0.5 mm" and not out["checks_ok"]
    free = thin(run("forge.create", source=source.replace('  must wall >= 1 mm "todas"\n', ""), preview=True))
    assert len(free) == 1 and "«Fina»" in free[0] and "Gruesa" not in free[0]


def test_the_inside_of_a_hollow_is_named_like_the_outside():
    solid = engine.make(part(BOX, "h = hollow 2 mm open c.top"))
    names = solid.body.labels("h")
    assert {"new", "bottom", "left", "right", "front", "back"} <= set(names) and "top" not in names
    floor = solid.body.find("h", "bottom")[0].faces[0]
    assert tuple(floor.center())[2] == pytest.approx(2, abs=1e-6)
    drilled = engine.make(part(BOX, "h = hollow 2 mm open c.top", "p = hole 3 mm on h.bottom at [5, 0] mm", "q = hole 3 mm on h.left"))
    assert drilled.body.volume == pytest.approx(solid.body.volume - 2 * 2 * 3.14159265 * 1.5**2, rel=1e-5)


def test_the_inside_follows_a_change_of_wall_and_a_round_piece():
    r = engine.make(part("c = add cylinder d 30 mm h 20 mm at [0, 0, 0]", "h = hollow 3 mm open c.end", "p = hole 4 mm on h.start"))
    assert r.body.find("h", "side")[0].faces[0].radius == pytest.approx(12)
    assert r.body.find("h", "start")


def test_when_two_steps_share_a_name_the_inside_says_which():
    steps = (BOX, "d = add box [10, 10, 10] mm on c.right", "h = hollow 2 mm open c.top")
    assert engine.make(part(*steps, "p = hole 3 mm on h.c.bottom")).body.volume > 0
    with pytest.raises(A3DError) as e:
        engine.make(part(*steps, "p = hole 3 mm on h.bottom"))
    assert "c.bottom" in e.value.hint


def test_a_measure_named_like_a_field_is_explained():
    with pytest.raises(A3DError) as e:
        engine.make(part("param d = 5 mm", BOX, "p = hole d on c.top"))
    assert "tu medida se llama igual" in e.value.message and "hole d d on" in e.value.hint
    assert engine.make(part("param d = 5 mm", BOX, "p = hole d d on c.top")).body.volume < 24000


CART = '''forgedown 1
assembly "Gatillo" {{
  material petg
  piece base "Base" {{ c = add box [60, 20, 10] mm at [0, 0, 0] }}
  piece carro "Carro" {{ c = add box [10, 10, 10] mm at [0, 0, 0] }}
  place base at [0, 0, 0]
  place carro at [0, 0, 10] mm
  joint j = {joint}
}}'''
SLIDE = "slider base carro axis x at [0, 0, 10] mm limits 0 mm to 10 mm "
TURN = "revolute base carro axis z at [0, 0, 10] mm limits 0 deg to 30 deg "


@pytest.mark.parametrize(("joint", "want"), [
    (SLIDE + "spring 0.5 N/mm rest -8 mm", {"stiffness": 0.5, "rest": -8}),
    (SLIDE + "spring 2 N/mm", {"stiffness": 2, "rest": 0}),
    (TURN + "spring 0.01 Nm/deg rest -20 deg", {"stiffness": 0.01, "rest": -20})])
def test_a_spring_written_in_the_design_reaches_the_joint(rt, run, joint, want):
    out = run("forge.create", source=CART.format(joint=joint))
    assert out["joints"][0]["spring"] == pytest.approx(want)
    (j,) = rt.project.document.joints.values()
    assert j.spring.model_dump() == pytest.approx(want)


@pytest.mark.parametrize("joint", [SLIDE + "spring 0.5 Nm/deg", TURN + "spring 0.5 N/mm", SLIDE + "spring 0 N/mm", SLIDE + "spring", SLIDE + "spring 1 N/mm rest",
                                   SLIDE + "spring 1 N/mm rest 3 deg", "fixed base carro spring 1 N/mm"])
def test_a_spring_that_cannot_be(joint):
    with pytest.raises(A3DError) as e:
        engine.make(CART.format(joint=joint))
    assert e.value.hint


def test_a_spring_or_motor_erased_from_the_design_leaves_the_joint_but_one_put_by_hand_stays(rt, run):
    motor = "motor force 20 N speed 30 mm/s "
    out = run("forge.create", source=CART.format(joint=SLIDE + motor + "spring 0.5 N/mm rest -8 mm"))
    joint = lambda: next(iter(rt.project.document.joints.values()))  # noqa: E731
    assert joint().spring and joint().motor
    run("forge.edit", part=out["parts"][0], source=CART.format(joint=SLIDE))
    assert joint().spring is None and joint().motor is None
    run("joints.update", joint=joint().id, spring={"stiffness": 2})
    run("forge.edit", part=out["parts"][0], source=CART.format(joint=SLIDE.replace("10 mm ", "12 mm ")))
    assert joint().limits.upper == 12 and joint().spring.stiffness == 2


@pytest.mark.parametrize(("printer", "warns"), [("Bambu Lab A1 0.2 nozzle", False), ("Bambu Lab A1 0.4 nozzle", False), ("Bambu Lab A1 0.6 nozzle", True)])
def test_the_warning_follows_the_nozzle_of_the_printer(rt, run, printer, warns):
    rt.edit("Impresora", lambda doc: doc.ext.update(print={"recipe": {"printer": printer}}))
    bad = thin(run("forge.create", source=part(BOX, "h = hollow 1 mm open c.top"), preview=True))
    assert bool(bad) == warns and (not warns or "1,2 mm" in bad[0] and "0,6" in bad[0])
