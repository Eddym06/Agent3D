"""Superficies: transiciones con guías, rejillas de alturas y grosor, con cuentas a mano y casos imposibles."""

from __future__ import annotations

import math
import pathlib

import numpy as np
import pytest
from build123d import Shape, Vector
from nanocct.BRepBuilderAPI import BRepBuilderAPI_Copy
from nanocct.BRepTools import BRepTools

from agent3d.core.errors import A3DError
from agent3d.plugins.forge import engine, helping, with_params
from agent3d.plugins.forge.ops.surfaces import _triangles_cross
from agent3d.plugins.forge.registry import SURFACE_SHAPES, SURFS

ROOT = pathlib.Path(__file__).parents[3]
PI = math.pi


def make(body: str, params=None):
    return engine.make(f'forgedown 1\npart "Prueba" {{\n{body}\n}}', params)


def volume(body: str, **more) -> float:
    return make(body, **more).body.volume


def fails(body: str) -> A3DError:
    with pytest.raises(A3DError) as caught:
        make(body)
    return caught.value


def owned(out) -> bool:
    return all(any(face in root.faces for root in out.body.roots) for face in out.body.shape.faces())


def mesh_volume(shape, tolerance: float = 0.03) -> float:
    """Volumen por la malla, un camino aparte del sólido exacto."""
    fresh = Shape.cast(BRepBuilderAPI_Copy(shape.wrapped).Shape())
    BRepTools.Clean_s(fresh.wrapped, True)
    vertices, triangles = fresh.tessellate(tolerance, 0.15)
    points = np.array([[v.X, v.Y, v.Z] for v in vertices], float)
    total = 0.0
    for a, b, c in triangles:
        p, q, r = points[a], points[b], points[c]
        total += float(np.dot(p, np.cross(q, r))) / 6.0
    return abs(total)


# --- Lo que se comprueba solo al ampliar ------------------------------------------------------------


@pytest.mark.parametrize("entry", [*SURFS.values(), *SURFACE_SHAPES.values()], ids=lambda e: e.name)
def test_every_surface_example_runs(entry):
    out = make(entry.example)
    assert out.body.volume > 0 and owned(out)
    assert out.body.shape.is_valid and out.body.shape.is_manifold


def test_surface_help_and_reference_are_covered():
    text, page = helping.overview(), helping.reference()
    assert "surfaces" in text and len(text) < 10_000
    topic = helping.topic("surfaces")
    for entry in [*SURFS.values(), *SURFACE_SHAPES.values()]:
        assert f"### `{entry.name}`" in page and entry.name in topic
        assert entry.name in helping.topic(entry.name)


# --- Transiciones ------------------------------------------------------------------------------------


def test_loft_with_several_contours_by_hand():
    """Con dos dibujos es un tronco de cono; con tres y guías, un tronco de pirámide exacto."""
    old = make("pie = add loft points [[-20, -20], [20, -20], [20, 20], [-20, 20]] mm to [[-8, -8], [8, -8], [8, 8], [-8, 8]] mm h 30 mm at [0, 0, 0]")
    assert old.body.volume == pytest.approx(30 / 3 * (1600 + 256 + math.sqrt(1600 * 256)), rel=1e-9)
    out = make("a = circle d 40 mm\nb = circle d 20 mm\npie = add loft points a to b h 30 mm at [0, 0, 0]")
    assert out.body.volume == pytest.approx(7000 * PI, rel=1e-9)
    guides = "[[[-20, -20, 0], [-15, -15, 15], [-10, -10, 30]], [[20, -20, 0], [15, -15, 15], [10, -10, 30]], [[20, 20, 0], [15, 15, 15], [10, 10, 30]], [[-20, 20, 0], [-15, 15, 15], [-10, 10, 30]]]"
    body = (
        "a = rect [40, 40] mm\nm = rect [30, 30] mm\nb = rect [20, 20] mm\n"
        f"pie = add loft points a to [m, b] levels [15 mm, 30 mm] h 30 mm guides {guides} mm at [0, 0, 0]"
    )
    out = make(body)
    assert out.body.volume == pytest.approx(28000, rel=1e-6)
    assert out.body.find("pie", "start") and out.body.find("pie", "end") and out.body.find("pie", "sides")
    assert make(body, params=None).body.shape.is_manifold


def test_loft_levels_follow_h_and_distribute_evenly():
    body = "a = circle d 20 mm\nb = circle d 20 mm\npie = add loft points a to [b, b] levels [5 mm, 10 mm] h 10 mm at [0, 0, 0]"
    assert volume(body) == pytest.approx(100 * PI * 10, rel=1e-6)
    even = body.replace("levels [5 mm, 10 mm] ", "")
    assert volume(even) == pytest.approx(100 * PI * 10, rel=1e-6)


# --- Alturas ----------------------------------------------------------------------------------------


def test_heightmap_by_hand_and_asymmetric():
    assert volume("pie = add heightmap [[5, 5, 5], [5, 5, 5]] mm size [40, 30] mm at [0, 0, 0]") == pytest.approx(6000)
    assert volume("pie = add heightmap [[0.5, 0.5, 0.5], [0.5, 0.5, 0.5]] cm size [4 cm, 3 cm] at [0, 0, 0]") == pytest.approx(6000)
    # Un plano se reproduce exacto; el volumen es área × altura media.
    xs, ys = np.linspace(-30, 30, 5), np.linspace(-20, 20, 4)
    rows = [[5 + 0.1 * float(x) + 0.05 * float(y) for x in xs] for y in ys]
    grid = "[" + ",".join("[" + ",".join(f"{v:.4f}" for v in row) + "]" for row in rows) + "]"
    out = make(f"pie = add heightmap {grid} mm size [60, 40] mm at [0, 0, 0]")
    assert out.body.volume == pytest.approx(12000, rel=1e-6)
    face = out.body.find("pie", "surface")[0].faces[0]
    assert face.distance_to(Vector(15, 10, 7)) == pytest.approx(0, abs=1e-4)
    # Asimétrico, con giro y desplazamiento: el nodo alto queda en su sitio, no en espejo.
    turned = make("pie = add heightmap [[2, 5, 9], [1, 3, 6]] mm size [30, 20] mm at [10, -5, 3] mm turn 90 deg")
    face = turned.body.find("pie", "surface")[0].faces[0]
    assert face.distance_to(Vector(0, 10, 9)) == pytest.approx(0, abs=1e-4)
    assert turned.body.volume == pytest.approx(30 * 20 * (2 + 5 + 9 + 1 + 3 + 6) / 6, rel=0.05)


def test_heightmap_zero_border_closes():
    out = make("pie = add heightmap [[0, 0, 0], [0, 4, 0], [0, 0, 0]] mm size [40, 40] mm at [0, 0, 0]")
    assert out.body.volume > 0 and out.body.shape.is_manifold and out.body.shape.is_valid
    assert {"surface", "bottom"} <= set(out.body.labels("pie"))


# --- Grosor -----------------------------------------------------------------------------------------


def test_thicken_by_hand_curvature_and_names():
    ring = make("base = rect [40, 20] mm\npiel = skin [base, base] h 15 mm\npie = add thicken piel by 2 mm at [0, 0, 0]")
    assert ring.body.volume == pytest.approx(((44 * 24) - (40 * 20)) * 15)
    box = ring.body.shape.bounding_box()
    assert (box.max.X - box.min.X, box.max.Y - box.min.Y, box.max.Z - box.min.Z) == pytest.approx((44, 24, 15))
    assert {"skin", "offset", "rim"} <= set(ring.body.labels("pie"))
    cylinder = make("b = circle d 20 mm\npiel = skin [b, b] h 10 mm\npie = add thicken piel by 5 mm at [0, 0, 0]")
    assert cylinder.body.volume == pytest.approx(1250 * PI, rel=1e-9)
    assert {"skin", "offset", "rim"} <= set(cylinder.body.labels("pie"))
    inward = make("b = circle d 20 mm\npiel = skin [b, b] h 10 mm\npie = add thicken piel by -5 mm at [0, 0, 0]")
    assert inward.body.volume == pytest.approx(750 * PI, rel=1e-9), "grosor negativo hacia dentro"


def test_previous_names_survive_each_surface_step():
    casing = "caja = add box [60, 40, 10] mm at [0, 0, 0]\nbase = circle d 20 mm\npiel = skin [base, base] h 8 mm\naro = add thicken piel by 2 mm on caja.top"
    out = make(casing)
    assert out.body.find("caja", "top") and {"skin", "offset", "rim"} <= set(out.body.labels("aro"))
    height = "caja = add box [80, 60, 10] mm at [0, 0, 0]\npie = add heightmap [[2, 4, 2], [4, 6, 4], [2, 4, 2]] mm size [40, 30] mm on caja.top"
    out = make(height)
    assert out.body.find("caja", "top") and out.body.find("pie", "surface")
    pierced = "pie = add heightmap [[10, 10], [10, 10]] mm size [40, 30] mm at [0, 0, 0]\nt = hole 4 mm on pie.bottom at [12, 8] mm"
    out = make(pierced)
    assert out.body.find("pie", "surface") and out.body.find("pie", "bottom")
    assert out.body.volume == pytest.approx(12000 - PI * 4 * 10)
    loft = (
        "caja = add box [80, 60, 10] mm at [0, 0, 0]\n"
        "pie = add loft points [[-20, -20], [20, -20], [20, 20], [-20, 20]] mm to [[-10, -10], [10, -10], [10, 10], [-10, 10]] mm h 30 mm on caja.top\n"
        "t = hole 4 mm on pie.end depth 3 mm at [0, 0] mm"
    )
    out = make(loft)
    assert out.body.find("caja", "top") and out.body.find("pie", "sides") and out.body.find("pie", "end")
    loose = (
        "pie = add loft points [[-20, -20], [20, -20], [20, 20], [-20, 20]] mm to [[-10, -10], [10, -10], [10, 10], [-10, 10]] mm h 30 mm at [0, 0, 0]\n"
        "t = hole 4 mm on pie.start depth 3 mm at [0, 0] mm"
    )
    out = make(loose)
    assert out.body.find("pie", "sides") and out.body.find("pie", "start") and out.body.find("pie", "end")


def test_thicken_can_be_cut_into_a_face():
    body = "b = add box [60, 40, 20] mm at [0, 0, 0]\nb2 = circle d 20 mm\npiel = skin [b2, b2] h 10 mm\nhueco = cut thicken piel by 2 mm on b.top"
    out = make(body)
    assert out.body.volume == pytest.approx(48000 - (144 - 100) * PI * 10, rel=1e-6)


# --- Lo que se niega --------------------------------------------------------------------------------


def test_surfaces_refuse_what_cannot_be_built():
    assert "altura negativa" in fails("pie = add heightmap [[1, -1], [1, 1]] mm size [10, 10] mm at [0, 0, 0]").message
    assert "todas las alturas son cero" in fails("pie = add heightmap [[0, 0], [0, 0]] mm size [10, 10] mm at [0, 0, 0]").message
    assert "miden distinto" in fails("pie = add heightmap [[1, 2, 3], [1, 2]] mm size [10, 10] mm at [0, 0, 0]").message
    folded = fails("pie = add heightmap [[1, 1, 1, 1], [1, 1, 1, 1], [1, 1, 100, 1], [1, 1, 1, 1]] mm size [60, 40] mm at [0, 0, 0]")
    assert "hunde" in folded.message or "dobla" in folded.message
    assert "cero" in fails("b = circle d 20 mm\npiel = skin [b, b] h 10 mm\npie = add thicken piel by 0 mm at [0, 0, 0]").message
    curvature = fails("b = circle d 20 mm\npiel = skin [b, b] h 10 mm\npie = add thicken piel by 10 mm at [0, 0, 0]")
    assert "curvatura" in curvature.message and "radio mínimo" in curvature.message
    assert "dibujo plano, no una superficie" in fails("b = circle d 20 mm\npie = add thicken b by 2 mm at [0, 0, 0]").message
    miss = fails(
        "pie = add loft points [[-20, -20], [20, -20], [20, 20], [-20, 20]] mm to [[-10, -10], [10, -10], [10, 10], [-10, 10]] mm h 30 mm "
        "guides [[[-20, -20, 0], [-10, -10, 30]], [[20, -20, 0], [10, -10, 30]], [[20, 20, 0], [10, 10, 30]], [[-20, 20, 0], [0, 0, 30]]] mm at [0, 0, 0]"
    )
    assert "contorno" in miss.message and ("no acaba" in miss.message or "no toca" in miss.message)
    crossed = fails(
        "pie = add loft points [[-20, -20], [20, -20], [20, 20], [-20, 20]] mm to [[-20, -20], [20, -20], [20, 20], [-20, 20]] mm h 30 mm "
        "guides [[[-20, -20, 0], [20, -20, 30]], [[20, -20, 0], [-20, -20, 30]], [[20, 20, 0], [20, 20, 30]], [[-20, 20, 0], [-20, 20, 30]]] mm at [0, 0, 0]"
    )
    assert "se cruzan" in crossed.message
    crossing = fails(
        "pie = add loft points [[-20, -20], [20, -20], [20, 20], [-20, 20]] mm to [[-10, -10], [10, -10], [10, 10], [-10, 10]] mm h 30 mm "
        "guides [[[-20, -20, 0], [40, -40, 15], [-10, -10, 30]], [[20, -20, 0], [10, -10, 30]], [[20, 20, 0], [10, 10, 30]], [[-20, 20, 0], [-10, 10, 30]]] mm at [0, 0, 0]"
    )
    assert "se atraviesa" in crossing.message
    multiedge = fails(
        "a = rect [40, 40] mm r 4 mm\nb = circle d 20 mm\n"
        "pie = add loft points a to b h 20 mm guides [[[0, -20, 0], [0, -10, 20]], [[20, 0, 0], [10, 0, 20]], [[0, 20, 0], [0, 10, 20]], [[-20, 0, 0], [-10, 0, 20]]] mm at [0, 0, 0]"
    )
    assert "una sola recta o arco" in multiedge.message
    assert "una altura por cada contorno" in fails(
        "a = rect [40, 40] mm\nb = rect [20, 20] mm\npie = add loft points a to [b, b] levels [10 mm] h 20 mm at [0, 0, 0]"
    ).message
    assert "última altura" in fails(
        "a = rect [40, 40] mm\nb = rect [20, 20] mm\npie = add loft points a to b levels [15 mm] h 20 mm at [0, 0, 0]"
    ).message
    assert "todos los contornos son puntos" in fails(
        "pie = add loft points [0, 0] mm to [0, 0] mm h 10 mm at [0, 0, 0]"
    ).message


# --- Las tres muestras ------------------------------------------------------------------------------


SAMPLES = ["carcasa.forge", "cuenco.forge", "transicion.forge"]


@pytest.mark.parametrize("name", SAMPLES)
def test_surface_samples_close_and_contrast_volume_with_the_mesh(name):
    source = (ROOT / "examples/forgedown" / name).read_text(encoding="utf-8")
    first = engine.make(source, density=lambda _: 1270)
    cases = [{}] + [{p["name"]: v} for p in first.params for v in (p["min"], p["max"])]
    for params in cases:
        out = engine.make(with_params(source, params), density=lambda _: 1270)
        shape = out.body.shape
        assert shape.is_valid and shape.is_manifold, params
        measured = mesh_volume(shape)
        assert out.body.volume == pytest.approx(measured, rel=0.025), params
        assert not _triangles_cross(shape), params
