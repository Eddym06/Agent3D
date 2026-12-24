"""La fresadora que sigue el archivo: se comprueba contra cuentas hechas a mano y contra programas con fallos puestos a propósito."""

from __future__ import annotations

import math

import numpy as np
import pytest
from build123d import Axis, Box, Pos, fillet

from agent3d.core.models import Part, Pose
from agent3d.plugins.cnc.cut import Tool
from agent3d.plugins.cnc.program import CUT, RAPID, describe, parse

HEAD = "%\nO1001 (PRUEBA)\n(T1 D=8. CR=0. - flat end mill)\nG90 G94 G17 G21\nT1 M6\nS6000 M3\nG54\nG0 X-20 Y-20\nG43 Z10 H1\n"
# Bloque de 60 × 40 × 20 con el cero en la esquina de arriba. Cajera de 30 × 20 × 6 con radio 4 en las esquinas, en X 15..45, Y 10..30.
POCKET = "G0 X19 Y14\nZ1\n" + "".join(
    f"G1 Z{z} F200\n" + "".join(f"G1 X{41 if i % 2 == 0 else 19} F900\n" + (f"G1 Y{y + 3}\n" if y < 26 else "") for i, y in enumerate(range(14, 27, 3))) + "G1 X19 Y26\nG1 X41\nG1 Y14\nG1 X19\nG1 Y26\nG0 Z1\nG0 X19 Y14\n" for z in (-2, -4, -6))
TAIL = "G0 Z10\nM5\nG28 G91 Z0\nM30\n%\n"


@pytest.fixture
def block(rt):
    """El bloque con la cajera, ya en el proyecto."""
    pocket = Pos(0, 0, 7) * Box(30, 20, 6)
    geo = rt.project.geometry.add(Box(60, 40, 20) - fillet(pocket.edges().filter_by(Axis.Z), 4), "Caja")

    def put(doc):
        doc.geometries[geo.id] = geo
        doc.parts["p"] = Part(id="p", name="Caja", geometry=geo.id, material="aluminum", pose=Pose(), home=Pose())

    rt.edit("Añadir", put)
    return "p"


@pytest.fixture
def wait(rt):
    def _wait(job):
        done = rt.jobs.wait(job.id, 120)
        assert done.status == "done", done.error
        return done.result

    return _wait


@pytest.fixture
def simulate(tmp_path, run, wait, block):
    def _simulate(body: str, **more):
        file = tmp_path / "home" / "subidas" / "programa.nc"
        file.write_text(HEAD + body + TAIL, "utf-8")
        return wait(run("cnc.simulate", **{"file": str(file), "part": block, "side": "+z", "stock": [60, 40, 20], "zero": "top_corner", "grip": 0, **more}))

    return _simulate


def codes(out):
    return {w["code"] for w in out["warnings"]}


def test_good_program_leaves_the_part(simulate):
    out = simulate(POCKET)
    assert "gouge" not in codes(out) and "rapid_hit" not in codes(out)
    assert out["match"]["gouge_max_mm"] == 0 and out["match"]["left_mm3"] < 5
    volume = (30 * 20 - (4 - math.pi) * 16) * 6
    assert out["removed_mm3"] == pytest.approx(volume, rel=0.02)
    assert out["tools"][0]["diameter"] == 8 and "diameter" not in out["tools"][0]["assumed"]
    assert out["time_s"] > out["cutting_s"] > 0


def test_time_matches_the_feed(simulate):
    out = simulate("G0 X-20 Y20\nZ5\nG1 X180 F600\n")
    assert out["cutting_s"] == pytest.approx(20, abs=0.1)  # 200 mm a 10 mm/s


def test_power_is_spread_along_the_move(simulate):
    out = simulate("G0 X-10 Y20\nZ1\nG1 Z-2 F600\nX70\n")  # Ø8 × 2 mm a 10 mm/s en aluminio: 160 mm³/s × 750 N/mm²
    assert out["power_W"] == pytest.approx(120, rel=0.12)


def test_too_deep_eats_the_part(simulate):
    out = simulate(POCKET.replace("Z-6", "Z-7"))
    w = next(w for w in out["warnings"] if w["code"] == "gouge")
    assert out["match"]["gouge_max_mm"] == pytest.approx(1, abs=0.02) and w["level"] == "high"
    line = (HEAD + POCKET.replace("Z-6", "Z-7")).splitlines()
    assert "Z-7" in "".join(line[: w["line"]]) and w["time_s"] > 0


def test_unfinished_pocket_is_left_over(simulate):
    out = simulate(POCKET[: POCKET.index("G1 Z-6")])
    assert out["match"]["left_max_mm"] == pytest.approx(2, abs=0.02) and out["match"]["zones"][0]["kind"] == "left"


@pytest.mark.parametrize(("body", "code"), [
    ("G0 X30 Y20\nG0 Z-3\n", "rapid_hit"),
    ("M5\nG0 X30 Y20\nZ1\nG1 Z-3 F100\nX35\n", "spindle_off"),
    ("G0 X30 Y20\nZ1\nG1 Z-3 F100\nX40\n", "plunge"),
    ("G0 X30 Y20\nZ1\nG1 X40 Z-25 F100\n", "below_stock"),
    ("G41 D1\nG0 X30 Y20\nZ1\nG1 Z-1 F100\n", "g41"),
    ("#1=5\nG0 X30 Y20\nZ1\nG1 Z-1 F100\n", "macro"),
    ("G0 X400 Y300\nZ50\n", "nothing"),
])
def test_faults_are_told(simulate, body, code):
    assert code in codes(simulate(body))


def test_vise_and_holder(simulate):
    out = simulate("G0 X30 Y-20\nZ1\nG1 Z-15 F500\nG1 Y20\n", grip=8, tools=[{"number": 1, "stickout": 12, "cut_length": 10}])
    assert {"vise_hit", "holder_hit", "too_deep"} <= codes(out)
    assert next(w for w in out["warnings"] if w["code"] == "holder_hit")["level"] == "high"


def test_zero_is_guessed_and_told(simulate):
    out = simulate(POCKET, zero=None)
    assert out["zero"] == "top_corner" and "zero" in out["assumed"]


def test_seek_by_line_and_second(simulate, run):
    out = simulate(POCKET)
    n = (HEAD + POCKET).splitlines().index("G1 Z-4 F200") + 1
    now = run("cnc.machine", line=n)
    assert now["position"] == [19, 14, -4] and now["code"] == "G1 Z-4 F200" and now["doing"] == "cut" and now["tool"] == 1 and now["rpm"] == 6000
    assert run("cnc.machine", at_s=1e6)["time_s"] == pytest.approx(out["time_s"], abs=0.1)


def test_stock_must_hold_the_part(rt, run, block, tmp_path):
    file = tmp_path / "home" / "subidas" / "x.nc"
    file.write_text(HEAD + POCKET, "utf-8")
    job = run("cnc.simulate", file=str(file), part=block, stock=[50, 40, 20])
    assert rt.jobs.wait(job.id, 60).error["code"] == "stock_small"


# --- Lectura del programa ---------------------------------------------------------------------------


def test_arcs_units_and_increments():
    p = parse("G20 G90\nG0 X0 Y0 Z1\nG1 Z0 F10\nG91\nG1 X1\nG90 G21\nG2 X50.8 Y0 I12.7 J0 F300\n", 50)
    xyz = p.moves[:, :3]
    assert np.allclose(xyz[2], [25.4, 0, 0]) and np.allclose(xyz[-1], [50.8, 0, 0])
    arc = xyz[3:]
    assert np.allclose(np.hypot(arc[:, 0] - 38.1, arc[:, 1]), 12.7) and arc[:, 1].max() == pytest.approx(12.7, abs=0.02)  # G2: por arriba


def test_full_circle_and_r_arc():
    turn = parse("G0 X10 Y0 Z0\nG3 I-10 J0 F100\n", 50).moves[1:, :3]
    assert np.hypot(*np.diff(np.vstack([[10, 0, 0], turn]), axis=0).T[:2]).sum() == pytest.approx(20 * math.pi, rel=1e-3)
    big = parse("G0 X10 Y0 Z0\nG3 X0 Y10 R-10 F100\n", 50).moves[1:, :3]
    assert np.hypot(*np.diff(np.vstack([[10, 0, 0], big]), axis=0).T[:2]).sum() == pytest.approx(15 * math.pi, rel=1e-3)


def test_drill_cycle_pecks_and_repeats():
    p = parse("G0 X0 Y0 Z20\nG99 G83 X5 Y5 Z-10 R2 Q4 F100\nX15\nG80\nG0 Z20\n", 50)
    cuts = p.moves[p.moves[:, 3] == CUT]
    assert [m[2] for m in cuts] == [-2, -6, -10] * 2 and set(cuts[:, 0]) == {5, 15}
    assert p.moves[-2, 2] == 2 and p.moves[-2, 3] == RAPID


def test_comments_describe_tools():
    assert describe("T3 D=6. CR=3. - ZMIN=-4 - ball end mill") == (3, {"diameter": 6, "type": "ball", "corner": 3})
    assert describe("T12 D=5. CR=0. TAPER=118deg - ZMIN=-9 - drill") == (12, {"diameter": 5, "type": "drill", "corner": 0, "angle": 118})
    assert describe("pasada final") is None


def test_tool_shapes():
    d = np.array([0.0, 3.0])
    assert Tool(1, 6, "ball").lift(d).tolist() == [0, 3] and Tool(1, 6, "bull", corner=1).lift(d).tolist() == [0, 1]
    assert Tool(1, 6, "vee", angle=90).lift(d)[1] == pytest.approx(3) and Tool(1, 6).lift(d).tolist() == [0, 0]


def test_a_wedge_is_placed_as_the_cam_did(rt, run, wait, tmp_path):
    """Una cuña tiene dos formas de ponerse recta. Si el CAM usó los ejes de la pieza, no hay que acusarlo de comérsela."""
    from build123d import Polyline, extrude, make_face

    geo = rt.project.geometry.add(extrude(make_face(Polyline((0, 0), (100, 3), (100, 23), (0, 26), close=True)), 10), "Cuña")

    def put(doc):
        doc.geometries[geo.id] = geo
        doc.parts["w"] = Part(id="w", name="Cuña", geometry=geo.id, material="stainless", pose=Pose(), home=Pose())

    rt.edit("Añadir", put)
    # Fresa de 6 por fuera del contorno, con la pieza a 5 mm de cada borde del bloque.
    n0, n1 = math.hypot(100, 3), 3.0
    slope = 3 / 100
    y0 = lambda x: 5 + slope * (x - 5) - n1 * n0 / 100  # noqa: E731
    y1 = lambda x: 31 - slope * (x - 5) + n1 * n0 / 100  # noqa: E731
    body = "G0 X2 Y2\n" + "".join(f"G1 Z{z} F200\nG1 X108 Y{y0(108):.4f} F600\nG1 Y{y1(108):.4f}\nG1 X2 Y{y1(2):.4f}\nG1 Y{y0(2):.4f}\n" for z in (-2, -4, -6, -8, -10))
    file = tmp_path / "home" / "subidas" / "cuna.nc"
    file.write_text(HEAD.replace("D=8.", "D=6.") + body + TAIL, "utf-8")
    ask = {"file": str(file), "part": "w", "side": "+z", "stock": [110, 36, 12], "part_at": [5, 5, 2], "zero": "top_corner", "grip": 0}
    out = wait(run("cnc.simulate", **ask))
    assert out["axes"] == "part" and "axes" in out["assumed"] and out["match"]["gouge_max_mm"] == 0
    assert "axes" not in wait(run("cnc.simulate", **ask, axes="part"))["assumed"]
