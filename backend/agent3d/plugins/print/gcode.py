"""Lector de G-code de OrcaSlicer, Bambu Studio y PrusaSlicer."""

from __future__ import annotations

import itertools
import json
import math
import re
import struct
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

import numpy as np

TYPES = ["other", "outer_wall", "inner_wall", "overhang", "infill", "solid_infill", "top", "bottom", "bridge", "support", "skirt"]
_NAMES = [
    ("overhang", "overhang"), ("bridge", "bridge"), ("support", "support"), ("outer wall", "outer_wall"), ("external perimeter", "outer_wall"),
    ("inner wall", "inner_wall"), ("perimeter", "inner_wall"), ("top s", "top"), ("bottom s", "bottom"), ("internal solid", "solid_infill"),
    ("solid infill", "solid_infill"), ("gap", "solid_infill"), ("infill", "infill"), ("skirt", "skirt"), ("brim", "skirt"), ("prime", "skirt"),
]
_WORD = re.compile(r"([A-Z])([-+]?\d*\.?\d+)")
MAX_SEGMENTS = 6_000_000


def _type(name: str) -> int:
    low = name.strip().lower()
    return next((TYPES.index(v) for k, v in _NAMES if k in low), 0)


def _seconds(text: str) -> float:
    return sum(float(n) * {"d": 86400, "h": 3600, "m": 60, "s": 1}[u] for n, u in re.findall(r"([\d.]+)\s*([dhms])", text))


@dataclass
class Toolpath:
    segments: np.ndarray  # (n, 8) float32: inicio xyz, fin xyz, ancho, alto
    kinds: np.ndarray  # (n,) uint8, índice en TYPES
    layers: list[tuple[float, int, int]]  # z, primer segmento, cantidad
    info: dict[str, Any] = field(default_factory=dict)

    def encode(self) -> bytes:
        head = json.dumps({"segments": len(self.segments), "layers": self.layers, "types": TYPES, **self.info},
                          separators=(",", ":")).encode()
        head += b" " * (-len(head) % 4)
        return b"".join([b"A3DG", struct.pack("<II", 1, len(head)), head, self.segments.astype("<f4").tobytes(), self.kinds.tobytes()])


@dataclass
class Record:
    """Todos los movimientos desde la primera capa, también los que no dejan material. Lo rellena `parse` si se le pasa."""

    accel: float = 5000
    travel_accel: float | None = None
    feed: float = 50
    jerk: dict[str, float] = field(default_factory=dict)
    start: tuple[float, float, float] = (0, 0, 0)
    began: bool = False
    # x, y, z, material, mm/s pedidos, mm/s², segmentos dibujados al acabar, tipo (len(TYPES) = sin material), espera en s, radio si sigue dentro del mismo arco
    moves: list[tuple[float, ...]] = field(default_factory=list)

    def other(self, cmd: str, code: str, at: tuple[float, float, float], drawn: int) -> None:
        w = {k: float(v) for k, v in _WORD.findall(code[len(cmd):])}
        if cmd == "M204":
            self.accel = w.get("P", w.get("S", self.accel)) or self.accel
            self.travel_accel = w.get("T", w.get("S", self.travel_accel))
        elif cmd == "M205":
            self.jerk = {**self.jerk, **{k: v for k, v in w.items() if k in "XYZ" and v > 0}}
        elif (wait := w.get("S", 0) + w.get("P", 0) / 1000) > 0:
            self.moves.append((*at, 0, self.feed, self.accel, drawn, len(TYPES), wait, 0))


def parse(text: str, progress: Callable[[float], None] | None = None, record: Record | None = None) -> Toolpath:
    x = y = z = e = 0.0
    absolute, absolute_e = True, True
    width, height, kind = 0.42, 0.2, 0
    segs: list[tuple[float, ...]] = []
    kinds = bytearray()
    layers: list[tuple[float, int]] = []
    info: dict[str, Any] = {"time_s": None, "filament_g": None, "filament_mm": None}
    fil_e = 0.0
    held = 0.0  # mm de hilo recogidos ahora mismo
    hops: list[tuple[float, ...]] = []  # x, y, x, y, z, segmentos dibujados, recogido
    marked = False
    pending = False  # Llegó un cambio de capa; empieza de verdad con la siguiente extrusión
    lines = text.splitlines()
    for i, line in enumerate(lines):
        if i % 50_000 == 0 and progress:
            progress(i / max(len(lines), 1))
        if line.startswith(";"):
            low = line[1:].strip()
            key, _, value = low.partition(":")
            key = key.strip().upper()
            if key in ("TYPE", "FEATURE"):
                kind = _type(value)
            elif key in ("WIDTH", "LINE_WIDTH"):
                width = _number(value, width)
            elif key in ("HEIGHT", "LAYER_HEIGHT"):
                height = _number(value, height)
            elif key in ("LAYER_CHANGE", "CHANGE_LAYER"):
                pending = True
                if not marked:  # Lo anterior es la purga: no cuenta como capa.
                    marked = True
                    layers.clear()
                    if record:
                        record.moves.clear()
                        record.start, record.began = (x, y, z), True
            elif "estimated" in low and "time" in low:
                part = low.split("total estimated time")[-1] if "total estimated time" in low else low.split("=")[-1]
                if "silent" not in low and (s := _seconds(part)) and "first layer" not in low:
                    info["time_s"] = s
            elif "filament used [g]" in low or "filament weight [g]" in low:
                info["filament_g"] = _sum(low, info["filament_g"])
            elif "filament used [mm]" in low or "filament length [mm]" in low:
                info["filament_mm"] = _sum(low, info["filament_mm"])
            continue
        code = line.split(";", 1)[0].strip().upper()
        if not code:
            continue
        cmd = code.split(" ", 1)[0]
        if cmd in ("G0", "G1", "G2", "G3"):
            w = {k: float(v) for k, v in _WORD.findall(code[len(cmd):])}
            nx, ny, nz = ((w.get("X", x), w.get("Y", y), w.get("Z", z)) if absolute
                          else (x + w.get("X", 0), y + w.get("Y", 0), z + w.get("Z", 0)))
            de = 0.0
            if "E" in w:
                de = w["E"] - e if absolute_e else w["E"]
                e = w["E"] if absolute_e else e + w["E"]
            fil_e += de
            held = max(held - de, 0.0)
            if de <= 0 and (nx != x or ny != y) and segs and math.hypot(nx - x, ny - y) > 1:
                hops.append((x, y, nx, ny, nz, len(segs), held))
            if record and "F" in w:
                record.feed = w["F"] / 60
            lays = de > 0 and (nx != x or ny != y)
            if lays:
                if pending or not layers:
                    layers.append((round(nz, 4), len(segs) if layers else 0))
                    pending = False
                points = _arc(x, y, z, nx, ny, nz, w, cmd == "G2") if cmd in ("G2", "G3") else [(nx, ny, nz)]
                px, py, pz = x, y, z
                r = math.hypot(w.get("I", 0), w.get("J", 0)) if len(points) > 1 else 0
                for k, q in enumerate(points):
                    segs.append((px, py, pz, *q, width, height))
                    kinds.append(kind)
                    if record:
                        record.moves.append((*q, de / len(points), record.feed, record.accel, len(segs), kind, 0, r if k else 0))
                    px, py, pz = q
                if len(segs) > MAX_SEGMENTS:
                    raise ValueError("demasiados movimientos")
            elif record and (de or nx != x or ny != y or nz != z):
                points = _arc(x, y, z, nx, ny, nz, w, cmd == "G2") if cmd in ("G2", "G3") else [(nx, ny, nz)]
                r = math.hypot(w.get("I", 0), w.get("J", 0)) if len(points) > 1 else 0
                for k, q in enumerate(points):
                    record.moves.append((*q, de / len(points), record.feed, record.travel_accel or record.accel, len(segs), len(TYPES), 0, r if k else 0))
            x, y, z = nx, ny, nz
        elif record and cmd in ("M204", "M205", "G4", "M400"):
            record.other(cmd, code, (x, y, z), len(segs))
        elif cmd in ("G10", "G11"):
            held = float(cmd == "G10")
        elif cmd == "G90":
            absolute = True
        elif cmd == "G91":
            absolute = False
        elif cmd == "M82":
            absolute_e = True
        elif cmd == "M83":
            absolute_e = False
        elif cmd == "G92":
            w = {k: float(v) for k, v in _WORD.findall(code[3:])}
            x, y, z, e = w.get("X", x), w.get("Y", y), w.get("Z", z), w.get("E", e)
    segments = np.array(segs, np.float32).reshape(-1, 8)
    ends = [s for _, s in layers[1:]] + [len(segs)] * bool(layers)
    kinds_np = np.frombuffer(bytes(kinds), np.uint8)
    length = np.linalg.norm(segments[:, 3:6] - segments[:, :3], axis=1) * segments[:, 6] * segments[:, 7]
    total = float(length.sum()) or 1
    info["filament_mm"] = info["filament_mm"] or round(fil_e, 1)
    info["share"] = {TYPES[k]: round(float(length[kinds_np == k].sum()) / total, 4) for k in np.unique(kinds_np)}
    info["strings"] = _strings(np.array(hops, float).reshape(-1, 7), segments, kinds_np, [s for _, s in layers], ends)
    return Toolpath(segments, kinds_np, [(z_, s, n - s) for (z_, s), n in zip(layers, ends, strict=True)], info)


def _strings(hops: np.ndarray, segments: np.ndarray, kinds: np.ndarray, starts: list[int], ends: list[int]) -> dict[str, Any]:
    """Viajes por el aire de una pared exterior a otra: ahí nacen los hilos. `loose` = sin recoger el plástico antes. Cuenta viajes, no predice cuánto hilo queda."""
    out: list[tuple[float, bool, int]] = []
    for first, last in zip(starts, ends, strict=True):
        mine = np.flatnonzero((hops[:, 5] > first) & (hops[:, 5] <= last))
        wall = segments[first:last][kinds[first:last] == 1]
        if not len(mine) or not len(wall):
            continue
        a, b = wall[:, :2], wall[:, 3:5] - wall[:, :2]
        for i in mine:
            p, d = hops[i, :2], hops[i, 2:4] - hops[i, :2]
            det = d[0] * b[:, 1] - d[1] * b[:, 0]
            with np.errstate(divide="ignore", invalid="ignore"):
                t = ((a[:, 0] - p[0]) * b[:, 1] - (a[:, 1] - p[1]) * b[:, 0]) / det
                u = ((a[:, 0] - p[0]) * d[1] - (a[:, 1] - p[1]) * d[0]) / det
            hit = np.sort(t[(np.abs(det) > 1e-9) & (t > 1e-3) & (t < 1 - 1e-3) & (u >= 0) & (u < 1)]) * float(np.hypot(*d))
            long = float(np.hypot(*d))
            way, air = d / long, 0.0
            def off(q: np.ndarray, a: np.ndarray = a, b: np.ndarray = b) -> float:  # mm hasta la pared más cercana
                along = np.clip(np.einsum("ij,ij->i", q - a, b) / np.maximum(np.einsum("ij,ij->i", b, b), 1e-12), 0, 1)
                return float(np.linalg.norm(a + b * along[:, None] - q, axis=1).min())

            # Un hilo va de pared a pared: un extremo suelto (la limpieza, el borde de la cama) no cuenta, ni rozar la propia pared.
            ends_on = [off(q) < 0.6 for q in (p, p + d)]
            for near, far in itertools.pairwise([*([0.0] if ends_on[0] else []), *hit, *([long] if ends_on[1] else [])]):  # En el aire solo si el punto medio queda fuera de todas las paredes
                q = p + way * (near + far) / 2
                right = ((a[:, 1] > q[1]) != (a[:, 1] + b[:, 1] > q[1])) & (q[0] < a[:, 0] + b[:, 0] * (q[1] - a[:, 1]) / np.where(b[:, 1] == 0, 1e-12, b[:, 1]))
                if far - near > air and not int(right.sum()) % 2 and off(q) > 0.45:
                    air = float(far - near)
            if air > 1:
                out.append((air, bool(hops[i, 6] < 0.05), int(i)))
    out.sort(reverse=True)
    return {"count": len(out), "loose": sum(x[1] for x in out), "air_mm": round(sum(x[0] for x in out), 1),
            "worst": [{"air_mm": round(x[0], 1), "from": [round(float(v), 1) for v in hops[x[2], [0, 1, 4]]], "to": [round(float(v), 1) for v in hops[x[2], [2, 3, 4]]], "loose": x[1]} for x in out[:3]]}


def _number(text: str, default: float) -> float:
    m = re.search(r"[-+]?\d*\.?\d+", text)
    return float(m.group()) if m else default


def _sum(line: str, current: float | None) -> float | None:
    values = re.findall(r"\d+\.?\d*", re.split(r"[=:]", line)[-1])
    return round(sum(map(float, values)), 2) if values else current


def _arc(x: float, y: float, z: float, nx: float, ny: float, nz: float, w: dict[str, float], clockwise: bool) -> list[tuple[float, float, float]]:
    cx, cy = x + w.get("I", 0), y + w.get("J", 0)
    r = math.hypot(x - cx, y - cy)
    if r < 1e-6 or not ("I" in w or "J" in w):
        return [(nx, ny, nz)]
    a0, a1 = math.atan2(y - cy, x - cx), math.atan2(ny - cy, nx - cx)
    sweep = (a0 - a1 if clockwise else a1 - a0) % (2 * math.pi) or 2 * math.pi
    n = max(1, min(180, math.ceil(sweep / (2 * math.acos(max(-1.0, 1 - min(0.02 / r, 1)))))))
    sign = -1 if clockwise else 1
    out = [(cx + r * math.cos(a0 + sign * sweep * k / n), cy + r * math.sin(a0 + sign * sweep * k / n), z + (nz - z) * k / n) for k in range(1, n)]
    return [*out, (nx, ny, nz)]
