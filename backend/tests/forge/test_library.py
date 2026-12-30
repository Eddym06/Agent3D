"""La biblioteca de robótica: cada componente se usa desde un conjunto principal y se comprueba como objeto que se monta."""

from __future__ import annotations

import math
from functools import cache

import numpy as np
import pytest
from build123d import Axis, Location, Vector

from agent3d.core.errors import A3DError
from agent3d.plugins.forge import engine, helping, library

NAMES = ["soporte_servo_l", "soporte_servo_u", "articulacion_giro", "pinza_paralela", "eslabon_hueco", "asiento_rodamiento",
         "reductora_una_etapa", "reductora_dos_etapas", "reductora_planetaria", "base_giratoria", "rueda", "caja_electronica", "bisagra", "bisagra_impresa", "cierre_presion"]

# Componentes con electrónica: su forma vive con ella y se prueba en tests/electronics/test_components.py
BOUGHT = sorted(p.parent.name for p in library.BOUGHT.glob("*/forma.forge"))


# --- Piezas compradas de prueba, hechas con ForgeDown ------------------------------------------------


def servo(largo=40.0, ancho=20.0, oreja=27.0, orejas=54.0, ox=47.0, oy=10.0, saliente=6.5):
    """Un servo con orejas: cuerpo, dos orejas con dos taladros cada una y salida descentrada 10 mm."""
    alto = oreja + 2.5 + saliente
    holes = ", ".join(f"[{x}, {y}, {oreja - 2}]" for x in (-ox / 2, ox / 2) for y in (-oy / 2, oy / 2))
    return engine.make(f'''forgedown 1
part "Servo" {{
  cuerpo = add box [{largo}, {ancho}, {alto}] mm at [0, 0, 0]
  orejas = add box [{orejas}, {ancho - 2}, 2.5] mm at [0, 0, {oreja}] mm
  salida = add cylinder d 6 mm h 5 mm at [10, 0, {alto}] mm
  pasos  = cut cylinder d 3.2 mm h 7 mm at [{holes}] mm
}}''').body.shape


def bearing(d=8.0, outer=22.0, height=7.0):
    return engine.make(f'''forgedown 1
part "Rodamiento" {{
  aro   = add cylinder d {outer} mm h {height} mm at [0, 0, 0]
  hueco = cut cylinder d {d} mm h {height + 2} mm at [0, 0, -1] mm
}}''').body.shape


def assembly(body: str, bought=None, **kw):
    return engine.make_assembly(f'forgedown 1\nassembly "Prueba" {{\n{body}\n}}', bought=(bought or {}).__getitem__, **kw)


def use(name: str, over: str = "", extra: str = "", bought=None, **kw):
    """El componente `c` en el origen, más una pieza suelta lejos: un conjunto lleva al menos dos."""
    return assembly(f'''  use c = biblioteca.{name} {over}
  piece testigo "Testigo" {{ t = add box [1, 1, 1] mm at [0, 0, 0] }}
  place c at [0, 0, 0]
  place testigo at [500, 500, 0] mm
{extra}''', bought, **kw)


def world(r, name: str):
    p = next(p for p in r.pieces if p.name == name)
    return p.body.shape.moved(Location(engine.transform(p.matrix)))


def overlap(a, b) -> float:
    both = a & b
    return 0.0 if both is None else float(sum(s.volume for s in both.solids()))


def holes(shape, radius: float):
    """Los ejes de las caras cilíndricas de ese radio: (punto, dirección)."""
    out = []
    for f in shape.faces():
        if f.geom_type.name == "CYLINDER" and abs(f.radius - radius) < 1e-4:
            axis = f.axis_of_rotation
            out.append((np.array(tuple(axis.position)), np.array(tuple(axis.direction))))
    return out


def coaxial(a, b, tol=0.01) -> bool:
    gap = b[0] - a[0]
    return abs(float(a[1] @ b[1])) > 1 - 1e-6 and float(np.linalg.norm(gap - a[1] * float(gap @ a[1]))) < tol


def touching(r, ignore=("testigo",), reach=0.45) -> None:
    """Ninguna pieza flota: todas se unen entre sí por contactos u holguras de montaje."""
    names = [p.name for p in r.pieces if p.name not in ignore]
    shapes = {n: world(r, n) for n in names}
    seen, todo = {names[0]}, [names[0]]
    while todo:
        a = todo.pop()
        for b in names:
            if b not in seen and shapes[a].distance_to(shapes[b]) <= reach:
                seen.add(b)
                todo.append(b)
    assert seen == set(names), f"sueltas: {set(names) - seen}"


# --- Cada componente, con su valor normal y en los extremos ------------------------------------------

SMALL_SERVO = dict(largo=36.0, ancho=18.0, oreja=24.0, orejas=52.0, ox=44.0 + 2, oy=10.0)
BIG_SERVO = dict(largo=44.0, ancho=22.0, oreja=32.0, orejas=62.0, ox=54.0, oy=12.0)


def bracket_over(kw: dict) -> str:
    return (f"cuerpo_largo {kw['largo']} mm cuerpo_ancho {kw['ancho']} mm oreja_altura {kw['oreja']} mm oreja_largo {kw['orejas']} mm "
            f"orejas_x {kw['ox']} mm orejas_y {kw['oy']} mm")


def bracket(kind: str, size: dict | None = None, over: str = "", tail: str = ""):
    """Soporte y servo colocados como dice su encabezado."""
    kw = size or dict(largo=40.0, ancho=20.0, oreja=27.0, orejas=54.0, ox=47.0, oy=10.0)
    text = f"{bracket_over(kw) if size else ''} {over}"
    if kind == "l":
        pared = 6.0 if "pared 6" in over else 4.0 if "pared 4" in over else 5.0
        place = f"place servo at [0, {kw['oreja']}, {pared + 3 + kw['ancho'] / 2}] mm dir -y"
    else:
        place = "place servo at [0, 0, 2] mm"
    return use(f"soporte_servo_{kind}", text, f'''  piece servo "Servo" {{ c = import bought "servo" }}
  {place}
  joint fijo = fixed c.soporte servo
{tail}''', {"servo": servo(**kw)})


def joint(over="", d=8.0, outer=22.0, height=7.0, gap=6.0, aj=0.05, tail=""):
    low, high = 7.0, 7.0 + height + gap
    return use("articulacion_giro", over, f'''  piece r1 "Rodamiento" {{ c = import bought "r" }}
  piece r2 "Rodamiento" {{ c = import bought "r" }}
  place r1 at [0, 0, {low}] mm
  place r2 at [0, 0, {high}] mm
  joint f1 = fixed c.carcasa r1
  joint f2 = fixed c.carcasa r2
  fit a1 = r1.c.f_0 in c.carcasa.abajo.side kind slide clearance {aj} mm
  fit a2 = r2.c.f_0 in c.carcasa.arriba.side kind slide clearance {aj} mm
{tail}''', {"r": bearing(d, outer, height)})


def seat(over="", outer=22.0, height=7.0, aj=0.05):
    return use("asiento_rodamiento", over, f'''  piece r "Rodamiento" {{ c = import bought "r" }}
  place r at [0, 0, 7] mm
  joint f = fixed c.soporte r
  fit a = r.c.f_0 in c.soporte.asiento.side kind slide clearance {aj} mm''', {"r": bearing(8, outer, height)})


def turntable(over="", d=20.0, outer=37.0, height=7.0):
    return use("base_giratoria", over, '''  piece r "Rodamiento" { c = import bought "r" }
  place r at [0, 0, 8] mm
  joint f = fixed c.base r''', {"r": bearing(d, outer, height)})


def gripper(over="", tail="", servo_kw=None, horn=12.0, above=6.5):
    kw = servo_kw or dict(largo=40.0, ancho=20.0, oreja=27.0, orejas=54.0, ox=47.0, oy=10.0)
    z = 7.0 - horn - 2.5 - kw["oreja"]
    return use("pinza_paralela", over, f'''  piece servo "Servo" {{ c = import bought "servo" }}
  place servo at [-10, 0, {z}] mm
  joint fs = fixed c.cuerpo servo
{tail}''', {"servo": servo(**kw, saliente=above)})


CASES = {
    "soporte_l": lambda: bracket("l"),
    "soporte_l_pequeno": lambda: bracket("l", SMALL_SERVO, "piloto 2 mm cable_alto 4 mm cable_ancho 3.5 mm pared 4 mm fondo 22 mm holgura 0.2 mm"),
    "soporte_l_grande": lambda: bracket("l", BIG_SERVO, "piloto 2.6 mm cable_alto 8 mm cable_ancho 5 mm pared 6 mm fondo 30 mm holgura 0.6 mm"),
    "soporte_u": lambda: bracket("u"),
    "soporte_u_pequeno": lambda: bracket("u", SMALL_SERVO, "piloto 2 mm cable_ancho 3.5 mm puente 4 mm pata 3 mm holgura 0.2 mm"),
    "soporte_u_grande": lambda: bracket("u", BIG_SERVO, "piloto 2.6 mm cable_ancho 5 mm puente 6 mm pata 5 mm holgura 0.6 mm"),
    "articulacion": lambda: joint(),
    "articulacion_min": lambda: joint("rodamiento_d 8 mm rodamiento_D 19 mm rodamiento_alto 5 mm separacion 4 mm hombro 1.5 mm recorrido 30 deg holgura_eje 0.05 mm holgura_exterior 0 mm",
                                      8, 19, 5, 4, 0.0),
    "articulacion_max": lambda: joint("rodamiento_d 12 mm rodamiento_D 28 mm rodamiento_alto 9 mm separacion 12 mm hombro 2.5 mm recorrido 130 deg holgura_eje 0.2 mm holgura_exterior 0.15 mm",
                                      12, 28, 9, 12, 0.15),
    "asiento": lambda: seat(),
    "asiento_min": lambda: seat("rodamiento_D 19 mm rodamiento_alto 5 mm hombro 1.5 mm holgura_exterior 0 mm", 19, 5, 0.0),
    "asiento_max": lambda: seat("rodamiento_D 32 mm rodamiento_alto 10 mm hombro 2.5 mm holgura_exterior 0.15 mm", 32, 10, 0.15),
    "base": lambda: turntable(),
    "base_min": lambda: turntable("rodamiento_d 15 mm rodamiento_D 34 mm rodamiento_alto 5 mm hombro 1.5 mm holgura 0 mm", 15, 34, 5),
    "base_max": lambda: turntable("rodamiento_d 22 mm rodamiento_D 47 mm rodamiento_alto 10 mm hombro 2.5 mm holgura 0.15 mm", 22, 47, 10),
    "pinza": lambda: gripper(),
    "pinza_min": lambda: gripper("carrera 8 mm alto_dedo 16 mm cuerpo_largo 38 mm cuerpo_ancho 18 mm orejas_x 46 mm orejas_y 10 mm eje_desplazado 10 mm sobre_orejas 4 mm altura_disco 11.5 mm disco_d 14 mm",
                                 servo_kw=dict(largo=38.0, ancho=18.0, oreja=27.0, orejas=52.0, ox=46.0, oy=10.0), horn=11.5, above=4.0),
    "pinza_max": lambda: gripper("carrera 14 mm alto_dedo 34 mm cuerpo_largo 42 mm cuerpo_ancho 21 mm orejas_x 50 mm orejas_y 12 mm sobre_orejas 7.5 mm altura_disco 16 mm disco_d 17 mm",
                                 servo_kw=dict(largo=42.0, ancho=21.0, oreja=27.0, orejas=58.0, ox=50.0, oy=12.0), horn=16.0, above=7.5),
    "eslabon": lambda: use("eslabon_hueco"),
    "eslabon_min": lambda: use("eslabon_hueco", "largo 50 mm rodamiento_D 19 mm pared 2 mm"),
    "eslabon_max": lambda: use("eslabon_hueco", "largo 180 mm rodamiento_D 28 mm pared 3 mm"),
    "reductora1": lambda: use("reductora_una_etapa"),
    "reductora1_min": lambda: use("reductora_una_etapa", "dientes_rueda 36 ancho 6 mm eje 6 mm holgura 0.15 mm"),
    "reductora1_max": lambda: use("reductora_una_etapa", "dientes_rueda 54 ancho 12 mm eje 8 mm holgura 0.35 mm"),
    "reductora2": lambda: use("reductora_dos_etapas"),
    "reductora2_min": lambda: use("reductora_dos_etapas", "rueda_1 30 rueda_2 36 ancho 6 mm eje 6 mm holgura 0.15 mm"),
    "reductora2_max": lambda: use("reductora_dos_etapas", "rueda_1 40 rueda_2 48 ancho 10 mm eje 8 mm holgura 0.35 mm"),
    "planetaria": lambda: use("reductora_planetaria"),
    "planetaria_min": lambda: use("reductora_planetaria", "tercios_sol 6 ancho 6 mm holgura 0.15 mm"),
    "planetaria_max": lambda: use("reductora_planetaria", "tercios_sol 7 ancho 10 mm holgura 0.35 mm"),
    "rueda": lambda: use("rueda"),
    "rueda_min": lambda: use("rueda", "diametro 45 mm ancho 14 mm d_eje 4 mm plano 0.4 mm holgura 0.05 mm"),
    "rueda_max": lambda: use("rueda", "diametro 120 mm ancho 30 mm d_eje 8 mm plano 1 mm holgura 0.25 mm"),
    "caja": lambda: use("caja_electronica"),
    "caja_min": lambda: use("caja_electronica", "placa_x 40 mm placa_y 30 mm margen_x 2.5 mm margen_y 2.5 mm separador 3 mm alto 16 mm pared 2 mm"),
    "caja_max": lambda: use("caja_electronica", "placa_x 120 mm placa_y 90 mm margen_x 8 mm margen_y 8 mm separador 10 mm alto 50 mm pared 3 mm"),
    "bisagra": lambda: use("bisagra"),
    "bisagra_impresa": lambda: use("bisagra_impresa"),
    "bisagra_impresa_min": lambda: use("bisagra_impresa", "largo 30 mm ala 18 mm grueso 4.5 mm holgura 0.45 mm"),
    "bisagra_impresa_max": lambda: use("bisagra_impresa", "largo 80 mm ala 40 mm grueso 6 mm holgura 0.35 mm"),
    "bisagra_min": lambda: use("bisagra", "largo 30 mm ala 18 mm grueso 4.5 mm holgura 0.15 mm"),
    "bisagra_max": lambda: use("bisagra", "largo 80 mm ala 40 mm grueso 6 mm holgura 0.35 mm"),
    "cierre": lambda: use("cierre_presion"),
    "cierre_min": lambda: use("cierre_presion", "largo 14 mm grueso 1.2 mm diente 0.8 mm ancho 6 mm"),
    "cierre_max": lambda: use("cierre_presion", "largo 30 mm grueso 2.2 mm diente 1.6 mm ancho 16 mm"),
}


@cache
def built(case: str):
    return CASES[case]()


@pytest.mark.parametrize("case", list(CASES))
def test_case_holds_together(case):
    """Sin cortes al montar (lo niega el motor), sin piezas sueltas y con sus reglas cumplidas."""
    r = built(case)
    assert [c for c in engine_checks(r) if not c["ok"]] == []
    touching(r)


def engine_checks(r):
    return r.checks + [c for p in r.pieces for c in p.checks]


MOVING = ["articulacion", "pinza", "base", "reductora1", "reductora2", "planetaria", "bisagra"]


@pytest.mark.parametrize("case", MOVING)
def test_no_clash_while_moving(case):
    text = {"articulacion": lambda: joint(tail="  clear libre = time 6 s"), "pinza": lambda: gripper(tail="  clear libre = time 8 s"),
            "base": lambda: use("base_giratoria", extra="  clear libre = time 5 s"), "bisagra": lambda: use("bisagra", extra="  clear libre = time 5 s")}
    r = text[case]() if case in text else use(f"reductora_{ {'reductora1': 'una_etapa', 'reductora2': 'dos_etapas', 'planetaria': 'planetaria'}[case]}", extra="  clear libre = time 8 s")
    got = r.clears[0]
    assert got.clashes == [], got.clashes
    assert got.positions > 10


def test_every_component_is_covered_and_documented():
    assert sorted(library.entries()) == sorted([*NAMES, *BOUGHT])
    for name, entry in library.entries().items():
        for key in ("título", "montaje", "caras") if name in BOUGHT else ("título", "imprime", "tornillos", "montaje", "caras", "nota"):
            assert entry.meta.get(key), (name, key)


# --- Soportes: taladros alineados con los del servo y enteros en el material -------------------------


@pytest.mark.parametrize("case", [c for c in CASES if c.startswith("soporte")])
def test_bracket_pilots_match_the_ears_and_have_material_around(case):
    r = built(case)
    support, motor = world(r, "c.soporte"), world(r, "servo")
    pilot = 1.0 if case.endswith("pequeno") else 1.3 if case.endswith("grande") else 1.25
    pilots, ears = holes(support, pilot), holes(motor, 1.6)
    assert len(ears) == 4 and len(pilots) >= 4
    for ear in ears:
        match = [p for p in pilots if coaxial(ear, p)]
        assert match, ear
    for f in support.faces():
        if f.geom_type.name != "CYLINDER" or abs(f.radius - pilot) > 1e-4:
            continue
        axis = f.axis_of_rotation
        d, centre = np.array(tuple(axis.direction)), np.array(tuple(f.bounding_box().center()))
        side = np.cross(d, (1.0, 0, 0) if abs(d[0]) < 0.9 else (0, 1.0, 0))
        side /= np.linalg.norm(side)
        other = np.cross(d, side)
        for k in range(12):
            a = 2 * math.pi * k / 12
            q = centre + (pilot + 0.6) * (math.cos(a) * side + math.sin(a) * other)
            assert support.is_inside(Vector(*map(float, q))), (case, q)


@pytest.mark.parametrize("kind", ["l", "u"])
def test_the_servo_hangs_from_its_ears(kind):
    r = built(f"soporte_{kind}")
    support, motor = world(r, "c.soporte"), world(r, "servo")
    way = (0, 1, 0) if kind == "l" else (0, 0, -1)
    assert motor.distance_to(support) < 1e-6  # las orejas apoyan
    assert overlap(motor.moved(Location(tuple(0.3 * v for v in way))), support) > 1  # y no puede pasar de ahí
    assert overlap(motor.moved(Location(tuple(-0.3 * v for v in way))), support) < 1e-6  # entra y sale por delante


# --- Articulación: tope y retención ------------------------------------------------------------------


@pytest.mark.parametrize(("case", "travel"), [("articulacion", 90), ("articulacion_min", 30), ("articulacion_max", 130)])
def test_stop_touches_exactly_at_the_limit(case, travel):
    r = built(case)
    body, rotor = world(r, "c.carcasa"), world(r, "c.rotor")
    assert next(j for j in r.joints if j.name == "c.giro").limits == (-travel, travel)
    for sign in (1, -1):
        at = rotor.rotate(Axis.Z, sign * travel)
        assert overlap(at, body) < 1e-3
        past = rotor.rotate(Axis.Z, sign * (travel + 1.5))
        assert overlap(past, body) > 0.05


@pytest.mark.parametrize("case", ["articulacion", "articulacion_min", "articulacion_max"])
def test_rotor_cannot_come_out(case):
    r = built(case)
    body = world(r, "c.carcasa")
    low, high, rotor, washer, spacer = (world(r, n) for n in ("r1", "r2", "c.rotor", "c.arandela", "c.separador"))
    # Hacia arriba: la arandela, atornillada al eje, empuja el aro interior de abajo, y su aro exterior topa en el hombro.
    assert washer.distance_to(low) < 1e-6 and overlap(washer.moved(Location((0, 0, 0.3))), low) > 0.5
    assert overlap(low.moved(Location((0, 0, 0.3))), body) > 0.5
    # Hacia abajo: el resalte del plato empuja el aro interior de arriba, y su aro exterior topa en el hombro.
    assert rotor.distance_to(high) < 1e-6 and overlap(rotor.moved(Location((0, 0, -0.3))), high) > 0.5
    assert overlap(high.moved(Location((0, 0, -0.3))), body) > 0.5
    # El separador llena el hueco entre los dos aros interiores: apretar el tornillo no los carga de lado.
    assert spacer.distance_to(low) < 1e-6 and spacer.distance_to(high) < 1e-6


def test_seat_holds_the_bearing_both_ways():
    r = built("asiento")
    ring, body, bear = world(r, "c.anillo"), world(r, "c.soporte"), world(r, "r")
    assert overlap(bear.moved(Location((0, 0, 0.3))), ring) > 0.5
    assert overlap(bear.moved(Location((0, 0, -0.3))), body) > 0.5


# --- Pinza -------------------------------------------------------------------------------------------


@pytest.mark.parametrize(("case", "stroke"), [("pinza", 12), ("pinza_min", 8), ("pinza_max", 14)])
def test_gripper_rails_and_lid_hold_the_racks(case, stroke):
    r = built(case)
    body, lid = world(r, "c.cuerpo"), world(r, "c.tapa")
    for name in ("c.cremallera_der", "c.cremallera_izq"):
        rack = world(r, name)
        for move in ((0, 0.6, 0), (0, -0.6, 0), (0, 0, -0.5)):
            assert overlap(rack.moved(Location(move)), body) > 0.5, (name, move)
        assert overlap(rack.moved(Location((0, 0, 0.8))), lid) > 0.5, name
    right, left = world(r, "c.mordaza_der"), world(r, "c.mordaza_izq")
    closed_r, closed_l = right.moved(Location((-stroke, 0, 0))), left.moved(Location((stroke, 0, 0)))
    assert overlap(closed_r, closed_l) < 1e-6 and closed_r.distance_to(closed_l) < 0.8  # cierran casi del todo


@pytest.mark.parametrize("case", ["pinza", "pinza_min", "pinza_max"])
def test_gripper_servo_screws_match(case):
    r = built(case)
    pilots, ears = holes(world(r, "c.cuerpo"), 1.25), holes(world(r, "servo"), 1.6)
    assert len(ears) == 4 and all(any(coaxial(e, p) for p in pilots) for e in ears)


def test_hinge_closes_flat_and_no_further():
    r = built("bisagra")
    fixed, moving = world(r, "c.hoja_fija"), world(r, "c.hoja_movil")
    axis = Axis((0, 0, 4.6), (1, 0, 0))
    shut = moving.rotate(axis, 180)
    assert overlap(shut, fixed) < 1e-3 and shut.distance_to(fixed) < 1e-6
    assert overlap(moving.rotate(axis, 182), fixed) > 0.5


def test_snap_keeps_and_can_be_opened():
    r = built("cierre")
    hook, frame = world(r, "c.macho"), world(r, "c.hembra")
    assert overlap(hook.moved(Location((0, 0, -0.3))), frame) > 0.5  # el diente retiene
    assert overlap(hook.moved(Location((-1.2, 0, -0.3))), frame) < 0.3  # flexado, pasa


# --- Juntar componentes ------------------------------------------------------------------------------


def test_joint_link_joint_bolt_together_without_touching_their_text():
    r = assembly('''  use a = biblioteca.articulacion_giro
  use e = biblioteca.eslabon_hueco
  use b = biblioteca.articulacion_giro
  place a at [0, 0, 0]
  place e on a.rotor.plato.end
  place b on e.eslabon.brida_sup.end
  joint u1 = fixed a.rotor e.eslabon
  joint u2 = fixed e.eslabon b.carcasa''')
    touching(r)
    rotor, link, second = world(r, "a.rotor"), world(r, "e.eslabon"), world(r, "b.carcasa")
    screws = holes(link, 1.7)  # M3 de paso, en la brida redonda
    nut_holes = holes(rotor, 1.7)
    assert len(nut_holes) == 4 and all(any(coaxial(n, s) for s in screws) for n in nut_holes)
    anchors = holes(second, 2.25)
    assert len(anchors) == 4 and all(any(coaxial(a, s) for s in holes(link, 2.25)) for a in anchors)


def test_two_components_in_another_design_and_their_names():
    r = assembly('''  use g = biblioteca.reductora_una_etapa dientes_rueda 40
  use w = biblioteca.rueda diametro 80 mm
  place g at [0, 0, 0]
  place w at [200, 0, 0] mm''')
    names = {p.name for p in r.pieces}
    assert {"g.carcasa", "g.salida", "w.rueda", "w.neumatico"} <= names


# --- Mensajes y ayuda --------------------------------------------------------------------------------


def test_unknown_name_says_what_there_is():
    with pytest.raises(A3DError) as e:
        assembly("  use a = biblioteca.articulacion\n  place a at [0, 0, 0]")
    assert "no existe en la biblioteca «articulacion»" in e.value.message and "articulacion_giro" in (e.value.message + str(e.value.hint))


def test_unknown_measure_and_error_inside_say_which_component():
    with pytest.raises(A3DError) as e:
        assembly("  use a = biblioteca.rueda radio 4 mm\n  place a at [0, 0, 0]")
    assert "biblioteca «rueda»" in e.value.message and "radio" in e.value.message
    with pytest.raises(A3DError) as e:
        assembly("  use a = biblioteca.rueda diametro 40\n  place a at [0, 0, 0]")
    assert e.value.message.startswith("En la biblioteca «rueda»:") and "diametro" in e.value.message


def test_library_has_its_own_topic_and_the_overview_stays_short():
    text = helping.topic("biblioteca")
    assert all(f"• {name} " in text for name in [*NAMES, *BOUGHT])
    assert text.index("servo_mg90s") < text.index("PIEZAS IMPRESAS") < text.index("articulacion_giro")  # Lo comprado, primero
    assert len(helping.overview()) < 10_000 and "tema biblioteca" in helping.overview()


def test_hinge_screw_reaches_its_nut():
    r = built("bisagra")
    assert world(r, "c.tornillo").bounding_box().max.X == pytest.approx(20, abs=0.05)  # la tuerca ocupa de 17,3 a 20


def test_a_library_design_reaches_the_project_with_its_joints(rt, run):
    run("project.new", name="Brazo")
    out = run("forge.create", source='''forgedown 1
assembly "Hombro" {
  use a = biblioteca.articulacion_giro
  use e = biblioteca.eslabon_hueco largo 120 mm
  place a at [0, 0, 0]
  place e on a.rotor.plato.end
  joint union = fixed a.rotor e.eslabon
}''')
    doc = rt.project.document
    assert len(doc.parts) == len(out["pieces"]) == 5
    assert {j.name for j in doc.joints.values()} >= {"a.giro", "union"}


def test_una_entrada_de_una_sola_pieza_se_usa_sola_y_su_texto_se_puede_leer():
    """Visto al diseñar un brazo: `use soporte_servo_l` como único contenido se negaba, y el texto de una entrada no se podía leer."""
    from agent3d.plugins.forge import engine, helping

    built = engine.make_assembly('forgedown 1\nassembly "x" {\n  use s = biblioteca.soporte_servo_l\n  place s at [0, 0, 0]\n}')
    assert [p.name for p in built.pieces] == ["s.soporte"]
    text = helping.topic("soporte_servo_l")
    assert text == helping.topic("biblioteca.soporte_servo_l") and "assembly" in text and "forgedown 1" in text


def test_the_index_is_short_and_the_details_are_asked_by_word():
    whole, motors = helping.topic("biblioteca"), helping.topic("biblioteca motores")
    assert all(n in whole for n in [*NAMES, *BOUGHT]) and len(whole) < 20_000 and "Medidas: " not in whole
    assert "Caras de montaje: " in motors and "• motor" in motors and "bisagra" not in motors
    assert "no hay nada" in helping.topic("biblioteca zanahoria")
