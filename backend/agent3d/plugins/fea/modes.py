"""Modos de vibración: frecuencias naturales de una pieza con CalculiX (*FREQUENCY) y avisos de resonancia.

Unidades internas: mm, N, MPa, toneladas (kg/m³ × 1e-12 = ton/mm³). La forma de un modo se guarda normalizada (máximo 1):
no tiene tamaño, no es un desplazamiento en mm ni da tensiones. Las masas sobre caras se reparten como masa puntual en sus
nodos, sin rigidez ni inercia de giro. CalculiX se ejecuta como proceso externo, nunca se importa.
"""

from __future__ import annotations

import math
import os
import re
import shutil
import tempfile
import time
from hashlib import sha256
from pathlib import Path
from typing import Any

import numpy as np
from pydantic import Field, ValidationError

from ...core.bus import Context, Params, command
from ...core.errors import A3DError
from ...core.materials import ELASTOMERS, family
from ...core.models import Document, Geometry, Material, Part, Vec3
from ...core.project import new_id
from ..motion.simulate import decode as decode_run
from ..motion.simulate import design_key as motion_design_key
from ..motion.simulate import header as run_header
from . import fast, results, solver, tools
from . import mesh as msh
from .run import KEEP, Quality, _heads, _mesh, _sig, prepare
from .study import Study, layer_normal, material_of, studies, to_part, to_world, usable

NEAR_PERCENT = 20.0  # una fuente «cae cerca» de un modo si está a menos de este porcentaje
ZERO_RATIO = 1e-9  # autovalores por debajo de esto respecto al mayor son movimientos de sólido rígido


class MassParams(Params):
    kg: float | None = Field(None, description="Masa en kg, mayor que cero")
    mass: float | None = Field(None, description="Sinónimo de kg")
    mass_kg: float | None = Field(None, description="Sinónimo de kg")
    faces: list[str] = Field(description="Caras de la pieza donde va atornillada")
    name: str = Field("", max_length=120, description="Nombre: motor, pinza…")
    center: Vec3 | None = Field(None, description="Centro de masas opcional, mm en la pieza; si queda lejos, su giro no se cuenta")


class SourceParams(Params):
    name: str = Field("", max_length=120, description="Nombre: motor, ventilador…")
    rpm: float | list[float] | None = Field(None, description="rpm, o [mínimo, máximo] al arrancar")
    rpm_min: float | None = None
    rpm_max: float | None = None
    hz: float | list[float] | None = Field(None, description="Hz, o [mínimo, máximo]; elige rpm o hz")
    hz_min: float | None = None
    hz_max: float | None = None
    orders: float | list[float] = Field([1, 2], description="Armónicos: 1 = giro, 5 = cinco aspas…")


class ModesParams(Params):
    study: str | None = Field(None, description="Estudio; vacío = el activo")
    part: str | None = Field(None, description="Pieza (con free=true)")
    free: bool = Field(False, description="Pieza suelta sin sujeciones")
    modes: int = Field(6, ge=1, le=20, description="Cuántos modos (6; máx. 20)")
    quality: Quality = Field("normal", description="Como en fea.solve")
    masses: list[dict[str, Any]] = Field([], description="Masas encima: [{kg, faces, name?}]")
    sources: list[dict[str, Any]] = Field([], description="Fuentes: [{name, rpm|hz (o [mín,máx]), orders?=[1,2]}]")
    run: str | None = Field(None, description="Simulación guardada")


# --- Entradas y su comprobación -----------------------------------------------------------------


def _source_range(value: float | list[float] | None, key: str, name: str) -> tuple[float, float] | None:
    if value is None:
        return None
    raw = value if isinstance(value, list) else [value]
    if len(raw) not in (1, 2):
        raise A3DError("source_invalid", f"La velocidad de «{name}» tiene {len(raw)} valores y no se entiende.",
                       status=422, hint=f"Pasa `{key}` con un número o con [mínimo, máximo].", details={key: value})
    try:
        vals = [float(x) for x in raw]
    except (TypeError, ValueError) as exc:
        raise A3DError("source_invalid", f"La velocidad de «{name}» no es un número.", status=422,
                       hint=f"Pasa `{key}` con un número o con [mínimo, máximo].") from exc
    if any(not math.isfinite(v) or v < 0 for v in vals) or max(vals) <= 0 or (len(vals) == 1 and vals[0] <= 0):
        raise A3DError("source_invalid", f"La velocidad de «{name}» debe ser mayor que cero (salvo el inicio de un intervalo).",
                       status=422, hint=f"Pasa `{key}` positivo, o [0, máximo] si arranca desde parado.", details={key: value})
    return min(vals), max(vals)


def _mass_params(items: list[Any]) -> list[MassParams]:
    out = []
    for i, raw in enumerate(items, 1):
        try:
            item = raw if isinstance(raw, MassParams) else MassParams.model_validate(raw)
        except ValidationError as exc:
            raise A3DError("mass_invalid", f"La masa {i} no se entiende: falta kg o faces, o sobra un campo.", status=422,
                           hint="Pasa cada masa como {kg, faces, name?}, con kg positivos.", details={"mass": raw}) from exc
        kg = next((v for v in (item.kg, item.mass, item.mass_kg) if v is not None), None)
        if kg is None:
            raise A3DError("mass_invalid", f"La masa {i} no dice cuántos kg.", status=422,
                           hint="Pasa cada masa como {kg, faces}, con kg positivos.", details={"mass": raw})
        out.append(item.model_copy(update={"kg": kg}))
    return out


def _combined_range(item: SourceParams, key: str, name: str) -> tuple[float, float] | None:
    value, low, high = getattr(item, key), getattr(item, f"{key}_min"), getattr(item, f"{key}_max")
    if value is not None:
        if low is not None or high is not None:
            if isinstance(value, list) or low is not None:
                raise A3DError("source_invalid", f"La fuente «{name}» da `{key}` de dos formas a la vez.", status=422,
                               hint=f"Usa `{key}` con un número o [mínimo, máximo], o `{key}_max`.")
            value = [value, high]
        return _source_range(value, key, name)
    if low is not None or high is not None:
        return _source_range([low if low is not None else 0.0, high if high is not None else 0.0], key, name)
    return None


def _parse_sources(items: list[Any]) -> list[dict[str, Any]]:
    out = []
    for i, raw in enumerate(items, 1):
        try:
            item = raw if isinstance(raw, SourceParams) else SourceParams.model_validate(raw)
        except ValidationError as exc:
            raise A3DError("source_invalid", f"La fuente {i} no se entiende: falta la velocidad o sobra un campo.", status=422,
                           hint="Pasa cada fuente como {name, rpm o hz, orders?}.", details={"source": raw}) from exc
        name = item.name.strip() or f"Fuente {i}"
        rpm, hz = _combined_range(item, "rpm", name), _combined_range(item, "hz", name)
        if rpm is None and hz is None:
            raise A3DError("source_invalid", f"La fuente «{name}» no tiene velocidad.",
                           status=422, hint="Dale `rpm` o `hz`, un número o [mínimo, máximo].")
        if rpm is not None and hz is not None:
            raise A3DError("source_invalid", f"La fuente «{name}» tiene rpm y hz a la vez.", status=422,
                           hint="Elige una sola unidad: `rpm` o `hz`.")
        orders = []
        raw_orders = item.orders if isinstance(item.orders, list) else [item.orders]
        for value in raw_orders:
            value = float(value)
            if not math.isfinite(value) or value <= 0:
                raise A3DError("source_invalid", f"Los armónicos de «{name}» deben ser mayores que cero.",
                               status=422, hint="Usa `orders` con números positivos, por ejemplo [1, 2].")
            if value not in orders:
                orders.append(value)
        if not orders:
            raise A3DError("source_invalid", f"La fuente «{name}» no tiene ningún armónico.", status=422,
                           hint="Usa `orders`, por ejemplo [1, 2], o quita el campo para los de por defecto.")
        if rpm is not None:
            assert rpm is not None
            # A Hz por segundo de giro; el rango se guarda en rpm para decir a qué vuelta cruza.
            out.append({"name": name, "kind": "rpm", "low": rpm[0], "high": rpm[1], "orders": orders, "origin": "input"})
        else:
            assert hz is not None
            out.append({"name": name, "kind": "hz", "low": hz[0], "high": hz[1], "orders": orders, "origin": "input"})
    return out


def _face_ids(doc: Document, part: Part, faces: list[str], what: str) -> list[str]:
    ids = list(dict.fromkeys(faces or []))
    if not ids:
        raise A3DError("no_faces", f"Falta elegir al menos una cara para {what}.", status=422,
                       hint="Los ids salen de project.get_state con faces=true o de measure.entities.", details={"part": part.id})
    known = {f.id for f in doc.geometries[part.geometry].faces}
    missing = [f for f in ids if f not in known]
    if missing:
        raise A3DError("face_not_found", f"La cara «{missing[0]}» no existe en «{part.name}».",
                       status=422, hint="Consulta las caras vigentes con measure.entities; la pieza pudo cambiar.",
                       details={"missing": missing, "known": sorted(known)[:80]})
    return ids


def _mass_on_nodes(mesh: msh.TetMesh, geo: Geometry, masses: list[MassParams]) -> tuple[np.ndarray, list[dict[str, Any]]]:
    """(masa en toneladas por nodo, detalle de cada masa) repartida en sus caras como masa puntual."""
    index = {f.id: i for i, f in enumerate(geo.faces)}
    attached = np.zeros(len(mesh.nodes))
    details = []
    for i, item in enumerate(masses, 1):
        name = item.name.strip() or f"Masa {i}"
        kg = float(item.kg)
        if not math.isfinite(kg) or kg <= 0:
            raise A3DError("mass_invalid", f"La masa «{name}» debe ser mayor que cero kg.", status=422,
                           hint="Pon kg positivos; si no hay masa, bórrala de `masses`.", details={"kg": item.kg})
        faces = list(dict.fromkeys(item.faces or []))
        if not faces:
            raise A3DError("no_faces", f"Falta elegir caras para la masa «{name}».", status=422,
                           hint="Pasa `faces` con los ids de las caras donde va atornillada.")
        missing = [f for f in faces if f not in index]
        if missing:
            raise A3DError("face_not_found", f"La cara «{missing[0]}» de la masa «{name}» no existe.", status=422,
                           hint="Consulta las caras vigentes con measure.entities; la pieza pudo cambiar.",
                           details={"missing": missing, "known": sorted(index)[:80]})
        tris = np.vstack([mesh.face_tris(index[f]) for f in faces])
        shape, points, _, area = msh.surface_quadrature(mesh.nodes, tris)
        weights = np.zeros(len(mesh.nodes))
        np.add.at(weights, tris, area @ shape)
        total = float(weights.sum())
        if not math.isfinite(total) or total <= 0:
            raise A3DError("mass_invalid", f"No se pudo repartir la masa «{name}» en esas caras.", status=422,
                           hint="Elige caras de la superficie de la pieza.")
        weights /= total
        attached += weights * (kg * 1e-3)  # kg → toneladas
        centroid = (points * area[..., None]).sum(axis=(0, 1)) / max(float(area.sum()), 1e-30)
        distance = None
        if item.center is not None:
            distance = float(np.linalg.norm(np.asarray(item.center, float) - centroid))
        details.append({"name": name, "kg": kg, "faces": faces, "centroid": centroid.tolist(), "center_distance_mm": distance})
    return attached, details


# --- Resolver con CalculiX ----------------------------------------------------------------------


def _write_inp(path: Path, mesh: msh.TetMesh, constraints: dict[int, np.ndarray], young: float, poisson: float,
               density_ton: float, nodal_mass_ton: np.ndarray, wanted: int) -> None:
    equations, fixed = solver._boundary_text(constraints)
    out = ["*NODE, NSET=TODOS", "\n".join(f"{i},{x:.9g},{y:.9g},{z:.9g}" for i, (x, y, z) in enumerate(mesh.nodes.tolist(), 1)),
           "*ELEMENT, TYPE=C3D10, ELSET=PIEZA", "\n".join(f"{i}," + ",".join(map(str, row)) for i, row in enumerate((mesh.tets + 1).tolist(), 1)),
           "*MATERIAL, NAME=MAT", "*ELASTIC", f"{solver._g(young)},{solver._g(poisson)}", "*DENSITY", f"{density_ton:.9e}",
           "*SOLID SECTION, ELSET=PIEZA, MATERIAL=MAT"]
    if equations:
        out.append(equations)
    if fixed:
        out += ["*BOUNDARY", fixed]
    used = np.flatnonzero(nodal_mass_ton > 0)
    for i, node in enumerate(used.tolist(), 1):
        element = len(mesh.tets) + i
        out += [f"*ELEMENT, TYPE=MASS, ELSET=MASA{i}", f"{element},{node + 1}", f"*MASS, ELSET=MASA{i}", f"{float(nodal_mass_ton[node]):.9e}"]
    out += ["*STEP", "*FREQUENCY", str(int(wanted)), "*NODE FILE", "U", "*END STEP"]
    path.write_text("\n".join(out) + "\n", "ascii")


def _parse_dat(path: Path) -> tuple[list[float], list[float]]:
    text = path.read_text("ascii", "replace")
    if "E I G E N V A L U E   O U T P U T" not in text:
        return [], []
    section = text.split("E I G E N V A L U E   O U T P U T", 1)[1].split("P A R T I C I P A T I O N", 1)[0]
    evals: list[float] = []
    freqs: list[float] = []
    for line in section.splitlines():
        cells = line.split()
        if len(cells) < 4 or not cells[0].isdigit():
            continue
        try:
            mode = int(cells[0])
            eigenvalue = float(cells[1].replace("D", "E").replace("d", "e"))
            frequency = float(cells[3].replace("D", "E").replace("d", "e"))
        except ValueError:
            continue
        if mode == len(freqs) + 1:
            evals.append(eigenvalue)
            freqs.append(frequency)
    return evals, freqs


_DISP = re.compile(rb"\n -4  DISP\s")


def _read_shapes(path: Path, nodes: int) -> list[np.ndarray]:
    raw = path.read_bytes().replace(b"\r\n", b"\n")
    shapes = []
    for found in _DISP.finditer(raw):
        at = found.end()
        while raw[at - 1 : at + 3] != b"\n -1":
            at = raw.index(b"\n", at) + 1
        shapes.append(solver._columns(raw, at, nodes, 3))
    return shapes


def _solve_frequency(ccx: Path, mesh: msh.TetMesh, constraints: dict[int, np.ndarray], young: float, poisson: float,
                     density_ton: float, nodal_mass_ton: np.ndarray, wanted: int, work: Path, job: Any,
                     share: tuple[float, float], label: str) -> tuple[list[float], list[float], list[np.ndarray], bool]:
    _write_inp(work / "modos.inp", mesh, constraints, young, poisson, density_ton, nodal_mass_ton, wanted)
    threads = str(max(1, min(8, (os.cpu_count() or 2) // 2)))
    low, high = share
    job.progress(low, label)
    for old in ("modos.frd", "modos.dat", "modos.sta", "modos.cvg", "modos.12d"):
        (work / old).unlink(missing_ok=True)
    code, log = job.run_process([str(ccx), "-i", "modos"], cwd=work, timeout=7200, on_line=lambda _: job.check(),
                                env={"OMP_NUM_THREADS": threads, "CCX_NPROC_STIFFNESS": threads, "CCX_NPROC_RESULTS": threads})
    errors = [m.strip() for m in re.findall(r"\*ERROR[^\n]*\n?[^\n]*", log)]
    done = "Job finished" in log and not errors and code == 0
    if not done:
        if code in solver.NO_MEMORY or "allocat" in log or "memory" in log.lower():
            raise A3DError("out_of_memory", "Al equipo le faltó memoria para este cálculo.",
                           hint="Prueba con `quality` = draft, o cierra otros programas y repite.", details={"code": code, "log": log[-1500:]})
        raise A3DError("solver_failed", "CalculiX no pudo calcular las frecuencias naturales.",
                       hint="Revisa la pieza y las fijaciones, o prueba otra calidad.",
                       details={"code": code, "errors": errors[:5], "log": log[-1500:]})
    if not (work / "modos.dat").is_file():
        raise A3DError("solver_failed", "CalculiX terminó sin escribir las frecuencias.", details={"log": log[-1500:]})
    evals, freqs = _parse_dat(work / "modos.dat")
    shapes = _read_shapes(work / "modos.frd", len(mesh.nodes)) if (work / "modos.frd").is_file() else []
    if not evals or not freqs or not shapes:
        raise A3DError("solver_failed", "CalculiX terminó sin modos utilizables.", details={"log": log[-1500:]})
    count = min(len(freqs), len(shapes))
    return evals[:count], freqs[:count], shapes[:count], done


# --- Masa, forma y descripción -----------------------------------------------------------------


def _direction_words(part: Part, vector: np.ndarray) -> tuple[np.ndarray, str]:
    w = to_world(part, np.asarray(vector, float))
    size = float(np.linalg.norm(w))
    if size <= 1e-15:
        return np.zeros(3), "casi sin moverse en ese punto"
    w = w / size
    order = np.argsort(-np.abs(w))
    labels = [("+" if w[k] >= 0 else "-") + "XYZ"[k] for k in order if abs(w[k]) > 0.18]
    if not labels:
        return w, "en una dirección inclinada"
    if len(labels) == 1 or abs(w[order[0]]) > 0.9:
        return w, f"hacia {labels[0]} del mundo"
    return w, f"principalmente hacia {labels[0]} y {labels[1]} del mundo"


def _effective_mass(mass_node: np.ndarray, shape: np.ndarray, part: Part) -> tuple[np.ndarray, float]:
    """(masa arrastrada en kg por cada eje del mundo, masa total que se mueve en el modo en kg)."""
    den = float(np.sum(mass_node * np.sum(shape * shape, axis=1)))
    if den <= 1e-30:
        return np.zeros(3), 0.0
    out = np.zeros(3)
    for axis in range(3):
        local = to_part(part, np.eye(3)[axis])
        out[axis] = float(np.sum(mass_node * (shape @ local))) ** 2 / den
    return out * 1000.0, den * 1000.0  # toneladas → kg


# --- Simulación guardada ------------------------------------------------------------------------


def _spectral_peaks(times: np.ndarray, matrix: np.ndarray, limit: int = 2) -> list[dict[str, float]]:
    """Picos sostenidos de una serie ya muestreada: solo mira hasta la mitad de su frecuencia de muestreo."""
    n = len(times)
    if n < 8 or matrix.size == 0:
        return []
    dt = float(np.median(np.diff(times)))
    if not math.isfinite(dt) or dt <= 0:
        return []
    duration = float(times[-1] - times[0])
    if duration <= 0:
        return []
    x = np.asarray(matrix, float)
    if x.ndim == 1:
        x = x[:, None]
    columns = []
    for c in range(x.shape[1]):
        v = x[:, c]
        v = v - v.mean()
        # Quitar una rampa recta: un movimiento de una sola vez no es un ritmo.
        if n > 2:
            slope = float(np.polyfit(times - times.mean(), v, 1)[0])
            v = v - slope * (times - times.mean())
        scale = float(np.sqrt(np.mean(v * v)))
        if scale > 1e-12:
            columns.append(v / scale)
    if not columns:
        return []
    # Un movimiento de una sola vez no es un ritmo: el ruido de un solo lóbulo o de una rampa no cuenta.
    energy = np.zeros(n)
    crossings = 0
    for v in columns:
        energy += v * v
        signs = np.signbit(v)
        crossings = max(crossings, int(np.count_nonzero(signs[1:] != signs[:-1])))
    if crossings < 3:
        return []
    chunks = np.array_split(energy, min(4, max(2, n // 4)))
    rms = np.array([math.sqrt(float(chunk.mean())) for chunk in chunks if len(chunk)])
    if len(rms) and int(np.count_nonzero(rms >= 0.2 * rms.max())) < math.ceil(0.75 * len(rms)):
        return []
    window = np.hanning(n)
    power = np.zeros(n // 2 + 1)
    for v in columns:
        power += np.abs(np.fft.rfft(v * window)) ** 2
    freqs = np.fft.rfftfreq(n, dt)
    nyquist = 0.5 / dt
    allowed = (freqs > max(1.5 / duration, 0.0)) & (freqs < nyquist * 0.999)
    if not allowed.any():
        return []
    total = float(power[allowed].sum())
    if total <= 1e-20:
        return []
    median = float(np.median(power[allowed]))
    candidates = []
    for i in np.flatnonzero(allowed).tolist():
        if i <= 0 or i >= len(power) - 1:
            continue
        if power[i] < power[i - 1] or power[i] < power[i + 1]:
            continue
        fraction = float(power[i] / total)
        if fraction < 0.22 or power[i] < 6.0 * max(median, 1e-30):
            continue
        candidates.append((float(power[i]), float(freqs[i]), fraction))
    candidates.sort(reverse=True)
    out, taken = [], []
    for _, f, fraction in candidates:
        if any(abs(f - g) <= max(2 * (freqs[1] - freqs[0] if len(freqs) > 1 else 0), 0.05 * max(f, g)) for g in taken):
            continue
        taken.append(f)
        out.append({"frequency_hz": f, "power_fraction": fraction, "cycles": f * duration})
        if len(out) >= limit:
            break
    return out


def _motion_analysis(doc: Document, part: Part, run_id: str, app: Any) -> tuple[list[dict[str, Any]], dict[str, Any], list[str]]:
    """Ritmos sostenidos de la simulación que afectan a la pieza, y el límite de muestreo."""
    raw = app.project.results.get(f"motion/{run_id}")
    if raw is None:
        raise A3DError("run_not_found", f"La simulación «{run_id}» no existe.", status=404,
                       hint="Mira motion.list_runs o repite la simulación con motion.simulate.", details={"run": run_id})
    try:
        head = run_header(raw)[0]
        run = decode_run(raw)
    except A3DError as exc:
        raise A3DError("run_invalid", "La simulación guardada está dañada.", status=422,
                       hint="Repite la simulación con motion.simulate.", details=str(exc)) from exc
    if run.version < 2 or run.wrenches is None:
        raise A3DError("run_old", "La simulación guardada es de una versión anterior y no tiene las fuerzas vectoriales.",
                       status=422, hint="Repite la simulación con motion.simulate y vuelve a calcular los modos.")
    if head.get("design") != motion_design_key(doc):
        raise A3DError("run_stale", f"La simulación «{head.get('title', run_id)}» es de antes de un cambio del diseño.", status=422,
                       hint="Repite la simulación con motion.simulate y vuelve a calcular los modos.",
                       details={"run": run_id, "created": head.get("created")})
    if part.id not in (head.get("parts") or []):
        raise A3DError("part_not_simulated", f"La pieza «{part.name}» no estaba en la simulación.", status=422,
                       hint="Simula la pieza con motion.simulate o quita `run`.")
    times = np.asarray(run.times, float)
    n = len(times)
    info: dict[str, Any] = {"run": run_id, "title": head.get("title", ""), "sources": []}
    notes: list[str] = []
    if n < 4 or float(times[-1] - times[0]) <= 0:
        info["note"] = "La simulación tiene muy pocos instantes para sacar ritmos."
        notes.append("La simulación tiene muy pocos instantes: no se pueden sacar ritmos de ella.")
        return [], info, notes
    dt = float(np.median(np.diff(times)))
    sampling = 1.0 / dt if dt > 0 else 0.0
    nyquist = sampling / 2
    info.update({"sampling_hz": _sig(sampling, 4), "nyquist_hz": _sig(nyquist, 4)})
    notes.append(f"La simulación está muestreada a {sampling:.3g} Hz: no puede decir nada de ritmos por encima de "
                 f"{nyquist:.3g} Hz (la mitad de su frecuencia de muestreo).")
    channels = list(head.get("channels") or [])
    where = {(c.get("joint", ""), c.get("key", "")): i for i, c in enumerate(channels)}
    related = [j for j in doc.joints.values() if part.id in (j.child, j.parent)]
    candidates: list[dict[str, Any]] = []

    def add(joint: Any, frequency: float, kind: str, detail: str) -> None:
        if math.isfinite(frequency) and frequency > 0:
            candidates.append({"joint": joint.id, "joint_name": joint.name, "frequency_hz": frequency, "kind": kind, "detail": detail})

    for joint in related:
        # Giro a velocidad constante: vueltas por segundo (deg/s ÷ 360).
        steady_rotation: set[str] = set()
        for key in ("velocity", "velocity2"):
            col = where.get((joint.id, key))
            if col is None or channels[col].get("unit") != "deg/s":
                continue
            series = run.series[:, col].astype(float)
            tail = series[max(0, int(0.6 * (n - 1))) :]
            if len(tail) < 2:
                tail = series
            mean, spread = float(tail.mean()), float(tail.std())
            top = float(np.abs(series).max(initial=0.0))
            if top > 1e-6 and abs(mean) > max(0.1, 1e-3 * top) and spread <= 0.05 * abs(mean):
                add(joint, abs(mean) / 360.0, "rotation", "giro a velocidad constante")
                steady_rotation.add(key)
        # Fuerzas, pares y velocidades: picos periódicos sostenidos (FFT hasta Nyquist).
        signals: list[tuple[str, np.ndarray]] = []
        if run.wrenches is not None and run.joint_ids and joint.id in run.joint_ids:
            k = run.joint_ids.index(joint.id)
            wrench = np.asarray(run.wrenches[:, k, :], float)
            if len(wrench):
                signals.append(("fuerza", wrench[:, 3:6]))
                signals.append(("par", wrench[:, 6:9]))
        else:
            for key, label in (("force", "fuerza"), ("torque", "par")):
                col = where.get((joint.id, key))
                if col is not None:
                    signals.append((label, run.series[:, col].astype(float)))
        for key in ("velocity", "velocity2"):
            col = where.get((joint.id, key))
            if col is not None and key not in steady_rotation:
                signals.append(("velocidad", run.series[:, col].astype(float)))
        for label, matrix in signals:
            for peak in _spectral_peaks(times, matrix):
                add(joint, peak["frequency_hz"], f"{label} periódica", f"{label} con un pico sostenido")

    # Mismo ritmo por dos vías (giro y fuerza): se queda uno.
    merged: list[dict[str, Any]] = []
    for item in candidates:
        same = next((x for x in merged if x["joint"] == item["joint"]
                     and abs(x["frequency_hz"] - item["frequency_hz"]) <= 0.02 * max(x["frequency_hz"], item["frequency_hz"])), None)
        if same is None:
            merged.append(item)
        elif item["kind"] == "rotation" and same["kind"] != "rotation":
            merged[merged.index(same)] = item
    merged.sort(key=lambda x: x["frequency_hz"])
    info["sources"] = [{"name": f"Junta «{x['joint_name']}»", "joint": x["joint"], "kind": x["kind"],
                        "frequency_hz": _sig(x["frequency_hz"], 5), "detail": x["detail"],
                        **({"rpm": _sig(x["frequency_hz"] * 60, 4)} if x["kind"] == "rotation" else {})} for x in merged]
    if not merged:
        info["note"] = "No se ven ritmos sostenidos en las juntas de la pieza: un movimiento de una sola vez no tiene frecuencia."
    else:
        info["note"] = "Solo se ven ritmos sostenidos: giros a velocidad constante y picos periódicos de fuerza, par o velocidad."
    motion_sources = [{"name": f"Junta «{x['joint_name']}»", "kind": "hz", "low": x["frequency_hz"], "high": x["frequency_hz"],
                       "orders": [1.0], "origin": "motion", "detail": x["detail"]} for x in merged]
    return motion_sources, info, notes


# --- Diseño y desfase ---------------------------------------------------------------------------


def _design_key(doc: Document, part: Part, study: Study | None, free: bool, masses: list[Any],
                density: float | None, material: Material | None) -> str:
    fixtures = [] if free or study is None else sorted((f.kind, tuple(sorted(f.faces))) for f in study.fixtures)
    mass_rows = []
    for item in masses:
        if isinstance(item, dict):
            center = item.get("center")
            mass_rows.append((str(item.get("name", "")), round(float(item.get("kg", 0)), 9), tuple(sorted(item.get("faces") or [])),
                              tuple(round(float(v), 6) for v in center) if center is not None else None))
        else:
            mass_rows.append((item.name, round(float(item.kg), 9), tuple(sorted(item.faces)),
                              tuple(round(float(v), 6) for v in item.center) if item.center is not None else None))
    mass_rows.sort(key=lambda x: repr(x))
    rows = [part.geometry, material.id if material else None, material.young if material else None, material.poisson if material else None,
            density, study.material if study else None, free, fixtures, mass_rows]
    return sha256(repr(rows).encode()).hexdigest()[:16]


def design_key_for(doc: Document, definition: dict[str, Any]) -> str | None:
    """Huella del diseño para un resultado de modos; None si falta la pieza, el estudio o el material."""
    part = doc.parts.get(definition.get("part") or "")
    if part is None:
        return None
    free = bool(definition.get("free"))
    study = None if free else studies(doc).get(definition.get("study") or "")
    if study is None and not free:
        return None
    material = None if free else material_of(doc, study) if study else None
    if free:
        material = doc.materials.get(part.material or "")
    density = part.density or (material.density if material else None)
    return _design_key(doc, part, study, free, definition.get("masses") or [], density, material)


# --- Comando ------------------------------------------------------------------------------------


def _resonance_warnings(modes: list[dict[str, Any]], sources: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[str]]:
    crossings: list[dict[str, Any]] = []
    near: list[dict[str, Any]] = []
    for source in sources:
        if source["kind"] == "rpm":
            low_hz, high_hz = source["low"] / 60.0, source["high"] / 60.0
        else:
            low_hz, high_hz = source["low"], source["high"]
        for order in source["orders"]:
            f_low, f_high = low_hz * order, high_hz * order
            for mode in modes:
                f = mode["_hz"]
                tol = max(1e-9, 1e-9 * f)
                if f_high > f_low * (1 + 1e-9):
                    if f_low - tol <= f <= f_high + tol:
                        at = f / order * (60.0 if source["kind"] == "rpm" else 1.0)
                        entry = {"source": source["name"], "order": order, "mode": mode["mode"], "mode_hz": _sig(f, 6),
                                 "from_hz": _sig(f_low, 6), "to_hz": _sig(f_high, 6), "distance_percent": 0.0,
                                 "at": _sig(at, 4), "unit": "rpm" if source["kind"] == "rpm" else "Hz",
                                 "action": "Cambia la velocidad, o aleja el modo: más rigidez o menos masa lo suben; menos rigidez o más masa lo bajan.",
                                 **({"origin": "run"} if source["origin"] == "motion" else {})}
                        crossings.append(entry)
                    else:
                        nearest = f_low if f < f_low else f_high
                        distance = abs(nearest - f) / f * 100.0
                        if distance < NEAR_PERCENT:
                            at = nearest / order * (60.0 if source["kind"] == "rpm" else 1.0)
                            near.append({"source": source["name"], "order": order, "mode": mode["mode"], "mode_hz": _sig(f, 6),
                                         "source_hz": _sig(f_low if nearest == f_low else f_high, 6), "distance_percent": round(distance, 2),
                                         "at": _sig(at, 4), "unit": "rpm" if source["kind"] == "rpm" else "Hz",
                                         "action": "Cambia la velocidad, o aleja el modo: más rigidez o menos masa lo suben; menos rigidez o más masa lo bajan.",
                                         **({"origin": "run"} if source["origin"] == "motion" else {})})
                else:
                    distance = abs(f_low - f) / f * 100.0
                    if distance < NEAR_PERCENT:
                        at = f_low / order * (60.0 if source["kind"] == "rpm" else 1.0)
                        near.append({"source": source["name"], "order": order, "mode": mode["mode"], "mode_hz": _sig(f, 6),
                                     "source_hz": _sig(f_low, 6), "distance_percent": round(distance, 2),
                                     "at": _sig(at, 4), "unit": "rpm" if source["kind"] == "rpm" else "Hz",
                                     "action": "Cambia la velocidad, o aleja el modo: más rigidez o menos masa lo suben; menos rigidez o más masa lo bajan.",
                                     **({"origin": "run"} if source["origin"] == "motion" else {})})
    crossings.sort(key=lambda x: (x["source"], x["order"], x["mode"]))
    near.sort(key=lambda x: (x["distance_percent"], x["source"], x["mode"]))
    warnings = []
    for x in crossings:
        warnings.append(f"Al arrancar, «{x['source']}» (armónico {x['order']:g}) pasa por el modo {x['mode']} "
                        f"({x['mode_hz']:.4g} Hz) a {x['at']:.4g} {x['unit']}. {x['action']}")
    for x in near:
        warnings.append(f"«{x['source']}» (armónico {x['order']:g}, {x['source_hz']:.4g} Hz) queda a {x['distance_percent']:.1f} % "
                        f"del modo {x['mode']} ({x['mode_hz']:.4g} Hz). {x['action']}")
    return crossings, near, warnings


@command("fea.modes", "Frecuencias naturales y resonancias", kind="control", job=True,
         targets=lambda p: [p.part] if getattr(p, "part", None) else [],
         examples=[{"free": True, "part": "p_1a2b3c4d", "quality": "draft"},
                   {"study": "st_1a2b3c4d", "sources": [{"name": "motor", "rpm": [0, 3000], "orders": [1, 2]}], "masses": [{"kg": 0.5, "faces": ["f_9c8b7a6d"]}]}])
def modes(ctx: Context, p: ModesParams) -> dict[str, Any]:
    """Calcula frecuencias naturales (Hz) y avisos de resonancia de una pieza.
    Usa un estudio (sus cargas no cuentan) o free=true; admite masas encima y fuentes en rpm o Hz.
    Devuelve los modos (forma normalizada a 1), masa arrastrada por eje, avisos de cercanía (<20 %) y de arranque, y el resultado.
    Se niega sin material o densidad, malla abierta, cara inexistente, masa negativa, fuente sin velocidad o estudio sin sujeciones sin free."""
    doc, job, project = ctx.doc, ctx.job, ctx.app.project
    started = time.monotonic()
    # Qué pieza, estudio y material
    study: Study | None = None
    if not p.free:
        study = get_study_for_modes(ctx, p.study)
        part = ctx.part(study.part)
        material = material_of(doc, study)
        if not study.fixtures:
            raise A3DError("no_fixtures", f"El estudio «{study.name}» no tiene sujeciones.", status=422,
                           hint="Añade una con fea.set_fixture o usa free=true para la pieza suelta.", details={"study": study.id})
    else:
        if p.part:
            part = ctx.part(p.part)
        elif p.study:
            part = ctx.part(get_study_for_modes(ctx, p.study).part)
        else:
            raise A3DError("no_part", "Falta la pieza que se calcula suelta.", status=422,
                           hint="Pasa `part` con su id, o usa un estudio (`study`).")
        material = doc.materials.get(part.material or "")
    if material is None:
        raise A3DError("material_missing", f"«{part.name}» no tiene material asignado.", status=422,
                       hint="Asígnale uno con parts.set_material (necesita módulo de Young, Poisson y densidad).", details={"part": part.id})
    if not material.young or material.poisson is None:
        raise A3DError("material_incomplete", f"A «{material.name}» le falta el módulo de Young o el de Poisson.", status=422,
                       hint="Elige un material del catálogo o define sus propiedades.")
    density = part.density or material.density
    if not density or density <= 0:
        raise A3DError("density_missing", f"«{material.name}» no tiene densidad y sin ella no hay frecuencias.", status=422,
                       hint="Elige un material con densidad o fíjala con parts.set_density.", details={"material": material.id})
    geo = doc.geometries[part.geometry]
    usable(doc, part, ctx.geometry)
    if study is not None:
        lost = sorted({f for c in study.fixtures for f in c.faces} - {f.id for f in geo.faces})
        if lost:
            raise A3DError("face_not_found", f"Una fijación del estudio usa una cara que ya no existe: «{lost[0]}».", status=422,
                           hint="La pieza cambió: vuelve a elegir las caras con fea.set_fixture.", details={"missing": lost})
    masses_in = _mass_params(p.masses)
    # Comprobar caras de masas antes de gastar tiempo mallando
    for i, item in enumerate(masses_in, 1):
        name = item.name.strip() or f"Masa {i}"
        if not math.isfinite(item.kg) or item.kg <= 0:
            raise A3DError("mass_invalid", f"La masa «{name}» debe ser mayor que cero kg.", status=422,
                           hint="Pon kg positivos; si no hay masa, bórrala de `masses`.", details={"kg": item.kg})
        _face_ids(doc, part, item.faces, f"la masa «{name}»")
    parsed_sources = _parse_sources(p.sources)
    motion_sources: list[dict[str, Any]] = []
    motion_info: dict[str, Any] | None = None
    motion_notes: list[str] = []
    if p.run:
        motion_sources, motion_info, motion_notes = _motion_analysis(doc, part, p.run, ctx.app)
    gmsh, ccx = tools.require(ctx.app.home)
    # Sujeciones: se reutiliza prepare() con un estudio sin cargas ni peso.
    if p.free:
        effective = Study(id="free", name=f"{part.name} (suelta)", part=part.id, fixtures=[], loads=[], gravity=None)
    else:
        assert study is not None
        effective = study.model_copy(deep=True)
        effective.loads = []
        effective.gravity = None
    if geo.source == "mesh":
        job.info.draft = True
        surface = msh.mesh_surface(geo, ctx.geometry.mesh(geo.id, "fine"), job)
        size, clipped = msh.mesh_element_size(surface, p.quality, None)
        msh.check_mesh_thin(surface, size, p.quality, job)
    else:
        size, clipped = msh.element_size(geo, p.quality, None)
    work = Path(tempfile.mkdtemp(prefix="a3d-fea-", dir=ctx.app.home / "cache"))
    warnings: list[str] = []
    assumptions: list[str] = []
    try:
        job.progress(0.02, "Mallando")
        mesh = _mesh(gmsh, ctx, geo, p.quality, work, size, None, None)
        job.check()
        setup = prepare(mesh, geo, effective, density)
        attached_ton, mass_details = _mass_on_nodes(mesh, geo, masses_in)
        # Masa nodal por volumen (lumped) y masas colocadas, todo en toneladas.
        per = np.array([density * 1e-12, 0.0, 0.0])
        volume_mass, mesh_volume = msh.volume_forces(mesh.nodes, mesh.tets, per)
        nodal_mass = volume_mass[:, 0] + attached_ton
        total_mass_kg = float(nodal_mass.sum()) * 1000.0
        held = fast._held(mesh.nodes, setup.constraints)
        wanted = p.modes if held else p.modes + 6  # los movimientos libres a 0 Hz ocupan los primeros
        job.progress(0.12, f"Calculando frecuencias ({len(mesh.tets):,} elementos)".replace(",", " "))
        evals, freqs, shapes, _ = _solve_frequency(ccx.path, mesh, setup.constraints, material.young, material.poisson,
                                                   density * 1e-12, attached_ton, wanted, work, job, (0.15, 0.90),
                                                   f"Calculando {len(mesh.tets):,} elementos".replace(",", " "))
        job.check()
        max_eig = max((abs(v) for v in evals), default=0.0)
        zero = [i for i, v in enumerate(evals) if max_eig <= 0 or abs(v) <= ZERO_RATIO * max_eig]
        if max_eig > 0 and any(v < -ZERO_RATIO * max_eig and i not in zero for i, v in enumerate(evals)):
            warnings.append("Hay un modo con autovalor negativo: la pieza o el modelo tienen una inestabilidad; las frecuencias no son de fiar.")
        chosen = [i for i in range(len(freqs)) if i not in zero]
        if len(chosen) > p.modes:
            chosen = chosen[: p.modes]
        if not chosen:
            raise A3DError("no_modes", "No se obtuvo ningún modo de vibración: la pieza no tiene rigidez o masa utilizables.",
                           status=422, hint="Revisa el material, la densidad y las fijaciones.")
        if len(chosen) < p.modes:
            warnings.append(f"Solo se obtuvieron {len(chosen)} modos de vibración de los {p.modes} pedidos: la malla tiene pocos grados de libertad.")
        surface = np.unique(mesh.tris)
        mode_rows: list[dict[str, Any]] = []
        shape_rows: list[tuple[str, float, str, np.ndarray]] = []
        raw_freqs: list[float] = []
        effective_rows: list[np.ndarray] = []
        # Ordenar por frecuencia por si CalculiX los entrega en otro orden.
        chosen.sort(key=lambda i: abs(freqs[i]))
        for number, mode_index in enumerate(chosen, 1):
            job.check()
            frequency = abs(float(freqs[mode_index]))
            u = np.asarray(shapes[mode_index], float).copy()
            if not np.isfinite(u).all():
                raise A3DError("solver_failed", "CalculiX devolvió una forma de modo con valores no válidos.", status=500)
            norms = np.linalg.norm(u[surface], axis=1)
            scale = float(norms.max(initial=0.0))
            if scale <= 1e-30:
                continue
            peak_surface = int(surface[int(np.argmax(norms))])
            # Signo estable: el eje local dominante del punto que más se mueve, positivo.
            dominant = int(np.argmax(np.abs(u[peak_surface])))
            if u[peak_surface, dominant] < 0:
                u = -u
            # Normalizada en la superficie que se guarda: máximo exactamente 1.
            surface_scale = float(np.linalg.norm(u[surface], axis=1).max(initial=0.0))
            u = u / surface_scale
            point = mesh.nodes[peak_surface]
            world_point = to_world(part, point) + np.asarray(part.pose.position, float)
            direction, words = _direction_words(part, u[peak_surface])
            effective_kg, moving_kg = _effective_mass(nodal_mass, u, part)
            effective_rows.append(effective_kg)
            mode_rows.append({
                "mode": number, "frequency_hz": _sig(frequency, 6), "period_ms": _sig(1000.0 / frequency, 4) if frequency else None,
                "description": f"Se mueve {words}; el punto que más se mueve está en {[round(float(v), 3) for v in world_point]} mm del mundo.",
                "direction": [round(float(v), 4) + 0.0 for v in direction], "direction_text": words,
                "point": [round(float(v), 4) + 0.0 for v in point], "world_point": [round(float(v), 3) + 0.0 for v in world_point],
                "mass_kg": {"x": 0.0, "y": 0.0, "z": 0.0}, "effective_mass_kg": {"x": 0.0, "y": 0.0, "z": 0.0}, "mass_percent": {"x": 0.0, "y": 0.0, "z": 0.0},
                "mass_moving_kg": _sig(moving_kg, 5), "shape_max": 1.0, "degenerate": False, "_hz": frequency,
            })
            raw_freqs.append(frequency)
            shape_rows.append((f"Modo {number}", frequency, "Hz", u))
        if not mode_rows:
            raise A3DError("no_modes", "Las formas de modo salieron vacías.", status=500)
        # La suma de masa arrastrada no puede pasar de la masa total (redondeos o modos no exactamente ortogonales).
        totals = np.sum(effective_rows, axis=0)
        for axis in range(3):
            if totals[axis] > total_mass_kg > 0:
                for row in effective_rows:
                    row[axis] *= total_mass_kg / totals[axis]
        for row, effective_kg in zip(mode_rows, effective_rows, strict=True):
            masses_kg = {"x": _sig(float(effective_kg[0]), 5), "y": _sig(float(effective_kg[1]), 5), "z": _sig(float(effective_kg[2]), 5)}
            row["mass_kg"] = masses_kg
            row["effective_mass_kg"] = dict(masses_kg)
            row["mass_percent"] = {k: _sig(100.0 * v / total_mass_kg, 4) if total_mass_kg else 0.0 for k, v in masses_kg.items()}
        # Pares degenerados: misma frecuencia dentro de un 0,5 %.
        for i, a in enumerate(mode_rows):
            pair = [b["mode"] for j, b in enumerate(mode_rows) if j != i and abs(b["_hz"] - a["_hz"]) <= 0.005 * max(a["_hz"], 1e-12)]
            if pair:
                a["degenerate"] = True
                a["note"] = f"Tiene casi la misma frecuencia que el modo {', '.join(map(str, pair))}: la dirección es arbitraria dentro del par."
        # Modos de 0 Hz: no son vibración.
        n_zero = len(zero)
        rigid_note = None
        if n_zero:
            if p.free:
                rigid_note = f"Pieza suelta: se separaron {n_zero} modos de 0 Hz (moverse entera) y no se cuentan como vibración."
                assumptions.append(rigid_note)
            else:
                rigid_note = (f"La pieza no está totalmente sujeta: quedan {n_zero} movimiento(s) libre(s) a 0 Hz (gira o desliza entera). "
                              "No son vibración; fíjala si quieres la frecuencia real.")
                warnings.insert(0, rigid_note)
        elif not p.free:
            rigid_note = None
        else:
            rigid_note = "Pieza suelta: no se encontraron modos de 0 Hz; revisa si la malla tiene masa suficiente."
            warnings.append(rigid_note)
        # Materiales especiales y tipo de pieza
        is_mesh = geo.source == "mesh"
        draft_reasons = []
        if is_mesh:
            draft_reasons.append("Pieza de malla triangular: la forma es aproximada y las frecuencias dependen de la malla.")
            warnings.append("La pieza es una malla de triángulos: la forma es aproximada, no viene de superficies exactas. "
                            "Toma las frecuencias como borrador, no como certificación.")
        if family(material.id) in ELASTOMERS:
            draft_reasons.append("Caucho o TPU: el módulo lineal solo vale para movimientos pequeños.")
            warnings.append("Es un material muy elástico (caucho o TPU): la rigidez lineal solo vale para movimientos pequeños; "
                            "la frecuencia calculada es orientativa y sale como borrador.")
        if p.quality == "draft":
            draft_reasons.append("Calculado con calidad borrador: la malla es gruesa y las frecuencias son orientativas.")
        if clipped or mesh.coarsened:
            warnings.append("La malla se ha limitado para que quepa en memoria: los detalles pequeños quedan peor resueltos.")
        if mass_details:
            warnings.append("La masa se reparte en las caras como masa sin rigidez; si el centro real (motor, pinza) queda lejos de ellas, "
                            "su giro no se cuenta.")
            for item in mass_details:
                if item["center_distance_mm"] is not None and item["center_distance_mm"] > max(mesh.size, 1.0):
                    warnings.append(f"El centro de «{item['name']}» está a {item['center_distance_mm']:.1f} mm de sus caras: "
                                    "su inercia de giro no se cuenta.")
        if layer_normal(doc, effective):
            warnings.append("Pieza impresa: la rigidez real depende de la dirección de las capas; el cálculo la trata como maciza e isótropa.")
        # Fuentes del usuario y de la simulación
        warnings.extend(motion_notes)
        crossings, near, resonance_warnings = _resonance_warnings(mode_rows, [*parsed_sources, *motion_sources])
        warnings = [*resonance_warnings, *warnings]
        assumptions += [
            "La forma de un modo no tiene tamaño: se guarda normalizada con máximo 1 y no es un desplazamiento en mm ni da tensiones.",
            "No se conoce el amortiguamiento: se avisa de una resonancia, pero no se dice cuánto se moverá.",
            "Las fijaciones se suponen perfectamente rígidas; las reales ceden y la frecuencia real suele salir más baja.",
            "Pieza maciza, de material uniforme e igual en todas direcciones.",
            f"Se avisa de una fuente cercana cuando está a menos del {NEAR_PERCENT:g} % de la frecuencia de un modo.",
            "Densidad usada: " + f"{density:g} kg/m³ ({density * 1e-12:.4g} ton/mm³); unidades mm, N, MPa.",
        ]
        if mass_details:
            assumptions.append("Cada masa se reparte como masa puntual en los nodos de sus caras, sin añadir rigidez ni inercia de giro.")
        if family(material.id) in ELASTOMERS:
            assumptions.append("Caucho o TPU: módulo de Young nominal a pequeñas deformaciones; en la realidad la respuesta no es lineal.")
        if is_mesh:
            assumptions.append("Geometría de malla triangular: las zonas son aproximadas y el contorno no es exacto como en un STEP.")
        summary: dict[str, Any] = {
            "kind": "modes", "study": study.id if study else None, "title": study.name if study else f"{part.name} (suelta)",
            "part": part.id, "part_name": part.name, "material": material.id, "material_name": material.name,
            "model": "linear", "quality": p.quality, "draft": p.quality == "draft" or is_mesh or family(material.id) in ELASTOMERS,
            **({"draft_reason": " ".join(draft_reasons)} if draft_reasons else {}),
            "free": bool(p.free), "density_kg_m3": _sig(density, 6), "density_ton_mm3": f"{density * 1e-12:.4g}",
            "total_mass_kg": _sig(total_mass_kg, 6), "volume_mm3": _sig(mesh_volume, 6),
            "rigid_modes": n_zero, "rigid_note": rigid_note,
            "first_mode_hz": mode_rows[0]["frequency_hz"], "near_threshold_percent": NEAR_PERCENT, "near_percent": NEAR_PERCENT,
            "modes": [{k: v for k, v in row.items() if not k.startswith("_")} for row in mode_rows],
            "resonances": near, "crossings": crossings,
            "sources": [{"name": s["name"], "unit": s["unit"] if "unit" in s else ("rpm" if s["kind"] == "rpm" else "Hz"),
                         "low": s["low"], "high": s["high"], "orders": s["orders"], "origin": s["origin"]} for s in [*parsed_sources, *motion_sources]],
            **({"motion": motion_info} if motion_info is not None else {}),
            "max_von_mises": None, "max_displacement": None, "factor": None,
            "mesh": msh.summary(mesh), "warnings": warnings, "assumptions": assumptions,
            "shape_scale": "normalizado, máximo 1 (relativo, sin unidades)",
            "physical_test": ("Sujeta la pieza como en el cálculo, dale un golpe suave o hazla vibrar con un motor y mide la frecuencia con un acelerómetro o el móvil. "
                              "La sujeción real cede y la frecuencia medida suele salir algo más baja. Con masas encima, pésalas y repite."),
        }
        summary["seconds"] = round(time.monotonic() - started, 1)
        summary["tools"] = {"gmsh": gmsh.version, "calculix": ccx.version}
        definition = {"origin": "modes", "part": part.id, "study": study.id if study else None, "free": bool(p.free),
                      "masses": [{"name": item.name, "kg": item.kg, "faces": list(item.faces),
                                  "center": list(item.center) if item.center is not None else None} for item in masses_in],
                      "sources": [s if isinstance(s, dict) else s.model_dump() for s in p.sources], "quality": p.quality, "modes": p.modes,
                      "run": p.run}
        design = _design_key(doc, part, study, p.free, definition["masses"], density, material)
        job.check()
        job.progress(0.94, "Guardando el resultado")
        rid, created = new_id("res"), time.time()
        head = {"id": rid, "title": summary["title"], "created": created, "design": design, "definition": definition,
                "geometry": geo.id, "summary": summary,
                **({"motion_run": p.run} if p.run else {})}
        raw = results.encode(head, mesh.nodes, np.zeros_like(mesh.nodes), [], mesh.tris, mesh.tri_face, [f.id for f in geo.faces],
                             shapes=shape_rows)
        with ctx.app.bus.lock:
            if ctx.app.project is not project:
                raise A3DError("project_changed", "Se abrió otro proyecto mientras se calculaba.", hint="Vuelve a calcular.")
            project.results[results.PREFIX + rid] = raw
            old = sorted((h["created"], k) for k, h in _heads(ctx.app))
            for _, k in old[:-KEEP]:
                del project.results[k]
            project.touch()
            session = project.session.model_copy(deep=True)
            if not study or session.ext.get("fea", {}).get("study", study.id) == study.id:
                session.ext["fea"] = {**session.ext.get("fea", {}), **({"study": study.id} if study else {}), "result": rid}
                ctx.app.set_session(session, ctx.actor)
        ctx.app.publish_project(ctx.actor)
        ctx.emit("fea.finished", {"result": rid, "study": study.id if study else None})
        job.progress(1.0, "Frecuencias calculadas")
        return {"result": rid, **summary}
    finally:
        shutil.rmtree(work, ignore_errors=True)


def get_study_for_modes(ctx: Context, sid: str | None) -> Study:
    """Como study.get_study, pero con una salida que recuerda que existe free=true."""
    from ...core.errors import NotFound
    from .study import active_id

    every = studies(ctx.doc)
    chosen = sid or active_id(ctx)
    if chosen is None:
        raise A3DError("no_study", "Todavía no hay ningún estudio de resistencia.", status=404,
                       hint="Crea uno con fea.create_study, o usa free=true para la pieza suelta.")
    if chosen not in every:
        raise NotFound("study", chosen, list(every))
    return every[chosen]


__all__ = ["ModesParams", "design_key_for", "modes"]
