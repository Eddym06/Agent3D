"""Lo que aguantan las pistas de una placa: resistencia de cada red, caída de tensión, calor según IPC-2221 y avisos.

Es un borrador: mide cobre con pistas como líneas, pads ideales y zonas en una malla cuadrada. No mira antenas,
interferencias, impedancia ni señales rápidas, y no sustituye la revisión de la regla de diseño del fabricante.
"""

from __future__ import annotations

import ctypes
import math
import os
from bisect import bisect_left
from pathlib import Path
from typing import Any

import numpy as np
from pydantic import Field
from scipy.sparse import coo_matrix
from scipy.sparse.linalg import splu

from ...core.bus import Context, Params, command
from ...core.errors import A3DError
from .net import Circuit
from .schema import load

# Constantes del cobre y de IPC-2221. No se ha leído la norma aquí: son las constantes conocidas y van marcadas como supuestas.
RHO20 = 1.724e-5  # Ω·mm a 20 °C (1,724e-8 Ω·m)
ALPHA_CU = 0.00393  # 1/°C
OZ_MM = 0.035  # mm de cobre por onza (35 µm)
PLATING_MM = 0.025  # mm de baño en el barril de una vía, supuesto
IPC_K = {"external": 0.048, "internal": 0.024}
MIL_MM = 0.0254
IPC_ASSUMED = True
TARGET_ZONE_CELLS = 20
MAX_ZONE_CELLS = 25_000
MIN_WIDTH_MM = 0.25  # ancho mínimo orientativo cuando no hay corriente con la que calcularlo
EPS = 1e-6

LIMITATIONS = [
    "No mira antenas.",
    "No mira interferencias electromagnéticas.",
    "No mira impedancia.",
    "No mira señales rápidas ni integridad de señal.",
]
NOTE = "Borrador: calcula con pistas como líneas, pads ideales, zonas en malla cuadrada y constantes de IPC-2221 supuestas. No es una certificación."


def thickness_mm(copper_oz: float = 1.0) -> float:
    return float(copper_oz) * OZ_MM


def rho_at(temperature_C: float = 20.0) -> float:
    """Resistividad del cobre a la temperatura pedida, Ω·mm."""
    return RHO20 * (1.0 + ALPHA_CU * (float(temperature_C) - 20.0))


def sheet_resistance(temperature_C: float = 20.0, copper_oz: float = 1.0) -> float:
    """Resistencia de un cuadrado de cobre, Ω/□."""
    return rho_at(temperature_C) / thickness_mm(copper_oz)


def track_resistance(length_mm: float, width_mm: float, copper_oz: float = 1.0, temperature_C: float = 20.0) -> float:
    if width_mm <= 0 or length_mm < 0:
        raise A3DError("copper_invalid", "Una pista necesita ancho y largo positivos.", status=422,
                       hint="Revisa el ancho de la pista en KiCad.")
    return rho_at(temperature_C) * length_mm / (width_mm * thickness_mm(copper_oz))


def ipc_rise(current_A: float, width_mm: float, copper_oz: float = 1.0, internal: bool = False, thickness_override_mm: float | None = None) -> float:
    """Subida de temperatura de una pista, °C, con IPC-2221: I = k · ΔT^0.44 · A^0.725 (A en mil²)."""
    current = abs(float(current_A))
    if current <= 0 or width_mm <= 0:
        return 0.0
    thickness = thickness_override_mm if thickness_override_mm is not None else thickness_mm(copper_oz)
    area = (width_mm / MIL_MM) * (thickness / MIL_MM)
    k = IPC_K["internal" if internal else "external"]
    return (current / (k * area**0.725)) ** (1.0 / 0.44)


def ipc_current(width_mm: float, rise_C: float = 20.0, copper_oz: float = 1.0, internal: bool = False,
                thickness_override_mm: float | None = None) -> float:
    """Corriente que produce esa subida, A."""
    if width_mm <= 0 or rise_C <= 0:
        return 0.0
    thickness = thickness_override_mm if thickness_override_mm is not None else thickness_mm(copper_oz)
    area = (width_mm / MIL_MM) * (thickness / MIL_MM)
    k = IPC_K["internal" if internal else "external"]
    return k * rise_C**0.44 * area**0.725


def ipc_width(current_A: float, rise_C: float = 20.0, copper_oz: float = 1.0, internal: bool = False,
              thickness_override_mm: float | None = None) -> float:
    """Ancho que hace falta para que la pista no pase de esa subida, mm."""
    current = abs(float(current_A))
    if current <= 0 or rise_C <= 0:
        return 0.0
    thickness = thickness_override_mm if thickness_override_mm is not None else thickness_mm(copper_oz)
    k = IPC_K["internal" if internal else "external"]
    area = (current / (k * rise_C**0.44)) ** (1.0 / 0.725)
    return area * (MIL_MM * MIL_MM) / thickness


def via_area_mm2(drill_mm: float, plating_mm: float = PLATING_MM) -> float:
    if drill_mm <= 0:
        raise A3DError("copper_invalid", "Una vía necesita un taladro positivo.", status=422, hint="Revisa el taladro de la vía en KiCad.")
    return math.pi * drill_mm * plating_mm


def via_resistance(drill_mm: float, length_mm: float, temperature_C: float = 20.0, plating_mm: float = PLATING_MM) -> float:
    return rho_at(temperature_C) * length_mm / via_area_mm2(drill_mm, plating_mm)


def via_heat(current_A: float, drill_mm: float, plating_mm: float = PLATING_MM, internal: bool = True) -> float:
    """Subida de la pared de la vía con la misma fórmula de IPC-2221, área del barril desplegada en mil²."""
    current = abs(float(current_A))
    if current <= 0:
        return 0.0
    area = via_area_mm2(drill_mm, plating_mm) / (MIL_MM * MIL_MM)
    k = IPC_K["internal" if internal else "external"]
    return (current / (k * area**0.725)) ** (1.0 / 0.44)


def via_drill_needed(current_A: float, rise_C: float = 20.0, plating_mm: float = PLATING_MM, internal: bool = True) -> float:
    current = abs(float(current_A))
    if current <= 0 or rise_C <= 0:
        return 0.0
    k = IPC_K["internal" if internal else "external"]
    area_mil2 = (current / (k * rise_C**0.44)) ** (1.0 / 0.725)
    area_mm2 = area_mil2 * MIL_MM * MIL_MM
    return area_mm2 / (math.pi * plating_mm)


# --- Geometría -------------------------------------------------------------------------------------

def _rot(dx: float, dy: float, angle_deg: float) -> tuple[float, float]:
    a = math.radians(angle_deg)
    c, s = math.cos(a), math.sin(a)
    return dx * c + dy * s, dx * s - dy * c


def _inv_rot(lx: float, ly: float, angle_deg: float) -> tuple[float, float]:
    a = math.radians(angle_deg)
    c, s = math.cos(a), math.sin(a)
    return lx * c + ly * s, lx * s - ly * c


def _pad_local(pad: dict[str, Any], x: float, y: float) -> tuple[float, float]:
    return _rot(x - pad["x"], y - pad["y"], float(pad.get("angle") or 0.0))


def _pad_is_circle(pad: dict[str, Any]) -> bool:
    return str(pad.get("shape") or "").lower() in ("circle", "oval") and abs(pad["size"][0] - pad["size"][1]) < 1e-9


def _pad_radius(pad: dict[str, Any]) -> float:
    return max(float(pad["size"][0]), float(pad["size"][1])) / 2.0


def _point_pad_distance(pad: dict[str, Any], x: float, y: float) -> float:
    lx, ly = _pad_local(pad, x, y)
    if _pad_is_circle(pad):
        return max(0.0, math.hypot(lx, ly) - float(pad["size"][0]) / 2.0)
    sx, sy = float(pad["size"][0]) / 2.0, float(pad["size"][1]) / 2.0
    dx, dy = max(abs(lx) - sx, 0.0), max(abs(ly) - sy, 0.0)
    return math.hypot(dx, dy)


def _pad_inside(pad: dict[str, Any], x: float, y: float, margin: float = 0.0) -> bool:
    return _point_pad_distance(pad, x, y) <= margin + EPS


def _pad_bbox(pad: dict[str, Any]) -> tuple[float, float, float, float]:
    if _pad_is_circle(pad):
        r = float(pad["size"][0]) / 2.0
        return pad["x"] - r, pad["y"] - r, pad["x"] + r, pad["y"] + r
    sx, sy = float(pad["size"][0]) / 2.0, float(pad["size"][1]) / 2.0
    xs, ys = [], []
    for lx, ly in ((-sx, -sy), (sx, -sy), (sx, sy), (-sx, sy)):
        dx, dy = _inv_rot(lx, ly, float(pad.get("angle") or 0.0))
        xs.append(pad["x"] + dx)
        ys.append(pad["y"] + dy)
    return min(xs), min(ys), max(xs), max(ys)


def _pad_contact_points(pad: dict[str, Any]) -> list[tuple[float, float]]:
    if _pad_is_circle(pad):
        return [(pad["x"], pad["y"])]
    sx, sy = float(pad["size"][0]) / 2.0, float(pad["size"][1]) / 2.0
    out = []
    for lx, ly in ((-sx, -sy), (sx, -sy), (sx, sy), (-sx, sy)):
        dx, dy = _inv_rot(lx, ly, float(pad.get("angle") or 0.0))
        out.append((pad["x"] + dx, pad["y"] + dy))
    return out


def _bbox_of(points: list[tuple[float, float]]) -> tuple[float, float, float, float]:
    return min(x for x, _ in points), min(y for _, y in points), max(x for x, _ in points), max(y for _, y in points)


def _boxes_touch(a: tuple[float, float, float, float], b: tuple[float, float, float, float], margin: float = 0.0) -> bool:
    return not (a[2] + margin < b[0] or b[2] + margin < a[0] or a[3] + margin < b[1] or b[3] + margin < a[1])


def _closest_on_segment(a: tuple[float, float], b: tuple[float, float], p: tuple[float, float]) -> tuple[float, tuple[float, float]]:
    vx, vy = b[0] - a[0], b[1] - a[1]
    d2 = vx * vx + vy * vy
    if d2 <= 1e-18:
        return math.hypot(p[0] - a[0], p[1] - a[1]), a
    t = max(0.0, min(1.0, ((p[0] - a[0]) * vx + (p[1] - a[1]) * vy) / d2))
    q = (a[0] + t * vx, a[1] + t * vy)
    return math.hypot(p[0] - q[0], p[1] - q[1]), q


def _segments_cross(a: tuple[float, float], b: tuple[float, float], c: tuple[float, float], d: tuple[float, float]) -> tuple[float, float] | None:
    rx, ry, sx, sy = b[0] - a[0], b[1] - a[1], d[0] - c[0], d[1] - c[1]
    den = rx * sy - ry * sx
    if abs(den) < 1e-12:
        return None
    t = ((c[0] - a[0]) * sy - (c[1] - a[1]) * sx) / den
    u = ((c[0] - a[0]) * ry - (c[1] - a[1]) * rx) / den
    if -1e-9 <= t <= 1 + 1e-9 and -1e-9 <= u <= 1 + 1e-9:
        return a[0] + t * rx, a[1] + t * ry
    return None


def _segments_closest(a: tuple[float, float], b: tuple[float, float], c: tuple[float, float], d: tuple[float, float]) -> tuple[float, tuple[float, float], tuple[float, float]]:
    hit = _segments_cross(a, b, c, d)
    if hit is not None:
        return 0.0, hit, hit
    candidates = []
    for p, (s0, s1), first in ((a, (c, d), True), (b, (c, d), True), (c, (a, b), False), (d, (a, b), False)):
        dist, q = _closest_on_segment(s0, s1, p)
        candidates.append((dist, p if first else q, q if first else p))
    return min(candidates, key=lambda x: x[0])


def _polyline_of(track: dict[str, Any]) -> list[tuple[float, float]]:
    if track.get("kind") == "arc" and track.get("points"):
        pts = [(float(x), float(y)) for x, y in track["points"]]
        if len(pts) >= 2:
            return pts
    return [(float(track["start"][0]), float(track["start"][1])), (float(track["end"][0]), float(track["end"][1]))]


def _polyline_cum(pts: list[tuple[float, float]]) -> list[float]:
    out = [0.0]
    for a, b in zip(pts, pts[1:], strict=False):
        out.append(out[-1] + math.hypot(b[0] - a[0], b[1] - a[1]))
    return out


def _polyline_at(pts: list[tuple[float, float]], cum: list[float], s: float) -> tuple[float, float]:
    total = cum[-1]
    if s <= 0 or total <= 0:
        return pts[0]
    if s >= total:
        return pts[-1]
    i = max(0, min(len(pts) - 2, bisect_left(cum, s) - 1))
    d = cum[i + 1] - cum[i]
    if d <= 1e-18:
        return pts[i]
    t = (s - cum[i]) / d
    return pts[i][0] + t * (pts[i + 1][0] - pts[i][0]), pts[i][1] + t * (pts[i + 1][1] - pts[i][1])


def _project_polyline(pts: list[tuple[float, float]], cum: list[float], p: tuple[float, float]) -> tuple[float, float]:
    best_s, best_d, best_q = 0.0, float("inf"), pts[0]
    for i in range(len(pts) - 1):
        dist, q = _closest_on_segment(pts[i], pts[i + 1], p)
        if dist < best_d:
            best_d = dist
            seg = math.hypot(pts[i + 1][0] - pts[i][0], pts[i + 1][1] - pts[i][1])
            t = 0.0 if seg <= 1e-18 else max(0.0, min(1.0, math.hypot(q[0] - pts[i][0], q[1] - pts[i][1]) / seg))
            best_s, best_q = cum[i] + t * (cum[i + 1] - cum[i]), q
    return best_s, best_q


def _inside_loops(point: tuple[float, float], loops: list[list[tuple[float, float]]]) -> bool:
    """Par-impar en todos los contornos: un hueco dentro de otro queda fuera."""
    x, y = point
    inside = False
    for loop in loops:
        if len(loop) < 3:
            continue
        for i in range(len(loop)):
            x0, y0 = loop[i]
            x1, y1 = loop[(i + 1) % len(loop)]
            if (y0 > y) != (y1 > y) and x < (x1 - x0) * (y - y0) / (y1 - y0) + x0:
                inside = not inside
    return inside


def _polygon_area(loop: list[tuple[float, float]]) -> float:
    return abs(sum(loop[i][0] * loop[(i + 1) % len(loop)][1] - loop[(i + 1) % len(loop)][0] * loop[i][1] for i in range(len(loop))) / 2.0)


# --- Red de resistencias ---------------------------------------------------------------------------

class _DSU:
    def __init__(self) -> None:
        self.parent: list[int] = []

    def node(self) -> int:
        self.parent.append(len(self.parent))
        return len(self.parent) - 1

    def find(self, a: int) -> int:
        while self.parent[a] != a:
            self.parent[a] = self.parent[self.parent[a]]
            a = self.parent[a]
        return a

    def union(self, a: int, b: int) -> None:
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self.parent[max(ra, rb)] = min(ra, rb)


class _Builder(_DSU):
    def __init__(self) -> None:
        super().__init__()
        self.edges: list[dict[str, Any]] = []

    def edge(self, a: int, b: int, ohms: float, kind: str, ref: int) -> None:
        if a != b and ohms > 0 and math.isfinite(ohms):
            self.edges.append({"a": a, "b": b, "ohms": float(ohms), "kind": kind, "ref": ref})

    def compact(self) -> tuple[int, list[dict[str, Any]]]:
        roots = sorted({self.find(i) for i in range(len(self.parent))})
        remap = {r: i for i, r in enumerate(roots)}
        out = []
        for e in self.edges:
            a, b = remap[self.find(e["a"])], remap[self.find(e["b"])]
            if a != b:
                out.append({**e, "a": a, "b": b})
        return len(roots), out


class _ZoneGrid:
    def __init__(self, zone_index: int, zone: dict[str, Any], layer: str, cell: float, sheet_ohm: float,
                 builder: _Builder, checks) -> None:
        self.zone_index, self.layer, self.cell, self.from_outline = zone_index, layer, cell, not bool(zone.get("filled_polygons"))
        source = zone.get("filled_polygons") or zone.get("polygons") or []
        self.loops = [[(float(x), float(y)) for x, y in loop] for loop in source if len(loop) >= 3]
        self.nodes: dict[tuple[int, int], int] = {}
        self.node_cell: dict[int, tuple[int, int]] = {}
        self.x0 = self.y0 = 0.0
        self.nx = self.ny = 0
        if not self.loops:
            return
        all_pts = [p for loop in self.loops for p in loop]
        minx, miny, maxx, maxy = _bbox_of(all_pts)
        width, height = max(maxx - minx, 1e-9), max(maxy - miny, 1e-9)
        self.nx, self.ny = max(1, math.ceil(width / cell - 1e-9)), max(1, math.ceil(height / cell - 1e-9))
        if self.nx * self.ny > MAX_ZONE_CELLS:
            checks.append(("mesh_too_fine", f"La zona de «{zone.get('net')}» en {layer} pide {self.nx * self.ny} celdas de {cell:.3f} mm: es demasiado fina aquí.", "Usa `mesh_mm` mayor."))
            raise A3DError("mesh_too_fine", f"Una zona pide {self.nx * self.ny} celdas de {cell:.3f} mm; el límite es {MAX_ZONE_CELLS}.", status=422,
                           hint="Pasa un `mesh_mm` más grande o divide la zona.")
        self.minx, self.miny, self.maxx, self.maxy = minx, miny, maxx, maxy
        self.x0 = (minx + maxx) / 2.0 - self.nx * cell / 2.0
        self.y0 = (miny + maxy) / 2.0 - self.ny * cell / 2.0
        edges = []
        for loop in self.loops:
            for a, b in zip(loop, [*loop[1:], loop[0]], strict=False):
                if (a[1] > b[1]) != (b[1] > a[1]):
                    edges.append((a, b))
        for iy in range(self.ny):
            cy = self.y0 + (iy + 0.5) * cell
            crossings = sorted(a[0] + (cy - a[1]) * (b[0] - a[0]) / (b[1] - a[1]) for a, b in edges if (a[1] > cy) != (b[1] > cy))
            if not crossings:
                continue
            for ix in range(self.nx):
                cx = self.x0 + (ix + 0.5) * cell
                if bisect_left(crossings, cx) % 2 == 1:
                    node = builder.node()
                    self.nodes[(ix, iy)] = node
                    self.node_cell[node] = (ix, iy)
        for (ix, iy), a in self.nodes.items():
            for jx, jy in ((ix + 1, iy), (ix, iy + 1)):
                b = self.nodes.get((jx, jy))
                if b is not None:
                    builder.edge(a, b, sheet_ohm, "zone", zone_index)

    def center(self, ix: int, iy: int) -> tuple[float, float]:
        return self.x0 + (ix + 0.5) * self.cell, self.y0 + (iy + 0.5) * self.cell

    def has_cell(self, x: float, y: float) -> int | None:
        ix = int(math.floor((x - self.x0) / self.cell))
        iy = int(math.floor((y - self.y0) / self.cell))
        return self.nodes.get((ix, iy))

    def cell_at(self, x: float, y: float, tolerance: float = 0.0) -> int | None:
        if not self.nodes:
            return None
        ix = int(math.floor((x - self.x0) / self.cell))
        iy = int(math.floor((y - self.y0) / self.cell))
        for dx in range(-1, 2):
            for dy in range(-1, 2):
                key = (ix + dx, iy + dy)
                if key not in self.nodes:
                    continue
                cx, cy = self.center(*key)
                if math.hypot(cx - x, cy - y) <= self.cell * 0.7072 + tolerance:
                    return self.nodes[key]
        best = min(self.nodes.items(), key=lambda kv: math.hypot(self.center(*kv[0])[0] - x, self.center(*kv[0])[1] - y))
        cx, cy = self.center(*best[0])
        return best[1] if math.hypot(cx - x, cy - y) <= self.cell * 1.5 + tolerance else None

    def cells_in_box(self, x0: float, y0: float, x1: float, y1: float) -> list[int]:
        if not self.nodes:
            return []
        ix0, ix1 = int(math.floor((x0 - self.x0) / self.cell)) - 1, int(math.floor((x1 - self.x0) / self.cell)) + 1
        iy0, iy1 = int(math.floor((y0 - self.y0) / self.cell)) - 1, int(math.floor((y1 - self.y0) / self.cell)) + 1
        out = []
        for ix in range(max(0, ix0), min(self.nx, ix1 + 1)):
            for iy in range(max(0, iy0), min(self.ny, iy1 + 1)):
                a = self.nodes.get((ix, iy))
                if a is not None:
                    out.append(a)
        return out


def _via_layers(via: dict[str, Any], copper_layers: list[str]) -> list[str]:
    raw = [str(x) for x in via.get("layers", [])]
    if not raw or any(x.startswith("*.Cu") for x in raw):
        return list(copper_layers)
    found = [x for x in raw if x in copper_layers]
    if len(found) < 2:
        return list(copper_layers)
    lo, hi = min(copper_layers.index(x) for x in found), max(copper_layers.index(x) for x in found)
    return copper_layers[lo : hi + 1]


def _is_internal(layer: str, copper_layers: list[str]) -> bool:
    if not layer.endswith(".Cu"):
        return False
    if layer in ("F.Cu", "B.Cu"):
        return False
    if len(copper_layers) > 2 and layer in (copper_layers[0], copper_layers[-1]):
        return False
    return True


def _build_net(net: str, copper: dict[str, Any], rho: float, copper_oz: float, mesh_mm: float | None,
               scale: float, notes: list[str]) -> dict[str, Any]:
    thickness = thickness_mm(copper_oz)
    sheet = rho / thickness
    copper_layers = list(copper.get("layers") or ["F.Cu", "B.Cu"])
    pads = [p for p in copper.get("pads", []) if p.get("net") == net and p.get("layers")]
    tracks = [t for t in copper.get("tracks", []) if t.get("net") == net]
    vias = [v for v in copper.get("vias", []) if v.get("net") == net]
    zones = [(zi, z) for zi, z in enumerate(copper.get("zones", [])) if z.get("net") == net and not z.get("keepout")]
    for t in tracks:
        if float(t.get("width") or 0.0) <= 0:
            raise A3DError("copper_invalid", f"Hay una pista de «{net}» sin ancho.", status=422, hint="Corrige el ancho en KiCad y vuelve a importar la placa.")
    for v in vias:
        if float(v.get("drill") or 0.0) <= 0:
            raise A3DError("copper_invalid", f"Hay una vía de «{net}» sin taladro.", status=422, hint="Corrige el taladro en KiCad y vuelve a importar la placa.")
        if float(v.get("size") or 0.0) <= 0:
            raise A3DError("copper_invalid", f"Hay una vía de «{net}» sin tamaño.", status=422, hint="Corrige el tamaño en KiCad y vuelve a importar la placa.")
    builder = _Builder()
    pad_nodes = [builder.node() for _ in pads]
    via_nodes: list[dict[str, int]] = []
    for vi, via in enumerate(vias):
        layers = _via_layers(via, copper_layers)
        nodes = {layer: builder.node() for layer in layers}
        via_nodes.append(nodes)
        full_gaps = max(1, len(copper_layers) - 1)
        span_gaps = max(0, len(layers) - 1)
        length = float(copper.get("thickness_mm") or 1.6) * (span_gaps / full_gaps if span_gaps else 1.0)
        total = rho * length / via_area_mm2(float(via["drill"]), PLATING_MM)
        if len(layers) >= 2:
            for a, b in zip(layers, layers[1:], strict=False):
                builder.edge(nodes[a], nodes[b], total / (len(layers) - 1), "via", vi)
    zone_grids: list[_ZoneGrid] = []
    checks: list[tuple[str, str, str]] = []
    for zi, zone in zones:
        source = zone.get("filled_polygons") or zone.get("polygons") or []
        if not source:
            continue
        if not zone.get("filled_polygons"):
            notes.append(f"La zona de «{net}» no trae `filled_polygon`: se supone su contorno entero.")
        all_pts = [(float(x), float(y)) for loop in source for x, y in loop]
        minx, miny, maxx, maxy = _bbox_of(all_pts)
        width, height = max(maxx - minx, 1e-9), max(maxy - miny, 1e-9)
        if mesh_mm is not None:
            cell = float(mesh_mm) * scale
        else:
            mindim = min(width, height)
            cell = min(max(width, height) / TARGET_ZONE_CELLS, max(mindim / 2.0, 1e-3))
            area = max(width * height, 1e-9)
            cell = max(cell, math.sqrt(area / 6000.0))
            cell *= scale
        cell = max(cell, 1e-4)
        for layer in zone.get("layers") or [zone.get("layer")]:
            if not layer or not str(layer).endswith(".Cu"):
                continue
            try:
                zone_grids.append(_ZoneGrid(zi, zone, str(layer), cell, sheet, builder, checks))
            except A3DError:
                raise
    for t in tracks:
        if t.get("kind") == "arc":
            notes.append("Los arcos se tratan como polilíneas de 24 tramos.")
            break
    # Estado de cada pista: polilínea y puntos de corte.
    states = []
    for track in tracks:
        pts = _polyline_of(track)
        cum = _polyline_cum(pts)
        splits = list(cum)
        states.append({"pts": pts, "cum": cum, "splits": splits, "merges": [], "item": track, "total": cum[-1]})
    merge_requests: list[tuple[int, float, str, int, str | None]] = []
    def add_split(ti: int, point: tuple[float, float]) -> float:
        state = states[ti]
        s, _ = _project_polyline(state["pts"], state["cum"], point)
        state["splits"].append(s)
        return s
    # Contactos pista-pista de la misma red, con celdas para no comparar todos con todos.
    track_boxes = [_bbox_of(states[i]["pts"]) for i in range(len(tracks))]
    bins: dict[tuple[str, int, int], list[int]] = {}
    for i, track in enumerate(tracks):
        x0, y0, x1, y1 = track_boxes[i]
        w = float(track["width"]) / 2.0
        layer = str(track.get("layer") or "")
        for bx in range(int(math.floor((x0 - w) / 5.0)), int(math.floor((x1 + w) / 5.0)) + 1):
            for by in range(int(math.floor((y0 - w) / 5.0)), int(math.floor((y1 + w) / 5.0)) + 1):
                bins.setdefault((layer, bx, by), []).append(i)
    seen_pairs: set[tuple[int, int]] = set()
    for group in bins.values():
        for ai in range(len(group)):
            i = group[ai]
            for bi in range(ai + 1, len(group)):
                j = group[bi]
                key = (i, j) if i < j else (j, i)
                if key in seen_pairs:
                    continue
                seen_pairs.add(key)
                ti, tj = tracks[i], tracks[j]
                wi, wj = float(ti["width"]), float(tj["width"])
                pi, pj = states[i]["pts"], states[j]["pts"]
                if not _boxes_touch(track_boxes[i], track_boxes[j], (wi + wj) / 2.0 + EPS):
                    continue
                for a, b in zip(pi, pi[1:], strict=False):
                    for c, d in zip(pj, pj[1:], strict=False):
                        dist, q1, q2 = _segments_closest(a, b, c, d)
                        if dist <= (wi + wj) / 2.0 + 1e-4:
                            s1, s2 = add_split(i, q1), add_split(j, q2)
                            merge_requests.append((i, s1, "track", j, str(s2)))
    # Contactos pista-pad, con celdas para no recorrer todos los pads en cada pista.
    pad_boxes = [_pad_bbox(pad) for pad in pads]
    pad_bins: dict[tuple[str, int, int], list[int]] = {}
    for k, pad in enumerate(pads):
        x0, y0, x1, y1 = pad_boxes[k]
        for layer in pad.get("layers", []):
            for bx in range(int(math.floor(x0 / 5.0)), int(math.floor(x1 / 5.0)) + 1):
                for by in range(int(math.floor(y0 / 5.0)), int(math.floor(y1 / 5.0)) + 1):
                    pad_bins.setdefault((str(layer), bx, by), []).append(k)
    for i, track in enumerate(tracks):
        ti = float(track["width"])
        layer = track.get("layer")
        x0, y0, x1, y1 = track_boxes[i]
        near: set[int] = set()
        for bx in range(int(math.floor((x0 - ti / 2.0 - 1e-4) / 5.0)), int(math.floor((x1 + ti / 2.0 + 1e-4) / 5.0)) + 1):
            for by in range(int(math.floor((y0 - ti / 2.0 - 1e-4) / 5.0)), int(math.floor((y1 + ti / 2.0 + 1e-4) / 5.0)) + 1):
                near.update(pad_bins.get((str(layer), bx, by), ()))
        for k in sorted(near):
            pad = pads[k]
            if not _boxes_touch(track_boxes[i], pad_boxes[k], ti / 2.0 + EPS):
                continue
            for a, b in zip(states[i]["pts"], states[i]["pts"][1:], strict=False):
                candidates = [(pad["x"], pad["y"]), *_pad_contact_points(pad)]
                best = None
                for p in candidates:
                    dist_c, q = _closest_on_segment(a, b, (p[0], p[1]))
                    dshape = _point_pad_distance(pad, q[0], q[1])
                    if dshape <= ti / 2.0 + 1e-4:
                        if best is None or dshape < best[0]:
                            best = (dshape, q)
                for p in (a, b):
                    dshape = _point_pad_distance(pad, p[0], p[1])
                    if dshape <= ti / 2.0 + 1e-4 and (best is None or dshape < best[0]):
                        best = (dshape, p)
                if best is not None:
                    s = add_split(i, best[1])
                    merge_requests.append((i, s, "pad", k, None))
    # Contactos pista-vía.
    for i, track in enumerate(tracks):
        ti = float(track["width"])
        layer = track.get("layer")
        for vi, via in enumerate(vias):
            if layer not in via_nodes[vi]:
                continue
            vr = float(via["size"]) / 2.0
            for a, b in zip(states[i]["pts"], states[i]["pts"][1:], strict=False):
                dist, q = _closest_on_segment(a, b, (via["x"], via["y"]))
                if dist <= ti / 2.0 + vr + 1e-4:
                    s = add_split(i, q)
                    merge_requests.append((i, s, "via", vi, str(layer)))
    # Contactos pista-zona: se muestrea la pista y se une a la celda de cobre donde cae.
    for i, state in enumerate(states):
        layer = tracks[i].get("layer")
        for grid in zone_grids:
            if grid.layer != layer or not grid.nodes:
                continue
            if not _boxes_touch(track_boxes[i], (grid.minx, grid.miny, grid.maxx, grid.maxy), grid.cell):
                continue
            for a, b in zip(state["pts"], state["pts"][1:], strict=False):
                length = math.hypot(b[0] - a[0], b[1] - a[1])
                steps = max(1, min(30, int(math.ceil(length / max(grid.cell, 0.5)))))
                last = None
                for k in range(steps + 1):
                    t = k / steps
                    x, y = a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1])
                    cell = grid.has_cell(x, y)
                    if cell is not None and cell != last:
                        s = add_split(i, (x, y))
                        merge_requests.append((i, s, "zone", 0, str(cell)))
                        last = cell
    # Construir subsegmentos de pista y sus nodos.
    point_nodes: dict[tuple[str, int, int], int] = {}
    track_positions: list[list[float]] = []
    track_nodes: list[list[int]] = []
    for i, state in enumerate(states):
        layer = str(tracks[i].get("layer") or "")
        vals = sorted(state["splits"])
        unique = []
        for s in vals:
            if not unique or abs(s - unique[-1]) > 1e-7:
                unique.append(s)
        nodes: list[int] = []
        for s in unique:
            x, y = _polyline_at(state["pts"], state["cum"], s)
            key = (layer, int(round(x * 1000)), int(round(y * 1000)))
            node = point_nodes.get(key)
            if node is None:
                node = builder.node()
                point_nodes[key] = node
            nodes.append(node)
        track_positions.append(unique)
        track_nodes.append(nodes)
        for (s0, n0), (s1, n1) in zip(zip(unique, nodes, strict=True), zip(unique[1:], nodes[1:], strict=True), strict=False):
            if s1 - s0 > 1e-7:
                builder.edge(n0, n1, rho * (s1 - s0) / (float(tracks[i]["width"]) * thickness), "track", i)
    def node_at(ti: int, s: float) -> int:
        positions, nodes = track_positions[ti], track_nodes[ti]
        k = min(range(len(positions)), key=lambda x: abs(positions[x] - s))
        return nodes[k]
    for ti, s, kind, index, extra in merge_requests:
        a = node_at(ti, s)
        if kind == "pad":
            builder.union(a, pad_nodes[index])
        elif kind == "via":
            builder.union(a, via_nodes[index][extra or next(iter(via_nodes[index]))])
        elif kind == "zone":
            builder.union(a, int(extra or 0))
        else:
            builder.union(a, node_at(index, float(extra)))
    # Pads que se tocan entre sí.
    for i in range(len(pads)):
        bi = _pad_bbox(pads[i])
        for j in range(i + 1, len(pads)):
            if not set(pads[i].get("layers", [])) & set(pads[j].get("layers", [])):
                continue
            if not _boxes_touch(bi, _pad_bbox(pads[j]), EPS):
                continue
            if _pads_touch(pads[i], pads[j]):
                builder.union(pad_nodes[i], pad_nodes[j])
    # Vías que caen sobre un pad.
    for vi, via in enumerate(vias):
        for k, pad in enumerate(pads):
            if not set(via_nodes[vi]) & set(pad.get("layers", [])):
                continue
            if _point_pad_distance(pad, via["x"], via["y"]) <= float(via["size"]) / 2.0 + 1e-4:
                for layer in set(via_nodes[vi]) & set(pad.get("layers", [])):
                    builder.union(via_nodes[vi][layer], pad_nodes[k])
    # Unir pads, vías y pistas con las zonas.
    for grid in zone_grids:
        if grid.nodes and grid.from_outline:
            pass
        for k, pad in enumerate(pads):
            if grid.layer not in pad.get("layers", []):
                continue
            bx0, by0, bx1, by1 = _pad_bbox(pad)
            for cell in grid.cells_in_box(bx0, by0, bx1, by1):
                ix, iy = grid.node_cell[cell]
                cx, cy = grid.center(ix, iy)
                if _point_pad_distance(pad, cx, cy) <= grid.cell * 0.7072 + 1e-4:
                    builder.union(pad_nodes[k], cell)
        for vi, via in enumerate(vias):
            if grid.layer not in via_nodes[vi]:
                continue
            vr = float(via["size"]) / 2.0
            for cell in grid.cells_in_box(via["x"] - vr, via["y"] - vr, via["x"] + vr, via["y"] + vr):
                ix, iy = grid.node_cell[cell]
                cx, cy = grid.center(ix, iy)
                if math.hypot(cx - via["x"], cy - via["y"]) <= vr + grid.cell * 0.7072 + 1e-4:
                    builder.union(via_nodes[vi][grid.layer], cell)

    count, edges = builder.compact()
    remap = {r: i for i, r in enumerate(sorted({builder.find(i) for i in range(len(builder.parent))}))}
    pad_compact = [remap[builder.find(n)] for n in pad_nodes]
    via_compact = [{layer: remap[builder.find(n)] for layer, n in nodes.items()} for nodes in via_nodes]
    return {
        "net": net, "pads": pads, "tracks": tracks, "vias": vias, "zones": [z for _, z in zones],
        "zone_indices": [zi for zi, _ in zones], "zone_grids": zone_grids,
        "count": count, "edges": edges, "pad_nodes": pad_compact, "via_nodes": via_compact,
    }


def _pads_touch(a: dict[str, Any], b: dict[str, Any]) -> bool:
    if _pad_is_circle(a) and _pad_is_circle(b):
        return math.hypot(a["x"] - b["x"], a["y"] - b["y"]) <= (float(a["size"][0]) + float(b["size"][0])) / 2.0 + 1e-4
    if _pad_is_circle(a):
        return _point_pad_distance(b, a["x"], a["y"]) <= float(a["size"][0]) / 2.0 + 1e-4
    if _pad_is_circle(b):
        return _point_pad_distance(a, b["x"], b["y"]) <= float(b["size"][0]) / 2.0 + 1e-4
    ca, cb = _pad_contact_points(a), _pad_contact_points(b)
    for angle in (a.get("angle") or 0.0, b.get("angle") or 0.0):
        for ax, ay in _rect_axes(angle):
            pa = [x * ax + y * ay for x, y in ca]
            pb = [x * ax + y * ay for x, y in cb]
            if max(pa) + 1e-4 < min(pb) or max(pb) + 1e-4 < min(pa):
                return False
    return True


def _rect_axes(angle_deg: float) -> list[tuple[float, float]]:
    r = math.radians(angle_deg)
    c, s = math.cos(r), math.sin(r)
    return [(c, s), (s, -c)]


def _solve_components(count: int, edges: list[dict[str, Any]], rhs: list[np.ndarray], job=None) -> tuple[list[np.ndarray], list[int]]:
    """Resuelve L·v = rhs en cada componente conexo. Devuelve voltajes y el componente de cada nudo."""
    parent = list(range(count))
    def find(a: int) -> int:
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a
    for e in edges:
        ra, rb = find(e["a"]), find(e["b"])
        if ra != rb:
            parent[max(ra, rb)] = min(ra, rb)
    groups: dict[int, list[int]] = {}
    for i in range(count):
        groups.setdefault(find(i), []).append(i)
    comp_of = [0] * count
    results = []
    comp_id = 0
    for nodes in groups.values():
        for n in nodes:
            comp_of[n] = comp_id
        local = {n: i for i, n in enumerate(nodes)}
        comp_edges = [e for e in edges if e["a"] in local and e["b"] in local]
        size = len(nodes)
        outs = []
        if size <= 1 or not comp_edges:
            outs = [np.zeros(size) for _ in rhs]
        else:
            rows, cols, vals = [], [], []
            for e in comp_edges:
                i, j = local[e["a"]], local[e["b"]]
                g = 1.0 / e["ohms"]
                rows += [i, j, i, j]
                cols += [i, j, j, i]
                vals += [g, g, -g, -g]
            lap = coo_matrix((vals, (rows, cols)), shape=(size, size)).tocsc()
            ground = 0
            keep = [i for i in range(size) if i != ground]
            reduced = lap[keep][:, keep]
            factor = splu(reduced) if len(keep) else None
            for b in rhs:
                if factor is None:
                    v = np.zeros(size)
                else:
                    bb = np.array([b[n] for n in nodes], dtype=float)[keep]
                    vv = factor.solve(bb)
                    v = np.zeros(size)
                    v[keep] = vv
                outs.append(v)
        results.append((nodes, outs))
        comp_id += 1
    out = [np.zeros(count) for _ in rhs]
    for nodes, outs in results:
        for k, v in enumerate(outs):
            for i, node in enumerate(nodes):
                out[k][node] = v[i]
    return out, comp_of


def _pair_resistance(net_data: dict[str, Any], a: int, b: int, job=None) -> float:
    if a == b:
        return 0.0
    count, edges = net_data["count"], net_data["edges"]
    rhs = np.zeros(count)
    rhs[a] = 1.0
    rhs[b] = -1.0
    (v,), _ = _solve_components(count, edges, [rhs], job)
    return float(v[a] - v[b])


def _pad_aliases(pad: dict[str, Any]) -> set[str]:
    out = {str(pad.get("id") or "")}
    cid, pin, ref, number = pad.get("cid"), pad.get("pin"), pad.get("reference"), pad.get("number")
    if cid and pin:
        out.add(f"{cid}.{pin}")
    if ref and pin:
        out.add(f"{ref}.{pin}")
    if cid and number:
        out.add(f"{cid}.{number}")
    if ref and number:
        out.add(f"{ref}.{number}")
    if number and not cid and not ref:
        out.add(str(number))
    return {x for x in out if x}


def _fill_net_currents(net: str, pads: list[dict[str, Any]], currents: dict[str, float]) -> tuple[dict[int, float], list[str]]:
    notes: list[str] = []
    alias: dict[str, list[int]] = {}
    for i, pad in enumerate(pads):
        for name in _pad_aliases(pad):
            alias.setdefault(name, []).append(i)
    out = dict.fromkeys(range(len(pads)), 0.0)
    matched: set[str] = set()
    for key, value in currents.items():
        if key == net:
            matched.add(key)
            if not pads:
                notes.append(f"La corriente de la red «{net}» no tiene pads donde entrar.")
            elif len(pads) == 2:
                out[0] += float(value)
                out[1] -= float(value)
            else:
                out[0] += float(value)
                share = -float(value) / max(1, len(pads) - 1)
                for i in range(1, len(pads)):
                    out[i] += share
                notes.append(f"La corriente de la red «{net}» se reparte en partes iguales entre sus pads.")
        elif key in alias:
            matched.add(key)
            found = alias[key]
            each = float(value) / len(found)
            for i in found:
                out[i] += each
    # Si un nudo no suma cero, se devuelve por el pad que más diferencia tenga sin corriente propia.
    if pads:
        total = sum(out.values())
        if abs(total) > 1e-9:
            target = next((i for i, v in out.items() if abs(v) <= 1e-12), None)
            if target is None:
                target = max(range(len(pads)), key=lambda i: abs(out[i]))
            out[target] -= total
            notes.append(f"Las corrientes de la red «{net}» no sumaban cero ({total:.3g} A); se devolvió el resto por {pads[target].get('id') or target}.")
    return out, notes


def _copper_input(board_or_copper: Any) -> dict[str, Any]:
    if not isinstance(board_or_copper, dict):
        raise A3DError("no_board", "No hay una placa de KiCad que revisar.", status=422, hint="Impórtala con electronics.import_board.")
    if isinstance(board_or_copper.get("copper"), dict):
        return _copper_input(board_or_copper["copper"])
    if "pads" in board_or_copper and "tracks" in board_or_copper and "vias" in board_or_copper:
        return board_or_copper
    if "pieces" in board_or_copper and "segments" in board_or_copper:
        return _snapshot_from_board(board_or_copper)
    if "components" in board_or_copper and not board_or_copper.get("copper"):
        raise A3DError("board_copper_missing", "La placa guardada no trae la geometría de cobre.", status=422,
                       hint="Vuelve a importarla con electronics.import_board.")
    raise A3DError("no_board", "No hay una placa de KiCad que revisar.", status=422, hint="Impórtala con electronics.import_board.")


def _snapshot_from_board(board: dict[str, Any]) -> dict[str, Any]:
    layers = list(board.get("copper_layers") or ["F.Cu", "B.Cu"])
    pads = []
    for piece in board.get("pieces", []):
        ref = str(piece.get("reference") or "")
        for pad in piece.get("pads", []):
            if pad.get("type") == "np_thru_hole" or not str(pad.get("number") or ""):
                continue
            raw_layers = [str(x) for x in pad.get("layers", [])]
            found = list(layers) if any(x.startswith("*.Cu") for x in raw_layers) else [x for x in raw_layers if x in layers or x.endswith(".Cu")]
            if not found and pad.get("type") == "smd":
                found = ["F.Cu" if piece.get("side") == "top" else "B.Cu"]
            if not found and pad.get("type") == "thru_hole":
                found = list(layers)
            x, y = pad.get("x", pad.get("at", [0, 0])[0]), pad.get("y", pad.get("at", [0, 0])[1])
            number = str(pad.get("number"))
            pads.append({"id": f"{ref}.{number}", "cid": ref, "pin": number, "reference": ref, "number": number,
                         "net": str(pad.get("net") or ""), "x": float(x), "y": float(y), "size": [float(v) for v in pad.get("size", [0, 0])],
                         "shape": str(pad.get("shape") or "rect"), "angle": float(pad.get("angle") or 0.0), "layers": found,
                         "drill": pad.get("drill"), "type": str(pad.get("type") or "smd")})
    tracks = []
    for seg in board.get("segments", []):
        tracks.append({"kind": "segment", "net": str(seg.get("net") or ""), "layer": str(seg.get("layer") or ""), "width": float(seg.get("width") or 0.0),
                       "start": [float(seg["start"][0]), float(seg["start"][1])], "end": [float(seg["end"][0]), float(seg["end"][1])],
                       "length": float(seg.get("length") or 0.0)})
    for arc in board.get("arcs", []):
        tracks.append({"kind": "arc", "net": str(arc.get("net") or ""), "layer": str(arc.get("layer") or ""), "width": float(arc.get("width") or 0.0),
                       "start": [float(arc["start"][0]), float(arc["start"][1])], "mid": [float(arc["mid"][0]), float(arc["mid"][1])],
                       "end": [float(arc["end"][0]), float(arc["end"][1])], "points": arc.get("points") or [arc["start"], arc["end"]],
                       "length": float(arc.get("length") or 0.0)})
    vias = [{"net": str(v.get("net") or ""), "x": float(v["at"][0]), "y": float(v["at"][1]), "size": float(v.get("size") or 0.0),
             "drill": float(v.get("drill") or 0.0), "layers": [str(x) for x in v.get("layers", [])]} for v in board.get("vias", [])]
    zones = []
    for z in board.get("zones", []):
        if z.get("keepout"):
            continue
        zones.append({"net": str(z.get("net") or ""), "layers": [str(x) for x in z.get("layers", [])] or ([str(z.get("layer"))] if z.get("layer") else []),
                      "name": str(z.get("name") or ""), "priority": int(z.get("priority") or 0), "area": float(z.get("area") or 0.0),
                      "filled": bool(z.get("filled_polygons")), "polygons": [[[float(x), float(y)] for x, y in p] for p in z.get("polygons", [])],
                      "filled_polygons": [[[float(x), float(y)] for x, y in p] for p in z.get("filled_polygons", [])]})
    return {"layers": layers, "thickness_mm": float(board.get("thickness") or 1.6), "pads": pads, "tracks": tracks, "vias": vias, "zones": zones}


def live_currents(data: Any, circuit: Circuit, copper: dict[str, Any], peaks: dict[str, float]) -> dict[str, float]:
    """Pasa los picos por tag de la simulación a corrientes firmadas en cada pad de la placa.

    El motor de potencia agrupa por componente y pin; cuando un componente de fuera de la placa se cablea a un
    conector, su corriente se lleva al pad del conector de la misma red. La dirección es una estimación por el papel
    del pin (fuente, masa, carga): para el calor y la magnitud de la caída basta; el signo exacto puede variar."""
    known = data.known
    boards = {cid for cid, c in data.components.items() if known.get(c.type, {}).get("kind") == "board"}
    pads_by_end: dict[str, list[dict[str, Any]]] = {}
    pads_by_root: dict[str, list[dict[str, Any]]] = {}
    for pad in copper.get("pads", []):
        cid, pin = pad.get("cid"), pad.get("pin")
        if not cid or not pin or cid not in data.components:
            continue
        end = f"{cid}.{pin}"
        pads_by_end.setdefault(end, []).append(pad)
        try:
            root = circuit.net(end)
        except Exception:
            root = end
        pads_by_root.setdefault(root, []).append(pad)
    out: dict[str, float] = {}
    def put(pad: dict[str, Any], amps: float) -> None:
        key = str(pad.get("id") or f"{pad.get('cid')}.{pad.get('pin')}")
        out[key] = out.get(key, 0.0) + amps
    def target_pads(end: str) -> list[dict[str, Any]]:
        if end in pads_by_end:
            return pads_by_end[end]
        cid_end = end.partition(".")[0]
        if cid_end in boards:
            return []
        try:
            root = circuit.net(end)
        except Exception:
            return []
        candidates = pads_by_root.get(root, [])
        if not candidates:
            return []
        external = [p for p in candidates if p.get("cid") not in boards]
        return external or candidates
    for key, amps_abs in peaks.items():
        amps = float(amps_abs)
        if abs(amps) <= 1e-12:
            continue
        cid, _, tagpin = key.partition(".")
        if cid not in data.components:
            continue
        spec = circuit.spec(cid)
        pins = circuit.pins(cid)
        kind = spec.get("kind")
        entries: list[tuple[str, float]] = []
        if tagpin == "feed" and kind == "board":
            sources = [p for p, x in pins.items() if x["role"] == "source"]
            grounds = [p for p, x in pins.items() if x["role"] == "ground"]
            live_sources = [p for p in sources if f"{cid}.{p}" in pads_by_end and len(circuit.nets.get(circuit.net(f"{cid}.{p}"), [])) > 1]
            live_grounds = [p for p in grounds if f"{cid}.{p}" in pads_by_end and len(circuit.nets.get(circuit.net(f"{cid}.{p}"), [])) > 1]
            sources = live_sources or [p for p in sources if f"{cid}.{p}" in pads_by_end] or sources
            grounds = live_grounds or [p for p in grounds if f"{cid}.{p}" in pads_by_end] or grounds
            for p in sources:
                entries.append((f"{cid}.{p}", amps / max(1, len(sources))))
            for p in grounds:
                entries.append((f"{cid}.{p}", -amps / max(1, len(grounds))))
        elif tagpin == "idle":
            supply = spec.get("driver", {}).get("supply", "VCC")
            if supply in pins:
                entries.append((f"{cid}.{supply}", -amps))
            for p, x in pins.items():
                if x["role"] == "ground":
                    entries.append((f"{cid}.{p}", amps))
                    break
        elif tagpin and tagpin in pins:
            role = pins[tagpin]["role"]
            sign = 1.0 if role in ("source", "output", "gpio", "data", "signal") else -1.0
            entries.append((f"{cid}.{tagpin}", sign * amps))
        elif not tagpin or tagpin == "":
            if kind == "battery":
                for p, x in pins.items():
                    if x["role"] == "source":
                        entries.append((f"{cid}.{p}", amps))
                    elif x["role"] == "ground":
                        entries.append((f"{cid}.{p}", -amps))
            elif kind == "motor":
                motor_pins = [p for p, x in pins.items() if x["role"] == "motor"]
                if len(motor_pins) >= 2:
                    entries.append((f"{cid}.{motor_pins[0]}", -amps))
                    entries.append((f"{cid}.{motor_pins[1]}", amps))
            else:
                vcc = [p for p, x in pins.items() if x["role"] == "power"]
                gnd = [p for p, x in pins.items() if x["role"] == "ground"]
                for p in vcc:
                    entries.append((f"{cid}.{p}", -amps / max(1, len(vcc))))
                for p in gnd:
                    entries.append((f"{cid}.{p}", amps / max(1, len(gnd))))
        else:
            entries.append((f"{cid}.{tagpin}", amps))
        for end, value in entries:
            targets = target_pads(end)
            if not targets:
                continue
            each = value / len(targets)
            for pad in targets:
                put(pad, each)
    return out



def _analyze_once(copper: dict[str, Any], currents: dict[str, float], *, source: str, copper_oz: float, temperature_C: float,
                  supply_V: float, max_rise_C: float, mesh_mm: float | None, scale: float, job=None) -> tuple[dict[str, Any], dict[int, dict[str, Any]]]:
    rho = rho_at(temperature_C)
    thickness = thickness_mm(copper_oz)
    layers = list(copper.get("layers") or ["F.Cu", "B.Cu"])
    all_nets = sorted({str(p.get("net")) for p in copper.get("pads", []) if p.get("net")} |
                      {str(t.get("net")) for t in copper.get("tracks", []) if t.get("net")} |
                      {str(v.get("net")) for v in copper.get("vias", []) if v.get("net")} |
                      {str(z.get("net")) for z in copper.get("zones", []) if z.get("net") and not z.get("keepout")})
    # Validar claves de corrientes explícitas.
    known_targets = set(all_nets)
    for p in copper.get("pads", []):
        known_targets |= _pad_aliases(p)
    unknown = [k for k in currents if k not in known_targets]
    if source == "parametros" and unknown:
        raise A3DError("current_target", f"La corriente de «{unknown[0]}» no corresponde a ningún pin ni red de la placa.", status=422,
                       hint="Usa componente.PIN, referencia.pad o el nombre de una red de KiCad.")
    notes: list[str] = []
    warnings: list[dict[str, Any]] = []
    net_results = []
    track_out: list[dict[str, Any]] = []
    via_out: list[dict[str, Any]] = []
    zone_reports: dict[int, dict[str, Any]] = {}
    build_warnings: list[tuple[str, str, str]] = []
    for ni, net in enumerate(all_nets):
        if job:
            job.progress(0.1 + 0.55 * ni / max(1, len(all_nets)), f"Resolviendo {net}")
        nd = _build_net(net, copper, rho, copper_oz, mesh_mm, scale, notes)
        pads, tracks, vias = nd["pads"], nd["tracks"], nd["vias"]
        if nd["count"] == 0:
            continue
        injections, pnotes = _fill_net_currents(net, pads, currents)
        notes.extend(pnotes)
        # Resistencias entre pares de pads (hasta 12 pads; si hay más, solo los que llevan corriente).
        pairs_info = []
        pad_nodes = nd["pad_nodes"]
        selected = []
        if len(pads) <= 12:
            selected = [(i, j) for i in range(len(pads)) for j in range(i + 1, len(pads))]
        else:
            active = [i for i in range(len(pads)) if abs(injections[i]) > 1e-12]
            selected = [(a, b) for k, a in enumerate(active) for b in active[k + 1:]]
        pair_res = {}
        if selected:
            count, edges = nd["count"], nd["edges"]
            # Comprobar componentes para no intentar pares sueltos.
            rhs_list = []
            for i, j in selected:
                rhs = np.zeros(count)
                rhs[pad_nodes[i]] = 1.0
                rhs[pad_nodes[j]] = -1.0
                rhs_list.append(rhs)
            vs, comp_of = _solve_components(count, edges, rhs_list, job)
            for (i, j), v in zip(selected, vs, strict=True):
                if comp_of[pad_nodes[i]] != comp_of[pad_nodes[j]]:
                    pair_res[(i, j)] = None
                else:
                    pair_res[(i, j)] = float(v[pad_nodes[i]] - v[pad_nodes[j]])
        # Solución con las corrientes dadas.
        v = None
        if any(abs(x) > 1e-12 for x in injections):
            count, edges = nd["count"], nd["edges"]
            rhs = np.zeros(count)
            for i, val in injections.items():
                rhs[pad_nodes[i]] += val
            (v,), comp_of = _solve_components(count, edges, [rhs], job)
        # Corrientes por pista y por vía con las aristas compactas.
        track_curr: dict[int, float] = {}
        via_curr: dict[int, float] = {}
        currents_by_edge = []
        if v is not None:
            for e in nd["edges"]:
                currents_by_edge.append((v[e["a"]] - v[e["b"]]) / e["ohms"])
        else:
            currents_by_edge = [0.0] * len(nd["edges"])
        for e, cur in zip(nd["edges"], currents_by_edge, strict=True):
            cur = abs(float(cur))
            if e["kind"] == "track":
                track_curr[e["ref"]] = max(track_curr.get(e["ref"], 0.0), cur)
            elif e["kind"] == "via":
                via_curr[e["ref"]] = max(via_curr.get(e["ref"], 0.0), cur)
        # Pads unidos: componentes con pads.
        comp_of_nodes = _components_of(nd["count"], nd["edges"])
        comp_pad_count: dict[int, int] = {}
        for node in pad_nodes:
            comp_pad_count[comp_of_nodes[node]] = comp_pad_count.get(comp_of_nodes[node], 0) + 1
        total_pads = len(pads)
        unconnected_pads = []
        for i in range(len(pads)):
            node = pad_nodes[i]
            has_copper = any(e["a"] == node or e["b"] == node for e in nd["edges"])
            isolated_from_net = total_pads > 1 and comp_pad_count.get(comp_of_nodes[node], 0) <= 1
            if isolated_from_net or not has_copper:
                unconnected_pads.append(i)
        # Pares con corriente y caídas.
        active = [i for i in range(len(pads)) if abs(injections[i]) > 1e-12]
        for i, j in selected:
            r = pair_res.get((i, j))
            entry = {"from": pads[i].get("id"), "to": pads[j].get("id"), "resistance_ohm": None if r is None else round(r, 9)}
            if v is not None and r is not None:
                drop = abs(float(v[pad_nodes[i]] - v[pad_nodes[j]]))
                entry["drop_V"] = round(drop, 6)
                entry["drop_percent"] = round(100.0 * drop / supply_V, 4) if supply_V > 0 else None
                if (i in active or j in active) and drop > 0:
                    entry["carries_current"] = True
                    target = 0.03 * supply_V
                    if drop > target * (1.0 + 1e-9):
                        # Ancho aproximado si la caída se corrigiera ensanchando las pistas de la red.
                        factor = drop / max(target, 1e-12)
                        widths = [float(t["width"]) * factor for idx, t in enumerate(tracks) if track_curr.get(idx, 0.0) > 1e-12]
                        needed = max(widths) if widths else None
                        xm = (pads[i]["x"] + pads[j]["x"]) / 2.0
                        ym = (pads[i]["y"] + pads[j]["y"]) / 2.0
                        warnings.append({"code": "voltage_drop", "level": "warning",
                                         "text": f"Entre {pads[i].get('id')} y {pads[j].get('id')} de «{net}» se caen {drop:.3f} V ({100 * drop / supply_V:.1f} % de {supply_V:g} V).",
                                         "fix": (f"Ensancha las pistas a unos {needed:.2f} mm o acorta el recorrido en «{net}»." if needed else f"Acorta el recorrido en «{net}» o reparte la corriente."),
                                         "at": [net], "net": net, "site_mm": [round(xm, 3), round(ym, 3)], "drop_V": round(drop, 6),
                                         "percent": round(100 * drop / supply_V, 3), "needed_width_mm": None if needed is None else round(needed, 3)})
            pairs_info.append(entry)
        # Pistas: calor y aviso.
        net_track_list = []
        for ti, track in enumerate(tracks):
            cur = track_curr.get(ti, 0.0)
            layer = str(track.get("layer") or "")
            internal = _is_internal(layer, layers)
            width = float(track["width"])
            rise = ipc_rise(cur, width, copper_oz, internal)
            rise_ext = ipc_rise(cur, width, copper_oz, False)
            rise_int = ipc_rise(cur, width, copper_oz, True)
            max_i = ipc_current(width, max_rise_C, copper_oz, internal)
            needed = ipc_width(cur, max_rise_C, copper_oz, internal) if cur > 0 else 0.0
            pts = _polyline_of(track)
            mx = (pts[0][0] + pts[-1][0]) / 2.0
            my = (pts[0][1] + pts[-1][1]) / 2.0
            entry = {"index": ti, "net": net, "layer": layer, "internal": internal,
                     "side": "internal" if internal else "external", "width_mm": round(width, 4),
                     "length_mm": round(float(track.get("length") or 0.0), 4), "current_A": round(cur, 6),
                     "resistance_ohm": round(rho * float(track.get("length") or 0.0) / (width * thickness), 9) if width > 0 else None,
                     "rise_C": round(rise, 3), "rise_external_C": round(rise_ext, 3), "rise_internal_C": round(rise_int, 3),
                     "max_current_A": round(max_i, 4),
                     "max_current_external_A": round(ipc_current(width, max_rise_C, copper_oz, False), 4),
                     "max_current_internal_A": round(ipc_current(width, max_rise_C, copper_oz, True), 4),
                     "needed_width_mm": round(needed, 4) if cur > 0 else None,
                     "needed_width_external_mm": round(ipc_width(cur, max_rise_C, copper_oz, False), 4) if cur > 0 else None,
                     "needed_width_internal_mm": round(ipc_width(cur, max_rise_C, copper_oz, True), 4) if cur > 0 else None,
                     "start": [round(pts[0][0], 3), round(pts[0][1], 3)], "end": [round(pts[-1][0], 3), round(pts[-1][1], 3)]}
            entry["index"] = len(track_out)
            net_track_list.append(entry)
            track_out.append(entry)
            if cur > 0 and rise > max_rise_C * (1.0 + 1e-9):
                warnings.append({"code": "track_hot", "level": "warning",
                                 "text": f"La pista de «{net}» en {layer} lleva {cur:.3g} A con {width:.3g} mm y sube {rise:.1f} °C (máximo {max_rise_C:g} °C).",
                                 "fix": f"Ensánchala a {needed:.2f} mm como mínimo, o reparte la corriente por más cobre.",
                                 "at": [net], "net": net, "layer": layer, "site_mm": [round(mx, 3), round(my, 3)],
                                 "width_mm": round(width, 4), "needed_width_mm": round(needed, 4), "current_A": round(cur, 4), "rise_C": round(rise, 2)})
        # Vías: resistencia, calor y aviso.
        for vi, via in enumerate(vias):
            cur = via_curr.get(vi, 0.0)
            layers_v = _via_layers(via, layers)
            full_gaps = max(1, len(layers) - 1)
            span = max(0, len(layers_v) - 1)
            length = float(copper.get("thickness_mm") or 1.6) * (span / full_gaps if span else 1.0)
            drill = float(via["drill"])
            rise = via_heat(cur, drill)
            area_mil2 = via_area_mm2(drill) / (MIL_MM * MIL_MM)
            max_i = IPC_K["internal"] * max_rise_C**0.44 * area_mil2**0.725
            needed_drill = via_drill_needed(cur, max_rise_C) if cur > 0 else 0.0
            needed_width = ipc_width(cur, max_rise_C, copper_oz, True) if cur > 0 else 0.0
            entry = {"index": vi, "net": net, "x": round(float(via["x"]), 3), "y": round(float(via["y"]), 3),
                     "size_mm": round(float(via["size"]), 4), "drill_mm": round(drill, 4), "layers": layers_v,
                     "resistance_ohm": round(rho * length / via_area_mm2(drill), 9),
                     "current_A": round(cur, 6), "rise_C": round(rise, 3), "max_current_A": round(max_i, 4),
                     "needed_drill_mm": round(needed_drill, 4) if cur > 0 else None,
                     "needed_width_mm": round(needed_width, 4) if cur > 0 else None}
            entry["index"] = len(via_out)
            via_out.append(entry)
            if cur > 0 and rise > max_rise_C * (1.0 + 1e-9):
                warnings.append({"code": "via_hot", "level": "warning",
                                 "text": f"La vía de «{net}» en ({via['x']:.2f}, {via['y']:.2f}) lleva {cur:.3g} A con taladro de {drill:.2f} mm y sube {rise:.1f} °C.",
                                 "fix": f"Pon más vías en paralelo, usa taladro de {needed_drill:.2f} mm o una pista de {needed_width:.2f} mm.",
                                 "at": [net], "net": net, "site_mm": [round(float(via["x"]), 3), round(float(via["y"]), 3)],
                                 "drill_mm": round(drill, 4), "needed_drill_mm": round(needed_drill, 4), "needed_width_mm": round(needed_width, 4),
                                 "current_A": round(cur, 4), "rise_C": round(rise, 2)})
        # Pads sin unir.
        for i in unconnected_pads:
            pad = pads[i]
            cur = abs(injections[i])
            needed = ipc_width(cur, max_rise_C, copper_oz, False) if cur > 0 else MIN_WIDTH_MM
            warnings.append({"code": "pad_unconnected", "level": "warning",
                             "text": f"El pad {pad.get('id')} de la red «{net}» en ({pad['x']:.2f}, {pad['y']:.2f}) no está unido a ninguna pista, vía ni zona de su red.",
                             "fix": f"Únelo con una pista de al menos {needed:.2f} mm a la red «{net}».",
                             "at": [str(pad.get("id"))], "net": net, "site_mm": [round(float(pad["x"]), 3), round(float(pad["y"]), 3)],
                             "needed_width_mm": round(needed, 3)})
        # Informe de zonas de esta red.
        for grid in nd["zone_grids"]:
            if grid.zone_index not in zone_reports:
                zone_global = copper.get("zones", [])[grid.zone_index] if grid.zone_index < len(copper.get("zones", [])) else {}
                info = {"index": grid.zone_index, "net": net, "layers": list(zone_global.get("layers", [])),
                        "cell_mm": round(grid.cell, 4), "nodes": len(grid.nodes), "from_outline": grid.from_outline}
                zone_reports[grid.zone_index] = info
            else:
                ze = zone_reports[grid.zone_index]
                if grid.cell < ze["cell_mm"]:
                    ze["cell_mm"] = round(grid.cell, 4)
                ze["nodes"] += len(grid.nodes)
        net_entry = {"net": net, "pads": [{"id": p.get("id"), "reference": p.get("reference"), "pin": p.get("pin"),
                                            "x": round(float(p["x"]), 3), "y": round(float(p["y"]), 3), "layers": p.get("layers")} for p in pads],
                     "resistance_ohm": (pairs_info[0]["resistance_ohm"] if len(pairs_info) == 1 else None),
                     "pairs": pairs_info, "tracks": net_track_list,
                     "unconnected_pads": [pads[i].get("id") for i in unconnected_pads]}
        if net not in {n["net"] for n in net_results}:
            net_results.append(net_entry)
        else:
            # Dos componentes del mismo nombre de red no debería pasar; se une la información.
            net_results[-1]["pairs"].extend(pairs_info)
    # Avisos de cortos entre redes distintas.
    warnings.extend(_short_warnings(copper, notes))
    for code, text, fix in build_warnings:
        warnings.append({"code": code, "level": "warning", "text": text, "fix": fix, "at": []})
    # Zonas reportadas.
    zones_out = []
    for zi, info in sorted(zone_reports.items()):
        zone = copper.get("zones", [])[zi] if zi < len(copper.get("zones", [])) else {}
        entry = {**info, "area_mm2": round(float(zone.get("area") or 0.0), 3),
                 "filled_mm2": round(float(zone.get("filled_area") or zone.get("area") or 0.0), 3)}
        zones_out.append(entry)
    out = {"nets": net_results, "tracks": track_out, "vias": via_out,
           "zones": zones_out, "warnings": warnings, "assumptions": notes}
    return out, zone_reports


def _components_of(count: int, edges: list[dict[str, Any]]) -> list[int]:
    parent = list(range(count))
    def find(a: int) -> int:
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a
    for e in edges:
        ra, rb = find(e["a"]), find(e["b"])
        if ra != rb:
            parent[max(ra, rb)] = min(ra, rb)
    roots = {}
    out = [0] * count
    for i in range(count):
        r = find(i)
        if r not in roots:
            roots[r] = len(roots)
        out[i] = roots[r]
    return out


def _short_warnings(copper: dict[str, Any], notes: list[str]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    tracks = [t for t in copper.get("tracks", []) if t.get("net")]
    if not tracks:
        return out
    boxes = [_bbox_of(_polyline_of(t)) for t in tracks]
    bins: dict[tuple[str, int, int], list[int]] = {}
    for i, track in enumerate(tracks):
        x0, y0, x1, y1 = boxes[i]
        w = float(track.get("width") or 0.0) / 2.0
        layer = str(track.get("layer") or "")
        for bx in range(int(math.floor((x0 - w) / 5.0)), int(math.floor((x1 + w) / 5.0)) + 1):
            for by in range(int(math.floor((y0 - w) / 5.0)), int(math.floor((y1 + w) / 5.0)) + 1):
                bins.setdefault((layer, bx, by), []).append(i)
    seen: set[tuple[int, int]] = set()
    for group in bins.values():
        for ai in range(len(group)):
            i = group[ai]
            ti, wi = tracks[i], float(tracks[i].get("width") or 0.0)
            pi = _polyline_of(ti)
            for bi in range(ai + 1, len(group)):
                j = group[bi]
                key = (i, j) if i < j else (j, i)
                if key in seen:
                    continue
                seen.add(key)
                tj, wj = tracks[j], float(tracks[j].get("width") or 0.0)
                if ti.get("net") == tj.get("net") or ti.get("layer") != tj.get("layer"):
                    continue
                if not _boxes_touch(boxes[i], boxes[j], (wi + wj) / 2.0 + 1e-4):
                    continue
                pj = _polyline_of(tj)
                hit = None
                for a, b in zip(pi, pi[1:], strict=False):
                    for c, d in zip(pj, pj[1:], strict=False):
                        dist, q1, _ = _segments_closest(a, b, c, d)
                        if dist <= (wi + wj) / 2.0 + 1e-4:
                            hit = q1
                            break
                    if hit:
                        break
                if hit:
                    out.append({"code": "copper_short", "level": "error",
                                "text": f"Las pistas de «{ti.get('net')}» y «{tj.get('net')}» se tocan en {ti.get('layer')} cerca de ({hit[0]:.2f}, {hit[1]:.2f}).",
                                "fix": "Separa las dos pistas o quita el cruce de una de las redes.",
                                "at": [str(ti.get("net")), str(tj.get("net"))],
                                "nets": [str(ti.get("net")), str(tj.get("net"))], "site_mm": [round(hit[0], 3), round(hit[1], 3)]})
    pads = [p for p in copper.get("pads", []) if p.get("net") and p.get("layers")]
    if pads:
        pboxes = [_pad_bbox(p) for p in pads]
        pbins: dict[tuple[str, int, int], list[int]] = {}
        for k, pad in enumerate(pads):
            x0, y0, x1, y1 = pboxes[k]
            for layer in pad.get("layers", []):
                for bx in range(int(math.floor(x0 / 5.0)), int(math.floor(x1 / 5.0)) + 1):
                    for by in range(int(math.floor(y0 / 5.0)), int(math.floor(y1 / 5.0)) + 1):
                        pbins.setdefault((str(layer), bx, by), []).append(k)
        for i, ti in enumerate(tracks):
            wi = float(ti.get("width") or 0.0)
            pi = _polyline_of(ti)
            layer = str(ti.get("layer") or "")
            x0, y0, x1, y1 = boxes[i]
            near: set[int] = set()
            for bx in range(int(math.floor((x0 - wi / 2.0) / 5.0)), int(math.floor((x1 + wi / 2.0) / 5.0)) + 1):
                for by in range(int(math.floor((y0 - wi / 2.0) / 5.0)), int(math.floor((y1 + wi / 2.0) / 5.0)) + 1):
                    near.update(pbins.get((layer, bx, by), ()))
            for k in sorted(near):
                pad = pads[k]
                if pad.get("net") == ti.get("net") or layer not in pad.get("layers", []):
                    continue
                if not _boxes_touch(boxes[i], pboxes[k], wi / 2.0 + 1e-4):
                    continue
                hit = None
                for a, b in zip(pi, pi[1:], strict=False):
                    candidates = [(pad["x"], pad["y"]), *_pad_contact_points(pad)]
                    for p in candidates:
                        _, q = _closest_on_segment(a, b, (p[0], p[1]))
                        if _point_pad_distance(pad, q[0], q[1]) <= wi / 2.0 + 1e-4:
                            hit = q
                            break
                    if hit:
                        break
                if hit:
                    out.append({"code": "copper_short", "level": "error",
                                "text": f"La pista de «{ti.get('net')}» en {ti.get('layer')} pisa el pad {pad.get('id')} de «{pad.get('net')}».",
                                "fix": "Mueve la pista o el pad para que no se toquen.",
                                "at": [str(ti.get("net")), str(pad.get("net"))],
                                "nets": [str(ti.get("net")), str(pad.get("net"))], "site_mm": [round(hit[0], 3), round(hit[1], 3)]})
        # Pads de redes distintas que se tocan.
        seen_pads: set[tuple[int, int]] = set()
        for group in pbins.values():
            for ai in range(len(group)):
                k = group[ai]
                for bi in range(ai + 1, len(group)):
                    m = group[bi]
                    pair = (k, m) if k < m else (m, k)
                    if pair in seen_pads:
                        continue
                    seen_pads.add(pair)
                    pa, pb = pads[k], pads[m]
                    if pa.get("net") == pb.get("net") or not (set(pa.get("layers", [])) & set(pb.get("layers", []))):
                        continue
                    if _boxes_touch(pboxes[k], pboxes[m], 1e-4) and _pads_touch(pa, pb):
                        x, y = (pa["x"] + pb["x"]) / 2.0, (pa["y"] + pb["y"]) / 2.0
                        out.append({"code": "copper_short", "level": "error",
                                    "text": f"Los pads {pa.get('id')} de «{pa.get('net')}» y {pb.get('id')} de «{pb.get('net')}» se tocan.",
                                    "fix": "Separa los dos pads o corrige la huella.", "at": [str(pa.get("net")), str(pb.get("net"))],
                                    "nets": [str(pa.get("net")), str(pb.get("net"))], "site_mm": [round(x, 3), round(y, 3)]})
        # Vías de una red que tocan pista o pad de otra.
        for via in copper.get("vias", []):
            if not via.get("net") or float(via.get("size") or 0.0) <= 0:
                continue
            vr = float(via["size"]) / 2.0
            vl = set(str(x) for x in via.get("layers", []))
            bx0, by0 = int(math.floor((via["x"] - vr) / 5.0)), int(math.floor((via["y"] - vr) / 5.0))
            bx1, by1 = int(math.floor((via["x"] + vr) / 5.0)), int(math.floor((via["y"] + vr) / 5.0))
            seen_v: set[int] = set()
            for layer in vl:
                for bx in range(bx0, bx1 + 1):
                    for by in range(by0, by1 + 1):
                        for i in bins.get((layer, bx, by), ()):
                            if i in seen_v:
                                continue
                            seen_v.add(i)
                            track = tracks[i]
                            if track.get("net") == via.get("net") or track.get("layer") != layer:
                                continue
                            w = float(track.get("width") or 0.0)
                            for a, b in zip(_polyline_of(track), _polyline_of(track)[1:], strict=False):
                                dist, _ = _closest_on_segment(a, b, (via["x"], via["y"]))
                                if dist <= w / 2.0 + vr + 1e-4:
                                    out.append({"code": "copper_short", "level": "error",
                                                "text": f"La vía de «{via.get('net')}» en ({via['x']:.2f}, {via['y']:.2f}) toca la pista de «{track.get('net')}».",
                                                "fix": "Separa la vía de esa pista o cambia una de las redes.",
                                                "at": [str(via.get("net")), str(track.get("net"))],
                                                "nets": [str(via.get("net")), str(track.get("net"))],
                                                "site_mm": [round(float(via["x"]), 3), round(float(via["y"]), 3)]})
                                    break
                        for k in pbins.get((layer, bx, by), ()):
                            pad = pads[k]
                            if pad.get("net") == via.get("net"):
                                continue
                            if _point_pad_distance(pad, via["x"], via["y"]) <= vr + 1e-4:
                                out.append({"code": "copper_short", "level": "error",
                                            "text": f"La vía de «{via.get('net')}» en ({via['x']:.2f}, {via['y']:.2f}) toca el pad {pad.get('id')} de «{pad.get('net')}».",
                                            "fix": "Separa la vía de ese pad o cambia una de las redes.",
                                            "at": [str(via.get("net")), str(pad.get("net"))],
                                            "nets": [str(via.get("net")), str(pad.get("net"))],
                                            "site_mm": [round(float(via["x"]), 3), round(float(via["y"]), 3)]})
    return out


def analyze(board_or_copper: Any, currents: dict[str, float] | None = None, *, copper_oz: float = 1.0,
            temperature_C: float = 20.0, supply_V: float = 5.0, max_rise_C: float = 20.0,
            mesh_mm: float | None = None, refine: bool = True, source: str = "parametros", job=None) -> dict[str, Any]:
    """Analiza el cobre de una placa. Devuelve un borrador con redes, pistas, vías, zonas, avisos y supuestos."""
    copper = _copper_input(board_or_copper)
    currents = {str(k): float(v) for k, v in (currents or {}).items()}
    if any(not math.isfinite(v) for v in currents.values()):
        raise A3DError("copper_invalid", "Una corriente no es un número finito.", status=422, hint="Revisa `currents`.")
    if copper_oz <= 0 or not math.isfinite(copper_oz):
        raise A3DError("copper_invalid", "El cobre en onzas tiene que ser mayor que cero.", status=422, hint="Usa 1 oz o el grosor de tu placa.")
    if max_rise_C <= 0 or supply_V <= 0 or not math.isfinite(max_rise_C) or not math.isfinite(supply_V):
        raise A3DError("copper_invalid", "La subida máxima y la tensión de alimentación tienen que ser positivas.", status=422,
                       hint="Revisa `max_rise_C` y `supply_V`.")
    if temperature_C <= -273.15 or not math.isfinite(temperature_C):
        raise A3DError("copper_invalid", "La temperatura del cobre no es válida.", status=422, hint="Pon una temperatura en °C.")
    if float(copper.get("thickness_mm") or 1.6) <= 0:
        raise A3DError("copper_invalid", "La placa no tiene grosor positivo.", status=422, hint="Corrige el grosor de la placa en KiCad.")
    if not copper.get("pads") and not copper.get("tracks") and not copper.get("vias") and not copper.get("zones"):
        raise A3DError("board_empty", "La placa no tiene pads, pistas, vías ni zonas de cobre.", status=422,
                       hint="Revisa que el archivo .kicad_pcb sea el correcto y vuelve a importarlo.")
    if mesh_mm is not None and mesh_mm <= 0:
        raise A3DError("mesh_too_fine", "`mesh_mm` tiene que ser mayor que cero.", status=422, hint="Usa un valor como 0.5 o 1 mm.")
    if refine and mesh_mm is not None and mesh_mm / 2.0 < 0.02:
        refine = False
    base, base_zones = _analyze_once(copper, currents, source=source, copper_oz=copper_oz, temperature_C=temperature_C,
                                     supply_V=supply_V, max_rise_C=max_rise_C, mesh_mm=mesh_mm, scale=1.0, job=job)
    mesh_info: dict[str, Any] = {"cell_mm": None, "refined_cell_mm": None, "change_percent": None, "refined": False,
                                 "zones": []}
    if base_zones:
        cells = sorted({z["cell_mm"] for z in base["zones"] if z.get("cell_mm")})
        mesh_info["cell_mm"] = cells[0] if len(cells) == 1 else cells
        total_nodes = sum(int(z.get("nodes") or 0) for z in base["zones"])
        if refine and total_nodes > 8000:
            refine = False
            mesh_info["note"] = f"No se afinó la malla: la zona ya tiene {total_nodes} celdas y afinarla multiplicaría el cálculo."
        if refine:
            try:
                fine, _ = _analyze_once(copper, currents, source=source, copper_oz=copper_oz, temperature_C=temperature_C,
                                        supply_V=supply_V, max_rise_C=max_rise_C, mesh_mm=mesh_mm, scale=0.5, job=job)
                mesh_info["refined"] = True
                fcells = sorted({z["cell_mm"] for z in fine["zones"] if z.get("cell_mm")})
                mesh_info["refined_cell_mm"] = fcells[0] if len(fcells) == 1 else fcells
                changes = []
                drops = []
                for n0 in base["nets"]:
                    n1 = next((x for x in fine["nets"] if x["net"] == n0["net"]), None)
                    if n1 and len(n0["pairs"]) == len(n1["pairs"]):
                        for p0, p1 in zip(n0["pairs"], n1["pairs"], strict=True):
                            if p0.get("resistance_ohm") and p1.get("resistance_ohm"):
                                changes.append(abs(p1["resistance_ohm"] - p0["resistance_ohm"]) / max(abs(p0["resistance_ohm"]), 1e-15) * 100.0)
                            if p0.get("drop_V") is not None and p1.get("drop_V") is not None:
                                drops.append(abs(p1["drop_V"] - p0["drop_V"]) / max(abs(p0["drop_V"]), 1e-15) * 100.0 if p0["drop_V"] > 1e-12 else 0.0)
                pct = max(changes + drops) if changes or drops else 0.0
                mesh_info["change_percent"] = round(pct, 4)
                for z in base["zones"]:
                    zf = next((x for x in fine["zones"] if x["index"] == z["index"]), None)
                    z["refined_cell_mm"] = zf["cell_mm"] if zf else None
                    z["change_percent"] = round(pct, 4)
                for z in fine["zones"]:
                    z["change_percent"] = round(pct, 4)
            except A3DError as exc:
                mesh_info["note"] = f"No se afinó la malla: {exc.message}"
        else:
            mesh_info["note"] = "No se afinó la malla por petición o por ser ya demasiado fina."
    # Añadir a las zonas el cambio y las celdas finas.
    for z in base["zones"]:
        z.setdefault("refined_cell_mm", None)
        z.setdefault("change_percent", mesh_info.get("change_percent"))
    mesh_info["zones"] = [{k: z.get(k) for k in ("index", "net", "layers", "cell_mm", "refined_cell_mm", "nodes",
                                                  "from_outline", "change_percent", "area_mm2", "filled_mm2")} for z in base["zones"]]
    copper_thickness = thickness_mm(copper_oz)
    result = {
        "draft": True, "note": NOTE, "limitations": list(LIMITATIONS),
        "board": {"file": None, "thickness_mm": round(float(copper.get("thickness_mm") or 1.6), 4),
                  "copper_layers": list(copper.get("layers") or ["F.Cu", "B.Cu"]), "copper_oz": float(copper_oz),
                  "copper_thickness_mm": round(copper_thickness, 5), "temperature_C": float(temperature_C),
                  "supply_V": float(supply_V), "max_rise_C": float(max_rise_C),
                  "sheet_resistance_ohm": round(rho_at(temperature_C) / copper_thickness, 9)},
        "constants": {"copper_resistivity_ohm_mm_20C": RHO20, "temperature_coefficient_per_C": ALPHA_CU, "oz_mm": OZ_MM,
                      "mil_mm": MIL_MM, "via_plating_mm": PLATING_MM,
                      "ipc2221": {"external_k": IPC_K["external"], "internal_k": IPC_K["internal"], "area_unit": "mil²",
                                  "rise_unit": "°C", "assumed": IPC_ASSUMED,
                                  "source": "constantes conocidas de IPC-2221; no se ha leído la norma aquí"}},
        "currents": {"source": source, "by_entry": {k: round(v, 6) for k, v in currents.items()}},
        "nets": base["nets"], "tracks": base["tracks"], "vias": base["vias"], "zones": base["zones"],
        "mesh": mesh_info,
        "warnings": sorted(base["warnings"], key=lambda w: 0 if w.get("level") == "error" else 1),
        "assumptions": [*dict.fromkeys(base["assumptions"]), "Los pads son conductores ideales.",
                        "Las pistas son líneas de resistencia repartida por su largo.",
                        "Las constantes de IPC-2221 y el baño de las vías son supuestos."],
    }
    return result


# Alias cortos para quien use las cuentas desde fuera del comando.
ipc_2221 = ipc_rise
copper_resistance = track_resistance


# --- ngspice opcional para comparar la malla -------------------------------------------------------

_FORBIDDEN = (".control", ".endc", ".include", ".inc", ".lib", "shell")


def ngspice_reject(netlist: str) -> str:
    """Rechaza un netlist con órdenes que darían acceso a archivos o al sistema; solo vale una lista pasiva."""
    for line in netlist.splitlines():
        low = line.strip().lower()
        if any(low.startswith(word) or f" {word}" in low for word in _FORBIDDEN):
            raise A3DError("ngspice_forbidden", f"El netlist de ngspice lleva una orden no permitida: «{line.strip()[:80]}».", status=422,
                           hint="Solo se admiten elementos pasivos y análisis básicos, sin .control, .include, .lib ni shell.")
    return netlist


def run_ngspice(netlist: str, library: str | None = None) -> str:
    """Ejecuta un netlist en libngspice cargada con ctypes. Sin AGENT3D_NGSPICE (o `library`) se niega."""
    ngspice_reject(netlist)
    path = library or os.environ.get("AGENT3D_NGSPICE")
    if not path:
        raise A3DError("ngspice_missing", "Falta la ruta de libngspice en AGENT3D_NGSPICE.", status=422,
                       hint="Define AGENT3D_NGSPICE con la ruta de la biblioteca de ngspice.")
    lib = ctypes.CDLL(path)
    buf: list[str] = []
    send_char = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_void_p)
    send_stat = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_void_p)
    exit_cb = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_void_p)
    bg_cb = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_void_p)
    def on_char(s, _n, _p):
        if s:
            buf.append(s.decode("utf-8", "replace"))
        return 0
    def on_stat(s, _n, _p):
        if s:
            buf.append(s.decode("utf-8", "replace"))
        return 0
    def on_exit(_code, _quit, _ident, _p):
        return 0
    def on_bg(_running, _ident, _p):
        return 0
    callbacks = (send_char(on_char), send_stat(on_stat), exit_cb(on_exit), bg_cb(on_bg))
    try:
        lib.ngSpice_Init.argtypes = [send_char, send_stat, exit_cb, ctypes.c_void_p, ctypes.c_void_p, bg_cb, ctypes.c_void_p]
        lib.ngSpice_Init.restype = ctypes.c_int
        lib.ngSpice_Init(callbacks[0], callbacks[1], callbacks[2], None, None, callbacks[3], None)
    except AttributeError:
        pass
    lines = ["Agent3D copper"] + [line for line in netlist.splitlines() if line.strip() and line.strip().lower() != ".end"] + [".end"]
    arr = (ctypes.c_char_p * (len(lines) + 1))(*(line.encode("utf-8") for line in lines), None)
    try:
        lib.ngSpice_Circ.argtypes = [ctypes.POINTER(ctypes.c_char_p)]
        lib.ngSpice_Circ.restype = ctypes.c_int
        lib.ngSpice_Circ(arr)
        lib.ngSpice_Command.argtypes = [ctypes.c_char_p]
        lib.ngSpice_Command.restype = ctypes.c_int
        lib.ngSpice_Command(b"run")
        lib.ngSpice_Command(b"print all")
    except AttributeError as exc:
        raise A3DError("ngspice_missing", f"La biblioteca «{Path(path).name}» no expone la API de ngspice.", status=422,
                       hint="Apunta AGENT3D_NGSPICE a libngspice compartida.") from exc
    # Las llamadas de ctypes mantienen vivas las devoluciones de llamada hasta aquí.
    _ = callbacks
    return "".join(buf)


# --- Comando ---------------------------------------------------------------------------------------

class BoardCheckParams(Params):
    copper_oz: float = Field(1.0, gt=0, le=20, description="Cobre, onzas")
    temperature_C: float = Field(20.0, ge=-40, le=200, description="Cobre, °C")
    supply_V: float = Field(5.0, gt=0, le=1000, description="Alimentación, V")
    max_rise_C: float = Field(20.0, gt=0, le=200, description="Subida admitida, °C")
    currents: dict[str, float] = Field({}, description="A por componente.PIN o red. Vacío = los de la simulación")
    mesh_mm: float | None = Field(None, gt=0, le=20, description="Celda de las zonas, mm")
    refine: bool = Field(True, description="Repite con media celda")
    rise_ns: float | None = Field(None, ge=0.005, le=1000, description="Flanco, ns: mira solo señales rápidas")
    nets: list[str] = Field([], max_length=200, description="Redes rápidas; vacío, todas")
    driver_ohm: float = Field(25.0, gt=0, le=10_000, description="Resistencia de quien manda")


@command("electronics.board_check", "Comprobar pistas y cobre", kind="query", job=True,
         examples=[{"currents": {"VCC": 1.0}}])
def board_check(ctx: Context, p: BoardCheckParams) -> dict[str, Any]:
    """Caída de tensión y calor del cobre de la placa importada, o sus señales rápidas (`rise_ns`), con avisos.
    Los avisos dicen red, sitio y ancho necesario. Con `rise_ns`: impedancia, retardo, rebote y desajuste de pares. Borrador: IPC-2221, sin interferencias. Sin corrientes no hay caídas ni calor."""
    ctx.job.info.draft = True
    data = load(ctx.doc)
    copper = data.board.get("copper") if isinstance(data.board, dict) else None
    if not copper:
        raise A3DError("no_board", "Este proyecto no tiene una placa de KiCad con su cobre.", status=422,
                       hint="Impórtala con electronics.import_board.")
    if p.rise_ns is not None:
        from .signals import analyze as fast

        return fast(copper, rise_ns=p.rise_ns, nets=p.nets, volts=p.supply_V, driver_ohm=p.driver_ohm, job=ctx.job)
    source = "parametros" if p.currents else "ninguna"
    currents = dict(p.currents)
    if not currents:
        try:
            from . import running
            live, bench = running(ctx.app)
            with live.cond:
                peaks = dict(bench.grid.peaks)
            current_circuit = Circuit(data)
            currents = live_currents(data, current_circuit, copper, peaks)
            source = "simulacion"
        except A3DError:
            pass
    result = analyze(copper, currents, copper_oz=p.copper_oz, temperature_C=p.temperature_C, supply_V=p.supply_V,
                     max_rise_C=p.max_rise_C, mesh_mm=p.mesh_mm, refine=p.refine, source=source, job=ctx.job)
    result["board"]["file"] = data.board.get("file")
    result["board"]["sha256"] = data.board.get("sha256")
    result["currents"]["by_entry"] = {k: round(v, 6) for k, v in currents.items()}
    result["currents"]["source"] = source
    try:
        from .net import review
        assembly = review(data, ctx.doc)
    except Exception:
        assembly = []
    result["assembly_warnings"] = assembly
    for warn in assembly:
        if warn.get("level") == "error":
            result["warnings"].append({**warn, "source": "assembly"})
    ctx.job.progress(0.98, "Ordenando resultados")
    return result
