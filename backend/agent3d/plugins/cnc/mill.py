"""Hace el programa de la fresadora desde la forma de la pieza: planear, vaciar por niveles, repasar rincones con una fresa menor y taladrar.

Es 2,5D: a cada altura la herramienta barre todo lo que no tenga pieza encima, así que nunca corta por debajo de un saliente ni se come la pieza. Las caras inclinadas o curvas quedan en
escalones. El bloque lleva una suela por abajo para la mordaza, que se quita después dándole la vuelta.
"""

from __future__ import annotations

import math
import re
from typing import Any, Literal

import numpy as np
from manifold3d import CrossSection, JoinType, Manifold, Mesh, OpType
from pydantic import Field

from ...core.bus import Context, Params, command
from ...core.errors import A3DError
from ...core.materials import family
from ..exports.files import file_info, write_unique
from .cut import STOCKS, aside
from .laser import _inside

END_MILLS = (12.0, 10.0, 8.0, 6.0, 5.0, 4.0, 3.0, 2.0)
DRILL_MAX = 13.0
METALS = ("aluminum", "steel", "steel_hard", "stainless", "brass", "cast_iron")
SOLE = 6.0  # mm de bloque que quedan por debajo para agarrar
GRIP = 4.0
EPS = 0.01


class MillProgramParams(Params):
    part: str
    side: Literal["+x", "-x", "+y", "-y", "+z", "-z"] | None = Field(None, description="Cara que queda arriba. Vacío = la primera que se fresa")
    turn: Literal[0, 90, 180, 270] = 0
    mill: float | None = Field(None, ge=1, le=25, description="Fresa principal, mm. Vacío = según la pieza")
    fine: float | None = Field(None, ge=0.5, le=25, description="Fresa de rincones, mm")
    max_rpm: float = Field(8100, gt=0, le=60_000)
    margin: float = Field(4, ge=1, le=30, description="mm de bloque alrededor")
    name: str | None = Field(None, max_length=80)


def _solid(tri: np.ndarray) -> Manifold:
    flat = tri.reshape(-1, 3).astype(np.float32)
    points, index = np.unique(np.round(flat, 4), axis=0, return_inverse=True)
    faces = index.reshape(-1, 3)
    faces = faces[(faces[:, 0] != faces[:, 1]) & (faces[:, 1] != faces[:, 2]) & (faces[:, 0] != faces[:, 2])]
    return Manifold(Mesh(points.astype(np.float32), faces.astype(np.uint32)))


def _flats(tri: np.ndarray) -> list[float]:
    """Alturas de las caras horizontales que miran arriba, de arriba abajo."""
    n = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    area = np.linalg.norm(n, axis=1) / 2
    up = n[:, 2] > 0.9999 * 2 * np.maximum(area, 1e-12)
    z = np.round(tri[up].mean(axis=1)[:, 2], 2)
    return sorted((float(v) for v in np.unique(z) if area[up][z == v].sum() > 0.5), reverse=True)


def _circle(q: np.ndarray) -> tuple[float, float, float] | None:
    if len(q) < 8:
        return None
    centre = (q.min(0) + q.max(0)) / 2
    r = np.linalg.norm(q - centre, axis=1)
    return (float(centre[0]), float(centre[1]), 2 * float(r.max())) if np.ptp(r) < 0.02 + 0.01 * r.max() else None


def _length(q: np.ndarray) -> float:
    return float(np.linalg.norm(np.roll(q, -1, 0) - q, axis=1).sum())


class _Writer:
    def __init__(self, safe: float) -> None:
        self.rows: list[str] = []
        self.safe = safe
        self.at: tuple[float, float, float] | None = None  # Dónde está la punta, o None si está arriba

    def tool(self, n: int, words: str, rpm: float, wet: bool) -> None:
        if self.rows:
            self.rows.append("M9")
        self.rows += [f"(T{n} {words})", f"T{n} M6", f"S{rpm:.0f} M3", f"G0 G43 H{n} Z{self.safe + 20:.3f}", *(["M8"] if wet else [])]
        self.at = None

    def up(self) -> None:
        self.rows.append(f"G0 Z{self.safe:.3f}")
        self.at = None

    def over(self, x: float, y: float) -> None:
        self.rows += [f"G0 X{x:.3f} Y{y:.3f}", f"G0 Z{self.safe:.3f}"]

    def cut(self, x: float, y: float, z: float, f: float) -> None:
        self.rows.append(f"G1 X{x:.3f} Y{y:.3f} Z{z:.3f} F{f:.0f}")
        self.at = (x, y, z)


def _rings(domain: CrossSection, step: float) -> list[tuple[int, np.ndarray]]:
    """Contornos paralelos, con su profundidad: 0 = el borde, que se hace el último."""
    out, k = [], 0
    while not domain.is_empty() and k < 400:
        for q in domain.simplify(0.003).to_polygons():
            q = np.asarray(q, float)
            if len(q) >= 3 and _length(q) > 0.05:
                out.append((k, q))
        domain = domain.offset(-step, JoinType.Round)
        k += 1
    return out


def _clear(w: _Writer, one: CrossSection, is_open: bool, z: float, above: float, d: float, feed: float, plunge: float) -> None:
    """Vacía una zona a la altura `z`: entra por fuera si está abierta y en rampa si está cerrada, y acaba por el borde."""
    rings = _rings(one, 0.55 * d)
    if not rings:
        return
    loops = one.to_polygons()
    loops = [np.asarray(q, float) for q in loops]
    deep = max(k for k, _ in rings)
    order = [q for k in range(deep, -1, -1) for kk, q in rings if kk == k]
    if is_open:  # El contorno más ancho va por el aire: por ahí se entra
        outer = max(order, key=lambda q: float(np.ptp(q[:, 0]) * np.ptp(q[:, 1])))
        order = [outer, *(q for q in order if q is not outer)]
    else:
        wide = next((q for q in order if _length(q) > 1.5 * d), order[-1])
        order = [wide, *(q for q in order if q is not wide)]
    for i, q in enumerate(order):
        if w.at is not None:
            here = np.array(w.at[:2])
            q = np.roll(q, -int(np.argmin(np.linalg.norm(q - here, axis=1))), axis=0)
            gap = np.linalg.norm(q[0] - here)
            way = here + (q[0] - here) * np.linspace(0, 1, max(2, math.ceil(gap / 0.4)))[1:-1, None]
            if gap < 2.5 * d and (not len(way) or _inside(loops, way).all()):
                w.cut(*q[0], z, feed)
                for x, y in [*q[1:], q[0]]:
                    w.cut(x, y, z, feed)
                continue
            w.up()
        w.over(*q[0])
        if is_open and i == 0:
            w.rows.append(f"G0 Z{z:.3f}")
            w.at = (*q[0], z)
        else:  # Rampa de unos 3° por el propio contorno
            start = above + 0.3
            w.rows.append(f"G0 Z{start:.3f}")
            long, drop = _length(q), start - z
            if long > 0.05 * d:
                turns = min(max(1, math.ceil(drop / (long * math.tan(math.radians(3))))), 60)
                ends = np.vstack([q[1:], q[:1]])
                steps = np.linalg.norm(ends - np.vstack([q]), axis=1)
                gone = 0.0
                for _ in range(turns):
                    for p, s in zip(ends, steps, strict=True):
                        gone += float(s)
                        w.cut(p[0], p[1], start - drop * min(gone / (turns * long), 1), feed * 0.6)
            else:
                w.cut(*q[0], z, plunge)
        for x, y in [*q[1:], q[0]]:
            w.cut(x, y, z, feed)
    w.up()


@command("cnc.mill_program", "Hacer el programa de la fresadora", kind="control", blocking=True, targets=lambda p: [p.part], examples=[{"part": "p_1a2b3c4d"}])
def mill_program(ctx: Context, p: MillProgramParams) -> dict[str, Any]:
    """Escribe el G-code que saca una pieza de un bloque desde un lado: planear, vaciar por niveles, rincones y agujeros, con cambios de herramienta. Pasa `simulate` a cnc.simulate para
    comprobarlo y verlo: siempre, antes de usarlo. Borrador: velocidades orientativas, caras curvas en escalones; lo de la otra cara pide otro programa con `side`."""
    from . import SimulateParams, _place

    part = ctx.part(p.part)
    bare = SimulateParams(file="-", part=p.part, side=p.side, turn=p.turn)
    size = _place(ctx, bare, "block")["size"]
    stock = [round(float(size[0]) + 2 * p.margin, 1), round(float(size[1]) + 2 * p.margin, 1), round(float(size[2]) + 1 + SOLE, 1)]
    corner = [round((stock[k] - float(size[k])) / 2, 3) for k in (0, 1)] + [SOLE]
    place = _place(ctx, bare.model_copy(update={"stock": tuple(stock), "part_at": tuple(corner)}), "block")
    tri = place["tri"]
    solid = _solid(tri)
    if solid.is_empty():
        raise A3DError("not_solid", f"«{part.name}» no se puede leer como un sólido.", hint="Repárala o vuelve a importarla.")
    kind = family(part.material)
    speed, chip, _ = STOCKS.get(kind or "", (200, 0.01, 0))
    metal, wet = kind in METALS or kind is None, kind in METALS
    top, bottom = float(tri[:, :, 2].max()), float(tri[:, :, 2].min())
    block = CrossSection.square((stock[0], stock[1]))
    levels = [z for z in _flats(tri) if z < top - 0.02]
    floor = bottom - 0.4

    def over(z: float) -> CrossSection:
        """Lo que hay de pieza por encima de z, visto desde arriba."""
        return solid.trim_by_plane((0, 0, 1), z + EPS).project()

    # Agujeros redondos: se siguen hacia abajo mientras no cambian.
    holes: dict[tuple[float, float, float], dict[str, float]] = {}  # Con el diámetro en la clave: una cajera sobre un taladro son dos
    for z in [*levels, floor + 0.4]:
        for one in (block - over(z)).decompose():
            loops = one.to_polygons()
            c = _circle(np.asarray(loops[0], float)) if len(loops) == 1 else None
            if c and c[2] <= DRILL_MAX:
                d = round(round(c[2] / 0.05) * 0.05, 2)
                holes[(round(c[0], 1), round(c[1], 1), d)] = {"x": c[0], "y": c[1], "d": d, "z": z}
    # Las cajeras y los agujeros ciegos anchos llevan el fondo plano: con fresa, no con broca.
    holes = {k: h for k, h in holes.items() if h["z"] <= bottom + 0.05 or h["d"] <= 4}

    def bored(top_down: CrossSection) -> CrossSection:
        """Los agujeros de broca, a esta altura. Dentro de una cajera o un vaciado no cuentan: ahí se fresa todo."""
        out = []
        for h in holes.values():
            around = CrossSection.circle(h["d"] / 2 + 0.3, 32) - CrossSection.circle(h["d"] / 2 + 0.06, 32)
            if (around.translate((h["x"], h["y"])) ^ top_down).area() > 0.5 * around.area():
                out.append(CrossSection.circle(h["d"] / 2 + 0.05, 64).translate((h["x"], h["y"])))
        return CrossSection.batch_boolean(out, OpType.Add) if out else CrossSection()

    def kept(z: float) -> CrossSection:
        solid_here = over(z)
        return solid_here + bored(solid_here)


    # Fresas: la principal, y otra menor si deja rincones que otra sí alcanza.
    free = {z: block.offset(30, JoinType.Miter) - kept(z) for z in [*levels, floor]}
    closed = [c for z in free for c in free[z].decompose() if not _reaches(c, stock)]
    short = min(stock[0], stock[1])
    big = p.mill or next((d for d in END_MILLS if d <= (10 if metal else 6) and d <= short / 3), 3.0)

    def missed(z: float, d: float) -> CrossSection:
        inner = free[z].offset(-d / 2, JoinType.Round, 2.0, 64)
        return (free[z] - inner.offset(d / 2 + 0.03, JoinType.Round, 2.0, 64)) ^ block

    def lost(d: float) -> float:
        return sum(missed(z, d).area() for z in free)

    small = p.fine
    if small is None and lost(big) > 0.6:
        less = [d for d in END_MILLS if d < big and d >= 2]
        best = min((lost(d) for d in less), default=0.0)
        small = next((d for d in less if lost(d) <= best + 0.15 * (lost(big) - best) + 0.3), None)
        if small and lost(small) > 0.8 * lost(big):
            small = None

    def pace(d: float, teeth: int, share: float = 1.0) -> tuple[float, float]:
        rpm = min(speed * 1000 / (math.pi * d), p.max_rpm)
        return rpm, max(rpm * teeth * chip * d * 0.7 * share, 30)

    w = _Writer(stock[2] + 5)
    used: list[dict[str, Any]] = []
    face = 40.0 if short > 30 else 20.0
    rpm, feed = pace(face, 4, 0.25)
    w.tool(1, f"D={face:g}. CR=0. - face mill", rpm, wet)
    used.append({"tool": 1, "type": "face", "diameter": face})
    lanes = max(1, math.ceil((stock[1] - 0.3 * face) / (0.7 * face)))
    ys = np.linspace(stock[1] / 2 - (lanes - 1) * 0.35 * face, stock[1] / 2 + (lanes - 1) * 0.35 * face, lanes)
    for i, y in enumerate(ys):
        a, b = (-face / 2 - 3, stock[0] + face / 2 + 3)[:: 1 if i % 2 == 0 else -1]
        w.over(a, y)
        w.rows.append(f"G0 Z{top:.3f}")
        w.cut(b, y, top, feed)
        w.up()

    down = {"steel": 0.2, "steel_hard": 0.12, "stainless": 0.15, "cast_iron": 0.25}.get(kind or "", 0.45)
    for n, d in ((2, big), (3, small)):
        if d is None:
            continue
        rpm, feed = pace(d, 3)
        opened = False
        above = top
        for z in [*levels, floor]:
            passes = max(1, math.ceil((above - z) / (down * d)))
            for i in range(1, passes + 1):
                here = above + (z - above) * i / passes
                last = i == passes
                keep = kept(z if last else here)
                limit = block.offset(d / 2 + 1, JoinType.Miter)
                domain = limit - keep.offset(d / 2, JoinType.Round, 2.0, 96)
                if n == 3:  # Solo donde no llegó la grande
                    room = block.offset(30, JoinType.Miter) - keep
                    left = room - room.offset(-big / 2, JoinType.Round, 2.0, 64).offset(big / 2 + 0.03, JoinType.Round, 2.0, 64)
                    left = left.offset(-0.02, JoinType.Round).offset(0.02, JoinType.Round)
                    domain = domain ^ left.offset(d / 2 + 0.4, JoinType.Round) if not left.is_empty() else CrossSection()
                for one in domain.decompose():
                    if one.area() < 1e-4:
                        continue
                    if not opened:
                        w.tool(n, f"D={d:g}. CR=0. - flat end mill", rpm, wet)
                        used.append({"tool": n, "type": "flat", "diameter": d})
                        opened = True
                    _clear(w, one, n == 2 and _reaches(one, stock, d / 2 + 0.9), here, above + (z - above) * (i - 1) / passes if i > 1 else above, d, feed, feed * 0.25)
            above = z

    for k, d in enumerate(sorted({round(h["d"], 2) for h in holes.values()})):
        n = 4 + k
        rpm = min(speed * 0.35 * 1000 / (math.pi * d), p.max_rpm)
        rate = rpm * 2 * chip * d * 0.9
        w.tool(n, f"D={d:g} - drill", rpm, wet)
        used.append({"tool": n, "type": "drill", "diameter": d})
        for h in holes.values():
            if round(h["d"], 2) == d:
                end = h["z"] - (0.3 * d + 0.3 if h["z"] <= bottom + 0.05 else 0)
                w.rows.append(f"G98 G83 X{h['x']:.3f} Y{h['y']:.3f} Z{end:.3f} R{stock[2] + 2:.3f} Q{max(0.8 * d, 1):.2f} F{rate:.0f}")
        w.rows.append("G80")
    w.rows += [f"G0 Z{w.safe + 20:.3f}", "M9", "M5", "M30", "%"]

    title = re.sub(r"[^\w .-]", "", part.name)[:60]
    head = ["%", f"(Agent3D: {title}. BORRADOR: simulalo y revisa velocidades)", f"(Bloque {stock[0]:g} x {stock[1]:g} x {stock[2]:g} mm. Cero: esquina de delante, izquierda y abajo)", "G90 G94 G17 G21 G54"]
    file = write_unique(ctx.app.home / "exportes", p.name or part.name, ".nc", "\n".join([*head, *w.rows, ""]).encode("ascii", "ignore"))
    tight = round(lost(small or big), 1)
    warnings = [] if tight < 1 else [f"Quedan unos {tight:g} mm² de rincones donde no entra ni la fresa de {small or big:g} mm: usa otra menor en `fine` o redondea esas esquinas."]
    if closed and min(c.area() for c in closed) < 0.05:
        warnings.append("Hay huecos diminutos que no se fresan.")
    if (hidden := aside(tri)) > 0:
        warnings.append(f"Este programa deja sin hacer unos {hidden:.0f} mm³: ranuras o taladros de lado, que no se alcanzan ni desde aquí ni dándole la vuelta. Pide otro programa con la pieza de lado (`side`).")
    info = file_info(file)
    return {**info, "part": part.id, "side": place["side"], "stock": stock, "tools": used, "holes": len(holes), "draft": True, "warnings": warnings,
            "simulate": {"file": str(file), "part": part.id, "side": place["side"], "turn": p.turn, "stock": stock, "part_at": corner, "zero": "bottom_corner", "axes": "block", "grip": GRIP},
            "next": f"cnc.simulate con `simulate`. Después, dale la vuelta y quita los {SOLE:g} mm de suela."}


def _reaches(one: CrossSection, stock: list[float], out: float = 5.0) -> bool:
    """Si la zona sale del bloque."""
    x0, y0, x1, y1 = one.bounds()
    return x0 < -out or y0 < -out or x1 > stock[0] + out or y1 > stock[1] + out
