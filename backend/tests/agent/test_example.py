"""El agente de ejemplo, entero, contra un servidor de verdad y un modelo fingido compatible con Chat Completions."""

import importlib.util
import json
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer

import uvicorn

from agent3d.api.app import create_app
from agent3d.core.runtime import REPO


def test_the_example_agent_completes_a_task(prensa, run, monkeypatch):
    version = run("versions.save", name="x")["id"]
    turns = [
        [("project_get_state", "{}"), ("view_select", '{"parts": ["no_existe"]}')],
        # Un modelo que se concede el permiso solo: el agente debe quitárselo y preguntar.
        [("versions_delete", json.dumps({"version": version, "confirmed": True}))],
        None,
    ]
    seen = []

    class Model(BaseHTTPRequestHandler):
        def do_POST(self):  # noqa: N802
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            turn = turns[len(seen)]
            seen.append(body)
            message = {"role": "assistant", "content": "Listo." if turn is None else None}
            if turn:
                message["tool_calls"] = [{"id": f"c{i}", "type": "function", "function": {"name": n, "arguments": a}} for i, (n, a) in enumerate(turn)]
            out = json.dumps({"choices": [{"message": message}]}).encode()
            self.send_response(200)
            self.send_header("Content-Length", str(len(out)))
            self.end_headers()
            self.wfile.write(out)

        def log_message(self, *_):
            pass

    model = HTTPServer(("127.0.0.1", 0), Model)
    threading.Thread(target=model.serve_forever, daemon=True).start()
    server = uvicorn.Server(uvicorn.Config(create_app(prensa), port=0, log_level="error"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    try:
        limit = time.time() + 20
        while not server.started and time.time() < limit:
            time.sleep(0.05)
        monkeypatch.setenv("AGENT3D_URL", f"http://127.0.0.1:{server.servers[0].sockets[0].getsockname()[1]}")
        monkeypatch.setenv("MODEL_URL", f"http://127.0.0.1:{model.server_port}/v1/chat/completions")
        monkeypatch.setenv("MODEL_NAME", "fingido")
        monkeypatch.setenv("MODEL_EXTRA", '{"reasoning": {"enabled": true}}')
        spec = importlib.util.spec_from_file_location("agente_minimo", REPO / "examples" / "api" / "agente_minimo.py")
        agent = importlib.util.module_from_spec(spec)
        monkeypatch.setattr("sys.stdout.reconfigure", lambda **_: None, raising=False)
        spec.loader.exec_module(agent)
        asked = []
        monkeypatch.setattr(agent, "ask_user", lambda q: asked.append(q) or False)
        assert agent.run("Prueba") == "Listo."
    finally:
        server.should_exit = True
        thread.join(10)
        model.shutdown()
    answers = [json.loads(m["content"]) for m in seen[-1]["messages"] if m["role"] == "tool"]
    assert answers[0]["ok"] and len(answers[0]["result"]["parts"]) == 14
    assert answers[1]["error"]["code"] == "part_not_found"
    assert answers[2]["error"]["code"] == "confirmation_required" and len(asked) == 1
    assert version in prensa.project.versions
    assert "Agent3D" in seen[0]["messages"][0]["content"] and seen[0]["reasoning"] == {"enabled": True}, "lleva la skill y lo propio del proveedor"
    assert agent.use("leer_guia", '{"ruta": "guides/simulacion.md"}')["ok"]
    assert not agent.use("leer_guia", '{"ruta": "../README.md"}')["ok"], "no sale de la skill"
    assert agent.use("view", "{roto")["error"]["code"] == "arguments_invalid"
