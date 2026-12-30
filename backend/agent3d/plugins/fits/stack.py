"""La suma de errores de un mecanismo: ¿entra todo a la vez, y con qué margen?

Cada eje dentro de su agujero puede moverse lo que da su holgura. Una pieza que toca varias a la vez solo entra si hay una postura que valga para todas.
Se escribe así: cada pieza se mueve un poco (tres avances y tres giros pequeños) y cada ajuste pide que el eje no se salga de su agujero más de `t`. El menor
`t` posible es un programa lineal: negativo, sobra ese hueco por lado en el ajuste más justo; positivo, falta. Repitiéndolo con errores al azar en cada
agujero y cada eje sale cuántos conjuntos de cada cien montarían, y los precios del programa dicen qué medida manda.

`t` es una función convexa de los errores, así que el peor caso está en una esquina: se busca subiendo por esos precios.
"""

from __future__ import annotations

import math
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from typing import Any

import numpy as np
from scipy.optimize import linprog
from scipy.sparse import coo_matrix, csr_matrix

from ...core.geometry import GeometryStore
from ...core.materials import PRINTED, family
from ...core.models import Document, Part
from ...core.project import clone_document
from ..assembly.bounds import world_bounds
from ..verify.gaps import Shapes, cylinder_gaps

SIDES = 16  # Lados del polígono con el que se escribe «no más lejos que la holgura»: en sus esquinas deja pasar un 2 % de más
REACH = 1.0  # mm por lado: más hueco que esto no es un ajuste
GIVE = 0.15  # Lo que cede, por lado, un ajuste a presión o una rosca antes de contar como que no entra
BUDGET = 25.0  # Segundos de sorteo
HANDS = 4
# (posición, diámetro) en ± mm. Puntos de partida de Agent3D, sin fuente publicada: mandan los que dé quien llama.
MADE = {"print": (0.15, 0.10), "cut": (0.10, 0.10), "make": (0.05, 0.05), "buy": (0.02, 0.02)}
GROWS = 0.001  # Y un milímetro por metro, según lo lejos que esté el agujero del centro de su pieza


@dataclass
class Fit:
    shaft: str
    hole: str
    spots: list[np.ndarray]  # Los dos extremos del tramo en que se enfrentan
    axis: np.ndarray
    play: float  # Por lado, centrado
    off: np.ndarray  # Lo descentrado que está el eje en el diseño
    diameter: float
    bore: float
    tight: bool
    size_of: tuple[int, int] = (0, 0)  # Qué error de diámetro es el del eje y el del agujero
    spot_of: tuple[int, int] = (0, 0)  # Y qué error de posición


@dataclass
class Chain:
    """Piezas unidas por ajustes, con su programa ya escrito: solo cambia el lado derecho con cada sorteo."""

    parts: list[str]
    fits: list[Fit]
    rows: csr_matrix
    base: np.ndarray
    errors: np.ndarray  # Cuánto cambia cada fila por mm de cada error
    limits: np.ndarray  # ± mm de cada error
    names: list[dict[str, Any]]
    centers: dict[str, np.ndarray] = field(default_factory=dict)

    @property
    def wide(self) -> int:
        return 6 * len(self.parts)

    def solve(self, e: np.ndarray, cost: np.ndarray | None = None, slack: float | None = None) -> tuple[float, np.ndarray]:
        """El menor hueco que falta (o lo que pida `cost`, con el hueco fijado) y los precios de cada fila."""
        bounds = [(-5.0, 5.0)] * 3 + [(-0.2, 0.2)] * 3
        c = np.append(np.zeros(self.wide), 1.0) if cost is None else np.append(cost, 0.0)
        last = (None, None) if slack is None else (slack, slack)
        out = linprog(c, A_ub=self.rows, b_ub=self.base + self.errors @ e, bounds=[*bounds * len(self.parts), last], method="highs")
        if out.status != 0:
            return math.inf, np.zeros(len(self.base))
        return float(out.fun), np.asarray(out.ineqlin.marginals)


def tolerance(part: Part, given: dict[str, float | None]) -> tuple[float, float, str]:
    """(posición, diámetro) en ± mm y cómo se hace. Lo que da quien llama vale para lo que fabrica él, no para lo comprado."""
    way = part.supply or ("print" if part.material is None or family(part.material) in PRINTED else "make")
    spot, size = MADE[way]
    if way != "buy":
        spot, size = (spot if (v := given.get("position")) is None else v), (size if (v := given.get("size")) is None else v)
    return spot, size, way


def find(doc: Document, store: GeometryStore, only: set[str] | None, tick: Callable[[float], None]) -> list[Fit]:
    """Los ajustes de eje en agujero del conjunto montado."""
    shapes, ids = Shapes(doc, store), [p for p in doc.parts if only is None or p in only]
    box = {p: world_bounds(store, [doc.parts[p]]) for p in ids}
    out: list[Fit] = []
    for n, a in enumerate(ids):
        tick(n / max(len(ids), 1))
        for b in ids[n + 1 :]:
            if any(box[a][0][k] > box[b][1][k] + REACH or box[b][0][k] > box[a][1][k] + REACH for k in range(3)):
                continue
            for g in cylinder_gaps(shapes, a, b, REACH):
                shaft, hole = (a, b) if g.shaft_in == a else (b, a)
                at = next(c for c in shapes.cylinders(hole) if c.faces == (g.faces_a if hole == a else g.faces_b))
                pin = next(c for c in shapes.cylinders(shaft) if c.faces == (g.faces_a if shaft == a else g.faces_b))
                middle = at.origin + at.axis * float((g.point - at.origin) @ at.axis)
                way = pin.origin - at.origin
                play = at.radius - pin.radius
                out.append(Fit(shaft, hole, [middle - at.axis * g.length / 2, middle + at.axis * g.length / 2], at.axis, play, way - at.axis * float(way @ at.axis),
                               2 * pin.radius, 2 * at.radius, play < 0.02))
    return out


def chains(doc: Document, store: GeometryStore, fits: list[Fit], given: dict[str, float | None]) -> list[Chain]:
    """Junta los ajustes que comparten piezas y escribe el programa de cada grupo."""
    root: dict[str, str] = {}

    def top(x: str) -> str:
        while root.get(x, x) != x:
            x = root[x]
        return x

    for f in fits:
        root[top(f.shaft)] = top(f.hole)
    groups: dict[str, list[Fit]] = {}
    for f in fits:
        groups.setdefault(top(f.hole), []).append(f)
    return [_write(doc, store, g, given) for g in groups.values()]


def _write(doc: Document, store: GeometryStore, fits: list[Fit], given: dict[str, float | None]) -> Chain:
    parts = list(dict.fromkeys(p for f in fits for p in (f.shaft, f.hole)))
    centers = {}
    for p in parts:
        low, high = world_bounds(store, [doc.parts[p]])
        centers[p] = (np.array(low) + np.array(high)) / 2
    limits: list[float] = []
    names: list[dict[str, Any]] = []
    lines: list[tuple[str, np.ndarray, np.ndarray, int]] = []  # Los ejes que ya tienen error de posición: lo que está en la misma línea sale junto
    sizes: dict[tuple[str, float], int] = {}

    def position(pid: str, spot: np.ndarray, axis: np.ndarray, across: np.ndarray, up: np.ndarray) -> int:
        for q, o, w, k in lines:
            if q == pid and abs(w @ axis) > 1 - 1e-6 and np.linalg.norm(np.cross(w, spot - o)) < 0.02:
                return k
        reach = spot - centers[pid]
        most = tolerance(doc.parts[pid], given)[0] + GROWS * float(np.linalg.norm(reach - axis * float(reach @ axis)))
        k = len(limits)
        limits.extend([most, most])
        names.extend({"part": pid, "what": "position", "way": w, "at": spot} for w in (across, up))
        lines.append((pid, spot, axis, k))
        return k

    def size(pid: str, diameter: float) -> int:
        key = (pid, round(diameter, 3))
        if key not in sizes:
            sizes[key] = len(limits)
            limits.append(tolerance(doc.parts[pid], given)[1])
            names.append({"part": pid, "what": "diameter", "diameter": diameter})
        return sizes[key]

    index = {p: 6 * i for i, p in enumerate(parts)}
    slack = 6 * len(parts)
    angles = 2 * math.pi * np.arange(SIDES) / SIDES
    r_, c_, v_, base = [], [], [], []
    er, ec, ev = [], [], []
    for f in fits:
        u = np.cross(f.axis, [1, 0, 0] if abs(f.axis[0]) < 0.9 else [0, 1, 0])
        u /= np.linalg.norm(u)
        w = np.cross(f.axis, u)
        f.spot_of = position(f.shaft, f.spots[0], f.axis, u, w), position(f.hole, f.spots[0], f.axis, u, w)
        f.size_of = size(f.shaft, f.diameter), size(f.hole, f.bore)
        for spot in f.spots:
            for a in angles:
                d, row = u * math.cos(a) + w * math.sin(a), len(base)
                for pid, sign in ((f.shaft, 1.0), (f.hole, -1.0)):
                    arm = np.cross(spot - centers[pid], d)
                    r_ += [row] * 6
                    c_ += range(index[pid], index[pid] + 6)
                    v_ += [*(sign * d), *(sign * arm)]
                r_.append(row)
                c_.append(slack)
                v_.append(-1.0)
                base.append((GIVE if f.tight else f.play) - float(d @ f.off))
                for k, sign in zip(f.spot_of, (-1.0, 1.0), strict=True):
                    er += [row, row]
                    ec += [k, k + 1]
                    ev += [sign * float(d @ names[k]["way"]), sign * float(d @ names[k + 1]["way"])]
                if not f.tight:  # El error es de diámetro: por lado, la mitad
                    er += [row, row]
                    ec += [*f.size_of]
                    ev += [-0.5, 0.5]
    rows = csr_matrix(coo_matrix((v_, (r_, c_)), shape=(len(base), slack + 1)))
    errors = coo_matrix((ev, (er, ec)), shape=(len(base), len(limits))).toarray()
    return Chain(parts, fits, rows, np.array(base), errors, np.array(limits), names, centers)


def worst(chain: Chain) -> tuple[float, np.ndarray]:
    """El peor caso: como la función es convexa, desde cada punto conviene irse a la esquina que señalan los precios. Devuelve lo que falta y el reparto."""
    best, share = -math.inf, np.zeros(len(chain.limits))
    e = np.zeros(len(chain.limits))
    for _ in range(12):
        t, price = chain.solve(e)
        slope = price @ chain.errors
        if t <= best + 1e-9:
            break
        best, share = t, np.abs(slope) * chain.limits
        e = np.sign(slope) * chain.limits
    return best, share


def draw(chain: Chain, count: int, until: float, tick: Callable[[float], None], seed: int = 5) -> tuple[np.ndarray, np.ndarray]:
    """Lo que falta (o sobra, negativo) en cada conjunto sorteado, y los errores de cada uno. Errores en campana, con el límite a tres desviaciones."""
    rng = np.random.default_rng(seed)
    e = np.clip(rng.normal(0, 1 / 3, (count, len(chain.limits))), -1, 1) * chain.limits
    out: list[float] = []
    with ThreadPoolExecutor(HANDS) as pool:  # Cada conjunto es una cuenta aparte, y quien la hace suelta a Python mientras tanto
        for i in range(0, count, 4 * HANDS):
            if i >= 40 and time.monotonic() > until:
                break
            tick(i / count)
            out += [t for t, _ in pool.map(chain.solve, e[i : i + 4 * HANDS])]
    return np.array(out), e[: len(out)]


def teeth(doc: Document, chain: Chain, needs: np.ndarray, errors: np.ndarray, given: dict[str, float | None]) -> list[dict[str, Any]]:
    """Cuánto se acercan o se alejan los ejes de dos ruedas que engranan, contando errores y holguras, y qué hueco entre dientes hace falta."""
    out = []
    for c in doc.couplings.values():
        if c.kind != "gear" or c.first not in doc.joints or c.second not in doc.joints:
            continue
        a, b = doc.joints[c.first], doc.joints[c.second]
        if a.child not in chain.parts or b.child not in chain.parts:
            continue
        axis = np.array(a.axis, float)
        way = np.array(b.origin, float) - np.array(a.origin, float)
        way -= axis * float(way @ axis)
        if abs(float(axis @ np.array(b.axis, float))) < 1 - 1e-4 or np.linalg.norm(way) < 1e-6:
            continue
        way /= np.linalg.norm(way)
        cost = np.zeros(chain.wide)
        for j, sign in ((b, 1.0), (a, -1.0)):
            k = 6 * chain.parts.index(j.child)
            cost[k : k + 3] += sign * way
            cost[k + 3 : k + 6] += sign * np.cross(np.array(j.origin, float) - chain.centers[j.child], way)
        near = [chain.solve(e, cost, max(t, 0) + 1e-6)[0] for t, e in zip(needs[:60], errors[:60], strict=False)]
        far = [-chain.solve(e, -cost, max(t, 0) + 1e-6)[0] for t, e in zip(needs[:60], errors[:60], strict=False)]
        good = [(x, y) for x, y in zip(near, far, strict=True) if math.isfinite(x) and math.isfinite(y)]
        if not good:
            continue
        low, high = float(np.quantile([x for x, _ in good], 0.02)), float(np.quantile([y for _, y in good], 0.98))
        slope = 2 * math.tan(math.radians(c.pressure or 20.0))
        thick = sum(tolerance(doc.parts[j.child], given)[1] for j in (a, b))
        out.append({"coupling": c.name or c.id, "closer_mm": round(max(-low, 0.0), 3), "apart_mm": round(max(high, 0.0), 3),
                    "gap_needed_mm": round((max(-low, 0.0) * slope + thick) / 2, 3), "play_up_to_mm": round(max(high, 0.0) * slope + thick, 3)})
    return out


def fit_name(doc: Document, f: Fit) -> str:
    return f"«{doc.parts[f.shaft].name}» en «{doc.parts[f.hole].name}» (Ø{f.diameter:.4g})".replace(".", ",")


def study(doc: Document, store: GeometryStore, only: set[str] | None, given: dict[str, float | None], count: int, tick: Callable[[float], None]) -> dict[str, Any]:
    """Todas las cadenas del conjunto, la más comprometida primero."""
    doc = clone_document(doc)
    for p in doc.parts.values():
        p.pose = p.home
    found = find(doc, store, only, lambda x: tick(0.25 * x))
    groups = chains(doc, store, found, given)
    began, out = time.monotonic(), []
    for n, chain in enumerate(groups):
        until = began + BUDGET * (n + 1) / len(groups)
        nominal, _ = chain.solve(np.zeros(len(chain.limits)))
        bad, share = worst(chain)
        needs, errors = draw(chain, count, until, lambda x, n=n: tick(0.25 + 0.75 * (n + x) / len(groups)))
        good, total = int((needs <= 1e-6).sum()), max(float(share.sum()), 1e-12)
        by: dict[tuple[str, str, str], float] = {}
        for name, s in zip(chain.names, share, strict=True):
            what = f"Ø{name['diameter']:.4g}".replace(".", ",") if name["what"] == "diameter" else "sitio de sus agujeros y ejes"
            by[name["part"], name["what"], what] = by.get((name["part"], name["what"], what), 0.0) + float(s)
        blame = sorted(by.items(), key=lambda x: -x[1])[:4]
        _, price = chain.solve(np.zeros(len(chain.limits)))
        weight = np.abs(price).reshape(len(chain.fits), -1).sum(axis=1)
        key = [f for _, f in sorted(zip(weight, chain.fits, strict=True), key=lambda x: -x[0]) if _ > 1e-6][:4]
        out.append({
            "parts": chain.parts, "names": [doc.parts[p].name for p in chain.parts], "fits": len(chain.fits),
            "assembles_percent": round(100 * good / len(needs), 1), "sampled": len(needs),
            "margin_mm": round(-nominal, 3), "worst_margin_mm": round(-bad, 3),
            "extra_clearance_mm": {"95": round(max(float(np.quantile(needs, 0.95)), 0.0), 3), "99": round(max(float(np.quantile(needs, 0.99)), 0.0), 3), "always": round(max(bad, 0.0), 3)},
            "critical_fits": [{"name": fit_name(doc, f), "shaft_in": f.shaft, "hole_in": f.hole, "clearance": round(f.play, 3), "diameter": round(f.diameter, 3), "hole": round(f.bore, 3)} for f in key],
            "drivers": [{"part": p, "name": doc.parts[p].name, "what": what, "text": text, "percent": round(100 * s / total)} for (p, what, text), s in blame if s / total > 0.02],
            "gears": teeth(doc, chain, needs, errors, given),
        })
    out.sort(key=lambda r: (r["assembles_percent"], r["worst_margin_mm"]))
    return {"chains": out, "parts_without_fit": [p for p in doc.parts if (only is None or p in only) and not any(p in r["parts"] for r in out)]}
