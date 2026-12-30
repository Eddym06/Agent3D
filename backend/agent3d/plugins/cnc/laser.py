"""El láser: sigue el archivo final sobre la plancha, dice qué trozos se sueltan y cuándo, y los mide contra la pieza. También hace el programa, con el ancho de corte ya descontado.

Las medidas salen de recortar la plancha en plano con el ancho del haz, no de la rejilla que se ve en pantalla. No calcula calor, humo ni si el láser puede con el material: eso lo
dice una prueba de corte de la persona.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
from typing import Any, Literal

import numpy as np
from manifold3d import CrossSection, JoinType, OpType
from pydantic import Field
from scipy.spatial import cKDTree

from ...core.bus import Context, Params, command
from ...core.errors import A3DError
from ...core.materials import family
from ..exports import outline
from ..exports.files import file_info, write_unique
from ..making.plan import mm
from ..print import motion
from . import edges
from .cut import Result
from .program import CUT, RAPID, WAIT, Program, parse

VERSION = 2  # Sube al cambiar el cálculo: lo guardado deja de valer.
MACHINE = {"name": "Láser de pórtico genérico", "travel": [400.0, 400.0], "rapid": 6000.0, "accel": 1000.0, "max_s": 1000.0}
MARGIN = 8.0  # mm de plancha alrededor de lo que se corta, si no se dice su medida
CELLS = 110_000  # Solo para la pantalla
MOST_SEGMENTS = 60_000
SAG = 0.005  # mm entre un arco y sus trozos rectos
NOTE = ("Sigue el archivo real y recorta la plancha con el ancho de corte dado. No sabe si tu láser puede con el material, ni cuánto quema el borde, ni si el foco está bien: haz antes una prueba "
        "de corte. Supone el modo láser de GRBL ($32=1), que apaga el haz en los G0. No asegura que el programa sea seguro: gafas, extracción de humos y nunca sin vigilar.")
Loop = np.ndarray  # (n, 2) mm, cerrado sin repetir el primero


class LaserMachineIn(Params):
    name: str | None = Field(None, max_length=80)
    travel: tuple[float, float] | None = Field(None, description="X, Y, mm")
    rapid: float | None = Field(None, gt=0, le=200_000, description="mm/min")
    accel: float | None = Field(None, gt=0, le=50_000, description="mm/s²")
    max_s: float | None = Field(None, gt=0, le=100_000, description="S a plena potencia: $30 de GRBL")


class LaserParams(Params):
    file: str = Field(min_length=1, description="Programa: .nc, .gcode…")
    part: str = Field(description="Pieza que tiene que salir")
    kerf: float | None = Field(None, gt=0, le=5, description="Ancho de corte medido, mm")
    cut_power: float | None = Field(None, gt=0, le=100, description="Potencia, %, con la que ese láser atraviesa esa plancha en una pasada a `cut_speed`")
    cut_speed: float | None = Field(None, gt=0, le=100_000, description="mm/min")
    sheet: tuple[float, float] | None = Field(None, description="Plancha, mm, con el cero en su esquina")
    laser: LaserMachineIn | None = Field(None, description="Datos de la máquina")


# --- Contornos --------------------------------------------------------------------------------


def _loop(prims: list[dict[str, Any]]) -> Loop:
    """Los trozos exactos de un contorno, en puntos."""
    out: list[tuple[float, float]] = []
    for q in prims:
        kind = q["kind"]
        if kind == "line":
            out += [tuple(q["from"])]
        elif kind == "points":
            out += [tuple(p) for p in q["points"][:-1]]
        else:
            r, (cx, cy) = q["radius"], q["center"]
            begin, sweep = (0.0, 2 * math.pi) if kind == "circle" else (outline._arc_angles(q)[0], outline._arc_sweep(q) * (1 if outline._arc_ccw(q) else -1))
            n = max(2, math.ceil(abs(sweep) / (2 * math.acos(max(1 - SAG / max(r, SAG), 0)))))
            out += [(cx + r * math.cos(begin + sweep * i / n), cy + r * math.sin(begin + sweep * i / n)) for i in range(n)]
    return np.array(out, float)


def _area(p: Loop) -> float:
    q = np.roll(p, -1, axis=0)
    return float((p[:, 0] * q[:, 1] - q[:, 0] * p[:, 1]).sum() / 2)


def _region(outer: Loop, holes: list[Loop]) -> CrossSection:
    return CrossSection.even_odd([outer, *holes])


def _flat(ctx: Context, pid: str) -> tuple[Loop, list[Loop], float, list[str]]:
    """Contorno, huecos, grosor y avisos de una pieza de plancha, vista por su cara mayor. Una chapa de ForgeDown va desplegada."""
    part = ctx.part(pid)
    from ..forge import designs

    design = designs(ctx.doc).get(pid)
    sheet = outline._forge_sheet(ctx, part, design) if design else None
    if sheet is not None and sheet[0].get("thickness_mm"):
        data, notes = sheet
        outer, holes = [outline._unfold_prim(s) for s in data.get("contour", [])], [[outline._unfold_prim(s) for s in w] for w in data.get("holes", [])]
        thick = float(data["thickness_mm"])
    else:
        if ctx.geometry.meta(part.geometry).source == "mesh":
            raise A3DError("mesh_has_no_face", f"«{part.name}» es una malla: no tiene un contorno exacto que cortar.", status=422, hint="Impórtala en STEP o hazla sin esculpir.")
        _, outer, holes, face = outline._face_outline(ctx, part, None, SAG)
        notes = outline._not_a_plate(ctx, part, face)
        along = [np.array(tuple(v), float) @ np.array(face.normal, float) for v in ctx.geometry.shape(part.geometry).vertices()]
        thick = float(max(along) - min(along))
    out = _loop(outer)
    if len(out) < 3 or thick <= 0:
        raise A3DError("laser_no_outline", f"«{part.name}» no da un contorno que cortar.", status=422)
    return out, [_loop(h) for h in holes], thick, list(notes)


def _dense(p: Loop, step: float) -> tuple[np.ndarray, np.ndarray]:
    """Trozos cortos del contorno: (principio, final)."""
    q = np.roll(p, -1, axis=0)
    n = np.maximum(1, np.ceil(np.linalg.norm(q - p, axis=1) / step)).astype(int)
    k = np.repeat(np.arange(len(p)), n)
    f = (np.arange(len(k)) - np.repeat(np.cumsum(n) - n, n)) / n[k]
    a, d = p[k] + (q - p)[k] * f[:, None], (q - p)[k] / n[k][:, None]
    return a, a + d


def _nearest(points: np.ndarray, a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """Distancia exacta de cada punto al contorno hecho de los trozos cortos a-b."""
    _, near = cKDTree((a + b) / 2).query(points, min(4, len(a)))
    near = near.reshape(len(points), -1)
    p, d = a[near], (b - a)[near]
    t = np.clip(((points[:, None] - p) * d).sum(2) / np.maximum((d * d).sum(2), 1e-18), 0, 1)
    return np.linalg.norm(points[:, None] - p - d * t[..., None], axis=2).min(1)


def _inside(loops: list[Loop], p: np.ndarray) -> np.ndarray:
    odd = np.zeros(len(p), bool)
    for loop in loops:
        odd ^= motion._inside([tuple(q) for q in loop], p[:, 0], p[:, 1])
    return odd


def _tilt(p: Loop) -> float:
    """Giro del rectángulo más pequeño que lo encierra."""
    hull = CrossSection.even_odd([p]).hull().to_polygons()[0]
    side = np.roll(hull, -1, axis=0) - hull
    best = min(np.unique(np.round(np.arctan2(side[:, 1], side[:, 0]) % (math.pi / 2), 6)),
               key=lambda a: float(np.prod(np.ptp(hull @ np.array([[math.cos(a), -math.sin(a)], [math.sin(a), math.cos(a)]]), axis=0))))
    return float(best)


def _match(target: CrossSection, piece: CrossSection) -> tuple[float, CrossSection]:
    """Pone la pieza buscada encima del trozo cortado, girada o del revés, y dice qué parte del área no coincide."""
    def corner(c: CrossSection) -> tuple[float, float]:
        x0, y0, x1, y1 = c.bounds()
        return (x0 + x1) / 2, (y0 + y1) / 2

    cx, cy = corner(piece)
    there, best = _tilt(max(piece.to_polygons(), key=lambda p: abs(_area(p)))), (math.inf, target)
    for flip in (False, True):
        base = target.mirror((1, 0)) if flip else target
        turn = there - _tilt(max(base.to_polygons(), key=lambda p: abs(_area(p))))
        for deg in {round(math.degrees(turn) + 90 * k, 4) % 360 for k in range(4)} | {0.0, 90.0, 180.0, 270.0}:
            one = base.rotate(deg)
            x, y = corner(one)
            one = one.translate((cx - x, cy - y))
            off = ((one - piece).area() + (piece - one).area()) / max(target.area(), 1e-9)
            if off < best[0] - 1e-9:
                best = off, one
    return best


# --- Simular ----------------------------------------------------------------------------------


def follow(p: Program, target: CrossSection, thick: float, kerf: float, known: float | None, sheet: tuple[float, float] | None, machine: dict[str, Any], text: str, progress: Any) -> Result:
    """`known`: potencia (%) entre velocidad (mm/min) con la que se atraviesa la plancha en una pasada."""
    m = p.moves
    kinds, lines, feed = m[:, 3].astype(int), m[:, 7].astype(int), np.maximum(m[:, 4], 1e-3)
    points = np.vstack([p.start, m[:, :3]])
    power = np.minimum(100 * np.abs(m[:, 5]) / machine["max_s"], 100)
    beam = (kinds == CUT) & (power > 0) & (np.linalg.norm(np.diff(points[:, :2], axis=0), axis=1) > 1e-6)
    fast = machine["rapid"] / 60
    body = motion.Machine(speed=(fast, fast, fast, 1), accel=(machine["accel"],) * 3 + (1,), jerk=(4, 4, 4))
    rows = np.column_stack([points[1:], np.zeros(len(m)), np.where(kinds == RAPID, fast * math.sqrt(2), feed / 60), np.full(len(m), machine["accel"]), np.zeros((len(m), 2)), p.seconds, m[:, 8]])
    seconds, _ = motion.plan(rows, points[0], body)
    end = np.cumsum(seconds)
    issues = [{**i, "time_s": 0.0, "at": None} for i in p.issues if i["code"] not in ("length_offset",)]

    def warn(code: str, level: str, k: int | None, message: str, fix: str, at: Any = None) -> None:
        spot = at if at is not None else None if k is None else points[k + 1, :2]
        issues.append({"code": code, "level": level, "message": message, "fix": fix, "line": int(lines[k or 0]), "count": 1, "time_s": round(float(end[k]), 2) if k is not None else 0.0,
                       "at": None if spot is None else [round(float(spot[0]), 2), round(float(spot[1]), 2), 0.0]})

    a, b, on = points[:-1, :2][beam], points[1:, :2][beam], np.flatnonzero(beam)
    dose = power[beam] / feed[beam]
    # Repasar la misma línea suma: así se corta en varias pasadas.
    through, done = np.zeros(len(on), bool), np.zeros(len(on))
    need = known if known else 0.7 * float(dose.max()) if len(dose) else 1.0
    if len(on):
        low, high = np.minimum(np.round(a, 2), np.round(b, 2)), np.maximum(np.round(a, 2), np.round(b, 2))
        falling = ((a - b)[:, 0] * (a - b)[:, 1] < 0).astype(float)
        _, same = np.unique(np.column_stack([low, high, falling]), axis=0, return_inverse=True)
        order = np.lexsort((np.arange(len(on)), same.ravel()))
        group, total = same.ravel()[order], np.cumsum(dose[order])
        first = np.r_[True, group[1:] != group[:-1]]
        before = np.maximum.accumulate(np.where(first, total - dose[order], 0))
        done[order] = (total - before) / need
        through = (done >= 0.98) & (done - dose / need < 0.98)  # Solo la pasada que la atraviesa
    cut_a, cut_b, cut_k = a[through], b[through], on[through]
    if len(cut_k) > MOST_SEGMENTS:
        raise A3DError("laser_too_long", f"El programa atraviesa la plancha con {len(cut_k)} trazos: demasiados para medirlos.", status=422,
                       hint="Si es un grabado, da `cut_power` y `cut_speed`: así se sabe qué corta y qué solo marca.")
    if sheet:
        low, high = np.zeros(2), np.array(sheet, float)
    else:
        reach = np.vstack([a, b]) if len(a) else points[:, :2]
        low, high = reach.min(0) - MARGIN, reach.max(0) + MARGIN
    size = high - low
    whole = CrossSection.square(tuple(size)).translate(tuple(low))
    progress(0.3, "Recortando la plancha")
    if not len(on):
        warn("nothing", "high", None, "No enciende el láser en ningún trazo.", "Mira que el archivo lleve M3 o M4 y S mayor que cero. Con M106 (Marlin) no se puede simular aquí.")
    loose: list[dict[str, Any]] = []
    if len(cut_k):
        n = max(12, math.ceil(math.pi / math.acos(max(1 - 0.002 / (kerf / 2), -1)))) if kerf > 0.004 else 12
        dot = np.column_stack([np.cos(np.arange(n) * 2 * np.pi / n), np.sin(np.arange(n) * 2 * np.pi / n)]) * kerf / 2
        trace = CrossSection.batch_boolean([CrossSection.hull_points(np.vstack([dot + s, dot + e])) for s, e in zip(cut_a, cut_b, strict=True)], OpType.Add)
        middle, length = (cut_a + cut_b) / 2, np.linalg.norm(cut_b - cut_a, axis=1)
        for one in (whole - trace).decompose():
            loops = one.to_polygons()
            outer = max(loops, key=lambda q: abs(_area(q)))
            edge = np.r_[outer.min(0) - low, high - outer.max(0)]
            if edge.min() < 1e-6 or one.area() < 1e-3:  # Sigue siendo la plancha, o es polvo
                continue
            near = _nearest(middle, *_dense(outer, 0.5)) < kerf / 2 + 0.03
            last = int(cut_k[near].max()) if near.any() else int(cut_k[-1])
            loose.append({"region": one, "loops": loops, "outer": outer, "k": last, "time": float(end[last])})
            late = np.flatnonzero((on > last) & _inside([outer], (a + b) / 2)) if len(a) else np.zeros(0, int)
            loose[-1]["late"] = on[late]
        cut_mm = float(length.sum())
    else:
        cut_mm = 0.0
    marked = ~np.isin(np.arange(len(on)), np.flatnonzero(done >= 0.98)) if len(on) else np.zeros(0, bool)
    progress(0.6, "Midiendo las piezas")

    good = []
    goal = target.area()
    for one in loose:
        one["part"] = False
        if not 0.6 < one["region"].area() / goal < 1.5:
            continue
        off, placed = _match(target, one["region"])
        if off > max(0.12, 1.2 * kerf * sum(np.linalg.norm(np.roll(q, -1, 0) - q, axis=1).sum() for q in target.to_polygons()) / goal):
            continue
        one["part"] = True
        a0, b0 = (np.vstack(x) for x in zip(*(_dense(q, 0.4) for q in placed.to_polygons()), strict=True))
        a1, b1 = (np.vstack(x) for x in zip(*(_dense(q, 0.4) for q in one["loops"]), strict=True))
        gap = _nearest(a0, a1, b1) * np.where(_inside(one["loops"], a0), 1, -1)  # + = sobra material, − = falta
        good.append({"smaller_max_mm": round(max(0.0, -float(gap.min())), 3), "bigger_max_mm": round(max(0.0, float(gap.max())), 3), "offset_mm": round(float(np.median(gap)), 3),
                     "size": [round(float(v), 3) for v in np.ptp(one["outer"], axis=0)], "released_s": round(one["time"], 1), "k": one["k"], "at": a0[int(np.argmax(np.abs(gap)))]})
    for one in loose:
        if one["part"] and len(one["late"]):
            warn("loose_cut", "high", int(one["late"][0]), "Sigue cortando dentro de una pieza que ya se ha soltado: puede moverse, girar o levantarse, y el resto saldría fuera de sitio.",
                 "Corta primero los huecos y deja el contorno para el final.")
            break
    if len(on) and not good:
        if loose and max(x["region"].area() for x in loose) > 0.3 * goal:
            warn("wrong_shape", "high", loose[0]["k"], "Lo que se suelta no tiene la forma de la pieza.", "Comprueba que es el archivo de esta pieza, su escala y sus unidades (G20 son pulgadas).")
        else:
            weak = bool(marked.any()) and known is not None
            warn("not_released", "high", int(on[-1]), "La pieza no se suelta de la plancha: " + (f"con esa potencia solo llega al {100 * float(done.max()):.0f} % de lo que hace falta." if weak and not through.any() else "su contorno no queda cortado entero."),
                 "Baja la velocidad o da más pasadas." if weak else "Mira si el contorno cierra, o si lleva puentes a propósito para que no se caiga.")
    for one in good[:1]:
        if abs(one["offset_mm"] + kerf / 2) < 0.15 * kerf and kerf >= 0.05:
            warn("no_kerf", "medium", one["k"], f"El programa no descuenta el ancho de corte: la pieza sale {mm(kerf)} mm más pequeña y sus huecos {mm(kerf)} mm más grandes.", "Activa la compensación en tu programa o haz el archivo con cnc.laser_program.")
        elif max(one["smaller_max_mm"], one["bigger_max_mm"]) > max(0.1, kerf):
            warn("off_size", "high", one["k"], f"La pieza no sale a su medida: falta hasta {mm(one['smaller_max_mm'])} mm y sobra hasta {mm(one['bigger_max_mm'])} mm.", "Mira ese punto en la pantalla.", at=one["at"])
    holes = [CrossSection.even_odd([q]) for q in target.to_polygons() if q is not None]
    outer_area = max(h.area() for h in holes)
    tight = sum(h.area() < outer_area - 1e-9 and h.offset(-thick / 2, JoinType.Round).is_empty() for h in holes)
    if tight:
        warn("small_hole", "medium", None, f"Hay {tight} {'hueco más estrecho' if tight == 1 else 'huecos más estrechos'} que el grosor de la plancha ({mm(thick)} mm): suelen salir cónicos o quemados.", "Haz una prueba, o márcalos y pásales una broca.")
    # Lo que desaparece al encoger y volver a crecer medio grosor es más fino que la plancha. Una esquina recta solo pierde 0,21·r².
    thin = target - target.offset(-thick / 2, JoinType.Round).offset(thick / 2, JoinType.Round)
    if any(q.area() > thick * thick / 8 for q in thin.decompose()):
        warn("thin_wall", "medium", None, f"Hay paredes más finas que el grosor de la plancha ({mm(thick)} mm): se pueden quemar o partir.", "Ensánchalas en el diseño si puedes.")
    if len(on) and np.abs(m[:, 5]).max() > machine["max_s"] + 1e-6:
        warn("over_power", "medium", int(np.argmax(np.abs(m[:, 5]))), f"Pide S{np.abs(m[:, 5]).max():.0f} y la máquina llega a S{machine['max_s']:g}.", "Mira el valor de $30 y dalo en `laser.max_s`.")
    span = np.ptp(np.vstack([a, b]), axis=0) if len(a) else np.zeros(2)
    if (span > np.array(machine["travel"]) + 0.01).any():
        warn("travel", "high", int(on[0]), f"Necesita {span[0]:.0f} × {span[1]:.0f} mm y la máquina tiene {machine['travel'][0]:g} × {machine['travel'][1]:g}.", "Gira la pieza o usa una máquina mayor.")
    if sheet and len(a):
        out = np.flatnonzero(((np.minimum(a, b) < low - 0.01) | (np.maximum(a, b) > high + 0.01)).any(1))
        if len(out):
            warn("off_sheet", "high", int(on[out[0]]), "Corta fuera de la plancha.", "Mueve el dibujo o el cero.")
    code = re.sub(r"\([^)]*\)|;.*", "", text.upper())
    if (starts := [x.end() for x in re.finditer(r"M0?[34](?!\d)", code)]) and not re.search(r"M0?[25](?!\d)|M30(?!\d)", code[starts[-1]:]) and any(float(v) for v in re.findall(r"S\s*(\d*\.?\d+)", code)[-1:]):
        warn("left_on", "high", len(end) - 1, "El programa termina sin apagar el láser.", "Añade M5 al final.")

    # Lo que se ve: una rejilla donde el corte ocupa al menos una celda.
    c = max(math.sqrt(float(size.prod()) / CELLS), 0.1)
    nx, ny = max(1, math.ceil(size[0] / c)), max(1, math.ceil(size[1] / c))
    spots, times, tall = [np.zeros((0, 2))], [np.zeros(0)], [np.zeros(0)]
    if len(on):
        n = np.maximum(1, np.ceil(np.linalg.norm(b - a, axis=1) / (c / 2))).astype(int)
        if n.sum() < 6_000_000:
            k = np.repeat(np.arange(len(a)), n)
            f = (np.arange(len(k)) - np.repeat(np.cumsum(n) - n, n) + 0.5) / n[k]
            spots, times = [a[k] + (b - a)[k] * f[:, None]], [end[on[k]] - seconds[on[k]] * (1 - f)]
            tall = [thick * (1 - np.clip(np.where(done[k] >= 0.98, 1, 0.6 * done[k]), 0.05, 1))]
    x, y = np.meshgrid(low[0] + (np.arange(nx) + 0.5) * c, low[1] + (np.arange(ny) + 0.5) * c, indexing="ij")
    every = np.column_stack([x.ravel(), y.ravel()])
    for one in loose:
        if not one["part"]:  # El recorte cae entre las lamas
            fell = every[_inside(one["loops"], every)]
            spots.append(fell), times.append(np.full(len(fell), one["time"] + 0.3)), tall.append(np.zeros(len(fell)))
    at, when, height = np.vstack(spots), np.concatenate(times), np.concatenate(tall)
    ij = np.floor((at - low) / c).astype(int)
    ok = (ij >= 0).all(1) & (ij[:, 0] < nx) & (ij[:, 1] < ny)
    cell, when, height = (ij[:, 0] + ij[:, 1] * nx)[ok], np.minimum(when[ok], end[-1]), height[ok]
    order = np.lexsort((when, cell))
    cell, when, height = cell[order], when[order], height[order]
    if len(cell):
        first = np.r_[True, cell[1:] != cell[:-1]]
        lowest = np.minimum.accumulate(height - np.cumsum(first) * 1e4)
        fresh = first | np.r_[True, lowest[1:] < lowest[:-1] - 1e-4]
        cell, when, height = cell[fresh], when[fresh], height[fresh]
        order = np.argsort(when, kind="stable")
        cell, when, height = cell[order], when[order], height[order]
    shown = points.copy()
    shown[:, :2] -= low
    shown[:, 2] = thick
    report = {
        "kind": "laser", "stock": [round(float(size[0]), 3), round(float(size[1]), 3), round(thick, 3)], "zero_at": [round(float(-low[0]), 3), round(float(-low[1]), 3), 0.0], "kerf": kerf,
        "time_s": round(float(end[-1]), 1), "cutting_s": round(float(seconds[beam].sum()), 1), "rapid_s": round(float(seconds[kinds == RAPID].sum()), 1), "wait_s": round(float(seconds[kinds == WAIT].sum()), 1),
        "cut_mm": round(cut_mm, 1), "marked_mm": round(float(np.linalg.norm(b - a, axis=1)[marked].sum()), 1) if len(on) else 0.0,
        "released": [{k: v for k, v in g.items() if k not in ("k", "at")} for g in good], "scraps": sum(not x["part"] for x in loose), "moves": len(m), "lines": p.lines,
        "warnings": sorted(issues, key=lambda w: (w["level"] != "high", w["time_s"])),
    }
    return Result(end, shown, p, c, (nx, ny), (0.0, 0.0), when, cell, height, np.zeros(nx * ny, np.uint8), np.zeros(nx * ny, np.float32), report,
                  nudge=edges.beam(a - low, b - low, kerf, thick, c, (nx, ny), (when, cell, height)))


@command("cnc.laser", "Simular el láser", kind="query", job=True, targets=lambda p: [p.part],
         examples=[{"file": "placa.nc", "part": "p_1a2b3c4d", "kerf": 0.15, "cut_power": 90, "cut_speed": 300}])
def laser(ctx: Context, p: LaserParams) -> dict[str, Any]:
    """Sigue el programa real de un láser y recorta la plancha: qué se suelta y cuándo, y cuánto se aparta de la pieza. `released` = piezas que salen, con lo que les falta
    (`smaller_max_mm`) y les sobra (`bigger_max_mm`). `warnings` con línea, segundo y arreglo. `kerf`, `cut_power` y `cut_speed` los da la persona, de una prueba en su máquina; sin
    ellos salen en `assumed`. No sabe si el láser puede con el material. Se ve en Producir y se mueve con cnc.machine. No arranca nada."""
    from . import MAX_BYTES, SUFFIXES, _folder

    path = ctx.app.resolve(p.file, suffixes=SUFFIXES, base="subidas")
    if path.stat().st_size > MAX_BYTES:
        raise A3DError("program_large", "Ese programa pasa de 80 MB.", status=413)
    if (p.cut_power is None) != (p.cut_speed is None):
        raise A3DError("laser_setting", "`cut_power` y `cut_speed` van juntos.", status=422)
    raw = path.read_bytes()
    text = raw.decode("utf-8", "replace")
    machine = {**MACHINE, **(p.laser.model_dump(exclude_none=True) if p.laser else {})}
    outer, holes, thick, notes = _flat(ctx, p.part)
    try:
        program = parse(text, 0.0)
    except ValueError as exc:
        raise A3DError("program_unreadable", f"No se puede simular ese archivo: {exc}.", status=422, hint="Tiene que ser G-code.") from exc
    part = ctx.part(p.part)
    kerf = p.kerf or 0.2
    known = p.cut_power / p.cut_speed if p.cut_power and p.cut_speed else None
    asked = p.model_dump(mode="json", exclude={"file"})
    key = hashlib.sha256(raw + json.dumps([VERSION, "laser", path.name, asked, machine, ctx.doc.geometries[part.geometry].model_dump(mode="json"), part.material], sort_keys=True).encode()).hexdigest()[:12]
    folder = _folder(ctx.app.home)
    report = folder / f"{key}.json"
    if not (report.is_file() and (folder / f"{key}.a3dc").is_file()):
        ctx.job.progress(0.1, "Siguiendo el programa")
        result = follow(program, _region(outer, holes), thick, kerf, known, p.sheet, machine, text, ctx.job.progress)
        if family(part.material) in ("abs", "pom"):
            result.report["warnings"].append({"code": "fumes", "level": "high", "message": "Ese plástico suelta humo tóxico o arde con facilidad al cortarlo con láser.", "fix": "Usa otro material o la fresadora.", "line": 1, "count": 1, "time_s": 0.0, "at": None})
        (folder / f"{key}.a3dc").write_bytes(result.encode())
        (folder / f"{key}.nc").write_bytes(raw)
        assumed = [*(["kerf"] if p.kerf is None else []), *(["cut"] if known is None else []), *(["stock"] if p.sheet is None else []), *(["machine"] if p.laser is None else [])]
        out = {"id": key, "file": path.name, "part": p.part, "name": part.name, "material": part.material, "draft": True, **result.report, "cut_power": p.cut_power, "cut_speed": p.cut_speed, "assumed": assumed, "notes": notes, "machine": machine, "note": NOTE,
               "zero": "bottom_corner", "grip": 0, "shapes": []}
        report.write_text(json.dumps(out, ensure_ascii=False), "utf-8")
    out = json.loads(report.read_text("utf-8")) | {"path": str(path)}
    (folder / f"{re.sub(r'[^A-Za-z0-9_]', '_', ctx.doc.id)}.last").write_text(key, "utf-8")
    ctx.emit("cnc.simulated", {"simulation": out})
    return {k: v for k, v in out.items() if k not in ("shapes", "path", "zero", "grip")}


# --- Hacer el programa ------------------------------------------------------------------------


class LaserProgramParams(Params):
    part: str = Field(description="Pieza de plancha")
    kerf: float = Field(gt=0, le=5, description="Ancho de corte medido, mm")
    cut_power: float = Field(gt=0, le=100, description="Potencia, %")
    cut_speed: float = Field(gt=0, le=100_000, description="mm/min")
    passes: int = Field(1, ge=1, le=50)
    mode: Literal["M3", "M4"] = Field("M4", description="M4 baja la potencia al frenar; M3 la deja fija")
    lead: float = Field(2, ge=0, le=20, description="Entrada desde el recorte, mm")
    max_s: float = Field(1000, gt=0, le=100_000, description="S a plena potencia: $30 de GRBL")
    name: str | None = Field(None, max_length=120)


def _start(loop: Loop, region: CrossSection, lead: float) -> tuple[Loop, np.ndarray]:
    """Empieza en mitad del lado más largo y entra desde el lado que se tira. `region` es ese lado."""
    q = np.roll(loop, -1, axis=0)
    side = np.linalg.norm(q - loop, axis=1)
    k = int(np.argmax(side))
    begin = (loop[k] + q[k]) / 2
    way = np.array([-(q[k] - loop[k])[1], (q[k] - loop[k])[0]]) / side[k]
    path = np.vstack([begin, np.roll(loop, -k - 1, axis=0), begin])
    loops = region.to_polygons()
    for reach in (lead, lead / 2, lead / 4):
        for sign in (1, -1):
            far = begin + way * sign * reach
            if reach > 0 and _inside(loops, (begin + (far - begin) * np.linspace(0.05, 1, 12)[:, None])).all():
                return path, far
    return path, begin


@command("cnc.laser_program", "Hacer el programa del láser", kind="control", blocking=True, targets=lambda p: [p.part],
         examples=[{"part": "p_1a2b3c4d", "kerf": 0.15, "cut_power": 90, "cut_speed": 300}])
def laser_program(ctx: Context, p: LaserProgramParams) -> dict[str, Any]:
    """Escribe el G-code (GRBL) que corta una pieza de plancha: huecos primero, contorno al final y ancho de corte descontado. Potencia, velocidad y `kerf` los da la persona, de una prueba
    en su máquina: no los inventes. Compruébalo después con cnc.laser. No graba ni manda nada a la máquina."""
    outer, holes, thick, notes = _flat(ctx, p.part)
    part = ctx.part(p.part)
    lost = []

    def grown(loop: Loop, by: float) -> list[Loop]:
        return CrossSection.even_odd([loop]).offset(by, JoinType.Miter, 4).simplify(0.002).to_polygons()

    shift = np.array([p.lead + p.kerf + 2] * 2) - outer.min(0)
    paths = []
    for h in holes:
        inner = grown(h, -p.kerf / 2)
        if not inner:
            lost.append(h.mean(0))
        paths += [(q + shift, CrossSection.even_odd([q + shift])) for q in inner]
    if lost:
        raise A3DError("laser_hole_small", f"{len(lost)} {'hueco es más estrecho' if len(lost) == 1 else 'huecos son más estrechos'} que el ancho de corte ({mm(p.kerf)} mm).", status=422, hint="Hazlos mayores o quítalos y pásales una broca.")
    around = grown(outer, p.kerf / 2)[0] + shift
    ordered, at = [], np.zeros(2)
    while paths:  # El hueco más cercano primero
        k = min(range(len(paths)), key=lambda i: float(np.linalg.norm(paths[i][0].mean(0) - at)))
        ordered.append(paths.pop(k))
        at = ordered[-1][0].mean(0)
    size = np.ptp(around, axis=0) + 2 * (p.lead + 2)
    ordered.append((around, CrossSection.square((1e4, 1e4)).translate((-5e3, -5e3)) - CrossSection.even_odd([around])))
    power = p.cut_power / 100 * p.max_s
    title = re.sub(r"[^\w .-]", "", part.name)[:60]
    rows = [f"; Agent3D: {title}, plancha de {thick:g} mm, corte de {p.kerf:g} mm", f"; Necesita el modo laser de GRBL ($32=1) y $30={p.max_s:g}", "; Cero: esquina de delante a la izquierda de la plancha", "G21", "G90", "G94", "G17", "M5"]
    for loop, region in ordered:
        path, far = _start(loop, region, p.lead)
        rows += [f"G0 X{far[0]:.3f} Y{far[1]:.3f}", f"{p.mode} S{power:.0f}"]
        if np.linalg.norm(far - path[0]) > 1e-6:
            rows.append(f"G1 X{path[0][0]:.3f} Y{path[0][1]:.3f} F{p.cut_speed:g}")
        for _ in range(p.passes):
            rows += [f"G1 X{x:.3f} Y{y:.3f} F{p.cut_speed:g}" for x, y in path[1:]]
        rows.append("M5")
    rows += ["G0 X0 Y0", "M30", ""]
    file = write_unique(ctx.app.home / "exportes", p.name or part.name, ".nc", "\n".join(rows).encode("utf-8"))
    long = sum(float(np.linalg.norm(np.roll(q, -1, 0) - q, axis=1).sum()) for q, _ in ordered)
    return {**file_info(file), "part": part.id, "sheet": [round(float(v), 1) for v in size], "thickness_mm": round(thick, 3), "holes": len(ordered) - 1, "cut_mm": round(long * p.passes, 1), "kerf": p.kerf, "passes": p.passes,
            "draft": True, "warnings": notes, "next": "Compruébalo con cnc.laser y haz una prueba en un recorte antes de cortar la buena."}
