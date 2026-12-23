"""Une la placa emulada con la física en vivo: es el acoplamiento que `motion/live.py` llama cada pocos milisegundos.

La placa corre el tramo siguiente mientras la física calcula el suyo, y al empezar cada tramo se recoge lo que hizo en el
anterior. Los dos llevan el mismo reloj; una orden del programa llega al motor con un tramo de retraso (5 ms).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

from ...core.errors import A3DError
from ..firmware.runner import Runner, RunnerError
from .net import Circuit, review
from .parts import Lcd, Servo
from .schema import KEY, Electronics, boards, catalog, load, prop

if TYPE_CHECKING:
    from ..motion.live import Live

NAME = "electronics"
TAIL = 6000  # caracteres del monitor serie que se guardan


@dataclass
class Board:
    runner: Runner
    source: str  # huella del programa que lleva grabado
    serial: str = ""
    total: int = 0
    marked: int = 0
    pins: dict[str, str] = field(default_factory=dict)
    typed: str = ""
    zero: float | None = None  # µs de simulación en que arrancó. None: sin corriente
    t: float = 0.0
    lost: bool = False


class Bench:
    name = NAME

    def __init__(self, data: Electronics, firmware: dict[str, tuple[bytes, str]]) -> None:
        self.boards: dict[str, Board] = {}
        self.fault: str | None = None
        self.parts: dict[str, Servo | Lcd] = {}
        self.data, self.circuit = data, Circuit(data)
        self.known: Any = None  # El documento ya leído
        self.stale: set[str] = set()
        self.warnings: list[dict[str, Any]] = []
        self.led: dict[str, tuple[Any, float]] = {}  # Última orden dada a cada junta: modo y valor
        self.told: set[str] = set()  # Placas que ya saben qué pines vigilar
        self.drivers: dict[str, str | None] = {}
        self.screens: dict[tuple[str | None, int], str] = {}
        self.on: dict[str, bool] = {}
        try:
            for cid, (program, source) in firmware.items():
                self.boards[cid] = Board(Runner(program), source)
        except BaseException:
            self.close()
            raise

    # --- El circuito, que se puede cambiar en marcha -------------------------------------------

    def _read(self, live: Live) -> None:
        from ..firmware.build import source_of

        doc = live.known
        same = self.known is not None and self.known.ext.get(KEY) == doc.ext.get(KEY)
        self.known = doc
        if same:
            return
        self.data = load(doc)
        self.circuit, self.warnings = Circuit(self.data), review(self.data, doc)
        self.stale = {cid for cid, b in self.boards.items() if cid not in self.data.programs or source_of(self.data.programs[cid]) != b.source}
        known, before = catalog(), self.parts
        self.parts = {}
        for cid, c in self.data.components.items():
            kind = known[c.type]["kind"]
            if kind == "servo":
                old = before.get(cid)
                servo = Servo(known[c.type]["servo"], prop(c, "pulse_min"), prop(c, "pulse_max"), old.angle if isinstance(old, Servo) else 90.0)
                if isinstance(old, Servo):
                    servo.pulse, servo.heard, servo.rose, servo.track = old.pulse, old.heard, old.rose, old.track
                self.parts[cid] = servo
            elif kind == "lcd":
                old = before.get(cid)
                self.parts[cid] = old if isinstance(old, Lcd) else Lcd()
        self.drivers = {cid: self.circuit.driver(f"{cid}.SIG") if self.circuit.powered(cid) else None for cid, p in self.parts.items() if isinstance(p, Servo)}
        self.screens = {(self.circuit.bus(cid), int(prop(self.data.components[cid], "address"))): cid
                        for cid, p in reversed(self.parts.items()) if isinstance(p, Lcd) and self.circuit.powered(cid)}
        self.on = {cid: self.circuit.powered(cid) for cid in [*self.parts, *self.boards] if cid in self.data.components}
        self.told = set()

    def _joint(self, live: Live, cid: str) -> str | None:
        """La junta que mueve un servo. Si dos quieren la misma, manda el primero, como dice el aviso."""
        d = self.data.components[cid].drives
        if d is None or d.joint not in live.jm or live.jm[d.joint].actuator < 0:
            return None
        first = next(k for k, c in self.data.components.items() if c.drives and c.drives.joint == d.joint)
        return d.joint if first == cid else None

    # --- Cada tramo ----------------------------------------------------------------------------

    def tick(self, live: Live, now: float, until: float) -> None:
        if live.known is not self.known:
            try:
                self._read(live)
            except A3DError as exc:
                self.known, self.fault = live.known, exc.message
        seconds = until - now
        edges: dict[str, list[tuple[int, float]]] = {}
        for cid, b in self.boards.items():
            self._collect(cid, b, edges)
        for cid, part in self.parts.items():
            powered = self.on.get(cid, False)
            if isinstance(part, Lcd):
                part.power(powered)
                part.step(now * 1e6)
                continue
            part.listen(edges.get(self.drivers.get(cid) or "", []))
            self._move(live, cid, part, now, seconds, powered)
        for cid, b in self.boards.items():
            self._send(cid, b, now, until)

    def _collect(self, cid: str, b: Board, edges: dict[str, list[tuple[int, float]]]) -> None:
        try:
            reply = b.runner.finish()
        except RunnerError as exc:
            self.fault = str(exc)
            b.runner.close()
            return
        if reply is None or b.zero is None:
            return
        zero = b.zero
        for pin, level, at in reply["edges"]:
            edges.setdefault(f"{cid}.{pin}", []).append((level, zero + at))
        for address, at, byte in reply["i2c"]:
            screen = self.parts.get(self.screens.get((cid, address), ""))
            if isinstance(screen, Lcd):
                screen.power(True)
                screen.write(zero + at, byte)
        b.t, b.lost = reply["t"], b.lost or reply["lost"]
        b.pins = reply.get("pins", b.pins)
        b.total += len(reply["serial"])
        b.serial = (b.serial + reply["serial"])[-TAIL:]

    def _send(self, cid: str, b: Board, now: float, until: float) -> None:
        if self.fault:
            return
        try:
            if not self.on.get(cid, False):
                b.zero, b.pins = None, {}
                return
            if b.zero is None:  # Vuelve la corriente: la placa empieza desde el principio.
                if b.t:
                    b.runner.reset()
                b.zero = now * 1e6
            changes: dict[str, Any] = {}
            if cid not in self.told:
                self.told.add(cid)
                changes = {"watch": [d.partition(".")[2] for d in self.drivers.values() if d and d.partition(".")[0] == cid],
                           "i2c": [address for host, address in self.screens if host == cid]}
            if b.typed:
                changes["serial"], b.typed = b.typed, ""
            b.runner.begin(until * 1e6 - b.zero, **changes)
        except RunnerError as exc:
            self.fault = str(exc)
            b.runner.close()

    def _move(self, live: Live, cid: str, servo: Servo, now: float, seconds: float, powered: bool) -> None:
        jid, spec = self._joint(live, cid), servo.spec
        if jid is None:
            servo.step(now * 1e6, seconds, powered, joined=False)
            return
        d = self.data.components[cid].drives
        assert d
        unit = 1.0 if live.jm[jid].joint.type == "revolute" else 180 / 3.141592653589793 / 1000  # mm por grado → m por rad
        value, effort = live.feel(jid)
        torque = spec["torque_Nm"] / (abs(d.scale) * unit)  # El par del servo, visto desde la junta
        servo.angle = (value - d.offset) / d.scale
        servo.effort = effort / torque
        servo.step(now * 1e6, seconds, powered, joined=True)
        old, speed = self.led.get(cid), spec["deg_per_s"] * abs(d.scale)
        if servo.goal is None:
            # Sin señal o sin corriente afloja: lo frenan sus engranajes, que ceden si se les fuerza y no vuelven solos.
            slips = abs(servo.effort) > 0.97 * spec["loose"] and old is not None and abs(value - old[1]) > abs(d.scale)
            if old is None or old[0] != (jid, "loose") or slips:
                self.led[cid] = ((jid, "loose"), value)
                live.lead(self, jid, value, speed, torque * spec["loose"])
            return
        goal = servo.goal * d.scale + d.offset
        if old is None or old[0] != (jid, d.scale) or abs(goal - old[1]) > 0.01 * abs(d.scale):
            self.led[cid] = ((jid, d.scale), goal)
            live.lead(self, jid, goal, speed, torque)

    # --- Lo demás que pide la física -----------------------------------------------------------

    def reset(self, live: Live) -> None:
        self.fault, self.known, self.parts, self.led = None, None, {}, {}
        for b in self.boards.values():
            try:
                b.runner.reset()
            except RunnerError as exc:
                self.fault = str(exc)
            b.serial, b.total, b.marked, b.pins, b.zero, b.t, b.lost = "", 0, 0, {}, None, 0.0, False
        self._read(live)

    def close(self) -> None:
        for b in self.boards.values():
            b.runner.close()

    def type(self, cid: str, text: str) -> None:
        self.boards[cid].typed += text

    def state(self) -> dict[str, Any]:
        parts: dict[str, Any] = {cid: p.state() for cid, p in self.parts.items()}
        for cid, b in self.boards.items():
            if cid in self.data.components:
                parts[cid] = {"powered": self.on.get(cid, False) and not self.fault, "time_s": round(b.t / 1e6, 3), "pins": b.pins,
                              "serial": b.serial, "serial_total": b.total, "stale": cid in self.stale}
        out: dict[str, Any] = {"components": parts, "warnings": self.warnings}
        if self.fault:
            out["fault"] = self.fault
        if any(b.lost for b in self.boards.values()):
            out["lost"] = True
        return out

    def since(self) -> dict[str, Any]:
        """Lo que pasó desde la última vez que se preguntó."""
        out: dict[str, Any] = {cid: p.since() for cid, p in self.parts.items()}
        for cid, b in self.boards.items():
            fresh = b.total - b.marked
            out[cid] = {"serial": b.serial[-fresh:] if fresh else "", "cut": fresh > len(b.serial)}
            b.marked = b.total
        return out


def programs(data: Electronics) -> list[str]:
    return [cid for cid in boards(data) if cid in data.programs and data.programs[cid].files]
