"""Deformación al imprimir: cuentas a mano, piezas reales publicadas y lo que aprende de las medidas de la persona."""

from __future__ import annotations

import numpy as np
import pytest
from build123d import Box, Cylinder, Pos

from agent3d.core.errors import A3DError
from agent3d.core.models import Pose
from agent3d.plugins.fea import bent, layers, plastics, results, warp
from agent3d.plugins.print import straight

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
    assert cold["basis"] == pla["basis"] == "reference" and cold["draft"] and cold["data"] != pla["data"]
    petg = job("fea.warp", part="p_pieza", quality="draft", material="petg_cf")
    assert petg["basis"] == "estimated" and "Sin comprobar" in petg["warnings"][0] and petg["material_name"] == "PETG con fibra"
    assert abs(cold["worst"]["point"][0]) == pytest.approx(50)  # Lo que más sube es una punta
    kept = results.decode(rt.project.results["fea/" + cold["result"]])
    assert list(kept.fields) == ["lift"] and abs(kept.fields["lift"].min()) < 0.05 and cold["worst"]["value"] == pytest.approx(cold["warp_mm"], rel=0.05)
    assert np.ptp(kept.displacement[:, 2]) == pytest.approx(cold["warp_mm"], rel=0.1)
    rows = run("fea.list_results")
    assert {r["kind"] for r in rows} == {"warp"} and not any(r["stale"] for r in rows)
    run("fea.show", kind="warp", field="lift")
    rt.edit("girar", lambda doc: doc.ext.__setitem__("print", {"quat": {"p_pieza": [0.70710678, 0, 0, 0.70710678]}}))
    assert all(r["stale"] for r in run("fea.list_results"))


def test_says_which_air_it_used(job, add):
    add(Box(100, 20, 4), material="asa", name="Barra")
    open_, closed, told = (job("fea.warp", part="p_pieza", quality="draft", **more) for more in ({}, {"printer": "Bambu Lab P1S"}, {"printer": "Bambu Lab P1S", "air": 60}))
    assert (open_["air"], closed["air"], told["air"]) == (25, 55, 60) and [r["air_from"]["from"] for r in (open_, closed, told)] == ["unknown", "closed", "given"]
    assert told["warp_mm"] / open_["warp_mm"] == pytest.approx((108 - 60) / (108 - 25), rel=0.02)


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

    assert why(material="tpu") == "warp_material" and why(material="pla", air=59) == "warp_air"
    with pytest.raises((A3DError, AssertionError)):
        run("fea.warp_measure", measured_mm=1)


def test_pla_bars_it_never_saw():
    """Budinoff y otros (2020), figura 9: barras de PLA de 40 mm de ancho y 3,5 de alto, capa de 0,2, al aire. Dos de cada una. Nada de aquí se usó para ajustar."""
    for length, real in ((140, (0.64, 0.565)), (170, (0.985, 0.87))):
        mine = bend(Box(length, 40, 3.5), lambda z: warp.profile(z, 0.2, warp.drive("pla", 25)))[0]
        print(f"\nPLA {length}: calcula {mine:.2f}, medido {real}")
        assert mine == pytest.approx(np.mean(real), rel=0.2)


def test_wall_of_the_patent():
    """Patente US 11718732, tablas 3 y 4: pared de 100 × 2 × 50 mm, capa de 0,5. ABS 1,5 mm; nailon PA12 3,1; con fibras, de 0,3 a 2,0. Se mira la base: no dice cuál midió."""
    abs_, nylon, filled = (bend(Box(100, 2, 50), lambda z, m=m: warp.profile(z, 0.5, warp.drive(m, 25)), top=False)[0] for m in ("abs", "nylon", "nylon_cf"))
    print(f"\nABS {abs_:.2f} (1,5), nailon {nylon:.2f} (3,1), con fibra {filled:.2f}")
    assert abs_ == pytest.approx(1.5, rel=0.3) and nylon / abs_ == pytest.approx(3.1 / 1.5, rel=0.05) and 0.3 < filled < 2.0


def test_plastics_by_name():
    assert plastics.guess("nylon", "PA6-CF20") == "nylon_cf" and plastics.guess("petg", "PETG negro") == "petg" and plastics.guess("pla", "PLA fibra de carbono") == "pla_cf"
    assert plastics.guess("steel", "x") is None and plastics.guess(None, "PLA") is None
    for plain in ("pla", "petg", "abs", "nylon"):
        assert plastics.pull(f"{plain}_cf", 25) < 0.5 * plastics.pull(plain, 25)


@pytest.mark.parametrize(("shape", "flat"), [(Box(140, 20, 4), False), (Box(140, 20, 4), True), (Pos(0, 0, 2) * Box(100, 30, 4) + Pos(-48, 0, 12) * Box(4, 30, 20), False)])
def test_bent_backwards_comes_out_straight(shape, flat):
    """La forma se busca con una rejilla y se comprueba con otra más fina."""
    def shrink(z):
        return warp.profile(z, 0.2, warp.drive("abs", 25))

    made = bent.straighten(triangles(shape), shrink, 1.0, flat=flat, quality="draft")
    corner, first = np.unique(np.round(made.drawn.reshape(-1, 3), 5), axis=0, return_index=True)
    spot = made.printed.reshape(-1, 3)[first]
    high = corner[:, 2] - corner[:, 2].min()
    base, seen = high < 1e-3, high > 2 - 1e-3
    off = bent.settle(corner, spot + bent.bend(made.printed, shrink, 1.0, "normal").at(spot) - corner, np.where(seen, 1.0, 1e-9) if flat else np.ones(len(high)))
    left = bent._spread(corner, off, seen if flat else base)
    print(f"\nantes {made.before:.3f}, queda {made.left:.3f}, con otra rejilla {left:.3f}, movida {made.moved:.3f}")
    assert left < 0.25 * made.before
    import trimesh

    solid = trimesh.Trimesh(made.printed.reshape(-1, 3), np.arange(3 * len(made.printed)).reshape(-1, 3), process=True)
    assert solid.is_watertight and solid.volume == pytest.approx(shape.volume, rel=0.05)
    if flat:
        assert np.ptp(spot[base][:, 2]) < 1e-6


def test_command_compensates_and_the_slicer_uses_it(rt, job, add, run):
    add(Box(100, 20, 4), material="abs", name="Barra")
    out = job("fea.warp", part="p_pieza", quality="draft", compensate="supported")
    c = out["compensation"]
    assert c["left_mm"] < 0.25 * c["before_mm"] < c["likely_mm"] * 1.3 and c["supports"] and c["file"].endswith(".stl")
    quat = list(rt.project.document.parts["p_pieza"].pose.quat)
    assert straight.load(rt.project.document, rt.project.results, "p_pieza", quat) and not straight.load(rt.project.document, rt.project.results, "p_pieza", [1, 0, 0, 0])
    with pytest.raises(AssertionError, match="compensada"):
        run("fea.warp_measure", result=out["result"], measured_mm=0.1, printer="X")
    job("fea.warp", part="p_pieza", compensate="off")
    assert straight.load(rt.project.document, rt.project.results, "p_pieza", quat) is None
