"""Conjuntos en ForgeDown: piezas con medidas comunes, colocación, uniones y encajes."""

from __future__ import annotations

import math
import pathlib

import pytest

from agent3d.core.errors import A3DError
from agent3d.plugins.forge import engine, with_params
from agent3d.plugins.forge.body import Body, combine, moved

ROOT = pathlib.Path(__file__).parents[3]
PI = math.pi


def make(body: str, params=None, **more):
    return engine.make_assembly(f'forgedown 1\nassembly "Prueba" {{\n{body}\n}}', params, **more)


def make_part(body: str, params=None):
    return engine.make(f'forgedown 1\npart "Prueba" {{\n{body}\n}}', params)


def fails(body: str, **more) -> A3DError:
    with pytest.raises(A3DError) as e:
        make(body, **more)
    return e.value


def overlap_volume(a, b) -> float:
    """Cuánto se mete una pieza en otra, medido aparte del motor."""
    wa, wb = moved(a.body, engine.transform(a.matrix)), moved(b.body, engine.transform(b.matrix))
    got = combine("keep", Body(wa.shape), Body(wb.shape))
    return 0.0 if got is None or got.shape is None else got.volume


def test_pieces_and_fit_against_hand_counts():
    source = '''param eje = 6 mm in 4..10
  param holgura = 0.5 mm in 0.1..1
  piece eje "Eje" {
    cuerpo = add cylinder d eje h 30 mm at [0, 0, 0]
  }
  piece soporte "Soporte" {
    bloque = add box [20, 20, 10] mm at [0, 0, 0]
    agujero = cut cylinder d eje + 2*holgura h 12 mm at [0, 0, -1 mm]
  }
  place eje at [0, 0, 0]
  place soporte on axis eje.cuerpo.side
  fit giro = eje.cuerpo.side in soporte.agujero.side kind turn clearance holgura
'''
    out = make(source)
    shaft, support = out.pieces
    assert shaft.body.volume == pytest.approx(PI * 3**2 * 30)
    assert support.body.volume == pytest.approx(20 * 20 * 10 - PI * 3.5**2 * 10)
    assert out.fits[0].actual_clearance == pytest.approx(0.5)
    assert out.fits[0].clearance == pytest.approx(0.5)
    assert (out.fits[0].shaft_piece, out.fits[0].hole_piece) == ("eje", "soporte")
    assert overlap_volume(shaft, support) == pytest.approx(0, abs=1e-4)


def test_changing_the_common_axis_changes_every_hole_and_keeps_names():
    source = (ROOT / "examples/forgedown/bisagra_tres.forge").read_text(encoding="utf-8")
    before, after = engine.make_assembly(source), engine.make_assembly(source, {"eje": 8})
    for out in (before, after):
        assert sorted(p.name for p in out.pieces) == ["hoja_der", "hoja_izq", "pasador"]
        assert all(f.actual_clearance == pytest.approx(0.25) for f in out.fits)
        for a, b in ((0, 1), (0, 2), (1, 2)):
            assert overlap_volume(out.pieces[a], out.pieces[b]) == pytest.approx(0, abs=1e-4), "las piezas no se cortan"
        for piece in out.pieces:
            assert piece.settings.get("material") == "pla"
    shaft_before, shaft_after = before.pieces[2], after.pieces[2]
    assert shaft_before.body.volume == pytest.approx(PI * 2.5**2 * 60)
    assert shaft_after.body.volume == pytest.approx(PI * 4**2 * 60)
    for piece in (before.pieces[0], after.pieces[0]):
        assert piece.body.find("rulo", "side") and piece.body.find("taladro", "side"), "los nombres no se pierden al cambiar el eje"
        assert piece.body.labels("taladro") == ["side", "sides"]
    assert before.pieces[0].body.find("taladro", "side")[0].faces[0].radius == pytest.approx(2.75)
    assert after.pieces[0].body.find("taladro", "side")[0].faces[0].radius == pytest.approx(4.25)
    assert [j.limits for j in after.joints] == [(-90.0, 90.0), (-90.0, 90.0)]
    assert after.pieces[1].matrix[:3, 3] == pytest.approx([30.25, 0, 0])


def test_shaft_with_two_supports_has_its_place_and_unions():
    source = (ROOT / "examples/forgedown/eje_soportes.forge").read_text(encoding="utf-8")
    out = engine.make_assembly(source, {"eje": 12, "holgura": 0.4})
    shaft, left, right = out.pieces
    assert shaft.body.volume == pytest.approx(PI * 6**2 * 90)
    assert left.body.volume == pytest.approx(24 * 24 * 16 - PI * 6.4**2 * 16)
    assert right.body.volume == pytest.approx(left.body.volume)
    assert left.matrix[:3, 3] == pytest.approx([0, 0, 0])
    assert right.matrix[:3, 3] == pytest.approx([0, 0, 74])
    assert all(f.actual_clearance == pytest.approx(0.4) for f in out.fits)
    assert all(f.hole_radius == pytest.approx(6.4) for f in out.fits)
    frame = next(j for j in out.joints if j.type == "fixed")
    slide = next(j for j in out.joints if j.type == "slider")
    assert (frame.parent, frame.child) == ("soporte_izq", "soporte_der")
    assert slide.origin == pytest.approx((0, 0, 0)) and slide.axis == pytest.approx((0, 0, 1)) and slide.limits == (0, 15)
    for a, b in ((0, 1), (0, 2), (1, 2)):
        assert overlap_volume(out.pieces[a], out.pieces[b]) == pytest.approx(0, abs=1e-4)
    box = out.body.shape.bounding_box()
    assert (box.max.X - box.min.X, box.max.Y - box.min.Y, box.max.Z - box.min.Z) == pytest.approx((24, 24, 90))


def test_placement_on_a_face_keeps_orientation_and_size():
    source = '''piece base "Base" {
    pie = add box [40, 30, 10] mm at [0, 0, 0]
  }
  piece torre "Torre" {
    pie = add box [10, 6, 8] mm at [0, 0, 0]
  }
  place base at [0, 0, 0]
  place torre on base.pie.top at [5 mm, -4 mm] turn 90 deg
'''
    out = make(source)
    tower = out.pieces[1]
    box = moved(tower.body, engine.transform(tower.matrix)).shape.bounding_box()
    assert [box.min.X, box.max.X, box.min.Y, box.max.Y, box.min.Z, box.max.Z] == pytest.approx([2, 8, -9, 1, 10, 18])
    assert tower.matrix[:3, 3] == pytest.approx([5, -4, 10])
    assert out.body.shape.bounding_box().min.Z == pytest.approx(0)
    # Lejos del origen, la misma pieza sale en su sitio.
    far = make(source.replace("place base at [0, 0, 0]", "place base at [1000 mm, 500 mm, -200 mm]"))
    box = moved(far.pieces[1].body, engine.transform(far.pieces[1].matrix)).shape.bounding_box()
    assert [box.min.X, box.max.X, box.min.Y, box.max.Y, box.min.Z, box.max.Z] == pytest.approx([1002, 1008, 491, 501, -190, -182])


def test_axis_placement_with_flip_runs_the_other_way():
    source = '''piece guia "Guía" {
    c = add cylinder d 10 mm h 20 mm at [0, 0, 0]
  }
  piece tapon "Tapón" {
    c = add cylinder d 4 mm h 5 mm at [0, 0, 0]
  }
  place guia at [0, 0, 0] dir x
  place tapon on axis guia.c.side at [25 mm, 0, 0] flip
'''
    out = make(source)
    tapon = out.pieces[1]
    assert tapon.matrix[:3, 3] == pytest.approx([25, 0, 0])
    box = moved(tapon.body, engine.transform(tapon.matrix)).shape.bounding_box()
    assert [box.min.X, box.max.X] == pytest.approx([20, 25])


def test_touching_is_allowed_and_cutting_inside_is_refused():
    base = '''piece a "A" {
    p = add box [10, 10, 10] mm at [0, 0, 0]
  }
  piece b "B" {
    p = add box [10, 10, 10] mm at [0, 0, 0]
  }
  place a at [0, 0, 0]
  place b at [@x@, 0, 0]
'''
    assert make(base.replace("@x@", "10 mm")).pieces[1].matrix[:3, 3] == pytest.approx([10, 0, 0])
    e = fails(base.replace("@x@", "9 mm"))
    assert "se cortan" in e.message and "«a»" in e.message and "«b»" in e.message and "100" in e.message


def test_pieces_of_the_assembly_cannot_overlap_or_be_left_unplaced():
    assert "le falta su place" in fails('''piece a "A" {
    p = add box [5, 5, 5] mm at [0, 0, 0]
  }
  piece b "B" {
    p = add box [5, 5, 5] mm at [0, 0, 0]
  }
  place a at [0, 0, 0]
''').message
    assert "ya está colocada" in fails('''piece a "A" {
    p = add box [5, 5, 5] mm at [0, 0, 0]
  }
  piece b "B" {
    p = add box [5, 5, 5] mm at [0, 0, 0]
  }
  place a at [0, 0, 0]
  place a at [10 mm, 0, 0]
  place b at [20 mm, 0, 0]
''').message
    assert "coloca antes" in fails('''piece a "A" {
    p = add box [5, 5, 5] mm at [0, 0, 0]
  }
  piece b "B" {
    p = add box [5, 5, 5] mm at [0, 0, 0]
  }
  place a on b.p.top
  place b at [0, 0, 0]
''').message
    assert "de sí misma" in fails('''piece a "A" {
    p = add box [5, 5, 5] mm at [0, 0, 0]
  }
  piece b "B" {
    p = add box [5, 5, 5] mm at [0, 0, 0]
  }
  place a on a.p.top
  place b at [20 mm, 0, 0]
''').message
    assert "es un eje, no una cara plana" in fails('''piece a "A" {
    p = add cylinder d 10 mm h 10 mm at [0, 0, 0]
  }
  piece b "B" {
    p = add box [5, 5, 5] mm at [0, 0, 0]
  }
  place a at [0, 0, 0]
  place b on a.p.side
''').message
    assert "lleva «on» y «dir»" in fails('''piece a "A" {
    p = add box [5, 5, 5] mm at [0, 0, 0]
  }
  piece b "B" {
    p = add box [5, 5, 5] mm at [0, 0, 0]
  }
  place a at [0, 0, 0]
  place b on a.p.top dir x
''').message


def test_fits_refuse_interference_misalignment_and_wrong_clearance():
    base = '''param eje = 8 mm
  param holgura = 0.2 mm
  piece eje "Eje" {
    cuerpo = add cylinder d eje h 30 mm at [0, 0, 0]
  }
  piece soporte "Soporte" {
    bloque = add box [20, 20, 10] mm at [0, 0, 0]
    agujero = cut cylinder d eje + 2*holgura h 12 mm at [0, 0, -1 mm]
  }
  place eje at [0, 0, 0]
  place soporte @where@
  fit encaje = eje.cuerpo.side in soporte.agujero.side kind slide clearance @clearance@
'''
    good = base.replace("@where@", "on axis eje.cuerpo.side").replace("@clearance@", "holgura")
    assert make(good).fits[0].actual_clearance == pytest.approx(0.2)
    assert "el encaje declara 0.5 mm" in fails(base.replace("@where@", "on axis eje.cuerpo.side").replace("@clearance@", "0.5 mm")).message
    assert "no puede ser negativa" in fails(base.replace("@where@", "on axis eje.cuerpo.side").replace("@clearance@", "-0.1 mm")).message
    assert "no vale" in fails(good.replace("kind slide", "kind glue")).message
    assert "no comparten eje" in fails(base.replace("@where@", "at [15 mm, 0, 0]").replace("@clearance@", "0.2 mm")).message
    assert "no están alineados" in fails(base.replace("@where@", "at [30 mm, 0, 0] dir y").replace("@clearance@", "0.2 mm")).message
    wrong = good.replace("eje.cuerpo.side in soporte.agujero.side", "eje.cuerpo.start in soporte.agujero.side")
    assert "caras cilíndricas" in fails(wrong).message
    same = good.replace("eje.cuerpo.side in soporte.agujero.side", "eje.cuerpo.side in eje.cuerpo.side")
    assert "dos piezas distintas" in fails(same).message
    wide = good.replace("d eje + 2*holgura", "d eje + 2*holgura + 2 mm")
    assert "mide" in fails(wide).message and "1.2 mm" in fails(wide).message
    small = good.replace("d eje + 2*holgura", "d eje - 1 mm")
    # El agujero es menor que el eje: o se niega el encaje o se niega que las piezas se corten.
    e = fails(small)
    assert "no cabe en el agujero" in e.message or "se cortan" in e.message


def test_joints_refuse_what_cannot_move():
    base = '''piece a "A" {
    p = add box [10, 10, 10] mm at [0, 0, 0]
  }
  piece b "B" {
    q = add box [10, 10, 10] mm at [0, 0, 0]
  }
  piece c "C" {
    r = add box [5, 5, 5] mm at [0, 0, 0]
  }
  place a at [0, 0, 0]
  place b at [20 mm, 0, 0]
  place c at [40 mm, 0, 0]
  @joint@
'''
    assert make(base.replace("@joint@", "joint f = fixed a b")).joints[0].type == "fixed"
    assert "no admite topes" in fails(base.replace("@joint@", "joint f = fixed a b limits 0 mm to 5 mm")).message
    assert "tope de abajo" in fails(base.replace("@joint@", "joint g = slider a b axis x at [0, 0, 0] limits 5 mm to 1 mm")).message
    assert "necesita su eje" in fails(base.replace("@joint@", "joint g = revolute a b limits 0 deg to 90 deg")).message
    assert "no es de" in fails(base.replace("@joint@", "joint g = revolute a b on c.r.side[0] limits 0 deg to 90 deg")).message
    assert "no vale" in fails(base.replace("@joint@", "joint g = pegada a b")).message
    assert "dos piezas distintas" in fails(base.replace("@joint@", "joint g = fixed a a")).message
    ok = make(base.replace("@joint@", "joint g = slider a b axis x at [0, 0, 0] limits 0 mm to 5 mm"))
    assert ok.joints[0].origin == pytest.approx((0, 0, 0)) and ok.joints[0].axis == pytest.approx((1, 0, 0)) and ok.joints[0].limits == (0, 5)
    assert "falta «at»" in fails(base.replace("@joint@", "joint g = slider a b axis x limits 0 mm to 5 mm")).message


def test_the_assembly_language_refuses_bad_grammar_early():
    assert "va después de las piezas" in fails('''place a at [0, 0, 0]
  piece a "A" {
    p = add box [5, 5, 5] mm at [0, 0, 0]
  }
  piece b "B" {
    p = add box [5, 5, 5] mm at [0, 0, 0]
  }
''').message
    assert "van arriba" in fails('''piece a "A" {
    p = add box [5, 5, 5] mm at [0, 0, 0]
  }
  piece b "B" {
    p = add box [5, 5, 5] mm at [0, 0, 0]
  }
  param x = 5 mm
''').message
    assert "al menos dos piezas" in fails('''piece a "A" {
    p = add box [5, 5, 5] mm at [0, 0, 0]
  }
  place a at [0, 0, 0]
''').message
    assert "ya existe" in fails('''piece a "A" {
    p = add box [5, 5, 5] mm at [0, 0, 0]
  }
  piece a "B" {
    p = add box [5, 5, 5] mm at [0, 0, 0]
  }
''').message
    assert "solo vale dentro de un bloque assembly" in pytest.raises(A3DError, make_part, "place x on y").value.message
    assert engine.make_assembly.__name__ == "make_assembly" and pytest.raises(A3DError, engine.make_assembly, 'forgedown 1\npart "x" {\n b = add box [1,1,1] mm at [0,0,0]\n}').value.code == "not_assembly"


def test_old_parts_can_still_name_steps_place_joint_fit_and_piece():
    source = '''param piece = 10 mm
place = add box [piece, piece, 2 mm] at [0, 0, 0]
joint = add box [piece, piece, 3 mm] on place.top
fit = cut cylinder d 2 mm h 2 mm on joint.top
'''
    out = make_part(source)
    assert out.body.volume == pytest.approx(10 * 10 * 2 + 10 * 10 * 3 - PI * 1**2 * 2)
    assert out.params[0]["name"] == "piece"


def test_samples_hold_their_ranges_and_never_overlap():
    for name in ("bisagra_tres", "eje_soportes"):
        source = (ROOT / f"examples/forgedown/{name}.forge").read_text(encoding="utf-8")
        first = engine.make_assembly(source)
        cases = [(x["name"], v) for x in first.params for v in (x.get("options") or (x["min"], x["max"]))]
        for key, value in cases:
            out = engine.make_assembly(with_params(source, {key: value}), density=lambda _: 1270)
            for fit in out.fits:
                assert fit.actual_clearance == pytest.approx(fit.clearance, abs=1e-6)
            for i in range(len(out.pieces)):
                for j in range(i + 1, len(out.pieces)):
                    assert overlap_volume(out.pieces[i], out.pieces[j]) == pytest.approx(0, abs=1e-4), (name, key, value)
    assert True


def test_common_settings_and_piece_checks():
    source = '''material pla
  param a = 10 mm in 5..20
  must volume < 3000 mm3 "cabe"
  piece p "P" {
    c = add box [a, a, a] mm at [0, 0, 0]
    must volume > 100 mm3
  }
  piece q "Q" {
    material petg
    c = add box [a, a, a] mm at [0, 0, 0]
  }
  place p at [0, 0, 0]
  place q at [30 mm, 0, 0]
'''
    out = make(source, density=lambda _: 1000)
    assert out.pieces[0].settings == {"material": "pla"} and out.pieces[1].settings == {"material": "petg"}
    assert out.pieces[0].checks[0]["ok"] and out.checks[0]["ok"]
    assert out.checks[0]["why"] == "cabe"


HOLED = '''forgedown 1
assembly "Placa y eje" {
  piece placa { b = add box [30, 30, 10] mm at [0, 0, 0]
    t = cut cylinder d 6.4 mm h 12 mm at [0, 0, -1] mm }
  piece eje { c = add cylinder d 6 mm h 30 mm at [0, 0, 0] }
  place placa at [0, 0, 0]
  place eje on axis placa.t.side %s
  %s
}'''


def test_a_piece_on_a_hole_starts_where_the_hole_does():
    """El corte asoma 1 mm por debajo de la placa; la pieza empieza en la cara, no en el corte."""
    assert engine.make_assembly(HOLED % ("", "")).pieces[1].matrix[2, 3] == pytest.approx(0)
    down = engine.make_assembly(HOLED % ("flip", "")).pieces[1].matrix
    assert down[2, 3] == pytest.approx(10) and down[2, 2] == pytest.approx(-1)


def test_two_pieces_take_one_joint():
    with pytest.raises(A3DError) as e:
        engine.make_assembly(HOLED % ("", "joint a = fixed placa eje\n  joint b = revolute eje placa on eje.c.side"))
    assert "ya están unidas por «a»" in e.value.message


def test_a_piece_buried_in_another_is_a_clash_even_if_their_skins_are_far():
    """Las mallas se usan para descartar parejas separadas: enterrada del todo, ninguna superficie se toca y aun así se cortan."""
    def nest(cavity: str) -> str:
        return f'''forgedown 1
assembly "x" {{
  piece bola "Bola" {{ c = add sphere d 10 mm at [0, 0, 0] }}
  piece caja "Caja" {{
    c = add box [60, 60, 60] mm at [0, 0, -30] mm
    {cavity}
  }}
  place bola at [0, 0, 0]
  place caja at [0, 0, 0]
}}'''
    assert "se cortan" in caught(nest(""))
    assert engine.make_assembly(nest("h = cut sphere d 30 mm at [0, 0, 0]")).pieces, "dentro de un hueco, sin tocarlo, no se cortan"


def caught(source: str) -> str:
    with pytest.raises(A3DError) as error:
        engine.make_assembly(source)
    return error.value.message


FORK = '''piece horquilla "Horquilla" {{
  base = add box [30, 20, 4] mm at [0, 0, 0] mm
  a = add box [4, 20, 20] mm at [-10, 0, 4] mm
  b = add box [4, 20, 20] mm at [10, 0, 4] mm
  taladro = cut cylinder d 6 mm h 60 mm at [-30, 0, 14] mm dir x
}}
piece pasador "Pasador" {{
  barra = add cylinder d {d} mm h 30 mm at [0, 0, 0] mm
}}
place horquilla at [0, 0, 0] mm
place pasador on axis horquilla.taladro.side lift {lift}
fit giro = pasador.barra.side in horquilla.taladro.side kind turn clearance {gap} mm'''


def test_one_drill_through_two_ears_is_one_axis():
    """Un taladro que cruza las dos orejas deja dos caras: para el eje y el encaje son la misma."""
    out = make(FORK.format(d=5.8, lift="-3 mm", gap=0.1))
    _, pin = out.pieces
    lo = [(pin.matrix @ [0, 0, z, 1])[0] for z in (0, 30)]
    assert min(lo) == pytest.approx(-15) and max(lo) == pytest.approx(15), "se mide desde donde empieza la primera oreja"
    error = fails(FORK.format(d=5.8, lift="0 mm", gap=0.1).replace("on axis horquilla.taladro.side", "on horquilla.base.sides"))
    text = str(error.details) + str(error.hint)
    assert "side[0]" not in text and "face near" in text, "no aconseja una cara que no existe"
