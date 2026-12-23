"""Cómo se comporta cada componente: un servo y una pantalla de caracteres. Los tiempos van en µs desde que arrancó la placa."""

from __future__ import annotations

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
        self.powered = False
        self.track = [angle, angle]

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
                top = self.spec["deg_per_s"] * seconds
                self.angle += min(max(self.goal - self.angle, -top), top)
        held = self.goal is not None and abs(self.goal - self.angle) > 2 and abs(self.effort) > 0.97
        self.stuck = self.stuck + seconds if held else 0.0
        self.track = [min(self.track[0], self.angle), max(self.track[1], self.angle)]

    @property
    def current(self) -> float:
        if not self.powered:
            return 0.0
        idle, stall = self.spec["idle_mA"], self.spec["stall_mA"]
        return idle + (stall - idle) * min(abs(self.effort), 1.0) if self.goal is not None else idle

    def state(self) -> dict[str, Any]:
        return {"powered": self.powered, "signal": self.goal is not None, "pulse_us": None if self.pulse is None else round(self.pulse, 1),
                "goal_deg": None if self.goal is None else round(self.goal, 1), "angle_deg": round(self.angle, 1),
                "current_mA": round(self.current), "stalled": self.stuck > 0.25}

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
