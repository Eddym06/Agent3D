"""Deformación al imprimir: cuentas a mano, piezas reales publicadas y lo que aprende de las medidas de la persona."""

from __future__ import annotations

import numpy as np
import pytest
from build123d import Box, Cylinder, Pos

from agent3d.core.errors import A3DError
from agent3d.core.models import Pose
from agent3d.plugins.fea import layers, results, warp

# Armillotta, Bellotti y Cavallaro (2018), tablas 2 y 5: largo, ancho, alto y capa en mm → error de planitud medio de dos piezas de ABS, mm.
REAL = {(60, 20, 1.5, .254): .375, (60, 20, 3.5, .254): .445, (60, 20, 5.5, .254): .415, (60, 60, 1.5, .254): .385, (60, 60, 3.5, .254): .515, (60, 60, 5.5, .254): .45,
        (100, 20, 1.5, .254): .58, (100, 20, 3.5, .254): .67, (100, 20, 5.5, .254): .675, (100, 60, 1.5, .254): .545, (100, 60, 3.5, .254): .685, (100, 60, 5.5, .254): .66,
        (140, 20, 1.5, .254): .925, (140, 20, 3.5, .254): 1.045, (140, 20, 5.5, .254): .965, (140, 60, 1.5, .254): 1.07, (140, 60, 3.5, .254): .985, (140, 60, 5.5, .254): .925,
        (20, 20, 1.5, .178): .185, (20, 20, 1.5, .254): .22, (20, 20, 3.5, .178): .25, (20, 20, 3.5, .254): .265, (20, 20, 5.5, .178): .18, (20, 20, 5.5, .254): .23,
        (60, 20, 1.5, .178): .285, (60, 20, 3.5, .178): .345, (60, 20, 5.5, .178): .27, (100, 20, 1.5, .178): .58, (100, 20, 3.5, .178): .535, (100, 20, 5.5, .178): .485,
        (140, 20, 1.5, .178): .925, (140, 20, 3.5, .178): .835, (140, 20, 5.5, .178): .71}
FLOOR = 0.206  # mm que da el escáner aunque la pieza sea recta: rugosidad y ruido. Es el mismo en todas


def triangles(shape):
    points, faces = shape.tessellate(0.05, 0.2)
    return np.array([tuple(p) for p in points])[np.array(faces)]


def bend(shape, shrink, plane=250, high=8, top=True):
    tri = triangles(shape)
    grid = layers.fill(tri, *layers.choose(tri, plane, high))
    z = (grid.levels[1:] + grid.levels[:-1]) / 2
    out = layers.build(grid, shrink(z), 0.37)
    level = out.nodes[:, 2]
    return layers.flat_range(out.nodes, out.move, grid, level == (level.max() if top else 0))[0], out, grid


@pytest.mark.parametrize("height", [1.5, 5.5])
def test_steady_gradient_bends_like_a_beam(height):
    """Si encoge a razón de g por mm de altura, la curvatura es g: una barra de largo L sube g·L²/8 en las puntas."""
    assert bend(Box(140, 10, height), lambda z: 1e-3 * z)[0] == pytest.approx(1e-3 * 140**2 / 8, rel=0.03)


def test_even_shrink_barely_bends():
    """Todas las capas encogen igual pegadas a la cama: al soltar se acorta casi sin curvarse."""
    lift, out, grid = bend(Box(140, 20, 5.5), lambda z: np.full(len(z), 1e-3))
    assert lift < 0.02
    ends = out.move[out.nodes[:, 0] == grid.fill.shape[0], 0].mean() - out.move[out.nodes[:, 0] == 0, 0].mean()
    assert ends == pytest.approx(-0.14, rel=0.05)


def test_against_real_parts():
    """33 tamaños impresos de verdad. Dos piezas iguales ya se diferencian un 6,9 %."""
    shapes = {}
    errors = []
    for (length, width, height, layer), real in REAL.items():
        if (length, width, height) not in shapes:
            shapes[length, width, height] = bend(Box(length, width, height), lambda z: warp.profile(z, warp.REF_LAYER, 1))[0]
        mine = FLOOR + shapes[length, width, height] * (layer / warp.REF_LAYER) ** warp.GROWTH
        errors.append(abs(mine - real) / real)
    print(f"\nerror medio {100 * np.mean(errors):.1f} %, peor {100 * np.max(errors):.0f} %")
    assert np.mean(errors) < 0.12 and np.max(errors) < 0.4


@pytest.mark.parametrize("shape", [Pos(0, 0, 2) * Box(80, 20, 4) + Pos(-38, 0, 15) * Box(4, 20, 30), Box(10, 20, 20) + Pos(0, 0, 12) * Box(60, 20, 4), Box(100, 60, 5) - Cylinder(15, 20)])
def test_finer_grid_says_the_same(shape):
    def shrink(z):
        return warp.profile(z, 0.2, 1)

    rough, fine = (np.linalg.norm(out.move - out.move.mean(0), axis=1).max() for _, out, _ in (bend(shape, shrink, 300, 10), bend(shape, shrink, 550, 14)))
    assert rough == pytest.approx(fine, rel=0.15)


def test_volume_and_loose_pieces():
    shape = Box(30, 20, 10) - Cylinder(5, 20)
    tri = triangles(shape)
    grid = layers.fill(tri, *layers.choose(tri, 600, 10))
    assert (grid.fill.sum((0, 1)) * np.diff(grid.levels)).sum() * grid.cell.prod() == pytest.approx(shape.volume, rel=0.01)
    assert bend(Box(20, 20, 4) + Pos(60, 0, 0) * Box(10, 20, 4), lambda z: 1e-4 * z)[1].pieces == 2


def test_command_keeps_the_result_and_says_what_it_is(rt, run, job, add):
    add(Box(100, 20, 4), material="abs", name="Barra")
    cold, warm = job("fea.warp", part="p_pieza", quality="draft"), job("fea.warp", part="p_pieza", quality="draft", air=50)
    pla = job("fea.warp", part="p_pieza", quality="draft", material="pla")
    assert cold["warp_mm"] > warm["warp_mm"] > 0 and cold["warp_mm"] > 2 * pla["warp_mm"]
    assert cold["basis"] == "estimated" and cold["draft"] and "Sin comprobar" in cold["warnings"][0]
    assert job("fea.warp", part="p_pieza", quality="draft", air=75)["basis"] == "reference"
    assert abs(cold["worst"]["point"][0]) == pytest.approx(50)  # Lo que más sube es una punta
    kept = results.decode(rt.project.results["fea/" + cold["result"]])
    assert list(kept.fields) == ["lift"] and abs(kept.fields["lift"].min()) < 0.05 and cold["worst"]["value"] == pytest.approx(cold["warp_mm"], rel=0.05)
    assert np.ptp(kept.displacement[:, 2]) == pytest.approx(cold["warp_mm"], rel=0.1)
    rows = run("fea.list_results")
    assert {r["kind"] for r in rows} == {"warp"} and not any(r["stale"] for r in rows)
    run("fea.show", kind="warp", field="lift")
    rt.edit("girar", lambda doc: doc.ext.__setitem__("print", {"quat": {"p_pieza": [0.70710678, 0, 0, 0.70710678]}}))
    assert all(r["stale"] for r in run("fea.list_results"))


def test_result_follows_a_turned_part(job, add):
    """La misma barra dibujada de pie y tumbada al imprimir da lo mismo que la que ya estaba tumbada."""
    add(Box(100, 20, 4), pid="p_a", material="abs")
    add(Box(4, 20, 100), pid="p_b", material="abs", pose=Pose(quat=(0, 0.70710678, 0, 0.70710678)))
    a, b = (job("fea.warp", part=p, quality="draft")["warp_mm"] for p in ("p_a", "p_b"))
    assert a == pytest.approx(b, rel=0.02)


def test_learns_from_printed_parts(rt, run, job, add):
    for i, length in enumerate((60, 100, 140)):
        add(Box(length, 20, 3), pid=f"p_{i}", material="petg", name=f"Barra {length}")
    first = [job("fea.warp", part=f"p_{i}", quality="draft", printer="Mi impresora") for i in range(3)]
    for r, off in zip(first, (1.02, 0.97, 1.0), strict=True):
        out = run("fea.warp_measure", result=r["result"], measured_mm=round(1.6 * r["warp_mm"] * off, 3))
    assert out["calibrations"][0]["pieces"] == 3 and out["calibrations"][0]["blind_error_percent"] < 5
    again = job("fea.warp", part="p_1", quality="draft", printer="mi impresora ")
    assert again["basis"] == "measured" and again["warp_mm"] == pytest.approx(1.6 * first[1]["warp_mm"], rel=0.02)
    # Medir una pieza ya corregida no corrige dos veces.
    out = run("fea.warp_measure", result=again["result"], measured_mm=again["warp_mm"])
    assert out["calibrations"][0]["factor"] == pytest.approx(1.6, rel=0.02)
    assert job("fea.warp", part="p_1", quality="draft", printer="Otra")["basis"] == "estimated"
    for m in out["measures"]:
        left = run("fea.warp_measure", forget=m["id"])
    assert left["measures"] == [] and warp.measures(rt.app.home if hasattr(rt, "app") else rt.home) == []


def test_says_no_when_it_does_not_know(rt, run, add):
    add(Box(40, 20, 3), material="nylon")

    def why(**params):
        info = rt.jobs.wait(run("fea.warp", part="p_pieza", **params).id, 60)
        assert info.status == "failed"
        return info.error["code"]

    assert why() == "warp_material" and why(material="pla", air=59) == "warp_air"
    with pytest.raises((A3DError, AssertionError)):
        run("fea.warp_measure", measured_mm=1)
