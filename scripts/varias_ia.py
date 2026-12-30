"""Varias IA de mentira diseñando el mismo robot a la vez, por el camino real de una IA (/api/x/agent/call).

No llama a ningún modelo: cada una sigue un guion con pausas al azar (semilla fija) y errores a propósito. Sirve para ver la
isla «Equipo» y para medir el sistema: esperas, choques, cambios perdidos. No dice nada de lo que harían o costarían modelos reales.

    python scripts/varias_ia.py demo  --url http://127.0.0.1:8150            # tres IA, para mirar la ventana
    python scripts/varias_ia.py demo  --url … --ias 1                        # la misma pieza, una sola
    python scripts/varias_ia.py medir                                        # arranca su propio servidor y compara una con tres

`demo` abre un proyecto nuevo en ese servidor: si el que hay tiene cambios sin guardar, se niega.
"""

from __future__ import annotations

import argparse
import json
import random
import statistics
import sys
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

import httpx

# --- El robot, en coordenadas del mundo -------------------------------------------------------------

BASE = '''forgedown 1
part "Placa base" {{
  material pla
  color "#8d99a3"
  param tornillo = {screw} mm in 3..5 "Paso del tornillo"
  param grueso = 10 mm in 8..14 "Grueso"
  placa = add box [160, 140, grueso] mm at [0, 0, 0]
  hombro = cut cylinder d 20.4 mm h 30 mm at [0, -30, -5] mm
  fijacion = cut cylinder d tornillo h 30 mm at [{holes}] mm{feet}
}}
'''
FEET = "\n  pies = add cylinder d 14 mm h 12 mm at [[-68, -58, -12], [68, -58, -12], [-68, 58, -12], [68, 58, -12]] mm"
HOLES = [(-35, 25), (35, 25), (-35, 55), (35, 55)]
ARM = '''forgedown 1
assembly "Brazo" {{
  material pla
  param eje = {shaft} mm in 15..25 "Eje del hombro"
  param largo = {long} mm in 60..120 "Largo del eslabón"
  piece pivote "Pivote" {{
    color "#c9a25b"
    eje_hombro = add cylinder d eje h 10 mm at [0, 0, 0]
    disco = add cylinder d 50 mm h 8 mm at [0, 0, 10] mm
    torre = add box [20, 24, 40] mm at [0, 0, 18] mm
    paso = cut cylinder d 8.4 mm h 30 mm at [-15, 0, 48] mm dir x
  }}
  piece eslabon "Eslabón" {{
    color "#c9a25b"
    barra = add box [8, 24, largo] mm at [14.5, 0, 40] mm
    giro = cut cylinder d 8.4 mm h 12 mm at [8, 0, 48] mm dir x
  }}
  piece pasador "Pasador" {{
    color "#5d666d"
    cuerpo = add cylinder d 8 mm h 30 mm at [-10.5, 0, 48] mm dir x
  }}
  place pivote at [0, -30, 0] mm
  place eslabon at [0, -30, 0] mm
  place pasador at [0, -30, 0] mm
  joint codo = revolute pivote eslabon axis x at [0, -30, 48] mm limits -60 deg to 60 deg
  joint clavado = fixed pivote pasador
}}
'''
CASE = '''forgedown 1
assembly "Electrónica" {{
  material pla
  param tornillo = 3.4 mm in 3..5 "Paso del tornillo"
  param ancho = {wide} mm in 60..120 "Ancho"
  piece caja "Caja" {{
    color "#6f8f86"
    cuerpo = add box [ancho, 44, 25] mm at [0, 0, 0]
    hueco = cut box [ancho - 6 mm, 38 mm, 23 mm] at [0, 0, 2] mm
    fijacion = cut cylinder d tornillo h 6 mm at [[-35, -15, -2], [35, -15, -2], [-35, 15, -2], [35, 15, -2]] mm
  }}
  piece tapa "Tapa" {{
    color "#6f8f86"
    losa = add box [ancho, 44, 3] mm at [0, 0, 0]
  }}
  place caja at [0, 40, 10] mm
  place tapa at [0, 40, 35] mm
  joint cierre = fixed caja tapa
}}
'''
MODULES = [("Base", "Placa con patas. Sujeta el brazo por el hombro y la caja por cuatro tornillos."),
           ("Brazo", "Pivote en el hombro y un eslabón con codo de ±60°."),
           ("Electrónica", "Caja con tapa para la placa, detrás del brazo y sin salirse de su hueco.")]
FITS = [{"name": "Eje del hombro", "kind": "axis", "between": ["Base", "Brazo"], "at": [0, -30, 0], "d": 20},
        {"name": "Tornillos de la caja", "kind": "holes", "between": ["Base", "Electrónica"], "points": [[x, y, 10] for x, y in HOLES], "d": 3},
        {"name": "Paso de tornillo", "kind": "measure", "between": ["Base", "Electrónica"], "param": "tornillo", "value": 3.4},
        {"name": "Hueco de la caja", "kind": "box", "between": ["Electrónica"], "at": [-45, 15, 9.9], "to": [45, 65, 45]}]


def base(holes: list[tuple[int, int]] = HOLES, feet: bool = True, screw: float = 3.4) -> str:
    return BASE.format(screw=screw, holes=", ".join(f"[{x}, {y}, -5]" for x, y in holes), feet=FEET if feet else "")


# --- Una IA de mentira -------------------------------------------------------------------------------


class Refused(Exception):
    def __init__(self, error: dict[str, Any]) -> None:
        super().__init__(f"{error['code']}: {error['message']}")
        self.error = error


@dataclass
class Log:
    """Lo que pasó, para poder comprobarlo después."""

    calls: list[tuple[str, str, float]] = field(default_factory=list)  # (quién, herramienta, segundos)
    refused: dict[str, int] = field(default_factory=dict)
    returned: list[str] = field(default_factory=list)  # Motivos de las entregas devueltas
    wants: dict[tuple[str, str], Any] = field(default_factory=dict)  # (pieza, qué) → valor que el servidor aceptó el último
    lock: threading.Lock = field(default_factory=threading.Lock)


class Fake:
    def __init__(self, url: str, name: str | None, log: Log, pause: float, seed: int, say: Callable[[str], None]) -> None:
        self.http = httpx.Client(base_url=url, timeout=180)
        self.name, self.log, self.pause, self.say = name, log, pause, say
        self.rng = random.Random(f"{name}{seed}")

    def think(self, more: float = 1.0) -> None:
        """Lo que tardaría un modelo en contestar. Es inventado."""
        time.sleep(self.pause * more * self.rng.uniform(0.6, 1.4))

    def raw(self, tool: str, **args: Any) -> dict[str, Any]:
        begun = time.perf_counter()
        body = {"name": tool, "arguments": {**args, **({"as": self.name} if self.name else {})}, "wait": 90}
        out = self.http.post("/api/x/agent/call", json=body).raise_for_status().json()
        with self.log.lock:
            self.log.calls.append((self.name or "ia", f"{tool}.{args.get('do', '')}".rstrip("."), time.perf_counter() - begun))
            if not out["ok"]:
                self.log.refused[out["error"]["code"]] = self.log.refused.get(out["error"]["code"], 0) + 1
        return out

    def do(self, tool: str, **args: Any) -> Any:
        """La persona puede pausar en cualquier momento: se espera y se repite."""
        while True:
            out = self.raw(tool, **args)
            if out["ok"]:
                return out["result"]
            if out["error"]["code"] != "paused":
                raise Refused(out["error"])
            self.raw("team", do="wait", seconds=20)

    def doing(self, text: str, module: str | None = None) -> None:
        self.raw("team", do="status", doing=text, **({"module": module} if module else {}))
        self.say(f"{self.name or 'ia':>12} · {text}")

    def want(self, pid: str, what: str, value: Any) -> None:
        with self.log.lock:
            self.log.wants[pid, what] = value

    def edit(self, pid: str, source: str) -> Any:
        """Lee y cambia; si otro se adelantó, vuelve a leer."""
        for _ in range(6):
            self.do("forge", do="read", part=pid)
            try:
                out = self.do("forge", do="edit", part=pid, source=source)
            except Refused as exc:
                if exc.error["code"] != "changed_meanwhile":
                    raise
                continue
            self.want(pid, "source", source)
            return out
        raise RuntimeError("no hubo forma de guardar el diseño")

    def deliver(self, module: str, note: str) -> bool:
        while True:
            out = self.raw("team", do="deliver", module=module, note=note)
            if out["ok"]:
                break
            if out["error"]["code"] == "paused":
                self.raw("team", do="wait", seconds=20)
            elif out["error"]["code"] != "changed_meanwhile":
                raise Refused(out["error"])
        result = out["result"]
        if not result["delivered"]:
            with self.log.lock:
                self.log.returned += [p["text"] for p in result["problems"]]
            self.say(f"{self.name or 'ia':>12} · devuelto: {result['problems'][0]['text']}")
        return bool(result["delivered"])


def expect(code: str, fn: Callable[[], Any]) -> None:
    """Un error a propósito: tiene que rechazarse, y por ese motivo."""
    try:
        fn()
    except Refused as exc:
        if exc.error["code"] != code:
            raise
        return
    raise AssertionError(f"tenía que rechazarse con {code}")


# --- Lo que hace cada una ----------------------------------------------------------------------------


def make_base(ai: Fake, shared: dict[str, str], ready: threading.Event) -> None:
    ai.doing("Dibuja la placa", "Base")
    ai.think()
    pid = ai.do("forge", do="create", source=base(HOLES[:3], feet=False))["part"]
    ai.want(pid, "source", base(HOLES[:3], feet=False))
    shared["base"] = pid
    ready.set()
    ai.think()
    ai.deliver("Base", "Primera versión")  # Falta un taladro: tiene que volver
    ai.doing("Añade el taladro que falta")
    ai.think()
    ai.edit(pid, base(HOLES, feet=False))
    ai.think()
    ai.doing("Pone las patas")
    ai.edit(pid, base())
    ai.think()
    ai.do("parts_edit", do="density", parts=[pid], density=1270)
    ai.want(pid, "density", 1270)
    ai.deliver("Base", "Placa con patas y taladros")


def make_arm(ai: Fake, shared: dict[str, str], ready: threading.Event) -> None:
    ai.doing("Estudia el hombro", "Brazo")
    ai.think()
    source = ARM.format(shaft=22, long=80)
    ids = {p["piece"]: p["part"] for p in ai.do("forge", do="create", source=source)["pieces"]}
    ai.want(ids["pivote"], "source", source)
    ready.wait(60)
    if ai.name and ai.name != "sola":  # Quiere mover la placa, que no es suya: se le niega y lo pide
        expect("not_yours", lambda: ai.do("parts_place", do="move", parts=[shared["base"]], translate=[0, 0, 5]))
        ai.do("team", do="ask", part=shared["base"], text="¿El hombro admite un eje de 22?")
    ai.think()
    ai.doing("Une el brazo a la base")
    ai.do("joints", do="create", name="hombro", type="revolute", parent=shared["base"], child=ids["pivote"], origin=[0, -30, 0], axis=[0, 0, 1], limits={"lower": -150, "upper": 150})
    ai.think()
    ai.deliver("Brazo", "Eje de 22")  # No es el diámetro acordado: tiene que volver
    ai.doing("Corrige el eje del hombro")
    ai.think()
    source = ARM.format(shaft=20, long=80)
    ai.edit(ids["pivote"], source)
    ai.think()
    ai.doing("Alarga el eslabón")
    source = ARM.format(shaft=20, long=90)
    ai.edit(ids["eslabon"], source)
    ai.want(ids["pivote"], "source", source)
    for k in range(3):
        ai.think(0.4)
        ai.do("joints", do="set_value", joint=joint_of(ai, ids["eslabon"]), value=[25, -25, 0][k])
    ai.think()
    ai.deliver("Brazo", "Eje de 20 y eslabón de 90")


def joint_of(ai: Fake, child: str) -> str:
    return next(j["id"] for j in ai.do("project_get_state", include=["joints"])["joints"] if j["child"] == child)


def make_case(ai: Fake, shared: dict[str, str], ready: threading.Event) -> None:
    ai.doing("Mide el hueco", "Electrónica")
    ai.think(1.3)
    source = CASE.format(wide=100)
    ids = {p["piece"]: p["part"] for p in ai.do("forge", do="create", source=source)["pieces"]}
    ai.want(ids["caja"], "source", source)
    ready.wait(60)
    ai.think()
    ai.do("joints", do="create", name="caja a la base", type="fixed", parent=shared["base"], child=ids["caja"], origin=[0, 40, 10])
    ai.think()
    ai.deliver("Electrónica", "Caja de 100")  # Se sale de su hueco: tiene que volver
    ai.doing("Estrecha la caja")
    ai.think()
    source = CASE.format(wide=84)
    ai.edit(ids["caja"], source)
    ai.think()
    ai.do("parts_edit", do="rename", part=ids["tapa"], name="Tapa de la electrónica")
    ai.want(ids["tapa"], "name", "Tapa de la electrónica")
    ai.think()
    ai.deliver("Electrónica", "Caja de 84 con tapa")


WORK = {"Base": make_base, "Brazo": make_arm, "Electrónica": make_case}


def judge(ai: Fake, modules: list[str]) -> None:
    """La directora contesta, acepta lo que pasa la revisión y espera a que esté todo."""
    end = time.monotonic() + 600
    while time.monotonic() < end:
        now = ai.do("team", do="status")
        for m in now["messages"]:
            if m["kind"] == "ask":
                ai.think(0.5)
                ai.do("team", do="answer", message=m["id"], text="No: el encaje dice 20. Cambia tu eje.")
        states = {m["name"]: m["status"] for m in now["modules"] if m["name"] in modules}
        if not states:
            raise RuntimeError("alguien abrió otro proyecto y ya no hay reparto")
        for name, status in states.items():
            if status == "delivered":
                ai.doing(f"Revisa «{name}»")
                ai.think()
                try:
                    ai.do("team", do="review", module=name, accept=True)
                except Refused as exc:
                    if exc.error["code"] not in ("changed_meanwhile", "not_delivered"):
                        raise
        if all(s == "accepted" for s in states.values()):
            ai.doing("Todo aceptado")
            return
        # La suya pudo volver por un choque que arregló la vecina: la entrega otra vez cuando las demás ya están.
        if ai.name == "directora" and states["Base"] == "returned" and all(s == "accepted" for n, s in states.items() if n != "Base"):
            ai.doing("Entrega otra vez la base")
            ai.think()
            ai.deliver("Base", "La vecina ya no choca")
            continue
        if any(s == "delivered" for s in states.values()):
            continue
        ai.do("team", do="wait", seconds=5)
    raise RuntimeError("no se terminó a tiempo")


def build(url: str, count: int, pause: float, seed: int = 7, say: Callable[[str], None] = print, person: bool = True) -> dict[str, Any]:
    """Construye el robot con una IA o con tres y devuelve las medidas."""
    log, shared, ready, errors = Log(), {}, threading.Event(), []
    boss = Fake(url, "sola" if count == 1 else "directora", log, pause, seed, say)
    boss.do("team", do="join", name=boss.name, director=True, back=True)
    boss.do("project_file", do="new", name="Robot de prueba")
    names = {"Base": boss.name, "Brazo": boss.name if count == 1 else "brazo", "Electrónica": boss.name if count == 1 else "electronica"}
    begun = time.perf_counter()
    boss.doing("Reparte el trabajo")
    boss.think()
    boss.do("team", do="plan", goal="Un robot de mesa: base, brazo y electrónica.", modules=[{"name": n, "brief": b, "who": names[n]} for n, b in MODULES], fits=FITS)
    done = threading.Event()

    def guarded(fn: Callable[[], None]) -> Callable[[], None]:
        def run() -> None:
            try:
                fn()
            except BaseException as exc:  # noqa: BLE001 - se cuenta fuera del hilo
                errors.append(exc)
                ready.set()
        return run

    def helper(module: str) -> None:
        ai = Fake(url, names[module], log, pause, seed, say)
        ai.think(0.5)
        ai.do("team", do="join", name=names[module], module=module, back=True)
        WORK[module](ai, shared, ready)
        while not done.is_set():
            ai.raw("team", do="wait", seconds=2)

    def onlooker() -> None:
        """La persona, a la vez: gira la cámara, oculta y enseña, y cambia un color que nadie más toca."""
        rng, web = random.Random(seed), httpx.Client(base_url=url, timeout=60)
        ready.wait(60)
        while not done.is_set():
            time.sleep(max(pause, 0.05) * rng.uniform(0.5, 1.5))
            color = f"#{rng.randrange(1 << 24):06x}"
            out = web.post("/api/commands/parts.set_color", json={"params": {"parts": [shared["base"]], "color": color}}).json()
            if out["ok"]:
                with log.lock:
                    log.wants[shared["base"], "color"] = color

    threads = [threading.Thread(target=guarded(onlooker), daemon=True)] if person else []
    if count > 1:
        threads += [threading.Thread(target=guarded(lambda m=m: helper(m)), daemon=True) for m in ("Brazo", "Electrónica")]
    for t in threads:
        t.start()
    try:
        make_base(boss, shared, ready)
        if count == 1:
            make_arm(boss, shared, ready)
            make_case(boss, shared, ready)
        judge(boss, list(WORK))
    finally:
        done.set()
        for t in threads:
            t.join(60)
    total = time.perf_counter() - begun
    if errors:
        raise errors[0]
    return {"ias": count, "pausa_s": pause, "tiempo_s": round(total, 2), **measure(url, log)}


def text_of(doc: dict[str, Any], pid: str) -> str:
    """El texto del diseño de una pieza. El de un conjunto se guarda una vez para todas."""
    forge = doc["ext"]["forge"]
    mine = forge["parts"][pid]
    return mine["source"] if "source" in mine else forge["sets"][mine["set"]]["source"]


def measure(url: str, log: Log) -> dict[str, Any]:
    """Mira el resultado con ojos nuevos: ¿está todo lo que se aceptó? ¿choca algo?"""
    web = httpx.Client(base_url=url, timeout=180)
    doc = web.get("/api/state").json()["document"]
    lost = []
    for (pid, what), value in log.wants.items():
        part = doc["parts"].get(pid)
        got = None if part is None else text_of(doc, pid) if what == "source" else part[what]
        if got != value:
            lost.append({"pieza": pid, "qué": what})
    check = web.post("/api/x/agent/call", json={"name": "parts_check_collisions", "arguments": {"travel": True, "contacts": False, "tolerance": 0.1}, "wait": 90}).json()["result"]
    waits = [s for _, tool, s in log.calls if tool not in ("team.wait", "team.deliver", "team.review")]
    modules = doc["ext"]["team"]["modules"]
    geo = doc["geometries"]
    return {
        "llamadas": len(log.calls), "espera_media_ms": round(statistics.mean(waits) * 1000), "espera_p95_ms": round(sorted(waits)[int(len(waits) * 0.95)] * 1000), "espera_max_ms": round(max(waits) * 1000),
        "rechazos": log.refused, "entregas_devueltas": log.returned, "cambios_perdidos": len(lost), "perdidos": lost,
        "resultado": {"piezas": sorted(p["name"] for p in doc["parts"].values()), "volumen_mm3": round(sum(geo[p["geometry"]]["volume"] for p in doc["parts"].values()), 1),
                      "juntas": len(doc["joints"]), "choques": check["overlaps"], "choques_al_mover": len(check["travel"]["clashes"]), "modulos": {m["name"]: m["status"] for m in modules.values()}},
    }


def server() -> tuple[str, Callable[[], None]]:
    """Un Agent3D propio en un puerto libre, con su carpeta temporal."""
    import socket
    import tempfile
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
    import uvicorn

    from agent3d.api.app import create_app
    from agent3d.core.runtime import Runtime

    folder = tempfile.TemporaryDirectory(prefix="agent3d-ias-", ignore_cleanup_errors=True)
    sock = socket.create_server(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    app = create_app(Runtime(Path(folder.name)))
    web = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
    thread = threading.Thread(target=web.run, daemon=True)
    thread.start()
    while not web.started:
        time.sleep(0.05)

    def stop() -> None:
        web.should_exit = True
        thread.join(15)
        folder.cleanup()

    return f"http://127.0.0.1:{port}", stop


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)
    args = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    args.add_argument("do", choices=["demo", "medir"])
    args.add_argument("--url", default="http://127.0.0.1:8150")
    args.add_argument("--ias", type=int, choices=[1, 3], default=3)
    args.add_argument("--pausa", type=float, default=2.0, help="s que «piensa» cada una antes de cada paso; inventado")
    args.add_argument("--semilla", type=int, default=7)
    a = args.parse_args()
    if a.do == "demo":
        print(json.dumps(build(a.url, a.ias, a.pausa, a.semilla, person=False), ensure_ascii=False, indent=1))
        return
    rows = []
    for pause in (0.0, a.pausa):
        for count in (1, 3):
            url, stop = server()
            try:
                rows.append(build(url, count, pause, a.semilla, say=lambda _: None))
            finally:
                stop()
            print(json.dumps(rows[-1], ensure_ascii=False), flush=True)
    for one, three in zip(rows[::2], rows[1::2], strict=True):
        same = one["resultado"] == three["resultado"]
        print(f"pausa {one['pausa_s']:g} s: una {one['tiempo_s']} s, tres {three['tiempo_s']} s; mismo resultado: {'sí' if same else 'NO'}")


if __name__ == "__main__":
    main()
