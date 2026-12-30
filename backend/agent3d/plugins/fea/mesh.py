"""Malla de tetraedros de segundo orden con Gmsh, como proceso externo.

Una pieza exacta va en STEP; una pieza de malla, en STL, y Gmsh rellena de tetraedros su superficie cerrada de triángulos.
De ida, el .geo y el STL (o el STEP); de vuelta, el .msh.
"""

from __future__ import annotations

import itertools
import math
import re
import struct
from dataclasses import dataclass
from pathlib import Path
from threading import Lock
from typing import Any

import numpy as np
from build123d import Compound, Shape, export_step
from scipy.optimize import linear_sum_assignment
from scipy.spatial import cKDTree

from ...core import memory
from ...core.errors import A3DError
from ...core.geometry import GeometryStore, MeshData
from ...core.jobs import JobContext
from ...core.models import Geometry
from ..importer.mesh_check import MAX_CROSS, crossings, edges_of, groups

# Por calidad: divisiones de la diagonal, elementos por espesor medio, elementos por vuelta en curvas, límite de elementos
# y cuánto menor que el tamaño general puede ser un elemento en un detalle.
# El límite es por memoria: con 47 000 elementos CalculiX usa 2,6 GB.
QUALITY = {"draft": (14, 0.6, 10, 12_000, 5), "normal": (22, 1.1, 16, 40_000, 9), "fine": (34, 1.8, 24, 75_000, 14)}
_COLUMNS = {15: 1, 1: 2, 2: 3, 4: 4, 8: 3, 9: 6, 11: 10}
_writing = Lock()  # OpenCascade guarda en variables globales cómo se escribe un STEP
TETS_PER_TRIANGLE = 2.2  # Tetraedros que salen por cada triángulo de la superficie; medido con las muestras esculpidas
_EDGES = np.array([(0, 1), (1, 2), (0, 2), (0, 3), (1, 3), (2, 3)])  # Nodos 4 a 9, orden de CalculiX


@dataclass
class TetMesh:
    nodes: np.ndarray  # (n, 3) mm, coordenadas locales de la pieza
    tets: np.ndarray  # (m, 10) en el orden de CalculiX
    tris: np.ndarray  # (k, 6) de la superficie, con la normal hacia fuera
    tri_face: np.ndarray  # (k,) posición de la cara en Geometry.faces
    size: float  # tamaño de elemento pedido, mm
    floor: float = 0.0  # el menor elemento permitido, mm
    coarsened: bool = False  # Los detalles se han dejado más gruesos para no pasarse de elementos
    bad_tets: int | None = None  # Tetraedros con jacobiano nulo o negativo (0 en una malla válida)
    worst_jacobian: float | None = None  # Menor jacobiano relativo entre todos los tetraedros
    attempts: int = 1  # Intentos de mallado que hicieron falta
    algorithm: int | None = None  # Algoritmo 3D de Gmsh que funcionó
    simplified: bool = False  # La superficie se simplificó antes de mallar
    surface_triangles: int = 0  # Triángulos de la superficie que se entregó a Gmsh

    def face_tris(self, index: int) -> np.ndarray:
        return self.tris[self.tri_face == index]


@dataclass
class MeshSurface:
    """Superficie cerrada de una pieza de malla, con sus vértices soldados y la zona de cada triángulo."""

    nodes: np.ndarray  # (n, 3) float64, mm, coordenadas locales
    tris: np.ndarray  # (m, 3) int64, orientados hacia fuera
    tri_zone: np.ndarray  # (m,) índice de la zona en Geometry.faces
    face_ids: list[str]
    zone_count: int
    volume: float  # mm³, con signo ya corregido
    span: float
    step: float  # tolerancia de redondeo para emparejar vértices, mm
    origin: np.ndarray  # (3,) mínimo de la caja, para redondear sin perder precisión
    simplified_from: int = 0  # Triángulos originales si se simplificó; 0 si no
    checked: bool = False  # Ya se comprobó que cierra y que no se corta
    thinnest: float | None = None  # Paredes finas, mm (`thinnest_wall`); None si no hay
    measured: bool = False
    edge: float = 0.0  # Lado máximo de triángulo con que se preparó, mm

    @property
    def area(self) -> float:
        return float(_tri_measure(self.nodes, self.tris)[0].sum())

    @property
    def zone_areas(self) -> np.ndarray:
        area = _tri_measure(self.nodes, self.tris)[0]
        return np.bincount(self.tri_zone, weights=area, minlength=self.zone_count)

    @property
    def oriented_mesh(self) -> MeshData:
        """La superficie como MeshData con una sola zona, para medir espesores con las normales hacia fuera."""
        n = len(self.tris)
        return MeshData(self.nodes.astype(np.float32), np.zeros((len(self.nodes), 3), np.float32), self.tris.astype(np.uint32).ravel(),
                        np.zeros((0, 6), np.float32), [("all", 0, n * 3)])


_SURFACES: dict[tuple[Any, ...], MeshSurface] = {}


def clear_cache() -> None:
    """Libera las superficies malladas en memoria al cambiar de proyecto."""
    _SURFACES.clear()


@dataclass(frozen=True)
class Refine:
    """Bajar el tamaño de elemento alrededor de unos puntos."""

    points: np.ndarray
    size: float
    radius: float
    local: bool = False  # Solo ahí: las curvas del resto quedan como sin afinar. Un diente no tiene que afinar los otros 39


def element_size(geo: Geometry, quality: str, limit: int | None = None) -> tuple[float, bool]:
    """(tamaño en mm, se ha agrandado para no pasarse de elementos)."""
    parts, across, _, most, _ = QUALITY[quality]
    diagonal = math.dist(geo.bbox_min, geo.bbox_max)
    wall = 2 * geo.volume / max(geo.area, 1e-9)  # Espesor medio: exacto en una chapa, menor que el diámetro en un taco.
    size = min(diagonal / parts, wall / across)
    smallest = (geo.volume / (0.2 * min(limit or most, most))) ** (1 / 3)
    return (smallest, True) if size < smallest else (size, False)


def _round_faces(store: GeometryStore, geo: Geometry, size: float, quality: str) -> list[Refine]:
    """Agujeros y ejes con el tamaño que les daría su curvatura, para cuando Gmsh no la mira."""
    _, _, turn, _, small = QUALITY[quality]
    shown = store.mesh(geo.id)
    radius = {f.id: f.radius for f in geo.faces if f.kind == "cylinder" and f.radius}
    out = []
    for fid, start, count in shown.faces:
        if fid in radius and (want := max(2 * math.pi * radius[fid] / turn, size / small)) < size:
            out.append(Refine(shown.positions[np.unique(shown.indices[start:start + count])].astype(float), want, 0.0, True))
    return out


def _size_field(geo: Geometry, size: float, refine: list[Refine], path: Path) -> None:
    """Rejilla regular con el tamaño deseado en cada sitio, que Gmsh interpola («Structured»)."""
    low, high = np.array(geo.bbox_min) - size, np.array(geo.bbox_max) + size
    finest = min(r.size for r in refine)
    step = max(float((high - low).max()) / 60, min(finest, size / 2))
    n = np.maximum(np.ceil((high - low) / step).astype(int) + 1, 2)
    while n.prod() > 220_000:
        n = np.maximum((n * 0.9).astype(int), 2)
    delta = (high - low) / (n - 1)
    grid = np.stack(np.meshgrid(*(low[i] + delta[i] * np.arange(n[i]) for i in range(3)), indexing="ij"), -1).reshape(-1, 3)
    want = np.full(len(grid), size)
    for r in refine:
        far = cKDTree(r.points).query(grid)[0]
        # Transición suave: cada elemento es como mucho un 45 % mayor que su vecino.
        want = np.minimum(want, r.size + 0.45 * np.maximum(far - r.radius, 0))
    with path.open("w", encoding="ascii") as f:
        f.write(" ".join(f"{v:.9g}" for v in low) + "\n" + " ".join(f"{v:.9g}" for v in delta) + "\n" + " ".join(map(str, n)) + "\n")
        np.savetxt(f, want.reshape(-1, 1), "%.5g")


def write_geo(path: Path, *, size: float, floor: float, quality: str, field: bool, order: int = 2, curves: bool = True, algorithm: int = 1, smooth: bool = False) -> None:
    turn = QUALITY[quality][2]
    lines = [
        'SetFactory("OpenCASCADE");', 'Geometry.OCCTargetUnit = "MM";', 'Merge "pieza.step";',
        f"Mesh.MeshSizeMax = {size:.9g};", f"Mesh.MeshSizeMin = {floor:.9g};", f"Mesh.MeshSizeFromCurvature = {turn if curves else 0};",
        f"Mesh.MeshSizeExtendFromBoundary = {int(curves)};", f"Mesh.ElementOrder = {order};", f"Mesh.HighOrderOptimize = {2 if smooth else 0};", "Mesh.Optimize = 1;",
        "Mesh.OptimizeThreshold = 0.35;", f"Mesh.Algorithm3D = {algorithm};", "Mesh.RandomSeed = 1;", "Mesh.MshFileVersion = 2.2;",
        "Mesh.Binary = 0;", "Mesh.SaveAll = 1;", "General.NumThreads = 2;", "Mesh.MaxNumThreads1D = 1;",
    ]
    # Las curvas, con un solo hilo: Gmsh lee el campo de tamaños al medir el primer punto, y dos hilos a la vez lo leían a medias.
    # Unas veces se caía (2 de 14 medidas) y otras daba una malla distinta para la misma pieza.
    if field:
        lines += ["Field[1] = Structured;", 'Field[1].FileName = "tamanos.txt";', "Field[1].TextFormat = 1;",
                  f"Field[1].SetOutsideValue = 1;\nField[1].OutsideValue = {size:.9g};", "Background Field = 1;"]
    path.write_text("\n".join(lines) + "\n", "ascii")


def read_msh(path: Path) -> tuple[np.ndarray, dict[int, tuple[np.ndarray, np.ndarray]]]:
    """Formato MSH 2.2 de texto: (nodos, {tipo de elemento: (entidad, conectividad desde 0)})."""
    text = path.read_text("ascii", "replace")

    def block(name: str) -> str:
        start = text.index(f"${name}\n") + len(name) + 2
        return text[start : text.index(f"$End{name}", start)]

    raw = np.fromstring(block("Nodes"), sep=" ")
    table = raw[1:].reshape(-1, 4)
    ids = table[:, 0].astype(np.int64)
    index = np.full(ids.max() + 1, -1, np.int64)
    index[ids] = np.arange(len(ids))
    data = np.fromstring(block("Elements"), sep=" ", dtype=np.int64)
    out: dict[int, list[tuple[np.ndarray, np.ndarray]]] = {}
    at = 1
    while at < len(data):
        kind, tags = int(data[at + 1]), int(data[at + 2])
        width = 3 + tags + _COLUMNS[kind]
        rows = data[at : at + (len(data) - at) // width * width].reshape(-1, width)
        same = (rows[:, 1] == kind) & (rows[:, 2] == tags)
        count = len(rows) if same.all() else int(np.argmin(same))
        rows = rows[:count]
        out.setdefault(kind, []).append((rows[:, 2 + tags], index[rows[:, 3 + tags :]]))
        at += count * width
    return table[:, 1:], {k: (np.concatenate([a for a, _ in v]), np.concatenate([b for _, b in v])) for k, v in out.items()}


def _guess(nodes: np.ndarray, tris: np.ndarray) -> float:
    """Tetraedros que saldrán de una superficie ya mallada: los de cada triángulo hacia dentro, más o menos cuatro."""
    volume = abs(float(np.einsum("ij,ij->i", nodes[tris[:, 0]], np.cross(nodes[tris[:, 1]], nodes[tris[:, 2]])).sum()) / 6)
    side = float(np.sqrt(np.median(_tri_measure(nodes, tris)[0]) * 2.3))
    return min(4.0 * len(tris), 4.0 * len(tris) * 0.5 + volume / (0.12 * side**3))


def _tri_measure(p: np.ndarray, t: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """(área, centro) de triángulos planos."""
    a, b, c = p[t[:, 0]], p[t[:, 1]], p[t[:, 2]]
    return np.linalg.norm(np.cross(b - a, c - a), axis=1) / 2, (a + b + c) / 3


def match_faces(geo: Geometry, reference: MeshData, nodes: np.ndarray, entity: np.ndarray, corners: np.ndarray) -> dict[int, int]:
    """A qué cara de la pieza corresponde cada superficie de Gmsh, por área y centro de masas."""
    area, center = _tri_measure(nodes, corners)
    tags = np.unique(entity)
    mine = np.array([[area[entity == t].sum(), *((center * area[:, None])[entity == t].sum(axis=0))] for t in tags])
    ref_area, ref_center = _tri_measure(reference.positions.astype(float), reference.triangles.astype(np.int64))
    want = np.zeros((len(geo.faces), 4))
    for i, (_, start, count) in enumerate(reference.faces):
        rows = slice(start // 3, (start + count) // 3)
        want[i] = [ref_area[rows].sum(), *((ref_center * ref_area[:, None])[rows].sum(axis=0))]
    scale = math.dist(geo.bbox_min, geo.bbox_max)
    where = lambda m: m[:, 1:] / np.maximum(m[:, :1], 1e-12)  # noqa: E731
    cost = np.linalg.norm(where(mine)[:, None] - where(want)[None], axis=2) + np.abs(np.sqrt(mine[:, :1]) - np.sqrt(want[None, :, 0]))
    if len(tags) == len(geo.faces):
        a, b = linear_sum_assignment(cost)
        if cost[a, b].max() < 0.04 * scale:
            return {int(tags[i]): int(j) for i, j in zip(a, b, strict=True)}
    # Gmsh partió o unió alguna cara: manda la cara más cercana a sus triángulos.
    owner = np.zeros(len(ref_center), int)
    for i, (_, start, count) in enumerate(reference.faces):
        owner[start // 3 : (start + count) // 3] = i
    near = owner[cKDTree(ref_center).query(center)[1]]
    return {int(t): int(np.bincount(near[entity == t], weights=area[entity == t]).argmax()) for t in tags}


def _failed(geo: Geometry, log: str) -> A3DError:
    errors = [m.strip() for m in re.findall(r"Error\s*:\s*(.+)", log)]
    if re.search(r"bad.?alloc|out of memory|not enough memory|could not allocate", log, re.IGNORECASE):
        return A3DError("out_of_memory", "Al equipo le faltó memoria para mallar la pieza.", hint="Cierra otros programas y repite, o usa `quality` = draft.")
    return A3DError("mesh_failed", "Gmsh no pudo mallar la pieza.", details={"geometry": geo.id, "log": errors[-5:] or log[-800:]},
                    hint="Suele deberse a caras diminutas, solapadas o abiertas. Prueba otra calidad o repara la pieza en el CAD.")


# --- Piezas de malla: superficie, zonas y Gmsh sobre STL ------------------------------------------


def _signed_volume(nodes: np.ndarray, tris: np.ndarray) -> float:
    """Volumen con signo de una superficie cerrada; se resta un punto medio para no perder precisión lejos del origen."""
    if not len(tris):
        return 0.0
    center = nodes.mean(axis=0)
    a, b, c = (nodes[tris[:, i]] - center for i in range(3))
    return float(np.einsum("ij,ij->i", a, np.cross(b, c)).sum() / 6)


def _mesh_error(code: str, message: str, hint: str, **details: Any) -> A3DError:
    return A3DError(code, message, status=422, hint=hint, details=details or None)


def _without_slivers(nodes: np.ndarray, tris: np.ndarray, owner: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Quita los triángulos sin área que deja un taladro al cortar una piel esculpida. Los de lado nulo desaparecen al juntar sus dos vértices. Uno con los
    tres en línea tapa una arista: se quita dando la vuelta a su lado largo con el vecino, y así la superficie sigue cerrada."""
    keep = (tris[:, 0] != tris[:, 1]) & (tris[:, 1] != tris[:, 2]) & (tris[:, 0] != tris[:, 2])
    tris, owner = tris[keep].copy(), owner[keep].copy()
    for _ in range(12):
        p = nodes[tris]
        side = np.linalg.norm(p[:, [1, 2, 0]] - p, axis=2)
        area = np.linalg.norm(np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0]), axis=1) / 2
        flat = np.flatnonzero(2 * area <= 1e-7 * side.max(axis=1) ** 2)
        if not len(flat):
            break
        at = {(int(t[k]), int(t[(k + 1) % 3])): i for i, t in enumerate(tris) for k in range(3)}
        touched: set[int] = set()
        for i in flat.tolist():
            k = int(side[i].argmax())
            a, b, c = (int(tris[i][(k + j) % 3]) for j in range(3))
            j = at.get((b, a))
            if j is None or i in touched or j in touched or j == i:
                continue
            d = next(int(x) for x in tris[j] if x not in (a, b))
            touched |= {i, j}
            if d == c or (c, d) in at or (d, c) in at:
                continue
            tris[i], tris[j] = (c, a, d), (c, d, b)
            owner[i] = owner[j]
        if not touched:
            break
    return nodes, tris, owner


def _build_surface(geo: Geometry, data: MeshData) -> MeshSurface:
    ids = [str(f.id) for f in geo.faces]
    raw_ranges = list(data.faces)
    if not ids or [str(x[0]) for x in raw_ranges] != ids:
        raise _mesh_error("mesh_zones", f"«{geo.name or geo.id}» no tiene sus zonas de caras completas.",
                          "Vuelve a importar la malla o usa una pieza con superficies exactas (STEP).", zones=len(ids))
    if len(set(ids)) != len(ids):
        repeated = sorted({x for x in ids if ids.count(x) > 1})
        raise _mesh_error("mesh_zones", f"La malla repite el identificador de zona {', '.join(repeated[:5])}.",
                          "Reimporta la pieza para que cada cara tenga un id distinto.", repeated=repeated[:20])
    pos = np.asarray(data.positions, dtype=float)
    tris_raw = data.triangles.astype(np.int64)
    if pos.ndim != 2 or pos.shape[1] != 3 or not np.isfinite(pos).all() or not len(tris_raw):
        raise _mesh_error("mesh_invalid", "La malla no tiene una superficie válida.", "Vuelve a exportarla o impórtala en STEP.")
    if tris_raw.min() < 0 or tris_raw.max() >= len(pos):
        raise _mesh_error("mesh_invalid", "La malla tiene triángulos que apuntan a vértices que no existen.", "Vuelve a exportarla o impórtala en STEP.")
    count = len(tris_raw)
    owner = np.full(count, -1, np.int64)
    for i, (_face_id, start, n) in enumerate(raw_ranges):
        if start < 0 or n <= 0 or start % 3 or n % 3:
            raise _mesh_error("mesh_zones", f"La zona {ids[i]} no tiene triángulos o su rango no es válido.",
                              "Reimporta la malla para recalcular sus caras.", zone=ids[i], start=start, count=n)
        a, b = start // 3, (start + n) // 3
        if b > count or a >= b:
            raise _mesh_error("mesh_zones", f"La zona {ids[i]} se sale de la malla.",
                              "Reimporta la malla para recalcular sus caras.", zone=ids[i], start=start, count=n, triangles=count)
        if (owner[a:b] != -1).any():
            raise _mesh_error("mesh_zones", f"La zona {ids[i]} se solapa con otra zona.",
                              "Reimporta la malla para recalcular sus caras.", zone=ids[i])
        owner[a:b] = i
    if (owner < 0).any():
        raise _mesh_error("mesh_zones", f"La malla tiene {int((owner < 0).sum())} triángulos que no pertenecen a ninguna zona.",
                          "Reimporta la malla para recalcular sus caras.", unassigned=int((owner < 0).sum()))

    span = max(float(np.ptp(pos, axis=0).max()), 1e-9)
    origin = pos.min(axis=0)
    step = max(span * 1e-6, 1e-7)
    keys = np.round((pos - origin) / step).astype(np.int64)
    _, first, inverse = np.unique(keys, axis=0, return_index=True, return_inverse=True)
    nodes = pos[first]
    tris = inverse[tris_raw].reshape(-1, 3).astype(np.int64)
    nodes, tris, owner = _without_slivers(nodes, tris, owner)
    if lost := [ids[i] for i in range(len(ids)) if not (owner == i).any()]:
        raise _mesh_error("mesh_invalid", f"Hay zonas tan finas que no tienen superficie: {', '.join(lost[:5])}.", "Repara la malla en tu programa de origen o impórtala en STEP.")
    volume = _signed_volume(nodes, tris)
    if abs(volume) < 1e-12 * span**3:
        raise _mesh_error("mesh_open", "La malla no encierra un volumen claro.",
                          "Repárala en tu programa de origen, ciérrala o importa la pieza en STEP.")
    if volume < 0:
        tris = tris[:, [0, 2, 1]]
        volume = -volume
    return MeshSurface(nodes, tris, owner, ids, len(ids), volume, span, step, origin)


def _validate_surface(surface: MeshSurface, geo: Geometry, job: JobContext | None = None) -> None:
    """Se niega con malla abierta, con aristas imposibles, que se corta consigo misma o con varios cuerpos."""
    edges = edges_of(surface.tris)
    open_edges = int((edges.count == 1).sum())
    crowded = int((edges.count > 2).sum())
    if open_edges or crowded:
        detail = f"{open_edges} aristas sueltas" if open_edges else f"{crowded} aristas compartidas por más de dos triángulos"
        raise _mesh_error("mesh_open", f"La malla de «{geo.name or geo.id}» no es una superficie cerrada: {detail}.",
                          "Ciérrala o repárala en tu programa de origen, o importa la pieza en STEP.",
                          open_edges=open_edges, crowded=crowded)
    if (edges.balance != 0).any():
        raise _mesh_error("mesh_open", f"La malla de «{geo.name or geo.id}» tiene triángulos orientados al revés y no encierra un volumen claro.",
                          "Repárala en tu programa de origen, o importa la pieza en STEP.", unbalanced=int((edges.balance != 0).sum()))
    if len(surface.tris) <= MAX_CROSS:
        hits, at = crossings(surface.nodes, surface.tris, job.check if job else lambda: None)
        if hits:
            near = f", cerca de X {at[0]:.1f}, Y {at[1]:.1f}, Z {at[2]:.1f}" if at else ""
            raise _mesh_error("mesh_crossing", f"La malla de «{geo.name or geo.id}» se corta a sí misma en {hits} sitios{near}.",
                              "Separa las piezas que se cruzan, repara la malla en tu programa de origen o impórtala en STEP.",
                              crossings=hits, at=at)
    _, labels = groups(len(surface.tris), edges.pairs)
    center = surface.nodes.mean(axis=0)
    a, b, c = (surface.nodes[surface.tris[:, i]] - center for i in range(3))
    signed = np.einsum("ij,ij->i", a, np.cross(b, c)) / 6
    volume = np.bincount(labels, weights=signed, minlength=int(labels.max()) + 1)
    solid_parts = int((volume > 1e-9 * surface.span**3).sum())
    if solid_parts > 1:
        raise _mesh_error("not_one_solid", f"«{geo.name or geo.id}» contiene {solid_parts} cuerpos sueltos.",
                          "Únelos o sepáralos en piezas distintas antes de calcular.", bodies=solid_parts)


def gmsh_needs(tets: float) -> float:
    """GB que pide Gmsh la primera vez, a falta de medidas: lo visto con piezas de 5000 a 60 000 tetraedros, con margen."""
    return 0.12 + 6e-6 * tets


def mesh_surface(geo: Geometry, data: MeshData, job: JobContext | None = None, *, validate: bool = True) -> MeshSurface:
    """Superficie soldada y comprobada de la pieza de malla. Se reutiliza mientras la geometría no cambie."""
    key = (geo.id, tuple(f.id for f in geo.faces), len(data.triangles))
    surface = _SURFACES.get(key)
    if surface is None:
        surface = _build_surface(geo, data)
        _SURFACES[key] = surface
        for old in list(_SURFACES)[:-4]:
            _SURFACES.pop(old, None)
    if validate and not surface.checked:
        _validate_surface(surface, geo, job)
        surface.checked = True
    return surface


def mesh_element_size(surface: MeshSurface, quality: str, limit: int | None = None) -> tuple[float, bool]:
    """(tamaño en mm, se ha agrandado para no pasarse de elementos) usando la superficie real de la malla."""
    parts, across, _, most, _ = QUALITY[quality]
    low, high = surface.nodes.min(axis=0), surface.nodes.max(axis=0)
    diagonal = float(np.linalg.norm(high - low))
    wall = 2 * surface.volume / max(surface.area, 1e-9)
    size = min(diagonal / parts, wall / across)
    smallest = (surface.volume / (0.2 * min(limit or most, most))) ** (1 / 3)
    return (smallest, True) if size < smallest else (size, False)


def thinnest_wall(surface: MeshSurface, job: JobContext | None = None) -> float | None:
    """Espesor, mm, que no alcanza un 3 % de la superficie. No es el mínimo: junto a cualquier canto afilado el mínimo es casi cero y no
    dice nada de las paredes. Se mide una sola vez."""
    from ..print.check import Solid, thickness

    if not surface.measured:
        if job:
            job.check()
        found = np.sort(thickness(Solid(surface.oriented_mesh))[1])
        wall = float(found[int(0.03 * len(found))]) if len(found) else math.inf
        surface.thinnest, surface.measured = wall if math.isfinite(wall) else None, True
        if job:
            job.check()
    return surface.thinnest


def check_mesh_thin(surface: MeshSurface, size: float, quality: str, job: JobContext | None = None) -> None:
    """Rechaza, antes de lanzar Gmsh, una pared más fina que el elemento más pequeño que cabe con esa calidad."""
    thinnest, least = thinnest_wall(surface, job), size / QUALITY[quality][4]
    if thinnest is not None and thinnest < least * (1 - 1e-6):
        raise _mesh_error("mesh_thin", f"La malla tiene una pared de {thinnest:.3g} mm y el elemento más pequeño mide {least:.3g} mm: no cabe.",
                          'Usa una calidad más fina (quality="fine"), engrosa la pared o, si es un defecto de la malla, repárala en tu programa de origen.',
                          thinnest_wall_mm=round(float(thinnest), 4), element_mm=round(float(least), 4))


def write_surface_stl(path: Path, surface: MeshSurface, *, nodes: np.ndarray | None = None, tris: np.ndarray | None = None) -> None:
    """STL binario, en mm, con los triángulos hacia fuera. Gmsh lo lee con Merge."""
    points = surface.nodes if nodes is None else nodes
    faces = surface.tris if tris is None else tris
    corners = points[faces].astype("<f4")
    cross = np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0])
    length = np.linalg.norm(cross, axis=1)
    normals = (cross / np.where(length > 0, length, 1)[:, None]).astype("<f4")
    record = np.zeros(len(faces), dtype=[("normal", "<f4", 3), ("vertices", "<f4", (3, 3)), ("attr", "<u2")])
    record["normal"], record["vertices"] = normals, corners
    with path.open("wb") as handle:
        handle.write(b"Agent3D malla en mm para Gmsh".ljust(80, b" "))
        handle.write(struct.pack("<I", len(faces)))
        record.tofile(handle)


def write_mesh_geo(path: Path, *, size: float, floor: float, algorithm: int = 1, order: int = 2) -> None:
    """El .geo que recibe Gmsh para rellenar de tetraedros un STL cerrado."""
    lines = [
        'Merge "pieza.stl";', "Surface Loop(1) = {1};", "Volume(1) = {1};",
        f"Mesh.MeshSizeMax = {size:.9g};", f"Mesh.MeshSizeMin = {floor:.9g};",
        f"Mesh.ElementOrder = {order};", "Mesh.SecondOrderLinear = 1;", "Mesh.HighOrderOptimize = 0;",
        "Mesh.Optimize = 1;", "Mesh.OptimizeThreshold = 0.35;", f"Mesh.Algorithm3D = {algorithm};",
        "Mesh.RandomSeed = 1;", "Mesh.MshFileVersion = 2.2;", "Mesh.Binary = 0;", "Mesh.SaveAll = 1;", "General.NumThreads = 2;",
    ]
    path.write_text("\n".join(lines) + "\n", "ascii")


def _triangle_keys(points: np.ndarray, origin: np.ndarray, step: float) -> np.ndarray:
    """Clave de cada triángulo independiente del orden de sus vértices, redondeada a `step`."""
    q = np.round((points - origin) / step).astype(np.int64)
    order = np.lexsort((q[..., 2], q[..., 1], q[..., 0]), axis=1)
    return np.take_along_axis(q, order[..., None], axis=1).reshape(-1, 9)


def zone_areas(surface: MeshSurface, nodes: np.ndarray, corners: np.ndarray, zones: np.ndarray) -> np.ndarray:
    """Área de cada zona en los triángulos de borde ya repartidos."""
    area = _tri_measure(nodes, corners)[0]
    return np.bincount(zones, weights=area, minlength=surface.zone_count)


def _inside_triangle(point: np.ndarray, tri: np.ndarray, normal: np.ndarray, tolerance: float) -> bool:
    a, b, c = tri
    v0, v1, v2 = b - a, c - a, point - a
    if abs(float(v2 @ normal)) > tolerance:
        return False
    d00, d01, d11 = float(v0 @ v0), float(v0 @ v1), float(v1 @ v1)
    den = d00 * d11 - d01 * d01
    if den <= 1e-24:
        return False
    d20, d21 = float(v2 @ v0), float(v2 @ v1)
    u = (d11 * d20 - d01 * d21) / den
    v = (d00 * d21 - d01 * d20) / den
    return u >= -1e-5 and v >= -1e-5 and u + v <= 1 + 1e-5


def _match_by_geometry(surface: MeshSurface, nodes: np.ndarray, corners: np.ndarray) -> np.ndarray:
    """Reparte triángulos nuevos (remallados o simplificados) en las zonas de la superficie original."""
    if not len(corners):
        return np.zeros(0, np.int64)
    original = surface.nodes[surface.tris]
    orig_area, orig_cent = _tri_measure(surface.nodes, surface.tris)
    orig_norm = np.cross(original[:, 1] - original[:, 0], original[:, 2] - original[:, 0])
    orig_norm /= np.maximum(np.linalg.norm(orig_norm, axis=1, keepdims=True), 1e-30)
    tree = cKDTree(orig_cent)
    points = nodes[corners]
    _, centroid = _tri_measure(nodes, corners)
    normal = np.cross(points[:, 1] - points[:, 0], points[:, 2] - points[:, 0])
    normal /= np.maximum(np.linalg.norm(normal, axis=1, keepdims=True), 1e-30)
    tolerance = max(surface.span * 1e-3, surface.step * 20)
    k = min(24, len(surface.tris))
    _, near = tree.query(centroid, k=k)
    near = np.asarray(near)
    if k == 1:
        near = near.reshape(-1, 1)
    elif near.ndim == 1:
        near = near.reshape(len(centroid), k)
    zones = np.full(len(corners), -1, np.int64)
    for i in range(len(corners)):
        best, best_distance = -1, math.inf
        inside = -1
        for j in near[i]:
            j = int(j)
            if float(normal[i] @ orig_norm[j]) < 0.2:
                continue
            if _inside_triangle(centroid[i], original[j], orig_norm[j], tolerance):
                distance = float(np.linalg.norm(centroid[i] - orig_cent[j]))
                if distance < best_distance:
                    best_distance, inside = distance, j
        if inside >= 0:
            zones[i] = surface.tri_zone[inside]
            continue
        for j in near[i]:
            j = int(j)
            if float(normal[i] @ orig_norm[j]) < 0.2:
                continue
            distance = float(np.linalg.norm(centroid[i] - orig_cent[j]))
            if distance < best_distance:
                best_distance, best = distance, j
        if best < 0:
            best = int(near[i, 0])
        zones[i] = surface.tri_zone[best]
    return zones


def map_zones(surface: MeshSurface, nodes: np.ndarray, corners: np.ndarray) -> np.ndarray:
    """Zona de cada triángulo de borde de los tetraedros; primero por vértices exactos y si no, por geometría."""
    if not len(corners):
        return np.zeros(0, np.int64)
    points = nodes[corners]
    original = _triangle_keys(surface.nodes[surface.tris], surface.origin, surface.step)
    width = original.shape[1] * 8
    raw = np.ascontiguousarray(original).tobytes()
    where = {raw[i * width : (i + 1) * width]: i for i in range(len(original))}
    boundary = _triangle_keys(points, surface.origin, surface.step)
    braw = np.ascontiguousarray(boundary).tobytes()
    zones = np.full(len(corners), -1, np.int64)
    missing = []
    for i in range(len(corners)):
        hit = where.get(braw[i * width : (i + 1) * width])
        if hit is None:
            missing.append(i)
        else:
            zones[i] = surface.tri_zone[hit]
    if missing:
        zones[missing] = _match_by_geometry(surface, nodes, corners[missing])
    return zones


def fit_surface(surface: MeshSurface, edge: float, most: float) -> MeshSurface | None:
    """La misma superficie con triángulos del tamaño del cálculo: Gmsh los toma tal como llegan, así que los de un STL sencillo son demasiado
    largos (una viga de 12 triángulos sale un 28 % más rígida) y los de una figura esculpida, demasiados. Primero quita los que sobran, sin
    apartarse más de lo justo, y luego parte los lados que pasan de `edge`. Cada zona conserva los suyos.
    None si no cabe en `most` elementos."""
    from manifold3d import Manifold, Mesh64

    count = surface.zone_count
    order = np.argsort(surface.tri_zone, kind="stable")
    ends = np.concatenate([[0], np.cumsum(np.bincount(surface.tri_zone, minlength=count))]) * 3
    base = Manifold.reserve_ids(count)
    solid = Manifold(Mesh64(vert_properties=np.ascontiguousarray(surface.nodes, np.float64), tri_verts=np.ascontiguousarray(surface.tris[order], np.uint64),
                            run_index=ends.astype(np.uint64), run_original_id=np.arange(base, base + count, dtype=np.uint32)))
    if solid.is_empty() or solid.volume() <= 0:
        return None
    want = surface.zone_areas
    for part, steps in itertools.product((1e-4, 3e-4, 1e-3, 1.25e-3, 1.5e-3, 1.75e-3, 2e-3, 2.5e-3, 3e-3, 4e-3, 6e-3), (1, 4)):
        slack = surface.span * part
        if surface.thinnest is not None and slack > surface.thinnest / 8:
            return None
        made = solid
        for k in range(1, steps + 1):
            made = made.simplify(slack * k / steps)
        made = made.refine_to_length(edge)
        if made.num_tri() * TETS_PER_TRIANGLE > most:
            continue
        mesh = made.to_mesh64()
        nodes = np.asarray(mesh.vert_properties, float)[:, :3].astype(np.float32).astype(np.float64)
        tris = np.asarray(mesh.tri_verts, np.int64)
        starts = np.asarray(mesh.run_index, np.int64) // 3
        zones = np.repeat(np.asarray(mesh.run_original_id, np.int64) - base, np.diff(starts))
        if len(mesh.merge_from_vert):  # Un vértice entre dos zonas puede venir dos veces
            same = np.arange(len(nodes))
            same[np.asarray(mesh.merge_from_vert, np.int64)] = np.asarray(mesh.merge_to_vert, np.int64)
            tris = same[tris]
        used, tris = np.unique(tris, return_inverse=True)
        nodes, tris = nodes[used], tris.reshape(-1, 3)
        got = np.bincount(zones, weights=_tri_measure(nodes, tris)[0], minlength=count)
        volume = _signed_volume(nodes, tris)
        if (got <= 0).any() or (np.abs(got - want) > 0.03 * want + 6 * slack * np.sqrt(want)).any() or abs(volume - surface.volume) > 0.02 * surface.volume:
            continue
        if crossings(nodes, tris, lambda: None)[0]:
            continue  # Al quitar triángulos dos se han cruzado: pasa a veces, y con otro margen no
        span = max(float(np.ptp(nodes, axis=0).max()), 1e-9)
        fewer = part > 1e-4 and len(surface.tris) > len(tris)
        return MeshSurface(nodes, tris, zones, list(surface.face_ids), count, volume, span, max(span * 1e-6, 1e-7), nodes.min(axis=0),
                           simplified_from=len(surface.tris) if fewer else 0, checked=True, edge=edge)
    return None


def elevate_linear(nodes: np.ndarray, tets: np.ndarray, tris: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Convierte tetraedros y triángulos lineales en los de segundo orden rectos, en el orden de CalculiX."""
    tet_edges = tets[:, _EDGES].reshape(-1, 2)
    tri_edges = np.stack([tris[:, [0, 1]], tris[:, [1, 2]], tris[:, [2, 0]]], axis=1).reshape(-1, 2)
    every = np.vstack([tet_edges, tri_edges])
    unique, inverse = np.unique(np.sort(every, axis=1), axis=0, return_inverse=True)
    new_nodes = np.vstack([nodes, (nodes[unique[:, 0]] + nodes[unique[:, 1]]) / 2])
    start = len(nodes)
    tet_part = inverse[: len(tet_edges)].reshape(len(tets), 6) + start
    tri_part = inverse[len(tet_edges) :].reshape(len(tris), 3) + start
    return new_nodes, np.hstack([tets, tet_part]), np.hstack([tris, tri_part])


def tet_jacobians(nodes: np.ndarray, tets: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """(volumen seis veces el real, menor jacobiano relativo) de cada tetraedro."""
    x = nodes[tets]
    straight = np.einsum("ij,ij->i", np.cross(x[:, 1] - x[:, 0], x[:, 2] - x[:, 0]), x[:, 3] - x[:, 0])
    worst = np.full(len(tets), np.inf)
    big, small = _G
    for p in ((small, small, small), (big, small, small), (small, big, small), (small, small, big)):
        jac = np.linalg.det(np.einsum("na,mnb->mab", shape_gradients(*p), x))
        worst = np.minimum(worst, jac / np.maximum(np.abs(straight), 1e-30))
    return straight, worst


def _failed_mesh(geo: Geometry, log: str) -> A3DError:
    errors = [m.strip() for m in re.findall(r"Error\s*:\s*(.+)", log)]
    return A3DError("mesh_failed", "Gmsh no pudo rellenar de tetraedros la malla de la pieza.",
                    hint="Prueba otra calidad, repara o simplifica la malla en tu programa de origen, o impórtala en STEP.",
                    details={"geometry": geo.id, "log": errors[-5:] or log[-800:]})


def tetrahedralize_mesh(gmsh: Path, store: GeometryStore, geo: Geometry, quality: str, work: Path, job: JobContext, *,
                        size: float | None = None, refine: list[Refine] | None = None, limit: int | None = None) -> TetMesh:
    """Rellena de tetraedros la superficie cerrada de una pieza de malla y reparte sus zonas."""
    data = store.mesh(geo.id, "fine")
    surface = mesh_surface(geo, data, job, validate=True)
    if size is None:
        size = mesh_element_size(surface, quality, limit)[0]
    most = limit or QUALITY["fine" if refine else quality][3]
    edge = max(size / 2, min(r.size for r in refine)) if refine else size
    wall = thinnest_wall(surface, job)
    if wall is not None:
        edge = min(edge, 1.5 * wall)
    floor = size / QUALITY[quality][4]
    out, room = work / "pieza.msh", float(most)
    attempts, last_log, fitted, too_many = 0, "", False, False
    failed: tuple[int, float, float] | None = None  # (tetraedros malos, peor jacobiano, error de volumen) del mejor intento
    for factor in (1.0, 0.8, 1.4, 2.0, 2.8):
        if factor == 0.8 and (too_many or not fitted):
            continue  # No cabía: más fino tampoco cabe
        if factor > 1 and fitted and not too_many:
            break
        job.check()
        model = fit_surface(surface, edge * factor, room)
        if model is None:
            continue
        fitted, too_many = True, False
        write_surface_stl(work / "pieza.stl", model)
        for algorithm in (1, 10):
            attempts += 1
            job.check()
            job.progress(0.1, f"Rellenando la malla (intento {attempts})")
            out.unlink(missing_ok=True)
            write_mesh_geo(work / "pieza.geo", size=max(size, edge * factor), floor=min(floor, edge * factor), algorithm=algorithm)
            with memory.room(gmsh_needs(most), job, kind="gmsh"):
                code, last_log = job.run_process([str(gmsh), "pieza.geo", "-3", "-format", "msh22", "-o", out.name, "-v", "4", "-nopopup"],
                                                 cwd=work, env={"GMSH_HOME": str(work)}, timeout=900)
            if code or not out.is_file():
                continue
            nodes, blocks = read_msh(out)
            if 11 in blocks and 9 in blocks:
                tets, tris = blocks[11][1][:, [0, 1, 2, 3, 4, 5, 6, 7, 9, 8]], blocks[9][1]
            elif 4 in blocks and 2 in blocks:
                nodes, tets, tris = elevate_linear(nodes, blocks[4][1], blocks[2][1])
            else:
                continue
            if len(tets) > 1.3 * most:  # CalculiX no cabría en memoria
                too_many, room = True, room * 0.9 * most / len(tets)
                break
            corners = tris[:, :3]
            zones = map_zones(model, nodes, corners)
            want = model.zone_areas
            if (np.abs(zone_areas(model, nodes, corners, zones) - want) > 0.01 * want).any():
                continue
            straight, worst = tet_jacobians(nodes, tets)
            bad = int(((straight <= 0) | (worst <= 1e-4)).sum()) if np.isfinite(worst).all() else len(tets)
            off = abs(float(straight.sum() / 6) - model.volume) / model.volume
            if bad or off > 0.02:
                here = (bad, float(np.nan_to_num(worst).min()), off)
                failed = here if failed is None else min(failed, here, key=lambda x: (x[0], x[2]))
                continue
            used = np.unique(tets)
            mapping = np.full(len(nodes), -1, np.int64)
            mapping[used] = np.arange(len(used))
            mesh = TetMesh(nodes[used], mapping[tets], mapping[tris], zones, edge * factor, floor, factor > 1, bad_tets=0,
                           worst_jacobian=float(worst.min()), attempts=attempts, algorithm=algorithm, simplified=model.simplified_from > 0,
                           surface_triangles=len(model.tris))
            _outward(mesh)
            return mesh
    if failed is not None:
        bad, least, off = failed
        name = geo.name or geo.id
        message = (f"El relleno de «{name}» salió con {bad} tetraedros deformes tras {attempts} intentos." if bad
                   else f"El relleno de «{name}» no reproduce su volumen ({100 * off:.1f} % de diferencia) tras {attempts} intentos.")
        raise _mesh_error("mesh_quality", message, "Prueba otra calidad, o repara o simplifica la malla en tu programa de origen.",
                          bad_tets=bad, worst_jacobian=round(least, 6), volume_error_percent=round(100 * off, 2), attempts=attempts)
    if not fitted or too_many:
        narrow = f" Su pared más fina mide {wall:.3g} mm y obliga a elementos muy pequeños." if wall is not None and 1.5 * wall < size else ""
        raise _mesh_error("mesh_too_big", f"«{geo.name or geo.id}» necesita más elementos de los {most} que caben con esta calidad.{narrow}",
                          'Prueba con quality="fine", engrosa lo fino o quítale detalle a la pieza.', limit=most)
    raise _failed_mesh(geo, last_log)


def tetrahedralize(gmsh: Path, store: GeometryStore, geo: Geometry, quality: str, work: Path, job: JobContext, *,
                   size: float | None = None, refine: list[Refine] | None = None, limit: int | None = None) -> TetMesh:
    """Malla la pieza. Si el primer método falla prueba otro antes de rendirse."""
    if geo.source == "mesh":
        return tetrahedralize_mesh(gmsh, store, geo, quality, work, job, size=size, refine=refine, limit=limit)
    shape: Shape = store.shape(geo.id)
    solids = shape.solids()
    if len(solids) != 1:
        raise A3DError("not_one_solid", "La pieza no es un único sólido cerrado." if not solids else f"La pieza contiene {len(solids)} sólidos sueltos.",
                       hint="El cálculo necesita un solo sólido. Une sus cuerpos en el CAD o sepáralos en piezas.", details={"solids": len(solids)})
    size = size or element_size(geo, quality)[0]
    if not (work / "pieza.step").is_file():
        wrapped = shape.wrapped
        body = Compound(wrapped) if wrapped.ShapeType().name == "TopAbs_COMPOUND" else Shape.cast(wrapped)
        with _writing:
            written = export_step(body, str(work / "pieza.step"))
        if not written:
            raise A3DError("step_write_failed", "OpenCascade no pudo escribir la geometría.", status=500)
    local = bool(refine) and all(r.local for r in refine)
    if local:
        refine = [*refine, *_round_faces(store, geo, size, quality)]
    if refine:
        _size_field(geo, size, refine, work / "tamanos.txt")
    out = work / "pieza.msh"
    log = ""
    limit = min(limit or QUALITY[quality][3], QUALITY[quality][3]) if not refine else QUALITY["fine"][3]
    floor = min([size / QUALITY[quality][4], *(r.size * (0.9 if local else 0.5) for r in refine or [])])
    wanted = floor

    def run(dimension: int) -> tuple[int, str]:
        out.unlink(missing_ok=True)
        with memory.room(gmsh_needs(limit), job, kind=f"gmsh {dimension}"):
            return job.run_process([str(gmsh), "pieza.geo", f"-{dimension}", "-format", "msh22", "-o", out.name, "-v", "4", "-nopopup"], cwd=work,
                                   env={"GMSH_HOME": str(work)}, timeout=900)

    # Un redondeo diminuto puede pedir millones de elementos. La superficie se malla en un momento y avisa a tiempo.
    for _ in range(6):
        write_geo(work / "pieza.geo", size=size, floor=floor, quality=quality, field=bool(refine), curves=not local, order=1)
        code, log = run(2)
        if code or not out.is_file():
            break
        nodes, blocks = read_msh(out)
        guess = _guess(nodes, blocks[2][1]) if 2 in blocks else 0
        if guess <= limit * 1.2:
            break
        floor *= max(math.sqrt(guess / limit), 1.25)
    # Segundo orden con lados curvos; si algún tetraedro queda del revés, los lados se dejan rectos.
    # Optimizar los lados curvos es lo más lento de todo (20 s de 23 en una pieza mediana) y casi nunca hace falta: solo si sale mala.
    for algorithm, straight, smooth, least in ((1, False, False, 0.1), (1, False, True, 0.0), (1, True, True, 0.0), (10, True, True, 0.0)):
        write_geo(work / "pieza.geo", size=size, floor=floor, quality=quality, field=bool(refine), curves=not local, algorithm=algorithm, smooth=smooth)
        if straight:
            with (work / "pieza.geo").open("a", encoding="ascii") as f:
                f.write("Mesh.SecondOrderLinear = 1;\n")
        code, log = run(3)
        if code or not out.is_file():
            continue
        nodes, blocks = read_msh(out)
        if 11 not in blocks or 9 not in blocks:
            continue
        tets = blocks[11][1]
        # Los dos últimos nodos intermedios van al revés en Gmsh y en CalculiX.
        tets = tets[:, [0, 1, 2, 3, 4, 5, 6, 7, 9, 8]]
        if straight or min_jacobian(nodes, tets) > least:
            break
        if not smooth and (better := _straighten(nodes, tets, least)) is not None:
            nodes = better
            break
    else:
        raise _failed(geo, log)
    entity, tris = blocks[9]
    names = match_faces(geo, store.mesh(geo.id, "fine"), nodes, entity, tris[:, :3])
    used = np.unique(tets)
    index = np.full(len(nodes), -1, np.int64)
    index[used] = np.arange(len(used))
    mesh = TetMesh(nodes[used], index[tets], index[tris], np.array([names[int(e)] for e in entity]), size, floor, floor > wanted * 1.01)
    _outward(mesh)
    return mesh


def _outward(mesh: TetMesh) -> None:
    """Orienta los triángulos de la superficie hacia fuera del tetraedro que los contiene."""
    faces = mesh.tets[:, [[0, 2, 1], [0, 1, 3], [1, 2, 3], [0, 3, 2]]].reshape(-1, 3)
    opposite = mesh.tets[:, [3, 2, 0, 1]].reshape(-1)
    order = {tuple(k): i for i, k in enumerate(np.sort(mesh.tris[:, :3], axis=1).tolist())}
    keys = np.sort(faces, axis=1)
    base = len(mesh.nodes)
    code = lambda k: (k[:, 0] * base + k[:, 1]) * base + k[:, 2]  # noqa: E731
    wanted = np.array(list(order), dtype=np.int64).reshape(-1, 3)
    codes = code(keys)
    sort = np.argsort(codes)
    at = np.searchsorted(codes[sort], code(wanted))
    inner = np.zeros(len(mesh.tris), np.int64)
    inner[np.fromiter(order.values(), np.int64, len(order))] = opposite[sort[np.minimum(at, len(sort) - 1)]]
    a, b, c = (mesh.nodes[mesh.tris[:, i]] for i in range(3))
    flip = np.einsum("ij,ij->i", np.cross(b - a, c - a), mesh.nodes[inner] - a) > 0
    mesh.tris[flip] = mesh.tris[flip][:, [0, 2, 1, 5, 4, 3]]


# Puntos de Gauss de C3D10 y derivadas de las funciones de forma, en el orden de CalculiX.
_G = 0.5854101966249685, 0.1381966011250105


def shape_gradients(r: float, s: float, t: float) -> np.ndarray:
    a = 1 - r - s - t
    return np.array([
        [1 - 4 * a] * 3, [4 * r - 1, 0, 0], [0, 4 * s - 1, 0], [0, 0, 4 * t - 1],
        [4 * (a - r), -4 * r, -4 * r], [4 * s, 4 * r, 0], [-4 * s, 4 * (a - s), -4 * s],
        [-4 * t, -4 * t, 4 * (a - t)], [4 * t, 0, 4 * r], [0, 4 * t, 4 * s]])


def min_jacobian(nodes: np.ndarray, tets: np.ndarray) -> float:
    """El menor volumen relativo en los puntos de cálculo; negativo si un tetraedro está del revés."""
    return float(_jacobians(nodes, tets).min())


def _jacobians(nodes: np.ndarray, tets: np.ndarray) -> np.ndarray:
    """El menor de cada tetraedro."""
    worst = np.full(len(tets), math.inf)
    x = nodes[tets]
    straight = np.einsum("ij,ij->i", np.cross(x[:, 1] - x[:, 0], x[:, 2] - x[:, 0]), x[:, 3] - x[:, 0])
    big, small = _G
    for p in ((small, small, small), (big, small, small), (small, big, small), (small, small, big)):
        jac = np.linalg.det(np.einsum("na,mnb->mab", shape_gradients(*p), x))
        worst = np.minimum(worst, jac / np.maximum(np.abs(straight), 1e-30))
    return worst


def _straighten(nodes: np.ndarray, tets: np.ndarray, least: float) -> np.ndarray | None:
    """Endereza los lados solo de los tetraedros que el lado curvo dejó torcidos, y de los vecinos que eso tuerza. Alisar la pieza entera
    con Gmsh por un puñado de ellos tarda minutos. None si no basta o son demasiados."""
    nodes = nodes.copy()
    for _ in range(8):
        bad = _jacobians(nodes, tets) <= least
        if not bad.any():
            return nodes
        if bad.mean() > 0.05:
            return None
        ends = tets[bad][:, _EDGES]
        nodes[tets[bad][:, 4:]] = (nodes[ends[:, :, 0]] + nodes[ends[:, :, 1]]) / 2
    return None


def surface_quadrature(nodes: np.ndarray, tris: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Integración sobre triángulos de seis nodos: (N[q,6], puntos[k,q,3], normal·dA[k,q,3], peso ya incluido, ids).

    Devuelve funciones de forma, posición, vector normal por área y área de cada punto.
    """
    a, b = 0.445948490915965, 0.091576213509771
    wa, wb = 0.223381589678011 / 2, 0.109951743655322 / 2
    pts = [(a, a, wa), (1 - 2 * a, a, wa), (a, 1 - 2 * a, wa), (b, b, wb), (1 - 2 * b, b, wb), (b, 1 - 2 * b, wb)]
    n, dr, ds, w = [], [], [], []
    for r, s, weight in pts:
        q = 1 - r - s
        n.append([q * (2 * q - 1), r * (2 * r - 1), s * (2 * s - 1), 4 * q * r, 4 * r * s, 4 * s * q])
        dr.append([1 - 4 * q, 4 * r - 1, 0, 4 * (q - r), 4 * s, -4 * s])
        ds.append([1 - 4 * q, 0, 4 * s - 1, -4 * r, 4 * r, 4 * (q - s)])
        w.append(weight)
    shape, x = np.array(n), nodes[tris]
    normal = np.cross(np.einsum("qn,knd->kqd", np.array(dr), x), np.einsum("qn,knd->kqd", np.array(ds), x)) * np.array(w)[None, :, None]
    return shape, np.einsum("qn,knd->kqd", shape, x), normal, np.linalg.norm(normal, axis=2)


def nodal(shape: np.ndarray, density: np.ndarray, tris: np.ndarray, count: int) -> np.ndarray:
    """Fuerzas en los nodos equivalentes a una fuerza repartida: density[k, q, 3] ya multiplicada por el área."""
    out = np.zeros((count, 3))
    np.add.at(out, tris, np.einsum("qn,kqd->knd", shape, density))
    return out


def summary(mesh: TetMesh) -> dict[str, Any]:
    out: dict[str, Any] = {"nodes": len(mesh.nodes), "elements": len(mesh.tets), "size_mm": round(mesh.size, 3), "smallest_mm": round(mesh.floor, 3)}
    if mesh.bad_tets is not None:
        out.update({"bad_tets": mesh.bad_tets, "worst_jacobian": round(float(mesh.worst_jacobian or 0.0), 4),
                    "attempts": mesh.attempts, "algorithm": mesh.algorithm, "simplified": mesh.simplified, "surface_triangles": mesh.surface_triangles})
    return out


def volume_forces(nodes: np.ndarray, tets: np.ndarray, per_mm3: np.ndarray) -> tuple[np.ndarray, float]:
    """Fuerzas en los nodos de una fuerza por volumen constante (N/mm³), y el volumen de la malla."""
    big, small = _G
    x, out, volume = nodes[tets], np.zeros((len(nodes), 3)), 0.0
    for r, s, t in ((small, small, small), (big, small, small), (small, big, small), (small, small, big)):
        q = 1 - r - s - t
        shape = np.array([q * (2 * q - 1), r * (2 * r - 1), s * (2 * s - 1), t * (2 * t - 1), 4 * q * r, 4 * r * s, 4 * s * q, 4 * q * t, 4 * r * t, 4 * s * t])
        dv = np.abs(np.linalg.det(np.einsum("na,mnb->mab", shape_gradients(r, s, t), x))) / 24
        volume += float(dv.sum())
        np.add.at(out, tets, dv[:, None, None] * shape[None, :, None] * per_mm3[None, None, :])
    return out, volume
