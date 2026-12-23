from __future__ import annotations

import re

import pytest
from build123d import Box, Cylinder, Pos, Wedge

from agent3d.core.models import Joint, Limits, Motor, Part, Pose
from agent3d.core.runtime import REPO


@pytest.fixture
def build(rt):
    """Monta un proyecto con formas sencillas: {id: (forma, posición, material)}."""

    def _build(parts, joints=()):
        def write(doc):
            for pid, (shape, at, material) in parts.items():
                g = rt.project.geometry.add(shape, pid)
                doc.geometries[g.id] = g
                doc.parts[pid] = Part(id=pid, name=pid, geometry=g.id, pose=Pose(position=at), home=Pose(position=at), material=material)
            for j in joints:
                doc.joints[j.id] = j
        rt.edit("montar", write)
    return _build


@pytest.fixture
def review(rt, run):
    def _review():
        job = rt.jobs.wait(run("safety.review").id, 60)
        assert job.status == "done", job.error
        return job.result
    return _review


def kinds(report):
    return {r["kind"]: r for r in report["risks"]}


def test_a_closing_gap_catches_a_finger(build, review):
    """Un carro que avanza 40 mm hacia un tope a 45 mm: el hueco pasa de 45 a 5 mm."""
    jaw = Joint(id="j", name="Avance", type="slider", parent="base", child="carro", origin=(0, 0, 0), axis=(1, 0, 0), limits=Limits(lower=0, upper=40),
                motor=Motor(max_force=200))
    build({"base": (Box(200, 60, 10), (0, 0, 0), "steel"), "tope": (Box(10, 60, 40), (60, 0, 25), "steel"), "carro": (Box(10, 60, 40), (5, 0, 25), "steel")}, [jaw])
    r = kinds(review())["pinch"]
    assert "de 45 a 5 mm" in r["why"] and "200 N" in r["why"] and r["level"] == "high"
    assert r["point"][0] == pytest.approx(52.5, abs=0.5) and set(r["parts"]) == {"tope", "carro"}


def test_a_gap_that_stays_open_is_not_reported(build, review):
    jaw = Joint(id="j", name="Avance", type="slider", parent="base", child="carro", origin=(0, 0, 0), axis=(1, 0, 0), limits=Limits(lower=0, upper=15))
    build({"base": (Box(200, 60, 10), (0, 0, 0), "steel"), "tope": (Box(10, 60, 40), (60, 0, 25), "steel"), "carro": (Box(10, 60, 40), (5, 0, 25), "steel")}, [jaw])
    assert "pinch" not in kinds(review())


def test_small_parts_depend_on_who_uses_it(build, review, run):
    build({"bola": (Cylinder(15, 20), (0, 0, 0), "pla"), "taco": (Box(33, 33, 33), (100, 0, 0), "pla")})
    assert "small_parts" not in kinds(review()), "sin saber si hay niños se pregunta, no se acusa"
    run("safety.set_context", children=True)
    assert kinds(review())["small_parts"]["parts"] == ["bola"]
    run("safety.set_context", children=False)
    assert "small_parts" not in kinds(review())


def test_tipping_angle(build, review, run):
    """Un poste de 20 mm de base y 200 de alto: se vuelca a atan(10/100) = 5,7°."""
    build({"poste": (Box(20, 20, 200), (0, 0, 100), "steel")})
    assert "6°" in kinds(review())["tipping"]["why"]
    run("safety.set_context", fixed=True)
    assert "tipping" not in kinds(review())


def test_sharp_edges(build, review):
    build({"cuna": (Wedge(40, 10, 40, 0, 0, 0, 40), (0, 0, 0), "steel"), "caja": (Pos(0, 0, 0) * Box(40, 40, 40), (100, 0, 0), "steel")})
    assert kinds(review())["sharp"]["parts"] == ["cuna"]


def test_load_heat_and_missing_analysis(build, review, run):
    build({"gancho": (Box(40, 40, 40), (0, 0, 20), "pla")})
    run("safety.set_context", carries_load=True, load_n=150, max_temp=50, food=True, outdoors=True)
    found = kinds(review())
    assert {"printed_load", "no_analysis", "heat", "food", "outdoors"} <= set(found)
    assert "150 N" in found["printed_load"]["why"] and found["heat"]["level"] == "medium"
    run("safety.set_context", carries_load=False)
    assert not {"printed_load", "no_analysis"} & set(kinds(review()))
    run("safety.set_context", holds_people=True)
    assert kinds(review())["people"]["level"] == "high"


def test_notes_keep_the_risk_visible(build, review, run, rt):
    build({"poste": (Box(20, 20, 200), (0, 0, 100), "steel")})
    rid = kinds(review())["tipping"]["id"]
    assert rt.bus.execute("safety.note", {"risk": rid}).error["code"] == "note_needed"
    run("safety.note", risk=rid, note="Va sujeto a la pared con una brida")
    again = review()
    assert kinds(again)["tipping"]["handled"] and again["open"] == len(again["risks"]) - 1
    run("project.undo")
    assert not kinds(run("safety.get_report")["report"])["tipping"]["handled"]


def test_report_goes_stale_and_survives_saving(prensa, run, review):
    review()
    run("project.save", path="a.a3d")
    run("project.open", path="a.a3d")
    assert not run("safety.get_report")["report"]["stale"]
    run("joints.set_value", joint="j_jaw", value=-5)
    assert not run("safety.get_report")["report"]["stale"], "abrir la mordaza no cambia el diseño"
    run("parts.set_material", parts=["p_base"], material="pla")
    assert run("safety.get_report")["report"]["stale"]


def test_every_risk_is_complete_and_never_says_safe(prensa, run, review):
    run("safety.set_context", carries_load=True, holds_people=True, children=True, food=True, outdoors=True, max_temp=200)
    out = review()
    assert out["risks"] and "no un certificado" in out["note"]
    for r in out["risks"]:
        assert all(r[k] for k in ("title", "why", "basis", "unknown", "test", "action")), r
    text = "\n".join(p.read_text("utf-8") for p in (REPO / "backend" / "agent3d" / "plugins" / "safety").glob("*.py"))
    assert not re.search(r"\bes seguro\b(?!`)", text.replace("dice que algo es seguro", "").replace("concluye que algo es seguro", "").replace("digas que el diseño es seguro", "").replace("Atendido no es seguro", ""))
