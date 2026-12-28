"""La fresadora siguiendo el archivo final: tiempos, material que quita, choques y diferencia con la pieza. No arranca ninguna máquina."""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any, Literal

import numpy as np
from fastapi import APIRouter, Request
from fastapi.responses import FileResponse
from pydantic import Field

from ...core.bus import Context, Params, command
from ...core.errors import A3DError, NotFound
from ...core.materials import family
from ...core.models import Vec3
from ..making.plan import _quat, plan
from ..making.shape import DIRS, read
from .cut import STOCKS, Setup, Tool, run
from .program import CUT, KINDS, RAPID, Program, parse

router = APIRouter()
SUFFIXES = (".nc", ".cnc", ".ngc", ".tap", ".gcode")
MAX_BYTES = 80_000_000
VERSION = 5  # Sube al cambiar el cálculo: lo guardado deja de valer.
MACHINE = {"model": "gantry", "change_s": 0.0, "name": "Fresadora pequeña genérica", "travel": [300.0, 220.0, 150.0], "rapid": 5000.0, "accel": 500.0, "max_rpm": 12000.0, "power": 1500.0, "holder_diameter": 40.0, "jaw": 25.0, "jaw_width": 150.0}
# Como una Haas VF-2: recorridos, avance en vacío, vueltas y potencia publicados, igual que los segundos de cambio con el carrusel de serie (de viruta a viruta); aceleración, aproximada.
VERTICAL = {"model": "vertical", "change_s": 4.5, "name": "Centro vertical tipo Haas VF-2", "travel": [762.0, 406.0, 508.0], "rapid": 25400.0, "accel": 3000.0, "max_rpm": 8100.0, "power": 22400.0, "holder_diameter": 50.0, "jaw": 60.0, "jaw_width": 150.0}
METALS = ("aluminum", "steel", "steel_hard", "stainless", "brass", "cast_iron")
NOTE = ("Sigue el archivo real, movimiento a movimiento, en tres ejes y desde un lado, siempre sobre un bloque entero. No calcula vibraciones, flexión, calor ni desgaste, "
        "y no conoce tu máquina ni cómo has sujetado la pieza. No asegura que el programa sea seguro: la primera vez, prueba en vacío y con la mano en la parada.")
Zero = Literal["top_center", "top_corner", "bottom_center", "bottom_corner"]


class ToolIn(Params):
    number: int = Field(ge=0, le=999, description="El de T en el programa")
    diameter: float | None = Field(None, gt=0, le=200, description="mm")
    type: Literal["flat", "ball", "bull", "face", "drill", "vee", "tap"] | None = Field(None, description="flat = recta, bull = tórica, face = de planear, vee = en punta")
    corner: float | None = Field(None, ge=0, le=50, description="Radio de la esquina, mm (bull)")
    angle: float | None = Field(None, gt=10, lt=180, description="Ángulo de la punta, grados (drill y vee)")
    flutes: int | None = Field(None, ge=1, le=20, description="Número de filos")
    cut_length: float | None = Field(None, gt=0, le=300, description="Largo del filo, mm")
    stickout: float | None = Field(None, gt=0, le=400, description="Lo que sobresale del portaherramientas, mm")


class MachineIn(Params):
    model: Literal["vertical", "gantry"] | None = Field(None, description="vertical = tipo Haas VF-2, con cambiador; gantry = pequeña. Vacío = vertical para metal")
    change_s: float | None = Field(None, ge=0, le=600, description="Cambio de herramienta, s")
    name: str | None = Field(None, max_length=80)
    travel: Vec3 | None = Field(None, description="Recorrido en X, Y, Z, mm")
    rapid: float | None = Field(None, gt=0, le=100_000, description="Velocidad en vacío, mm/min")
    accel: float | None = Field(None, gt=0, le=50_000, description="Aceleración, mm/s²")
    max_rpm: float | None = Field(None, gt=0, le=200_000)
    power: float | None = Field(None, gt=0, le=200_000, description="Del husillo, W")
    holder_diameter: float | None = Field(None, gt=0, le=300, description="Diámetro del portaherramientas, mm")


class SimulateParams(Params):
    file: str = Field(min_length=1, description="Ruta del programa: .nc, .cnc, .ngc, .tap o .gcode")
    part: str = Field(description="Pieza que tiene que salir")
    side: Literal["+x", "-x", "+y", "-y", "+z", "-z"] | None = Field(None, description="Cara que queda arriba, en los ejes de making.get (`from`). Vacío = la primera que se fresa")
    turn: Literal[0, 90, 180, 270] | None = Field(None, description="Giro de la pieza en la mesa, grados. Con 0, el lado largo va en X. Vacío = 0, o 180 si así casa con el programa")
    stock: Vec3 | None = Field(None, description="Bloque de partida, mm en X, Y, Z de la máquina. Vacío = el de making.get")
    part_at: Vec3 | None = Field(None, description="Esquina baja de la pieza medida desde la del bloque, mm. Vacío = centrada")
    zero: Zero | None = Field(None, description="Dónde está el cero del programa en el bloque; corner = esquina de delante a la izquierda. Vacío = se deduce")
    zero_offset: Vec3 = Field((0, 0, 0), description="mm que se añaden a ese cero")
    axes: Literal["part", "block"] | None = Field(None, description="Cómo la orientó el CAM: part = con los ejes de su STEP, block = girada para gastar menos bloque, como making.get. Vacío = se prueban las dos si no coinciden")
    grip: float | None = Field(None, ge=0, le=200, description="mm de bloque dentro de la mordaza; 0 = sujeto de otra forma")
    tools: list[ToolIn] = Field([], max_length=60, description="Lo que el programa no diga de cada herramienta")
    machine: MachineIn | None = Field(None, description="Datos de la máquina real. Vacío = tipo Haas VF-2 para metal y una pequeña para lo demás")


def _folder(home: Path) -> Path:
    path = home / "cache" / "fresadora"
    path.mkdir(parents=True, exist_ok=True)
    return path


def _tools(program: Program, asked: list[ToolIn]) -> dict[int, Tool]:
    mine = {t.number: t.model_dump(exclude_none=True, exclude={"number"}) for t in asked}
    out = {}
    for n in program.used:
        known = {**program.tools.get(n, {}), **mine.get(n, {})}
        t = Tool(n, known.get("diameter", 6.0), known.get("type", "flat"))
        drill = t.type in ("drill", "tap")
        t.corner = known.get("corner", t.diameter / 8 if t.type == "bull" else 0)
        t.angle = known.get("angle", 90 if t.type == "vee" else 118)
        t.flutes = known.get("flutes", 5 if t.type == "face" else 2 if drill or t.type == "vee" else 3)
        t.cut_length = known.get("cut_length", round(t.diameter * (8 if drill else 0.4 if t.type == "face" else 3), 2))
        t.stickout = max(known.get("stickout", t.cut_length + max(5, t.diameter)), 0.1)
        t.assumed = [k for k in ("diameter", "type", "flutes", "cut_length", "stickout") if k not in known]
        out[n] = t
    return out


def _guess(program: Program, size: np.ndarray) -> Zero:
    """Dónde está el cero, por los sitios en los que corta."""
    cuts = program.moves[program.moves[:, 3] == CUT]
    if not len(cuts):
        return "top_corner"
    low, high = cuts[:, :3].min(axis=0), cuts[:, :3].max(axis=0)
    middle = (low + high)[:2] / 2
    centred = bool((np.abs(middle) < np.abs(middle - size[:2] / 2)).all())
    top = low[2] < -0.01
    return ("top_" if top else "bottom_") + ("center" if centred else "corner")  # type: ignore[return-value]


def _place(ctx: Context, p: SimulateParams, axes: str) -> dict[str, Any]:
    """Pone la pieza dentro del bloque, con la cara elegida hacia arriba."""
    part = ctx.part(p.part)
    g = ctx.doc.geometries[part.geometry]
    if not g.closed:
        raise A3DError("not_solid", f"«{part.name}» no es un sólido cerrado.", hint="Repárala en el CAD y vuelve a importarla.")
    made = plan(ctx.app.project, ctx.doc, part)
    first = next((o["from"] for o in made["operations"] if o["op"] == "mill"), None) if made["process"] == "mill" else None
    side = p.side or first or "+z"
    if made.get("frame"):
        x, y, z, w = made["frame"]["quat"]
        frame = np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)], [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                          [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])
    else:
        frame = read(ctx.app.project.geometry, g).turn
    tilted = bool(np.abs(frame).max(axis=1).min() < 0.99999)
    if tilted and axes == "part":  # Los ejes de la pieza más cercanos: las caras siguen llamándose igual.
        frame = np.array([np.eye(3)[k] * np.sign(row[k]) for row in frame for k in [int(np.argmax(np.abs(row)))]])
    mesh = ctx.geometry.mesh(part.geometry, "fine")
    local = mesh.positions[mesh.indices].astype(float) @ frame.T
    size = np.ptp(local, axis=0)
    up = np.array(DIRS[side], float)
    k = "xyz".index(side[1])
    a, b = (i for i in range(3) if i != k)
    along = np.eye(3)[a if size[a] >= size[b] else b]
    if tilted and axes == "part" and (frame.T @ along).sum() < 0:  # La X del programa va como la de la pieza, no a 180°.
        along = -along
    basis = np.array([along, np.cross(up, along), up])
    c, s = round(np.cos(np.radians(p.turn or 0))), round(np.sin(np.radians(p.turn or 0)))
    basis = np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]]) @ basis
    tri = local @ basis.T
    low, high = tri.min(axis=0), tri.max(axis=0)
    mine = high - low
    assumed = []
    if p.stock is None:
        assumed.append("stock")
        if side == first and not (tilted and axes == "part"):
            ends = np.array([made["stock"]["low"], made["stock"]["high"]]) @ basis.T
            stock, at = np.ptp(ends, axis=0), low - ends.min(axis=0)
        else:
            stock, at = mine + [3, 3, 1.5], np.array([1.5, 1.5, 0])
    else:
        stock = np.array(p.stock, float)
        if (stock <= 0).any() or (stock > 2000).any():
            raise A3DError("stock_invalid", "Las medidas del bloque tienen que ir de 0 a 2000 mm.", status=422)
        spare = stock - mine
        at = np.array([spare[0] / 2, spare[1] / 2, spare[2] - min(1.5, max(spare[2], 0) / 2)])
    if p.part_at is not None:
        at = np.array(p.part_at, float)
    if (at < -0.01).any() or (at + mine > stock + 0.01).any():
        need = " × ".join(f"{v:.1f}" for v in mine)
        raise A3DError("stock_small", f"La pieza no cabe en ese bloque: mide {need} mm con esa cara arriba.", status=422, hint="Da un bloque mayor, o cambia `side`, `turn` o `part_at`.",
                       details={"part": [round(float(v), 3) for v in mine], "stock": [round(float(v), 3) for v in stock]})
    turned = basis @ frame
    shift = at - low
    return {"tri": (tri + shift).reshape(-1, 3, 3), "stock": stock, "at": at, "size": mine, "side": side, "quat": _quat(turned), "shift": [round(float(v), 4) for v in shift], "assumed": assumed, "tilted": tilted, "axes": axes,
            "material": part.material, "name": part.name}


def _load(ctx: Context, key: str) -> dict[str, Any]:
    try:
        if not re.fullmatch(r"[0-9a-f]{12}", key):
            raise ValueError
        return json.loads((_folder(ctx.app.home) / f"{key}.json").read_text("utf-8"))
    except (OSError, ValueError):
        raise A3DError("simulation_missing", "Esa simulación ya no está guardada.", status=404, hint="Repite cnc.simulate.") from None


def _last(ctx: Context) -> str:
    path = _folder(ctx.app.home) / f"{re.sub(r'[^A-Za-z0-9_]', '_', ctx.doc.id)}.last"
    if not path.is_file():
        raise A3DError("simulation_missing", "Todavía no se ha simulado ningún programa.", status=404, hint="Empieza por cnc.simulate.")
    return path.read_text("utf-8")


def _follow(ctx: Context, p: SimulateParams, program: Program, raw: bytes, path: Path, machine: dict[str, Any], place: dict[str, Any], progress: Any) -> str:
    """Corta con la pieza puesta de una manera y lo guarda. Devuelve la clave de lo guardado."""
    folder = _folder(ctx.app.home)
    stock = place["stock"]
    zero = p.zero or _guess(program, stock)
    origin = np.array([stock[0] / 2 if zero.endswith("center") else 0, stock[1] / 2 if zero.endswith("center") else 0, stock[2] if zero.startswith("top") else 0]) + np.array(p.zero_offset, float)
    tools = _tools(program, p.tools)
    grip = p.grip if p.grip is not None else max(0.0, round(float(place["at"][2]) * 0.9, 2))
    settings = {"stock": stock.tolist(), "zero": origin.tolist(), "tools": [vars(t) for t in tools.values()], "grip": grip, "machine": machine, "place": [place["quat"], place["shift"]], "material": place["material"],
                "geometry": ctx.doc.geometries[ctx.part(p.part).geometry].model_dump(mode="json"), "part": p.part, "assumed": [p.zero is None, p.grip is None, p.stock is None, p.axes is None]}
    key = hashlib.sha256(raw + json.dumps([VERSION, path.name, settings], sort_keys=True).encode()).hexdigest()[:12]
    report = folder / f"{key}.json"
    if not (report.is_file() and (folder / f"{key}.a3dc").is_file()):
        result = run(program, Setup(stock, origin, place["tri"], tools, grip, machine, family(place["material"]) if family(place["material"]) in STOCKS else None), progress)
        (folder / f"{key}.a3dc").write_bytes(result.encode())
        (folder / f"{key}.nc").write_bytes(raw)
        assumed = [*place["assumed"], *(["axes"] if place["tilted"] and p.axes is None else []), *(["zero"] if p.zero is None else []), *(["grip"] if p.grip is None else []), *(["machine"] if p.machine is None else [])]
        out = {"id": key, "file": path.name, "part": p.part, "name": place["name"], "material": place["material"], "side": place["side"], "axes": place["axes"], "stock": [round(float(v), 3) for v in stock],
               "part_at": [round(float(v), 3) for v in place["at"]], "turn": p.turn or 0, "zero": zero, "zero_at": [round(float(v), 3) for v in origin], "grip": grip, "assumed": assumed, **result.report,
               "pose": {"quat": place["quat"], "shift": place["shift"]}, "shapes": [vars(t) for t in tools.values()], "machine": machine, "note": NOTE}
        report.write_text(json.dumps(out, ensure_ascii=False), "utf-8")
    return key


@command("cnc.simulate", "Simular la fresadora", kind="query", job=True, targets=lambda p: [p.part],
         examples=[{"file": "base.nc", "part": "p_1a2b3c4d"}, {"file": "base.nc", "part": "p_1a2b3c4d", "stock": [160, 80, 30], "zero": "top_corner", "tools": [{"number": 1, "diameter": 10, "flutes": 3}]}])
def simulate(ctx: Context, p: SimulateParams) -> dict[str, Any]:
    """Pone una fresadora de tres ejes a seguir el programa real (G-code de cualquier CAM) y quita el material de verdad, con la forma de cada herramienta. Hazlo antes de
    entregar un programa. `warnings` trae choques en vacío, del portaherramientas o con la mordaza, cortes de más en la pieza, avances y profundidades excesivos, y lo que el
    programa usa y aquí no se simula; cada uno con su línea, segundo, punto y arreglo. `match` compara con la pieza: `gouge` = cortado de más, `left` = lo que sobra; lo que sobra
    es normal si faltan otros programas u otra cara. `around_mm3` = material unido alrededor. `assumed` y `tools[].assumed` son datos supuestos: confírmalos con la persona
    (sobre todo `zero`, `stock` y el diámetro), porque si están mal el resultado no vale. La persona ve la máquina en Producir; muévela con cnc.machine. No arranca nada."""
    path = ctx.app.resolve(p.file, suffixes=SUFFIXES, base="subidas")
    if path.stat().st_size > MAX_BYTES:
        raise A3DError("program_large", "Ese programa pasa de 80 MB.", status=413)
    raw = path.read_bytes()
    asked = p.machine.model_dump(exclude_none=True) if p.machine else {}
    model = asked.get("model") or ("vertical" if family(ctx.part(p.part).material) in METALS else "gantry")
    machine = {**(VERTICAL if model == "vertical" else MACHINE), **asked}
    machine["travel"] = [float(v) for v in machine["travel"]]
    text = raw.decode("utf-8", "replace")
    ctx.job.progress(0.02, "Leyendo el programa")
    # Una pieza en cuña no tiene una sola forma de ponerse recta. Si no se dice cuál usó el CAM, vale la que casa con su programa.
    places, small = [], None
    for axes in [p.axes] if p.axes else ["block", "part"]:
        try:
            places.append(_place(ctx, p, axes))
        except A3DError as exc:
            if exc.code != "stock_small":
                raise
            small = small or exc
        if places and not places[0]["tilted"]:
            break
    if not places:
        raise small or A3DError("stock_small", "La pieza no cabe en ese bloque.", status=422)
    home = float(places[0]["stock"][2]) + 50
    try:
        program = parse(text, home, lambda f: ctx.job.progress(0.02 + 0.08 * f, "Leyendo el programa"), machine["change_s"])
    except ValueError as exc:
        raise A3DError("program_unreadable", f"No se puede simular ese archivo: {exc}.", status=422, hint="Tiene que ser G-code de fresadora de tres ejes.") from exc
    folder = _folder(ctx.app.home)
    keys = []
    for i, place in enumerate(places):
        low, span = 0.1 + 0.88 * i / len(places), 0.88 / len(places)
        keys.append(_follow(ctx, p, program, raw, path, machine, place, lambda f, text="", low=low, span=span: ctx.job.progress(low + span * f, text or "Quitando material")))

    def off(key: str) -> float:
        m = json.loads((folder / f"{key}.json").read_text("utf-8"))["match"]
        return m["gouge_mm3"] + m["left_mm3"]

    key = min(keys, key=off)
    # Una pieza casi simétrica se puede poner al revés sin que nadie lo note, salvo el programa: si se la come, se prueba girada media vuelta.
    if p.turn is None and json.loads((folder / f"{key}.json").read_text("utf-8"))["match"]["gouge_max_mm"] > 0.5:
        other = p.model_copy(update={"turn": 180})
        turned = [_follow(ctx, other, program, raw, path, machine, place, lambda f, text="": ctx.job.progress(0.98, "Probando la pieza girada")) for place in [_place(ctx, other, json.loads((folder / f"{key}.json").read_text("utf-8"))["axes"])]]
        key = min([key, *turned], key=off)
    report = folder / f"{key}.json"
    out = json.loads(report.read_text("utf-8")) | {"path": str(path)}
    (folder / f"{re.sub(r'[^A-Za-z0-9_]', '_', ctx.doc.id)}.last").write_text(key, "utf-8")
    ctx.emit("cnc.simulated", {"simulation": out})
    return {k: v for k, v in out.items() if k not in ("pose", "shapes", "path")}


class MachineParams(Params):
    simulation: str | None = Field(None, description="`id` de cnc.simulate; vacío = la última")
    at_s: float | None = Field(None, ge=0, description="Segundo desde el principio")
    line: int | None = Field(None, ge=1, description="O el final de esta línea del programa")
    play: bool = Field(False, description="Que siga en marcha desde ahí")
    speed: float = Field(10, gt=0, le=1000, description="Veces más rápido que la realidad")


@command("cnc.machine", "Mover la fresadora simulada", kind="control", blocking=True, examples=[{"line": 120}, {"at_s": 45, "play": True, "speed": 10}])
def machine_(ctx: Context, p: MachineParams) -> dict[str, Any]:
    """Lleva la fresadora simulada a un segundo o a una línea del programa, para enseñárselo a la persona o mirarlo tú con agent.look. Devuelve posición de la punta desde
    el cero del programa, línea y su texto, herramienta, avance y vueltas. Es la simulación en pantalla: no mueve ninguna máquina real."""
    key = p.simulation or _last(ctx)
    out = _load(ctx, key)
    out.setdefault("path", str(_folder(ctx.app.home) / f"{key}.nc"))
    folder = _folder(ctx.app.home)
    try:
        raw = (folder / f"{key}.a3dc").read_bytes()
        text = (folder / f"{key}.nc").read_text("utf-8", "replace").splitlines()
    except OSError:
        raise A3DError("simulation_missing", "Esa simulación ya no está guardada.", status=404, hint="Repite cnc.simulate.") from None
    size = int.from_bytes(raw[8:12], "little")
    head = json.loads(raw[12 : 12 + size])
    n, at = head["moves"], 12 + size
    end = np.frombuffer(raw, "<f8", n, at)
    points = np.frombuffer(raw, "<f4", 3 * (n + 1), at := at + 8 * n).reshape(-1, 3)
    feed = np.frombuffer(raw, "<f4", n, at := at + 12 * (n + 1))
    spin = np.frombuffer(raw, "<f4", n, at := at + 4 * n)
    line = np.frombuffer(raw, "<u4", n, at + 4 * n)
    if p.at_s is None and p.line is not None:
        t = float(end[max(int(np.searchsorted(line, p.line, "right")) - 1, 0)])
        i = max(int(np.searchsorted(line, p.line, "right")) - 1, 0)
    else:
        t = min(p.at_s or 0.0, float(end[-1]))
        i = min(int(np.searchsorted(end, t, "left")), n - 1)
    start = float(end[i - 1]) if i else 0.0
    f = min(max((t - start) / max(float(end[i]) - start, 1e-9), 0), 1)
    spot = points[i] + (points[i + 1] - points[i]) * f - np.array(out["zero_at"])
    nx, ny = head["shape"]
    tail = len(raw) - nx * ny - n - (2 * (nx + 1) * (ny + 1) if head.get("nudge") else 0)
    kind, wet = int(raw[tail + i]) & 15, int(raw[tail + i]) >> 4
    tools = np.frombuffer(raw, "<u2", n, tail - 2 * n - 2 * n % 4)
    now = {"time_s": round(t, 3), "total_s": out["time_s"], "line": int(line[i]), "code": text[int(line[i]) - 1].strip()[:200] if int(line[i]) <= len(text) else "", "position": [round(float(v), 3) for v in spot],
           "tool": int(tools[i]), "doing": KINDS[kind], "feed_mm_min": None if kind == RAPID else round(float(feed[i]), 1), "rpm": round(abs(float(spin[i]))), "coolant": ("off", "flood", "mist")[wet]}
    if out.get("kind") == "laser":
        now |= {"power_percent": round(100 * now.pop("rpm") / out["machine"]["max_s"], 1) if now["doing"] == "cut" else 0}
        del now["tool"]
    ctx.emit("cnc.machine", {"simulation": out, "time_s": t, "play": p.play, "speed": p.speed})
    return now


@router.get("/cut/{key}")
def cut(key: str, request: Request) -> FileResponse:
    path = _folder(request.app.state.runtime.home) / f"{key}.a3dc"
    if not re.fullmatch(r"[0-9a-f]{12}", key) or not path.is_file():
        raise NotFound("simulation", key, [])
    return FileResponse(path, media_type="application/octet-stream")


@router.get("/program/{key}")
def program_(key: str, request: Request) -> FileResponse:
    path = _folder(request.app.state.runtime.home) / f"{key}.nc"
    if not re.fullmatch(r"[0-9a-f]{12}", key) or not path.is_file():
        raise NotFound("simulation", key, [])
    return FileResponse(path, media_type="text/plain; charset=utf-8")


from . import engrave, laser, mill  # noqa: E402, F401  registra los comandos del láser
