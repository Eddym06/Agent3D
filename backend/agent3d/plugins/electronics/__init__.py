"""Electrónica del conjunto: componentes, conexiones y su simulación con el programa real de la placa.

Los datos van en `doc.ext["electronics"]`. El programa corre en un emulador, en otro proceso, a la par que la física en vivo.
Abrir un proyecto no compila ni arranca nada: hace falta electronics.start.
"""

from __future__ import annotations

import difflib
import json
import math
import re
from typing import Any

import numpy as np
from pydantic import Field

from ...core.bus import Context, Params, command
from ...core.errors import A3DError
from ...core.models import Pose
from ..firmware import arduino, build
from ..motion.kinematics import pose_matrix
from ..motion.live import Live, Staging, StartParams, current, launch
from ..motion.shapes import solid
from . import copper, figures, kicad  # noqa: F401 - registran sus comandos
from . import devices as piezas
from . import solidity as macizo
from .kinds import checked
from .link import NAME, Bench, programs
from .net import review, runs
from .rig import Mesh, loose
from .schema import (
    Component,
    Drives,
    Electronics,
    Program,
    Wire,
    absent,
    board_of,
    catalog,
    check,
    load,
    program,
    store,
)

NOTE = "Es una estimación: calcula tensiones y corrientes con cifras de hoja o supuestas, y no calcula picos. Los grados son con aire quieto, sin disipador y con cifras típicas de cada encapsulado. No demuestra que el montaje real sea seguro."
_COLORS = {"source": "red", "ground": "black", "sda": "blue", "scl": "yellow"}


class CatalogParams(Params):
    types: list[str] = Field([], max_length=12, description="Fichas enteras de estos: pines, propiedades, medidas y fuentes. Vacío = la lista")


def _brief(spec: dict[str, Any]) -> dict[str, Any]:
    """Una protoboard tiene cientos de agujeros iguales: se dicen por filas (`a1..a63`) y sus uniones con `about`, no uno a uno."""
    if spec["kind"] != "connector" or len(spec["pins"]) <= 80:
        return spec
    rows: dict[str, list[int]] = {}
    for pin in spec["pins"]:
        name = pin.rstrip("0123456789")
        rows.setdefault(name, []).append(int(pin[len(name):]))
    named = ", ".join(f"{name}{min(n)}..{name}{max(n)}" for name, n in rows.items())
    return {k: v for k, v in spec.items() if k not in ("pins", "joined")} | {"pins": f"{len(spec['pins'])} agujeros: {named}"}


@command("electronics.catalog", "Catálogo de componentes", examples=[{}, {"types": ["servo_sg90", "hc_sr04"]}])
def catalog_(ctx: Context, p: CatalogParams) -> dict[str, Any]:
    """Los componentes que se pueden simular. Sin `types`, la lista: nombre, clase y pines. Antes de cablear, pide la ficha de los que uses: dice qué es cada pin,
    dónde está el origen, hacia dónde mira y qué cifras son supuestas (`assumed`). `devices` son las piezas sueltas de electronics.transient, con sus cifras."""
    known, parts = load(ctx.doc).known, piezas.catalog()
    if p.types == ["*"]:  # La pantalla los quiere todos
        return {"types": known, "devices": parts, "note": NOTE}
    if p.types:
        if missing := [x for x in p.types if x not in known and x not in parts]:
            near = [y for x in missing for y in difflib.get_close_matches(x, [*known, *parts], 4, 0.4)]
            raise A3DError("component_type", f"No hay ningún componente «{missing[0]}» en el catálogo.", status=404, details={"similar": near},
                           hint=f"¿Querías decir {', '.join(near)}?" if near else "Mira la lista con electronics.catalog sin `types`.")
        return {"types": {x: _brief(known[x]) for x in p.types if x in known}, "devices": {x: parts[x] for x in p.types if x in parts}, "note": NOTE}
    return {"types": {k: {"name": v["name"], "kind": v["kind"], "pins": " ".join(v["pins"]) if len(v["pins"]) <= 20 else f"{len(v['pins'])} pines"} for k, v in known.items()},
            "devices": {k: {"name": v["name"], "pins": " ".join(v["pins"])} for k, v in parts.items()},
            "note": "Lista resumida: con `types` salen las fichas enteras, con qué es cada pin."}


class ComponentIn(Params):
    """Al cambiar uno que ya existe, basta con lo que cambia."""

    type: str | None = Field(None, description="Tipo del catálogo. Obligatorio si es nuevo")
    name: str | None = None
    part: str | None = Field(None, description="Pieza a la que va unido. Sin `pose`, esa pieza ya es su forma")
    pose: Pose | None = Field(None, description="Dónde va, mm: en los ejes de `part` si la hay; si no, en el mundo")
    props: dict[str, float | str] | None = None
    drives: Drives | None = Field(None, description="Junta que mueve: valor = scale × ángulo + offset. Con un motor, scale es 1 ÷ reducción")


class ProgramIn(Params):
    files: dict[str, str] = Field(description="Nombre → texto, con main.ino")


class ApplyParams(Params):
    components: dict[str, ComponentIn] = Field({}, description="Identificador → componente. Los que ya existen se cambian")
    wires: dict[str, Wire] = Field({}, description="Identificador → {from, to}. Cada extremo es componente.PIN")
    programs: dict[str, ProgramIn] = Field({}, description="Identificador de la placa → programa")
    types: dict[str, dict[str, Any]] = Field({}, description="Tipos propios: identificador → ficha como las del catálogo. `kind`: servo, motor, battery, driver o sensor")
    remove: list[str] = Field([], description="Componentes, cables o tipos que se quitan")
    replace: bool = Field(False, description="Empezar de cero")


_EXAMPLE = {
    "components": {"uno": {"type": "arduino_uno"}, "servo": {"type": "servo_sg90", "drives": {"joint": "j_arm", "offset": -90}}},
    "wires": {"w1": {"from": "uno.5V", "to": "servo.VCC"}, "w2": {"from": "uno.GND", "to": "servo.GND"}, "w3": {"from": "uno.D9", "to": "servo.SIG"}},
}


@command("electronics.apply", "Montar el circuito", kind="edit", examples=[_EXAMPLE, {"remove": ["w3"]}],
         targets=lambda p: [c.part for c in p.components.values() if c.part])
def apply(ctx: Context, p: ApplyParams) -> dict[str, Any]:
    """Pone, cambia o quita componentes, conexiones y programas en un solo paso de deshacer. Devuelve los avisos
    de montaje: arréglalos antes de encender. Vale también con la simulación en marcha: quitar un cable es soltarlo.
    Después: firmware.compile para ver errores, electronics.start para encender y electronics.read para comprobar qué hace."""
    data = Electronics() if p.replace else load(ctx.doc)
    for tid, raw in p.types.items():
        if tid in catalog() or not re.fullmatch(r"[a-z][a-z0-9_]{2,40}", tid):
            raise A3DError("component_type", f"«{tid}» no vale como tipo propio: ya está en el catálogo o no es un identificador.", status=422, hint="Minúsculas, números y _, y un nombre que no exista.")
        data.types[tid] = checked(tid, raw)
    for gone in p.remove:
        if gone in data.types:
            if used := next((cid for cid, c in data.components.items() if c.type == gone and cid not in p.remove), None):
                raise A3DError("component_type", f"El tipo «{gone}» lo usa «{used}».", status=409, hint="Quita antes el componente.")
            data.types.pop(gone)
        elif gone in data.wires:
            del data.wires[gone]
        elif gone in data.components:
            del data.components[gone]
            data.programs.pop(gone, None)
            data.wires = {k: w for k, w in data.wires.items() if gone not in (w.a.partition(".")[0], w.b.partition(".")[0])}
        else:
            raise absent(gone, [*data.components, *data.wires], "el componente o cable")
    placed = []
    for cid, c in p.components.items():
        fields = {k: getattr(c, k) for k in c.model_fields_set}
        old = data.components.get(cid)
        if old and c.type in (None, old.type):
            if c.props:
                fields["props"] = {**old.props, **c.props}
            fields = {k: v for k, v in fields.items() if v is not None or k in ("part", "pose", "drives")}
            data.components[cid] = Component.model_validate({**old.model_dump(), **{k: _raw(v) for k, v in fields.items()}})
        else:
            if c.type is None:
                raise A3DError("params_invalid", f"A «{cid}» le falta el tipo.", hint="Consulta electronics.catalog.", status=422)
            data.components[cid] = Component.model_validate({k: _raw(v) for k, v in fields.items() if v is not None})
        if data.components[cid].part is None and data.components[cid].pose is None:
            placed.append(cid)
    data.wires |= p.wires
    for cid, x in p.programs.items():
        data.programs[cid] = program(x.files, board_of(data, cid))
    check(data, ctx.doc, {*p.components, *p.wires})
    # Solo se rechaza lo que esta orden coloca: un solape que ya estaba sale como aviso y no bloquea arreglarlo.
    moved = {cid for cid, c in p.components.items() if cid in data.components and {"pose", "part", "type"} & c.model_fields_set and data.components[cid].pose is not None}
    if moved and (hit := macizo.clashes(data, ctx.doc, ctx.geometry, moved)):
        raise A3DError("component_overlap", " ".join(macizo.message(*x) for x in hit[:4]), status=422,
                       hint="Un componente ya viene armado y no se puede atravesar: sepáralo o haz el hueco en la pieza. No se ha cambiado nada.",
                       details={"overlaps": [{"a": a, "b": b, "depth_mm": round(d, 3)} for a, b, d in hit]})
    _place(ctx, data, placed)
    for wid in p.wires:
        w = data.wires[wid]
        w.color = w.color or _color(data, w)
    store(ctx.doc, data)
    ctx.label = "Montar el circuito" if p.components or p.wires else "Crear un componente" if p.types else "Cambiar el programa" if p.programs else "Quitar del circuito"
    return _summary(ctx, data)


def _raw(value: Any) -> Any:
    return value.model_dump() if hasattr(value, "model_dump") else value


def _color(data: Electronics, w: Wire) -> str:
    """El color de costumbre: rojo la corriente, negro la masa."""
    infos = [data.known[data.components[e.partition(".")[0]].type]["pins"][e.partition(".")[2]] for e in (w.a, w.b)]
    for x in infos:
        if x["role"] in ("source", "ground"):
            return _COLORS[x["role"]]
    return next((_COLORS[x["bus"]] for x in infos if x["role"] == "bus"), "orange")


def _place(ctx: Context, data: Electronics, ids: list[str]) -> None:
    """En fila sobre el suelo, delante del conjunto, para que se vean sin pedir sitio."""
    if not ids:
        return
    known = data.known
    corners = [solid(ctx.geometry, x.geometry, "draft").hull @ pose_matrix(x.pose)[:3, :3].T + pose_matrix(x.pose)[:3, 3] for x in ctx.doc.parts.values()]
    low = np.min([c.min(axis=0) for c in corners], axis=0) if corners else np.zeros(3)
    high = np.max([c.max(axis=0) for c in corners], axis=0) if corners else np.zeros(3)
    taken = [c.pose.position[0] + known[c.type]["size"][0] / 2 for k, c in data.components.items() if k not in ids and c.pose and not c.part]
    x = max([float(low[0] + high[0]) / 2 - sum(known[data.components[i].type]["size"][0] + 20 for i in ids) / 2, *(t + 20 for t in taken)])
    for cid in ids:
        kind, size = known[data.components[cid].type]["kind"], known[data.components[cid].type]["size"]
        tilt = math.radians(30) if kind == "lcd" else 0.0  # De pie, para que se lea
        up = float(known[data.components[cid].type]["rest"])
        data.components[cid].pose = Pose(position=(round(x + size[0] / 2, 1), round(float(low[1]) - 60, 1), round(min(float(low[2]), 0.0) + up, 1)),
                                         quat=(math.sin(tilt), 0, 0, math.cos(tilt)))
        x += size[0] + 20


def _warnings(ctx: Context, data: Electronics) -> list[dict[str, Any]]:
    """Los avisos de montaje y, delante, lo que hoy está metido en un componente (una pieza movida después, por ejemplo)."""
    solids = [{"code": "overlap", "level": "error", "text": macizo.message(a, b, d), "fix": "Sepáralos o haz el hueco en la pieza.", "at": []}
              for a, b, d in macizo.clashes(data, ctx.doc, ctx.geometry)]
    return solids + review(data, ctx.doc)


def _summary(ctx: Context, data: Electronics) -> dict[str, Any]:
    done = {cid: build.stored(ctx.app.project.results, cid, data.programs[cid]) for cid in programs(data)}
    return {"components": list(data.components), "wires": len(data.wires), "warnings": _warnings(ctx, data),
            "programs": {cid: "sin compilar" if r is None else "compilado" if r["ok"] else "con errores" for cid, r in done.items()}}


@command("electronics.get", "Ver el circuito")
def get(ctx: Context) -> dict[str, Any]:
    """El circuito entero: componentes, conexiones, programas, avisos y última compilación."""
    data = load(ctx.doc)
    return {**data.model_dump(by_alias=True), "warnings": _warnings(ctx, data), "running": _bench(ctx.app) is not None, "note": NOTE,
            "builds": {cid: build.public(build.stored(ctx.app.project.results, cid, data.programs.get(cid))) for cid in programs(data)}}


def _bench(app: Any) -> tuple[Live, Bench] | None:
    try:
        live = current(app)
    except A3DError:
        return None
    return next(((live, x) for x in live.links if isinstance(x, Bench)), None)


def running(app: Any) -> tuple[Live, Bench]:
    if (found := _bench(app)) is None:
        raise A3DError("electronics_off", "La electrónica está apagada.", status=409, hint="Enciéndela con electronics.start.")
    return found


@command("electronics.start", "Encender", kind="control", job=True, examples=[{}, {"anchors": ["p_base"]}])
def start(ctx: Context, p: StartParams) -> dict[str, Any]:
    """Enciende el montaje: compila lo que falte y arranca el programa y la física en vivo.
    Sin nadie mirando, el tiempo solo avanza con
    electronics.read o las órdenes de motion.live_*, que también valen aquí (motion.live_pull para estorbar a un servo).
    Se pausa, reinicia y apaga con motion.live_control. Si el programa cambia, vuelve a encender."""
    data = load(ctx.doc)
    ready = programs(data)
    if not data.components:
        raise A3DError("electronics_empty", "No hay ningún circuito.", hint="Móntalo con electronics.apply.")
    if not ready and not loose(data):
        raise A3DError("no_program", "Ninguna placa tiene programa.", hint="Escríbelo con firmware.set_program.")
    if other := next((cid for cid in ready if not runs(data.programs[cid].board)), None):
        raise A3DError("cannot_run", f"Agent3D todavía no ejecuta programas de «{data.components[other].type}».", hint="Prueba el montaje con un arduino_uno, un arduino_mega o un esp32_devkit_v1.")
    firmware = {}
    for cid in ready:
        report = build.stored(ctx.app.project.results, cid, data.programs[cid]) or compile_and_store(ctx, cid, data.programs[cid])
        if not report["ok"]:
            first = report["errors"][0]
            where = f"{first['file']}, línea {first['line']}: " if first["file"] else ""
            raise A3DError("compile_failed", f"El programa de «{cid}» no compila. {where}{first['message']}", hint=first["hint"] or None, details=build.public(report))
        firmware[cid] = (build.program_of(report), report["source"])
    ctx.job.progress(None, "Arrancando la placa")
    bench = Bench(data, firmware)
    try:
        info = launch(ctx, p, lambda doc: Staging(extras=macizo.obstacles(data, doc, ctx.geometry), links=[bench]))
    except BaseException:
        bench.close()
        raise
    ctx.emit("electronics.changed", {})
    return {**info, "warnings": _warnings(ctx, data), "electronics": True}


def compile_and_store(ctx: Context, cid: str, code: Program) -> dict[str, Any]:
    core = arduino.core_of(code.board)
    chain = arduino.find(ctx.app.home, core)
    if chain is None:
        raise arduino.missing(core)
    project = ctx.app.project
    report = build.compile_(chain, code, ctx.job)
    project.results[build.key(cid)] = json.dumps(report, ensure_ascii=False).encode()
    project.touch()
    ctx.emit("electronics.changed", {"build": cid})
    return report


class ReadParams(Params):
    seconds: float = Field(0, ge=0, le=20, description="Deja pasar antes este tiempo simulado, s")


def sectors(scan: list[int]) -> list[int | None]:
    n = len(scan)
    return [min((mm for mm in scan[i * n // 12 : (i + 1) * n // 12] if mm > 0), default=None) for i in range(12)]


@command("electronics.read", "Leer el montaje encendido", blocking=True, examples=[{"seconds": 3}])
def read(ctx: Context, p: ReadParams) -> dict[str, Any]:
    """Qué hace el montaje: pines, monitor serie, pantallas, servos, sensores, tensiones, corrientes, °C y avisos. Un LiDAR da lo más cercano en `sectors_mm`: 12 trozos de 30° desde su cero, hacia la derecha.
    Con `seconds` deja correr ese tiempo y `during` cuenta lo que pasó desde la lectura anterior: por dónde anduvo cada servo, los
    textos de cada pantalla y lo que salió por serie. Úsala para comprobar el programa."""
    live, bench = running(ctx.app)
    out = live.order(lambda: None, p.seconds) if p.seconds else None
    with live.cond:
        out = out or live.state()
        during = bench.since()
    links = out.pop("links", {}).get(NAME, {})
    links.pop("plate", None)
    for state in links.get("components", {}).values():
        for heavy in ("cells", "glyphs", "serial_total"):
            state.pop(heavy, None)
        if "scan" in state:
            state["sectors_mm"] = sectors(state.pop("scan"))
        if "serial" in state:
            state["serial"] = state["serial"][-1500:]
    joints = [{k: j[k] for k in ("id", "name", "value", "unit", "goal", "saturated") if k in j} for j in out["joints"]]
    return {"time_s": out["time_s"], "paused": out["paused"], **{k: out[k] for k in ("outdated",) if k in out}, **links, "during": during, "joints": joints, "contacts": out["contacts"], "note": NOTE,
            **({"broken": out["broken"]} if "broken" in out else {})}


class ThermalParams(Params):
    on: bool = True
    speed: float | None = Field(None, ge=1, le=100, description="Acelera solo el calor")


@command("electronics.thermal", "Cámara térmica", kind="session", examples=[{}, {"speed": 20}, {"on": False}])
def thermal(ctx: Context, p: ThermalParams) -> dict[str, Any]:
    """Pinta piezas y placa por su temperatura. `hottest`: °C ahora; `settled`: a cuánto acabarán."""
    ctx.session.ext = {**ctx.session.ext, "electronics": {**ctx.session.ext.get("electronics", {}), "thermal": p.on}}
    bench = (_bench(ctx.app) or (None, None))[1]
    mesh = bench.grid if bench and isinstance(bench.grid, Mesh) else None
    if mesh and p.speed:
        mesh.hurry = p.speed
    first = lambda hot: {cid: round(hot[cid], 1) for cid in sorted(hot, key=lambda x: -hot[x])[:8]}  # noqa: E731
    return {"on": p.on, "powered": bench is not None, **({"speed": mesh.hurry, "hottest": first(mesh.hot), "settled": first(mesh.settled())} if mesh else {"hottest": {}})}


class SpiceParams(Params):
    netlist: str = Field(min_length=10, max_length=200_000,
                         description="Título, componentes y una orden .op, .tran, .dc o .ac. Sin .control, .include ni .lib")
    probes: list[str] = Field([], max_length=24, description="v(out), i(v1), @r1[i]. Vacío = todo")
    timeout: float = Field(20, gt=0, le=120, description="Tiempo máximo, s")


@command("electronics.spice", "Simular un circuito con ngspice", job=True,
         examples=[{"netlist": "divisor\nV1 in 0 DC 10\nR1 in out 1k\nR2 out 0 1k\n.op\n.end", "probes": ["v(out)", "i(v1)"]}])
def spice_(ctx: Context, p: SpiceParams) -> dict[str, Any]:
    """Curvas de un circuito SPICE calculadas con ngspice: op, tran, dc o ac. Necesita KiCad instalado. No certifica el montaje real."""
    from . import spice

    ctx.job.progress(None, "Simulando con ngspice")
    out = spice.run_isolated(p.netlist, p.probes, p.timeout)
    ctx.job.progress(1.0, "Simulación terminada")
    return out


_TRANSIENT_EXAMPLE = {
    "circuit": {
        "elements": [
            {"id": "v1", "kind": "vsource", "pins": {"+": "in", "-": "0"}, "props": {"dc": 10}},
            {"id": "r1", "kind": "resistor", "pins": {"1": "in", "2": "out"}, "props": {"ohms": 1000}},
            {"id": "c1", "kind": "capacitor", "pins": {"1": "out", "2": "0"}, "props": {"farads": 1e-6}},
        ],
        "options": {"duration": 5e-3},
    },
    "probes": ["out"],
}


class TransientParams(Params):
    circuit: dict[str, Any] = Field(description="`elements` (id, kind, pins, props) y `options` (duration, dt_max). Nudo 0 = masa")
    probes: list[str] = Field([], max_length=24, description="Nudos o i:ID. Vacío = todos")


@command("electronics.transient", "Simular piezas sueltas", job=True, examples=[_TRANSIENT_EXAMPLE])
def transient_(ctx: Context, p: TransientParams) -> dict[str, Any]:
    """Referencia lenta: un circuito en el tiempo, de piezas sueltas (`devices` de electronics.catalog) y
    fuentes vsource e isource (dc, pulse, sine o pwl). Devuelve curvas, estado y avisos de cada pieza. Aproximado."""
    from . import transient as motor

    ctx.job.progress(None, "Simulando piezas sueltas")
    out = motor.simulate(p.circuit, p.probes or None)
    ctx.job.progress(1.0, "Simulación terminada")
    return out
