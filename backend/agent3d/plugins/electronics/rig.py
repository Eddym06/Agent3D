"""El montaje entero en el motor rápido, cuando lleva piezas sueltas o una placa: las placas emuladas, las pilas, los motores, los puentes y
cada resistencia o transistor comparten circuito y reloj. Sin piezas sueltas sigue valiendo `power.Grid`, que es más sencillo.

`Plant` es el proceso de Node donde corre todo; `Mesh` traduce el circuito del proyecto y reparte lo que sale a cada componente.
"""

from __future__ import annotations

import base64
from typing import Any

from ..firmware.runner import Host
from . import devices, switching
from .actuators import Brushless, Charger, Esc, Regulator, Relay
from .fast import Builder, at_temperature
from .net import Circuit, logic_volts
from .parts import Battery, Bridge, Lcd, Motor, Servo
from .power import FEED_OHMS, PIN_OHMS, fed_pin
from .processors import AMPS
from .schema import Electronics, figures_of, props
from .senses import Current, Sensor
from .steppers import StepDriver
from .warmth import HOTTEST, ROOM, Package, Warmth, package_of

PULLUP_OHMS = 35_000.0
LOOSE = 1e-9  # S de una entrada
LOOK_EVERY = 10  # tramos de 5 ms entre dos miradas a todas las piezas
MOTOR_TAU = 0.3e-3  # s, bobina entre resistencia de un motor pequeño: supuesto
FULL = 250  # con más piezas, en la pantalla solo se cuentan las que se ven o fallan
DRIFT = 4.0  # °C que tiene que cambiar una pieza para decírselo al motor
FEELS = {"diode", "schottky", "zener", "led", "npn", "pnp", "nmos", "pmos", "regulator"}  # a las que el calor les cambia la conducción
WARM = 0.1  # cuánto pesa cada mirada en la potencia media: aguanta los picos de menos de medio segundo
# Entre qué dos patas cae la tensión que calienta la pieza
ACROSS = {"npn": (1, 2), "pnp": (1, 2), "nmos": (1, 2), "pmos": (1, 2), "regulator": (0, 1), "opamp": (4, 3), "comparator": (4, 3), "potentiometer": (0, 2)}
LIMITS = {"imax": ("current", "mA", 1000), "pmax": ("power", "mW", 1000), "vmax": ("voltage", "V", 1)}


def loose(data: Electronics) -> bool:
    """¿Hay piezas sueltas en el montaje?"""
    return any(data.known[c.type]["kind"] == "device" for c in data.components.values())


class Plant(Host):
    """El proceso con el circuito y todas las placas. Cada placa lo ve como si fuera su propio proceso, a través de `Seat`."""

    def __init__(self, programs: dict[str, tuple[bytes, str]]) -> None:
        super().__init__(memory=512, boards=[board for _, board in programs.values()])
        self.until = 0.0  # µs de simulación a los que hay que llegar
        self.pending: dict[str, dict[str, Any]] = {}
        self.reply: dict[str, Any] | None = None
        self.sizes: dict[str, int] = {}
        self.ticks = 0
        self.changes: list[list[Any]] = []
        for cid, (program, board) in programs.items():
            self.call({"op": "load", "id": cid, "program": base64.b64encode(program).decode(), "board": board}, 10)

    def wire(self, mesh: Mesh, at: float, keep: bool) -> None:
        self.changes = []
        self.sizes = self.call({"op": "circuit", **mesh.order, "at": at, "keep": keep}, 30)["sizes"]

    def collect(self) -> dict[str, Any] | None:
        if self._waiting:
            self.reply = self.finish(10)
        return self.reply

    def flush(self, changes: list[list[Any]]) -> None:
        self.reply = None
        self.ticks += 1
        self.begin(self.until, boards=self.pending, set=[*self.changes, *changes], look=self.ticks % LOOK_EVERY == 1)
        self.pending, self.changes = {}, []


class Seat:
    """Una placa dentro de `Plant`, con las mismas órdenes que un `Runner`."""

    def __init__(self, plant: Plant, cid: str) -> None:
        self.plant, self.cid, self.again = plant, cid, False

    def begin(self, until_us: float, **changes: Any) -> None:
        self.plant.pending[self.cid] = {"zero": self.plant.until - until_us, "reset": self.again, **changes}
        self.again = False

    def finish(self, timeout: float = 3.0) -> dict[str, Any] | None:
        reply = self.plant.collect()
        return None if reply is None else reply["boards"].get(self.cid)

    def reset(self) -> None:
        self.again = True

    def close(self) -> None:
        self.plant.close()


class Mesh:
    """Hace para el motor rápido lo que `power.Grid` hace solo: mismas preguntas y mismas respuestas."""

    watched: frozenset[str] = frozenset()

    def __init__(self, circuit: Circuit, parts: dict[str, Any], boards: set[str], told: set[str], blown: set[str] = frozenset()) -> None:
        """`told`: pines que reciben directamente lo que dice un sensor."""
        self.circuit, self.parts, self.told = circuit, parts, told
        c, b = circuit, Builder()
        self.base = self._ground(boards)
        name = lambda end: "0" if (net := c.net(end)) == self.base else net  # noqa: E731
        self.name = name
        self.peaks: dict[str, float] = {}
        self.top: dict[str, dict[str, float]] = {}
        self.warm: dict[str, float] = {}
        self.hot: dict[str, float] = {}  # °C de cada pieza
        self.heat: dict[str, float] = {}  # fusibles: A²s por encima de lo que aguantan siempre
        self.blown = {cid for cid in blown if cid in circuit.data.components and circuit.spec(cid).get("device") == "fuse"}
        self.seen: dict[str, dict[str, Any]] = {}
        self.pads: dict[str, dict[str, dict[str, Any]]] = {}
        self.rails: dict[str, int] = {}  # procesador suelto → el nudo que lo alimenta
        self.values: dict[str, float] = {}
        self.means: list[str] = []
        self.lost: list[str] = []  # reguladores conmutados con un circuito que no se sabe hacer
        self.sent: dict[str, Any] = {}
        self.kinds: dict[str, tuple[str, dict[str, Any], dict[str, str]]] = {}
        self.volts: dict[str, float] = {}
        self.ohms: dict[str, float] = {}  # resistencia interna de cada pila al montar el circuito
        self.figures: dict[str, dict[str, Any]] = {}  # las cifras de cada pieza que cambia con el calor
        self.felt: dict[str, float] = {}  # a cuántos grados cree el motor que está
        self.hurry = 1.0  # cuántas veces más deprisa va el reloj del calor
        self.packages = {m["id"]: p for m in ((c.data.board or {}).get("components") or {}).values() if (p := package_of(str(m.get("footprint") or "")))}
        for cid, comp in c.data.components.items():
            spec = c.spec(cid)
            if spec["kind"] == "device":
                self._device(b, cid, spec, props(c.data, comp), name)
            elif spec["kind"] == "board" and cid not in c.shorted:
                self._board(b, cid, cid in boards, name)
        for cid, part in parts.items():
            if cid not in c.shorted:
                self._part(b, cid, part, name)
        spec, self.names = b.spec(), b.names
        self.converters = {x["id"]: x for x in b.converters}
        for cid in [cid for cid, k in self.kinds.items() if k[0] == "converter" and cid not in self.converters]:
            self.kinds[cid] = ("chip", {}, self.kinds[cid][2])  # No se entiende lo que lleva alrededor: se ve, pero no da nada
            self.lost.append(cid)
        self.needed = list(b.names) if len(b.names) < 40 else self._needed()
        nets = [n for n in b.names if "#" not in n]
        self.nets = nets
        self.flow = [cid for cid, (kind, *_x) in self.kinds.items() if kind not in ("led", "chip")]
        self.glow = [cid for cid, (kind, *_x) in self.kinds.items() if kind == "led"]
        ends, by = {}, {e["id"]: e for e in spec["parts"]}
        for cid in [*self.flow, *self.glow]:
            pins, (a, c1) = list(self.kinds[cid][2].values()), ACROSS.get(self.kinds[cid][0], (0, 1))
            for key in (self._through(cid), f"{cid}:d"):  # El diodo que un MOSFET lleva dentro también lo calienta
                if self.kinds[cid][0] != "capacitor" and (part := by.get(key)):
                    part["heat"], ends[key] = [b.names.get(pins[a], 0), b.names.get(pins[c1], 0)], cid
        ends |= {cid: cid for cid in self.converters}  # Lo que pierde lo cuenta su control
        self.warms = list(ends.values())
        self.plate = self._plate()
        self.order = {"spec": spec, "pins": self.pads, "rails": self.rails,
                      "ask": {"volts": [b.names[n] for n in self.needed], "mean": self.means, "amps": [],
                              "look": {"volts": [b.names[n] for n in nets], "mean": self.glow, "amps": [self._through(cid) for cid in self.flow], "watts": list(ends)}}}

    def _plate(self) -> Warmth | None:
        """La placa de KiCad, para repartir el calor de sus piezas."""
        board = self.circuit.data.board or {}
        copper, here = board.get("copper") or {}, set(self.warms)
        spots: dict[str, tuple[Package, tuple[float, float], list[tuple[float, float, float]]]] = {
            m["id"]: (self._package(m["id"]), (m["x"], m["y"]), []) for m in (board.get("components") or {}).values() if m["id"] in here and m["id"] in self.packages}
        if not spots or not copper.get("pads"):
            return None
        for p in copper["pads"]:
            if p.get("cid") in spots:
                spots[p["cid"]][2].append((p["x"], p["y"], p["size"][0] * p["size"][1]))
        return Warmth(copper, float(copper.get("thickness_mm") or board.get("thickness") or 1.6), spots, board.get("outline"))

    def _package(self, cid: str) -> Package:
        """El encapsulado de una pieza, con su resistencia térmica de hoja si se sabe. Reparte igual, entre aire y placa, lo que cambie."""
        kind = self.packages[cid]
        rth = self.circuit.data.components[cid].props.get("rth_ja")
        return kind.scaled(float(rth)) if rth else kind

    # --- Del proyecto al motor --------------------------------------------------------------------

    def _ground(self, boards: set[str]) -> str:
        """La masa: la de una placa encendida, la de la alimentación o, si no hay, la red con más patas."""
        c = self.circuit
        for kind in ("board", "device", "battery"):
            for cid in sorted(c.data.components, key=lambda x: x not in boards):
                if c.spec(cid)["kind"] == kind and (pins := c.with_role(cid, "ground")):
                    return c.net(pins[0])
        return max(c.nets, key=lambda n: len(c.nets[n]), default="")

    def _through(self, cid: str) -> str:
        return {"relay": f"{cid}:r"}.get(self.kinds[cid][0], cid)

    def _device(self, b: Builder, cid: str, spec: dict[str, Any], how: dict[str, Any], name: Any) -> None:
        kind, pins = spec["device"], {inner: name(f"{cid}.{outer}") for inner, outer in spec["maps"].items()}
        if kind == "supply":
            b.put(cid, "V", pins["POS"], pins["NEG"], r=max(float(how["ohms"]), 1e-3), x=float(how["volts"]))
            self.kinds[cid] = (kind, {"imax": float(how["amps"])}, pins)
            return
        if kind == "converter":
            b.add({"id": cid, "kind": kind, "pins": {k: v for k, v in pins.items() if self._used(f"{cid}.{k}")}, "props": how})
            self.kinds[cid] = (kind, {"vmax": float(how["vin_max"]), **switching.SAFE}, pins)
            return
        if kind == "chip":
            for k, unit in enumerate(spec["units"]):
                b.add({"id": f"{cid}:{k + 1}", "kind": unit["device"], "pins": {inner: pins[outer] for inner, outer in unit["maps"].items()}, "props": unit.get("props") or {**how, **({"open_collector": 1} if unit["device"] == "comparator" else {})}})
            self.kinds[cid] = (kind, {}, pins)
            return
        figs = figures_of(spec, how)
        b.add({"id": cid, "kind": kind, "pins": pins, "props": figs, "mean": kind == "led"})
        self.kinds[cid] = (kind, devices.parameters(kind, figs), pins)
        if kind in FEELS:
            self.figures[cid] = figs
        if kind == "fuse":
            self.means.append(cid)
            b.parts[-1]["m"] = int(cid in self.blown)

    def _used(self, end: str) -> bool:
        """¿Va esa pata a algún sitio?"""
        return len(self.circuit.nets.get(self.circuit.net(end), ())) > 1

    def _board(self, b: Builder, cid: str, runs: bool, name: Any) -> None:
        c = self.circuit
        ground = name(c.with_role(cid, "ground")[0])
        high, logic = None, logic_volts(c.spec(cid)["board"])
        for end in c.with_role(cid, "source"):
            volts = c.info(end)["volts"]
            if name(end) != ground:
                b.put(end, "V", name(end), ground, r=FEED_OHMS.get(volts, 0.5), x=volts, mean=True)
                self.means.append(end)
                if high is None or volts == logic != high[1]:
                    high = (name(end), volts)
        chip = c.spec(cid).get("chip", False)
        if chip:
            high = (name(f"{cid}.VCC"), 5.0)
            b.put(f"{cid}:q", "P", high[0], ground, ground, modes=[[AMPS / 5]])
        if not runs or high is None or high[0] == ground:
            return
        if chip:
            self.rails[cid] = b.node(high[0])
        taken: set[str] = set()
        for end in c.with_role(cid, "gpio"):
            net, pin = name(end), end.partition(".")[2]
            others = [o for o in c.nets[c.net(end)] if not o.startswith(f"{cid}.")]
            if net in taken or not any(c.spec(o.partition(".")[0])["kind"] in ("device", "driver", "motor", "board") for o in others):
                continue
            taken.add(net)
            b.put(end, "P", net, high[0], ground, modes=[[0, 1 / PIN_OHMS], [1 / PIN_OHMS, 0], [0, LOOSE], [1 / PULLUP_OHMS, 0]], m=2, supply=high[1], mean=True)
            self.means.append(end)
            self.pads.setdefault(cid, {})[pin] = {"part": end, "node": b.node(net)}
            if end not in self.told:  # Un sensor pone su salida directamente en el pin
                # Los umbrales de un chip suelto siguen a su alimentación
                level = {"terms": [[b.node(net), 1], [b.node(high[0]), -0.45], [b.node(ground), -0.55]], "high": 0.4, "low": -0.4} if chip else {"terms": [[b.node(net), 1], [b.node(ground), -1]], "high": 0.6 * high[1], "low": 0.3 * high[1]}
                b.logic.append({"id": f"{end}:ear", "kind": "buf", "in": [level], "out": [f"@{end}"], "tpd": 0})

    def _part(self, b: Builder, cid: str, part: Any, name: Any) -> None:
        pin = lambda x: name(f"{cid}.{x}")  # noqa: E731
        if isinstance(part, Battery):
            self.ohms[cid] = max(part.ohms, 1e-3)
            b.put(cid, "V", pin("POS"), pin("NEG"), r=self.ohms[cid], x=part.emf, mean=True)
            self.means.append(cid)
        elif isinstance(part, Esc):
            b.put(cid, "P", pin("VBAT"), pin("GBAT"), pin("GBAT"), modes=[[1e-6]])
            b.put(f"{cid}:v", "V7", pin("VBAT"), pin("5V"), pin("GND"), volts=5.0, drop=1.0, r=0.5, imax=2.0)
        elif isinstance(part, Brushless):
            pass
        elif isinstance(part, Relay):
            b.put(cid, "P", pin("VCC"), pin("GND"), pin("GND"), modes=[[1e-6]])
            b.put(f"{cid}:r", "R", pin("IN"), pin("VCC"), r=1e4)  # Suelta queda alta, como su optoacoplador sin conducir
            for out in ("NO", "NC"):
                b.put(f"{cid}:{out}", "P", pin("COM"), pin(out), pin(out), modes=[[20.0 if out == part.closed else 1e-9]])
        elif isinstance(part, Regulator):
            b.put(cid, "P", pin("IN+"), pin("IN-"), pin("IN-"), modes=[[1e-6]])
            b.put(f"{cid}:v", "V7", pin("IN+"), pin("OUT+"), pin("IN-"), volts=part.set, drop=part.spec["dropout_V"], r=0.05, imax=2.0)
        elif isinstance(part, Charger):
            b.put(cid, "P", pin("IN+"), pin("IN-"), pin("IN-"), modes=[[1e-6]])
            b.put(f"{cid}:v", "V7", pin("IN+"), pin("B+"), pin("B-"), volts=part.spec["full_V"], drop=0.2, r=0.1, imax=part.spec["charge_A"])
        elif isinstance(part, Motor):
            b.put(cid, "L", pin("M1"), f"{cid}#x", l=part.ohms * MOTOR_TAU, r=part.ohms * 0.999, mean=True)
            b.put(f"{cid}:e", "V", f"{cid}#x", pin("M2"), r=part.ohms * 0.001, x=part.k * part.speed, soft=True)
            self.means.append(cid)
            if part.cpr:
                b.put(f"{cid}:q", "P", pin("VCC"), pin("GND"), pin("GND"), modes=[[1e-6]])
        elif isinstance(part, Servo | Lcd) or self._eats(cid, part):
            fed = fed_pin(self.circuit.spec(cid)) or "VCC"
            b.put(cid, "P", pin(fed), pin("GND"), pin("GND"), modes=[[1e-6]])
            if isinstance(part, Current):
                b.put(f"{cid}:s", "R", pin("VIN+"), pin("VIN-"), r=0.1)
        elif isinstance(part, StepDriver):
            b.put(cid, "P", pin(part.supply[0]), pin(part.supply[1]), pin(part.supply[1]), modes=[[1e-6]])
        elif isinstance(part, Bridge):
            self._bridge(b, cid, part, pin)

    def _bridge(self, b: Builder, cid: str, part: Bridge, pin: Any) -> None:
        s, ground, supply, logic = part.spec, pin("GND"), pin(part.spec["supply"]), pin(part.spec["logic"])
        b.put(f"{cid}:q", "P", supply, ground, ground, modes=[[s["idle_mA"] / 1000 / 9]])
        if part.regulator:
            b.put(f"{cid}:v", "V7", supply, logic, ground, volts=5.0, drop=s["dropout_V"], r=0.5, imax=0.5)
        th = lambda e: {"terms": [[b.node(e), 1], [b.node(ground), -1]], "high": 2.3, "low": 1.5}  # noqa: E731
        standby = s.get("standby")
        if standby:
            b.put(f"{cid}.{standby}:r", "R", pin(standby), ground, r=1e5)
        for enable, *sides in s["bridges"]:
            b.put(f"{cid}.{enable}:r", "R", pin(enable), ground if standby else logic, r=1e5)  # Sin STBY, suelta vale 1; una entrada suelta, 0
            for entry, out in sides:
                b.put(f"{cid}.{entry}:r", "R", pin(entry), ground, r=1e5)
                b.put(f"{cid}.{out}", "H", pin(out), supply, ground, high=1 / s["high_ohms"], low=1 / s["low_ohms"], dh=s["drop_V"], dl=s["drop_V"], mean=True)
                self.means.append(f"{cid}.{out}")
                f, r = s["flyback_V"], s["flyback_ohms"]
                for tag, ends in (("u", (pin(out), supply)), ("d", (ground, pin(out)))):
                    b.put(f"{cid}.{out}:{tag}", "D", *ends, v=[0.0, f, f + 1], i=[0.0, 1e-6, 1 / r])
                seen = [th(pin(enable)), th(pin(entry)), {"terms": [[b.node(logic), 1], [b.node(ground), -1]], "high": s["works_V"], "low": s["works_V"] * 0.9}]
                if standby:
                    seen += [th(pin(part.pair[out])), th(pin(standby))]
                b.logic.append({"id": f"{cid}.{out}:u", "kind": "bridge_brake" if standby else "bridge", "in": seen, "out": [f"{cid}.{out}"], "tpd": 2e-6})

    def _needed(self) -> list[str]:
        """Las redes que hacen falta en cada tramo: las que tocan pilas, motores, servos y puentes."""
        ends = [e for cid, p in self.parts.items() if isinstance(p, Battery | Motor | Servo | Bridge | Sensor | Lcd | StepDriver | Esc | Relay | Regulator | Charger) for e in (f"{cid}.{x}" for x in self.circuit.spec(cid)["pins"])]
        return sorted({n for e in ends if (n := self.name(e)) in self.names})

    # --- En cada tramo ----------------------------------------------------------------------------

    def between(self, a: str, b: str) -> float:
        return self.volts.get(self.name(a), 0.0) - self.volts.get(self.name(b), 0.0)

    def _eats(self, cid: str, part: Any) -> bool:
        return isinstance(part, Sensor) and fed_pin(self.circuit.spec(cid)) is not None

    def step(self, seconds: float, reply: dict[str, Any] | None) -> None:
        if reply is None or "volts" not in reply:
            return
        self.volts = dict(zip(self.needed, reply["volts"], strict=True))
        self.values = mean = dict(zip(self.means, reply["mean"], strict=True))
        self.peaks = {}
        for tag, amps in mean.items():
            cid, _, pin = tag.partition(".")
            if pin and self.circuit.spec(cid)["kind"] == "board":
                feeds = self.circuit.info(tag)["role"] == "source"
                key = f"{cid}.feed" if feeds else tag
                self.peaks[key] = self.peaks.get(key, 0.0) + abs(amps) if feeds else abs(amps)
        for cid, part in self.parts.items():
            if isinstance(part, Battery):
                part.drain(-mean.get(cid, 0.0), self.between(f"{cid}.POS", f"{cid}.NEG"), seconds)
            elif isinstance(part, Esc):
                part.volts = self.between(f"{cid}.VBAT", f"{cid}.GBAT")
            elif isinstance(part, Brushless):
                continue
            elif isinstance(part, Relay):
                part.volts = self.between(f"{cid}.VCC", f"{cid}.GND")
                part.decide(int(self.between(f"{cid}.IN", f"{cid}.GND") > 0.5 * max(part.volts, 1.0)))
            elif isinstance(part, Regulator):
                part.volts, part.out = self.between(f"{cid}.IN+", f"{cid}.IN-"), self.between(f"{cid}.OUT+", f"{cid}.OUT-")
            elif isinstance(part, Charger):
                part.volts, part.cell = self.between(f"{cid}.IN+", f"{cid}.IN-"), self.between(f"{cid}.B+", f"{cid}.B-")
                part.amps = part.spec["charge_A"] if part.powered and part.cell < part.spec["full_V"] - 0.05 else 0.0
            elif isinstance(part, Motor):
                part.feel(mean.get(cid, 0.0), self.between(f"{cid}.M1", f"{cid}.M2"), 1.0 if abs(mean.get(cid, 0.0)) > 1e-4 else 0.0)
                if part.cpr:
                    part.vcc = self.between(f"{cid}.VCC", f"{cid}.GND")
            elif isinstance(part, Servo) or self._eats(cid, part):
                part.volts = self.between(f"{cid}.{fed_pin(self.circuit.spec(cid)) or 'VCC'}", f"{cid}.GND")
                if isinstance(part, Current):
                    part.amps, part.bus = self.between(f"{cid}.VIN+", f"{cid}.VIN-") / 0.1, self.between(f"{cid}.VIN-", f"{cid}.GND")
            elif isinstance(part, StepDriver):
                part.volts = self.between(f"{cid}.{part.supply[0]}", f"{cid}.{part.supply[1]}")
            elif isinstance(part, Bridge):
                part.volts, part.logic = self.between(f"{cid}.{part.spec['supply']}", f"{cid}.GND"), self.between(f"{cid}.{part.spec['logic']}", f"{cid}.GND")
                part.amps = {out: -mean.get(f"{cid}.{out}", 0.0) for out in part.outs}
                part.peak = max((abs(x) for x in part.amps.values()), default=0.0)
        for cid, amps in mean.items():
            if self.kinds.get(cid, ("",))[0] == "fuse":
                limits = self.kinds[cid][1]
                self.heat[cid] = max(0.0, self.heat.get(cid, 0.0) + (amps**2 - limits["rated_a"] ** 2) * seconds)
                if self.heat[cid] > limits["i2t"]:
                    self.blown.add(cid)
        if "look" in reply:
            self._look(reply["look"])

    def fed(self, cid: str) -> bool:
        """¿Le llega a un componente la tensión que pide? Con piezas en medio solo se sabe midiendo."""
        needs = [(e, self.circuit.info(e)) for e in self.circuit.with_role(cid, "power")]
        ground = next(iter(self.circuit.with_role(cid, "ground")), None)
        return bool(needs) and ground is not None and all(0.85 * x["min"] <= self.between(e, ground) <= 1.1 * x["max"] for e, x in needs)

    def hungry(self) -> list[dict[str, Any]]:
        """Componentes con piezas en su alimentación a los que no les llega la tensión que piden. Los avisos de montaje no lo saben."""
        out = []
        for cid, part in self.parts.items():
            if self.volts and not isinstance(part, Bridge) and self.circuit.beside(cid) and self.circuit.with_role(cid, "power") and not self.circuit.powered(cid) and not self.fed(cid):
                got = max(self.between(e, self.circuit.with_role(cid, "ground")[0]) for e in self.circuit.with_role(cid, "power"))
                out.append({"code": "voltage", "level": "error", "at": [cid], "text": f"A «{cid}» le llegan {got:.2f} V y no son los que necesita.", "fix": "Revisa las piezas que hay entre él y su alimentación."})
        return out

    def changes(self) -> list[list[Any]]:
        """Lo que la física y las pilas cambian en el circuito antes del tramo siguiente."""
        out: list[list[Any]] = [["setMode", cid, 1] for cid in self.blown]
        if self.figures:  # Lo que más se ha separado, y de pocas en pocas: cada una obliga a rehacer su zona
            far = sorted(((abs(self.hot.get(cid, ROOM) - self.felt.get(cid, ROOM)), cid) for cid in self.figures), reverse=True)[:3]
            for drift, cid in far:
                if drift >= DRIFT:
                    self.felt[cid] = self.hot[cid]
                    out += at_temperature(cid, self.kinds[cid][0], self.figures[cid], self.hot[cid])
        for cid, part in self.parts.items():
            if cid in self.circuit.shorted:
                continue
            if isinstance(part, Battery):
                self._tell(out, "setInput", cid, part.emf - part.amps * (part.ohms - self.ohms[cid]), 2e-3)
            elif isinstance(part, Brushless):
                continue
            elif isinstance(part, Motor):
                self._tell(out, "setInput", f"{cid}:e", part.k * part.speed, 1e-3)
                if part.cpr:
                    g = part.wants / 1000 / max(part.vcc or 0.0, 0.5) + 1e-9
                    if abs(g / self.sent.get(f"{cid}:q", 1e-6) - 1) > 0.03:
                        self.sent[f"{cid}:q"] = g
                        out.append(["setDrive", f"{cid}:q", [[g]]])
            elif isinstance(part, Servo | StepDriver | Esc | Relay | Regulator | Charger) or self._eats(cid, part):
                if isinstance(part, Relay):
                    for side in ("NO", "NC"):
                        g = 20.0 if side == part.closed else 1e-9
                        if self.sent.get(f"{cid}:{side}") != g:
                            self.sent[f"{cid}:{side}"] = g
                            out.append(["setDrive", f"{cid}:{side}", [[g]]])
                g = part.wants / 1000 / max(part.volts or 0.0, 0.5) + 1e-9
                if abs(g / self.sent.get(cid, 1e-6) - 1) > 0.03:
                    self.sent[cid] = g
                    out.append(["setDrive", cid, [[g]]])
        return out

    def _tell(self, out: list[list[Any]], what: str, ident: str, value: float, least: float) -> None:
        if abs(value - self.sent.get(ident, 1e9)) > least:
            self.sent[ident] = value
            out.append([what, ident, value])

    def patch(self, new: Mesh) -> list[list[Any]] | None:
        """Lo que hay que mandar para pasar de este circuito a otro que solo cambia botones y potenciómetros. None: hay que rehacerlo."""
        a, b = self.order, new.order
        if a["ask"] != b["ask"] or a["pins"] != b["pins"] or a["spec"]["logic"] != b["spec"]["logic"] or a["spec"].get("converters") != b["spec"].get("converters") or len(a["spec"]["parts"]) != len(b["spec"]["parts"]):
            return None
        out = []
        for x, y in zip(a["spec"]["parts"], b["spec"]["parts"], strict=True):
            if x == y:
                continue
            if x["k"] == "P" == y["k"] and x["id"] == y["id"] and x["n"] == y["n"]:
                out.append(["setMode", x["id"], y["m"]] if x["modes"] == y["modes"] else ["setDrive", x["id"], y["modes"]])
            elif x["k"] != "V" or {**x, "x": 0} != {**y, "x": 0}:
                return None
            elif y["id"] in self.kinds:
                out.append(["setInput", y["id"], y["x"]])
        for key in ("sent", "volts", "top", "seen", "heat", "felt"):
            setattr(new, key, getattr(self, key))
        return out

    def keep_warm(self, old: Mesh) -> None:
        """Tocar el montaje no enfría las piezas."""
        self.hurry = old.hurry
        self.hot, self.warm = ({cid: x for cid, x in was.items() if cid in self.kinds} for was in (old.hot, old.warm))
        if self.plate and old.plate:
            self.plate.take(old.plate)

    # --- Lo que se enseña de cada pieza -------------------------------------------------------------

    def _look(self, look: dict[str, list[float]]) -> None:
        volts = {"0": 0.0, **dict(zip(self.nets, look["volts"], strict=True))}
        watts: dict[str, float] = {}
        for cid, w in zip(self.warms, look["watts"], strict=True):
            watts[cid] = watts.get(cid, 0.0) + abs(w)
        for cid, (kind, limits, pins) in self.kinds.items():
            if kind == "regulator" and cid in watts:  # Lo que gasta él mismo va a masa, también cuando no da nada. El motor ya cuenta su paso de IN a OUT si conduce
                own, given = limits.get("iq", 0.0), dict(zip(self.flow, look["amps"], strict=True)).get(cid, 0.0)
                watts[cid] += own * max(volts.get(pins["OUT" if given > own / 2 else "IN"], 0.0) - volts.get(pins["GND"], 0.0), 0.0)
        # Media de verdad desde la última mirada: con pulsos, un instante no dice nada
        every = LOOK_EVERY * 0.005 * self.hurry
        on_plate = self.plate.step(watts, every) if self.plate else {}
        amps = {**dict(zip(self.flow, look["amps"], strict=True)), **dict(zip(self.glow, look["mean"], strict=True))}
        for cid, (kind, limits, pins) in self.kinds.items():
            if kind == "chip":
                self.seen[cid] = {"pins_V": {pin: round(volts.get(net, 0.0), 3) for pin, net in pins.items()}}
                continue
            if kind == "converter":
                self.seen[cid] = self._converter(cid, volts, amps.get(cid, 0.0), watts.get(cid, 0.0), on_plate.get(cid), every)
                continue
            ends = list(pins.values())
            a, b = ACROSS.get(kind, (0, 1))
            across = volts.get(ends[a], 0.0) - volts.get(ends[b], 0.0)
            i = amps.get(cid, 0.0)
            top = self.top.setdefault(cid, {"voltage": 0.0, "current": 0.0, "power": 0.0})
            power = 0.0 if kind == "capacitor" else watts.get(cid, abs(across * i))
            self.warm[cid] = warm = self.warm.get(cid, 0.0) + WARM * (power - self.warm.get(cid, 0.0))
            self.hot[cid] = heat = on_plate[cid] if cid in on_plate else self._heat(kind, limits, power, self.hot.get(cid, ROOM), every)
            now = {"voltage": abs(across), "current": abs(i), "power": warm}
            for key, value in now.items():
                top[key] = max(top[key], value)
            state: dict[str, Any] = {"volts": round(across, 3), "current_mA": round(i * 1000, 3), "power_mW": round(power * 1000, 2)}
            if kind not in ("supply", "switch"):
                state["temp_C"] = round(heat, 1)
            if kind == "led":
                state["light"] = round(min(max(i, 0.0) / limits["if_nominal"], 1.5), 3)
            elif kind == "supply":
                state |= {"current_mA": round(-i * 1000, 2), "power_mW": round(abs(across * i) * 1000, 1)}
            elif kind == "fuse":
                state["blown"] = cid in self.blown
            elif len(pins) > 2:
                state["pins_V"] = {pin: round(volts.get(net, 0.0), 3) for pin, net in pins.items()}
            self.seen[cid] = state

    def _converter(self, cid: str, volts: dict[str, float], amps: float, lost: float, temp: float | None, seconds: float) -> dict[str, Any]:
        c, limits = self.converters[cid], self.kinds[cid][1]
        back = {n: name for name, n in self.names.items()} | {0: "0"}
        at = lambda k: volts.get(back[c[k]], 0.0) - volts.get(back[c["gnd"]], 0.0)  # noqa: E731
        vin, out = at("vin"), at("out")
        self.warm[cid] = self.warm.get(cid, 0.0) + WARM * (lost - self.warm.get(cid, 0.0))
        self.hot[cid] = temp if temp is not None else self._heat("converter", limits, lost, self.hot.get(cid, ROOM), seconds)
        top = self.top.setdefault(cid, {"voltage": 0.0, "current": 0.0, "power": 0.0})
        top["voltage"] = max(top["voltage"], vin)
        on = out > 0.5 * c["tell"]["volts"] and vin > 0.9 * c["start"]
        return {"volts": round(out, 3), "current_mA": round(max(-amps, 0.0) * 1000, 1), "power_mW": round(lost * 1000, 1), "temp_C": round(self.hot[cid], 1), "input_V": round(vin, 3), "goal_V": round(c["tell"]["volts"], 3),
                "ripple_mV": round(1000 * c["tell"]["ripple"](vin), 2) if on else 0.0, "regulates": on and out > 0.97 * c["tell"]["volts"]}

    @staticmethod
    def _rth(kind: str, limits: dict[str, Any]) -> float:
        """Grados por vatio de una pieza suelta. La potencia máxima de un transistor es la que lo lleva de 25 a 150 °C: si es grande, lleva disipador."""
        rth = limits.get("rth_ja") or 0.0
        return min(rth, 125 / limits["pmax"]) if kind in ("npn", "pnp", "nmos", "pmos") and limits.get("pmax") else rth

    @staticmethod
    def _heat(kind: str, limits: dict[str, Any], watts: float, now: float, seconds: float) -> float:
        """Grados de una pieza suelta, fuera de una placa: sube `rth_ja` por vatio y tarda `tau`."""
        rth = Mesh._rth(kind, limits)
        return min(now + (ROOM + rth * watts - now) * min(seconds / limits["tau"], 1), HOTTEST) if rth else now

    def over(self) -> list[dict[str, Any]]:
        """Piezas a las que se les ha pedido más de lo que aguantan, de la más forzada a la menos."""
        out, burnt = [], []
        for cid in self.lost:
            out.append({"code": "converter_unknown", "level": "warning", "at": [cid], "text": f"«{cid}» no da nada: no se entiende el circuito que lleva alrededor.",
                        "fix": "Necesita su bobina entre SW y la salida (reductor) o entre la entrada y SW con un diodo (elevador). O pon una fuente en su salida."})
        for cid, c in self.converters.items():
            seen = self.seen.get(cid, {})
            coil = c["tell"]["coil"]
            if coil in self.kinds and abs(seen.get("current_mA", 0)) > 1050 * (most := self.kinds[coil][1].get("imax", 1e9)):
                out.append({"code": "device_current", "level": "error", "at": [coil], "text": f"«{coil}», la bobina de «{cid}», lleva {abs(seen['current_mA']) / 1000:.3g} A y admite {most:.3g}.", "fix": "Pon una bobina de más corriente."})
            if c["tell"]["guessed"]:
                out.append({"code": "converter_guess", "level": "info", "at": [cid], "text": f"A «{cid}» no se le sabe la tensión de referencia: se supone que saca {c['tell']['volts']:.3g} V.", "fix": "Pon `vref` con la cifra de su hoja."})
            if seen.get("current_mA", 0) > 50 and not seen["regulates"] and seen["volts"] < 0.9 * seen["goal_V"] and seen["input_V"] > c["start"]:
                out.append({"code": "converter_overload", "level": "error", "at": [cid], "text": f"«{cid}» no llega a {seen['goal_V']:.3g} V: se queda en {seen['volts']:.3g}. O arranca, o se le pide demasiado.", "fix": "Reduce lo que alimenta, dale más entrada o usa uno mayor."})
        for cid in sorted(self.blown):
            out.append({"code": "fuse_blown", "level": "error", "at": [cid], "text": f"El fusible «{cid}» se ha fundido.", "fix": "Busca qué pide tanta corriente y reinicia la simulación."})
        for cid, top in self.top.items():
            kind, limits, _ = self.kinds.get(cid, ("", {}, {}))
            for key, (what, unit, scale) in LIMITS.items():
                if kind in ("zener", "led", "diode", "schottky") and what == "voltage":
                    continue  # En inversa la avalancha ya se simula
                most = limits.get(key)
                if most and top[what] > 1.05 * most:
                    word = {"current": "por él pasan", "power": "disipa", "voltage": "recibe"}[what]
                    if scale > 1 and top[what] >= 1:
                        unit, scale = unit[1:], 1
                    given, most = (f"{x * scale:.3g}".replace(".", ",") for x in (top[what], most))
                    burnt.append((top[what] / limits[key], {"code": f"device_{what}", "level": "error", "at": [cid], "text": f"«{cid}» no aguanta: {word} {given} {unit} y admite {most}.",
                                  "fix": "Sube la resistencia que lo limita o usa una pieza mayor." if what != "voltage" else "Usa una pieza de más tensión."}))
        return out + [w for _, w in sorted(burnt, key=lambda x: -x[0])]

    def settled(self) -> dict[str, float]:
        """A cuántos grados acabaría cada pieza si todo siguiera como ahora."""
        out = {cid: min(ROOM + self._rth(kind, limits) * self.warm.get(cid, 0.0), HOTTEST) for cid, (kind, limits, _) in self.kinds.items() if cid in self.hot}
        return out | (self.plate.settled(self.warm) if self.plate else {})

    def states(self, every: bool = False) -> dict[str, Any]:
        if every or len(self.kinds) <= FULL:
            return dict(self.seen)
        return {cid: s for cid, s in self.seen.items() if s.get("temp_C", 0) >= 30 or self.kinds[cid][0] in ("led", "switch", "potentiometer", "supply", "regulator", "converter", "relay")}
