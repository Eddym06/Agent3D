"""Lo que le pasa a un ajuste al imprimirlo: el hueco que queda con las dos piezas deformadas y los huecos que se sueldan si se imprimen montadas."""

from __future__ import annotations

import itertools
from typing import Any

import numpy as np
from scipy.spatial import cKDTree

from ...core.bus import Context
from ..fea import bent, warp
from ..print.check import rotation
from ..verify.gaps import Gap, Shapes

TURNS = 8  # Posiciones en que se prueba un eje que gira


def _spots(shapes: Shapes, g: Gap) -> tuple[np.ndarray, np.ndarray, np.ndarray] | None:
    """(puntos del hueco, hacia dónde se abre visto desde `a`, eje) en el mundo."""
    if g.kind == "cylinder":
        owner, faces = (g.b, g.faces_b) if g.shaft_in == g.a else (g.a, g.faces_a)
        hole = next((c for c in shapes.cylinders(owner) if faces[0] in c.faces), None)
        if hole is None:
            return None
        points, out = bent.around(hole.origin, hole.axis, hole.radius, g.length, float((g.point - hole.origin) @ hole.axis))
        return points, out if g.shaft_in == g.a else -out, hole.axis
    mine = _on(shapes, g.a, g.faces_a[0])
    theirs = _on(shapes, g.b, g.faces_b[0])
    if mine is None or theirs is None:
        return None
    way = mine[1] * g.gap
    apart, _ = cKDTree(theirs[0]).query(mine[0] + way)
    spots = mine[0][apart < max(1.5 * theirs[2], 0.2)]
    return (spots[:: max(1, len(spots) // 150)], np.tile(mine[1], (len(spots[:: max(1, len(spots) // 150)]), 1)), mine[1]) if len(spots) else None


def _on(shapes: Shapes, pid: str, face: str) -> tuple[np.ndarray, np.ndarray, float] | None:
    """(puntos repartidos por una cara plana, su normal, separación entre ellos)."""
    tri, normal, area, owner = shapes.triangles(pid)
    index = next((i for i, f in enumerate(shapes.faces(pid)) if f.id == face), None)
    mine = np.flatnonzero(owner == index)
    if not len(mine):
        return None
    rng = np.random.default_rng(3)
    pick = rng.choice(mine, 1500, p=area[mine] / area[mine].sum())
    u, v = np.sqrt(rng.random(1500))[:, None], rng.random(1500)[:, None]
    t = tri[pick]
    points = np.concatenate([(1 - u) * t[:, 0] + u * (1 - v) * t[:, 1] + u * v * t[:, 2], tri[mine].reshape(-1, 3)])
    return points, normal[mine[0]], float(np.sqrt(area[mine].sum() / 1500))


def after(ctx: Context, shapes: Shapes, a: str, b: str, gaps: list[Gap], p: Any, *, turns: bool) -> dict[str, Any]:
    """Junta todos los huecos de la pareja: una sola colocación tiene que valer para todos."""
    doc, field, why = ctx.doc, {}, {}
    for pid in (a, b):
        part = doc.parts[pid]
        plastic = warp.material_of(doc, part) if part.material else p.material if p.material in warp.PLASTICS else None
        if part.supply in ("buy", "cut", "make") or plastic is None or not doc.geometries[part.geometry].closed:
            why[pid] = "no se imprime, no es un sólido o no hay datos de su plástico: se toma como recta"
            continue
        points, off = warp.after_printing(ctx, part, plastic, p.layer_height, p.air, p.printer)
        turn = rotation(part.pose.quat).T
        field[pid] = cKDTree(points @ turn + np.array(part.pose.position)), off @ turn

    def moved(pid: str, at: np.ndarray) -> np.ndarray:
        if pid not in field:
            return np.zeros_like(at)
        tree, off = field[pid]
        far, near = tree.query(at, 4)
        w = 1 / (far + 1e-6)
        return np.einsum("ij,ijk->ik", w / w.sum(1)[:, None], off[near])

    found = [(g, s) for g in gaps if (s := _spots(shapes, g)) is not None]
    base: dict[str, Any] = {"a": a, "b": b, "a_name": doc.parts[a].name, "b_name": doc.parts[b].name, "draft": True, "taken_straight": why}
    if not found:
        return {**base, "gap_before": None, "gap_after": None}
    points, out = np.concatenate([s[0] for _, s in found]), np.concatenate([s[1] for _, s in found])
    play = np.concatenate([np.full(len(s[0]), (g.hole - g.diameter) / 2 if g.hole and g.diameter else g.gap) for g, s in found])
    axis, center = found[0][1][2], found[0][1][0].mean(0)
    round_ = turns and all(g.kind == "cylinder" for g, _ in found)
    shaft, sign = (a, 1.0) if not round_ or found[0][0].shaft_in == a else (b, -1.0)
    other = b if shaft == a else a
    still = moved(other, points)
    left = []
    for angle in np.arange(TURNS) * 2 * np.pi / TURNS if round_ else [0.0]:
        k = np.array([[0, -axis[2], axis[1]], [axis[2], 0, -axis[0]], [-axis[1], axis[0], 0]])
        spin = np.eye(3) + np.sin(angle) * k + (1 - np.cos(angle)) * k @ k
        swung = moved(shaft, (points - center) @ spin + center) @ spin.T
        left.append(bent.tightest(points, out, play + sign * np.einsum("ij,ij->i", still - swung, out)))
    before = bent.tightest(points, out, play)
    worst = min(left)
    return {**base, "gap_before": round(before, 3), "gap_after": round(worst, 3), "lost": round(before - worst, 3),
            "verdict": "jams" if worst <= 0 else "tight" if worst < 0.5 * before else "ok",
            "note": "Solo cuenta la curvatura. Que los agujeros salgan pequeños lo mide la probeta (fits.create_coupon)."}


def welded(ctx: Context, shapes: Shapes, a: str, b: str, gaps: list[Gap], layer: float) -> list[dict[str, Any]]:
    """Huecos en vertical más bajos que una capa: el laminador no puede dejarlos vacíos y las piezas salen pegadas."""
    part = ctx.doc.parts[a]
    up = rotation(part.pose.quat) @ rotation(ctx.doc.ext.get("print", {}).get("quat", {}).get(a) or part.pose.quat).T @ np.array([0.0, 0, 1])
    out = []
    for g, (_, way, _) in itertools.chain((g, s) for g in gaps if (s := _spots(shapes, g)) is not None):
        steep = float(np.abs(way @ up).max())
        play = (g.hole - g.diameter) / 2 if g.hole and g.diameter else g.gap
        if steep > 0.7 and play < layer + 1e-6:
            out.append({"a": a, "b": b, "gap": round(play, 3), "layer_height": layer, "point": [round(float(v), 3) for v in g.point],
                        "fix": f"Deja al menos {2 * layer:g} mm en vertical (dos capas), usa capas más finas o gira la pieza para que ese hueco quede de lado."})
    return out
