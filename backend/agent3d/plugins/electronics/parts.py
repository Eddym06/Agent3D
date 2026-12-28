"""Cómo se comporta cada clase de componente: servo, pantalla de caracteres, pilas, motor y puente. Los tiempos van en µs desde que arrancó la placa."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any


class Servo:
    """Mide pulsos y decide adónde ir. La fuerza y el choque los pone la física; sin junta, gira en vacío a su velocidad."""

    def __init__(self, spec: dict[str, Any], pulse_min: float, pulse_max: float, angle: float = 90.0) -> None:
        self.spec, self.low, self.high = spec, pulse_min, pulse_max
        self.angle, self.effort = angle, 0.0  # Lo que se mide: grados y fracción del par máximo
        self.pulse: float | None = None
        self.goal: float | None = None
        self.rose: float | None = None
        self.heard = float("-inf")
        self.stuck = 0.0  # s seguidos empujando sin llegar
        self.volts: float | None = None  # Lo que le llega de verdad. None: sin calcular, vale la primera cifra de la ficha
        self.powered = False
        self.track = [angle, angle]

    def _at_volts(self, key: str) -> float:
        """Una cifra de la ficha que cambia con la tensión: en línea recta por sus dos puntos."""
        value = self.spec[key]
        if not isinstance(value, list):
            return value
        (v0, v1), (y0, y1) = self.spec["volts"], value
        volts = min(max(v0 if self.volts is None else self.volts, 0.8 * v0), 1.1 * v1)
        return y0 + (y1 - y0) * (volts - v0) / (v1 - v0)

    @property
    def torque(self) -> float:
        return self._at_volts("torque_Nm")

    @property
    def rate(self) -> float:
        return self._at_volts("deg_per_s")

    def listen(self, edges: list[tuple[int, float]]) -> None:
        for level, at in edges:
            if level:
                self.rose = at
            elif self.rose is not None:
                width, self.rose = at - self.rose, None
                if not 300 <= width <= 3000:
                    continue
                self.heard = at
                if self.pulse is None or abs(width - self.pulse) > self.spec["dead_us"] / 2:
                    self.pulse = width

    def step(self, now: float, seconds: float, powered: bool, joined: bool) -> None:
        """`joined`: hay una junta que lo mueve de verdad, y `angle` y `effort` ya son medidas."""
        if not powered or now - self.heard > self.spec["silence_ms"] * 1000:
            self.goal = self.pulse = None
        elif self.pulse is not None:
            travel = self.spec["travel_deg"]
            self.goal = min(max((self.pulse - self.low) / (self.high - self.low), 0.0), 1.0) * travel
        self.powered = powered
        if not powered:
            self.rose = None
        if not joined:
            self.effort = 0.0
            if self.goal is not None:
                top = self.rate * seconds
                self.angle += min(max(self.goal - self.angle, -top), top)
        held = self.goal is not None and abs(self.goal - self.angle) > 2 and abs(self.effort) > 0.97
        self.stuck = self.stuck + seconds if held else 0.0
        self.track = [min(self.track[0], self.angle), max(self.track[1], self.angle)]

    @property
    def wants(self) -> float:
        """Lo que pide ahora, mA. Es también lo que toma si la alimentación se lo puede dar."""
        if not self.powered:
            return 0.0
        idle, stall = self.spec["idle_mA"], self.spec["stall_mA"]
        return idle + (stall - idle) * min(abs(self.effort), 1.0) if self.goal is not None else idle

    def state(self) -> dict[str, Any]:
        return {"powered": self.powered, "signal": self.goal is not None, "pulse_us": None if self.pulse is None else round(self.pulse, 1),
                "goal_deg": None if self.goal is None else round(self.goal, 1), "angle_deg": round(self.angle, 1),
                "current_mA": round(self.wants), "stalled": self.stuck > 0.25,
                **({} if self.volts is None else {"volts": round(self.volts, 2)})}

    def since(self) -> dict[str, Any]:
        out = {"angle_min": round(self.track[0], 1), "angle_max": round(self.track[1], 1)}
        self.track = [self.angle, self.angle]
        return out


_ROM = {0x5C: "¥", 0x7E: "→", 0x7F: "←", 0xDF: "°", 0xE4: "µ", 0xF4: "Ω", 0xF7: "π", 0xFF: "█", 0xE1: "ä", 0xEE: "ñ", 0xEF: "ö", 0xF5: "ü"}


class Lcd:
    """HD44780 visto a través de un PCF8574: P0 RS, P1 RW, P2 E, P3 luz y P4 a P7 los datos. Guarda la memoria, no una imagen."""

    def __init__(self) -> None:
        self.powered = False
        self.seen: list[str] = []
        self.off()

    def off(self) -> None:
        self.ram, self.glyphs = [0x20] * 0x80, [0] * 64
        self.at, self.glyph = 0, False
        self.wide, self.high = True, None  # Arranca en modo de 8 bits
        self.last, self.shown, self.light = 0, False, False
        self.rows, self.shift, self.right, self.slide = 1, 0, True, False
        self.changed = 0.0
        self.kept = True

    def power(self, on: bool) -> None:
        if not on and self.powered:
            self.off()
        self.powered = on

    def write(self, at: float, byte: int) -> None:
        fell = self.last & 4 and not byte & 4
        port, self.last, self.light = self.last, byte, bool(byte & 8)
        if not fell or port & 2:  # Leer del chip no se simula: los adaptadores habituales no lo hacen.
            return
        half, data = port >> 4, bool(port & 1)
        if self.wide and not data:
            self._order(half << 4)  # Las cuatro líneas bajas no están conectadas.
        elif self.high is None:
            self.high = half
        else:
            value, self.high = self.high << 4 | half, None
            self._put(value) if data else self._order(value)
        self.changed, self.kept = at, False

    def _order(self, b: int) -> None:
        if b & 0x80:
            self.at, self.glyph = b & 0x7F, False
        elif b & 0x40:
            self.at, self.glyph = b & 0x3F, True
        elif b & 0x20:
            self.wide, self.high = bool(b & 0x10), None
            if not self.wide:
                self.rows = 2 if b & 8 else 1
        elif b & 0x10:
            step = 1 if b & 4 else -1
            if b & 8:
                self.shift -= step
            else:
                self._move(step)
        elif b & 8:
            self.shown = bool(b & 4)
        elif b & 4:
            self.right, self.slide = bool(b & 2), bool(b & 1)
        elif b & 2:
            self.at, self.shift, self.glyph = 0, 0, False
        elif b & 1:
            self.ram = [0x20] * 0x80
            self.at, self.shift, self.right, self.glyph = 0, 0, True, False

    def _move(self, step: int) -> None:
        """Con dos líneas, tras la casilla 39 de la primera viene la 0 de la segunda (0x40)."""
        if self.glyph:
            self.at = (self.at + step) & 0x3F
        elif self.rows == 1:
            self.at = (self.at + step) % 80
        else:
            i = ((self.at >> 6) * 40 + min(self.at & 0x3F, 39) + step) % 80
            self.at = i // 40 * 0x40 + i % 40

    def _put(self, value: int) -> None:
        if self.glyph:
            self.glyphs[self.at & 0x3F] = value & 0x1F
        else:
            self.ram[self.at] = value
            if self.slide:
                self.shift += 1 if self.right else -1
        self._move(1 if self.right else -1)

    def cells(self) -> list[list[int]]:
        return [[self.ram[row * 0x40 + (i + self.shift) % 40] for i in range(16)] for row in range(2)]

    def lines(self) -> list[str]:
        if not (self.powered and self.shown):
            return ["", ""]
        char = lambda c: _ROM.get(c) or (chr(c) if 0x20 <= c < 0x7E else "·")  # noqa: E731
        return ["".join(map(char, row)).rstrip() for row in self.cells()][: 2 if self.rows == 2 else 1]

    def step(self, now: float) -> None:
        """Apunta cada texto que se queda quieto 50 ms: lo que alguien habría podido leer."""
        if not self.kept and now - self.changed > 50_000:
            self.kept = True
            text = "\n".join(self.lines()).strip("\n")
            if text and (not self.seen or self.seen[-1] != text):
                self.seen = [*self.seen, text][-20:]

    def state(self) -> dict[str, Any]:
        lit = self.powered and self.light
        out: dict[str, Any] = {"powered": self.powered, "lines": self.lines(), "backlight": lit, "on": self.powered and self.shown}
        return out | {"cells": self.cells() if out["on"] else None, "glyphs": self.glyphs if any(self.glyphs) else None}

    def since(self) -> dict[str, Any]:
        out, self.seen = {"screens": self.seen}, []
        return out


def along(curve: list[list[float]], x: float) -> float:
    """Valor de una curva dada por puntos, en línea recta entre ellos."""
    for (x0, y0), (x1, y1) in zip(curve, curve[1:], strict=False):
        if x <= x1:
            return y0 + (y1 - y0) * max(x - x0, 0.0) / (x1 - x0)
    return curve[-1][1]


def layout(spec: dict[str, Any], props: dict[str, Any]) -> tuple[int, int, float, dict[str, Any]]:
    """De un portapilas: cuántas en serie, cuántas en paralelo, qué parte de la tensión queda si hay pilas al revés, y su clase."""
    series, side = spec["configs"][props.get("config") or next(iter(spec["configs"]))]
    return series, side, 1 - 2 * int(props["reversed"]) / spec["count"], spec["cells"][props["cell"]]


class Battery:
    """Pilas unidas en serie, en paralelo o en las dos cosas. Baja de tensión al pedirle corriente y al gastarse."""

    def __init__(self, spec: dict[str, Any], props: dict[str, Any]) -> None:
        self.props = props
        self.series, self.side, self.share, self.cell = layout(spec, props)
        self.charge = float(props["charge"]) / 100
        self.amps, self.volts = 0.0, self.emf
        self.low, self.top = self.volts, 0.0

    @property
    def emf(self) -> float:
        return along(self.cell["curve"], self.charge) * self.series * self.share

    @property
    def ohms(self) -> float:
        empty, full = self.cell["ohms"]
        return (empty + (full - empty) * self.charge) * self.series / self.side

    def drain(self, amps: float, volts: float, seconds: float) -> None:
        self.amps, self.volts = amps, volts
        self.low, self.top = min(self.low, volts), max(self.top, amps)
        self.charge = min(max(self.charge - amps * seconds / 3.6 / (self.cell["mAh"] * self.side), 0.0), 1.0)

    def state(self) -> dict[str, Any]:
        out: dict[str, Any] = {"volts": round(self.volts, 2), "current_mA": round(self.amps * 1000), "charge_pct": round(self.charge * 100, 2)}
        if self.amps > 0.005:
            out["hours_left"] = round(self.charge * self.cell["mAh"] * self.side / (self.amps * 1000), 1)
        return out

    def since(self) -> dict[str, Any]:
        out = {"volts_min": round(self.low, 2), "current_max_mA": round(self.top * 1000)}
        self.low, self.top = self.volts, self.amps
        return out


class Motor:
    """Motor de continua con escobillas. Al girar genera una tensión que se opone: por eso frenado pide mucha más corriente."""

    def __init__(self, spec: dict[str, Any], turned: float = 0.0, ppr: float | None = None) -> None:
        self.spec = spec
        encoder = spec.get("encoder")
        # Flancos de A y B por vuelta del eje de salida; 0 si no lleva encoder
        self.cpr = 4 * (ppr or encoder["ppr"]) * encoder.get("gear", 1) if encoder else 0.0
        self.vcc: float | None = None  # Lo que le llega al encoder
        self.ohms = spec["volts"] / (spec["stall_mA"] / 1000)
        self.k = (spec["volts"] - spec["idle_mA"] / 1000 * self.ohms) / (spec["rpm"] * 0.10471975511965977)  # V·s = N·m/A
        self.grip = min(self.k, spec["stall_mNm"] / (spec["stall_mA"] - spec["idle_mA"])) if spec.get("stall_mNm") else self.k  # N·m/A que llegan al eje
        self.drag = self.grip * spec["idle_mA"] / 1000  # N·m que se come él solo
        self.inertia = spec["inertia_gcm2"] * 1e-7
        self.speed, self.amps, self.volts, self.tied = 0.0, 0.0, 0.0, 0.0  # rad/s, A, V y parte del tramo con el circuito cerrado
        self.turned, self.top, self.stuck = turned, 0.0, 0.0  # vueltas, A y s

    def feel(self, amps: float, volts: float, tied: float) -> None:
        self.amps, self.volts, self.tied = amps, volts, tied
        self.top = max(self.top, abs(amps))

    @property
    def slope(self) -> float:
        """Cuánto par pierde por cada rad/s, N·m·s."""
        return self.k * self.grip * self.tied / self.ohms

    def push(self) -> float:
        """Par en el eje, N·m, descontado su rozamiento. Este nunca lo hace girar: solo lo frena."""
        torque = self.grip * self.amps
        if abs(self.speed) < 0.5 and abs(torque) <= self.drag:
            return 0.0
        way = self.speed if abs(self.speed) >= 0.5 else torque
        return torque - self.drag * (1 if way > 0 else -1)

    def step(self, seconds: float) -> None:
        """Sin nada en el eje. Implícito: aguanta tramos más largos que lo que tarda en acelerar."""
        push, before = self.push(), self.speed
        if push == 0.0 and abs(before) < 0.5:
            self.speed = 0.0
        else:
            self.speed += push * seconds / (self.inertia + self.slope * seconds)
            if before * self.speed < 0 and abs(self.grip * self.amps) <= self.drag:
                self.speed = 0.0
        self.moved(seconds)

    def moved(self, seconds: float) -> None:
        self.turned += self.speed * seconds / 6.283185307179586
        self.stuck = self.stuck + seconds if abs(self.amps) > 0.6 * abs(self.volts) / self.ohms and abs(self.amps) * self.grip > self.drag and abs(self.speed) < 20 else 0.0

    @property
    def wants(self) -> float:
        """Lo que gasta el encoder, mA."""
        return self.spec["encoder"]["idle_mA"] if self.cpr else 0.0

    def state(self) -> dict[str, Any]:
        count = {"counts": int(self.turned * self.cpr // 1)} if self.cpr else {}
        return count | {"powered": abs(self.volts) > 0.05, "volts": round(self.volts, 2), "rpm": round(self.speed / 0.10471975511965977), "turns": round(self.turned, 2),
                "current_mA": round(self.amps * 1000), "torque_mNm": round(self.push() * 1000, 2), "stalled": self.stuck > 0.25}

    def since(self) -> dict[str, Any]:
        out, self.top = {"current_max_mA": round(self.top * 1000)}, abs(self.amps)
        return out


class Bridge:
    """Puente doble para dos motores. Solo sabe de sí mismo si tiene tensión; qué manda en cada salida lo mira `power.Grid`."""

    def __init__(self, spec: dict[str, Any], regulator: bool) -> None:
        self.spec, self.regulator = spec, regulator
        self.outs = {out: (enable, entry) for enable, *sides in spec["bridges"] for entry, out in sides}
        self.volts, self.logic, self.amps, self.peak, self.top = 0.0, 0.0, dict.fromkeys(self.outs, 0.0), 0.0, 0.0
        self.pair = {a[1]: b[0] for _, x, y in spec["bridges"] for a, b in ((x, y), (y, x))}  # salida → la entrada de su pareja

    @property
    def works(self) -> bool:
        return self.logic >= self.spec["works_V"]

    def order(self, out: str, read: Callable[[str, int], int | None]) -> int | None:
        """Qué hace una salida: 1 arriba, 0 abajo, None suelta. `read(pin, suelto)` dice qué hay en una entrada."""
        if out not in self.outs or not self.works:
            return None
        enable, entry = self.outs[out]
        if not (standby := self.spec.get("standby")):
            return read(entry, 0) if read(enable, 1) else None
        if not read(standby, 0):
            return None
        value, other = read(entry, 0), read(self.pair[out], 0)
        if value == other:
            return 0 if value else None
        return value if read(enable, 0) else 0

    def state(self) -> dict[str, Any]:
        self.top = max(self.top, self.peak)
        return {"powered": self.works, "volts": round(self.volts, 2), "logic_volts": round(self.logic, 2), "outputs_mA": {k: round(v * 1000) for k, v in self.amps.items()}}

    def since(self) -> dict[str, Any]:
        out, self.top = {"current_max_mA": round(max(self.top, self.peak) * 1000)}, 0.0
        return out
