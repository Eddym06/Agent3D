"""La impresora siguiendo el archivo: cuándo pasa cada cosa, a qué velocidad de verdad y contra qué podría chocar.

Lee los límites que el laminador escribe en el propio G-code y planifica como el firmware: aceleración, frenada y paso por las esquinas.
La máquina es genérica, con las medidas que declara su perfil. No simula temperatura, adherencia ni vibraciones.
"""

from __future__ import annotations

import json
import math
import re
import struct
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

import numpy as np
from scipy import ndimage

from . import gcode

TRAVEL = len(gcode.TYPES)  # Tipo de los movimientos sin material.
CELL = 0.4  # mm, cuadrícula para saber qué hay debajo
COARSE = 10  # celdas por cada una de la cuadrícula gruesa, la del cabezal
GAP = 0.4  # mm de hueco que se da por apoyado: entre el soporte y la pieza siempre se deja uno
BRIDGE = 40.0  # mm que una línea recta cruza sujeta por las dos puntas
HANG = 4.0  # mm que se puede alejar una línea de lo último que la sujeta
# Sus perfiles no dicen la estructura, y la cama baja en vez de ir y venir.
COREXY = ("Creality K1", "Creality K2", "Prusa CORE One", "Voron 2.4", "Voron Trident", "RatRig V-Core")
_CONFIG = re.compile(r"^; (\w+) = (.*)$", re.MULTILINE)


@dataclass
class Machine:
    """Lo que el archivo dice de la impresora. `assumed` son los datos que faltaban."""

    name: str = ""
    structure: str = "i3"  # i3: la cama va y viene; corexy: la cama baja
    area: list[tuple[float, float]] = field(default_factory=lambda: [(0, 0), (256, 0), (256, 256), (0, 256)])
    exclude: list[tuple[float, float]] = field(default_factory=list)
    height: float = 256
    speed: tuple[float, float, float, float] = (500, 500, 20, 30)
    accel: tuple[float, float, float, float] = (5000, 5000, 1000, 5000)
    jerk: tuple[float, float, float] = (9, 9, 3)
    radius: float = 60  # del cabezal alrededor de la boquilla
    nozzle: float = 4  # alto de la boquilla: por encima empieza el cabezal
    rod: float = 35  # de la punta de la boquilla a la barra por la que corre
    rod_reach: float = 40
    flow: float = 0  # mm³/s que admite el filamento; 0 = no consta
    filament: float = 1.75
    assumed: list[str] = field(default_factory=list)

    @classmethod
    def read(cls, text: str) -> Machine:
        raw = dict(_CONFIG.findall(text))
        m = cls(name=raw.get("printer_model", ""))

        def number(key: str, now: float) -> float:
            found = re.match(r"\s*([\d.]+)", raw.get(key, ""))
            if found is None or float(found[1]) <= 0:
                m.assumed.append(key)
                return now
            return float(found[1])

        def corners(key: str) -> list[tuple[float, float]]:
            pairs = [p.split("x") for p in raw.get(key, "").split(",") if "x" in p]
            return [(float(a), float(b)) for a, b in pairs]

        structure = raw.get("printer_structure", "") or ("corexy" if m.name.startswith(COREXY) else "")
        m.structure = {"corexy": "corexy", "hbot": "corexy", "i3": "i3"}.get(structure, "i3")
        if structure not in ("corexy", "hbot", "i3"):
            m.assumed.append("printer_structure")
        area = corners("printable_area")
        if len(area) >= 3:
            m.area = area
        else:
            m.assumed.append("printable_area")
        exclude = corners("bed_exclude_area")
        m.exclude = exclude if len(exclude) >= 3 else []
        m.height = number("printable_height", m.height)
        m.speed = tuple(number(f"machine_max_speed_{a}", v) for a, v in zip("xyze", m.speed, strict=True))  # type: ignore[assignment]
        m.accel = tuple(number(f"machine_max_acceleration_{a}", v) for a, v in zip("xyze", m.accel, strict=True))  # type: ignore[assignment]
        m.jerk = tuple(number(f"machine_max_jerk_{a}", v) for a, v in zip("xyz", m.jerk, strict=True))  # type: ignore[assignment]
        m.radius, m.nozzle = number("extruder_clearance_radius", m.radius), number("nozzle_height", m.nozzle)
        m.rod, m.rod_reach = number("extruder_clearance_height_to_rod", m.rod), number("extruder_clearance_dist_to_rod", m.rod_reach)
        m.flow, m.filament = number("filament_max_volumetric_speed", 0), number("filament_diameter", m.filament)
        return m

    def about(self) -> dict[str, Any]:
        xs, ys = [p[0] for p in self.area], [p[1] for p in self.area]
        return {"name": self.name, "structure": self.structure, "bed": [max(xs) - min(xs), max(ys) - min(ys), self.height], "origin": [min(xs), min(ys)],
                "radius": self.radius, "nozzle": self.nozzle, "rod": self.rod, "assumed": self.assumed}


@dataclass
class Motion:
    end: np.ndarray  # (n,) s desde la primera capa
    points: np.ndarray  # (n + 1, 3) por dónde pasa la boquilla
    speed: np.ndarray  # (n,) mm/s de media en cada movimiento
    kinds: np.ndarray  # (n,) índice en gcode.TYPES, o TRAVEL
    drawn: np.ndarray  # (n,) cuántos segmentos del recorrido hay al terminar
    layers: list[tuple[float, float, float]]  # z, inicio y fin en s

    def encode(self) -> bytes:
        n = len(self.end)
        head = json.dumps({"moves": n, "layers": self.layers, "types": [*gcode.TYPES, "travel"]}, separators=(",", ":")).encode()
        head += b" " * (-(12 + len(head)) % 8)
        return b"".join([b"A3DM", struct.pack("<II", 1, len(head)), head, self.end.astype("<f8").tobytes(), self.points.astype("<f4").tobytes(),
                         self.speed.astype("<f4").tobytes(), self.drawn.astype("<u4").tobytes(), self.kinds.astype(np.uint8).tobytes()])

    @classmethod
    def decode(cls, raw: bytes) -> Motion:
        if raw[:4] != b"A3DM":
            raise ValueError("formato")
        size = struct.unpack("<II", raw[4:12])[1]
        head, at = json.loads(raw[12 : 12 + size]), 12 + size
        n = head["moves"]

        def take(kind: str, count: int) -> np.ndarray:
            nonlocal at
            out = np.frombuffer(raw, kind, count, at)
            at += out.nbytes
            return out

        end, points, speed = take("<f8", n), take("<f4", 3 * (n + 1)).reshape(-1, 3), take("<f4", n)
        drawn = take("<u4", n)
        return cls(end, points, speed, take("u1", n), drawn, [tuple(x) for x in head["layers"]])

    def at(self, t: float) -> dict[str, Any]:
        """Qué hace la impresora en ese instante."""
        i = min(int(np.searchsorted(self.end, t, "right")), len(self.end) - 1)
        start = self.end[i - 1] if i else 0.0
        f = min(max((t - start) / max(self.end[i] - start, 1e-9), 0), 1)
        p = self.points[i] + (self.points[i + 1] - self.points[i]) * f
        layer = max((k for k, x in enumerate(self.layers) if x[1] <= t + 1e-6), default=0)
        return {"time_s": round(float(min(t, self.end[-1])), 3), "layer": layer + 1, "layers": len(self.layers), "position": [round(float(v), 2) for v in p],
                "doing": [*gcode.TYPES, "travel"][int(self.kinds[i])], "speed_mm_s": round(float(self.speed[i]), 1)}


def plan(moves: np.ndarray, start: np.ndarray, m: Machine) -> tuple[np.ndarray, np.ndarray]:
    """Segundos y mm/s de cada movimiento. `moves`: x, y, z, material, mm/s pedidos, mm/s², segmentos, tipo, espera, radio."""
    n = len(moves)
    points = np.vstack([start, moves[:, :3]])
    delta = np.diff(points, axis=0)
    length = np.linalg.norm(delta, axis=1)
    moving = length > 1e-6
    unit = np.divide(delta, length[:, None], out=np.zeros_like(delta), where=moving[:, None])
    with np.errstate(divide="ignore"):
        v = np.minimum(moves[:, 4], (np.array(m.speed[:3]) / np.abs(unit)).min(axis=1))
        a = np.minimum(moves[:, 5], (np.array(m.accel[:3]) / np.abs(unit)).min(axis=1))
        # Por una esquina se pasa tan rápido como deje el salto de velocidad de cada eje.
        rest = (np.array(m.jerk) / np.abs(unit)).min(axis=1) / 2  # Arrancar o parar del todo.
        turn = (np.array(m.jerk) / np.abs(unit[1:] - unit[:-1])).min(axis=1)
    # Un arco va seguido, aunque aquí esté en trozos: lo limita la aceleración hacia el centro.
    curve = moves[1:, 9] > 0
    turn = np.where(curve, np.sqrt(a[1:] * moves[1:, 9]), turn)
    v, a = np.maximum(v, 0.01), np.maximum(a, 1.0)
    rest = np.minimum(rest, v)
    corner = np.where(moving[1:] & moving[:-1] & (moves[:-1, 8] == 0), np.minimum(np.minimum(v[1:], v[:-1]), turn), np.minimum(rest[1:], rest[:-1]))
    entry = [float(rest[0]), *corner.tolist(), float(rest[-1])]
    reach = (2 * a * length).tolist()
    for i in range(n - 1, -1, -1):  # Frenar a tiempo…
        if (top := math.sqrt(entry[i + 1] ** 2 + reach[i])) < entry[i]:
            entry[i] = top
    for i in range(n):  # …y acelerar lo que dé el tramo.
        if (top := math.sqrt(entry[i] ** 2 + reach[i])) < entry[i + 1]:
            entry[i + 1] = top
    e = np.array(entry)
    v0, v1 = np.minimum(e[:-1], v), np.minimum(e[1:], v)
    peak = np.minimum(v, np.sqrt((2 * a * length + v0**2 + v1**2) / 2))
    peak = np.maximum(peak, np.maximum(v0, v1))
    cruise = np.maximum(length - (2 * peak**2 - v0**2 - v1**2) / (2 * a), 0)
    seconds = (2 * peak - v0 - v1) / a + cruise / peak
    # Sin moverse: recoger o devolver filamento.
    pull, ve, ae = np.abs(moves[:, 3]), np.clip(moves[:, 4], 0.01, m.speed[3]), m.accel[3]
    seconds = np.where(moving, seconds, np.where(pull > ve**2 / ae, pull / ve + ve / ae, 2 * np.sqrt(pull / ae))) + moves[:, 8]
    return seconds, np.where(moving, length / np.maximum(seconds - moves[:, 8], 1e-9), 0)


def follow(text: str, progress: Callable[[float, str], None]) -> tuple[Machine, Motion, dict[str, Any]]:
    m = Machine.read(text)
    record = gcode.Record(accel=m.accel[0])
    path = gcode.parse(text, lambda f: progress(0.45 * f, "Leyendo los movimientos"), record)
    moves = np.array(record.moves, float).reshape(-1, 10)
    prints = np.flatnonzero(moves[:, 7] != TRAVEL) if len(moves) else []
    if not len(prints):
        raise ValueError("sin material")
    if record.jerk:
        m.jerk = tuple(record.jerk.get(a, j) for a, j in zip("XYZ", m.jerk, strict=True))  # type: ignore[assignment]
    first = 0 if record.began else int(prints[0])
    start = np.array(record.start) if first == 0 else moves[first - 1, :3]
    moves = moves[first : prints[-1] + 1]  # Lo de antes y después es la rutina de la máquina: calentar, limpiar, retirarse.
    progress(0.5, "Calculando velocidades")
    seconds, speed = plan(moves, start, m)
    end, points, drawn, kinds = np.cumsum(seconds), np.vstack([start, moves[:, :3]]), moves[:, 6].astype(np.int64), moves[:, 7].astype(np.uint8)
    begins = np.searchsorted(drawn, [s for _, s, _ in path.layers], "right")  # El movimiento que dibuja el primer segmento de cada capa.
    begins = np.minimum(begins, len(moves) - 1)
    times = [0.0, *(float(end[b - 1]) if b else 0.0 for b in begins[1:]), float(end[-1])]
    layers = [(z, round(times[i], 3), round(times[i + 1], 3)) for i, (z, _, _) in enumerate(path.layers)]
    motion = Motion(end, points, speed, kinds, drawn, layers)
    progress(0.6, "Buscando choques")
    warnings = inspect(m, motion, moves, seconds, path, begins, lambda f: progress(0.6 + 0.38 * f, "Buscando choques"))
    share = {name: round(float(seconds[kinds == k].sum()), 1) for k, name in enumerate([*gcode.TYPES, "travel"]) if (kinds == k).any()}
    prints_fast = speed[(kinds != TRAVEL) & (seconds > 0.02)]
    stated = re.search(r"model printing time: ([^;\n]+)", text)
    return m, motion, {
        "time_s": round(float(end[-1]), 1), "slicer_time_s": gcode._seconds(stated[1]) if stated else None, "time_by": share, "layers": len(layers), "moves": len(moves),
        "print_speed_mm_s": {"typical": round(float(np.median(prints_fast)), 1), "max": round(float(prints_fast.max()), 1)} if len(prints_fast) else None, "warnings": warnings,
    }


# --- Avisos -------------------------------------------------------------------------------------


def _inside(area: list[tuple[float, float]], x: np.ndarray, y: np.ndarray) -> np.ndarray:
    """Dentro de un polígono, con el borde contado como dentro."""
    inside, edge = np.zeros(len(x), bool), np.zeros(len(x), bool)
    for (x0, y0), (x1, y1) in zip(area, area[1:] + area[:1], strict=True):
        side = math.hypot(x1 - x0, y1 - y0) or 1
        along = ((x - x0) * (x1 - x0) + (y - y0) * (y1 - y0)) / side
        edge |= (np.abs((x - x0) * (y1 - y0) - (y - y0) * (x1 - x0)) / side < 0.02) & (along > -0.02) & (along < side + 0.02)
        if y0 != y1:
            inside ^= ((y0 > y) != (y1 > y)) & (x < (x1 - x0) * (y - y0) / (y1 - y0) + x0)
    return inside | edge


def _samples(a: np.ndarray, b: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Puntos cada tres cuartos de celda a lo largo de cada tramo, y de qué tramo es cada uno."""
    count = np.ceil(np.linalg.norm(b[:, :2] - a[:, :2], axis=1) / (CELL * 0.75)).astype(int) + 1
    owner = np.repeat(np.arange(len(a)), count)
    step = np.arange(count.sum()) - np.repeat(np.cumsum(count) - count, count)
    return a[owner] + (b - a)[owner] * (step / np.maximum(count[owner] - 1, 1))[:, None], owner


def _bridged(a: np.ndarray, b: np.ndarray, p: np.ndarray, owner: np.ndarray, free: np.ndarray) -> np.ndarray:
    """De los puntos sin nada debajo, los que van en una línea recta con las dos puntas apoyadas y sin cruzar de más."""
    way = (b - a)[:, :2]
    long = np.linalg.norm(way, axis=1)
    way = way / np.maximum(long, 1e-9)[:, None]
    on = np.zeros(len(a), bool)  # La línea sigue recta desde la anterior
    on[1:] = (np.linalg.norm((a[1:] - b[:-1])[:, :2], axis=1) < 0.05) & (((way[1:] * way[:-1]).sum(axis=1) > 0.98) | (long[1:] < 0.05))
    line = np.cumsum(~on)[owner]
    edge = np.flatnonzero((np.diff(line) != 0) | (np.diff(free) != 0)) + 1
    start, stop = np.r_[0, edge], np.r_[edge, len(p)]
    good = free[start] & (start > 0) & (stop < len(p))
    s, e = start[good], stop[good]
    held = (line[s - 1] == line[s]) & (line[e] == line[s]) & (np.linalg.norm(p[e, :2] - p[s - 1, :2], axis=1) <= BRIDGE)
    out = np.zeros(len(p) + 1, int)
    np.add.at(out, s[held], 1)
    np.add.at(out, e[held], -1)
    return np.cumsum(out)[:-1] > 0


def inspect(m: Machine, motion: Motion, moves: np.ndarray, seconds: np.ndarray, path: gcode.Toolpath, begins: np.ndarray, progress: Callable[[float], None]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    a, b, prints = motion.points[:-1], motion.points[1:], motion.kinds != TRAVEL

    def warn(code: str, level: str, hits: np.ndarray, message: str, fix: str) -> None:
        i = int(hits[0])
        t = float(motion.end[i])
        out.append({"code": code, "level": level, "message": message, "fix": fix, "count": len(hits), "layer": motion.at(max(t - 1e-6, 0))["layer"], "time_s": round(t, 2),
                    "at": [round(float(v), 2) for v in motion.points[i + 1]]})

    far = prints & (~_inside(m.area, b[:, 0], b[:, 1]) | (b[:, 2] > m.height + 0.01))
    if far.any():
        warn("out_of_bed", "high", np.flatnonzero(far), "Imprime fuera de la zona útil de la impresora.", "Quita o recoloca piezas, o elige una impresora mayor.")
    if m.exclude and (bad := prints & _inside(m.exclude, b[:, 0], b[:, 1])).any():
        warn("bed_zone", "high", np.flatnonzero(bad), "Imprime en una zona de la cama que esta máquina reserva.", "Recoloca las piezas.")
    if m.flow:
        flow = moves[:, 3] * math.pi * m.filament**2 / 4 / np.maximum(seconds, 1e-9)
        if (heavy := prints & (seconds > 0.05) & (flow > m.flow * 1.05)).any():
            warn("flow", "medium", np.flatnonzero(heavy), f"Pide hasta {flow[heavy].max():.0f} mm³/s y el filamento admite {m.flow:.0f}: saldrá con falta de material.",
                 "Baja la velocidad o la altura de capa.")

    # Altura de lo ya impreso, capa a capa.
    lo = np.minimum(motion.points[:, :2].min(axis=0), 0) - 1
    size = np.ceil((motion.points[:, :2].max(axis=0) + 1 - lo) / CELL / COARSE).astype(int) * COARSE + COARSE
    if size.prod() > 4e7:
        return out  # Coordenadas disparatadas: ya se avisó de que se sale.
    height = np.full(tuple(size), -1.0, np.float32)
    top = 0.0
    hits: dict[str, list[int]] = {"nozzle_hits": [], "head_hits": [], "rod_hits": [], "in_air": [], "sagging": []}
    hanging, furthest = 0.0, 0.0  # mm² y mm de lo que cuelga
    bounds = [0, *(int(x) for x in begins[1:]), len(moves)]
    reach = max(1, round(m.radius / (CELL * COARSE)))
    yy, xx = np.ogrid[-reach : reach + 1, -reach : reach + 1]
    disc = xx**2 + yy**2 <= reach**2
    for k, (i0, i1) in enumerate(zip(bounds, bounds[1:], strict=False)):
        if k % 10 == 0:
            progress(k / len(bounds))
        if i1 <= i0:
            continue
        # Solo hay con qué chocar si la boquilla va más baja que lo más alto impreso (piezas una a una, o un archivo raro).
        low = np.flatnonzero(np.minimum(a[i0:i1, 2], b[i0:i1, 2]) < top - 0.05) + i0
        if len(low):
            p, owner = _samples(a[low], b[low])
            c = ((p[:, :2] - lo) / CELL).astype(int)
            hits["nozzle_hits"] += np.unique(low[owner[height[c[:, 0], c[:, 1]] > p[:, 2] + 0.05]]).tolist()
            rough = height.reshape(size[0] // COARSE, COARSE, size[1] // COARSE, COARSE).max(axis=(1, 3))
            around = ndimage.maximum_filter(rough, footprint=disc, mode="constant", cval=-1)
            g = c // COARSE
            hits["head_hits"] += np.unique(low[owner[around[g[:, 0], g[:, 1]] > p[:, 2] + m.nozzle]]).tolist()
            rows = ndimage.maximum_filter1d(rough.max(axis=0), 2 * max(1, round(m.rod_reach / (CELL * COARSE))) + 1, mode="constant", cval=-1)
            hits["rod_hits"] += np.unique(low[owner[rows[g[:, 1]] > p[:, 2] + m.rod]]).tolist()
        mine = np.flatnonzero(prints[i0:i1]) + i0
        if not len(mine):
            continue
        p, owner = _samples(a[mine], b[mine])
        c = ((p[:, :2] - lo) / CELL).astype(int)
        z = float(np.median(b[mine, 2]))
        thick = float(np.median(path.segments[np.maximum(motion.drawn[mine] - 1, 0), 7]))
        # Trozos sueltos de esta capa que no tocan nada debajo.
        if z - thick > GAP:
            c0, c1 = c.min(axis=0) - 1, c.max(axis=0) + 2
            here = np.zeros(tuple(c1 - c0), bool)
            here[c[:, 0] - c0[0], c[:, 1] - c0[1]] = True
            names, count = ndimage.label(here, np.ones((3, 3)))
            below = ndimage.binary_dilation(height[c0[0] : c1[0], c0[1] : c1[1]] >= z - thick - GAP, np.ones((3, 3)))
            held = np.zeros(count + 1, bool)
            held[np.unique(names[below])] = True
            held |= np.bincount(names.ravel(), minlength=count + 1) < 4  # Una gota suelta no es una isla.
            g = c - c0
            loose = ~held[names[g[:, 0], g[:, 1]]]
            hits["in_air"] += np.unique(mine[owner[loose]]).tolist()
            # Y lo que sí toca algo, pero se aleja demasiado de ello.
            free = ~below[g[:, 0], g[:, 1]]
            if (free & ~loose).any():
                carried = _bridged(a[mine], b[mine], p, owner, free)
                below[g[carried, 0], g[carried, 1]] = True
                away = ndimage.distance_transform_edt(~below)[g[:, 0], g[:, 1]] * CELL
                if (far_ := free & ~carried & ~loose & (away > HANG)).any():
                    hits["sagging"] += np.unique(mine[owner[far_]]).tolist()
                    hanging += len(np.unique(g[far_], axis=0)) * CELL**2
                    furthest = max(furthest, float(away[far_].max()))
        np.maximum.at(height, (c[:, 0], c[:, 1]), p[:, 2].astype(np.float32))
        top = max(top, float(p[:, 2].max()))
    texts = {
        "nozzle_hits": ("high", "La boquilla atraviesa algo ya impreso.", "No lo imprimas así: vuelve a laminar y, si lo editaste a mano, revisa los desplazamientos."),
        "head_hits": ("high", "El cabezal puede chocar con una pieza ya impresa, más alta que la boquilla.", "Separa más las piezas, imprime primero la más baja o imprímelas todas a la vez."),
        "rod_hits": ("high", "La barra por la que corre el cabezal puede chocar con una pieza ya impresa.", "Imprime primero la más baja, o todas a la vez."),
        "in_air": ("high", "Empieza un trozo en el aire, sin nada debajo.", "Activa los soportes o cambia la postura."),
    }
    if hanging > 10:  # Menos de eso es el borde de un detalle
        texts["sagging"] = ("high", f"Imprime {hanging / 100:.1f} cm² en voladizo sin nada debajo, hasta {furthest:.0f} mm más allá de lo que lo sujeta: se caerá.".replace(".", ",", 1),
                            "Activa los soportes, cambia la postura o ponle un chaflán de 45°.")
    for code, (level, message, fix) in texts.items():
        if hits[code]:
            warn(code, level, np.array(sorted(set(hits[code]))), message, fix)
    return sorted(out, key=lambda w: (w["level"] != "high", w["time_s"]))
