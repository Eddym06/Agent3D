"""Varias piezas que se tocan, resueltas juntas: contacto de superficie con superficie, roce y apriete. Lo calcula CalculiX.

Cada pieza lleva unos muelles muy blandos a tierra para que el cálculo arranque aunque solo la sujete el contacto.
Si al final cargan algo apreciable, la pieza no está sujeta: se escapa o resbala, y se dice. Unidades: mm, N, MPa, coordenadas del mundo."""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
from scipy.spatial import cKDTree

from ...core import memory
from ...core.errors import A3DError
from ...core.jobs import JobContext
from . import mesh as msh
from . import solver

WEAK = 1e-5  # Rigidez de los muelles de arranque, en veces módulo × tamaño
STIFF = 5.0  # Rigidez del contacto por mm², en veces módulo / tamaño de elemento: cuánto se clavan una en otra sin que se note
CLOSE = 0.3  # mm: caras más cerca que esto se tocan
_FACES = np.array([(0, 1, 2), (0, 3, 1), (1, 3, 2), (2, 3, 0)])  # Caras del tetraedro, en el orden de CalculiX


@dataclass
class Body:
    id: str
    name: str
    mesh: msh.TetMesh
    nodes: np.ndarray  # (n, 3) del mundo
    young: float
    poisson: float
    constraints: dict[int, np.ndarray]
    clamp: np.ndarray  # (n, 3) N, lo que aprietan los tornillos: entra primero y se queda
    forces: np.ndarray  # (n, 3) N, lo demás
    normals: np.ndarray = field(init=False)
    centers: np.ndarray = field(init=False)

    def __post_init__(self) -> None:
        a, b, c = (self.nodes[self.mesh.tris[:, i]] for i in range(3))
        n = np.cross(b - a, c - a)
        self.normals = n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-30)
        self.centers = (a + b + c) / 3

    @property
    def extent(self) -> float:
        return float(np.linalg.norm(np.ptp(self.nodes, axis=0)))


@dataclass
class Touch:
    a: int  # la de malla más fina, que manda en el contacto
    b: int
    tris_a: np.ndarray
    tris_b: np.ndarray
    gap: float  # mm, el menor
    normal: float = 0.0  # N que las aprieta
    push: np.ndarray = field(default_factory=lambda: np.zeros(3))  # lo mismo, con su dirección tras doblarse
    shear: float = 0.0  # N que las quiere deslizar
    area: float = 0.0  # mm² en contacto de verdad
    pressure: float = 0.0  # MPa, la mayor


@dataclass
class Found:
    frames: list[solver.Frame]  # uno por pieza
    loose: list[float]  # N que se llevan los muelles de cada pieza
    touches: list[Touch]
    reached: float  # fracción de la carga equilibrada
    log: str


def _near(a: Body, b: Body, reach: float) -> tuple[np.ndarray, float]:
    """Triángulos de `a` que miran de cerca a `b`, y la distancia menor."""
    low, high = b.nodes.min(0) - reach, b.nodes.max(0) + reach
    mine = np.flatnonzero(((a.centers > low) & (a.centers < high)).all(1))
    if not len(mine):
        return mine, np.inf
    # Puntos repartidos por los triángulos de `b`: así una cara grande con pocos nodos no parece lejana.
    corner = b.nodes[b.mesh.tris[:, :3]]
    weights = np.array([(1 / 3, 1 / 3, 1 / 3), (0.6, 0.2, 0.2), (0.2, 0.6, 0.2), (0.2, 0.2, 0.6), (1, 0, 0), (0, 1, 0), (0, 0, 1)])
    points = np.einsum("wk,tkd->twd", weights, corner)
    tree, owner = cKDTree(points.reshape(-1, 3)), np.repeat(np.arange(len(corner)), len(weights))
    far, i = tree.query(a.centers[mine], 6, distance_upper_bound=reach + 1.5 * b.mesh.size)
    ok = np.isfinite(far)
    t = owner[np.where(ok, i, 0)]
    facing = np.einsum("ij,ikj->ik", a.normals[mine], b.normals[t]) < -0.5
    # Distancia al plano del triángulo de enfrente, no a sus esquinas.
    flat = np.abs(np.einsum("ikj,ikj->ik", a.centers[mine][:, None] - b.centers[t], b.normals[t]))
    hit = ok & facing & (flat < reach)
    return mine[hit.any(1)], float(flat[hit].min()) if hit.any() else np.inf


def touching(bodies: list[Body]) -> list[Touch]:
    out = []
    for i in range(len(bodies)):
        for j in range(i + 1, len(bodies)):
            a, b = (i, j) if bodies[i].mesh.size <= bodies[j].mesh.size else (j, i)
            fine, coarse = bodies[a], bodies[b]
            _, gap = _near(fine, coarse, CLOSE)
            if gap >= CLOSE:
                continue
            # Alrededor de donde se tocan se deja sitio para que el contacto crezca.
            reach = max(CLOSE, 0.5 * fine.mesh.size)
            out.append(Touch(a, b, _near(fine, coarse, reach)[0], _near(coarse, fine, reach)[0], gap))
    return [t for t in out if len(t.tris_a) and len(t.tris_b)]


def _sides(body: Body, tris: np.ndarray) -> list[tuple[int, int]]:
    """(elemento, cara) de cada triángulo del borde."""
    tets = body.mesh.tets
    keys = np.sort(tets[:, _FACES], axis=2).reshape(-1, 3)
    n = len(body.nodes) + 1
    code = keys[:, 0] * n * n + keys[:, 1] * n + keys[:, 2]
    order = np.argsort(code)
    want = np.sort(body.mesh.tris[tris, :3], axis=1)
    at = order[np.searchsorted(code[order], want[:, 0] * n * n + want[:, 1] * n + want[:, 2])]
    return [(int(k // 4), int(k % 4) + 1) for k in at]


def write(bodies: list[Body], touches: list[Touch], friction: float, path: Path, steps: list[list[np.ndarray]]) -> tuple[np.ndarray, list[float]]:
    """Escribe el caso. Devuelve dónde empieza cada pieza en la numeración y la rigidez de sus muelles."""
    first = np.cumsum([0, *(len(b.nodes) for b in bodies)])
    start = np.cumsum([0, *(len(b.mesh.tets) for b in bodies)])
    out = ["*NODE, NSET=TODOS"]
    out += [f"{i},{x:.9g},{y:.9g},{z:.9g}" for i, (x, y, z) in enumerate(np.vstack([b.nodes for b in bodies]).tolist(), 1)]
    held: dict[int, np.ndarray] = {}
    weak, spring = [], int(start[-1]) + 1
    for k, b in enumerate(bodies):
        out.append(f"*ELEMENT, TYPE=C3D10, ELSET=P{k}")
        out += [f"{i}," + ",".join(map(str, row)) for i, row in enumerate((b.mesh.tets + 1 + first[k]).tolist(), int(start[k]) + 1)]
        out += [f"*MATERIAL, NAME=M{k}", "*ELASTIC", f"{b.young:.9g},{b.poisson:.9g}", f"*SOLID SECTION, ELSET=P{k}, MATERIAL=M{k}"]
        held |= {int(first[k]) + n: v for n, v in b.constraints.items()}
        corners = np.unique(b.mesh.tets[:, :4])
        some = corners[:: max(1, len(corners) // 300)]
        weak.append(WEAK * b.young * b.extent / len(some))
        for d in range(3):
            out.append(f"*ELEMENT, TYPE=SPRING1, ELSET=W{k}{d}")
            out += [f"{spring + i},{n + 1 + int(first[k])}" for i, n in enumerate(some.tolist())]
            spring += len(some)
            out += [f"*SPRING, ELSET=W{k}{d}", f"{d + 1}", f"{weak[-1]:.9g}"]
    equations, fixed = solver._boundary_text(held)
    if equations:
        out.append(equations)
    if fixed:
        out += ["*BOUNDARY", fixed]
    for i, t in enumerate(touches):
        a, b = bodies[t.a], bodies[t.b]
        for tag, body, tris in (("A", t.a, t.tris_a), ("B", t.b, t.tris_b)):
            out.append(f"*SURFACE, NAME={tag}{i}, TYPE=ELEMENT")
            out += [f"{e + 1 + int(start[body])},S{s}" for e, s in _sides(bodies[body], tris)]
        young = min(a.young, b.young)
        stiff = STIFF * young / a.mesh.size
        out += [f"*SURFACE INTERACTION, NAME=C{i}", "*SURFACE BEHAVIOR, PRESSURE-OVERCLOSURE=LINEAR", f"{stiff:.9g},{1e-4 * young:.9g}"]
        if friction > 0:
            out += ["*FRICTION", f"{friction:.9g},{stiff / 10:.9g}"]
        out += [f"*CONTACT PAIR, INTERACTION=C{i}, TYPE=SURFACE TO SURFACE, ADJUST=0.02", f"A{i},B{i}"]
    for forces in steps:
        every = np.vstack(forces)
        tiny = 1e-12 * float(np.abs(every).max(initial=0))
        out += ["*STEP, INC=300", "*STATIC", "0.5,1.,1e-5,1.", "*CLOAD, OP=NEW"]
        out += [f"{i + 1},{d + 1},{every[i, d]:.9g}" for i, d in np.argwhere(np.abs(every) > tiny).tolist()]
        out += ["*NODE FILE", "U,RF", "*EL FILE", "S,E,ERR"]
        if touches:
            out += ["*CONTACT FILE", "CDIS,CSTR"]
            for i in range(len(touches)):
                out += [f"*CONTACT PRINT, SLAVE=A{i}, MASTER=B{i}", "CFN,CFS"]
        out.append("*END STEP")
    path.write_text("\n".join(out) + "\n", "ascii")
    return first, weak


def run(ccx: Path, bodies: list[Body], friction: float, work: Path, job: JobContext, share: tuple[float, float] = (0.0, 1.0)) -> Found:
    touches = touching(bodies)
    steps = []
    if any(b.clamp.any() for b in bodies):
        steps.append([b.clamp for b in bodies])
    if any(b.forces.any() for b in bodies) or not steps:
        steps.append([b.clamp + b.forces for b in bodies])
    first, weak = write(bodies, touches, friction, work / "caso.inp", steps)
    threads = str(max(1, min(8, (os.cpu_count() or 2) // 2)))
    low, high = share

    def on_line(line: str) -> None:
        if m := re.search(r"actual total time=\s*([\d.eE+-]+)", line):
            at = min(float(m.group(1)) / len(steps), 1)
            job.progress(low + (high - low) * at, f"Apretando y cargando: {100 * at:.0f} %")

    for old in work.glob("caso.*"):
        if old.suffix != ".inp":
            old.unlink(missing_ok=True)
    with memory.room(solver.needs(int(first[-1]), contact=True), job, kind="calculix contacto"):
        code, log = job.run_process([str(ccx), "-i", "caso"], cwd=work, on_line=on_line, timeout=3600,
                                    env={"OMP_NUM_THREADS": threads, "CCX_NPROC_STIFFNESS": threads, "CCX_NPROC_RESULTS": threads})
    ended = "Job finished" in log and "*ERROR" not in log and code == 0
    done = solver._sta(work / "caso.sta")
    total = int(first[-1])
    frames = solver.read_frd(work / "caso.frd", total, last_only=False) if (work / "caso.frd").is_file() else []
    good = [f for f in frames if f.stress is not None and np.isfinite(f.displacement).all() and (ended or any(abs(f.time - t) < 1e-6 for _, t in done))]
    if not good:
        if code in solver.NO_MEMORY or "allocat" in log.lower():
            raise A3DError("out_of_memory", "Al equipo le faltó memoria para este cálculo.", hint="Prueba con `quality` = draft o con menos piezas.")
        raise A3DError("joint_failed", "CalculiX no encontró equilibrio entre las piezas: el contacto no llega a asentarse.", status=422,
                       hint="Comprueba que se toquen, que la carga las apriete o haya un apriete (clamp), y que la primera esté bien sujeta.", details={"log": log[-1200:]})
    last = good[-1]
    out, loose = [], []
    for k, b in enumerate(bodies):
        part = slice(int(first[k]), int(first[k + 1]))
        pick = lambda v, part=part: None if v is None else v[part]  # noqa: E731
        out.append(solver.Frame(last.step, last.time, last.displacement[part], pick(last.stress), pick(last.strain), pick(last.force), None, pick(last.error)))
        corners = np.unique(b.mesh.tets[:, :4])
        some = corners[:: max(1, len(corners) // 300)]
        loose.append(float(np.linalg.norm(weak[k] * out[-1].displacement[some].sum(0))))
    _measure(work / "caso.dat", touches, None if last.contact is None else last.contact[:, 3], first, bodies)
    return Found(out, loose, touches, min(last.time / len(steps), 1.0) if not ended else 1.0, log[-2000:])


def _measure(path: Path, touches: list[Touch], pressure: np.ndarray | None, first: np.ndarray, bodies: list[Body]) -> None:
    """Lo que se aprietan y se empujan de lado, del último incremento."""
    blocks = re.split(r"statistics for slave set ", path.read_text("ascii", "replace")) if path.is_file() else []
    for i, t in enumerate(touches):
        for block in blocks:
            if not re.match(rf"A{i}\b", block):
                continue
            kind = "normal" if "total normal" in block else "shear"
            numbers = [float(x) for x in re.findall(r"-?\d+\.\d+E[+-]\d+", block)]
            setattr(t, kind, float(np.linalg.norm(numbers[1:4])))  # Delante va el instante
            if kind == "normal":
                t.push = np.array(numbers[1:4])
            t.area = numbers[-3]
        if pressure is not None:
            # El valor de un nodo suelto salta mucho: cuenta la media de su alrededor.
            body = bodies[t.a]
            six = pressure[body.mesh.tris[t.tris_a] + int(first[t.a])]
            each, center = six[:, 3:].mean(1), body.centers[t.tris_a]
            around = cKDTree(center).query(center, min(7, len(center)))[1].reshape(len(center), -1)
            t.pressure = float(each[around].mean(1).max(initial=0))


@dataclass
class Bolt:
    ends: list[tuple[int, np.ndarray, np.ndarray]]  # pieza, triángulos donde apoya, hacia dónde empuja
    value: float  # N
    side: list[tuple[int, np.ndarray, np.ndarray]] = field(default_factory=list)  # lo que se inclina si las piezas se doblan, donde se tocan


def bolt(bodies: list[Body], where: tuple[np.ndarray, np.ndarray, float] | None, faces: list[tuple[int, int]], value: float) -> Bolt:
    """Un apriete de `value` N, en el mundo: cabeza y tuerca empujan una contra otra. No cuenta la rigidez del tornillo.
    `faces` son (pieza, posición de la cara): los agujeros por los que pasa, o las dos caras planas que junta."""
    ends: list[tuple[int, np.ndarray, np.ndarray]] = []
    if where is None:
        for k, f in faces:
            tris = np.flatnonzero(bodies[k].mesh.tri_face == f)
            mean = bodies[k].normals[tris].mean(0)
            ends.append((k, tris, -mean / np.linalg.norm(mean)))
    else:
        origin, axis, head = where
        reach = [(float(z.min()), float(z.max()), k) for k, f in faces if len(z := (bodies[k].nodes[np.unique(bodies[k].mesh.face_tris(f))] - origin) @ axis)]
        for at, k, way in ((*min((r[0], r[2]) for r in reach), 1.0), (*max((r[1], r[2]) for r in reach), -1.0)):
            b = bodies[k]
            off = b.centers - origin
            along = off @ axis
            radial = np.linalg.norm(off - along[:, None] * axis, axis=1)
            level = np.flatnonzero((b.normals @ axis * way < -0.95) & (np.abs(along - at) < max(0.05, 0.02 * b.extent)))
            if not len(level):
                raise A3DError("clamp_faces", f"El tornillo no tiene dónde apoyarse en «{b.name}»: junto a la boca del agujero no hay una cara plana.", status=422)
            ring = level[radial[level] < head]
            ends.append((k, ring if len(ring) >= 6 else level[np.argsort(radial[level])[:8]], way * axis))
    return Bolt(ends, value)


def tighten(bodies: list[Body], bolts: list[Bolt]) -> None:
    """Pone en cada pieza lo que aprietan los tornillos."""
    out = [np.zeros_like(b.nodes) for b in bodies]
    for k, tris, way, value in ((*e, x.value) for x in bolts for e in [*x.ends, *x.side]):
        b = bodies[k]
        shape, _, _, area = msh.surface_quadrature(b.nodes, b.mesh.tris[tris])
        out[k] += msh.nodal(shape, area[..., None] * (value * way / area.sum()), b.mesh.tris[tris], len(b.nodes))
    for b, clamp in zip(bodies, out, strict=True):
        b.clamp = clamp


def tilt(bodies: list[Body], bolts: list[Bolt], found: Found) -> float:
    """Un tornillo gira con las piezas que aprieta. Si se doblan, su fuerza ya no va por el eje dibujado, y dejarla ahí las empujaría de lado.
    La inclina como quedó el contacto y devuelve el giro mayor, en radianes. La parte de lado entra donde se tocan, no en la cabeza y la tuerca:
    el cálculo no mueve los puntos de apoyo, y a esa distancia harían un par que el tornillo no hace."""
    most = 0.0
    for x in bolts:
        x.side = []
        for k, tris, way in x.ends:
            b, mine = bodies[k], [t for t in found.touches if k in (t.a, t.b)]
            near = np.unique(np.concatenate([t.tris_a if t.a == k else t.tris_b for t in mine] or [tris[:0]]))
            squeeze = sum((t.push * np.sign(t.push @ way) for t in mine), np.zeros(3))
            if not len(near) or not squeeze.any() or (np.abs(b.normals[near] @ way) < 0.99).any():
                break  # Con apoyos en varias direcciones no se sabe qué parte es giro
            turned = squeeze / np.linalg.norm(squeeze) - way
            near = near[b.normals[near] @ way > 0]
            off = b.centers[near] - b.centers[tris].mean(0)
            away = np.linalg.norm(off - (off @ way)[:, None] * way, axis=1)
            x.side.append((k, near[away <= np.sort(away)[:12][-1]], turned))
        if len(x.side) != len(x.ends):
            x.side = []
            continue
        lean = (x.side[0][2] - x.side[1][2]) / 2
        most = max(most, float(np.linalg.norm(lean)))
        x.side = [(k, near, lean * sign) for (k, near, _), sign in zip(x.side, (1, -1), strict=True)]
    return most
