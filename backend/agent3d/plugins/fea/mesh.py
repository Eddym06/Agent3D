"""Malla de tetraedros de segundo orden con Gmsh, como proceso externo: STEP y .geo de ida, .msh de vuelta."""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
from build123d import Compound, Shape, export_step
from scipy.optimize import linear_sum_assignment
from scipy.spatial import cKDTree

from ...core.errors import A3DError
from ...core.geometry import GeometryStore, MeshData
from ...core.jobs import JobContext
from ...core.models import Geometry

# Por calidad: divisiones de la diagonal, elementos por espesor medio, elementos por vuelta en curvas, límite de elementos
# y cuánto menor que el tamaño general puede ser un elemento en un detalle.
# El límite es por memoria: con 47 000 elementos CalculiX usa 2,6 GB.
QUALITY = {"draft": (14, 0.6, 10, 12_000, 5), "normal": (22, 1.1, 16, 40_000, 9), "fine": (34, 1.8, 24, 75_000, 14)}
_COLUMNS = {15: 1, 1: 2, 2: 3, 4: 4, 8: 3, 9: 6, 11: 10}


@dataclass
class TetMesh:
    nodes: np.ndarray  # (n, 3) mm, coordenadas locales de la pieza
    tets: np.ndarray  # (m, 10) en el orden de CalculiX
    tris: np.ndarray  # (k, 6) de la superficie, con la normal hacia fuera
    tri_face: np.ndarray  # (k,) posición de la cara en Geometry.faces
    size: float  # tamaño de elemento pedido, mm
    floor: float = 0.0  # el menor elemento permitido, mm
    coarsened: bool = False  # Los detalles se han dejado más gruesos para no pasarse de elementos

    def face_tris(self, index: int) -> np.ndarray:
        return self.tris[self.tri_face == index]


@dataclass(frozen=True)
class Refine:
    """Bajar el tamaño de elemento alrededor de unos puntos."""

    points: np.ndarray
    size: float
    radius: float


def element_size(geo: Geometry, quality: str, limit: int | None = None) -> tuple[float, bool]:
    """(tamaño en mm, se ha agrandado para no pasarse de elementos)."""
    parts, across, _, most, _ = QUALITY[quality]
    diagonal = math.dist(geo.bbox_min, geo.bbox_max)
    wall = 2 * geo.volume / max(geo.area, 1e-9)  # Espesor medio: exacto en una chapa, menor que el diámetro en un taco.
    size = min(diagonal / parts, wall / across)
    smallest = (geo.volume / (0.2 * min(limit or most, most))) ** (1 / 3)
    return (smallest, True) if size < smallest else (size, False)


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


def write_geo(path: Path, *, size: float, floor: float, quality: str, field: bool, order: int = 2, algorithm: int = 1, smooth: bool = False) -> None:
    turn = QUALITY[quality][2]
    lines = [
        'SetFactory("OpenCASCADE");', 'Geometry.OCCTargetUnit = "MM";', 'Merge "pieza.step";',
        f"Mesh.MeshSizeMax = {size:.9g};", f"Mesh.MeshSizeMin = {floor:.9g};", f"Mesh.MeshSizeFromCurvature = {turn};",
        "Mesh.MeshSizeExtendFromBoundary = 1;", f"Mesh.ElementOrder = {order};", f"Mesh.HighOrderOptimize = {2 if smooth else 0};", "Mesh.Optimize = 1;",
        "Mesh.OptimizeThreshold = 0.35;", f"Mesh.Algorithm3D = {algorithm};", "Mesh.RandomSeed = 1;", "Mesh.MshFileVersion = 2.2;",
        "Mesh.Binary = 0;", "Mesh.SaveAll = 1;", "General.NumThreads = 2;",
    ]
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
    return A3DError("mesh_failed", "Gmsh no pudo mallar la pieza.", details={"geometry": geo.id, "log": errors[-5:] or log[-800:]},
                    hint="Suele deberse a caras diminutas, solapadas o abiertas. Prueba otra calidad o repara la pieza en el CAD.")


def tetrahedralize(gmsh: Path, store: GeometryStore, geo: Geometry, quality: str, work: Path, job: JobContext, *,
                   size: float | None = None, refine: list[Refine] | None = None, limit: int | None = None) -> TetMesh:
    """Malla la pieza. Si el primer método falla prueba otro antes de rendirse."""
    shape: Shape = store.shape(geo.id)
    solids = shape.solids()
    if len(solids) != 1:
        raise A3DError("not_one_solid", "La pieza no es un único sólido cerrado." if not solids else f"La pieza contiene {len(solids)} sólidos sueltos.",
                       hint="El cálculo necesita un solo sólido. Une sus cuerpos en el CAD o sepáralos en piezas.", details={"solids": len(solids)})
    size = size or element_size(geo, quality)[0]
    if not (work / "pieza.step").is_file():
        wrapped = shape.wrapped
        body = Compound(wrapped) if wrapped.ShapeType().name == "TopAbs_COMPOUND" else Shape.cast(wrapped)
        if not export_step(body, str(work / "pieza.step")):
            raise A3DError("step_write_failed", "OpenCascade no pudo escribir la geometría.", status=500)
    if refine:
        _size_field(geo, size, refine, work / "tamanos.txt")
    out = work / "pieza.msh"
    log = ""
    limit = min(limit or QUALITY[quality][3], QUALITY[quality][3]) if not refine else QUALITY["fine"][3]
    floor = min([size / QUALITY[quality][4], *(r.size * 0.5 for r in refine or [])])
    wanted = floor

    def run(dimension: int) -> tuple[int, str]:
        out.unlink(missing_ok=True)
        return job.run_process([str(gmsh), "pieza.geo", f"-{dimension}", "-format", "msh22", "-o", out.name, "-v", "4", "-nopopup"], cwd=work,
                               env={"GMSH_HOME": str(work)}, timeout=900)

    # Un redondeo diminuto puede pedir millones de elementos. La superficie se malla en un momento y avisa a tiempo.
    for _ in range(6):
        write_geo(work / "pieza.geo", size=size, floor=floor, quality=quality, field=bool(refine), order=1)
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
        write_geo(work / "pieza.geo", size=size, floor=floor, quality=quality, field=bool(refine), algorithm=algorithm, smooth=smooth)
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
    worst = math.inf
    x = nodes[tets]
    straight = np.einsum("ij,ij->i", np.cross(x[:, 1] - x[:, 0], x[:, 2] - x[:, 0]), x[:, 3] - x[:, 0])
    big, small = _G
    for p in ((small, small, small), (big, small, small), (small, big, small), (small, small, big)):
        jac = np.linalg.det(np.einsum("na,mnb->mab", shape_gradients(*p), x))
        worst = min(worst, float((jac / np.maximum(np.abs(straight), 1e-30)).min()))
    return worst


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
    return {"nodes": len(mesh.nodes), "elements": len(mesh.tets), "size_mm": round(mesh.size, 3), "smallest_mm": round(mesh.floor, 3)}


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
