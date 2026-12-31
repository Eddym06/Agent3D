"""Prueba final: una sola respuesta, y lo que no se pudo mirar nunca cuenta como bueno."""

from __future__ import annotations

import pytest
from build123d import Box, Cylinder, Location

from agent3d.core.models import Part, Pose
from agent3d.plugins.final import look, verdict


@pytest.fixture
def add(rt):
    def _add(pid, shape, pos=(0, 0, 0), material="petg", supply="print"):
        geo = rt.project.geometry.add(shape, pid)

        def put(doc):
            doc.geometries[geo.id] = geo
            pose = Pose(position=pos)
            doc.parts[pid] = Part(id=pid, name=pid, geometry=geo.id, material=material, supply=supply, pose=pose, home=pose.model_copy())

        rt.edit("Añadir", put)

    return _add


@pytest.fixture
def final(rt, run):
    """Hace la prueba y devuelve (respuesta, apartados por nombre)."""

    def _final(**params):
        info = rt.jobs.wait(run("final.run", **params).id, 120)
        assert info.status == "done", info.error
        return info.result, {x["stage"]: x for x in info.result["stages"]}

    return _final


@pytest.fixture
def solved(rt, run, monkeypatch):
    """Un estudio completo con un resultado puesto a mano: aquí se prueba la respuesta, no Gmsh ni CalculiX."""
    rows = []
    ask = look.Desk.ask
    monkeypatch.setattr(look.Desk, "ask", lambda self, name, **k: rows if name == "fea.list_results" else ask(self, name, **k))
    monkeypatch.setattr("agent3d.plugins.checks.listing", lambda _: rows)

    def _solved(part, **row):
        faces = rt.project.document.geometries[rt.project.document.parts[part].geometry].faces
        study = run("fea.create_study", part=part)["id"]
        run("fea.set_fixture", study=study, faces=[faces[0].id])
        run("fea.set_load", study=study, faces=[faces[1].id], kind="force", value=10, direction=[0, 0, -1])
        rows.append({"study": study, "part": part, "kind": "stress", "stale": False, "draft": False, "quality": "normal", "factor": 5.0, "max_displacement": 0.1, "result": "res_1", **row})
        return study, rows

    return _solved


def test_yes_only_when_everything_was_looked_at(rt, add, run, final, solved):
    add("p_a", Box(40, 30, 10))
    out, by = final()
    assert out["answer"] == "unknown", "sin requisitos ni cargas no se sabe"
    assert by["requirements"]["needs"] == [{"do": "checks.add"}] and by["strength"]["needs"] == [{"do": "fea.create_study"}]
    assert by["movement"]["status"] == by["assembly"]["status"] == "none" and by["print"]["status"] == "pass"
    run("checks.add", rule={"kind": "mass", "max_kg": 1})
    solved("p_a")
    out, by = final()
    assert out["answer"] == "yes" and out["text"].startswith("Sí"), out
    assert "certificado" in out["note"] and out["stale"] is False


def test_no_load_is_an_answer(add, run, final):
    add("p_a", Box(40, 30, 10))
    run("checks.add", rule={"kind": "mass", "max_kg": 1})
    run("safety.set_context", carries_load=False)
    out, by = final()
    assert out["answer"] == "yes" and by["strength"]["status"] == by["buckling"]["status"] == "none"
    run("safety.set_context", holds_people=True)
    assert final()[0]["answer"] == "unknown", "si alguien depende de ella, hay que calcular"


def test_no_beats_unknown_and_says_why(add, run, final):
    add("p_a", Box(40, 30, 10))
    run("checks.add", rule={"kind": "mass", "max_kg": 0.001})
    out, by = final()
    assert out["answer"] == "no" and "los requisitos" in out["text"] and "la resistencia" in out["text"]
    assert by["requirements"]["status"] == "fail" and "Pesa" in by["requirements"]["text"]


def test_the_factor_asked_by_a_requirement_wins(add, run, final, solved):
    add("p_a", Box(40, 30, 10))
    study, rows = solved("p_a", factor=2.5)
    assert final()[1]["strength"]["status"] == "pass"
    assert final(min_factor=3)[1]["strength"]["status"] == "fail"
    run("checks.add", rule={"kind": "strength", "study": study, "min_factor": 2.2})
    assert final(min_factor=3)[1]["strength"]["status"] == "pass", "manda lo que pidió la persona"
    rows[0]["factor"] = 2.1
    assert final()[1]["strength"]["status"] == "fail"


def test_buckling_apart_from_strength(monkeypatch, add, final, solved):
    add("p_a", Box(4, 4, 200))
    study, rows = solved("p_a", may_buckle_at=1.2)
    monkeypatch.setattr(look.tools, "require", lambda _: (_ for _ in ()).throw(look.A3DError("fea_tools_missing", "Falta CalculiX.")))
    _, by = final()
    assert by["strength"]["status"] == "pass" and by["buckling"]["status"] == "unknown" and by["buckling"]["needs"] == [{"do": "fea.install_tools"}]
    rows.append({**rows[0], "kind": "buckling", "load_factor": 1.4})
    assert final()[1]["buckling"]["status"] == "fail"
    rows[1]["load_factor"] = 6.0
    assert final()[1]["buckling"]["status"] == "pass"


def test_a_draft_or_an_old_result_does_not_count(monkeypatch, add, final, solved):
    monkeypatch.setattr(look.tools, "require", lambda _: (_ for _ in ()).throw(look.A3DError("fea_tools_missing", "Falta Gmsh.")))
    add("p_a", Box(40, 30, 10))
    _, rows = solved("p_a", draft=True, quality="draft")
    assert final()[1]["strength"]["status"] == "unknown"
    rows[0] |= {"draft": False, "quality": "normal", "stale": True}
    assert final()[1]["strength"]["status"] == "unknown"


def test_a_joint_that_hits_and_one_that_does_not(add, run, final):
    add("p_carro", Box(20, 20, 20))
    add("p_tope", Box(10, 20, 20), pos=(45, 0, 0))
    jid = run("joints.create", type="slider", child="p_carro", origin=[0, 0, 0], axis=[1, 0, 0], limits={"lower": -10, "upper": 20})["joint"]["id"]
    out, by = final()
    assert by["movement"]["status"] == "pass" and by["movement"]["could"] == [{"do": "motion.simulate"}]
    run("joints.update", joint=jid, limits={"lower": -10, "upper": 40})
    out, by = final()
    assert out["answer"] == "no" and by["movement"]["status"] == "fail" and "chocan" in by["movement"]["text"]


def test_a_motor_too_weak_is_a_no(rt, add, run, final):
    """El aviso sale de motion.simulate: si cambia su texto, esta prueba lo dice."""
    add("p_peso", Box(100, 100, 100), material="steel", supply="make")
    run("joints.create", type="slider", child="p_peso", origin=[0, 0, 0], axis=[0, 0, 1], limits={"lower": -5, "upper": 200},
        motor={"kind": "position", "target": 100, "max_force": 5})
    _, by = final()
    assert by["movement"]["status"] == "fail" and "no alcanzó su objetivo" in by["movement"]["text"]
    runs = run("motion.list_runs")
    assert [r["title"] for r in runs] == ["Prueba final"]
    final()
    assert len(run("motion.list_runs")) == 1, "lo que sigue al día no se repite"


def test_assembly_parts_inside_each_other_and_a_way_in(add, run, final):
    add("p_a", Box(20, 20, 20))
    add("p_b", Box(20, 20, 20), pos=(0, 0, 20))
    _, by = final()
    assert by["assembly"]["status"] == "pass" and by["assembly"]["could"] == [{"do": "steps.propose"}]
    run("parts.move", parts=["p_b"], translate=[0, 0, -5])
    run("parts.set_home", parts=["p_b"])
    _, by = final()
    assert by["assembly"]["status"] == "fail"


def test_a_shaft_locked_inside_is_not_known(add, final):
    """Una bola dentro de una caja cerrada no tiene por dónde entrar."""
    add("p_caja", Box(40, 40, 40) - Box(20, 20, 20))
    add("p_dado", Box(10, 10, 10))
    _, by = final()
    assert by["assembly"]["status"] == "unknown" and "p_" in by["assembly"]["text"]


def test_printing_turns_the_part_and_only_fails_for_what_cannot_be_solved(add, run, final):
    add("p_t", Box(60, 60, 4).moved(Location((0, 0, 40))) + Cylinder(6, 78))
    _, by = final()
    assert by["print"]["status"] == "pass" and by["print"]["could"], by["print"]
    _, by = final(bed=[20, 20, 20])
    assert by["print"]["status"] == "fail" and "no cabe" in by["print"]["text"]


def test_rules_written_in_the_design_count(rt, run, final):
    source = 'forgedown 1\npart "Placa" {{\n  material petg\n  param grosor = 6 mm in 2..10\n  p = add box [40, 30, grosor] at [0, 0, 0]\n  must grosor >= {} mm "que no se doble"\n}}'
    pid = run("forge.create", source=source.format(5))["part"]
    _, by = final()
    assert by["requirements"]["status"] == "pass" and "que no se doble" in by["requirements"]["text"]
    run("forge.edit", part=pid, params={"grosor": 4})
    _, by = final()
    assert by["requirements"]["status"] == "fail" and by["requirements"]["needs"] == [{"do": "forge.fix"}]


def test_kept_with_the_project_and_stale_after_a_change(add, run, final):
    add("p_a", Box(40, 30, 10))
    assert run("final.get_report")["report"] is None
    final()
    assert run("final.get_report")["report"]["stale"] is False
    path = run("project.save", path="final.a3d")["path"]
    run("project.open", path=path)
    assert run("final.get_report")["report"]["stale"] is False
    run("parts.rename", part="p_a", name="Otra")
    assert run("final.get_report")["report"]["stale"] is False, "el nombre no cambia nada"
    run("parts.set_material", parts=["p_a"], material="abs")
    assert run("final.get_report")["report"]["stale"] is True


def test_it_never_touches_the_design(prensa, run, final):
    before = prensa.project.document.model_dump_json()
    out, by = final()
    assert prensa.project.document.model_dump_json() == before
    assert out["answer"] == "no" and by["movement"]["status"] == "fail" and by["assembly"]["status"] == "pass"


def test_empty_project_and_the_words():
    rows = [look.Row("movement", "Movimiento", "none")]
    assert verdict(rows)[0] == "unknown", "nada que mirar no es un sí"
    both = [look.Row("requirements", "Requisitos", "fail"), look.Row("print", "Impresión", "unknown")]
    assert verdict(both) == ("no", "No: fallan los requisitos. Sin poder mirar: la impresión.")


def test_nothing_to_test(rt):
    assert rt.bus.execute("final.run", {}).ok
    info = rt.jobs.wait(rt.jobs.list()[-1].id, 20)
    assert info.status == "failed" and info.error["code"] == "no_parts"


def test_a_broken_stage_is_not_a_yes_and_does_not_stop_the_rest(monkeypatch, add, run, final):
    """Con medidas que no usa otra prueba: la impresión recuerda lo ya revisado."""
    add("p_a", Box(41, 31, 11))
    run("checks.add", rule={"kind": "mass", "max_kg": 1})
    run("safety.set_context", carries_load=False)
    monkeypatch.setattr(look.printing, "reviewed", lambda *a, **k: 1 / 0)
    out, by = final()
    assert out["answer"] == "unknown" and by["print"]["status"] == "unknown" and by["requirements"]["status"] == "pass"


def test_cancelling_stops_it(rt, add, run, monkeypatch):
    add("p_a", Box(40, 30, 10))
    monkeypatch.setattr(look.Desk, "strength", lambda self, row: (self.ctx.job._cancel.set(), self.ctx.job.check()))
    info = rt.jobs.wait(run("final.run").id, 30)
    assert info.status == "cancelled" and run("final.get_report")["report"] is None
