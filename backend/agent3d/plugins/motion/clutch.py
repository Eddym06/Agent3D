"""Embragues y frenos de fricción: un par de rozamiento entre dos piezas que giran sobre el mismo eje, que se aprieta y se suelta en marcha.

Se guardan en `doc.ext["motion"]["clutches"]`. Cada uno es un tendón de MuJoCo con rozamiento seco: su longitud es el giro de una pieza respecto a la otra,
sumado por las juntas que las separan. Mientras aguanta el par, las lleva juntas; si no, resbala y da justo su par máximo.
No se modela de dónde sale la fuerza (aceite, muelle, electroimán), el rozamiento distinto parado y en marcha, ni el calor en los discos: solo cuánta energía se pierde.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

import mujoco
import numpy as np
from pydantic import Field

from ...core.bus import Context, Params, command
from ...core.errors import A3DError
from ...core.models import Document
from ...core.project import new_id
from .kinematics import DOFS, Mechanism, axes

if TYPE_CHECKING:
    from .mjc import Built

CRAWL = 1.0  # rad/s: con la salida más lenta que esto, lo que repta un embrague falsea la relación
STUCK = 0.02  # rad/s: por debajo se da por agarrado; el rozamiento de MuJoCo repta un poco aunque aguante
SAME_AXIS = 0.1  # mm


def clutches(doc: Document) -> dict[str, dict[str, Any]]:
    """Los del proyecto cuyas piezas siguen existiendo."""
    kept = doc.ext.get("motion", {}).get("clutches", {})
    return {k: c for k, c in kept.items() if c["a"] in doc.parts and (c["b"] is None or c["b"] in doc.parts)}


def spin(mech: Mechanism, a: str, b: str | None, name: str) -> dict[str, float]:
    """Giro de `a` respecto a `b` como suma de juntas: {junta: ±1}."""
    bad = lambda text, hint: A3DError("clutch_axis", f"«{name}»: {text}", hint=hint)  # noqa: E731
    one, two = mech.body_of[a], mech.body_of[b]
    if one == two:
        raise bad("esas dos piezas ya van unidas.", "Elige dos piezas que giren una respecto a la otra.")
    if mech.component[one] != mech.component[two]:
        raise bad("esas dos piezas no cuelgan del mismo mecanismo.", "Une las dos a una base común con juntas de giro.")
    path: dict[str, float] = {}
    ref = at = None
    for body, side in ((one, 1.0), (two, -1.0)):
        while (edge := mech._incoming.get(body)) is not None:
            j = edge.joint
            path[j.id] = path.get(j.id, 0.0) + side * (-1.0 if edge.flip else 1.0)
            body = edge.parent
    out = {}
    for jid, k in path.items():
        if k == 0:
            continue
        j = mech.doc.joints[jid]
        if DOFS[j.type][:1] != "r" or j.type not in ("revolute", "cylindrical"):
            raise bad(f"entre las dos está «{j.name}», que no es un giro.", "Solo puede haber juntas de giro o cilíndricas entre ellas.")
        axis, origin = axes(j)[0], np.array(j.origin, float)
        ref, at = (axis, origin) if ref is None else (ref, at)
        if abs(float(axis @ ref)) < 0.9999 or np.linalg.norm(np.cross(origin - at, ref)) > SAME_AXIS:
            raise bad(f"«{j.name}» no gira sobre el mismo eje que las demás.", "Un embrague une piezas que giran sobre un solo eje.")
        out[jid] = k * float(np.sign(axis @ ref))
    return out


@dataclass
class Plate:
    """Un embrague en marcha."""

    id: str
    name: str
    tendon: int
    torque: float  # N·m que aguanta apretado del todo
    level: float  # 0 suelto, 1 apretado
    peak: float = 0.0
    heat: float = 0.0
    slipping: float = 0.0  # s
    last: tuple[float, float] = (0.0, 0.0)  # par que `a` le pasa a `b`, N·m, y lo que resbala, rad/s

    def press(self, model: mujoco.MjModel, level: float) -> None:
        self.level = min(1.0, max(0.0, level))
        model.tendon_frictionloss[self.tendon] = self.torque * self.level

    def read(self, d: mujoco.MjData, dt: float) -> None:
        row = np.flatnonzero((d.efc_type == mujoco.mjtConstraint.mjCNSTR_FRICTION_TENDON) & (d.efc_id == self.tendon))
        pull, slip = -float(d.efc_force[row].sum()), float(d.ten_velocity[self.tendon])
        self.last = pull, slip
        self.peak = max(self.peak, abs(pull))
        if self.level > 0 and abs(slip) > STUCK:
            self.heat += abs(pull * slip) * dt
            self.slipping += dt

    @property
    def state(self) -> str:
        return "released" if self.level == 0 else "slipping" if abs(self.last[1]) > STUCK else "locked"


def add_tendons(spec: mujoco.MjSpec, doc: Document, mech: Mechanism, dt: float) -> None:
    for cid, c in clutches(doc).items():
        t = spec.add_tendon(name=f"clutch/{cid}")
        t.solref_friction, t.solimp_friction = [2 * dt, 1], [0.9999, 0.99999, 1e-3, 0.5, 2]
        for jid, k in spin(mech, c["a"], c["b"], c["name"]).items():
            t.wrap_joint(f"{jid}/0", k)


def plates(doc: Document, model: mujoco.MjModel) -> list[Plate]:
    out = []
    for cid, c in clutches(doc).items():
        plate = Plate(cid, c["name"], model.tendon(f"clutch/{cid}").id, c["torque"], float(c["on"]))
        plate.press(model, plate.level)
        out.append(plate)
    return out


@dataclass
class Gear:
    name: str
    on: set[str]
    up: float | None  # rad/s
    down: float | None


@dataclass
class Shift:
    """Cambio automático: qué embragues lleva cada marcha y a qué velocidad de la junta que se mira se pasa a la siguiente o a la anterior."""

    joint: str
    gears: list[Gear]
    seconds: float
    start: float
    release: float
    feed: str | None = None
    now: int = 0
    since: float = 0.0
    log: list[dict[str, Any]] = field(default_factory=list)
    _sum: list[float] = field(default_factory=lambda: [0.0, 0.0, 0.0])

    def choose(self, t: float, speed: float) -> None:
        if not self.log:
            self._enter(0, t, speed)
        if t < self.start or t - self.since < self.seconds:
            return
        gear, last = self.gears[self.now], len(self.gears) - 1
        if gear.up is not None and abs(speed) >= gear.up and self.now < last:
            self._enter(self.now + 1, t, speed)
        elif gear.down is not None and abs(speed) <= gear.down and self.now > 0:
            self._enter(self.now - 1, t, speed)

    def _enter(self, gear: int, t: float, speed: float) -> None:
        self.now, self.since = gear, t
        self._sum = [0.0, 0.0, 0.0]
        self.log.append({"gear": self.gears[gear].name, "at_s": round(t, 4), "speed": float(np.degrees(speed))})

    def measure(self, t: float, before: float, after: float, locked: bool) -> None:
        """La relación se mide solo con la marcha entera: todos sus embragues agarrados."""
        if not (locked and t - self.since >= self.seconds and self.gears[self.now].on and abs(after) > CRAWL):
            return
        if not self._sum[2]:
            self.log[-1]["locked_s"] = round(t - self.since, 4)
        self._sum = [self._sum[0] + before, self._sum[1] + after, self._sum[2] + 1]
        if abs(self._sum[1]) > 1e-6 * self._sum[2]:
            self.log[-1]["ratio"] = round(self._sum[0] / self._sum[1], 5)


class Control:
    """Aprieta y suelta los embragues paso a paso, y apunta lo que hacen."""

    def __init__(self, b: Built, signals: dict[str, tuple[np.ndarray, np.ndarray]], shift: Shift | None) -> None:
        self.b, self.signals, self.shift, self.time = b, signals, shift, 0.0
        self.dof = {jm.joint.id: jm.dof[0] for jm in b.joints}
        self.series: dict[str, dict[str, list[float]]] = {x.id: {"level": [], "torque": [], "slip": []} for x in b.clutches}

    def before(self, t: float) -> None:
        d, model, sh = self.b.data, self.b.model, self.shift
        if sh is not None:
            sh.choose(t, float(d.qvel[self.dof[sh.joint]]))
        for x in self.b.clutches:
            if x.id in self.signals:
                x.press(model, float(np.interp(t, *self.signals[x.id])))
            elif sh is not None:
                # El que sale suelta antes de que el que entra pueda con el par: con los dos apretados, la caja se frenaría a sí misma
                want = float(x.id in sh.gears[sh.now].on)
                takes = sh.seconds if want > x.level else sh.release
                step = (t - self.time) / takes if takes > 0 else 1.0
                x.press(model, want if t == 0 else x.level + float(np.clip(want - x.level, -step, step)))
        self.time = t

    def after(self, t: float, dt: float, qvel: np.ndarray) -> None:
        for x in self.b.clutches:
            x.read(self.b.data, dt)
        if (sh := self.shift) is not None and sh.feed:
            gear = sh.gears[sh.now]
            locked = all(x.state == "locked" for x in self.b.clutches if x.id in gear.on) and all(x.level == 0 for x in self.b.clutches if x.id not in gear.on and x.id not in self.signals)
            sh.measure(t, float(qvel[self.dof[sh.feed]]), float(qvel[self.dof[sh.joint]]), locked)

    def keep(self) -> None:
        for x in self.b.clutches:
            row = self.series[x.id]
            row["level"].append(round(x.level, 4))
            row["torque"].append(float(f"{x.last[0]:.5g}"))
            row["slip"].append(float(f"{np.degrees(x.last[1]):.5g}"))

    def report(self) -> dict[str, Any]:
        out: dict[str, Any] = {"clutches": [{"id": x.id, "name": x.name, "state": x.state, "max_torque_Nm": x.torque, "peak_torque_Nm": float(f"{x.peak:.4g}"),
                                             "slip_s": round(x.slipping, 4), "lost_J": float(f"{x.heat:.4g}")} for x in self.b.clutches]}
        if self.shift is not None:
            out["gears"] = self.shift.log
            names = [g.name for g in self.shift.gears]
            way = np.sign(np.diff([names.index(x["gear"]) for x in self.shift.log]))
            if (turns := int((way[1:] != way[:-1]).sum())) > 2:
                out["hunting"] = turns
        return out


class ClutchParams(Params):
    clutch: str | None = Field(None, description="El que se cambia; vacío = uno nuevo")
    a: str | None = Field(None, description="Pieza")
    b: str | None = Field(None, description="La otra pieza; en un freno, la carcasa. Vacío = suelo")
    torque: float | None = Field(None, gt=0, description="N·m que aguanta sin resbalar: caras × rozamiento × fuerza × radio medio")
    name: str | None = Field(None, max_length=120)
    on: bool | None = Field(None, description="Apretado al empezar")
    remove: bool = False


@command("joints.clutch", "Embrague o freno", kind="edit", targets=lambda p: [x for x in (p.a, p.b) if x],
         examples=[{"a": "p_volante", "b": "p_disco", "torque": 2.5, "name": "Embrague"}, {"clutch": "c_1a2b3c4d", "on": True}])
def clutch(ctx: Context, p: ClutchParams) -> dict[str, Any]:
    """Crea, cambia o quita un embrague o un freno de fricción entre dos piezas que giran sobre el mismo eje, sin junta entre ellas.
    En motion.simulate se aprieta y suelta en marcha con `clutches`, o como caja automática con `shift`. Fuera de la física no mueve nada."""
    doc = ctx.doc
    kept = dict(doc.ext.get("motion", {}).get("clutches", {}))
    if p.clutch is not None and p.clutch not in kept:
        raise A3DError("clutch_not_found", "Ese embrague no existe.", hint="Los que hay están en joints.list.", details={"clutch": p.clutch})
    if p.remove:
        if p.clutch is None:
            raise A3DError("params_invalid", "Falta decir qué embrague se quita.", hint="Indica `clutch`.")
        gone = kept.pop(p.clutch)
        item = None
        ctx.label = f"Quitar «{gone['name']}»"
    else:
        old = kept.get(p.clutch or "", {"id": new_id("c"), "name": "", "a": None, "b": None, "torque": None, "on": False})
        item = old | {k: getattr(p, k) for k in ("a", "b", "torque", "name", "on") if k in p.model_fields_set and (k == "b" or getattr(p, k) is not None)}
        for pid in (item["a"], item["b"]):
            if pid:
                ctx.part(pid)
        if not item["a"] or not item["torque"]:
            raise A3DError("params_invalid", "Un embrague necesita una pieza `a` y su par `torque`.", hint="En un freno, `b` es la carcasa o nada.")
        item["name"] = item["name"] or f"{doc.parts[item['a']].name} y {doc.parts[item['b']].name if item['b'] else 'suelo'}"
        spin(Mechanism.build(doc), item["a"], item["b"], item["name"])
        kept[item["id"]] = item
    doc.ext["motion"] = {**doc.ext.get("motion", {}), "clutches": kept}
    return {"clutch": item}


__all__ = ["Control", "Gear", "Plate", "Shift", "add_tendons", "clutches", "plates", "spin"]
