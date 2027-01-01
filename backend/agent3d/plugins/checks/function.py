"""Prueba de función: repite una simulación y mira si el mecanismo hace lo que se le pide.

El movimiento se copia de una simulación ya hecha (motion.simulate) y las condiciones las escribe quien pide la pieza. Empieza siempre con las piezas en su
montaje, no donde la persona las haya dejado: así la respuesta solo cambia si cambia el diseño.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any, Literal

import numpy as np
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator
from pydantic.json_schema import SkipJsonSchema
from scipy.spatial.transform import Rotation

from ...core.bus import Context
from ...core.errors import A3DError
from ...core.models import Document
from ...core.project import clone_document
from ..motion.run import SimulateParams, keep, perform
from ..motion.simulate import decode, design_key

LONGEST = 120.0  # s, lo que admite una simulación
CLOSE_MM, CLOSE_DEG = 0.05, 0.05  # Lo que puede diferir una pieza de su montaje al empezar
JOINT = ("value", "velocity", "force", "torque", "motor")
Of = Literal["value", "velocity", "force", "torque", "motor", "contact", "slip", "turn", "rise"]


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class Expect(Model):
    """Una condición, en un tramo de cada vuelta."""

    of: Of = Field(description="De una junta: value (grados o mm), velocity, force (N), torque (N·m) o motor. De piezas: contact = N entre `a` y `b` (sin `b`, el suelo); "
                               "slip = mm y turn = grados que se mueve `a` respecto a `b` (sin `b`, el mundo), y rise = mm que sube, desde que empieza el tramo")
    joint: str | None = None
    a: str | None = None
    b: str | None = None
    min: float | None = None
    max: float | None = None
    when: Literal["always", "sometime", "end"] = Field(description="always = en todo el tramo; sometime = en algún momento; end = al acabar el tramo")
    start: float = Field(0, ge=0, description="s desde que empieza la vuelta")
    end: float | None = Field(None, description="s; vacío = hasta que acaba la vuelta")

    @model_validator(mode="after")
    def _whole(self) -> Expect:
        if self.min is None and self.max is None:
            raise ValueError("una condición necesita `min` o `max`")
        if self.min is not None and self.max is not None and self.min > self.max:
            raise ValueError("`min` es mayor que `max`")
        if self.end is not None and self.end <= self.start:
            raise ValueError("`end` tiene que ir después de `start`")
        if (self.of in JOINT) != (self.joint is not None) or (self.of in JOINT) == (self.a is not None):
            raise ValueError(f"«{self.of}» se mide en una junta: pon solo `joint`" if self.of in JOINT else f"«{self.of}» se mide en una pieza: pon `a`, sin `joint`")
        if self.b is not None and (self.a is None or self.a == self.b or self.of == "rise"):
            raise ValueError("`b` es otra pieza con la que comparar `a`")
        return self


class Function(Model):
    """Que haga su trabajo, simulado."""

    kind: Literal["function"] = "function"
    run: str = Field("", description="Id de la simulación de motion.simulate cuyo movimiento se repite. Hazla con las piezas en su montaje. Al cambiar las condiciones, vacío = el mismo")
    expect: list[Expect] = Field(min_length=1, max_length=20, description="Lo que tiene que pasar")
    repeat: int = Field(1, ge=1, le=20, description="Vueltas seguidas, sin recolocar nada")
    motion: SkipJsonSchema[dict[str, Any]] = Field({})  # Lo rellena `run`; la IA no lo ve ni lo escribe


Tick = Callable[[float], None]
say = lambda v: "0" if abs(v) < 5e-4 else f"{v:.3g}".replace(".", ",") if abs(v) < 100 else f"{v:.0f}"  # noqa: E731


def refs(rule: Function) -> tuple[list[str], list[str]]:
    parts = [x for e in rule.expect for x in (e.a, e.b) if x]
    joints = [e.joint for e in rule.expect if e.joint]
    m = rule.motion
    try:
        parts += [*m.get("anchors", []), *(x["part"] for x in m.get("loads", []))]
        joints += [x["joint"] for x in [*m.get("targets", []), *m.get("initial", [])]]
    except (TypeError, KeyError, AttributeError):
        pass  # Lo estropeado se cuenta al probar
    return list(dict.fromkeys(parts)), list(dict.fromkeys(joints))


def name_of(rule: Function) -> str:
    n = len(rule.expect)
    return ("Hace su trabajo: una condición" if n == 1 else f"Hace su trabajo: {n} condiciones") + (f", {rule.repeat} veces seguidas" if rule.repeat > 1 else "")


def fill(ctx: Context, rule: Function, old: Any) -> Function:
    """La regla con su movimiento, sacado de la simulación o del que ya tenía."""
    if rule.run:
        raw = ctx.app.project.results.get(f"motion/{rule.run}")
        if raw is None:
            raise A3DError("run_not_found", "Esa simulación no existe.", status=404, hint="Haz una con motion.simulate y usa su `run`.")
        run = decode(raw)
        if run.head["design"] != design_key(ctx.doc):
            raise A3DError("run_stale", "El diseño cambió después de esa simulación.", hint="Repítela con motion.simulate y usa la nueva.")
        if away := _away(ctx.doc, run.head["parts"], run.poses[0]):
            raise A3DError("run_not_home", f"Esa simulación no empezó con las piezas en su montaje: {', '.join(f'«{x}»' for x in away[:4])}{' y más' if len(away) > 4 else ''}.",
                           hint="Devuélvelas con parts.reset_pose, simula otra vez y usa esa. El movimiento hasta la posición de partida forma parte de la prueba.")
        motion = {k: v for k, v in run.head["params"].items() if k not in ("title", "stop_when", "draft", "fps")}
    elif rule.motion:
        motion = rule.motion
    elif isinstance(old, Function):
        motion = old.motion
    else:
        raise A3DError("params_invalid", "Falta decir qué movimiento se prueba.", status=422, hint="Haz la simulación con motion.simulate y pon su `run`.")
    out = rule.model_copy(update={"run": "", "motion": motion})
    p = _params(out)
    late = next((e for e in rule.expect if e.start >= p.duration or (e.end or 0) > p.duration + 1e-9), None)
    if late:
        raise A3DError("params_invalid", f"Una condición mira después de acabar la vuelta, que dura {say(p.duration)} s.", status=422)
    repeated(p, rule.repeat)
    return out


def _params(rule: Function) -> SimulateParams:
    try:
        return SimulateParams.model_validate(rule.motion)
    except ValidationError as exc:
        raise A3DError("params_invalid", "El movimiento guardado de esta prueba no se entiende.", status=422, hint="Cambia el requisito con checks.update y un `run` nuevo.",
                       details=[{"at": ".".join(map(str, e["loc"])), "error": e["msg"]} for e in exc.errors()[:10]]) from exc


def _away(doc: Document, parts: list[str], poses: np.ndarray) -> list[str]:
    out = []
    for pid, q in zip(parts, poses.astype(float), strict=True):
        home = doc.parts[pid].home
        turned = np.degrees((Rotation.from_quat(home.quat).inv() * Rotation.from_quat(q[3:])).magnitude())
        if np.linalg.norm(q[:3] - np.array(home.position)) > CLOSE_MM or turned > CLOSE_DEG:
            out.append(doc.parts[pid].name)
    return out


def repeated(p: SimulateParams, times: int) -> SimulateParams:
    """El mismo movimiento, `times` veces seguidas. Lo que se mueve por puntos tiene que acabar donde empezó: si no, saltaría entre vuelta y vuelta."""
    if times == 1:
        return p
    d = p.duration
    if d * times > LONGEST:
        raise A3DError("params_invalid", f"{times} vueltas de {say(d)} s pasan de los {say(LONGEST)} s que admite una simulación.", status=422)

    def lap(points: list[Any], what: str) -> list[Any]:
        points = sorted(points, key=lambda x: x.t)
        if not points:
            return points
        first, last = points[0], points[-1]
        if last.t > d + 1e-9:
            raise A3DError("params_invalid", f"Para repetir, el movimiento de {what} tiene que caber en la vuelta de {say(d)} s.", status=422)
        if first.t + d - last.t < 1e-9 and abs(first.value - last.value) > 1e-6:
            raise A3DError("params_invalid", f"Para repetir, {what} tiene que acabar donde empieza: empieza en {say(first.value)} y acaba en {say(last.value)}.", status=422)
        return [x.model_copy(update={"t": x.t + i * d}) for i in range(times) for x in points]

    loads = [x.model_copy(update={"start": x.start + i * d, "end": x.end + i * d}) for x in p.loads if x.end <= d for i in range(times)]
    return p.model_copy(update={
        "duration": d * times,
        "targets": [t.model_copy(update={"points": lap(t.points, "una junta")}) for t in p.targets],
        "clutches": [c.model_copy(update={"points": lap(c.points, "un embrague")}) for c in p.clutches],
        "loads": loads + [x for x in p.loads if x.end > d]})


def at_home(doc: Document) -> Document:
    """Copia del diseño con todo en su montaje."""
    twin = clone_document(doc)
    for part in twin.parts.values():
        part.pose = part.home.model_copy()
    for j in twin.joints.values():
        j.value = 0.0
    return twin


def test(ctx: Context, doc: Document, rule: Function, title: str, tick: Tick) -> dict[str, Any]:
    """Simula y contesta cada condición. Lo que no se puede saber nunca cuenta como cumplido."""
    project, twin = ctx.app.project, at_home(doc)
    one = _params(rule)
    asked = repeated(one, rule.repeat).model_copy(update={"title": title, "draft": False, "stop_when": []})
    real, ctx.job.progress = ctx.job.progress, lambda f=None, *_: ctx.job.check() if f is None else tick(float(f))  # type: ignore[method-assign]
    try:
        p, built, rec, summary = perform(ctx, asked, twin)
    finally:
        ctx.job.progress = real  # type: ignore[method-assign]
    notes = [n for n in summary["warnings"] if not n.startswith("INESTABLE")][:6]
    if not rec.stable:
        return {"status": "unknown", "text": f"La simulación no es de fiar: {rec.reason}, a los {say(float(rec.times[-1]))} s.", "notes": notes}
    probe = Probe(twin, built, rec)
    rows = [judge(probe, twin, e, one.duration, rule.repeat) for e in rule.expect]
    good = sum(r["status"] == "pass" for r in rows)
    out: dict[str, Any] = {"expect": rows, "value": good, "limit": len(rows), "unit": "", "notes": notes, "estimate": True}
    bad = [r for r in rows if r["status"] == "fail"]
    if crossed := summary["passed_through"]:
        x = crossed[0]
        text = f"«{x['names'][0]}» y «{x['names'][1]}» se atraviesan a los {say(x['first_s'])} s: en la realidad chocarían ahí."
        out |= {"status": "fail", "text": " ".join([text, *(r["text"] for r in bad[:2])]), "parts": [x["a"], x["b"]], "crossed": {"a": x["a"], "b": x["b"], "at": x["first_s"]}}
    elif bad:
        out |= {"status": "fail", "text": " ".join(r["text"] for r in bad[:3]) + (f" Y {len(bad) - 3} más." if len(bad) > 3 else ""), "parts": bad[0]["parts"]}
    elif blind := [r for r in rows if r["status"] == "unknown"]:
        out |= {"status": "unknown", "text": blind[0]["text"]}
    elif p.draft:
        out |= {"status": "unknown", "text": "Cumple, pero solo en borrador: hay demasiadas formas a punto de chocar para calcularlas exactas."}
    else:
        out |= {"status": "pass", "text": ("Cumple la condición" if len(rows) == 1 else f"Cumple las {len(rows)} condiciones") + (f", {rule.repeat} veces seguidas" if rule.repeat > 1 else "") + ". Es una simulación de piezas rígidas."}
    if out["status"] == "fail":  # Para ver qué pasó
        out["run"] = keep(ctx, project, twin, p, title, built, rec, summary, instead=True)
        out["at"] = min([r["at"] for r in bad] + [x["first_s"] for x in crossed])  # Lo primero que falla
    return out


class Probe:
    """Lo que se puede preguntar a una simulación, como una serie en el tiempo."""

    def __init__(self, doc: Document, built: Any, rec: Any) -> None:
        self.doc, self.rec = doc, rec
        self.index = {pid: i for i, pid in enumerate(built.parts)}
        self.column = {(c["joint"], c["key"]): (i, c["unit"]) for i, c in enumerate(rec.channels)}
        self.silent = {frozenset(x) for x in [*built.ignored, *built.guided]}

    def _centre(self, pid: str) -> tuple[np.ndarray, Rotation]:
        q = self.rec.poses[:, self.index[pid]].astype(float)
        turn = Rotation.from_quat(q[:, 3:])
        return q[:, :3] + turn.apply(np.array(self.doc.geometries[self.doc.parts[pid].geometry].center_of_mass, float)), turn

    def _between(self, a: str, b: str | None) -> tuple[np.ndarray, Rotation]:
        """Dónde está el centro de `a` y cómo está girada, vistos desde `b`."""
        at, turn = self._centre(a)
        if b is None:
            return at, turn
        q = self.rec.poses[:, self.index[b]].astype(float)
        back = Rotation.from_quat(q[:, 3:]).inv()
        return back.apply(at - q[:, :3]), back * turn

    def read(self, e: Expect, first: int) -> tuple[np.ndarray, str] | str:
        """Valores por fotograma y unidad, o por qué no se puede saber. `first` es el fotograma en que empieza el tramo."""
        name = lambda pid: f"«{self.doc.parts[pid].name}»"  # noqa: E731
        if e.of in JOINT:
            if (e.joint, e.of) not in self.column:
                return f"«{self.doc.joints[e.joint].name}» no tiene el dato «{e.of}» en esta simulación."
            i, unit = self.column[e.joint, e.of]
            return self.rec.series[:, i].astype(float), unit
        if e.of == "contact":
            if e.b and frozenset((e.a, e.b)) in self.silent:
                return f"Entre {name(e.a)} y {name(e.b)}, unidas por una junta o que ya se tocan al empezar, no se calcula el apriete."
            pair = {self.index[e.a], self.index[e.b] if e.b else -1}
            return np.array([sum(float(np.linalg.norm(row[5:8])) for row in frame if {int(row[0]), int(row[1])} == pair) for frame in self.rec.contact_frames]), "N"
        at, turn = self._between(e.a, None if e.of == "rise" else e.b)
        if e.of == "rise":
            return at[:, 2] - at[first, 2], "mm"
        if e.of == "slip":
            return np.linalg.norm(at - at[first], axis=1), "mm"
        return np.degrees((turn[first].inv() * turn).magnitude()), "°"

    def peak(self, e: Expect) -> tuple[float, float] | None:
        """El pico entre fotogramas, que sí se vigila en cada paso: (s, valor). Solo cuenta contra un máximo."""
        if e.of in ("force", "torque", "motor") and (e.joint, e.of) in self.column:
            i, _ = self.column[e.joint, e.of]
            return float(self.rec.peak_times[i]), float(self.rec.peaks[i])
        if e.of == "contact":
            found = next((c for c in self.rec.contacts if {c["a"], c["b"]} == {e.a, e.b}), None)
            return (found["peak_at_s"], found["peak_force_N"]) if found else None
        return None


def judge(probe: Probe, doc: Document, e: Expect, lap: float, times: int) -> dict[str, Any]:
    """Una condición en todas las vueltas: se queda con la peor."""
    t, parts = probe.rec.times.astype(float), [x for x in (e.a, e.b) if x]
    if not parts and e.joint:
        j = doc.joints[e.joint]
        parts = [x for x in (j.child, j.parent) if x]
    worst: tuple[float, float, float, int] | None = None  # margen, valor, s, vuelta
    unit = ""
    for n in range(times):
        low, high = n * lap + e.start, n * lap + (lap if e.end is None else e.end)
        inside = np.flatnonzero((t >= low - 1e-6) & (t <= high + 1e-6))
        if not len(inside):
            return {"status": "unknown", "text": "No hay datos en el tramo de una condición.", "parts": parts}
        got = probe.read(e, int(inside[0]))
        if isinstance(got, str):
            return {"status": "unknown", "text": got, "parts": parts}
        v, unit = got[0][inside], got[1]
        when = t[inside]
        if e.when == "always" and e.max is not None and (top := probe.peak(e)) and low <= top[0] <= high:
            v, when = np.append(v, top[1]), np.append(when, top[0])
        margin = np.minimum(v - e.min if e.min is not None else np.inf, e.max - v if e.max is not None else np.inf)
        k = {"always": int(np.argmin(margin)), "sometime": int(np.argmax(margin)), "end": len(inside) - 1}[e.when]
        if worst is None or margin[k] < worst[0]:
            worst = float(margin[k]), float(v[k]), float(when[k]), n + 1
    margin_, value, at, turn = worst  # type: ignore[misc]
    good = margin_ >= -1e-9
    bound = f"entre {say(e.min)} y {say(e.max)}" if e.min is not None and e.max is not None else f"{say(e.min)} o más" if e.min is not None else f"{say(e.max)} como mucho"  # type: ignore[arg-type]
    shown = unit.replace("*", "·").replace("deg", "°").replace("°/s", "grados/s")
    space = "" if shown == "°" else " "
    lap_ = f", en la vuelta {turn}" if times > 1 else ""
    text = f"{_what(doc, e)}: {say(value)}{space}{shown} a los {say(at)} s{lap_}. Se pide {bound}{ {'always': ' en todo el tramo', 'sometime': ' en algún momento', 'end': ' al acabar'}[e.when] }."
    return {"status": "pass" if good else "fail", "text": text, "value": round(value, 4), "unit": unit, "at": round(at, 3), "lap": turn, "parts": parts}


def _what(doc: Document, e: Expect) -> str:
    part = lambda pid, none: f"«{doc.parts[pid].name}»" if pid else none  # noqa: E731
    if e.joint:
        label = {"value": "Posición", "velocity": "Velocidad", "force": "Fuerza", "torque": "Par", "motor": "Esfuerzo del motor"}[e.of]
        return f"{label} de «{doc.joints[e.joint].name}»"
    a = part(e.a, "")
    if e.of == "contact":
        return f"Apriete entre {a} y {part(e.b, 'el suelo')}"
    if e.of == "rise":
        return f"Lo que sube {a}"
    return f"Lo que se desliza {a} respecto a {part(e.b, 'el mundo')}" if e.of == "slip" else f"Lo que gira {a} respecto a {part(e.b, 'el mundo')}"
