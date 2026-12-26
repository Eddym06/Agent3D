"""Reguladores conmutados, promediados: ni un pulso, solo lo que hacen de media. Mantienen su salida, piden a la entrada la potencia que dan
más lo que pierden, y se paran si falta entrada o se les pide demasiado. El rizado se estima con su fórmula, no se simula.

Qué es (reductor o elevador), cuál es su salida y a qué tensión sale del circuito que lleva alrededor: su bobina, su diodo y su divisor.
"""

from __future__ import annotations

import math
import re
from typing import Any

PINS = ("VIN", "GND", "SW", "FB", "EN", "VOUT")
FIGURES: dict[str, tuple[float, str, str]] = {  # nombre → (de fábrica, unidad, qué es)
    "vref": (0.0, "V", "Tensión que mantiene en FB. 0: se deduce del nombre de la red de salida"),
    "vin_min": (4.5, "V", "Entrada con la que arranca"),
    "vin_max": (28.0, "V", "Entrada que aguanta"),
    "amps": (2.0, "A", "Corriente que corta: de salida en un reductor, de entrada en un elevador"),
    "efficiency": (0.88, "", "Rendimiento a media carga"),
    "freq": (5e5, "Hz", "A qué ritmo conmuta: solo para estimar el rizado"),
    "soft_ms": (2.0, "ms", "Lo que tarda en subir al arrancar"),
    "iq": (1e-3, "A", "Lo que gasta él solo"),
    "en_low": (0.0, "", "1 si se enciende con EN bajo"),
}
SAFE = {"rth_ja": 60.0, "tau": 10.0}

# Número de parte → cifras de catálogo, redondeadas. Lo que falta es lo genérico
_BUCK: list[tuple[str, dict[str, float]]] = [
    (r"LM2596|LM2676", {"vref": 1.23, "vin_max": 40, "amps": 3, "efficiency": 0.8, "freq": 1.5e5}), (r"LM2576", {"vref": 1.23, "vin_max": 40, "amps": 3, "efficiency": 0.78, "freq": 5.2e4}),
    (r"LM267[45]", {"vref": 1.21, "vin_max": 40, "amps": 1, "efficiency": 0.88, "freq": 2.6e5}), (r"MP1584", {"vref": 0.8, "vin_max": 28, "amps": 3, "freq": 1e6}), (r"MP2307", {"vref": 0.925, "vin_min": 4.75, "vin_max": 23, "amps": 3, "freq": 3.4e5}),
    (r"MP2359", {"vref": 0.81, "vin_max": 24, "amps": 1.2, "freq": 1.4e6}), (r"MP2315", {"vref": 0.791, "vin_max": 24, "amps": 3}), (r"TPS5430|TPS5431", {"vref": 1.221, "vin_min": 5.5, "vin_max": 36, "amps": 3}),
    (r"TPS5433[12]", {"vref": 0.8, "vin_min": 3.5, "vin_max": 28, "amps": 3, "freq": 5.7e5}), (r"TPS54302", {"vref": 0.596, "vin_max": 28, "amps": 3, "freq": 4e5}), (r"TPS56[23]20[0-9]", {"vref": 0.768, "vin_max": 17, "amps": 3, "freq": 6.5e5}),
    (r"TLV6256\d", {"vref": 0.6, "vin_min": 2.5, "vin_max": 5.5, "amps": 2, "efficiency": 0.92, "freq": 1.5e6}), (r"AP632\d\d", {"vref": 0.8, "vin_min": 3.8, "vin_max": 32, "amps": 2, "freq": 1.1e6}),
    (r"TPS56424\d", {"vref": 0.6, "vin_min": 3, "vin_max": 17, "amps": 4, "freq": 1.2e6}), (r"SIC431", {"vref": 0.6, "vin_min": 4.5, "vin_max": 24, "amps": 24, "efficiency": 0.93, "freq": 1e6}),
]
_BOOST: list[tuple[str, dict[str, float]]] = [
    (r"MT3608", {"vref": 0.6, "vin_min": 2, "vin_max": 24, "amps": 4, "freq": 1.2e6}), (r"XL6009", {"vref": 1.25, "vin_min": 5, "vin_max": 32, "amps": 4, "freq": 4e5}), (r"LM2577", {"vref": 1.23, "vin_min": 3.5, "vin_max": 40, "amps": 3, "efficiency": 0.8, "freq": 5.2e4}),
    (r"TPS61040", {"vref": 1.233, "vin_min": 1.8, "vin_max": 6, "amps": 0.4, "efficiency": 0.85, "freq": 1e6}), (r"MCP1640", {"vref": 1.21, "vin_min": 0.65, "vin_max": 5.5, "amps": 0.8, "freq": 5e5}),
]
_NAMES = {"VIN": r"\+?P?VIN\w?|IN|VBAT|VDD|VCC", "GND": r"[PAS]?GND|EP|PAD|DAP|EPAD|POWERPAD|VSS", "SW": r"SW\d?|LX\d?|PH|SWITCH|DRAIN", "FB": r"V?FB|FEEDBACK|VSENSE|ADJ", "EN": r"EN(ABLE)?|EN/UVLO|EN/SYNC|RUN|SHDN|ON/OFF|CE", "VOUT": r"VOUT|VO|VOS"}


def recognize(text: str, lib: str, pads: dict[str, str]) -> tuple[dict[str, Any], dict[str, str]] | None:
    """`(cifras, pad → pata)` si es un regulador conmutado con sus patas dichas por KiCad."""
    known = next((dict(figs) for how, figs in (*_BUCK, *_BOOST) if re.search(rf"(?<![A-Z\d]){how}", text)), None)
    if known is None and not (lib.upper().startswith("REGULATOR_SWITCHING") or re.search(r"(BUCK|BOOST|STEP[- ]?(UP|DOWN)).*(CONVERTER|REGULATOR)", text)):
        return None
    if re.search(r"CONTROLLER|INVERTING|FLYBACK|OFFLINE|OFF-LINE|SEPIC|BUCK[-/ ]BOOST", text) and known is None:
        return None  # Llevan los transistores fuera o un transformador
    clean = {pad: re.sub(r"[{}_\s]", "", re.sub(r"_\d+$", "", fn)).upper() for pad, fn in pads.items()}
    roles = {pad: next((role for role, how in _NAMES.items() if re.fullmatch(how, fn.replace("~", ""))), None) for pad, fn in clean.items()}
    outs = [pad for pad, fn in clean.items() if fn in ("OUT", "OUTPUT")]
    for pad in outs:  # En un LM2596 «OUT» es la pata que conmuta
        roles[pad] = "SW" if "SW" not in roles.values() and "FB" in roles.values() else "VOUT"
    if "VCC" in clean.values() and any(re.fullmatch(r"\+?P?VIN\w?|IN", x) for x in clean.values()):
        roles = {pad: None if clean[pad] in ("VCC", "VDD") else role for pad, role in roles.items()}  # Es su alimentación interna
    have = set(roles.values())
    if not {"VIN", "GND"} <= have or not have & {"SW", "VOUT"} or not have & {"FB", "VOUT"}:
        return None
    figs = known or {}
    if known is None:
        if m := re.search(r"(\d+(?:\.\d+)?)\s*(M?)A\b(?!H)", text):
            figs["amps"] = float(m[1]) / (1000 if m[2] else 1)
        if m := re.search(r"(\d+(?:\.\d+)?)\s*(?:V)?\s*(?:-|TO|~)\s*(\d+(?:\.\d+)?)\s*V", text):
            figs |= {"vin_min": float(m[1]), "vin_max": float(m[2])}
        if m := re.search(r"(\d+(?:\.\d+)?)\s*(K|M)HZ", text):
            figs["freq"] = float(m[1]) * {"K": 1e3, "M": 1e6}[m[2]]
    if m := re.search(r"[A-Z]\w*-(\d{1,2}(?:\.\d)?)(?:V\d?)?(?![\d.A-Z])", text.split(" ")[0]) or re.search(r"(\d+(?:\.\d+)?)\s*V,? FIXED|FIXED (\d+(?:\.\d+)?)\s*V", text):
        volts = float(next(x for x in m.groups() if x))
        if 0.8 <= volts <= 24:
            figs["vref"] = volts
    if any("~" in fn and "ON" in fn for fn in clean.values()):
        figs["en_low"] = 1.0
    return figs, {pad: role for pad, role in roles.items() if role}


def _named(net: str) -> float | None:
    """«+3V3», «5V_AON», «VCC_1.8V» → voltios."""
    m = re.search(r"(?<![\d.])(\d{1,2})V(\d{1,2})(?!\d)", net.upper()) or re.search(r"(?<![\d.])(\d{1,2}(?:\.\d+)?)()V", net.upper())
    return float(f"{m[1]}.{m[2]}") if m and m[2] else float(m[1]) if m else None


def assemble(b: Any, eid: str, pins: dict[str, str], p: dict[str, float]) -> dict[str, Any] | None:
    """Pone sus piezas en el constructor `b`, que ya tiene todas las demás, y devuelve lo que necesita su control. None: no se entiende el circuito."""
    at = {k: b.node(v) for k, v in pins.items()}
    names = {n: name for name, n in b.names.items()}
    touching = lambda node, k: [e for e in b.parts if e["k"] == k and node in e["n"][:2] and e["n"][0] != e["n"][1]]  # noqa: E731
    beyond = lambda e, node: e["n"][1] if e["n"][0] == node else e["n"][0]  # noqa: E731
    vin, gnd, sw = at["VIN"], at["GND"], at.get("SW")
    coils = [e for e in touching(sw, "L")] if sw is not None else []
    feeds = [e for e in coils if beyond(e, sw) == vin]
    boost = bool(feeds)
    if boost:
        out = next((e["n"][1] for e in touching(sw, "D") if e["n"][0] == sw and e["n"][1] not in (vin, gnd)), at.get("VOUT"))
    elif coils:
        out = beyond(coils[0], sw)
        if out == gnd:
            return None  # Saca una tensión negativa
    else:
        out = at.get("VOUT")  # Un módulo con la bobina dentro
    if out is None:
        return None
    near = _near(b, out)
    farads = sum(e["c"] for e in b.parts if e["k"] == "C" and (e["n"][0] in near and e["n"][1] == gnd or e["n"][1] in near and e["n"][0] == gnd)) or 1e-5
    henries = coils[0]["l"] if coils else 4.7e-6
    fb = at.get("FB", out)
    gs = lambda other: sum(1 / e["r"] for e in touching(fb, "R") if beyond(e, fb) == other)  # noqa: E731
    up, down = gs(out), gs(gnd)
    ratio = 1.0 if fb == out or not up else 1 + down / up  # salida entre FB
    vref, guess = p["vref"], None
    if vref <= 0:
        guess = _named(names.get(out, ""))
        vref = guess / ratio if guess else 0.8
    elif ratio > 1 and vref >= 3 and p.get("fixed", 0):
        ratio = 1.0
    r = min(max(0.7 * math.sqrt(henries / farads), 0.02 * vref * ratio / min(p["amps"], 3.0)), 0.5)  # Más floja de lo que toca, y su control la corrige
    tau = min(max(4 * r * farads + 2 * henries / r, 2e-5), 5e-3)
    en = at.get("EN", -1)
    if en >= 0 and not _driven(b, en, gnd):
        en = -1  # Lo manda un chip que no se simula: se supone encendido
    source, drive = f"{eid}#s", out
    if coils:  # De media, una bobina es la resistencia de su hilo: por ella pasa la corriente de verdad y se calienta
        coil = coils[0]
        coil["r"] = max(coil.get("r") or 0.0, 1e-3)
        coil["k"] = "R"
        del coil["l"]
        drive = out if boost else sw
    b.put(f"{eid}:s", "V", source, pins["GND"], r=1e-3, x=0.0, soft=True)
    b.parts.append({"id": eid, "k": "P", "n": [drive, b.node(source), gnd], "modes": [[1e-9], [1 / r]], "m": 0})  # Encendido da y recoge, como uno síncrono: sin tramos que saltar
    b.put(f"{eid}:i", "I", pins["SW" if boost and coils else "VIN"], pins["GND"], x=0.0)
    b.put(f"{eid}:q", "P", pins["VIN"], pins["GND"], pins["GND"], modes=[[p["iq"] / 12]])
    volts = vref * ratio
    ripple = lambda v_in: _ripple(boost, v_in, volts, henries, farads, p["freq"])  # noqa: E731
    return {"id": eid, "vin": vin, "gnd": gnd, "drive": drive, "out": out, "fb": fb, "en": en, "en_low": bool(p["en_low"]), "boost": boost, "vref": vref, "ratio": ratio, "r": r, "tau": tau,
            "start": p["vin_min"], "amps": p["amps"], "eff": p["efficiency"], "soft": max(p["soft_ms"], 0.05) * 1e-3, "tell": {"volts": volts, "ripple": ripple, "guessed": guess is not None or p["vref"] <= 0, "freq": p["freq"], "coil": coils[0]["id"] if coils else None}}


def _near(b: Any, node: int) -> set[int]:
    """Los nudos unidos a ese por casi nada: puentes, medidores de corriente."""
    seen, queue = {node}, [node]
    while queue:
        here = queue.pop()
        for e in b.parts:
            if e["k"] == "R" and here in e["n"] and e["r"] <= 0.1:
                queue += [n for n in e["n"] if n not in seen]
                seen.update(e["n"])
    return seen


def _driven(b: Any, node: int, gnd: int) -> bool:
    """¿Hay algo que pueda poner tensión en ese nudo, aunque sea a través de resistencias?"""
    seen, queue = {gnd, node}, [node]
    while queue:
        here = queue.pop()
        for e in b.parts:
            if here in e["n"]:
                if e["k"] not in ("R", "C") and not (e["k"] == "M" and e["n"][0] == here):  # Una puerta escucha, no manda
                    return True
                if e["k"] == "R":
                    queue += [n for n in e["n"] if n not in seen]
                    seen.update(e["n"])
    return False


def _ripple(boost: bool, vin: float, vout: float, henries: float, farads: float, freq: float) -> float:
    """Rizado de salida de pico a pico, sin contar la resistencia del condensador, V."""
    if vin <= 0 or vout <= 0:
        return 0.0
    if boost:
        return 0.0 if vout <= vin else vin * (1 - vin / vout) / (henries * freq) / (8 * freq * farads)
    return max(vout * (1 - vout / vin), 0.0) / (henries * freq) / (8 * freq * farads)


def figures(props: dict[str, Any]) -> dict[str, float]:
    return {k: float(props.get(k, v)) for k, (v, _, _t) in FIGURES.items()}
