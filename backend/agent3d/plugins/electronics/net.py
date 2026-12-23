"""Qué está unido con qué: redes, alimentación y masa común. No calcula corrientes: es continuidad, no SPICE."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from ...core.models import Document
from .schema import Electronics, catalog, prop

LEVELS = ("error", "warning")
_FEED = {"5V": "5 V", "3V3": "3,3 V"}


def volts(v: float) -> str:
    return f"{v:g}".replace(".", ",") + " V"


@dataclass
class Circuit:
    data: Electronics
    _up: dict[str, str] = field(default_factory=dict)

    def __post_init__(self) -> None:
        for cid, c in self.data.components.items():
            for group in catalog()[c.type]["joined"]:
                for pin in group[1:]:
                    self._join(f"{cid}.{group[0]}", f"{cid}.{pin}")
        for w in self.data.wires.values():
            self._join(w.a, w.b)
        self.nets: dict[str, list[str]] = {}
        for cid, c in self.data.components.items():
            for pin in catalog()[c.type]["pins"]:
                self.nets.setdefault(self.net(f"{cid}.{pin}"), []).append(f"{cid}.{pin}")
        self.shorted = {cid for net in self.nets.values() for cid in self._short(net)}

    def net(self, end: str) -> str:
        while (up := self._up.get(end, end)) != end:
            end = up
        return end

    def _join(self, a: str, b: str) -> None:
        a, b = self.net(a), self.net(b)
        if a != b:
            self._up[max(a, b)] = min(a, b)

    def info(self, end: str) -> dict[str, Any]:
        cid, _, pin = end.partition(".")
        return catalog()[self.data.components[cid].type]["pins"][pin]

    def with_role(self, cid: str, role: str) -> list[str]:
        return [f"{cid}.{pin}" for pin, x in catalog()[self.data.components[cid].type]["pins"].items() if x["role"] == role]

    def _short(self, net: list[str]) -> set[str]:
        """Placas con una salida de tensión unida a su masa o a otra tensión distinta."""
        out = [(e.partition(".")[0], self.info(e)) for e in net]
        feeds = {(cid, x["volts"]) for cid, x in out if x["role"] == "source"}
        grounded = any(x["role"] == "ground" for _, x in out)
        return {cid for cid, _ in feeds} if feeds and (grounded or len({v for _, v in feeds}) > 1) else set()

    def feed(self, cid: str) -> tuple[str, float] | None:
        """Quién alimenta a un componente y con cuántos voltios: hace falta la ida y la vuelta por masa. None si no hay circuito."""
        spec = catalog()[self.data.components[cid].type]
        if spec["kind"] == "board":
            return None if cid in self.shorted else ("USB", 5.0)
        ground = {self.net(e) for e in self.with_role(cid, "ground")}
        for end in self.with_role(cid, "power"):
            for other in self.nets[self.net(end)]:
                source, x = other.partition(".")[0], self.info(other)
                if x["role"] == "source" and source not in self.shorted and ground & {self.net(e) for e in self.with_role(source, "ground")}:
                    return other, float(x["volts"])
        return None

    def powered(self, cid: str) -> bool:
        spec, feed = catalog()[self.data.components[cid].type], self.feed(cid)
        if feed is None:
            return False
        need = next((x for x in spec["pins"].values() if x["role"] == "power"), None)
        return need is None or need["min"] <= feed[1] <= need["max"]

    def common(self, a: str, b: str) -> bool:
        """Dos componentes comparten masa. Sin ella, una señal no significa nada para el que la recibe."""
        return bool({self.net(e) for e in self.with_role(a, "ground")} & {self.net(e) for e in self.with_role(b, "ground")})

    def driver(self, end: str) -> str | None:
        """El pin de placa que manda en una entrada, si hay masa común."""
        cid = end.partition(".")[0]
        return next((o for o in self.nets[self.net(end)] if self.info(o)["role"] == "gpio" and self.common(cid, o.partition(".")[0])), None)

    def bus(self, cid: str) -> str | None:
        """La placa que habla por I2C con un componente: SDA con SDA, SCL con SCL y masa común."""
        found: list[set[str]] = []
        for kind in ("sda", "scl"):
            mine = next(e for e in self.with_role(cid, "bus") if self.info(e)["bus"] == kind)
            found.append({o.partition(".")[0] for o in self.nets[self.net(mine)] if self.info(o)["role"] == "gpio" and self.info(o).get("bus") == kind})
        return next((b for b in sorted(found[0] & found[1]) if self.common(cid, b)), None)


def review(data: Electronics, doc: Document) -> list[dict[str, Any]]:
    """Avisos de montaje, el más grave primero. Que no haya ninguno no quiere decir que el montaje real sea seguro."""
    circuit, known = Circuit(data), catalog()
    out: list[dict[str, Any]] = []

    def say(code: str, level: str, text: str, *at: str, fix: str = "") -> None:
        out.append({"code": code, "level": level, "text": text, "fix": fix, "at": list(at)})

    name = lambda cid: data.components[cid].name or known[data.components[cid].type]["name"]  # noqa: E731
    for cid in sorted(circuit.shorted):
        say("short", "error", f"Cortocircuito: una salida de tensión de «{name(cid)}» está unida a masa o a otra tensión.", cid,
            fix="Quita ese cable. Hasta entonces la placa no arranca.")
    seen: dict[tuple[str, int], str] = {}
    led: dict[str, str] = {}
    for cid, c in data.components.items():
        spec = known[c.type]
        if c.part and c.part not in doc.parts:
            say("part_missing", "warning", f"La pieza de «{name(cid)}» ya no existe.", cid, fix="Elige otra pieza o dale un sitio.")
        if c.drives:
            if c.drives.joint not in doc.joints:
                say("joint_missing", "warning", f"La junta que movía «{name(cid)}» ya no existe.", cid, fix="Elige otra junta en `drives`.")
            elif c.drives.joint in led:
                say("joint_shared", "warning", f"«{name(cid)}» y «{name(led[c.drives.joint])}» mueven la misma junta.", cid, led[c.drives.joint],
                    fix="Deja solo uno.")
            led.setdefault(c.drives.joint, cid)
        if spec["kind"] == "board":
            if not data.programs.get(cid) or not data.programs[cid].files:
                say("no_program", "warning", f"«{name(cid)}» no tiene programa.", cid, fix="Escríbelo con firmware.set_program.")
            continue
        power, ground = circuit.with_role(cid, "power")[0], circuit.with_role(cid, "ground")[0]
        need, feed = circuit.info(power), circuit.feed(cid)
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
                fix=f"Cámbialo a {'5V' if feed[1] < need['min'] else 'una salida más baja'}.")
            continue
        for end in circuit.with_role(cid, "signal"):
            if circuit.driver(end) is None:
                say("no_signal", "warning", f"A «{name(cid)}» no le llega señal: su pin {end.partition('.')[2]} no va a ningún pin de la placa.", cid,
                    fix="Únelo al pin que usa el programa.")
        if spec["kind"] == "lcd":
            host, address = circuit.bus(cid), int(prop(c, "address"))
            if host is None:
                say("no_bus", "warning", f"«{name(cid)}» no está bien unida al I2C: SDA con SDA y SCL con SCL.", cid,
                    fix="En un Uno, SDA es A4 y SCL es A5.")
            elif (host, address) in seen:
                say("same_address", "warning", f"«{name(cid)}» y «{name(seen[host, address])}» tienen la misma dirección I2C.", cid, seen[host, address],
                    fix="Cambia `address` en una.")
            else:
                seen[host, address] = cid
    return sorted(out, key=lambda w: LEVELS.index(w["level"]))
