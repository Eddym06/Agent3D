"""Procesadores sueltos en una placa propia: el mismo chip que lleva un Arduino, con su programa y su emulador, pero alimentado por su pata VCC.

Solo los que Agent3D sabe ejecutar: ATmega328P, ATmega2560, ATmega32U4 y RP2040. Los pines llevan el nombre de Arduino (D13, A0, GP15), que es el del programa.
"""

from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path
from typing import Any

AMPS = 0.012  # A a 5 V y 16 MHz, sin periféricos: orden de magnitud
PICO_AMPS = 0.025  # A a 3,3 V, igual de aproximado
BUS = {"arduino:avr:uno": ("A4", "A5"), "arduino:avr:mega": ("D20", "D21"), "arduino:avr:leonardo": ("D2", "D3"), "rp2040:rp2040:rpipico": ("GP4", "GP5")}


@lru_cache(maxsize=4)
def _table(board: str) -> dict[str, str]:
    raw = json.loads((Path(__file__).parents[1] / f"firmware/host/{board}_pins.json").read_text("utf-8"))
    return {f"P{port}{bit}": pin for pin, port, bit in _ports(raw)}


def _mega() -> dict[str, str]:
    return _table("mega")


def _leonardo() -> dict[str, str]:
    return _table("leonardo")


def _pico() -> dict[str, str]:
    return {f"GPIO{k}": f"GP{k}" for k in range(29)}


def _ports(raw: Any) -> list[tuple[str, str, int]]:
    out = []
    for pin, at in (raw.get("pins", raw) if isinstance(raw, dict) else {}).items():
        if isinstance(at, dict) and "port" in at:
            out.append((pin, str(at["port"])[-1], int(at["bit"])))
        elif isinstance(at, list) and len(at) >= 2 and re.fullmatch(r"(PORT)?[A-L]", str(at[0])):
            out.append((pin, str(at[0])[-1], int(at[1])))
    return out


def _small() -> dict[str, str]:
    return {**{f"PD{k}": f"D{k}" for k in range(8)}, **{f"PB{k}": f"D{8 + k}" for k in range(6)}, **{f"PC{k}": f"A{k}" for k in range(6)}, "ADC6": "A6", "ADC7": "A7"}


CHIPS = {
    "chip_atmega328p": ("ATmega328P suelto", "arduino:avr:uno", r"ATMEGA328P?(?![A-Z\d])", _small),
    "chip_atmega2560": ("ATmega2560 suelto", "arduino:avr:mega", r"ATMEGA2560(?!\d)", _mega),
    "chip_atmega32u4": ("ATmega32U4 suelto", "arduino:avr:leonardo", r"ATMEGA32U4(?![A-Z\d])", _leonardo),
    "chip_rp2040": ("RP2040 suelto", "rp2040:rp2040:rpipico", r"RP2040(?!\d)", _pico),
}


def types() -> dict[str, dict[str, Any]]:
    out = {}
    for tid, (name, board, _, pins) in CHIPS.items():
        pico, wires = tid == "chip_rp2040", dict(zip(BUS[board], ("sda", "scl"), strict=True))
        rest = ("RUN", "SWCLK", "SWD") if pico else ("RESET", "AREF", "XTAL1", "XTAL2")
        found = {"VCC": {"role": "power", "min": 2.7, "max": 3.6 if pico else 5.5}, "GND": {"role": "ground"}, **{p: {"role": "none"} for p in rest},
                 **{p: {"role": "gpio", **({"bus": wires[p]} if p in wires else {})} for p in pins().values()}}
        clock, amps = "125 MHz" if pico else "16 MHz", PICO_AMPS if pico else AMPS
        about = ("El procesador de una Raspberry Pi Pico, en tu placa o suelto. Se le llega por GP0 a GP28 y vive de 3,3 V en VCC." if pico else "El procesador de un Arduino, en tu placa.") + f" Ejecuta su programa cuando le llega tensión por VCC. Se supone un reloj de {clock}."
        out[tid] = {"name": name, "kind": "board", "chip": True, "amps": amps, "board": board, "about": about,
                    "size": [10.0, 10.0, 1.2], "mass_g": 0.5, "rest": 1.0, "exit": [0, 0, -1], "props": {}, "joined": [],
                    "pins": {p: {**x, "at": [round(1.27 * (k % 8) - 4.4, 2), round(1.27 * (k // 8) - 4.4, 2), 0.0]} for k, (p, x) in enumerate(found.items())},
                    "figures": [{"what": "Reloj", "value": f"{clock}, aunque lleve otro cristal", "assumed": True}, {"what": "Consumo", "value": f"{amps * 1000:.0f} mA", "assumed": True}]}
    return out


def recognize(text: str, pads: dict[str, str]) -> tuple[str, dict[str, str]] | None:
    """`(tipo, pad → pin)` si es uno de los que se ejecutan y KiCad dice qué hace cada pata."""
    for tid, (_, _, how, pins) in CHIPS.items():
        if not re.search(rf"(?<![A-Z\d]){how}", text):
            continue
        known, out = pins(), {}
        for pad, fn in pads.items():
            words = set(re.split(r"[^A-Z\d]+", re.sub(r"_\d+$", "", fn).upper()))
            if port := next((w for w in words if w in known), None):
                out[pad] = known[port]
            elif words & {"VCC", "AVCC", "VDD", "UVCC", "IOVDD"}:
                out[pad] = "VCC"
            elif words & {"GND", "AGND", "UGND", "EP", "PAD"}:
                out[pad] = "GND"
            elif role := next((w for w in ("RESET", "AREF", "XTAL1", "XTAL2", "RUN") if w in words), None):
                out[pad] = role
        if {"VCC", "GND"} <= set(out.values()) and len(set(out.values())) > 0.8 * len(known):
            return tid, out
    return None
