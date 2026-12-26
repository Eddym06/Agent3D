"""Solucionador nodal en el tiempo para piezas sueltas: condensadores y bobinas por su modelo equivalente en cada paso,
piezas curvas con Newton y límite de salto, y paso que se acorta cuando algo cambia deprisa y vuelve a crecer.

Es un cálculo aproximado de laboratorio, no una certificación. Backward Euler es estable con pasos grandes
el error se
dice en la nota y en `docs/reports/electronica/piezas.md`.
"""

from __future__ import annotations

import math
import time as clock
from dataclasses import dataclass, field
from typing import Any

import numpy as np

from ...core.errors import A3DError
from . import devices
from .devices import Capacitor, Diode, Inductor, Opamp, Optocoupler, Resistor

NOTE = ("Cálculo aproximado con backward Euler y paso adaptativo: las cifras de cada pieza salen de su ficha o están "
        "marcadas como supuestas. No es una certificación del montaje real; los flancos ideales se resuelven según el paso.")
GROUND = {"0", "gnd", "GND"}
MAX_STEPS_DEFAULT = 200_000
DEFAULT_OPTIONS = {
    "duration": 1e-3, "dt_max": None, "dt_min": 1e-15, "reltol": 5e-3, "vntol": 2e-3, "abstol": 1e-6,
    "gmin": 1e-12, "ambient_c": 25.0, "breaks": False, "operating_point": False, "max_steps": MAX_STEPS_DEFAULT,
    "max_points": 1000,
}


def _bad(code: str, message: str, hint: str) -> A3DError:
    return A3DError(code, message, status=422, hint=hint)


# --- Fuentes ----------------------------------------------------------------------------------------

@dataclass
class Source:
    id: str
    kind: str  # "v" o "i"
    pos: int
    neg: int
    props: dict[str, Any]
    branch: int = -1

    def __post_init__(self) -> None:
        self.wave = str(self.props.get("waveform", self.props.get("wave", "dc"))).lower()
        p = self.props
        if self.wave == "pulse":
            self.v1, self.v2 = float(p.get("v1", 0.0)), float(p.get("v2", 1.0))
            self.delay = float(p.get("delay", 0.0))
            self.rise = max(float(p.get("rise", 1e-7)), 0.0)
            self.fall = max(float(p.get("fall", 1e-7)), 0.0)
            self.width = float(p.get("width", 0.5e-3))
            self.period = float(p.get("period", 1e-3))
            self._offsets = (0.0, self.rise, self.rise + self.width, self.rise + self.width + self.fall)
            self._top = self.rise + self.width
            self._tail = self.rise + self.width + self.fall
            self.has_jump = self.rise <= 0.0 or self.fall <= 0.0
        elif self.wave == "sine":
            self.offset = float(p.get("offset", p.get("dc", 0.0)))
            self.amp = float(p.get("amplitude", p.get("amp", 1.0)))
            self.freq = float(p.get("freq", p.get("frequency", 1.0)))
            self.delay = float(p.get("delay", 0.0))
            self.phase = math.radians(float(p.get("phase", 0.0)))
            self.has_jump = False
        else:
            self.has_jump = False

    def _pulse(self, t: float) -> float:
        if t < self.delay:
            return self.v1
        local = t - self.delay
        if self.period > 0:
            local = local % self.period
        if self.rise > 0 and local < self.rise:
            return self.v1 + (self.v2 - self.v1) * local / self.rise
        if local < self._top:
            return self.v2
        if self.fall > 0 and local < self._tail:
            return self.v2 + (self.v1 - self.v2) * (local - self._top) / self.fall
        return self.v1

    def _sine(self, t: float) -> float:
        if t < self.delay:
            return self.offset + self.amp * math.sin(self.phase)
        return self.offset + self.amp * math.sin(2 * math.pi * self.freq * (t - self.delay) + self.phase)

    def _pwl(self, t: float) -> float:
        pts = self.props.get("points", self.props.get("pwl", []))
        if not pts:
            return float(self.props.get("dc", 0.0))
        pts = sorted((float(x[0]), float(x[1])) for x in pts)
        if t <= pts[0][0]:
            return pts[0][1]
        for (t0, v0), (t1, v1) in zip(pts, pts[1:], strict=False):
            if t <= t1:
                return v0 + (v1 - v0) * (t - t0) / (t1 - t0) if t1 > t0 else v1
        return pts[-1][1]

    def value(self, t: float) -> float:
        wave = self.wave
        if wave == "pulse":
            return self._pulse(t)
        if wave == "sine":
            return self._sine(t)
        if wave == "pwl":
            return self._pwl(t)
        if wave in ("dc", "const", "constant"):
            return float(self.props.get("dc", self.props.get("value", self.props.get("volts", self.props.get("amps", 0.0)))))
        raise _bad("source_wave", f"La fuente «{self.id}» usa una forma «{self.wave}» que no existe.", "Usa dc, pulse, sine o pwl.")

    def next_break(self, t: float, until: float) -> float | None:
        """Siguiente instante en que la fuente cambia de tramo, o None si no queda ninguno antes de `until`."""
        wave = self.wave
        if wave == "pulse":
            eps = 1e-15 + 1e-12 * max(abs(t), 1.0)
            delay, period = self.delay, self.period
            if period > 0:
                k = max(0, int(math.floor((t - delay) / period)))
                for kk in (k, k + 1):
                    base = delay + kk * period
                    for off in self._offsets:
                        x = base + off
                        if x > t + eps:
                            return x if x <= until + eps else None
            else:
                for off in self._offsets:
                    x = delay + off
                    if x > t + eps:
                        return x if x <= until + eps else None
            return None
        if wave == "pwl":
            pts = self.props.get("points", self.props.get("pwl", []))
            eps = 1e-15 + 1e-12 * max(abs(t), 1.0)
            best = None
            for x, _ in pts:
                x = float(x)
                if x > t + eps and (best is None or x < best):
                    best = x
            return best if best is not None and best <= until + eps else None
        if wave == "sine" and self.delay > t + 1e-15 and self.delay <= until + 1e-15:
            return self.delay
        return None

    def jump_at(self, t: float) -> bool:
        """¿La fuente salta en este instante? Pasa con un pulso de subida o bajada nula."""
        if not self.has_jump:
            return False
        delay, period = self.delay, self.period
        if period > 0:
            k = round((t - delay) / period)
            return any(abs(t - (delay + k * period + o)) <= 1e-12 * max(1.0, abs(t)) for o in self._offsets)
        return any(abs(t - (delay + o)) <= 1e-12 * max(1.0, abs(t)) for o in self._offsets)


# --- Sistema de ecuaciones --------------------------------------------------------------------------

class System:
    """Matriz y vector de un paso: nudos (0 es masa) y ramas de fuentes de tensión."""

    def __init__(self, nodes: int, branches: int) -> None:
        self.nodes, self.branches = nodes, branches
        self.size = nodes + branches
        self.a = np.zeros((self.size, self.size), dtype=float)
        self.b = np.zeros(self.size, dtype=float)

    def add_g(self, n1: int, n2: int, g: float) -> None:
        if g == 0.0 or n1 == n2:
            return
        if n1:
            self.a[n1 - 1, n1 - 1] += g
        if n2:
            self.a[n2 - 1, n2 - 1] += g
        if n1 and n2:
            self.a[n1 - 1, n2 - 1] -= g
            self.a[n2 - 1, n1 - 1] -= g

    def add_i(self, n1: int, n2: int, value: float) -> None:
        if value == 0.0:
            return
        if n1:
            self.b[n1 - 1] -= value
        if n2:
            self.b[n2 - 1] += value

    def add_terms(self, nodes: list[int], currents: list[float], jac: list[list[float]], vref: list[float]) -> None:
        """Añade una pieza no lineal linealizada alrededor de `vref`."""
        for k, nk in enumerate(nodes):
            if not nk:
                continue
            row = nk - 1
            total = -currents[k]
            for li, nl in enumerate(nodes):
                g = jac[k][li]
                if g == 0.0:
                    continue
                total += g * vref[li]
                if nl:
                    self.a[row, nl - 1] += g
            self.b[row] += total

    def add_vsource(self, a: int, b: int, value: float, branch: int) -> None:
        r = self.nodes + branch
        if a:
            self.a[a - 1, r] += 1.0
            self.a[r, a - 1] += 1.0
        if b:
            self.a[b - 1, r] -= 1.0
            self.a[r, b - 1] -= 1.0
        self.b[r] += value


# --- La red -----------------------------------------------------------------------------------------

@dataclass
class DeviceEntry:
    id: str
    device: devices.Device
    node_ids: list[int] = field(default_factory=list)


def _branch_of_dev(bdev: np.ndarray, d: int) -> np.ndarray:
    out = np.zeros(d, dtype=int)
    for j, di in enumerate(bdev):
        out[int(di)] = j
    return out


class Network:
    """Circuito ya comprobado y numerado: nudos, ramas y piezas listas para calcular."""

    def __init__(self, circuit: dict[str, Any]) -> None:
        if not isinstance(circuit, dict):
            raise _bad("circuit_invalid", "El circuito tiene que ser un objeto.", "Mira el ejemplo de electronics.transient.")
        elements = circuit.get("elements", circuit.get("devices"))
        if not isinstance(elements, list) or not elements:
            raise _bad("circuit_empty", "El circuito no tiene piezas.", "Añade una lista `elements` con resistencia, fuente, etc.")
        self.raw = circuit
        options = dict(DEFAULT_OPTIONS)
        options.update(circuit.get("options") or {})
        self.options = options
        self.ambient_c = float(options["ambient_c"])
        self.breaks = bool(options["breaks"])
        self.duration = float(options.get("duration", 1e-3))
        if self.duration <= 0:
            raise _bad("circuit_invalid", "La duración tiene que ser mayor que cero.", "Pon `options.duration` en segundos.")
        if options["dt_max"] is None:
            options["dt_max"] = min(self.duration / 100.0, 1e-3)
        self.dt_max = float(options["dt_max"])
        self.dt_min = float(options["dt_min"])
        if not 0 < self.dt_min <= self.dt_max:
            raise _bad("circuit_invalid", "Los pasos de tiempo no valen.", "Hace falta 0 < dt_min <= dt_max.")
        self.reltol, self.vntol, self.abstol = float(options["reltol"]), float(options["vntol"]), float(options["abstol"])
        self.gmin = float(options["gmin"])
        names: list[str] = []
        seen: set[str] = set()

        def node_id(name: Any) -> int:
            if not isinstance(name, str) or not name.strip():
                raise _bad("circuit_node", "Un pin no dice a qué nudo va.", "Cada entrada de `pins` es nombre → nudo.")
            if name in GROUND:
                return 0
            if name not in seen:
                seen.add(name)
                names.append(name)
            return 0

        entries: list[dict[str, Any]] = []
        ids: set[str] = set()
        for raw in elements:
            if not isinstance(raw, dict):
                raise _bad("circuit_invalid", "Cada pieza de `elements` tiene que ser un objeto.", "Mira el ejemplo de electronics.transient.")
            eid, kind = raw.get("id"), raw.get("kind")
            if not isinstance(eid, str) or not eid or eid in ids:
                raise _bad("circuit_id", f"El identificador «{eid}» no vale o está repetido.", "Usa un nombre distinto por pieza.")
            if not isinstance(kind, str) or not kind:
                raise _bad("circuit_kind", f"La pieza «{eid}» no tiene `kind`.", "Pon el nombre de la pieza.")
            ids.add(eid)
            entries.append(raw)
            # recoger nudos externos
            pins = raw.get("pins")
            if not isinstance(pins, dict) or not pins:
                raise _bad("circuit_pin", f"La pieza «{eid}» no tiene `pins`.", "Escribe nombre de pin → nudo, por ejemplo {\"1\": \"in\", \"2\": \"0\"}.")
            for name in pins.values():
                node_id(name)
            if raw["kind"].lower() in ("vsource", "v", "isource", "i"):
                continue
            dev = devices.make(raw["kind"], raw.get("props") or {}, ambient_c=self.ambient_c, breaks=bool(raw.get("breaks", self.breaks)))
            for iname in dev.internal:
                # nudo interno único
                key = f"{eid}#{iname}"
                if key not in seen:
                    seen.add(key)
                    names.append(key)
        # numerar nudos: 0 masa, 1..N
        node_map: dict[str, int] = {}
        for i, name in enumerate(names, start=1):
            node_map[name] = i
        self.node_map = node_map
        self.node_names = names
        self.nodes = len(names)
        self.devices: dict[str, DeviceEntry] = {}
        self.sources: list[Source] = []
        self.branch_count = 0
        # ahora las piezas y fuentes
        for raw in entries:
            eid, kind = raw["id"], raw["kind"]
            pins = raw["pins"]
            if kind.lower() in ("vsource", "v", "isource", "i"):
                skind = "v" if kind.lower() in ("vsource", "v") else "i"
                if "+" not in pins or "-" not in pins:
                    raise _bad("circuit_pin", f"La fuente «{eid}» necesita los pines + y -.", "Usa {\"+\": \"in\", \"-\": \"0\"}.")
                pos = 0 if pins["+"] in GROUND else node_map[pins["+"]]
                neg = 0 if pins["-"] in GROUND else node_map[pins["-"]]
                src = Source(eid, skind, pos, neg, {**raw, **(raw.get("props") or {})})
                if skind == "v":
                    src.branch = self.branch_count
                    self.branch_count += 1
                self.sources.append(src)
                continue
            dev = devices.make(kind, raw.get("props") or {}, ambient_c=self.ambient_c, breaks=bool(raw.get("breaks", self.breaks)))
            ids_nodes: list[int] = []
            for pin in dev.pins:
                nname = pins.get(pin, f"{eid}.{pin}")  # pin sin cable: nudo suelto
                if nname in GROUND:
                    ids_nodes.append(0)
                    continue
                if nname not in node_map:
                    # un pin ausente se queda suelto en un nudo propio
                    node_map[nname] = len(names) + 1
                    names.append(nname)
                ids_nodes.append(node_map[nname])
            for iname in dev.internal:
                ids_nodes.append(node_map[f"{eid}#{iname}"])
            dev.bind(ids_nodes)
            self.devices[eid] = DeviceEntry(eid, dev, ids_nodes)
            for node in ids_nodes:
                if node > self.nodes:
                    self.nodes = node
        self.size = self.nodes + self.branch_count
        self.fixed_nodes = {n for s in self.sources if s.kind == "v" for n in (s.pos, s.neg) if n}
        # comprobar que no hay nudos referenciados fuera
        self.node_names = names
        self.node_map = node_map
        self._probes = None

    def prepare_probes(self, probes: list[str] | None) -> list[str]:
        if probes is None:
            out = [name for name in self.node_names if "#" not in name]
        else:
            out = []
            for probe in probes:
                p = str(probe).strip()
                if not p:
                    continue
                if p.lower().startswith("v(") and p.endswith(")"):
                    p = p[2:-1].strip()
                if p.lower().startswith("i(") and p.endswith(")"):
                    p = "i:" + p[2:-1].strip()
                if p.startswith("i:"):
                    ident = p[2:]
                    if ident not in self.devices and not any(s.id == ident for s in self.sources):
                        raise _bad("probe", f"No existe la corriente «{p}».", "Usa i:ID de una pieza o de una fuente.")
                elif p not in self.node_map and p not in GROUND:
                    raise _bad("probe", f"No existe el nudo «{p}».", f"Nudos: {', '.join(self.node_names[:20])}.")
                if p not in out:
                    out.append(p)
        return out

    def measure(self, x: np.ndarray, probes: list[str]) -> dict[str, float]:
        out: dict[str, float] = {}
        for p in probes:
            if p.lower().startswith("i:"):
                ident = p[2:]
                if ident in self.devices:
                    dev = self.devices[ident].device
                    out[p] = float(dev._last_i.get(dev.pins[0], 0.0))
                else:
                    src = next(s for s in self.sources if s.id == ident)
                    if src.kind == "v" and src.branch >= 0:
                        out[p] = float(x[self.nodes + src.branch])
                    else:
                        out[p] = float(src.value(0.0))
            else:
                nid = 0 if p in GROUND else self.node_map[p]
                out[p] = float(x[nid - 1]) if nid else 0.0
        return out

    def _linear_circuit(self) -> bool:
        for entry in self.devices.values():
            dev = entry.device
            if isinstance(dev, Inductor) and dev.isat > 0:
                return False
            if isinstance(dev, (Resistor, Capacitor, Inductor, devices.Potentiometer, devices.Switch, devices.Fuse, devices.Relay)):
                continue
            return False
        return True

    # --- resolver un paso --------------------------------------------------------------------------

    def _solve(self, x0: np.ndarray, t: float, dt: float, linear: bool, use_gmin: float | None = None) -> np.ndarray | None:
        gmin = self.gmin if use_gmin is None else use_gmin
        x = x0.copy()
        max_iter = 1 if linear else 100
        for entry in self.devices.values():
            entry.device.reset_iteration()
        for it in range(max_iter):
            for entry in self.devices.values():
                entry.device.linear_pass = it == 0
            sys = System(self.nodes, self.branch_count)
            for n in range(1, self.nodes + 1):
                sys.a[n - 1, n - 1] += gmin
            vfull = np.zeros(self.nodes + 1)
            vfull[1:] = x[: self.nodes]
            for entry in self.devices.values():
                entry.device.stamp(sys, vfull, dt, t)
            for src in self.sources:
                val = src.value(t - 1e-15) if src.jump_at(t) else src.value(t)
                if src.kind == "v":
                    sys.add_vsource(src.pos, src.neg, val, src.branch)
                else:
                    sys.add_i(src.pos, src.neg, val)
            try:
                x_new = np.linalg.solve(sys.a, sys.b)
            except np.linalg.LinAlgError as exc:
                raise _bad("transient_singular", "El circuito no tiene solución única: hay un cortocircuito ideal o dos fuentes de tensión en paralelo.",
                           "Pon una resistencia en serie con cada fuente o revisa los cables.") from exc
            if not np.all(np.isfinite(x_new)):
                return None
            if linear:
                return x_new
            dx = x_new - x
            # límite de salto: ningún nudo se mueve más de ~1 V por iteración, o el 20 % de lo que ya tiene
            free = [n - 1 for n in range(1, self.nodes + 1) if n not in self.fixed_nodes]
            max_v = float(np.max(np.abs(dx[free]))) if free else 0.0
            base = float(np.max(np.abs(x[free]))) if free else 0.0
            limit_v = 1.0 + 0.2 * base
            linear_first = it == 0 and any(isinstance(entry.device, Opamp) for entry in self.devices.values())
            scale = 1.0 if linear_first else (min(1.0, limit_v / max_v) if max_v > 0 else 1.0)
            x_next = x + dx * scale
            for node in self.fixed_nodes:
                if node:
                    x_next[node - 1] = x_new[node - 1]
            for entry in self.devices.values():
                entry.device.linear_pass = False
            # para Newton se afina más que para el control del paso: la exponencial de una unión es muy sensible
            rtol_n = min(self.reltol, 1e-4)
            tol_v = min(self.vntol, 1e-5) + rtol_n * np.maximum(np.abs(x_next[: self.nodes]), np.abs(x[: self.nodes]))
            if not free:
                tol_v = np.zeros(self.nodes)
            tol_i = min(self.abstol, 1e-9) + rtol_n * np.maximum(np.abs(x_next[self.nodes :]), np.abs(x[self.nodes :]))
            ok_v = bool(np.all(np.abs(dx[: self.nodes]) <= tol_v)) if self.nodes else True
            ok_i = bool(np.all(np.abs(dx[self.nodes :]) <= tol_i)) if self.branch_count else True
            limited = any(entry.device.limiting for entry in self.devices.values())
            if ok_v and ok_i and not limited and scale == 1.0:
                return x_next
            x = x_next
        return None

    def _probe_values(self, x: np.ndarray, probes: list[str]) -> list[float]:
        vals = self.measure(x, probes)
        return [vals[p] for p in probes]

    def _can_fast_linear(self) -> bool:
        if self.options.get("breaks") or self.options.get("operating_point") or self.options.get("initial"):
            return False
        for entry in self.devices.values():
            dev = entry.device
            if dev.breaks:
                return False
            if isinstance(dev, Inductor) and (dev.isat > 0 or abs(dev.i) > 0):
                return False
            if isinstance(dev, Capacitor) and abs(dev.vc) > 0:
                return False
            if not isinstance(dev, (Resistor, Capacitor, Inductor, devices.Switch, devices.Potentiometer)):
                return False
        return True

    def _build_fast_linear(self) -> dict[str, Any]:
        """Convierte las piezas lineales en vectores para calcular muchos pasos deprisa."""
        devs = list(self.devices.items())
        ba_l, bb_l, bdev_l = [], [], []
        fixed_r, fixed_tcr, fixed_devcat = [], [], []
        cap_c, cap_esr, cap_leak, cap_di, cap_idx_l = [], [], [], [], []
        ind_l, ind_r, ind_di, ind_idx_l = [], [], [], []
        branches_of_dev: list[list[int]] = []
        for di, (_eid, entry) in enumerate(devs):
            dev = entry.device
            here: list[int] = []
            if isinstance(dev, Resistor):
                here.append(len(ba_l))
                ba_l.append(dev.n("1"))
                bb_l.append(dev.n("2"))
                bdev_l.append(di)
                fixed_r.append(dev.ohms)
                fixed_tcr.append(dev.params["tcr"])
                fixed_devcat.append(di)
            elif isinstance(dev, Capacitor):
                here.append(len(ba_l))
                ba_l.append(dev.n("1"))
                bb_l.append(dev.n("2"))
                bdev_l.append(di)
                cap_c.append(dev.c)
                cap_esr.append(dev.esr)
                cap_leak.append(dev.g_leak)
                cap_di.append(di)
                cap_idx_l.append(here[0])
            elif isinstance(dev, Inductor):
                here.append(len(ba_l))
                ba_l.append(dev.n("1"))
                bb_l.append(dev.n("2"))
                bdev_l.append(di)
                ind_l.append(dev.l)
                ind_r.append(dev.dcr)
                ind_di.append(di)
                ind_idx_l.append(here[0])
            elif isinstance(dev, devices.Switch):
                here.append(len(ba_l))
                ba_l.append(dev.n("1"))
                bb_l.append(dev.n("2"))
                bdev_l.append(di)
                fixed_r.append(dev.params["ron"] if dev.closed else dev.params["roff"])
                fixed_tcr.append(0.0)
                fixed_devcat.append(di)
            elif isinstance(dev, devices.Potentiometer):
                r1 = max(dev.r * dev.pos, dev.rmin)
                r3 = max(dev.r * (1.0 - dev.pos), dev.rmin)
                for a, b, r in ((dev.n("1"), dev.n("2"), r1), (dev.n("2"), dev.n("3"), r3)):
                    here.append(len(ba_l))
                    ba_l.append(a)
                    bb_l.append(b)
                    bdev_l.append(di)
                    fixed_r.append(r)
                    fixed_tcr.append(0.0)
                    fixed_devcat.append(di)
            branches_of_dev.append(here)
        k = len(ba_l)
        ba = np.asarray(ba_l, dtype=int)
        bb = np.asarray(bb_l, dtype=int)
        bdev = np.asarray(bdev_l, dtype=int)
        reserved = set(cap_idx_l) | set(ind_idx_l)
        fixed_cat_branch = np.asarray([j for j in range(k) if j not in reserved], dtype=int)
        cap_idx = np.asarray(cap_idx_l, dtype=int)
        ind_idx = np.asarray(ind_idx_l, dtype=int)
        idx, br, sgn = [], [], []
        for j in range(k):
            a, b = int(ba[j]), int(bb[j])
            if a:
                idx.append((a - 1) * self.size + (a - 1))
                br.append(j)
                sgn.append(1.0)
            if b:
                idx.append((b - 1) * self.size + (b - 1))
                br.append(j)
                sgn.append(1.0)
            if a and b:
                idx.append((a - 1) * self.size + (b - 1))
                br.append(j)
                sgn.append(-1.0)
                idx.append((b - 1) * self.size + (a - 1))
                br.append(j)
                sgn.append(-1.0)
        m_idx = np.asarray(idx, dtype=int)
        m_branch = np.asarray(br, dtype=int)
        m_sign = np.asarray(sgn, dtype=float)
        ridx, rbr, rsgn = [], [], []
        for j in range(k):
            a, b = int(ba[j]), int(bb[j])
            if a:
                ridx.append(a - 1)
                rbr.append(j)
                rsgn.append(-1.0)
            if b:
                ridx.append(b - 1)
                rbr.append(j)
                rsgn.append(1.0)
        r_idx = np.asarray(ridx, dtype=int)
        r_branch = np.asarray(rbr, dtype=int)
        r_sign = np.asarray(rsgn, dtype=float)
        const = np.zeros((self.size, self.size), dtype=float)
        for n in range(1, self.nodes + 1):
            const[n - 1, n - 1] += self.gmin
        vrows, vlist = [], []
        for src in self.sources:
            if src.kind != "v":
                continue
            row = self.nodes + src.branch
            if src.pos:
                const[src.pos - 1, row] += 1.0
                const[row, src.pos - 1] += 1.0
            if src.neg:
                const[src.neg - 1, row] -= 1.0
                const[row, src.neg - 1] -= 1.0
            vrows.append(row)
            vlist.append(src)
        isrc = [s for s in self.sources if s.kind == "i"]
        temp = np.array([e.device.temp_c for _, e in devs], dtype=float)
        rth = np.array([e.device.rth_ja for _, e in devs], dtype=float)
        tau = np.array([e.device.tau_s for _, e in devs], dtype=float)
        vlim = np.array([e.device._vlimit if e.device._vlimit is not None else np.inf for _, e in devs], dtype=float)
        ilim = np.array([e.device._ilimit if e.device._ilimit is not None else np.inf for _, e in devs], dtype=float)
        plim = np.array([e.device._plimit if e.device._plimit is not None else np.inf for _, e in devs], dtype=float)
        tlim = np.array([e.device.tmax_c for _, e in devs], dtype=float)
        return {
            "devs": devs, "k": k, "ba": ba, "bb": bb, "bdev": bdev,
            "fix_idx": fixed_cat_branch, "cap_idx": cap_idx, "ind_idx": ind_idx,
            "fixed_r": np.asarray(fixed_r, dtype=float), "fixed_tcr": np.asarray(fixed_tcr, dtype=float),
            "fixed_devcat": np.asarray(fixed_devcat, dtype=int),
            "cap_c": np.asarray(cap_c, dtype=float), "cap_esr": np.asarray(cap_esr, dtype=float),
            "cap_leak": np.asarray(cap_leak, dtype=float), "cap_di": cap_di,
            "vc": np.array([devs[i][1].device.vc for i in cap_di], dtype=float) if cap_di else np.zeros(0),
            "ind_l": np.asarray(ind_l, dtype=float), "ind_r": np.asarray(ind_r, dtype=float), "ind_di": ind_di,
            "il": np.array([devs[i][1].device.i for i in ind_di], dtype=float) if ind_di else np.zeros(0),
            "m_idx": m_idx, "m_branch": m_branch, "m_sign": m_sign,
            "r_idx": r_idx, "r_branch": r_branch, "r_sign": r_sign,
            "const": const, "vrows": np.asarray(vrows, dtype=int), "vlist": vlist, "isrc": isrc,
            "temp": temp, "rth": rth, "tau": tau, "vlim": vlim, "ilim": ilim, "plim": plim, "tlim": tlim,
            "amb": self.ambient_c, "branches_of_dev": branches_of_dev,
            "counts": np.array([len(x) for x in branches_of_dev], dtype=int),
        }

    def _run_linear(self, probes: list[str], start: float) -> dict[str, Any]:
        data = self._build_fast_linear()
        devs, k = data["devs"], data["k"]
        d = len(devs)
        fix_idx, cap_idx, ind_idx = data["fix_idx"], data["cap_idx"], data["ind_idx"]
        nf, nc, ni = len(fix_idx), len(cap_idx), len(ind_idx)
        ba, bb, bdev = data["ba"], data["bb"], data["bdev"]
        temp, rth, tau = data["temp"], data["rth"], data["tau"]
        amb = data["amb"]
        vlim, ilim, plim, tlim = data["vlim"], data["ilim"], data["plim"], data["tlim"]
        free = np.array([n - 1 for n in range(1, self.nodes + 1) if n not in self.fixed_nodes], dtype=int)
        simple = bool(d and np.all(data["counts"] == 1))
        x = np.zeros(self.size)
        t = 0.0
        times = [0.0]
        series: dict[str, list[float]] = {p: [] for p in probes}
        node_probes = [p for p in probes if not p.lower().startswith("i:")]
        cur_probes = [p for p in probes if p.lower().startswith("i:")]
        probe_cur_branch: dict[str, int] = {}
        for p in cur_probes:
            ident = p[2:]
            if ident in self.devices:
                di = next(i for i, (eid, _) in enumerate(devs) if eid == ident)
                probe_cur_branch[p] = int(data["branches_of_dev"][di][0])
            else:
                probe_cur_branch[p] = -1
        for p in probes:
            series[p].append(0.0)
        vfull = np.zeros(self.nodes + 1)
        g_all = np.zeros(k)
        c0 = np.zeros(k)
        last_i = np.zeros(k)
        dt = min(self.dt_max, self.duration / 20.0)
        if dt < self.dt_min:
            dt = self.dt_min
        prev_deriv = None
        fresh = True
        steps = rejected = 0
        dt_min_used, dt_max_used = dt, 0.0
        max_steps = int(self.options["max_steps"])
        heat_energy = np.zeros(d)
        heat_time = 0.0
        heat_count = 0
        min_tau = float(np.min(tau)) if d else 1.0
        heat_every = max(8, min(64, int(0.01 * min_tau / max(self.dt_max, 1e-12))))
        fixed_gen = 0
        if nf:
            g_all[fix_idx] = 1.0 / (data["fixed_r"] * (1.0 + data["fixed_tcr"] * (temp[data["fixed_devcat"]] - amb)))
        inv_key = None
        last_key = None
        inv_mat = None
        while t < self.duration - 1e-15 * max(1.0, self.duration):
            if steps >= max_steps:
                raise _bad("transient_too_slow", f"Se pasaron de {max_steps} pasos antes de terminar el tiempo pedido.", "Sube `dt_max` o acorta `duration`.")
            event_t = None
            for src in self.sources:
                e = src.next_break(t, self.duration)
                if e is not None and (event_t is None or e < event_t):
                    event_t = e
            step = min(dt, self.dt_max, self.duration - t)
            hit_event = False
            if event_t is not None and event_t <= t + step + 1e-15 * max(1.0, abs(t)):
                delta = event_t - t
                if delta > 0:
                    step = delta
                    hit_event = True
                else:
                    continue
            if step < self.dt_min * 0.999:
                raise _bad("transient_step", "El paso de tiempo bajó por debajo del mínimo.", "Revisa fuentes con flancos imposibles o sube duration.")
            t_new = min(t + step, self.duration)
            jump = hit_event and any(src.jump_at(t_new) for src in self.sources)
            if nc:
                g_cap = data["cap_c"] / (step + data["cap_esr"] * data["cap_c"])
                g_all[cap_idx] = g_cap + data["cap_leak"]
                c0[cap_idx] = -g_cap * data["vc"]
            if ni:
                g_ind = step / (data["ind_l"] + data["ind_r"] * step)
                i_off = data["il"] * data["ind_l"] / (data["ind_l"] + data["ind_r"] * step)
                g_all[ind_idx] = g_ind
                c0[ind_idx] = i_off
            key = (float(f"{step:.12e}"), fixed_gen)
            rhs = np.bincount(data["r_idx"], weights=data["r_sign"] * c0[data["r_branch"]], minlength=self.size) if k else np.zeros(self.size)
            if len(data["vlist"]):
                vals = np.array([src.value(t_new - 1e-15) if src.jump_at(t_new) else src.value(t_new) for src in data["vlist"]])
                rhs[data["vrows"]] += vals
            if data["isrc"]:
                for src in data["isrc"]:
                    val = src.value(t_new)
                    if src.pos:
                        rhs[src.pos - 1] -= val
                    if src.neg:
                        rhs[src.neg - 1] += val
            if key == inv_key:
                x_new = inv_mat @ rhs
            else:
                if k:
                    a_mat = np.bincount(data["m_idx"], weights=data["m_sign"] * g_all[data["m_branch"]], minlength=self.size * self.size).reshape(self.size, self.size).astype(float)
                else:
                    a_mat = np.zeros((self.size, self.size))
                a_mat += data["const"]
                try:
                    x_new = np.linalg.solve(a_mat, rhs)
                except np.linalg.LinAlgError as exc:
                    raise _bad("transient_singular", "El circuito no tiene solución única: hay un cortocircuito ideal o dos fuentes de tensión en paralelo.",
                               "Pon una resistencia en serie con cada fuente o revisa los cables.") from exc
                if key == last_key:
                    try:
                        inv_mat = np.linalg.inv(a_mat)
                        inv_key = key
                    except np.linalg.LinAlgError:
                        inv_key = None
                last_key = key
            was_fresh = fresh
            err = 0.0
            if prev_deriv is not None and not fresh and not jump and len(free):
                predicted = x[free] + prev_deriv[free] * step
                scale = self.vntol + self.reltol * np.maximum(np.abs(x_new[free]), np.abs(x[free]))
                err = float(np.max(np.abs(x_new[free] - predicted) / scale))
            if err > 1.0 and step > 2 * self.dt_min:  # Con el paso mínimo se acepta: es un salto, y encoger más no acaba nunca
                rejected += 1
                factor = max(0.15, min(0.8, 0.9 / math.sqrt(err)))
                dt = max(self.dt_min, step * factor)
                continue
            vfull[1:] = x_new[: self.nodes]
            vterm = vfull[ba] - vfull[bb]
            last_i = g_all * vterm + c0
            if nc:
                i_c = last_i[cap_idx]
                vt_c = vterm[cap_idx]
                data["vc"] = vt_c - data["cap_esr"] * (i_c - data["cap_leak"] * vt_c)
            if ni:
                data["il"] = last_i[ind_idx]
            if d:
                p_branch = vterm * last_i
                if nc:
                    p_branch[cap_idx] = data["cap_esr"] * last_i[cap_idx] ** 2 + data["cap_leak"] * vterm[cap_idx] ** 2
                if ni:
                    p_branch[ind_idx] = data["ind_r"] * last_i[ind_idx] ** 2
                if simple:
                    power = np.maximum(p_branch, 0.0)
                    vv = np.abs(vterm)
                    ii = np.abs(last_i)
                else:
                    p_dev = np.bincount(bdev, weights=p_branch, minlength=d)
                    power = np.maximum(p_dev, 0.0)
                    vv = np.zeros(d)
                    ii = np.zeros(d)
                    np.maximum.at(vv, bdev, np.abs(vterm))
                    np.maximum.at(ii, bdev, np.abs(last_i))
                heat_energy += power * step
                heat_time += step
                heat_count += 1
                if heat_count >= heat_every:
                    steady = amb + (heat_energy / heat_time) * rth
                    temp = steady + (temp - steady) * np.exp(-heat_time / tau)
                    heat_energy[:] = 0.0
                    heat_time = 0.0
                    heat_count = 0
                    if nf:
                        g_all[fix_idx] = 1.0 / (data["fixed_r"] * (1.0 + data["fixed_tcr"] * (temp[data["fixed_devcat"]] - amb)))
                    fixed_gen += 1
                mask_over = (vv > vlim) | (ii > ilim) | (power > plim) | (temp > tlim)
                if mask_over.any():
                    over = np.flatnonzero(mask_over)
                    for di in over:
                        dev = devs[int(di)][1].device
                        if vv[di] > vlim[di]:
                            dev.warn("overvoltage", f"«{dev.kind}» recibe {vv[di]:.3g} V y aguanta {vlim[di]:.3g} V.", "error")
                        if ii[di] > ilim[di]:
                            dev.warn("overcurrent", f"«{dev.kind}» lleva {ii[di]:.3g} A y aguanta {ilim[di]:.3g} A.", "error")
                        if power[di] > plim[di]:
                            dev.warn("overpower", f"«{dev.kind}» disipa {power[di]:.3g} W y aguanta {plim[di]:.3g} W.", "error")
                        if temp[di] > tlim[di]:
                            dev.warn("overtemperature", f"«{dev.kind}» está a {temp[di]:.3g} °C y aguanta {tlim[di]:.3g} °C.", "error")
            new_deriv = (x_new - x) / step if step > 0 else np.zeros_like(x_new)
            x = x_new
            t = t_new
            steps += 1
            dt_min_used = min(dt_min_used, step)
            dt_max_used = max(dt_max_used, step)
            times.append(t)
            for p in node_probes:
                series[p].append(float(vfull[self.node_map[p]]))
            for p in cur_probes:
                if p[2:] in self.devices:
                    series[p].append(float(last_i[probe_cur_branch[p]]))
                else:
                    src = next(s for s in self.sources if s.id == p[2:])
                    series[p].append(float(x[self.nodes + src.branch]) if src.kind == "v" else 0.0)
            fresh = jump
            prev_deriv = None if was_fresh else new_deriv
            if jump:
                dt = min(self.dt_max, max(self.dt_min, step * 0.25))
            elif hit_event:
                dt = min(self.dt_max, max(dt, step))
            else:
                if err <= 1e-12:
                    factor = 5.0
                else:
                    factor = min(5.0, max(1.05, 0.9 / math.sqrt(max(err, 1e-12))))
                dt = min(self.dt_max, max(self.dt_min, step * factor))
        if d and heat_count:
            steady = amb + (heat_energy / heat_time) * rth
            temp = steady + (temp - steady) * np.exp(-heat_time / tau)
            for di in np.flatnonzero(temp > tlim):
                dev = devs[int(di)][1].device
                dev.warn("overtemperature", f"«{dev.kind}» está a {temp[di]:.3g} °C y aguanta {tlim[di]:.3g} °C.", "error")
        elapsed = clock.perf_counter() - start
        vfull[1:] = x[: self.nodes]
        vterm = vfull[ba] - vfull[bb]
        last_i = g_all * vterm + c0
        cap_index = {di: j for j, di in enumerate(data["cap_di"])}
        ind_index = {di: j for j, di in enumerate(data["ind_di"])}
        p_branch = vterm * last_i
        if nc:
            p_branch[cap_idx] = data["cap_esr"] * last_i[cap_idx] ** 2 + data["cap_leak"] * vterm[cap_idx] ** 2
        if ni:
            p_branch[ind_idx] = data["ind_r"] * last_i[ind_idx] ** 2
        powers = (p_branch if simple else np.bincount(bdev, weights=p_branch, minlength=d)) if d else np.zeros(0)
        for di, (_eid, entry) in enumerate(devs):
            dev = entry.device
            dev.temp_c = float(temp[di])
            dev.temperature = float(temp[di])
            dev.power = max(float(powers[di]), 0.0)
            branches = data["branches_of_dev"][di]
            if isinstance(dev, devices.Potentiometer) and len(branches) == 2:
                i12, i23 = float(last_i[branches[0]]), float(last_i[branches[1]])
                v1, v2, v3 = (float(vfull[dev.n(x)]) for x in ("1", "2", "3"))
                dev._last_i = {"1": i12, "2": i23 - i12, "3": -i23}
                dev._extra = {"current_A": round(max(abs(i12), abs(i23)), 6), "voltage_V": round(abs(v1 - v3), 6)}
            elif branches:
                bj = int(branches[0])
                i = float(last_i[bj])
                vv = float(vterm[bj])
                dev._last_i = {dev.pins[0]: i, dev.pins[1]: -i}
                if isinstance(dev, Capacitor):
                    if di in cap_index:
                        dev.vc = float(data["vc"][cap_index[di]])
                    dev._volt = vv
                elif isinstance(dev, Inductor):
                    if di in ind_index:
                        dev.i = float(data["il"][ind_index[di]])
                    dev.flux = dev._flux(dev.i)
                    dev._v = vv
                else:
                    dev._extra = {"current_A": round(i, 6), "voltage_V": round(vv, 6)}
                    if isinstance(dev, devices.Switch):
                        dev._extra["closed"] = dev.closed
        warnings_out = []
        for eid, entry in self.devices.items():
            for w in entry.device.warnings.values():
                warnings_out.append({"device": eid, **w})
        out = {
            "time": times, "signals": series, "warnings": warnings_out,
            "devices": {eid: e.device.status() for eid, e in self.devices.items()},
            "steps": steps, "rejected": rejected, "dt_min_used": dt_min_used, "dt_max_used": dt_max_used,
            "simulated_s": self.duration, "elapsed_s": elapsed, "realtime_factor": self.duration / elapsed if elapsed > 0 else float("inf"),
            "note": NOTE, "method": "backward_euler_adaptive", "approximate": True,
        }
        max_points = int(self.options.get("max_points", 1000))
        if len(times) > max_points:
            idx = _reduce_indices(series[probes[0]] if probes else times, max_points)
            out["time"] = [times[i] for i in idx]
            out["signals"] = {p: [vals[i] for i in idx] for p, vals in series.items()}
            out["reduced"] = True
            out["points"] = len(times)
        else:
            out["reduced"] = False
        return out

    def run(self, probes: list[str] | None = None) -> dict[str, Any]:
        start = clock.perf_counter()
        probes = self.prepare_probes(probes)
        linear = self._linear_circuit()
        if linear and self._can_fast_linear():
            return self._run_linear(probes, start)
        self.x = np.zeros(self.size)
        if self.options.get("initial"):
            for name, value in (self.options["initial"] or {}).items():
                if name not in self.node_map:
                    raise _bad("probe", f"No existe el nudo inicial «{name}».", "Usa un nudo del circuito.")
                self.x[self.node_map[name] - 1] = float(value)
        t = 0.0
        if self.options.get("operating_point"):
            x_op = self._solve(self.x, 0.0, 1e12, linear=False, use_gmin=1e-9)
            if x_op is None:
                x_op = self._solve(self.x, 0.0, 1e12, linear=False, use_gmin=1e-7)
            if x_op is None:
                raise _bad("transient_no_converge", "No se encontró el punto de trabajo en continua.", "Quita `operating_point` o revisa el circuito.")
            vfull = np.zeros(self.nodes + 1)
            vfull[1:] = x_op[: self.nodes]
            for entry in self.devices.values():
                entry.device._settle(vfull)
            self.x = x_op
        # estado inicial de las piezas lineales con v0/a
        vfull = np.zeros(self.nodes + 1)
        vfull[1:] = self.x[: self.nodes]
        if self.options.get("operating_point"):
            pass
        times = [0.0]
        series: dict[str, list[float]] = {p: [] for p in probes}
        for p, v in zip(probes, self._probe_values(self.x, probes), strict=True):
            series[p].append(v)
        dt = min(self.dt_max, self.duration / 20.0 if self.duration > 0 else self.dt_max)
        if dt < self.dt_min:
            dt = self.dt_min
        prev_deriv: np.ndarray | None = None
        fresh = True
        steps = 0
        rejected = 0
        dt_used_min = dt
        dt_used_max = 0.0
        max_steps = int(self.options["max_steps"])
        warnings_seen: dict[tuple[str, str], dict[str, Any]] = {}
        while t < self.duration - 1e-15 * max(1.0, self.duration):
            if steps >= max_steps:
                raise _bad("transient_too_slow", f"Se pasaron de {max_steps} pasos antes de terminar el tiempo pedido.", "Sube `dt_max` o acorta `duration`.")
            # próximo evento: fuente o pieza digital/relé/tiristor
            event_t: float | None = None
            for src in self.sources:
                e = src.next_break(t, self.duration)
                if e is not None and (event_t is None or e < event_t):
                    event_t = e
            for entry in self.devices.values():
                e = entry.device.next_event()
                if e is not None and e > t + 1e-15 * max(1.0, abs(t)) and e <= self.duration + 1e-12 and (event_t is None or e < event_t):
                    event_t = e
            step = min(dt, self.dt_max, self.duration - t)
            hit_event = False
            if event_t is not None and event_t <= t + step + 1e-15 * max(1.0, abs(t)):
                delta = event_t - t
                if delta > 0:
                    step = delta
                    hit_event = True
                else:
                    for entry in self.devices.values():
                        entry.device.advance(t)
                    continue
            if step < self.dt_min * 0.999:
                if event_t is not None and event_t > t:
                    # un evento pegado al instante actual: se procesa y se sigue
                    for entry in self.devices.values():
                        entry.device.advance(t)
                    continue
                raise _bad("transient_step", "El paso de tiempo bajó por debajo del mínimo.", "Revisa fuentes con flancos imposibles o sube duration.")
            t_new = min(t + step, self.duration)
            # un paso que aterriza en un salto de fuente usa el valor de antes (el salto es en el extremo)
            try:
                x_new = self._solve(self.x, t_new, step, linear)
            except A3DError as exc:
                if exc.code == "transient_singular":
                    raise
                x_new = None
            if x_new is None:
                rejected += 1
                dt = step * 0.25
                if dt < self.dt_min:
                    raise _bad("transient_no_converge", "Newton no llegó a converger ni con el paso mínimo.", "Simplifica el circuito o revisa valores extremos.")
                continue
            # estimar el error de truncamiento comparando con la recta de la derivada anterior
            jump = hit_event and any(src.jump_at(t_new) for src in self.sources)
            was_fresh = fresh
            err = 0.0
            if prev_deriv is not None and not fresh and not jump and self.nodes:
                predicted = self.x + prev_deriv * step
                scale = self.vntol + self.reltol * np.maximum(np.abs(x_new[: self.nodes]), np.abs(self.x[: self.nodes]))
                err = float(np.max(np.abs(x_new[: self.nodes] - predicted[: self.nodes]) / scale))
            if err > 1.0 and step > 2 * self.dt_min:  # Con el paso mínimo se acepta: es un salto, y encoger más no acaba nunca
                rejected += 1
                factor = max(0.15, min(0.8, 0.9 / math.sqrt(err)))
                dt = max(self.dt_min, step * factor)
                continue
            # aceptar
            vfull = np.zeros(self.nodes + 1)
            vfull[1:] = x_new[: self.nodes]
            for entry in self.devices.values():
                entry.device.commit(vfull, step, t_new)
            # los eventos de este mismo instante pasan a valer para el paso siguiente
            for entry in self.devices.values():
                entry.device.advance(t_new)
            state_changed = any(entry.device.changed for entry in self.devices.values())
            for entry in self.devices.values():
                entry.device.changed = False
            new_deriv = (x_new - self.x) / step if step > 0 else np.zeros_like(x_new)
            self.x = x_new
            t = t_new
            steps += 1
            dt_used_min = min(dt_used_min, step)
            dt_used_max = max(dt_used_max, step)
            times.append(t)
            for p, v in zip(probes, self._probe_values(self.x, probes), strict=True):
                series[p].append(v)
            fresh = jump or state_changed
            prev_deriv = None if was_fresh else new_deriv
            # siguiente paso
            if jump:
                dt = min(self.dt_max, max(self.dt_min, step * 0.25))
            elif hit_event or state_changed:
                dt = min(self.dt_max, max(dt, step))
            else:
                if err <= 1e-12:
                    factor = 5.0
                else:
                    factor = min(5.0, max(1.05, 0.9 / math.sqrt(max(err, 1e-12))))
                dt = min(self.dt_max, max(self.dt_min, step * factor))
        elapsed = clock.perf_counter() - start
        # juntar avisos
        for entry in self.devices.values():
            for w in entry.device.warnings.values():
                key = (entry.id, w["code"])
                warnings_seen[key] = {"device": entry.id, **w}
        warnings = list(warnings_seen.values())
        out = {
            "time": times, "signals": series, "warnings": warnings,
            "devices": {eid: e.device.status() for eid, e in self.devices.items()},
            "steps": steps, "rejected": rejected, "dt_min_used": dt_used_min, "dt_max_used": dt_used_max,
            "simulated_s": self.duration, "elapsed_s": elapsed, "realtime_factor": self.duration / elapsed if elapsed > 0 else float("inf"),
            "note": NOTE, "method": "backward_euler_adaptive", "approximate": True,
        }
        max_points = int(self.options.get("max_points", 1000))
        if len(times) > max_points:
            idx = _reduce_indices(series[probes[0]] if probes else times, max_points)
            out["time"] = [times[i] for i in idx]
            out["signals"] = {p: [vals[i] for i in idx] for p, vals in series.items()}
            out["reduced"] = True
            out["points"] = len(times)
        else:
            out["reduced"] = False
        return out


# --- Métodos que el solucionador llama en las piezas -----------------------------------------------

def _device_settle(self: devices.Device, voltages: np.ndarray) -> None:
    """Punto de trabajo en continua: guarda las tensiones sin avanzar el tiempo ni calentar."""
    for pin in (*self.pins, *self.internal):
        if pin in self.nodes:
            self._vprev[pin] = float(voltages[self.nodes[pin]])
    self._viter = dict(self._vprev)


def _cap_settle(self: Capacitor, voltages: np.ndarray) -> None:
    _device_settle(self, voltages)
    self.vc = self.v(voltages, "1") - self.v(voltages, "2")
    self._last_i = {"1": 0.0, "2": 0.0}


def _ind_settle(self: Inductor, voltages: np.ndarray) -> None:
    _device_settle(self, voltages)
    vdiff = self.v(voltages, "1") - self.v(voltages, "2")
    self.i = vdiff / max(self.dcr, 1e-9)
    self.flux = self._flux(self.i)
    self._last_i = {"1": self.i, "2": -self.i}


def _diode_settle(self: Diode, voltages: np.ndarray) -> None:
    _device_settle(self, voltages)
    vd = self.v(voltages, "A") - self.v(voltages, "K")
    self.q_prev = self._charge(vd)[0]
    i, _ = self._total(vd, 1e12)
    self._last_i = {"A": i, "K": -i}


def _opto_settle(self: Optocoupler, voltages: np.ndarray) -> None:
    _device_settle(self, voltages)
    vled = self.v(voltages, "A") - self.v(voltages, "K")
    self._q_prev = self.cj * vled


devices.Device._settle = _device_settle
devices.Capacitor._settle = _cap_settle
devices.Inductor._settle = _ind_settle
devices.Diode._settle = _diode_settle
devices.Optocoupler._settle = _opto_settle


def _reduce_indices(values: list[float], limit: int) -> list[int]:
    count = len(values)
    if count <= limit:
        return list(range(count))
    if limit < 4:
        return sorted({0, count - 1})[:limit]
    inner = limit - 2
    buckets = max(1, inner // 2)
    chosen = {0, count - 1}
    span = count - 2
    for b in range(buckets):
        start = 1 + b * span // buckets
        stop = 1 + (b + 1) * span // buckets
        if start >= stop:
            continue
        segment = range(start, stop)
        chosen.add(min(segment, key=lambda i: values[i]))
        chosen.add(max(segment, key=lambda i: values[i]))
    return sorted(chosen)


# --- Entrada pública -------------------------------------------------------------------------------

def simulate(circuit: dict[str, Any], probes: list[str] | None = None) -> dict[str, Any]:
    """Simula un circuito de piezas sueltas y devuelve las curvas pedidas y el estado de cada pieza."""
    net = Network(circuit)
    return net.run(probes)


def check_circuit(circuit: dict[str, Any]) -> dict[str, Any]:
    """Comprueba el texto del circuito sin resolverlo: nudos, pines y piezas."""
    net = Network(circuit)
    return {"nodes": net.node_names, "devices": list(net.devices), "sources": [s.id for s in net.sources],
            "elements": len(net.devices) + len(net.sources), "note": NOTE}
