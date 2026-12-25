"""La fuerza que se hacen dos piezas acopladas, puesta donde se tocan: el diente, la correa o la rosca.

La simulación liga las dos juntas con una ecuación y guarda su esfuerzo. Para la física da igual por dónde pase; para la resistencia, no: sale
de un diente, atraviesa la rueda y llega al eje. Aquí ese esfuerzo se vuelve una fuerza en el punto donde las dos piezas no resbalan, igual y
contraria en cada una, y se descuenta de sus juntas, que se quedan con lo que de verdad aguanta el eje.

- Ruedas y cremalleras: por la línea de acción, inclinada el ángulo de presión. Toda en un diente, el que toca en ese instante.
- Correa: solo la diferencia entre sus dos ramales, en el ramal tenso. El tensado previo no se conoce.
- Rosca: empuje a lo largo del eje y par alrededor de él, sin rozamiento.

Se describe con las piezas montadas (`home`), en mm y N. La primera pieza de cada `Drive` es siempre la que gira (si giran las dos, la de `first`).
"""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import numpy as np
from scipy.spatial import cKDTree

from ...core.models import Coupling, Document
from ..motion.kinematics import DOFS
from .paths import Skin, _skin, _touch

PRESSURE = 20.0  # grados, si el acople no lo dice
Vec = np.ndarray


@dataclass
class Drive:
    id: str
    name: str
    kind: str  # teeth | belt | thread
    base: str  # una pieza del cuerpo respecto al que se mueven las dos, o "" si es el suelo
    parts: tuple[str, str]
    joints: tuple[str, str]
    signs: tuple[int, int]  # +1 si la pieza está en el lado hijo de su junta
    unit: float  # esfuerzo guardado en la simulación → par sobre la primera, N·mm
    axis: Vec
    size: float  # mm: módulo del diente; en correas y roscas, el radio
    zone: float  # mm: medio ancho a lo largo del eje
    pull: Vec  # fuerza sobre la primera por N·mm de par positivo
    push: Vec  # y por N·mm de par negativo: la que separa las ruedas no cambia de sentido
    spots: tuple[Vec, Vec]  # dónde entra cada una en la primera
    ends: tuple[Vec, Vec]  # y en la segunda, sobre la misma recta
    twist: Vec  # par sobre la primera por N·mm (roscas)
    centers: tuple[Vec, Vec]  # un punto del eje de cada pieza
    drawn: bool = True  # se ven los dientes en la forma

    def on_first(self, effort: float) -> tuple[Vec, Vec, Vec, Vec]:
        """(punto, punto en la segunda, fuerza, par) sobre la primera pieza; la segunda recibe lo contrario."""
        torque = effort * self.unit
        i = 0 if torque >= 0 else 1
        return self.spots[i], self.ends[i], (self.pull, self.push)[i] * abs(torque), self.twist * torque


class _No(Exception):
    """Por qué no se puede llevar la fuerza a su sitio."""


def _unit(v: Vec) -> Vec:
    return v / max(float(np.linalg.norm(v)), 1e-12)


def _across(x: Vec, axis: Vec) -> Vec:
    """Sin lo que va a lo largo del eje; `x` puede ser un punto o muchos."""
    return x - np.multiply.outer(x @ axis, axis)


def find(doc: Document, run_parts: list[str], part_body: Vec, info: dict[str, Any], forces: dict[str, Any]) -> tuple[list[Drive], list[str]]:
    """Los acoples cuya fuerza se puede poner en su sitio, y por qué los demás no."""
    body = {pid: int(part_body[i]) for i, pid in enumerate(run_parts)}
    skins: dict[str, Skin] = {}

    def skin(pid: str) -> Skin:
        if pid not in skins:
            skins[pid] = _skin(info[pid].solid, info[pid].home_R, info[pid].home_pos, run_parts.index(pid))
        return skins[pid]

    out, notes = [], []
    for c in doc.couplings.values():
        if c.first not in doc.joints or c.second not in doc.joints:
            continue
        name = c.name or f"{doc.joints[c.first].name} y {doc.joints[c.second].name}"
        try:
            if c.id not in forces:
                raise _No("la simulación no guardó su esfuerzo; repítela")
            out.append(_drive(doc, c, name, body, skin))
        except _No as why:
            notes.append(f"La fuerza del acople «{name}» se cuenta en sus juntas y no donde se tocan las piezas: {why}.")
    return out, notes


def _drive(doc: Document, c: Coupling, name: str, body: dict[str, int], skin: Callable[[str], Skin]) -> Drive:
    joints = [doc.joints[c.first], doc.joints[c.second]]
    kinds = [DOFS[j.type][0] for j in joints]
    # `ratio` va en grados o mm; aquí, en radianes o mm
    ratio = c.ratio * (math.pi / 180 if kinds[1] == "r" else 1) / (math.pi / 180 if kinds[0] == "r" else 1)
    unit = 1000.0
    if kinds == ["t", "r"]:  # Delante, la que gira: el esfuerzo guardado, en N sobre la que avanza, pasa a par sobre la rueda
        joints, kinds, ratio = joints[::-1], kinds[::-1], 1 / ratio
        unit = -ratio
    sides = []
    for j in joints:
        if j.child not in body or (j.parent is not None and j.parent not in body):
            raise _No("falta alguna de sus piezas en la simulación")
        sides.append((body[j.child], body[j.parent] if j.parent else 0))
    shared = [b for b in sides[0] if b in sides[1]]
    if len(shared) != 1:
        raise _No("sus dos juntas no salen de la misma pieza")
    base = shared[0]
    signs = tuple(1 if side[1] == base else -1 for side in sides)
    groups = [[p for p, b in body.items() if b == (side[0] if sign > 0 else side[1])] for side, sign in zip(sides, signs, strict=True)]
    ways = [np.array(j.axis, float) * s for j, s in zip(joints, signs, strict=True)]
    at = [np.array(j.origin, float) for j in joints]
    common = {"id": c.id, "name": name, "base": next((p for p, b in body.items() if b == base), "") if base else "",
              "joints": (joints[0].id, joints[1].id), "signs": signs, "unit": unit, "axis": ways[0]}
    along = float(ways[0] @ ways[1])
    if kinds == ["r", "r"]:
        if abs(along) < 1 - 1e-4:
            raise _No("sus ejes no son paralelos")
        turn, apart = ratio * float(np.sign(along)), _across(at[1] - at[0], ways[0])
        if float(np.linalg.norm(apart)) < 1e-6:
            raise _No("las dos giran sobre el mismo eje")
        if c.kind == "ratio":
            raise _No("es una relación escrita a mano y no dice qué las une")
        if c.kind == "belt":
            return Drive(**common, **_belt(c, groups, skin, ways[0], at, apart, turn))
        if abs(turn - 1) < 1e-6:
            raise _No("dos ruedas que giran igual no engranan entre sí")
        return Drive(**common, **_teeth(c, groups, skin, ways[0], at, at[0] - turn * apart / (1 - turn), turn))
    if kinds != ["r", "t"]:
        raise _No("une dos avances y no dice por dónde")
    if abs(along) > 1 - 1e-3:
        return Drive(**common, **_thread(groups, skin, ways[0], ways[1], at[0], ratio))
    if abs(along) > 1e-3:
        raise _No("el giro y el avance van en ángulo")
    return Drive(**common, **_teeth(c, groups, skin, ways[0], at, at[0] + ratio * np.cross(ways[1], ways[0]), None))


def _teeth(c: Coupling, groups: list[list[str]], skin: Callable[[str], Skin], axis: Vec, at: list[Vec], point: Vec, turn: float | None) -> dict[str, Any]:
    """`turn`: relación de giro entre dos ruedas; None con una cremallera, que es siempre la segunda."""
    arms = [_across(point - x, axis) for x in at]
    if turn is None:
        arms[1] = -arms[0]
    radii = [float(np.linalg.norm(x)) for x in arms]
    wheel = 0 if turn is None else int(np.argmin(radii))  # Con una corona, la rueda exterior es la pequeña
    if radii[wheel] < 1e-3:
        raise _No("de su relación sale un radio cero")

    def climb(i: int, x: Vec) -> Vec:
        """Cuánto pasan unos puntos de la línea primitiva hacia la otra pieza."""
        if turn is None and i == 1:
            return (x - point) @ -_unit(arms[0])
        inside = turn is not None and turn > 0 and i != wheel  # Los dientes de una corona miran hacia dentro
        return (np.linalg.norm(_across(x - at[i], axis), axis=1) - radii[i]) * (-1 if inside else 1)

    reach = 0.35 * radii[wheel] + 0.5
    best: tuple[float, str, str, float, float, float] | None = None
    for a in groups[0]:
        for b in groups[1]:
            tops, spans, areas = [], [], []
            for i, pid in enumerate((a, b)):
                s = skin(pid)
                near = s.points[np.linalg.norm(_across(s.points - point, axis), axis=1) < reach]
                if len(near) < 5:
                    break
                high, z = climb(i, near), (near - point) @ axis
                over = z[high > min(0.0, float(high.max())) - 0.02 * radii[wheel]]  # a la altura de los dientes, no del cubo
                tops.append(float(high.max()))
                spans.append((float(over.min()), float(over.max())))
                areas.append(len(near) * s.each)
            if len(tops) < 2 or sum(tops) < -0.1 * radii[wheel]:
                continue
            low, high_z = max(spans[0][0], spans[1][0]), min(spans[0][1], spans[1][1])
            score = min(areas) * (high_z - low)
            if high_z - low > 1e-3 and (best is None or score > best[0]):
                best = score, a, b, sum(tops), low, high_z
    if best is None:
        raise _No("sus piezas no llegan a tocarse donde deberían engranar")
    _, a, b, depth, low, high_z = best
    drawn = depth > 0.02 * radii[wheel]
    middle = point + axis * (low + high_z) / 2
    lean = math.tan(math.radians(c.pressure or PRESSURE)) * -_unit(arms[wheel]) * (1 if wheel == 0 else -1) / radii[0]
    along = np.cross(axis, _unit(arms[0])) / radii[0]
    return {"kind": "teeth", "parts": (a, b), "size": min(depth / 2, 0.35 * radii[wheel]) if drawn else 0.06 * radii[wheel], "zone": (high_z - low) / 2,
            "pull": along + lean, "push": -along + lean, "spots": (middle, middle), "ends": (middle, middle), "twist": np.zeros(3), "centers": (at[0], at[1]), "drawn": drawn}


def _belt(c: Coupling, groups: list[list[str]], skin: Callable[[str], Skin], axis: Vec, at: list[Vec], apart: Vec, turn: float) -> dict[str, Any]:
    far = float(np.linalg.norm(apart))
    # La polea de cada lado: la pieza que llega más lejos del eje, y a qué altura
    picked, outer, spans = [], [], []
    for i, group in enumerate(groups):
        rims = []
        for pid in group:
            s = skin(pid)
            r, z = np.linalg.norm(_across(s.points - at[i], axis), axis=1), (s.points - at[0]) @ axis
            rims.append((float(r.max()), pid, float(z[r > 0.8 * r.max()].min()), float(z[r > 0.8 * r.max()].max())))
        picked.append((rims, group))
    pairs = [(x, y) for x in picked[0][0] for y in picked[1][0] if min(x[3], y[3]) - max(x[2], y[2]) > 1e-3]
    if not pairs:
        raise _No("sus poleas no están a la misma altura")
    # Entre varias, las que mejor cumplen la relación de giro
    x, y = min(pairs, key=lambda p: abs(math.log(p[0][0] / p[1][0] / abs(turn))))
    outer, spans = (x[0], y[0]), (max(x[2], y[2]), min(x[3], y[3]))
    first = c.radius or (outer[0] + outer[1] * abs(turn)) / 2
    radii = first, first / abs(turn)
    u, w = _unit(apart), np.cross(axis, _unit(apart))
    lean = (radii[0] - math.copysign(radii[1], turn)) / far
    if abs(lean) >= 1:
        raise _No("sus poleas no caben a esa distancia")
    middle = at[0] + axis * (spans[0] + spans[1]) / 2
    ways, spots, ends = [], [], []
    for side in (1, -1):  # Con par positivo tira un ramal; con negativo, el otro
        normal = u * lean - side * w * math.sqrt(1 - lean**2)
        start, end = normal * radii[0], apart + normal * math.copysign(radii[1], turn)
        way = _unit(end - start)
        ways.append(way / radii[0])
        spots.append(middle + start)
        ends.append(middle + end)
    return {"kind": "belt", "parts": (x[1], y[1]), "size": radii[0], "zone": (spans[1] - spans[0]) / 2, "pull": ways[0], "push": ways[1], "spots": (spots[0], spots[1]),
            "ends": (ends[0], ends[1]), "twist": np.zeros(3), "centers": (middle, middle + apart)}


def _thread(groups: list[list[str]], skin: Callable[[str], Skin], axis: Vec, slide: Vec, at: Vec, lead: float) -> dict[str, Any]:
    best = None
    for a in groups[0]:
        for b in groups[1]:
            for one, two in ((a, b), (b, a)):
                hit = _touch(skin(one), skin(two))
                points = skin(one).points[hit]
                around = np.abs(skin(one).normals[hit] @ axis) < 0.98  # Los hombros planos que apoyan no son rosca
                if around.sum() >= 8 and (best is None or around.sum() * skin(one).each > best[0]):
                    best = around.sum() * skin(one).each, a, b, points[around]
    if best is None:
        raise _No("el tornillo y su tuerca no se tocan en el dibujo")
    _, a, b, points = best
    z, r = (points - at) @ axis, np.linalg.norm(_across(points - at, axis), axis=1)
    middle = at + axis * (z.min() + z.max()) / 2
    # Trabajo nulo entre los dos: el par que gira el tornillo es la fuerza que empuja por lo que avanza en un radián
    force = slide / lead
    return {"kind": "thread", "parts": (a, b), "size": float(np.median(r)), "zone": float(z.max() - z.min()) / 2, "pull": force, "push": -force,
            "spots": (middle, middle), "ends": (middle, middle), "twist": axis.copy(), "centers": (at, at)}


def refine_at(item: dict[str, Any]) -> tuple[Vec, float, float] | None:
    """(puntos en el mundo, tamaño, radio) para afinar la malla en el diente cargado."""
    d: Drive = item["drive"]
    if d.kind != "teeth" or not d.drawn:
        return None
    return item["point"] + np.multiply.outer(np.linspace(-d.zone, d.zone, max(3, int(2 * d.zone / d.size) + 1)), item["axis"]), 0.5 * d.size, 2.2 * d.size


def pick(item: dict[str, Any], centroids: Vec, normals: Vec, turn: Vec, move: Vec, own: int) -> tuple[Vec, str]:
    """Triángulos de la pieza que reciben la fuerza (`turn`, `move`: de la pieza al mundo) y cómo contarlo."""
    d: Drive = item["drive"]
    x, n = centroids @ turn.T + move, normals @ turn.T
    axis, rel = item["axis"], x - item["point"]
    z, flat = rel @ axis, _across(rel, axis)
    wide = np.abs(z) <= d.zone + 0.3
    if d.kind == "teeth":
        line = _unit(item["force"])
        s, q = flat @ line, flat @ np.cross(axis, line)
        facing = wide & (n @ line < -0.85) & (np.abs(s) < 2.2 * d.size)
        for height in (0.45, 0.9, 1.5):  # Lo más cerca de la línea de acción que deje la malla
            hit = np.flatnonzero(facing & (np.abs(q) < height * d.size))
            if len(hit) >= 4:
                hit = hit[np.abs(s[hit] - s[hit][np.argmin(np.abs(s[hit]))]) < 0.6 * d.size]  # un solo diente
                return hit, "flanco del diente"
        hit = np.flatnonzero(wide & (np.linalg.norm(flat, axis=1) < 1.5 * d.size))
        return (hit if len(hit) >= 4 else _nearest(x, item["point"], 8)), "zona donde engrana, sin un diente claro"
    if d.kind == "belt":
        arm = _across(x - item["centers"][own], axis)
        r, out = np.linalg.norm(arm, axis=1), np.einsum("ij,ij->i", n, arm)
        toward = _unit(item["centers"][1 - own] - item["centers"][own])
        rim = _across(item["point"] - item["centers"][own], axis)
        edge, radius = float(_unit(rim) @ toward), float(np.linalg.norm(rim))
        hit = np.flatnonzero(wide & (r > 0.8 * radius) & (out > 0.3 * r) & (arm @ toward <= edge * r + 1e-6))
        return (hit if len(hit) >= 4 else _nearest(x, item["point"], 8)), "arco que abraza la correa"
    r = np.linalg.norm(flat, axis=1)
    hit = np.flatnonzero(wide & (np.abs(r - d.size) < max(0.25 * d.size, 0.6)) & (np.abs(n @ axis) < 0.98))
    return (hit if len(hit) >= 4 else _nearest(x, item["point"], 8)), "rosca en contacto"


def _nearest(x: Vec, point: Vec, count: int) -> Vec:
    return np.atleast_1d(cKDTree(x).query(point, k=min(count, len(x)))[1])


WHAT = {"teeth": "Dientes", "belt": "Correa", "thread": "Rosca"}
SAID = {
    "teeth": "La fuerza de los dientes va entera en uno solo, en el punto donde toca en ese instante; con dos dientes en contacto cada uno llevaría menos. No cuenta desgaste ni la presión en la línea de contacto.",
    "belt": "La correa tira solo con la diferencia entre sus dos ramales: el tensado previo no se conoce y carga más el eje.",
    "thread": "La rosca empuja repartida en lo que está metida y sin rozamiento; los primeros filetes reales llevan más.",
}
