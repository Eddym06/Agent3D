"""Restricciones en dibujos planos: relaciones en vez de coordenadas, grados de libertad, contradicciones y nombres."""

from __future__ import annotations

import math
import pathlib

import pytest

from agent3d.core.errors import A3DError
from agent3d.plugins.forge import engine, with_params

PI = math.pi


def make(body: str, params=None, **more):
    return engine.make(f'forgedown 1\npart "Prueba" {{\n{body}\n}}', params, **more)


def fails(body: str, **more) -> A3DError:
    with pytest.raises(A3DError) as caught:
        make(body, **more)
    return caught.value


def owned(out) -> bool:
    return all(any(face in root.faces for root in out.body.roots) for face in out.body.shape.faces())


def labels(out) -> set[str]:
    return {name for root in out.body.roots for name in root.names}


def box(out):
    b = out.body.shape.bounding_box()
    return (b.min.X, b.min.Y, b.min.Z, b.max.X, b.max.Y, b.max.Z)


RECTANGLE = """raw = trace [[0, 0], [51, 2], [49, 31], [-2, 28]] mm
base = constrain raw [horizontal(side[0]), vertical(side[1]), horizontal(side[2]), vertical(side[3]), coincident(side[0].start, origin), distance(side[0], 5 cm), distance(side[1], 30 mm)]"""


# --- Tres dibujos con solución conocida -------------------------------------------------------------


def test_three_drawings_with_known_solution_by_hand():
    # 1) Rectángulo torcido: 50 mm × 30 mm, anclado en el origen y en mm aunque una medida vaya en cm.
    out = make(RECTANGLE + "\nplaca = add base h 2 mm at [0, 0, 0]")
    assert out.body.volume == pytest.approx(50 * 30 * 2, abs=1e-4)
    assert box(out) == pytest.approx((0, 0, 0, 50, 30, 2), abs=1e-5)
    assert out.notes == [] and owned(out)
    assert {"placa|raw.side[0]", "placa|raw.side[1]", "placa|raw.side[2]", "placa|raw.side[3]"} <= labels(out)
    front = next(root.faces[0] for root in out.body.roots if "placa|raw.side[0]" in root.names)
    assert front.center().X == pytest.approx(25, abs=1e-5) and front.center().Y == pytest.approx(0, abs=1e-5)

    # 2) Trapecio con ángulo de 135°: base 40, alto 30, base de arriba 10; área (40 + 10)/2 × 30 = 750.
    trapezoid = """raw = trace [[0, 0], [41, -2], [12, 32], [-2, 29]] mm
base = constrain raw [coincident(side[0].start, origin), horizontal(side[0]), vertical(side[3]), distance(side[0], 4 cm), distance(side[3], 3 cm), horizontal(side[2]), angle(side[0], side[1], 135 deg)]
perfil = add base h 2 mm at [0, 0, 0]"""
    out = make(trapezoid)
    assert out.body.volume == pytest.approx(750 * 2, abs=1e-4)
    assert box(out) == pytest.approx((0, 0, 0, 40, 30, 2), abs=1e-5)
    assert out.notes == [] and owned(out) and "perfil|raw.side[0]" in labels(out)

    # 3) Placa con una esquina redondeada: ancho × fondo menos el cuarto de círculo que falta.
    rounded = """param ancho = 70 mm in 50..90
param fondo = 44 mm in 30..60
param radio = 8 mm in 4..12
raw = trace [[2 mm, -1 mm, radio], [ancho + 3 mm, 2 mm], [ancho - 1 mm, fondo + 2 mm], [-2 mm, fondo - 1 mm]]
base = constrain raw [horizontal(side[0]), horizontal(side[2]), vertical(side[1]), vertical(side[3]), tangent(corner[0], side[0]), tangent(corner[0], side[3]), radius(corner[0], radio), distance(side[2], ancho), distance(side[1], fondo), distance(origin, side[0], 0 mm), distance(origin, side[3], 0 mm)]
placa = add base h 2 mm at [0, 0, 0]"""
    out = make(rounded)
    area = 70 * 44 - 8 * 8 * (1 - PI / 4)
    assert out.body.volume == pytest.approx(area * 2, rel=1e-7)
    assert box(out) == pytest.approx((0, 0, 0, 70, 44, 2), abs=1e-4)
    assert out.notes == [] and owned(out)
    assert {"placa|raw.side[0]", "placa|raw.corner[0]"} <= labels(out)
    corner = next(root.faces[0] for root in out.body.roots if "placa|raw.corner[0]" in root.names)
    cb = corner.bounding_box()
    assert (cb.min.X, cb.min.Y) == pytest.approx((0, 0), abs=1e-4) and (cb.max.X, cb.max.Y) == pytest.approx((8, 8), abs=1e-4)


def test_every_relation_works_together():
    # Simetría, paralelo e igual: trapecio isósceles de bases 60 y 30 y alto 40, centrado.
    trapezoid = """raw = trace [[-29, -18], [32, -21], [16, 22], [-16, 19]] mm
base = constrain raw [symmetry(side[0].start, side[0].end, y), distance(side[0], 60 mm), distance(origin, side[0], 20 mm), symmetry(side[2].start, side[2].end, y), distance(side[2], 30 mm), distance(side[2].start, side[0], 40 mm), parallel(side[2], side[0]), equal(side[1], side[3])]
p = add base h 2 mm at [0, 0, 0]"""
    out = make(trapezoid)
    assert out.body.volume == pytest.approx((60 + 30) / 2 * 40 * 2, abs=1e-4)
    assert box(out) == pytest.approx((-30, -20, 0, 30, 20, 2), abs=1e-5) and out.notes == []

    # Rectángulo con paralelo y perpendicular, y longitud de un tramo.
    rectangle = """raw = trace [[0, 0], [41, 2], [42, 22], [-1, 20]] mm
base = constrain raw [coincident(side[0].start, origin), horizontal(side[0]), distance(side[0], 40 mm), perpendicular(side[0], side[1]), distance(side[1], 20 mm), parallel(side[2], side[0]), distance(side[2], 40 mm), perpendicular(side[3], side[0])]
p = add base h 2 mm at [0, 0, 0]"""
    out = make(rectangle)
    assert out.body.volume == pytest.approx(40 * 20 * 2, abs=1e-4)
    assert box(out) == pytest.approx((0, 0, 0, 40, 20, 2), abs=1e-5) and out.notes == []

    # Círculo: centro coincidente con el origen y radio.
    circle = """raw = circle d 20 mm at [2, 3] mm
base = constrain raw [coincident(side[0].center, origin), radius(side[0], 15 mm)]
p = add base h 2 mm at [0, 0, 0]"""
    out = make(circle)
    assert out.body.volume == pytest.approx(PI * 225 * 2, rel=1e-7)
    assert box(out) == pytest.approx((-15, -15, 0, 15, 15, 2), abs=1e-5) and out.notes == []

    # Dos taladros: igual radio y distancia entre centros.
    holes = """a = rect [80, 50] mm
h1 = circle d 8 mm at [15, 2] mm
h2 = circle d 12 mm at [-15, -2] mm
c = minus a h1
c2 = minus c h2
base = constrain c2 [equal(h1.side[0], h2.side[0]), radius(h1.side[0], 5 mm), distance(h1.side[0].center, h2.side[0].center, 30 mm)]
p = add base h 2 mm at [0, 0, 0]"""
    out = make(holes)
    assert out.body.volume == pytest.approx((80 * 50 - 2 * PI * 25) * 2, rel=1e-5)
    assert box(out) == pytest.approx((-40, -25, 0, 40, 25, 2), abs=1e-4)
    assert {"p|a.side[0]", "p|h1.side[0]", "p|h2.side[0]"} <= labels(out) and owned(out)

    # Distancia entre dos puntos, con un triángulo de lados 30, 20 y 25.
    triangle = """raw = trace [[1, 0], [31, 2], [18, 20]] mm
base = constrain raw [coincident(side[0].start, origin), horizontal(side[0]), distance(side[0].start, side[0].end, 30 mm), distance(side[1].start, side[1].end, 20 mm), distance(side[2].start, side[2].end, 25 mm)]
p = add base h 2 mm at [0, 0, 0]"""
    out = make(triangle)
    semi = (30 + 20 + 25) / 2
    area = math.sqrt(semi * (semi - 30) * (semi - 20) * (semi - 25))
    assert out.body.volume == pytest.approx(area * 2, abs=1e-4)
    assert out.notes == [] and box(out)[4] > 0


# --- Faltan relaciones: la solución más cercana y qué puntos quedan sueltos ------------------------


def test_incomplete_sketch_explains_loose_points_and_solves_nearest():
    body = """raw = trace [[0, 0], [51, 2], [49, 31], [-2, 28]] mm
base = constrain raw [horizontal(side[0]), vertical(side[1]), horizontal(side[2]), vertical(side[3])]
p = add base h 2 mm at [0, 0, 0]"""
    out = make(body)
    # Lo más cercano a los puntos escritos: y = 1 y 29,5; x = -1 y 50.
    assert box(out) == pytest.approx((-1, 1, 0, 50, 29.5, 2), abs=1e-5)
    assert out.body.volume == pytest.approx(51 * 28.5 * 2, abs=1e-4)
    note = " ".join(out.notes)
    assert "4 grados de libertad" in note and "quedan 4 grados de libertad" in out.steps[1]["text"]
    for name in ("raw.side[0].start", "raw.side[1].start", "raw.side[2].start", "raw.side[3].start"):
        assert name in note

    # Sólo el radio de un círculo: queda suelto el centro.
    out = make('raw = circle d 20 mm at [2, 3] mm\nbase = constrain raw [radius(side[0], 12 mm)]\np = add base h 2 mm at [0, 0, 0]')
    assert box(out) == pytest.approx((-10, -9, 0, 14, 15, 2), abs=1e-5)
    assert out.body.volume == pytest.approx(PI * 144 * 2, rel=1e-7)
    assert "2 grados de libertad" in " ".join(out.notes) and "raw.side[0].center" in " ".join(out.notes)

    # Sólo el centro: queda suelto el radio.
    out = make('raw = circle d 20 mm at [2, 3] mm\nbase = constrain raw [coincident(side[0].center, origin)]\np = add base h 2 mm at [0, 0, 0]')
    assert box(out) == pytest.approx((-10, -10, 0, 10, 10, 2), abs=1e-5)
    assert "1 grado de libertad" in " ".join(out.notes) and "el radio de raw.side[0]" in " ".join(out.notes)

    # Un rectángulo al que sólo se le fija el largo del lado de abajo: se estira por igual a izquierda y derecha.
    out = make("raw = rect [40, 20] mm\nbase = constrain raw [distance(side[0], 50 mm)]\np = add base h 1 mm at [0, 0, 0]")
    assert box(out) == pytest.approx((-25, -10, 0, 25, 10, 1), abs=1e-5)
    assert out.body.volume == pytest.approx(900, abs=1e-4)
    assert "7 grados de libertad" in " ".join(out.notes)


# --- Se contradicen: se dice cuáles y nunca se da por bueno -----------------------------------------


def test_contradictions_name_the_relations_and_refuse_approximations():
    body = """raw = trace [[0, 0], [41, 0], [41, 20], [0, 20]] mm
base = constrain raw [distance(side[0], 50 mm), distance(side[0], 50.004 mm)]"""
    e = fails(body)
    assert "no se cumplen todas las relaciones a 0,001 mm" in e.message
    assert "distance(side[0], 50 mm)" in e.message and "distance(side[0], 50.004 mm)" in e.message
    assert "0,002 mm" in e.message and "se contradicen" in (e.hint or "")

    impossible = """raw = trace [[0, 0], [10, 1], [5, 8]] mm
base = constrain raw [coincident(side[0].start, origin), horizontal(side[0]), distance(side[0], 100 mm), distance(side[1], 10 mm), distance(side[2], 10 mm)]
p = add base h 1 mm at [0, 0, 0]"""
    e = fails(impossible)
    assert "no se cumplen todas las relaciones" in e.message
    assert "distance(" in e.message

    clash = """raw = trace [[0, 0], [40, 0], [40, 20], [0, 20]] mm
base = constrain raw [coincident(side[0].start, side[0].end), distance(side[0], 10 mm)]"""
    e = fails(clash)
    assert "coincident(side[0].start, side[0].end)" in e.message and "distance(side[0], 10 mm)" in e.message


# --- Lo que no se puede hacer o entender, dicho claro -----------------------------------------------


def test_impossible_relations_are_refused_with_messages():
    e = fails("raw = trace [[0, 0], [40, 0], [40, 20], [0, 20]] mm\nbase = constrain raw [horizontal(side[8])]")
    assert "no existe el tramo" in e.message and "raw.side[0]" in (e.hint or "")

    e = fails('a = rect [80, 50] mm\nh = circle d 16 mm at [5, 2] mm\nc = minus a h\nbase = constrain c [radius(side[0], 5 mm)]')
    assert "puede ser más de un tramo" in e.message and "a.side[0]" in (e.hint or "") and "h.side[0]" in (e.hint or "")

    texts = [
        ("raw = rect [60, 40] mm r 5 mm\nbase = constrain raw [horizontal(corner[0])]", "es una curva, no una recta"),
        ("raw = rect [60, 40] mm\nbase = constrain raw [radius(side[0], 5 mm)]", "es una recta, no un arco"),
        ("raw = trace [[0, 0, 4], [40, 0], [40, 20], [0, 20]] mm\nbase = constrain raw [equal(side[0], corner[0])]", "dos rectas o dos arcos"),
        ("raw = trace [[0, 0], [40, 0], [40, 20], [0, 20]] mm\nbase = constrain raw [tangent(side[0], side[1])]", "al menos un arco"),
        ("raw = trace [[0, 0], [40, 0], [40, 20], [0, 20]] mm\nbase = constrain raw [distance(side[0], 40)]", "le falta la unidad"),
        ("raw = circle d 10 mm\nbase = constrain raw [radius(side[0], 0 mm)]", "mayor que 0"),
        ("raw = trace [[0, 0], [40, 0], [40, 20], [0, 20]] mm\nbase = constrain raw [distance(side[0], -1 mm)]", "no puede ser negativa"),
        ("raw = trace [[0, 0], [40, 0], [40, 20], [0, 20]] mm\nbase = constrain raw []", "lista de relaciones"),
        ("raw = trace [[0, 0], [40, 0], [40, 20], [0, 20]] mm\nbase = constrain raw [inventada(side[0])]", "no existe la relación"),
        ('raw = svg "M 0 0 C 10 0 20 10 20 20 L 0 20 Z"\nbase = constrain raw [coincident(side[0].start, origin)]', "rectas y arcos circulares"),
        ('raw = svg "M -10 0 A 10 5 0 0 1 10 0 A 10 5 0 0 1 -10 0 Z"\nbase = constrain raw [radius(side[0], 5 mm)]', "rectas y arcos circulares"),
        ("raw = trace [[0, 0], [40, 0], [40, 20], [0, 20]] mm\nbase = constrain raw [coincident(side[1].start, side[2].end)]", "se cruza o se toca"),
        ("raw = trace [[0, 0], [40, 0], [40, 20], [0, 20]] mm\nbase = constrain raw [distance(side[0], 0 mm)]", "sin longitud"),
        ("raw = trace [[0, 0, 5], [40, 0], [40, 20], [0, 20]] mm\nbase = constrain raw [coincident(corner[0].start, corner[0].end)]", "sin recorrido"),
        ("raw = trace [[0, 0, 5], [40, 0], [40, 20], [0, 20]] mm\nbase = constrain raw [distance(corner[0], 10 mm)]", "arco"),
    ]
    for body, message in texts:
        assert message in fails(body).message, (message, body)
    e = fails("raw = rect [20, 20] mm\nbase = constrain raw")
    assert "le falta relations" in e.message


# --- Repetible, sin saltos al mover una medida, lejos del origen y en espejo ------------------------


def test_same_text_gives_the_same_solution_and_measures_do_not_jump():
    first, second = make(RECTANGLE + "\np = add base h 2 mm at [0, 0, 0]"), make(RECTANGLE + "\np = add base h 2 mm at [0, 0, 0]")
    assert box(first) == pytest.approx(box(second), abs=1e-12)
    assert first.body.volume == pytest.approx(second.body.volume, abs=1e-12)

    # Un triángulo que cambia de base y de lado: siempre por encima de la base, nunca en espejo.
    triangle = """forgedown 1
part "Prueba" {
  param base = 60 mm in 30..110 "Base"
  param lado = 42 mm in 20..70 "Lado"
  raw = trace [[0, 0], [61, -2], [22, 35]] mm
  forma = constrain raw [coincident(side[0].start, origin), horizontal(side[0]), distance(side[0], base), distance(side[1], lado), angle(side[0], side[1], 120 deg)]
  p = add forma h 1 mm at [0, 0, 0]
}"""
    for base in (30, 45, 60, 88, 110):
        for side in (20, 42, 70):
            out = engine.make(with_params(triangle, {"base": base, "lado": side}))
            assert out.body.volume == pytest.approx(0.5 * base * side * math.sin(math.radians(120)), abs=1e-4)
            b = box(out)
            assert b[1] == pytest.approx(0, abs=1e-5) and b[3] == pytest.approx(base, abs=1e-5) and b[4] > 0, (base, side, b)

    # La placa redondeada en los extremos de sus tres medidas: siempre en el primer cuadrante y a su tamaño.
    rounded = """forgedown 1
part "Prueba" {
  param ancho = 70 mm in 50..90
  param fondo = 44 mm in 30..60
  param radio = 8 mm in 4..12
  raw = trace [[2 mm, -1 mm, radio], [ancho + 3 mm, 2 mm], [ancho - 1 mm, fondo + 2 mm], [-2 mm, fondo - 1 mm]]
  base = constrain raw [horizontal(side[0]), horizontal(side[2]), vertical(side[1]), vertical(side[3]), tangent(corner[0], side[0]), tangent(corner[0], side[3]), radius(corner[0], radio), distance(side[2], ancho), distance(side[1], fondo), distance(origin, side[0], 0 mm), distance(origin, side[3], 0 mm)]
  p = add base h 2 mm at [0, 0, 0]
}"""
    for ancho in (50, 90):
        for fondo in (30, 60):
            for radio in (4, 12):
                out = engine.make(with_params(rounded, {"ancho": ancho, "fondo": fondo, "radio": radio}))
                area = ancho * fondo - radio * radio * (1 - PI / 4)
                assert out.body.volume == pytest.approx(area * 2, rel=1e-7)
                assert box(out) == pytest.approx((0, 0, 0, ancho, fondo, 2), abs=1e-4)
                assert out.notes == []


def test_a_constrained_plate_far_from_the_origin_keeps_its_size_and_place():
    body = """raw = trace [[2001 mm, -1499 mm], [2062 mm, -1497 mm], [2059 mm, -1476 mm], [1998 mm, -1474 mm]]
base = constrain raw [horizontal(side[0]), horizontal(side[2]), vertical(side[1]), vertical(side[3]), distance(side[0], 60 mm), distance(side[1], 24 mm), distance(side[0].start, y, 2000 mm), distance(side[0].start, x, 1500 mm)]
p = add base h 2 mm at [0, 0, 0]"""
    out = make(body)
    assert box(out) == pytest.approx((2000, -1500, 0, 2060, -1476, 2), abs=1e-4)
    assert out.body.volume == pytest.approx(60 * 24 * 2, abs=1e-4)
    assert out.notes == [] and owned(out) and "p|raw.side[0]" in labels(out)


def test_a_param_change_in_a_constrained_drawing_keeps_names_and_rebuilds(run):
    source = """forgedown 1
part "Placa" {
  param largo = 50 mm in 40..70 "Largo"
  raw = trace [[1 mm, 0 mm], [largo + 2 mm, 1 mm], [largo - 1 mm, 21 mm], [-2 mm, 19 mm]]
  base = constrain raw [coincident(side[0].start, origin), horizontal(side[0]), horizontal(side[2]), vertical(side[1]), vertical(side[3]), distance(side[0], largo), distance(side[1], 20 mm)]
  placa = add base h 2 mm at [0, 0, 0]
}"""
    cache = engine.Cache()
    first = engine.make(source, cache=cache)
    assert first.body.volume == pytest.approx(50 * 20 * 2, abs=1e-4)
    edited = with_params(source, {"largo": 70})
    out = engine.make(edited, cache=cache)
    assert out.body.volume == pytest.approx(70 * 20 * 2, abs=1e-4)
    assert "placa|raw.side[0]" in labels(out) and owned(out)
    # La pieza guardada en el proyecto también se edita y prueba sus extremos.
    pid = run("forge.create", source=source)["part"]
    response = run("forge.edit", part=pid, params={"largo": 40})
    assert response["volume_mm3"] == pytest.approx(40 * 20 * 2, abs=0.02)
    assert run("forge.try", source=source, count=6)["ok"]


def test_the_sample_plate_matches_its_hand_calculation():
    source = (pathlib.Path(__file__).parents[3] / "examples/forgedown/placa_restringida.forge").read_text(encoding="utf-8")
    out = engine.make(source)
    area = 70 * 44 - 8 * 8 * (1 - PI / 4)
    assert out.body.volume == pytest.approx(area * 4, rel=1e-7)
    assert box(out) == pytest.approx((0, 0, 0, 70, 44, 4), abs=1e-4)
    assert owned(out) and "placa|torcida.corner[0]" in labels(out)


def test_circular_svg_arcs_are_accepted_and_circles_can_be_tangent():
    path = 'M -5 5 A 5 5 0 0 1 -5 -5 L 5 -5 A 5 5 0 0 1 5 5 Z'
    body = f"""raw = svg "{path}"
base = constrain raw [tangent(side[0], side[2]), tangent(side[0], side[3]), tangent(side[0], side[1]), tangent(side[2], side[3]), tangent(side[2], side[1])]
p = add base h 1 mm at [0, 0, 0]"""
    out = make(body)
    assert out.body.volume == pytest.approx(100 + 25 * PI, rel=1e-6)
    assert box(out) == pytest.approx((-10, -5, 0, 10, 5, 1), abs=1e-4)
    assert owned(out) and "p|raw.side[0]" in labels(out)


FAR = """forgedown 1
part "x" {
  param a = 70 mm in 2..5000
  param b = 44 mm in 2..5000
  q = trace [[2, -1], [73, 2], [69, 46], [-2, 43]] mm
  f = constrain q [horizontal(side[0]), horizontal(side[2]), vertical(side[1]), vertical(side[3]), distance(side[0], a), distance(side[1], b),
                   distance(origin, side[0], 0 mm), distance(origin, side[3], 0 mm)]
  p = add f h 1 mm at [0, 0, 0]
}"""


@pytest.mark.parametrize(("a", "b"), [(2, 44), (400, 44), (600, 44), (900, 44), (5000, 44), (70, 3), (70, 900), (3000, 3), (900, 1200)])
def test_a_measure_far_from_the_drawing_keeps_its_side(a, b):
    """El dibujo escrito mide 70 × 44. Con 600 mm salía en espejo, por debajo del eje, sin decirlo."""
    out = engine.make(FAR, {"a": a, "b": b})
    box = out.body.shape.bounding_box()
    assert (box.min.X, box.min.Y, box.max.X, box.max.Y) == pytest.approx((0, 0, a, b), abs=2e-3)
