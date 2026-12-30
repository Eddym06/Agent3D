"""Imprimir un mecanismo ya montado: varias piezas en una sola impresión, cada una en su sitio, que salen de la cama moviéndose.

Mira el conjunto como lo hará la impresora, capa a capa: si dos piezas quedan tan juntas que se pegan, si algo empieza en el aire o pide
un soporte que luego no se puede sacar, y si las juntas tienen sitio para moverse. Son reglas de geometría: cuánto se pega de verdad depende
de la impresora, el plástico y sus ajustes.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any

import numpy as np
from manifold3d import CrossSection, JoinType, Manifold, OpType

from ...core.bus import Context
from ...core.errors import A3DError
from ...core.models import Document
from ..assembly.collisions import _solid as closed
from ..motion.kinematics import Mechanism, inverse, limits_of, matrix_pose, pose_matrix
from .check import _n, rotation

FUSE = 0.5  # Veces la boquilla: con menos hueco a los lados, los dos cordones se tocan
FREE = 0.75  # Con esto suelen soltarse girando a mano
STICKY = {"petg": 0.05, "tpu": 0.1, "pa6": 0.05, "pa12": 0.05}  # mm de más: se pegan o hacen más hilos
SPECK = 0.05  # mm²: por debajo es ruido de las facetas
SAG = 1.2  # mm que puede volar una capa por un lado
BRIDGE = 10.0  # mm que se cruzan apoyando en dos lados
DROP = 3  # Capas de aire sobre las que una pieza aún se apoya en otra al imprimirse
STEPS = 12
ALONE = {"overhang", "contact", "unstable", "slender"}  # Avisos de print.check que solo valen para una pieza que se imprime sola
NOTE = ("Cuenta geométrica, no una certificación: lo que se pega depende de tu impresora y tu plástico. Imprime antes un trozo pequeño con la misma holgura "
        "y mueve la junta con cuidado la primera vez, que suele traer algún hilo.")


@dataclass
class Body:
    """Piezas unidas entre sí, que salen como una sola."""

    parts: list[str]
    name: str
    solid: Manifold  # En ejes de la cama
    slices: list[CrossSection] = field(default_factory=list)


# --- Geometría ----------------------------------------------------------------------------------


def _moved(solid: Manifold, m: np.ndarray) -> Manifold:
    return solid.transform(m[:3])


def bodies_of(ctx: Context, parts: list[str], turn: np.ndarray, poses: dict[str, np.ndarray]) -> list[Body]:
    """Las piezas del grupo por cuerpos, giradas y con la más baja sobre la cama."""
    doc, solids = ctx.doc, {}
    for pid in parts:
        made = closed(ctx.geometry.mesh(ctx.part(pid).geometry, "fine"))
        if made is None:
            raise A3DError("not_solid", f"«{doc.parts[pid].name}» no es un sólido cerrado.", hint="Repárala en el CAD y vuelve a importarla.")
        solids[pid] = _moved(made, turn @ poses[pid])
    mech, groups = Mechanism.build(doc), {}
    for pid in parts:
        groups.setdefault(mech.body_of[pid], []).append(pid)
    low = min(s.bounding_box()[2] for s in solids.values())
    return [Body(ids, doc.parts[ids[0]].name, Manifold.batch_boolean([solids[p] for p in ids], OpType.Add).translate((0, 0, -low))) for ids in groups.values()]


def _segments(cs: CrossSection) -> tuple[np.ndarray, np.ndarray]:
    loops = [np.asarray(x, float) for x in cs.to_polygons() if len(x) > 2]
    if not loops:
        return np.empty((0, 2)), np.empty((0, 2))
    return np.concatenate(loops), np.concatenate([np.roll(x, -1, axis=0) for x in loops])


def _nearest(points: np.ndarray, a: np.ndarray, b: np.ndarray) -> tuple[float, np.ndarray]:
    way = b - a
    t = np.clip(np.einsum("pij,ij->pi", points[:, None] - a, way) / np.maximum((way**2).sum(axis=1), 1e-18), 0, 1)
    far = np.linalg.norm(points[:, None] - (a + t[..., None] * way), axis=2)
    i, j = np.unravel_index(int(far.argmin()), far.shape)
    return float(far[i, j]), (points[i] + a[j] + t[i, j] * way[j]) / 2


def _aside(a: CrossSection, b: CrossSection, reach: float) -> tuple[float, np.ndarray] | None:
    """Lo que separa a los lados dos piezas en una capa y dónde, si es menos que `reach`."""
    boxes = [np.array(x.bounds()) for x in (a, b)]
    low, high = np.maximum(boxes[0][:2], boxes[1][:2]) - reach, np.minimum(boxes[0][2:], boxes[1][2:]) + reach
    if (low > high).any():
        return None
    if (a ^ b).area() > SPECK:
        return 0.0, _middle(a ^ b)
    lines = []
    for cs in (a, b):  # Solo los lados que caen en la zona común
        p, q = _segments(cs)
        near = (np.minimum(p, q) <= high).all(axis=1) & (np.maximum(p, q) >= low).all(axis=1)
        lines.append((p[near], q[near]))
    (p, q), (r, s) = lines
    if not len(p) or not len(r):
        return None
    gap, spot = min(_nearest(np.concatenate([p, q]), r, s), _nearest(np.concatenate([r, s]), p, q), key=lambda x: x[0])
    return (gap, spot) if gap < reach else None


def _middle(cs: CrossSection) -> np.ndarray:
    """Centro de un área."""
    p, q = _segments(cs)
    cross = p[:, 0] * q[:, 1] - q[:, 0] * p[:, 1]
    total = cross.sum()
    return ((p + q) * cross[:, None]).sum(axis=0) / (3 * total) if abs(total) > 1e-12 else p.mean(axis=0)


def _grown(cs: CrossSection, by: float) -> CrossSection:
    return cs.offset(by, JoinType.Round if by > 0 else JoinType.Miter)


# --- Capa a capa --------------------------------------------------------------------------------


def layers(bodies: list[Body], layer: float, want: float) -> dict[str, Any]:
    """Huecos entre piezas y trozos sin apoyo, como los verá la impresora."""
    top = max(b.solid.bounding_box()[5] for b in bodies)
    count = max(1, math.ceil(top / layer - 0.25))
    for b in bodies:
        b.slices = [b.solid.slice((k + 0.5) * layer) for k in range(count)]
    empty = CrossSection()
    side: dict[tuple[int, int], tuple[float, list[float]]] = {}
    above: dict[tuple[int, int], tuple[int, list[float]]] = {}
    hanging: list[dict[str, Any]] = []
    under = [empty for _ in bodies]  # Todo lo que cada cuerpo tiene ya impreso, visto desde arriba
    for k in range(count):
        z = (k + 0.5) * layer
        for i, b in enumerate(bodies):
            here = b.slices[k]
            if here.is_empty():
                continue
            below = b.slices[k - 1] if k else empty
            held = below
            for j, other in enumerate(bodies):
                if i == j:
                    continue
                if i < j and not other.slices[k].is_empty() and (near := _aside(here, other.slices[k], 2 * want)) and near[0] < side.get((i, j), (math.inf,))[0]:
                    side[i, j] = near[0], [*near[1].tolist(), z]
                for n in range(1, DROP + 2):
                    if k < n or other.slices[k - n].is_empty():
                        continue
                    if not (over := (here - below) ^ other.slices[k - n]).is_empty() and over.area() > SPECK * 4:
                        if n - 1 < above.get((i, j), (99,))[0]:
                            above[i, j] = n - 1, [*_middle(over).tolist(), z]
                        held = held + other.slices[k - n]
                        break
            if k and not (loose := here - _grown(held, layer)).is_empty() and not _grown(loose, -SAG / 2).is_empty():
                for piece in loose.decompose():
                    if _grown(piece, -SAG / 2).is_empty() or _bridged(piece, held):
                        continue
                    onto = [bodies[j].name for j in range(len(bodies)) if j != i and (piece ^ under[j]).area() > SPECK]
                    hanging.append({"body": i, "area": piece.area(), "point": [*_middle(piece).tolist(), z], "starts": (piece ^ held).area() <= SPECK and (_grown(piece, layer * 1.5) ^ held).area() <= SPECK, "onto": onto})
        for i, b in enumerate(bodies):
            under[i] = under[i] + b.slices[k]
    return {"layers": count, "height": top, "side": side, "above": above, "hanging": hanging}


def _bridged(piece: CrossSection, held: CrossSection) -> bool:
    """Se apoya en lados opuestos y es estrecha: la impresora la cruza por el aire."""
    if not _grown(piece, -BRIDGE / 2).is_empty():
        return False
    contact = _grown(piece, 0.5) ^ held
    if contact.area() <= SPECK:
        return False
    return float(np.linalg.norm(_middle(contact) - _middle(piece))) < 0.15 * math.sqrt(piece.area()) + 0.1


# --- Movimiento ---------------------------------------------------------------------------------


def _joints(doc: Document, parts: list[str]) -> list[Any]:
    return [j for j in doc.joints.values() if j.type in ("revolute", "slider", "cylindrical") and j.parent in parts and j.child in parts]


def moves(ctx: Context, parts: list[str]) -> list[dict[str, Any]]:
    """Cada junta recorrida entera con las piezas del grupo: hasta dónde llega sin que choquen."""
    doc, out = ctx.doc, []
    solids = {p: closed(ctx.geometry.mesh(doc.parts[p].geometry, "normal")) for p in parts}
    for j in _joints(doc, parts):
        mech = Mechanism.build(doc, prefer=j.id)
        first = mech.values(j)
        bounds = limits_of(j)[0]
        low, high = (bounds.lower, bounds.upper) if bounds else (0.0, 360.0) if j.type != "slider" else (first[0], first[0])
        hits = []
        for value in np.linspace(low, high, STEPS + 1):
            try:
                t, _ = mech.solve(j, [float(value), *first[1:]])
            except A3DError:
                continue
            at: dict[int, list[Manifold]] = {}
            for p in parts:
                body = mech.body_of[p]
                at.setdefault(body, []).append(_moved(solids[p], (t[body] if body in t else mech.current(body)) @ pose_matrix(doc.parts[p].home)))
            whole = [Manifold.batch_boolean(x, OpType.Add) for x in at.values()]
            if any((a ^ b).volume() > 0.05 for i, a in enumerate(whole) for b in whole[i + 1 :]):
                hits.append(round(float(value), 1))
        out.append({"joint": j.id, "name": j.name, "from": round(float(low), 2), "to": round(float(high), 2), "tested": STEPS + 1, "hits": hits})
    return out


def loose(bodies: list[Body]) -> list[dict[str, Any]]:
    """Piezas que se salen solas del resto tirando en línea recta."""
    names = ("+x", "-x", "+y", "-y", "+z", "-z")
    ways = np.array([[1, 0, 0], [-1, 0, 0], [0, 1, 0], [0, -1, 0], [0, 0, 1], [0, 0, -1]], float)
    out = []
    for i, b in enumerate(bodies):
        rest = Manifold.batch_boolean([o.solid for j, o in enumerate(bodies) if j != i], OpType.Add)
        box, far = np.array(b.solid.bounding_box()), np.array(rest.bounding_box())
        free = []
        for name, way in zip(names, ways, strict=True):
            axis = int(np.abs(way).argmax())
            leave = far[axis + 3] - box[axis] if way[axis] > 0 else box[axis + 3] - far[axis]
            steps = np.unique(np.concatenate([np.linspace(0.5, 4, 8), np.linspace(4, max(leave, 4), 24)]))
            if all((b.solid.translate(tuple(way * s)) ^ rest).volume() < 0.01 for s in steps):
                free.append(name)
        if free:
            out.append({"name": b.name, "parts": b.parts, "toward": free})
    return out


# --- El dictamen --------------------------------------------------------------------------------


def review(ctx: Context, bodies: list[Body], turn: np.ndarray, *, nozzle: float, layer: float, material: str) -> dict[str, Any]:
    want = round(FREE * nozzle + STICKY.get(material, 0.0), 2)
    seen = layers(bodies, layer, want)
    warnings: list[dict[str, Any]] = []
    shift = min(_low(ctx, b, turn) for b in bodies)

    def place(p: list[float]) -> list[float]:
        """Del punto en la cama al punto en el conjunto, que es donde se corrige."""
        return [round(float(v), 2) for v in turn[:3, :3].T @ (np.array(p) + [0, 0, shift])]

    def warn(code: str, level: str, message: str, fix: str, point: list[float]) -> None:
        warnings.append({"code": code, "level": level, "message": message, "fix": fix, "point": place(point), "height_mm": round(point[2], 2)})

    gaps = []
    for i, a in enumerate(bodies):
        for j in range(i + 1, len(bodies)):
            b, item = bodies[j], {"a": a.name, "b": bodies[j].name}
            if (i, j) in seen["side"]:
                gap, at = seen["side"][i, j]
                item["side_mm"] = round(gap, 3)
                if gap < want - 0.005:
                    fused = gap < FUSE * nozzle
                    warn("fused" if fused else "tight", "high" if fused else "medium",
                         f"Entre «{a.name}» y «{b.name}» quedan {_n(gap, 2)} mm a los lados: {'saldrán pegadas' if fused else 'puede que no se suelten'}.",
                         f"Deja {_n(want, 2)} mm o más por lado.", at)
            if stacked := [seen["above"][p] for p in ((i, j), (j, i)) if p in seen["above"]]:
                n, at = min(stacked, key=lambda x: x[0])
                item["empty_layers"] = n
                if n < 2:
                    warn("fused" if n == 0 else "tight", "high" if n == 0 else "medium",
                         f"Donde una va encima de la otra, entre «{a.name}» y «{b.name}» {'no queda ninguna capa vacía: saldrán pegadas' if n == 0 else 'queda una sola capa vacía: costará soltarlas'}.",
                         f"Deja {_n(2 * layer + 0.05, 2)} mm o más de alto entre ellas (dos capas), o imprímelo en otra postura.", at)
            if len(item) > 2:
                gaps.append(item)
    for i, b in enumerate(bodies):
        mine = [h for h in seen["hanging"] if h["body"] == i]
        if not mine:
            continue
        worst = max(mine, key=lambda h: (bool(h["onto"]), h["starts"], h["area"]))
        onto = next((h["onto"][0] for h in mine if h["onto"]), None)
        text = f"«{b.name}» {'empieza en el aire' if worst['starts'] else 'tiene trozos en voladizo'}"
        if onto:
            warn("trapped_support", "high", f"{text}, encima de «{onto}»: el soporte quedaría dentro del mecanismo.",
                 "Cámbialo por paredes a 45°, apóyalo en la cama o acerca la pieza de debajo.", worst["point"])
        else:
            warn("support", "medium", f"{text}: pide soporte por fuera.", "Apóyalo en la cama o dale 45°. Si no, soportes solo desde la cama.", worst["point"])
    return {"layers": seen["layers"], "height_mm": round(seen["height"], 2), "gap_wanted_mm": want, "gaps": gaps, "warnings": warnings, "needs_supports": bool(seen["hanging"])}


def _low(ctx: Context, b: Body, turn: np.ndarray) -> float:
    """A qué altura estaba la base antes de bajarla a la cama. Los cuerpos ya bajaron todos lo mismo."""
    return min(float((ctx.geometry.mesh(ctx.part(p).geometry, "fine").positions @ (turn @ pose_matrix(ctx.part(p).pose))[2, :3] + (turn @ pose_matrix(ctx.part(p).pose))[2, 3]).min()) for p in b.parts)


# --- Lo que se guarda ---------------------------------------------------------------------------


def frame(ctx: Context, parts: list[str], turn: np.ndarray) -> dict[str, Any]:
    """Postura y sitio de cada pieza, y con qué forma se miró."""
    poses = {p: matrix_pose(turn @ pose_matrix(ctx.part(p).pose)) for p in parts}
    return {"parts": parts, "at": {p: [round(float(v), 5) for v in x.position] for p, x in poses.items()},
            "quats": {p: [float(v) for v in x.quat] for p, x in poses.items()}, "made": made(ctx.doc, parts)}


def made(doc: Document, parts: list[str]) -> str:
    """Cambia si cambia una pieza o su sitio en el conjunto."""
    first = inverse(pose_matrix(doc.parts[parts[0]].home))
    return "|".join(f"{doc.parts[p].geometry}:" + ",".join(f"{v + 0.0:.3f}" for v in np.round(first @ pose_matrix(doc.parts[p].home), 3).ravel()[:12] + 0.0) for p in parts)


def groups(doc: Document, chosen: list[str]) -> list[dict[str, Any]]:
    """Los mecanismos que se imprimen montados y tienen alguna pieza elegida."""
    out = []
    for g in doc.ext.get("print", {}).get("together", []):
        if not any(p in chosen for p in g["parts"]):
            continue
        name = " + ".join(doc.parts[p].name for p in g["parts"][:3] if p in doc.parts)
        if any(p not in doc.parts for p in g["parts"]) or made(doc, g["parts"]) != g["made"]:
            raise A3DError("together_stale", f"«{name}» cambió desde que se preparó para imprimirse montado.", status=409, hint="Repite print.together con sus piezas, o suéltalas con split.")
        if missing := [doc.parts[p].name for p in g["parts"] if p not in chosen]:
            raise A3DError("together_incomplete", f"Estas piezas se imprimen montadas y falta {', '.join(missing)}.", status=422, hint="Elige todas, o suéltalas con print.together y split.")
        out.append(g)
    return out


def turn_of(quat: list[float]) -> np.ndarray:
    m = np.eye(4)
    m[:3, :3] = rotation(quat)
    return m
