"""Módulos, dueños, encajes, entregas y lo que la persona puede parar."""

from __future__ import annotations

import json
import sys
import threading
import time

import anyio
import pytest
from mcp.client.session import ClientSession
from mcp.client.streamable_http import streamable_http_client

from agent3d.core.runtime import REPO, Runtime
from agent3d.plugins.agent.tools import call_tool, definitions
from agent3d.plugins.team import team_of
from agent3d.plugins.team.plan import modules, owners


def status(rt, key):
    return modules(rt.project.document)[key]["status"]


def test_each_part_has_one_owner(rt, crew, box, run):
    mine, other = box("ana", "Izquierda"), box("berta", "Derecha", translate=[100, 0, 0])
    assert owners(rt.project.document) == {mine: "uno", other: "dos"}
    before = rt.project.document
    for tool, args in [("parts_edit", {"do": "color", "parts": [other], "color": "#ff0000"}), ("parts_place", {"do": "move", "parts": [mine, other], "translate": [1, 0, 0]}),
                       ("forge", {"do": "edit", "part": other, "params": {"alto": 10}}), ("parts_delete", {"parts": [other]}),
                       ("project_file", {"do": "rename", "name": "Mío"})]:
        error = crew("ana", tool, ok=False, **args)
        assert error["code"] in ("not_yours", "reserved"), (tool, error)
    assert rt.project.document is before
    error = crew("ana", "parts_edit", ok=False, do="color", parts=[other], color="#ff0000")
    assert "«Derecha»" in error["message"] and "«berta»" in error["message"] and error["details"]["owner"] == "berta"
    unnamed = crew(None, "parts_edit", ok=False, do="color", parts=[other], color="#ff0000")
    assert unnamed["code"] == "not_yours" and "as" in unnamed["hint"]
    crew("jefa", "parts_edit", do="color", parts=[other], color="#00ff00")
    run("parts.set_color", parts=[other], color="#0000ff")
    assert rt.project.document.parts[other].color == "#0000ff"


def test_a_joint_between_modules_and_what_it_carries(rt, crew, box):
    mine, other = box("ana", "Izquierda"), box("berta", "Derecha", translate=[100, 0, 0])
    joint = crew("berta", "joints", do="create", name="giro", type="revolute", parent=mine, child=other, origin=[50, 0, 0])["joint"]["id"]
    crew("berta", "joints", do="set_value", joint=joint, value=30)
    far = box("ana", "Fuera")
    end = crew("ana", "joints", do="create", name="cuelga", type="fixed", parent=other, child=far, origin=[100, 0, 0])
    assert end
    crew("berta", "joints", do="set_value", joint=joint, value=-20)  # Arrastra «Fuera», que es de ana: solo cambia la postura
    assert rt.project.document.parts[far].pose != rt.project.document.parts[far].home


def test_ask_answer_and_wait(rt, crew, box):
    mine = box("ana", "Izquierda")
    got = {}
    waiter = threading.Thread(target=lambda: got.update(call_tool(rt, "team", {"as": "ana", "do": "wait", "seconds": 10})))
    waiter.start()
    while not team_of(rt).members["ana"].waiting:
        time.sleep(0.01)
    sent = crew("berta", "team", do="ask", part=mine, text="Baja 2 mm")
    assert sent["to"] == "ana"
    waiter.join(5)
    message = got["result"]["messages"][0]
    assert (message["from"], message["text"], message["part"]) == ("berta", "Baja 2 mm", mine)
    assert crew("berta", "team", ok=False, do="answer", message=message["id"], text="yo")["code"] == "message_not_found"
    # Leída y sin contestar sigue saliendo: es lo que impide entregar.
    assert [m["id"] for m in crew("ana", "team", do="status")["messages"]] == [message["id"]]
    assert message["id"] in crew("ana", "team", do="deliver")["problems"][-1]["text"]
    crew("ana", "team", do="answer", message=message["id"], text="Hecho")
    assert not crew("ana", "team", do="status")["messages"]
    out = call_tool(rt, "project_get_state", {"as": "berta"})
    assert out["team"]["unread_messages"] == 1
    assert crew("berta", "team", do="status")["messages"][0]["reply"] == "Hecho"
    assert not crew("berta", "team", do="status")["messages"]


def test_you_hear_about_what_others_change_in_yours(rt, crew, box, run):
    mine = box("ana", "Izquierda")
    run("parts.set_color", parts=[mine], color="#0000ff")
    out = call_tool(rt, "project_get_state", {"as": "ana"})
    assert out["team"]["changed_by_others"] == [{"by": "persona", "label": out["team"]["changed_by_others"][0]["label"], "parts": ["Izquierda"]}]
    assert "team" not in call_tool(rt, "project_get_state", {"as": "ana"})


def test_only_the_director_or_the_person_plan(rt, crew, run):
    assert crew("ana", "team", ok=False, do="plan", goal="Mío")["code"] == "reserved"
    run("team.plan", goal="Lo dice la persona")
    assert crew("ana", "team", do="status")["goal"] == "Lo dice la persona"
    bad = crew("jefa", "team", ok=False, do="plan", fits=[{"name": "x", "kind": "box", "between": ["Uno"], "at": [0, 0, 0]}])
    assert bad["code"] == "params_invalid" and "to" in bad["message"]
    assert crew("jefa", "team", ok=False, do="plan", fits=[{"name": "x", "kind": "axis", "between": ["Tres"], "at": [0, 0, 0]}])["code"] == "module_not_found"


def test_delivery_comes_back_with_the_reason(rt, crew, box):
    crew("jefa", "team", do="plan", fits=[
        {"name": "Hueco", "kind": "box", "between": ["Dos"], "at": [80, -20, -1], "to": [120, 20, 20]},
        {"name": "Alto común", "kind": "measure", "between": ["Uno", "Dos"], "param": "alto", "value": 8},
        {"name": "Pasador", "kind": "holes", "between": ["Uno"], "points": [[0, 0, 0]], "d": 5}])
    mine = box("ana", "Izquierda")
    assert crew("berta", "team", do="deliver")["problems"][0]["kind"] == "empty"
    out = crew("ana", "team", do="deliver")
    assert out["draft"] and not out["delivered"] and out["problems"] == [{"kind": "fit", "fit": "Pasador", "text": "Encaje «Pasador»: falta el agujero en [0, 0, 0]."}]
    assert status(rt, "uno") == "returned"
    assert crew("jefa", "team", ok=False, do="review", module="Uno", accept=True)["code"] == "not_delivered"
    crew("ana", "forge", do="read", part=mine)
    crew("ana", "forge", do="edit", part=mine, edits=[{"old": "at [0, 0, 0]\n", "new": "at [0, 0, 0]\n  paso = hole d 5 mm on cuerpo.top\n"}])
    assert crew("ana", "team", do="deliver")["delivered"] and status(rt, "uno") == "delivered"
    other = box("berta", "Derecha", 60, translate=[25, 0, 0])
    crew("berta", "forge", do="edit", part=other, params={"alto": 9})
    texts = " ".join(p["text"] for p in crew("berta", "team", do="deliver")["problems"])
    assert "se sale de su hueco" in texts and "«alto» vale 9" in texts and "choca con «Izquierda» (módulo «Uno»)" in texts


def test_accepted_work_is_frozen_until_it_is_returned(rt, crew, box, run):
    mine = box("ana", "Izquierda")
    crew("ana", "team", do="deliver", note="Lista")
    assert crew("jefa", "team", do="status")["messages"][-1]["kind"] == "news"
    assert crew("ana", "team", ok=False, do="review", module="Uno", accept=True)["code"] == "reserved"
    done = crew("jefa", "team", do="review", module="Uno", accept=True)
    assert done["status"] == "accepted" and done["pending_modules"] == ["dos"]
    assert crew("ana", "parts_edit", ok=False, do="color", parts=[mine], color="#ff0000")["code"] == "module_accepted"
    run("parts.set_color", parts=[mine], color="#ff0000")
    assert status(rt, "uno") == "accepted"  # Otro color no obliga a revisarla
    crew("jefa", "team", do="review", module="Uno", accept=False, why="Más estrecha")
    assert "Más estrecha" in crew("ana", "team", do="status")["messages"][-1]["text"]
    crew("ana", "parts_edit", do="rename", part=mine, name="Izquierda 2")
    run("forge.edit", part=mine, params={"ancho": 30})
    assert status(rt, "uno") == "working"


def test_changing_a_piece_after_delivery_reopens_it(rt, crew, box):
    mine = box("ana", "Izquierda")
    crew("ana", "team", do="deliver")
    crew("ana", "forge", do="edit", part=mine, params={"alto": 10})
    assert crew("jefa", "team", ok=False, do="review", module="Uno", accept=True)["code"] == "not_delivered"


def test_the_plan_is_saved_and_never_undone(rt, crew, box, run, tmp_path):
    mine = box("ana", "Izquierda")
    crew("ana", "project_history", do="undo")
    assert set(modules(rt.project.document)) == {"uno", "dos"} and not owners(rt.project.document)
    crew("ana", "project_history", do="redo")
    assert owners(rt.project.document) == {mine: "uno"}
    version = run("versions.save", name="v")["id"]
    crew("jefa", "team", do="plan", goal="Otra meta")
    run("versions.restore", version=version)
    assert rt.project.document.ext["team"]["goal"] == "Otra meta"
    path = run("project.save", path="equipo.a3d")["path"]
    again = Runtime(tmp_path / "otra")
    try:
        again.roots.append(rt.home)
        assert again.bus.execute("project.open", {"path": path}).ok
        assert owners(again.project.document) == {mine: "uno"}
        # Sin nadie en el equipo no estorba: una IA sola trabaja como siempre.
        assert call_tool(again, "parts_edit", {"do": "color", "parts": [mine], "color": "#ff0000"})["ok"]
        assert not again.project.shared
    finally:
        again.close()


def test_pause_tell_and_stop(rt, crew, box, run):
    mine = box("ana", "Izquierda")
    run("team.pause", who="ana")
    assert crew("ana", "parts_edit", ok=False, do="color", parts=[mine], color="#ff0000")["code"] == "paused"
    assert crew("ana", "project_get_state")
    box("berta", "Derecha", translate=[100, 0, 0])
    run("team.tell", to="ana", text="Hazla más baja")
    run("team.pause", who="ana", on=False)
    out = crew("ana", "team", do="wait", seconds=1)
    assert [m["text"] for m in out["messages"]] == ["Hazla más baja"] and not out["paused"]
    run("team.stop")
    for who in ("jefa", "ana", None):
        assert crew(who, "groups", ok=False, do="create", name="x")["code"] == "paused"
    run("parts.set_color", parts=[mine], color="#ff0000")
    run("team.stop", on=False)
    crew("ana", "parts_edit", do="rename", part=mine, name="Sigue")


def test_a_pause_catches_a_change_already_being_calculated(rt, crew, box, run, monkeypatch):
    from agent3d.plugins import forge

    mine = box("ana", "Izquierda")
    real, begun = forge._make, threading.Event()
    monkeypatch.setattr(forge, "_make", lambda *a, **k: (real(*a, **k), begun.set(), time.sleep(0.4))[0])
    out = {}
    worker = threading.Thread(target=lambda: out.update(call_tool(rt, "forge", {"as": "ana", "do": "edit", "part": mine, "params": {"alto": 10}})))
    worker.start()
    begun.wait(10)
    run("team.stop")
    worker.join(10)
    assert out["error"]["code"] == "paused" and "alto = 8 mm" in rt.project.document.ext["forge"]["parts"][mine]["source"]


def test_nobody_waits_for_the_live_physics_of_another(rt, crew, box):
    mine = box("ana", "Izquierda", translate=[0, 0, 40])
    crew("jefa", "motion_live", do="start", draft=True)
    try:
        assert "outdated" not in crew("jefa", "motion_live", do="read")
        crew("ana", "forge", do="edit", part=mine, params={"alto": 10})
        # La prueba de la directora sigue, y dice que es del diseño de antes; no puede volcarlo encima del nuevo
        assert crew("jefa", "motion_live", do="read", seconds=0.1)["outdated"]
        assert crew("jefa", "motion_live", ok=False, do="apply")["code"] == "project_changed"
    finally:
        crew("jefa", "motion_live", do="control", action="stop")


def test_what_is_left_of_a_deleted_part_is_not_someone_elses(rt, crew, box):
    mine, wall = box("ana", "Izquierda"), box("berta", "Pared")
    crew("berta", "parts_delete", parts=[wall])
    assert wall in rt.project.document.ext["forge"]["parts"]  # Queda hasta que alguien guarda un diseño
    crew("ana", "forge", do="edit", part=mine, params={"alto": 10})
    assert wall not in rt.project.document.ext["forge"]["parts"]


def test_names_and_limits(rt, ia):
    assert ia("nadie", "project_get_state", ok=False)["code"] == "team_unknown"
    assert ia(None, "team", ok=False, do="join", name="persona")["code"] == "params_invalid"
    colors = {ia(None, "team", do="join", name=f"IA {i}")["as"] for i in range(3)}
    assert colors == {f"ia-{i}" for i in range(3)}
    assert len({m.color for m in team_of(rt).members.values()}) == 3
    assert ia(None, "team", ok=False, do="join", name="otra")["code"] == "team_full"
    assert ia(None, "team", ok=False, do="join", name="ia-1")["code"] == "name_taken"
    ia(None, "team", do="join", name="IA-1", back=True)
    ia("ia-1", "team", do="leave")
    assert ia(None, "team", do="join", name="jefa", director=True)["director"]
    assert ia(None, "team", ok=False, do="join", name="ia-2", director=True, back=True)["code"] == "director_taken"


def test_batch_carries_the_name(rt, crew):
    out = crew("ana", "batch", steps=[{"tool": "groups", "args": {"do": "create", "name": "g"}}, {"tool": "project_get_state", "args": {}}])
    assert len(out["results"]) == 2
    assert rt.project._undo[-1].by == "ana"


def test_every_tool_takes_a_name():
    for t in definitions("mcp"):
        assert t["inputSchema"]["properties"]["as"] == {"type": "string"}, t["name"]


def simulator():
    sys.path.insert(0, str(REPO / "scripts"))
    try:
        import varias_ia
    finally:
        sys.path.pop(0)
    return varias_ia


def test_two_minds_through_mcp():
    """El camino de Claude y los demás: dos clientes de MCP a la vez en el mismo servidor, cada uno con su nombre."""
    url, stop = simulator().server()
    source = 'forgedown 1\npart "%s" {\n  cuerpo = add box [20, 20, 5] mm at [0, 0, 0]\n}\n'
    seen = {}

    async def mind(name: str) -> None:
        async with streamable_http_client(f"{url}/mcp/") as streams, ClientSession(streams[0], streams[1]) as s:
            await s.initialize()

            async def call(tool, **args):
                out = await s.call_tool(tool, args)
                return out.is_error, json.loads(out.content[0].text)

            assert not (await call("team", do="join", name=name))[0]
            wrong, body = await call("project_file", do="new", discard=True, **{"as": name})
            assert wrong and body["error"]["code"] == "reserved"
            for i in range(4):
                wrong, body = await call("forge", do="create", source=source % f"{name} {i}", **{"as": name})
                assert not wrong, body
                seen.setdefault(name, []).append(body["result"]["part"])
                await anyio.sleep(0.01)
            wrong, body = await call("project_history", do="undo", **{"as": name})
            assert not wrong and body["result"]["undone"] == f"Diseñar «{name} 3»"
            state = (await call("project_get_state", **{"as": name}))[1]["result"]
            assert set(seen[name][:3]) <= {p["id"] for p in state["parts"]}

    async def go() -> None:
        async with anyio.create_task_group() as group:
            group.start_soon(mind, "uno")
            group.start_soon(mind, "dos")

    try:
        anyio.run(go)
    finally:
        stop()


@pytest.mark.parametrize("count", [1, 3])
def test_the_same_robot_with_one_and_with_three(count):
    varias_ia = simulator()
    url, stop = varias_ia.server()
    try:
        out = varias_ia.build(url, count, 0.02, say=lambda _: None)
    finally:
        stop()
    done = out["resultado"]
    assert out["cambios_perdidos"] == 0, out["perdidos"]
    assert done["choques"] == done["choques_al_mover"] == 0 and set(done["modulos"].values()) == {"accepted"}
    assert (len(done["piezas"]), done["juntas"], done["volumen_mm3"]) == (6, 5, 318286.5)
    assert len(out["entregas_devueltas"]) >= 3
    assert out["rechazos"].get("not_yours", 0) == (1 if count == 3 else 0)
    json.dumps(out)



def test_the_name_inside_the_steps_of_a_batch_counts(crew, rt):
    from agent3d.plugins.agent.tools import call_tool

    steps = [{"tool": "groups", "args": {"do": "create", "name": "g", "as": "ana"}}, {"tool": "project_get_state", "args": {"as": "ana"}}]
    assert call_tool(rt, "batch", {"steps": steps})["ok"]
    steps[1]["args"]["as"] = "luis"
    assert call_tool(rt, "batch", {"steps": steps})["error"]["code"] == "params_invalid"
