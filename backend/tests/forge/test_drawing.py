"""Dibujo plano: formas en 2D, cómo se combinan, el nombre de cada tramo y su uso al levantar, girar y barrer."""

from __future__ import annotations

import io
import math

import ezdxf
import pytest

from agent3d.core.errors import A3DError
from agent3d.plugins.forge import engine, helping, syntax, with_params
from agent3d.plugins.forge.registry import DRAWS

PI = math.pi
DXF_BODY = 'param %s = "x"\nc = dxf %s\np = add c h %s mm at [0, 0, 0]'


def make(body: str, params=None, **more):
    return engine.make(f'forgedown 1\npart "Prueba" {{\n{body}\n}}', params, **more)


def volume(body: str, **more) -> float:
    return make(body, **more).body.volume


def fails(body: str, **more) -> A3DError:
    with pytest.raises(A3DError) as caught:
        make(body, **more)
    return caught.value


def owned(out) -> bool:
    return all(any(face in root.faces for root in out.body.roots) for face in out.body.shape.faces())


def named(out, step: str, label: str):
    return [root for root in out.body.roots if f"{step}|{label}" in root.names]


def dxf_text(build, units: int = 4) -> str:
    doc = ezdxf.new("R2010", units=units)
    build(doc.modelspace())
    text = io.StringIO()
    doc.write(text)
    return text.getvalue()


# --- Lo que se comprueba solo al ampliar ------------------------------------------------------------


@pytest.mark.parametrize("entry", [e for e in DRAWS.values() if e.name != "dxf"], ids=lambda e: e.name)
def test_every_drawing_example_runs(entry):
    lines = entry.example.splitlines()
    name = lines[-1].split("=")[0].strip()
    out = make("\n".join(lines) + f"\nplaca = add {name} h 2 mm at [0, 0, 0]")
    assert out.body.volume > 0 and owned(out), "hay caras sin nombre"


def test_help_and_reference_cover_the_drawings():
    text, page = helping.overview(), helping.reference()
    for entry in DRAWS.values():
        assert f"### `{entry.name}`" in page and entry.name in page
        assert entry.name in text and entry.name in helping.topic(entry.name)


# --- Formas planas y cuentas a mano -----------------------------------------------------------------


def test_flat_shapes_by_hand():
    assert volume("a = rect [80, 50] mm\np = add a h 5 mm at [0, 0, 0]") == pytest.approx(80 * 50 * 5)
    assert volume("a = rect [80, 50] mm r 4 mm\np = add a h 5 mm at [0, 0, 0]") == pytest.approx((4000 - 16 * (4 - PI)) * 5)
    assert volume("a = circle d 20 mm\np = add a h 6 mm at [0, 0, 0]") == pytest.approx(PI * 100 * 6)
    hexagon = 6 * 400 / 4 * math.tan(PI / 6)
    assert volume("a = polygon sides 6 across 20 mm\np = add a h 4 mm at [0, 0, 0]") == pytest.approx(hexagon * 4)
    assert volume("a = capsule length 30 mm width 8 mm\np = add a h 3 mm at [0, 0, 0]") == pytest.approx(((30 - 8) * 8 + PI * 16) * 3)
    points = "[[0, 0], [60, 0], [60, 20, 6], [20, 20], [20, 50], [0, 50]] mm"
    assert volume(f"a = trace {points}\np = add a h 2 mm at [0, 0, 0]") == pytest.approx((1800 - 36 * (1 - PI / 4)) * 2)


def test_a_free_outline_plate_with_two_holes_by_hand():
    """La placa de silueta libre con dos huecos, escrita sin puntos a mano: área × grosor."""
    body = """cuerpo = rect [100, 60] mm r 6 mm
oreja = circle d 30 mm at [50, 0] mm
forma = join cuerpo oreja
alivio = capsule length 24 mm width 8 mm at [-25, 0] mm
taladro = circle d 10 mm at [10, 0] mm
huecos = join alivio taladro
plantilla = minus forma huecos
solido = add plantilla h 5 mm at [0, 0, 0]"""
    area = 100 * 60 - 4 * 36 * (1 - PI / 4) + PI * 225 / 2 - ((24 - 8) * 8 + PI * 16) - PI * 25
    out = make(body)
    assert out.body.volume == pytest.approx(area * 5, rel=1e-9)
    assert owned(out)


def test_each_boundary_segment_gives_a_face_with_a_stable_name():
    body = """param largo = 100 mm in 80..140
cuerpo = rect [largo, 60] mm r 6 mm
oreja = circle d 30 mm at [largo/2, 0] mm
forma = join cuerpo oreja
alivio = capsule length 24 mm width 8 mm at [-largo/4, 0] mm
taladro = circle d 10 mm at [largo/4, 0] mm
huecos = join alivio taladro
plantilla = minus forma huecos
solido = add plantilla h 5 mm at [0, 0, 0]
cantos = round 1 mm edges solido.top"""
    out = make(body)
    assert owned(out)
    labels = {name for root in out.body.roots for name in root.names}
    for want in ("solido|cuerpo.side[0]", "solido|cuerpo.side[1]", "solido|cuerpo.corner[0]", "solido|oreja.side[0]",
                 "solido|alivio.side[0]", "solido|alivio.side[1]", "solido|taladro.side[0]", "solido|top", "solido|bottom"):
        assert want in labels, want
    front = named(out, "solido", "cuerpo.side[0]")[0].faces[0]
    assert tuple(round(x, 3) for x in front.normal_at()) == (0.0, -1.0, 0.0) and front.center().Y == pytest.approx(-30)
    hole = named(out, "solido", "taladro.side[0]")[0].faces[0]
    box = hole.bounding_box()
    assert hole.geom_type.name == "CYLINDER" and box.center().X == pytest.approx(25) and box.size.X == pytest.approx(10)
    for largo in (80, 140):
        other = make(body, {"largo": largo})
        face = named(other, "solido", "cuerpo.side[0]")[0].faces[0]
        assert face.center().Y == pytest.approx(-30) and tuple(round(x, 3) for x in face.normal_at()) == (0.0, -1.0, 0.0)
        assert named(other, "solido", "top")


def test_combining_by_hand_and_names_from_before():
    overlap = """a = rect [40, 20] mm
b = rect [40, 20] mm at [20, 0] mm
c = join a b
p = add c h 3 mm at [0, 0, 0]"""
    out = make(overlap)
    assert out.body.volume == pytest.approx(1200 * 3)
    labels = {name for root in out.body.roots for name in root.names}
    assert {"p|a.side[3]", "p|b.side[1]"} <= labels
    assert owned(out)
    cut = """a = rect [80, 50] mm
b = circle d 20 mm
c = minus a b
p = add c h 2 mm at [0, 0, 0]"""
    assert volume(cut) == pytest.approx((80 * 50 - PI * 100) * 2)
    assert named(make(cut), "p", "b.side[0]")
    both = """a = rect [20, 20] mm
b = circle d 20 mm
c = common a b
p = add c h 3 mm at [0, 0, 0]"""
    assert volume(both) == pytest.approx(PI * 100 * 3)
    apart = """a = rect [20, 20] mm
b = rect [10, 10] mm at [60, 0] mm
c = minus a b
p = add c h 2 mm at [0, 0, 0]"""
    out = make(apart)
    assert out.body.volume == pytest.approx(20 * 20 * 2)
    assert any("no toca el dibujo" in note for note in out.notes)


def test_rounding_and_offsetting_by_hand():
    round4 = "cuerpo = rect [80, 50] mm\nsuave = fillet cuerpo 4 mm\np = add suave h 5 mm at [0, 0, 0]"
    out = make(round4)
    assert out.body.volume == pytest.approx((80 * 50 - 16 * (4 - PI)) * 5)
    labels = {name for root in out.body.roots for name in root.names}
    assert {"p|cuerpo.side[0]", "p|suave.corner[0]"} <= labels and owned(out)
    inner = """a = rect [80, 50] mm
h = rect [20, 16] mm
c = minus a h
suave = fillet c 2 mm concave
p = add suave h 4 mm at [0, 0, 0]"""
    assert volume(inner) == pytest.approx((80 * 50 - (20 * 16 - 4 * (4 - PI))) * 4)
    grown = "cuerpo = rect [80, 50] mm\nmayor = offset cuerpo by 2 mm\np = add mayor h 3 mm at [0, 0, 0]"
    out = make(grown)
    assert out.body.volume == pytest.approx((80 * 50 + 2 * 2 * (80 + 50) + PI * 4) * 3)
    labels = {name for root in out.body.roots for name in root.names}
    assert {"p|cuerpo.side[0]", "p|mayor.corner[0]"} <= labels
    assert volume("a = circle d 20 mm\nb = offset a by -2 mm\np = add b h 3 mm at [0, 0, 0]") == pytest.approx(PI * 64 * 3)
    holed = """a = rect [80, 50] mm
h = circle d 16 mm
c = minus a h
b = offset c by 2 mm
p = add b h 3 mm at [0, 0, 0]"""
    outer = 84 * 54 - 4 * (4 - PI)
    assert volume(holed) == pytest.approx((outer - PI * 36) * 3)


def test_place_repeats_and_turns():
    body = """a = rect [80, 50] mm
h = circle d 8 mm at [[-20, 0], [20, 0]] mm
c = minus a h
p = add c h 3 mm at [0, 0, 0]"""
    out = make(body)
    assert out.body.volume == pytest.approx((80 * 50 - 2 * PI * 16) * 3)
    labels = {name for root in out.body.roots for name in root.names}
    assert {"p|h[1].side[0]", "p|h[2].side[0]"} <= labels
    assert named(out, "p", "h[2].side[0]")[0].faces[0].bounding_box().center().X == pytest.approx(20)
    turned = make("a = rect [40, 10] mm turn 90 deg\np = add a h 4 mm at [0, 0, 0]")
    box = turned.body.shape.bounding_box()
    assert box.max.X - box.min.X == pytest.approx(10) and box.max.Y - box.min.Y == pytest.approx(40)
    moved = make("a = rect [20, 10] mm at [30, 0] mm\np = add a h 2 mm at [0, 0, 0]")
    assert moved.body.shape.bounding_box().min.X == pytest.approx(20) and moved.body.shape.bounding_box().max.X == pytest.approx(40)


def test_drawings_in_cut_keep_revolve_and_sweep():
    pocket = """b = add box [100, 100, 10] mm at [0, 0, 0]
r = rect [20, 12] mm
h = cut r h 4 mm on b.top at [10, 0] mm"""
    out = make(pocket)
    assert out.body.volume == pytest.approx(100 * 100 * 10 - 20 * 12 * 4)
    assert owned(out) and named(out, "b", "top")
    assert named(out, "h", "end")[0].faces[0].center().Z == pytest.approx(6)
    assert volume("b = add box [100, 100, 10] mm at [0, 0, 0]\nr = rect [20, 12] mm\nh = cut r at [0, 0, 5] mm") == pytest.approx(100000 - 20 * 12 * 10)
    assert volume("b = add box [100, 100, 10] mm at [0, 0, 0]\nr = circle d 40 mm\nk = keep r h 20 mm at [0, 0, 0]") == pytest.approx(PI * 400 * 10)
    assert volume("b = add box [100, 100, 10] mm at [0, 0, 0]\nr = rect [30, 20] mm\nk = keep r at [0, 0, 5] mm") == pytest.approx(30 * 20 * 10)
    assert volume("c = circle d 4 mm at [10, 0] mm\nt = add revolve c at [0, 0, 0]") == pytest.approx(PI * 4 * 2 * PI * 10)
    ring = """a = rect [6, 4] mm at [10, 0] mm
h = circle d 2 mm at [10, 0] mm
c = minus a h
p = add revolve c at [0, 0, 0]"""
    assert volume(ring) == pytest.approx((24 - PI) * 2 * PI * 10)
    assert volume("c = circle d 8 mm\nb = add sweep c path [[0, 0, 0], [0, 0, 60]] mm at [0, 0, 0]") == pytest.approx(PI * 16 * 60)
    hollow = """a = circle d 10 mm
h = circle d 4 mm
c = minus a h
b = add sweep c path [[0, 0, 0], [0, 0, 60]] mm at [0, 0, 0]"""
    assert volume(hollow) == pytest.approx(PI * (25 - 4) * 60)
    bent = volume("c = rect [6, 4] mm\nb = add sweep c path [[0, 0, 0], [0, 0, 30], [30, 0, 30]] mm bend 12 mm at [0, 0, 0]")
    assert bent == pytest.approx(24 * (2 * (30 - 12) + PI / 2 * 12), rel=1e-3)


# --- Contornos de fuera -----------------------------------------------------------------------------


def test_svg_contour_by_hand():
    path = "M 0 0 L 40 0 A 10 10 0 0 1 40 20 L 0 20 Z M 10 5 L 20 5 L 20 15 L 10 15 Z"
    out = make(f'marca = svg "{path}"\np = add marca h 2 mm at [0, 0, 0]')
    assert out.body.volume == pytest.approx((40 * 20 + PI * 100 / 2 - 10 * 10) * 2)
    assert owned(out)
    labels = {name for root in out.body.roots for name in root.names}
    assert "p|marca.side[0]" in labels and "p|marca.side[5]" in labels
    nested = "M 0 0 L 60 0 L 60 60 L 0 60 Z M 10 10 L 30 10 L 30 30 L 10 30 Z M 35 35 L 50 35 L 50 50 L 35 50 Z"
    out = make(f'a = svg "{nested}"\np = add a h 1 mm at [0, 0, 0]')
    assert out.body.volume == pytest.approx((3600 - 400 - 225) * 1)
    assert owned(out)
    document = "<svg xmlns='http://www.w3.org/2000/svg'><g transform='translate(5, 5)'><path d='M 0 0 L 30 0 L 30 20 L 0 20 Z'/></g>"
    document += "<path d='M 10 6 L 20 6 L 20 16 L 10 16 Z'/></svg>"
    out = make(f'dibujo = svg "{document}"\np = add dibujo h 2 mm at [0, 0, 0]')
    assert out.body.volume == pytest.approx((600 - 100) * 2) and owned(out)


def test_dxf_contour_by_hand_and_from_a_parameter():
    def build(msp):
        msp.add_line((0, 0), (40, 0))
        msp.add_arc((40, 10), 10, -90, 90)
        msp.add_line((40, 20), (0, 20))
        msp.add_line((0, 20), (0, 0))
        msp.add_circle((20, 10), 4)

    text = dxf_text(build)
    area = 40 * 20 + PI * 100 / 2 - PI * 16
    source = 'param dibujo = "PEGA"\nc = dxf dibujo\np = add c h 2 mm at [0, 0, 0]'
    out = make(source, {"dibujo": text})
    assert out.body.volume == pytest.approx(area * 2) and owned(out)
    assert named(out, "p", "c.side[4]")
    edited = with_params(f'forgedown 1\npart "Prueba" {{\n{source}\n}}', {"dibujo": text})
    assert engine.make(edited).body.volume == pytest.approx(area * 2)
    bulge = dxf_text(lambda msp: msp.add_lwpolyline([(0, 0, 0, 0, 1), (10, 0)], format="xyseb", close=True))
    assert make(DXF_BODY % ("contenido", "contenido", "2"), {"contenido": bulge}).body.volume == pytest.approx(PI * 25)
    ellipse = dxf_text(lambda msp: msp.add_ellipse((0, 0), major_axis=(20, 0), ratio=0.5))
    assert make(DXF_BODY % ("contenido", "contenido", "1"), {"contenido": ellipse}).body.volume == pytest.approx(PI * 20 * 10, rel=1e-4)
    spline = dxf_text(lambda msp: msp.add_spline([(0, 0), (10, 0), (20, 10), (10, 20), (0, 0)]))
    out = make(DXF_BODY % ("contenido", "contenido", "1"), {"contenido": spline})
    assert out.body.volume > 0 and any("spline" in note for note in out.notes), "lo aproximado se dice"


def test_text_escapes_and_long_content():
    program = syntax.parse('forgedown 1\npart "a" {\n let x = "uno\\ndos \\"c\\" \\\\ fin"\n}')
    assert program.part.body[0].value.value == 'uno\ndos "c" \\ fin'
    raw = "0\nSECTION\n2\nENTITIES\n0\nENDSEC\n0\nEOF"
    source = 'forgedown 1\npart "a" {\n param texto = "x"\n let copia = texto\n}'
    edited = with_params(source, {"texto": raw})
    program = syntax.parse(edited)
    assert program.part.body[0].value.value == raw
    out = make('param texto = "x"\nlet otra = texto\nr = rect [10, 10] mm\np = add r h 2 mm at [0, 0, 0]', {"texto": raw})
    assert out.body.volume == pytest.approx(200)


# --- Lo que se niega ---------------------------------------------------------------------------------


def dxf_error(text: str) -> str:
    with pytest.raises(A3DError) as caught:
        make(DXF_BODY % ("contenido", "contenido", "1"), {"contenido": text})
    return caught.value.message


def test_drawings_refuse_what_cannot_be_built():
    e = fails('a = svg "M 0 0 L 10 0 L 10 10"')
    assert "abierto" in e.message
    assert "se cruza" in fails("a = trace [[0, 0], [10, 10], [10, 0], [0, 10]] mm").message
    assert "se cruza" in fails('a = svg "M 0 0 L 10 10 L 10 0 L 0 10 Z"').message
    assert "vacío" in fails("a = rect [10, 10] mm\nb = rect [40, 40] mm\nc = minus a b").message
    assert "no se tocan" in fails("a = rect [10, 10] mm\nb = rect [10, 10] mm at [50, 0] mm\nc = common a b").message
    e = fails("a = circle d 10 mm\nb = offset a by -8 mm")
    assert "se come el dibujo" in e.message and "menor" in (e.hint or "")
    e = fails("a = rect [80, 50] mm\nb = fillet a 30 mm")
    assert "no cabe" in e.message and "24.9" in (e.hint or "")
    assert "esquinas" in fails("a = capsule length 30 mm width 8 mm\nb = fillet a 2 mm").message
    e = fails("a = rect [30, 20] mm\np = add a")
    assert "at" in e.message
    assert "falta `h`" in fails("a = rect [30, 20] mm\np = add a at [0, 0, 0]").message
    e = fails("a = rect [30, 20] mm\np = add a h 2 mm at [0, 0, 0]\nm = hole 3 mm on a.side[0]")
    assert "dibujo plano" in e.message and "side[0]" in (e.hint or "")
    assert "dibujo plano" in fails("a = rect [30, 20] mm\np = add a h 2 mm at [0, 0, 0]\nlet x = a + 1 mm").message
    e = fails("a = rect [30, 20] mm\nb = join a otracosa")
    assert "no existe el dibujo" in e.message
    assert "mayor que `width`" in fails("a = capsule length 10 mm width 10 mm").message
    assert "3 a 60" in fails("a = polygon sides 2 across 10 mm").message
    assert "no cabe" in fails("a = rect [10, 10] mm r 6 mm").message
    assert "no se puede leer" in fails('a = dxf "no es un dxf"').message
    assert "INSERT" in dxf_error(dxf_text(lambda msp: msp.add_blockref("bloque", (0, 0))))
    open_dxf = dxf_text(lambda msp: (msp.add_line((0, 0), (10, 0)), msp.add_line((10, 0), (10, 10))))
    assert "abierto" in dxf_error(open_dxf)
    assert "negativo" in fails("c = rect [10, 20] mm at [-10, 0] mm\np = add revolve c at [0, 0, 0]").message
    assert "0 a 360" in fails("c = circle d 4 mm\np = add revolve c angle 400 deg at [0, 0, 0]").message
    assert "cero" in fails("a = rect [10, 10] mm\nb = offset a by 0 mm").message
    assert "vacío" in fails('a = svg ""').message
    assert "se cruzan" in fails('a = svg "M 0 0 L 20 0 L 20 20 L 0 20 Z M 10 10 L 30 10 L 30 30 L 10 30 Z"').message
    assert "[x, y]" in fails("a = rect [10, 10] mm at [0, 0, 5] mm").message
    assert "le falta la unidad" in fails("a = rect [10, 10] mm at [5, 0]").message
    assert "when" in fails("param x = 1\nr = rect [10, 10] mm when x > 5\np = add r h 2 mm at [0, 0, 0]").message
    assert "dibujo plano" in fails("a = rect [10, 10] mm\np = add a h 2 mm at [0, 0, 0]\nm = repeat a by [5, 0, 0] mm count 2").message
    assert "no existe el dibujo" in fails("a = rect [10, 10] mm\nb = rect [10, 10] mm at [30, 0] mm\nc = join a bs").message


# --- Medidas que cambian y trabajo que no se repite -------------------------------------------------


def test_drawing_steps_are_reused_and_rebuilt():
    cache = engine.Cache()
    body = """param r = 6 mm in 2..10
base = rect [80, 50] mm r r
placa = add base h 5 mm at [0, 0, 0]"""
    first = make(body, cache=cache)
    assert first.reused == 0
    again = make(body, cache=cache)
    assert again.reused == 2 and again.body.volume == pytest.approx(first.body.volume)
    thicker = make(body.replace("h 5 mm", "h 7 mm"), cache=cache)
    assert thicker.reused == 1 and thicker.body.volume == pytest.approx(first.body.volume * 7 / 5)
    rounder = make(body, {"r": 10}, cache=cache)
    assert rounder.body.volume == pytest.approx((80 * 50 - 100 * (4 - PI)) * 5)


def test_a_plate_design_is_edited_and_tried_in_the_project(run):
    source = """forgedown 1
part "Placa" {
  param largo = 90 mm in 70..130 "Largo"
  param ancho = 50 mm in 40..80 "Ancho"
  param grueso = 4 mm in 3..8 "Grueso"
  cuerpo = rect [largo, ancho] mm r 6 mm
  hueco = circle d 10 mm at [largo/4, 0] mm
  forma = minus cuerpo hueco
  placa = add forma h grueso at [0, 0, 0]
}"""
    pid = run("forge.create", source=source)["part"]
    area = 90 * 50 - 4 * 36 * (1 - PI / 4) - PI * 25
    assert run("forge.read", part=pid)["volume_mm3"] == pytest.approx(area * 4, abs=0.02)
    out = run("forge.edit", part=pid, params={"largo": 110, "grueso": 6})
    assert out["size"] == pytest.approx([110, 50, 6])
    assert out["volume_mm3"] == pytest.approx((110 * 50 - 4 * 36 * (1 - PI / 4) - PI * 25) * 6, abs=0.02)
    assert run("forge.try", source=source, count=8)["ok"]
    faces = run("forge.read", part=pid, faces=True)["face_ids"]
    assert "placa.top" in faces and "placa.cuerpo.side[0]" in faces and "placa.hueco.side[0]" in faces


def test_imported_outlines_keep_their_size_and_are_not_mirrored():
    """Un SVG se ve como en pantalla y en sus milímetros; un DXF en pulgadas se pasa a mm y se dice."""
    up = make('f = svg "M 5 0 L 10 10 L 0 10 Z"\np = add f h 1 mm at [0, 0, 0]')
    assert up.body.shape.center().Y == pytest.approx(-20 / 3), "la punta de arriba sigue arriba"
    sheet = "<svg xmlns='http://www.w3.org/2000/svg' width='20mm' height='20mm' viewBox='0 0 200 200'><rect width='100' height='100'/></svg>"
    assert make(f'f = svg "{sheet}"\np = add f h 1 mm at [0, 0, 0]').body.volume == pytest.approx(100, rel=1e-5)
    assert "letras" in fails("f = svg \"<svg xmlns='http://www.w3.org/2000/svg'><text x='1' y='9'>A</text></svg>\"").message
    inches = dxf_text(lambda msp: msp.add_circle((0, 0), 1), units=1).replace("\\", "\\\\").replace('"', '\\"')
    out = make(f'f = dxf "{inches}"\np = add f h 1 mm at [0, 0, 0]')
    assert out.body.volume == pytest.approx(PI * 25.4**2, rel=1e-6)
    assert any("25.4" in str(n) or "25,4" in str(n) for n in out.notes)


def test_a_text_param_survives_being_rewritten():
    from agent3d.plugins.forge import syntax, with_params

    source = 'forgedown 1\npart "x" {\n param t = "a"\n b = add box 5 mm at [0, 0, 0]\n}'
    for text in ('di "hola"', "barra \\ y\ndos líneas", "<svg width=\"2\"/>"):
        new = with_params(source, {"t": text})
        assert next(x for x in syntax.parse(new).part.body if x.kind == "param").value.value == text


def test_an_imported_outline_can_be_centered_and_a_fillet_says_what_fits():
    tee = 'f = svg "M 0 0 L 20 0 L 20 6 L 12 6 L 12 26 L 8 26 L 8 6 L 0 6 Z" center at [30, 5] mm\np = add f h 1 mm at [0, 0, 0]'
    box = make(tee).body.shape.bounding_box()
    assert ((box.min.X + box.max.X) / 2, (box.min.Y + box.max.Y) / 2) == pytest.approx((30, 5))
    e = fails("a = rect [20, 10] mm\nf = fillet a 6 mm\np = add f h 1 mm at [0, 0, 0]")
    assert "no cabe" in e.message and "4,9" in e.hint.replace(".", ","), e.hint
