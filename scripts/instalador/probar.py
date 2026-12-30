"""Usa un Agent3D recién instalado como lo haría una IA y se para en lo primero que falle. Lo llama probar.ps1 con el Python del propio instalador.

    python.exe -I probar.py http://127.0.0.1:8100/ CARPETA_DE_LOS_EJEMPLOS [antes|despues] [--con-descargas]"""

from __future__ import annotations

import json
import sys
import time
import urllib.request
from pathlib import Path

URL, EXAMPLES, STAGE = sys.argv[1], Path(sys.argv[2]), sys.argv[3]
DOWNLOADS = "--con-descargas" in sys.argv
BLOCK = """forgedown 1
part "Bloque" {
  material pla
  cuerpo = add box [60, 20, 10] mm at [0, 0, 0]
  paso = hole M5 on cuerpo.top
}"""


def get(path: str, body: dict | None = None, wait: float = 300) -> bytes:
    ask = urllib.request.Request(URL + path, None if body is None else json.dumps(body).encode(), {"Content-Type": "application/json"})
    with urllib.request.urlopen(ask, timeout=wait) as reply:
        return reply.read()


def do(command: str, /, *, wait: float = 600, **params: object) -> dict:
    """Ejecuta un comando y, si es un cálculo largo, espera a que acabe."""
    out = json.loads(get(f"api/commands/{command}", {"params": params, "actor": "agent", "confirmed": True}))
    if not out["ok"]:
        raise SystemExit(f"FALLA {command}: {json.dumps(out['error'], ensure_ascii=False)}")
    job, end = out.get("job"), time.monotonic() + wait
    while job and job["status"] in ("queued", "running"):
        if time.monotonic() > end:
            raise SystemExit(f"FALLA {command}: no acabó en {wait:.0f} s")
        job = json.loads(get("api/commands/jobs.wait", {"params": {"job": job["id"], "timeout": 20}, "actor": "agent"}))["result"]
    if job and job["status"] != "done":
        raise SystemExit(f"FALLA {command}: {json.dumps(job, ensure_ascii=False)[:1500]}")
    return (job or out).get("result") or {}


def step(text: str, work) -> object:
    began = time.monotonic()
    out = work()
    print(f"  bien  {text} ({time.monotonic() - began:.1f} s)", flush=True)
    return out


def check(good: object, text: str) -> None:
    if not good:
        raise SystemExit(f"FALLA {text}")


def page() -> None:
    html = get("").decode()
    names = [x.split('"')[0] for x in html.split('src="')[1:] + html.split('href="')[1:]]
    files = [n for n in names if "assets/" in n]
    check(files, "la página no nombra sus archivos")
    for name in files:
        check(len(get(name.lstrip("./"))) > 100, f"la página pide {name} y llega vacío")


def health() -> None:
    said = json.loads(get("api/health"))
    check(said["ok"], f"hay partes que no cargan: {said['plugin_errors']}")


def strength() -> None:
    state = json.loads(get("api/state"))["document"]
    part = next(p for p in state["parts"].values() if p["name"] == "Bloque")
    faces = state["geometries"][part["geometry"]]["faces"]
    ends = sorted((f for f in faces if f["kind"] == "plane"), key=lambda f: f["center"][0])
    do("fea.create_study", part=part["id"])
    do("fea.set_fixture", faces=[ends[0]["id"]])
    do("fea.set_load", faces=[ends[-1]["id"]], kind="force", value=50, direction="-z")
    out = do("fea.solve")
    check("max" in json.dumps(out), f"el cálculo de resistencia no trae resultado: {str(out)[:300]}")


def main() -> None:
    step("cargan todas las partes", health)
    step("la página y sus archivos", page)
    if STAGE == "despues":
        step("se abre el proyecto guardado antes de actualizar", lambda: do("project.open", path="prueba-instalador.a3d", discard=True))
        return
    step("abrir la prensa", lambda: do("project.open", path=str(EXAMPLES / "prensa/prensa.a3d"), discard=True))
    step("física", lambda: do("motion.simulate", duration=1))
    step("choques entre piezas", lambda: do("parts.check_collisions"))
    step("proyecto nuevo", lambda: do("project.new", name="Prueba", discard=True))
    step("diseñar una pieza exacta", lambda: do("forge.create", source=BLOCK))
    step("esculpir", lambda: do("forge.create", source=(EXAMPLES / "forgedown/empunadura.forge").read_text("utf-8")))
    step("exportar para imprimir", lambda: do("export.model", format="3mf"))
    step("guardar", lambda: do("project.save", path="prueba-instalador.a3d", overwrite=True))
    if DOWNLOADS:
        step("bajar lo que hace falta la primera vez", lambda: do("basics.install", wait=1500))
        step("resistencia, con Gmsh y CalculiX bajados", strength)
        step("abrir el circuito de ejemplo", lambda: do("project.open", path=str(EXAMPLES / "electronica-servo/electronica-servo.a3d"), discard=True))
        step("bajar el compilador de la placa", lambda: do("firmware.install_tools", wait=1500))  # Abrir un proyecto no lo baja solo
        step("compilar el programa de la placa", lambda: do("firmware.compile", wait=1500))
        step("encender el circuito", lambda: do("electronics.start"))
        step("leer el circuito", lambda: do("electronics.read", seconds=2))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
