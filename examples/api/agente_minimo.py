"""Un agente que usa Agent3D por API, sin MCP ni dependencias. Solo Python 3.10 o superior.

    set MODEL_URL=https://.../v1/chat/completions   (cualquier API compatible con Chat Completions)
    set MODEL_NAME=...
    set MODEL_KEY=...
    python agente_minimo.py "Abre la prensa de ejemplo y dime qué piezas no se pueden imprimir en PLA"

Sin MODEL_URL hace una demostración con llamadas fijas, para comprobar la conexión.
"""

import json
import os
import sys
import urllib.request

AGENT3D = os.environ.get("AGENT3D_URL", "http://127.0.0.1:8100") + "/api/x/agent"
sys.stdout.reconfigure(encoding="utf-8")


def http(url, body=None, headers=None):
    data = None if body is None else json.dumps(body).encode()
    request = urllib.request.Request(url, data, {"Content-Type": "application/json", **(headers or {})})
    with urllib.request.urlopen(request, timeout=180) as response:
        return json.load(response)


def call(name, arguments):
    """Ejecuta una herramienta. Nunca lanza por un error de uso: mira `ok` y `error.hint`."""
    return http(f"{AGENT3D}/call", {"name": name, "arguments": arguments})


def ask_user(question):
    return input(f"\n{question} [s/N] ").strip().lower() == "s"


def demo():
    files = call("project_file", {"do": "list_files"})["result"]
    sample = next(f["path"] for f in files if f["name"] == "prensa.a3d")
    opened = call("project_file", {"do": "open", "path": sample})
    print(opened["result"] if opened["ok"] else opened["error"])
    seen = call("agent_look", {"view": "iso", "width": 640, "height": 480})
    print("captura:", seen["result"]["source"], len(seen["images"]), "imagen")
    print("error de ejemplo:", call("view", {"do": "select", "parts": ["no_existe"]})["error"])


def run(task, max_turns=30):
    tools = http(f"{AGENT3D}/tools?format=openai")
    messages = [
        {"role": "system", "content": "Trabajas en Agent3D. Empieza por project_get_state. Comprueba cada cambio con agent_look. "
                                      "Di siempre qué es aproximado y nunca certifiques seguridad."},
        {"role": "user", "content": task},
    ]
    for _ in range(max_turns):
        reply = http(os.environ["MODEL_URL"], {"model": os.environ["MODEL_NAME"], "messages": messages, "tools": tools},
                     {"Authorization": f"Bearer {os.environ.get('MODEL_KEY', '')}"})["choices"][0]["message"]
        messages.append(reply)
        if not reply.get("tool_calls"):
            return reply["content"]
        pictures = []
        for tool in reply["tool_calls"]:
            name, args = tool["function"]["name"], json.loads(tool["function"]["arguments"] or "{}")
            args.pop("confirmed", None)  # El permiso lo da la persona, nunca el modelo
            out = call(name, args)
            if not out["ok"] and out["error"]["code"] == "confirmation_required" and ask_user(out["error"]["message"]):
                out = call(name, {**args, "confirmed": True})
            pictures += out.pop("images", [])
            print("·", name, "bien" if out["ok"] else out["error"]["message"])
            messages.append({"role": "tool", "tool_call_id": tool["id"], "content": json.dumps(out, ensure_ascii=False)})
        if pictures:  # Muchas API solo admiten imágenes en mensajes de usuario
            messages.append({"role": "user", "content": [
                {"type": "image_url", "image_url": {"url": f"data:{p['mime']};base64,{p['data']}"}} for p in pictures]})
    return "Se alcanzó el límite de turnos."


if __name__ == "__main__":
    if os.environ.get("MODEL_URL"):
        print(run(" ".join(sys.argv[1:]) or "Describe el proyecto abierto."))
    else:
        demo()
