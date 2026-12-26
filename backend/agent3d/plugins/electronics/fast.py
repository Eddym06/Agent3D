"""Prepara un circuito para el motor rápido (`firmware/host/solver.mjs`): cada pieza pasa a tramos rectos sacados de las mismas cifras
que `devices.py`, ya comparadas con ngspice. `deck` escribe el mismo circuito para ngspice, que es el juez.

Un circuito es una lista de piezas `{"id", "kind", "pins": {pin: nudo}, "props"}`, como en electronics.transient. El nudo "0" es la masa.
"""

from __future__ import annotations

import json
import math
import subprocess
from collections import Counter
from typing import Any

from ...core.errors import A3DError
from . import devices, switching

GROUND = {"0", "gnd", "GND"}
STEP = 4.0  # entre un punto de la curva de un diodo y el siguiente, la corriente se multiplica por esto
FINE = 1.6  # y esto en la avalancha de un Zener, que reparte más tensión
SQUARE = 1.25  # lo mismo en la tensión de puerta de un MOSFET
OPAMP_F = 1e-9  # condensador interno del operacional
TIMER_PINS = ("GND", "TRIG", "OUT", "RESET", "CV", "THR", "DIS", "VCC")
GATES = {"not": ("A",), "and": ("A", "B"), "or": ("A", "B"), "nand": ("A", "B"), "nor": ("A", "B"), "xor": ("A", "B")}
SOURCES = ("vsource", "isource")


def _miss(r: float) -> float:
    """La mitad de lo que se separa, como mucho, un logaritmo de su cuerda entre x y r·x."""
    return (math.log((r - 1) / math.log(r)) - 1 + math.log(r) / (r - 1)) / 2


def junction(isat: float, n: float, vt: float, top: float, low: float = 1e-6) -> tuple[list[float], list[float]]:
    """Curva directa de una unión por puntos. Cada cuerda queda por encima de la curva: se reparte el error a los dos lados."""
    r, miss = STEP, n * vt * _miss(STEP)
    amps = [low * r**k for k in range(max(2, math.ceil(math.log(max(top, low * r) / low, r)) + 1))]
    volts = [n * vt * math.log1p(i / isat) + miss for i in amps]
    if volts[0] <= 0.02:  # Una fuga grande ya conduce a tensiones muy bajas
        keep = [k for k, v in enumerate(volts) if v > 0.02]
        volts, amps = [volts[k] for k in keep], [amps[k] for k in keep]
    return [-1000.0, 0.0, *volts], [0.0, 0.0, *amps]  # En inversa no conduce


def diode(p: dict[str, Any]) -> dict[str, Any]:
    v, i = (x[1:] for x in junction(p["isat"], p["n"], p["vt"], 10 * p["imax"]))
    w = p["n_bv"] * p["vt"]
    back = [p["ibv"] * FINE**k for k in range(-9, 9)]
    volts = [-(p["bv"] + w * (math.log(a / p["ibv"]) + _miss(FINE))) for a in back]
    pairs = [(x, -a - p["g_leak"] * -x) for x, a in zip(volts, back, strict=True) if x < -0.02]
    edge = pairs[0][0] + max(4 * w, 0.02) if pairs else -1.0
    head = [*reversed(pairs), (edge, p["g_leak"] * edge)] if edge < -1e-3 else [*reversed(pairs)]
    return {"v": [x for x, _ in head] + v, "i": [a for _, a in head] + i}


class Builder:
    def __init__(self) -> None:
        self.names: dict[str, int] = {}
        self.parts: list[dict[str, Any]] = []
        self.logic: list[dict[str, Any]] = []
        self.waiting: list[tuple[str, dict[str, str], dict[str, float]]] = []  # reguladores conmutados: dependen de lo que lleven alrededor
        self.converters: list[dict[str, Any]] = []

    def node(self, name: str) -> int:
        return 0 if name in GROUND else self.names.setdefault(name, len(self.names) + 1)

    def put(self, ident: str, k: str, *nodes: str, **more: Any) -> dict[str, Any]:
        part = {"id": ident, "k": k, "n": [self.node(n) for n in nodes], **more}
        self.parts.append(part)
        return part

    def output(self, ident: str, out: str, hi: str, lo: str, rout: float, dh: float = 0.0, dl: float = 0.0, m: int = 0) -> str:
        """Salida digital: tramos bajo, alto y suelta."""
        self.put(ident, "P", out, hi, lo, modes=[[0, 1 / rout, 0, dl], [1 / rout, 0, dh, 0], [0, 0]], m=m)
        return ident

    def add(self, e: dict[str, Any]) -> None:
        eid, kind, props = e["id"], e["kind"], dict(e.get("props") or {})
        if kind in SOURCES:
            self._source(eid, kind, e["pins"], props)
            return
        if kind == "timer555":
            self._timer(eid, e["pins"], props)
            return
        if kind == "converter":
            self.waiting.append((eid, e["pins"], switching.figures(props)))
            return
        kind = devices.kind_of(kind)
        spec = devices.spec(kind)
        pin = {name: e["pins"].get(name, f"{eid}.{name}") for name in spec["pins"]}
        p = devices.parameters(kind, props)
        if "temp" in e:
            p = devices.warmed(kind, p, e["temp"])
        at = [pin[x] for x in spec["pins"]]
        mean = {"mean": True} if e.get("mean") else {}
        if kind == "resistor":
            self.put(eid, "R", *at, r=p["ohms"], **mean)
        elif kind == "capacitor":
            self.put(eid, "C", *at, c=p["farads"], esr=p["esr"], **({"x0": float(e["volts"])} if "volts" in e else {}))
        elif kind == "inductor":
            self.put(eid, "L", *at, l=p["henries"], r=p["dcr"], **mean)
        elif kind == "potentiometer":
            self.put(eid, "P", pin["2"], pin["1"], pin["3"], modes=[wiper(p["ohms"], p["position"], p["rmin"])])
        elif kind == "switch":
            self.put(eid, "P", *at, pin["2"], modes=[[1 / p["roff"]], [1 / p["ron"]]], m=int(p["closed"]))
        elif kind == "fuse":
            self.put(eid, "P", *at, pin["2"], modes=[[1 / p["ohms"]], [1e-9]], mean=True)
        elif kind in ("diode", "schottky", "zener", "led"):
            self.put(eid, "D", *at, **diode(p), **mean)
        elif kind in ("npn", "pnp"):
            v, i = junction(p["isat"] / p["bf"], p["n"], p["vt"], 2 * p["imax"] / 10, 1e-7)
            # Saturado a una décima de la ganancia, según Ebers-Moll
            self.put(eid, "Q", pin["B"], pin["E"], pin["C"], pin["E"], v=v, i=i, s=1 if kind == "npn" else -1, beta=p["bf"],
                     vsat=p["vt"] * math.log((1 + 10 * (1 - p["alpha_r"])) / (p["alpha_r"] * (1 - 10 / p["bf"]))) if p["bf"] > 11 else 0.1, rsat=0.02, **mean)
        elif kind == "optocoupler":
            # Con mucha luz se satura antes de `vce_sat`, que es la cifra al límite
            self.put(eid, "Q", *at, **diode(p), beta=p["ctr"], vsat=p["vce_sat"] / 2, rsat=p["vce_sat"] / 2 / 0.005)
        elif kind in ("nmos", "pmos"):
            self._mosfet(eid, pin, p, 1 if kind == "nmos" else -1, mean)
        elif kind in ("scr", "triac"):
            both = kind == "triac"
            a, k, g = (pin["MT2"], pin["MT1"], pin["G"]) if both else (pin["A"], pin["K"], pin["G"])
            v, i = [p["vgt"], p["vgt"] + 0.5], [p["igt"], p["igt"] + 0.1]
            # Sin puerta que lo dispare no puede apagarse y encenderse solo: la puerta es una unión que pide `igt` a `vgt`
            self.put(f"{eid}:g", "D", g, k, v=[*([-v[1], -v[0]] if both else []), 0, *v], i=[*([-i[1], -i[0]] if both else []), 0, *i])
            self.put(eid, "T", a, k, g, von=p["von"], ron=p["ron"], ih=p["ih"], vgt=p["vgt"] * 0.98, both=both)
        elif kind == "opamp":
            self._opamp(eid, pin, p)
        elif kind == "comparator":
            self._comparator(eid, pin, p)
        elif kind == "regulator":
            self.put(eid, "V7", *at, volts=p["vout"], drop=p["dropout"], r=p["rout"], imax=p["imax"], iq=p["iq"], **mean)
        elif kind == "relay":
            self._relay(eid, pin, p)
        else:
            self._digital(eid, kind, pin, p)

    def _source(self, eid: str, kind: str, pins: dict[str, str], p: dict[str, Any]) -> None:
        wave, dc = str(p.get("waveform", p.get("wave", "dc"))).lower(), float(p.get("dc", p.get("offset", 0.0)))
        more: dict[str, Any] = {"x": dc}
        if wave == "sine":
            more |= {"hz": float(p["freq"]), "amp": float(p.get("amplitude", 1.0)), "phase": math.radians(float(p.get("phase", 0.0)))}
        elif wave == "pulse":
            low, high = float(p.get("v1", 0.0)), float(p.get("v2", 1.0))
            edge = float(p.get("rise", 1e-7)) / 2  # Un flanco no instantáneo cuenta desde su mitad
            more |= {"x": low, "pulse": [low, high, float(p.get("delay", 0.0)) + edge, float(p.get("width", 0.5e-3)) + float(p.get("fall", 1e-7)) / 2 + edge, float(p.get("period", 1e-3))]}
        elif wave != "dc":
            raise A3DError("source_wave", f"El motor rápido no sabe hacer la forma «{wave}».", status=422, hint="Usa dc, pulse o sine.")
        if kind == "vsource":
            self.put(eid, "V", pins["+"], pins["-"], r=float(p.get("ohms", 1e-2)), **more)
        else:
            self.put(eid, "I", pins["+"], pins["-"], **more)

    def _mosfet(self, eid: str, pin: dict[str, str], p: dict[str, Any], s: int, mean: dict[str, Any]) -> None:
        over = [0.02 * SQUARE**k for k in range(30)]
        self.put(eid, "M", pin["G"], pin["D"], pin["S"], v=[-1000.0, p["vth"], *(p["vth"] + x for x in over)], i=[0.0, 0.0, *(0.5 * p["k"] * x * x * 0.994 for x in over)], s=s, kp=p["k"], **mean)
        v, i = junction(p["body_isat"], p["body_n"], p["vt"], 5 * p["imax"])
        self.put(f"{eid}:d", "D", *((pin["S"], pin["D"]) if s > 0 else (pin["D"], pin["S"])), v=v, i=i)
        self.put(f"{eid}:c", "C", pin["G"], pin["S"], c=max(p["cgs"] + p["cgd"], 1e-15), esr=1.0)

    def _opamp(self, eid: str, pin: dict[str, str], p: dict[str, Any]) -> None:
        x, gm = f"{eid}#x", 2 * math.pi * p["gbw"] * OPAMP_F
        self.put(f"{eid}:in", "G", pin["IN+"], pin["IN-"], x, pin["V+"], pin["V-"], gm=gm, off=p["offset"], max=p["slew"] * OPAMP_F)
        self.put(f"{eid}:c", "C", x, "0", c=OPAMP_F, esr=1.0)
        self.put(f"{eid}:r", "R", x, "0", r=p["gain"] / gm)
        self.put(f"{eid}:hi", "D", x, pin["V+"], v=[-1000, -p["voh_drop"], 1 - p["voh_drop"]], i=[0, 0, 1])
        self.put(f"{eid}:lo", "D", pin["V-"], x, v=[-1000, -p["vol_margin"], 1 - p["vol_margin"]], i=[0, 0, 1])
        self.put(eid, "G", x, pin["OUT"], pin["OUT"], pin["V+"], pin["V-"], gm=1 / p["rout"], max=p["ilim"])
        self.put(f"{eid}:q", "R", pin["V+"], pin["V-"], r=5 / p["iq"])

    def _comparator(self, eid: str, pin: dict[str, str], p: dict[str, Any]) -> None:
        half = max(p["hysteresis"], 1e-3) / 2
        self.output(eid, pin["OUT"], pin["V+"], pin["V-"], p["rout"], p["voh_drop"], p["vol_margin"])
        self.logic.append({"id": f"{eid}:u", "kind": "buf", "in": [{"terms": [[self.node(pin["IN+"]), 1], [self.node(pin["IN-"]), -1]], "high": half - p["offset"], "low": -half - p["offset"]}],
                           "out": [eid], "tpd": p["tpd"], "loose": p["open_collector"]})
        self.put(f"{eid}:q", "R", pin["V+"], pin["V-"], r=5 / p["iq"])

    def _relay(self, eid: str, pin: dict[str, str], p: dict[str, Any]) -> None:
        inner = f"{eid}#x"
        self.put(f"{eid}:l", "L", pin["COIL1"], inner, l=max(p["coil_henries"], 1e-6), r=1e-3)
        self.put(f"{eid}:r", "R", inner, pin["COIL2"], r=p["coil_ohms"])
        shut, gap = [1 / p["contact_ohms"]], [1 / p["isolation_ohms"]]
        self.put(f"{eid}:no", "P", pin["COM"], pin["NO"], pin["NO"], modes=[gap, shut])
        self.put(f"{eid}:nc", "P", pin["COM"], pin["NC"], pin["NC"], modes=[gap, shut], m=1)
        a, b = self.node(inner), self.node(pin["COIL2"])
        self.logic.append({"id": f"{eid}:u", "kind": "or", "in": [{"terms": [[a, s], [b, -s]], "high": p["pull_v"], "low": p["release_v"]} for s in (1, -1)],
                           "out": [[f"{eid}:no", f"!{eid}:nc"]], "tpd": 0, "rise": p["pull"], "fall": p["release"], "inertial": True})

    def _digital(self, eid: str, kind: str, pin: dict[str, str], p: dict[str, Any]) -> None:
        th, half = p["vth_ratio"], p["hyst_ratio"] * 5 / 2
        vcc, gnd = self.node(pin["VCC"]), self.node(pin["GND"])
        read = lambda name: {"terms": [[self.node(pin[name]), 1], [vcc, -th], [gnd, th - 1]], "high": half, "low": -half}  # noqa: E731
        out = lambda name: self.output(f"{eid}:{name}", pin[name], pin["VCC"], pin["GND"], p["rout"], p["vdrop_high"], p["vdrop_low"])  # noqa: E731
        ins, outs = {"dff": (("D", "CLK"), ("Q", "QN")), "hc595": (("SER", "SRCLK", "RCLK", "OE", "MR"), ("QA", "QB", "QC", "QD", "QE", "QF", "QG", "QH", "Q7S"))}.get(kind, (GATES.get(kind), ("Y",)))
        self.logic.append({"id": f"{eid}:u", "kind": kind, "in": [read(x) for x in ins], "out": [out(x) for x in outs], "tpd": p["tpd"]})

    def _timer(self, eid: str, pin: dict[str, str], p: dict[str, Any]) -> None:
        """Un 555 bipolar: divisor de tres resistencias de 5 kΩ, dos comparadores, un biestable y el transistor de descarga."""
        pin = {x: pin.get(x, f"{eid}.{x}") for x in TIMER_PINS}
        vcc, ground, cv = (self.node(pin[x]) for x in ("VCC", "GND", "CV"))
        self.put(f"{eid}:a", "R", pin["VCC"], pin["CV"], r=5e3)
        self.put(f"{eid}:b", "R", pin["CV"], pin["GND"], r=1e4)
        self.put(f"{eid}:q", "R", pin["VCC"], pin["GND"], r=3e3)
        self.output(f"{eid}:o", pin["OUT"], pin["VCC"], pin["GND"], 10.0, 1.4, 0.1)
        self.put(f"{eid}:d", "P", pin["DIS"], pin["GND"], pin["GND"], modes=[[1e-9], [1 / 15]], m=1)
        half = {"terms": [[self.node(pin["TRIG"]), 1], [cv, -0.5], [ground, -0.5]], "high": 1e-3, "low": -1e-3}
        whole = {"terms": [[self.node(pin["THR"]), 1], [cv, -1]], "high": 1e-3, "low": -1e-3}
        reset = {"terms": [[self.node(pin["RESET"]), 1], [ground, -1]], "high": 0.75, "low": 0.65}
        self.logic.append({"id": f"{eid}:u", "kind": "timer555", "in": [half, whole, reset], "out": [f"{eid}:o", f"{eid}:d"], "tpd": 1e-7})

    def spec(self) -> dict[str, Any]:
        for unit in self.logic:  # Colector abierto: arriba, suelta
            if unit.pop("loose", False):
                out = next(x for x in self.parts if x["id"] == unit["out"][0])
                out["modes"][1] = [1e-9, 0]
        for eid, pins, figs in self.waiting:
            if made := switching.assemble(self, eid, pins, figs):
                self.converters.append(made)
        self.waiting = []
        met = Counter(n for e in self.parts for n in set(e["n"]))
        for e in self.parts:
            if e["k"] == "L" and any(n and met[n] == 1 for n in e["n"]):  # Con un extremo suelto no lleva corriente, y como bobina daría vatios que no existen
                e["k"], e["r"] = "R", 1e6
                del e["l"]
        out = {"nodes": len(self.names) + 1, "parts": self.parts, "logic": self.logic}
        return out | ({"converters": [{k: v for k, v in c.items() if k != "tell"} for c in self.converters]} if self.converters else {})


def at_temperature(ident: str, kind: str, props: dict[str, Any], temp: float) -> list[list[Any]]:
    """Lo que hay que decirle al motor para que una pieza conduzca como a esos grados."""
    b = Builder()
    b.add({"id": ident, "kind": kind, "pins": {}, "props": props, "temp": temp})
    return [["setPart", x["id"], {k: v for k, v in x.items() if k not in ("id", "k", "n", "mean")}] for x in b.parts if x["k"] in ("D", "Q", "M", "V7")]


def wiper(ohms: float, position: float, least: float = 1e-3) -> list[float]:
    """Conductancias de un potenciómetro: del cursor al borne 1 y al 3."""
    return [1 / max(ohms * position, least), 1 / max(ohms * (1 - position), least)]


def compile_(elements: list[dict[str, Any]]) -> tuple[dict[str, Any], dict[str, int]]:
    b = Builder()
    for e in elements:
        b.add(e)
    return b.spec(), b.names


# --- Pruebas: el mismo circuito en el motor rápido y en ngspice ------------------------------------------

def trace(elements: list[dict[str, Any]], probes: list[str], duration: float, step: float, bench: float = 0.0) -> dict[str, Any]:
    """Corre el circuito en el motor rápido y devuelve las tensiones pedidas cada `step` segundos. Con `bench` mide además la velocidad, s."""
    from ..firmware.runner import HOST, _quiet, node

    spec, names = compile_(elements)
    order = {"spec": spec, "probes": [p if p.startswith("i:") else 0 if p in GROUND else names[p] for p in probes], "duration": duration, "step": step, "bench": bench}
    done = subprocess.run([node(), str(HOST / "trace.mjs")], input=json.dumps(order).encode(), capture_output=True, timeout=120, creationflags=_quiet())  # noqa: S603
    if done.returncode:
        raise A3DError("circuit_failed", "El motor rápido no pudo con el circuito.", status=422, details=done.stderr.decode("utf-8", "replace")[-800:])
    out = json.loads(done.stdout)
    out["signals"] = dict(zip(probes, out["signals"], strict=True))
    return out


def deck(elements: list[dict[str, Any]], duration: float, step: float, most: float | None = None) -> str:
    """El circuito en texto SPICE. Los chips digitales y el relé no: no tienen un modelo de ngspice con el que compararse."""
    used: dict[str, str] = {}
    lines, models = ["comparación"], []
    node = lambda n: "0" if n in GROUND else used.setdefault(n, f"n{len(used) + 1}")  # noqa: E731
    for k, e in enumerate(elements):
        kind, p = e["kind"], dict(e.get("props") or {})
        if kind in SOURCES:
            a, b = node(e["pins"]["+"]), node(e["pins"]["-"])
            wave, dc = str(p.get("waveform", p.get("wave", "dc"))).lower(), p.get("dc", p.get("offset", 0.0))
            text = {"dc": f"DC {dc}", "sine": f"SIN({dc} {p.get('amplitude', 1)} {p.get('freq', 1)} 0 0 {p.get('phase', 0)})",
                    "pulse": f"PULSE({p.get('v1', 0)} {p.get('v2', 1)} {p.get('delay', 0)} {p.get('rise', 1e-7)} {p.get('fall', 1e-7)} {p.get('width', 5e-4)} {p.get('period', 1e-3)})"}[wave]
            lines.append(f"{'V' if kind == 'vsource' else 'I'}{k} {a if kind == 'isource' else f's{k}'} {b} {text}")
            if kind == "vsource":
                lines.append(f"Rs{k} s{k} {a} {p.get('ohms', 1e-2)}")
            continue
        kind = devices.kind_of(kind)
        at = [node(e["pins"].get(x, f"{e['id']}.{x}")) for x in devices.spec(kind)["pins"]]
        q = devices.parameters(kind, p)
        lines += _cards(k, kind, at, q, models)
    lines += [f"Rk{i} {n} 0 1e9" for i, n in enumerate(used.values())]
    return "\n".join([*lines, *models, ".options reltol=1e-4 abstol=1e-10 vntol=1e-6 method=gear", ".temp 25", f".tran {step:g} {duration:g} 0 {most or step:g} uic", ".end"])


def _cards(k: int, kind: str, at: list[str], q: dict[str, Any], models: list[str]) -> list[str]:
    knee = lambda name: models.append(f".model {name} D(IS={q['isat']:.12g} N={q['n']:.12g} BV={q['bv']:.12g} IBV={q['ibv']:.12g} NBV={q['n_bv']:.12g} TNOM=25)")  # noqa: E731
    if kind == "resistor":
        return [f"R{k} {at[0]} {at[1]} {q['ohms']:.12g}"]
    if kind == "capacitor":
        return [f"C{k} {at[0]} m{k} {q['farads']:.12g} IC=0", f"R{k} m{k} {at[1]} {max(q['esr'], 1e-3):.12g}"]
    if kind == "inductor":
        return [f"L{k} {at[0]} m{k} {q['henries']:.12g} IC=0", f"R{k} m{k} {at[1]} {max(q['dcr'], 1e-4):.12g}"]
    if kind == "potentiometer":
        g = wiper(q["ohms"], q["position"], q["rmin"])
        return [f"R{k}a {at[0]} {at[1]} {1 / g[0]:.12g}", f"R{k}b {at[1]} {at[2]} {1 / g[1]:.12g}"]
    if kind == "switch":
        return [f"R{k} {at[0]} {at[1]} {q['ron'] if q['closed'] else q['roff']:.12g}"]
    if kind == "fuse":
        return [f"R{k} {at[0]} {at[1]} {q['ohms']:.12g}"]
    if kind in ("diode", "schottky", "zener", "led"):
        knee(f"D{k}M")
        return [f"D{k} {at[0]} {at[1]} D{k}M"]
    if kind in ("npn", "pnp"):
        models.append(f".model Q{k}M {kind.upper()}(IS={q['isat']:.12g} BF={q['bf']:.12g} BR={q['br']:.12g} NF={q['n']:.12g} VAF=1e9 TNOM=25)")
        return [f"Q{k} {at[1]} {at[0]} {at[2]} Q{k}M"]
    if kind in ("nmos", "pmos"):
        sign = "" if kind == "nmos" else "-"
        models.append(f".model M{k}M {kind.upper()}(VTO={sign}{q['vth']:.12g} KP={q['k']:.12g} LAMBDA={q['lambda_']:.12g} IS={q['body_isat']:.12g} TNOM=25)")
        return [f"M{k} {at[1]} {at[0]} {at[2]} {at[2]} M{k}M L=1u W=1u", f"C{k} {at[0]} {at[2]} {q['cgs'] + q['cgd']:.12g} IC=0"]
    if kind == "opamp":
        plus, minus, hi, lo, out = at
        gm = 2 * math.pi * q["gbw"] * OPAMP_F
        most = q["slew"] * OPAMP_F
        return [f"B{k}a 0 x{k} I = min(max({gm:.12g}*(V({plus})-V({minus})+{q['offset']:.12g}),-{most:.12g}),{most:.12g})", f"C{k} x{k} 0 {OPAMP_F:g} IC=0", f"R{k} x{k} 0 {q['gain'] / gm:.12g}",
                f"B{k}b x{k} 0 I = max(V(x{k})-V({hi})+{q['voh_drop']:.12g},0)-max(V({lo})+{q['vol_margin']:.12g}-V(x{k}),0)",
                f"B{k}c 0 {out} I = min(max((V(x{k})-V({out}))/{q['rout']:.12g},-{q['ilim']:.12g}),{q['ilim']:.12g})"]
    if kind == "comparator":
        plus, minus, hi, lo, out = at
        swing = f"(V({hi})-{q['voh_drop']:.12g}-V({lo})-{q['vol_margin']:.12g})"
        return [f"B{k} y{k} 0 V = V({lo})+{q['vol_margin']:.12g}+{swing}*(0.5+0.5*tanh(2000*(V({plus})-V({minus})+{q['offset']:.12g})))", f"T{k} y{k} 0 z{k} 0 Z0=50 TD={max(q['tpd'], 1e-9):.12g}", f"R{k}t z{k} 0 50",
                f"E{k} w{k} 0 z{k} 0 1", f"R{k} w{k} {out} {q['rout']:.12g}"]
    if kind == "regulator":
        a, out, ground = at
        flow = f"max(min(min((V({ground})+{q['vout']:.12g}-V({out}))/{q['rout']:.12g},(V({a})-V({out})-{q['dropout']:.12g})/{q['rout']:.12g}),{q['imax']:.12g}),0)"
        return [f"B{k} {a} {out} I = {flow}"]
    raise A3DError("deck_kind", f"No hay modelo de ngspice para comparar «{kind}».", status=422, hint="Compáralo a mano o con su tabla de verdad.")
