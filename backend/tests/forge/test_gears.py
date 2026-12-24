"""Engranajes: el volumen y los diámetros contra cuentas a mano, la evolvente y su error, el socavado y dos ruedas que engranan."""

from __future__ import annotations

import itertools
import math
import pathlib

import pytest
from build123d import Axis, Location, Shape
from nanocct.BRepAlgoAPI import BRepAlgoAPI_Common

from agent3d.core.errors import A3DError
from agent3d.plugins.forge import engine
from agent3d.plugins.forge.ops import gears
from agent3d.plugins.forge.registry import FUNCS
from agent3d.plugins.forge.units import LENGTH, Q

PI = math.pi
ROOT = pathlib.Path(__file__).parents[3]
BLOCK = "b = add box [40, 30, 10] mm at [0, 0, 0]\n"


def make(body: str, params=None, **more):
    return engine.make(f'forgedown 1\npart "Prueba" {{\n{body}\n}}', params, **more)


def volume(body: str, **more) -> float:
    return make(body, **more).body.volume


def fails(body: str, **more) -> A3DError:
    with pytest.raises(A3DError) as caught:
        make(body, **more)
    return caught.value


def inv(angle: float) -> float:
    return math.tan(angle) - angle


def tooth_area(module: float, teeth: int, pressure: float = 20.0, gap: float = 0.0, shift: float = 0.0) -> float:
    """El área del perfil exacto a mano: por cada diente, el arco de la punta, el del fondo y los dos flancos de evolvente
    (Green: ½∮(x·dy − y·dx); el de la evolvente de radio base rb es rb²·(t³−t0³)/3 y la recta radial no suma)."""
    alpha = math.radians(pressure)
    base = module * teeth / 2 * math.cos(alpha)
    tip, root = module * (teeth / 2 + 1 + shift), module * (teeth / 2 - 1.25 + shift)
    half = (PI / 2 + 2 * shift * math.tan(alpha)) / teeth - gap / (module * teeth)
    half_base = half + inv(alpha)
    start = max(base, root)
    alpha0 = math.acos(base / start) if start > base + 1e-12 else 0.0
    alpha_tip = math.acos(base / tip)
    half_root = half_base - inv(alpha0)
    half_tip = half_base - inv(alpha_tip)
    roll0, roll_tip = math.tan(alpha0), math.tan(alpha_tip)
    step = 2 * PI / teeth
    each = base * base * (roll_tip**3 - roll0**3) / 3 + tip * tip * half_tip + root * root * (step / 2 - half_root)
    return teeth * each


def crossings(body, radius: float) -> list[float]:
    """Los ángulos, en grados, donde el borde de abajo corta ese círculo."""
    face = next(f for f in body.shape.faces() if f.geom_type.name == "PLANE" and abs(f.center().Z) < 1e-6)
    out = []
    for wire in (face.outer_wire(), *face.inner_wires()):
        for edge in wire.edges():
            if edge.geom_type.name == "CIRCLE":
                continue  # Un arco con ese mismo radio no corta: se queda a un lado o encima
            a, b = edge.position_at(0), edge.position_at(1)
            ra, rb = math.hypot(a.X, a.Y), math.hypot(b.X, b.Y)
            if (ra - radius) * (rb - radius) < 0:
                low, high = 0.0, 1.0  # Por mitades: el flanco es una curva
                for _ in range(40):
                    t = (low + high) / 2
                    p = edge.position_at(t)
                    low, high = (t, high) if (math.hypot(p.X, p.Y) - radius) * (ra - radius) > 0 else (low, t)
                out.append(math.degrees(math.atan2(p.Y, p.X)))
    return sorted(out)


def thickness_at(body, radius: float) -> float:
    """Lo que mide el diente, en arco, a esa altura: la rueda tiene un diente centrado en el ángulo 0."""
    near = sorted(((a + 180) % 360) - 180 for a in crossings(body, radius))
    below = max(x for x in near if x < 0)
    above = min(x for x in near if x > 0)
    return math.radians(above - below) * radius


def common_volume(first, second) -> float:
    job = BRepAlgoAPI_Common(first.wrapped, second.wrapped)
    job.Build()
    found = Shape.cast(job.Shape())
    return float(sum(s.volume for s in found.solids()))


# --- Cuentas a mano ----------------------------------------------------------------------------------


def test_gear_volume_matches_the_hand_count():
    cases = [
        ("module 2 mm teeth 20 h 8 mm at [0, 0, 0]", (2, 20, 8.0, 20.0, 0.0, 0.0, None)),
        ("module 2 mm teeth 20 h 8 mm bore 6 mm at [0, 0, 0]", (2, 20, 8.0, 20.0, 0.0, 0.0, 6.0)),
        ("module 2 mm teeth 24 h 6 mm pressure 25 deg gap 0.2 mm shift 0.3 bore 8 mm at [0, 0, 0]", (2, 24, 6.0, 25.0, 0.2, 0.3, 8.0)),
        ("module 3 mm teeth 12 h 5 mm shift 0.4 at [0, 0, 0]", (3, 12, 5.0, 20.0, 0.0, 0.4, None)),
        ("module 1.5 mm teeth 60 h 4 mm at [0, 0, 0]", (1.5, 60, 4.0, 20.0, 0.0, 0.0, None)),
        ("module 0.2 cm teeth 18 h 1 cm at [0, 0, 0]", (2, 18, 10.0, 20.0, 0.0, 0.0, None)),
    ]
    for text, (module, teeth, width, pressure, gap, shift, bore) in cases:
        want = tooth_area(module, teeth, pressure, gap, shift) * width
        if bore is not None:
            want -= PI * (bore / 2) ** 2 * width
        assert volume("r = add gear " + text) == pytest.approx(want, rel=2e-3), text


def test_outer_and_pitch_diameters_match_the_count():
    """El diámetro exterior es módulo × (dientes + 2) y el de paso módulo × dientes: se miden en la pieza."""
    for teeth, shift, gap in ((20, 0.0, 0.0), (31, 0.0, 0.0), (24, 0.35, 0.2), (40, 0.0, 0.3)):
        out = make(f"r = add gear module 2 mm teeth {teeth} h 5 mm shift {shift} gap {gap} mm at [0, 0, 0]")
        outer = 2 * max(math.hypot(v.X, v.Y) for v in out.body.shape.vertices())
        assert outer == pytest.approx(2 * (teeth + 2 + 2 * shift), abs=1e-6)
        pitch = 2 * teeth  # módulo 2
        want = 2 * (PI / 2 + 2 * shift * math.tan(math.radians(20))) - gap
        assert thickness_at(out.body, pitch / 2) == pytest.approx(want, abs=0.01)


def test_the_flanks_are_real_involutes_with_a_known_error():
    """Cada flanco es la evolvente del círculo base; se aparta de ella menos de 0,002 mm, también en módulos grandes."""
    module, teeth = 2.0, 20
    out = make(f"r = add gear module {module} mm teeth {teeth} h 4 mm at [0, 0, 0]")
    wheel = gears.wheel(module, teeth, 20.0, 0.0, 0.0)
    # La mitad de lo que mide el diente, a varias alturas, contra la evolvente exacta
    for radius in (wheel.base + 0.05, 19.5, wheel.pitch, 21.0, wheel.tip - 0.05):
        exact = wheel.half_base - inv(math.acos(wheel.base / radius))
        assert thickness_at(out.body, radius) / 2 / radius == pytest.approx(exact, abs=0.0006), radius
    # No son triángulos: a media altura, el diente se separa de la recta que uniría su base con su punta
    low, high, middle = wheel.base + 0.05, wheel.tip - 0.05, wheel.pitch
    half_low = wheel.half_base - inv(math.acos(wheel.base / low))
    half_high = wheel.half_base - inv(math.acos(wheel.base / high))
    straight = half_low + (half_high - half_low) * (middle - low) / (high - low)
    exact = wheel.half_base - inv(math.acos(wheel.base / middle))
    assert abs(straight - exact) * middle > 0.05, "una recta no daría la evolvente"
    # El error de la aproximación: lo que se aparta cada flanco de la evolvente exacta, a la misma altura
    for size, count, angle, shift in ((1, 20, 20, 0), (2, 8, 20, 0.55), (10, 12, 20, 0.3), (10, 14, 25, 0)):
        some = gears.wheel(size, count, angle, 0.0, shift)
        edges = [e for e in gears.outline(some).edges() if e.geom_type.name == "BSPLINE"]
        assert len(edges) == 2 * count, "una sola curva por flanco"
        worst = 0.0
        for edge in edges[:4]:
            for k in range(41):
                p = edge.position_at(k / 40)
                radius, around = math.hypot(p.X, p.Y), math.atan2(p.Y, p.X)
                side = abs((around + some.step / 2) % some.step - some.step / 2)
                worst = max(worst, abs(side - some.half_base + inv(math.acos(min(1.0, some.base / radius)))) * radius)
        assert worst < gears.TOL, f"módulo {size}: {worst:.5f} mm"


def test_small_pinions_turn_inside_a_ring():
    """Una planetaria corriente: corona de 60 con piñón de 21, el mínimo que dice `ring_pinion`."""
    out = make("let z = ring_pinion(60)\nr = add gear module 1 mm teeth z h 3 mm at [0, 0, 0]\nmust size.x < 24 mm")
    assert out.body.volume == pytest.approx(tooth_area(1, 21, 20.0, 0.0, 0.0) * 3, rel=1e-3)
    ring = make("c = add gear module 1 mm teeth 60 h 3 mm internal outer 70 mm at [0, 0, 0]").body.shape
    for k in range(4):
        turn = 360 / 60 * k / 4
        wheel = make(f"r = add gear module 1 mm teeth 21 h 3 mm at [19.5 mm, 0, 0] turn {180 / 21 + turn * 60 / 21} deg").body.shape
        assert common_volume(ring.rotate(Axis.Z, turn), wheel) < 2e-2, k


# --- Nombres, sitio y unidades ------------------------------------------------------------------------


def test_gear_names_and_what_is_built_on_them():
    body = (
        BLOCK + "r = add gear module 2 mm teeth 20 h 6 mm bore 5 mm on b.top at [0, 0] mm\n"
        "eje = add cylinder d 8 mm h 4 mm on r.end at [0, 0] mm\n"
        "h = hole 3 mm on b.top at [16, 10] mm\n"
    )
    out = make(body)
    gear_volume = tooth_area(2, 20) * 6 - PI * 2.5**2 * 6
    assert out.body.volume == pytest.approx(12000 + gear_volume + PI * 16 * 4 - PI * 1.5**2 * 10, rel=2e-3)
    assert out.body.find("b", "top"), "la cara de la caja sigue valiendo con la rueda encima"
    assert out.body.find("r", "bore")[0].faces[0].geom_type.name == "CYLINDER"
    assert out.body.shape.bounding_box().max.Z == pytest.approx(20), "el vástago sale de la cara de arriba de la rueda"


def test_gear_in_cut_and_keep_and_off_its_origin():
    """Una rueda vale para quitar y para dejar solo; colocada en otro sitio, sus medidas siguen la cuenta."""
    one = tooth_area(2, 20) * 8
    box = "b = add box [60, 60, 8] mm at [0, 0, 0]\n"
    assert volume(box + "g = cut gear module 2 mm teeth 20 h 20 mm at [0, 0, 0]") == pytest.approx(28800 - one, rel=2e-3)
    assert volume(box + "g = keep gear module 2 mm teeth 20 h 20 mm at [0, 0, 0]") == pytest.approx(one, rel=2e-3)
    far = make("r = add gear module 2 mm teeth 21 h 5 mm at [10, -20, 3] mm turn 15 deg")
    shape = far.body.shape
    corners = list(shape.vertices())
    radius = max(math.hypot(v.X - 10, v.Y + 20) for v in corners)
    assert 2 * radius == pytest.approx(2 * 23, abs=1e-3), "veintiún dientes, módulo 2: Ø46 mm"
    box3 = shape.bounding_box()
    assert box3.min.Z == pytest.approx(3) and box3.max.Z == pytest.approx(8), "crece hacia +z desde su base"
    assert box3.min.X < 10 - 20 and box3.max.X > 10 + 20 and box3.min.Y < -40 and box3.max.Y > 0
    centred = make("r = add gear module 2 mm teeth 20 h 5 mm center at [0, 0, 0]")
    assert centred.body.shape.bounding_box().min.Z == pytest.approx(-2.5), "con center, mitad a cada lado"
    assert volume("r = add gear module 0.2 cm teeth 20 h 0.5 cm at [0, 0, 0]") == pytest.approx(volume("r = add gear module 2 mm teeth 20 h 5 mm at [0, 0, 0]"))


# --- Lo que no se puede hacer -----------------------------------------------------------------------


def test_gear_refuses_what_cannot_be_built():
    undercut = fails("r = add gear module 2 mm teeth 12 h 8 mm at [0, 0, 0]")
    assert "socavado" in undercut.message and "shift" in undercut.hint and "18 dientes" in undercut.hint
    assert "0,2981" in undercut.hint
    assert volume("r = add gear module 2 mm teeth 12 shift 0.3 h 8 mm at [0, 0, 0]") > 0, "con el desplazamiento que dice, sale"
    none = fails("r = add gear module 2 mm teeth 4 h 8 mm at [0, 0, 0]")
    assert "no hay rueda" in none.message and "8 dientes" in none.hint
    pointed = fails("r = add gear module 2 mm teeth 20 shift 2 h 8 mm at [0, 0, 0]")
    assert "en punta" in pointed.message and "shift" in pointed.hint
    assert volume("r = add gear module 2 mm teeth 20 shift 1 h 8 mm at [0, 0, 0]") > 0, "con el desplazamiento que dice, sale"
    big = fails("r = add gear module 2 mm teeth 20 h 8 mm bore 36 mm at [0, 0, 0]")
    assert "no cabe" in big.message and "35 mm" in big.hint
    thick = fails("r = add gear module 2 mm teeth 20 h 8 mm gap 4 mm at [0, 0, 0]")
    assert "desaparece" in thick.message and "gap" in thick.hint
    assert "negativa" in fails("r = add gear module 2 mm teeth 20 h 8 mm gap -1 mm at [0, 0, 0]").message
    assert "ángulo de presión" in fails("r = add gear module 2 mm teeth 20 pressure 90 deg h 8 mm at [0, 0, 0]").message
    assert "de 4 a 200" in fails("r = add gear module 2 mm teeth 300 h 8 mm at [0, 0, 0]").message
    assert "falta `h`" in fails("r = add gear module 2 mm teeth 20 at [0, 0, 0]").message
    assert "le falta la unidad" in fails("r = add gear module 2 teeth 20 h 8 mm at [0, 0, 0]").message


def test_axis_distance_by_hand_and_its_refusals():
    out = make("let a = axis_distance(2 mm, 20, 40)\nmust a == 60 mm\nr = add gear module 2 mm teeth 20 h 4 mm at [0, 0, 0]")
    assert out.checks[0]["ok"] and out.checks[0]["value"] == "60 mm"
    shifted = make("let a = axis_distance(2 mm, 12, 24, 0.3, 0.3)\nmust a > 37.08 mm\nmust a < 37.09 mm\nr = add gear module 2 mm teeth 12 shift 0.3 h 4 mm at [0, 0, 0]")
    assert all(c["ok"] for c in shifted.checks)
    # La distancia de trabajo sale de la de referencia por el ángulo de presión de trabajo: inv(αw) = inv(α) + 2·tan(α)·Σx / (z1+z2)
    alpha = math.radians(20)
    target = inv(alpha) + 2 * math.tan(alpha) * 0.6 / 36
    low, high = 0.0, PI / 2 - 1e-6
    for _ in range(80):
        middle = (low + high) / 2
        low, high = (middle, high) if inv(middle) < target else (low, middle)
    assert float(shifted.checks[0]["value"].split()[0].replace(",", ".")) == pytest.approx(2 * 36 / 2 * math.cos(alpha) / math.cos(low), abs=0.005)
    assert "socavado" in fails("let a = axis_distance(2 mm, 12, 24)\nr = add gear module 2 mm teeth 20 h 4 mm at [0, 0, 0]").message
    cut = fails("let a = axis_distance(2 mm, 20, 40, 1, 1)\nr = add gear module 2 mm teeth 20 h 4 mm at [0, 0, 0]")
    assert "toca el fondo" in cut.message and "desplazamiento" in cut.hint
    assert "longitud" in fails("let a = axis_distance(2, 20, 40)\nr = add gear module 2 mm teeth 20 h 4 mm at [0, 0, 0]").message
    assert "ángulo" in fails("let a = axis_distance(2 mm, 20, 40, 0, 0, 3 mm)\nr = add gear module 2 mm teeth 20 h 4 mm at [0, 0, 0]").message
    assert "entero" in fails("let a = axis_distance(2 mm, 20.5, 40)\nr = add gear module 2 mm teeth 20 h 4 mm at [0, 0, 0]").message


def test_two_gears_mesh_without_cutting_each_other():
    """Dos ruedas de 20 y 40 dientes a su distancia no se cortan en ninguna posición de giro; más cerca, sí."""
    first = make("r = add gear module 2 mm teeth 20 h 8 mm at [0, 0, 0]").body.shape
    second = make("r = add gear module 2 mm teeth 40 h 8 mm at [0, 0, 0]").body.shape
    distance = 60.0
    phase = PI - (math.ceil(40 / 2) - 0.5) * (2 * PI / 40)  # media muesca, para que el diente entre en el hueco
    for step in range(8):
        turn = math.radians(step * 360 / (8 * 20))
        one = first.rotate(Axis.Z, math.degrees(turn))
        two = second.rotate(Axis.Z, math.degrees(phase) - math.degrees(turn) * 20 / 40).moved(Location((distance, 0, 0)))
        assert common_volume(one, two) < 1e-6, f"se cortan a {math.degrees(turn):.1f}° de giro"
    close = second.moved(Location((59.5, 0, 0)))
    assert common_volume(first, close) > 1.0, "acercarlas 0,5 mm sí las corta: la prueba mira lo que toca"
    wrong = second.rotate(Axis.Z, 0.0).moved(Location((distance, 0, 0)))
    assert common_volume(first, wrong) > 10.0, "con el diente contra el diente se cortan"


def test_shifted_wheels_mesh_at_the_distance_that_axis_distance_gives():
    first = make("r = add gear module 2 mm teeth 12 shift 0.3 h 6 mm at [0, 0, 0]").body.shape
    second = make("r = add gear module 2 mm teeth 24 shift 0.3 h 6 mm at [0, 0, 0]").body.shape
    distance = FUNCS["axis_distance"].run(Q(2.0, LENGTH), Q(12.0), Q(24.0), Q(0.3), Q(0.3)).v
    phase = PI - (math.ceil(24 / 2) - 0.5) * (2 * PI / 24)
    for step in range(6):
        turn = math.radians(step * 360 / (6 * 12))
        one = first.rotate(Axis.Z, math.degrees(turn))
        two = second.rotate(Axis.Z, math.degrees(phase) - math.degrees(turn) * 12 / 24).moved(Location((distance, 0, 0)))
        assert common_volume(one, two) < 1e-6
    assert common_volume(first, second.moved(Location((36.0, 0, 0)))) > 5.0, "a la distancia sin desplazamiento, se cortan"


# --- Corona interior y cremallera -------------------------------------------------------------------


def ring_hole_area(module: float, teeth: int, pressure: float = 20.0, gap: float = 0.0) -> float:
    """El área del hueco de una corona interior, a mano: los arcos de punta y fondo y los flancos de evolvente."""
    alpha = math.radians(pressure)
    pitch, base = module * teeth / 2, module * teeth / 2 * math.cos(alpha)
    tip, root = pitch - module, pitch + 1.25 * module
    half = PI / (2 * teeth) - gap / (module * teeth)
    half_tip = half - inv(alpha) + inv(math.acos(base / tip))
    half_root = half - inv(alpha) + inv(math.acos(base / root))
    roll_tip, roll_root = math.tan(math.acos(base / tip)), math.tan(math.acos(base / root))
    step = 2 * PI / teeth
    return teeth * (tip * tip * half_tip + base * base * (roll_root**3 - roll_tip**3) / 3 + root * root * (step / 2 - half_root))


def test_internal_ring_by_hand_and_its_parts():
    out = make("k = add gear module 2 mm teeth 48 h 8 mm internal outer 110 mm gap 0.2 mm at [0, 0, 0]")
    want = (PI * 55**2 - ring_hole_area(2, 48, 20.0, 0.2)) * 8
    assert out.body.volume == pytest.approx(want, rel=2e-3)  # el tramo recto va por el lado del diente: pierde menos del 0,2 %
    assert thickness_at(out.body, 48) == pytest.approx(PI * 2 / 2 - 0.2, abs=0.01), "en el círculo de paso el diente mide medio paso menos la holgura"
    box = out.body.shape.bounding_box()
    assert (box.min.X, box.max.X, box.min.Z, box.max.Z) == pytest.approx((-55, 55, 0, 8), abs=1e-5)
    assert out.body.find("k", "outer")[0].faces[0].geom_type.name == "CYLINDER"
    assert out.body.find("k", "start") and out.body.find("k", "end") and out.body.find("k", "sides")


def test_internal_ring_meshes_with_a_pinion():
    """Una corona de 48 dientes y un piñón de 36 engranan a (48 − 36)·módulo/2 sin cortarse; más cerca, sí."""
    ring = make("k = add gear module 2 mm teeth 48 h 6 mm internal outer 120 mm at [0, 0, 0]").body.shape
    pinion = make("r = add gear module 2 mm teeth 36 h 6 mm at [0, 0, 0]").body.shape
    distance = 2 * (48 - 36) / 2
    phase = PI - (math.ceil(48 / 2) - 0.5) * (2 * PI / 48)
    for step in range(5):
        turn = math.radians(step * 360 / (5 * 36))
        one = pinion.rotate(Axis.Z, math.degrees(turn))
        two = ring.rotate(Axis.Z, math.degrees(phase) + math.degrees(turn) * 36 / 48).moved(Location((distance, 0, 0)))
        assert common_volume(one, two) < 1e-5, "en una corona las dos ruedas giran hacia el mismo lado"
    assert common_volume(pinion, ring.moved(Location((distance - 0.5, 0, 0)))) > 50.0
    assert common_volume(pinion, ring.moved(Location((distance, 0, 0)))) > 50.0, "con el diente contra el diente se cortan"


def test_internal_ring_refuses_what_cannot_be_built():
    assert "necesita `outer`" in fails("k = add gear module 2 mm teeth 48 h 8 mm internal at [0, 0, 0]").message
    few = fails("k = add gear module 2 mm teeth 20 h 8 mm internal outer 60 mm at [0, 0, 0]")
    assert "círculo base" in few.message and "34 dientes" in few.hint
    assert "no deja pared" in fails("k = add gear module 2 mm teeth 48 h 8 mm internal outer 100 mm at [0, 0, 0]").message
    assert "no lleva" in fails("k = add gear module 2 mm teeth 48 h 8 mm internal outer 120 mm bore 5 mm at [0, 0, 0]").message
    assert "no lleva" in fails("k = add gear module 2 mm teeth 48 h 8 mm internal outer 120 mm shift 0.2 at [0, 0, 0]").message
    assert "no pueden ir juntos" in fails("k = add gear module 2 mm teeth 20 h 8 mm internal rack at [0, 0, 0]").message
    assert "`outer` es para la corona" in fails("k = add gear module 2 mm teeth 20 h 8 mm outer 50 mm at [0, 0, 0]").message


def rack_area(module: float, teeth: int, pressure: float, gap: float, back: float) -> float:
    """El área de la cremallera, a mano: el cuerpo y, encima, los trapecios de los dientes."""
    alpha = math.radians(pressure)
    pitch = PI * module
    tooth = pitch / 2 - gap
    return teeth * (pitch * back + 2.25 * module * (tooth + 0.25 * module * math.tan(alpha)))


def test_rack_by_hand_and_its_position():
    out = make("c = add gear module 2 mm teeth 8 h 20 mm rack back 5 mm at [0, 0, 0]")
    assert out.body.volume == pytest.approx(rack_area(2, 8, 20.0, 0.0, 5.0) * 20, rel=1e-6), "los flancos son rectos: no hay aproximación"
    box = out.body.shape.bounding_box()
    assert box.min.X == pytest.approx(-4 * PI * 2) and box.max.X == pytest.approx(4 * PI * 2), "de largo son los dientes por el paso"
    assert box.max.Y == pytest.approx(2) and box.min.Y == pytest.approx(-2.5 - 5), "la línea de paso es el eje X: la punta a +módulo"
    assert (box.min.Z, box.max.Z) == pytest.approx((0, 20))
    default = make("c = add gear module 2 mm teeth 8 h 20 mm rack at [0, 0, 0]")
    assert default.body.volume == pytest.approx(rack_area(2, 8, 20.0, 0.0, 4.0) * 20, rel=1e-6), "sin back, dos módulos"
    # El diente mide medio paso en la línea de paso, menos la holgura
    with_gap = make("c = add gear module 2 mm teeth 8 h 20 mm rack gap 0.3 mm at [0, 0, 0]")
    assert with_gap.body.volume == pytest.approx(rack_area(2, 8, 20.0, 0.3, 4.0) * 20, rel=1e-6)
    assert "cremallera no lleva" in fails("c = add gear module 2 mm teeth 8 h 20 mm rack outer 50 mm at [0, 0, 0]").message
    assert "en punta" in fails("c = add gear module 2 mm teeth 8 h 20 mm rack pressure 60 deg gap 3 mm at [0, 0, 0]").message
    assert "en punta" in fails("c = add gear module 2 mm teeth 8 h 20 mm rack gap 1.8 mm at [0, 0, 0]").message
    assert "se tocan en el fondo" in fails("c = add gear module 2 mm teeth 8 h 20 mm rack pressure 35 deg at [0, 0, 0]").message


def test_rack_meshes_with_a_wheel():
    """Un piñón de 20 dientes rueda por la cremallera: se gira el piñón y se corre la cremallera lo mismo que rueda."""
    bar = make("c = add gear module 2 mm teeth 10 h 6 mm rack at [0, 0, 0]").body.shape
    wheel = make("r = add gear module 2 mm teeth 20 h 6 mm at [0, 0, 0]").body.shape
    radius = 20.0
    for step in range(4):
        turn = math.radians(step * 360 / (4 * 20))
        one = wheel.rotate(Axis.Z, math.degrees(turn)).moved(Location((0, radius, 0)))
        two = bar.moved(Location((radius * turn, 0, 0)))
        assert common_volume(one, two) < 1e-6, f"se cortan a {math.degrees(turn):.1f}° de giro"
    up = bar.moved(Location((0, 0.5, 0)))
    assert common_volume(wheel.moved(Location((0, radius, 0))), up) > 1.0, "subirla 0,5 mm hacia el piñón sí las corta"


# --- La muestra --------------------------------------------------------------------------------------


def test_the_gear_sample_holds_its_range_and_is_edited(run):
    source = (ROOT / "examples/forgedown/engranaje.forge").read_text(encoding="utf-8")
    pid = run("forge.create", source=source)["part"]
    first = run("forge.read", part=pid, faces=True)
    assert first["checks_ok"] and first["size"][2] == pytest.approx(8)
    assert {"rueda.bore", "rueda.end", "rueda.start", "rueda.sides"} <= set(first["face_ids"])
    out = run("forge.edit", part=pid, params={"modulo": 3, "dientes": 30})
    assert out["size"][0] == pytest.approx(3 * 32) and out["size"][2] == pytest.approx(8)
    tried = run("forge.try", part=pid, count=6)
    assert tried["ok"], tried["failed"]
    assert not tried["rules_broken"]


@pytest.mark.parametrize("corner", list(itertools.product((1.0, 3.0), (18, 40), (0.0, 0.3), (3.0, 10.0))))
def test_the_gear_sample_builds_at_its_corners(corner):
    module, teeth, gap, bore = corner
    out = make(f"r = add gear module {module} mm teeth {teeth} h 6 mm gap {gap} mm bore {bore} mm at [0, 0, 0]")
    assert out.body.volume == pytest.approx(tooth_area(module, teeth, 20.0, gap, 0.0) * 6 - PI * (bore / 2) ** 2 * 6, rel=2e-3)
