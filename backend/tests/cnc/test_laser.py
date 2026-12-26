"""El láser: medidas hechas a mano, programas con fallos puestos a propósito y el que hace Agent3D."""

from __future__ import annotations

import math

import pytest
from build123d import Axis, Box, Cylinder, Pos, fillet

from agent3d.core.models import Part, Pose
from agent3d.plugins.cnc.program import parse

HEAD = "; placa\nG21\nG90\nM4 S0\n"
SET = {"kerf": 0.2, "cut_power": 80, "cut_speed": 300, "sheet": [80, 60]}


@pytest.fixture
def wait(rt):
    def _wait(job):
        done = rt.jobs.wait(job.id, 120)
        assert done.status == "done", done.error
        return done.result

    return _wait


@pytest.fixture
def add(rt):
    def _add(shape, pid="p", material="plywood"):
        geo = rt.project.geometry.add(shape, pid)

        def put(doc):
            doc.geometries[geo.id] = geo
            doc.parts[pid] = Part(id=pid, name=f"Placa {pid}", geometry=geo.id, material=material, pose=Pose(), home=Pose())

        rt.edit("Añadir", put)
        return pid

    return _add


@pytest.fixture
def plate(add):
    """60 × 40 × 3 con un agujero de Ø10 en el centro."""
    return add(Box(60, 40, 3) - Cylinder(5, 3))


@pytest.fixture
def simulate(tmp_path, run, wait, plate):
    def _simulate(body: str, end="M5\nM30\n", **more):
        file = tmp_path / "home" / "subidas" / "placa.nc"
        file.write_text(HEAD + body + end, "utf-8")
        return wait(run("cnc.laser", file=str(file), part=plate, **{**SET, **more}))

    return _simulate


def frame(grow=0.1, s=800, f=300, x=10, y=10):
    a, b, c, d = x - grow, y - grow, x + 60 + grow, y + 40 + grow
    return f"G0 X{a} Y{b}\nG1 X{c} S{s} F{f}\nG1 Y{d}\nG1 X{a}\nG1 Y{b}\n"


def hole(r=4.9, s=800, f=300):
    return f"G0 X{40 - r} Y30\nG2 X{40 - r} Y30 I{r} J0 S{s} F{f}\n"


def codes(out):
    return {w["code"] for w in out["warnings"]}


def test_good_program_gives_the_part(simulate):
    out = simulate(hole() + frame())
    assert codes(out) == set() and out["scraps"] == 1 and out["assumed"] == ["machine"]
    (piece,) = out["released"]
    assert piece["size"] == [pytest.approx(60, abs=0.005), pytest.approx(40, abs=0.005)]
    assert max(piece["smaller_max_mm"], piece["bigger_max_mm"]) < 0.02
    assert out["cut_mm"] == pytest.approx(2 * (60.2 + 40.2) + math.pi * 9.8, rel=0.001)
    # 300 mm/min son 5 mm/s; frenar en las esquinas solo lo alarga un poco.
    assert out["cut_mm"] / 5 - 0.1 <= out["cutting_s"] < out["cut_mm"] / 5 * 1.05


def test_forgotten_kerf(simulate):
    out = simulate(hole(5) + frame(0))
    assert codes(out) == {"no_kerf"}
    assert out["released"][0]["size"] == [pytest.approx(59.8, abs=0.005), pytest.approx(39.8, abs=0.005)]
    assert out["released"][0]["smaller_max_mm"] == pytest.approx(0.1 * math.sqrt(2), abs=0.005)  # En la esquina


def test_contour_before_the_hole(simulate):
    out = simulate(frame() + hole())
    late = next(w for w in out["warnings"] if w["code"] == "loose_cut")
    assert late["level"] == "high" and late["line"] == 11 and late["time_s"] > out["released"][0]["released_s"]


def test_power_decides_what_goes_through(simulate):
    weak = simulate(hole(s=400) + frame(s=400))
    assert not weak["released"] and "50 %" in next(w["message"] for w in weak["warnings"] if w["code"] == "not_released")
    assert weak["cut_mm"] == 0 and weak["marked_mm"] > 200
    twice = simulate((hole(s=400) + frame(s=400)) * 2)
    assert "loose_cut" not in codes(twice) and len(twice["released"]) == 1  # Dos pasadas a la mitad
    mixed = simulate("G0 X20 Y20\nG1 X60 S80 F3000\n" + hole() + frame())
    assert mixed["marked_mm"] == pytest.approx(40, abs=0.1) and len(mixed["released"]) == 1


def test_faults(simulate):
    assert "not_released" in codes(simulate(hole() + frame().rsplit("G1", 1)[0]))
    assert "left_on" in codes(simulate(hole() + frame(), end=""))
    assert "off_sheet" in codes(simulate(hole() + frame(), sheet=[65, 60]))
    assert "over_power" in codes(simulate(hole(s=1500) + frame(s=1500)))
    assert "wrong_shape" in codes(simulate(frame().replace("X70.1", "X45")))
    assert "nothing" in codes(simulate(hole(s=0) + frame(s=0)))
    assert "travel" in codes(simulate(hole() + frame(), laser={"travel": [50, 50]}))
    small = simulate(hole(4.5) + frame())  # Hueco 0,4 mm pequeño de radio
    assert "off_size" in codes(small) and small["released"][0]["bigger_max_mm"] == pytest.approx(0.4, abs=0.02)


def test_says_what_it_assumed(simulate):
    out = simulate(hole() + frame(), kerf=None, cut_power=None, cut_speed=None, sheet=None)
    assert set(out["assumed"]) == {"kerf", "cut", "stock", "machine"} and len(out["released"]) == 1
    with pytest.raises(AssertionError, match="laser_setting"):
        simulate(frame(), cut_speed=None)


def test_turned_copies_and_the_machine(simulate, run, rt):
    turned = "G0 X79.9 Y9.9\nG1 X120.1 S800 F300\nG1 Y70.1\nG1 X79.9\nG1 Y9.9\n"
    inner = "G0 X95.1 Y40\nG2 X95.1 Y40 I4.9 J0 S800 F300\n"
    out = simulate(hole() + frame() + inner + turned, sheet=[130, 80])
    assert len(out["released"]) == 2 and max(p["smaller_max_mm"] + p["bigger_max_mm"] for p in out["released"]) < 0.04
    now = run("cnc.machine", at_s=5)
    assert now["doing"] == "cut" and now["power_percent"] == 80 and "rpm" not in now and now["position"][:2] == [pytest.approx(40, abs=6), pytest.approx(30, abs=6)]


@pytest.mark.parametrize("shape", [Box(60, 40, 3) - Cylinder(5, 3), fillet((Box(80, 50, 4) - Pos(20, 5, 0) * Box(18, 12, 4)).edges().filter_by(Axis.Z), 3) - Pos(-20, 0, 0) * Cylinder(8, 4), Cylinder(25, 5) - Cylinder(6, 5)])
@pytest.mark.parametrize("passes", [1, 3])
def test_own_program_is_right(run, wait, add, shape, passes):
    pid = add(shape)
    made = run("cnc.laser_program", part=pid, kerf=0.18, cut_power=90, cut_speed=300, passes=passes)
    out = wait(run("cnc.laser", file=made["file"], part=pid, kerf=0.18, cut_power=90, cut_speed=300 / passes, sheet=made["sheet"]))
    assert codes(out) == set(), out["warnings"]
    (piece,) = out["released"]
    assert max(piece["smaller_max_mm"], piece["bigger_max_mm"]) < 0.045  # En un rincón de un hueco el haz deja su propio radio: 0,41 veces su mitad


def test_own_program_refuses_what_it_cannot(run, add):
    pid = add(Box(30, 30, 3) - Cylinder(0.08, 3))
    with pytest.raises(AssertionError, match="laser_hole_small"):
        run("cnc.laser_program", part=pid, kerf=0.2, cut_power=90, cut_speed=300)


def test_details_and_fumes(run, wait, add):
    pid = add(Box(60, 40, 6) - Pos(20, 0, 0) * Cylinder(2, 6) - Pos(0, 17, 0) * Box(20, 2, 6), material="abs")
    made = run("cnc.laser_program", part=pid, kerf=0.2, cut_power=90, cut_speed=300)
    out = wait(run("cnc.laser", file=made["file"], part=pid, kerf=0.2, cut_power=90, cut_speed=300))
    assert {"small_hole", "thin_wall", "fumes"} <= codes(out)


def test_zero_power_does_not_turn_it_off_for_good():
    """LightBurn enciende con M4 S0 y pone la potencia en cada trazo."""
    p = parse("M4 S0\nG0 X0\nG1 X1 S500 F100\nG1 X2 S0\nG1 X3 S500\nM5\nG1 X4 S500\n", 0)
    assert p.moves[:, 5].tolist() == [0, -500, 0, -500, 0]
