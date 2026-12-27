"""Deformación al imprimir: cuánto se curva una pieza de plástico al soltarla de la cama, en mm.

Cada capa encoge al enfriarse sobre lo ya impreso, y las de arriba encogen más que las de abajo, que siguieron calientes. Aquí ese
encogimiento es una curva con tres números ajustados a 33 combinaciones de tamaño y capa, dos piezas de cada una, impresas en ABS y
medidas con escáner (Armillotta, Bellotti y Cavallaro, 2018, tablas 2 y 5). Otro plástico se escala por lo que dilata
y por los grados que se enfría (plastics.py): con PLA se comprobó en ocho barras ajenas; de la mayoría no hay piezas medidas. Lo que mida la persona con su impresora manda sobre todo lo demás.
"""

from __future__ import annotations

import json
import os
import re
import tempfile
import time
from collections.abc import Callable
from hashlib import sha256
from pathlib import Path
from typing import Any, Literal

import numpy as np
import trimesh
from pydantic import Field
from scipy.spatial import cKDTree

from ...core.bus import Context, Params, command
from ...core.errors import A3DError, NotFound
from ...core.materials import family
from ...core.models import Document, Model, Part
from ...core.project import new_id
from ..print import cabin, straight
from ..print.check import rotation
from . import bent, layers, modal, results
from . import mesh as msh
from .plastics import PLASTICS, guess, pull
from .run import Quality

# Encogimiento extra de una capa a la altura z: AMOUNT · (capa/0,254)^GROWTH · (1 − e^(−z/REACH)). Solo la parte que curva: la que encoge todo por igual la corrige el laminador.
AMOUNT, REACH, GROWTH, REF_LAYER = 7.83e-3, 25.0, 0.427, 0.254
REF_AIR = 75.0  # °C de la cámara de aquellas piezas
SPREAD = 21.0  # % de error medio en el peor grupo de tamaños que no se usó para ajustar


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
    """Cuánto tira un plástico al enfriarse, frente al ABS de las piezas medidas."""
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


def _surface(tri: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Puntos de la superficie, con los puntos medios de los lados, y los seis de cada triángulo."""
    six = np.concatenate([tri, (tri + np.roll(tri, -1, axis=1)) / 2], 1).reshape(-1, 3)
    points, where = np.unique(np.round(six, 5), axis=0, return_inverse=True)
    return points, where.reshape(-1, 6)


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
    material: str | None = Field(None, description=f"{', '.join(PLASTICS)} (_cf = con fibra). Vacío = el de la pieza")
    layer_height: float = Field(0.2, ge=0.04, le=0.8, description="mm")
    air: float | None = Field(None, ge=0, le=120, description="°C que marca el sensor de la cabina. Vacío = según `printer` y el plástico; `air_from` dice cuál y por qué")
    printer: str = Field("", max_length=120, description="Vacío = la del proyecto. Decide la cabina y usa sus mediciones")
    quality: Quality = Field("normal", description="draft, normal o fine")
    compensate: Literal["supported", "flat", "off"] | None = Field(None, description="Doblarla al revés para que salga recta: supported = con soportes bajo la base; "
                                                                   "flat = la base sale curva. off = quitarlo")


def trust(material: str, air: float, height: float) -> str:
    """De dónde sale el número: reference si hay piezas parecidas medidas por otros."""
    if PLASTICS[material].trust != "parts":
        return "estimated"
    return "reference" if (material == "abs" or air <= 35) and height <= 6 else "estimated"


def material_of(doc: Document, part: Part) -> str | None:
    found = doc.materials.get(part.material or "")
    return guess(family(part.material), f"{part.material} {found.name if found else ''}")


def shrinkage(home: Path, material: str, layer_height: float, air: float, printer: str) -> tuple[Callable[[np.ndarray], np.ndarray], dict[str, Any]]:
    """(cuánto encoge cada altura, corrección con las medidas de esa impresora)."""
    raw = drive(material, air)
    return (lambda z: profile(z, layer_height, raw)), calibration(home, printer, material, layer_height)


def printer_of(ctx: Context, given: str) -> str:
    return given.strip() or str(ctx.doc.ext.get("print", {}).get("recipe", {}).get("printer") or "")


def after_printing(ctx: Context, part: Part, material: str, layer_height: float, air: float | None, printer: str, quality: str = "draft") -> tuple[np.ndarray, np.ndarray]:
    """(puntos de la pieza, mm que se aparta cada uno del CAD ya impresa), en sus propios ejes. Si está compensada, la que se imprime es la doblada."""
    turn, printer = rotation(_quat(ctx, part)), printer_of(ctx, printer)
    air = cabin.air_for(ctx.app.home, material, air, printer)[0]
    shrink, fit = shrinkage(ctx.app.home, material, layer_height, air, printer)
    kept = straight.load(ctx.doc, ctx.app.project.results, part.id, _quat(ctx, part))
    if kept:
        drawn, now = kept[1], kept[2]
    else:
        mesh = ctx.geometry.mesh(part.geometry, "fine")
        tri = mesh.positions[mesh.triangles].astype(float) @ turn.T
        drawn = now = bent.split(tri, np.zeros(len(tri), int), max(float(np.ptp(tri.reshape(-1, 3), axis=0).max()) / 40, 0.5))[0]
    points, first = np.unique(np.round(drawn.reshape(-1, 3), 5), axis=0, return_index=True)
    spot = now.reshape(-1, 3)[first]
    return points @ turn, (spot + bent.bend(now, shrink, fit["factor"], quality, ctx.job.check).at(spot) - points) @ turn


@command("fea.warp", "Deformación al imprimir", kind="control", job=True, targets=lambda p: [p.part],
         examples=[{"part": "p_1a2b3c4d", "material": "abs", "air": 45, "printer": "Bambu Lab P1S"}])
def warp(ctx: Context, p: WarpParams) -> dict[str, Any]:
    """Cuánto se curva la pieza al soltarla de la cama. `warp_mm` = hueco máximo bajo la base. `basis`: measured = corregido con
    fea.warp_measure; reference = como piezas medidas por otros; estimated = solo para comparar.
    No ve si se despega; `bed_pull` = dónde tira más. Con `compensate`, print.slice usa la forma doblada; el CAD no cambia."""
    started, job, project = time.monotonic(), ctx.job, ctx.app.project
    part, doc = ctx.part(p.part), ctx.doc
    geo = doc.geometries[part.geometry]
    if p.compensate == "off":
        ctx.commit(lambda d: _straight(d, part.id, None), "Quitar compensación")
        return {"part": part.id, "compensation": None}
    material = p.material or material_of(doc, part)
    if material not in PLASTICS:
        raise A3DError("warp_material", f"No hay datos de «{material or part.material}»." if material or part.material else "La pieza no tiene material.", status=422,
                       hint=f"Da `material`: {', '.join(PLASTICS)}. El TPU cede: esta cuenta no vale para él.")
    if not geo.closed:
        raise A3DError("not_solid", f"«{part.name}» no es un sólido cerrado.", status=422, hint="Repárala antes de imprimirla.")
    plastic = PLASTICS[material]
    printer = printer_of(ctx, p.printer)
    air, why_air = cabin.air_for(ctx.app.home, material, p.air, printer)
    if air >= plastic.sets - 3:
        raise A3DError("warp_air", f"A {air:g} °C ese plástico sigue blando: no hay enfriamiento que calcular.", status=422, hint="`air` es el aire junto a la pieza, no la cama.")
    quat = _quat(ctx, part)
    turn = rotation(quat)
    display = ctx.geometry.mesh(part.geometry, "fine")
    tri = display.positions[display.triangles].astype(float)
    names = {f.id: i for i, f in enumerate(geo.faces)}
    owner = np.zeros(len(tri), int)
    for fid, first, count in display.faces:
        owner[first // 3 : (first + count) // 3] = names.get(fid, 0)
    shrink, fit = shrinkage(ctx.app.home, material, p.layer_height, air, printer)
    job.progress(0.05, "Imprimiendo capa a capa")
    was = bent.bend(tri @ turn.T, shrink, fit["factor"], p.quality, job.check, lambda f: job.progress(0.05 + (0.15 if p.compensate else 0.6) * f, "Imprimiendo capa a capa"))
    size, grid, out = was.size, was.grid, was.out
    mine = fit["pieces"] > 0
    basis = "measured" if mine else trust(material, air, float(size[2]))
    made = None
    if p.compensate:
        made = bent.straighten(tri @ turn.T, shrink, fit["factor"], flat=p.compensate == "flat", quality=p.quality, check=job.check,
                               progress=lambda f: job.progress(0.25 + 0.6 * f, "Buscando la forma que sale recta"))
    job.progress(0.85, "Guardando el resultado")
    points, six, owner = _faces(tri, owner)
    where = points @ turn.T
    if made:
        corner = made.drawn.reshape(-1, 3)
        near = cKDTree(corner).query(where)[1]
        shown = made.off.reshape(-1, 3)[near]
    else:
        shown = was.at(where)
    lift = shown[:, 2]
    low = where[:, 2] < grid.origin[2] + 1e-3
    lift = lift - (lift[low].min() if low.any() else lift.min())  # Cero en el punto de la base que toca la mesa
    worst = int(np.flatnonzero(low)[np.argmax(lift[low])]) if low.any() else int(np.argmax(lift))

    def place(i: int) -> dict[str, Any]:
        return {"point": [round(float(v), 3) for v in points[i]], "world_point": [round(float(v), 3) for v in rotation(list(part.pose.quat)) @ points[i] + np.array(part.pose.position)]}

    at_pull = int(np.argmin(np.linalg.norm(where - (grid.origin + layers.positions(out.nodes, grid)[int(np.argmax(out.pull))]), axis=1)))
    warnings = []
    if basis == "estimated":
        warnings.append("Sin comprobar para este caso: sirve para comparar opciones, no para dar milímetros. Imprime una pieza, mídela y dile a la IA cuánto dio.")
    if mine and fit["pieces"] < 3:
        warnings.append("Corregido con menos de tres piezas medidas: todavía no se sabe cuánto se equivoca.")
    if out.pieces > 1:
        warnings.append(f"La pieza sale en {out.pieces} trozos en esta rejilla: solo se calculó el mayor. Puede haber paredes muy finas.")
    if size[2] > 6:
        warnings.append("Es más alta que las piezas con que se ajustó (5,5 mm). En barras de PLA de 15 mm de alto dio de más: entre un 22 y un 170 %.")
    elif size[:2].max() > 171:
        warnings.append("Es más larga que las piezas con que se comparó (hasta 170 mm).")
    compensation = None
    if made:
        spread = SPREAD if not mine else fit.get("blind_error_percent", SPREAD)
        compensation = {"base": p.compensate, "before_mm": round(made.before, 3), "left_mm": round(made.left, 3), "moved_mm": round(made.moved, 3),
                        "likely_mm": round(made.left + made.before * spread / 100, 3), "supports": p.compensate == "supported"}
        warnings.append(f"`left_mm` supone que el cálculo acierta. Si falla un {spread:.0f} %, como en piezas que no conocía, quedarán unos {compensation['likely_mm']:.2f} mm. Imprime una y mídela.")
        warnings.append("Lamínala con soportes: la base deja de ser plana." if p.compensate == "supported" else "La base se apoya plana y sale curva: úsalo si importa la cara de arriba.")
        if made.left > 0.35 * made.before:
            warnings.append("Doblarla ayuda poco en esta postura. Prueba otra.")
    summary: dict[str, Any] = {
        "kind": "warp", "study": None, "title": f"{part.name} ({'compensada' if made else 'deformación'})", "part": part.id, "part_name": part.name, "material": material, "material_name": plastic.name,
        "model": "linear", "quality": p.quality, "draft": True, "warp_mm": round(made.left if made else was.unscaled * fit["factor"], 3), "basis": basis, "calibration": fit,
        "layer_height": p.layer_height, "air": air, "air_from": why_air, "printer": printer, "compensation": compensation,
        "worst": {**place(worst), "value": round(float(lift[worst]), 3), "unit": "mm"},
        "max_displacement": {"value": round(float(np.linalg.norm(shown, axis=1).max()), 3), "unit": "mm"},
        "bed_pull": place(at_pull),  # Solo el sitio: justo en el borde la cifra crece sin parar al afinar la rejilla
        "max_von_mises": None, "factor": None, "warnings": warnings, "source": plastic.source, "data": plastic.note,
        "assumptions": [
            "Curva de encogimiento ajustada a piezas de ABS medidas con escáner; con tamaños no usados para ajustarla el error medio fue del 8 al 21 %. Los demás plásticos se escalan por lo que dilatan y lo que se enfrían.",
            "Pieza maciza y pegada a la cama hasta el final, con soportes bajo los voladizos. No ve si una esquina se despega antes.",
            "No cuenta la cama, la velocidad ni el ventilador: no hay medidas publicadas de cuánto cambia el ventilador la curva. En ABS y ASA la aumenta. Eso lo recogen tus mediciones.",
            "No incluye la contracción general, que corrige el laminador.",
        ],
        "physical_test": "Imprime la pieza, déjala enfriar en la cama y suéltala sin forzarla. Ponla boca abajo sobre un cristal y mide con galgas el hueco del centro. La IA lo anota con fea.warp_measure.",
        "mesh": {"nodes": len(out.nodes), "elements": int((grid.fill > layers.THIN).sum()), "size": round(float(grid.cell.max()), 3), "layers": int(grid.fill.shape[2])},
    }
    if made:
        shape_key = straight.key(doc, part.id, quat)
        project.results[straight.PREFIX + part.id] = straight.pack({"key": shape_key, "material": material}, made.drawn, made.printed)
        ctx.commit(lambda d: _straight(d, part.id, shape_key), "Compensar la deformación")
        file = ctx.app.home / "exportes" / f"{re.sub(r'[^\w\- ]+', '', part.name).strip() or 'pieza'}-doblada-{shape_key[:6]}.stl"
        file.parent.mkdir(parents=True, exist_ok=True)
        trimesh.Trimesh(made.printed.reshape(-1, 3), np.arange(3 * len(made.printed)).reshape(-1, 3), process=True).export(file)
        summary["compensation"] |= {"file": str(file), "url": f"/api/files/{file.name}"}
    summary["seconds"] = round(time.monotonic() - started, 1)
    definition = {"origin": "warp", "part": part.id}
    head = {"title": summary["title"], "design": design_key_for(doc, definition), "definition": definition, "summary": summary, "unscaled": round(was.unscaled, 5)}
    shape = msh.TetMesh(points, np.zeros((0, 10), int), six, owner, float(grid.cell.max()))
    # El desplazamiento va en los ejes de la pieza; `lift` es lo que sube cada punto en la mesa.
    rid = modal.store_result(ctx, project, geo=geo, mesh=shape, head=head, fields=[("lift", "mm", lift)], shapes=[], study_id=None, displacement=shown @ turn)
    return {"result": rid, **summary}


def _faces(tri: np.ndarray, owner: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    tri, owner = bent.split(tri, owner, max(float(np.ptp(tri.reshape(-1, 3), axis=0).max()) / 40, 0.5))
    return *_surface(tri), owner


def _straight(doc: Document, part: str, key: str | None) -> None:
    now = doc.ext.get("print", {})
    kept = {k: v for k, v in now.get("straight", {}).items() if k != part and k in doc.parts}
    doc.ext["print"] = {**now, "straight": {**kept, **({part: key} if key else {})}}


class MeasureParams(Params):
    result: str | None = Field(None, description="Resultado de fea.warp de la pieza que se imprimió")
    measured_mm: float | None = Field(None, ge=0, le=100, description="Hueco máximo medido, mm")
    printer: str | None = Field(None, max_length=120, description="Vacío = la del resultado")
    forget: str | None = Field(None, description="Id de una medida para borrarla")


@command("fea.warp_measure", "Anotar una deformación medida", kind="control", examples=[{"result": "res_1a2b3c4d", "measured_mm": 0.8}, {}])
def warp_measure(ctx: Context, p: MeasureParams) -> dict[str, Any]:
    """Guarda lo que se curvó una pieza impresa y corrige los siguientes fea.warp de esa impresora, plástico y capa. Solo medidas reales que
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
        if s.get("compensation"):
            raise A3DError("warp_result", "Esa pieza iba compensada: su medida no enseña cuánto se deforma el plástico.", status=422, hint="Mide una sin compensar.")
        printer = (p.printer or s["printer"]).strip()
        if not printer:
            raise A3DError("warp_printer", "Falta decir en qué impresora se hizo.", status=422)
        every.append(Measure(id=new_id("wm"), printer=printer, material=s["material"], layer_height=s["layer_height"], air=s["air"], name=s["part_name"],
                             predicted=head["unscaled"], measured=p.measured_mm, created=time.time()))
        _save(home, every)
    groups = {(m.printer.strip().casefold(), m.material, m.layer_height): m for m in every}
    return {"measures": [m.model_dump() for m in every],
            "calibrations": [{"printer": m.printer, "material": m.material, "layer_height": m.layer_height, **calibration(home, m.printer, m.material, m.layer_height)} for m in groups.values()]}
