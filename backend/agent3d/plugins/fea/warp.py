"""Deformación al imprimir: cuánto se curva una pieza de plástico al soltarla de la cama, en mm.

Cada capa encoge al enfriarse sobre lo ya impreso, y las de arriba encogen más que las de abajo, que siguieron calientes. Aquí ese
encogimiento es una curva con tres números ajustados a 33 combinaciones de tamaño y capa, dos piezas de cada una, impresas en ABS y
medidas con escáner (Armillotta, Bellotti y Cavallaro, 2018, tablas 2 y 5). Solo esos datos: para otro plástico se escala por lo que dilata
y por los grados que se enfría, y eso no está comprobado. Lo que mida la persona con su impresora manda sobre todo lo demás.
"""

from __future__ import annotations

import json
import os
import tempfile
import time
from hashlib import sha256
from pathlib import Path
from typing import Any

import numpy as np
from pydantic import Field

from ...core.bus import Context, Params, command
from ...core.errors import A3DError, NotFound
from ...core.materials import THERMAL, family
from ...core.models import Document, Model, Part
from ...core.project import new_id
from . import layers, modal, results
from . import mesh as msh
from .run import Quality

SOURCE = "https://doi.org/10.1016/j.rcim.2017.09.007"
# Encogimiento extra de una capa a la altura z: AMOUNT · (capa/0,254)^GROWTH · (1 − e^(−z/REACH)). Solo la parte que curva: la que encoge todo por igual la corrige el laminador.
AMOUNT, REACH, GROWTH, REF_LAYER = 7.83e-3, 25.0, 0.427, 0.254
REF_AIR = 75.0  # °C de la cámara de aquellas piezas
GLASS = {"pla": 60.0, "petg": 80.0, "abs": 105.0}  # °C a los que el plástico deja de fluir y empieza a tirar
SPREAD = 21.0  # % de error medio en el peor grupo de tamaños que no se usó para ajustar
QUALITY = {"draft": (400, 10), "normal": (800, 14), "fine": (1200, 20)}  # Nudos por capa y capas de cubos
MOST_TRIANGLES = 60_000


class Measure(Model):
    """Una pieza impresa y medida de verdad."""

    id: str
    printer: str
    material: str
    layer_height: float
    air: float
    name: str
    predicted: float  # mm sin corregir
    measured: float
    created: float


def _file(home: Path) -> Path:
    return home / "deformacion.json"


def measures(home: Path) -> list[Measure]:
    try:
        return [Measure.model_validate(x) for x in json.loads(_file(home).read_text("utf-8"))["measures"]]
    except (OSError, ValueError, KeyError, TypeError):
        return []


def _save(home: Path, every: list[Measure]) -> None:
    fd, tmp = tempfile.mkstemp(suffix=".tmp", dir=home)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump({"version": 1, "measures": [m.model_dump() for m in every]}, f, ensure_ascii=False, indent=1)
    os.replace(tmp, _file(home))


def _same(a: str, b: str) -> bool:
    return a.strip().casefold() == b.strip().casefold()


def drive(material: str, air: float) -> float:
    """Cuánto tira un plástico al enfriarse, frente al ABS de las piezas medidas: dilatación por los grados que baja ya rígido."""
    def pull(m: str, t: float) -> float:
        return float(THERMAL[m]["expansion"]) * max(GLASS[m] - t, 3.0)
    return pull(material, air) / pull("abs", REF_AIR)


def profile(z: np.ndarray, layer_height: float, scale: float) -> np.ndarray:
    return scale * AMOUNT * (layer_height / REF_LAYER) ** GROWTH * (1 - np.exp(-z / REACH))


def calibration(home: Path, printer: str, material: str, layer_height: float) -> dict[str, Any]:
    """Factor de esa impresora, ese plástico y esa capa. Mínimos cuadrados que pasan por cero: el doble de tirón, el doble de curva."""
    mine = [m for m in measures(home) if printer and _same(m.printer, printer) and m.material == material and abs(m.layer_height - layer_height) < 0.011]
    if not mine:
        return {"factor": 1.0, "pieces": 0}
    p, m = np.array([x.predicted for x in mine]), np.array([x.measured for x in mine])
    factor = float(p @ m / (p @ p))
    out = {"factor": round(factor, 4), "pieces": len(mine)}
    if len(mine) >= 3:  # Cada una con el factor sacado de las demás: así el error no se felicita a sí mismo
        blind = [abs(p[i] * (p @ m - p[i] * m[i]) / (p @ p - p[i] ** 2) - m[i]) / max(m[i], 1e-9) for i in range(len(mine))]
        out["blind_error_percent"] = round(100 * float(np.mean(blind)), 1)
    return out


def _surface(tri: np.ndarray, owner: np.ndarray, longest: float) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Triángulos partidos hasta que se vea la curva, con los puntos medios de sus lados."""
    while len(tri) < MOST_TRIANGLES:
        side = np.linalg.norm(tri - np.roll(tri, -1, axis=1), axis=2)
        big = side.max(1) > longest
        if not big.any() or len(tri) + big.sum() > MOST_TRIANGLES:
            break
        t, k = tri[big], side[big].argmax(1)
        row = np.arange(len(t))
        a, b, c = t[row, k], t[row, (k + 1) % 3], t[row, (k + 2) % 3]
        m = (a + b) / 2
        tri = np.concatenate([tri[~big], np.stack([a, m, c], 1), np.stack([m, b, c], 1)])
        owner = np.concatenate([owner[~big], owner[big], owner[big]])
    six = np.concatenate([tri, (tri + np.roll(tri, -1, axis=1)) / 2], 1).reshape(-1, 3)
    points, where = np.unique(np.round(six, 5), axis=0, return_inverse=True)
    return points, where.reshape(-1, 6), owner


def _quat(ctx: Context, part: Part) -> list[float]:
    kept = ctx.doc.ext.get("print", {}).get("quat", {}).get(part.id)
    return list(kept or part.pose.quat)


def design_key_for(doc: Document, definition: dict[str, Any]) -> str | None:
    part = doc.parts.get(definition.get("part") or "")
    if part is None:
        return None
    quat = doc.ext.get("print", {}).get("quat", {}).get(part.id) or part.pose.quat
    return sha256(repr([part.geometry, [round(float(v), 5) for v in quat]]).encode()).hexdigest()[:16]


class WarpParams(Params):
    part: str = Field(description="Pieza, en la postura de print.orient")
    material: str | None = Field(None, description="pla, petg o abs. Vacío = el de la pieza")
    layer_height: float = Field(0.2, ge=0.04, le=0.8, description="mm")
    air: float = Field(25, ge=0, le=100, description="°C del aire junto a la pieza: 25 al aire, 40-60 en una cerrada")
    printer: str = Field("", max_length=120, description="Para usar sus mediciones")
    quality: Quality = Field("normal", description="draft, normal o fine")


@command("fea.warp", "Deformación al imprimir", kind="control", job=True, targets=lambda p: [p.part],
         examples=[{"part": "p_1a2b3c4d", "material": "abs", "air": 45, "printer": "Bambu Lab P1S"}])
def warp(ctx: Context, p: WarpParams) -> dict[str, Any]:
    """Cuánto se curva la pieza al soltarla de la cama. `warp_mm` = hueco máximo bajo la base en un cristal. `basis`: measured = corregido con piezas de
    esa impresora (fea.warp_measure); reference = ABS en cámara a 75 °C, como los datos; estimated = sin comprobar, vale para comparar posturas y materiales,
    no como mm. No ve si se despega de la cama; `bed_pull` dice dónde tira más."""
    from ..print.check import rotation

    started, job, project = time.monotonic(), ctx.job, ctx.app.project
    part, doc = ctx.part(p.part), ctx.doc
    geo = doc.geometries[part.geometry]
    material = p.material or family(part.material)
    if material not in GLASS:
        raise A3DError("warp_material", "Solo hay datos para PLA, PETG y ABS." if material else "La pieza no tiene material.", status=422,
                       hint="Da `material`. El nailon encoge además al cristalizar y el TPU cede: esta cuenta no vale para ellos.")
    if not geo.closed:
        raise A3DError("not_solid", f"«{part.name}» no es un sólido cerrado.", status=422, hint="Repárala antes de imprimirla.")
    if p.air >= GLASS[material] - 3:
        raise A3DError("warp_air", f"A {p.air:g} °C ese plástico sigue blando: no hay enfriamiento que calcular.", status=422, hint="`air` es el aire junto a la pieza, no la cama.")
    turn = rotation(_quat(ctx, part))
    display = ctx.geometry.mesh(part.geometry, "fine")
    tri = display.positions[display.triangles].astype(float)
    printed = tri @ turn.T
    size = np.ptp(printed.reshape(-1, 3), axis=0)
    job.progress(0.05, "Partiendo la pieza en capas")
    grid = layers.fill(printed, *layers.choose(printed, *QUALITY[p.quality]))
    if not (grid.fill > layers.THIN).any():
        raise A3DError("warp_empty", "La pieza es demasiado fina para esta cuenta.", status=422, hint="Prueba con quality=fine.")
    raw = drive(material, p.air)
    fit = calibration(ctx.app.home, p.printer, material, p.layer_height)
    z = (grid.levels[1:] + grid.levels[:-1]) / 2
    poisson = 0.37
    job.progress(0.1, "Imprimiendo capa a capa")
    out = layers.build(grid, profile(z, p.layer_height, raw), poisson, job.check, lambda f: job.progress(0.1 + 0.55 * f, "Imprimiendo capa a capa"))
    base = out.nodes[:, 2] == out.nodes[:, 2].min()
    unscaled, plane = layers.flat_range(out.nodes, out.move, grid, base)
    # Se apoya como quedaría en la mesa: sin el movimiento de cuerpo entero.
    spot = layers.positions(out.nodes, grid)
    tilt = np.array([plane[2], -plane[1], 0.0])
    move = out.move - np.cross(tilt, spot)
    move[:, 2] -= plane[0]
    move[:, :2] -= move[base, :2].mean(0)
    move *= fit["factor"]
    job.progress(0.85, "Guardando el resultado")
    names = {f.id: i for i, f in enumerate(geo.faces)}
    owner = np.zeros(len(tri), int)
    for fid, first, count in display.faces:
        owner[first // 3 : (first + count) // 3] = names.get(fid, 0)
    points, six, owner = _surface(tri, owner, max(float(size.max()) / 40, 0.5))
    where = points @ turn.T
    shown = layers.sample(out, grid, move, where)
    lift = shown[:, 2]
    mine = fit["pieces"] > 0
    basis = "measured" if mine else "reference" if material == "abs" and abs(p.air - REF_AIR) <= 5 else "estimated"
    low = where[:, 2] < grid.origin[2] + 1e-3
    lift = lift - (lift[low].min() if low.any() else lift.min())  # Cero en el punto de la base que toca la mesa
    worst = int(np.flatnonzero(low)[np.argmax(lift[low])]) if low.any() else int(np.argmax(lift))

    def place(i: int) -> dict[str, Any]:
        return {"point": [round(float(v), 3) for v in points[i]], "world_point": [round(float(v), 3) for v in rotation(list(part.pose.quat)) @ points[i] + np.array(part.pose.position)]}

    hard = int(np.argmax(out.pull))
    at_pull = int(np.argmin(np.linalg.norm(where - (grid.origin + spot[hard]), axis=1)))
    warnings = []
    if basis == "estimated":
        warnings.append("Sin comprobar para este plástico y esta temperatura: sirve para comparar opciones, no para dar milímetros. Imprime una pieza, mídela y dile a la IA cuánto dio.")
    if mine and fit["pieces"] < 3:
        warnings.append("Corregido con menos de tres piezas medidas: todavía no se sabe cuánto se equivoca.")
    if out.pieces > 1:
        warnings.append(f"La pieza sale en {out.pieces} trozos en esta rejilla: solo se calculó el mayor. Puede haber paredes muy finas.")
    if size[:2].max() > 141 or size[2] > 6:
        warnings.append("Es mayor que las piezas con que se ajustó (hasta 140 mm de largo y 5,5 de alto).")
    summary: dict[str, Any] = {
        "kind": "warp", "study": None, "title": f"{part.name} (deformación)", "part": part.id, "part_name": part.name, "material": material, "material_name": material.upper(),
        "model": "linear", "quality": p.quality, "draft": True, "warp_mm": round(unscaled * fit["factor"], 3), "basis": basis, "calibration": fit,
        "layer_height": p.layer_height, "air": p.air, "printer": p.printer,
        "worst": {**place(worst), "value": round(float(lift[worst]), 3), "unit": "mm"},
        "max_displacement": {"value": round(float(np.linalg.norm(shown, axis=1).max()), 3), "unit": "mm"},
        "bed_pull": place(at_pull),  # Solo el sitio: justo en el borde la cifra crece sin parar al afinar la rejilla
        "max_von_mises": None, "factor": None, "warnings": warnings, "source": SOURCE,
        "assumptions": [
            "Curva de encogimiento ajustada a piezas de ABS medidas con escáner; con tamaños no usados para ajustarla el error medio fue del 8 al 21 %.",
            "Pieza maciza y pegada a la cama hasta el final, con soportes bajo los voladizos. No ve si una esquina se despega antes.",
            "No cuenta la temperatura de la cama, el ventilador ni la velocidad: eso lo recogen tus mediciones.",
            "No incluye la contracción general, que corrige el laminador.",
        ],
        "physical_test": "Imprime la pieza, déjala enfriar en la cama y suéltala sin forzarla. Ponla boca abajo sobre un cristal y mide con galgas el hueco del centro. La IA lo anota con fea.warp_measure.",
        "mesh": {"nodes": len(out.nodes), "elements": int((grid.fill > layers.THIN).sum()), "size": round(float(grid.cell.max()), 3), "layers": int(grid.fill.shape[2])},
        "seconds": round(time.monotonic() - started, 1),
    }
    definition = {"origin": "warp", "part": part.id}
    head = {"title": summary["title"], "design": design_key_for(doc, definition), "definition": definition, "summary": summary, "unscaled": round(unscaled, 5)}
    shape = msh.TetMesh(points, np.zeros((0, 10), int), six, owner, float(grid.cell.max()))
    # El desplazamiento va en los ejes de la pieza; `lift` es lo que sube cada punto en la mesa.
    rid = modal.store_result(ctx, project, geo=geo, mesh=shape, head=head, fields=[("lift", "mm", lift)], shapes=[], study_id=None, displacement=shown @ turn)
    return {"result": rid, **summary}


class MeasureParams(Params):
    result: str | None = Field(None, description="Resultado de fea.warp de la pieza que se imprimió")
    measured_mm: float | None = Field(None, ge=0, le=100, description="Hueco máximo medido, mm")
    printer: str | None = Field(None, max_length=120, description="Vacío = la del resultado")
    forget: str | None = Field(None, description="Id de una medida para borrarla")


@command("fea.warp_measure", "Anotar una deformación medida", kind="control", examples=[{"result": "res_1a2b3c4d", "measured_mm": 0.8}, {}])
def warp_measure(ctx: Context, p: MeasureParams) -> dict[str, Any]:
    """Guarda lo que se curvó de verdad una pieza impresa y corrige con ello los siguientes fea.warp de esa impresora, plástico y capa. Solo medidas reales que
    dé la persona. Sin datos, lista las guardadas. Con tres o más da `blind_error_percent`: cuánto falla en una pieza que no conoce."""
    home = ctx.app.home
    every = measures(home)
    if p.forget:
        if all(m.id != p.forget for m in every):
            raise NotFound("measure", p.forget, [m.id for m in every])
        every = [m for m in every if m.id != p.forget]
        _save(home, every)
    elif p.result or p.measured_mm is not None:
        raw = ctx.app.project.results.get(results.PREFIX + (p.result or ""))
        head = results.header(raw)[0] if raw else None
        if head is None or head["summary"].get("kind") != "warp" or p.measured_mm is None:
            raise A3DError("warp_result", "Hacen falta un resultado de fea.warp y los milímetros medidos.", status=422, hint="Calcula la misma pieza, en la misma postura en que se imprimió.")
        s = head["summary"]
        printer = (p.printer or s["printer"]).strip()
        if not printer:
            raise A3DError("warp_printer", "Falta decir en qué impresora se hizo.", status=422)
        every.append(Measure(id=new_id("wm"), printer=printer, material=s["material"], layer_height=s["layer_height"], air=s["air"], name=s["part_name"],
                             predicted=head["unscaled"], measured=p.measured_mm, created=time.time()))
        _save(home, every)
    groups = {(m.printer.strip().casefold(), m.material, m.layer_height): m for m in every}
    return {"measures": [m.model_dump() for m in every],
            "calibrations": [{"printer": m.printer, "material": m.material, "layer_height": m.layer_height, **calibration(home, m.printer, m.material, m.layer_height)} for m in groups.values()]}
