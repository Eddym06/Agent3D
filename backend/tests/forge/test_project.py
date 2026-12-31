"""Un conjunto de ForgeDown llevado al proyecto por los comandos: piezas, juntas y lo que cuelga de ellas."""

from __future__ import annotations

import pathlib

import numpy as np
import pytest

from agent3d.plugins.forge import engine, helping
from agent3d.plugins.motion.kinematics import pose_matrix

HINGE = (pathlib.Path(__file__).parents[3] / "examples" / "forgedown" / "bisagra_tres.forge").read_text(encoding="utf-8")


def ids(out) -> dict[str, str]:
    return {x["piece"]: x["part"] for x in out["pieces"]}


def homes(doc, who) -> dict[str, np.ndarray]:
    return {k: pose_matrix(doc.parts[v].home) for k, v in who.items()}


@pytest.fixture
def hinge(rt, run):
    run("project.new", name="Bisagra")
    return run("forge.create", source=HINGE)


def test_every_piece_is_a_part_with_its_joints(rt, run, hinge):
    doc, who = rt.project.document, ids(hinge)
    assert set(who) == {"hoja_izq", "hoja_der", "pasador"} and len(doc.parts) == 3
    assert {p.name for p in doc.parts.values()} == {"Hoja izquierda", "Hoja derecha", "Pasador"} and all(p.material == "pla" for p in doc.parts.values())
    assert [g.name for g in doc.groups.values()] == ["Bisagra de tres piezas"] and all(p.parent in doc.groups for p in doc.parts.values())
    assert homes(doc, who)["hoja_der"][0, 3] == pytest.approx(30.25), "la mitad del largo más medio juego"
    joints = {j.name: j for j in doc.joints.values()}
    assert set(joints) == {"bisagra_izq", "bisagra_der"} and joints["bisagra_izq"].type == "revolute"
    assert (joints["bisagra_izq"].limits.lower, joints["bisagra_izq"].limits.upper) == (-90, 90)
    # Se mueve de verdad: 90° llevan la hoja de lado
    run("joints.set_value", joint=joints["bisagra_der"].id, value=90)
    m = pose_matrix(rt.project.document.parts[who["hoja_der"]].pose)
    assert m[:3, 3] == pytest.approx((30.25, 0, 0), abs=1e-6) and not np.allclose(m, homes(doc, who)["hoja_der"])


def test_a_shared_measure_changes_every_piece_and_keeps_what_hangs_from_them(rt, run, hinge):
    who, before = ids(hinge), rt.project.document
    motor = before.joints[hinge["joint_ids"]["bisagra_izq"]]
    run("joints.update", joint=motor.id, friction=0.3)
    run("annotations.add", text="Ojo", anchor={"part": who["pasador"], "point": [0, 0, 0]})
    out = run("forge.edit", part=who["hoja_der"], params={"eje": 8})
    doc = rt.project.document
    assert ids(out) == who and out["added"] == out["removed"] == []
    volume = {k: doc.geometries[doc.parts[v].geometry].volume for k, v in who.items()}
    assert volume["pasador"] == pytest.approx(np.pi * 16 * 60, rel=1e-4)
    for x in who.values():
        read = run("forge.read", part=x)
        assert read["in_sync"] and "eje     = 8 mm" in read["source"]
    assert doc.joints[motor.id].friction == 0.3 and set(doc.joints) == set(before.joints)
    assert [a.anchor.part for a in doc.annotations.values()] == [who["pasador"]]
    run("project.undo")
    back = rt.project.document
    assert back.parts[who["pasador"]].geometry == before.parts[who["pasador"]].geometry


def test_what_a_person_moved_stays_moved(rt, run, hinge):
    who = ids(hinge)
    far = np.eye(4)
    far[:3, 3] = (100, 200, 50)
    was = homes(rt.project.document, who)
    run("parts.move", parts=list(who.values()), translate=[100, 200, 50])
    run("parts.set_home", parts=list(who.values()))
    assert np.allclose(homes(rt.project.document, who)["pasador"], far @ was["pasador"], atol=1e-6)
    run("forge.edit", part=who["pasador"], params={"largo": 80})
    now = homes(rt.project.document, who)
    assert now["hoja_der"][:3, 3] == pytest.approx((100 + 40.25, 200, 50))
    joint = next(j for j in rt.project.document.joints.values() if j.name == "bisagra_der")
    assert joint.origin[1:] == pytest.approx((200, 50))


def test_a_design_adds_and_removes_pieces(rt, run, hinge):
    who = ids(hinge)
    more = [{"old": '  place hoja_izq at', "new": '  piece tapon "Tapón" {\n    c = add cylinder d 12 mm h 2 mm at [0, 0, 0]\n  }\n  place hoja_izq at'},
            {"old": "  joint bisagra_izq", "new": "  place tapon on pasador.cuerpo.end\n  joint fijo = fixed pasador tapon\n  joint bisagra_izq"}]
    shown = run("forge.edit", part=who["pasador"], edits=more, preview=True)
    assert shown["added"] == ["tapon"] and len(rt.project.document.parts) == 3
    out = run("forge.edit", part=who["pasador"], edits=more)
    new = ids(out)["tapon"]
    assert rt.project.document.parts[new].name == "Tapón" and len(rt.project.document.joints) == 3
    assert rt.project.document.parts[new].home.position == pytest.approx((60, 0, 0))
    out = run("forge.edit", part=new, source=HINGE)
    assert out["removed"] == ["tapon"] and new not in rt.project.document.parts and len(rt.project.document.joints) == 2
    assert ids(out) == who


def test_refusals_leave_everything_as_it_was(rt, run, hinge):
    who, before = ids(hinge), rt.project.document.model_dump_json()
    bad = rt.bus.execute("forge.edit", {"part": who["pasador"], "edits": [{"old": "lift media + juego", "new": "lift [media"}]}, actor="agent")
    assert not bad.ok and bad.error["code"] == "forge_syntax", bad.error
    single = rt.bus.execute("forge.edit", {"part": who["pasador"], "source": 'forgedown 1\npart "x" {\n c = add box [1, 1, 1] mm at [0, 0, 0]\n}'}, actor="agent")
    assert not single.ok and "no pasa a conjunto" in single.error["message"]
    assert rt.project.document.model_dump_json() == before


def test_an_edit_that_makes_two_pieces_clash_is_kept_and_marked(rt, run, hinge):
    """Antes se rechazaba entero. Ahora el cambio se guarda, el choque queda pendiente y se deshace en un paso."""
    who, before = ids(hinge), rt.project.document.model_dump_json()
    out = run("forge.edit", part=who["pasador"], edits=[{"old": "lift media + juego", "new": "lift 5 mm"}])
    assert out["incomplete"] and out["overlaps"] and set(ids(out)) == set(who)
    run("project.undo")
    assert rt.project.document.model_dump_json() == before


def test_a_deleted_piece_comes_back_and_a_retouched_one_stops(rt, run, hinge):
    who = ids(hinge)
    run("parts.delete", parts=[who["hoja_der"]])
    out = run("forge.edit", part=who["pasador"], params={"eje": 6})
    assert out["added"] == ["hoja_der"] and len(rt.project.document.joints) == 2
    pin = who["pasador"]
    end = next(f for f, m in run("forge.read", part=pin, faces=True)["face_ids"].items() if f == "cuerpo.end")
    face = run("forge.read", part=pin, faces=True)["face_ids"][end][0]
    run("shape.add_hole", part=pin, face=face, at=[60, 0, 0], diameter=2, depth=3)
    assert not run("forge.read", part=who["hoja_izq"])["in_sync"], "una pieza retocada desajusta el conjunto entero"
    res = rt.bus.execute("forge.edit", {"part": who["hoja_izq"], "params": {"eje": 5}}, actor="agent")
    assert not res.ok and res.error["code"] == "design_drifted" and "Pasador" in res.error["message"]
    run("forge.edit", part=who["hoja_izq"], params={"eje": 5}, drift="discard")
    assert run("forge.read", part=pin)["in_sync"]


def test_the_editor_and_the_margins_know_about_assemblies(rt, run, hinge):
    who = ids(hinge)
    seen = run("forge.glimpse", part=who["pasador"], params={"eje": 7})
    assert seen["volume_mm3"] == pytest.approx(np.pi * 3.5**2 * 60, rel=1e-4) and seen["mesh"]
    tried = run("forge.try", part=who["pasador"], count=12)
    assert tried["ok"] and tried["built"] == 12
    faces = run("forge.read", part=who["hoja_izq"], faces=True)
    assert any(k.startswith("taladro.side") for k in faces["face_ids"]) and faces["piece"] == "hoja_izq" and len(faces["pieces"]) == 3


def test_the_project_reopens(rt, run, hinge):
    run("project.save", path="b.a3d")
    run("project.new", name="otro")
    run("project.open", path="b.a3d")
    who = ids(hinge)
    assert run("forge.edit", part=who["pasador"], params={"eje": 4})["name"] == "Bisagra de tres piezas"


def test_the_help_example_works():
    text = helping.topic("assembly")
    source = text[text.index("forgedown 1"): text.index("\n\nORDEN")]
    r = engine.make(source)
    assert [p.name for p in r.pieces] == ["hoja", "pasador"] and r.fits and helping.topic("joint") == text


def test_a_material_and_color_set_by_hand_survive_an_edit(rt, run, hinge):
    who = ids(hinge)
    name, pid = next(iter(who.items()))
    run("parts.set_material", parts=[pid], material="abs")
    run("parts.set_color", parts=[pid], color="#112233")
    param = next(p for p in hinge["params"] if "max" in p)
    out = run("forge.edit", part=pid, params={param["name"]: param["max"]})
    part = rt.project.document.parts[pid]
    assert part.material == "abs" and part.color == "#112233", "el texto no dijo nada nuevo: manda lo puesto a mano"
    assert any("a mano" in w for w in out["warnings"]), out["warnings"]


def test_the_slow_rules_can_wait_and_are_named(rt, run, hinge):
    pid = hinge["pieces"][0]["part"]
    text = HINGE.rstrip()[:-1] + "  clear libre = time 20 s\n}"
    fast = run("forge.edit", part=pid, source=text, travels=False)
    assert "clear libre" in fast["skipped"] and "clears" not in fast
    full = run("forge.edit", part=pid, source=text)
    assert full["clears"][0]["positions"] > 1 and "clear libre" not in full.get("skipped", [])
    tried = run("forge.try", part=pid, count=4)
    assert tried["travels_checked"] >= 1, tried


def test_a_large_assembly_fits_in_the_step_cache():
    """80 piezas de 5 pasos: repetir el texto no debe recalcular ninguna."""
    from agent3d.plugins.forge import engine

    cache = engine.Cache()
    for i in range(400):
        cache.put(str(i), engine.State(body=None))
    assert all(cache.get(str(i)) for i in range(400))
