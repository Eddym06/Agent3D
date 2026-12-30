"""Suma de tolerancias contra cuentas a mano: dos pasadores, un eje en dos apoyos, una cadena de tres piezas y dos ruedas."""

from __future__ import annotations

import math

import pytest
from build123d import Box, Cylinder, Pos
from test_fits import add, job  # noqa: F401

from agent3d.core.errors import A3DError
from agent3d.core.models import Coupling, Joint

pytestmark = pytest.mark.usefixtures("rt")


def two_pins(add, apart=0.0):  # noqa: F811
    """Placa con dos agujeros Ø8,4 a 40 mm y otra con dos pasadores Ø8 a 40 (más `apart`): 0,2 mm por lado."""
    add("placa", Box(80, 30, 6) - Pos(-20, 0, 0) * Cylinder(4.2, 10) - Pos(20, 0, 0) * Cylinder(4.2, 10))
    add("pasadores", Pos(0, 0, 8) * Box(80, 30, 6) + Pos(-20, 0, 2) * Cylinder(4, 10) + Pos(20 + apart, 0, 2) * Cylinder(4, 10))


def normal(x: float) -> float:
    return 0.5 * (1 + math.erf(x / math.sqrt(2)))


def test_two_pins_in_two_holes_by_hand(add, job):  # noqa: F811
    """Solo cuenta lo que cambia la distancia entre pasadores frente a la de los agujeros: caben hasta 2 × 0,2 mm de diferencia."""
    two_pins(add)
    out = job("fits.stack", position=0.3, size=0, count=2000)
    (c,) = out["chains"]
    each = 0.3 + 0.001 * 20  # Los agujeros están a 20 mm del centro de su pieza
    assert c["margin_mm"] == pytest.approx(0.2, abs=0.004)
    assert c["worst_margin_mm"] == pytest.approx(0.2 - 4 * each / 2, abs=0.01), "los cuatro sitios se apartan en contra: 4 × error, repartido entre dos ajustes"
    sigma = 2 * each / 3  # Cuatro errores independientes
    assert c["assembles_percent"] == pytest.approx(100 * (2 * normal(0.4 / sigma) - 1), abs=2.5)
    assert c["extra_clearance_mm"]["always"] == pytest.approx(2 * each - 0.2, abs=0.01)
    assert out["draft"] and {d["part"] for d in c["drivers"]} == {"placa", "pasadores"}


def test_opening_the_holes_by_what_it_says_is_enough(add, job):  # noqa: F811
    two_pins(add)
    need = job("fits.stack", position=0.3, size=0)["chains"][0]["extra_clearance_mm"]["always"]
    add("placa", Box(80, 30, 6) - Pos(-20, 0, 0) * Cylinder(4.2 + need, 10) - Pos(20, 0, 0) * Cylinder(4.2 + need, 10))
    after = job("fits.stack", position=0.3, size=0)["chains"][0]
    assert after["assembles_percent"] == 100 and after["worst_margin_mm"] == pytest.approx(0, abs=0.01)


def test_diameters_count_half_on_each_side(add, job):  # noqa: F811
    """Con el sitio perfecto, el peor caso pierde medio error del eje y medio del agujero."""
    two_pins(add)
    c = job("fits.stack", position=0, size=0.1)["chains"][0]
    assert c["worst_margin_mm"] == pytest.approx(0.2 - 0.1 - 0.02 * 2, abs=0.01)


def test_a_shaft_through_two_walls_of_one_piece_does_not_bind(add, job):  # noqa: F811
    """Dos apoyos taladrados en la misma línea de la misma pieza salen juntos: no se estorban."""
    frame = Box(60, 20, 20) - Box(40, 20, 16) - Pos(0, 0, 0) * Cylinder(4.2, 80).rotate(*_y())
    add("marco", frame)
    add("eje", Cylinder(4, 70).rotate(*_y()))
    c = job("fits.stack", position=0.5, size=0.05)["chains"][0]
    assert c["fits"] >= 1 and c["assembles_percent"] == 100


def _y():
    from build123d import Axis

    return Axis.Y, 90


def test_a_chain_fails_where_each_pair_alone_is_fine(add, job):  # noqa: F811
    """Tres piezas en triángulo: cada pareja tiene hueco, y la suma de las tres no."""
    add("a", Box(80, 30, 4) - Pos(-30, 0, 0) * Cylinder(3.1, 9) - Pos(30, 0, 0) * Cylinder(3.1, 9))
    add("b", Pos(-15, 0, 5) * (Box(50, 20, 4) + Pos(-15, 0, -4) * Cylinder(3, 6)) - Pos(5, 0, 5) * Cylinder(3.1, 9))
    add("c", Pos(18, 0, 10) * (Box(50, 20, 4) + Pos(-13, 0, -4) * Cylinder(3, 6)) + Pos(30, 0, 4) * Cylinder(3, 10))
    alone = [job("fits.stack", parts=pair, position=0.15, size=0)["chains"][0]["assembles_percent"] for pair in (["a", "b"], ["b", "c"], ["a", "c"])]
    whole = job("fits.stack", position=0.15, size=0)["chains"][0]
    assert alone == [100, 100, 100] and len(whole["parts"]) == 3
    assert whole["worst_margin_mm"] < 0 and whole["assembles_percent"] < 100


def test_gears_say_the_gap_they_need(add, job, rt):  # noqa: F811
    """El error entre ejes se vuelve hueco entre dientes con 2·tan(presión)."""
    add("marco", Box(100, 40, 6) - Pos(-20, 0, 0) * Cylinder(4.2, 9) - Pos(20, 0, 0) * Cylinder(4.2, 9))
    add("uno", Cylinder(4, 30), pos=(-20, 0, 0))
    add("dos", Cylinder(4, 30), pos=(20, 0, 0))

    def put(doc):
        for j, x in (("j1", -20), ("j2", 20)):
            doc.joints[j] = Joint(id=j, name=j, type="revolute", parent="marco", child="uno" if x < 0 else "dos", origin=(x, 0, 0), axis=(0, 0, 1))
        doc.couplings["c"] = Coupling(id="c", name="etapa", kind="gear", first="j1", second="j2", ratio=-1, pressure=20)

    rt.edit("Juntas", put)
    (g,) = job("fits.stack", position=0, size=0)["chains"][0]["gears"]
    assert g["closer_mm"] == pytest.approx(0.42, abs=0.02) and g["apart_mm"] == pytest.approx(0.42, abs=0.02), "0,2 mm por lado en cada eje, y el milímetro por metro"
    assert g["gap_needed_mm"] == pytest.approx(0.4 * 2 * math.tan(math.radians(20)) / 2, abs=0.015)


def test_nothing_to_add_up_and_the_rule(add, job, run):  # noqa: F811
    add("solo", Box(10, 10, 10))
    with pytest.raises((A3DError, AssertionError), match="ejes dentro de agujeros|no_fits"):
        job("fits.stack")
    two_pins(add)
    run("checks.add", rule={"kind": "assembles", "min_percent": 99, "position_mm": 0.3, "size_mm": 0})
    (row,) = job("checks.run")["checks"]
    assert row["status"] == "fail" and "Falta abrir" in row["text"] and row["estimate"]
