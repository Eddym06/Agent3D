"""Calor estacionario y tensión por dilatación: conducción en memoria (scipy) y paso mecánico con CalculiX (*EXPANSION).

Unidades internas: mm, N, MPa y mW (1 W = 1000 mW). La conductividad W/m·K es el mismo número en mW/mm·K;
el enfriamiento h en W/m²·K se multiplica por 1e-3 para mW/mm²·K. El cálculo es estacionario: da la temperatura
final, no cuánto tarda. La tensión es elástica y descuenta la dilatación libre; no se calcula radiación ni
movimiento del aire, y el contacto entre piezas no entra.
"""

from __future__ import annotations

import math
import shutil
import tempfile
import time
from hashlib import sha256
from pathlib import Path
from typing import Any

import numpy as np
import scipy.sparse as sp
from pydantic import Field, ValidationError
from scipy.sparse.linalg import cg, spsolve
from scipy.spatial import cKDTree

from ...core.bus import Context, Params, command
from ...core.errors import A3DError
from ...core.materials import PRINTED, family, thermal_of
from ...core.models import Document, Material
from . import fast, modal, solver, tools
from . import mesh as msh
from .buckling import _material_factor
from .run import Quality, Setup, _mesh, _sig, analyse, check_held, prepare, von_mises
from .study import get_study, layer_normal, material_of, studies, to_world, usable

ABSOLUTE_ZERO = -273.15


class HeatCondition(Params):
    faces: list[str] = Field(default_factory=list, description="Caras donde actúa")
    temperature: float | None = Field(None, description="Temperatura fija, °C")
    power_w: float | None = Field(None, description="Potencia total que entra por sus caras, W; negativa si sale")
    air_temperature: float | None = Field(None, description="Temperatura del aire alrededor, °C")
    h: float | None = Field(None, description="Enfriamiento del aire, W/m²·K")


class ThermalParams(Params):
    study: str | None = Field(None, description="Estudio (sujeciones y cargas); o usa part")
    part: str | None = Field(None, description="Pieza suelta: solo temperatura y dilatación libre")
    heat: list[dict[str, Any]] = Field([], description="Condiciones: [{faces, temperature} °C | {faces, power_w} W total, negativo si sale | "
                                                     "{faces, air_temperature, h} °C y W/m²·K]")
    ambient: float = Field(20.0, description="Temperatura sin tensión, °C")
    quality: Quality = Field("normal", description="Como en fea.solve")
    conductivity: float | None = Field(None, description="W/m·K; si el material no está en la tabla")
    expansion: float | None = Field(None, description="1/K; si el material no está en la tabla")
    specific_heat: float | None = Field(None, description="J/kg·K; no se usa en régimen estacionario")
    softening: float | None = Field(None, description="°C; temperatura a la que se ablanda")


def _temperature(value: float, what: str) -> float:
    value = float(value)
    if not math.isfinite(value) or value < ABSOLUTE_ZERO - 1e-9:
        raise A3DError("thermal_condition_invalid", f"La {what} de {value:g} °C está por debajo del cero absoluto ({ABSOLUTE_ZERO:g} °C).",
                       status=422, hint="Usa temperaturas en °C mayores o iguales que -273,15.")
    return value


def _conditions(raws: list[Any], geo: Any) -> list[dict[str, Any]]:
    if not raws:
        raise A3DError("no_heat", "No hay ninguna condición de calor.", status=422,
                       hint="Pasa `heat` con al menos una condición: temperatura fija, potencia o aire alrededor.")
    known = {f.id for f in geo.faces}
    out: list[dict[str, Any]] = []
    fixed_by_face: dict[str, float] = {}
    for i, raw in enumerate(raws, 1):
        try:
            item = raw if isinstance(raw, HeatCondition) else HeatCondition.model_validate(raw)
        except ValidationError as exc:
            raise A3DError("thermal_condition_invalid", f"La condición de calor {i} no se entiende.", status=422,
                           hint="Cada condición lleva `faces` y una sola de: `temperature` (°C), `power_w` (W) o `air_temperature` con `h` (W/m²·K).",
                           details={"condition": raw}) from exc
        faces = list(dict.fromkeys(item.faces or []))
        if not faces:
            raise A3DError("no_faces", f"Falta elegir caras para la condición de calor {i}.", status=422,
                           hint="Los ids salen de measure.entities o de project.get_state con faces=true.", details={"condition": i})
        missing = [f for f in faces if f not in known]
        if missing:
            raise A3DError("face_not_found", f"La cara «{missing[0]}» de la condición de calor {i} no existe.", status=422,
                           hint="Consulta las caras vigentes con measure.entities; la pieza pudo cambiar.",
                           details={"missing": missing, "known": sorted(known)[:80]})
        kinds = [k for k, on in (("temperature", item.temperature is not None), ("power", item.power_w is not None),
                                 ("air", item.air_temperature is not None or item.h is not None)) if on]
        if len(kinds) != 1:
            raise A3DError("thermal_condition_invalid",
                           f"La condición de calor {i} debe llevar una sola de temperatura fija, potencia o aire"
                           + (f": lleva {', '.join(kinds)}." if kinds else "."), status=422,
                           hint="Usa {faces, temperature}, {faces, power_w} o {faces, air_temperature, h}, no varias a la vez.",
                           details={"condition": raw})
        kind = kinds[0]
        if kind == "temperature":
            value = _temperature(item.temperature, "temperatura fija")
            for face in faces:
                if face in fixed_by_face and abs(fixed_by_face[face] - value) > 1e-9:
                    raise A3DError("thermal_conflict",
                                   f"La cara «{face}» tiene dos temperaturas fijas distintas ({fixed_by_face[face]:g} y {value:g} °C).",
                                   status=422, hint="Deja una sola temperatura por cara o separa las zonas.",
                                   details={"face": face, "temperatures": sorted({fixed_by_face[face], value})})
                fixed_by_face[face] = value
            out.append({"kind": kind, "faces": faces, "temperature": value})
        elif kind == "power":
            value = float(item.power_w)
            if not math.isfinite(value):
                raise A3DError("thermal_condition_invalid", f"La potencia de la condición {i} no es un número válido.", status=422,
                               hint="Pasa `power_w` en W; negativa si sale calor.")
            out.append({"kind": kind, "faces": faces, "power_w": value})
        else:
            if item.air_temperature is None or item.h is None:
                raise A3DError("thermal_condition_invalid",
                               f"La condición de aire {i} necesita `air_temperature` y `h`.", status=422,
                               hint="Pasa temperatura del aire en °C y h en W/m²·K (aire quieto 5–10; ventilador 25–100).",
                               details={"condition": raw})
            air = _temperature(item.air_temperature, "temperatura del aire")
            h = float(item.h)
            if not math.isfinite(h) or h <= 0:
                raise A3DError("thermal_condition_invalid",
                               f"El enfriamiento h de la condición {i} es {h:g} W/m²·K: negativo o cero no vale.", status=422,
                               hint="Pasa h en W/m²·K mayor que cero (aire quieto 5–10; ventilador 25–100).", details={"h": h})
            out.append({"kind": kind, "faces": faces, "air_temperature": air, "h": h})
    if not any(c["kind"] in ("temperature", "air") for c in out):
        raise A3DError("no_heat_outlet", "Solo hay potencia y ninguna salida de calor: no hay equilibrio.", status=422,
                       hint="Añade una condición con `temperature` (temperatura fija) o con `air_temperature` y `h` (aire alrededor).")
    return out


def _properties(material: Material, p: ThermalParams) -> dict[str, Any]:
    base = thermal_of(material.id, material.name)
    source = base.pop("source", None) if base else None
    props = dict(base or {})
    overridden = []
    for key in ("conductivity", "expansion", "specific_heat", "softening"):
        value = getattr(p, key)
        if value is not None:
            number = _temperature(value, "temperatura de ablandamiento") if key == "softening" else float(value)
            if not math.isfinite(number):
                raise A3DError("thermal_condition_invalid", f"El valor de `{key}` no es un número válido.", status=422)
            props[key] = number
            overridden.append(key)
    if "conductivity" in props and props["conductivity"] <= 0:
        raise A3DError("thermal_condition_invalid", "La conductividad debe ser mayor que cero (W/m·K).", status=422,
                       hint="Pasa `conductivity` positiva o elige un material del catálogo.", details={"conductivity": props.get("conductivity")})
    if "specific_heat" in props and props["specific_heat"] <= 0:
        raise A3DError("thermal_condition_invalid", "El calor específico debe ser mayor que cero (J/kg·K).", status=422)
    required = [k for k in ("conductivity", "expansion", "softening") if k not in props]
    if required:
        names = {"conductivity": "conductividad (W/m·K)", "expansion": "dilatación (1/K)", "softening": "temperatura de ablandamiento (°C)"}
        raise A3DError("thermal_properties_missing",
                       f"A «{material.name}» le faltan propiedades térmicas: {', '.join(names[k] for k in required)}.", status=422,
                       hint="Pásalas en la llamada: `conductivity` (W/m·K), `expansion` (1/K), `softening` (°C); `specific_heat` (J/kg·K) es opcional aquí, o elige un material del catálogo.",
                       details={"material": material.id, "missing": required})
    if overridden:
        props["source"] = (f"Dada en la llamada ({', '.join(overridden)}); tabla: {source}" if source else "Dada en la llamada")
    else:
        props["source"] = source or "Valor nominal típico"
    return props


def _shape_values() -> np.ndarray:
    """Funciones de forma de C3D10 en los cuatro puntos de Gauss de `fast`, en el orden de CalculiX."""
    out = []
    for r, s, t in fast.GAUSS:
        b = [1 - r - s - t, r, s, t]
        out.append([b[i] * (2 * b[i] - 1) for i in range(4)] + [4 * b[0] * b[1], 4 * b[1] * b[2], 4 * b[2] * b[0],
                                                                 4 * b[0] * b[3], 4 * b[1] * b[3], 4 * b[2] * b[3]])
    return np.array(out)


def _balance(a: sp.csr_matrix, rhs: np.ndarray, job: Any) -> np.ndarray:
    """Gradiente conjugado: la matriz es simétrica y positiva. Factorizarla pide varios GB en una malla normal."""
    scale = 1 / a.diagonal()
    found, wrong = cg(a, rhs, x0=np.full(len(rhs), float(rhs.sum() / a.sum())) if abs(a.sum()) > 1e-9 * a.diagonal().sum() else None,
                      rtol=1e-10, maxiter=20_000, M=sp.diags(scale), callback=lambda _: job.check())
    return spsolve(a.tocsc(), rhs) if wrong else found


def _conduct(mesh: msh.TetMesh, geo: Any, k: float, soft_limit: float, conditions: list[dict[str, Any]], job: Any) -> tuple[np.ndarray, np.ndarray, float]:
    """Temperatura por nodo (°C), calor (W) de cada condición (positivo entra) y % de volumen que se ablanda."""
    n = len(mesh.nodes)
    grads, weights = fast._shapes(mesh.nodes, mesh.tets)
    if float(weights.min()) <= 0:
        raise A3DError("mesh_quality", "La malla tiene tetraedros del revés y no se puede calcular la conducción.", status=422,
                       hint="Prueba otra calidad o repara la pieza.")
    job.check()
    ke = k * np.einsum("eg,egai,egbi->eab", weights, grads, grads, optimize=True)
    rows = np.repeat(mesh.tets, len(mesh.tets[0]), axis=1).ravel().astype(np.int32)
    cols = np.tile(mesh.tets, (1, len(mesh.tets[0]))).ravel().astype(np.int32)
    matrix = sp.coo_matrix((ke.reshape(-1), (rows, cols)), shape=(n, n)).tocsc()
    b = np.zeros(n)
    index = {f.id: i for i, f in enumerate(geo.faces)}
    fixed_groups: list[tuple[dict[str, Any], np.ndarray]] = []
    for cond in conditions:
        tris = np.vstack([mesh.face_tris(index[f]) for f in cond["faces"]])
        cond["_tris"] = tris
        if cond["kind"] == "power":
            shape, _, _, area = msh.surface_quadrature(mesh.nodes, tris)
            total = float(area.sum())
            if total <= 0:
                raise A3DError("thermal_condition_invalid", "Una condición de potencia está en una cara sin área.", status=422)
            flux = cond["power_w"] * 1000.0 / total  # W → mW; mW/mm²
            np.add.at(b, tris, flux * np.einsum("qn,kq->kn", shape, area))
            cond["_flow_w"] = cond["power_w"]
        elif cond["kind"] == "air":
            shape, _, _, area = msh.surface_quadrature(mesh.nodes, tris)
            h_mm = cond["h"] * 1e-3  # W/m²·K = 1e-3 mW/mm²·K
            local = np.einsum("qn,qm,kq->knm", shape, shape, area)
            rr = np.repeat(tris, 6, axis=1).ravel().astype(np.int32)
            cc = np.tile(tris, (1, 6)).ravel().astype(np.int32)
            matrix = matrix + sp.coo_matrix((h_mm * local.reshape(-1), (rr, cc)), shape=(n, n)).tocsc()
            np.add.at(b, tris, h_mm * cond["air_temperature"] * np.einsum("qn,kq->kn", shape, area))
            cond["_shape"], cond["_area"], cond["_h_mm"] = shape, area, h_mm
        else:
            fixed_groups.append((cond, np.unique(tris)))
    fixed: dict[int, float] = {}
    owners: dict[int, int] = {}
    for cond, nodes in fixed_groups:
        value = cond["temperature"]
        for node in nodes.tolist():
            if node in fixed and abs(fixed[node] - value) > 1e-6:
                raise A3DError("thermal_conflict",
                               f"Dos temperaturas fijas distintas ({fixed[node]:g} y {value:g} °C) se tocan en un mismo nodo.", status=422,
                               hint="Deja una sola temperatura por zona o separa las caras con temperatura fija.")
            fixed[node] = value
            owners[node] = owners.get(node, 0) + 1
    fixed_ids = np.array(sorted(fixed), dtype=np.int64)
    T = np.zeros(n)
    if len(fixed_ids):
        T[fixed_ids] = np.array([fixed[int(i)] for i in fixed_ids], float)
    free = np.ones(n, bool)
    free[fixed_ids] = False
    if free.any():
        a = matrix.tocsc()
        rhs = b[free].copy()
        if len(fixed_ids):
            rhs -= a[free][:, fixed_ids] @ T[fixed_ids]
        job.check()
        try:
            T[free] = _balance(a[free][:, free].tocsr(), rhs, job)
        except (ValueError, RuntimeError, np.linalg.LinAlgError) as exc:
            raise A3DError("solver_failed", "No se pudo resolver la conducción del calor.", status=500,
                           hint="Revisa las condiciones de calor y la malla.", details=str(exc)) from exc
    if not np.isfinite(T).all():
        raise A3DError("solver_failed", "La conducción del calor dio temperaturas no válidas.", status=500,
                       hint="Revisa las condiciones de calor y la malla.")
    residual = matrix @ T - b  # mW; en los nodos fijos es el calor que aporta ese contorno
    for cond, nodes in fixed_groups:
        share = np.array([1.0 / owners[int(node)] for node in nodes])
        cond["_flow_w"] = float(np.sum(residual[nodes] * share) / 1000.0)
    for cond in conditions:
        if cond["kind"] == "air":
            shape, area, h_mm, tris = cond["_shape"], cond["_area"], cond["_h_mm"], cond["_tris"]
            at_points = np.einsum("qn,kn->kq", shape, T[tris])
            cond["_flow_w"] = float(h_mm * np.sum(area * (cond["air_temperature"] - at_points)) / 1000.0)
    gauss = np.einsum("gn,en->eg", _shape_values(), T[mesh.tets])
    total_volume = float(weights.sum())
    hot = 100.0 * float(weights[gauss > soft_limit].sum()) / total_volume if total_volume > 0 else 0.0
    return T, np.array([c["_flow_w"] for c in conditions], float), hot


def _minimal_constraints(nodes: np.ndarray) -> dict[int, np.ndarray]:
    """Tres apoyos mínimos (3-2-1) orientados con la pieza: dejan dilatar libre sin girar la solución."""
    span = np.ptp(nodes, axis=0)
    n0 = int(np.argmin(nodes[:, int(np.argmax(span))]))
    d0 = nodes[n0]
    n1 = int(np.argmax(np.linalg.norm(nodes - d0, axis=1)))
    v1 = nodes[n1] - d0
    v1 = v1 / max(float(np.linalg.norm(v1)), 1e-30)
    rows1 = np.linalg.svd(v1[None, :], full_matrices=True)[2][1:]
    rel = nodes - d0
    n2 = int(np.argmax(np.linalg.norm(rel - np.outer(rel @ v1, v1), axis=1)))
    normal = np.cross(v1, nodes[n2] - d0)
    size = float(np.linalg.norm(normal))
    if size <= 1e-12:
        raise A3DError("mesh_degenerate", "La malla no tiene volumen suficiente para apoyar la dilatación.", status=422)
    return {n0: np.eye(3), n1: rows1, n2: (normal / size)[None, :]}


def _rigid_matrix(nodes: np.ndarray, constraints: dict[int, np.ndarray]) -> np.ndarray:
    """Filas de las fijaciones sobre los seis movimientos de sólido rígido [traslación, giro]."""
    center, scale = nodes.mean(axis=0), max(float(np.ptp(nodes, axis=0).max()), 1e-6)
    rows = []
    for node, raw in constraints.items():
        r = (nodes[node] - center) / scale
        for d in np.atleast_2d(raw):
            d = np.asarray(d, float)
            rows.append(np.concatenate([d, np.cross(r, d)]))
    return np.array(rows) if rows else np.zeros((0, 6))


def _null_basis(matrix: np.ndarray) -> np.ndarray:
    if not len(matrix):
        return np.eye(6)
    _, s, vt = np.linalg.svd(matrix, full_matrices=True)
    rank = int((s > 1e-7 * max(float(s[0]), 1e-12)).sum())
    return vt[rank:].T


def _complete_constraints(nodes: np.ndarray, constraints: dict[int, np.ndarray]) -> tuple[dict[int, np.ndarray], int]:
    """Completa con apoyos mínimos los movimientos de sólido rígido que falten; no cambia la tensión."""
    out = {int(k): np.atleast_2d(np.asarray(v, float)) for k, v in constraints.items()}
    null = _null_basis(_rigid_matrix(nodes, out))
    if null.shape[1] == 0:
        return out, 0
    span = np.ptp(nodes, axis=0)
    n0 = int(np.argmin(nodes[:, int(np.argmax(span))]))
    d0 = nodes[n0]
    n1 = int(np.argmax(np.linalg.norm(nodes - d0, axis=1)))
    v1 = nodes[n1] - d0
    v1 = v1 / max(float(np.linalg.norm(v1)), 1e-30)
    rel = nodes - d0
    n2 = int(np.argmax(np.linalg.norm(rel - np.outer(rel @ v1, v1), axis=1)))
    center, scale = nodes.mean(axis=0), max(float(np.ptp(nodes, axis=0).max()), 1e-6)
    added = 0
    for node in (n0, n1, n2):
        r = (nodes[node] - center) / scale
        for d in np.eye(3):
            if null.shape[1] == 0:
                return out, added
            row = np.concatenate([d, np.cross(r, d)])
            if float(np.linalg.norm(null.T @ row)) <= 1e-6 * max(float(np.linalg.norm(row)), 1.0):
                continue
            out[node] = np.vstack([out[node], d[None, :]]) if node in out else d[None, :]
            added += 1
            null = _null_basis(_rigid_matrix(nodes, out))
    if null.shape[1]:
        raise A3DError("mesh_degenerate", "La malla no permite apoyar la pieza para calcular la dilatación.", status=422)
    return out, added


def _settle(nodes: np.ndarray, held: dict[int, np.ndarray], move: np.ndarray) -> np.ndarray:
    """Quita el giro y el traslado que las sujeciones de verdad dejan libres: dependían de dónde se puso el apoyo de más."""
    free = _null_basis(_rigid_matrix(nodes, held))
    r = (nodes - nodes.mean(axis=0)) / max(float(np.ptp(nodes, axis=0).max()), 1e-6)
    ways = np.stack([free[:3, i] + np.cross(free[3:, i], r) for i in range(free.shape[1])], axis=-1).reshape(-1, free.shape[1])
    return move - (ways @ np.linalg.lstsq(ways, move.ravel(), rcond=None)[0]).reshape(-1, 3)


def _peak(values: np.ndarray, mask: np.ndarray | None = None) -> tuple[float, int] | None:
    if mask is not None and not mask.any():
        return None
    v = values if mask is None else np.where(mask, values, -np.inf)
    node = int(np.argmax(v))
    return float(values[node]), node


def _spot(mesh: msh.TetMesh, geo: Any, owner: np.ndarray, part: Any, node: int, value: float, unit: str) -> dict[str, Any]:
    x = mesh.nodes[node]
    face = int(owner[node])
    return {"value": _sig(value, 5), "unit": unit, "point": [round(float(v), 4) + 0.0 for v in x],
            "world_point": [round(float(v), 3) + 0.0 for v in to_world(part, x) + np.array(part.pose.position)],
            "face": geo.faces[face].id if face >= 0 else None}


def design_key_for(doc: Document, definition: dict[str, Any]) -> str | None:
    """Huella del diseño y las condiciones de calor; None si falta la pieza, el estudio o el material."""
    part = doc.parts.get(definition.get("part") or "")
    if part is None:
        return None
    study = None
    if definition.get("study"):
        study = studies(doc).get(definition["study"])
        if study is None:
            return None
    material = material_of(doc, study) if study else doc.materials.get(part.material or "")
    if material is None:
        return None
    base = thermal_of(material.id, material.name) or {}
    props = {k: base.get(k) for k in ("conductivity", "expansion", "specific_heat", "softening")}
    for key in ("conductivity", "expansion", "specific_heat", "softening"):
        if definition.get(key) is not None:
            props[key] = definition[key]
    heat = [(c.get("kind"), tuple(c.get("faces") or []), c.get("temperature"), c.get("power_w"), c.get("air_temperature"), c.get("h"))
            for c in definition.get("heat") or []]
    rows = [part.geometry, material.id, material.young, material.poisson, material.yield_strength, material.ultimate_strength,
            material.density, props, definition.get("ambient"), heat,
            study.model if study else None, study.gravity if study else None,
            [(f.kind, tuple(sorted(f.faces))) for f in study.fixtures] if study else None,
            [(x.kind, tuple(sorted(x.faces)), x.value, x.direction) for x in study.loads] if study else None]
    return sha256(repr(rows).encode()).hexdigest()[:16]


@command("fea.thermal", "Calor: temperatura y tensión por dilatación", kind="control", job=True, targets=lambda p: [p.part] if p.part else [],
         examples=[{"study": "st_1a2b3c4d", "heat": [{"faces": ["f_9c8b7a6d"], "temperature": 70}, {"faces": ["f_1a2b3c4d"], "air_temperature": 20, "h": 10}]},
                   {"part": "p_1a2b3c4d", "heat": [{"faces": ["f_9c8b7a6d"], "power_w": 5}, {"faces": ["f_1a2b3c4d"], "air_temperature": 20, "h": 10}]}])
def thermal(ctx: Context, p: ThermalParams) -> dict[str, Any]:
    """Calcula la temperatura final (régimen estacionario) de una pieza con condiciones de calor y, con estudio o sujeciones, la tensión y dilatación que produce, sumando las cargas.
    Calor: temperatura fija, potencia (W, negativa si sale) o aire (temperatura °C y h en W/m²·K); sin salida no hay equilibrio.
    Devuelve temperaturas máxima y mínima y dónde, volumen que se ablanda, dilatación, tensión total separada en calor y cargas, factor, calor por condición y balance.
    Se niega sin condiciones de calor, sin salida, con dos temperaturas en la misma cara, cara inexistente, bajo cero absoluto, h negativo, material sin datos térmicos o malla abierta."""
    doc, job, project = ctx.doc, ctx.job, ctx.app.project
    started = time.monotonic()
    if p.part and p.study:
        raise A3DError("params_invalid", "Pasa `study` o `part`, no los dos.", status=422,
                       hint="Con `study` se usan sus sujeciones y cargas; con `part` solo se calcula el calor y la dilatación libre.")
    if p.part:
        study = None
        part = ctx.part(p.part)
    else:
        study = get_study(ctx, p.study)
        part = ctx.part(study.part)
    ambient = _temperature(p.ambient, "temperatura ambiente (ambient)")
    geo = doc.geometries[part.geometry]
    conditions = _conditions(p.heat, geo)
    material = material_of(doc, study) if study else doc.materials.get(part.material or "")
    if material is None:
        raise A3DError("material_missing", f"«{part.name}» no tiene material asignado.", status=422,
                       hint="Asígnale uno con parts.set_material.", details={"part": part.id})
    props = _properties(material, p)
    usable(doc, part, ctx.geometry)
    if study is not None:
        lost = sorted({f for c in [*study.fixtures, *study.loads] for f in c.faces} - {f.id for f in geo.faces})
        if lost:
            raise A3DError("face_not_found", f"Una fijación o carga del estudio usa una cara que ya no existe: «{lost[0]}».", status=422,
                           hint="La pieza cambió: vuelve a elegir las caras con fea.set_fixture y fea.set_load.", details={"missing": lost})
    is_mesh = geo.source == "mesh"
    if is_mesh:
        job.info.draft = True
        surface = msh.mesh_surface(geo, ctx.geometry.mesh(geo.id, "fine"), job)
        size, clipped = msh.mesh_element_size(surface, p.quality, None)
        msh.check_mesh_thin(surface, size, p.quality, job)
    else:
        surface = None
        size, clipped = msh.element_size(geo, p.quality, None)
    gmsh, ccx = tools.require(ctx.app.home)
    work = Path(tempfile.mkdtemp(prefix="a3d-fea-", dir=ctx.app.home / "cache"))
    warnings: list[str] = []
    assumptions: list[str] = []
    try:
        job.progress(0.02, "Mallando")
        mesh = _mesh(gmsh, ctx, geo, p.quality, work, size, None, None)
        job.check()
        n = len(mesh.nodes)
        job.progress(0.12, "Resolviendo el calor")
        T, flows, thermal_volume = _conduct(mesh, geo, float(props["conductivity"]), float(props["softening"]), conditions, job)
        job.check()
        max_t, max_node = _peak(T)
        min_t, min_node = _peak(-T)
        min_t = -min_t
        softening_exceeded = bool(max_t > float(props["softening"]))
        # Parte mecánica: estudio con sujeciones y cargas, o dilatación libre con apoyos mínimos.
        has_fixtures = bool(study and study.fixtures)
        can_mechanics = bool(material.young and material.poisson is not None)
        if has_fixtures and not can_mechanics:
            raise A3DError("material_incomplete", f"A «{material.name}» le falta el módulo de Young o el de Poisson.", status=422,
                           hint="Elige un material del catálogo o define sus propiedades.")
        setup = None
        rigid_added = 0
        if has_fixtures:
            assert study is not None
            density = part.density or material.density
            setup = prepare(mesh, geo, study, density)
            held_only = setup.constraints
            completed, rigid_added = _complete_constraints(mesh.nodes, setup.constraints)
            if rigid_added:
                if float(np.abs(setup.forces).max(initial=0.0)) > 1e-12:
                    check_held(mesh, setup.constraints, doc, study)  # Con cargas, un apoyo inventado se llevaría parte: se niega como fea.solve
                setup = Setup(completed, setup.owners, setup.forces, setup.applied, setup.weight)
        elif study is not None and (study.loads or study.gravity):
            raise A3DError("no_fixtures", f"El estudio «{study.name}» tiene cargas pero no sujeciones.", status=422,
                           hint="Añade una fijación con fea.set_fixture o usa `part` para solo temperatura.",
                           details={"study": study.id})
        elif can_mechanics:
            setup = Setup(_minimal_constraints(mesh.nodes), {}, np.zeros((n, 3)), np.zeros(3), 0.0)
        thermal_stress = np.zeros((n, 6))
        thermal_disp = np.zeros((n, 3))
        mech_stress = np.zeros((n, 6))
        mech_disp = np.zeros((n, 3))
        thermal_vm = np.zeros(n)
        mechanical_vm = np.zeros(n)
        combined_pass = None
        if setup is not None:
            alpha = float(props["expansion"])
            has_expansion = bool(alpha != 0 and float(np.abs(T - ambient).max(initial=0.0)) > 1e-9)
            has_forces = bool(float(np.abs(setup.forces).max(initial=0.0)) > 1e-12)
            zero_forces = np.zeros((n, 3))
            if has_expansion:
                thermal_setup = Setup(setup.constraints, setup.owners, zero_forces, np.zeros(3), 0.0)
                thermal_case = solver.Problem(mesh.nodes, mesh.tets, young=material.young, poisson=material.poisson, model="linear",
                                              constraints=setup.constraints, forces=zero_forces, expansion=alpha, temperature=T,
                                              initial_temperature=ambient)
                found_t = solver.solve(ccx.path, thermal_case, work, job, share=(0.26, 0.55),
                                       label=f"Calculando dilatación ({len(mesh.tets):,} elementos)".replace(",", " "))
                job.check()
                thermal_pass = analyse(thermal_case, mesh, thermal_setup, found_t)
                thermal_stress, thermal_disp, thermal_vm = thermal_pass.frame.stress, thermal_pass.frame.displacement, thermal_pass.vm
                if rigid_added:
                    thermal_disp = _settle(mesh.nodes, held_only, thermal_disp)
                combined_pass = thermal_pass
            if has_forces:
                mech_case = solver.Problem(mesh.nodes, mesh.tets, young=material.young, poisson=material.poisson, model="linear",
                                           constraints=setup.constraints, forces=setup.forces)
                found_m = solver.solve(ccx.path, mech_case, work, job, share=(0.55, 0.84),
                                       label=f"Calculando las cargas ({len(mesh.tets):,} elementos)".replace(",", " "))
                job.check()
                mech_pass = analyse(mech_case, mesh, setup, found_m)
                mech_stress, mech_disp, mechanical_vm = mech_pass.frame.stress, mech_pass.frame.displacement, mech_pass.vm
                if combined_pass is None:
                    combined_pass = mech_pass
        combined_stress = thermal_stress + mech_stress
        combined_disp = thermal_disp + mech_disp
        combined_vm = von_mises(combined_stress)
        softening_exceeded = bool(max_t > float(props["softening"]))
        # Campos, factores y avisos
        owner = np.full(n, -1)
        owner[mesh.tris] = mesh.tri_face[:, None]
        top_vm = _peak(combined_vm)
        assert top_vm is not None
        top_value, top_node = top_vm
        mesh_dependent = False
        reason = None
        clear = np.ones(n, bool)
        away = None
        if has_fixtures and combined_pass is not None:
            clear = combined_pass.clear
            if clear.any():
                away = _peak(combined_vm, clear)
            if not clear[top_node] and top_value > 0 and away is not None and top_value > 1.05 * away[0]:
                mesh_dependent = True
                held = np.zeros(n, bool)
                held[list(setup.constraints)] = True  # type: ignore[union-attr]
                near = cKDTree(mesh.nodes[held]).query(mesh.nodes[top_node])[0] <= 1.5 * mesh.size
                reason = "fixture" if near else "corner"
                warnings.append("La tensión máxima está en el borde de una fijación: ese pico es en parte del modelo y crece al afinar la malla. Mira también la de lejos."
                                if near else
                                "La tensión máxima está en una esquina viva hacia dentro: en teoría ahí la tensión es infinita y el número depende de la malla. Un radio en esa esquina la baja de verdad.")
        max_disp = _peak(np.linalg.norm(combined_disp, axis=1))
        max_expansion = _peak(np.linalg.norm(thermal_disp, axis=1))
        max_thermal = _peak(thermal_vm)
        max_mech = _peak(mechanical_vm)
        assert max_disp and max_expansion and max_thermal and max_mech
        factor = factor_away = basis = None
        material_warnings: list[str] = []
        if has_fixtures and combined_pass is not None and not softening_exceeded:
            factor, basis, material_warnings = _material_factor(material, combined_stress)
            if factor is not None and mesh_dependent:
                factor_away = _sig(_material_factor(material, combined_stress[clear])[0], 3)
            factor = _sig(factor, 3) if factor is not None else None
        strength = {"yield": material.yield_strength, "ultimate": material.ultimate_strength, "basis": basis}
        # Lo más importante primero
        if softening_exceeded:
            warnings.insert(0, f"El {thermal_volume:.1f} % del volumen supera la temperatura de ablandamiento de «{material.name}» "
                               f"({float(props['softening']):g} °C; máximo {max_t:.4g} °C): ahí el cálculo elástico ya no vale y no se da factor. "
                               "Cambia a otro material, aparta la fuente de calor o añade una vía de escape (aletas, más aire o h mayor).")
        elif max_t > ambient:
            close = float(props["softening"]) - max_t
            if close < 0.1 * max(1.0, float(props["softening"]) - ambient):
                warnings.append(f"La temperatura máxima ({max_t:.4g} °C) está cerca del ablandamiento de «{material.name}» "
                                f"({float(props['softening']):g} °C): el módulo real ya es bastante menor que el de temperatura ambiente.")
        real = factor_away if factor_away is not None else factor
        if real is not None and real < 3:
            warnings.append((f"Se supera el límite del material con el calor y las cargas juntos (factor {real:.3g}): " if real < 1 else
                             f"El factor es {real:.3g}, menor que 3, con el calor y las cargas juntos: ")
                            + "separa la pieza de la fuente, deja holgura para que dilate, usa apoyos deslizantes (slide) o cambia de material.")
        if has_fixtures and setup is not None and float(np.abs(T - ambient).max(initial=0.0)) > 1e-9 and any(f.kind == "fixed" for f in study.fixtures):  # type: ignore[union-attr]
            warnings.append("Una cara fijada del todo no deja dilatarse esa cara: la tensión junto a ella sale exagerada. "
                            "Sujeta solo lo justo o usa `slide` donde apoye.")
        if has_fixtures and rigid_added:
            warnings.append(f"Las sujeciones del estudio no frenaban todos los movimientos: se añadieron {rigid_added} apoyos mínimos para "
                            "quitar el movimiento de sólido rígido; no cambian la tensión.")
        if not has_fixtures and setup is not None:
            warnings.append("Sin sujeciones: se calcula la dilatación libre con apoyos mínimos para quitar los movimientos de sólido rígido. "
                            "La tensión por calor es casi nula salvo que el reparto de temperatura sea muy desigual; no se da factor.")
        printed = family(material.id) in PRINTED or part.supply == "print" or (study is not None and layer_normal(doc, study) is not None)
        if printed:
            warnings.append("Plástico impreso con relleno: conduce menos que macizo y distinto según la dirección, y la rigidez también cambia. "
                            "El cálculo lo trata como macizo e isótropo.")
        warnings.extend(material_warnings)
        flows_in = float(flows[flows > 0].sum())
        flows_out = float(-flows[flows < 0].sum())
        net = flows_in - flows_out
        denominator = max(flows_in, flows_out)
        balance_error = 0.0 if denominator <= 1e-9 else 100.0 * abs(net) / denominator
        if balance_error > 1.0:
            warnings.append(f"El balance de calor no cierra ({balance_error:.1f} %): no te fíes de las temperaturas.")
        if p.quality == "draft":
            warnings.append("Calculado con calidad borrador: la malla es gruesa y el resultado es orientativo.")
        if is_mesh:
            warnings.append("La pieza es una malla de triángulos: la forma es aproximada y la temperatura y las tensiones son orientativas. "
                            "Toma el resultado como borrador, no como certificación.")
        if clipped or mesh.coarsened:
            warnings.append("La malla se ha limitado para que quepa en memoria: los detalles pequeños quedan peor resueltos.")
        if not can_mechanics:
            warnings.append("Falta el módulo de Young: se calcula la temperatura, pero no la dilatación ni la tensión.")
        assumptions += [
            "Régimen estacionario: es la temperatura final que acaba alcanzando, no cuánto tarda en llegar.",
            "Las propiedades térmicas y el módulo de Young son nominales a temperatura ambiente; cerca de ablandarse un plástico pierde casi toda su rigidez.",
            "No se calcula radiación ni el movimiento del aire: h es un dato de quien pregunta (aire quieto 5–10, ventilador 25–100 W/m²·K).",
            "El contacto entre dos piezas no se calcula: el cálculo es de una sola pieza.",
            "Pieza maciza, de material uniforme e igual en todas direcciones.",
            "La tensión es elástica lineal y descuenta la dilatación libre; el total es la suma de los campos de calor y de las cargas del estudio.",
            f"Propiedades térmicas: {props['source']}",
            f"Unidades mm, N, MPa; {len(mesh.tets)} elementos y {len(mesh.nodes)} nodos.",
        ]
        if is_mesh:
            assumptions.append("Geometría de malla triangular: las zonas son aproximadas y el contorno no es exacto como en un STEP.")
        if study is not None and study.model != "linear":
            assumptions.append("Se usa el modelo elástico lineal para la dilatación; no se calcula plasticidad ni hiperelasticidad.")
        if study is not None and study.gravity:
            assumptions.append("Las cargas del estudio incluyen el peso propio.")
        rows = []
        for i, cond in enumerate(conditions, 1):
            row = {"index": i, "kind": cond["kind"], "faces": cond["faces"], "heat_w": _sig(float(cond["_flow_w"]), 6)}
            for key in ("temperature", "power_w", "air_temperature", "h"):
                if key in cond:
                    row[key] = _sig(float(cond[key]), 6)
            rows.append(row)
        title = study.name if study is not None else f"{part.name} (calor)"
        draft_reason = None
        draft = p.quality == "draft" or is_mesh
        if is_mesh:
            draft_reason = "Pieza de malla triangular: la forma es aproximada y el resultado es orientativo."
        elif p.quality == "draft":
            draft_reason = "Calculado con calidad borrador: la malla es gruesa y el resultado es orientativo."
        summary: dict[str, Any] = {
            "kind": "thermal", "study": study.id if study is not None else None, "title": title,
            "part": part.id, "part_name": part.name, "material": material.id, "material_name": material.name,
            "model": "linear", "quality": p.quality, "draft": draft, **({"draft_reason": draft_reason} if draft_reason else {}),
            "ambient": _sig(ambient, 5), "steady_state": True,
            "max_temperature": _spot(mesh, geo, owner, part, max_node, max_t, "°C"),
            "min_temperature": _spot(mesh, geo, owner, part, min_node, min_t, "°C"),
            "softening": {"temperature": _sig(float(props["softening"]), 5), "exceeded": softening_exceeded,
                          "volume_percent": round(thermal_volume, 3), "max_excess": _sig(max(max_t - float(props["softening"]), 0.0), 4)},
            "expansion": _spot(mesh, geo, owner, part, max_expansion[1], max_expansion[0], "mm") if setup is not None else None,
            "max_displacement": _spot(mesh, geo, owner, part, max_disp[1], max_disp[0], "mm") if setup is not None else None,
            "max_von_mises": ({**_spot(mesh, geo, owner, part, top_node, top_value, "MPa"), "mesh_dependent": mesh_dependent, "why": reason}
                              if has_fixtures else None),
            "max_away": _spot(mesh, geo, owner, part, away[1], away[0], "MPa") if mesh_dependent and away is not None else None,
            "thermal_stress": _spot(mesh, geo, owner, part, max_thermal[1], max_thermal[0], "MPa") if has_fixtures else None,
            "mechanical_stress": _spot(mesh, geo, owner, part, max_mech[1], max_mech[0], "MPa") if has_fixtures else None,
            "factor": factor, "factor_away": factor_away, "strength": strength if has_fixtures else None,
            "heat": rows,
            "heat_balance": {"in_w": _sig(flows_in, 6), "out_w": _sig(flows_out, 6), "net_w": _sig(net, 6), "error_percent": round(balance_error, 4)},
            "mesh": msh.summary(mesh), "warnings": warnings, "assumptions": assumptions,
            "physical_test": ("Calienta la pieza como en el cálculo y mide la temperatura en el punto más caliente y en el más frío con un termómetro o cámara térmica; "
                              "si la sujetas como en el estudio, mide la dilatación en el punto indicado con un reloj comparador. Si se acerca al ablandamiento, no la cargues. "
                              "Es una estimación: no certifica el diseño."),
        }
        summary["seconds"] = round(time.monotonic() - started, 1)
        summary["tools"] = {"gmsh": gmsh.version, "calculix": ccx.version}
        definition = {"origin": "thermal", "study": study.id if study is not None else None, "part": part.id, "ambient": p.ambient,
                      "heat": [{k: v for k, v in cond.items() if not k.startswith("_")} for cond in conditions],
                      "conductivity": p.conductivity, "expansion": p.expansion, "specific_heat": p.specific_heat,
                      "softening": p.softening, "quality": p.quality}
        design = design_key_for(doc, definition)
        job.check()
        job.progress(0.94, "Guardando el resultado")
        head = {"title": title, "design": design, "definition": definition, "summary": summary}
        fields = [("temperature", "°C", T)]
        if has_fixtures:
            fields.append(("von_mises", "MPa", combined_vm))
        if setup is not None:
            fields.append(("displacement", "mm", np.linalg.norm(combined_disp, axis=1)))
        rid = modal.store_result(ctx, project, geo=geo, mesh=mesh, head=head, fields=fields, shapes=[], study_id=study.id if study is not None else None,
                                 displacement=combined_disp if setup is not None else None)
        job.progress(1.0, "Calor calculado")
        return {"result": rid, **summary}
    finally:
        shutil.rmtree(work, ignore_errors=True)


__all__ = ["HeatCondition", "ThermalParams", "design_key_for", "thermal"]
