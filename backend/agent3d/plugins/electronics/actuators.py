"""Variador con motor sin escobillas y solenoide.

El motor sin escobillas se calcula como uno de continua alimentado con la parte de la batería que manda el variador: no se
simulan las tres fases ni la conmutación. El solenoide es una bobina con su émbolo: tira o no tira según la tensión que le llega.
"""

from __future__ import annotations

from typing import Any

from .parts import Motor, Servo

LOW_US, HIGH_US = 1000, 2000
ARM_US = 500_000  # el mínimo seguido que pide antes de obedecer: así no arranca solo
PHASES = ("U", "V", "W")


class Brushless(Motor):
    def __init__(self, spec: dict[str, Any], turned: float = 0.0) -> None:
        volts = spec["volts"]
        super().__init__({"volts": volts, "rpm": spec["kv"] * volts, "idle_mA": spec["idle_mA"], "stall_mA": volts / spec["ohms"] * 1000, "inertia_gcm2": spec["inertia_gcm2"]}, turned)

    def drive(self, volts: float, way: int, limit: float) -> float:
        """Le pone el variador `volts` de media. Devuelve los amperios que pide. No frena: sin mando gira libre."""
        amps = min(max((volts - self.k * self.speed * way) / self.ohms, 0.0), limit) if volts > 0 else 0.0
        self.feel(amps * way, volts * way, 1.0 if amps > 0 else 0.0)
        return amps


class Esc:
    """Escucha pulsos de servo: 1000 µs es parado y 2000 µs a tope."""

    def __init__(self, spec: dict[str, Any]) -> None:
        self.spec = spec
        self.volts: float | None = None
        self.listener = Servo({}, LOW_US, HIGH_US)  # Mide el pulso igual que un servo
        self.listener.spec = {"dead_us": 2}
        self.armed, self.throttle, self.amps = False, 0.0, 0.0
        self.low_since: float | None = None

    @property
    def powered(self) -> bool:
        return (self.volts or 0.0) >= self.spec["min_V"]

    @property
    def wants(self) -> float:
        return self.spec["idle_mA"] + self.throttle * self.amps * 1000 if self.powered else 0.0

    def listen(self, edges: list[tuple[int, float]]) -> None:
        self.listener.listen(edges)

    def step(self, now_us: float) -> None:
        pulse = self.listener.pulse
        if not self.powered or pulse is None or now_us - self.listener.heard > 100_000:
            self.armed, self.throttle, self.low_since, self.listener.pulse = False, 0.0, None, None
            return
        if not self.armed:
            if pulse > LOW_US + 50:
                self.low_since = None
            else:
                self.low_since = now_us if self.low_since is None else self.low_since
                self.armed = now_us - self.low_since >= ARM_US
        span = min(max((pulse - LOW_US) / (HIGH_US - LOW_US), 0.0), 1.0)
        self.throttle = span if self.armed and span > 0.05 else 0.0

    def state(self) -> dict[str, Any]:
        return {"powered": self.powered, "volts": round(self.volts or 0.0, 2), "armed": self.armed, "throttle": round(self.throttle, 3), "current_mA": round(self.wants)}

    def since(self) -> dict[str, Any]:
        return {}


def wound(circuit: Any, esc: str, motor: str) -> int:
    """Cómo están unidas las tres fases: 1 gira derecho, -1 al revés (dos cambiadas), 0 falta alguna."""
    seen = []
    for pin in PHASES:
        mates = circuit.nets[circuit.net(f"{esc}.{pin}")]
        other = next((e.partition(".")[2] for e in mates if e.partition(".")[0] == motor), None)
        if other not in PHASES:
            return 0
        seen.append(PHASES.index(other))
    return 0 if len(set(seen)) < 3 else 1 if (seen[1] - seen[0]) % 3 == 1 else -1


class Solenoid(Motor):
    """Para el circuito es una resistencia en M1 y M2; no genera tensión ni gira."""

    def __init__(self, spec: dict[str, Any]) -> None:
        self.coil, self.spec, self.ohms = spec, {}, spec["ohms"]
        self.cpr, self.vcc, self.k, self.grip, self.drag, self.inertia = 0.0, None, 0.0, 0.0, 0.0, 1.0
        self.speed, self.amps, self.volts, self.tied, self.turned, self.top, self.stuck = 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0
        self.pulled = False

    def settle(self) -> None:
        """Tira desde la tensión mínima y suelta bastante por debajo: tiene histéresis."""
        volts = abs(self.volts)
        self.pulled = volts >= self.coil["pull_V"] or self.pulled and volts >= 0.3 * self.coil["volts"]

    def step(self, seconds: float) -> None:
        pass

    def state(self) -> dict[str, Any]:
        return {"powered": abs(self.volts) > 0.05, "volts": round(self.volts, 2), "current_mA": round(self.amps * 1000), "engaged": self.pulled}


class Relay:
    """Módulo de un relé: según lo que vea en IN, une COM con NO o con NC. No se simula el retardo ni el rebote."""

    def __init__(self, spec: dict[str, Any]) -> None:
        self.spec = spec
        self.volts: float | None = None
        self.on = False

    @property
    def powered(self) -> bool:
        return (self.volts or 0.0) >= self.spec["min_V"]

    @property
    def wants(self) -> float:
        return self.spec["idle_mA"] + (self.spec["coil_mA"] if self.on else 0.0) if (self.volts or 0.0) > 1 else 0.0

    def decide(self, level: int | None) -> None:
        """`level`: lo que hay en IN; None, suelto (el LED del optoacoplador no conduce)."""
        self.on = self.powered and level is not None and level == (0 if self.spec["active_low"] else 1)

    @property
    def closed(self) -> str:
        return "NO" if self.on else "NC"

    def state(self) -> dict[str, Any]:
        return {"powered": self.powered, "volts": round(self.volts or 0.0, 2), "engaged": self.on, "current_mA": round(self.wants)}

    def since(self) -> dict[str, Any]:
        return {}


class Buzzer:
    """Zumbador pasivo: suena a la frecuencia a la que el programa mueve su pin."""

    def __init__(self, spec: dict[str, Any]) -> None:
        self.spec = spec
        self.rose: float | None = None
        self.hz, self.cycles = 0.0, 0

    def listen(self, edges: list[tuple[int, float]], now_us: float) -> None:
        for level, at in edges:
            if level:
                if self.rose is not None and 0 < at - self.rose <= 50_000:
                    self.hz = 1e6 / (at - self.rose)
                    self.cycles += 1
                self.rose = at
        if self.rose is None or now_us - self.rose > 50_000:
            self.hz = 0.0

    def state(self) -> dict[str, Any]:
        return {"sounding": self.hz > 0, "hz": round(self.hz), "cycles": self.cycles}

    def since(self) -> dict[str, Any]:
        return {}


class Regulator:
    """Módulo reductor: mantiene la salida que marque su potenciómetro mientras la entrada llegue. No se simula el rizado."""

    def __init__(self, spec: dict[str, Any], volts: float) -> None:
        self.spec, self.set = spec, volts
        self.volts: float | None = None
        self.out, self.amps = 0.0, 0.0

    @property
    def target(self) -> float:
        fed = self.volts or 0.0
        return max(0.0, min(self.set, fed - self.spec["dropout_V"])) if fed >= self.spec["min_V"] else 0.0

    @property
    def wants(self) -> float:
        """Lo que pide a la entrada: la potencia que entrega más lo que pierde."""
        fed = self.volts or 0.0
        if fed < 1:
            return 0.0
        return self.spec["idle_mA"] + self.out * self.amps / (fed * self.spec["efficiency"]) * 1000

    def state(self) -> dict[str, Any]:
        return {"powered": self.out > 0.1, "volts": round(self.volts or 0.0, 2), "out_volts": round(self.out, 2), "current_mA": round(self.amps * 1000)}

    def since(self) -> dict[str, Any]:
        return {}


class Charger:
    """Cargador de una celda de litio: corriente constante hasta 4,2 V y luego tensión constante."""

    def __init__(self, spec: dict[str, Any]) -> None:
        self.spec = spec
        self.volts: float | None = None
        self.cell, self.amps = 0.0, 0.0

    @property
    def powered(self) -> bool:
        return (self.volts or 0.0) >= self.spec["min_V"]

    @property
    def ohms(self) -> float:
        """Resistencia de la fuente de 4,2 V que hace que no pase de su corriente."""
        return max(0.05, (self.spec["full_V"] - self.cell) / self.spec["charge_A"])

    @property
    def wants(self) -> float:
        return self.spec["idle_mA"] + self.amps * 1000 if self.powered else 0.0

    def state(self) -> dict[str, Any]:
        charging = self.powered and self.amps > 0.1 * self.spec["charge_A"]
        return {"powered": self.powered, "volts": round(self.volts or 0.0, 2), "charging": charging, "full": self.powered and not charging and self.cell > self.spec["full_V"] - 0.1,
                "battery_volts": round(self.cell, 2), "current_mA": round(self.amps * 1000)}

    def since(self) -> dict[str, Any]:
        return {}


class Keypad:
    """Teclado matricial: la tecla pulsada une su fila con su columna. Lo hace junto al emulador, que es donde se barre."""

    def __init__(self, keys: list[str], key: float) -> None:
        self.keys, self.key = keys, int(key)

    def state(self) -> dict[str, Any]:
        return {"key": self.key, "pressed": self.keys[self.key - 1] if self.key else ""}

    def since(self) -> dict[str, Any]:
        return {}
