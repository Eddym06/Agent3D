"""Motores paso a paso y sus controladores (ULN2003, A4988 y el puente doble de un L298N).

El motor no sabe de órdenes: mira qué bobinas tienen corriente en cada momento y su rotor va detrás de ese campo, un cuarto de
ciclo eléctrico por paso entero. Con los cables en otro orden o a un ritmo que no puede seguir hace lo que haría el de verdad:
temblar o perder pasos. No se calcula la subida de la corriente en la bobina ni la resonancia.
"""

from __future__ import annotations

import math
from typing import Any

from .kinds import StepDriverSpec

SETTLE_US = 50  # flancos más juntos que esto son un mismo cambio: un programa no escribe cuatro pines a la vez


class Stepper:
    """El rotor. `at` va en pasos enteros del eje de salida; positivo es antihorario visto desde el eje."""

    def __init__(self, spec: dict[str, Any], at: float = 0.0) -> None:
        self.spec, self.at = spec, at
        self.field: float | None = None  # grados eléctricos que mandan ahora; None: sin corriente
        self.moved_us = -1e12
        self.missed = 0
        self.stuck = False

    @property
    def angle(self) -> float:
        return self.at * 360 / self.spec["steps"]

    def pull(self, field: float | None, now_us: float) -> None:
        self.field = field
        if field is None:
            return
        turn = (field - self.at * 90) % 360
        turn -= 360 if turn > 180 else 0
        steps = turn / 90
        if abs(steps) < 1e-6:
            return
        # Media vuelta eléctrica no dice hacia dónde ir, y más deprisa que su tope no arranca: se queda temblando
        if abs(abs(turn) - 180) < 1 or abs(steps) > (now_us - self.moved_us) * self.spec["max_hz"] / 1e6 + 0.05:
            self.missed += 1
            return
        self.at += steps
        self.moved_us = now_us

    def slip(self, toward: float) -> None:
        """La carga puede con él: salta ciclos eléctricos enteros hasta donde de verdad está el eje."""
        cycles = round((toward - self.at) / 4)
        if cycles:
            self.at += 4 * cycles
            self.missed += abs(4 * cycles)

    def state(self) -> dict[str, Any]:
        return {"powered": self.field is not None, "angle_deg": round(self.angle, 2), "steps": round(self.at, 3), "missed": self.missed, "stalled": self.stuck}

    def since(self) -> dict[str, Any]:
        return {}


class StepDriver:
    """ULN2003 (cuatro salidas que tiran a masa) o A4988 (cuenta pulsos y reparte la corriente). Lo que gasta sale de sus bobinas."""

    def __init__(self, spec: dict[str, Any], how: dict[str, Any]) -> None:
        self.spec, self.how = StepDriverSpec.model_validate(spec).model_dump(exclude_none=True), how  # Las fichas sin estas claves son las de un A4988
        self.supply = (spec["supply"], "GND")
        self.volts: float | None = None
        self.index = 0.0  # A4988: pasos enteros desde que arrancó
        self.load: list[float] = []  # ohmios de cada bobina con corriente

    @property
    def wants(self) -> float:
        volts = self.volts or 0.0
        if self.spec["mode"] == "array":
            return self.spec["idle_mA"] + sum(volts / ohms * 1000 for ohms in self.load)
        amps = float(self.how.get("current", 0.0))
        return self.spec["idle_mA"] + (sum(amps**2 * ohms / 2 for ohms in self.load) / max(volts, 1.0) * 1000)

    @property
    def powered(self) -> bool:
        return (self.volts or 0.0) >= self.spec["min_V"]

    def state(self) -> dict[str, Any]:
        out = {"powered": self.powered, "volts": round(self.volts or 0.0, 2), "current_mA": round(self.wants)}
        return out if self.spec["mode"] == "array" else out | {"steps": round(self.index, 4)}

    def since(self) -> dict[str, Any]:
        return {}


class Coils:
    """Une cada motor con lo que le da corriente y sigue los flancos de los pines que mandan."""

    def __init__(self, circuit: Any, parts: dict[str, Any]) -> None:
        self.c, self.parts = circuit, parts
        self.motors = [cid for cid, p in parts.items() if isinstance(p, Stepper)]
        self.drivers = [cid for cid, p in parts.items() if isinstance(p, StepDriver)]
        self.inputs: dict[str, str] = {}  # entrada de un controlador → pin de placa que manda
        if self.motors or self.drivers:
            bridges = [cid for cid in parts if circuit.spec(cid)["kind"] == "driver"]
            for cid in [*self.drivers, *bridges]:
                for end in circuit.with_role(cid, "signal"):
                    if pin := circuit.driver(end):
                        self.inputs[end] = pin
        self.levels: dict[str, int | None] = {pin: None for pin in self.inputs.values()}
        self.pending: float | None = None  # cambio a medio escribir al acabar el tramo anterior

    @property
    def watched(self) -> set[str]:
        return set(self.levels)

    def mates(self, end: str) -> list[str]:
        return [o for o in self.c.nets[self.c.net(end)] if o != end]

    def read(self, end: str, floating: int | None) -> int | None:
        """Lo que lee una entrada: lo que manda la placa, la tensión fija a la que esté unida o, suelta, `floating`."""
        if pin := self.inputs.get(end):
            return self.levels.get(pin) or 0
        roles = [self.c.info(o)["role"] for o in self.mates(end)]
        if "source" in roles:
            return 1
        if "ground" in roles:
            return 0
        other = next((o for o in self.mates(end) if o in self.inputs), None)  # RST puenteado con SLP, y SLP a la placa
        return self.read(other, floating) if other else floating

    def enabled(self, cid: str) -> bool:
        """A4988 o DRV8825 despierto: RST no tiene resistencia que lo suba; puenteado con SLP, lo sube la de SLP."""
        rst, slp = f"{cid}.RST", f"{cid}.SLP"
        awake = self.read(slp, self.parts[cid].spec["sleep_floats"])
        reset = awake if slp in self.mates(rst) else self.read(rst, 0)
        return bool(awake) and bool(reset) and not self.read(f"{cid}.EN", 0)

    def edge(self, pin: str, value: int) -> bool:
        """Apunta un flanco. Verdadero si un A4988 ha avanzado: su campo cambia en ese instante."""
        before, self.levels[pin] = self.levels.get(pin), value
        stepped = False
        if before or not value:
            return stepped
        for cid in self.drivers:
            part = self.parts[cid]
            if part.spec["mode"] == "step" and self.inputs.get(f"{cid}.STEP") == pin and part.powered and self.enabled(cid):
                ms = "".join(str(self.read(f"{cid}.{name}", 0)) for name in part.spec["ms"])
                part.index += (1 if self.read(f"{cid}.DIR", 0) else -1) / part.spec["divisors"].get(ms, 1)
                stepped = True
        return stepped

    def _terminal(self, end: str) -> tuple[int | None, str | None]:
        """Qué tensión ve un cable del motor (1, 0 o suelto) y qué controlador se la pone."""
        for other in self.mates(end):
            cid, _, pin = other.partition(".")
            part, spec = self.parts.get(cid), self.c.spec(cid)
            if isinstance(part, StepDriver):
                if part.spec["mode"] == "array" and pin in part.spec["outputs"]:
                    on = part.powered and self.read(f"{cid}.{part.spec['outputs'][pin]}", 0)
                    return (0 if on else None), cid
                if pin == part.spec["supply"] or self.c.info(other)["role"] == "source":
                    return (1 if part.powered else None), None
            elif spec["kind"] == "driver" and pin in part.outs:
                return part.order(pin, lambda name, floating, cid=cid: self.read(f"{cid}.{name}", floating)), cid
        if any(self.c.info(o)["role"] == "source" for o in self.mates(end)):
            return 1, None
        return None, None

    def _a4988(self, cid: str) -> tuple[str, dict[str, str]] | None:
        """Si las cuatro puntas van a un A4988: cuál y a qué salida va cada una."""
        where: dict[str, tuple[str, str]] = {}
        for pin in ("A+", "A-", "B+", "B-"):
            for other in self.mates(f"{cid}.{pin}"):
                oid, _, out = other.partition(".")
                if isinstance(part := self.parts.get(oid), StepDriver) and out in part.spec.get("coils", ()):
                    where[pin] = oid, out
        ids = {oid for oid, _ in where.values()}
        return (ids.pop(), {pin: out for pin, (_, out) in where.items()}) if len(where) == 4 and len(ids) == 1 else None

    def solve(self, now_us: float) -> None:
        for cid in self.drivers:
            self.parts[cid].load = []
        for cid in self.motors:
            motor, field = self.parts[cid], None
            ohms = motor.spec["ohms"]
            if motor.spec["phases"] == "bipolar" and (found := self._a4988(cid)):
                driver, outs = found
                part = self.parts[driver]
                a, b = (outs["A+"], outs["A-"]), (outs["B+"], outs["B-"])
                coils = part.spec["coils"]
                (ca, sa), (ca2, _), (cb, sb), (cb2, _) = (coils[x] for x in (*a, *b))
                if part.powered and self.enabled(driver) and ca == ca2 and cb == cb2 and ca != cb:
                    theta = math.radians(45 + 90 * part.index)
                    wave = (math.cos(theta), math.sin(theta))
                    x, y = wave[ca] * sa, wave[cb] * sb
                    field = math.degrees(math.atan2(y, x))
                    part.load += [ohms, ohms]
            elif motor.spec["phases"] == "bipolar":
                seen = {pin: self._terminal(f"{cid}.{pin}")[0] for pin in ("A+", "A-", "B+", "B-")}
                x, y = ((seen[f"{n}+"] - seen[f"{n}-"]) if None not in (seen[f"{n}+"], seen[f"{n}-"]) else 0 for n in "AB")
                field = math.degrees(math.atan2(y, x)) if x or y else None
            else:
                common = any(self._terminal(f"{cid}.{pin}")[0] == 1 for pin in motor.spec["common"])
                x = y = 0.0
                for k, pin in enumerate(motor.spec["order"]):
                    level, driver = self._terminal(f"{cid}.{pin}")
                    if common and level == 0 and driver:
                        x, y = x + math.cos(k * math.pi / 2), y + math.sin(k * math.pi / 2)
                        self.parts[driver].load.append(ohms)
                field = math.degrees(math.atan2(y, x)) if abs(x) + abs(y) > 1e-6 else None
            motor.pull(field, now_us)

    def run(self, edges: dict[str, list[tuple[int, float]]], now_us: float, pins: dict[str, int | None]) -> None:
        """Un tramo: cada cambio en su orden, y al final el estado que dice la placa (un pin puede soltarse sin flanco)."""
        if not (self.motors or self.drivers):
            return
        events = sorted((t, pin, v) for pin in self.levels for v, t in edges.get(pin, []))
        if self.pending is not None and (not events or events[0][0] - self.pending > SETTLE_US):
            self.solve(self.pending)
        self.pending = None
        for k, (t, pin, v) in enumerate(events):
            stepped = self.edge(pin, v)
            later = events[k + 1][0] if k + 1 < len(events) else now_us
            if stepped or later - t > SETTLE_US:
                self.solve(t)
            elif k + 1 == len(events):
                self.pending = t  # El programa puede estar aún escribiendo los demás pines
        if self.pending is None:
            self.levels.update(pins)
            self.solve(now_us)
