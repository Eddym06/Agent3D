"""Esculpir: tamaños contra cuentas a mano, mallas cerradas que no se atraviesan, lo exacto sobre lo esculpido y cada negativa con su mensaje.

Las muestras, con sus márgenes, las prueba también `test_forge.py::test_samples_hold_their_ranges`.
"""

from __future__ import annotations

import math
import pathlib
import subprocess
import sys

import numpy as np
import pytest
from scipy.optimize import least_squares
from scipy.spatial import cKDTree

from agent3d.core.errors import A3DError
from agent3d.plugins.forge import engine, helping, meshbody
from agent3d.plugins.forge.clay import field, surfacing
from agent3d.plugins.forge.registry import MASSES, SCULPTS

ROOT = pathlib.Path(__file__).parents[3]
PI = math.pi
BALL = "a = blob sphere 40 mm at [0, 0, 20] mm\n"
BASE = "base = cut box [120, 120, 20] mm at [0, 0, -18] mm\n"  # Deja plano en z = 2


def text(body: str) -> str:
    return f'forgedown 1\npart "Prueba" {{\n{body}\n}}'


def make(body: str, **more):
    return engine.make(text(body), **more)


def volume(body: str) -> float:
    return make(body).body.volume


def fails(body: str) -> A3DError:
    with pytest.raises(A3DError) as caught:
        make(body)
    return caught.value


def size(out) -> np.ndarray:
    box = out.body.shape.bounding_box()
    return box.max - box.min


def patch(out, name: str):
    return [p for r in out.body.roots if name in r.names for p in r.faces]


def points_of(out, name: str) -> np.ndarray:
    """Los triángulos de una cara con nombre."""
    shape = out.body.shape
    v, t = shape.arrays
    wanted = [shape.patches.index(p) for p in patch(out, name)]
    return v[t[np.isin(shape.tags, wanted)]]


def crossings(v: np.ndarray, t: np.ndarray) -> int:
    """Cuántas aristas atraviesan un triángulo que no tocan: cero si la malla no se atraviesa a sí misma."""
    tri = v[t]
    mid = tri.mean(axis=1)
    reach = np.linalg.norm(tri - mid[:, None], axis=2).max(axis=1)
    tree, most = cKDTree(mid), float(np.percentile(reach, 97))
    pairs = tree.query_pairs(2 * most, output_type="ndarray")
    big = [(i, j) for i in np.flatnonzero(reach > most) for j in tree.query_ball_point(mid[i], reach[i] + reach.max()) if j != i]
    # Por trozos: una pieza de copias trae decenas de millones de parejas y juntas pedirían varios GB
    return sum(_through(tri, t, mid, reach, x[k:k + 2_000_000].astype(int)) for x in (pairs, np.array(big).reshape(-1, 2)) for k in range(0, len(x), 2_000_000))


def _through(tri: np.ndarray, t: np.ndarray, mid: np.ndarray, reach: np.ndarray, pairs: np.ndarray) -> int:
    pairs = pairs[np.linalg.norm(mid[pairs[:, 0]] - mid[pairs[:, 1]], axis=1) < reach[pairs[:, 0]] + reach[pairs[:, 1]]]
    shared = (t[pairs[:, 0]][:, :, None] == t[pairs[:, 1]][:, None, :]).any(axis=(1, 2))
    pairs = np.vstack([pairs[~shared], pairs[~shared][:, ::-1]])
    total = 0
    for e in range(3):
        p, q = tri[pairs[:, 0], e], tri[pairs[:, 0], (e + 1) % 3]
        a, b, c = (tri[pairs[:, 1], k] for k in range(3))
        d, e1, e2 = q - p, b - a, c - a
        h = np.cross(d, e2)
        det = np.einsum("ij,ij->i", e1, h)
        with np.errstate(divide="ignore", invalid="ignore"):
            s = p - a
            u = np.einsum("ij,ij->i", s, h) / det
            x = np.cross(s, e1)
            w = np.einsum("ij,ij->i", d, x) / det
            along = np.einsum("ij,ij->i", e2, x) / det
        with np.errstate(invalid="ignore"):
            hit = (np.abs(det) > 1e-12) & (u > 1e-6) & (w > 1e-6) & (u + w < 1 - 1e-6) & (along > 1e-6) & (along < 1 - 1e-6)
        total += int(hit.sum())
    return total


def sound(out) -> None:
    shape = out.body.shape
    v, t = shape.arrays
    edges = np.sort(np.vstack([t[:, [0, 1]], t[:, [1, 2]], t[:, [2, 0]]]), axis=1)
    assert (np.unique(edges, axis=0, return_counts=True)[1] == 2).all(), "cada arista la comparten dos triángulos"
    assert len(shape.solids()) == 1 and crossings(v, t) == 0
    assert all(any(p in r.faces for r in out.body.roots) for p in shape.patches if p.area > 0), "hay caras sin nombre"


# --- Volumen y tamaño contra cuentas a mano ---------------------------------------------------------


def test_a_ball():
    out = make(BALL)
    assert out.body.volume == pytest.approx(4 / 3 * PI * 20**3, rel=0.001)
    assert size(out) == pytest.approx([40, 40, 40], abs=0.05)
    said = out.body.shape.info
    assert not said["exact"] and said["max_deviation_mm"] < 0.02 and any("es una malla" in n for n in out.notes)
    sound(out)


def test_two_balls_apart_are_two_pieces():
    """El mallado cuenta bien dos cuerpos sueltos; como pieza se niegan."""
    a, b = field.Ball(field.flat(np.eye(4)), 10), field.Ball(field.flat(np.array([[1, 0, 0, 40], [0, 1, 0, 0], [0, 0, 1, 0], [0, 0, 0, 1.0]])), 6)
    solid = surfacing.surface(field.Clay((field.Blend("a", masses=(a,)), field.Blend("b", masses=(b,))), 0.5), 0.5)
    assert solid.volume() == pytest.approx(4 / 3 * PI * (1000 + 216), rel=0.003) and len(solid.decompose()) == 2
    e = fails(BALL + "b = blob sphere 10 mm at [60, 0, 20] mm")
    assert e.code == "broken_apart" and "2 trozos" in e.message


def test_a_capsule():
    out = make("a = blob limb [[0, 0, 0], [0, 0, 60]] mm d 30 mm straight")
    assert out.body.volume == pytest.approx(PI * 15**2 * 60 + 4 / 3 * PI * 15**3, rel=0.001)
    assert size(out) == pytest.approx([30, 30, 90], abs=0.05)


def test_two_radii():
    """Cápsula de radios 10 y 4 con centros a 20: el cono es tangente a las dos bolas."""
    out = make("a = blob limb [[0, 0, 0], [0, 0, 20]] mm d [20, 8] mm straight")
    r1, r2, h = 10.0, 4.0, 20.0
    s = (r1 - r2) / h
    z1, z2, a1, a2 = r1 * s, h + r2 * s, r1 * math.sqrt(1 - s * s), r2 * math.sqrt(1 - s * s)
    cap = lambda r, d: PI * d * d * (3 * r - d) / 3  # noqa: E731
    want = cap(r1, r1 + z1) + PI * (z2 - z1) * (a1 * a1 + a1 * a2 + a2 * a2) / 3 + cap(r2, h + r2 - z2)
    assert out.body.volume == pytest.approx(want, rel=0.002)


def test_exact_shapes_as_masses():
    out = make("a = blob cylinder d 20 mm h 15 mm at [0, 0, 0] detail 0.4 mm")
    assert out.body.volume == pytest.approx(PI * 100 * 15, rel=0.003) and size(out) == pytest.approx([20, 20, 15], abs=0.05)
    out = make("a = blob box [30, 20, 10] mm at [0, 0, 0] detail 0.4 mm")
    assert out.body.volume == pytest.approx(6000, rel=0.006)
    out = make("a = blob revolve [[0, 0], [10, 0], [10, 12], [0, 12]] mm at [0, 0, 0] detail 0.5 mm")
    assert out.body.volume == pytest.approx(PI * 100 * 12, rel=0.006)
    out = make("d = rect [30, 20] mm\na = blob d h 8 mm at [0, 0, 0] detail 0.5 mm")
    assert out.body.volume == pytest.approx(4800, rel=0.008)


def test_soft_is_a_fillet_radius():
    """Dos paredes a escuadra con empalme de 5 mm: en el rincón se añade el área de un redondeo, (1 − π/4)·r²."""
    two = "a = blob box [60, 50, 12] mm at [0, 0, 0] detail 0.5 mm\nb = blob box [10, 30, 30] mm at [0, 0, 6] mm"
    add = volume(two + " soft 5 mm") - volume(two)
    assert add == pytest.approx((1 - PI / 4) * 25 * (2 * 30 + 2 * 10), rel=0.12), "el área de un redondeo por el perímetro del poste"


# --- Malla sana, simetría y orientación -------------------------------------------------------------


@pytest.mark.parametrize("name", ["gato", "mango_destornillador", "bandeja_pajaro"])
def test_samples_are_closed_and_do_not_cross_themselves(name):
    source = (ROOT / f"examples/forgedown/{name}.forge").read_text(encoding="utf-8")
    sound(engine.make(source, density=lambda _: 1240))


def test_mirror_is_symmetric():
    out = make(BALL + "b = blob limb [[12, 0, 25], [28, 6, 34]] mm d [12, 6] mm soft 4 mm mirror x\nc = dent at [10, -16, 28] mm r 6 mm depth 2 mm mirror x")
    solid = out.body.shape.manifold
    other = solid.mirror((1, 0, 0))
    assert (solid - other).volume() + (other - solid).volume() < 0.001 * solid.volume()
    v = out.body.shape.arrays[0]
    assert v[:, 0].max() == pytest.approx(-v[:, 0].min(), abs=0.05)


def test_orientation_is_not_mirrored():
    """Un brazo a +X, otro más corto a +Y: nada puede salir en espejo ni girado."""
    out = make(BALL + "x = blob limb [[0, 0, 20], [50, 0, 20]] mm d 8 mm straight\ny = blob limb [[0, 0, 20], [0, 35, 20]] mm d 8 mm straight\nz = pull at [0, 0, 40] mm r 10 mm by [0, -5, 0] mm")
    box = out.body.shape.bounding_box()
    assert box.max[:2] == pytest.approx([54, 39], abs=0.1) and box.min[:2] == pytest.approx([-20, -20], abs=0.1)
    v = out.body.shape.arrays[0]
    assert v[v[:, 2] > 39][:, 1].mean() < -1, "el tirón va hacia −Y"


def test_dir_turn_and_components():
    out = make("a = blob ellipsoid [10, 20, 40] mm at [0, 0, 0] dir x turn 90 deg")
    assert size(out) == pytest.approx([40, 10, 20], abs=0.1)
    inside = 'forgedown 1\ncomponent gota(largo: 30 mm) {\n  c = blob limb [[0, 0, 0], [0, 0, largo]] mm d [12, 6] mm straight\n}\npart "p" {\n  g = gota on yz at [0, 0]\n}'
    box = engine.make(inside).body.shape.bounding_box()
    assert box.min[0] == pytest.approx(-6, abs=0.1) and box.max[0] == pytest.approx(33, abs=0.1)


# --- Retoques y texturas ----------------------------------------------------------------------------


@pytest.mark.parametrize("line, sign", [("swell at [0, -20, 20] mm r 10 mm by 3 mm", 1), ("dent at [0, -20, 20] mm r 10 mm depth 3 mm", -1),
                                        ("flatten at [0, -18, 20] mm r 12 mm", -1), ("grain at [0, -20, 20] mm r 14 mm pitch 3 mm depth 0.8 mm", -1),
                                        ("ribs at [0, -20, 20] mm r 14 mm pitch 4 mm depth 1 mm", -1), ("flutes at [0, 0, 20] mm r 30 mm count 16 depth 1 mm", -1),
                                        ("pull at [0, -20, 20] mm r 12 mm by [0, -5, 0] mm", 1)])
def test_each_brush_moves_material_the_right_way(line, sign):
    out = make(BALL + "r = " + line)
    assert (out.body.volume - volume(BALL)) * sign > 5
    sound(out)


def test_depth_of_a_brush_is_what_it_says():
    front = lambda body: make(body).body.shape.bounding_box().min[1]  # noqa: E731
    assert front(BALL + "b = swell at [0, -20, 20] mm r 12 mm by 3 mm") == pytest.approx(-23, abs=0.05)
    v = make(BALL + "b = dent at [0, -20, 20] mm r 12 mm depth 3 mm").body.shape.arrays[0]
    middle = v[(np.hypot(v[:, 0], v[:, 2] - 20) < 0.8) & (v[:, 1] < 0)]
    assert middle[:, 1].min() == pytest.approx(-17, abs=0.1)


def test_flatten_and_smooth_and_pinch():
    v = make(BALL + "b = flatten at [0, -18, 20] mm r 12 mm dir -y").body.shape.arrays[0]
    near = v[(np.hypot(v[:, 0], v[:, 2] - 20) < 5) & (v[:, 1] < 0)]
    assert near[:, 1] == pytest.approx(-18, abs=0.02), "el plano pasa por el punto escrito"
    seam = "a = blob box [30, 30, 10] mm at [0, 0, 0] detail 0.5 mm\nb = blob box [12, 12, 10] mm at [0, 0, 9] mm"
    assert volume(seam + "\ns = smooth path [[-6, -6, 10], [6, -6, 10]] mm r 6 mm by 2 mm") != pytest.approx(volume(seam), abs=1)
    sound(make(BALL + "p = pinch path [[0, -20, 20], [0, -14, 34], [0, 0, 40]] mm r 10 mm by 3 mm"))


def _slice_z(shape, z0: float) -> np.ndarray:
    """Los puntos donde el plano z = z0 corta la malla."""
    v, t = shape.arrays
    points = []
    for tri in v[t]:
        d = tri[:, 2] - z0
        if np.all(d > 1e-9) or np.all(d < -1e-9):
            continue
        for i in range(3):
            a, b = tri[i], tri[(i + 1) % 3]
            da, db = d[i], d[(i + 1) % 3]
            if (da > 0) != (db > 0):
                points.append(a + da / (da - db) * (b - a))
            elif abs(da) < 1e-9:
                points.append(a)
    return np.unique(np.round(points, 5), axis=0) if points else np.zeros((0, 3))


def _fit_radius(points: np.ndarray, guess: tuple[float, float, float]) -> float:
    """Radio del círculo que mejor pasa por una sección curva."""
    res = least_squares(lambda c: np.hypot(points[:, 0] - c[0], points[:, 1] - c[1]) - c[2], guess, loss="soft_l1", f_scale=0.05)
    return float(res.x[2])


@pytest.mark.parametrize("line", [
    "s = smooth path [[20, 20, 0], [20, 20, 40]] mm r 12 mm",
    "s = smooth path [[20, 20, 0], [20, 20, 40]] mm r 10 mm by 4 mm",
])
def test_smooth_rounds_a_sharp_edge_to_the_requested_radius(line):
    out = make("c = blob box [40, 40, 40] mm at [0, 0, 0] detail 0.4 mm\n" + line)
    sound(out)
    assert patch(out, "c|skin"), "el nombre de la masa anterior sigue valiendo"
    points = _slice_z(out.body.shape, 20.0)
    arc = points[(points[:, 0] > 14) & (points[:, 1] > 14) & (points[:, 0] < 19.97) & (points[:, 1] < 19.97)]
    assert 3.4 <= _fit_radius(arc, (16, 16, 4)) <= 4.6, "el radio de la arista en su parte media"


def test_smooth_leaves_no_waves_at_the_zone_edge():
    """En la cara plana, fuera de la zona no se mueve nada y la segunda diferencia no cambia de signo."""
    box = field.Slab(field.flat(np.eye(4)), (20, 20), (0, 40))
    zone = field.Zone(((20, 20, 0), (20, 20, 40)), 10.0)
    clay = field.Clay((field.Blend("a", masses=(box,)), field.Smooth("s", zones=(zone,), by=4.0)))
    xs, ys = np.linspace(5, 19, 1121), np.linspace(15, 20.3, 1801)
    xx, yy = np.meshgrid(xs, ys, indexing="ij")
    points = np.stack([xx.ravel(), yy.ravel(), np.full(xx.size, 20.0)], axis=1)
    values = clay.value(points).reshape(xx.shape)
    surface = []
    for i in range(len(xs)):
        h = values[i]
        hits = np.where(np.sign(h[:-1]) != np.sign(h[1:]))[0]
        j = hits[np.argmin(np.abs(ys[hits] - 20))]
        surface.append(ys[j] - h[j] * (ys[j + 1] - ys[j]) / (h[j + 1] - h[j]))
    deviation = 20 - np.array(surface)
    assert np.max(np.abs(deviation[xs <= 9.9])) < 1e-6, "fuera de la zona no hay cambio"
    second = np.diff(deviation[(xs >= 5) & (xs <= 16)], 2)
    assert np.max(np.abs(second)) < 0.03, "sin ondas de más de 0,03 mm"
    signs = np.sign(second[np.abs(second) > 1e-4])
    assert not np.any((signs[:-1] != 0) & (signs[1:] != 0) & (signs[:-1] != signs[1:])), "la segunda diferencia no cambia de signo"


def test_smooth_rounds_the_corner_between_two_balls():
    radius = 12.0
    offset = radius / math.sqrt(2)
    crease = math.sqrt(radius**2 - offset**2)
    base = (f"a = blob sphere {2 * radius} mm at [{-offset:.4f}, 0, {radius}] mm detail 0.25 mm\n"
            f"b = blob sphere {2 * radius} mm at [{offset:.4f}, 0, {radius}] mm\n")
    sharp = make(base)
    out = make(base + f"s = smooth at [0, {-crease:.4f}, {radius}] mm r 6 mm by 4 mm")
    assert out.body.volume - sharp.body.volume > 2, "el rincón rellena material"
    sound(out)
    assert patch(out, "a|skin") and patch(out, "b|skin")
    before = _slice_z(sharp.body.shape, radius)
    after = _slice_z(out.body.shape, radius)
    apex = lambda p: p[(np.abs(p[:, 0]) < 0.2) & (p[:, 1] < -6)][:, 1].min()  # noqa: E731
    moved = apex(before) - apex(after)
    assert moved > 0.4, "el vértice del rincón se redondea hacia fuera"
    arc = after[(np.abs(after[:, 0]) < 5) & (after[:, 1] < -6)]
    left = arc[(arc[:, 0] > -1.6) & (arc[:, 0] < -0.4)]
    right = arc[(arc[:, 0] > 0.4) & (arc[:, 0] < 1.6)]
    slope_left = np.polyfit(left[:, 0], left[:, 1], 1)[0]
    slope_right = np.polyfit(right[:, 0], right[:, 1], 1)[0]
    assert abs(math.atan(slope_left) - math.atan(slope_right)) < 0.5, "el rincón ya no es un pico"


@pytest.mark.parametrize("quick", [False, True])
def test_pinch_raises_a_ridge_without_teeth(quick):
    out = make(BALL + "p = pinch at [0, -20, 20] mm r 10 mm by 3 mm", quick=quick)
    sound(out)
    assert patch(out, "a|skin")
    v = out.body.shape.arrays[0]
    rise = np.hypot(np.hypot(v[:, 0], v[:, 1]), v[:, 2] - 20) - 20
    assert rise.max() >= 0.7 * 3, "la cresta llega al menos al 70 % de lo pedido"
    assert rise.max() <= 3.15
    if not quick:
        selected = v[(np.abs(v[:, 2] - 20) < 0.6) & (v[:, 1] < -10)]
        heights = np.hypot(np.hypot(selected[:, 0], selected[:, 1]), selected[:, 2] - 20) - 20
        bins = np.arange(-6, 6.1, 0.8)
        profile = [heights[(selected[:, 0] >= a) & (selected[:, 0] < b)].max()
                   for a, b in zip(bins[:-1], bins[1:], strict=False)
                   if ((selected[:, 0] >= a) & (selected[:, 0] < b)).any()]
        peaks = sum(profile[i] > profile[i - 1] + 0.05 and profile[i] > profile[i + 1] + 0.05 for i in range(1, len(profile) - 1))
        assert peaks <= 1, "una sola cresta, sin dientes"


@pytest.mark.parametrize("quick", [False, True])
def test_smooth_all_softens_every_edge(quick):
    out = make("c = blob box [40, 40, 40] mm at [0, 0, 0] detail 0.4 mm\ns = smooth all by 2 mm", quick=quick)
    sound(out)
    assert out.body.volume < 64000
    if not quick:
        points = _slice_z(out.body.shape, 20.0)
        arc = points[(points[:, 0] > 14) & (points[:, 1] > 14) & (points[:, 0] < 19.97) & (points[:, 1] < 19.97)]
        assert 1.5 <= _fit_radius(arc, (18, 18, 2)) <= 2.4
        assert volume("c = blob box [40, 40, 40] mm at [0, 0, 0] detail 0.4 mm\ns = smooth all") < 64000


@pytest.mark.parametrize("body, says", [
    ("c = blob box [40, 40, 40] mm at [0, 0, 0] detail 0.4 mm\ns = smooth at [20, 20, 20] mm r 3 mm by 4 mm", "no cabe en una zona"),
    ("c = blob box [40, 40, 40] mm at [0, 0, 0] detail 0.4 mm\ns = smooth at [20, 20, 20] mm r 4 mm by 0.3 mm", "no se ve con celdas"),
    ("c = blob box [40, 40, 40] mm at [0, 0, 0] detail 0.4 mm\ns = smooth all r 4 mm", "no lleva `at`"),
    ("c = blob box [40, 40, 40] mm at [0, 0, 0] detail 0.4 mm\ns = smooth r 4 mm", "lleva `at`"),
    ("c = blob box [40, 40, 40] mm at [0, 0, 0] detail 0.4 mm\ns = smooth at [20, 20, 20] mm by 2 mm", "lleva `r`"),
    (BALL + "p = pinch at [0, -20, 20] mm r 5 mm by 3 mm", "demasiado para un radio"),
    (BALL + "p = pinch at [50, 0, 20] mm r 5 mm by 1 mm", "queda fuera de la pieza"),
])
def test_smooth_and_pinch_refusals(body, says):
    e = fails(body)
    assert says in f"{e.message} {e.hint}", e.message


@pytest.mark.parametrize("name", ["gato", "mango_destornillador", "bandeja_pajaro", "pomo_filo"])
def test_samples_are_closed_in_quick_mode(name):
    source = (ROOT / f"examples/forgedown/{name}.forge").read_text(encoding="utf-8")
    sound(engine.make(source, quick=True, density=lambda _: 1240))


# --- Lo exacto sobre lo esculpido -------------------------------------------------------------------


def test_a_drilled_hole_measures_what_it_says():
    out = make(BALL + BASE + "h = hole 8 mm on base.end at [3, -2] mm depth 15 mm")  # Vista desde abajo, su y es la −Y
    wall = points_of(out, "h|side")
    radii = np.hypot(wall[..., 0] - 3, wall[..., 1] - 2)
    assert radii.max() == pytest.approx(4, abs=0.001) and radii.min() > 4 - 0.002
    assert np.hypot(wall.mean(axis=1)[:, 0] - 3, wall.mean(axis=1)[:, 1] - 2).min() > 4 - 0.004, "tampoco las cuerdas se meten"
    floor = points_of(out, "base|end")
    assert np.abs(floor[..., 2] - 2).max() < 1e-9 and out.body.shape.bounding_box().min[2] == pytest.approx(2, abs=1e-9)
    assert patch(out, "h|side")[0].radius == pytest.approx(4) and patch(out, "h|side")[0].geom_type.name == "CYLINDER"
    removed = volume(BALL + BASE) - out.body.volume
    assert removed == pytest.approx(PI * 16 * 15, rel=0.002)
    sound(out)


def test_through_hole_and_copies():
    one = make(BALL + "h = hole 6 mm at [0, 0, 40] mm dir -z all")
    three = make(BALL + BASE + "h = hole 5 mm on base.end at [-8, 0] mm depth 10 mm\nm = repeat h by [8, 0, 0] mm count 3")
    assert patch(one, "h|side") and patch(three, "m|[1].side") and patch(three, "m|[2].side")
    sound(three)


def test_add_keep_and_flat_faces_after_sculpting():
    out = make(BALL + BASE + "p = add cylinder d 10 mm h 8 mm at [0, 0, 36] mm\nk = keep box [30, 60, 100] mm at [0, 0, 0]")
    assert size(out) == pytest.approx([30, 2 * math.sqrt(20**2 - 0), 42], abs=0.3)
    assert patch(out, "p|end") and patch(out, "k|right") and patch(out, "a|skin")
    sound(out)


# --- Puntos sobre la piel, vaciado y óvalos ----------------------------------------------------------


@pytest.mark.parametrize("wide", [30, 44])
def test_a_point_on_the_skin_follows_the_piece(wide):
    """El hueco del dedo se mueve con el mango: la misma línea, con otro grosor, sigue hundiendo 2 mm justo en la piel."""
    grip = f"a = blob cylinder {wide} mm h 100 mm at [0, 0, 0] detail 1 mm\n"
    shape = make(grip + "b = dent side -y along 0.7 r 9 mm depth 2 mm").body.shape
    front = lambda z: 60 - min(shape.crossings(np.array([0.01, -60, z]), np.array([0.0, 1, 0])))  # noqa: E731
    assert front(70) == pytest.approx(wide / 2 - 2, abs=0.1) and front(30) == pytest.approx(wide / 2, abs=0.05)


def test_the_skin_is_found_off_centre_lying_down_and_in_a_component():
    bent = make("a = blob limb [[0, 0, 0], [0, 30, 50], [0, 0, 100]] mm d 20 mm detail 1 mm\nb = blob sphere 6 mm side -y along 0.5")
    assert any(abs(p[1] - 17) < 1 for p in points_of(bent, "b|skin").reshape(-1, 3))  # En la curva del mango (y = 30 − 10 − 3), no en el eje del origen
    lying = make("a = blob box [100, 30, 20] mm at [0, 0, 0] detail 1 mm\nb = blob sphere 8 mm side z axis x along 0.9 shift 5 mm")
    top = points_of(lying, "b|skin").reshape(-1, 3)
    peak = top[top[:, 2].argmax()]
    assert abs(peak[0] - 40) < 0.8 and abs(abs(peak[1]) - 5) < 0.8 and abs(peak[2] - 24) < 0.3


@pytest.mark.parametrize("wall", [2, 3])
def test_a_hollow_leaves_the_wall_it_says(wall):
    egg = "a = blob ellipsoid [60, 50, 90] mm at [0, 0, 45] mm detail 1 mm\n" + BASE
    whole, out = make(egg), make(egg + f"h = hollow {wall} mm open base.end")
    sound(out)
    inner = np.unique(points_of(out, "h|new").reshape(-1, 3), axis=0)
    skin = points_of(whole, "a|skin").reshape(-1, 3, 3)
    d = field._closest(inner[inner[:, 2] > 2.5], field.Near(skin))
    assert d.min() > wall - 0.06 and np.median(d) == pytest.approx(wall, abs=0.02)
    assert inner[:, 2].min() == pytest.approx(2, abs=1e-6)  # Abierto justo en el corte
    assert out.body.volume < 0.35 * whole.body.volume


def test_a_closed_hollow_says_so_and_a_hole_opens_it():
    shut = make(BALL + "h = hollow 3 mm")
    assert shut.body.volume == pytest.approx(4 / 3 * PI * (20**3 - 17**3), rel=0.01) and any("cerrado por dentro" in n for n in shut.notes)
    opened = make(BALL + BASE + "h = hollow 3 mm\nd = hole 6 mm on base.end")
    sound(opened)
    assert opened.body.volume < shut.body.volume


def test_ovals_are_smooth_and_measure_what_they_say():
    out = make("a = add ovals [[0, 30, 24], [40, 24, 20], [90, 32, 26]] mm at [0, 0, 0]")
    box = out.body.shape.bounding_box()
    assert np.allclose([*(box.max - box.min)], [32, 26, 90], atol=0.05) and patch(out, "a|start") and patch(out, "a|end") and len(patch(out, "a|side")) == 1
    straight = make("a = add ovals [[0, 30, 20], [40, 30, 20]] mm at [0, 0, 0]").body.volume
    assert straight == pytest.approx(PI * 15 * 10 * 40, rel=1e-3)
    vase = "ovals [[0, 30, 20], [40, 18, 26, 6, 0], [90, 34, 24]] mm at [0, 0, 0]"
    exact, clay = make(f"a = add {vase}").body, make(f"a = blob {vase} detail 1 mm").body
    assert clay.volume == pytest.approx(exact.volume, rel=5e-3)  # La misma piel por los dos caminos
    from agent3d.plugins.forge.clay import meshbody

    skin = clay.shape.arrays[0]
    skin = skin[(skin[:, 2] > 2) & (skin[:, 2] < 88)]
    solid = meshbody._exact(exact)[0].to_mesh64()
    near = field.Near(field._pieces(np.asarray(solid.vert_properties, float)[:, :3], np.asarray(solid.tri_verts, np.int64)))
    assert field._closest(skin, near).max() < 0.08


def test_pruning_triangles_changes_nothing():
    """La cota que descarta triángulos es exacta: sale lo mismo que midiéndolos los dieciséis."""
    v, t = make(BALL).body.shape.arrays
    near = field.Near(field._pieces(v, t))
    p = np.random.default_rng(3).uniform(-30, 45, (4000, 3))
    _, which = near.tree.query(p, k=16)
    every = np.min([field._to_triangle(p, near, which[:, j]) for j in range(16)], axis=0)
    assert np.array_equal(field._closest(p, near), every)


def test_the_ready_grip_works_and_is_the_sample():
    text_ = helping.topic("empuñadura")
    out = engine.make(text_[text_.index("forgedown 1"):])
    sound(out)
    assert out.body.volume < 60_000
    grown = engine.make(text_[text_.index("forgedown 1"):], {"fondo": 45, "pared": 4})
    assert size(grown)[1] > size(out)[1] + 6


# --- Lo que se niega --------------------------------------------------------------------------------


@pytest.mark.parametrize("body, says", [
    (BALL + "b = blob sphere 6 mm at [20, 0, 20] mm soft 30 mm", "mayor que la masa"),
    (BALL + "b = blob sphere 6 mm at [0, 0, 20] mm", "queda entera dentro"),
    (BALL + "b = carve sphere 6 mm at [60, 0, 20] mm", "no hay material que quitar"),
    (BALL + "b = carve sphere 60 mm at [0, 0, 20] mm", "no queda material"),
    (BALL + "b = carve sphere 39.9 mm at [0.05, 0, 20] mm", "no queda material"),
    (BALL + "b = dent at [50, 0, 20] mm r 5 mm depth 1 mm", "queda fuera de la pieza"),
    (BALL + "b = swell at [20, 0, 20] mm r 5 mm by 4 mm", "demasiado para un radio"),
    (BALL + "b = ribs at [20, 0, 20] mm r 10 mm pitch 3 mm depth 2 mm", "cuchillas"),
    ("a = blob sphere 40 mm detail 1 mm\nb = grain at [20, 0, 0] mm r 10 mm pitch 2 mm depth 0.5 mm", "no se ve con detail"),
    ("a = blob sphere 4 mm detail 5 mm", "no se vería"),
    ("a = blob sphere 4000 mm", "no cabe en la rejilla"),
    ("a = blob sphere 0.2 mm", "no se vería"),
    (BALL + "b = blob sphere 10 mm at [0, 0, 40] mm detail 1 mm", "solo en el primer"),
    ("a = carve sphere 4 mm", "aún no hay nada"),
    ("a = add box [10, 10, 10] mm at [0, 0, 0]\nb = blob sphere 10 mm at [0, 0, 10] mm", "antes que lo exacto"),
    (BALL + BASE + "b = dent at [20, 0, 20] mm r 5 mm depth 1 mm", "antes que lo exacto"),
    (BALL + BASE + "r = round 2 mm edges base.end", "superficies exactas"),
    (BALL + BASE + "r = chamfer 1 mm edges base.end", "superficies exactas"),
    (BALL + "r = hollow 2 mm open a.skin", "cara plana"),
    (BALL + "r = hollow 0.2 mm", "no se ve con celdas"),
    (BALL + "r = hollow 25 mm", "no queda hueco"),
    (BALL + "b = dent side z r 5 mm depth 1 mm", "axis y"),
    (BALL + "b = dent side -y at [0, -20, 20] mm r 5 mm depth 1 mm", "uno de los tres"),
    (BALL + "b = dent at [0, -20, 20] mm along 0.5 r 5 mm depth 1 mm", "van con `side`"),
    (BALL + "b = dent side -y along 71 r 5 mm depth 1 mm", "0.71"),
    (BALL + "b = dent side -y shift 30 mm r 5 mm depth 1 mm", "no se toca la pieza"),
    (BALL + "h = hole 8 mm on a.skin", "no es plana"),
    (BALL + "m = mirror all across yz", "no se copia entera"),
    (BALL + "b = blob torus 4 mm", "va una masa"),
    (BALL + "b = blob limb [[0, 0, 20], [0, 0, 60]] mm d [4, 5, 6] mm", "3 diámetros"),
    (BALL + "b = blob sphere 6 mm on xy at [0, 0]", "no se apoya en caras"),
    ("a = add sphere 10 mm at [0, 0, 0]\nb = cut ellipsoid [2, 2, 2] mm at [0, 0, 0]", "va una forma"),
])
def test_refusals(body, says):
    e = fails(body)
    assert says in f"{e.message} {e.hint}", e.message


def test_a_brush_outside_says_where_the_surface_is():
    assert "[20, 0, 20]" in fails(BALL + "b = dent at [50, 0, 20] mm r 5 mm depth 1 mm").hint


# --- Parámetros, repetición y tiempo ----------------------------------------------------------------


def test_a_measure_rebuilds_the_shape_and_quick_is_coarser():
    source = text("param diam = 40 mm in 20..60\na = blob sphere diam at [0, 0, 0]")
    big = engine.make(source, {"diam": 50})
    assert big.body.volume == pytest.approx(PI * 50**3 / 6, rel=0.001)
    rough = engine.make(source, {"diam": 50}, quick=True)
    assert rough.body.shape.info["triangles"] < big.body.shape.info["triangles"] / 2
    assert rough.body.volume == pytest.approx(big.body.volume, rel=0.01)


def test_same_text_same_mesh_in_another_process():
    import hashlib

    source = ROOT / "examples/forgedown/bandeja_pajaro.forge"
    source_text = source.read_text(encoding="utf-8")
    code = ("import hashlib,sys; from agent3d.plugins.forge import engine, meshbody; "
            "r = engine.make(open(sys.argv[1], encoding='utf-8').read(), density=lambda _: 1240); d = meshbody.mesh_data(r.body)[0]; "
            "print(hashlib.sha1(d.positions.tobytes() + d.indices.tobytes()).hexdigest())")
    here = [subprocess.run([sys.executable, "-c", code, str(source)], capture_output=True, text=True, check=True, cwd=ROOT / "backend").stdout for _ in range(2)]  # noqa: S603
    out = engine.make(source_text, density=lambda _: 1240, cache=engine.Cache())
    data = meshbody.mesh_data(out.body)[0]

    assert here[0] == here[1] and here[0].strip() == hashlib.sha1(data.positions.tobytes() + data.indices.tobytes()).hexdigest()


def test_help_has_its_own_topic():
    page = helping.reference()
    assert "tema sculpt" in helping.overview() and len(helping.overview()) < 10_000
    for name, e in [*SCULPTS.items(), *MASSES.items()]:
        assert f"### `{name}`" in page and e.example in page and name in helping.topic("sculpt") and helping.topic(name)
        out = make(e.example)
        assert out.body.volume > 0
    assert engine.make(helping.SCULPT.split("\n\n")[1]).body.volume > 0


# --- En el proyecto ---------------------------------------------------------------------------------


def test_create_edit_save_and_reopen(rt, run, tmp_path):
    source = text('material pla\nparam paso = 8 mm in 6..10\na = blob sphere 30 mm at [0, 0, 15] mm\nb = blob sphere 18 mm at [0, 0, 32] mm soft 4 mm\nbase = cut box [80, 80, 20] mm at [0, 0, -18] mm\nh = hole paso on base.end depth 12 mm')
    shown = run("forge.create", source=source, preview=True)
    assert shown["mesh"]["exact"] is False and not rt.project.document.parts
    out = run("forge.create", source=source)
    doc, pid = rt.project.document, out["part"]
    g = doc.geometries[doc.parts[pid].geometry]
    assert g.source == "mesh" and g.closed and g.volume == pytest.approx(out["volume_mm3"], rel=1e-4) and g.bbox_min[2] == pytest.approx(2, abs=1e-4)
    with pytest.raises(A3DError):
        rt.project.geometry.shape(g.id)
    read = run("forge.read", part=pid, faces=True)
    assert read["in_sync"] and {"a.skin", "b.skin", "h.side", "base.end"} <= set(read["face_ids"])
    seen = run("measure.entities", part=pid, kinds=["cylinder"])
    assert seen["entities"][0]["diameter_mm"] == pytest.approx(8, abs=0.01)
    assert rt.bus.execute("shape.export", {"parts": [pid]}, actor="agent").error["code"] == "nothing_to_export"
    glimpse = run("forge.glimpse", part=pid, params={"paso": 10})
    assert glimpse["mesh"] and glimpse["size"][0] == pytest.approx(30, abs=1)
    edited = run("forge.edit", part=pid, params={"paso": 10})
    assert edited["volume_mm3"] < out["volume_mm3"] and doc.parts[pid].id == pid
    after = rt.project.document
    saved = after.geometries[after.parts[pid].geometry]
    run("project.save", path="e.a3d")
    run("project.new", name="Otro")
    run("project.open", path=str(rt.home / "e.a3d") if (rt.home / "e.a3d").is_file() else "e.a3d")
    again = rt.project.document
    assert again.geometries[again.parts[pid].geometry].volume == pytest.approx(saved.volume, rel=1e-6)
    assert run("forge.read", part=pid)["in_sync"]
    assert run("forge.try", part=pid, count=4)["ok"]


def test_a_sculpted_part_has_mass_and_inertia(rt, run):
    from agent3d.plugins.motion.shapes import solid

    out = run("forge.create", source=text("material pla\na = blob sphere 40 mm at [0, 0, 20] mm"))
    doc = rt.project.document
    body = solid(rt.project.geometry, doc.parts[out["part"]].geometry)
    density = doc.materials[doc.parts[out["part"]].material].density
    r = 20.0
    mass = 4 / 3 * PI * r**3
    assert body.closed and body.volume * density == pytest.approx(mass * density, rel=0.002)
    assert np.diag(body.inertia) == pytest.approx([2 / 5 * mass * r * r] * 3, rel=0.005)
    job = run("motion.simulate", duration=0.5, draft=True)
    done = rt.jobs.wait(job.id, 120)
    assert done.status == "done", done.error


def test_a_sculpted_part_is_downloaded_as_a_closed_mesh_but_not_as_an_outline(rt, run):
    run("project.new", name="Bola")
    part = run("forge.create", source='forgedown 1\npart "Bola" {\n  a = blob sphere 30 mm at [0, 0, 15] mm\n}')["part"]
    out = run("export.model", format="3mf", parts=[part])
    assert out["closed"] and not out["warnings"] and out["volume_mm3"] == pytest.approx(4 / 3 * 3.14159265 * 15**3, rel=2e-3)
    assert rt.bus.execute("export.outline", {"part": part}).error["code"] == "mesh_has_no_face"


def _teeth(solid, low: float) -> int:
    """Aristas que se hunden más de 5° por encima de `low` mm: en un canto convexo no debe haber ninguna."""
    mesh = solid.to_mesh64()
    v, t = np.asarray(mesh.vert_properties, float)[:, :3], np.asarray(mesh.tri_verts, np.int64)
    n = np.cross(v[t[:, 1]] - v[t[:, 0]], v[t[:, 2]] - v[t[:, 0]])
    n /= np.linalg.norm(n, axis=1)[:, None]
    ends = np.sort(np.vstack([t[:, [0, 1]], t[:, [1, 2]], t[:, [2, 0]]]), axis=1)
    order = np.lexsort((ends[:, 1], ends[:, 0]))
    face = np.tile(np.arange(len(t)), 3)
    a, b, edge = face[order[::2]], face[order[1::2]], ends[order[::2]]
    inward = np.einsum("ij,ij->i", v[t[b]].mean(axis=1) - v[t[a]].mean(axis=1), n[a]) > 1e-6
    bent = np.einsum("ij,ij->i", n[a], n[b]) < np.cos(np.radians(5))
    return int((inward & bent & (v[edge].mean(axis=1)[:, 2] > low)).sum())


@pytest.mark.parametrize("round_by", [None, 2.0])
def test_the_rim_of_a_cap_has_no_saw_teeth(round_by):
    """Salía en dientes de sierra, vivo o redondeado: unas cien aristas hundidas en el borde de una tapa ovalada."""
    tower = field.Tower((1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0), ((0, 30, 38), (40, 30.6, 39.1), (80, 27, 34.2), (115, 31.5, 38.8)))
    nodes = (field.Blend("a", masses=(tower,)), *([field.Smooth("s", every=True, by=round_by)] if round_by else []))
    assert _teeth(surfacing.surface(field.Clay(nodes, 1.2), 1.2), 109) <= 10


def test_a_sharp_box_keeps_its_corners_and_its_volume():
    """Girada, para que ninguna cara caiga en la rejilla: antes perdía casi el 1 % en las aristas."""
    box = field.Slab((0.8, -0.6, 0, 0, 0.6, 0.8, 0, 0, 0, 0, 1, 0), half=(10.3, 10.3), z=(0, 20.7))
    solid = surfacing.surface(field.Clay((field.Blend("a", masses=(box,)),), 1.2), 1.2, rounds=1)
    assert solid.volume() == pytest.approx(20.6**2 * 20.7, rel=2e-3)
    assert not surfacing.folded(solid)


def _bends(solid, degrees: float = 40) -> tuple[int, int]:
    """Cuántos tramos tiene la arista viva y en cuántos sitios da un quiebro de más de `degrees`. Las esquinas, donde se juntan tres, no cuentan."""
    mesh = solid.to_mesh64()
    v, t = np.asarray(mesh.vert_properties, float)[:, :3], np.asarray(mesh.tri_verts, np.int64)
    n = np.cross(v[t[:, 1]] - v[t[:, 0]], v[t[:, 2]] - v[t[:, 0]])
    n /= np.maximum(np.linalg.norm(n, axis=1), 1e-12)[:, None]
    ends = np.sort(np.vstack([t[:, [0, 1]], t[:, [1, 2]], t[:, [2, 0]]]), axis=1)
    order, face = np.lexsort((ends[:, 1], ends[:, 0])), np.tile(np.arange(len(t)), 3)
    sharp = ends[order[::2]][np.einsum("ij,ij->i", n[face[order[::2]]], n[face[order[1::2]]]) < np.cos(np.radians(35))]
    around: dict[int, list[int]] = {}
    for a, b in sharp.tolist():
        around.setdefault(a, []).append(b)
        around.setdefault(b, []).append(a)
    turns = 0
    for i, near in around.items():
        if len(near) == 2:
            one, two = v[i] - v[near[0]], v[near[1]] - v[i]
            turns += float(one @ two) < np.cos(np.radians(degrees)) * np.linalg.norm(one) * np.linalg.norm(two)
    return len(sharp), turns


@pytest.mark.parametrize("cell", [0.8, 1.2])
@pytest.mark.parametrize(("body", "edge"), [
    ("a = blob cylinder d 36 mm h 24 mm at [0, 0, 0] mm detail {c} mm\n b = carve cylinder d 14 mm h 80 mm at [-30, -10, 24] mm dir [1, 0.4, -0.2]", 340),
    ("a = blob cylinder d 30 mm h 40 mm at [0, 0, 0] mm dir [1, 2, 3] detail {c} mm", 189),
    ("a = blob ovals [[0, 30, 38], [40, 30.6, 39.1], [80, 27, 34.2]] mm at [0, 0, 0] mm dir [1, 2, 5] detail {c} mm", 204),
    ("a = blob cylinder d 40 mm h 40 mm at [0, 0, 0] mm dir [1, 2, 4] detail {c} mm\n b = carve cylinder d 36 mm h 60 mm at [1.09, 2.18, 4.36] mm dir [1, 2, 4]", 478),
])
def test_no_edge_comes_out_like_a_saw(cell, body, edge):
    """Un solo cruce de la malla dejaba sin repasar toda la pieza: el primer caso salía con mil tramos de arista viva y 157 quiebros."""
    text = body.format(c=cell)
    count, turns = _bends(engine.make('forgedown 1\npart "P" {\n ' + text + "\n}").body.shape.manifold)
    assert count < 1.25 * edge / cell and turns <= 16
