"""Une la placa emulada con la física en vivo: es el acoplamiento que `motion/live.py` llama cada pocos milisegundos.

La placa corre el tramo siguiente mientras la física calcula el suyo, y al empezar cada tramo se recoge lo que hizo en el
anterior. Los dos llevan el mismo reloj; una orden del programa llega al motor con un tramo de retraso (5 ms).
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

from ...core.errors import A3DError
from ..firmware.runner import Runner, RunnerError
from ..firmware.web import WIFI, Web, port_of
from .actuators import Brushless, Buzzer, Charger, Esc, Keypad, Regulator, Relay, Solenoid, wound
from .net import Circuit, address_of, review
from .parts import Battery, Bridge, Lcd, Motor, Servo
from .power import PIN_MA, USB_MA, Grid, mixes
from .rig import Mesh, Plant, Seat, loose
from .schema import KEY, Component, Electronics, boards, load, prop, props
from .senses import SENSORS, Pwm, Scene, Sensor
from .steppers import Coils, StepDriver, Stepper

if TYPE_CHECKING:
    from ..motion.live import Live

NAME = "electronics"
Part = Servo | Lcd | Battery | Motor | Bridge | Sensor | Stepper | StepDriver | Esc | Relay | Buzzer | Regulator | Charger | Keypad
TAIL = 6000  # caracteres del monitor serie que se guardan


@dataclass
class Board:
    runner: Runner | Seat
    source: str  # huella del programa que lleva grabado
    serial: str = ""
    total: int = 0
    marked: int = 0
    pins: dict[str, str] = field(default_factory=dict)
    typed: str = ""
    zero: float | None = None  # µs de simulación en que arrancó. None: sin corriente
    t: float = 0.0
    lost: bool = False
    web: Web | None = None  # Solo las que tienen Wi-Fi emulado


class Bench:
    name = NAME

    def __init__(self, data: Electronics, firmware: dict[str, tuple[bytes, str]]) -> None:
        self.boards: dict[str, Board] = {}
        self.live: Live | None = None
        self.fault: str | None = None
        self.parts: dict[str, Part] = {}
        self.data, self.circuit = data, Circuit(data)
        self.known: Any = None  # El documento ya leído
        self.stale: set[str] = set()
        self.warnings: list[dict[str, Any]] = []
        self.led: dict[str, tuple[Any, float]] = {}  # Última orden dada a cada junta: modo y valor
        self.made: dict[str, tuple[Component, dict[str, Any]]] = {}  # Con qué tipo y ajustes se hizo cada uno
        self.given: dict[str, float] = {}  # Par con el que se dio la última orden: cambia con la tensión
        self.told: set[str] = set()  # Placas que ya saben qué pines vigilar
        self.drivers: dict[str, str | None] = {}
        self.screens: dict[tuple[str | None, int], str] = {}
        self.on: dict[str, bool] = {}
        self.grid: Grid | Mesh = Grid(self.circuit, {})
        self.firmware, self.plant, self.clock = firmware, None, 0.0  # `plant`: el motor rápido, si hay piezas sueltas
        self.scene: Scene | None = None  # Con qué miran los sensores
        self.senses: dict[str, dict[str, Any]] = {}  # placa → lo nuevo que han visto sus sensores
        self.counted: dict[str, float | None] = {}  # motor → última posición de encoder contada a su placa
        self.plans: dict[str, dict[str, Any]] = {}
        self.hosts: dict[str, str] = {}  # sensor → placa a la que contesta
        self.levels: dict[str, int | None] = {}  # Cómo están los pines que mandan en un puente o alimentan algo
        self.strain: dict[str, float] = {}  # Lo más que se le ha pedido a cada pin y a cada placa, mA
        self.coils: Coils | None = None
        try:
            self._boot()
        except BaseException:
            self.close()
            raise

    def _boot(self) -> None:
        """Arranca las placas: cada una en su proceso o, si hay piezas sueltas, todas en el del circuito."""
        kinds = {cid: self.data.programs[cid].board if cid in self.data.programs else "arduino:avr:uno" for cid in self.firmware}
        if loose(self.data):
            self.plant = Plant({cid: (program, kinds[cid]) for cid, (program, _) in self.firmware.items()})
        for cid, (program, source) in self.firmware.items():
            if cid in self.boards:
                self._shut(self.boards[cid])
            self.boards[cid] = Board(Seat(self.plant, cid) if self.plant else Runner(program, kinds[cid]), source)
            if kinds[cid].startswith("esp32"):
                self.boards[cid].web = Web(port_of(self.data.programs[cid].files), self._drive)

    @staticmethod
    def _shut(b: Board) -> None:
        b.runner.close()
        if b.web:
            b.web.close()

    def _drive(self, seconds: float) -> bool:
        """Quien habla con el programa necesita que pase el tiempo, aunque nadie mire. En pausa, espera."""
        live = self.live
        if live is None or self.fault:
            return False
        if live.paused:
            time.sleep(seconds)
            return True
        try:
            live.order(lambda: None, seconds)
        except A3DError:
            return False
        return True

    # --- El circuito, que se puede cambiar en marcha -------------------------------------------

    def _read(self, live: Live) -> None:
        from ..firmware.build import source_of

        doc = live.known
        same = self.known is not None and self.known.ext.get(KEY) == doc.ext.get(KEY)
        self.known = doc
        if same:
            return
        self.data = load(doc)
        if self.plant is None and loose(self.data):  # La primera pieza suelta: las placas pasan al proceso del circuito y empiezan de nuevo
            self._boot()
        self.circuit, self.warnings = Circuit(self.data), review(self.data, doc)
        self.stale = {cid for cid, b in self.boards.items() if cid not in self.data.programs or source_of(self.data.programs[cid]) != b.source}
        known, before = self.data.known, self.parts
        self.parts = {}
        for cid, c in self.data.components.items():
            kind, was = known[c.type]["kind"], self.made.get(cid)
            self.made[cid] = c, known[c.type]
            same = was is not None and was[0].type == c.type and was[0].props == c.props and was[1] == known[c.type]
            if kind in ("battery", "motor", "driver"):
                old = before.get(cid)
                self.parts[cid] = old if same and old else _power_part(known[c.type], props(self.data, c))
            elif kind == "servo":
                old = before.get(cid)
                servo = Servo(known[c.type]["servo"], prop(self.data, c, "pulse_min"), prop(self.data, c, "pulse_max"), old.angle if isinstance(old, Servo) else 90.0)
                if isinstance(old, Servo):
                    servo.pulse, servo.heard, servo.rose, servo.track = old.pulse, old.heard, old.rose, old.track
                self.parts[cid] = servo
            elif kind == "sensor":
                spec, old = known[c.type]["sensor"], before.get(cid)
                extra = [{k: (p["min"], p["max"]) for k, p in known[c.type]["props"].items() if "min" in p}] if spec["device"] == "module" else []
                self.parts[cid] = old if same and old else SENSORS[spec["device"]](spec, props(self.data, c), *extra)
            elif kind == "stepper":
                old = before.get(cid)
                self.parts[cid] = old if same and old else Stepper(known[c.type]["stepper"])
            elif kind == "stepdriver":
                old = before.get(cid)
                self.parts[cid] = old if same and old else StepDriver(known[c.type]["stepdriver"], props(self.data, c))
            elif kind in ("brushless", "solenoid", "esc"):
                old = before.get(cid)
                made = {"brushless": Brushless, "solenoid": Solenoid, "esc": Esc}[kind]
                self.parts[cid] = old if same and old else made(known[c.type][kind])
            elif kind in ("relay", "buzzer", "charger"):
                old = before.get(cid)
                made = {"relay": Relay, "buzzer": Buzzer, "charger": Charger}[kind]
                self.parts[cid] = old if same and old else made(known[c.type][kind])
            elif kind == "regulator":
                self.parts[cid] = Regulator(known[c.type][kind], float(prop(self.data, c, "volts")))
            elif kind == "keypad":
                self.parts[cid] = Keypad(known[c.type][kind]["keys"], float(prop(self.data, c, "key")))
            elif kind == "lcd":
                old = before.get(cid)
                self.parts[cid] = old if isinstance(old, Lcd) else Lcd()
        self.drivers = {cid: self.circuit.driver(f"{cid}.SIG") if self.plant or self.circuit.powered(cid) else None for cid, p in self.parts.items() if isinstance(p, Servo | Esc)} | {cid: self.circuit.driver(f"{cid}.S") for cid, p in self.parts.items() if isinstance(p, Buzzer)}
        self.screens = {(self.circuit.bus(cid), int(prop(self.data, self.data.components[cid], "address"))): cid
                        for cid, p in reversed(self.parts.items()) if isinstance(p, Lcd) and (self.plant or self.circuit.powered(cid))}
        self.on = {cid: self.circuit.powered(cid) for cid in [*self.parts, *self.boards] if cid in self.data.components}
        self._wire(live)
        self.told = set()
        self._solve()
        self.coils = Coils(self.circuit, self.parts)
        self.coils.levels = {pin: self._pin(pin) for pin in self.coils.levels}
        self.levels = {end: self._pin(end) for end in self.grid.watched}

    def _solve(self) -> None:
        """Con qué se calculan las tensiones. Apretar un botón o girar un potenciómetro no rehace el circuito."""
        if self.plant is None:
            self.grid = Grid(self.circuit, self.parts)
            return
        mesh = Mesh(self.circuit, self.parts, set(self.boards), {f"{c}.{pin}" for s, plan in self.plans.items() for c in [self.hosts[s]] for pin in plan["pins"].values()},
                    self.grid.blown if isinstance(self.grid, Mesh) else set())
        changes = self.grid.patch(mesh) if isinstance(self.grid, Mesh) else None
        if changes is None:
            self.plant.wire(mesh, self.clock * 1e6, keep=isinstance(self.grid, Mesh))
        else:
            self.plant.changes += changes
        if isinstance(self.grid, Mesh):
            mesh.keep_warm(self.grid)
        self.grid = mesh

    def _wire(self, live: Live) -> None:
        """A qué placa contesta cada sensor, y por qué pines."""
        sensors = {cid: p for cid, p in self.parts.items() if isinstance(p, Sensor)}
        self.scene = Scene(live, {c.part for cid in sensors if (c := self.data.components[cid]).part and c.pose is None}) if sensors else None
        self.hosts, self.plans = {}, {}
        for cid, part in sensors.items():
            device = part.spec["device"]
            if "SCL" in self.circuit.spec(cid)["pins"]:
                host, pins = self.circuit.bus(cid), {}
            else:
                ends = {e: self.circuit.driver(e) for e in [*self.circuit.with_role(cid, "data"), *self.circuit.with_role(cid, "signal")]}
                if device == "contact":  # Sin masa propia: basta con el hilo
                    ends = {e: next((o for o in self.circuit.nets[self.circuit.net(e)] if self.circuit.info(o)["role"] == "gpio"), None) for e in ends if not e.endswith(".COM")}
                host = next((d.partition(".")[0] for d in ends.values() if d), None)
                pins = {e.partition(".")[2]: d.partition(".")[2] for e, d in ends.items() if d and d.partition(".")[0] == host}
            if host is None or host not in self.boards:
                continue
            plan: dict[str, Any] = {"kind": part.host, "pins": pins, "spec": part.spec}
            if device == "ds18b20":
                plan["number"] = list(sensors).index(cid) + 1  # Cada uno su número de serie
            if device == "hx711":
                part.load = self._load_on(cid)
            if part.spec.get("analog"):
                plan["analog"] = [part.spec["analog"]]
            if device == "module":
                plan["analog"] = [o["pin"] for o in part.spec["outs"] if o.get("volts")]
            if "SCL" in self.circuit.spec(cid)["pins"]:
                plan["address"] = address_of(self.circuit, cid)
            if device == "contact":
                roles = {self.circuit.info(o)["role"] for o in self.circuit.nets[self.circuit.net(f"{cid}.COM")]}
                plan["tied"] = 0 if "ground" in roles else 1 if "source" in roles else None
            self.hosts[cid], self.plans[cid] = host, plan
            part.sent = {}  # La placa acaba de conocerlo: hay que contárselo todo
        for cid, pad in self.parts.items():
            if not isinstance(pad, Keypad):
                continue
            ends = {x: next((e for e in self.circuit.nets[self.circuit.net(f"{cid}.{x}")] if self.circuit.info(e)["role"] == "gpio"), None) for x in self.circuit.spec(cid)["pins"]}
            host = next((e.partition(".")[0] for e in ends.values() if e), None)
            if host is None or host not in self.boards:
                continue
            self.hosts[cid], self.plans[cid] = host, {"kind": "keypad", "pins": {x: e.partition(".")[2] for x, e in ends.items() if e and e.partition(".")[0] == host}}
            self.senses.setdefault(host, {})[cid] = {"key": pad.key}
        for cid, motor in self.parts.items():
            if not isinstance(motor, Motor) or not motor.cpr:
                continue
            ends = {x: self.circuit.driver(f"{cid}.{x}") for x in ("A", "B")}
            host = next((d.partition(".")[0] for d in ends.values() if d), None)
            if host is None or host not in self.boards:
                continue
            self.hosts[cid], self.plans[cid] = host, {"kind": "quadrature", "pins": {x: d.partition(".")[2] for x, d in ends.items() if d and d.partition(".")[0] == host}}
            self.counted.pop(cid, None)

    def _load_on(self, hx: str) -> float | None:
        """Los gramos que ve un HX711 por A+ y A-: los de la célula unida, al revés si están cambiados."""
        for cid, c in self.data.components.items():
            if self.circuit.spec(cid).get("sensor", {}).get("device") != "loadcell":
                continue
            seen = [next((x for x in ("A+", "A-") if self.circuit.net(f"{cid}.{x}") == self.circuit.net(f"{hx}.{y}")), None) for y in ("A+", "A-")]
            fed = all(self.circuit.net(f"{cid}.{x}") == self.circuit.net(f"{hx}.{x}") for x in ("E+", "E-"))
            if fed and set(seen) == {"A+", "A-"}:
                return float(prop(self.data, c, "mass")) * (1 if seen == ["A+", "A-"] else -1)
        return None

    def _pin(self, end: str) -> int | None:
        """Cómo quedó un pin de una placa: 1, 0 o suelto."""
        cid, _, pin = end.partition(".")
        return {"high": 1, "low": 0}.get(self.boards[cid].pins.get(pin, "")) if cid in self.boards else None

    def _joint(self, live: Live, cid: str) -> str | None:
        """La junta que mueve un servo. Si dos quieren la misma, manda el primero, como dice el aviso."""
        d = self.data.components[cid].drives
        if d is None or d.joint not in live.jm or live.jm[d.joint].actuator < 0:
            return None
        first = next(k for k, c in self.data.components.items() if c.drives and c.drives.joint == d.joint)
        return d.joint if first == cid else None

    # --- Cada tramo ----------------------------------------------------------------------------

    def tick(self, live: Live, now: float, until: float) -> None:
        seconds, self.clock, self.live = until - now, now, live
        if self.plant and not self.fault:
            try:
                self.plant.collect()
            except RunnerError as exc:
                self.fault = str(exc)
        if live.known is not self.known:
            try:
                self._read(live)
            except (A3DError, RunnerError) as exc:
                self.known, self.fault = live.known, str(exc)
        edges: dict[str, list[tuple[int, float]]] = {}
        for cid, b in self.boards.items():
            self._collect(cid, b, edges)
        self._feed(edges, now - seconds, now)
        if self.coils and not self.fault:
            self.coils.run(edges, now * 1e6, {pin: self._pin(pin) for pin in self.coils.levels})
        self._spin(edges, now)
        for cid, part in self.parts.items():
            powered = self.on.get(cid, False)
            if isinstance(part, Esc | Relay | Regulator | Charger | Keypad):
                continue
            if isinstance(part, Buzzer):
                part.listen(edges.get(self.drivers.get(cid) or "", []), now * 1e6)
                continue
            if isinstance(part, Solenoid):
                self._pull(live, cid, part)
                continue
            if isinstance(part, Battery | Bridge | StepDriver):
                continue
            if isinstance(part, Stepper):
                self._hold(live, cid, part)
                continue
            if isinstance(part, Motor):
                self._turn(live, cid, part, seconds)
                self._count(cid, part, seconds, powered)
                continue
            if isinstance(part, Servo):
                low = self.circuit.info(f"{cid}.VCC")["min"]
                powered = powered and (part.volts or 0.0) >= (0.85 if part.powered else 0.95) * low  # Con la batería floja se reinicia, como los de verdad
            if isinstance(part, Sensor):
                self._sense(cid, part, now, seconds, powered)
                continue
            if isinstance(part, Lcd):
                part.power(powered)
                part.step(now * 1e6)
                continue
            if fed := self._pwm(cid):  # El pulso no lo da la placa: lo da un canal de un PCA9685
                if (us := fed[0].channel(fed[1])) is not None:
                    part.pulse, part.heard = us, now * 1e6
            else:
                part.listen(edges.get(self.drivers.get(cid) or "", []))
            self._move(live, cid, part, now, seconds, powered)
        if self.plant:
            self.plant.until = until * 1e6
        for cid, b in self.boards.items():
            self._send(cid, b, now, until)
        if self.plant and isinstance(self.grid, Mesh) and not self.fault:
            try:
                self.plant.flush(self.grid.changes())
            except RunnerError as exc:
                self.fault = str(exc)

    def _pwm(self, cid: str) -> tuple[Pwm, str] | None:
        """El PCA9685 y el canal que mandan en la señal de un servo, si la lleva uno."""
        if "SIG" not in self.circuit.spec(cid)["pins"]:
            return None
        for end in self.circuit.nets[self.circuit.net(f"{cid}.SIG")]:
            other, _, pin = end.partition(".")
            if isinstance(chip := self.parts.get(other), Pwm) and pin.startswith("PWM"):
                return chip, pin[3:]
        return None

    def _sense(self, cid: str, part: Sensor, now: float, seconds: float, powered: bool) -> None:
        c = self.data.components[cid]
        needs = self.circuit.with_role(cid, "power")
        part.powered = not needs or powered and (part.volts is None or part.volts >= 0.9 * self.circuit.info(needs[0])["min"])
        frame = self.scene.frame(c.part, c.pose) if self.scene else None
        if self.scene is None or frame is None:
            return
        out = part.tick(self.scene, frame, now, seconds, c.part)
        if out is not None and cid in self.hosts:
            self.senses.setdefault(self.hosts[cid], {})[cid] = out

    def _count(self, cid: str, motor: Motor, seconds: float, powered: bool) -> None:
        """Cuenta a la placa por dónde va el encoder. Ella pone cada flanco a su hora dentro del tramo siguiente."""
        if not motor.cpr or cid not in self.hosts:
            return
        on = powered and (motor.vcc or 0.0) >= 0.9 * self.circuit.info(f"{cid}.VCC")["min"]
        at = round(motor.turned * motor.cpr, 3) if on else None
        if cid in self.counted and self.counted[cid] == at:
            return
        self.counted[cid] = at
        self.senses.setdefault(self.hosts[cid], {})[cid] = {"off": True} if at is None else {"at": at, "us": seconds * 1e6}

    def _feed(self, edges: dict[str, list[tuple[int, float]]], begin: float, end: float) -> None:
        """Tensiones y corrientes del tramo que acaba de correr la placa."""
        if self.plant and isinstance(self.grid, Mesh):
            self.grid.step(end - begin, self.plant.reply)
            self.on = {cid: self.circuit.powered(cid) or (cid not in self.boards or self.circuit.spec(cid).get("chip", False)) and self.grid.fed(cid) for cid in self.on}
            self._strain()
            return
        if not any(isinstance(p, Servo | Battery | Motor | Bridge | Sensor | StepDriver | Esc | Relay | Regulator | Charger) for p in self.parts.values()):
            return
        shares, self.levels = mixes(self.levels, {k: v for k, v in edges.items() if k in self.levels}, begin * 1e6, end * 1e6)
        for pin in self.levels:  # El estado que dice la placa manda: un pin puede soltarse sin flanco
            self.levels[pin] = self._pin(pin)
        self.grid.step(end - begin, {cid: self.on.get(cid, False) for cid in self.boards}, shares)
        self._strain()

    def _strain(self) -> None:
        for tag, amps in self.grid.peaks.items():
            cid, _, pin = tag.partition(".")
            if cid in self.boards:
                self.strain[tag] = max(self.strain.get(tag, 0.0), amps * 1000)

    def _over(self) -> list[dict[str, Any]]:
        """Lo que en la realidad habría dañado algo o apagado la placa."""
        out = []
        for tag, mA in self.strain.items():
            cid, _, pin = tag.partition(".")
            if pin != "feed" and mA > PIN_MA:
                out.append({"code": "pin_overload", "level": "error", "text": f"Al pin {tag} se le han pedido {mA:.0f} mA y aguanta {PIN_MA:.0f}.", "fix": "Pon un controlador en medio.", "at": [cid]})
            elif pin == "feed" and mA > USB_MA:
                out.append({"code": "usb_overload", "level": "warning", "text": f"A «{cid}» se le han pedido {mA:.0f} mA por el USB, que da unos {USB_MA:.0f}: puede reiniciarse.",
                            "fix": "Alimenta motores y servos con pilas, con la masa unida a la de la placa.", "at": [cid]})
        if isinstance(self.grid, Mesh):
            out += [*self.grid.over(), *self.grid.hungry()]
        for cid, part in self.parts.items():
            if isinstance(part, Bridge) and part.top * 1000 > part.spec["max_mA"]:
                out.append({"code": "driver_overload", "level": "error", "text": f"A «{cid}» se le han pedido {part.top * 1000:.0f} mA y aguanta {part.spec['max_mA']}.", "fix": "Usa un motor más pequeño o un controlador mayor.", "at": [cid]})
        return out

    def _turn(self, live: Live, cid: str, motor: Motor, seconds: float) -> None:
        """Un motor empuja su junta como los de verdad: mucho par parado, ninguno a su velocidad máxima."""
        jid = self._joint(live, cid)
        if jid is None:
            motor.step(seconds)
            return
        d = self.data.components[cid].drives
        assert d
        turn = live.jm[jid].joint.type == "revolute"
        ratio = abs(d.scale) * (1.0 if turn else 180 / 3.141592653589793 / 1000)  # rad o m de la junta por cada rad del eje
        way = 1 if d.scale > 0 else -1
        speed = live.pace(jid) / ratio * way
        motor.speed = speed
        push, slope = motor.push(), max(motor.slope, motor.inertia / 0.05)
        if push == 0.0:
            live.spin(jid, 0.0, motor.drag / ratio)
        else:
            live.spin(jid, (speed + push / slope) * ratio * way, 1e9, slope / ratio**2)
        motor.moved(seconds)

    def _hold(self, live: Live, cid: str, motor: Stepper) -> None:
        """Con corriente sujeta su junta donde manda el campo; si la carga puede más que su par, pierde pasos."""
        jid = self._joint(live, cid)
        if jid is None:
            return
        d = self.data.components[cid].drives
        assert d
        unit = 1.0 if live.jm[jid].joint.type == "revolute" else 180 / 3.141592653589793 / 1000
        torque = motor.spec["torque_Nm"] / (abs(d.scale) * unit)
        value, effort = live.feel(jid)
        here = (value - d.offset) / d.scale * motor.spec["steps"] / 360
        motor.stuck = motor.field is not None and abs(here - motor.at) > 4 and abs(effort) > 0.97 * torque
        if motor.stuck:
            motor.slip(here)
        goal = motor.angle * d.scale + d.offset
        hold = torque if motor.field is not None else 0.1 * torque  # Sin corriente solo lo frenan sus imanes
        order = (jid, motor.field is not None), round(goal, 4)
        if self.led.get(cid) != order:
            self.led[cid] = order
            live.lead(self, jid, goal, 1e6 * abs(d.scale), hold)

    def _spin(self, edges: dict[str, list[tuple[int, float]]], now: float) -> None:
        """Cada variador lee su señal y reparte la batería a su motor."""
        for cid, esc in self.parts.items():
            if not isinstance(esc, Esc):
                continue
            esc.listen(edges.get(self.drivers.get(cid) or "", []))
            esc.step(now * 1e6)
            esc.amps = 0.0
            for mid, motor in self.parts.items():
                if isinstance(motor, Brushless) and (way := wound(self.circuit, cid, mid)):
                    esc.amps += motor.drive(esc.throttle * (esc.volts or 0.0), way, esc.spec["max_A"])

    def _pull(self, live: Live, cid: str, part: Solenoid) -> None:
        """El émbolo: metido hasta `stroke_mm` con corriente, y suelto sin ella."""
        part.settle()
        jid = self._joint(live, cid)
        if jid is None:
            return
        d = self.data.components[cid].drives
        assert d
        goal = d.offset + d.scale * (part.coil["stroke_mm"] if part.pulled else 0.0)
        order = (jid, part.pulled), round(goal, 4)
        if self.led.get(cid) != order:
            self.led[cid] = order
            live.lead(self, jid, goal, 1e6, part.coil["force_N"] if part.pulled else 0.05 * part.coil["force_N"])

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
        for sid, told in reply.get("devices", {}).items():
            if isinstance(part := self.parts.get(sid), Sensor):
                part.report(told)
        if b.web and "net" in reply:
            b.web.give(reply["net"])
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
                changes = {"watch": [d.partition(".")[2] for d in {*self.drivers.values(), *self.grid.watched, *(self.coils.watched if self.coils else ())} if d and d.partition(".")[0] == cid],
                           "i2c": [address for host, address in self.screens if host == cid],
                           "devices": {sid: plan for sid, plan in self.plans.items() if self.hosts[sid] == cid}}
            if (seen := self.senses.pop(cid, None)) is not None:
                changes["sense"] = seen
            if b.typed:
                changes["serial"], b.typed = b.typed, ""
            if b.web and (net := b.web.take()):
                changes["net"] = net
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
        torque = servo.torque / (abs(d.scale) * unit)  # El par del servo, visto desde la junta
        servo.angle = (value - d.offset) / d.scale
        servo.effort = effort / torque
        servo.step(now * 1e6, seconds, powered, joined=True)
        old, speed = self.led.get(cid), servo.rate * abs(d.scale)
        if servo.goal is None:
            # Sin señal o sin corriente afloja: lo frenan sus engranajes, que ceden si se les fuerza y no vuelven solos.
            slips = abs(servo.effort) > 0.97 * spec["loose"] and old is not None and abs(value - old[1]) > abs(d.scale)
            if old is None or old[0] != (jid, "loose") or slips:
                self.led[cid] = ((jid, "loose"), value)
                live.lead(self, jid, value, speed, torque * spec["loose"])
            return
        goal = servo.goal * d.scale + d.offset
        if old is None or old[0] != (jid, d.scale) or abs(goal - old[1]) > 0.01 * abs(d.scale) or abs(torque / self.given.get(cid, 1e-9) - 1) > 0.02:
            self.led[cid], self.given[cid] = ((jid, d.scale), goal), torque
            live.lead(self, jid, goal, speed, torque)

    # --- Lo demás que pide la física -----------------------------------------------------------

    def reset(self, live: Live) -> None:
        self.fault, self.known, self.parts, self.led = None, None, {}, {}
        self.made, self.strain, self.given, self.senses, self.counted = {}, {}, {}, {}, {}
        for b in self.boards.values():
            try:
                b.runner.reset()
            except RunnerError as exc:
                self.fault = str(exc)
            b.serial, b.total, b.marked, b.pins, b.zero, b.t, b.lost = "", 0, 0, {}, None, 0.0, False
        self.clock, self.grid = 0.0, Grid(self.circuit, {})
        self._read(live)

    def close(self) -> None:
        if self.plant:
            self.plant.close()
        for b in self.boards.values():
            self._shut(b)

    def type(self, cid: str, text: str) -> None:
        self.boards[cid].typed += text

    def state(self) -> dict[str, Any]:
        parts: dict[str, Any] = {cid: p.state() for cid, p in self.parts.items()}
        for cid, b in self.boards.items():
            if cid in self.data.components:
                parts[cid] = {"powered": self.on.get(cid, False) and not self.fault, "time_s": round(b.t / 1e6, 3), "pins": b.pins,
                              "serial": b.serial, "serial_total": b.total, "stale": cid in self.stale}
                if b.web and b.web.ble is not None:
                    parts[cid]["bluetooth"] = b.web.ble
                if b.web and (b.web.online or b.web.refused):
                    parts[cid]["wifi"] = {"network": WIFI["ssid"] if b.web.online else None, "url": b.web.url, **({"refused": b.web.refused} if b.web.refused else {})}
        if isinstance(self.grid, Mesh):
            parts |= self.grid.states()
        out: dict[str, Any] = {"components": parts, "warnings": [*self.warnings, *self._over()]}
        if isinstance(self.grid, Mesh) and self.grid.plate:
            out["plate"] = self.grid.plate.picture()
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


def _power_part(spec: dict[str, Any], how: dict[str, Any]) -> Battery | Motor | Bridge:
    if spec["kind"] == "battery":
        return Battery(spec["battery"], how)
    return Motor(spec["motor"], ppr=how.get("ppr")) if spec["kind"] == "motor" else Bridge(spec["driver"], bool(how["regulator"]))


def programs(data: Electronics) -> list[str]:
    return [cid for cid in boards(data) if cid in data.programs and data.programs[cid].files]
