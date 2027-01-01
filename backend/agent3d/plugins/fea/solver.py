"""Resuelve un caso: el lineal, en memoria (fast.py); lo demás, con CalculiX como proceso externo (escribe el .inp, lo ejecuta y lee el .frd).
Unidades: mm, N, MPa."""

from __future__ import annotations

import math
import os
import re
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from ...core import memory, remember
from ...core.errors import A3DError
from ...core.jobs import JobContext
from . import fast

Move = tuple[np.ndarray, np.ndarray, float, np.ndarray]  # nodos, dirección unitaria, mm y cuánto cuenta cada nodo


@dataclass
class Problem:
    nodes: np.ndarray  # (n, 3) mm
    tets: np.ndarray  # (m, 10) desde 0, orden de CalculiX
    young: float  # MPa
    poisson: float
    model: str = "linear"
    curve: list[tuple[float, float]] = field(default_factory=list)  # (tensión real MPa, deformación plástica)
    constraints: dict[int, np.ndarray] = field(default_factory=dict)  # nodo → filas unitarias bloqueadas
    forces: np.ndarray | None = None  # (n, 3) N
    large: bool = False  # Grandes desplazamientos
    moves: list[Move] = field(default_factory=list)  # La media de unos nodos se lleva a un sitio y se mide la fuerza
    unload: bool = False  # Segundo paso sin cargas: lo que queda deformado
    expansion: float = 0.0  # Coeficiente de dilatación, 1/K
    temperature: np.ndarray | None = None  # (n,) °C por nodo; con expansión pasa por CalculiX
    initial_temperature: float = 20.0  # °C, temperatura sin tensión


@dataclass
class Frame:
    step: int
    time: float
    displacement: np.ndarray  # (n, 3)
    stress: np.ndarray | None = None  # (n, 6) xx yy zz xy yz zx
    strain: np.ndarray | None = None
    force: np.ndarray | None = None  # (n, 3) fuerza interna en los nodos
    plastic: np.ndarray | None = None  # (n,)
    error: np.ndarray | None = None  # (n,) %
    contact: np.ndarray | None = None  # (n, 6) hueco, dos deslizamientos, presión y dos roces, solo en el lado que manda


@dataclass
class Solution:
    frames: list[Frame]  # Solo el último de cada paso lleva tensiones
    history: list[tuple[float, float]]  # (fracción de carga, desplazamiento máximo)
    converged: bool
    reached: float  # Fracción de la carga que se llegó a equilibrar
    log: str
    own: bool = False  # Resuelto en memoria, sin CalculiX


def _g(v: float) -> str:
    return f"{v:.9g}" if "." in f"{v:.9g}" or "e" in f"{v:.9g}" else f"{v:.9g}."


def reduce_rows(rows: np.ndarray) -> np.ndarray:
    """Base ortonormal de las direcciones bloqueadas de un nodo; las casi repetidas cuentan una vez."""
    _, s, vt = np.linalg.svd(np.atleast_2d(rows), full_matrices=False)
    return vt[s > 0.05 * max(s[0], 1e-12)]


def _boundary_text(constraints: dict[int, np.ndarray]) -> tuple[str, str]:
    """(ecuaciones, apoyos). Un nodo con una dirección oblicua se bloquea con una ecuación; las demás, por ejes."""
    equations, fixed = [], []
    for node, raw in constraints.items():
        rows = reduce_rows(raw)
        if len(rows) == 3:
            fixed.append(f"{node + 1},1,3")
            continue
        # Forma escalonada: cada ecuación elimina un grado de libertad distinto.
        m, pivots = rows.copy(), []
        for i in range(len(m)):
            free = [c for c in range(3) if c not in pivots]
            c = free[int(np.argmax(np.abs(m[i, free])))]
            m[i] /= m[i, c]
            for k in range(len(m)):
                if k != i:
                    m[k] -= m[k, c] * m[i]
            pivots.append(c)
        for row, pivot in zip(m, pivots, strict=True):
            terms = [(pivot, 1.0)] + [(c, row[c]) for c in range(3) if c != pivot and abs(row[c]) > 1e-9]
            if len(terms) == 1:
                fixed.append(f"{node + 1},{pivot + 1},{pivot + 1}")
            else:
                equations.append(f"*EQUATION\n{len(terms)}\n" + ",".join(f"{node + 1},{c + 1},{_g(float(v))}" for c, v in terms))
    return "\n".join(equations), "\n".join(fixed)


def write_inp(p: Problem, path: Path) -> None:
    n = len(p.nodes)
    out = ["*NODE, NSET=TODOS", "\n".join(f"{i},{x:.9g},{y:.9g},{z:.9g}" for i, (x, y, z) in enumerate(p.nodes.tolist(), 1)),
           "*ELEMENT, TYPE=C3D10, ELSET=PIEZA",
           "\n".join(f"{i}," + ",".join(map(str, row)) for i, row in enumerate((p.tets + 1).tolist(), 1)), "*MATERIAL, NAME=MAT"]
    if p.model == "hyperelastic":
        c10, d1 = p.young / (4 * (1 + p.poisson)), 6 * (1 - 2 * p.poisson) / p.young
        out += ["*HYPERELASTIC, NEO HOOKE", f"{_g(c10)},{_g(d1)}"]
    else:
        out += ["*ELASTIC", f"{_g(p.young)},{_g(p.poisson)}"]
    if p.model == "plastic":
        out += ["*PLASTIC", *(f"{_g(s)},{_g(e)}" for s, e in p.curve)]
    if p.expansion:
        out += ["*EXPANSION", _g(p.expansion)]
    out.append("*SOLID SECTION, ELSET=PIEZA, MATERIAL=MAT")
    equations, fixed = _boundary_text(p.constraints)
    if equations:
        out.append(equations)
    if fixed:
        out += ["*BOUNDARY", fixed]
    # Un nodo aparte manda en la media de los de la cara; los demás movimientos quedan libres.
    for i, (nodes, way, _, share) in enumerate(p.moves):
        terms = sorted(((int(k) + 1, c + 1, float(w * way[c])) for k, w in zip(nodes, share, strict=True) for c in range(3) if abs(way[c]) > 1e-9), key=lambda t: -abs(t[2]))
        lines = [f"{k},{c},{v:.9g}" for k, c, v in terms] + [f"{n + 1 + i},1,-1"]
        out += ["*NODE", f"{n + 1 + i},0,0,0", "*EQUATION", str(len(lines)), *(",".join(lines[j : j + 4]) for j in range(0, len(lines), 4))]
    if p.temperature is not None:
        if len(p.temperature) != n:
            raise A3DError("solver_failed", "Las temperaturas por nodo no casan con la malla.", status=500)
        out += ["*INITIAL CONDITIONS, TYPE=TEMPERATURE", "\n".join(f"{i},{_g(float(p.initial_temperature))}" for i in range(1, n + 1))]
    smooth = p.model == "linear" and not p.large and not p.moves
    forces = p.forces if p.forces is not None else np.zeros((n, 3))
    tiny = 1e-12 * float(np.abs(forces).max(initial=0))
    loads = [f"{i + 1},{k + 1},{{:.9g}}" for i, k in np.argwhere(np.abs(forces) > tiny).tolist()]
    values = [float(forces[i, k]) for i, k in np.argwhere(np.abs(forces) > tiny).tolist()]
    for step in range(2 if p.unload else 1):
        out += ["*STEP" if smooth else f"*STEP, INC=200{', NLGEOM' if p.large or p.model == 'hyperelastic' else ''}", "*STATIC"]
        if not smooth:
            out.append("0.1,1.,1e-3,0.15" if step == 0 else "0.5,1.,1e-3,1.")
        for i, (_, _, mm, _) in enumerate(p.moves):
            out += ["*BOUNDARY", f"{n + 1 + i},1,1,{mm if step == 0 else 0.0:.9g}"]
        if values:
            out += ["*CLOAD", *(line.format(v if step == 0 else 0.0) for line, v in zip(loads, values, strict=True))]
        if p.temperature is not None:
            out += ["*TEMPERATURE", "\n".join(f"{i},{_g(float(t))}" for i, t in enumerate(p.temperature.tolist(), 1))]
        out += ["*NODE FILE, GLOBAL=YES", "U,RF", "*EL FILE", "S,E,ERR" + (",PEEQ" if p.model == "plastic" else ""), "*END STEP"]
    path.write_text("\n".join(out) + "\n", "ascii")


_BLOCK = re.compile(rb"\n -4  (\w+)\s")
_WANTED = {b"DISP": ("displacement", 3), b"STRESS": ("stress", 6), b"TOSTRAIN": ("strain", 6), b"FORC": ("force", 3), b"PE": ("plastic", 1), b"ERROR": ("error", 1), b"CONTACT": ("contact", 6)}


def _columns(raw: bytes, start: int, n: int, count: int) -> np.ndarray:
    """Tabla de ancho fijo: « -1», nodo en 10 columnas y valores de 12."""
    width = 13 + 12 * count + 1
    table = np.frombuffer(raw, "S1", n * width, start).reshape(n, width)
    if bytes(table[0, :3].tobytes()) != b" -1" or not (table[:, -1] == b"\n").all():
        raise A3DError("solver_output", "No se entiende la salida de CalculiX.", status=500)
    text = np.ascontiguousarray(table[:, 13 : 13 + 12 * count]).view("S12").reshape(n, count)
    return np.char.strip(text).astype(float)


def read_frd(path: Path, nodes: int, *, last_only: bool = True) -> list[Frame]:
    """Resultados por nodo. Con `last_only`, de los incrementos intermedios solo se lee el desplazamiento."""
    raw = path.read_bytes().replace(b"\r\n", b"\n")
    frames: dict[tuple[int, float], Frame] = {}
    found = []
    for m in _BLOCK.finditer(raw):
        name = m.group(1)
        if name not in _WANTED:
            continue
        # La cabecera del bloque: «  100CL  101 1.000000000       12345 ... paso».
        head = raw[raw.rfind(b"\n  100C", 0, m.start()) + 1 : m.start()].split(b"\n")[0]
        time = float(head[12:24])  # Tiempo total: cada paso dura 1.
        step = max(1, math.ceil(time - 1e-6))
        at = m.end()
        while raw[at - 1 : at + 3] != b"\n -1":  # Cabeceras « -5» de cada componente.
            at = raw.index(b"\n", at) + 1
        found.append((step, time, name, at))
    if not found:
        return []
    final = {step: max(t for s, t, _, _ in found if s == step) for step, *_ in found}
    for step, time, name, at in found:
        key, count = _WANTED[name]
        if last_only and time != final[step] and name != b"DISP":
            continue
        data = _columns(raw, at, nodes, count)
        frame = frames.setdefault((step, time), Frame(step, time, np.zeros((0, 3))))
        setattr(frame, key, data[:, 0] if count == 1 else data)
    return [frames[k] for k in sorted(frames)]


# Cómo acaba un programa sin memoria. En Windows: sin memoria, sin espacio para reservar, acceso inválido y pila que no puede crecer.
NO_MEMORY = (-9, -6, 0xC0000017, 0xC000012D, 0xC0000005, 0xC00000FD)


def needs(nodes: int, contact: bool = False) -> float:
    """GB que pide CalculiX: medidos con piezas de 1700 a 16 000 nodos (0,28 a 0,55 GB) y llevados a más como crece su factorización, con un 30 % de sobra.
    El contacto no es simétrico y guarda las dos mitades."""
    return 0.3 + 0.08 * (nodes / 4700) ** (4 / 3) * (2 if contact else 1)


def solve(ccx: Path, p: Problem, work: Path, job: JobContext, *, share: tuple[float, float] = (0.0, 1.0), label: str = "Calculando") -> Solution:
    if p.model == "linear" and not p.large and not p.unload and p.forces is not None and not p.moves and not p.expansion and p.temperature is None:
        job.progress(share[0], label)
        try:
            with memory.room(fast.GB_PER_NODE * len(p.nodes), job, kind="resistencia"):
                key = (p.nodes, p.tets, p.young, p.poisson, list(p.constraints), *p.constraints.values(), p.forces)
                found = remember.recall_arrays("resistencia", key, lambda: fast.solve(p.nodes, p.tets, p.young, p.poisson, p.constraints, p.forces, job.check))
            top = float(np.linalg.norm(found["displacement"], axis=1).max())
            return Solution([Frame(1, 1.0, **found)], [(1.0, top)], True, 1.0, "", own=True)
        except (fast.NotConverged, np.linalg.LinAlgError, MemoryError):
            pass  # CalculiX lo intenta y, si no puede, explica por qué.
    return _solve(ccx, p, work, job, share, label)


def _solve(ccx: Path, p: Problem, work: Path, job: JobContext, share: tuple[float, float], label: str) -> Solution:
    write_inp(p, work / "caso.inp")
    threads = str(max(1, min(8, (os.cpu_count() or 2) // 2)))
    low, high = share
    job.progress(low, label)

    def on_line(line: str) -> None:
        # Los cálculos no lineales cuentan por dónde van.
        if m := re.search(r"actual total time=\s*([\d.eE+-]+)", line):
            total = 2 if p.unload else 1
            job.progress(low + (high - low) * min(float(m.group(1)) / total, 1), f"{label}: {min(float(m.group(1)), 1) * 100:.0f} % de la carga")

    for old in ("caso.frd", "caso.sta"):
        (work / old).unlink(missing_ok=True)
    with memory.room(needs(len(p.nodes)), job, kind="calculix"):
        code, log = job.run_process([str(ccx), "-i", "caso"], cwd=work, on_line=on_line, timeout=7200,
                                    env={"OMP_NUM_THREADS": threads, "CCX_NPROC_STIFFNESS": threads, "CCX_NPROC_RESULTS": threads})
    errors = [m.strip() for m in re.findall(r"\*ERROR[^\n]*\n?[^\n]*", log)]
    done = _sta(work / "caso.sta")
    converged = "Job finished" in log and not errors and code == 0
    frames = read_frd(work / "caso.frd", len(p.nodes), last_only=not p.large) if (work / "caso.frd").is_file() else []
    if not converged and not (done and p.model != "linear"):
        if re.search(r"singular|zero (?:diagonal|pivot)|negative", log, re.I) and "jacobian" not in log:
            raise A3DError("not_held", "La pieza no está bien sujeta: puede moverse sin que nada la frene.",
                           hint="Añade una fijación o bloquea más direcciones.", details={"log": log[-1200:]})
        if code in NO_MEMORY or "allocat" in log.lower() or "memory" in log.lower():
            raise A3DError("out_of_memory", "Al equipo le faltó memoria para este cálculo.",
                           hint="Prueba con `quality` = draft, o cierra otros programas y repite.", details={"code": code, "log": log[-1500:]})
        raise A3DError("solver_failed", "CalculiX no pudo resolver el caso.", hint="Revisa las cargas y las fijaciones, o prueba otra calidad.",
                       details={"code": code, "errors": errors[:5], "log": log[-1500:]})
    if not converged:
        # El último incremento guardado es el que no cerró: se descarta y se mira el anterior equilibrado.
        good = {(s, round(t, 6)) for s, t in done}
        frames = [f for f in read_frd(work / "caso.frd", len(p.nodes), last_only=False) if (f.step, round(f.time, 6)) in good]
    if not frames or frames[-1].displacement.shape[0] != len(p.nodes) or not np.isfinite(frames[-1].displacement).all():
        raise A3DError("solver_failed", "CalculiX terminó sin resultados utilizables.", details={"log": log[-1500:]})
    history = [(min(f.time, 1.0), float(np.linalg.norm(f.displacement, axis=1).max())) for f in frames if f.step == 1]
    reached = 1.0 if converged else max((t for s, t in done if s == 1), default=0.0)
    return Solution(frames, history, converged, min(reached, 1.0), log[-2000:])


def _sta(path: Path) -> list[tuple[int, float]]:
    """Incrementos equilibrados, según el .sta: (paso, tiempo total)."""
    if not path.is_file():
        return []
    out = []
    for line in path.read_text("ascii", "replace").splitlines():
        cells = line.split()
        if len(cells) >= 7 and cells[0].isdigit() and not cells[2].endswith("U"):
            out.append((int(cells[0]), float(cells[4])))
    return out
