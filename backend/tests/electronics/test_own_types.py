"""Componentes que crea la IA dentro de un proyecto: la ficha se revisa, funciona con la lógica común y viaja con el proyecto."""

from __future__ import annotations

import copy
import subprocess
import sys
from pathlib import Path

import pytest

from agent3d.core.errors import A3DError
from agent3d.plugins.electronics.kinds import SPECS, checked
from agent3d.plugins.electronics.net import Circuit
from agent3d.plugins.electronics.schema import catalog, load

ROOT = Path(__file__).resolve().parents[3]
BOUGHT = [k for k, v in catalog().items() if v["kind"] in SPECS]
WITH_MODEL = [k for k in catalog() if k != "lcd1602_i2c" and (ROOT / f"frontend/src/plugins/electronics/library/{k}/modelo.glb").is_file()]


def big() -> dict:
    """Un servo grande inventado para la prueba, a partir del MG90S."""
    spec = copy.deepcopy(catalog()["servo_mg90s"])
    spec["name"], spec["mass_g"] = "Servo grande", 55
    spec["servo"] |= {"torque_Nm": [0.9, 1.08], "stall_mA": 2500}
    return spec


@pytest.mark.parametrize("name", BOUGHT)
def test_the_library_passes_its_own_rules(name):
    checked(name, catalog()[name])


def test_an_own_type_works_like_the_rest_and_travels_with_the_project(run, fail, rt):
    out = run("electronics.apply", types={"servo_grande": big()}, components={"b": {"type": "battery_aa_4"}, "uno": {"type": "arduino_uno"}, "s": {"type": "servo_grande"}},
              wires={"p": {"from": "b.POS", "to": "s.VCC"}, "n": {"from": "b.NEG", "to": "s.GND"}, "g": {"from": "b.NEG", "to": "uno.GND"}, "x": {"from": "uno.D9", "to": "s.SIG"}})
    assert [w["code"] for w in out["warnings"]] == ["no_program"] and run("electronics.catalog")["types"]["servo_grande"]["name"] == "Servo grande"
    data = load(rt.project.document)
    assert Circuit(data).spec("s")["servo"]["stall_mA"] == 2500 and "servo_grande" not in catalog()
    assert "lo usa" in fail("electronics.apply", remove=["servo_grande"])["message"]
    run("electronics.apply", remove=["s", "servo_grande"])
    assert "servo_grande" not in run("electronics.catalog")["types"]


@pytest.mark.parametrize(("change", "says"), [
    (lambda s: s["pins"].pop("SIG"), "SIG"),
    (lambda s: s["pins"]["VCC"].pop("max"), "min"),
    (lambda s: s["servo"].update(stall_mA=1), "stall_mA"),
    (lambda s: s["servo"].update(torque_Nm=float("nan")), "torque_Nm"),
    (lambda s: s["figures"].append({"what": "Par", "value": "mucho"}), "Par"),
    (lambda s: s["pins"]["GND"].update(at=[9000, 0, 0]), "GND"),
    (lambda s: s.update(kind="cohete"), "kind"),
    (lambda s: s.update(code="import os"), "code"),
])
def test_a_wrong_sheet_says_what_is_wrong(change, says):
    spec = big()
    change(spec)
    with pytest.raises(A3DError) as error:
        checked("servo_grande", spec)
    assert says in f"{error.value.message} {error.value.details}"


def test_an_own_type_cannot_replace_one_of_the_library(fail):
    assert "servo_mg90s" in fail("electronics.apply", types={"servo_mg90s": big()})["message"]


@pytest.mark.parametrize("name", WITH_MODEL)
def test_model_sheet_and_mounting_agree(name):
    out = subprocess.run([sys.executable, str(ROOT / "scripts/componente.py"), name], capture_output=True, text=True, encoding="utf-8", timeout=120)
    assert out.returncode == 0, out.stdout + out.stderr


def test_the_ai_can_read_the_whole_catalog(run, fail):
    """La lista cabe entera en una respuesta y cada ficha se puede pedir."""
    from agent3d.plugins.agent.shorten import START, weight

    brief = run("electronics.catalog")
    assert set(brief["types"]) == set(catalog()) and weight(brief) < START * 0.6
    assert brief["types"]["servo_sg90"] == {"name": "Servo SG90", "kind": "servo", "pins": "GND VCC SIG"}
    full = run("electronics.catalog", types=["hc_sr04", "resistor", "arduino_uno"])
    assert set(full["types"]) == {"hc_sr04", "resistor", "arduino_uno"} and set(full["devices"]) == {"resistor"}
    assert full["types"]["hc_sr04"] == catalog()["hc_sr04"] and weight(full) < START
    heaviest = sorted(catalog(), key=lambda k: -weight(catalog()[k]))[:3]
    assert weight(run("electronics.catalog", types=heaviest)) < START
    error = fail("electronics.catalog", types=["servo_sg9"])
    assert error["code"] == "component_type" and "servo_sg90" in error["hint"]


def test_impossible_figures_are_said_when_wiring_and_zero_ohms_is_a_jumper(run, fail):
    from agent3d.plugins.electronics.schema import figures_of

    assert fail("electronics.apply", components={"c": {"type": "capacitor", "props": {"capacitance": 0}}})["code"] == "params_invalid"
    run("electronics.apply", components={"r": {"type": "resistor", "props": {"resistance": 0}}})
    assert figures_of(catalog()["resistor"], {"resistance": 0})["ohms"] == pytest.approx(1e-3)
