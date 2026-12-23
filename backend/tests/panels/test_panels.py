from __future__ import annotations

import pytest

from agent3d.core.bus import registry

SLIDER = {"kind": "slider", "label": "Apertura", "unit": "mm", "min": -30, "max": 30, "command": "joints.set_value", "params": {"joint": "j_jaw"}, "slot": "value",
          "source": {"command": "joints.list", "path": "joints.id=j_jaw.value"}}
MASS = {"kind": "reading", "label": "Masa de la base", "unit": "kg", "source": {"command": "project.get_state", "params": {"include": ["parts"]}, "path": "parts.0.name"}}


def fails(rt, items, code):
    res = rt.bus.execute("panels.create", {"title": "x", "items": items}, actor="agent")
    assert not res.ok and res.error["code"] == code, res.error
    return res.error


def test_the_agent_builds_a_panel_and_both_use_it(prensa, run):
    out = run("panels.create", actor="agent", title="Mordaza", items=[SLIDER, MASS, {"kind": "button", "label": "Volver", "command": "joints.reset"}, {"kind": "text", "text": "Hola"}])
    assert [r.get("error") for r in out["readings"]] == [None, None] and out["readings"][0]["value"] == 0
    row = run("panels.list")[0]
    assert row["author"] == "agent" and row["items"][0]["live"] and not row["items"][2]["live"]
    for value in (5, 9, 12):
        run("panels.set", panel=out["panel"], item=0, value=value)
    assert run("panels.read", panel=out["panel"])[0]["value"] == 12
    run("project.undo")  # Todo el arrastre es un solo paso
    assert run("panels.read", panel=out["panel"])[0]["value"] == 0
    run("panels.set", panel=out["panel"], item=0, value=-8, actor="agent")
    run("panels.set", panel=out["panel"], item=2)
    assert prensa.project.document.joints["j_jaw"].value == 0


def test_only_safe_commands(prensa):
    for name in ("project.save", "motion.simulate", "versions.delete", "panels.set", "project.get_state"):
        fails(prensa, [{"kind": "button", "label": "x", "command": name}], "panel_command")
    fails(prensa, [{**MASS, "source": {"command": "joints.reset", "path": "x"}}], "panel_command")
    fails(prensa, [{"kind": "button", "label": "x", "command": "no.existe"}], "command_not_found")
    # Ningún comando que pida permiso puede colarse, tampoco los que se añadan mañana.
    for spec in registry.all():
        if spec.confirm or spec.job or spec.blocking or spec.kind in ("query", "control"):
            assert not prensa.bus.execute("panels.create", {"title": "x", "items": [{"kind": "button", "label": "x", "command": spec.name}]}).ok, spec.name


def test_shape_is_checked_when_created(prensa):
    fails(prensa, [{**SLIDER, "slot": "valor"}], "panel_params")
    fails(prensa, [{**SLIDER, "min": 5, "max": 5}], "params_invalid")
    fails(prensa, [{"kind": "button", "label": "Mira https://malo.example", "command": "joints.reset"}], "params_invalid")
    fails(prensa, [{"kind": "slider", "label": "Subir", "min": 0, "max": 5, "command": "parts.move", "params": {"parts": ["p_moving"], "translate": [0, 0]}, "slot": "translate.2"}], "panel_slot")
    ok = prensa.bus.execute("panels.create", {"title": "x", "items": [{**MASS, "source": {"command": "joints.list", "path": "joints.id=j_jaw.nada"}}]})
    assert "nada" in ok.result["readings"][0]["error"] and "value" in ok.result["readings"][0]["available"]


def test_values_outside_the_control_are_refused(prensa, run):
    pid = run("panels.create", title="x", items=[SLIDER, {"kind": "choice", "label": "Material", "command": "parts.set_material", "params": {"parts": ["p_base"]}, "slot": "material",
                                                         "options": [{"label": "Acero", "value": "steel"}, {"label": "PLA", "value": "pla"}]}])["panel"]
    for item, value in ((0, 31), (0, True), (0, "5"), (1, "oro"), (7, 1)):
        assert not prensa.bus.execute("panels.set", {"panel": pid, "item": item, "value": value}).ok, value
    run("panels.set", panel=pid, item=1, value="pla")
    assert prensa.project.document.parts["p_base"].material == "pla"


def test_a_hostile_file_offers_nothing(prensa, run):
    """Un .a3d ajeno puede traer cualquier cosa en ext: solo se ofrece lo que cumple las reglas."""
    good = run("panels.create", title="bueno", items=[SLIDER])["panel"]

    def write(doc):
        doc.ext["panels"]["items"] += [{"id": "panel_x", "title": "malo", "items": [{"kind": "button", "label": "x", "command": "project.new", "params": {"discard": True}}]},
                                       {"id": "panel_y", "title": "<b>", "html": "<script>"}, 7]
    prensa.edit("x", write)
    assert [p["id"] for p in run("panels.list")] == [good]
    assert prensa.bus.execute("panels.set", {"panel": "panel_x", "item": 0}).error["code"] == "panel_not_found"


def test_edit_and_delete(prensa, run):
    pid = run("panels.create", title="x", items=[SLIDER])["panel"]
    run("panels.update", panel=pid, title="Mordaza", items=[MASS])
    assert run("panels.list")[0]["title"] == "Mordaza" and len(run("panels.list")[0]["items"]) == 1
    run("panels.delete", panel=pid)
    assert run("panels.list") == []
    with pytest.raises(AssertionError):
        run("panels.read", panel=pid)


def test_only_where_it_helps(run, prensa):
    made = run("panels.create", actor="agent", title="Mordaza", benches=["motion"], items=[{"kind": "text", "text": "Gira despacio"}])
    assert run("panels.list")[0]["benches"] == ["motion"] and prensa.project.document.ext["panels"]["items"][0]["benches"] == ["motion"]
    run("panels.update", panel=made["panel"], benches=[])
    assert run("panels.list")[0]["benches"] == [] and run("panels.list")[0]["items"][0]["text"] == "Gira despacio"


def test_listed_items_can_be_sent_back(run, prensa):
    made = run("panels.create", actor="agent", title="Mordaza", items=[
        {"kind": "slider", "label": "Apertura", "min": -10, "max": 10, "command": "joints.set_value", "params": {"joint": "j_jaw"}, "slot": "value"}])
    items = run("panels.list")[0]["items"]
    assert items[0]["live"] and run("panels.update", panel=made["panel"], items=items)["panel"] == made["panel"]
