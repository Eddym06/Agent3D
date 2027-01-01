"""Comandos motion.* y rutas binarias de resultados."""

from __future__ import annotations

import math
import re
import time
from typing import Any, Literal

import numpy as np
from fastapi import APIRouter, Request, Response
from pydantic import Field

from ...core.bus import Context, Params, command
from ...core.errors import A3DError
from ...core.models import Document, Motor, Pose, Vec3
from ...core.project import new_id
from .clutch import Gear, Shift, clutches
from .joints import get_joint, refresh_values
from .kinematics import DOFS, Mechanism, chain, limits_of, pose_matrix
from .mjc import MM, Built, build
from .shapes import convex_parts, solid
from .simulate import (
    PHANTOM,
    Load,
    Plan,
    Stop,
    channels_of,
    crossings,
    decode,
    design_key,
    encode,
    header,
    phantoms,
    reduce_series,
    simulate,
    summarize,
)
from .smooth import smooth_parts

ROUGH = "Hay demasiadas formas a punto de chocar a la vez para calcularlas exactas: cada pieza choca con su envolvente. Es un borrador."
CLOSE = 0.2  # mm: en borrador, un choque a más distancia que esta entre piezas reales pide su forma de verdad
KEEP = 5  # simulaciones que viajan con el proyecto
router = APIRouter()


class Point(Params):
    t: float = Field(ge=0, description="s")
    value: float


class Target(Params):
    joint: str
    kind: Literal["position", "velocity", "torque"] | None = Field(None, description="Si falta, el del motor de la junta, o position")
    value: float | None = Field(None, description="Objetivo constante: grados o mm; grados/s o mm/s; N·m o N. Se alcanza con una rampa suave")
    points: list[Point] = Field([], description="Objetivo en el tiempo; entre puntos se interpola en línea recta")
    max_force: float | None = Field(None, gt=0, description="Esfuerzo máximo, N·m o N")


class LoadParam(Params):
    part: str
    force: Vec3 = Field((0, 0, 0), description="N, en el mundo, aplicada en `point`")
    point: Vec3 | None = Field(None, description="Dónde empuja la fuerza: punto del mundo con las piezas como están ahora, mm. Sigue a la pieza. Vacío = su centro de masas")
    torque: Vec3 = Field((0, 0, 0), description="N·m, en el mundo")
    start: float = Field(0, ge=0, description="s")
    end: float = Field(1e9, description="s")


def _push_point(doc: Document, x: LoadParam) -> np.ndarray:
    """El punto de la fuerza, en los ejes de la pieza (mm)."""
    part = doc.parts[x.part]
    if x.point is None:
        return np.array(doc.geometries[part.geometry].center_of_mass, float)
    return (np.linalg.inv(pose_matrix(part.pose)) @ [*x.point, 1.0])[:3]


class Initial(Params):
    joint: str
    velocity: float = Field(description="Velocidad inicial, grados/s o mm/s")


class StopParam(Params):
    joint: str
    channel: Literal["value", "velocity", "force", "torque", "motor"] = "value"
    above: float | None = None
    below: float | None = None


class ClutchPoint(Params):
    t: float = Field(ge=0, description="s")
    value: float = Field(ge=0, le=1)


class ClutchParam(Params):
    clutch: str
    points: list[ClutchPoint] = Field(min_length=1, description="Cuánto se aprieta en el tiempo, de 0 a 1")


class GearParam(Params):
    name: str = Field(max_length=40)
    clutches: list[str] = Field([], description="Los que van apretados; los demás, sueltos")
    up: float | None = Field(None, ge=0, description="Pasa a la siguiente desde esta velocidad de `joint`, grados/s")
    down: float | None = Field(None, ge=0, description="Vuelve a la anterior por debajo de esta; menor que el `up` de la anterior")


class ShiftParam(Params):
    joint: str = Field(description="Junta cuya velocidad decide el cambio: la salida")
    input: str | None = Field(None, description="Junta de entrada: con ella se mide la relación de cada marcha")
    gears: list[GearParam] = Field(min_length=1, max_length=16, description="En orden. Una sola = marcha fija")
    seconds: float = Field(0.2, ge=0, le=5, description="Lo que tarda en apretar del todo")
    release: float | None = Field(None, ge=0, le=5, description="Lo que tarda en soltar; vacío = la cuarta parte")
    start: float = Field(0, ge=0, description="s que se queda en la primera de la lista")


class SimulateParams(Params):
    duration: float = Field(3.0, gt=0, le=120, description="s de tiempo simulado")
    gravity: Vec3 = Field((0.0, 0.0, -9.81), description="m/s² en el mundo; Z apunta hacia arriba")
    floor: bool = Field(True, description="Suelo horizontal con fricción")
    floor_z: float | None = Field(None, description="Altura del suelo, mm. Si falta: 0, o la pieza más baja si está por debajo")
    anchors: list[str] = Field([], description="Piezas clavadas en el sitio durante esta simulación, sin crear juntas")
    motors: bool = Field(True, description="Usar los motores activados de las juntas")
    targets: list[Target] = Field([], description="Objetivos para esta simulación; mandan sobre los motores de las juntas")
    ramp: float = Field(0.4, ge=0, le=10, description="s que tarda un objetivo constante en alcanzarse")
    loads: list[LoadParam] = Field([], description="Fuerzas externas sobre piezas")
    initial: list[Initial] = Field([], description="Velocidades iniciales; las posiciones iniciales son las actuales")
    clutches: list[ClutchParam] = Field([], description="Embragues de joints.clutch que se aprietan o sueltan en marcha; los demás siguen como están")
    shift: ShiftParam | None = Field(None, description="Caja automática: qué embragues lleva cada marcha y cuándo cambia")
    stop_when: list[StopParam] = Field([], description="Termina antes si se cumple cualquiera")
    draft: bool = Field(False, description="Borrador: formas de choque simplificadas y paso doble. Más rápido y menos exacto")
    fps: int = Field(60, ge=10, le=240, description="Fotogramas guardados por segundo")
    timestep_ms: float | None = Field(None, ge=0.05, le=5, description="Paso de cálculo; por defecto 0,5 ms; 1 en borrador")
    title: str | None = Field(None, max_length=120)


def _ramp(a: float, b: float, seconds: float, duration: float) -> tuple[np.ndarray, np.ndarray]:
    seconds = min(seconds, duration)
    if seconds <= 0:
        return np.array([0.0]), np.array([b])
    x = np.linspace(0, 1, 33)
    return x * seconds, a + (b - a) * (x * x * (3 - 2 * x))


def _motors(doc: Document, p: SimulateParams) -> tuple[dict[str, Motor], dict[str, tuple[np.ndarray, np.ndarray]]]:
    mech = Mechanism.build(doc, anchors=p.anchors)
    given = {}
    for t in p.targets:
        if t.joint in given:
            raise A3DError("params_invalid", "Hay dos objetivos para la misma junta.", details={"joint": t.joint})
        given[t.joint] = t
    motors, signals = {}, {}
    for j in doc.joints.values():
        t = given.pop(j.id, None)
        if t is None and not (p.motors and j.motor and j.motor.enabled):
            continue
        if j.type in ("fixed", "ball"):
            raise A3DError("joint_motor", f"«{j.name}» no se puede accionar con un motor.", hint="Usa una junta de giro o de avance.")
        if any(k.id == j.id for k in mech.locked):
            continue
        base = j.motor or Motor()
        kind = (t.kind if t else None) or base.kind
        motor = base.model_copy(update={"kind": kind, "enabled": True})
        if t and t.max_force:
            motor.max_force = t.max_force
        if kind == "torque":
            unit = 1.0
        else:
            unit = math.radians(1) if DOFS[j.type][0] == "r" else MM
        now = mech.values(j)[0] if kind == "position" else 0.0
        if t and t.points:
            pts = sorted((x.t, x.value) for x in t.points)
            if pts[0][0] > 0:
                pts.insert(0, (0.0, now))
            signal = np.array([x[0] for x in pts]), np.array([x[1] for x in pts])
        else:
            goal = t.value if t and t.value is not None else base.target
            signal = _ramp(now, goal, p.ramp if kind != "torque" else 0.0, p.duration)
        if kind == "position" and j.limits:
            lo, hi = float(signal[1].min()), float(signal[1].max())
            if lo < j.limits.lower - 1e-6 or hi > j.limits.upper + 1e-6:
                raise A3DError("joint_limit", f"El objetivo de «{j.name}» sale de sus límites ({j.limits.lower:g} a {j.limits.upper:g}).",
                               hint="Ajusta el objetivo o los límites.", details={"joint": j.id, "min": lo, "max": hi})
        motors[j.id] = motor
        signals[j.id] = signal[0], signal[1] * unit
    if given:
        get_joint(doc, next(iter(given)))
    return motors, signals


def _clutches(doc: Document, p: SimulateParams) -> tuple[dict[str, tuple[np.ndarray, np.ndarray]], Shift | None]:
    have = clutches(doc)
    for cid in [*(x.clutch for x in p.clutches), *(c for g in p.shift.gears for c in g.clutches)] if p.shift else [x.clutch for x in p.clutches]:
        if cid not in have:
            raise A3DError("clutch_not_found", "Ese embrague no existe.", hint="Créalo con joints.clutch; los que hay están en joints.list.", details={"clutch": cid})
    signals = {}
    for x in p.clutches:
        points = sorted((q.t, q.value) for q in x.points)
        signals[x.clutch] = np.array([q[0] for q in points]), np.array([q[1] for q in points])
    if (s := p.shift) is None:
        return signals, None
    for jid in (s.joint, s.input):
        if jid is not None and DOFS[get_joint(doc, jid).type][:1] != "r":
            raise A3DError("params_invalid", f"«{doc.joints[jid].name}» no es un giro.", hint="El cambio mira juntas de giro.")
    for low, high in zip(s.gears, s.gears[1:], strict=False):
        if low.up is not None and high.down is not None and high.down >= low.up:
            raise A3DError("params_invalid", f"Entre «{low.name}» y «{high.name}» cambiaría sin parar: baja a {high.down:g} y sube a {low.up:g}.", hint="`down` tiene que ser menor que el `up` de la marcha anterior.")
    rad = lambda v: None if v is None else math.radians(v)  # noqa: E731
    return signals, Shift(s.joint, [Gear(g.name, set(g.clutches), rad(g.up), rad(g.down)) for g in s.gears], s.seconds, s.start, s.seconds / 4 if s.release is None else s.release, s.input)


def missed(doc: Document, motors: dict[str, Motor], signals: dict[str, tuple[np.ndarray, np.ndarray]], rec: Any, unit_of: dict[str, float]) -> list[str]:
    """Motores que no llegaron a lo pedido. El valor final solo no lo delata."""
    out = []
    for jid, motor in motors.items():
        key = {"position": "value", "velocity": "velocity"}.get(motor.kind)
        j = doc.joints[jid]
        where = {c["key"]: i for i, c in enumerate(rec.channels) if c["joint"] == jid}
        if key is None or key not in where or not rec.stable:
            continue
        goal = float(np.interp(rec.times[-1], *signals[jid])) / unit_of[jid]
        got, unit = float(rec.series[-1, where[key]]), rec.channels[where[key]]["unit"]
        if key == "velocity" and j.limits:
            value, slack = float(rec.series[-1, where["value"]]), 0.01 * max(j.limits.upper - j.limits.lower, 1e-6)
            if (goal < 0 and value <= j.limits.lower + slack) or (goal > 0 and value >= j.limits.upper - slack):
                continue  # Llegó al tope hacia el que empuja: pararse ahí es lo correcto
        if abs(got - goal) > max(0.1 * abs(goal), 0.5):
            what = "velocidad" if key == "velocity" else "posición"
            used = float(rec.peaks[where["motor"]]) if "motor" in where else 0.0
            if motor.max_force and abs(used) < 0.95 * motor.max_force:
                out.append(f"El motor de «{j.name}» no alcanzó su objetivo de {what}: acabó en {got:.3g} {unit} y se pedían {goal:.3g}. "
                           f"Usó como mucho {abs(used):.3g} de {motor.max_force:g} {rec.channels[where['motor']]['unit'].replace('*', '·')}: no le falta fuerza, sino tiempo, o cede por la rigidez o el freno puestos a mano.")
            else:
                out.append(f"El motor de «{j.name}» no alcanzó su objetivo de {what}: acabó en {got:.3g} {unit} y se pedían {goal:.3g}. "
                           "Lo frenan el rozamiento o un choque, o le falta fuerza o tiempo.")
    return out


@command("motion.simulate", "Simular movimiento", kind="control", job=True, targets=lambda p: p.anchors, examples=[
    {"duration": 2}, {"duration": 3, "anchors": ["p_base"], "targets": [{"joint": "j_jaw", "kind": "position", "points": [{"t": 0, "value": 0}, {"t": 2, "value": -30}]}]}])
def simulate_(ctx: Context, p: SimulateParams) -> dict[str, Any]:
    """Simula el ensamble con física real desde la posición actual: gravedad, masas, choques, fricción, límites y motores.
    Las piezas sin junta caen libres; `anchors` sujeta la base. Da valores finales, picos de fuerza (N) y par (N·m) por junta,
    contactos y avisos. `passed_through`: parejas que se atravesaron sin frenarse; si hay, el recorrido real acaba ahí.
    El documento no cambia: para dejar las piezas donde acabaron, motion.apply. Cómo evoluciona un dato: motion.get_series.
    `ignored_contacts`: parejas que ya se tocan en su junta y guía ella. `contact_error_mm`: error de las formas de choque
    exactas; `approximate_contacts`: piezas sin esa cota. `teeth`: lo que aguantan los dientes. Son cuerpos rígidos: orienta, no
    certifica."""
    project = ctx.app.project
    p, built, rec, summary = perform(ctx, p)
    title = p.title or time.strftime("Simulación %H:%M:%S")
    return {"run": keep(ctx, project, ctx.doc, p, title, built, rec, summary), "title": title, **summary}


def perform(ctx: Context, p: SimulateParams, doc: Document | None = None) -> tuple[SimulateParams, Built, Any, dict[str, Any]]:
    """La simulación, sin guardarla. Devuelve también los parámetros: si no caben todas las formas, pasa a borrador. `doc` es otra copia del diseño."""
    doc, store, job = doc or ctx.doc, ctx.geometry, ctx.job
    if not doc.parts:
        raise A3DError("nothing_to_simulate", "No hay piezas que simular.", hint="Importa un STEP primero.")
    for pid in [*p.anchors, *(x.part for x in p.loads)]:
        ctx.part(pid)
    motors, signals = _motors(doc, p)
    _clutches(doc, p)
    job.progress(None, "Preparando formas de choque")
    hulls = convex_parts(ctx.app.jobs, store, [x.geometry for x in doc.parts.values()], draft=p.draft, job=job,
                         names={x.geometry: x.name for x in reversed(doc.parts.values())})
    notes = sorted({n for x in doc.parts.values() for n in solid(store, x.geometry, "draft").notes})
    dt = (p.timestep_ms or (1.0 if p.draft else 0.5)) * 1e-3
    floor = None
    if p.floor:
        floor = p.floor_z if p.floor_z is not None else min(0.0, _lowest(doc, store))
    plains = {} if p.draft else smooth_parts(ctx.app.jobs, store, [x.geometry for x in doc.parts.values()], job)
    begun = job.info.progress or 0.0  # Si hubo que calcular formas, la barra ya va por ahí.
    job.progress(None, "Montando el modelo físico")
    def roughen() -> None:
        """Ni con todo el sitio caben: antes que negarse, un borrador que lo diga."""
        nonlocal p, plains
        p, plains = p.model_copy(update={"draft": True}), {}
        hulls.update({g: [solid(store, g, "draft").hull] for g in hulls})
        notes.append(ROUGH)

    def make(skip: frozenset[tuple[str, str]]) -> Built:
        while True:
            try:
                return build(doc, store, hulls, dt=dt, gravity=p.gravity, floor=floor, anchors=p.anchors, motors=motors, skip=skip, check=job.check, plains=plains)
            except A3DError as exc:
                if exc.code != "too_many_pairs" or p.draft:
                    raise
                roughen()

    built = make(frozenset())
    fine: set[str] = set()  # geometrías que en borrador se calcularon con su forma de verdad

    def refine(pids: set[str]) -> bool:
        """En borrador, da su forma de verdad a las piezas cuya envolvente choca donde la pieza no llega. False si ya la tenían."""
        more = {doc.parts[x].geometry for x in pids} - fine if p.draft else set()
        if not more:
            return False
        job.progress(None, "Afinando la forma de unas piezas")
        hulls.update(convex_parts(ctx.app.jobs, store, sorted(more), draft=False, job=job, names={x.geometry: x.name for x in reversed(doc.parts.values())}))
        fine.update(more)
        return True

    while built.false_start and refine(built.false_start):
        built = make(frozenset())
    moving = [i for i in range(1, built.model.nbody)]
    if not moving:
        raise A3DError("nothing_moves", "Todas las piezas están fijas: no hay nada que simular.",
                       hint="Quita algún anclaje o cambia una unión fija por otra junta.")
    unit_of = {j.id: math.radians(1) if DOFS[j.type][:1] == "r" else MM for j in doc.joints.values()}
    for i in p.initial:
        if not DOFS[get_joint(doc, i.joint).type] or doc.joints[i.joint].type == "ball":
            raise A3DError("params_invalid", f"«{doc.joints[i.joint].name}» no admite velocidad inicial.")
    names = {(c["joint"], c["key"]) for c in channels_of(built)}
    for s in p.stop_when:
        get_joint(doc, s.joint)
        if (s.joint, s.channel) not in names:
            raise A3DError("params_invalid", f"«{doc.joints[s.joint].name}» no tiene el dato «{s.channel}».")
        if s.above is None and s.below is None:
            raise A3DError("params_invalid", "Una condición de parada necesita `above` o `below`.")
    index = {pid: i for i, pid in enumerate(built.parts)}
    plan = Plan(p.duration, p.fps, signals,
                [Load(index[x.part], np.array(x.force, float), np.array(x.torque, float), x.start, x.end, _push_point(doc, x)) for x in p.loads],
                [Stop(s.joint, s.channel, s.above, s.below) for s in p.stop_when],
                {i.joint: i.velocity * unit_of[i.joint] for i in p.initial})
    skip: frozenset[tuple[str, str]] = frozenset()
    tell = lambda f, t: job.progress(begun + (1 - begun) * f, f"{t:.2f} de {p.duration:g} s".replace(".", ","))  # noqa: E731
    for attempt in range(5):
        plan.clutches, plan.shift = _clutches(doc, p)  # Cada intento empieza en la primera marcha
        try:
            rec = simulate(built, plan, tell, doc)
        except A3DError as exc:
            if exc.code != "too_many_pairs" or p.draft or attempt == 4:
                raise
            roughen()
            built = make(skip)
            continue
        fake = phantoms(doc, store, built, rec, CLOSE if p.draft else PHANTOM)
        if fake and attempt < 4 and refine({x for a, b, _ in fake for x in (a, b)}):
            built = make(skip)
            continue
        # Entre piezas del mismo mecanismo se puede prescindir de un choque falso; una pieza suelta se caería.
        linked = {(a, b) for a, b, _ in fake if built.mech.component[built.mech.body_of[a]] == built.mech.component[built.mech.body_of[b]]}
        if not linked or attempt == 4:
            break
        skip |= linked
        job.progress(None, "Repitiendo sin choques falsos")
        built = make(skip)
    label = lambda a, b: f"«{doc.parts[a].name}» y «{doc.parts[b].name}»"  # noqa: E731
    notes += [f"{label(a, b)} chocan con sus formas simplificadas, pero las piezas reales pasan a {gap:.1f} mm: ese contacto no es fiable."
              for a, b, gap in fake]
    crossed: list[tuple[str, str, float]] = []
    if unchecked := sorted(skip | set(built.guided)):
        job.progress(None, "Comprobando con la geometría real")
        crossed = crossings(doc, store, rec, built.parts, unchecked)
        notes += [f"{label(a, b)} se atraviesan desde t = {t:.2f} s: en la realidad chocarían y el movimiento se detendría." for a, b, t in crossed]
        clear = [x for x in sorted(skip) if x not in {(a, b) for a, b, _ in crossed}]
        if clear:
            notes.append("Se comprobó con la geometría real que no se tocan, y se descartó su choque aproximado: "
                         + "; ".join(label(a, b) for a, b in clear) + ".")
    notes += missed(doc, motors, signals, rec, unit_of)
    if motors:
        driven = set(motors).union(*(chain(doc, k) for k in motors))
        if idle := [jm.joint.name for jm in built.joints if jm.joint.id not in driven]:
            notes.append(f"Sin motor ni objetivo, estas juntas se mueven libres por su peso: {', '.join(idle[:8])}{'…' if len(idle) > 8 else ''}. Para que aguanten, dales un objetivo con su valor actual.")
    summary = summarize(doc, built, rec, draft=p.draft, notes=notes)
    summary["passed_through"] = [{"a": a, "b": b, "names": [doc.parts[a].name, doc.parts[b].name], "first_s": round(t, 3)} for a, b, t in crossed]
    for item in [*summary["contacts"], *summary["passed_through"]]:
        item["joints_at_first"] = _where(built, rec, item["first_s"])
    return p, built, rec, summary


def keep(ctx: Context, project: Any, doc: Document, p: SimulateParams, title: str, built: Built, rec: Any, summary: dict[str, Any], instead: bool = False) -> str:
    """La guarda con el proyecto, para verla en el visor. Con `instead`, en lugar de la anterior del mismo título."""
    run_id, created = new_id("run"), time.time()
    raw = encode(run_id, title, design_key(doc), created, p.model_dump(exclude_defaults=True), built, rec, summary)
    with ctx.app.bus.lock:
        if ctx.app.project is not project:
            raise A3DError("project_changed", "Se abrió otro proyecto mientras se simulaba.", hint="Vuelve a simular.")
        if instead:
            for k in [k for k, v in project.results.items() if k.startswith("motion/") and header(v)[0]["title"] == title]:
                del project.results[k]
        project.results[f"motion/{run_id}"] = raw
        old = sorted((header(v)[0]["created"], k) for k, v in project.results.items() if k.startswith("motion/"))
        for _, k in old[:-KEEP]:
            del project.results[k]
        project.touch()
    ctx.app.publish_project(ctx.actor)
    ctx.emit("motion.finished", {"run": run_id, "stable": rec.stable, "draft": p.draft})
    return run_id


def _where(built: Any, rec: Any, t: float) -> dict[str, float]:
    """Cuánto llevaba cada junta que se movió cuando empezó algo: es lo que dice en qué punto del recorrido hay un choque."""
    frame = int(np.argmin(np.abs(rec.times - t)))
    out = {}
    for jm in built.joints:
        i = next(i for i, c in enumerate(rec.channels) if c["joint"] == jm.joint.id and c["key"] == "value")
        if np.ptp(rec.series[:, i]) > 0.1:
            out[jm.joint.name] = round(float(rec.series[frame, i]), 2)
    return out


def _lowest(doc: Document, store: Any) -> float:
    low = math.inf
    for p in doc.parts.values():
        m = pose_matrix(p.pose)
        low = min(low, float((solid(store, p.geometry, "draft").hull @ m[2, :3]).min() + m[2, 3]))
    return low


def _raw(ctx_app: Any, run: str | None) -> bytes:
    runs = {k.removeprefix("motion/"): v for k, v in ctx_app.project.results.items() if k.startswith("motion/")}
    if run is None and runs:
        run = max(runs, key=lambda k: header(runs[k])[0]["created"])
    if run is None or run not in runs:
        raise A3DError("run_not_found", "Esa simulación no existe." if run else "Todavía no hay simulaciones.", status=404,
                       hint="Lanza una con motion.simulate o mira motion.list_runs.", details={"known": list(runs)})
    return runs[run]


def _list(app: Any) -> list[dict[str, Any]]:
    key = design_key(app.project.document)
    out = []
    for name, raw in app.project.results.items():
        if not name.startswith("motion/"):
            continue
        try:
            head = header(raw)[0]
        except A3DError:
            continue
        s = head["summary"]
        out.append({"run": head["id"], "title": head["title"], "created": head["created"], "duration_s": s["duration_s"],
                    "stable": s["stable"], "draft": s["draft"], "stale": head["design"] != key, "bytes": len(raw)})
    return sorted(out, key=lambda r: -r["created"])


class RunParams(Params):
    run: str | None = Field(None, description="Id de la simulación; si falta, la última")


@command("motion.list_runs", "Listar simulaciones")
def list_runs(ctx: Context) -> list[dict[str, Any]]:
    """Simulaciones guardadas en el proyecto, la más reciente primero. `stale` indica que el diseño cambió después."""
    return _list(ctx.app)


@command("motion.get_result", "Leer simulación")
def get_result(ctx: Context, p: RunParams) -> dict[str, Any]:
    """Resumen de una simulación: el mismo que devolvió motion.simulate, y los datos disponibles para motion.get_series."""
    head = header(_raw(ctx.app, p.run))[0]
    return {"run": head["id"], "title": head["title"], "params": head["params"],
            "stale": head["design"] != design_key(ctx.doc), **head["summary"],
            "channels": [f"{c['joint']}/{c['key']}".strip("/") for c in head["channels"]]}


class SeriesParams(RunParams):
    joint: str | None = Field(None, description="Id de la junta; null para la energía total")
    channel: str = Field("value", description="value, velocity, force, torque, motor, value2, velocity2 o energy")
    points: int = Field(40, ge=5, le=400, description="Puntos como máximo; se conservan los picos")
    start: float = Field(0, ge=0, description="s")
    end: float | None = Field(None, description="s")


@command("motion.get_series", "Consultar una serie", examples=[{"joint": "j_jaw", "channel": "force", "points": 30}])
def get_series(ctx: Context, p: SeriesParams) -> dict[str, Any]:
    """Evolución de un dato de la simulación, reducida a pocos puntos [t, valor] sin perder los picos."""
    run = decode(_raw(ctx.app, p.run))
    joint = p.joint or ""
    channel = "energy" if not joint else p.channel
    col = next((i for i, c in enumerate(run.head["channels"]) if c["joint"] == joint and c["key"] == channel), None)
    if col is None:
        raise A3DError("channel_not_found", "Esa simulación no tiene ese dato.",
                       details={"available": [f"{c['joint']}/{c['key']}".strip("/") for c in run.head["channels"]]})
    on = run.times >= p.start
    if p.end is not None:
        on &= run.times <= p.end
    if on.sum() < 2:
        raise A3DError("params_invalid", "El intervalo no contiene datos.", details={"duration_s": float(run.times[-1])})
    t, v = run.times[on], run.series[on, col]
    return {"run": run.head["id"], "joint": p.joint, "channel": channel, "unit": run.head["channels"][col]["unit"],
            "min": float(v.min()), "max": float(v.max()), "mean": float(v.mean()), "points": reduce_series(t, v, p.points)}


class PosesParams(RunParams):
    time: float = Field(description="s")
    parts: list[str] | None = Field(None, description="Limitar a estas piezas")


@command("motion.get_poses", "Poses en un instante")
def get_poses(ctx: Context, p: PosesParams) -> dict[str, Any]:
    """Dónde está cada pieza en un instante de la simulación: posición en mm y cuaternión [x, y, z, w]."""
    run = decode(_raw(ctx.app, p.run))
    i = int(np.argmin(np.abs(run.times - p.time)))
    want = set(p.parts or run.head["parts"])
    return {"time": float(run.times[i]), "poses": {pid: {"position": [round(float(x), 3) for x in q[:3]], "quat": [round(float(x), 6) for x in q[3:]]}
                                                  for pid, q in zip(run.head["parts"], run.poses[i], strict=True) if pid in want}}


class ApplyParams(RunParams):
    time: float | None = Field(None, description="s; si falta, el final")


@command("motion.apply", "Dejar las piezas como en la simulación", kind="edit")
def apply(ctx: Context, p: ApplyParams) -> dict[str, Any]:
    """Coloca las piezas como estaban en un instante de la simulación. Se puede deshacer."""
    run = decode(_raw(ctx.app, p.run))
    i = len(run.times) - 1 if p.time is None else int(np.argmin(np.abs(run.times - p.time)))
    moved = 0
    for pid, q in zip(run.head["parts"], run.poses[i].astype(float), strict=True):
        if pid in ctx.doc.parts:
            ctx.doc.parts[pid].pose = Pose(position=tuple(q[:3].tolist()), quat=tuple(q[3:].tolist()))
            moved += 1
    refresh_values(ctx.doc)
    # La física deja pasar un tope unas décimas: guardada así, la posición no valdría para empezar otra simulación.
    for j in ctx.doc.joints.values():
        if not DOFS[j.type] or (lim := limits_of(j)[0]) is None:
            continue
        if 1e-3 < max(lim.lower - j.value, j.value - lim.upper) <= max(0.03 * (lim.upper - lim.lower), 0.05):
            mech = Mechanism.build(ctx.doc, prefer=j.id)
            target = mech.values(j)
            target[0] = min(max(j.value, lim.lower), lim.upper)
            mech.apply(mech.solve(j, target)[0])
            refresh_values(ctx.doc)
    return {"time": float(run.times[i]), "parts": moved}


class PlaybackParams(RunParams):
    action: Literal["play", "pause", "seek"] = "play"
    time: float | None = Field(None, ge=0, description="s; con play, desde dónde empieza")
    speed: float = Field(1.0, gt=0, le=8, description="1 = tiempo real, 0.25 = cámara lenta")


@command("motion.playback", "Reproducir simulación", kind="session", examples=[{"action": "play", "speed": 0.5}, {"action": "seek", "time": 1.2}])
def playback(ctx: Context, p: PlaybackParams) -> dict[str, Any]:
    """Enseña una simulación al usuario en el visor: reproducir, pausar o ir a un instante. Cambia al banco Mover."""
    head = header(_raw(ctx.app, p.run))[0]
    ctx.session.mode = "motion"
    ctx.emit("motion.playback", {"run": head["id"], "action": p.action, "time": p.time, "speed": p.speed})
    return {"run": head["id"], "duration_s": head["summary"]["duration_s"]}


class DeleteRunParams(Params):
    run: str


@command("motion.delete_run", "Borrar simulación", kind="control")
def delete_run(ctx: Context, p: DeleteRunParams) -> dict[str, Any]:
    """Quita del proyecto una simulación guardada. Se puede volver a calcular."""
    _raw(ctx.app, p.run)
    del ctx.app.project.results[f"motion/{p.run}"]
    ctx.app.project.touch()
    ctx.app.publish_project(ctx.actor)
    ctx.emit("motion.finished", {"run": None})
    return {"deleted": p.run}


@router.get("/runs")
def http_runs(request: Request) -> list[dict[str, Any]]:
    return _list(request.app.state.runtime)


@router.get("/runs/{run}")
def http_run(run: str, request: Request) -> Response:
    """Resultado completo en formato A3DS (ver simulate.py)."""
    if not re.fullmatch(r"run_[0-9a-f]{8}", run):
        raise A3DError("run_not_found", "Esa simulación no existe.", status=404)
    return Response(_raw(request.app.state.runtime, run), media_type="application/octet-stream",
                    headers={"Cache-Control": "private, max-age=31536000, immutable"})
