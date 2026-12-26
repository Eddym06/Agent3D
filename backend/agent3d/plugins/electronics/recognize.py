"""Qué pieza suelta es cada huella de una placa de KiCad, y qué pata es cada pad.

Un transistor solo se reconoce si KiCad dice qué hace cada pata (B, C, E o G, D, S) y se sabe si es N o P: nunca se adivina.
Las cifras salen de la hoja de la parte (`figures`), del número de parte o de la descripción; las que no, son las de la ficha
genérica, que es supuesta.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from typing import Any

from . import processors, switching

Match = dict[str, Any]

# Número de parte (sin sufijos de encapsulado) → tipo y cifras de catálogo, redondeadas. Lo que falta es lo genérico.
_POWER_NPN = {"hfe": 40, "ic_max": 6, "vceo": 100, "pd_max": 2, "vbe_on": 0.75, "ic_vbe": 0.3}
PARTS: list[tuple[str, str, dict[str, Any]]] = [
    (r"2N3904|MMBT3904", "npn", {"hfe": 150, "ic_max": 0.2, "vceo": 40}), (r"2N3906|MMBT3906", "pnp", {"hfe": 150, "ic_max": 0.2, "vceo": 40}),
    (r"P?2N2222|MMBT2222|PN2222", "npn", {"hfe": 150, "ic_max": 0.8}), (r"2N2907|MMBT2907", "pnp", {"hfe": 150, "ic_max": 0.6}),
    (r"BC(547|548|546|550|237|847|848|846|850)", "npn", {"hfe": 290, "ic_max": 0.1, "vceo": 45, "pd_max": 0.5}), (r"BC(557|558|556|560|307|857|858|856|860)", "pnp", {"hfe": 290, "ic_max": 0.1, "vceo": 45, "pd_max": 0.5}),
    (r"BC(337|338|817|818)", "npn", {"hfe": 250, "ic_max": 0.8, "vceo": 45}), (r"BC(327|328|807|808)", "pnp", {"hfe": 250, "ic_max": 0.8, "vceo": 45}),
    (r"MPSA42", "npn", {"hfe": 40, "ic_max": 0.5, "vceo": 300}), (r"MPSA92", "pnp", {"hfe": 40, "ic_max": 0.5, "vceo": 300}),
    (r"S8050|SS8050", "npn", {"hfe": 120, "ic_max": 0.5, "vceo": 25}), (r"S8550|SS8550", "pnp", {"hfe": 120, "ic_max": 0.5, "vceo": 25}),
    (r"TIP(41|31)", "npn", _POWER_NPN), (r"TIP(42|32)", "pnp", _POWER_NPN), (r"BD(135|137|139)", "npn", {**_POWER_NPN, "hfe": 100, "ic_max": 1.5}), (r"BD(136|138|140)", "pnp", {**_POWER_NPN, "hfe": 100, "ic_max": 1.5}),
    (r"2N3055", "npn", {**_POWER_NPN, "hfe": 50, "ic_max": 15, "vceo": 60}), (r"MJ2955", "pnp", {**_POWER_NPN, "hfe": 50, "ic_max": 15, "vceo": 60}),
    (r"2N7000|2N7002|BSS138", "nmos", {}), (r"BSS84", "pmos", {"vds_max": 50, "id_max": 0.13, "vgs_th": 1.7, "rds_on": 5, "vgs_rds_on": 5, "id_rds_on": 0.1, "ciss": 3e-11, "pmax_w": 0.25}),
    (r"AO3400|SI2302|IRLML2502", "nmos", {"vds_max": 30, "id_max": 5, "vgs_th": 1.0, "rds_on": 0.03, "vgs_rds_on": 4.5, "id_rds_on": 5, "ciss": 8e-10, "pmax_w": 1.4}), (r"AO3401|SI2301|IRLML6402", "pmos", {}),
    (r"IRLZ44|IRL540|IRLB8721", "nmos", {"vds_max": 55, "id_max": 47, "vgs_th": 1.6, "rds_on": 0.025, "vgs_rds_on": 5, "id_rds_on": 25, "ciss": 1.7e-9, "pmax_w": 2}),
    (r"IRFZ44|IRF3205|IRF540|IRF520|IRF530", "nmos", {"vds_max": 55, "id_max": 49, "vgs_th": 3.0, "rds_on": 0.022, "vgs_rds_on": 10, "id_rds_on": 25, "ciss": 1.5e-9, "pmax_w": 2}),
    (r"STP\d+NF06|FQP30N06|RFP30N06|STP55NF", "nmos", {"vds_max": 60, "id_max": 20, "vgs_th": 3.0, "rds_on": 0.06, "vgs_rds_on": 10, "id_rds_on": 10, "ciss": 4e-10, "pmax_w": 2}),
    (r"IRF9540|IRF4905|IRF9530", "pmos", {"vds_max": 55, "id_max": 23, "vgs_th": 3.0, "rds_on": 0.1, "vgs_rds_on": 10, "id_rds_on": 11, "ciss": 1.3e-9, "pmax_w": 2}),
    (r"1N400[1-7]|M7|S1M|US1M|RS1M", "diode", {"vf": 0.93, "if_vf": 1.0, "n": 1.8, "if_max": 1.0, "vrrm": 400, "vz": 500, "ir": 5e-6, "vr_ir": 400, "cj": 1.5e-11, "pmax_w": 1.2}),
    (r"1N540[0-8]", "diode", {"vf": 0.95, "if_vf": 3.0, "n": 1.8, "if_max": 3.0, "vrrm": 400, "vz": 500, "ir": 5e-6, "vr_ir": 400, "pmax_w": 3}),
    (r"1N4148|1N914|LL4148|BAV", "diode", {}), (r"1N581[7-9]|1N582\d|SS[123]\d|MBR\w*|B[123]\d0\w*|SK\d\d|PMEG\w*", "schottky", {}), (r"BAT\d\w*|RB5\w*|SD103\w*", "schottky", {"vf": 0.35, "if_vf": 0.01, "if_max": 0.2, "ir": 2e-6, "vr_ir": 25, "pmax_w": 0.2}),
    (r"PC817|LTV-?817|EL817|TLP\d+|4N\d\d|SFH61\d", "optocoupler", {}),
]
_ZENERS = dict(zip(range(4728, 4765), (3.3, 3.6, 3.9, 4.3, 4.7, 5.1, 5.6, 6.2, 6.8, 7.5, 8.2, 9.1, 10, 11, 12, 13, 15, 16, 18, 20, 22, 24, 27, 30, 33, 36, 39, 43, 47, 51, 56, 62, 68, 75, 82, 91, 100), strict=True))
# Chips con varias unidades iguales: número de parte → tipo del catálogo y cifras
CHIPS: list[tuple[str, str, dict[str, Any]]] = [
    (r"LM(358|2904|158|258)|MCP6(00|02|27|28)2|OPA2\d+", "opamp_dual", {}), (r"(TL0[678]2|NE5532|LM833|MC1458|RC4558|JRC4558|LM4562)", "opamp_dual", {"gbw": 3e6, "slew": 1.3e7, "ibias": 1e-10, "vol_margin": 1.5}),
    (r"LM(324|2902|124|224)|MCP6(00|02|27|28)4", "opamp_quad", {}), (r"TL0[678]4", "opamp_quad", {"gbw": 3e6, "slew": 1.3e7, "ibias": 1e-10, "vol_margin": 1.5}),
    (r"LM(741|301)|UA741", "opamp", {"vol_margin": 1.5}), (r"TL0[678]1", "opamp", {"gbw": 3e6, "slew": 1.3e7, "vol_margin": 1.5}),
    (r"LM(393|2903|193|293)", "comparator_dual", {}), (r"LM(339|2901|139|239)", "comparator_quad", {}),
    (r"(NE|SE|LM|NA|SA|TLC|LMC|ICM7)555", "timer_555", {}), (r"74\w{0,5}595", "shift_595", {}),
    *[(rf"74[A-Z]{{0,5}}{n}(?!\d)", t, {}) for n, t in (("00", "gates_nand"), ("02", "gates_nor"), ("08", "gates_and"), ("32", "gates_or"), ("86", "gates_xor"), ("04", "gates_not"), ("14", "gates_not"))],
]
_SINGLE = {"2": "IN-", "3": "IN+", "4": "V-", "6": "OUT", "7": "V+"}  # operacional solo en 8 patas
_ROLES = {"bjt": {"B": "B", "C": "C", "E": "E"}, "mos": {"G": "G", "D": "D", "S": "S"}, "diode": {"A": "A", "K": "K", "C": "K", "ANODE": "A", "CATHODE": "K"},
          "regulator": {"VI": "IN", "IN": "IN", "VIN": "IN", "VO": "OUT", "OUT": "OUT", "VOUT": "OUT", "GND": "GND", "ADJGND": "GND", "GNDADJ": "GND"},
          "scr": {"A": "A", "K": "K", "G": "G"}, "triac": {"A1": "MT1", "MT1": "MT1", "T1": "MT1", "A2": "MT2", "MT2": "MT2", "T2": "MT2", "G": "G"}, "opamp": {"IN+": "IN+", "IN-": "IN-", "+": "IN+", "-": "IN-", "V+": "V+", "V-": "V-", "OUT": "OUT"}}
_LETTERS = {"R": "resistor", "C": "capacitor", "L": "inductor", "RV": "potentiometer", "VR": "potentiometer", "POT": "potentiometer", "F": "fuse", "FB": "ferrite", "D": "diode", "LED": "led", "SW": "switch", "S": "switch", "BTN": "switch"}
_LIBS = {"R": "resistor", "R_SMALL": "resistor", "C": "capacitor", "CP": "capacitor", "C_SMALL": "capacitor", "CP_SMALL": "capacitor", "C_POLARIZED": "capacitor", "L": "inductor", "L_SMALL": "inductor", "INDUCTOR": "inductor", "FUSE": "fuse", "POLYFUSE": "fuse",
         "FUSE_SMALL": "fuse", "LED": "led", "LED_SMALL": "led", "D": "diode", "D_SMALL": "diode", "DIODE": "diode", "D_SCHOTTKY": "schottky", "D_ZENER": "zener", "R_POTENTIOMETER": "potentiometer", "FERRITEBEAD": "ferrite", "FERRITEBEAD_SMALL": "ferrite", "SW_PUSH": "switch", "SW_SPST": "switch"}
_SIM = {"R": "resistor", "RESISTOR": "resistor", "RES": "resistor", "C": "capacitor", "CAPACITOR": "capacitor", "CAP": "capacitor", "L": "inductor", "INDUCTOR": "inductor", "IND": "inductor", "D": "diode", "DIODE": "diode", "LED": "led"}
VALUES = {"resistor": "resistance", "capacitor": "capacitance", "inductor": "inductance", "potentiometer": "ohms", "fuse": "rated_a"}
_COLORS = {"RED": "red", "GREEN": "green", "YELLOW": "yellow", "BLUE": "blue", "WHITE": "white", "ROJO": "red", "VERDE": "green", "AMARILLO": "yellow", "AZUL": "blue", "BLANCO": "white"}


def value_of(kind: str, texts: list[str], read: Callable[[str], float | None]) -> float | None:
    """El valor de una pieza: entero («4k7») o dentro de un nombre largo («CC1206_100NF_50V_10%»)."""
    for text in texts:
        if (v := read(text)) is not None:
            return v
        for token in re.split(r"[_/\s;]+", text):
            token = re.sub(r"^(\d+(?:[.,]\d+)?)([NUP])([FH])$", lambda m: m[1] + m[2].lower() + m[3], token)
            unit = {"resistor": r"[kKMRm]\d*(Ω|ohm)?", "capacitor": r"[pnumµμ]\d*F?", "inductor": r"[pnumµμ]\d*H?", "potentiometer": r"[kKM]\d*", "fuse": r"m?A"}[kind]
            if re.fullmatch(rf"\d+(?:[.,]\d+)?{unit}", token) and (v := read(token)) is not None:
                return v
    return None


def _figure(text: str, unit: str) -> float | None:
    """La primera cifra con esa unidad en una descripción: «20 V, 630 mA, 0.3 ohm»."""
    m = re.search(rf"(?<![\w.])(\d+(?:\.\d+)?)\s*(m|k)?{unit}\b", text)
    return None if m is None else float(m[1]) * {"m": 1e-3, "k": 1e3, None: 1}[m[2]]


def _mosfet(text: str, kind: str) -> dict[str, Any]:
    """Cifras de la descripción. La tensión de umbral no suele venir: se supone baja en los de poca tensión."""
    v, a, r = _figure(text, "V"), _figure(text, "A"), _figure(text, "(?:ohm|Ohm|Ω)")
    if not (v and a and r):
        return {}
    low = v <= 30
    return {"vds_max": v, "id_max": a, "rds_on": r, "vgs_th": 1.0 if low else 2.5, "vgs_rds_on": 4.5 if low else 10, "id_rds_on": round(min(a / 2, 0.2 / r), 4), "ciss": 1e-10 if a < 1 else 1e-9, "pmax_w": 0.3 if a < 1 else 2.0}


def recognize(piece: dict[str, Any], read: Callable[[str], float | None], sim: str, known: list[dict[str, Any]] | None = None) -> Match | None:
    """`{type, props, pads, reason, origins}` o None. `read` lee un valor («4k7»); `sim` es su Sim.Device; `known`, las cifras
    de hoja por parte (por defecto, las del programa)."""
    from . import figures

    known = figures.entries() if known is None else known
    match = _recognize(piece, read, sim, figures.find(piece, known))
    return match and figures.apply(match, piece, known)


def _recognize(piece: dict[str, Any], read: Callable[[str], float | None], sim: str, sheet: dict[str, Any] | None) -> Match | None:
    props, sym = piece.get("properties") or {}, piece.get("schematic") or {}
    value, lib = str(piece.get("value") or ""), str(sym.get("lib_id") or "")
    about = " ".join(str(props.get(k) or "") for k in ("Description", "MPN", "Part Number", "Manufacturer_Part_Number"))
    name, full = lib.rpartition(":")[2], f"{value} {lib.rpartition(':')[2]} {about}"
    upper = re.sub(r"[()]", " ", full).upper()
    pads = {str(p["number"]): str(p.get("pinfunction") or (sym.get("pins") or {}).get(str(p["number"])) or "") for p in piece.get("pads", []) if p.get("number")}
    prefix = (re.match(r"[A-Za-z]+", str(piece.get("reference") or "")) or [""])[0].upper()

    def by_role(role: str) -> dict[str, str] | None:
        """Pads → patas según la función que da KiCad. None si falta alguna, o si sobra una que hace algo."""
        out = {}
        for pad, fn in pads.items():
            fn = re.sub(r"[{}~/_\s]" + ("" if role == "opamp" else r"|[^\w]"), "", re.sub(r"_\d+$", "", fn)).upper()  # S1 y S2 son de dos transistores: no valen
            if fn in _ROLES[role]:
                out[pad] = _ROLES[role][fn]
            elif fn not in ("NC", "", "PAD", "EP") or fn == "":
                return None
        return out if set(out.values()) == set(_ROLES[role].values()) else None

    def pair(a: str, b: str) -> dict[str, str] | None:
        named = [p for p in pads if p not in ("MP", "SH", "S1", "S2")]
        return {named[0]: a, named[1]: b} if len(named) == 2 else None

    def found(tid: str, figs: dict[str, Any], at: dict[str, str] | None, reason: str) -> Match | None:
        return None if at is None else {"type": tid, "props": figs, "pads": at, "reason": reason}

    from .schema import catalog

    for pattern, tid, figs in CHIPS:
        if re.search(rf"(?<![A-Z\d])(?:SN|CD|MC|HEF|M|MM)?(?:{pattern})", upper) and prefix in ("U", "IC", "A", "OP", "Q", "N"):
            own = _SINGLE if tid == "opamp" else catalog()[tid]["pads"]
            if len(pads) in (len(own), 8 if tid == "opamp" else 0) and set(own) <= set(pads):
                return found(tid, figs, dict(own), "número de parte")
    if hit := processors.recognize(upper, pads):
        return found(hit[0], {}, hit[1], "procesador que se ejecuta")
    if prefix in ("U", "IC", "PS", "VR", "A", "M") and (hit := switching.recognize(upper, lib.partition(":")[0], pads)):
        return found("converter", hit[0], hit[1], "regulador conmutado")
    said = _SIM.get(sim)
    kind = (None if said == "diode" else said) or _LIBS.get(name.upper()) or said or _LETTERS.get(prefix)  # «D» no dice si es Zener: el símbolo sí
    lit = bool(re.search(r"(?<![A-Z])LED(?![A-Z])", upper)) or str(piece.get("footprint") or "").startswith("LED_")
    diode = lambda: by_role("diode") or (pair("K", "A") if not any(pads.values()) or set(pads.values()) <= {"1", "2"} else None)  # noqa: E731 - en KiCad el pad 1 es el cátodo
    if kind == "led" or kind == "diode" and lit:
        letter = {"R": "red", "G": "green", "Y": "yellow", "B": "blue", "W": "white"}.get((re.search(r"LED_([RGYBW])(?![A-Z])", upper) or ["", ""])[1])
        color = next((c for word, c in _COLORS.items() if re.search(rf"(?<![A-Z]){word}(?![A-Z])", upper)), letter)
        return found("led", {} if color is None else {"color": color, "vf": {"blue": 3.2, "white": 3.2}.get(color, 2.0)}, diode(), "LED")
    if sheet and (role := {"npn": "bjt", "pnp": "bjt", "nmos": "mos", "pmos": "mos", "diode": "diode", "schottky": "diode"}.get(sheet["type"])):
        tid = sheet["type"]
        figs = next((f for pattern, t, f in PARTS if t == tid and re.search(rf"(?<![A-Z\d])(?:{pattern})", upper)), {})
        if at := diode() if role == "diode" else by_role(role):
            return found(tid, figs, at, "número de parte")
    for pattern, tid, figs in PARTS:
        if re.search(rf"(?<![A-Z\d])(?:{pattern})", upper):
            role = {"npn": "bjt", "pnp": "bjt", "nmos": "mos", "pmos": "mos"}.get(tid)
            if role and (at := by_role(role)):
                return found(tid, figs, at, "número de parte")
            if tid in ("diode", "schottky") and (at := diode()):
                return found(tid, figs, at, "número de parte")
            if tid == "optocoupler" and len(pads) == 4:
                return found(tid, figs, {"1": "A", "2": "K", "3": "E", "4": "C"}, "número de parte")
            break
    if at := by_role("scr"):
        if "SCR" in upper or "THYRISTOR" in upper:
            return found("scr", {}, at, "símbolo")
    if (at := by_role("triac")) and re.search(r"TRIAC|BT13\d|BTA\d|MAC97", upper):
        return found("triac", {}, at, "símbolo")
    for role, words in (("bjt", (("npn", r"NPN"), ("pnp", r"PNP"))), ("mos", (("nmos", r"NMOS|N[- ]?CH"), ("pmos", r"PMOS|P[- ]?CH")))):
        if at := by_role(role):
            tid = next((t for t, word in words if re.search(word, f"{upper} {sim}")), None)
            return found(tid, _mosfet(about, tid) if role == "mos" else {}, at, "símbolo y patas") if tid else None
    if (at := by_role("regulator")) and (out := _regulator(upper)):
        return found("regulator", out, at, "número de parte")
    if kind == "diode" or kind in ("schottky", "zener"):
        if re.search(r"BIDIRECTIONAL|BIDIR|IDEAL DIODE", upper):
            return None
        volts = _zener(upper)
        tid = "zener" if volts else "schottky" if "SCHOTTKY" in upper else kind
        return found(tid, {"vz": volts, "vrrm": volts} if volts else {}, diode(), "prefijo" if tid == kind else "descripción")
    if kind == "switch" and len(pads) in (2, 4) and "LOAD" not in upper:
        if len(pads) == 2:
            return found("switch", {}, pair("1", "2"), "símbolo")
        return found("button", {}, {p: p for p in pads}, "símbolo") if set(pads) == {"1", "2", "3", "4"} else None
    if kind == "ferrite":
        return found("resistor", {"resistance": 0.1}, pair("1", "2"), "ferrita: se cuenta su resistencia, supuesta de 0,1 Ω")
    if kind in VALUES:
        if kind == "potentiometer":
            at = {p: p for p in ("1", "2", "3")} if {"1", "2", "3"} <= set(pads) and set(pads) <= {"1", "2", "3", "MP"} else None
        else:
            at = pair("1", "2")
        got = value_of(kind, [value, *([str(sym["value"])] if sym.get("value") else []), str(props.get("Description") or "")], read)
        if got is None or got <= 0 and kind != "resistor":
            if name.upper() not in _LIBS and kind not in ("fuse", "potentiometer"):
                return None
            return found(kind, {}, at, "sin valor: se supone el de la ficha")
        return found(kind, {VALUES[kind]: max(got, 1e-3) if kind == "resistor" else got}, at, "prefijo y valor") | {"parsed": got} if at else None
    return None


def _regulator(text: str) -> dict[str, Any] | None:
    if m := re.search(r"78[LM]?(05|06|08|09|12|15|18|24)", text):
        small = "78L" in text
        return {"vout": float(m[1]), "dropout": 1.7 if small else 2.0, "imax": 0.1 if small else 1.0, "rout": 0.05}
    if m := re.search(r"1117\w*?-?(\d)[.V]?(\d)?(?!\d)", text):
        return {"vout": float(f"{m[1]}.{m[2] or 0}"), "dropout": 1.1, "imax": 0.8}
    if (m := re.search(r"(?:AP2112|AP2204|MCP170\d|MIC5\w+|LP298\d|HT73|XC6206|TLV7\w+|NCP\w+|LD\d+|ME6211)\w*?-?(\d)[.V]?(\d)", text)):
        return {"vout": float(f"{m[1]}.{m[2]}"), "dropout": 0.3, "imax": 0.3, "iq": 1e-4}
    return None


def _zener(text: str) -> float | None:
    if m := re.search(r"1N(47\d\d)", text):
        return _ZENERS.get(int(m[1]))
    if not re.search(r"ZENER|TVS|BZ[XTV]\d|ESD|SMAJ|SMBJ|MM[SB]Z", text):
        return None
    m = re.search(r"(\d+)V(\d)", text) or re.search(r"(\d+)V(?!\d)", text.replace(" V", "V").replace("KV", "")) or re.search(r"(?:SM[AB]J|B)(\d+)", text)
    if m is None:
        return None
    volts = float(f"{m[1]}.{m[2]}") if m.re.groups == 2 else float(m[1])
    return round(volts * (1.2 if "TVS" in text or "ESD" in text or "SMAJ" in text else 1.0), 2) or None  # Un TVS aguanta su tensión y recorta algo por encima
