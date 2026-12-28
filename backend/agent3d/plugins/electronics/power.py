"""Tensiones y corrientes del montaje: pilas que se cansan, motores que tiran más cuando se frenan y puentes que se quedan volts.

Es corriente continua por nudos, resuelta de nuevo en cada tramo de la física (5 ms). Dentro del tramo, cada combinación de
pines altos y bajos se resuelve una vez y pesa lo que duró: así el PWM sale bien sin seguirlo pulso a pulso. No es SPICE: no hay
condensadores ni bobinas, y lo que no tiene hoja de datos es supuesto (véase la ficha de cada componente).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import numpy as np

from .actuators import Brushless, Charger, Esc, Regulator, Relay
from .net import Circuit, logic_volts
from .parts import Battery, Bridge, Motor, Servo
from .senses import Current, Sensor
from .steppers import StepDriver

LEAK = 1e-7  # S a la referencia: lo que queda suelto acaba en 0 V
FEED_OHMS = {5: 0.1, 3.3: 0.5}  # salidas de una placa alimentada por USB
PIN_OHMS = 25.0  # salida de un pin de la placa
PIN_MA = 40.0  # lo más que aguanta un pin de un ATmega328P
USB_MA = 500.0
MAX_MIXES = 16  # combinaciones de pines distintas en un tramo

Levels = dict[str, int | None]


@dataclass
class Branch:
    """Corriente de `a` a `b` = g · (Va − Vb − volts). Un diodo solo conduce hacia `b`."""

    a: int
    b: int
    ohms: float
    volts: float = 0.0
    diode: bool = False
    on: bool = True
    tag: tuple[str, str] = ("", "")


def solve(count: int, branches: list[Branch]) -> tuple[np.ndarray, list[float]]:
    """Tensión de cada nudo y corriente de cada rama."""
    for tries in range(60):
        m, rhs = np.eye(count) * LEAK, np.zeros(count)
        for x in branches:
            if not x.on or x.a == x.b:
                continue
            g = 1 / x.ohms
            m[x.a, x.a] += g
            m[x.b, x.b] += g
            m[x.a, x.b] -= g
            m[x.b, x.a] -= g
            rhs[x.a] += g * x.volts
            rhs[x.b] -= g * x.volts
        v = np.linalg.solve(m, rhs)
        # Un diodo que se contradice cambia de estado; de uno en uno, el peor primero, para no dar vueltas.
        worst, by = None, 1e-9
        for x in branches:
            if x.diode:
                excess = float(v[x.a] - v[x.b]) - x.volts
                wrong = -excess if x.on else excess
                if wrong > by:
                    worst, by = x, wrong
        if worst is None or tries == 59:
            break
        worst.on = not worst.on
    return v, [float(v[x.a] - v[x.b] - x.volts) / x.ohms if x.on else 0.0 for x in branches]


def fed_pin(spec: dict[str, Any]) -> str | None:
    """Por qué pin se alimenta un sensor."""
    return next((x for x in ("VCC", "VIN", "5V", "3V3") if spec["pins"].get(x, {}).get("role") == "power"), None)


@dataclass
class Grid:
    """El circuito de potencia de un montaje. `parts` son los componentes vivos: aquí se les pregunta y se les cuenta."""

    circuit: Circuit
    parts: dict[str, Any]
    pins: dict[str, list[str]] = field(default_factory=dict)  # placa → pines que mandan corriente o señales de un puente

    def __post_init__(self) -> None:
        c = self.circuit
        self.nets = {net: i for i, net in enumerate(c.nets)}
        self.at = {end: self.nets[net] for net, ends in c.nets.items() for end in ends}
        self.inputs: dict[str, str | None] = {}  # entrada de un puente → pin de placa que manda en ella
        self.loads: list[str] = []  # pines de placa que alimentan algo directamente
        for cid, part in self.parts.items():
            if isinstance(part, Bridge | Relay):
                self.inputs |= {end: c.driver(end) for end in c.with_role(cid, "signal")}
        for ends in c.nets.values():
            if any(c.info(e)["role"] in ("motor", "output") for e in ends):
                self.loads += [e for e in ends if c.info(e)["role"] == "gpio"]
        self.volts = np.zeros(len(self.nets))
        self.peaks: dict[str, float] = {}

    @property
    def watched(self) -> set[str]:
        """Pines de placa cuyos flancos hacen falta."""
        return {d for d in self.inputs.values() if d} | set(self.loads)

    def between(self, a: str, b: str) -> float:
        return float(self.volts[self.at[a]] - self.volts[self.at[b]])

    # --- Un tramo --------------------------------------------------------------------------------

    def step(self, seconds: float, on: dict[str, bool], mixes: list[tuple[Levels, float]]) -> None:
        """`mixes`: cómo estuvieron los pines y qué parte del tramo, de más a menos. `on`: qué placas tienen corriente."""
        volts, flows = np.zeros(len(self.nets)), {}
        self.peaks = {}
        for levels, share in mixes:
            v, now = self._mix(on, levels)
            volts += v * share
            for tag, amps in now.items():
                flows[tag] = flows.get(tag, 0.0) + amps * share
                self.peaks[".".join(tag)] = max(self.peaks.get(".".join(tag), 0.0), abs(amps))
        self.volts = volts
        for cid, part in self.parts.items():
            if isinstance(part, Battery):
                part.drain(flows.get((cid, ""), 0.0), self.between(f"{cid}.POS", f"{cid}.NEG"), seconds)
            elif isinstance(part, Esc):
                part.volts = self.between(f"{cid}.VBAT", f"{cid}.GBAT")
            elif isinstance(part, Brushless):
                continue  # Lo alimenta su variador
            elif isinstance(part, Relay):
                part.volts = self.between(f"{cid}.VCC", f"{cid}.GND")
                part.decide(self._seen(f"{cid}.IN", mixes[0][0]))
            elif isinstance(part, Regulator):
                part.volts, part.out = self.between(f"{cid}.IN+", f"{cid}.IN-"), self.between(f"{cid}.OUT+", f"{cid}.OUT-")
                part.amps = abs(flows.get((cid, "out"), 0.0))
            elif isinstance(part, Charger):
                part.volts, part.cell = self.between(f"{cid}.IN+", f"{cid}.IN-"), self.between(f"{cid}.B+", f"{cid}.B-")
                part.amps = abs(flows.get((cid, "out"), 0.0))
            elif isinstance(part, Motor):
                part.feel(flows.get((cid, ""), 0.0), self.between(f"{cid}.M1", f"{cid}.M2"), sum(s for levels, s in mixes if self._closed(cid, levels)))
                if part.cpr:
                    part.vcc = self.between(f"{cid}.VCC", f"{cid}.GND")
            elif isinstance(part, Servo):
                part.volts = self.between(f"{cid}.VCC", f"{cid}.GND")
            elif isinstance(part, Sensor) and (fed := fed_pin(self.circuit.spec(cid))):
                part.volts = self.between(f"{cid}.{fed}", f"{cid}.GND")
                if isinstance(part, Current):
                    part.amps, part.bus = flows.get((cid, "shunt"), 0.0), self.between(f"{cid}.VIN-", f"{cid}.GND")
            elif isinstance(part, StepDriver):
                part.volts = self.between(f"{cid}.{part.supply[0]}", f"{cid}.{part.supply[1]}")
            elif isinstance(part, Bridge):
                part.volts, part.logic = self.between(f"{cid}.{part.spec['supply']}", f"{cid}.GND"), self.between(f"{cid}.{part.spec['logic']}", f"{cid}.GND")
                part.amps = {out: flows.get((cid, out), 0.0) for out in part.outs}
                part.peak = max((self.peaks.get(f"{cid}.{out}", 0.0) for out in part.outs), default=0.0)

    def _closed(self, cid: str, levels: Levels) -> bool:
        """Con los pines así, el motor está unido a algo por los dos lados: ni suelto ni con el puente abierto."""
        for end in (f"{cid}.M1", f"{cid}.M2"):
            tied = False
            for other in self.circuit.nets[self.circuit.net(end)]:
                oid, _, pin = other.partition(".")
                part, role = self.parts.get(oid), self.circuit.info(other)["role"]
                tied |= role in ("source", "ground") or role == "gpio" and levels.get(other) is not None or isinstance(part, Bridge) and self._order(oid, part, pin, levels) is not None
            if not tied:
                return False
        return True

    def _level(self, end: str, levels: Levels, default: int) -> int:
        """Qué lee una entrada digital: lo que manda la placa, la tensión fija a la que esté unida, o lo que tenga de fábrica."""
        if (driver := self.inputs.get(end)) is not None:
            return levels.get(driver) or 0
        mates = [self.circuit.info(o)["role"] for o in self.circuit.nets[self.circuit.net(end)] if o != end]
        return 1 if "source" in mates else 0 if "ground" in mates else default

    def _seen(self, end: str, levels: Levels) -> int | None:
        """Lo que hay en una entrada: el pin de placa que la manda, la tensión fija a la que esté unida o, suelta, nada."""
        if (driver := self.inputs.get(end)) is not None:
            return levels.get(driver)
        mates = [self.circuit.info(o)["role"] for o in self.circuit.nets[self.circuit.net(end)] if o != end]
        return 1 if "source" in mates else 0 if "ground" in mates else None

    def _order(self, cid: str, part: Bridge, out: str, levels: Levels) -> int | None:
        """Qué hace una salida del puente: 1 arriba, 0 abajo, None suelta."""
        if out not in part.outs or not part.works:
            return None
        enable, entry = part.outs[out]
        return self._level(f"{cid}.{entry}", levels, 0) if self._level(f"{cid}.{enable}", levels, 1) else None

    def _mix(self, on: dict[str, bool], levels: Levels) -> tuple[np.ndarray, dict[tuple[str, str], float]]:
        c, at, x = self.circuit, self.at, []
        for cid in c.data.components:
            if c.spec(cid)["kind"] == "board" and on.get(cid) and cid not in c.shorted:
                ground = at[c.with_role(cid, "ground")[0]]
                x += [Branch(ground, at[e], FEED_OHMS.get(c.info(e)["volts"], 0.5), -c.info(e)["volts"], tag=(cid, "feed")) for e in c.with_role(cid, "source")]
        for end in self.loads:
            cid, level = end.partition(".")[0], levels.get(end)
            if level is not None and on.get(cid):
                x.append(Branch(at[c.with_role(cid, "ground")[0]], at[end], PIN_OHMS, -logic_volts(c.spec(cid)["board"]) * level, tag=(cid, end.partition(".")[2])))
        lean: list[tuple[Branch, float, str, str]] = []  # Lo que pide una corriente y no una resistencia
        for cid, part in self.parts.items():
            pin = lambda name, cid=cid: at[f"{cid}.{name}"]  # noqa: E731
            if isinstance(part, Battery):
                x.append(Branch(pin("NEG"), pin("POS"), part.ohms, -part.emf, tag=(cid, "")))
            elif isinstance(part, Esc):
                lean.append((Branch(pin("VBAT"), pin("GBAT"), 1e6, tag=(cid, "")), part.wants / 1000, f"{cid}.VBAT", f"{cid}.GBAT"))
                x.append(Branch(pin("GND"), pin("5V"), 0.5, -min(5.0, max(0.0, self.between(f"{cid}.VBAT", f"{cid}.GBAT") - 1.0)), diode=True))
            elif isinstance(part, Brushless):
                continue
            elif isinstance(part, Relay):
                part.decide(self._seen(f"{cid}.IN", levels))
                x.append(Branch(pin("COM"), pin(part.closed), 0.05, 0.0))
                lean.append((Branch(pin("VCC"), pin("GND"), 1e6, tag=(cid, "")), part.wants / 1000, f"{cid}.VCC", f"{cid}.GND"))
            elif isinstance(part, Regulator):
                lean.append((Branch(pin("IN+"), pin("IN-"), 1e6, tag=(cid, "")), part.wants / 1000, f"{cid}.IN+", f"{cid}.IN-"))
                fed = self.between(f"{cid}.IN+", f"{cid}.IN-")
                part.volts = fed
                x.append(Branch(pin("OUT-"), pin("OUT+"), 0.05, -part.target, diode=True, tag=(cid, "out")))
            elif isinstance(part, Charger):
                part.volts = self.between(f"{cid}.IN+", f"{cid}.IN-")
                lean.append((Branch(pin("IN+"), pin("IN-"), 1e6, tag=(cid, "")), part.wants / 1000, f"{cid}.IN+", f"{cid}.IN-"))
                if part.powered:
                    x.append(Branch(pin("B-"), pin("B+"), part.ohms, -part.spec["full_V"], diode=True, tag=(cid, "out")))
            elif isinstance(part, Motor):
                x.append(Branch(pin("M1"), pin("M2"), part.ohms, part.k * part.speed, tag=(cid, "")))
                if part.cpr:
                    lean.append((Branch(pin("VCC"), pin("GND"), 1e6, tag=(cid, "encoder")), part.wants / 1000, f"{cid}.VCC", f"{cid}.GND"))
            elif isinstance(part, Servo):
                lean.append((Branch(pin("VCC"), pin("GND"), 1e6, tag=(cid, "")), part.wants / 1000, f"{cid}.VCC", f"{cid}.GND"))
            elif isinstance(part, Sensor):
                if isinstance(part, Current):
                    x.append(Branch(pin("VIN+"), pin("VIN-"), 0.1, 0.0, tag=(cid, "shunt")))
                if part.wants and (fed := fed_pin(c.spec(cid))):
                    lean.append((Branch(pin(fed), pin("GND"), 1e6, tag=(cid, "")), part.wants / 1000, f"{cid}.{fed}", f"{cid}.GND"))
            elif isinstance(part, StepDriver):
                lean.append((Branch(pin(part.supply[0]), pin(part.supply[1]), 1e6, tag=(cid, "")), part.wants / 1000, f"{cid}.{part.supply[0]}", f"{cid}.{part.supply[1]}"))
            elif isinstance(part, Bridge):
                s, ground, supply, logic = part.spec, pin("GND"), pin(part.spec["supply"]), pin(part.spec["logic"])
                lean.append((Branch(supply, ground, 1e6, tag=(cid, "idle")), s["idle_mA"] / 1000, f"{cid}.{s['supply']}", f"{cid}.GND"))
                if part.regulator:  # Baja la tensión de los motores a 5 V; con menos de 7 da lo que puede
                    x.append(Branch(ground, logic, 0.5, -min(5.0, max(0.0, self.between(f"{cid}.{s['supply']}", f"{cid}.GND") - s["dropout_V"])), diode=True))
                for out in part.outs:
                    o, order = pin(out), self._order(cid, part, out, levels)
                    if order == 1:
                        x.append(Branch(supply, o, s["high_ohms"], s["drop_V"], diode=True, tag=(cid, out)))
                    elif order == 0:
                        x.append(Branch(o, ground, s["low_ohms"], s["drop_V"], diode=True, tag=(cid, out)))
                    x += [Branch(o, supply, s["flyback_ohms"], s["flyback_V"], diode=True, on=False), Branch(ground, o, s["flyback_ohms"], s["flyback_V"], diode=True, on=False)]
        x += [b for b, *_ in lean]
        v, amps = solve(len(self.nets), x)
        for _ in range(3 if lean else 0):
            for b, want, plus, minus in lean:
                b.ohms = max(float(v[at[plus]] - v[at[minus]]), 0.3) / max(want, 1e-6)
            v, amps = solve(len(self.nets), x)
        out: dict[tuple[str, str], float] = {}
        for b, i in zip(x, amps, strict=True):
            if b.tag[0]:
                out[b.tag] = out.get(b.tag, 0.0) + i
        return v, out


def mixes(before: Levels, edges: dict[str, list[tuple[int, float]]], begin: float, end: float) -> tuple[list[tuple[Levels, float]], Levels]:
    """Reparte un tramo (µs) entre las combinaciones de pines que hubo. Devuelve también cómo acabaron."""
    level, total = dict(before), end - begin
    if total <= 0:
        return [(level, 1.0)], level
    spans: dict[tuple[tuple[str, int | None], ...], float] = {}
    at = begin
    for when, pin, value in sorted((t, pin, v) for pin, list_ in edges.items() if pin in before for v, t in list_):
        when = min(max(when, at), end)
        key = tuple(level.items())
        spans[key] = spans.get(key, 0.0) + when - at
        at, level[pin] = when, value
    key = tuple(level.items())
    spans[key] = spans.get(key, 0.0) + end - at
    kept = sorted(((k, t) for k, t in spans.items() if t > 0), key=lambda x: -x[1])[:MAX_MIXES]
    whole = sum(t for _, t in kept)
    return [(dict(k), t / whole) for k, t in kept], level
