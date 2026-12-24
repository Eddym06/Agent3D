"""Repetir piezas y subconjuntos en ForgeDown."""

from __future__ import annotations

import math
import pathlib
import statistics
import time

import numpy as np
import pytest

from agent3d.core.errors import A3DError
from agent3d.plugins.forge import engine, with_params
from agent3d.plugins.forge.body import Body, combine, moved

ROOT = pathlib.Path(__file__).parents[3]
PI = math.pi


def make(source: str, params=None, **more):
    return engine.make_assembly(source, params, **more)


def fails(source: str, **more) -> A3DError:
    with pytest.raises(A3DError) as e:
        make(source, **more)
    return e.value


def overlap_volume(a, b) -> float:
    wa, wb = moved(a.body, engine.transform(a.matrix)), moved(b.body, engine.transform(b.matrix))
    got = combine("keep", Body(wa.shape), Body(wb.shape))
    return 0.0 if got is None or got.shape is None else got.volume


def test_repeated_piece_ring_against_hand_counts_shares_geometry_and_names():
    source = '''forgedown 1
assembly "Soporte" {
  param diametro = 80 mm
  param diam = 10 mm
  param alto = 20 mm
  param radio = 25 mm
  piece base "Base" { plato = add cylinder d diametro h 5 mm at [0, 0, 0] }
  piece pata "Pata" { cuerpo = add box [diam, diam / 2, alto] at [0, 0, 0] }
  place base at [0, 0, 0]
  place pata on base.plato.top at ring(radio, 6)
  joint fija = fixed base pata[0]
}'''
    out = make(source)
    assert [p.name for p in out.pieces] == ["base", "pata[0]", "pata[1]", "pata[2]", "pata[3]", "pata[4]", "pata[5]"]
    assert out.pieces[0].body.volume == pytest.approx(PI * 40**2 * 5)
    assert len({id(p.body.shape) for p in out.pieces[1:]}) == 1, "la geometría se calcula una sola vez"
    for p in out.pieces[1:]:
        assert p.body.volume == pytest.approx(10 * 5 * 20)
        assert {"top", "bottom", "front", "back"} <= set(p.body.labels("cuerpo"))
        assert p.matrix[2, 3] == pytest.approx(5)
    assert out.pieces[1].matrix[:3, 3] == pytest.approx([25, 0, 5])
    assert out.pieces[2].matrix[:3, 3] == pytest.approx([12.5, 25 * math.sin(PI / 3), 5])
    assert out.shared == [["pata[0]", "pata[1]", "pata[2]", "pata[3]", "pata[4]", "pata[5]"]]
    assert (out.joints[0].parent, out.joints[0].child) == ("base", "pata[0]")
    assert sum(p.body.volume for p in out.pieces) == pytest.approx(PI * 40**2 * 5 + 6 * 10 * 5 * 20)
    # Cambiar una medida común rehace las seis copias y conserva sus nombres.
    big = make(source, {"diam": 12})
    assert [p.name for p in big.pieces] == [p.name for p in out.pieces]
    assert all(p.body.volume == pytest.approx(12 * 6 * 20) for p in big.pieces[1:])


def test_row_turn_list_as_and_stable_names_when_appending():
    source = '''forgedown 1
assembly "Fila" {
  let giros = [0, 30, 60] deg
  piece base "Base" { c = add box [120, 20, 4] mm at [0, 0, 0] }
  piece p "P" { c = add box [8, 2, 4] mm at [0, 0, 0] }
  place base at [0, 0, 0]
  place p on base.c.top at row([-30 mm, 0], [-10 mm, 0], 3) turn giros
}'''
    out = make(source)
    assert [p.name for p in out.pieces] == ["base", "p[0]", "p[1]", "p[2]"]
    assert [round(float(p.matrix[0, 3]), 6) for p in out.pieces[1:]] == [-30, -20, -10]
    for got, want in zip(out.pieces[1:], (0, 30, 60), strict=True):
        assert math.degrees(math.atan2(got.matrix[1, 0], got.matrix[0, 0])) == pytest.approx(want)
    # La copia asimétrica pesa lo mismo, pero su caja girada no es la misma.
    box = out.pieces[1].body.shape.bounding_box()
    assert (box.max.X - box.min.X, box.max.Y - box.min.Y) == pytest.approx((8, 2))
    # Escrita con lista de puntos es más larga, pero deja libres los nombres al añadir al final.
    listed = '''forgedown 1
assembly "Fila" {
  piece base "Base" { c = add box [120, 20, 4] mm at [0, 0, 0] }
  piece p "P" { c = add box [8, 2, 4] mm at [0, 0, 0] }
  place base at [0, 0, 0]
  place p on base.c.top at [[-30, 0], [-10, 0], [10, 0]] mm
}'''
    more = listed.replace("[-30, 0], [-10, 0], [10, 0]", "[-30, 0], [-10, 0], [10, 0], [30, 0]")
    first = make(listed)
    second = make(more)
    assert [p.name for p in first.pieces] == ["base", "p[0]", "p[1]", "p[2]"]
    assert [p.name for p in second.pieces] == ["base", "p[0]", "p[1]", "p[2]", "p[3]"]
    for a, b in zip(second.pieces[:4], first.pieces, strict=True):
        assert a.matrix[:3, 3] == pytest.approx(b.matrix[:3, 3])
    # Nombres propios con as, y colisión de nombres.
    aliased = listed.replace(
        "place p on base.c.top at [[-30, 0], [-10, 0], [10, 0]] mm",
        "place p as p_izq on base.c.top at [-30 mm, 0]\n  place p as p_der on base.c.top at [30 mm, 0]\n  joint fija = fixed base p_izq",
    )
    pa = make(aliased)
    assert [p.name for p in pa.pieces] == ["base", "p_izq", "p_der"]
    assert pa.joints[0].child == "p_izq"
    bad = listed.replace(
        "place p on base.c.top at [[-30, 0], [-10, 0], [10, 0]] mm",
        "place p as p_izq on base.c.top at [-30 mm, 0]\n  place p as p_izq on base.c.top at [30 mm, 0]",
    )
    assert "dos copias con el mismo nombre «p_izq»" in fails(bad).message


def test_asymmetric_size_units_and_orientation_not_only_volume():
    source = '''forgedown 1
assembly par "Par" {
  param largo = 20 mm in 10..40
  piece bloque "Bloque" { c = add box [largo, 6 mm, 4 mm] at [0, 0, 0] }
  piece pin "Pin" { c = add cylinder d 4 mm h 8 mm at [0, 0, 0] }
  place bloque at [0, 0, 0]
  place pin on bloque.c.top at [0, 0]
}
assembly "Orientación" {
  piece base "Base" { c = add box [30, 30, 2] mm at [0, 0, 0] }
  use p = par largo 2 cm
  place base at [0, 0, 0]
  place p at [2 cm, 2 cm, 5 mm] dir x
}'''
    out = make(source)
    assert out.pieces[0].body.shape.bounding_box().max.Z == pytest.approx(2)
    # El bloque local mide 20 × 6 × 4; con dir x, su largo local pasa a Y, fondo a Z y alto a X.
    bloque = out.pieces[1]
    box = moved(bloque.body, engine.transform(bloque.matrix)).shape.bounding_box()
    assert [box.min.X, box.max.X, box.min.Y, box.max.Y, box.min.Z, box.max.Z] == pytest.approx([20, 24, 10, 30, 2, 8])
    assert bloque.body.volume == pytest.approx(20 * 6 * 4)
    assert bloque.matrix[:3, 3] == pytest.approx([20, 20, 5])
    pin = moved(out.pieces[2].body, engine.transform(out.pieces[2].matrix)).shape.bounding_box()
    assert [pin.min.X, pin.max.X, pin.min.Y, pin.max.Y, pin.min.Z, pin.max.Z] == pytest.approx([24, 32, 18, 22, 3, 7])
    assert make(source.replace("largo 2 cm", "largo 20 mm")).pieces[1].body.volume == pytest.approx(bloque.body.volume)


def test_subassembly_keeps_names_joints_fits_faces_and_overrides():
    source = '''forgedown 1
assembly par "Par" {
  param diam = 6 mm in 4..10 "Diámetro"
  param alto = 20 mm in 12..30 "Alto"
  param holgura = 0.25 mm in 0.1..0.5 "Holgura"
  piece eje "Eje" { c = add cylinder d diam h 30 mm at [0, 0, 0] }
  piece placa "Placa" {
    b = add box [24 mm, 16 mm, alto] at [0, 0, 0]
    h = cut cylinder d diam + 2 * holgura h alto + 2 mm at [0, 0, -1 mm]
  }
  place eje at [0, 0, 0]
  place placa on axis eje.c.side
  joint giro = revolute eje placa on eje.c.side limits -90 deg to 90 deg
  fit encaje = eje.c.side in placa.h.side kind turn clearance holgura
}
assembly "Brazo" {
  param largo = 100 mm in 70..140 "Largo"
  param diametro = 6 mm in 4..10 "Diámetro"
  param alto_placa = 20 mm in 12..30 "Alto"
  param holgura = 0.25 mm in 0.1..0.5 "Holgura"
  piece brazo "Brazo" { c = add box [largo, 40 mm, 5 mm] at [0, 0, 0] }
  use par_izq = par diam diametro alto alto_placa holgura holgura
  use par_der = par diam 0.8 cm holgura holgura
  place brazo at [0, 0, 0]
  place par_izq on brazo.c.top at [-(largo / 2 - 20 mm), 0]
  place par_der on brazo.c.top at [largo / 2 - 20 mm, 0]
  joint fijo = fixed brazo par_izq.placa
}'''
    out = make(source)
    names = [p.name for p in out.pieces]
    assert names == ["brazo", "par_izq.eje", "par_izq.placa", "par_der.eje", "par_der.placa"]
    assert out.pieces[1].body.volume == pytest.approx(PI * 3**2 * 30)
    assert out.pieces[2].body.volume == pytest.approx(24 * 16 * 20 - PI * 3.25**2 * 20)
    assert out.pieces[3].body.volume == pytest.approx(PI * 4**2 * 30), "0.8 cm son 8 mm"
    assert out.pieces[4].body.volume == pytest.approx(24 * 16 * 20 - PI * 4.25**2 * 20), "el alto que no se da toma su valor por defecto"
    # Uniones y encajes internos, con su nombre prefijado, y la unión del padre.
    joints = {j.name: j for j in out.joints}
    assert set(joints) == {"par_izq.giro", "par_der.giro", "fijo"}
    assert (joints["par_izq.giro"].parent, joints["par_izq.giro"].child) == ("par_izq.eje", "par_izq.placa")
    assert joints["par_izq.giro"].limits == (-90, 90)
    assert joints["par_izq.giro"].axis == pytest.approx((0, 0, 1)) and joints["par_izq.giro"].origin == pytest.approx((-(100 / 2 - 20), 0, 5))
    assert (joints["fijo"].parent, joints["fijo"].child) == ("brazo", "par_izq.placa")
    fits = {f.name: f for f in out.fits}
    assert set(fits) == {"par_izq.encaje", "par_der.encaje"}
    assert fits["par_izq.encaje"].actual_clearance == pytest.approx(0.25)
    assert fits["par_der.encaje"].shaft_piece == "par_der.eje" and fits["par_der.encaje"].hole_piece == "par_der.placa"
    assert fits["par_izq.encaje"].origin == pytest.approx((-(100 / 2 - 20), 0, 5))
    # La cara del subconjunto se nombra con sus dos niveles.
    assert "b|top" in out.body.labels("par_izq.placa")
    for i in range(len(out.pieces)):
        for j in range(i + 1, len(out.pieces)):
            assert overlap_volume(out.pieces[i], out.pieces[j]) == pytest.approx(0, abs=1e-4)
    # Cambiar una medida del padre rehace las dos copias y conserva nombres y holguras.
    changed = make(source, {"diametro": 8, "largo": 120, "holgura": 0.4})
    assert [p.name for p in changed.pieces] == names
    assert changed.pieces[1].body.volume == pytest.approx(PI * 4**2 * 30)
    assert all(f.actual_clearance == pytest.approx(0.4) for f in changed.fits)
    assert changed.pieces[1].matrix[:3, 3] == pytest.approx([-(120 / 2 - 20), 0, 5])


def test_parent_can_place_and_join_on_a_face_inside_a_subassembly():
    source = '''forgedown 1
assembly caja "Caja" {
  piece cuerpo "Cuerpo" { c = add box [20, 16, 6] mm at [0, 0, 0] }
  piece tapa "Tapa" { c = add box [16, 12, 2] mm at [0, 0, 0] }
  place cuerpo at [0, 0, 0]
  place tapa on cuerpo.c.top at [0, 0]
}
assembly "Conjunto" {
  piece base "Base" { c = add box [60, 30, 4] mm at [0, 0, 0] }
  piece tope "Tope" { c = add cylinder d 4 mm h 4 mm at [0, 0, 0] }
  use caja1 = caja
  place base at [0, 0, 0]
  place caja1 on base.c.top at [-15 mm, 0]
  place tope on caja1.tapa.c.top at [0, 0]
  joint fija = fixed caja1.tapa tope
}'''
    out = make(source)
    assert [p.name for p in out.pieces] == ["base", "tope", "caja1.cuerpo", "caja1.tapa"]
    assert "c|top" in out.body.labels("caja1.cuerpo")
    assert out.pieces[2].matrix[:3, 3] == pytest.approx([-15, 0, 4])
    assert out.pieces[3].matrix[:3, 3] == pytest.approx([-15, 0, 10])
    tope = out.pieces[1]
    assert tope.matrix[:3, 3] == pytest.approx([-15, 0, 12])
    assert any(j.parent == "caja1.tapa" and j.child == "tope" for j in out.joints)
    for i in range(len(out.pieces)):
        for j in range(i + 1, len(out.pieces)):
            assert overlap_volume(out.pieces[i], out.pieces[j]) == pytest.approx(0, abs=1e-4)


def test_subassembly_copies_share_shape_and_repeated_copies_keep_names():
    source = '''forgedown 1
assembly par "Par" {
  piece a "A" { c = add box [10, 8, 4] mm at [0, 0, 0] }
  piece b "B" { c = add box [6, 4, 4] mm at [0, 0, 0] }
  place a at [0, 0, 0]
  place b on a.c.top at [0, 0]
}
assembly "M" {
  piece base "Base" { c = add box [120, 40, 4] mm at [0, 0, 0] }
  use p = par
  place base at [0, 0, 0]
  place p on base.c.top at [[-40, 0], [0, 0], [40, 0]] mm
}'''
    out = make(source)
    assert [p.name for p in out.pieces] == ["base", "p[0].a", "p[0].b", "p[1].a", "p[1].b", "p[2].a", "p[2].b"]
    assert out.shared == [["p[0].a", "p[1].a", "p[2].a"], ["p[0].b", "p[1].b", "p[2].b"]]
    assert [p.matrix[0, 3] for p in out.pieces[1:]] == pytest.approx([-40, -40, 0, 0, 40, 40])
    # Añadir una copia al final no cambia los nombres anteriores.
    more = source.replace("[[-40, 0], [0, 0], [40, 0]]", "[[-40, 0], [0, 0], [40, 0], [80, 0]]")
    out2 = make(more)
    assert [p.name for p in out2.pieces[:7]] == [p.name for p in out.pieces]


def test_nested_subassemblies_up_to_three_levels_and_cycles_refused():
    base = '''forgedown 1
assembly a1 "A1" {
  piece p "P" { c = add box [4, 4, 4] mm at [0, 0, 0] }
  piece q "Q" { c = add box [4, 4, 4] mm at [0, 0, 0] }
  place p at [0, 0, 0]
  place q at [8 mm, 0, 0]
}
assembly a2 "A2" {
  use x = a1
  place x at [0, 0, 0]
}
assembly a3 "A3" {
  use x = a2
  place x at [0, 0, 0]
}
assembly "M" {
  piece z "Z" { c = add box [4, 4, 4] mm at [0, 0, 0] }
  use m = a3
  place z at [0, 20 mm, 0]
  place m at [0, 0, 0]
}'''
    out = make(base)
    assert [p.name for p in out.pieces] == ["z", "m.x.x.p", "m.x.x.q"]
    deep = base.replace("assembly a3", "assembly a4 \"A4\" {\n  use x = a3\n  place x at [0, 0, 0]\n}\nassembly a3", 1)
    deep = deep.replace("use m = a3", "use m = a4")
    assert "más de 3 niveles" in fails(deep).message
    self_contained = '''forgedown 1
assembly a "A" {
  piece p "P" { c = add box [4, 4, 4] mm at [0, 0, 0] }
  piece q "Q" { c = add box [4, 4, 4] mm at [0, 0, 0] }
  use x = a
  place p at [0, 0, 0]
  place q at [8 mm, 0, 0]
  place x at [16 mm, 0, 0]
}
assembly "M" {
  piece z "Z" { c = add box [4, 4, 4] mm at [0, 0, 0] }
  use m = a
  place z at [0, 20 mm, 0]
  place m at [0, 0, 0]
}'''
    assert "se contiene a sí mismo" in fails(self_contained).message
    indirect = self_contained.replace("use x = a", "use x = b").replace(
        'assembly "M"',
        '''assembly b "B" {
  use y = a
  place y at [0, 0, 0]
}
assembly "M"''',
        1,
    )
    assert "se contiene a sí mismo" in fails(indirect).message


def test_bad_copies_and_collisions_are_refused():
    cutting = '''forgedown 1
assembly "M" {
  piece p "P" { c = add box [10, 10, 10] mm at [0, 0, 0] }
  piece q "Q" { c = add box [1, 1, 1] mm at [0, 0, 0] }
  place q at [30 mm, 0, 0]
  place p at [[0, 0, 0], [9 mm, 0, 0]]
}'''
    e = fails(cutting)
    assert "se cortan" in e.message and "p[0]" in e.message and "p[1]" in e.message
    touching = cutting.replace("[9 mm, 0, 0]", "[10 mm, 0, 0]")
    ok = make(touching)
    assert sum(p.body.volume for p in ok.pieces) == pytest.approx(2 * 1000 + 1)
    box = ok.body.shape.bounding_box()
    assert (box.min.X, box.max.X) == pytest.approx((-5, 30.5))
    duplicate = '''forgedown 1
assembly "M" {
  piece p "P" { c = add box [4, 4, 4] mm at [0, 0, 0] }
  piece q "Q" { c = add box [4, 4, 4] mm at [0, 0, 0] }
  place q at [20 mm, 0, 0]
  place p as q at [0, 0, 0]
}'''
    assert "dos copias con el mismo nombre «q»" in fails(duplicate).message
    sub_cutting = '''forgedown 1
assembly par "Par" {
  piece a "A" { c = add box [10, 10, 4] mm at [0, 0, 0] }
  piece b "B" { c = add box [6, 4, 4] mm at [0, 0, 0] }
  place a at [0, 0, 0]
  place b on a.c.top at [0, 0]
}
assembly "M" {
  piece base "Base" { c = add box [80, 40, 4] mm at [0, 0, 0] }
  use u1 = par
  use u2 = par
  place base at [0, 0, 0]
  place u1 on base.c.top at [-20 mm, 0]
  place u2 on base.c.top at [-15 mm, 0]
}'''
    e = fails(sub_cutting)
    assert "se cortan" in e.message and "u1.a" in e.message and "u2.a" in e.message


def test_twenty_repeated_copies_cost_less_than_twice_one():
    one = '''forgedown 1
assembly "M" {
  piece base "Base" { c = add box [10, 10, 5] mm at [0, 0, 0] }
  piece p "P" {
    c = add box [10, 10, 10] mm at [0, 0, 0]
    h = cut cylinder d 4 mm h 12 mm at [0, 0, -1 mm]
  }
  place base at [0, 0, 0]
  place p at [100 mm, 0, 0]
}'''
    twenty = one.replace("place p at [100 mm, 0, 0]", "place p at ring(100 mm, 20)")

    def elapsed(source: str) -> float:
        times = []
        for _ in range(5):
            start = time.perf_counter()
            out = engine.make_assembly(source, cache=engine.Cache())
            times.append(time.perf_counter() - start)
        assert len(out.pieces) == (21 if source is twenty else 2)
        return statistics.median(times)

    t1, t20 = elapsed(one), elapsed(twenty)
    assert t20 < 2 * t1, f"20 copias tardan {t20 / t1:.2f} veces lo de una"
    out = make(twenty)
    assert len(out.pieces) == 21
    assert out.shared == [[f"p[{k}]" for k in range(20)]]


def test_samples_hold_ranges_against_hand_counts_and_never_overlap():
    support = (ROOT / "examples/forgedown/soporte_patas.forge").read_text(encoding="utf-8")
    out = make(support)
    assert sum(p.body.volume for p in out.pieces) == pytest.approx(PI * 35**2 * 6 + 6 * PI * 4**2 * 24)
    assert out.pieces[0].body.volume == pytest.approx(PI * 35**2 * 6)
    assert all(p.body.volume == pytest.approx(PI * 4**2 * 24) for p in out.pieces[1:])
    for name, value in [(x["name"], v) for x in out.params for v in (x.get("options") or (x["min"], x["max"]))]:
        changed = make(with_params(support, {name: value}))
        values = {x["name"]: x["value"] for x in changed.params}
        assert [p.name for p in changed.pieces] == ["base", *(f"pata[{k}]" for k in range(int(values["patas"])))]
        assert len(changed.joints) == values["patas"]
        assert changed.pieces[0].body.volume == pytest.approx(PI * (values["cuerpo"] / 2) ** 2 * values["grueso"])
        assert all(f.body.volume == pytest.approx(PI * (values["pata"] / 2) ** 2 * values["alto"]) for f in changed.pieces[1:])

    arm = (ROOT / "examples/forgedown/brazo_pinzas.forge").read_text(encoding="utf-8")
    before = make(arm)
    by_name = {p.name: p for p in before.pieces}
    assert by_name["brazo"].body.volume == pytest.approx(100 * 18 * 6)
    assert by_name["pinza_izq.cuerpo"].body.volume == pytest.approx(24 * 8 * 8)
    assert by_name["pinza_izq.dedo"].body.volume == pytest.approx(12 * 4 * 8)
    assert by_name["pinza_der.cuerpo"].body.volume == pytest.approx(24 * 8 * 9)
    assert by_name["pinza_der.dedo"].body.volume == pytest.approx(12 * 4 * 9)
    for name, value in [(x["name"], v) for x in before.params for v in (x.get("options") or (x["min"], x["max"]))]:
        changed = make(with_params(arm, {name: value}))
        assert [p.name for p in changed.pieces] == [p.name for p in before.pieces]
        for i in range(len(changed.pieces)):
            for j in range(i + 1, len(changed.pieces)):
                assert overlap_volume(changed.pieces[i], changed.pieces[j]) == pytest.approx(0, abs=1e-4), (name, value)
    wider = make(arm, {"largo_pinza": 30, "largo_brazo": 80})
    assert any(abs(p.matrix[0, 3]) > 0 for p in wider.pieces if p.name.endswith("cuerpo"))
    for i in range(len(wider.pieces)):
        for j in range(i + 1, len(wider.pieces)):
            assert overlap_volume(wider.pieces[i], wider.pieces[j]) == pytest.approx(0, abs=1e-4)


GROUP = """forgedown 1
assembly "x" {
  param n = 4 in 1..8
  piece base "Base" {
    c = add box [120, 120, 5] mm at [0, 0, 0]
    h = cut cylinder d 6 mm h 5 mm at ring(40 mm, n)
  }
  piece eje "Eje" { c = add cylinder d 5 mm h 20 mm at [0, 0, 0] }
  place base at [0, 0, 0]
  place eje at ring(40 mm, n)
  joint gira = revolute base eje on eje.c.side limits -10 deg to 10 deg
  fit uno = eje[0].c.side in base.h[0].side kind turn clearance 0.5 mm
}"""


@pytest.mark.parametrize("n", [1, 2, 4, 7])
def test_a_joint_on_the_group_is_one_per_copy_and_numbers_match_the_holes(n):
    out = engine.make_assembly(GROUP, {"n": n})
    assert [(j.name, j.child) for j in out.joints] == [(f"gira[{k}]", f"eje[{k}]") for k in range(n)], "la primera copia no cambia de nombre al añadir otra"
    for j, p in zip(out.joints, out.pieces[1:], strict=True):
        assert np.allclose(j.origin[:2], p.matrix[:2, 3], atol=1e-6) and j.limits == (-10, 10)
    assert out.fits[0].shaft_piece == "eje[0]", "la copia 0 va en el agujero 0"


def test_groups_with_different_copies_do_not_pair():
    source = GROUP.replace("  place eje at", '  piece t "T" { c = add box [3, 3, 3] mm at [0, 0, 0] }\n  place t on base.c.top at [[50, 50], [40, 50]] mm\n  place eje at').replace("revolute base eje on eje.c.side limits -10 deg to 10 deg", "fixed t eje")
    with pytest.raises(A3DError, match="no hay las mismas copias"):
        engine.make_assembly(source)


def test_copies_in_the_project_share_their_shape_and_keep_who_they_are(rt, run):
    source = (ROOT / "examples" / "forgedown" / "soporte_patas.forge").read_text(encoding="utf-8")
    run("project.new", name="Soporte")
    out = run("forge.create", source=source)
    who = {x["piece"]: x["part"] for x in out["pieces"]}
    doc = rt.project.document
    assert len(doc.parts) == 7 and len(doc.joints) == 6 and len(doc.geometries) == 2, "seis patas, una sola forma guardada"
    fewer = run("forge.edit", part=who["pata[1]"], params={"patas": 5, "alto": 30})
    now, doc = {x["piece"]: x["part"] for x in fewer["pieces"]}, rt.project.document
    assert now == {k: v for k, v in who.items() if k != "pata[5]"} and len(doc.joints) == 5
    assert len({doc.parts[v].geometry for k, v in now.items() if k != "base"}) == 1
    run("project.undo")
    assert set(rt.project.document.parts) == set(who.values())
