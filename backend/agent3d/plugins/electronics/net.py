"""Qué está unido con qué: redes, alimentación y masa común, con tensiones nominales. Las corrientes las calcula `power`."""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ...core.models import Document
from .actuators import wound
from .parts import layout
from .schema import SILENT_KINDS, Electronics, Wire, prop, props

LEVELS = ("error", "warning")
SERIES = 10_000.0  # Ω: hasta aquí, una resistencia en serie deja pasar una señal digital
GUESSED = {"no_power", "no_ground", "voltage", "no_signal", "unused", "low_logic", "pin_overload"}  # avisos que solo miran cables
_FEED = {"5V": "5 V", "3V3": "3,3 V"}


def volts(v: float) -> str:
    return f"{v:g}".replace(".", ",") + " V"


@dataclass
class Circuit:
    data: Electronics
    _up: dict[str, str] = field(default_factory=dict)
    _pins: dict[str, dict[str, dict[str, Any]]] = field(default_factory=dict)

    def __post_init__(self) -> None:
        for cid in self.data.components:
            for group in self.spec(cid)["joined"]:
                for pin in group[1:]:
                    self._join(f"{cid}.{group[0]}", f"{cid}.{pin}")
        for w in self.data.wires.values():
            self._join(w.a, w.b)
        self.nets: dict[str, list[str]] = {}
        for cid in self.data.components:
            for pin in self.spec(cid)["pins"]:
                self.nets.setdefault(self.net(f"{cid}.{pin}"), []).append(f"{cid}.{pin}")
        for net in self.nets.values():  # Un pin de entrada y salida deja de dar tensión si otro se la da
            sources = [e for e in net if self.info(e)["role"] == "source"]
            for end in sources if len({e.partition(".")[0] for e in sources}) > 1 else ():
                cid, _, pin = end.partition(".")
                if self.info(end).get("input"):
                    self._pins[cid] = {**self.pins(cid), pin: {**self.info(end), "role": "none"}}
        self.shorted = {cid for net in self.nets.values() for cid in self._short(net)}

    def net(self, end: str) -> str:
        while (up := self._up.get(end, end)) != end:
            end = up
        return end

    def _join(self, a: str, b: str) -> None:
        a, b = self.net(a), self.net(b)
        if a != b:
            self._up[max(a, b)] = min(a, b)

    def spec(self, cid: str) -> dict[str, Any]:
        return self.data.known[self.data.components[cid].type]

    def pins(self, cid: str) -> dict[str, dict[str, Any]]:
        """Los pines de un componente tal como está puesto: la tensión de unas pilas depende de cómo se unen."""
        if cid not in self._pins:
            c, spec = self.data.components[cid], self.spec(cid)
            pins = dict(spec["pins"])
            if spec["kind"] == "battery":
                series, _, share, cell = layout(spec["battery"], props(self.data, c))
                pins["POS"] = {**pins["POS"], "volts": round(series * share * cell["volts"], 2)}
            elif spec["kind"] == "driver" and prop(self.data, c, "regulator"):
                pins[spec["driver"]["logic"]] = {**pins[spec["driver"]["logic"]], "role": "source", "volts": 5}
            elif spec["kind"] == "regulator":
                pins["OUT+"] = {**pins["OUT+"], "volts": float(prop(self.data, c, "volts"))}
            elif spec.get("device") == "supply":
                pins["POS"] = {**pins["POS"], "volts": float(prop(self.data, c, "volts"))}
            self._pins[cid] = pins
        return self._pins[cid]

    def info(self, end: str) -> dict[str, Any]:
        cid, _, pin = end.partition(".")
        return self.pins(cid)[pin]

    def with_role(self, cid: str, role: str) -> list[str]:
        return [f"{cid}.{pin}" for pin, x in self.pins(cid).items() if x["role"] == role]

    def _short(self, net: list[str]) -> set[str]:
        """Quién tiene una salida de tensión unida a su propia masa, o a otra tensión distinta con la que comparte masa."""
        out = [(e.partition(".")[0], self.info(e)) for e in net]
        feeds = {(cid, x["volts"]) for cid, x in out if x["role"] == "source"}
        own = {cid for cid, x in out if x["role"] == "ground"}
        return {a for a, v in feeds if a in own or any(v != w and self.common(a, b) for b, w in feeds)}

    def feed(self, cid: str, pin: str | None = None) -> tuple[str, float] | None:
        """Quién alimenta a un componente y con cuántos voltios: hace falta la ida y la vuelta por masa. None si no hay circuito.
        Con `pin`, solo por esa entrada."""
        spec = self.spec(cid)
        if spec["kind"] == "board" and not spec.get("chip"):
            return None if cid in self.shorted else ("USB", 5.0)
        ground = {self.net(e) for e in self.with_role(cid, "ground")}
        for end in [pin] if pin else self.with_role(cid, "power"):
            for other in self.nets[self.net(end)]:
                source, x = other.partition(".")[0], self.info(other)
                if x["role"] == "source" and source != cid and source not in self.shorted and (total := self._stack(source, float(x["volts"]), ground)) is not None:
                    return other, total
        return None

    def _stack(self, source: str, total: float, ground: set[str]) -> float | None:
        """Voltios de esa fuente hasta una de esas masas. Unas pilas pueden ir en serie con otras: la masa está en la última y se suman."""
        seen = {source}
        while True:
            low = {self.net(e) for e in self.with_role(source, "ground")}
            if ground & low:
                return total
            below = next((o for net in low for o in self.nets[net] if self.info(o)["role"] == "source" and self.spec(o.partition(".")[0])["kind"] == "battery"), None)
            if self.spec(source)["kind"] != "battery" or below is None or (source := below.partition(".")[0]) in seen | self.shorted:
                return None
            seen.add(source)
            total += float(self.info(below)["volts"])

    def powered(self, cid: str) -> bool:
        needs = [(end, self.info(end)) for end in self.with_role(cid, "power")]
        if not needs:
            return self.feed(cid) is not None
        return all((feed := self.feed(cid, end)) is not None and need["min"] <= feed[1] <= need["max"] for end, need in needs)

    def common(self, a: str, b: str) -> bool:
        """Dos componentes comparten masa. Sin ella, una señal no significa nada para el que la recibe."""
        return bool({self.net(e) for e in self.with_role(a, "ground")} & {self.net(e) for e in self.with_role(b, "ground")})

    def driver(self, end: str) -> str | None:
        """El pin de placa que manda en una entrada, si hay masa común."""
        cid = end.partition(".")[0]
        return next((o for net in self._near(end) for o in self.nets[net] if self.info(o)["role"] == "gpio" and self.common(cid, o.partition(".")[0])), None)

    def _near(self, end: str) -> list[str]:
        """La red de un pin y las que tiene al otro lado de una resistencia pequeña, que deja pasar la señal. Las de tensión fija no cuentan."""
        out = [self.net(end)]
        for net in out:
            for other in self.nets[net]:
                cid, _, pin = other.partition(".")
                if self.spec(cid).get("device") == "resistor" and prop(self.data, self.data.components[cid], "resistance") <= SERIES:
                    far = self.net(f"{cid}.{'2' if pin == '1' else '1'}")
                    if far not in out and not any(self.info(o)["role"] in ("source", "ground", "power") for o in self.nets[far]):
                        out.append(far)
        return out

    def beside(self, cid: str) -> bool:
        """¿Toca este componente alguna pieza suelta? Entonces lo que le llega hay que medirlo."""
        return any(self.spec(o.partition(".")[0])["kind"] == "device" for pin in self.pins(cid) for o in self.nets[self.net(f"{cid}.{pin}")])

    def bus(self, cid: str) -> str | None:
        """La placa que habla por I2C con un componente: SDA con SDA, SCL con SCL y masa común."""
        found: list[set[str]] = []
        for kind in ("sda", "scl"):
            mine = next(e for e in self.with_role(cid, "bus") if self.info(e)["bus"] == kind)
            found.append({o.partition(".")[0] for o in self.nets[self.net(mine)] if self.info(o)["role"] == "gpio" and self.info(o).get("bus") == kind})
        return next((b for b in sorted(found[0] & found[1]) if self.common(cid, b)), None)


RUNS = {"arduino:avr:uno", "arduino:avr:nano", "arduino:avr:mega", "arduino:avr:leonardo", "rp2040:rp2040:rpipico"}  # ATmega328P, 2560 y 32U4, y RP2040. De los ESP32, los de `ESP`
ESP: dict[str, dict[str, Any]] = json.loads((Path(__file__).parents[1] / "firmware/host/esp_chips.json").read_text("utf-8"))
# Pines que escuchan por cada puerto serie, del más antiguo al más nuevo. La Mega lleva cuatro.
FOLLOWS_SUPPLY = {"ultrasonic", "climate", "distance_switch", "reflect", "light", "knob", "module"}  # sensores que contestan a la tensión con la que se alimentan
BLUEPILL = "STMicroelectronics:stm32:GenF1:pnum=BLUEPILL_F103C8"
BLACKPILLS = {f"STMicroelectronics:stm32:GenF4:pnum=BLACKPILL_{c}" for c in ("F401CC", "F411CE")}
STM_ANALOG = {*(f"PA{n}" for n in range(8)), "PB0", "PB1"}
STM_FRAGILE = {*STM_ANALOG, "PB5", "PC13", "PC14", "PC15"}  # Los demás aguantan 5 V. En la Black Pill aguantan casi todos si no miden: se cuentan los mismos, por prudencia
PICO = "rp2040:rp2040:rpipico"  # Ningún pin aguanta más de 3,3 V
ANALOG = {BLUEPILL: STM_ANALOG, **dict.fromkeys(BLACKPILLS, STM_ANALOG), PICO: {"GP26", "GP27", "GP28"}, "arduino:avr:leonardo": {*(f"A{n}" for n in range(6)), "D4", "D6", "D8", "D9", "D10", "D12"}}
SERIAL_RX = {"arduino:avr:mega": ("D0", "D19", "D17", "D15"), BLUEPILL: ("PA3", "PB11"), **dict.fromkeys(BLACKPILLS, ("PA3", "PA12")), PICO: ("GP1", "GP13", "GP17", "GP5", "GP9", "GP21")}
Say = Callable[..., None]


def esp(board: str) -> dict[str, Any] | None:
    """El ESP32 que lleva una placa, si es de los que se ejecutan: ESP32, S3, C3 y P4. Los demás de la familia, no."""
    if not board.startswith("esp32:") or re.match(r"esp32(?:s2|c2|c5|c6|h2|p4_)", board.split(":")[2]):
        return None
    chip = re.match(r"esp32(?:s3|c3|p4)", board.split(":")[2])
    return ESP[chip[0] if chip else "esp32"]


def runs(board: str) -> bool:
    return board in RUNS or board == BLUEPILL or board in BLACKPILLS or esp(board) is not None


def logic_volts(board: str) -> float:
    """A qué tensión habla cada placa."""
    return 3.3 if board.startswith(("esp32:", "STMicroelectronics:", "rp2040:")) else 5.0


def fragile(board: str, pin: str) -> bool:
    """¿Se estropea este pin con 5 V?"""
    return esp(board) is not None or board == PICO or (board == BLUEPILL or board in BLACKPILLS) and pin in STM_FRAGILE


def _measures(board: str, pin: str) -> tuple[bool, str]:
    """Si un pin mide tensión, y cuáles lo hacen en su placa."""
    if chip := esp(board):
        return int(pin[4:]) in chip["analog"], "Únela a uno de estos: " + ", ".join(f"GPIO{n}" for n in sorted(chip["analog"])) + "."
    if board == BLUEPILL or board in BLACKPILLS:
        return pin in STM_ANALOG, "Únela a PA0…PA7, PB0 o PB1."
    return (pin in ANALOG[board], "Únela a GP26, GP27 o GP28." if board == PICO else "Únela a un pin A0 a A5.") if board in ANALOG else (pin.startswith("A"), "Únela a un pin A0 a A5.")


def _sensor(c: Circuit, cid: str, name: str, seen: dict[tuple[str, int], str], say: Say) -> None:
    spec = c.spec(cid)["sensor"]
    outs = [e for e in c.with_role(cid, "data") if e != f"{cid}.COM"] or (c.with_role(cid, "signal") if spec["device"] == "ws2812" else [])
    for end in outs:
        if not (pin := c.driver(end)):
            continue
        host, number = c.spec(pin.partition(".")[0])["board"], pin.partition(".")[2]
        measures, instead = _measures(host, number)
        analog = {spec.get("analog"), *(o["pin"] for o in spec.get("outs") or [] if o.get("volts"))}
        if end.partition(".")[2] in analog and not measures:
            say("not_analog", "warning", f"La salida analógica de «{name}» va a {pin}, que solo lee 0 o 1.", cid,
                fix=instead)
        if fragile(host, number) and spec["device"] in FOLLOWS_SUPPLY and pin in c.nets[c.net(end)] and (feed := c.feed(cid, f"{cid}.VCC")) and feed[1] > 3.6:
            say("over_voltage", "warning", f"«{name}» va a {volts(feed[1])} y su salida llega a {pin}, que aguanta 3,3 V: en la realidad puede dañar la placa.", cid,
                fix="Pon dos resistencias que la bajen (1 kΩ en serie y 2 kΩ a masa)" + ("." if c.info(f"{cid}.VCC")["min"] > 3.3 else ", o aliméntalo a 3,3 V."))
    if "SCL" in c.spec(cid)["pins"]:
        _i2c(c, cid, name, address_of(c, cid), seen, say)
    elif spec["device"] == "contact":
        if not any(c.info(o)["role"] == "gpio" for end in outs for o in c.nets[c.net(end)]):
            say("unused", "warning", f"«{name}» no va a ningún pin de la placa.", cid, fix="Une NO a un pin con INPUT_PULLUP, y COM a GND.")
        elif len(c.nets[c.net(f"{cid}.COM")]) == 1:
            say("no_ground", "error", f"El pin COM de «{name}» está suelto: al apretarlo no pasa nada.", cid, fix="Une COM a GND.")
    elif not any(c.driver(end) for end in outs):
        far = any(c.info(o)["role"] == "gpio" for end in outs for o in c.nets[c.net(end)])
        say("no_ground" if far else "unused", "error" if far else "warning", f"La masa de «{name}» no está unida a la de la placa." if far else f"Lo que mide «{name}» no llega a ninguna placa.", cid,
            fix=f"Une {cid}.GND con el GND de la placa." if far else f"Une {outs[0]} a un pin de la placa.")
    elif spec["device"] == "lidar":
        pin = c.driver(f"{cid}.TX") or ""
        board = c.spec(pin.partition(".")[0])
        rx = SERIAL_RX.get(board.get("board", ""), board.get("rx", ("D0",)))
        chip = esp(board.get("board", ""))  # Un ESP32 lleva sus puertos a cualquier pin, menos el del USB
        if chip and pin == f"{pin.partition('.')[0]}.GPIO{chip['console']}":
            say("needs_uart", "error", f"«{name}» está en {pin}, por donde le habla el USB a la placa.", cid, fix="Une TX a otro pin y ábrelo con Serial1.begin(velocidad, SERIAL_8N1, RX, TX).")
        code = c.data.programs.get(pin.partition(".")[0])
        if chip and code and any(re.search(r"\bSerial2\b", x) for x in code.files.values()):
            say("deaf_serial", "warning", f"El emulador de ESP32 no entrega lo que llega por Serial2, y ahí parece escuchar a «{name}».", cid,
                fix="Usa Serial1 con esos mismos pines: Serial1.begin(velocidad, SERIAL_8N1, RX, TX). En la placa real funciona igual.")
        elif not chip and pin.partition(".")[2] not in rx:
            say("needs_uart", "error", f"«{name}» manda {spec['baud']} bits por segundo: solo los entiende un puerto serie de verdad, y {pin} no lo es.", cid,
                fix=f"Une TX a {' o '.join(rx)}, y usa el Serial que corresponde con esa velocidad.")


def address_of(c: Circuit, cid: str) -> int:
    how = props(c.data, c.data.components[cid])
    return int(how.get("address", c.spec(cid).get("sensor", {}).get("address") or 0))


def _i2c(c: Circuit, cid: str, name: str, address: int, seen: dict[tuple[str, int], str], say: Say) -> None:
    host = c.bus(cid)
    if host is None:
        say("no_bus", "warning", f"«{name}» no está bien unida al I2C: SDA con SDA y SCL con SCL.", cid, fix="En un Uno, SDA es A4 y SCL es A5; en un ESP32, GPIO21 y GPIO22; en S3 y C3, GPIO8 y GPIO9; en una Blue Pill, PB7 y PB6; en un Leonardo, D2 y D3; en una Pico, GP4 y GP5; en un P4, GPIO7 y GPIO8.")
    elif (host, address) in seen:
        say("same_address", "warning", f"«{name}» y «{seen[host, address]}» tienen la misma dirección I2C.", cid, seen[host, address], fix="Cambia `address` en una.")
    else:
        seen[host, address] = cid


def _battery(c: Circuit, cid: str, name: str, say: Say) -> None:
    how = props(c.data, c.data.components[cid])
    _, side, share, _ = layout(c.spec(cid)["battery"], how)
    if how["reversed"]:
        text = f"En «{name}» hay pilas puestas al revés"
        if side > 1:
            say("battery_reversed", "error", f"{text}: las otras se descargan en ellas y se calientan.", cid, fix="Dales la vuelta antes de seguir (`reversed` = 0).")
        else:
            say("battery_reversed", "error", f"{text}: se restan y solo quedan {volts(c.pins(cid)['POS']['volts'])}.", cid, fix="Dales la vuelta (`reversed` = 0).")
    if share > 0 and all(len(c.nets[c.net(f"{cid}.{p}")]) == 1 for p in ("POS", "NEG")):
        say("unused", "warning", f"«{name}» no está unido a nada.", cid, fix="Une POS y NEG a lo que tenga que alimentar.")


def _encoder(c: Circuit, cid: str, name: str, say: Say) -> None:
    wired = [f"{cid}.{x}" for x in ("A", "B") if any(c.info(o)["role"] == "gpio" for o in c.nets[c.net(f"{cid}.{x}")])]
    if not wired:
        return  # El encoder se puede dejar sin usar
    if not c.powered(cid):
        say("no_power", "error", f"El encoder de «{name}» no tiene corriente: A y B no cambian.", cid, fix="Une VCC a 3,3 o 5 V y GND al GND de la placa.")
    elif any(c.driver(end) is None for end in wired):
        say("no_ground", "error", f"La masa del encoder de «{name}» no está unida a la de la placa.", cid, fix=f"Une {cid}.GND con el GND de la placa.")
    elif (feed := c.feed(cid, f"{cid}.VCC")) and feed[1] > 3.6:
        for end in wired:
            pin = c.driver(end) or ""
            board, _, number = pin.partition(".")
            if fragile(c.spec(board)["board"], number):
                say("over_voltage", "warning", f"El encoder de «{name}» va a {volts(feed[1])} y su salida llega a {pin}, que aguanta 3,3 V.", cid, fix="Aliméntalo a 3,3 V.")
                return


def _motor(c: Circuit, cid: str, name: str, say: Say) -> None:
    spec = c.spec(cid)["motor"]
    if spec.get("encoder"):
        _encoder(c, cid, name, say)
    sides = [[e for e in c.nets[c.net(f"{cid}.{p}")] if not e.startswith(f"{cid}.")] for p in ("M1", "M2")]
    if not all(sides):
        say("no_power", "warning", f"A «{name}» le falta un cable: los dos lados tienen que ir a algo.", cid, fix="Une M1 y M2 a las dos salidas de un controlador, o a unas pilas.")
        return
    if c.net(f"{cid}.M1") == c.net(f"{cid}.M2"):
        say("no_power", "warning", f"Los dos lados de «{name}» están unidos entre sí: no gira.", cid, fix="Llévalos a dos sitios distintos.")
        return
    for end in (e for side in sides for e in side if c.info(e)["role"] == "gpio"):
        say("pin_overload", "error", f"«{name}» está unido al pin {end}: pide hasta {spec['stall_mA']} mA y un pin aguanta 40. Dañaría la placa.", cid,
            fix="Pon un controlador (driver_l298n) entre la placa y el motor.")
    feeds = [(e, c.info(e)["volts"]) for side in sides for e in side if c.info(e)["role"] == "source"]
    if spec.get("one_way") and any(c.info(e)["role"] == "source" for e in sides[1]):
        say("reversed", "error", f"«{name}» tiene los cables cruzados: el de verdad no funciona así y puede dañarse.", cid, fix="El positivo va a M1 y el negativo a M2.")
    for end, v in feeds:
        if v > spec["max_V"]:
            say("voltage", "warning", f"«{name}» recibe {volts(v)} de {end} y es para {volts(spec['max_V'])} como mucho.", cid, fix="Usa menos pilas o un controlador con PWM.")


def _stepper(c: Circuit, cid: str, name: str, say: Say) -> None:
    spec = c.spec(cid)["stepper"]
    pins = ("A+", "A-", "B+", "B-") if spec["phases"] == "bipolar" else (*spec["order"], *spec["common"])
    loose = [p for p in pins if len(c.nets[c.net(f"{cid}.{p}")]) == 1]
    if loose:
        say("no_power", "warning", f"A «{name}» le falta un cable: {', '.join(loose)} está suelto.", cid, fix="Une todos sus hilos al controlador.")
    for pin in pins:
        for end in c.nets[c.net(f"{cid}.{pin}")]:
            if c.info(end)["role"] == "gpio":
                say("pin_overload", "error", f"«{name}» está unido al pin {end}: una bobina pide mucho más de lo que da un pin. Dañaría la placa.", cid,
                    fix="Pon un controlador (ULN2003 o A4988) entre la placa y el motor.")
                return


def _stepdriver(c: Circuit, cid: str, name: str, say: Say) -> None:
    spec = c.spec(cid)["stepdriver"]
    if spec["mode"] == "array":
        for entry in spec["outputs"].values():
            if c.driver(f"{cid}.{entry}") is None:
                say("no_signal", "warning", f"A la entrada {entry} de «{name}» no le llega señal de la placa.", cid, fix="Únela a un pin y junta las masas.")
        return
    mates = lambda pin: [o for o in c.nets[c.net(f"{cid}.{pin}")] if o != f"{cid}.{pin}"]  # noqa: E731
    if not mates("RST"):
        say("needs_reset", "error", f"RST de «{name}» está suelto: el A4988 no se despierta.", cid, fix="Puentea RST con SLP.")
    for pin in ("STEP", "DIR"):
        if not mates(pin):
            say("no_signal", "warning", f"{pin} de «{name}» está suelto.", cid, fix=f"Une {pin} a un pin de la placa.")
    if float(props(c.data, c.data.components[cid]).get("current", 0)) > 1.0:
        say("driver_overload", "warning", f"«{name}» está ajustado a más de 1 A por bobina: sin ventilador se calienta y corta.", cid, fix="Baja `current` o ventílalo.")


def _phases(c: Circuit, cid: str, name: str, say: Say) -> None:
    escs = [k for k in c.data.components if c.spec(k)["kind"] == "esc"]
    if not any(wound(c, k, cid) for k in escs):
        say("no_power", "warning", f"«{name}» no tiene sus tres fases unidas a un variador: no girará.", cid, fix="Une U, V y W del motor a los de un variador (ESC).")


def _coil(c: Circuit, cid: str, name: str, say: Say) -> None:
    for pin in ("M1", "M2"):
        mates = [e for e in c.nets[c.net(f"{cid}.{pin}")] if e != f"{cid}.{pin}"]
        if not mates:
            say("no_power", "warning", f"A «{name}» le falta un cable: {pin} está suelto.", cid, fix="Une sus dos hilos.")
        elif any(c.info(e)["role"] == "gpio" for e in mates):
            say("pin_overload", "error", f"«{name}» va directo a un pin: pide mucho más de lo que da. Dañaría la placa.", cid,
                fix="Pon un relé, un MOSFET o un puente entre la placa y la bobina, con un diodo.")
            return


def _driver(c: Circuit, cid: str, name: str, supply: float | None, say: Say) -> None:
    spec, used = c.spec(cid)["driver"], False
    if supply is not None and supply - spec["dropout_V"] < 4.5:
        say("low_logic", "warning", f"Con {volts(supply)}, el regulador de «{name}» no llega a los 4,5 V que pide su chip. Suele funcionar, sin garantía.", cid,
            fix="Dale 7 V o más, o quita el puente (`regulator` = 0) y une su pin 5V al de la placa.")
    for enable, *sides in spec["bridges"]:
        loaded = [out for _, out in sides if len(c.nets[c.net(f"{cid}.{out}")]) > 1]
        if not loaded:
            continue
        used = True
        for entry in (entry for entry, _ in sides):
            mates = c.nets[c.net(f"{cid}.{entry}")]
            if c.driver(f"{cid}.{entry}") is None and not any(c.info(o)["role"] in ("source", "ground") for o in mates):
                far = any(c.info(o)["role"] == "gpio" for o in mates)
                say("no_ground" if far else "no_signal", "error" if far else "warning",
                    f"La masa de «{name}» no está unida a la de la placa: no entiende sus señales." if far else f"A la entrada {entry} de «{name}» no le llega señal: cuenta como 0.", cid,
                    fix=f"Une {cid}.GND con el GND de la placa." if far else "Únela al pin que usa el programa.")
                if far:
                    return
        enabled = c.nets[c.net(f"{cid}.{enable}")]
        if len(enabled) > 1 and c.driver(f"{cid}.{enable}") is None and not any(c.info(o)["role"] == "source" for o in enabled):
            say("no_signal", "warning", f"El pin {enable} de «{name}» tiene cable y no le llega señal.", cid, fix="Únelo a un pin con PWM (~), o déjalo sin cable y va siempre a tope.")
    if not used:
        say("unused", "warning", f"«{name}» no tiene ningún motor.", cid, fix="Une OUT1 y OUT2 a los dos lados del motor.")


def _review(data: Electronics, doc: Document) -> list[dict[str, Any]]:
    """Avisos de montaje, el más grave primero. Que no haya ninguno no quiere decir que el montaje real sea seguro."""
    circuit, known = Circuit(data), data.known
    out: list[dict[str, Any]] = []

    def say(code: str, level: str, text: str, *at: str, fix: str = "") -> None:
        out.append({"code": code, "level": level, "text": text, "fix": fix, "at": list(at)})

    name = lambda cid: data.components[cid].name or known[data.components[cid].type]["name"]  # noqa: E731
    for cid in sorted(circuit.shorted):
        say("short", "error", f"Cortocircuito: una salida de tensión de «{name(cid)}» está unida a masa o a otra tensión.", cid,
            fix="Quita ese cable. Unas pilas en corto se calientan mucho." if known[data.components[cid].type]["kind"] == "battery" else "Quita ese cable. Hasta entonces la placa no arranca.")
    seen: dict[tuple[str, int], str] = {}
    led: dict[str, str] = {}
    for cid, c in data.components.items():
        spec = known[c.type]
        if c.part and c.part not in doc.parts:
            say("part_missing", "warning", f"La pieza de «{name(cid)}» ya no existe.", cid, fix="Elige otra pieza o dale un sitio.")
        for end in circuit.with_role(cid, "signal"):
            board, _, pin = (circuit.driver(end) or "").partition(".")
            if board and (chip := esp(known[data.components[board].type]["board"])) and int(pin[4:]) in chip["inputs"]:
                say("input_only", "error", f"El pin {pin} de «{name(board)}» solo lee: no puede mandar a «{name(cid)}».", cid, board, fix="Usa otro pin, por ejemplo GPIO18.")
        if c.drives:
            if c.drives.joint not in doc.joints:
                say("joint_missing", "warning", f"La junta que movía «{name(cid)}» ya no existe.", cid, fix="Elige otra junta en `drives`.")
            elif c.drives.joint in led:
                say("joint_shared", "warning", f"«{name(cid)}» y «{name(led[c.drives.joint])}» mueven la misma junta.", cid, led[c.drives.joint],
                    fix="Deja solo uno.")
            led.setdefault(c.drives.joint, cid)
        if spec["kind"] == "board":
            if data.programs.get(cid) and data.programs[cid].files and not runs(spec["board"]):
                say("cannot_run", "error", f"«{name(cid)}» se puede montar y cablear, pero Agent3D todavía no ejecuta sus programas.", cid,
                    fix="Para probar el programa, usa un arduino_uno, arduino_nano, arduino_mega, arduino_leonardo, esp32_devkit_v1, esp32_s3_devkitc, esp32_c3_supermini, esp32_p4_wifi6, stm32_bluepill, chip_stm32f411 (Black Pill) o chip_rp2040 (Pico).")
            if not data.programs.get(cid) or not data.programs[cid].files:
                say("no_program", "warning", f"«{name(cid)}» no tiene programa.", cid, fix="Escríbelo con firmware.set_program.")
            continue
        if spec["kind"] == "battery":
            _battery(circuit, cid, name(cid), say)
            continue
        if spec["kind"] == "motor":
            _motor(circuit, cid, name(cid), say)
            continue
        if spec["kind"] == "stepper":
            _stepper(circuit, cid, name(cid), say)
            continue
        if spec["kind"] == "keypad":
            if not all(any(circuit.info(e)["role"] == "gpio" for e in circuit.nets[circuit.net(f"{cid}.{p}")]) for p in ("R1", "C1")):
                say("no_signal", "warning", f"«{name(cid)}» no está unido a la placa.", cid, fix="Une R1 a R4 y C1 a C4 a ocho pines.")
            continue
        if spec["kind"] == "buzzer":
            if circuit.driver(f"{cid}.S") is None:
                say("no_signal", "warning", f"A «{name(cid)}» no le llega señal de la placa.", cid, fix="Une S a un pin y GND a su masa.")
            continue
        if spec["kind"] == "brushless":
            _phases(circuit, cid, name(cid), say)
            continue
        if spec["kind"] == "solenoid":
            _coil(circuit, cid, name(cid), say)
            continue
        if spec["kind"] == "sensor" and spec["sensor"]["device"] == "loadcell":
            continue
        if spec["kind"] == "sensor" and not circuit.with_role(cid, "power"):
            _sensor(circuit, cid, name(cid), seen, say)
            continue
        if spec["kind"] == "driver" and prop(data, c, "regulator"):
            logic = f"{cid}.{spec['driver']['logic']}"
            if other := next((o for o in circuit.nets[circuit.net(logic)] if o != logic and circuit.info(o)["role"] == "source"), None):
                say("two_sources", "error", f"El pin 5V de «{name(cid)}» ya saca 5 V y está unido a {other}, que también los da.", cid,
                    fix="Quita ese cable, o quita el puente con `regulator` = 0.")
        if spec["kind"] == "stepdriver":  # Antes de mirar la corriente: estos fallos son de cableado, la haya o no
            _stepdriver(circuit, cid, name(cid), say)
        bad = next((e for e in circuit.with_role(cid, "power") if (f := circuit.feed(cid, e)) is None or not circuit.info(e)["min"] <= f[1] <= circuit.info(e)["max"]), None)
        power, ground = bad or circuit.with_role(cid, "power")[0], circuit.with_role(cid, "ground")[0]
        need, feed = circuit.info(power), circuit.feed(cid, power)
        others = [e for e in circuit.nets[circuit.net(power)] if e != power]
        if feed is None:
            if not others:
                say("no_power", "error", f"«{name(cid)}» no tiene corriente: su pin {power.partition('.')[2]} está suelto.", cid,
                    fix=f"Únelo a una salida de {volts(need['min'])} a {volts(need['max'])}.")
            elif not any(circuit.info(e)["role"] == "source" for e in others):
                say("no_power", "error", f"«{name(cid)}» no tiene corriente: su pin {power.partition('.')[2]} no llega a ninguna salida de tensión.", cid,
                    fix="Únelo a 5V, no a un pin de señal.")
            elif not circuit.shorted:
                say("no_ground", "error", f"La masa de «{name(cid)}» no está unida a la de su alimentación.", cid,
                    fix=f"Une {ground} con el GND de la placa.")
            continue
        if not circuit.powered(cid):
            say("voltage", "error", f"«{name(cid)}» recibe {volts(feed[1])} y necesita de {volts(need['min'])} a {volts(need['max'])}.", cid,
                fix=f"Únelo a algo que dé de {volts(need['min'])} a {volts(need['max'])}.")
            continue
        if spec["kind"] == "driver":
            _driver(circuit, cid, name(cid), feed[1] if len(circuit.with_role(cid, "power")) == 1 else None, say)
            continue
        for end in circuit.with_role(cid, "signal"):
            if circuit.driver(end) is None:
                say("no_signal", "warning", f"A «{name(cid)}» no le llega señal: su pin {end.partition('.')[2]} no va a ningún pin de la placa.", cid,
                    fix="Únelo al pin que usa el programa.")
        if spec["kind"] == "sensor":
            _sensor(circuit, cid, name(cid), seen, say)
        if spec["kind"] == "lcd":
            _i2c(circuit, cid, name(cid), int(prop(data, c, "address")), seen, say)
    return sorted(out, key=lambda w: LEVELS.index(w["level"]))


def review(data: Electronics, doc: Document) -> list[dict[str, Any]]:
    """Avisos de montaje sin tropezar con conectores ni piezas sin simular: sus cables se juntan para revisar lo demás."""
    known = data.known
    silent = set()
    for cid, comp in data.components.items():
        kind = known.get(comp.type, {}).get("kind", "")
        if kind in SILENT_KINDS or kind not in ("board", "battery", "motor", "sensor", "driver", "lcd", "servo", "stepper", "stepdriver", "brushless", "solenoid", "esc", "relay", "buzzer", "regulator", "charger", "keypad"):
            silent.add(cid)
    if not silent:
        return _review(data, doc)
    parent: dict[str, str] = {}

    def find(item: str) -> str:
        parent.setdefault(item, item)
        while parent[item] != item:
            parent[item] = parent[parent[item]]
            item = parent[item]
        return item

    def union(a: str, b: str) -> None:
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[max(ra, rb)] = min(ra, rb)

    endpoints: set[str] = set()
    for wire in data.wires.values():
        union(wire.a, wire.b)
        endpoints.add(wire.a)
        endpoints.add(wire.b)
    groups: dict[str, set[str]] = {}
    for end in endpoints:
        if end.partition(".")[0] in silent:
            continue
        groups.setdefault(find(end), set()).add(end)
    wires: dict[str, Wire] = {}
    for i, group in enumerate(groups.values()):
        ends = sorted(group)
        for j in range(1, len(ends)):
            wires[f"r_{i}_{j}"] = Wire(a=ends[0], b=ends[j])
    components = {cid: c for cid, c in data.components.items() if cid not in silent}
    programs = {cid: p for cid, p in data.programs.items() if cid in components}
    filtered = data.model_copy(update={"components": components, "wires": wires, "programs": programs})
    whole = Circuit(data)
    out = [w for w in _review(filtered, doc) if w["code"] not in GUESSED or not whole.beside(w["at"][0])]
    out += [{"code": "short", "level": "error", "text": f"Cortocircuito: «{data.components[cid].name or cid}» tiene sus dos bornes unidos o choca con otra tensión.", "at": [cid], "fix": "Quita ese cable."}
            for cid in sorted(whole.shorted) if whole.spec(cid)["kind"] == "device"]
    for cid in sorted(silent):
        spec = known.get(data.components[cid].type, {})
        if spec.get("kind") == "unmodeled":
            name = data.components[cid].name or cid
            out.append({"code": "unmodeled", "level": "warning", "at": [cid],
                        "text": f"«{name}» está sin simular: no se reconoce como ningún componente con ficha.",
                        "fix": "Añade la propiedad Agent3D a su símbolo en KiCad o crea su ficha."})
    return sorted(out, key=lambda w: LEVELS.index(w["level"]))
