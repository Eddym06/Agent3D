"""El calor de una placa entera: sale de cada pieza al aire y a la placa, se reparte por el cobre y calienta a las vecinas.

La placa es una rejilla de una capa: lo que conduce cada celda es su FR4 más el cobre que tenga de verdad (pistas, zonas y pads de KiCad).
Cada pieza es un punto con dos salidas, el aire y las celdas de sus pads. Es lineal: la matriz se factoriza una vez y cada paso es una
sustitución, así que cuesta mucho menos de un milisegundo. Las cifras de los encapsulados son típicas: es una estimación, no una medida.
"""

from __future__ import annotations

import base64
import re
from typing import Any, NamedTuple

import numpy as np
from PIL import Image, ImageDraw
from scipy.sparse import coo_matrix, csc_matrix, diags
from scipy.sparse.linalg import splu

ROOM, HOTTEST = 25.0, 300.0  # °C: el aire, y hasta dónde se cuenta (antes ya se habría quemado)
CELLS = 1600
FINE = 4  # píxeles por lado de celda al medir el cobre
FR4_K, COPPER_K = 0.8, 390.0  # W/(m·K), a lo largo de la placa
FR4_C = 1850 * 1100.0  # J/(m³·K)
COPPER_C = 8960 * 385.0
COPPER_M = 35e-6  # 1 oz por capa
STILL_AIR = 10.0  # W/(m²·K) por cara: aire quieto más radiación a pocas decenas de grados


class Package(NamedTuple):
    """`ja`: K/W al aire, suelto sobre poco cobre. `air` y `board`: las dos salidas por separado. `heat`: J/K."""

    ja: float
    air: float
    board: float
    heat: float

    def scaled(self, ja: float) -> Package:
        """Con otra cifra de hoja. Nunca menos de la mitad: las hojas miden a veces sobre una placa llena de cobre."""
        times = min(max(ja / self.ja, 0.5), 3.0)
        return self._replace(ja=self.ja * times, air=self.air * times, board=self.board * times)


# Encapsulado de KiCad → cifras típicas, no las de cada pieza
PACKAGES = [(re.compile(p, re.IGNORECASE), Package(*x)) for p, x in (
    (r"TO-?(247|3P|264)", (40, 48, 240, 5.0)), (r"TO-?(220|218)", (62, 78, 270, 1.6)), (r"TO-?263|D2PAK", (62, 300, 3, 1.2)), (r"TO-?252|DPAK", (75, 500, 5, 0.4)), (r"TO-?126", (100, 125, 400, 0.4)),
    (r"TO-?92", (200, 280, 500, 0.1)), (r"SOT-?223", (110, 900, 15, 0.12)), (r"SOT-?89", (125, 1500, 25, 0.06)), (r"SOT-?[2-9]\d\d?|SC-?\d\d", (300, 5000, 110, 0.015)),
    (r"SOIC|SO-8|SOP|TSSOP|MSOP", (125, 900, 40, 0.08)), (r"[QD]FN|WSON|VSON|PowerPAK", (60, 2000, 8, 0.05)), (r"[TL]?QFP", (60, 250, 25, 0.5)), (r"BGA", (30, 100, 8, 1.0)), (r"DIP-", (100, 180, 200, 0.8)),
    (r"_0201_", (600, 20000, 200, 0.0005)), (r"_0402_", (400, 10000, 120, 0.002)), (r"_0603_", (300, 5000, 90, 0.006)), (r"_0805_", (220, 3000, 60, 0.015)), (r"_1206_", (160, 1800, 45, 0.03)), (r"_(2010|2512)_", (80, 700, 25, 0.12)),
    (r"R_Axial", (150, 200, 500, 0.2)), (r"DO-?(41|201)", (90, 200, 120, 0.2)), (r"D_SM[ABC]", (90, 900, 25, 0.1)), (r"DO-?35|SOD", (300, 700, 350, 0.03)), (r"LED_D", (250, 500, 400, 0.15)), (r"L_", (80, 400, 40, 0.5)),
)]


def package_of(footprint: str) -> Package | None:
    name = footprint.rpartition(":")[2]
    return next((p for how, p in PACKAGES if how.search(name)), None)


def _coverage(copper: dict[str, Any], low: np.ndarray, cell: float, nx: int, ny: int) -> np.ndarray:
    """Cuánto cobre hay en cada celda, sumando las capas: 1 es una capa llena."""
    layers = list(copper.get("layers") or ["F.Cu", "B.Cu"])
    scale = FINE / cell
    images = {name: Image.new("1", (nx * FINE, ny * FINE)) for name in layers}
    pens = {name: ImageDraw.Draw(im) for name, im in images.items()}
    at = lambda points: [((x - low[0]) * scale, (y - low[1]) * scale) for x, y in points]  # noqa: E731

    def on(names: list[str]) -> list[Any]:
        found = set()
        for name in names:
            found |= set(layers) if name == "*.Cu" else {"F.Cu", "B.Cu"} & set(layers) if name == "F&B.Cu" else {name} & set(layers)
        return [pens[n] for n in found]

    for t in copper.get("tracks") or []:
        points = [t["start"], *([t["mid"]] if t.get("mid") else []), t["end"]]
        for pen in on([t["layer"]]):
            pen.line(at(points), fill=1, width=max(round(t["width"] * scale), 1))
    for z in copper.get("zones") or []:
        for loop in z.get("filled_polygons") or []:
            if len(loop) > 2:
                for pen in on(z["layers"]):
                    pen.polygon(at(loop), fill=1)
    for p in copper.get("pads") or []:
        half = max(p["size"]) / 2 * 0.85
        for pen in on(p["layers"]):
            pen.rectangle([*at([(p["x"] - half, p["y"] - half)])[0], *at([(p["x"] + half, p["y"] + half)])[0]], fill=1)
    total = np.zeros((ny, nx))
    for im in images.values():
        total += np.asarray(im, float).reshape(ny, FINE, nx, FINE).mean(axis=(1, 3))
    return total


class Warmth:
    """`pieces`: id → (encapsulado, centro x y en la placa, pads `(x, y, área)`), en mm."""

    def __init__(self, copper: dict[str, Any], thickness: float, pieces: dict[str, tuple[Package, tuple[float, float], list[tuple[float, float, float]]]],
                 outline: list[list[float]] | None = None, air: float = STILL_AIR, cells: int = CELLS) -> None:
        ends = [p for t in copper.get("tracks") or [] for p in (t["start"], t["end"])] + [(p["x"], p["y"]) for p in copper.get("pads") or []]
        ends += [p for z in copper.get("zones") or [] for loop in z.get("polygons") or [] for p in loop]
        edge = np.array(outline or ends, float)
        low, high = edge.min(axis=0) - (0 if outline else 1), edge.max(axis=0) + (0 if outline else 1)
        # Un archivo puede traer más de una placa: lo que cae fuera del contorno principal es otra
        far = np.array([p for p in ends if not (low[0] - 0.5 <= p[0] <= high[0] + 0.5 and low[1] - 0.5 <= p[1] <= high[1] + 0.5)], float).reshape(-1, 2)
        other = (far.min(axis=0) - 1, far.max(axis=0) + 1) if len(far) else None
        if other:
            low, high = np.minimum(low, other[0]), np.maximum(high, other[1])
        self.cell = cell = max(float(np.sqrt(np.prod(high - low) / cells)), 0.4)
        self.nx, self.ny = nx, ny = [max(int(np.ceil(round(x / cell, 6))), 1) for x in high - low]
        self.low = low
        inside = np.ones((ny, nx), bool)
        if outline:
            image = Image.new("1", (nx, ny))
            put = lambda p: ((p[0] - low[0]) / cell - 0.5, (p[1] - low[1]) / cell - 0.5)  # noqa: E731
            ImageDraw.Draw(image).polygon([put(p) for p in outline], fill=1, outline=1)
            if other:
                ImageDraw.Draw(image).rectangle([*put(other[0]), *put(other[1])], fill=1)
            inside = np.asarray(image).copy()
        self.inside = inside
        cover = _coverage(copper, low, cell, nx, ny)
        self.index = np.full((ny, nx), -1)
        self.index[inside] = np.arange(inside.sum())
        self.plate = int(inside.sum())
        area, thick = (cell * 1e-3) ** 2, thickness * 1e-3
        sheet = FR4_K * thick + COPPER_K * COPPER_M * cover
        rows, cols, vals = [], [], []

        def join(a: np.ndarray, b: np.ndarray, g: np.ndarray) -> None:
            rows.extend((a, b, a, b))
            cols.extend((a, b, b, a))
            vals.extend((g, g, -g, -g))

        for one, two in (((slice(None), slice(None, -1)), (slice(None), slice(1, None))), ((slice(None, -1), slice(None)), (slice(1, None), slice(None)))):
            both = inside[one] & inside[two]
            a, b = sheet[one][both], sheet[two][both]
            join(self.index[one][both], self.index[two][both], 2 * a * b / (a + b))
        self.ids = list(pieces)
        n = self.plate + len(pieces)
        capacity, loss = np.zeros(n), np.zeros(n)
        capacity[: self.plate] = (area * (FR4_C * thick + COPPER_C * COPPER_M * cover))[inside]
        loss[: self.plate] = 2 * air * area
        for k, (kind, center, pads) in enumerate(pieces.values()):
            node = self.plate + k
            capacity[node], loss[node] = kind.heat, 1 / kind.air
            legs: dict[int, float] = {}
            for x, y, size in pads or [(*center, 1.0)]:
                legs[self._cell(x, y)] = legs.get(self._cell(x, y), 0.0) + size
            total = sum(legs.values())
            for at, size in legs.items():
                join(np.array([node]), np.array([at]), np.array([size / total / kind.board]))
        joined = coo_matrix((np.concatenate(vals), (np.concatenate(rows), np.concatenate(cols))), shape=(n, n)) if vals else csc_matrix((n, n))
        self.flow = (joined + diags(loss)).tocsc()
        self.capacity = capacity
        self.rise = np.zeros(n)  # grados por encima del aire
        self._solvers: dict[float, Any] = {}

    def _cell(self, x: float, y: float) -> int:
        ix = min(max(int((x - self.low[0]) / self.cell), 0), self.nx - 1)
        iy = min(max(int((y - self.low[1]) / self.cell), 0), self.ny - 1)
        if self.index[iy, ix] >= 0:
            return int(self.index[iy, ix])
        ys, xs = np.nonzero(self.inside)
        return int(self.index[ys[k := int(np.argmin((ys - iy) ** 2 + (xs - ix) ** 2))], xs[k]])

    def _solver(self, dt: float) -> Any:
        """`dt` infinito: donde acaba. Se guardan pocas: solo cambia al acelerar el reloj del calor."""
        if dt not in self._solvers:
            if len(self._solvers) > 3:
                self._solvers.clear()
            self._solvers[dt] = splu((self.flow + diags(self.capacity / dt)).tocsc() if np.isfinite(dt) else self.flow)
        return self._solvers[dt]

    def _power(self, watts: dict[str, float]) -> np.ndarray:
        p = np.zeros(len(self.rise))
        p[self.plate :] = [watts.get(i, 0.0) for i in self.ids]
        return p

    def step(self, watts: dict[str, float], dt: float) -> dict[str, float]:
        """Avanza `dt` segundos y devuelve los grados de cada pieza."""
        self.rise = np.minimum(self._solver(dt).solve(self._power(watts) + self.capacity / dt * self.rise), HOTTEST - ROOM)
        return self.temps()

    def settled(self, watts: dict[str, float]) -> dict[str, float]:
        """A cuántos grados acabaría cada pieza si siguiera gastando esto. De una vez, sin esperar."""
        rise = np.minimum(self._solver(np.inf).solve(self._power(watts)), HOTTEST - ROOM)
        return dict(zip(self.ids, (rise[self.plate :] + ROOM).tolist(), strict=True))

    def temps(self) -> dict[str, float]:
        return dict(zip(self.ids, (self.rise[self.plate :] + ROOM).tolist(), strict=True))

    def take(self, old: Warmth) -> None:
        """Hereda los grados de antes de tocar el montaje."""
        if old.plate == self.plate and old.cell == self.cell:
            self.rise[: self.plate] = old.rise[: self.plate]
        was = old.temps()
        for k, cid in enumerate(self.ids):
            self.rise[self.plate + k] = was.get(cid, ROOM) - ROOM

    def picture(self) -> dict[str, Any]:
        """La placa para dibujarla: un byte por celda, de `ROOM` a `top`; 0 es fuera."""
        rise = self.rise[: self.plate]
        top = max(float(rise.max(initial=0.0)), 1.0)
        cells = np.zeros(self.inside.shape, np.uint8)
        cells[self.inside] = 1 + np.round(np.clip(rise / top, 0, 1) * 254).astype(np.uint8)
        return {"nx": self.nx, "ny": self.ny, "cell_mm": round(self.cell, 5), "x": round(float(self.low[0]), 4), "y": round(float(self.low[1]), 4), "top_C": round(ROOM + top, 2),
                "cells": base64.b64encode(cells.tobytes()).decode()}
