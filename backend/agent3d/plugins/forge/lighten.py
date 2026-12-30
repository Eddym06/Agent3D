"""Aligerar una pieza: quitar material donde casi no trabaja, hasta donde lo que se le pide lo permite.

1. Mira las dos caras planas de cada pared y reparte huecos de curva suave que dejan brazos por donde pasa la fuerza (cells.py), y también agujeros redondos.
2. Donde el material trabaja más, el hueco mengua o no se hace. Si una cara lleva una carga o una sujeción, o ha de quedar cerrada, el hueco es ciego: lo que
   queda debajo son nervios sobre una piel.
3. Quita lo más que puede, partiendo por la mitad, y vuelve a calcular la resistencia en cada intento. Lo que gana se confirma entero: resistencia con malla
   normal, y que no se doble de lado (pandeo). Si se dobla, quita menos.
4. Con lo que sobre de resistencia, adelgaza las medidas que son un grosor y tienen margen.
Lo que queda son líneas del diseño, escritas en ForgeDown: se leen, se cambian y se fabrican como cualquier otra. No busca la forma óptima: busca una más
ligera que se pueda imprimir o mecanizar.
"""

from __future__ import annotations

import itertools
import math
import re
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import numpy as np
from manifold3d import CrossSection, JoinType

from ...core.geometry import MeshData
from ...core.models import Geometry
from . import cells, syntax
from .fixing import Lab, Seen, Spent, _calibrate, dial
from .ops.shapes import smooth_points

SIZES = (60, 50, 40, 32, 26, 20, 16, 12, 10, 8, 6)  # Diámetros que se prueban, en mm
MOST = 200  # Agujeros por pared
WALLS = 4
SKIN = 1.2  # mm que se dejan al menos en una cara cerrada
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
    closed: int = 0  # Cara que ha de quedar entera: 1 la de arriba, -1 la de abajo, 0 ninguna
    free: tuple[float, float] = (0.0, 0.0)  # mm libres delante de la de arriba y de la de abajo
    high: float = 0.0  # Lo que sobresalen los nervios

    leave: float = 0.3  # Qué parte del grosor se deja como piel en la cara cerrada

    @property
    def skin(self) -> float:
        return round(max(SKIN, self.leave * self.thick), 1)

    def lifted(self, high: float) -> int:
        """Por qué cara pueden sobresalir los nervios: 1 arriba, -1 abajo, 0 por ninguna."""
        return next((s for s, room in ((1, self.free[0]), (-1, self.free[1])) if high and s != self.closed and room >= high), 0)

    def deep(self, high: float) -> float:
        return self.thick - self.skin if self.closed or high else self.thick

    def span(self, high: float) -> tuple[float, float]:
        """Desde qué altura corta un hueco y cuánto."""
        keep = self.closed or (-self.lifted(high) if high else 0)
        above, below = high if high and self.lifted(high) > 0 else 0.0, high if high and self.lifted(high) < 0 else 0.0
        low = self.low + self.skin if keep < 0 else self.low - below - OVER
        top = self.low + self.thick - self.skin if keep > 0 else self.low + self.thick + above + OVER
        return low, top - low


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


def walls(geo: Geometry, mesh: MeshData, blocked: set[str], closed: bool = False) -> list[Wall]:
    """Las paredes de la pieza que se pueden aligerar, la que más material tiene primero. Si una de sus caras lleva una carga o una sujeción, o se pide
    `closed`, esa queda entera y el hueco es ciego."""
    tris = np.asarray(mesh.positions, float)[mesh.triangles]
    of = {f: tris[a // 3 : (a + n) // 3] for f, a, n in mesh.faces}
    flat = [f for f in geo.faces if f.kind == "plane" and f.normal is not None and len(of.get(f.id, ())) and f.area > 100]
    flat.sort(key=lambda f: -f.area)
    out: list[Wall] = []
    for one, other_ in itertools.combinations(flat[:24], 2):
        a, b = (one, other_) if tuple(np.round(one.normal, 6)[::-1]) > tuple(np.round(other_.normal, 6)[::-1]) else (other_, one)  # Mirando hacia arriba, si se puede
        n = np.array(a.normal, float)
        n /= np.linalg.norm(n)
        shut = (a.id in blocked) - (b.id in blocked)
        if float(n @ np.array(b.normal, float)) > -1 + 1e-6 or (a.id in blocked and b.id in blocked):
            continue
        high, low = float(of[a.id][0, 0] @ n), float(of[b.id][0, 0] @ n)
        if closed and not shut:
            shut = 1 if (high + low) / 2 > float(np.mean([geo.bbox_min, geo.bbox_max], 0) @ n) - 1e-6 else -1  # La de fuera
        if not 0.8 <= high - low <= 40 or (shut and high - low < SKIN + 1):
            continue
        u = np.cross(n, [0, 0, 1] if abs(n[2]) < 0.9 else [1, 0, 0])
        u /= np.linalg.norm(u)
        frame = np.stack([u, np.cross(n, u)], 1)
        rest = [t for f, t in of.items() if f not in (a.id, b.id) and len(t)]
        other = np.concatenate(rest) if rest else np.zeros((0, 3, 3))
        level = other @ n
        near = other[(level.max(1) > low - OVER - 0.1) & (level.min(1) < high + OVER + 0.1)]
        top, bottom = of[a.id] @ frame, of[b.id] @ frame
        out.append(Wall(n, frame[:, 0], frame[:, 1], low, high - low, min(a.area, b.area), np.concatenate([_edges(top), _edges(bottom)]), top, bottom, near @ frame, shut,
                        (_ahead(other @ frame, level - high, top), _ahead(other @ frame, low - level, bottom))))
    out.sort(key=lambda w: -w.area * w.thick)
    return out[:WALLS]


def _ahead(flat: np.ndarray, level: np.ndarray, face: np.ndarray) -> float:
    """Cuánto sitio hay delante de una cara antes de topar con otra parte de la pieza."""
    tall = level.max(1) > 0.01
    if not tall.any():
        return 1e3
    low, high = face.reshape(-1, 2).min(0), face.reshape(-1, 2).max(0)
    over = tall & (flat.max(1) > low + 0.01).all(1) & (flat.min(1) < high - 0.01).all(1)
    return float(np.clip(level[over].min(1), 0, None).min(initial=1e3))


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


@dataclass
class Try:
    """Una versión posible: las líneas que se añaden y cuánto material quitan."""

    lines: list[str]
    gone: float


def organic(found: list[Wall], rib: float, forces: list[cells.Force], used: set[str], high: float) -> list[list[Try]]:
    """Los repartos de curvas suaves, cada uno de menos a más hueco. Con `high`, los nervios sobresalen eso por la cara libre."""
    out = []
    for share in (2.2, 3.2, 4.6):
        every: list[tuple[int, Wall, Any, list[cells.Cell]]] = []
        for i, w in enumerate(found):
            room = domain(w, rib)
            if room.is_empty():
                continue
            size = max(math.sqrt(room.area()) / share, 2 * cells.LEAST + 2 * rib)
            while size < 400 and not (got := cells.cells(room, size, rib, forces[i])):
                size *= 1.3  # Demasiadas para una pared tan larga: más grandes
            if got:
                every.append((i, w, room, got))
        work = [c.work for _, _, _, got in every for c in got if math.isfinite(c.work)]
        if not work:
            continue
        rows: list[Try] = []
        for limit in np.geomspace(max(min(work), 1e-9) * 1.05, max(max(work), 1e-9) * 12, 12):
            text, gone, taken = [], 0.0, set(used)
            for _, w, room, got in every:
                rings = [r for c in got if (r := cells.hole(c, room, rib, float(limit))) is not None]
                if not rings:
                    continue
                side = w.lifted(high)
                if side and (pad := _pad(w, room, rib, side, taken)):
                    text.append(pad[0])
                    gone -= pad[1]
                deep = w.deep(high if side else 0.0)
                gone += sum(CrossSection([smooth_points(r, 24)]).area() for r in rings) * (deep if not side else deep + high)
                text += _curves(w, rings, high if side else 0.0, taken)
            if text and (not rows or gone > rows[-1].gone * 1.01):
                rows.append(Try(text, gone))
        if rows:
            out.append(rows)
    return sorted(out, key=lambda r: -r[-1].gone)


def domain(w: Wall, rib: float) -> CrossSection:
    """Dónde puede haber hueco: lo que tienen las dos caras, sin lo que hay entre ellas y a un nervio de cualquier borde."""
    both = cells.region(w.top) ^ cells.region(w.bottom)
    return (both - cells.region(w.between)).offset(-rib - cells.SPARE, JoinType.Round)


def _axes(n: np.ndarray) -> np.ndarray:
    """Los ejes con que ForgeDown pone una forma que mira a `n`: u, v y n en columnas."""
    x = np.array([1.0, 0, 0]) if abs(n[2]) > 0.999 else np.cross((0, 0, 1), n) / np.linalg.norm(np.cross((0, 0, 1), n))
    x = x - n * float(x @ n)
    x /= np.linalg.norm(x)
    return np.stack([x, np.cross(n, x), n], 1)


def _placed(w: Wall, rings: list[np.ndarray], level: float) -> tuple[list[str], str]:
    """Los contornos en los ejes de ForgeDown, y dónde se ponen: el centro de la pared a esa altura."""
    axes, middle = _axes(w.n), (w.outline.reshape(-1, 2).min(0) + w.outline.reshape(-1, 2).max(0)) / 2
    at = w.u * middle[0] + w.v * middle[1] + w.n * level
    at = np.round(at, 2)  # El mismo que se escribe: el contorno se cuenta desde ahí
    turn = np.stack([w.u, w.v], 1).T @ axes[:, :2]
    start = at @ axes[:, :2]
    rows = ["[" + ", ".join(f"[{_n(x)}, {_n(y)}]" for x, y in ring @ turn - start) + "]" for ring in rings]
    way = "" if w.n[2] > 1 - 1e-9 else f" dir [{', '.join(f'{x + 0.0:.6g}' for x in w.n)}]"
    return rows, f"at [{', '.join(_n(float(x)) for x in at)}] mm{way}"


def _curves(w: Wall, rings: list[np.ndarray], high: float, used: set[str]) -> list[str]:
    low, tall = w.span(high)
    rows, where = _placed(w, rings, low)
    note = "  // Deja una piel cerrada" if w.closed or high else "  // Aquí el material casi no trabaja"
    return [f"{_free('hueco', used)} = cut profile {r} mm smooth h {_n(tall)} mm {where}{note if not i else ''}" for i, r in enumerate(rows)]


def _pad(w: Wall, room: CrossSection, rib: float, side: int, used: set[str]) -> tuple[str, float] | None:
    """El bloque del que salen los nervios que sobresalen: llega hasta donde llegan los huecos y un nervio más."""
    whole = room.offset(rib, JoinType.Miter).simplify(0.05)
    parts = whole.decompose()
    if len(parts) != 1 or parts[0].num_contour() != 1:
        return None  # Con taladros por medio podría tapar el sitio de un tornillo
    ring = np.asarray(parts[0].to_polygons()[0])
    if len(ring) > 60:
        return None
    rows, where = _placed(w, [ring], w.low + w.thick if side > 0 else w.low - w.high)
    return f"{_free('nervios', used)} = add profile {rows[0]} mm h {_n(w.high)} mm {where}", parts[0].area() * w.high


def _free(name: str, used: set[str]) -> str:
    out = next(n for n in (f"{name}{k or ''}" for k in range(999)) if n not in used)
    used.add(out)
    return out


def reduce(lab: Lab, params: list[dict[str, Any]], only: list[str], source: str, piece: str | None, geo: Geometry, mesh: MeshData, blocked: set[str], rib: float,
           holes: bool, study_of: Callable[[str], bool], field_of: Callable[[str], Any], style: str = "organic", closed: bool = False, high: float = 0.0) -> dict[str, Any]:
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
    seen_by = [field_of(lab.rules[k]["rule"]["study"]) for k in strong] if holes else []
    for k in strong:
        _calibrate(lab, k, {}, before[k])
    touching = lab.clashes() if high else set()  # Lo que ya chocaba al empezar no cuenta
    best: Best | None = None
    bends = Bends(lab, strong)

    def good(new: list[str], point: dict[str, Any]) -> bool:
        lab.use(insert(source, piece, new) if new else source)
        seen = lab.look(point, watch)
        return all(k in seen and seen[k].ok is True for k in watch)

    def sure(new: list[str], point: dict[str, Any]) -> str | None:
        """La comprobación de verdad: dice qué falla. Si es la resistencia, deja corregido el borrador."""
        nonlocal best
        lab.use(insert(source, piece, new) if new else source)
        seen = lab.look(point, kept, full=True)
        wrong = [k for k in kept if k not in seen or seen[k].ok is not True]
        for k in wrong:
            if k in strong and k in seen:
                _calibrate(lab, k, point, seen[k])
        if wrong:
            return "rule"
        lab.place(point, True)
        volume = float(lab.told["volume_mm3"])
        if volume >= (best.volume if best else size) - 1e-6:
            return None
        if any("nervios" in x for x in new) and not lab.clashes() <= touching:
            return "clash"
        holds = bends.holds(point)
        if holds is False:
            return "bends"
        best = Best(volume, new, dict(point), seen, bends.last)
        return None

    def most(options: list[Try], floor: int = 0) -> int:
        """Cuántas de las opciones, que van de menos a más hueco, pasan. `floor`: por debajo de esa no interesa."""
        low, high_ = 0, len(options)
        if high_ and good(options[-1].lines, {}):
            return high_
        if floor and not good(options[floor - 1].lines, {}):
            return 0
        low = floor
        while high_ - low > 1:
            middle = (low + high_) // 2
            if good(options[middle - 1].lines, {}):
                low = middle
            else:
                high_ = middle
        return low

    def search(options: list[Try], beat: float) -> None:
        """La mejor de una familia, si quita más que `beat`."""
        for _ in range(4):
            floor = next((i + 1 for i, x in enumerate(options) if x.gone > beat), 0)
            if not floor:
                return
            found = most(options, floor)
            if not found:
                return
            why = sure(options[found - 1].lines, {})
            if why is None or why == "clash":
                return
            if why == "bends":  # Pandea: con menos hueco se tiene derecha
                options = options[: max(int(found * 0.7), 0)]

    walls_ = walls(geo, mesh, blocked, closed) if holes else []
    try:
        if walls_ and style == "organic":
            forces = [cells.both([cells.force_on(f.positions, f.displacement, f.triangles, f.fields["von_mises"], np.stack([w.u, w.v, w.n], 1), w.low, w.thick) for f in seen_by]) for w in walls_]
            families: list[list[Try]] = []
            for up in ((0.0, high) if high else (0.0,)):
                blind_ = up or any(w.closed for w in walls_)
                for leave in (0.15, 0.3, 0.5) if blind_ else (0.3,):  # Con hueco ciego, además, cuánta piel queda
                    for w in walls_:
                        w.high, w.leave = up, leave
                    families += organic(walls_, rib, forces, names(source, piece), up)[: 1 if blind_ else 2]
            for options in sorted(families, key=lambda r: -r[-1].gone):
                search(options, size - best.volume if best else 0.0)
        through = [w for w in walls_ if not w.closed]
        if through:
            nodes = [f.positions for f in seen_by]
            stress = [f.fields["von_mises"] for f in seen_by]
            field = (nodes[0], np.max(np.stack(stress), 0)) if len({len(n) for n in nodes}) == 1 else (np.concatenate(nodes), np.concatenate(stress))
            gain = size - best.volume if best else 0.0  # Los redondos solo ganan a los suaves si quitan bastante más
            for cuts in plans(through, rib, *field):
                rows = [Try(lines(through, cuts[:e], names(source, piece)), sum(math.pi * c.d**2 / 4 * through[c.wall].thick for c in cuts[:e])) for e in _groups(cuts)]
                search(rows, max(gain * 1.08, size - best.volume if best else 0.0))
        new, point = (best.lines, best.point) if best else ([], {})
        for x in params:
            d = dial(x) if (x["name"] in only if only else THIN.search(f"{x['name']} {x['label']}")) else None
            if d is None or d.choice:
                continue
            for side in d.sides:
                lab.use(insert(source, piece, new) if new else source)
                if lab.place({**point, d.name: side[0]}, False) is not None or float(lab.told["volume_mm3"]) >= (best.volume if best else size) - 1e-6:
                    continue  # Por aquí no pesa menos
                for _ in range(4):
                    low, top = -1, len(side)
                    if side and good(new, {**point, d.name: side[-1]}):
                        low = top = len(side) - 1
                    while top - low > 1:
                        middle = (low + top) // 2
                        if good(new, {**point, d.name: side[middle]}):
                            low = middle
                        else:
                            top = middle
                    if low < 0:
                        break
                    why = sure(new, {**point, d.name: side[low]})
                    if why is None:
                        break
                    if why == "bends":
                        side = side[: low * 2 // 3]
                if best:
                    point = best.point
                break
    except Spent:
        if best is None:
            return {"status": "out_of_time", "tried": lab.tried}
    base = {"tried": lab.tried, "seconds": round(time.monotonic() - began, 1)}
    if best is None:
        return {"status": "not_found", **base, **({"buckles": True} if bends.failed else {})}
    count = sum(1 if " smooth " in x else x.count("], [") + 1 for x in best.lines if "= cut " in x)
    return {"status": "lighter", **base, "params": best.point, "source": insert(source, piece, best.lines) if best.lines else source, "lines": best.lines, "holes": count,
            "style": "organic" if any(" smooth " in x for x in best.lines) else "round" if best.lines else "none",
            "volume_before_mm3": round(size, 1), "volume_mm3": round(best.volume, 1), "saved_percent": round(100 * (1 - best.volume / size), 1),
            "checks": [{"name": lab.names[k], "before": before[k].text, "after": best.seen[k].text} for k in kept if k in strong],
            **({"buckling_unknown": f"No se ha podido mirar si pandea: {bends.blind}"} if bends.blind else {}),
            **({"buckling": {"factor": round(best.bends, 2), "text": "Con cuántas veces la carga se doblaría de lado. Es orientativo: una pieza real pandea antes."}} if best.bends is not None else {})}


@dataclass
class Best:
    volume: float
    lines: list[str]
    point: dict[str, Any]
    seen: dict[str, Seen]
    bends: float | None


class Bends:
    """¿Se tiene derecha? Una pared fina que se aprieta puede doblarse de lado mucho antes de romperse, y eso la resistencia no lo ve."""

    def __init__(self, lab: Lab, strong: list[str]) -> None:
        self.lab, self.strong, self.last, self.failed = lab, strong, None, False
        self.blind: str | None = None  # Por qué no se pudo mirar

    def factor(self, key: str, quality: str) -> float:
        rule = self.lab.rules[key]["rule"]
        self.lab.tick(f"Mirando si pandea con «{self.lab.names[key]}»")
        found = self.lab.ask("fea.buckling", study=rule["study"], quality=quality, modes=1)["load_factor"]
        return math.inf if found is None else float(found)

    def holds(self, point: dict[str, Any]) -> bool:
        from ...core.errors import A3DError

        self.last = None
        for key in self.strong:
            need = float(self.lab.rules[key]["rule"]["min_factor"])
            try:
                got = self.factor(key, "draft")
                if need <= got < 2.5 * need:  # En una piel fina el borrador sale optimista hasta la mitad: si va justo, se mira bien
                    got = self.factor(key, "normal")
            except A3DError as exc:
                if exc.code in ("bench_failed", "cancelled"):
                    raise
                self.blind = exc.message  # Con goma, o con varias piezas a la vez, no hay cuenta de pandeo: se dice y se sigue
                continue
            if got < need:
                self.failed = True
                return False
            if math.isfinite(got):
                self.last = min(got, self.last or math.inf)
        return True


def _groups(cuts: list[Cut]) -> list[int]:
    """Dónde se puede cortar la lista: los agujeros que trabajan casi igual van juntos, y así el dibujo sale simétrico si la pieza lo es."""
    return [*(i for i in range(1, len(cuts)) if cuts[i].work > cuts[i - 1].work * 1.04), len(cuts)]
