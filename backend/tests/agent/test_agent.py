from __future__ import annotations

import base64
import io
import json
import os
import threading
import time

import anyio
import numpy as np
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from agent3d.api.app import create_app
from agent3d.plugins.agent.tools import (
    BATCH_TEXT,
    _picture,
    agent_specs,
    call_tool,
    definitions,
    tool_schema,
    toolset,
)
from agent3d.plugins.agent.toolset import ALIASES, LIGHT


def skip_without_gl(out):
    """Los servidores de CI de Windows no tienen OpenGL. Fuera de ahí, no poder dibujar es un fallo."""
    if os.environ.get("CI") and not out["ok"] and out["error"]["code"] == "render_failed":
        pytest.skip("sin OpenGL en CI")


def find(node, key):
    if isinstance(node, dict):
        return key in node or any(find(v, key) for v in node.values())
    return isinstance(node, list) and any(find(v, key) for v in node)


@pytest.mark.parametrize("fmt", ["openai", "openai-responses", "anthropic", "gemini", "mcp"])
def test_definitions_are_portable(rt, fmt):
    tools = definitions(fmt)
    assert len(tools) == len(toolset()) > 10
    for t in tools:
        body = t.get("function", t)
        schema = body.get("parameters") or body.get("input_schema") or body.get("inputSchema")
        assert schema["type"] == "object" and "properties" in schema
        assert not find(schema, "$ref") and not find(schema, "prefixItems") and not find(schema, "$defs")
        if fmt == "gemini":
            assert not find(schema, "additionalProperties")
    json.dumps(tools)


@pytest.mark.parametrize(("tool", "do", "meant"), [
    ("parts", "move", 'parts_place(do="move")'), ("save_project", None, 'project_file(do="save")'), ("motion", "start", 'motion_live(do="start")'),
    ("joints", "add", 'joints(do="create")'), ("demo", "play", 'demo(do="press")'), ("parts_edit", "move", 'parts_place(do="move")')])
def test_a_wrong_name_says_the_right_one(prensa, tool, do, meant):
    error = call_tool(prensa, tool, {"do": do} if do else {})["error"]
    assert meant in error["hint"], error


def test_a_guess_is_not_forced(prensa):
    assert "¿Querías" not in call_tool(prensa, "volar", {})["error"]["hint"]
    error = call_tool(prensa, "measure", {"do": "volar"})["error"]
    assert "¿Querías" not in error["hint"] and "«volar»" in error["message"] and "take" in error["hint"]


def test_malformed_calls_answer_instead_of_breaking(prensa):
    assert call_tool(prensa, "demo", {"do": ["open"]})["error"]["code"] == "params_invalid"
    for steps in ([{"tool": "steps", "args": {"do": ["list"]}}], [{"tool": ["steps"]}], [{"tool": "steps", "args": "list"}]):
        assert call_tool(prensa, "batch", {"steps": steps})["error"]["code"] == "params_invalid"


def test_what_does_not_exist_is_named_in_the_hint(prensa):
    error = call_tool(prensa, "fea_study", {"do": "delete", "study": ""})["error"]
    assert error["code"] == "study_not_found"
    error = call_tool(prensa, "demo", {"do": "save_place", "id": "mio", "sheet": {"like": "nada"}})["error"]
    assert "el lugar «nada»" in error["message"] and "workshop" in error["hint"]


def test_call_reports_errors_the_model_can_fix(prensa):
    bad = call_tool(prensa, "view_select", {"parts": ["p_nada"]})
    assert not bad["ok"] and "p_base" in bad["error"]["details"]["known"]
    unknown = call_tool(prensa, "volar", {})
    assert unknown["error"]["code"] == "command_not_found" and "agent_look" in unknown["error"]["details"]["tools"]
    assert call_tool(prensa, "view_select", {"parts": ["p_base"]})["result"]["parts"] == ["p_base"]


def test_look_without_browser(prensa):
    out = call_tool(prensa, "agent_look", {"view": "iso", "width": 480, "height": 360, "highlight": ["p_moving"]})
    skip_without_gl(out)
    assert out["ok"], out
    assert out["result"]["source"] == "server"
    im = np.asarray(Image.open(io.BytesIO(base64.b64decode(out["images"][0]["data"]))).convert("RGB")).astype(int)
    assert im.shape == (360, 480, 3)
    background = im[2, 2]
    covered = (np.abs(im - background).sum(axis=2) > 40)
    assert 0.1 < covered.mean() < 0.8, "la prensa debe ocupar una parte razonable de la imagen"
    assert not covered[:4].any() and not covered[-4:].any(), "la pieza no debe salirse del encuadre"
    blue = (im[..., 2] - im[..., 0] > 60).mean()
    assert blue > 0.01, "la pieza resaltada se ve azul"


def test_look_in_empty_project(rt):
    assert call_tool(rt, "agent_look", {"view": "iso"})["error"]["code"] == "nothing_visible"


def test_checkpoints(prensa, run):
    run("project.checkpoint", name="a")
    run("project.rename", name="Otra")
    run("project.restore", name="a")
    assert prensa.project.document.name == "Prensa de banco"
    run("project.undo")
    assert prensa.project.document.name == "Otra"


def test_waiting_does_not_block_others(prensa, run):
    job = prensa.jobs.start("x", "x", lambda c: time.sleep(1.5))
    seen = []
    th = threading.Thread(target=lambda: seen.append(run("jobs.wait", job=job.id, timeout=5)))
    th.start()
    time.sleep(0.1)
    t = time.monotonic()
    run("project.rename", name="Rápido")
    assert time.monotonic() - t < 0.5
    th.join()
    assert seen[0]["status"] == "done"


def test_cursor_and_viewer_capture(prensa):
    """Un navegador simulado: confirma el cursor y entrega la captura."""
    with TestClient(create_app(prensa)) as c, c.websocket_connect("/api/events") as ws:
        ws.receive_json()
        out = {}
        th = threading.Thread(target=lambda: out.update(c.post("/api/x/agent/call", json={
            "name": "view_select", "arguments": {"parts": ["p_rod"]}}).json()))
        th.start()
        intent = ws.receive_json()
        assert intent["type"] == "agent.intent" and intent["data"]["targets"] == ["p_rod"] and intent["data"]["wait"]
        assert prensa.project.session.selection.parts == [], "la acción espera a que llegue el cursor"
        c.post(f"/api/x/agent/arrived/{intent['data']['id']}?hidden=true")  # única ventana: cuenta
        th.join(5)
        assert out["ok"] and prensa.project.session.selection.parts == ["p_rod"]

        th = threading.Thread(target=lambda: out.update(c.post("/api/x/agent/call", json={"name": "agent_look", "arguments": {}}).json()))
        th.start()
        while (e := ws.receive_json())["type"] != "agent.capture":
            pass
        assert c.post(f"/api/x/agent/captures/{e['data']['id']}", content=b"no soy un png").status_code == 400
        buf = io.BytesIO()
        Image.new("RGB", (64, 48), "red").save(buf, "PNG")
        c.post(f"/api/x/agent/captures/{e['data']['id']}", content=buf.getvalue())
        th.join(8)
        assert out["result"]["source"] == "viewer" and out["images"]
        assert c.get(out["result"]["image"]["url"]).status_code == 200
        assert c.get("/api/x/agent/captures/..%2f..%2fx.png").status_code in (400, 404)


def test_mcp_over_http(prensa, monkeypatch):
    import socket

    import uvicorn
    monkeypatch.setattr("agent3d.plugins.agent.capture.render", lambda doc, store, cam, w, h, hl, cut=None: np.zeros((h, w, 3), np.uint8))
    from mcp.client.session import ClientSession
    from mcp.client.streamable_http import streamable_http_client

    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    server = uvicorn.Server(uvicorn.Config(create_app(prensa), log_level="error"))
    th = threading.Thread(target=lambda: server.run(sockets=[sock]), daemon=True)
    th.start()

    async def go():
        async with streamable_http_client(f"http://127.0.0.1:{sock.getsockname()[1]}/mcp/") as streams:
            async with ClientSession(streams[0], streams[1]) as s:
                await s.initialize()
                tools = (await s.list_tools()).tools
                assert {"project_get_state", "agent_look"} <= {t.name for t in tools}
                r = await s.call_tool("agent_look", {"view": "top", "width": 200, "height": 200})
                assert not r.is_error if hasattr(r, "is_error") else not r.isError
                assert [x.type for x in r.content] == ["text", "image"]

    while not server.started:
        time.sleep(0.05)
    try:
        anyio.run(go)
    finally:
        server.should_exit = True
        th.join(5)


def test_a_finished_job_answers_like_the_tool_that_started_it(rt, run, prensa):
    first = call_tool(rt, "verify_run", {}, wait=0)
    assert first["ok"] and first["result"] is None and first["job"]["id"]
    done = call_tool(rt, "jobs_wait", {"job": first["job"]["id"], "timeout": 60})
    assert done["ok"] and "findings" in done["result"]
    bad = call_tool(rt, "fits_check", {"parts": ["p_base"]}, wait=0)
    lost = call_tool(rt, "jobs_wait", {"job": bad["job"]["id"], "timeout": 60}) if bad["ok"] else bad
    assert not lost["ok"] and lost["error"]["code"] == "params_invalid"


def test_a_picture_without_browser_says_what_is_missing(rt, prensa):
    out = call_tool(rt, "agent_look", {"width": 200, "height": 160})
    skip_without_gl(out)
    assert out["result"]["source"] == "server" and "cables" in out["result"]["note"]


def test_heavy_pictures_fit_in_a_message(tmp_path):
    path = tmp_path / "ruido.png"
    Image.fromarray(np.random.default_rng(1).integers(0, 255, (1024, 1400, 3), "uint8")).save(path)
    out = _picture(path)
    assert path.stat().st_size > 1_000_000 and out["mime"] == "image/jpeg" and len(out["data"]) < 1_000_000
    Image.open(io.BytesIO(base64.b64decode(out["data"]))).verify()


def test_drawing_survives_a_broken_graphics_context(prensa, monkeypatch):
    """Un contexto de OpenGL roto dejaba a la IA sin imágenes hasta reiniciar: ahora dibuja en un proceso aparte."""
    from agent3d.plugins.agent import render

    tries = []

    def broken(*_):
        tries.append(1)
        raise RuntimeError("Default framebuffer is not complete, error 0x0")

    monkeypatch.setattr(render, "_broken", False)
    normal = call_tool(prensa, "agent_look", {"view": "iso", "width": 320, "height": 240})
    skip_without_gl(normal)
    monkeypatch.setattr(render, "draw", broken)
    for _ in range(2):
        out = call_tool(prensa, "agent_look", {"view": "iso", "width": 320, "height": 240})
        assert out["ok"], out
        assert out["images"][0]["data"] == normal["images"][0]["data"]
    assert len(tries) == 1


def test_two_windows_answering_at_once_leave_one_whole_picture(prensa):
    import io
    import threading
    from concurrent.futures import ThreadPoolExecutor

    from PIL import Image

    from agent3d.plugins.agent import capture

    raws = []
    for seed in range(8):
        out = io.BytesIO()
        Image.effect_noise((900, 700), 90 + seed).convert("RGB").save(out, "PNG")
        raws.append(out.getvalue())
    cid = "cap_0123456789"
    done = capture._pending[cid] = threading.Event()
    try:
        with ThreadPoolExecutor(8) as pool:
            jobs = [pool.submit(capture.store_image, prensa, cid, raw) for raw in raws]
            assert done.wait(20)
            first = capture.image_path(prensa, cid).read_bytes()
            capture._pending.pop(cid)
            assert [j.result() for j in jobs] == [None] * 8
    finally:
        capture._pending.pop(cid, None)
    Image.open(io.BytesIO(first)).load()
    folder = capture.image_path(prensa, cid).parent
    assert capture.image_path(prensa, cid).read_bytes() == first and not list(folder.glob("*.tmp"))


def test_few_tools_cover_every_command(prensa):
    """La IA ve pocas herramientas, pero no pierde ningún comando."""
    tools = definitions("mcp")
    assert len(tools) <= 55
    reachable = {s.name for t in toolset() for s in t["specs"]}
    assert reachable == {s.name for s in agent_specs()}
    assert not set(ALIASES) - reachable, "un grupo nombra un comando que no existe"
    assert len(json.dumps(tools, ensure_ascii=False)) < 165_000, "con holgura bajo 180 000: se manda entera en cada conversación"


def test_the_rare_tools_keep_every_field_and_explain_them_when_asked(prensa):
    """Van sin explicaciones en la lista, pero no pierden ninguna opción ni ningún campo."""
    listed = {t["name"]: t for t in toolset()}
    for name in LIGHT:
        shown, fields = listed[name]["schema"]["properties"], set()
        for spec in listed[name]["specs"]:
            fields |= set(tool_schema(spec)["properties"])
        assert fields <= set(shown), name
        assert not any("description" in v for k, v in shown.items() if k not in ("of", "look", "confirmed")), name
        assert 'do="help"' in listed[name]["text"]
    told = call_tool(prensa, "cnc", {"do": "help", "of": "laser"})["result"]["help"]["laser"]["params"]
    assert all(v.get("description") for k, v in told.items() if k in ("file", "kerf"))


def test_a_grouped_tool_runs_its_command(prensa):
    assert call_tool(prensa, "view", {"do": "select", "parts": ["p_base"]})["result"]["parts"] == ["p_base"]
    lost = call_tool(prensa, "view", {"parts": ["p_base"]})
    assert lost["error"]["code"] == "params_invalid" and "select" in lost["error"]["details"]["do"]
    wrong = call_tool(prensa, "view", {"do": "select", "volumen": 1})
    assert 'do="help", of="select"' in wrong["error"]["hint"]
    assert "parts" in wrong["error"]["hint"] and "/api/" not in wrong["error"]["hint"], "dice los campos que hay, no una dirección que la IA no ve"
    explained = call_tool(prensa, "view", {"do": "help", "of": "set"})["result"]["help"]
    assert list(explained) == ["set"] and "explode" in explained["set"]["params"]


def test_batch_runs_steps_in_order_and_chains_results(prensa):
    out = call_tool(prensa, "batch", {"steps": [
        {"tool": "view", "args": {"do": "select", "parts": ["p_base"]}},
        {"tool": "parts_inspect", "args": {"parts": "$1.parts"}},
    ]})
    assert out["ok"], out
    assert len(out["result"]["results"]) == 2
    broken = call_tool(prensa, "batch", {"steps": [
        {"tool": "view", "args": {"do": "select", "parts": ["p_rod"]}},
        {"tool": "view", "args": {"do": "select", "parts": ["p_nada"]}},
        {"tool": "view", "args": {"do": "select", "parts": ["p_base"]}},
    ]})
    assert not broken["ok"] and broken["error"]["details"]["step"] == 2
    assert prensa.project.session.selection.parts == ["p_rod"], "se detiene en el primer error"


def test_batch_never_grants_permission(prensa):
    out = call_tool(prensa, "batch", {"steps": [{"tool": "versions", "args": {"do": "delete", "version": "v", "confirmed": True}}]})
    assert not out["ok"] and "no puede ir dentro" in out["error"]["message"]


def test_look_returns_the_picture_with_the_change(prensa):
    out = call_tool(prensa, "parts_edit", {"do": "color", "parts": ["p_base"], "color": "#ff0000", "look": True})
    skip_without_gl(call_tool(prensa, "agent_look", {}))
    assert out["ok"] and out["images"]


def test_help_works_on_tools_without_do(prensa):
    out = call_tool(prensa, "fea_solve", {"do": "help"})
    assert out["ok"] and "quality" in out["result"]["help"]["params"]


def test_metal_parts_are_flagged_before_printing(prensa):
    out = call_tool(prensa, "print_prepare", {"do": "parts"})["result"]
    flagged = {p["id"] for p in out["not_printable_material"]}
    assert "p_rod" in flagged and 'guide(do="assign")' in out["advice"]


def test_the_rules_of_a_check_are_in_its_description(prensa):
    tool = next(t for t in definitions("mcp") if t["name"] == "checks")
    text = tool["inputSchema"]["properties"]["rule"]["description"]
    assert all(f'kind: "{k}"' in text for k in ("clearance", "no_clash", "wall", "mass", "size", "strength")) and "min_mm*" in text


def test_the_batch_example_really_runs(prensa):
    """El ejemplo que lee la IA, con ids de verdad: si un comando cambia lo que devuelve, esto falla."""
    raw = json.loads(BATCH_TEXT[BATCH_TEXT.index('{"steps"'):])
    face = next(f.id for f in prensa.project.document.geometries[prensa.project.document.parts["p_moving"].geometry].faces if f.kind == "plane")
    text = json.dumps(raw["steps"][:-1]).replace("p_1a2b3c4d", "p_moving").replace("f_9c8b7a6d", face)
    out = call_tool(prensa, "batch", {"steps": json.loads(text)})
    assert out["ok"], out
    assert raw["steps"][-1]["args"]["study"] == raw["steps"][1]["args"]["study"]


def test_batch_accepts_steps_written_as_text(prensa):
    """Un modelo real mandó la lista como texto JSON: se entiende igual, y lo ilegible se dice."""
    assert call_tool(prensa, "batch", {"steps": '[{"tool": "view", "args": {"do": "select", "parts": ["p_rod"]}}]'})["ok"]
    assert prensa.project.session.selection.parts == ["p_rod"]
    assert call_tool(prensa, "batch", {"steps": "[{roto"})["error"]["code"] == "params_invalid"


def test_a_study_is_duplicated_with_its_name(prensa):
    first = call_tool(prensa, "fea_study", {"do": "create", "part": "p_moving"})["result"]["id"]
    assert call_tool(prensa, "fea_study", {"do": "duplicate", "study": first, "name": "En PLA"})["result"]["name"] == "En PLA"
    assert call_tool(prensa, "fea_study", {"do": "duplicate", "study": first})["result"]["name"] not in ("", "En PLA")


def test_broken_batch_text_says_where(prensa):
    out = call_tool(prensa, "batch", {"steps": '[{"tool": "view", "args": {"do": "select"}}}'})
    assert not out["ok"] and "carácter" in out["error"]["message"]


def test_arguments_wrapped_in_args_are_understood(prensa):
    """Un modelo real copió la forma de `batch` en una llamada suelta."""
    assert call_tool(prensa, "view", {"args": {"do": "select", "parts": ["p_rod"]}})["ok"]
    assert prensa.project.session.selection.parts == ["p_rod"]


def test_the_first_look_at_something_new_is_never_an_empty_grid(rt, run):
    """Una pieza de 4 mm lejos de donde mira la cámara: se encuadra sola y se dice."""
    run("forge.create", source='forgedown 1\npart "Chica" {\n  c = add box [4, 4, 4] mm at [4900, 0, 0] mm\n}')
    out = call_tool(rt, "agent_look", {"width": 200, "height": 160})
    skip_without_gl(out)
    assert "reframed" in json.dumps(out["result"], ensure_ascii=False), out


def test_without_a_browser_the_image_shows_the_cut(rt, run):
    """Una esfera naranja escondida en una caja: solo se ve cortando."""
    from agent3d.plugins.agent import capture

    run("forge.create", source='forgedown 1\nassembly "X" {\n  piece caja "Caja" {\n    color "#2060a0"\n    c = add box [40, 40, 40] at [0, 0, 0]\n    q = cut sphere d 30 mm at [0, 0, 20]\n  }\n'
        '  piece bola "Bola" {\n    color "#ff8000"\n    s = add sphere d 20 mm at [0, 0, 20]\n  }\n  place caja at [0, 0, 0]\n  place bola at [0, 0, 0]\n}')

    def orange() -> int:
        res = rt.bus.execute("agent.look", {"camera": {"position": [120, 0, 20], "target": [0, 0, 20], "fov": 30}, "width": 320, "height": 240})
        if os.environ.get("CI") and not res.ok and res.error["code"] == "render_failed":
            pytest.skip("sin OpenGL en CI")
        assert res.ok, res.error
        shot = res.result
        with Image.open(capture.image_path(rt, shot["image"]["id"])) as im:
            rgb = np.asarray(im.convert("RGB")).astype(int)
        return int(((rgb[..., 0] > 120) & (rgb[..., 2] < 80)).sum())

    assert orange() == 0
    run("view.section", axis="x", offset=0)
    assert orange() > 1000
    run("view.section", axis="x", offset=0, flip=True)
    assert orange() == 0, "por detrás la caja la tapa"
