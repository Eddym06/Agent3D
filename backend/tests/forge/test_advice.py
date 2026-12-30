"""Lo que un conjunto dice sin que se lo pregunten: par que aguantan sus dientes, roces con rodamientos, de qué es lo comprado y dónde se cortan dos piezas."""

import pytest

from agent3d.core.errors import A3DError
from agent3d.plugins.forge import engine, helping

BOX = """forgedown 1
assembly "Eje" {{
  material petg
  piece base "Base" {{
    b = add box [40, 40, 10] at [0, 0, 0]
    asiento = cut cylinder d 22.2 mm h 7 mm at [0, 0, 3]
    paso = cut cylinder d 14 mm h 5 mm at [0, 0, -1]
  }}
  piece rod "Rodamiento 608" {{
    supply buy
    weighs 12 g
    c = add cylinder d 22 mm h 7 mm at [0, 0, 0]
    q = cut cylinder d 8 mm h 9 mm at [0, 0, -1]
  }}
  piece eje "Rueda" {{
    e = add cylinder d 7.9 mm h 12 mm at [0, 0, 0]
    {step}
    r = add cylinder d 30 mm h 8 mm at [0, 0, {high}]
  }}
  place base at [0, 0, 0]
  place rod at [0, 0, 3]
  place eje at [0, 0, 0]
  joint f = fixed base rod
  joint g = revolute base eje on eje.e.side
}}"""


def test_a_wheel_against_the_outer_race_is_noticed_and_a_shoulder_fixes_it(run):
    bare = run("forge.create", source=BOX.format(step="", high=10.3), preview=True)
    assert any("aro de dentro" in w and "Ø12,2" in w for w in bare["warnings"])
    good = run("forge.create", source=BOX.format(step="s = add cylinder d 12 mm h 1 mm at [0, 0, 10.1]", high=11), preview=True)
    assert not any("aro de dentro" in w for w in good["warnings"])


def test_a_bought_bearing_is_not_made_of_the_printed_plastic_and_keeps_its_weight(rt, run):
    made = run("forge.create", source=BOX.format(step="", high=10.3))
    part = next(p for p in rt.project.document.parts.values() if p.name.startswith("Rodamiento"))
    assert part.material == "steel"
    grams = lambda: run("parts.inspect", parts=[part.id])["parts"][0]["mass"] * 1000  # noqa: E731
    assert grams() == pytest.approx(12, rel=1e-3)
    out = run("parts.set_material", parts=[part.id], material="brass")
    assert grams() == pytest.approx(12, rel=1e-3) and out["weight_kept"] == [part.name]
    assert made["parts"]


GEARS = """forgedown 1
assembly "Caja" {{
  material petg
  piece base "Base" {{
    b = add box [60, 20, 4] at [20, 0, -10]
    p = add cylinder d 5 mm h 6 mm at [[0, 0, -6], [45, 0, -6]]
  }}
  piece a "A" {{ r = add gear module 1.25 mm teeth 18 h 10 mm gap 0.1 mm bore 5.4 mm at [0, 0, 0.2] }}
  piece b "B" {{ r = add gear module 1.25 mm teeth 54 h 10 mm gap 0.1 mm bore 5.4 mm at [0, 0, 0.2] }}
  place base at [0, 0, 0]
  place a at [0, 0, 0]
  mesh m = a.r b.r
  joint ga = revolute base a on a.r.bore {motor}
  joint gb = revolute base b on b.r.bore
  couple k = gear ga a.r gb b.r
}}"""


def test_the_torque_the_teeth_hold_comes_with_the_design(run):
    out = run("forge.create", source=GEARS.format(motor=""), preview=True)["teeth"]
    # A mano: 50 MPa · 10 mm · 1,25 mm · 0,309 / 1,5 = 129 N, por 11,25 mm de radio
    assert out["input_holds_Nm"] == pytest.approx(1.45, rel=0.12)
    assert out["output_holds_Nm"] == pytest.approx(3 * out["input_holds_Nm"], rel=0.05)
    assert "warning" not in out
    strong = run("forge.create", source=GEARS.format(motor="motor torque 5 Nm speed 60 deg/s"), preview=True)["teeth"]
    assert "se rompen" in strong["warning"]


def test_two_pieces_that_cut_each_other_say_where_and_an_insert_says_how():
    text = """forgedown 1
assembly "X" {{
  material petg
  piece a "A" {{ b = add box [20, 20, 12] at [0, 0, 0]
    i = hole M3 insert on b.end at [0, 0] }}
  piece i "I" {{ {what} }}
  place a at [0, 0, 0]
  place i at [0, 0, {z}]
}}"""
    with pytest.raises(A3DError) as seen:
        engine.make(text.format(what="c = add cylinder d 8 mm h 4 mm at [5, 5, 0]", z=10))
    assert "alrededor de [" in seen.value.message
    with pytest.raises(A3DError) as seen:
        engine.make(text.format(what="supply buy\n i = add insert M3 at [0, 0, 0]", z=2))
    assert "cara de arriba" in str(seen.value.hint)
    engine.make(text.format(what="supply buy\n i = add insert M3 at [0, 0, 0]", z=12))


def test_lists_and_options_may_leave_out_the_unit():
    out = engine.make('forgedown 1\npart "P" {\n  param m = 1.25 mm of [1.1, 1.25, 1.5] "M"\n  b = add box [40, 30, 10] at [[0, 0, 0], [40, 0, -5]]\n  c = cut cylinder d 4 * m h 20 mm at [0, 0, -1]\n}')
    size = out.body.shape.bounding_box().size
    assert (size.X, size.Y, size.Z) == pytest.approx((80, 30, 15))
    with pytest.raises(A3DError, match="falta la unidad"):  # Una cuenta que se queda sin unidad sigue siendo un error
        engine.make('forgedown 1\npart "P" {\n  b = add box [40 mm / 2 mm, 30 mm, 10 mm] at [0, 0, 0]\n}')


def test_the_help_gives_the_numbers_that_had_to_be_guessed():
    assert "insert 4, hondo 6,7" in helping.topic("hole") and "PARED DE UN CILINDRO" in helping.topic("hole")
    assert "transversal" in helping.topic("gear")


def test_the_rules_of_an_assembly_may_go_last():
    out = engine.make('forgedown 1\nassembly "X" {\n  param l = 20 mm\n  piece a "A" { b = add box [l, 20 mm, 5 mm] at [0, 0, 0] }\n  piece c "C" { b = add box [l, 20 mm, 5 mm] at [0, 0, 0] }\n  place a at [0, 0, 0]\n  place c at [0, 0, 9 mm]\n  must l < 30 mm "Cabe"\n}')
    assert [c["ok"] for c in out.checks] == [True]
