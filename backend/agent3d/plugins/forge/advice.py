"""Lo que un conjunto cuenta de sí mismo sin que nadie lo pida: cuánta fuerza llevan sus engranajes y si algo rozará contra un rodamiento.

Son cuentas rápidas para elegir medidas antes de simular, no una comprobación.
"""

from __future__ import annotations

import math
import re
import time
from collections.abc import Callable
from typing import Any

import numpy as np

from ...core.materials import PRINTED, family
from ...core.models import Material, Teeth
from ..motion import teeth as strength
from . import engine

MARGIN = 1.5  # Factor con el que se cuenta lo que aguanta un diente
BEARING = re.compile(r"rodamiento|bearing|cojinete|\b6\d\d\d?-?(zz|2rs|rs|z)\b", re.IGNORECASE)
NEAR = 0.6  # mm entre una cara que gira y el rodamiento: más cerca, puede llegar a tocarlo
TRY = 10.0  # N con los que se prueba un diente


PATIENCE = 4.0  # s midiendo paredes en una llamada: con cientos de formas distintas, el resto se dice


def walls(r: engine.Result | engine.AssemblyResult, material: Callable[[str], str | None], nozzle: float = 0.4) -> list[str]:
    """Aviso de cada pieza que se imprime con una pared más fina que dos líneas de la boquilla. Con una regla `must wall`, manda la regla."""
    pieces = r.pieces if isinstance(r, engine.AssemblyResult) else [r]
    ruled = lambda checks: any(re.search(r"\bwall\b", str(c.get("rule", ""))) for c in checks)  # noqa: E731
    if ruled(r.checks):
        return []
    thin: dict[int, list[Any]] = {}
    start, late = time.monotonic(), []
    for p in pieces:
        supply, name = p.settings.get("supply"), p.label if isinstance(p, engine.PieceOut) else p.name
        printed = supply == "print" or (supply is None and family(material(p.settings.get("material", ""))) in PRINTED)
        if not printed or ruled(p.checks):
            continue
        if id(p.body.shape) in thin:
            thin[id(p.body.shape)][1].append(name)
            continue
        if time.monotonic() - start > PATIENCE:
            late.append(name)
            continue
        found = engine.wall_of(p.body)
        thin[id(p.body.shape)] = [found if found and found[0] < 2 * nozzle - 0.01 else None, [name]]
    out, mm = [], lambda v: f"{v:.2g}".replace(".", ",")
    for found, names in thin.values():
        if found:
            spot = ", ".join(f"{round(float(v), 1) + 0.0:g}" for v in found[1])
            out.append(f"{', '.join(f'«{n}»' for n in names[:6])}: pared de {mm(found[0])} mm cerca de [{spot}] mm de la pieza. Impresa pide {mm(2 * nozzle)} mm, dos líneas de una boquilla de {mm(nozzle)}. "
                       "Engrósala; si es a propósito, dilo con una regla must wall en su pieza.")
    if late:
        out.append(f"No dio tiempo a medir las paredes de {len(late)} piezas: compruébalas con verify.run.")
    return out


def _force(c: engine.CouplingOut, t: Teeth, a: Material | None, b: Material | None) -> tuple[float, str] | None:
    """N en la línea de paso con los que el diente llega a su margen, quieto, y qué cede antes."""
    seen = strength.pair(t, c.pressure or 20.0, TRY, 0.0, a, b)
    ways = []
    if seen["bending_factor"]:
        ways.append((TRY * seen["bending_factor"] / MARGIN, "se dobla el diente"))
    if seen["contact_factor"]:  # La presión entre flancos crece con la raíz de la fuerza
        ways.append((TRY * (seen["contact_factor"] / MARGIN) ** 2, "se aplasta el flanco"))
    return min(ways) if ways else None


def gears(r: engine.AssemblyResult, material: Callable[[str], Material | None]) -> dict[str, Any] | None:
    """Lo que aguanta cada pareja de dientes y, con ellas, la transmisión entera, medido en la unión por la que entra el giro."""
    made = {j.name: next((p for p in r.pieces if p.name == j.child), None) for j in r.joints}
    of = lambda j: material(p.settings.get("material", "")) if (p := made.get(j)) else None  # noqa: E731
    pairs, limit = [], {}
    for c in r.couplings:
        if c.teeth is None:
            continue
        t = Teeth(**c.teeth)
        if not t.first or not (found := _force(c, t, of(c.first), of(c.second))):
            continue
        force, why = found
        torque = force * t.module * t.first / 2 / math.cos(math.radians(t.helix)) / 1000
        pairs.append({"name": c.name, "first": c.first, "holds_Nm": float(f"{torque:.2g}"), "gives": why})
        limit[c.name] = torque
    if not pairs:
        return None
    # Cuánto gira cada unión por cada vuelta de la primera
    speed: dict[str, float] = {}
    links = [(c.first, c.second, abs(c.ratio), c.kind) for c in r.couplings if c.ratio]
    motors = {j.name for j in r.joints if j.motor}
    start = next((c.first for c in r.couplings if c.name in limit and c.first in motors), next(c.first for c in r.couplings if c.name in limit))
    speed[start] = 1.0
    for _ in links:
        for a, b, k, kind in links:
            if kind in ("gear", "belt", "ratio"):
                if a in speed and b not in speed:
                    speed[b] = speed[a] * k
                elif b in speed and a not in speed:
                    speed[a] = speed[b] / k
    chain = [(limit[c.name] * speed[c.first], c.name) for c in r.couplings if c.name in limit and c.first in speed]
    most, weakest = min(chain)
    joint = next(j for j in r.joints if j.name == start)
    out: dict[str, Any] = {"pairs": pairs, "input": start, "input_holds_Nm": float(f"{most:.2g}"), "weakest": weakest,
                           "note": f"Cuenta rápida en quieto, con factor {MARGIN:g}, un solo diente llevando la carga y sin fatiga: elige con ella, no la des por comprobada.".replace(".", ",", 1)}
    slow = min(speed, key=lambda n: speed[n])
    if slow != start and speed[slow] > 0:
        out |= {"output": slow, "output_holds_Nm": float(f"{most / speed[slow]:.2g}")}
    if joint.motor and joint.motor.max_force and joint.type != "slider" and joint.motor.max_force > most:
        out["warning"] = (f"El motor de «{start}» da hasta {joint.motor.max_force:g} N·m y los dientes de «{weakest}» aguantan unos {most:.2g}: "
                          "si se atasca, se rompen. Más módulo, más ancho o un motor menor.")
    return out


def _clusters(r: engine.AssemblyResult) -> dict[str, str]:
    """Piezas que no se mueven entre sí."""
    head = {p.name: p.name for p in r.pieces}

    def top(x: str) -> str:
        while head[x] != x:
            x = head[x]
        return x

    for j in r.joints:
        if j.type == "fixed" and j.parent in head and j.child in head:
            head[top(j.child)] = top(j.parent)
    return {x: top(x) for x in head}


def _round_faces(shape: Any) -> list[tuple[float, np.ndarray, np.ndarray]]:
    out = []
    for f in shape.faces():
        if f.geom_type.name == "CYLINDER" and (axis := f.axis_of_rotation) is not None:
            out.append((float(f.radius), np.array(tuple(axis.position)), np.array(tuple(axis.direction))))
    return out


def rubs(r: engine.AssemblyResult) -> list[str]:
    """Una rueda que gira pegada a un rodamiento toca también su aro de fuera, que está quieto: le hace falta un escalón."""
    rings = [p for p in r.pieces if p.settings.get("supply") == "buy" and BEARING.search(f"{p.label} {p.name}") and not p.body.mesh]
    if not rings or len(rings) > 40:
        return []
    group, said, seen = _clusters(r), {}, {}

    def rounds(p: engine.PieceOut) -> list[tuple[float, np.ndarray, np.ndarray]]:
        key = id(p.body.shape)
        if key not in seen:
            seen[key] = _round_faces(p.body.shape)
        return seen[key]

    turning = {j.child for j in r.joints if j.type in ("revolute", "cylindrical")} | {j.parent for j in r.joints if j.type in ("revolute", "cylindrical")}
    for ring in rings:
        walls = rounds(ring)
        if len(walls) < 2:
            continue
        small, big = min(walls, key=lambda w: w[0]), max(walls, key=lambda w: w[0])
        m = ring.matrix
        at, axis = m[:3, :3] @ small[1] + m[:3, 3], m[:3, :3] @ small[2]
        along = (engine.travel.corners_of(ring.body.shape) @ m[:3, :3].T + m[:3, 3] - at) @ axis
        ends = float(along.min()), float(along.max())
        still = small[0] + 0.4 * (big[0] - small[0])  # Hasta aquí, más o menos, llega el aro de dentro, que gira con el eje
        for p in r.pieces:
            if p is ring or p.body.mesh or group[p.name] == group[ring.name] or p.settings.get("supply") == "buy" or p.name not in turning:
                continue
            q = p.matrix
            fits = [w for w in rounds(p) if -0.5 < w[0] - small[0] < 0.1 and abs(float((q[:3, :3] @ w[2]) @ axis)) > 0.9999
                    and np.linalg.norm(np.cross(q[:3, :3] @ w[1] + q[:3, 3] - at, axis)) < 0.05]
            if not fits:
                continue
            for f in p.body.shape.faces():
                if f.geom_type.name != "PLANE":
                    continue
                way = float((q[:3, :3] @ np.array(tuple(f.normal_at()))) @ axis)
                if abs(way) < 0.9999:
                    continue
                spots = np.array([tuple(v) for v in f.vertices()] or [tuple(f.position_at(0, 0))], float) @ q[:3, :3].T + q[:3, 3] - at
                height = float(spots[0] @ axis)
                gap = height - ends[1] if way < 0 else ends[0] - height
                reach = float(np.linalg.norm(np.cross(spots, axis), axis=1).max())
                if -0.01 <= gap <= NEAR and reach > still + 0.05:
                    said.setdefault(p.label, []).append((ring.label, 2 * (small[0] + 0.3 * (big[0] - small[0])), gap))
    return [f"«{name}» gira a {f'{min(g for *_, g in hits):.2g}'.replace('.', ',')} mm de {', '.join(dict.fromkeys(f'«{x}»' for x, *_ in hits))} y es más ancha que su aro de dentro: rozaría el de fuera, que está quieto. "
            f"Ponle al eje un escalón de Ø{f'{min(d for _, d, _ in hits):.3g}'.replace('.', ',')} mm y 0,5 mm o más de alto, para que apoye solo en el de dentro." for name, hits in said.items()]
