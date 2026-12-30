"""Aligerar una pieza: quitar material donde casi no trabaja, hasta donde lo que se le pide lo permite.

1. Mira las dos caras planas de cada pared y busca dónde cabe una rejilla de agujeros pasantes dejando nervios enteros alrededor.
2. Lee la tensión calculada en cada hueco posible y los ordena: primero los que menos trabajan.
3. Quita los más que puede, partiendo por la mitad, y vuelve a calcular la resistencia en cada intento.
4. Con lo que sobre de resistencia, adelgaza las medidas que son un grosor y tienen margen.
Lo que queda es una línea más del diseño, escrita en ForgeDown: se lee, se cambia y se fabrica como cualquier otra. Las caras que llevan una carga o una
sujeción de un estudio no se tocan. No busca la forma óptima: busca una más ligera que se pueda imprimir o mecanizar.
"""

from __future__ import annotations

import math
import re
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import numpy as np

from ...core.geometry import MeshData
from ...core.models import Geometry
from . import syntax
from .fixing import Lab, Seen, Spent, _calibrate, dial

SIZES = (60, 50, 40, 32, 26, 20, 16, 12, 10, 8, 6)  # Diámetros que se prueban, en mm
MOST = 200  # Agujeros por pared
WALLS = 4
OVER = 0.5  # mm que el corte sobresale por cada lado
THIN = re.compile(r"espesor|grosor|grueso|pared|nervio|alma|ala\b|thick|wall|rib|web", re.I)


@dataclass
class Wall:
    """Dos caras planas enfrentadas, con sus ejes: `n` va de la de abajo a la de arriba."""

    n: np.ndarray
    u: np.ndarray
    v: np.ndarray
    low: float  # Altura de la cara de abajo sobre `n`
    thick: float
    area: float
    outline: np.ndarray  # Bordes de las dos caras en (u, v): k × 2 × 2
    top: np.ndarray  # Triángulos de la de arriba en (u, v)
    bottom: np.ndarray
    between: np.ndarray  # Triángulos de otras caras que hay a esa altura


def _edges(tris: np.ndarray) -> np.ndarray:
    """Los bordes de una cara: los lados que solo son de un triángulo."""
    keys = np.round(tris, 4)
    sides = np.concatenate([keys[:, [0, 1]], keys[:, [1, 2]], keys[:, [2, 0]]])
    turned = np.array([(a, b) if tuple(a) <= tuple(b) else (b, a) for a, b in sides])
    _, first, count = np.unique(turned.reshape(len(turned), -1), axis=0, return_index=True, return_counts=True)
    return turned[first[count == 1]]


def _away(points: np.ndarray, sides: np.ndarray) -> np.ndarray:
    """Distancia de cada punto al lado más cercano."""
    if not len(sides):
        return np.full(len(points), np.inf)
    a, d = sides[:, 0], sides[:, 1] - sides[:, 0]
    t = np.clip(((points[:, None] - a) * d).sum(2) / np.maximum((d * d).sum(1), 1e-12), 0, 1)
    return np.linalg.norm(points[:, None] - a - t[:, :, None] * d, axis=2).min(1)


def _within(points: np.ndarray, tris: np.ndarray) -> np.ndarray:
    """¿Está cada punto dentro de algún triángulo?"""
    if not len(tris):
        return np.zeros(len(points), bool)
    cross = lambda a, b, p: (b[:, 0] - a[:, 0]) * (p[:, None, 1] - a[:, 1]) - (b[:, 1] - a[:, 1]) * (p[:, None, 0] - a[:, 0])  # noqa: E731
    s = np.stack([cross(tris[:, i], tris[:, (i + 1) % 3], points) for i in range(3)])
    size = np.abs(np.linalg.det(np.stack([tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0]], 1))) > 1e-9
    return (((s >= -1e-9).all(0) | (s <= 1e-9).all(0)) & size).any(1)


def walls(geo: Geometry, mesh: MeshData, blocked: set[str]) -> list[Wall]:
    """Las paredes de la pieza que se pueden agujerear, la que más material tiene primero."""
    tris = np.asarray(mesh.positions, float)[mesh.triangles]
    of = {f: tris[a // 3 : (a + n) // 3] for f, a, n in mesh.faces}
    flat = [f for f in geo.faces if f.kind == "plane" and f.normal is not None and f.id not in blocked and len(of.get(f.id, ())) and f.area > 100]
    flat.sort(key=lambda f: -f.area)
    out: list[Wall] = []
    for i, a in enumerate(flat[:24]):
        n = np.array(a.normal, float)
        n /= np.linalg.norm(n)
        for b in flat[i + 1 : 24]:
            if float(n @ np.array(b.normal, float)) > -1 + 1e-6:
                continue
            high, low = float(of[a.id][0, 0] @ n), float(of[b.id][0, 0] @ n)
            if not 0.8 <= high - low <= 40:
                continue
            u = np.cross(n, [0, 0, 1] if abs(n[2]) < 0.9 else [1, 0, 0])
            u /= np.linalg.norm(u)
            frame = np.stack([u, np.cross(n, u)], 1)
            rest = [t for f, t in of.items() if f not in (a.id, b.id) and len(t)]
            other = np.concatenate(rest) if rest else np.zeros((0, 3, 3))
            level = other @ n
            near = other[(level.max(1) > low - OVER - 0.1) & (level.min(1) < high + OVER + 0.1)]
            top, bottom = of[a.id] @ frame, of[b.id] @ frame
            out.append(Wall(n, frame[:, 0], frame[:, 1], low, high - low, min(a.area, b.area), np.concatenate([_edges(top), _edges(bottom)]), top, bottom, near @ frame))
    out.sort(key=lambda w: -w.area * w.thick)
    return out[:WALLS]


def grid(w: Wall, d: float, rib: float) -> np.ndarray:
    """Los centros donde cabe un agujero de Ø`d` con `rib` mm de material alrededor, en rejilla de panal. Vacío si no cabe ninguno."""
    pitch, row = d + rib, (d + rib) * math.sqrt(3) / 2
    low, high = w.outline.reshape(-1, 2).min(0), w.outline.reshape(-1, 2).max(0)
    middle, reach = (low + high) / 2, (high - low) / 2
    if (reach * 2 < d + 2 * rib).any() or 4 * reach[0] * reach[1] / (pitch * row) > 20 * MOST:
        return np.zeros((0, 2))
    best = np.zeros((0, 2))
    rows, cols = int(reach[1] / row) + 1, int(reach[0] / pitch) + 1
    for du, dv, turn in ((0, 0, 0), (0.5, 0, 0), (0, 0.5, 0), (0.5, 0.5, 0), (0, 0, 1), (0.5, 0, 1), (0, 0.5, 1), (0.5, 0.5, 1)):
        a, b = (rows, cols) if not turn else (int(reach[0] / row) + 1, int(reach[1] / pitch) + 1)
        spots = np.array([((i + du + 0.5 * (j % 2)) * pitch, (j + dv) * row) for j in range(-a - 1, a + 2) for i in range(-b - 1, b + 2)])
        spots = middle + (spots[:, ::-1] if turn else spots)
        keep = _within(spots, w.top) & _within(spots, w.bottom) & ~_within(spots, w.between)
        spots = spots[keep]
        sides = np.concatenate([w.between[:, [0, 1]], w.between[:, [1, 2]], w.between[:, [2, 0]]]) if len(w.between) else np.zeros((0, 2, 2))
        spots = spots[(_away(spots, w.outline) >= d / 2 + rib - 1e-6) & (_away(spots, sides) >= d / 2 + rib - 1e-6)] if len(spots) else spots
        if len(spots) > len(best):
            best = spots
    return best[:MOST]


@dataclass
class Cut:
    """Un agujero posible, con lo que trabaja el material a su alrededor."""

    wall: int
    d: float
    spot: tuple[float, float]
    work: float


def plans(found: list[Wall], rib: float, nodes: np.ndarray, stress: np.ndarray) -> list[list[Cut]]:
    """Hasta tres repartos, cada uno con sus agujeros del que menos trabaja al que más. En cada pared, los diámetros que más material quitan."""
    ranked: list[list[tuple[float, np.ndarray]]] = []
    for w in found:
        rows = [(d, g) for d in SIZES if len(g := grid(w, d, rib))]
        rows.sort(key=lambda x: -len(x[1]) * x[0] ** 2)
        ranked.append(rows[:3])
    out = []
    for k in range(3):
        cuts: list[Cut] = []
        for i, (w, rows) in enumerate(zip(found, ranked, strict=True)):
            if not rows or (k >= len(rows) and all(k >= len(r) for r in ranked)):
                continue
            d, spots = rows[min(k, len(rows) - 1)]
            height = nodes @ w.n - w.low
            here = (height > -0.05) & (height < w.thick + 0.05)
            flat, values = nodes[here] @ np.stack([w.u, w.v], 1), stress[here]
            for s in spots:
                close = np.linalg.norm(flat - s, axis=1) < d / 2 + rib
                cuts.append(Cut(i, d, (float(s[0]), float(s[1])), float(np.quantile(values[close], 0.9)) if close.any() else math.inf))
        if cuts:
            out.append(sorted(cuts, key=lambda c: c.work))
    return out


def _n(v: float) -> str:
    return f"{round(v, 2) + 0.0:g}"


def lines(found: list[Wall], cuts: list[Cut], used: set[str]) -> list[str]:
    """Los agujeros, en ForgeDown: una línea por pared."""
    out = []
    for i, w in enumerate(found):
        mine = sorted((c for c in cuts if c.wall == i), key=lambda c: c.spot)
        if not mine:
            continue
        name = next(n for n in (f"aligerado{k or ''}" for k in range(99)) if n not in used)
        used.add(name)
        spots = [w.u * c.spot[0] + w.v * c.spot[1] + w.n * (w.low - OVER) for c in mine]
        at = ", ".join("[" + ", ".join(_n(float(x)) for x in p) + "]" for p in spots)
        way = "" if w.n[2] > 1 - 1e-9 else f" dir [{', '.join(f'{x + 0.0:.6g}' for x in w.n)}]"
        out.append(f"{name} = cut cylinder d {_n(mine[0].d)} mm h {_n(w.thick + 2 * OVER)} mm at [{at}] mm{way}  // Aquí el material casi no trabaja")
    return out


def insert(source: str, piece: str | None, new: list[str]) -> str:
    """Pone las líneas tras el último paso de la pieza."""
    program = syntax.parse(source)
    block = next(x for x in program.assembly.pieces if x.name == piece) if program.assembly else program.part
    last = max((x.line for x in block.body if x.kind == "step"), default=block.line)
    after = next(t for t in syntax.tokens(source) if t.line >= last and t.start > 0 and (t.kind == "nl" or t.text == "}"))
    pad = "    " if program.assembly else "  "
    return source[: after.start].rstrip(" \t") + "".join(f"\n{pad}{x}" for x in new) + ("" if after.kind == "nl" else "\n") + source[after.start :]


def names(source: str, piece: str | None) -> set[str]:
    program = syntax.parse(source)
    blocks = [program.part, *(x for x in (program.assembly.pieces if program.assembly else []) if x.name == piece)]
    return {x.name for b in blocks for x in b.body if x.name}


def reduce(lab: Lab, params: list[dict[str, Any]], only: list[str], source: str, piece: str | None, geo: Geometry, mesh: MeshData, blocked: set[str], rib: float,
           holes: bool, study_of: Callable[[str], bool], field_of: Callable[[str], tuple[np.ndarray, np.ndarray]]) -> dict[str, Any]:
    """Busca la versión más ligera que sigue cumpliendo. No aplica nada."""
    began = time.monotonic()
    lab.first = {x["name"]: x["value"] for x in params if ("min" in x or "options" in x) and not x.get("formula")}
    if why := lab.place({}, True):
        return {"status": "broken", "why": why}
    every = [*lab.cheap, *lab.rules]
    strong = [k for k in every if k in lab.rules and lab.rules[k]["rule"]["kind"] == "strength" and study_of(lab.rules[k]["rule"]["study"])]
    if not strong:
        return {"status": "no_strength"}
    before = lab.look({}, every, full=True, stop=False)
    if bad := [k for k in every if before[k].ok is False]:
        return {"status": "failing", "failing": [{"name": lab.names[k], "text": before[k].text} for k in bad]}
    if blind := [k for k in strong if before[k].ok is None]:
        return {"status": "unknown", "unknown": [{"name": lab.names[k], "text": before[k].text} for k in blind]}
    kept, size = [k for k in every if before[k].ok is True], float(lab.told["volume_mm3"])
    travel = {k for k in lab.cheap if k.split("|")[-1].startswith(("clear ", "reach "))}
    watch = [k for k in kept if (k in lab.cheap and k not in travel) or k in strong]
    nodes, stress = zip(*(field_of(lab.rules[k]["rule"]["study"]) for k in strong), strict=True) if holes else ((), ())
    for k in strong:
        _calibrate(lab, k, {}, before[k])
    best: tuple[float, list[str], dict[str, Any], dict[str, Seen]] | None = None  # Volumen, agujeros, medidas y lo que se comprobó

    def good(new: list[str], point: dict[str, Any]) -> bool:
        lab.use(insert(source, piece, new) if new else source)
        seen = lab.look(point, watch)
        return all(k in seen and seen[k].ok is True for k in watch)

    def sure(new: list[str], point: dict[str, Any]) -> bool:
        """La comprobación de verdad. Si no pasa, deja corregido el borrador."""
        nonlocal best
        lab.use(insert(source, piece, new) if new else source)
        seen = lab.look(point, kept, full=True)
        wrong = [k for k in kept if k not in seen or seen[k].ok is not True]
        for k in wrong:
            if k in strong and k in seen:
                _calibrate(lab, k, point, seen[k])
        if wrong:
            return False
        lab.place(point, True)
        if (volume := float(lab.told["volume_mm3"])) < (best[0] if best else size) - 1e-6:
            best = volume, new, dict(point), seen
        return True

    def most(options: list[list[str]], point: dict[str, Any]) -> list[str]:
        """El reparto con más agujeros que pasa; `options` va de menos a más."""
        low, high = 0, len(options)
        if high and good(options[-1], point):
            low = high
        while high - low > 1:
            middle = (low + high) // 2
            if good(options[middle - 1], point):
                low = middle
            else:
                high = middle
        return options[low - 1] if low else []

    walls_ = walls(geo, mesh, blocked) if holes else []
    try:
        if walls_:
            field = (nodes[0], np.max(np.stack(stress), 0)) if len({len(n) for n in nodes}) == 1 else (np.concatenate(nodes), np.concatenate(stress))
            for cuts in plans(walls_, rib, *field):
                ends = _groups(cuts)
                options = [lines(walls_, cuts[:e], names(source, piece)) for e in ends]
                full = size - sum(math.pi * c.d**2 / 4 * walls_[c.wall].thick for c in cuts)
                if best and full > best[0]:
                    continue  # Ni con todos los agujeros gana a lo que ya hay
                for _ in range(3):
                    if not (found := most(options, {})) or sure(found, {}):
                        break
        new, point = (best[1], best[2]) if best else ([], {})
        for x in params:
            d = dial(x) if (x["name"] in only if only else THIN.search(f"{x['name']} {x['label']}")) else None
            if d is None or d.choice:
                continue
            for side in d.sides:
                lab.use(insert(source, piece, new) if new else source)
                if lab.place({**point, d.name: side[0]}, False) is not None or float(lab.told["volume_mm3"]) >= (best[0] if best else size) - 1e-6:
                    continue  # Por aquí no pesa menos
                for _ in range(3):
                    low, high = -1, len(side)
                    if good(new, {**point, d.name: side[-1]}):
                        low = high = len(side) - 1
                    while high - low > 1:
                        middle = (low + high) // 2
                        if good(new, {**point, d.name: side[middle]}):
                            low = middle
                        else:
                            high = middle
                    if low < 0 or sure(new, {**point, d.name: side[low]}):
                        break
                if best:
                    point = best[2]
                break
    except Spent:
        if best is None:
            return {"status": "out_of_time", "tried": lab.tried}
    base = {"tried": lab.tried, "seconds": round(time.monotonic() - began, 1)}
    if best is None:
        return {"status": "not_found", **base}
    count = sum(x.count("], [") + 1 for x in best[1])
    return {"status": "lighter", **base, "params": best[2], "source": insert(source, piece, best[1]) if best[1] else source, "lines": best[1], "holes": count,
            "volume_before_mm3": round(size, 1), "volume_mm3": round(best[0], 1), "saved_percent": round(100 * (1 - best[0] / size), 1),
            "checks": [{"name": lab.names[k], "before": before[k].text, "after": best[3][k].text} for k in kept if k in strong]}


def _groups(cuts: list[Cut]) -> list[int]:
    """Dónde se puede cortar la lista: los agujeros que trabajan casi igual van juntos, y así el dibujo sale simétrico si la pieza lo es."""
    return [*(i for i in range(1, len(cuts)) if cuts[i].work > cuts[i - 1].work * 1.04), len(cuts)]
