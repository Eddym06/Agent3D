"""Del estudio al resultado: mallar, cargar, resolver, comprobar el equilibrio y contar lo que se ha visto."""

from __future__ import annotations

import json
import math
import re
import shutil
import tempfile
import time
from dataclasses import dataclass, field
from dataclasses import fields as columns
from pathlib import Path
from typing import Any, Literal

import numpy as np
from fastapi import APIRouter, Request, Response
from pydantic import Field
from scipy.spatial import cKDTree

from ...core import remember
from ...core.bus import Context, Params, command
from ...core.errors import A3DError
from ...core.materials import ELASTOMERS, UNIFORM_ELONGATION, across_of, family, stiffness_hint
from ...core.models import Document, Face, Geometry, Material, Vec3
from ...core.project import new_id
from ..print.check import rotation
from . import contact, fatigue, joined, results, solver, tools
from . import mesh as msh
from .study import (
    GRAVITY,
    Fixture,
    Load,
    Study,
    activate,
    active_id,
    clamps,
    describe,
    get_study,
    layer_normal,
    material_of,
    spot_key,
    studies,
    tilt,
    to_world,
    usable,
)

KEEP, MOST = 8, 24  # cálculos que viajan con el proyecto, y piezas entre todos: uno desde un movimiento guarda varias
ENOUGH = 10.0  # % de error estimado en el máximo con el que se deja de afinar
NONLINEAR_LIMIT = 25_000  # elementos: cada incremento es un cálculo entero
Quality = Literal["draft", "normal", "fine"]
router = APIRouter()


# --- Preparar ---------------------------------------------------------------------------------


@dataclass
class Setup:
    constraints: dict[int, np.ndarray]
    owners: dict[int, list[str]]  # nodo → fijaciones que lo sujetan
    forces: np.ndarray
    applied: np.ndarray  # N, coordenadas de la pieza
    weight: float
    moves: list[solver.Move] = field(default_factory=list)


def curve_of(m: Material) -> tuple[list[tuple[float, float]], str]:
    """Curva de endurecimiento en tensión real, a partir del límite elástico, la resistencia última y un alargamiento supuesto."""
    assert m.yield_strength and m.young
    stretch = UNIFORM_ELONGATION.get(family(m.id) or "", 0.05)
    top = (m.ultimate_strength or m.yield_strength) * (1 + stretch)
    end = max(math.log(1 + stretch) - top / m.young, 1e-3)
    if top <= m.yield_strength * 1.001:
        top = m.yield_strength * 1.001
    note = f"Endurecimiento supuesto: de {m.yield_strength:g} a {top:.0f} MPa reales con un {stretch * 100:g} % de alargamiento uniforme."
    return [(m.yield_strength, 0.0), (top, end), (top * 1.001, end + 1.0)], note


def simple(study: Study) -> None:
    """Vibraciones, pandeo y calor solo saben de una pieza con fuerzas."""
    if study.joined or any(x.kind in ("clamp", "move") for x in study.loads):
        raise A3DError("study_joined", "Este cálculo es de una sola pieza y con fuerzas: no admite juntas, aprietes ni caras movidas.", status=422,
                       hint="Duplica el estudio, quita `joined` y esas cargas, y repite.")


def patch(mesh: msh.TetMesh, item: Fixture | Load, tris: np.ndarray) -> np.ndarray:
    """Los triángulos de esas caras que toca la condición: todos, o los de su zona."""
    if not item.near:
        return tris
    far = np.linalg.norm(mesh.nodes[tris[:, :3]].mean(axis=1) - np.array(item.near[:3]), axis=1)
    mine = far <= item.near[3]
    if not mine.any():
        if far.min() > item.near[3] + mesh.size:
            raise A3DError("near_misses", f"La zona de «{item.name}» no toca sus caras: están a {far.min():.0f} mm del punto.", status=422, hint="Acerca el punto de `near` a la superficie o sube el radio.")
        mine = far == far.min()
    return tris[mine]


def prepare(mesh: msh.TetMesh, geo: Geometry, study: Study, density: float) -> Setup:
    index = {f.id: i for i, f in enumerate(geo.faces)}
    rows: dict[int, list[np.ndarray]] = {}
    owners: dict[int, list[str]] = {}
    for fixture in study.fixtures:
        tris = patch(mesh, fixture, np.vstack([mesh.face_tris(index[f]) for f in fixture.faces]))
        nodes = np.unique(tris)
        if fixture.kind == "fixed":
            for n in nodes.tolist():
                rows.setdefault(n, []).extend(np.eye(3))
        else:
            for f in fixture.faces:  # Cara a cara: en una esquina se suman las direcciones de cada una.
                own = mesh.face_tris(index[f])
                if fixture.near and not len(own := own[(own[:, None] == tris[None]).all(axis=2).any(axis=1)]):
                    continue
                normal = _node_normals(mesh.nodes, own, geo.faces[index[f]])
                for n, v in normal.items():
                    rows.setdefault(n, []).append(v)
        for n in nodes.tolist():
            owners.setdefault(n, []).append(fixture.id)
    forces, applied = np.zeros_like(mesh.nodes), np.zeros(3)
    moves = []
    for load in study.loads:
        if load.kind == "clamp":
            continue  # Lo pone contact.bolt, que mira dónde se apoya la cabeza
        tris = patch(mesh, load, np.vstack([mesh.face_tris(index[f]) for f in load.faces]))
        if load.kind == "move":
            taken = {int(n) for m in moves for n in m[0]}
            # Se lleva la media de la cara, no cada punto: así puede girar al doblarse la pieza, como empujada por un dedo.
            shape, _, _, area = msh.surface_quadrature(mesh.nodes, tris)
            share = msh.nodal(shape, area[..., None] * np.ones(3) / area.sum(), tris, len(mesh.nodes))[:, 0]
            free = [n for n in np.flatnonzero(share > 1e-6 * share.max()).tolist() if n not in rows and n not in taken]
            if not free:
                raise A3DError("move_held", f"«{load.name}» mueve una cara que ya está sujeta.", status=422, hint="Sujeta otra cara o mueve otra.")
            moves.append((np.array(free), np.array(load.direction, float), load.value, share[free] / share[free].sum()))
            continue
        shape, points, normal, area = msh.surface_quadrature(mesh.nodes, tris)
        if load.kind == "pressure":
            density_ = -load.value * normal
        elif load.kind == "force":
            density_ = area[..., None] * (load.value * np.array(load.direction) / area.sum())
        else:
            center = np.einsum("kq,kqd->d", area, points) / area.sum()
            r = points - center
            inertia = np.einsum("kq,kq->", area, (r**2).sum(-1)) * np.eye(3) - np.einsum("kq,kqa,kqb->ab", area, r, r)
            spin = np.linalg.solve(inertia, load.value * 1000 * np.array(load.direction))
            density_ = np.cross(spin, r) * area[..., None]
        part = msh.nodal(shape, density_, tris, len(mesh.nodes))
        forces += part
        applied += part.sum(axis=0)
    weight = 0.0
    if study.gravity:
        part, volume = msh.volume_forces(mesh.nodes, mesh.tets, np.array(study.gravity) * density * 1e-9 * GRAVITY)
        weight = volume * density * 1e-9 * GRAVITY
        forces += part
        applied += part.sum(axis=0)
    return Setup({n: np.array(v) for n, v in rows.items()}, owners, forces, applied, weight, moves)


def _node_normals(nodes: np.ndarray, tris: np.ndarray, face: Face) -> dict[int, np.ndarray]:
    """Normal en cada nodo de una cara. Exacta en planos, cilindros y esferas: con la de la malla, un agujero no giraría libre."""
    used = np.unique(tris)
    x = nodes[used]
    if face.kind == "plane" and face.normal:
        v = np.repeat(np.array(face.normal)[None], len(used), axis=0)
    elif face.kind in ("cylinder", "sphere") and face.axis_origin:
        v = x - np.array(face.axis_origin)
        if face.axis:
            axis = np.array(face.axis)
            v = v - np.outer(v @ axis, axis)
    else:
        shape, _, normal, _ = msh.surface_quadrature(nodes, tris)
        total = np.zeros_like(nodes)
        np.add.at(total, tris, np.einsum("qn,kqd->knd", np.abs(shape), normal))
        v = total[used]
    return dict(zip(used.tolist(), v / np.maximum(np.linalg.norm(v, axis=1, keepdims=True), 1e-30), strict=True))


def check_held(mesh: msh.TetMesh, constraints: dict[int, np.ndarray], doc: Document, study: Study) -> None:
    """Antes de resolver: si la pieza puede moverse como un bloque, se dice hacia dónde."""
    part = doc.parts[study.part]
    ids = list(constraints)
    held = mesh.nodes[ids]  # A escala de lo sujeto: el borde de una chapa fina también impide que gire.
    center, scale = held.mean(axis=0), max(float(np.ptp(held, axis=0).max()) / 2, 1e-6)
    pick = ids[:: max(1, len(ids) // 3000)]
    x = np.vstack([np.repeat(((mesh.nodes[n] - center) / scale)[None], len(constraints[n]), axis=0) for n in pick])
    d = np.vstack([constraints[n] for n in pick])
    # Fila: (dirección, brazo × dirección); un movimiento de sólido rígido libre está en su núcleo.
    _, s, vt = np.linalg.svd(np.hstack([d, np.cross(x, d)]), full_matrices=True)
    s = np.concatenate([s, np.zeros(6 - len(s))])
    free = vt[s < 0.006 * max(s[0], 1e-9)]
    if not len(free):
        return
    # Se separan los giros de los avances puros: la base que da la descomposición los trae mezclados.
    u, turn, _ = np.linalg.svd(free[:, 3:], full_matrices=True)
    turn = np.concatenate([turn, np.zeros(max(0, len(free) - len(turn)))])[: len(free)]
    mixed = u.T @ free
    ways = {f"girar alrededor de {tilt(to_world(part, v[3:]))}" if t > 0.05 else f"avanzar en {tilt(to_world(part, v[:3]))}" for v, t in zip(mixed, turn, strict=True)}
    stoppers = _stoppers(doc, study, [v[:3] for v, t in zip(mixed, turn, strict=True) if t <= 0.05])
    hint = "Añade otra fijación o usa una de tipo fijo (fixed)."
    if stoppers:
        hint += f" Caras planas que frenarían el avance, si de verdad apoyan en algo: {', '.join(stoppers)}."
    raise A3DError("not_held", f"La pieza no está bien sujeta: todavía puede {', '.join(sorted(ways))}.",
                   status=422, hint=hint, details={"free_motions": len(free), "faces_that_would_hold": stoppers})


def _stoppers(doc: Document, study: Study, ways: list[np.ndarray]) -> list[str]:
    """Las caras planas más grandes, sin sujetar ni cargar, que miran hacia donde la pieza todavía se escapa."""
    held = {f for c in [*study.fixtures, *study.loads] for f in c.faces}
    faces = doc.geometries[doc.parts[study.part].geometry].faces
    out: list[str] = []
    for way in ways:
        way = way / max(float(np.linalg.norm(way)), 1e-12)
        facing = [f for f in faces if f.kind == "plane" and f.normal and f.id not in held and abs(float(np.dot(f.normal, way))) > 0.9]
        out += [f.id for f in sorted(facing, key=lambda f: -f.area)[:2] if f.id not in out]
    return out


# --- Leer lo que ha salido --------------------------------------------------------------------


def von_mises(s: np.ndarray) -> np.ndarray:
    x, y, z, xy, yz, zx = s.T
    return np.sqrt(0.5 * ((x - y) ** 2 + (y - z) ** 2 + (z - x) ** 2) + 3 * (xy**2 + yz**2 + zx**2))


def tensors(s: np.ndarray) -> np.ndarray:
    x, y, z, xy, yz, zx = s.T
    return np.stack([x, xy, zx, xy, y, yz, zx, yz, z], -1).reshape(-1, 3, 3)


def sharp_nodes(mesh: msh.TetMesh) -> np.ndarray:
    """Nodos de las esquinas vivas hacia dentro: la teoría elástica da ahí tensión infinita y el valor crece al afinar la malla."""
    t = mesh.tris
    a, b, c = (mesh.nodes[t[:, i]] for i in range(3))
    normal = np.cross(b - a, c - a)
    normal /= np.maximum(np.linalg.norm(normal, axis=1, keepdims=True), 1e-30)
    center = (a + b + c) / 3
    edges = np.vstack([t[:, [0, 1]], t[:, [1, 2]], t[:, [2, 0]]])
    middle = np.concatenate([t[:, 3], t[:, 4], t[:, 5]])
    owner = np.tile(np.arange(len(t)), 3)
    order = np.lexsort(np.sort(edges, axis=1).T)
    e, w = np.sort(edges, axis=1)[order], owner[order]
    same = np.nonzero((e[1:] == e[:-1]).all(axis=1))[0]
    i, j = w[same], w[same + 1]
    turn = np.einsum("ij,ij->i", normal[i], normal[j])
    inward = np.einsum("ij,ij->i", normal[i], center[j] - center[i]) > 1e-9
    hit = (mesh.tri_face[i] != mesh.tri_face[j]) & (turn < math.cos(math.radians(35))) & inward
    return np.unique(np.concatenate([e[same[hit]].ravel(), middle[order][same[hit]]]))


@dataclass
class Peak:
    value: float
    node: int


def peak(values: np.ndarray, mask: np.ndarray | None = None) -> Peak | None:
    if mask is not None and not mask.any():
        return None
    v = values if mask is None else np.where(mask, values, -np.inf)
    n = int(np.argmax(v))
    return Peak(float(values[n]), n)


@dataclass
class Pass:
    """Una malla resuelta, con lo que hace falta para compararla con la siguiente."""

    mesh: msh.TetMesh
    setup: Setup
    solution: solver.Solution
    frame: solver.Frame
    fraction: float  # de la carga, la que se enseña
    collapse: float | None
    gives: float | None
    vm: np.ndarray
    clear: np.ndarray  # nodos lejos de fijaciones y esquinas vivas


def _own_peaks(mesh: msh.TetMesh, vm: np.ndarray, far: np.ndarray, clear: np.ndarray) -> np.ndarray:
    """Añade a `clear` los picos de verdad que quedaron dentro de la zona apartada: el borde de un agujero a 10 mm de una esquina no es de la esquina.

    La tensión que inventa una esquina o una fijación baja al alejarse. Un sitio separado de ellas por varios elementos y más cargado que todo
    lo que tiene alrededor es otra cosa. Con malla gruesa la zona apartada es ancha y se tragaba el máximo de la pieza."""
    ends = mesh.tets[:, [[0, 1], [0, 2], [0, 3], [1, 2], [1, 3], [2, 3]]]
    long = np.linalg.norm(mesh.nodes[ends[:, :, 0]] - mesh.nodes[ends[:, :, 1]], axis=2).mean(axis=1)
    total, count = np.zeros(len(vm)), np.zeros(len(vm))
    for k in range(mesh.tets.shape[1]):
        np.add.at(total, mesh.tets[:, k], long)
        np.add.at(count, mesh.tets[:, k], 1)
    size = total / np.maximum(count, 1)
    floor = float(vm[clear].max()) if clear.any() else 0.0
    found = np.nonzero(~clear & (far > 3 * size) & (vm > floor))[0]
    if not len(found):
        return clear
    out, tree = clear.copy(), cKDTree(mesh.nodes)
    for n in found[np.argsort(-vm[found])][:2000]:
        near = tree.query_ball_point(mesh.nodes[n], 2 * size[n])
        if vm[n] >= vm[near].max():
            out[near] = True
            break  # Los demás que pasen del máximo son más bajos que este
    return out


def trim(solution: solver.Solution, extent: float) -> tuple[solver.Frame, float, float | None, float | None]:
    """(estado que se enseña, su fracción de carga, fracción a la que se hunde, fracción a la que empieza a ceder).

    Se hunde si CalculiX no encuentra equilibrio o si se mueve más de un 10 % de su tamaño, que ya no es una pieza que aguanta.
    Empieza a ceder cuando se mueve el triple de lo que se movería sin plasticidad.
    """
    loading = [f for f in solution.frames if f.step == 1]
    slope = solution.history[0][1] / max(solution.history[0][0], 1e-9)
    gives = next((t for t, d in solution.history if d > 3 * slope * t), None)
    lost = next((t for t, d in solution.history if d > 0.1 * extent), None)
    if solution.converged and lost is None:
        return loading[-1], 1.0, None, gives
    limit = lost if lost is not None else solution.reached
    kept = [f for f in loading if f.stress is not None and (lost is None or f.time < lost - 1e-9)] or loading[-1:]
    return kept[-1], kept[-1].time, limit, gives


def analyse(p: solver.Problem, mesh: msh.TetMesh, setup: Setup, solution: solver.Solution) -> Pass:
    low, high = mesh.nodes.min(axis=0), mesh.nodes.max(axis=0)
    frame, fraction, collapse, gives = trim(solution, float(np.linalg.norm(high - low))) if p.model == "plastic" else (solution.frames[-1], 1.0, None, None)
    if frame.stress is None:
        raise A3DError("solver_failed", "CalculiX no llegó a equilibrar ni una parte de la carga.", hint="Reduce la carga o revisa las fijaciones.",
                       details={"log": solution.log[-1000:]})
    held = np.concatenate([np.fromiter(setup.constraints, np.int64, len(setup.constraints)), *(m[0] for m in setup.moves)])
    risky = np.union1d(held, sharp_nodes(mesh))
    far = cKDTree(mesh.nodes[risky]).query(mesh.nodes)[0] if len(risky) else np.full(len(mesh.nodes), np.inf)
    vm = von_mises(frame.stress)
    if p.model == "plastic" and frame.plastic is not None:
        # Llevar la tensión de los puntos de cálculo a los nodos la sube por encima de lo que el material ya cedido puede dar.
        stress, strain = np.array(p.curve).T
        vm = np.minimum(vm, np.interp(np.maximum(frame.plastic, 0), strain, stress))
    return Pass(mesh, setup, solution, frame, fraction, collapse, gives, vm, _own_peaks(mesh, vm, far, far > 1.5 * mesh.size))


# --- Contarlo ---------------------------------------------------------------------------------


def _round(v: Any, digits: int = 4) -> list[float]:
    return [round(float(x), digits) + 0.0 for x in v]


def _sig(v: float, digits: int = 4) -> float:
    return float(f"{v:.{digits}g}")


def bending(study: Study, p: Pass, m: Material) -> dict[str, Any]:
    """Cuánto se dobla y con qué fuerza, y en qué parte del recorrido llega a su límite."""
    limit = m.yield_strength or m.ultimate_strength
    curve, passed = [(0.0, 0.0)], None
    was = (0.0, 0.0)
    way = p.setup.moves[0][1] if p.setup.moves else None
    for f in (f for f in p.solution.frames if f.step == 1):
        if way is not None:
            if f.force is None:
                continue
            curve.append((_sig(abs(p.setup.moves[0][2]) * min(f.time, 1.0)), _sig(abs(float((f.force[p.setup.moves[0][0]] @ way).sum())))))
        else:
            curve.append((_sig(float(np.linalg.norm(f.displacement, axis=1).max())), _sig(float(np.linalg.norm(p.setup.applied)) * min(f.time, 1.0))))
        if limit and f.stress is not None and passed is None and family(m.id) not in ELASTOMERS:
            vm = von_mises(f.stress)
            top = float(vm[p.clear].max() if p.clear.any() else vm.max())
            if top > limit:
                passed = 100 * (was[0] + (f.time - was[0]) * (limit - was[1]) / max(top - was[1], 1e-9))
            was = (f.time, top)
    strain = p.frame.strain
    stretch = float(np.linalg.eigvalsh(tensors(strain))[p.clear if p.clear.any() else slice(None), 2].max()) if strain is not None else None
    (_, _), (x1, f1), (xn, fn) = curve[0], curve[min(1, len(curve) - 1)], curve[-1]
    return {"curve": curve, "reach_mm": xn, "force_n": fn, "stiffness_n_mm": _sig(f1 / x1, 3) if x1 else None, "limit_percent": round(passed, 1) if passed is not None else None,
            "max_strain_percent": _sig(100 * stretch, 3) if stretch is not None else None}


def folds(mesh: msh.TetMesh, stress: np.ndarray, young: float) -> float | None:
    """Con cuántas veces la carga se doblaría de lado una pared fina comprimida, a ojo. None si no hay nada fino comprimido.

    Euler con la compresión media de cada zona: al promediar en un grosor, la flexión se anula y queda lo que empuja a lo largo. Supone un extremo
    libre, así que sale por lo bajo; quien lo calcula de verdad es fea.buckling."""
    a, b, c = (mesh.nodes[mesh.tris[:, k]] for k in range(3))
    normal = np.cross(b - a, c - a)
    area, volume = float(np.linalg.norm(normal, axis=1).sum()) / 2, abs(float(np.einsum("ij,ij->", a, normal))) / 6
    thick = 2 * volume / max(area, 1e-9)
    used = np.unique(mesh.tets)
    if thick <= 0 or float(np.ptp(mesh.nodes[used], axis=0).max()) < 8 * thick:
        return None
    tree = cKDTree(mesh.nodes[used])
    some = used[:: max(1, len(used) // 600)]
    full = tensors(stress)
    # Tamaño medio de elemento: con una malla gruesa, menos de eso no junta las dos caras
    reach = max(1.5 * thick, 1.5 * float(np.median(np.linalg.norm(b - a, axis=1))))
    spots = mesh.nodes[some]
    for _ in range(2):  # Desde la piel hasta la mitad del grosor: si no, la zona tendría más de un lado que del otro
        spots = np.array([mesh.nodes[used[near]].mean(axis=0) for near in tree.query_ball_point(spots, reach)])
    low = np.array([float(np.linalg.eigvalsh(full[used[near]].mean(axis=0))[0]) for near in tree.query_ball_point(spots, reach)])
    worst = -float(np.percentile(low, 5))
    if worst <= 0.08 * float(np.percentile(von_mises(stress[used]), 95)):  # Lo que queda de una flexión pura
        return None
    where = mesh.nodes[some[low < -0.5 * worst]]
    long = float(np.linalg.norm(np.ptp(where, axis=0)))
    return math.pi**2 * young * thick**2 / 12 / (2 * long) ** 2 / worst if long > 8 * thick else None


def summarize(doc: Document, study: Study, geo: Geometry, m: Material, p: Pass, *, quality: str, clipped: bool) -> dict[str, Any]:
    part, mesh, s = doc.parts[study.part], p.mesh, p.setup
    pos = np.array(part.pose.position)
    surface = np.unique(mesh.tris)
    owner = np.full(len(mesh.nodes), -1)
    owner[mesh.tris] = mesh.tri_face[:, None]
    on = np.zeros(len(mesh.nodes), bool)
    on[surface] = True

    def spot(peak_: Peak, unit: str) -> dict[str, Any]:
        x, face = mesh.nodes[peak_.node], int(owner[peak_.node])
        return {"value": _sig(peak_.value), "unit": unit, "point": _round(x), "world_point": _round(to_world(part, x) + pos), "face": geo.faces[face].id if face >= 0 else None}

    size = np.linalg.norm(p.frame.displacement, axis=1)
    top, away, move = peak(p.vm), peak(p.vm, p.clear), peak(size)
    assert top and move
    warnings, assumptions = [], []
    # ¿El máximo es de la pieza o del modelo?
    held = np.zeros(len(mesh.nodes), bool)
    held[list(s.constraints)] = True
    reason = None
    if not p.clear[top.node]:
        near_fix = cKDTree(mesh.nodes[held]).query(mesh.nodes[top.node])[0] <= 1.5 * mesh.size
        reason = "fixture" if near_fix else "corner"
        warnings.append("El máximo está en el borde de una fijación: ese pico es en parte del modelo y crece al afinar la malla. Mira también el valor lejos de ella."
                        if near_fix else
                        "El máximo está en una esquina viva hacia dentro: en teoría ahí la tensión es infinita y el número depende de la malla. Un radio en esa esquina la baja de verdad.")
    error = float(p.frame.error[top.node]) if p.frame.error is not None else None
    if error and error > 25 and reason is None:
        warnings.append(f"La malla es gruesa donde está el máximo (error estimado {error:.0f} %): repite con más calidad o con el estudio de convergencia.")
    # Factor
    factor = away_factor = None
    basis = None
    if study.model == "hyperelastic" or family(m.id) in ELASTOMERS:
        assumptions.append("Es un material muy elástico: no tiene límite elástico claro y no se da un factor. Compara el estiramiento con el que admite su hoja de datos.")
    elif m.yield_strength:
        basis = "yield"
        factor, away_factor = m.yield_strength / top.value if top.value else None, m.yield_strength / away.value if away and away.value else None
    elif m.ultimate_strength:
        basis = "ultimate"
        main = np.linalg.eigvalsh(tensors(p.frame.stress))[:, 2]
        worst, calm = float(main.max()), float(main[p.clear].max()) if p.clear.any() else 0.0
        factor, away_factor = m.ultimate_strength / worst if worst > 0 else None, m.ultimate_strength / calm if calm > 0 else None
        warnings.append(f"{m.name} se rompe sin avisar: no tiene límite elástico, así que el factor compara la mayor tracción con la rotura.")
    else:
        warnings.append(f"«{m.name}» no tiene límite elástico ni resistencia: no se puede dar un factor.")
    if study.model == "linear" and factor is not None and factor < 1 and basis == "yield":
        warnings.append("Se supera el límite elástico: ahí la pieza se deformaría de forma permanente y el cálculo lineal deja de valer. Repite con el modelo plástico.")
    # Reacciones y equilibrio
    residual = p.frame.force - s.forces * p.fraction if p.frame.force is not None else None
    reactions, balance = [], None
    if residual is not None:
        for f in study.fixtures:
            mine = [n for n, who in s.owners.items() if f.id in who]
            share = np.array([1 / len(s.owners[n]) for n in mine])
            total = to_world(part, (residual[mine] * share[:, None]).sum(axis=0))
            reactions.append({"fixture": f.id, "name": f.name, "force": _round(total, 3), "magnitude": _sig(float(np.linalg.norm(total)))})
        gap = residual[list(s.constraints)].sum(axis=0) + s.applied * p.fraction
        scale = float(np.abs(s.forces).sum()) * p.fraction or 1.0
        balance = round(100 * float(np.linalg.norm(gap)) / scale, 4)
        if balance > 1:
            warnings.append(f"Las reacciones no equilibran las cargas (falta un {balance:.1f} %): no te fíes de este resultado.")
    extent = math.dist(geo.bbox_min, geo.bbox_max)
    if study.model == "large" or p.setup.moves:
        flex = bending(study, p, m)
        if not p.solution.converged:
            warnings.insert(0, f"El cálculo solo encontró equilibrio hasta el {100 * p.solution.reached:.0f} % de la carga: a partir de ahí la pieza se da la vuelta de golpe o el doblez es demasiado grande.")
        if hidden := [x.name for x in study.loads if x.kind in ("force", "pressure") and any(set(x.faces) & set(y.faces) for y in study.loads if y.kind == "move")]:
            warnings.insert(0, f"«{', '.join(hidden)}» empuja una cara que ya se mueve lo que tú dices: no cambia el resultado. Para saber cuánto cede con esa fuerza, quita el movimiento.")
        if flex.get("limit_percent"):
            warnings.insert(0, f"Pasa de su límite al {flex['limit_percent']:.0f} % del recorrido: a partir de ahí se queda doblada o se rompe.")
    else:
        flex = None
    if study.model == "linear" and move.value > 0.05 * extent:
        warnings.append("La pieza se mueve mucho para su tamaño: el cálculo lineal supone movimientos pequeños y aquí exagera o se queda corto. Usa el modelo de deformación grande (large).")
    sideways = folds(mesh, p.frame.stress, m.young) if m.young and study.model in ("linear", "plastic") else None
    if sideways is not None and sideways < max(3.0, factor or 0.0):
        warnings.insert(0, f"Esta pieza es fina y va comprimida: puede doblarse de lado (pandeo) hacia {sideways:.2g} veces la carga, contando a ojo y por lo bajo. "
                           "Este cálculo no lo mira: hazlo con fea.buckling.")
    else:
        sideways = None
    strain = None
    if study.model == "hyperelastic" and p.frame.strain is not None:
        strain = float(np.linalg.eigvalsh(tensors(p.frame.strain))[:, 2].max())
        if strain > 0.3:
            warnings.append(f"Se estira hasta un {strain * 100:.0f} %: por encima de un 30 % este modelo sencillo (neo-Hooke) es solo orientativo.")
    # Plasticidad
    plastic = None
    if study.model == "plastic":
        worst = peak(p.frame.plastic) if p.frame.plastic is not None else None
        rest = next((f for f in reversed(p.solution.frames) if f.step == 2), None)
        plastic = {"max_strain_percent": _sig(100 * worst.value, 3) if worst else 0.0, "point": spot(worst, "")["world_point"] if worst else None,
                   "load_reached_percent": round(100 * p.fraction, 1), "collapse_percent": round(100 * p.collapse, 1) if p.collapse else None,
                   "gives_way_percent": round(100 * p.gives, 1) if p.gives else None,
                   "permanent_mm": _sig(float(np.linalg.norm(rest.displacement, axis=1).max()), 3) if rest is not None and not p.collapse else None}
        if p.collapse:
            warnings.insert(0, f"La pieza se hunde hacia el {100 * p.collapse:.0f} % de la carga: no la aguanta. Se enseña el último estado equilibrado, al {100 * p.fraction:.0f} %.")
        elif p.gives:
            warnings.insert(0, f"Desde el {100 * p.gives:.0f} % de la carga la pieza cede en toda una sección: se mueve mucho más y no recupera la forma.")
        if worst and 100 * worst.value > 100 * 0.6 * UNIFORM_ELONGATION.get(family(m.id) or "", 0.05):
            warnings.append("La deformación plástica se acerca al alargamiento con el que el material empieza a romperse.")
        if worst and worst.value > 1e-4:
            factor = away_factor = None  # Ya ha cedido: cuenta lo que queda deformado, no un factor.
    # Capas de impresión
    layers = None
    found = layer_normal(doc, study)
    if found:
        n, chosen = found
        pull = np.einsum("a,nab,b->n", n, tensors(p.frame.stress), n)
        worst = peak(pull, p.clear) or peak(pull)
        assert worst
        layers = {"normal": _round(to_world(part, n)), "max_tension": spot(Peak(max(worst.value, 0.0), worst.node), "MPa"), "orientation_chosen": chosen}
        if across := across_of(m.id):
            layers |= {"strength": across[0], "source": across[1], **({"factor": _sig(across[0] / worst.value, 3)} if worst.value > 0 else {})}
        elif m.yield_strength and worst.value > 0:
            layers["factor_if_half"] = _sig(0.5 * m.yield_strength / worst.value, 3)
        warnings.append("Pieza impresa: entre capas resiste bastante menos que a lo largo y el cálculo la trata como maciza e igual en todas direcciones. "
                        + ("Se ha usado la orientación elegida en Producir." if chosen else "Como no hay orientación de impresión elegida, se supone que se imprime tal como está colocada."))
    assumptions += ["Pieza maciza, de material uniforme e igual en todas direcciones.",
                    "Las fijaciones son perfectamente rígidas; la pared o el tornillo reales ceden algo.",
                    "Cargas quietas: no cuenta golpes, vibración ni fatiga por repetición."]
    if any(x.kind == "force" and any(f.kind == "cylinder" for f in geo.faces if f.id in x.faces) for x in study.loads):
        assumptions.append("La fuerza sobre una cara cilíndrica se reparte en toda ella; un eje o un tornillo real aprieta solo un lado.")
    if clipped:
        warnings.append("La malla se ha limitado para que quepa en memoria: los detalles pequeños quedan peor resueltos.")
    if study.model == "plastic":
        assumptions.append(curve_of(m)[1])
    is_mesh = geo.source == "mesh"
    draft_reason = None
    if is_mesh:
        draft_reason = "Pieza de malla triangular: la forma es aproximada y las tensiones en sus cantos y uniones dependen de la malla."
        warnings.append("La pieza es una malla de triángulos: la forma es aproximada, no viene de superficies exactas. Las tensiones altas en cantos y "
                        "uniones de la malla son orientativas y crecen al afinar. Toma el resultado como borrador, no como certificación.")
        assumptions.append("Geometría de malla triangular: las zonas son aproximadas y el contorno no es exacto como en un STEP.")
        if p.mesh.simplified:
            warnings.append("A la superficie se le quitó detalle para que el cálculo quepa: la forma es algo más aproximada.")
    return {
        "study": study.id, "title": study.name, "part": study.part, "part_name": part.name, "material": m.id, "material_name": m.name, "model": study.model,
        "quality": quality, "draft": quality == "draft" or is_mesh, **({"draft_reason": draft_reason} if is_mesh else {}),
        "max_von_mises": {**spot(top, "MPa"), "mesh_dependent": reason is not None, "why": reason},
        "max_away": spot(away, "MPa") if away and reason else None,
        "max_displacement": spot(move, "mm"),
        "strength": {"yield": m.yield_strength, "ultimate": m.ultimate_strength, "basis": basis},
        "factor": _sig(factor, 3) if factor else None, "factor_away": _sig(away_factor, 3) if away_factor and reason else None,
        **({"may_buckle_at": _sig(sideways, 2)} if sideways is not None else {}),
        "max_stretch_percent": _sig(strain * 100, 3) if strain is not None else None,
        "applied": _round(to_world(part, s.applied), 3), "weight": _sig(s.weight), "reactions": reactions, "equilibrium_error_percent": balance,
        "plastic": plastic, "flex": flex, "layers": layers, "convergence": None, "mesh": msh.summary(mesh), "mesh_error_percent": round(error, 1) if error is not None else None,
        "warnings": warnings, "assumptions": assumptions, "physical_test": _test(doc, study, s, move),
    }


def _test(doc: Document, study: Study, s: Setup, move: Peak) -> str:
    """Qué ensayo sencillo confirmaría o desmentiría el cálculo."""
    total = float(np.linalg.norm(s.applied))
    push = f"{total:.0f} N ({total / GRAVITY:.1f} kg)" if total >= 1 else "la carga del estudio"
    text = f"Sujeta la pieza como en el cálculo y aplica {push} en cuatro o cinco escalones. "
    if move.value >= 0.02:
        text += f"Mide con un reloj comparador en el punto que más se mueve: debería marcar unos {_sig(move.value, 2):g} mm, con pasos iguales. "
    else:
        text += "Se mueve tan poco que un reloj comparador no basta: hace falta una galga extensométrica en el punto de más tensión. "
    return text + "Al descargar tiene que volver a cero; si no vuelve, ha cedido. Ensaya varias piezas y apártate: puede romperse de golpe."


# --- Comando ----------------------------------------------------------------------------------


def design_key(doc: Document, study: Study) -> str:
    """Lo que, si cambia, deja el resultado desfasado. Mover la pieza en el ensamble no cuenta."""
    from hashlib import sha256

    part, m = doc.parts.get(study.part), material_of(doc, study)
    layer = layer_normal(doc, study) if part and m else None
    parts = [part.geometry if part else None, m.model_dump(include={"id", "young", "poisson", "yield_strength", "ultimate_strength", "density"}) if m else None,
             part.density if part and study.gravity else None, study.model, study.gravity, [(f.kind, sorted(f.faces), *spot_key(f)) for f in study.fixtures],
             [(x.kind, sorted(x.faces), x.value, x.direction, *spot_key(x)) for x in study.loads], np.round(layer[0], 4).tolist() if layer else None]
    if part and study.joined:
        turn, at = rotation(part.pose.quat).T, np.array(part.pose.position)
        for other in (doc.parts.get(x) for x in study.joined):
            m2 = doc.materials.get(other.material or "") if other else None
            parts.append(other and [other.geometry, m2 and (m2.id, m2.young, m2.yield_strength), np.round(turn @ (np.array(other.pose.position) - at), 4).tolist(),
                                    np.round(turn @ rotation(other.pose.quat), 5).tolist()])
        parts.append(study.friction)
    return sha256(repr(parts).encode()).hexdigest()[:16]


class SolveParams(Params):
    study: str | None = Field(None, description="Vacío = el estudio activo")
    quality: Quality = Field("normal", description="draft = rápido, para decidir; fine puede tardar minutos y usar varios GB")
    converge: bool = Field(False, description="Repite afinando la malla y dice si el valor se estabiliza: varios cálculos, los finos solo donde más trabaja la pieza")
    title: str | None = Field(None, max_length=120)


_meshes: dict[str, msh.TetMesh] = {}  # Las últimas mallas: cambiar una carga no obliga a mallar otra vez


def _mesh(gmsh: tools.Tool, ctx: Context, geo: Geometry, quality: str, work: Path, size: float, refine: list[msh.Refine] | None, limit: int | None) -> msh.TetMesh:
    from hashlib import sha256

    def build() -> msh.TetMesh:
        return msh.tetrahedralize(gmsh.path, ctx.geometry, geo, quality, work, ctx.job, size=size, refine=refine, limit=limit)

    if refine:
        return build()
    key = sha256(f"{gmsh.version}|{quality}|{size}|{limit}|{geo.model_dump_json()}".encode()).hexdigest()
    mesh = _meshes.pop(key, None)
    if mesh is None:
        tables, rest = ("nodes", "tets", "tris", "tri_face"), [f.name for f in columns(msh.TetMesh)][4:]

        def packed() -> dict[str, np.ndarray]:
            made = build()
            return {**{k: getattr(made, k) for k in tables}, "rest": np.array(json.dumps([getattr(made, k) for k in rest]))}

        got = remember.recall_arrays("malla", (key, remember.mark(ctx.geometry, geo.id)), packed)
        mesh = msh.TetMesh(*(got[k] for k in tables), **dict(zip(rest, json.loads(str(got["rest"])), strict=True)))
    _meshes[key] = mesh
    for old in list(_meshes)[:-3]:
        _meshes.pop(old, None)
    return mesh


@command("fea.solve", "Calcular resistencia", kind="control", job=True, examples=[{}, {"quality": "draft"}, {"quality": "normal", "converge": True}])
def solve(ctx: Context, p: SolveParams) -> dict[str, Any]:
    """Calcula tensiones y deformaciones del estudio. Necesita Gmsh y CalculiX (mira fea.tools). Si solo cambian las cargas, reutiliza la malla.
    Devuelve la tensión máxima de von Mises (MPa), dónde está y si depende de la malla; el desplazamiento máximo (mm); el factor respecto
    al límite elástico (1 = empieza a deformarse para siempre); reacciones (N) y error de equilibrio; avisos, supuestos y un ensayo físico.
    Con piezas juntas (`joined`), `pairs` dice cuánto se aprietan, si deslizan o se separan; una pieza en `escapes` no se sostiene.
    Con model = large o una carga move, `flex` da la curva de mm y N y a qué parte del recorrido pasa de su límite.
    Una pieza de malla (STL, 3MF o esculpida) y las juntas salen como borrador. Se niega con malla abierta o paredes más finas que el elemento.
    Es una estimación: nunca digas que la pieza es segura. Cuenta el factor, los avisos y qué prueba lo confirmaría."""
    doc, job, project = ctx.doc, ctx.job, ctx.app.project
    study = get_study(ctx, p.study)
    part = ctx.part(study.part)
    usable(doc, part, ctx.geometry)
    if missing := describe(doc, study)["missing"]:
        raise A3DError("study_incomplete", " ".join(missing), hint="Complétalo con fea.set_fixture, fea.set_load o parts.set_material.", details={"study": study.id})
    if study.joined:
        return joined.solve(ctx, study, p.quality, p.title)
    m, geo = material_of(doc, study), doc.geometries[part.geometry]
    if not m.young or m.poisson is None:
        raise A3DError("material_incomplete", f"A «{m.name}» le falta el módulo de Young o el de Poisson.", hint=stiffness_hint(m.id))
    if study.model == "plastic" and not m.yield_strength:
        raise A3DError("material_incomplete", f"«{m.name}» no tiene límite elástico: no se puede calcular con el modelo plástico.", hint="Usa el lineal, o el hiperelástico si es caucho o TPU.")
    nonlinear = study.model != "linear"
    if geo.source == "mesh":
        job.info.draft = True
        surface = msh.mesh_surface(geo, ctx.geometry.mesh(geo.id, "fine"), job)
        size, clipped = msh.mesh_element_size(surface, p.quality, NONLINEAR_LIMIT if nonlinear else None)
        msh.check_mesh_thin(surface, size, p.quality, job)
    else:
        size, clipped = msh.element_size(geo, p.quality, NONLINEAR_LIMIT if nonlinear else None)
    gmsh, ccx = tools.require(ctx.app.home)
    started = time.monotonic()
    # Para comprobar si el valor se estabiliza se empieza con una malla más gruesa y se afina solo donde trabaja la pieza: mitad de tiempo y más detalle ahí
    first = {"normal": "draft", "fine": "normal"}.get(p.quality, p.quality) if p.converge and not nonlinear and geo.source != "mesh" else p.quality
    local = first != p.quality
    if local:
        size, clipped = msh.element_size(geo, first)
    problem = {"young": m.young, "poisson": m.poisson, "model": study.model, "curve": curve_of(m)[0] if study.model == "plastic" else [],
               "large": study.model in ("hyperelastic", "large"), "unload": study.model == "plastic"}
    work = Path(tempfile.mkdtemp(prefix="a3d-fea-", dir=ctx.app.home / "cache"))
    passes: list[Pass] = []
    try:
        rounds, refine = 3 + local if p.converge else 1, None
        for k in range(rounds):
            low, high = k / rounds, (k + 1) / rounds
            note = f" (malla {k + 1})" if rounds > 1 else ""
            job.progress(low + 0.02, f"Mallando{note}")
            try:
                mesh = _mesh(gmsh, ctx, geo, first, work, size, refine, NONLINEAR_LIMIT if nonlinear else None)
            except A3DError as exc:
                if k and exc.code in ("mesh_failed", "mesh_quality", "mesh_too_big"):
                    break  # La malla más fina no salió: lo ya calculado sigue valiendo.
                raise
            if k and len(mesh.tets) > (NONLINEAR_LIMIT if nonlinear else msh.QUALITY["fine"][3]) * 1.3:
                break  # No cabe otra vuelta: vale la anterior.
            setup = prepare(mesh, geo, study, part.density or m.density)
            for x in study.loads:
                if x.kind == "clamp":
                    body = contact.Body(part.id, part.name, mesh, mesh.nodes @ rotation(part.pose.quat).T + np.array(part.pose.position), m.young, m.poisson, {}, setup.forces, setup.forces)
                    contact.tighten([body], [contact.bolt([body], clamps(doc, study, x), [(0, next(i for i, f in enumerate(geo.faces) if f.id == ref)) for ref in x.faces], x.value)])
                    setup.forces = setup.forces + body.clamp @ rotation(part.pose.quat)
            guided = dict(setup.constraints)
            for nodes, way, _, _ in setup.moves:
                guided[int(nodes[0])] = way[None]
            check_held(mesh, guided, doc, study)
            case = solver.Problem(mesh.nodes, mesh.tets, constraints=setup.constraints, forces=setup.forces, moves=setup.moves, **problem)
            found = solver.solve(ccx.path, case, work, job, share=(low + 0.25 * (high - low), high - 0.05 / rounds), label=f"Calculando {len(mesh.tets):,} elementos{note}".replace(",", " "))
            if setup.moves and (rf := found.frames[-1].force if len(found.frames) == 1 or not case.unload else next(f.force for f in reversed(found.frames) if f.step == 1)) is not None:
                for nodes, *_ in setup.moves:  # Lo que hay que empujar para llevarla ahí es una carga más
                    setup.applied = setup.applied + rf[nodes].sum(0)
                    setup.forces[nodes] += rf[nodes] - setup.forces[nodes]
            passes.append(analyse(case, mesh, setup, found))
            # Desde una malla gruesa, dos valores parecidos pueden serlo por casualidad: hace falta un tercero
            if k > local and (_settled(passes[-2], passes[-1]) or local and _left(passes[-1]) <= ENOUGH):
                break
            if k + 1 < rounds:
                refine = _refinement(passes[-1], size, k, local)
        last = passes[-1]
        job.progress(0.96, "Preparando el mapa de colores")
        summary = summarize(doc, study, geo, m, last, quality=p.quality, clipped=clipped or last.mesh.coarsened)
        if p.converge:
            summary["convergence"] = _convergence(passes, summary["max_von_mises"]["why"] == "corner", local)
            if not summary["convergence"]["settled"]:
                summary["warnings"].append(summary["convergence"]["message"])
    finally:
        shutil.rmtree(work, ignore_errors=True)
    summary["seconds"] = round(time.monotonic() - started, 1)
    summary["tools"] = {"gmsh": gmsh.version} | ({"solver": "agent3d"} if passes[-1].solution.own else {"calculix": ccx.version})
    fields = _fields(doc, study, last)
    rid, created = new_id("res"), time.time()
    head = {"id": rid, "title": p.title or study.name, "created": created, "design": design_key(doc, study), "definition": study.model_dump(), "geometry": geo.id, "summary": summary,
            "worst": _worst(last)}
    raw = results.encode(head, last.mesh.nodes, last.frame.displacement, fields, last.mesh.tris, last.mesh.tri_face, [f.id for f in geo.faces])
    with ctx.app.bus.lock:
        if ctx.app.project is not project:
            raise A3DError("project_changed", "Se abrió otro proyecto mientras se calculaba.", hint="Vuelve a calcular.")
        project.results[results.PREFIX + rid] = raw
        prune(ctx.app)
        project.touch()
        session = project.session.model_copy(deep=True)
        if session.ext.get("fea", {}).get("study", study.id) == study.id:
            session.ext["fea"] = {**session.ext.get("fea", {}), "study": study.id, "result": rid, "kind": "stress", "all": False}
            ctx.app.set_session(session, ctx.actor)
    ctx.app.publish_project(ctx.actor)
    ctx.emit("fea.finished", {"result": rid, "study": study.id})
    return {"result": rid, **summary}


def _worst(p: Pass) -> list[list[float]]:
    """Tensión (6 valores, MPa, ejes de la pieza) en los puntos con más tracción, lejos de picos del modelo. La impresión elige con esto la postura."""
    stress = p.frame.stress[p.clear] if p.clear.any() else p.frame.stress
    main = np.linalg.eigvalsh(tensors(stress))[:, 2]
    top = np.argsort(-main)[: max(1, len(main) // 50)]
    return [[float(f"{v:.4g}") for v in row] for row in stress[top[:: max(1, len(top) // 24)]]]


def worst_stress(app: Any, doc: Document, part: str) -> np.ndarray | None:
    """(n, 3, 3) MPa del último resultado vigente de esa pieza, o None."""
    every = studies(doc)
    heads = sorted((h for _, h in _heads(app) if h.get("worst")), key=lambda h: -h["created"])
    for h in heads:
        # Ni el material ni la orientación de impresión cambian por dónde trabaja más la pieza; las sujeciones y las cargas, sí.
        same = {"fixtures", "loads", "gravity"}
        study = every.get(h["definition"]["id"])
        if (h["definition"]["part"] == part and part in doc.parts and h["geometry"] == doc.parts[part].geometry
                and (study is None or study.model_dump(include=same) == Study.model_validate(h["definition"]).model_dump(include=same))):
            return tensors(np.array(h["worst"], float))
    return None


def _refinement(p: Pass, size: float, k: int, local: bool = False) -> list[msh.Refine]:
    """Elementos a la mitad donde hay más tensión; también alrededor del máximo, aunque sea una esquina.
    Con `local` la malla de partida es gruesa: baja más de golpe y mira también los sitios que quizá se quedaron cortos."""
    values = np.where(p.clear, p.vm, 0) if p.clear.any() else p.vm
    hot = np.nonzero(values >= (0.65 if local and k == 0 else 0.8) * values.max())[0]
    points = np.vstack([p.mesh.nodes[hot[:: max(1, len(hot) // 4000)]], p.mesh.nodes[[int(np.argmax(p.vm))]]])
    small = size / (2.6 if local else 2) ** (k + 1)
    return [msh.Refine(points, small, 1.5 * size / (k + 1))]


def _value(p: Pass) -> float:
    """El número que debe estabilizarse: el máximo lejos de esquinas y fijaciones, o el máximo a secas."""
    found = peak(p.vm, p.clear)
    return found.value if found else float(p.vm.max())


def _change(a: float, b: float) -> float:
    return abs(b - a) / max(abs(b), 1e-12)


def _settled(a: Pass, b: Pass) -> bool:
    return _change(_value(a), _value(b)) < 0.03 and _change(_max_move(a), _max_move(b)) < 0.02


def _left(p: Pass) -> float:
    """% de error que CalculiX estima en el punto que se da como máximo; infinito si no lo dice."""
    found = peak(p.vm, p.clear)
    return float(p.frame.error[found.node]) if found and p.frame.error is not None else math.inf


def _max_move(p: Pass) -> float:
    return float(np.linalg.norm(p.frame.displacement, axis=1).max())


def _convergence(passes: list[Pass], corner: bool = False, local: bool = False) -> dict[str, Any]:
    levels = [{"elements": len(p.mesh.tets), "max_von_mises": _sig(float(p.vm.max())), "max_away": _sig(_value(p)), "max_displacement": _sig(_max_move(p))} for p in passes]
    if len(passes) < 2:
        return {"levels": levels, "settled": False, "peak_settled": False, "message": "No se pudo afinar la malla para comprobar si el valor se estabiliza."}
    a, b = passes[-2], passes[-1]
    settled, grow = _settled(a, b), _change(float(a.vm.max()), float(b.vm.max()))
    change = 100 * _change(_value(a), _value(b))
    message = (f"Al afinar la malla la tensión cambia un {change:.1f} %: el valor es estable." if settled
               else f"Al afinar la malla la tensión todavía cambia un {change:.0f} %: toma el valor como orientativo.")
    if not settled and local and len(passes) > 2 and (left := _left(b)) <= ENOUGH:
        settled, message = True, f"Al afinar la malla la tensión cambió un {change:.0f} % y el error que queda ahí se estima en un {left:.0f} %."
    if grow > 0.08:
        if corner:
            message += " El pico de la esquina viva sigue creciendo al afinar, así que su número no vale; la esquina sí concentra tensión de verdad. Ponle un radio y repite."
        else:
            message += " El pico máximo sigue creciendo: es del borde de la fijación, donde el modelo sujeta más de lo que sujetaría la pieza real."
    return {"levels": levels, "settled": settled, "peak_settled": grow <= 0.08, "change_percent": round(change, 2), "message": message}


def _fields(doc: Document, study: Study, p: Pass) -> list[tuple[str, str, np.ndarray]]:
    out = [("von_mises", "MPa", p.vm), ("displacement", "mm", np.linalg.norm(p.frame.displacement, axis=1))]
    if p.frame.plastic is not None and study.model == "plastic":
        out.append(("plastic", "%", 100 * np.maximum(p.frame.plastic, 0)))
    if found := layer_normal(doc, study):
        out.append(("layers", "MPa", np.maximum(np.einsum("a,nab,b->n", found[0], tensors(p.frame.stress), found[0]), 0)))
    return out


# --- Consultar --------------------------------------------------------------------------------


def _heads(app: Any) -> list[tuple[str, dict[str, Any]]]:
    out = []
    for name, raw in app.project.results.items():
        if name.startswith(results.PREFIX):
            try:
                out.append((name, results.header(raw)[0]))
            except A3DError:
                continue
    return out


def weakest(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """La pieza con menos margen, sin contar el pico de un borde o una esquina viva; sin factor, la de más tensión."""
    def order(r: dict[str, Any]) -> tuple[bool, float]:
        factor = r.get("factor_away") or r["factor"]
        return factor is None, factor if factor is not None else -(r["max_von_mises"] or 0)
    return min(rows, key=order)


def prune(app: Any) -> None:
    """Suelta los cálculos más viejos. Las piezas de un mismo movimiento cuentan como uno y se van juntas."""
    groups: dict[str, list[tuple[float, str]]] = {}
    for key, h in _heads(app):
        groups.setdefault(h.get("batch") or key, []).append((h["created"], key))
    kept = 0
    for i, group in enumerate(sorted(groups.values(), key=max, reverse=True)):
        kept += len(group)
        if i and (i >= KEEP or kept > MOST):
            for _, key in group:
                del app.project.results[key]


def _stale(doc: Document, head: dict[str, Any], app: Any = None) -> str | None:
    """Por qué ya no corresponde al diseño; None si sigue al día."""
    summary = head["summary"]
    if summary.get("kind") == "thermal":
        from .thermal import design_key_for
        definition = head.get("definition") or {}
        part = doc.parts.get(definition.get("part") or "")
        if part is None:
            return "La pieza ya no existe."
        if part.geometry != head.get("geometry"):
            return "La forma de la pieza cambió."
        if definition.get("study") and studies(doc).get(definition["study"]) is None:
            return "El estudio se borró."
        current = design_key_for(doc, definition)
        if current is None:
            return "Falta la pieza, el estudio, el material o sus propiedades térmicas."
        return None if current == head.get("design") else "Cambiaron el material, las condiciones de calor, las fijaciones o las cargas."
    if summary.get("kind") == "warp":
        from .warp import design_key_for

        current = design_key_for(doc, head.get("definition") or {})
        return "La pieza ya no existe." if current is None else None if current == head.get("design") else "Cambió la forma de la pieza o su postura al imprimir."
    if summary.get("kind") == "modes":
        from ..motion.simulate import design_key as motion_design
        from ..motion.simulate import header as run_header
        from .modes import design_key_for

        definition = head.get("definition") or {}
        part = doc.parts.get(definition.get("part") or "")
        if part is None:
            return "La pieza ya no existe."
        if part.geometry != head.get("geometry"):
            return "La forma de la pieza cambió."
        if not definition.get("free"):
            if studies(doc).get(definition.get("study") or "") is None:
                return "El estudio se borró."
        if run_id := definition.get("run"):
            if app is not None:
                raw = app.project.results.get(f"motion/{run_id}")
                if raw is None:
                    return "La simulación se borró."
                try:
                    if run_header(raw)[0].get("design") != motion_design(doc):
                        return "El diseño cambió desde la simulación."
                except A3DError:
                    return "La simulación está dañada."
        current = design_key_for(doc, definition)
        if current is None:
            return "Falta la pieza, el estudio o el material."
        return None if current == head.get("design") else "Cambiaron el material, las fijaciones o las masas."
    if summary.get("origin") == "motion" or head.get("motion_run"):
        run_id = head.get("motion_run") or summary.get("motion_run")
        if app is not None and run_id and f"motion/{run_id}" not in app.project.results:
            return "La simulación se borró."
        from ..motion.simulate import design_key as motion_design
        if motion_design(doc) != head["design"]:
            return "El diseño cambió desde la simulación."
        part = doc.parts.get(summary.get("part"))
        if part is None:
            return "La pieza ya no existe."
        if part.geometry != head.get("geometry"):
            return "La forma de la pieza cambió."
        return None
    study = studies(doc).get(summary["study"])
    if study is None:
        return "El estudio se borró."
    if study.part not in doc.parts:
        return "La pieza ya no existe."
    if design_key(doc, study) == head["design"]:
        return None
    if study.joined:
        return "Cambiaron las piezas, dónde están, el material, las fijaciones o las cargas."
    if doc.parts[study.part].geometry != head["geometry"]:
        return "La forma de la pieza cambió."
    return "Cambiaron el material, las fijaciones o las cargas."


def _summary_value(summary: dict[str, Any], key: str) -> float | None:
    value = summary.get(key)
    return value.get("value") if isinstance(value, dict) else value


def listing(app: Any) -> list[dict[str, Any]]:
    doc = app.project.document
    out = []
    for _, h in _heads(app):
        s, stale = h["summary"], _stale(doc, h, app)
        kind = s.get("kind", "stress")
        row = {"result": h["id"], "study": s.get("study"), "part": s.get("part"), "title": h["title"], "created": h["created"], "quality": s.get("quality"), "draft": s.get("draft"),
               "kind": kind, "model": s.get("model"), "material_name": s.get("material_name"),
               "max_von_mises": _summary_value(s, "max_von_mises"), "max_displacement": _summary_value(s, "max_displacement"),
               "factor": s.get("factor"), "stale": stale is not None, "stale_reason": stale}
        if s.get("factor_away"):
            row["factor_away"] = s["factor_away"]
        if s.get("may_buckle_at"):
            row["may_buckle_at"] = s["may_buckle_at"]
        if h.get("batch"):
            row["batch"] = h["batch"]
        if kind == "modes":
            row.update({"first_mode_hz": s.get("first_mode_hz"), "mode_count": len(s.get("modes") or [])})
        elif kind == "buckling":
            row.update({"load_factor": s.get("load_factor"), "material_factor": s.get("material_factor"),
                        "governs": s.get("governs"), "mode_count": len(s.get("modes") or [])})
        elif kind == "thermal":
            row.update({"max_temperature": _summary_value(s, "max_temperature"), "min_temperature": _summary_value(s, "min_temperature"),
                        "softening_exceeded": (s.get("softening") or {}).get("exceeded"),
                        "heat_balance_error_percent": (s.get("heat_balance") or {}).get("error_percent")})
        elif kind == "warp":
            row.update({"warp_mm": s.get("warp_mm"), "basis": s.get("basis")})
        out.append(row)
    return sorted(out, key=lambda r: -r["created"])


@command("fea.list_studies", "Listar estudios de resistencia")
def list_studies(ctx: Context) -> dict[str, Any]:
    """Estudios con su pieza, material, fijaciones y cargas, lo que les falta para calcularse y sus resultados."""
    done = listing(ctx.app)
    return {"active": active_id(ctx), "studies": [{**describe(ctx.doc, s), "results": [r for r in done if r["study"] == s.id]} for s in studies(ctx.doc).values()]}


@command("fea.list_results", "Listar resultados de resistencia")
def list_results(ctx: Context) -> list[dict[str, Any]]:
    """Cálculos guardados en el proyecto, el más reciente primero.
    `stale` indica que el diseño cambió después de calcular, y por qué."""
    return listing(ctx.app)


def _raw(app: Any, rid: str | None) -> bytes:
    known = {h["id"]: h for _, h in _heads(app)}
    if rid is None and known:
        rid = max(known, key=lambda k: known[k]["created"])
    if rid is None or rid not in known:
        raise A3DError("result_not_found", "Ese resultado no existe." if rid else "Todavía no hay resultados de resistencia.", status=404,
                       hint="Calcula con fea.solve, fea.modes, fea.buckling o fea.thermal, o mira fea.list_results.", details={"known": list(known)})
    return app.project.results[results.PREFIX + rid]


class ResultParams(Params):
    result: str | None = Field(None, description="Id del resultado; vacío = el último")


class GetParams(ResultParams):
    cycle: fatigue.Cycle | None = Field(None, description="Fatiga: cuántas veces aguanta. release = carga y suelta; reverse = a los dos lados")


@command("fea.get_result", "Leer resultado de resistencia", examples=[{}, {"cycle": "release"}])
def get_result(ctx: Context, p: GetParams) -> dict[str, Any]:
    """Resumen completo de un cálculo: el mismo que devolvió fea.solve, y si está desfasado respecto al diseño actual.
    Con `cycle`, `fatigue` da el orden de magnitud de repeticiones (`text`) en plásticos impresos con curvas publicadas; sin ellas se niega. Cuéntalo como borrador."""
    head = results.header(_raw(ctx.app, p.result))[0]
    stale = _stale(ctx.doc, head, ctx.app)
    return {"result": head["id"], "title": head["title"], "stale": stale is not None, "stale_reason": stale, **head["summary"],
            "fields": head["fields"], **({"shapes": head["shapes"]} if head.get("shapes") else {}), **({"fatigue": fatigue.estimate(head["summary"], p.cycle)} if p.cycle else {})}


class ProbeParams(ResultParams):
    points: list[Vec3] = Field([], max_length=100, description="mm, en el mundo de ahora; cuenta el punto más cercano de la superficie")
    faces: list[str] = Field([], description="Ids de cara: mínimo, media y máximo de cada una")


@command("fea.probe", "Consultar un punto del resultado", examples=[{"faces": ["f_9c8b7a6d"]}, {"points": [[10, 0, 25]]}])
def probe(ctx: Context, p: ProbeParams) -> dict[str, Any]:
    """Valores del resultado en puntos o caras de la superficie: tensión de von Mises (MPa), desplazamiento (mm) y los demás campos."""
    r = results.decode(_raw(ctx.app, p.result))
    part = ctx.part(r.head["summary"]["part"])
    units = {f["key"]: f["unit"] for f in r.head["fields"]}
    out: dict[str, Any] = {"result": r.head["id"], "units": units, "points": [], "faces": {}}
    tree = cKDTree(r.positions) if p.points else None
    from .study import to_part

    for q in p.points:
        local = to_part(part, np.array(q) - np.array(part.pose.position))
        far, i = tree.query(local)  # type: ignore[union-attr]
        out["points"].append({"asked": list(q), "distance_mm": round(float(far), 3), "values": {k: _sig(float(v[i])) for k, v in r.fields.items()},
                              "displacement": _round(to_world(part, r.displacement[i]), 5)})
    for f in p.faces:
        if f not in r.head["faces"]:
            raise A3DError("face_not_found", f"Esa cara no estaba en el resultado: «{f}».", status=404, details={"known": r.head["faces"][:80]})
        nodes = np.unique(r.triangles[r.owner == r.head["faces"].index(f)])
        out["faces"][f] = {k: {"min": _sig(float(v[nodes].min())), "mean": _sig(float(v[nodes].mean())), "max": _sig(float(v[nodes].max()))} for k, v in r.fields.items()} if len(nodes) else None
    return out


class ShowParams(ResultParams):
    result: str | None = Field(None, description="Id del resultado; vacío = el último")
    study: str | None = Field(None, description="Estudio; vacío = el activo")
    part: str | None = Field(None, description="Pieza")
    all: bool | None = Field(None, description="true = todas las piezas del mismo cálculo a la vez")
    kind: Literal["stress", "modes", "buckling", "thermal", "warp"] | None = Field(None, description="Enseña el último de ese tipo")
    field: Literal["von_mises", "displacement", "plastic", "layers", "temperature", "lift"] | None = Field(None, description="Qué se pinta, si el resultado lo tiene")
    shape: int | None = Field(None, ge=1, description="Qué forma, desde 1, en un resultado con varias (vibraciones o pandeo)")
    deform: float | None = Field(None, ge=0, le=1e6, description="Cuántas veces se exagera la deformación; 1 = real, 0 = sin deformar")
    animate: bool | None = Field(None, description="Balancear entre sin carga y con carga")
    visible: bool | None = Field(None, description="false vuelve a enseñar la pieza normal, para elegir caras")


@command("fea.show", "Enseñar resultado de resistencia", kind="session", examples=[{"field": "von_mises"}, {"field": "displacement", "animate": True}, {"visible": False}, {"shape": 2}, {"all": True}])
def show(ctx: Context, p: ShowParams) -> dict[str, Any]:
    """Enseña al usuario un resultado sobre la pieza, con su mapa de colores y su leyenda. Cambia al banco Resistencia.
    La deformación se exagera para que se vea; la escala aparece siempre en pantalla. En vibración o pandeo, `shape` elige la forma."""
    now = dict(ctx.session.ext.get("fea", {}))
    done = listing(ctx.app)
    if p.study:
        get_study(ctx, p.study)
        now["study"], now["result"] = p.study, next((r["result"] for r in done if r["study"] == p.study), None)
        now["all"] = False
    row = next((r for r in done if r["result"] == now.get("result")), None)
    if p.kind:
        now["kind"] = p.kind
        if row is None or row["kind"] != p.kind:
            # La misma pieza si ya tiene ese cálculo; si no, la última que lo tenga.
            of = [r for r in done if r["kind"] == p.kind]
            same = next((r for r in of if row and r["part"] == row["part"]), None)
            row = same or (of[0] if of else None)
            now.update(result=row and row["result"], all=False)
            if row and not same and row.get("batch"):
                now.update(result=weakest([r for r in of if r.get("batch") == row["batch"]])["result"], all=True)
    if p.part:
        ctx.part(p.part)
        of = [r for r in done if r["part"] == p.part]
        row = next((r for r in of if row and row.get("batch") and r.get("batch") == row["batch"]), None) or next(
            (r for r in of if row and r["kind"] == row["kind"]), of[0] if of else None)
        if row is None:
            raise A3DError("result_not_found", f"«{ctx.doc.parts[p.part].name}» no tiene ningún cálculo guardado.", status=404,
                           hint="Calcúlala con fea.solve, o con fea.from_motion y `parts`.", details={"with_results": sorted({r["part"] for r in done if r["part"]})})
        now.update(result=row["result"], all=False)
    if p.all is not None:
        now["all"] = p.all
        if p.all:
            batch = (row or {}).get("batch") or next((r["batch"] for r in done if r.get("batch")), None)
            if batch is None:
                raise A3DError("result_not_found", "No hay un cálculo de varias piezas a la vez.", status=404, hint="Hazlo con fea.from_motion sobre una simulación.")
            now["result"] = weakest([r for r in done if r.get("batch") == batch])["result"]
    if p.result:
        now["all"] = False
        head = results.header(_raw(ctx.app, p.result))[0]
        now["result"] = p.result
        if head["summary"].get("study") in studies(ctx.doc):
            now["study"] = head["summary"]["study"]
    elif not now.get("result") and not p.study and not p.kind and done:
        now["result"] = done[0]["result"]
    head = results.header(_raw(ctx.app, now["result"]))[0] if now.get("result") else None
    if p.field and head is not None:
        has = [f["key"] for f in head["fields"]]
        if p.field not in has:
            raise A3DError("field_not_found", "Ese resultado no tiene ese dato.", details={"available": has})
    shapes = len((head or {}).get("shapes") or [])
    if p.shape is not None:
        if head is None:
            raise A3DError("result_not_found", "Todavía no hay resultados de resistencia.", status=404,
                           hint="Calcula con fea.modes o fea.buckling.")
        if not shapes:
            raise A3DError("shape_not_found", "Ese resultado no tiene formas (vibración o pandeo).", status=404,
                           hint="Calcula frecuencias con fea.modes o pandeo con fea.buckling para poder enseñar una forma.",
                           details={"available": 0})
        if p.shape > shapes:
            raise A3DError("shape_not_found", f"No existe la forma {p.shape}: el resultado tiene {shapes}.", status=404,
                           hint=f"Usa `shape` entre 1 y {shapes}.", details={"available": shapes})
        now["shape"] = p.shape
    elif shapes and (not isinstance(now.get("shape"), int) or not 1 <= now["shape"] <= shapes):
        now["shape"] = 1
    for key in ("field", "deform", "animate", "visible"):
        if getattr(p, key) is not None:
            now[key] = getattr(p, key)
    if head is not None:
        now["kind"] = head["summary"].get("kind", "stress")
    if p.visible is None and (p.result or p.study or p.field or p.shape or p.part or p.all is not None or p.kind):
        now["visible"] = True
    ctx.session.ext = {**ctx.session.ext, "fea": now}
    ctx.session.mode = "strength"
    return now


class DeleteResultParams(Params):
    result: str


@command("fea.delete_result", "Borrar resultado de resistencia", kind="control")
def delete_result(ctx: Context, p: DeleteResultParams) -> dict[str, Any]:
    """Quita del proyecto un resultado guardado. Se puede volver a calcular."""
    _raw(ctx.app, p.result)
    with ctx.app.bus.lock:
        del ctx.app.project.results[results.PREFIX + p.result]
        ctx.app.project.touch()
        session = ctx.app.project.session.model_copy(deep=True)
        if session.ext.get("fea", {}).get("result") == p.result:
            study = session.ext["fea"].get("study")
            session.ext["fea"] = {**session.ext["fea"], "result": next((r["result"] for r in listing(ctx.app) if r["study"] == study), None)}
            ctx.app.set_session(session, ctx.actor)
    ctx.app.publish_project(ctx.actor)
    ctx.emit("fea.finished", {"result": None})
    return {"deleted": p.result}


@router.get("/results/{rid}")
def http_result(rid: str, request: Request) -> Response:
    """Resultado completo en formato A3DR (ver results.py)."""
    if not re.fullmatch(r"res_[0-9a-f]{8}", rid):
        raise A3DError("result_not_found", "Ese resultado no existe.", status=404)
    return Response(_raw(request.app.state.runtime, rid), media_type="application/octet-stream", headers={"Cache-Control": "private, max-age=31536000, immutable"})


__all__ = ["activate", "router", "solve"]
