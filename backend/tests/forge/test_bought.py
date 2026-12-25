"""Piezas compradas en un conjunto: forma prestada, puntos de montaje, hueco y patrón de agujeros."""

from __future__ import annotations

import math
import pathlib

import pytest
from build123d import Box, Cylinder, Pos

from agent3d.core.errors import A3DError
from agent3d.core.models import Part
from agent3d.core.project import new_id
from agent3d.plugins.forge import engine, with_params
from agent3d.plugins.forge.body import Body, combine, moved
from agent3d.plugins.retouch import solid

ROOT = pathlib.Path(__file__).parents[3]
PI = math.pi


def servo_shape(*, width=40.0, depth=20.0, height=36.0, shaft_d=6.0, shaft_x=8.0, hole_d=3.2, hole_x=14.0, hole_y=6.0):
    """Un servo inventado: cuerpo, salida descentrada y cuatro agujeros de montaje."""
    shape = Pos(0, 0, height / 2) * Box(width, depth, height) + Pos(shaft_x, 0, height + 4) * Cylinder(shaft_d / 2, 8)
    for x in (-hole_x, hole_x):
        for y in (-hole_y, hole_y):
            shape = shape - Pos(x, y, height / 2) * Cylinder(hole_d / 2, height + 4)
    return shape


def bearing_shape(*, outer_d=30.0, bore_d=16.0, height=8.0):
    """Un rodamiento inventado: un aro con su agujero, base en z=0."""
    return Pos(0, 0, height / 2) * Cylinder(outer_d / 2, height) - Pos(0, 0, height / 2) * Cylinder(bore_d / 2, height)


def make(body: str, resolver=None):
    return engine.make_assembly(f'forgedown 1\nassembly "Prueba" {{\n{body}\n}}', bought=resolver)


def fails(body: str, resolver=None) -> A3DError:
    with pytest.raises(A3DError) as e:
        make(body, resolver)
    return e.value


def fails_sample(text: str, resolver=None) -> A3DError:
    with pytest.raises(A3DError) as e:
        engine.make_assembly(text, bought=resolver)
    return e.value


def overlap_volume(a, b) -> float:
    wa, wb = moved(a.body, engine.transform(a.matrix)), moved(b.body, engine.transform(b.matrix))
    got = combine("keep", Body(wa.shape), Body(wb.shape))
    return 0.0 if got is None or got.shape is None else got.volume


SERVO = '''piece servo "Servo" {
  cuerpo    = import bought "servo"
  salida    = mount axis d 6 mm at [8 mm, 0 mm, 40 mm] dir z
  apoyo     = mount face dir -z at [0, 0, 0] mm
  tornillos = mount pattern d 3.2 mm dir z
}
'''

SOPORTE = '''piece soporte "Soporte" {
  bloque   = add box [70, 48, 26] mm at [0, 0, -8 mm]
  hueco    = pocket servo clearance 0.25 mm
  taladros = pattern servo.tornillos d M3
}
place servo at [0, 0, 0]
place soporte at [0, 0, 0]
'''

SOURCES = {"servo": servo_shape()}


def resolver(name: str):
    return SOURCES.get(name)


# --- Puntos de montaje ------------------------------------------------------------------------------


def test_mount_finds_faces_by_type_size_position_and_normal_and_keeps_old_names():
    out = make(SERVO + 'piece otro "Otro" { p = add box [5, 5, 5] mm at [0, 0, 0] }\nplace servo at [0, 0, 0]\nplace otro at [100 mm, 0, 0]\n', resolver)
    servo = out.pieces[0]
    assert servo.settings["supply"] == "buy"
    assert servo.bought == "servo"
    axis, face, pattern = (servo.mounts[n] for n in ("salida", "apoyo", "tornillos"))
    assert axis.kind == "axis" and axis.radius == pytest.approx(3.0) and axis.direction == pytest.approx((0, 0, 1))
    assert axis.origin[:2] == pytest.approx([8, 0])
    assert face.kind == "face" and face.direction == pytest.approx((0, 0, -1))
    assert pattern.kind == "pattern" and len(pattern.centers) == 4 and pattern.direction == pytest.approx((0, 0, 1))
    # El nombre que traía la forma comprada sigue valiendo y las caras siguen teniendo dueño.
    assert servo.body.find("cuerpo", "top") and servo.body.find("cuerpo", "bottom")
    assert all(any(f in r.faces for r in servo.body.roots) for f in servo.body.shape.faces())
    assert servo.body.volume == pytest.approx(servo_shape().volume)


def test_mount_reads_units_and_centres_a_pattern():
    text = '''piece servo "Servo" {
  cuerpo = import bought "servo"
  salida = mount axis d 0.6 cm at [0.8 cm, 0, 4 cm] dir z
  apoyo = mount face dir -z at [0, 0, 0] mm
  tornillos = mount pattern d 0.32 cm dir z at [0, 0, 0] mm
}
piece otro "Otro" { p = add box [5, 5, 5] mm at [0, 0, 0] }
place servo at [0, 0, 0]
place otro at [100 mm, 0, 0]
'''
    servo = make(text, resolver).pieces[0]
    assert servo.mounts["salida"].radius == pytest.approx(3.0)
    assert len(servo.mounts["tornillos"].centers) == 4


def test_mount_refuses_missing_or_ambiguous_faces_with_a_message():
    base = '''piece servo "Servo" {
  cuerpo = import bought "servo"
  @line@
}
piece otro "Otro" { p = add box [5, 5, 5] mm at [0, 0, 0] }
place servo at [0, 0, 0]
place otro at [100 mm, 0, 0]
'''
    e = fails(base.replace("@line@", "salida = mount axis d 9 mm dir z"), resolver)
    assert "no encuentra ninguna cara cilíndrica" in e.message and "9 mm" in e.message and "3,2" in e.hint
    e = fails(base.replace("@line@", "salida = mount axis dir z"), resolver)
    assert "encuentra 5 caras cilíndricas" in e.message and "tiene que ser una" in e.message
    e = fails(base.replace("@line@", "apoyo = mount face dir -z at [0, 0, 10] mm"), resolver)
    assert "no encuentra ninguna cara plana" in e.message and "dirección" in e.message
    e = fails(base.replace("@line@", "raro = mount face type cylinder"), resolver)
    assert "tiene que ser plane" in e.message
    e = fails(base.replace("@line@", "raro = mount pattern d 3.2 mm dir z at [2 mm, 0, 0]"), resolver)
    assert "centro del patrón" in e.message and "2, 0, 0" in e.message
    e = fails(base.replace("@line@", "raro = mount pattern d 3.2 mm dir y"), resolver)
    assert "ninguna cara cilíndrica" in e.message


# --- Hueco con holgura ------------------------------------------------------------------------------


def test_mount_on_axis_joins_and_places_far_from_the_origin():
    text = '''forgedown 1
assembly "Eje" {
  piece servo "Servo" {
    cuerpo = import bought "servo"
    salida = mount axis d 6 mm at [8 mm, 0 mm, 40 mm] dir z
  }
  piece brazo "Brazo" {
    cuerpo = add box [4, 4, 10] mm at [0, 0, 0]
  }
  place servo at [1000 mm, 500 mm, 0]
  place brazo on axis servo.salida lift 8 mm
  joint giro = revolute servo brazo on servo.salida limits -90 deg to 90 deg
}'''
    out = engine.make_assembly(text, bought=lambda _: servo_shape())
    servo, arm = out.pieces
    assert arm.matrix[:3, 3] == pytest.approx([1008, 500, 44])
    joint = out.joints[0]
    assert joint.type == "revolute" and joint.origin == pytest.approx((1008, 500, 36))
    assert joint.axis == pytest.approx((0, 0, 1)) and joint.limits == (-90, 90)
    assert overlap_volume(servo, arm) == pytest.approx(0, abs=1e-4)


def test_mount_does_not_depend_on_the_order_of_the_faces_in_the_step():
    def reordered():
        shape = Pos(0, 0, 18) * Box(40, 20, 36) + Pos(8, 0, 40) * Cylinder(3, 8)
        for x in (14, -14):
            for y in (6, -6):
                shape = shape - Pos(x, y, 18) * Cylinder(1.6, 40)
        return shape

    base = '''piece servo "Servo" {
  cuerpo = import bought "servo"
  salida = mount axis d 6 mm at [8 mm, 0 mm, 40 mm] dir z
  apoyo = mount face dir -z at [0, 0, 0] mm
  tornillos = mount pattern d 3.2 mm dir z
}
piece otro "Otro" { p = add box [5, 5, 5] mm at [0, 0, 0] }
place servo at [0, 0, 0]
place otro at [100 mm, 0, 0]
'''
    a, b = make(base, lambda _: servo_shape()).pieces[0], make(base, lambda _: reordered()).pieces[0]
    assert a.body.volume == pytest.approx(b.body.volume)
    assert a.mounts["salida"].origin == pytest.approx(b.mounts["salida"].origin)
    assert a.mounts["apoyo"].direction == pytest.approx(b.mounts["apoyo"].direction)
    assert set(a.mounts["tornillos"].centers) == set(b.mounts["tornillos"].centers)


def test_pocket_volume_matches_the_offset_box_by_hand_and_keeps_names():
    source = '''piece alojada "Alojada" {
  cuerpo = add box [20, 20, 20] mm at [0, 0, 0]
}
piece base "Base" {
  bloque = add box [40, 40, 40] mm at [0, 0, -10 mm]
  hueco  = pocket alojada clearance 1 mm
}
place alojada at [0, 0, 0]
place base at [0, 0, 0]
'''
    out = make(source)
    alojada, base = out.pieces
    # La caja dilatada 1 mm tiene volumen LWH + c·área + π·c²·(L+W+H) + 4/3·π·c³.
    expanded = 20**3 + 1.0 * (6 * 20**2) + PI * 1.0**2 * (20 + 20 + 20) + 4 / 3 * PI * 1.0**3
    assert base.body.volume == pytest.approx(40**3 - expanded)
    assert overlap_volume(alojada, base) == pytest.approx(0, abs=1e-4)
    assert alojada.body.shape.distance_to(base.body.shape) == pytest.approx(1.0)
    assert base.body.find("bloque", "top") and base.body.find("bloque", "bottom") and base.body.find("hueco", "wall")
    assert solid._ok(base.body.shape) and solid._ok(alojada.body.shape)
    zero = make(source.replace("clearance 1 mm", "clearance 0 mm"))
    assert zero.pieces[1].body.volume == pytest.approx(40**3 - 20**3)
    wide = make(source.replace("clearance 1 mm", "clearance 2 mm"))
    assert wide.pieces[1].body.volume < base.body.volume


def test_pocket_refuses_negative_clearance_and_missing_piece():
    base = '''piece alojada "Alojada" { cuerpo = add box [10, 10, 10] mm at [0, 0, 0] }
piece base "Base" { bloque = add box [30, 30, 30] mm at [0, 0, 0]
  hueco = @pocket@ }
place alojada at [0, 0, 0]
place base at [0, 0, 0]
'''
    assert "holgura no puede ser negativa" in fails(base.replace("@pocket@", "pocket alojada clearance -0.5 mm")).message
    assert "no hay ninguna pieza anterior" in fails(base.replace("@pocket@", "pocket otra clearance 0.5 mm")).message
    with pytest.raises(A3DError) as e:
        engine.make('forgedown 1\npart "x" {\n b = add box [10, 10, 10] mm at [0, 0, 0]\n h = pocket x clearance 1 mm\n}')
    assert "solo vale dentro de un assembly" in e.value.message


# --- Patrón de tornillos ----------------------------------------------------------------------------


def test_pattern_volume_matches_hand_count_and_keeps_names():
    source = '''piece servo "Servo" {
  cuerpo = add box [30, 20, 10] mm at [0, 0, 0]
  agujeros = cut cylinder d 3.2 mm h 14 mm at [[-10, -5, 0], [10, -5, 0], [-10, 5, 0], [10, 5, 0]] mm
  tornillos = mount pattern d 3.2 mm dir z
}
piece placa "Placa" {
  placa = add box [40, 40, 6] mm at [0, 0, -6 mm]
  taladros = pattern servo.tornillos d M3
}
place servo at [0, 0, 0]
place placa at [0, 0, 0]
'''
    out = make(source)
    servo, plate = out.pieces
    assert plate.body.volume == pytest.approx(40 * 40 * 6 - 4 * PI * (3.4 / 2) ** 2 * 6)
    assert plate.body.find("placa", "top") and plate.body.find("placa", "bottom")
    assert len([n for n in plate.body.labels("taladros") if n.endswith("side")]) >= 4
    assert overlap_volume(servo, plate) == pytest.approx(0, abs=1e-4)
    assert solid._ok(plate.body.shape)


def test_pattern_refuses_a_hole_that_does_not_touch_the_piece():
    source = '''piece servo "Servo" {
  cuerpo = add box [300, 20, 10] mm at [0, 0, 0]
  agujeros = cut cylinder d 3.2 mm h 14 mm at [[0, 0, 0], [100, 0, 0]] mm
  tornillos = mount pattern d 3.2 mm dir z
}
piece placa "Placa" {
  placa = add box [40, 40, 6] mm at [0, 0, -6 mm]
  taladros = pattern servo.tornillos d M3
}
place servo at [0, 0, 0]
place placa at [0, 0, 0]
'''
    e = fails(source)
    assert "no toca la pieza" in e.message and "agujero" in e.message


def test_pattern_refuses_a_missing_or_wrong_mount():
    base = '''piece servo "Servo" {
  cuerpo = add box [30, 20, 10] mm at [0, 0, 0]
  agujeros = cut cylinder d 3.2 mm h 14 mm at [[-10, -5, 0], [10, -5, 0]] mm
  ejesalida = add cylinder d 6 mm h 8 mm at [0, 0, 10 mm]
  tornillos = mount pattern d 3.2 mm dir z
  salida = mount axis d 6 mm dir z
}
piece placa "Placa" {
  placa = add box [40, 40, 6] mm at [0, 0, -6 mm]
  @line@
}
place servo at [0, 0, 0]
place placa at [0, 0, 0]
'''
    e = fails(base.replace("@line@", "t = pattern servo.salida d M3"))
    assert "no es un patrón de agujeros" in e.message
    e = fails(base.replace("@line@", "t = pattern servo.nada d M3"))
    assert "no tiene el punto de montaje" in e.message
    e = fails(base.replace("@line@", "t = pattern otro.tornillos d M3"))
    assert "no hay ninguna pieza anterior" in e.message


# --- La pieza comprada no se toca y su forma se cambia al cambiar el STEP ---------------------------


def test_bought_piece_is_untouchable_supplied_and_honours_defaults():
    source = '''material pla
supply print
piece servo "Servo" {
  cuerpo = import bought "servo"
  @extra@
}
piece otro "Otro" { p = add box [5, 5, 5] mm at [0, 0, 0] }
place servo at [0, 0, 0]
place otro at [100 mm, 0, 0]
'''
    out = make(source.replace("@extra@", ""), resolver)
    assert out.pieces[0].settings["supply"] == "buy" and out.pieces[1].settings["supply"] == "print"
    assert out.pieces[0].settings["material"] == "pla"
    e = fails(source.replace("@extra@", "corta = cut cylinder d 2 mm h 8 mm at [0, 0, 0]"), resolver)
    assert "pieza comprada" in e.message and "cut" in e.message
    explicit = make(source.replace("@extra@", "supply make").replace("supply print", ""), resolver)
    assert explicit.pieces[0].settings["supply"] == "make"
    with pytest.raises(A3DError) as e:
        engine.make('forgedown 1\npart "x" {\n  b = import bought "servo"\n}', bought=resolver)
    assert "solo vale dentro de un assembly" in e.value.message


def test_bought_shape_comes_from_the_function_and_missing_shapes_are_refused():
    e = fails(SERVO + 'piece otro "Otro" { p = add box [5, 5, 5] mm at [0, 0, 0] }\nplace servo at [0, 0, 0]\nplace otro at [100 mm, 0, 0]\n')
    assert "necesita que alguien le dé su forma" in e.message and "bought" in e.hint
    e = fails(SERVO + 'piece otro "Otro" { p = add box [5, 5, 5] mm at [0, 0, 0] }\nplace servo at [0, 0, 0]\nplace otro at [100 mm, 0, 0]\n', lambda _: None)
    assert "no hay ninguna forma para la pieza comprada" in e.message
    bad = Box(10, 10, 10) + Pos(30, 0, 0) * Box(10, 10, 10)
    e = fails(SERVO + 'piece otro "Otro" { p = add box [5, 5, 5] mm at [0, 0, 0] }\nplace servo at [0, 0, 0]\nplace otro at [100 mm, 0, 0]\n', lambda _: bad)
    assert "2 sólidos" in e.message
    e = fails_sample('forgedown 1\nassembly "x" {\n piece a "A" { c = import bought "servo" }\n piece b "B" { c = add box [2,2,2] mm at [0,0,0] }\n place a at [0,0,0]\n place b at [10 mm,0,0]\n}', lambda _: None)
    assert "no hay ninguna forma" in e.message


def test_the_servo_bracket_rebuilds_with_a_larger_servo_and_explains_a_missing_point():
    text = (ROOT / "examples/forgedown/compradas/soporte_servo.forge").read_text(encoding="utf-8")
    small = servo_shape()
    large = servo_shape(width=50.0, depth=30.0, hole_x=18.0, hole_y=9.0)
    a = engine.make_assembly(text, bought=lambda _: small)
    b = engine.make_assembly(text, bought=lambda _: large)
    assert a.pieces[0].settings["supply"] == "buy" and b.pieces[0].body.volume > a.pieces[0].body.volume
    assert a.pieces[1].body.volume != pytest.approx(b.pieces[1].body.volume, abs=1)
    assert overlap_volume(*a.pieces) == pytest.approx(0, abs=1e-4)
    assert overlap_volume(*b.pieces) == pytest.approx(0, abs=1e-4)
    assert a.pieces[0].body.shape.distance_to(a.pieces[1].body.shape) == pytest.approx(0.25)
    assert b.pieces[0].body.shape.distance_to(b.pieces[1].body.shape) == pytest.approx(0.25)
    assert set(a.pieces[0].mounts["tornillos"].centers) != set(b.pieces[0].mounts["tornillos"].centers)
    radius = next(f for r in b.pieces[1].body.roots if any("taladros" in n and n.endswith("side") for n in r.names) for f in r.faces if f.geom_type.name == "CYLINDER").radius
    assert radius == pytest.approx(3.4 / 2)
    e = fails_sample(text, lambda _: servo_shape(shaft_d=8.0))
    assert "salida" in e.message and "diámetro 6 mm" in e.message and "pudo cambiar" in e.hint
    e = fails_sample(text, lambda _: servo_shape(hole_d=4.0))
    assert "tornillos" in e.message and "diámetro 3,2 mm" in e.message


def test_asymmetric_position_and_orientation_with_a_bearing():
    text = '''forgedown 1
assembly "Rodamiento" {
  piece rodamiento "Rodamiento" {
    aro       = import bought "rodamiento"
    interior  = mount axis d 16 mm at [0, 0, 4 mm] dir z
    apoyo     = mount face dir -z at [0, 0, 0] mm
  }
  piece tapa "Tapa" {
    cuerpo = add box [10, 6, 4] mm at [0, 0, 0]
  }
  piece pasador "Pasador" {
    cuerpo = add cylinder d 10 mm h 20 mm at [0, 0, 0]
  }
  place rodamiento at [0, 0, 0]
  place tapa on rodamiento.apoyo at [12 mm, 2 mm]
  place pasador on axis rodamiento.interior lift -6 mm
}'''
    out = engine.make_assembly(text, bought=lambda _: bearing_shape())
    bearing, cap, pin = out.pieces
    assert bearing.body.volume == pytest.approx(PI * (15**2 - 8**2) * 8)
    box = moved(cap.body, engine.transform(cap.matrix)).shape.bounding_box()
    assert [box.min.X, box.max.X, box.min.Y, box.max.Y, box.min.Z, box.max.Z] == pytest.approx([7, 17, -5, 1, -4, 0])
    assert cap.matrix[2, 3] == pytest.approx(0) and cap.matrix[2, 2] == pytest.approx(-1)
    assert pin.matrix[:3, 3] == pytest.approx([0, 0, -6])
    assert overlap_volume(bearing, pin) == pytest.approx(0, abs=1e-4)
    assert overlap_volume(bearing, cap) == pytest.approx(0, abs=1e-4)


def test_bought_sample_holds_its_ranges_with_two_sizes_of_servo():
    text = (ROOT / "examples/forgedown/compradas/soporte_servo.forge").read_text(encoding="utf-8")
    first = engine.make_assembly(text, bought=lambda _: servo_shape())
    cases = [(p["name"], v) for p in first.params for v in (p.get("options") or (p["min"], p["max"]))]
    for name, value in cases:
        for shape in (servo_shape(), servo_shape(width=50.0, depth=30.0, hole_x=18.0, hole_y=9.0)):
            out = engine.make_assembly(with_params(text, {name: value}), bought=lambda _, s=shape: s)
            assert out.pieces[0].settings["supply"] == "buy"
            assert overlap_volume(*out.pieces) == pytest.approx(0, abs=1e-4)
            assert solid._ok(out.pieces[1].body.shape)


def test_a_mirrored_part_is_not_taken_for_the_one_before():
    """Una pieza y su espejo miden lo mismo en todo: solo cambia dónde están sus caras."""
    cache, body = engine.Cache(), 'piece servo "Servo" { c = import bought "servo" }\npiece base "Base" { b = add box [70, 60, 6] mm at [0, 0, -6] mm }\nplace servo at [0, 0, 0]\nplace base at [0, 0, 0]'
    for x in (8.0, -8.0):
        out = engine.make_assembly(f'forgedown 1\nassembly "Prueba" {{\n{body}\n}}', bought=lambda _, x=x: servo_shape(shaft_x=x), cache=cache)
        shaft = [f for f in out.pieces[0].body.shape.faces() if f.geom_type.name == "CYLINDER" and abs(f.radius - 3) < 1e-6]
        assert shaft[0].axis_of_rotation.position.X == pytest.approx(x)


@pytest.mark.parametrize(("servo", "soporte", "warned"), [("", "", False), (" turn 90 deg", " turn 90 deg", False), (" turn 180 deg", "", False), (" turn 90 deg", "", True)])
def test_copied_holes_that_end_up_apart_are_told(servo, soporte, warned):
    base = 'piece soporte "Soporte" {\n  b = add box [70, 60, 6] mm at [0, 0, -6] mm\n  taladros = pattern servo.tornillos d M3\n}\n'
    out = make(SERVO + base + f"place servo at [0, 0, 0]{servo}\nplace soporte at [0, 0, 0]{soporte}", SOURCES.get)
    assert any("no quedan frente" in n for n in out.notes) == warned


PROJECT = f'forgedown 1\nassembly "Soporte de servo" {{\n param holgura = 0.25 mm in 0.1..0.5\n{(SERVO + SOPORTE).replace("0.25 mm", "holgura")} joint fija = fixed soporte servo\n}}'


def bring(rt, shape, name="servo"):
    """Una pieza importada, como la deja import.step."""
    def put(doc):
        g = rt.project.geometry.add(shape, name)
        doc.geometries[g.id] = g
        pid = new_id("p")
        doc.parts[pid] = Part(id=pid, name=name, geometry=g.id)
        return pid
    return rt.edit("Importar", put)


def test_a_bought_part_in_the_project_survives_without_its_source_and_can_be_refreshed(rt, run):
    run("project.new", name="Servo")
    loose = bring(rt, servo_shape())
    out = run("forge.create", source=PROJECT)
    who = {x["piece"]: x["part"] for x in out["pieces"]}
    doc = rt.project.document
    assert doc.parts[who["servo"]].geometry == doc.parts[loose].geometry and doc.parts[who["servo"]].supply == "buy", "la misma forma, guardada una vez"
    run("parts.delete", parts=[loose])
    run("project.save", path=str(rt.home / "s.a3d"))
    run("project.open", path=str(rt.home / "s.a3d"))
    edited = run("forge.edit", part=who["soporte"], params={"holgura": 0.4})
    assert {x["piece"]: x["part"] for x in edited["pieces"]} == who and run("forge.read", part=who["servo"])["in_sync"]
    assert run("forge.try", part=who["soporte"], count=3)["ok"]
    # Llega un STEP mayor con el mismo nombre: solo cambia cuando se pide
    bring(rt, servo_shape(width=44.0))

    def width():
        doc = rt.project.document
        return doc.geometries[doc.parts[who["servo"]].geometry].bbox_max[0] * 2

    run("forge.edit", part=who["soporte"], params={"holgura": 0.3})
    assert width() == pytest.approx(40)
    run("forge.edit", part=who["soporte"], refresh=True)
    assert width() == pytest.approx(44)


def test_what_the_project_cannot_give_is_explained(rt, run):
    run("project.new", name="Servo")
    def error():
        res = rt.bus.execute("forge.create", {"source": PROJECT})
        assert not res.ok
        return res.error["message"] + (res.error.get("hint") or "")
    assert "no hay ninguna pieza «servo»" in error() and "import.step" in error()
    bring(rt, servo_shape(), "Servo 1")
    assert "Servo 1" in error()
    bring(rt, servo_shape())
    bring(rt, servo_shape(width=44.0))
    assert "2 piezas distintas" in error()
