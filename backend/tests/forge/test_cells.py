"""Huecos orgánicos: nervio mínimo, sin picos, simétricos, por donde va la fuerza y con el volumen contado exacto."""

from __future__ import annotations

import re

import numpy as np
import pytest
from manifold3d import CrossSection

from agent3d.plugins.forge import cells, engine, lighten
from agent3d.plugins.forge.ops.shapes import smooth_points

W, H, RIB = 120.0, 60.0, 4.0


def beam():
    """Una ménsula de lado, con su flexión y su cortante de libro."""
    at = np.stack(np.meshgrid(np.linspace(-W / 2, W / 2, 41), np.linspace(-H / 2, H / 2, 21), indexing="ij"), 2).reshape(-1, 2)
    inertia = H**3 / 12
    sx, cut = -(W / 2 - at[:, 0]) * at[:, 1] / inertia, (H * H / 4 - at[:, 1] ** 2) / 2 / inertia
    s = np.zeros((len(at), 2, 2))
    s[:, 0, 0], s[:, 0, 1], s[:, 1, 0] = sx, cut, cut
    return cells.Force(at, np.sqrt(sx**2 + 3 * cut**2), s @ s)


@pytest.fixture(scope="module")
def plate():
    return CrossSection([np.array([[-W / 2, -H / 2], [W / 2, -H / 2], [W / 2, H / 2], [-W / 2, H / 2]])]).offset(-RIB - cells.SPARE)


def holes(plate, size, limit):
    return [r for c in cells.cells(plate, size, RIB, beam()) if (r := cells.hole(c, plate, RIB, limit)) is not None]


@pytest.mark.parametrize("size", [30, 20, 15])
def test_the_rib_is_always_there_and_no_curve_is_sharp(plate, size):
    lines = [smooth_points(np.array(r), 24) for r in holes(plate, size, 1e9)]
    assert len(lines) >= 6
    for i, a in enumerate(lines):
        assert W / 2 - np.abs(a[:, 0]).max() > RIB - 1e-3 and H / 2 - np.abs(a[:, 1]).max() > RIB - 1e-3
        for b in lines[i + 1 :]:
            assert np.linalg.norm(a[:, None] - b, axis=2).min() > RIB - 1e-3
        back, on = a - np.roll(a, 1, axis=0), np.roll(a, -1, axis=0) - a
        turn = np.abs(np.arctan2(back[:, 0] * on[:, 1] - back[:, 1] * on[:, 0], (back * on).sum(1)))
        assert (turn / np.linalg.norm(back + on, axis=1) * 2).max() < 1 / 0.8, "ninguna curva por debajo de 0,8 mm de radio"


def test_holes_shrink_where_the_material_works_and_the_drawing_is_symmetric(plate):
    work = [c.work for c in cells.cells(plate, 20, RIB, beam())]
    before = 0.0
    for limit in np.geomspace(min(work), max(work) * 20, 6):
        area = sum(CrossSection([smooth_points(r, 24)]).area() for r in holes(plate, 20, float(limit)))
        assert area >= before * 0.999, "con más margen, más hueco"
        before = area
    some = [r.mean(0) for r in holes(plate, 20, max(work) * 1.3)]
    size = [CrossSection([smooth_points(r, 24)]).area() for r in holes(plate, 20, max(work) * 1.3)]
    root, tip = np.array([(c[0], a) for c, a in zip(some, size, strict=True) if abs(c[1]) > 10]).T
    assert tip[root > 30].mean() > 1.3 * tip[root < -30].mean(), "en el empotramiento, donde más trabaja, los huecos son menores"
    for c in some:
        assert min(np.linalg.norm(c * [1, -1] - other) for other in some) < 0.6, "arriba y abajo, iguales"


def test_the_force_is_read_from_how_the_face_stretches():
    """Una placa estirada un 0,1 % a lo largo de x: la fuerza va por x."""
    at = np.array([(x, y, z) for z in (0.0, 5.0) for x in range(0, 50, 10) for y in range(0, 30, 10)], float)
    tris = np.array([(a + i, a + i + 3, a + i + 1) for a in (0, 15) for i in range(12) if i % 3 < 2])
    moved = np.stack([at[:, 0] * 1e-3, -0.35 * at[:, 1] * 1e-3, 0 * at[:, 0]], 1)
    f = cells.force_on(at, moved, tris, np.full(len(at), 3.0), np.eye(3), 0.0, 5.0)
    assert len(f.at) == len(tris) and f.size == pytest.approx(3)
    assert (f.way[:, 0, 0] > 50 * np.abs(f.way[:, 1, 1])).all()


def walls(rt, body, **kw):
    out = engine.make(f'forgedown 1\npart "P" {{\n{body}\n}}').body
    geo = rt.project.geometry.add(out.shape, "P")
    return out, geo, lighten.walls(geo, rt.project.geometry.mesh(geo.id, "fine"), **{"blocked": set(), **kw})


@pytest.mark.parametrize(("box", "turn"), [("[100, 60, 6]", ""), ("[6, 100, 60]", ""), ("[100, 6, 60]", ""), ("[100, 60, 6]", " dir [1, 2, 3]")])
@pytest.mark.parametrize("closed", [False, True])
def test_the_lines_remove_exactly_what_was_planned(rt, box, turn, closed):
    body = f"b = add box {box} mm at [3, -7, 11] mm{turn}"
    out, _, found = walls(rt, body, closed=closed)
    options = lighten.organic(found[:1], RIB, [cells.Force(np.zeros((0, 2)), np.zeros(0), np.zeros((0, 2, 2)))], {"b"}, 0.0)
    best = options[0][-1]
    new = lighten.insert(f'forgedown 1\npart "P" {{\n{body}\n}}', None, best.lines)
    made = engine.make(new).body
    assert out.volume - made.volume == pytest.approx(best.gone, rel=2e-3)
    assert best.gone / out.volume > (0.3 if closed else 0.45)
    if closed:
        assert found[0].skin == 1.8 and all(re.search(r"h 4\.7 mm", x) for x in best.lines)
        assert sum(f.geom_type.name == "PLANE" for f in made.shape.faces()) == 6 + len(best.lines), "cada hueco tiene su fondo"


def test_a_loaded_face_stays_whole_and_ribs_grow_on_the_free_one(rt):
    body = "b = add box [100, 60, 6] mm at [0, 0, 0]"
    _, geo, _ = walls(rt, body)
    top = next(f.id for f in geo.faces if f.normal and f.normal[2] > 0.99)
    out, _, found = walls(rt, body, blocked={top})
    flat = next(w for w in found if abs(w.n[2]) > 0.9)
    assert flat.closed == 1 and flat.lifted(10) == -1, "los nervios salen por debajo"
    flat.high = 10
    best = lighten.organic([flat], RIB, [cells.Force(np.zeros((0, 2)), np.zeros(0), np.zeros((0, 2, 2)))], {"b"}, 10)[0][-1]
    made = engine.make(lighten.insert(f'forgedown 1\npart "P" {{\n{body}\n}}', None, best.lines)).body
    assert out.volume - made.volume == pytest.approx(best.gone, rel=2e-2)
    box = made.shape.bounding_box()
    assert box.max.Z == pytest.approx(6) and box.min.Z == pytest.approx(-10)
    assert max((f for f in made.shape.faces()), key=lambda f: f.center().Z).area == pytest.approx(6000)


def test_ribs_do_not_grow_into_the_piece_itself(rt):
    _, _, found = walls(rt, "b = add box [100, 60, 6] mm at [0, 0, 0]\nc = add box [20, 20, 30] mm at [0, 0, 6] mm")
    flat = next(w for w in found if abs(w.n[2]) > 0.9 and w.thick == pytest.approx(6))
    assert flat.free[0] == 0 and flat.lifted(8) == -1
