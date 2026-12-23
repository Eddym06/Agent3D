from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from agent3d.api.app import create_app
from agent3d.core.models import SavedView
from agent3d.plugins.versions import MAX_AUTO


def test_save_compare_restore_undo(prensa, run):
    v = run("versions.save", name="Inicio", note="tal como llegó")
    assert run("versions.compare", base=v["id"])["summary"]["same"]
    run("parts.move", parts=["p_moving"], translate=[0, 0, 5])
    run("parts.set_material", parts=["p_base"], material="abs")
    run("parts.delete", parts=["p_knob_l"]) if "p_knob_l" in prensa.project.document.parts else None
    diff = run("versions.compare", base=v["id"])
    rows = {r["part"]: {c["what"]: c for c in r["changes"]} for r in diff["changed"]}
    assert rows["p_moving"]["moved"]["mm"] == 5 and rows["p_base"]["material"]["to"] == "abs"
    assert diff["mass_kg"][1] < diff["mass_kg"][0]
    before = prensa.project.document
    run("versions.restore", version=v["id"])
    assert run("versions.compare", base=v["id"])["summary"]["same"]
    run("project.undo")
    assert prensa.project.document.parts == before.parts


def test_removed_and_added(prensa, run):
    v = run("versions.save", name="completa")
    run("parts.delete", parts=["p_moving"])
    diff = run("versions.compare", base=v["id"])
    assert [r["part"] for r in diff["removed"]] == ["p_moving"] and diff["joints"]["removed"]
    back = run("versions.compare", base="actual", against=v["id"])
    assert [r["part"] for r in back["added"]] == ["p_moving"]


def test_saving_creates_automatic_versions(prensa, run):
    run("project.save", path="a.a3d")
    run("project.save")
    assert len(run("versions.list")) == 1, "sin cambios no se repite"
    keep = run("versions.save", name="buena")
    for _ in range(MAX_AUTO + 3):
        run("parts.move", parts=["p_moving"], translate=[0, 0, 1])
        run("project.save")
    rows = run("versions.list")
    assert sum(r["auto"] for r in rows) == MAX_AUTO and keep["id"] in {r["id"] for r in rows}
    run("project.open", path="a.a3d")
    assert [r["id"] for r in run("versions.list")] == [r["id"] for r in rows]


def test_deleting_needs_permission_from_the_agent(prensa, run):
    v = run("versions.save", name="x", actor="agent")
    assert v["author"] == "agent"
    run("versions.show", version=v["id"])
    res = prensa.bus.execute("versions.delete", {"version": v["id"]}, actor="agent")
    assert res.error["code"] == "confirmation_required"
    run("versions.delete", version=v["id"])
    assert not run("versions.list") and "versions" not in prensa.project.session.ext
    assert prensa.bus.execute("versions.restore", {"version": v["id"]}).error["code"] == "version_not_found"


def test_viewer_data(prensa, run):
    v = run("versions.save", name="x")
    run("parts.move", parts=["p_moving"], translate=[3, 0, 0])
    run("parts.rename", part="p_base", name="Otra base")
    with TestClient(create_app(prensa)) as client:
        data = client.get(f"/api/x/versions/{v['id']}/parts").json()
        assert data["changed"] == ["p_moving"] and not data["added"] and len(data["parts"]) == 14
        assert client.get("/api/x/versions/v_no/parts").status_code == 404


@pytest.mark.parametrize("aspect", [0, 50])
def test_saved_view_rejects_nonsense(aspect):
    with pytest.raises(ValueError):
        SavedView(aspect=aspect)


def test_a_new_material_is_pointed_out_without_an_old_shape(prensa, run):
    v = run("versions.save", name="x")
    run("parts.set_material", parts=["p_base"], material="abs")
    run("parts.move", parts=["p_moving"], translate=[0, 0, 5])
    with TestClient(create_app(prensa)) as client:
        data = client.get(f"/api/x/versions/{v['id']}/parts").json()
    assert data["altered"] == ["p_base"] and data["changed"] == ["p_moving"]
