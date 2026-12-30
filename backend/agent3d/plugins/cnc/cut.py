"""Quita el material de verdad: cada herramienta, con su forma, baja las alturas de una rejilla por donde pasa.

Vale para tres ejes desde un lado. Mide contra la pieza, contra la mordaza y contra lo que aguanta la herramienta. No calcula vibraciones, flexión ni calor.
"""

from __future__ import annotations

import json
import math
import struct
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

import numpy as np
from scipy import ndimage

from ..making.plan import mm
from ..print import motion
from . import edges
from .program import CUT, RAPID, WAIT, Program


def _fine(v: float) -> str:
    return f"{v:.3f}".replace(".", ",")


CELLS = 360_000  # de cálculo; en pantalla se enseña una de cada cuatro
CHUNK = 60_000  # huellas que se estampan de una vez
SKIN = 0.05  # mm: menos que esto no se cuenta como material
# Orientativo para carburo: vueltas (m/min), viruta por filo como parte del diámetro, y N/mm² que cuesta arrancar.
STOCKS = {"steel": (150, 0.006, 2000), "steel_hard": (100, 0.004, 2600), "stainless": (90, 0.005, 2300), "aluminum": (500, 0.012, 750), "brass": (300, 0.01, 800), "cast_iron": (130, 0.008, 1200),
          "pom": (500, 0.02, 200), "nylon": (400, 0.02, 200), "abs": (400, 0.02, 180), "pla": (250, 0.02, 180), "petg": (250, 0.02, 180), "plywood": (900, 0.025, 60)}


@dataclass
class Tool:
    number: int
    diameter: float
    type: str = "flat"
    corner: float = 0
    angle: float = 118  # de la punta, en brocas y avellanadores
    flutes: int = 2
    cut_length: float = 0
    stickout: float = 0
    assumed: list[str] = field(default_factory=list)

    @property
    def radius(self) -> float:
        return self.diameter / 2

    def lift(self, d: np.ndarray) -> np.ndarray:
        """Cuánto sube el filo a una distancia del eje."""
        r = self.radius
        if self.type == "ball":
            return r - np.sqrt(np.maximum(r * r - d * d, 0))
        if self.type == "bull" and self.corner > 0:
            c = min(self.corner, r)
            q = np.maximum(d - (r - c), 0)
            return c - np.sqrt(np.maximum(c * c - q * q, 0))
        if self.type in ("drill", "vee"):
            return d / math.tan(math.radians(self.angle) / 2)
        return np.zeros_like(d)


@dataclass
class Setup:
    """Todo en los ejes del bloque: origen en su esquina de abajo, delante y a la izquierda, con Z hacia arriba."""

    size: np.ndarray
    zero: np.ndarray  # Dónde está el cero del programa
    part: np.ndarray  # Triángulos (n, 3, 3) de la pieza
    tools: dict[int, Tool]
    grip: float  # mm de bloque dentro de la mordaza; 0 = sin mordaza
    machine: dict[str, Any]
    material: str | None = None


@dataclass
class Result:
    end: np.ndarray
    points: np.ndarray
    program: Program
    cell: float
    shape: tuple[int, int]  # celdas en pantalla: x, y
    origin: tuple[float, float]
    when: np.ndarray
    where: np.ndarray
    depth: np.ndarray
    verdict: np.ndarray  # por celda en pantalla: 0 bien, 1 sobra, 2 falta
    top: np.ndarray  # altura de la pieza por celda en pantalla
    report: dict[str, Any]
    start: np.ndarray | None = None  # altura de partida por celda, si no es un bloque liso
    nudge: np.ndarray | None = None  # cuánto se mueve cada esquina de la rejilla para que el borde salga suave (edges.py)

    def encode(self) -> bytes:
        m, n = self.program.moves, len(self.end)
        head = json.dumps({"moves": n, "events": len(self.when), "cell": self.cell, "shape": self.shape, "origin": self.origin, "start": self.start is not None, "nudge": self.nudge is not None}, separators=(",", ":")).encode()
        head += b" " * (-(12 + len(head)) % 8)
        return b"".join([b"A3DC", struct.pack("<II", 1, len(head)), head, self.end.astype("<f8").tobytes(), self.points.astype("<f4").tobytes(), m[:, 4].astype("<f4").tobytes(),
                         m[:, 5].astype("<f4").tobytes(), m[:, 7].astype("<u4").tobytes(), self.when.astype("<f4").tobytes(), self.where.astype("<u4").tobytes(), self.depth.astype("<f4").tobytes(), b"" if self.start is None else self.start.astype("<f4").tobytes(),
                         self.top.astype("<f4").tobytes(), m[:, 6].astype("<u2").tobytes() + b"\0" * (2 * n % 4), (m[:, 3].astype("u1") + 16 * self.program.coolant).tobytes(), self.verdict.astype("u1").tobytes(),
                         b"" if self.nudge is None else self.nudge.tobytes()])


def heights(tri: np.ndarray, u0: float, v0: float, c: float, nx: int, ny: int) -> np.ndarray:
    """Altura de la pieza en el centro de cada celda, vista desde arriba. −∞ donde no hay."""
    out = np.full((nx, ny), -np.inf, np.float32)
    a, b, d = tri[:, 0], tri[:, 1], tri[:, 2]
    area = (b[:, 0] - a[:, 0]) * (d[:, 1] - a[:, 1]) - (d[:, 0] - a[:, 0]) * (b[:, 1] - a[:, 1])
    for t, k in zip(tri[area > 1e-9], area[area > 1e-9], strict=True):  # Solo lo que mira hacia arriba
        (ax, ay, az), (bx, by, bz), (cx, cy, cz) = t.tolist()
        i0, i1 = max(0, math.ceil((min(ax, bx, cx) - u0) / c - 0.5)), min(nx - 1, math.floor((max(ax, bx, cx) - u0) / c - 0.5))
        j0, j1 = max(0, math.ceil((min(ay, by, cy) - v0) / c - 0.5)), min(ny - 1, math.floor((max(ay, by, cy) - v0) / c - 0.5))
        if i0 > i1 or j0 > j1:
            continue
        x, y = u0 + (np.arange(i0, i1 + 1)[:, None] + 0.5) * c, v0 + (np.arange(j0, j1 + 1)[None] + 0.5) * c
        s, q = ((bx - x) * (cy - y) - (cx - x) * (by - y)) / k, ((cx - x) * (ay - y) - (ax - x) * (cy - y)) / k
        r = 1 - s - q
        inside = (s > -1e-6) & (q > -1e-6) & (r > -1e-6)
        here = out[i0 : i1 + 1, j0 : j1 + 1]
        np.maximum(here, np.where(inside, s * az + q * bz + r * cz, -np.inf), out=here)
    return out


def aside(tri: np.ndarray) -> float:
    """mm³ de huecos que no se ven ni desde arriba ni desde abajo: ranuras y taladros de lado, a los que una fresa vertical no llega."""
    low, high = tri.reshape(-1, 3).min(axis=0), tri.reshape(-1, 3).max(axis=0)
    c = max(math.sqrt(float(np.prod(high[:2] - low[:2])) / 250_000), 0.02)
    nx, ny = (max(1, math.ceil(float(high[k] - low[k]) / c)) for k in (0, 1))
    fit = np.array([nx * c, ny * c]) / np.maximum(high[:2] - low[:2], 1e-9)  # Las celdas llegan justo de borde a borde
    tri = (tri - low) * np.array([*fit, 1.0])
    top = heights(tri, 0.0, 0.0, c, nx, ny)
    under = -heights(tri[:, ::-1] * np.array([1.0, 1.0, -1.0]), 0.0, 0.0, c, nx, ny)
    seen = np.isfinite(top) & np.isfinite(under)
    a, b, d = tri[:, 0], tri[:, 1], tri[:, 2]
    volume = float(np.einsum("ij,ij->", a, np.cross(b, d))) / 6
    column = float((top[seen] - under[seen]).sum()) * c * c
    left = (column - volume) / float(fit[0] * fit[1])
    return left if left > max(2.0, 0.003 * column) else 0.0  # Por debajo es el error de la rejilla


def run(p: Program, s: Setup, progress: Callable[[float, str], None]) -> Result:
    m, tools = p.moves, s.tools
    points = np.vstack([p.start, m[:, :3]]) + s.zero
    kinds, tool_of = m[:, 3].astype(int), m[:, 6].astype(int)
    limit = s.machine
    fast = limit["rapid"] / 60
    asked = np.where(kinds == RAPID, fast * math.sqrt(3), np.maximum(m[:, 4], 1e-3) / 60)
    body = motion.Machine(speed=(fast, fast, fast, 1), accel=(limit["accel"],) * 3 + (1,), jerk=(4, 4, 4))
    rows = np.column_stack([points[1:], np.zeros(len(m)), asked, np.full(len(m), limit["accel"]), np.zeros((len(m), 2)), p.seconds, m[:, 8]])
    seconds, _ = motion.plan(rows, points[0], body)
    end = np.cumsum(seconds)
    begin = end - seconds

    # Rejilla, con un número par de celdas por lado para poder enseñar una de cada dos.
    sx, sy, sz = s.size
    c = max(math.sqrt(sx * sy / CELLS), 0.05)
    nx, ny = 2 * math.ceil(sx / c / 2), 2 * math.ceil(sy / c / 2)
    u0, v0 = (sx - nx * c) / 2, (sy - ny * c) / 2
    now = np.full(nx * ny, sz, np.float32)
    top = heights(s.part, u0, v0, c, nx, ny)

    volume, deep = np.zeros(len(m)), np.zeros(len(m))
    touched = np.zeros(len(m), int)
    bins = np.zeros(int(end[-1]) + 1)  # mm³ quitados en cada segundo
    events: list[tuple[np.ndarray, np.ndarray, np.ndarray]] = []
    hold: list[int] = []
    jaws: list[int] = []
    table: list[int] = []
    wide = s.machine["holder_diameter"] / 2
    coarse = max(1, round(1.5 / c))
    jaw = s.grip
    moving = np.flatnonzero(kinds < WAIT)
    delta = points[1:] - points[:-1]
    flat, tall = np.hypot(delta[:, 0], delta[:, 1]), np.abs(delta[:, 2])

    i, total = 0, len(moving)
    while i < total:
        k = moving[i]
        t = tools[tool_of[k]]
        r, reach = t.radius, max(1, math.ceil(t.radius / c))
        step = max(0.75 * c, math.sqrt(8 * r * 0.12 * c))  # El festón entre dos huellas no llega a un octavo de celda.
        gx, gy = np.meshgrid(np.arange(-reach, reach + 1), np.arange(-reach, reach + 1), indexing="ij")
        near = np.hypot(gx, gy) * c <= r + c
        gx, gy = gx[near], gy[near]
        room = max(8, CHUNK // len(gx))
        # Cuántos movimientos caben en esta tanda, sin cambiar de herramienta.
        j, count = i, 0
        while j < total and tool_of[moving[j]] == tool_of[k] and (j == i or count < room):
            q = moving[j]
            count += max(1, math.ceil(max(flat[q] / step, tall[q] / max(c, 0.5 * r) if flat[q] > 1e-9 else 0)))
            j += 1
        mine = moving[i:j]
        pieces = np.maximum(1, np.ceil(np.maximum(flat[mine] / step, np.where(flat[mine] > 1e-9, tall[mine] / max(c, 0.5 * r), 0)))).astype(int)
        owner = np.repeat(mine, pieces)
        f = (np.arange(len(owner)) - np.repeat(np.cumsum(pieces) - pieces, pieces) + 1) / np.repeat(pieces, pieces)
        spot = points[owner] + delta[owner] * f[:, None]
        when = begin[owner] + seconds[owner] * f
        i = j
        for a in range(0, len(owner), room):
            o, q, w = owner[a : a + room], spot[a : a + room], when[a : a + room]
            low = np.flatnonzero((q[:, 2] < sz - 1e-6) & (q[:, 0] > -r) & (q[:, 0] < sx + r) & (q[:, 1] > -r) & (q[:, 1] < sy + r))
            if jaw > 0:  # La mordaza cierra por delante y por detrás del bloque.
                side = (q[:, 2] < jaw - SKIN) & ((q[:, 1] - r < -SKIN) | (q[:, 1] + r > sy + SKIN)) & (q[:, 1] + r > -limit["jaw"]) & (q[:, 1] - r < sy + limit["jaw"]) & (np.abs(q[:, 0] - sx / 2) < limit["jaw_width"] / 2 + r)
                jaws += np.unique(o[side]).tolist()
            table += np.unique(o[(q[:, 2] < -SKIN) & (kinds[o] < WAIT)]).tolist()
            if not len(low):
                continue
            o, q, w = o[low], q[low], w[low]
            ci, cj = np.floor((q[:, 0] - u0) / c).astype(int), np.floor((q[:, 1] - v0) / c).astype(int)
            x, y = ci[:, None] + gx, cj[:, None] + gy
            d = np.hypot(u0 + (x + 0.5) * c - q[:, 0:1], v0 + (y + 0.5) * c - q[:, 1:2])
            ok = (x >= 0) & (x < nx) & (y >= 0) & (y < ny) & (d <= r)
            who, _ = np.nonzero(ok)
            cell, z = (x * ny + y)[ok], (q[who, 2] + t.lift(d[ok])).astype(np.float32)
            down = z < now[cell] - 1e-4
            if down.any():
                who, cell, z = who[down], np.maximum(cell[down], 0), np.maximum(z[down], 0)
                order = np.lexsort((who, np.round(z, 3), cell))  # Por celda, lo más hondo; a igualdad, lo primero.
                cell, z, who = cell[order], z[order], who[order]
                first = np.r_[True, cell[1:] != cell[:-1]]
                cell, z, who = cell[first], z[first], who[first]
                cut = now[cell] - z
                real = cut > 1e-4
                cell, z, who, cut = cell[real], z[real], who[real], cut[real]
                move = o[who]
                np.add.at(volume, move, cut * c * c)
                np.add.at(bins, np.minimum(w[who], end[-1]).astype(int), cut * c * c)
                np.maximum.at(deep, move, cut)
                np.add.at(touched, move, cut > SKIN)
                now[cell] = z
                seen = (cell // ny % 2 == 0) & (cell % ny % 2 == 0)
                events.append((w[who[seen]], (cell[seen] // ny // 2) + (cell[seen] % ny // 2) * (nx // 2), z[seen]))
            # El portaherramientas, contra lo que queda alrededor.
            if t.stickout < sz and (q[:, 2] + t.stickout < sz).any():
                rough = now.reshape(nx, ny)[::coarse, ::coarse]
                n = max(1, math.ceil(wide / (c * coarse)))
                yy, xx = np.ogrid[-n : n + 1, -n : n + 1]
                around = ndimage.maximum_filter(rough, footprint=xx**2 + yy**2 <= (wide / (c * coarse)) ** 2, mode="constant", cval=0)
                a0, b0 = np.clip(ci // coarse, 0, rough.shape[0] - 1), np.clip(cj // coarse, 0, rough.shape[1] - 1)
                hold += np.unique(o[around[a0, b0] > q[:, 2] + t.stickout + SKIN]).tolist()
        progress(0.1 + 0.8 * i / total, "Quitando material")

    now = now.reshape(nx, ny)
    order = np.argsort(np.concatenate([e[0] for e in events]), kind="stable") if events else np.zeros(0, int)
    when, where, depth = (np.concatenate([e[k] for e in events])[order] if events else np.zeros(0) for k in range(3))
    progress(0.92, "Comparando con la pieza")
    report, verdict = _judge(p, s, tools, points, end, seconds, now, top, c, (u0, v0), volume, deep, touched, {"holder": hold, "jaw": jaws, "table": table}, bins, (when, where, depth))
    small = verdict.reshape(nx // 2, 2, ny // 2, 2).max(axis=(1, 3))
    shape = (nx // 2, ny // 2)
    nudge = edges.cutter(points, kinds < WAIT, tool_of, tools, end, sz, 2 * c, shape, (u0, v0), (when, where, depth))
    return Result(end, points, p, 2 * c, shape, (u0, v0), when, where, depth, small.T.ravel(), np.where(np.isfinite(top[::2, ::2]), top[::2, ::2], -1).T.ravel(), report, nudge=nudge)


def _judge(p: Program, s: Setup, tools: dict[int, Tool], points: np.ndarray, end: np.ndarray, seconds: np.ndarray, now: np.ndarray, top: np.ndarray, c: float, origin: tuple[float, float],
           volume: np.ndarray, deep: np.ndarray, touched: np.ndarray, hits: dict[str, list[int]], bins: np.ndarray, events: tuple[np.ndarray, ...]) -> tuple[dict[str, Any], np.ndarray]:
    m = p.moves
    kinds, tool_of, lines, feed, spin = m[:, 3].astype(int), m[:, 6].astype(int), m[:, 7].astype(int), m[:, 4], np.abs(m[:, 5])
    out: list[dict[str, Any]] = [{**i, "time_s": round(float(end[k - 1]) if (k := int(np.searchsorted(lines, i["line"]))) and k <= len(end) else 0.0, 2), "at": None} for i in p.issues]

    def warn(code: str, level: str, which: Any, message: str, fix: str, **more: Any) -> None:
        which = np.unique(np.asarray(which, int))
        k = int(which[0])
        out.append({"code": code, "level": level, "message": message, "fix": fix, "line": int(lines[k]), "count": len(which), "time_s": round(float(end[k]), 2),
                    "at": [round(float(v), 2) for v in points[k + 1] - s.zero], **more})

    cuts = touched >= 3
    if (bad := (kinds == RAPID) & cuts).any():
        warn("rapid_hit", "high", np.flatnonzero(bad), f"Atraviesa material a toda velocidad (G0), hasta {mm(deep[bad].max())} mm. Rompería la herramienta.", "Sube más antes de desplazarte, o revisa la altura del cero y del bloque.")
    if ((kinds == CUT) & cuts & (spin == 0)).any():
        warn("spindle_off", "high", np.flatnonzero((kinds == CUT) & cuts & (spin == 0)), "Corta con el husillo parado.", "Pon S y M3 antes de bajar.")
    if hits["holder"]:
        guess = all("stickout" in tools[n].assumed for n in np.unique(tool_of[hits["holder"]]))
        warn("holder_hit", "medium" if guess else "high", hits["holder"], "El portaherramientas choca con el material: la herramienta sobresale poco para esa profundidad." + (" Lo que sobresale es un dato supuesto." if guess else ""),
             "Di cuánto sobresale de verdad (`tools[].stickout`), usa una más larga o sácala más.")
    if hits["jaw"]:
        warn("vise_hit", "high", hits["jaw"], "La herramienta toca la mordaza.", "Sube el bloque en la mordaza, sujétalo de otra forma o no bajes tanto por ese lado.")
    if hits["table"]:
        below = -(points[1:, 2][np.unique(hits["table"])]).min()
        warn("below_stock", "medium", hits["table"], f"Baja {mm(below)} mm por debajo del bloque.", "Comprueba que debajo hay hueco o una tabla que se pueda cortar.")
    low, high = points.min(axis=0), points.max(axis=0)
    busy = points[1:][kinds == CUT]
    if len(busy):
        reach = busy.max(axis=0) - busy.min(axis=0)
        if (reach > np.array(s.machine["travel"]) + 0.01).any():
            warn("travel", "high", np.flatnonzero(kinds == CUT)[:1], f"Necesita recorrer {' × '.join(f'{v:.0f}' for v in reach)} mm y la máquina tiene {' × '.join(f'{v:g}' for v in s.machine['travel'])}.", "Usa una máquina mayor o gira la pieza.")
    if spin.max() > s.machine["max_rpm"]:
        warn("rpm", "medium", np.flatnonzero(spin > s.machine["max_rpm"]), f"Pide {spin.max():.0f} vueltas y la máquina llega a {s.machine['max_rpm']:g}.", "Baja S y F en la misma proporción.")

    # Lo que aguanta cada herramienta.
    per_tool = []
    speed, chip, hard = STOCKS.get(s.material or "", (None, None, None))
    # La potencia, en ventanas de un segundo: un movimiento suelto de milésimas no dice nada.
    power = float(bins.max() * hard / 1000) if hard else None
    for n in p.used:
        t, mine = tools[n], tool_of == n
        work = mine & cuts & (kinds == CUT)
        one: dict[str, Any] = {"tool": n, "type": t.type, "diameter": t.diameter, "assumed": t.assumed, "time_s": round(float(seconds[mine].sum()), 1), "removed_mm3": round(float(volume[mine].sum()), 1), "max_depth_mm": round(float(deep[mine].max(initial=0)), 2)}
        if work.any():
            tooth = np.divide(feed[work], spin[work] * t.flutes, out=np.zeros(int(work.sum())), where=spin[work] > 0)
            one |= {"chip_mm": round(float(tooth.max()), 4), "surface_m_min": round(float(math.pi * t.diameter * spin[work].max() / 1000), 1)}
            down = work & (np.abs(np.diff(points[:, 2])) > 0.5) & (np.hypot(*np.diff(points[:, :2], axis=0).T) < 1e-6)
            if t.type != "drill" and t.type != "tap" and (down & (deep > max(1.0, 0.2 * t.diameter))).any():
                warn("plunge", "medium", np.flatnonzero(down & (deep > max(1.0, 0.2 * t.diameter))), f"T{n} entra recta en el material como si fuera una broca. Muchas fresas no cortan por el centro.", "Entra en rampa o en hélice, o usa una fresa que corte al centro.", tool=n)
            if t.type not in ("drill", "tap") and deep[work].max() > t.cut_length + 0.05:
                guess = "cut_length" in t.assumed
                warn("too_deep", "medium" if guess else "high", np.flatnonzero(work & (deep > t.cut_length + 0.05)),
                     f"T{n} corta {mm(deep[work].max())} mm de hondo de una vez y su filo mide {mm(t.cut_length)}{' (supuesto)' if guess else ''}.", "Baja en más pasadas o usa una herramienta de filo más largo.", tool=n)
            if chip and t.type not in ("drill", "tap") and tooth.max() > chip * t.diameter * 1.6:
                warn("chip_load", "medium", np.flatnonzero(work)[tooth > chip * t.diameter * 1.6], f"T{n} arranca {_fine(tooth.max())} mm por filo; para Ø{mm(t.diameter)} mm en este material suele ir hacia {_fine(chip * t.diameter)}.", "Baja F o sube S. Es orientativo: manda lo que diga el fabricante.", tool=n)
            if speed and one["surface_m_min"] > speed * 1.5:
                warn("surface_speed", "medium", np.flatnonzero(work), f"T{n} gira a {one['surface_m_min']:.0f} m/min en el filo; en este material suele ir hacia {speed}.", "Baja S y F. Es orientativo: manda lo que diga el fabricante.", tool=n)
        per_tool.append(one)
    if power and power > s.machine["power"]:
        warn("power", "medium", [min(int(np.searchsorted(end, np.argmax(bins) + 0.5)), len(end) - 1)], f"Llega a pedir unos {power:.0f} W y el husillo da {s.machine['power']:g}.", "Baja menos en cada pasada o ve más despacio.")

    # Contra la pieza. Un borde vertical cae entre dos celdas: se admite una de margen.
    has = np.isfinite(top)
    floor = np.where(has, top, 0).astype(np.float32)
    least = ndimage.minimum_filter(floor, 3, mode="nearest")
    most = ndimage.maximum_filter(floor, 3, mode="nearest")
    gone, left = has & (now < least - SKIN), has & (now > most + SKIN)
    verdict = np.zeros(now.shape, np.uint8)
    verdict[left], verdict[gone] = 1, 2
    done = {"gouge_max_mm": 0.0, "gouge_mm3": 0.0, "left_max_mm": 0.0, "left_mm3": 0.0, "zones": []}
    place = lambda q: [round(float(origin[0] + (q[0] + 0.5) * c - s.zero[0]), 2), round(float(origin[1] + (q[1] + 0.5) * c - s.zero[1]), 2)]  # noqa: E731
    for name, mask, gap in (("gouge", gone, least - now), ("left", left, now - most)):
        if not mask.any():
            continue
        done[f"{name}_max_mm"], done[f"{name}_mm3"] = round(float(gap[mask].max()), 2), round(float(gap[mask].sum() * c * c), 1)
        names, n = ndimage.label(mask, np.ones((3, 3)))
        areas = np.bincount(names.ravel(), minlength=n + 1)[1:]
        for k in np.argsort(-areas)[:5]:
            if areas[k] * c * c < 0.5:
                break
            box = names == k + 1
            worst = np.unravel_index(int(np.argmax(np.where(box, gap, -1))), gap.shape)
            done["zones"].append({"kind": name, "area_mm2": round(float(areas[k] * c * c), 1), "max_mm": round(float(gap[worst]), 2), "at": [*place(worst), round(float(now[worst] - s.zero[2]), 2)]})
    real = gone & (ndimage.uniform_filter(gone.astype(np.float32), 3) > 0.3)  # Una celda suelta es ruido del borde.
    if real.any() and done["gouge_max_mm"] > 0.1:
        when, where, depth = events
        limit = least[::2, ::2].T.ravel()[where] - 0.1
        marked = (gone[::2, ::2].T.ravel()[where]) & (depth < limit)
        k = int(np.searchsorted(end, when[np.flatnonzero(marked)[0]])) if marked.any() else 0
        who = np.unique(np.searchsorted(end, when[marked])) if marked.any() else [0]
        warn("gouge", "high", np.minimum(who, len(end) - 1), f"Se come la pieza: le quita hasta {mm(done['gouge_max_mm'])} mm de más.", "Mira esa línea: suele ser el cero, el largo o el diámetro de la herramienta, o una profundidad mal puesta.")
        out[-1]["at"] = [round(float(v), 2) for v in points[min(k, len(end) - 1) + 1] - s.zero]
    base = float(s.part[:, :, 2].min())
    around = ~has & ~ndimage.binary_dilation(has, iterations=2)
    done["around_mm3"] = round(float(np.maximum(now[around] - base, 0).sum() * c * c), 1)  # Puede quitarse desde otra cara o con otro corte: no se da por error.
    if (hidden := aside(s.part)) > 0:
        done["unreachable_mm3"] = round(hidden, 1)
        out.append({"code": "unreachable", "level": "medium", "message": f"A la pieza le faltan unos {hidden:.0f} mm³ que no se ven ni desde arriba ni desde abajo: ranuras o taladros de lado. No cuentan en lo que queda por quitar.",
                    "fix": "Hazlos con otra puesta, con la pieza de lado: otro programa con `side`.", "line": int(lines[0]), "count": 1, "time_s": 0.0, "at": None})
    removed = float(volume.sum())
    if removed < 1:
        out.append({"code": "nothing", "level": "high", "message": "No llega a cortar nada.", "fix": "El cero del programa no coincide con el del bloque: revisa `zero`.", "line": int(lines[0]), "count": 1, "time_s": 0.0, "at": None})
    whole = float(s.size[0] * s.size[1] * s.size[2])
    report = {
        "time_s": round(float(end[-1]), 1), "cutting_s": round(float(seconds[(kinds == CUT)].sum()), 1), "rapid_s": round(float(seconds[kinds == RAPID].sum()), 1), "tool_changes": p.changes,
        "removed_mm3": round(removed, 1), "removed_percent": round(100 * removed / whole, 1), "power_W": None if power is None else round(power), "tools": per_tool, "match": done,
        "bounds": {"low": [round(float(v), 2) for v in low - s.zero], "high": [round(float(v), 2) for v in high - s.zero]}, "resolution_mm": round(c, 3), "moves": len(m), "lines": p.lines, "stops": p.stops,
        "warnings": sorted(out, key=lambda w: (w["level"] != "high", w["time_s"])),
    }
    return report, verdict
