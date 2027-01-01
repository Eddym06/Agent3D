"""Prueba final: una respuesta, y nunca que sí si algo quedó sin mirar."""

from __future__ import annotations

import pytest
from build123d import Box, Cylinder

from agent3d.core.errors import A3DError
from agent3d.core.models import Part, Pose
from agent3d.plugins.checks import final as module
from agent3d.plugins.fea import tools


@pytest.fixture
def add(rt):
    def _add(pid, shape, pos=(0, 0, 0), material="petg", **more):
        geo = rt.project.geometry.add(shape, pid)

        def put(doc):
            doc.geometries[geo.id] = geo
            pose = Pose(position=pos)
            doc.parts[pid] = Part(id=pid, name=pid, geometry=geo.id, material=material, pose=pose, home=pose.model_copy(), **more)

        rt.edit("Añadir", put)

    return _add


@pytest.fixture
def final(rt, run):
    def _final(**params):
        info = rt.jobs.wait(run("checks.final", **params).id, 200)
        assert info.status == "done", info.error
        out = info.result
        return out, {s["id"]: s for s in out["sections"]}

    return _final


def test_yes_only_when_everything_was_looked_at(run, add, final):
    add("p_a", Box(40, 30, 10))
    out, by = final()
    assert out["answer"] == "unknown" and {k for k, s in by.items() if s["status"] == "unknown"} == {"strength", "requirements"}
    assert by["geometry"]["status"] == by["print"]["status"] == "pass" and by["movement"]["status"] == by["assembly"]["status"] == "skip"
    assert by["strength"]["needs"] == "fea.create_study" and by["requirements"]["needs"] == "checks.add"
    run("checks.not_needed", section="strength", why="Es un adorno")
    run("checks.add", rule={"kind": "mass", "max_kg": 0.1})  # Añadir un requisito no borra lo anterior
    out, by = final()
    assert out["answer"] == "yes" and by["strength"]["status"] == "skip" and "adorno" in by["strength"]["text"] and "certificación" in out["note"]
    run("checks.not_needed", section="strength")
    assert run("checks.list")["final"]["answer"] == "unknown" and final()[0]["answer"] == "unknown"
    run("checks.not_needed", section="strength", why="Es un adorno")
    kept = run("checks.list")["final"]
    assert kept["answer"] == "yes" and not kept["stale"]  # Cuenta al momento, sin repetir la prueba


def test_everything_waived_is_not_a_yes(run, add, final):
    add("p_a", Box(40, 30, 10))
    for s in module.SECTIONS:
        run("checks.not_needed", section=s, why="porque sí")
    assert final()[0]["answer"] == "unknown"


def test_a_clash_a_broken_requirement_and_a_paper_wall_are_a_no(run, add, final):
    add("p_a", Box(40, 30, 10))
    add("p_b", Box(40, 30, 10), pos=(0, 0, 5))
    add("p_hoja", Box(60, 60, 0.2), pos=(200, 0, 0))
    run("checks.add", rule={"kind": "mass", "max_kg": 0.001})
    out, by = final()
    assert out["answer"] == "no" and {k for k, s in by.items() if s["status"] == "fail"} >= {"geometry", "requirements", "print"}
    assert "geometry" not in out["text"] and "choques" in out["text"]


def test_a_weak_motor_is_a_no_and_it_counts_the_spring(run, add, final):
    add("p_base", Box(20, 20, 20))
    add("p_sube", Box(10, 10, 10), pos=(0, 0, 40))
    run("joints.create", type="fixed", child="p_base")
    jid = run("joints.create", type="slider", parent="p_base", child="p_sube", origin=[0, 0, 40], axis=[0, 0, 1], limits={"lower": 0, "upper": 10},
              motor={"kind": "position", "max_force": 5})["joint"]["id"]
    assert final()[1]["movement"]["status"] == "pass"
    run("joints.update", joint=jid, spring={"stiffness": 1, "rest": -2})  # 12 N al fondo
    out, by = final()
    assert by["movement"]["status"] == "fail" and "motor" in by["movement"]["text"]


def test_a_piece_that_cannot_go_in_is_a_no(rt, run, add, final):
    add("p_caja", Box(40, 40, 40) - Box(30, 30, 30))
    add("p_bola", Cylinder(5, 10))
    assert final()[1]["assembly"]["needs"] == "steps.propose"
    run("steps.create", title="Caja", parts=["p_caja"])
    run("steps.create", title="Dentro", parts=["p_bola"], path=[{"position": [0, 0, 100], "quat": [0, 0, 0, 1]}])
    assert final()[1]["assembly"]["status"] == "fail"


@pytest.mark.parametrize(("factor", "asked", "status"), [(4.0, 3, "pass"), (2.0, 3, "fail"), (4.0, None, "unknown"), (0.8, None, "fail")])
def test_strength_is_calculated_and_needs_a_target(rt, run, add, final, monkeypatch, factor, asked, status):
    add("p_a", Box(40, 30, 10))
    sid = run("fea.create_study", part="p_a")["id"]
    if asked:
        run("checks.add", rule={"kind": "strength", "study": sid, "min_factor": asked})
    done = []
    monkeypatch.setattr(module, "solve", lambda ctx, p: done.append(p.study))
    from agent3d.plugins import checks
    row = {"result": "r", "study": sid, "kind": "stress", "stale": False, "draft": False, "quality": "normal", "factor": factor, "max_displacement": 0.1}
    monkeypatch.setattr(checks, "listing", lambda app: [row] if done else [])
    assert final(calculate=False)[1]["strength"]["status"] == "unknown" and not done
    out, by = final()
    assert done == [sid] and by["strength"]["status"] == status
    if status == "unknown":
        assert by["strength"]["needs"] == "checks.add"


def test_what_cannot_be_looked_at_does_not_stop_the_rest(run, add, final, monkeypatch):
    def broken(ctx, _):
        raise A3DError("x", "No se pudo.", hint="Prueba otra cosa.")

    monkeypatch.setitem(module.LOOK, "print", (broken, 1))
    add("p_a", Box(40, 30, 10))
    out, by = final()
    assert by["print"]["status"] == "unknown" and "Prueba otra cosa" in by["print"]["text"] and by["geometry"]["status"] == "pass" and out["answer"] == "unknown"


def test_it_is_remembered_and_goes_stale_with_the_design(run, add, final):
    add("p_a", Box(40, 30, 10))
    assert run("checks.list")["final"] is None
    final()
    assert run("checks.list")["final"]["stale"] is False
    run("parts.rename", part="p_a", name="Otra")
    assert run("checks.list")["final"]["stale"] is False
    run("parts.set_material", parts=["p_a"], material="steel")
    assert run("checks.list")["final"]["stale"] is True


def test_the_nozzle_of_the_printer_decides_what_is_thin(rt, run, add, final):
    add("p_a", Box(40, 30, 10) - Box(39, 29, 30))  # paredes de 0,5 mm
    assert final()[1]["geometry"]["notes"] and "0,4 mm" in " ".join(final()[1]["print"]["notes"])

    def small(doc):
        doc.ext["print"] = {"recipe": {"printer": "Bambu Lab A1 0.2 nozzle"}}

    rt.edit("Impresora", small)
    assert not final()[1]["geometry"]["notes"] and "0,2 mm" in final()[1]["print"]["text"]


@pytest.mark.parametrize(("newtons", "answer"), [(50, "pass"), (5000, "fail")])
def test_a_real_arm_with_little_and_with_a_lot_of_weight(rt, run, add, final, newtons, answer):
    """Brazo de 10 × 10 mm de PETG del que se tira a lo largo: F/A da 0,5 MPa con 50 N, y 50 MPa con 5 kN, más de lo que aguanta."""
    for name in ("gmsh", "ccx"):
        if not tools.find(rt.home, name):
            pytest.skip(f"Falta {name}")
    add("p_brazo", Box(100, 10, 10))
    faces = next(iter(rt.project.document.geometries.values())).faces
    end = lambda s: [f.id for f in faces if f.normal and f.normal[0] * s > 0.99]  # noqa: E731
    sid = run("fea.create_study", part="p_brazo")["id"]
    run("fea.set_fixture", study=sid, faces=end(-1), kind="fixed")
    run("fea.set_load", study=sid, faces=end(1), kind="force", value=newtons, direction="x")
    run("checks.add", rule={"kind": "strength", "study": sid, "min_factor": 2})
    out, by = final()
    assert by["strength"]["status"] == answer and by["requirements"]["status"] == answer, by["strength"]
    assert by["strength"]["rows"][0]["text"].startswith("Factor")


PLATE = 'forgedown 1\npart "Placa" {\n  material petg\n  param grosor = 6 mm in 2..10\n  p = add box [40, 30, grosor] at [0, 0, 0]\n  must grosor >= 5 mm "que no se doble"\n}'


def test_the_rules_of_the_design_count_too(rt, run, final):
    """Antes contestaba que sí: el `must` del diseño solo lo miraba quien lo cambiaba."""
    part = run("forge.create", source=PLATE)["part"]
    run("checks.not_needed", section="strength", why="Es un adorno")
    out, by = final()
    assert out["answer"] == "yes" and "que no se doble" in by["requirements"]["text"]  # Lo que pide el diseño ya son requisitos escritos
    run("forge.edit", part=part, params={"grosor": 4})
    assert run("checks.list")["final"]["stale"]
    run("checks.add", rule={"kind": "mass", "max_kg": 1})
    out, by = final()
    assert out["answer"] == "no" and by["requirements"]["status"] == "fail" and by["requirements"]["needs"] == "forge.edit"
    assert "que no se doble" in by["requirements"]["text"] and "4 mm" in by["requirements"]["text"]


def test_a_rule_that_changes_alone_makes_it_stale(run, final):
    part = run("forge.create", source=PLATE)["part"]
    final()
    run("forge.edit", part=part, source=PLATE.replace(">= 5 mm", ">= 7 mm"))  # La forma es la misma
    assert run("checks.list")["final"]["stale"] and final()[1]["requirements"]["status"] == "fail"


def test_a_design_changed_elsewhere_or_half_built_is_not_a_yes(rt, run, final):
    part = run("forge.create", source=PLATE)["part"]
    other = rt.project.geometry.add(Box(40, 30, 3), "otra")

    def swap(doc):
        doc.geometries[other.id] = other
        doc.parts[part].geometry = other.id

    rt.edit("Cambiar la forma", swap)
    row = final()[1]["requirements"]
    assert row["status"] == "unknown" and "otro lado" in row["text"]


def test_an_assembly_that_is_not_whole_is_a_no(run, final):
    pair = ('forgedown 1\nassembly "Par" {\n  piece a "A" {\n    c = add box [20, 20, 5] at [0, 0, 0]\n    must volume <= 2500 mm3 "que pese poco"\n  }\n'
            '  piece b "B" {\n    c = add box [20, 20, 5] at [0, 0, 0]\n    r = round 9 mm edges c.top\n  }\n  place a at [0, 0, 0]\n  place b at [60, 0, 0]\n}')
    made = run("forge.create", source=pair)
    assert made["incomplete"]
    row = final()[1]["requirements"]
    assert row["status"] == "fail" and "incompleto" in row["text"] and row["needs"] == "forge.edit"
    run("forge.edit", part=made["parts"][0], edits=[{"old": "round 9 mm", "new": "round 1 mm"}])
    row = final()[1]["requirements"]
    assert row["status"] == "pass", row
    assert "que pese poco" in row["text"] and row["rows"][0]["name"] == "Par"
