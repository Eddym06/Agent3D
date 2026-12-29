"""Grabar texto con láser en una cara lisa de una pieza: busca sitio, hace el programa, lo simula sobre la pieza ya hecha y deja el nombre puesto en el proyecto.

La letra es propia, de trazos rectos. El trazo se rellena con pasadas paralelas del ancho del punto, como hace una grabadora. Cuánto marca de verdad lo dice una prueba en un recorte.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
import unicodedata
from typing import Any, Literal
from uuid import uuid4

import numpy as np
from manifold3d import CrossSection, JoinType, OpType
from pydantic import Field
from scipy import ndimage

from ...core.bus import Context, Params, command
from ...core.errors import A3DError, NotFound
from ...core.materials import family
from ..exports.files import file_info, write_unique
from ..making.shape import DIRS
from ..print import motion
from .cut import Result, heights
from .program import CUT, RAPID, parse

VERSION = 1
CELLS = 220_000
SKIN = 0.05  # mm: hasta aquí una cara cuenta como lisa
MACHINE = {"name": "Láser de fibra de pórtico genérico", "travel": [400.0, 400.0], "rapid": 12000.0, "accel": 3000.0, "max_s": 1000.0}
NOTE = ("El recorrido y el tiempo salen del programa; lo hondo y lo oscuro, no: dependen de tu láser y del metal. Prueba antes en un recorte. El aluminio y el acero sin pintar piden un láser de fibra: uno de "
        "diodo o de CO2 casi no los marca. Gafas para esa longitud de onda, máquina cerrada y extracción.")
METALS = ("aluminum", "steel", "steel_hard", "stainless", "brass", "cast_iron")

# Trazos en una caja de 4 × 6: puntos «xy» unidos; un espacio levanta el trazo.
_FONT = {
    "A": "000416364440 0242", "B": "00063645443303 3342413000", "C": "4536160501103041", "D": "00062644422000", "E": "46060040 0333", "F": "460600 0333", "G": "453616050110304143 4323", "H": "0006 4046 0343",
    "I": "1030 2026 1636", "J": "0110304146", "K": "0006 460340", "L": "060040", "M": "0006234640", "N": "00064046", "O": "100105163645413010", "P": "00063645443303", "Q": "100105163645413010 2240", "R": "00063645443303 2340",
    "S": "453616050413334241301001", "T": "0646 2620", "U": "060110304146", "V": "062046", "W": "0610233046", "X": "0046 0640", "Y": "062346 2320", "Z": "06460040",
    "0": "100105163645413010 0145", "1": "052620 1030", "2": "05163645440040", "3": "0516364544334241301001 1333", "4": "30360242", "5": "460603334241301001", "6": "4536160501103041423303", "7": "064610",
    "8": "13040516364544331302011030414233", "9": "0110304145361605041343", "-": "1333", ".": "2021", ",": "2110", ":": "2122 2425", "/": "0046", "+": "2125 0343", "_": "0040", "#": "1016 3036 0242 0444", "&": "40151626250201102042",
    "!": "2021 2326", "?": "051636454423 2021", "(": "36242230", ")": "16242210", "'": "2624", "=": "0242 0444", "*": "2125 0244 0442", "%": "0046 0605 4140",
}


def strokes(text: str, height: float) -> tuple[list[np.ndarray], float]:
    """Trazos de una línea de texto con la base en y = 0, y lo que ocupa a lo ancho. Las tildes van encima."""
    k, x, out, lost = height / 6, 0.0, [], []
    for ch in text.upper():
        parts = unicodedata.normalize("NFD", ch)
        base = parts[0]
        if base == " ":
            x += 3.2 * k
            continue
        if base not in _FONT:
            lost.append(ch)
            continue
        for run in _FONT[base].split():
            p = np.array([[int(run[i]), int(run[i + 1])] for i in range(0, len(run), 2)], float)
            out.append(p * k + [x, 0])
        for mark in parts[1:]:
            top = {"\u0301": [[2, 6.8], [2.8, 7.8]], "\u0303": [[0.6, 7], [1.5, 7.5], [2.5, 7], [3.4, 7.5]], "\u0308": [[1, 7.1], [1.1, 7.1]]}.get(mark)
            if top:
                out.append(np.array(top) * k + [x, 0])
                if mark == "\u0308":
                    out.append(np.array([[2.9, 7.1], [3, 7.1]]) * k + [x, 0])
        x += 5.6 * k
    if lost:
        raise A3DError("text_unsupported", f"No sé grabar: {' '.join(dict.fromkeys(lost))}", status=422, hint="Usa letras, números y signos corrientes.")
    if not out:
        raise A3DError("text_empty", "No hay nada que grabar.", status=422)
    return out, x - 1.6 * k


def _region(lines: list[np.ndarray], width: float) -> CrossSection:
    n = 16
    dot = np.column_stack([np.cos(np.arange(n) * 2 * np.pi / n), np.sin(np.arange(n) * 2 * np.pi / n)]) * width / 2
    return CrossSection.batch_boolean([CrossSection.hull_points(np.vstack([dot + a, dot + b])) for q in lines for a, b in zip(q[:-1], q[1:], strict=True)], OpType.Add)


class EngraveParams(Params):
    part: str
    text: str = Field(min_length=1, max_length=60, description="Una línea; sale en mayúsculas")
    side: Literal["+x", "-x", "+y", "-y", "+z", "-z"] | None = Field(None, description="Cara, en los ejes de la pieza. Vacío = la que mejor se presta")
    at: tuple[float, float] | None = Field(None, description="Centro del texto, mm desde el centro de esa cara vista de frente. Vacío = el hueco liso más despejado")
    height: float = Field(6, gt=0.5, le=100, description="De las letras, mm")
    turn: Literal[0, 90, 180, 270] = 0
    line: float | None = Field(None, gt=0.02, le=20, description="Grosor del trazo, mm")
    spot: float = Field(0.1, gt=0.005, le=1, description="Punto del láser, mm")
    power: float = Field(80, gt=0, le=100, description="%")
    speed: float = Field(3000, gt=0, le=100_000, description="mm/min")
    depth: float = Field(0.1, gt=0, le=2, description="Hondo que se dibuja, mm: medido en tu prueba")


def _frame(side: str, size: np.ndarray, turn: int) -> np.ndarray:
    """Filas: derecha, arriba y hacia fuera, mirando la cara de frente. El texto va a lo largo del lado mayor."""
    out = np.array(DIRS[side], float)
    k = "xyz".index(side[1])
    a, b = (i for i in range(3) if i != k)
    right = np.eye(3)[a if size[a] >= size[b] else b]
    up = np.cross(out, right)
    if up[np.argmax(np.abs(up))] < 0:  # Derecho cuando la pieza está como se dibujó
        right, up = -right, -up
    c, s = round(math.cos(math.radians(turn))), round(math.sin(math.radians(turn)))
    return np.array([c * right + s * up, c * up - s * right, out])


def _spot(top: np.ndarray, c: float, box: tuple[float, float], at: tuple[int, int] | None) -> tuple[int, int, float, float] | None:
    """Celda del centro, altura de esa cara y sitio libre alrededor (en celdas) donde una caja cabe entera en liso."""
    w, h = (max(1, math.ceil(v / c / 2)) for v in box)
    seen = top[np.isfinite(top)]
    if not len(seen):
        return None
    if at:
        i, j = at
        if not (0 <= i < top.shape[0] and 0 <= j < top.shape[1]) or not np.isfinite(top[i, j]):
            return None
        levels = [float(top[i, j])]
    else:
        values, count = np.unique(np.round(seen, 2), return_counts=True)
        levels = [float(values[k]) for k in np.argsort(-count)[:4]]
    best = None
    for z in levels:
        flat = np.pad(np.abs(top - z) < SKIN, 1)
        room = ndimage.minimum_filter(flat, size=(2 * w + 1, 2 * h + 1), mode="constant", cval=False)[1:-1, 1:-1]
        if at:
            return (*at, z, 1.0) if room[at] else None
        if room.any():
            far = ndimage.distance_transform_edt(np.pad(room, 1))[1:-1, 1:-1]
            i, j = np.unravel_index(int(np.argmax(far)), far.shape)
            if best is None or far[i, j] > best[3]:
                best = (int(i), int(j), z, float(far[i, j]))
    return best


@command("cnc.engrave", "Grabar un texto con láser", kind="edit", job=True, targets=lambda p: [p.part], examples=[{"part": "p_1a2b3c4d", "text": "HOMBRO", "height": 8}])
def engrave(ctx: Context, p: EngraveParams) -> dict[str, Any]:
    """Graba un nombre en una cara lisa de una pieza terminada, de metal u otra cosa. Busca el sitio, escribe el G-code, lo simula en Producir y deja la marca en la pieza. Falla si el texto
    no cabe entero en liso: dice cuánto ocupa. `power`, `speed` y `depth` son de una prueba de la persona; sin ella, borrador. Quítalo con cnc.engrave_remove."""
    from . import _folder

    part = ctx.part(p.part)
    mesh = ctx.geometry.mesh(part.geometry, "fine")
    raw = mesh.positions[mesh.indices].astype(float)
    line = p.line or max(p.height * 0.13, p.spot)
    lines, wide = strokes(p.text, p.height)
    tall = max(float(q[:, 1].max()) for q in lines)
    centre = np.array([wide / 2, tall / 2])
    region = _region([q - centre for q in lines], line)
    box = (wide + line + 1.0, tall + line + 1.0)
    found = None
    for side in [p.side] if p.side else list(DIRS):
        basis = _frame(side, np.ptp(raw, axis=0), p.turn)
        tri = raw @ basis.T
        low = tri.min(0)
        size = np.ptp(tri, axis=0)
        if min(size[0], size[1]) < 1e-6 or size[0] < box[0] or size[1] < box[1]:
            continue
        c = max(math.sqrt(size[0] * size[1] / CELLS), 0.05)
        nx, ny = math.ceil(size[0] / c), math.ceil(size[1] / c)
        top = heights((tri - low).reshape(-1, 3, 3), 0, 0, c, nx, ny)
        want = (int((size[0] / 2 + p.at[0]) / c), int((size[1] / 2 + p.at[1]) / c)) if p.at else None
        spot = _spot(top, c, box, want)
        if spot and (found is None or spot[3] * c > found[0]):
            found = (spot[3] * c, side, basis, low, size, c, top, spot)
    if found is None:
        raise A3DError("engrave_no_room", f"«{p.text}» ocupa {box[0]:.1f} × {box[1]:.1f} mm y no cabe entero en una zona lisa de {'esa cara' if p.side else 'ninguna cara'}.", status=422,
                       hint="Baja `height`, cambia `side`, `turn` o `at`, o deja una zona lisa en el diseño.", details={"needs_mm": [round(box[0], 1), round(box[1], 1)]})
    _, side, basis, low, size, c, top, (ci, cj, level, _far) = found
    middle = np.array([(ci + 0.5) * c, (cj + 0.5) * c])
    region = region.translate(tuple(middle))

    # Programa: relleno por pasadas paralelas al borde, letra a letra.
    title = re.sub(r"[^\w .-]", "", part.name)[:60]
    rows = [f"; Agent3D: grabar en {title}", f"; Necesita el modo laser de GRBL ($32=1) y $30={MACHINE['max_s']:g}. Foco en la cara que se graba", "; Cero: esquina de delante a la izquierda de la pieza, vista de frente", "G21", "G90", "G94", "G17", "M5"]
    step, long = p.spot * 0.8, 0.0
    for one in sorted(region.decompose(), key=lambda q: q.bounds()[0]):
        inset = p.spot / 2
        while not (ring := one.offset(-inset, JoinType.Miter, 2).simplify(0.004)).is_empty():
            for q in ring.to_polygons():
                rows += [f"G0 X{q[0][0]:.3f} Y{q[0][1]:.3f}", f"M4 S{p.power / 100 * MACHINE['max_s']:.0f}", *(f"G1 X{x:.3f} Y{y:.3f} F{p.speed:g}" for x, y in [*q[1:], q[0]]), "M5"]
                long += float(np.linalg.norm(np.roll(q, -1, 0) - q, axis=1).sum())
            inset += step
    if not long:
        raise A3DError("engrave_thin", "El trazo es más fino que el punto del láser.", status=422, hint="Sube `line` o `height`.")
    rows += ["G0 X0 Y0", "M30", ""]
    text = "\n".join(rows)
    file = write_unique(ctx.app.home / "exportes", f"{part.name} grabado", ".nc", text.encode("utf-8"))

    # Simulación, con el mismo archivo.
    program = parse(text, 0.0)
    m = program.moves
    kinds = m[:, 3].astype(int)
    points = np.vstack([program.start, m[:, :3]])
    fast = MACHINE["rapid"] / 60
    body = motion.Machine(speed=(fast, fast, fast, 1), accel=(MACHINE["accel"],) * 3 + (1,), jerk=(4, 4, 4))
    plan = np.column_stack([points[1:], np.zeros(len(m)), np.where(kinds == RAPID, fast * math.sqrt(2), np.maximum(m[:, 4], 1e-3) / 60), np.full(len(m), MACHINE["accel"]), np.zeros((len(m), 2)), program.seconds, m[:, 8]])
    seconds, _ = motion.plan(plan, points[0], body)
    end = np.cumsum(seconds)
    delta = points[1:] - points[:-1]
    far = np.hypot(delta[:, 0], delta[:, 1])
    burn = np.flatnonzero((kinds == CUT) & (m[:, 5] != 0) & (far > 1e-9))
    n = np.maximum(1, np.ceil(far[burn] / (c / 2))).astype(int)
    owner = np.repeat(burn, n)
    f = (np.arange(len(owner)) - np.repeat(np.cumsum(n) - n, n) + 0.5) / np.repeat(n, n)
    where = points[owner, :2] + delta[owner, :2] * f[:, None]
    nx, ny = top.shape
    cell = np.clip((where[:, 0] / c).astype(int), 0, nx - 1) + np.clip((where[:, 1] / c).astype(int), 0, ny - 1) * nx
    order = np.argsort(end[owner] - seconds[owner] * (1 - f), kind="stable")
    cell, when = cell[order], (end[owner] - seconds[owner] * (1 - f))[order]
    _, first = np.unique(cell, return_index=True)
    first.sort()
    start = np.where(np.isfinite(top), top, 0).T.ravel()
    metal = family(part.material) in METALS
    warnings = [] if metal or not part.material else [{"code": "not_metal", "level": "medium", "message": "No es metal: un láser de fibra casi no marca muchos plásticos, y la madera pide otro.", "fix": "Pregunta qué láser tiene la persona.", "line": 1, "count": 1, "time_s": 0.0, "at": None}]
    report = {"stock": [round(float(v), 3) for v in size], "zero_at": [0.0, 0.0, round(level, 3)], "time_s": round(float(end[-1]), 1), "cutting_s": round(float(seconds[burn].sum()), 1), "rapid_s": round(float(seconds[kinds == RAPID].sum()), 1), "wait_s": 0.0,
              "resolution_mm": round(c, 3), "moves": len(m), "lines": program.lines, "cut_mm": 0.0, "marked_mm": round(long, 1), "kerf": p.spot, "released": [], "scraps": 0, "tool_changes": 0, "warnings": warnings}
    points3 = points + [0, 0, level]
    result = Result(end, points3, program, c, (nx, ny), (0.0, 0.0), when[first], cell[first], start[cell[first]] - p.depth, np.zeros(nx * ny), start, report, start)
    key = hashlib.sha256(json.dumps([VERSION, "engrave", text, part.geometry, p.depth]).encode()).hexdigest()[:12]
    folder = _folder(ctx.app.home)
    (folder / f"{key}.a3dc").write_bytes(result.encode())
    (folder / f"{key}.nc").write_text(text, "utf-8")
    out = {"id": key, "kind": "laser", "engrave": p.text, "file": file.name, "part": part.id, "name": part.name, "material": part.material, "draft": True, **report, "cut_power": None, "cut_speed": None, "assumed": ["machine"], "notes": [],
           "machine": MACHINE, "note": NOTE, "zero": "bottom_corner", "grip": 0, "shapes": [], "match": {"gouge_max_mm": 0, "gouge_mm3": 0, "left_max_mm": 0, "left_mm3": 0, "around_mm3": 0, "zones": []}, "tools": [], "side": side}
    (folder / f"{key}.json").write_text(json.dumps(out, ensure_ascii=False), "utf-8")
    (folder / f"{re.sub(r'[^A-Za-z0-9_]', '_', ctx.doc.id)}.last").write_text(key, "utf-8")

    # La marca se queda en la pieza: contornos en el plano de la cara, en los ejes de la pieza.
    mark = {"id": f"mk_{uuid4().hex[:8]}", "part": part.id, "geometry": part.geometry, "text": p.text, "side": side, "simulation": key, "depth_mm": p.depth,
            "right": basis[0].tolist(), "up": basis[1].tolist(), "origin": [round(float(v), 4) for v in (np.array([*middle, level]) + low) @ basis],
            "shapes": [[np.round(np.array(q) - middle, 3).tolist() for q in one.to_polygons()] for one in region.simplify(0.01).decompose()]}

    def put(doc: Any) -> None:
        old = doc.ext.get("cnc", {})
        doc.ext["cnc"] = {**old, "marks": [*old.get("marks", []), mark]}

    ctx.commit(put, f"Grabar «{p.text}»")
    ctx.emit("cnc.simulated", {"simulation": out | {"path": str(file)}})
    return {"mark": mark["id"], "part": part.id, "text": p.text, "side": side, "center": mark["origin"], "size_mm": [round(wide + line, 1), round(tall + line, 1)], "simulation": key, "time_s": out["time_s"], "marked_mm": out["marked_mm"],
            "warnings": warnings, "draft": True, "note": NOTE, **file_info(file)}


class RemoveParams(Params):
    mark: str | None = Field(None, description="Vacío = todas las de `part`")
    part: str | None = None


@command("cnc.engrave_remove", "Quitar un grabado", kind="edit", examples=[{"mark": "mk_1a2b3c4d"}])
def engrave_remove(ctx: Context, p: RemoveParams) -> dict[str, Any]:
    """Quita un texto grabado del proyecto. No cambia la pieza ni borra el programa exportado."""
    old = ctx.doc.ext.get("cnc", {})
    gone = [m["id"] for m in old.get("marks", []) if (m["id"] == p.mark if p.mark else m["part"] == p.part)]
    if not gone:
        raise NotFound("engraving", p.mark or p.part or "", [m["id"] for m in old.get("marks", [])])
    ctx.doc.ext["cnc"] = {**old, "marks": [m for m in old["marks"] if m["id"] not in gone]}
    return {"removed": gone}
