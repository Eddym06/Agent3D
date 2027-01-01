"""Pandeo lineal con CalculiX (*BUCKLE): factor de carga, formas, comparación con el material y avisos.

El factor multiplica todas las cargas del estudio (incluido el peso propio si se cuenta). La forma se guarda normalizada a 1:
no tiene tamaño, no es un desplazamiento en mm ni da tensiones. Un factor negativo significa pandear con la carga al revés.
"""

from __future__ import annotations

import hashlib
import math
import shutil
import tempfile
import time
from pathlib import Path
from typing import Any

import numpy as np
from pydantic import Field

from ...core import remember
from ...core.bus import Context, Params, command
from ...core.errors import A3DError
from ...core.materials import ELASTOMERS, PRINTED, family, stiffness_hint
from ...core.models import Geometry, Material
from . import mesh as msh
from . import modal, solver, tools
from .run import Quality, _mesh, _sig, analyse, check_held, design_key, prepare, simple, tensors, von_mises
from .study import get_study, layer_normal, material_of, usable

BOUNCE = 12  # valores extra que se piden a CalculiX para que los negativos no escondan el primero positivo


class BucklingParams(Params):
    study: str | None = Field(None, description="Estudio; vacío = el activo")
    modes: int = Field(3, ge=1, le=10, description="Cuántas formas")
    quality: Quality = Field("normal", description="Como en fea.solve")


def _write_inp(path: Path, mesh: msh.TetMesh, constraints: dict[int, np.ndarray], young: float, poisson: float,
               forces: np.ndarray, wanted: int) -> None:
    equations, fixed = solver._boundary_text(constraints)
    out = ["*NODE, NSET=TODOS", "\n".join(f"{i},{x:.9g},{y:.9g},{z:.9g}" for i, (x, y, z) in enumerate(mesh.nodes.tolist(), 1)),
           "*ELEMENT, TYPE=C3D10, ELSET=PIEZA",
           "\n".join(f"{i}," + ",".join(map(str, row)) for i, row in enumerate((mesh.tets + 1).tolist(), 1)),
           "*MATERIAL, NAME=MAT", "*ELASTIC", f"{solver._g(young)},{solver._g(poisson)}",
           "*SOLID SECTION, ELSET=PIEZA, MATERIAL=MAT"]
    if equations:
        out.append(equations)
    if fixed:
        out += ["*BOUNDARY", fixed]
    tiny = 1e-12 * float(np.abs(forces).max(initial=0))
    loads = [f"{i + 1},{k + 1},{float(forces[i, k]):.9g}" for i, k in np.argwhere(np.abs(forces) > tiny).tolist()]
    out += ["*STEP", "*BUCKLE", f"{wanted},0.01", *(["*CLOAD", *loads] if loads else []), "*NODE FILE", "U", "*END STEP"]
    path.write_text("\n".join(out) + "\n", "ascii")


def _parse_dat(path: Path) -> list[float]:
    text = path.read_text("ascii", "replace")
    marker = "B U C K L I N G   F A C T O R   O U T P U T"
    if marker not in text:
        return []
    section = text.split(marker, 1)[1]
    factors: list[float] = []
    for line in section.splitlines():
        cells = line.split()
        if len(cells) < 2 or not cells[0].isdigit():
            continue
        try:
            value = float(cells[1].replace("D", "E").replace("d", "e"))
        except ValueError:
            continue
        if int(cells[0]) == len(factors) + 1:
            factors.append(value)
    return factors


def _run(ccx: tools.Tool, mesh: msh.TetMesh, constraints: dict[int, np.ndarray], young: float, poisson: float,
         forces: np.ndarray, asked: int, work: Path, job: Any, share: tuple[float, float], label: str,
         stem: str = "pandeo") -> tuple[list[float], list[np.ndarray]]:
    """Factores y formas. El mismo caso, letra por letra, no se vuelve a lanzar."""
    _write_inp(work / f"{stem}.inp", mesh, constraints, young, poisson, forces, asked)
    program = ccx.path.stat()

    def launch() -> dict[str, np.ndarray]:
        factors, shapes = _launch(ccx, mesh, work, job, share, label, stem)
        return {"factors": np.array(factors, float), "shapes": np.array(shapes, float)}

    with (work / f"{stem}.inp").open("rb") as f:
        case = hashlib.file_digest(f, "sha1").hexdigest()
    got = remember.recall_arrays("pandeo", (case, str(ccx.path), program.st_size, program.st_mtime_ns), launch)
    return got["factors"].tolist(), list(got["shapes"])


def _launch(ccx: tools.Tool, mesh: msh.TetMesh, work: Path, job: Any, share: tuple[float, float], label: str, stem: str) -> tuple[list[float], list[np.ndarray]]:
    # El CalculiX 2.21 de Debian y Ubuntu, con 3 hilos o más, inventa factores de pandeo bajos y distintos cada vez (5,6 o 78 donde son 122). El que descarga
    # Agent3D, no: está medido de 1 a 8. Uno ajeno va con un solo hilo. Las vibraciones y la resistencia no tienen ese fallo.
    _, log, _ = modal.run_calculix(ccx.path, stem, work, job, share, label, threads=None if ccx.source == "agent3d" else 1,
                                   failure="CalculiX no pudo calcular el pandeo de la pieza.",
                                   hint="Revisa la pieza, las fijaciones y las cargas, o prueba otra calidad.")
    if not (work / f"{stem}.dat").is_file():
        raise A3DError("solver_failed", "CalculiX terminó sin escribir los factores de pandeo.", details={"log": log[-1500:]})
    factors = _parse_dat(work / f"{stem}.dat")
    blocks = modal.read_shape_blocks(work / f"{stem}.frd", len(mesh.nodes)) if (work / f"{stem}.frd").is_file() else []
    if not factors or not blocks:
        raise A3DError("solver_failed", "CalculiX terminó sin formas de pandeo utilizables.", details={"log": log[-1500:]})
    aligned: list[np.ndarray] = []
    free = list(range(len(blocks)))
    matched = True
    for factor in factors:
        if not free:
            matched = False
            break
        best = min(free, key=lambda j: abs(blocks[j][0] - factor) / max(abs(factor), 1.0))
        if abs(blocks[best][0] - factor) > 1e-3 * max(abs(factor), 1.0):
            matched = False
            break
        free.remove(best)
        aligned.append(blocks[best][1])
    if not matched or len(aligned) < len(factors):
        values = [u for _, u in blocks]
        if len(values) > len(factors) and abs(blocks[0][0]) <= 1e-9 * max(1.0, max(abs(f) for f in factors)):
            values = values[1:]
        aligned = values[: len(factors)]
    count = min(len(factors), len(aligned))
    return factors[:count], aligned[:count]


def _rows(part: Any, mesh: msh.TetMesh, surface: np.ndarray, pairs: list[tuple[float, np.ndarray]],
          limit: int, *, save_shapes: bool) -> tuple[list[dict[str, Any]], list[tuple[str, float, str, np.ndarray]]]:
    rows: list[dict[str, Any]] = []
    shape_rows: list[tuple[str, float, str, np.ndarray]] = []
    for factor, raw in pairs:
        if len(rows) >= limit:
            break
        figure = modal.shape_figure(part, mesh, raw, surface)
        if figure is None:
            continue
        u, _, point, world, direction, words = figure
        number = len(rows) + 1
        wp = [round(float(v), 3) + 0.0 for v in world]
        rows.append({
            "mode": number, "factor": _sig(float(factor), 6),
            "description": f"Se aparta {words}; el punto que más se aparta está en {wp} mm del mundo.",
            "direction": [round(float(v), 4) + 0.0 for v in direction], "direction_text": words,
            "point": [round(float(v), 4) + 0.0 for v in point], "world_point": wp,
            "shape_max": 1.0, "degenerate": False,
        })
        if save_shapes:
            shape_rows.append((f"Pandeo {number}", float(factor), "×", u))
    for i, a in enumerate(rows):
        pair = [b["mode"] for j, b in enumerate(rows) if j != i and abs(b["factor"] - a["factor"]) <= 0.005 * max(abs(a["factor"]), 1e-12)]
        if pair:
            a["degenerate"] = True
            a["note"] = f"Tiene casi el mismo factor que el modo {', '.join(map(str, pair))}: la dirección es arbitraria dentro del par."
    return rows, shape_rows


def _material_factor(material: Material, stress: np.ndarray) -> tuple[float | None, str | None, list[str]]:
    """Factor del material del mismo caso elástico; None si no tiene límite con el que comparar."""
    warnings: list[str] = []
    vm = von_mises(stress)
    top = float(vm.max(initial=0.0))
    if family(material.id) in ELASTOMERS:
        return None, None, warnings
    if material.yield_strength:
        return (material.yield_strength / top if top > 0 else None), "yield", warnings
    if material.ultimate_strength:
        tension = float(np.linalg.eigvalsh(tensors(stress))[:, 2].max(initial=0.0))
        warnings.append(f"«{material.name}» se rompe sin avisar: no tiene límite elástico, así que se compara la mayor tracción con la rotura.")
        return (material.ultimate_strength / tension if tension > 0 else None), "ultimate", warnings
    warnings.append(f"«{material.name}» no tiene límite elástico ni resistencia: no se puede comparar con el material.")
    return None, None, warnings


def _thickness_mm(geo: Geometry, surface: Any, job: Any) -> float | None:
    """Espesor de una pared fina, mm, para avisar si la malla no tiene dos elementos en ella."""
    if surface is not None:
        return msh.thinnest_wall(surface, job)
    dims = sorted(float(geo.bbox_max[i] - geo.bbox_min[i]) for i in range(3))
    if dims[0] > 0 and dims[1] > 4 * dims[0] and dims[2] > 4 * dims[0]:
        return dims[0]  # placa o pared plana
    average = 2.0 * geo.volume / max(geo.area, 1e-12)
    if dims[0] > 0 and average < 0.25 * dims[0]:
        return average  # tubo o carcasa de pared fina
    return None


@command("fea.buckling", "Pandeo: con cuánta carga se dobla", kind="control", job=True,
         examples=[{}, {"quality": "draft"}, {"study": "st_1a2b3c4d", "modes": 5}])
def buckling(ctx: Context, p: BucklingParams) -> dict[str, Any]:
    """Con cuánta carga pandea la pieza (factor sobre las del estudio) y si antes cede el material.
    Usa las sujeciones y cargas de fea.solve. Da cada forma, hacia dónde se aparta y dónde; los factores negativos, aparte: pandean con la carga al revés.
    Es optimista: una pieza real pandea antes. No vale para caucho ni TPU."""
    doc, job, project = ctx.doc, ctx.job, ctx.app.project
    started = time.monotonic()
    study = get_study(ctx, p.study)
    part = ctx.part(study.part)
    usable(doc, part, ctx.geometry)
    geo = doc.geometries[part.geometry]
    simple(study)
    lost = sorted({f for c in [*study.fixtures, *study.loads] for f in c.faces} - {f.id for f in geo.faces})
    if lost:
        raise A3DError("face_not_found", f"Una fijación o carga del estudio usa una cara que ya no existe: «{lost[0]}».", status=422,
                       hint="La pieza cambió: vuelve a elegir las caras con fea.set_fixture y fea.set_load.", details={"missing": lost})
    if not study.fixtures:
        raise A3DError("no_fixtures", f"El estudio «{study.name}» no tiene sujeciones.", status=422,
                       hint="Añade una con fea.set_fixture.", details={"study": study.id})
    if not study.loads and not study.gravity:
        raise A3DError("no_loads", f"El estudio «{study.name}» no tiene cargas.", status=422,
                       hint="Añade una carga con fea.set_load o activa el peso propio en fea.update_study.", details={"study": study.id})
    material = material_of(doc, study)
    if material is None:
        raise A3DError("material_missing", f"«{part.name}» no tiene material asignado.", status=422,
                       hint="Asígnale uno con parts.set_material (necesita módulo de Young y de Poisson).", details={"part": part.id})
    if not material.young or material.poisson is None:
        raise A3DError("material_incomplete", f"A «{material.name}» le falta el módulo de Young o el de Poisson.", status=422,
                       hint=stiffness_hint(material.id))
    if family(material.id) in ELASTOMERS:
        raise A3DError("material_unsupported", f"«{material.name}» es caucho o TPU: el pandeo lineal no vale para materiales tan elásticos.",
                       status=422, hint="Calcula la deformación con el modelo hiperelástico en fea.solve; el pandeo lineal solo vale para materiales con módulo de Young estable.")
    density = part.density or material.density
    if study.gravity and (not density or density <= 0):
        raise A3DError("density_missing", f"«{material.name}» no tiene densidad y el estudio cuenta el peso propio.", status=422,
                       hint="Elige un material con densidad o fíjala con parts.set_density.", details={"material": material.id})
    if geo.source == "mesh":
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
        setup = prepare(mesh, geo, study, density or 0)
        check_held(mesh, setup.constraints, doc, study)
        # Factor del material: mismo caso, elástico y lineal, en memoria.
        case = solver.Problem(mesh.nodes, mesh.tets, constraints=setup.constraints, forces=setup.forces,
                              young=material.young, poisson=material.poisson, model="linear")
        found = solver.solve(ccx.path, case, work, job, share=(0.10, 0.22), label="Calculando el factor del material")
        job.check()
        if found.frames[-1].stress is None:
            raise A3DError("solver_failed", "No se pudo calcular la tensión elástica para comparar con el material.")
        # Junto a una sujeción rígida o una esquina viva la tensión sube sin fin al afinar: no sirve para decidir qué manda.
        clear = analyse(case, mesh, setup, found).clear
        stress = found.frames[-1].stress
        material_factor, material_basis, material_warnings = _material_factor(material, stress[clear] if clear.any() else stress)
        # Pandeo: se piden formas de más para que los factores negativos no escondan el primero positivo.
        asked = p.modes + BOUNCE
        factors, shapes = _run(ccx, mesh, setup.constraints, material.young, material.poisson, setup.forces,
                               asked, work, job, (0.24, 0.70),
                               f"Calculando pandeo ({len(mesh.tets):,} elementos)".replace(",", " "))
        job.check()
        surface_nodes = np.unique(mesh.tris)
        positive = sorted([(f, u) for f, u in zip(factors, shapes, strict=True) if math.isfinite(f) and f > 0], key=lambda x: x[0])
        negative = sorted([(f, u) for f, u in zip(factors, shapes, strict=True) if math.isfinite(f) and f < 0], key=lambda x: abs(x[0]))
        rows, shape_rows = _rows(part, mesh, surface_nodes, positive, p.modes, save_shapes=True)
        reverse_rows: list[dict[str, Any]] = []
        if not rows and negative:
            # CalculiX devuelve primero los negativos más alejados de cero: se repite con la carga al revés para tener los cercanos.
            rev_factors, rev_shapes = _run(ccx, mesh, setup.constraints, material.young, material.poisson, -setup.forces,
                                           p.modes, work, job, (0.70, 0.90),
                                           "Buscando formas con la carga al revés", stem="reversa")
            job.check()
            rev_positive = sorted([(f, u) for f, u in zip(rev_factors, rev_shapes, strict=True) if math.isfinite(f) and f > 0], key=lambda x: x[0])
            reverse_rows, _ = _rows(part, mesh, surface_nodes, [(-f, u) for f, u in rev_positive], p.modes, save_shapes=False)
        elif negative:
            reverse_rows, _ = _rows(part, mesh, surface_nodes, negative, p.modes, save_shapes=False)
        if rows and len(rows) < p.modes and len(factors) >= asked:
            warnings.append(f"Solo se obtuvieron {len(rows)} formas de pandeo de las {p.modes} pedidas: la malla tiene pocos grados de libertad.")
        main_factor = float(rows[0]["factor"]) if rows else None
        load_factor = _sig(main_factor, 6) if main_factor is not None else None
        load_n = _sig(main_factor * float(np.linalg.norm(setup.applied)), 6) if main_factor is not None else None
        # Lo más importante primero: qué manda y los avisos que cambian la lectura.
        if not rows:
            warnings.append("No hay ninguna forma de pandeo con factor positivo: la pieza no pandea con la carga actual. "
                            "Si solo trabaja a tracción, es la respuesta correcta.")
            if reverse_rows:
                warnings.append(f"Con todas las cargas al revés (factor negativo) pandearía a partir de {reverse_rows[0]['factor']:.4g}: "
                                "no es un peligro para la carga actual.")
        if main_factor is not None:
            if material_factor is not None:
                if main_factor > material_factor:
                    warnings.append(f"Manda el material: cede con factor {_sig(material_factor, 4):.4g} antes de pandear. "
                                    f"El factor de pandeo {load_factor:.4g} es teórico para esta carga.")
                else:
                    warnings.append(f"Manda el pandeo: se aparta con factor {load_factor:.4g}, antes que el material "
                                    f"(factor {_sig(material_factor, 4):.4g}).")
                if max(main_factor, material_factor) <= 2.0 * min(main_factor, material_factor):
                    warnings.append("El factor de pandeo y el del material están cerca (hasta el doble uno del otro): se suman y "
                                    "la pieza falla antes que cualquiera de los dos por separado.")
            elif material_warnings:
                warnings.extend(material_warnings)
            if main_factor < 3:
                warnings.append(f"El factor de pandeo es {load_factor:.4g}, menor que 3: la pieza está cerca de pandear con la carga actual.")
        elif material_warnings:
            warnings.extend(material_warnings)
        warnings.append("El pandeo lineal es optimista: supone una pieza perfecta y la carga bien centrada; una pieza real pandea antes, "
                        "y en láminas finas curvas bastante antes (hasta varias veces). Es una estimación, no una garantía.")
        if reverse_rows and rows:
            warnings.append(f"Hay formas con factor negativo ({len(reverse_rows)}): pandean con todas las cargas al revés "
                            f"(la primera, factor {reverse_rows[0]['factor']:.4g}); no son peligro para la carga actual.")
        if study.gravity:
            warnings.append("El peso propio está incluido en las cargas del estudio y también se multiplica por el factor de pandeo.")
        if family(material.id) in PRINTED or layer_normal(doc, study) is not None:
            warnings.append("Plástico impreso: la rigidez cambia según la dirección de las capas y con carga mantenida fluye y "
                            "pandea con el tiempo a menos carga que la calculada.")
        is_mesh = geo.source == "mesh"
        draft_reasons: list[str] = []
        if p.quality == "draft":
            draft_reasons.append("Calculado con calidad borrador: la malla es gruesa y el factor es orientativo.")
        if is_mesh:
            draft_reasons.append("Pieza de malla triangular: la forma es aproximada y el factor es orientativo.")
            warnings.append("La pieza es una malla de triángulos: la forma es aproximada, no viene de superficies exactas. "
                            "Toma el factor como borrador, no como certificación.")
        wall = _thickness_mm(geo, surface, job)
        if wall is not None and mesh.size > 0 and wall / mesh.size < 2.0:
            warnings.append(f"La malla tiene {wall / mesh.size:.1f} elementos en el grosor de la pared ({wall:.3g} mm): "
                            "menos de dos elementos en el grosor, así que el pandeo local puede salir mal. Usa quality='fine' o engrosa la pared.")
        if clipped or mesh.coarsened:
            warnings.append("La malla se ha limitado para que quepa en memoria: los detalles pequeños quedan peor resueltos.")
        if rows:
            warnings.append("Para que aguante más: haz la pieza más gruesa en la dirección en que se dobla, más corta, "
                            "añade un apoyo a media altura o un nervio.")
        if material_factor is None and not material_warnings:
            warnings.append(f"«{material.name}» no tiene límite elástico ni resistencia: no se puede comparar con el material.")
        if main_factor is None:
            governs = "material" if material_factor is not None else None
        elif material_factor is None:
            governs = "buckling"
        else:
            governs = "buckling" if main_factor < material_factor else "material"
        assumptions += [
            "Pieza maciza, de material uniforme e igual en todas direcciones.",
            "Pandeo lineal elástico: la pieza es perfecta y la carga está bien centrada.",
            "La forma de pandeo no tiene tamaño: se guarda normalizada con máximo 1 en la superficie y no da mm ni tensiones.",
            "Las fijaciones se suponen perfectamente rígidas; las reales ceden y el factor real suele salir más bajo.",
            "El factor del material usa la tensión elástica máxima lejos de sujeciones y esquinas vivas; fea.solve la da entera.",
            f"Unidades mm, N, MPa; {len(mesh.tets)} elementos y {len(mesh.nodes)} nodos.",
        ]
        summary: dict[str, Any] = {
            "kind": "buckling", "study": study.id, "title": study.name,
            "load_factor": load_factor, "load_n": load_n,
            "material_factor": _sig(material_factor, 6) if material_factor is not None else None,
            "material_basis": material_basis, "governs": governs,
            "part": part.id, "part_name": part.name,
            "material": material.id, "material_name": material.name, "model": "linear", "quality": p.quality,
            "draft": p.quality == "draft" or is_mesh, **({"draft_reason": " ".join(draft_reasons)} if draft_reasons else {}),
            "max_von_mises": None, "max_displacement": None, "factor": None,
            "modes": rows, "reverse": reverse_rows,
            "mesh": msh.summary(mesh), "warnings": warnings, "assumptions": assumptions,
            "shape_scale": "normalizado, máximo 1 en la superficie (relativo, sin unidades)",
            "physical_test": ("Sujeta la pieza como en el cálculo y aplica la carga en escalones. Mide el desplazamiento lateral en el punto "
                              "que más se aparta: si crece de golpe, pandea. Ensaya varias piezas y apártate: puede doblarse de golpe."),
        }
        summary["seconds"] = round(time.monotonic() - started, 1)
        summary["tools"] = {"gmsh": gmsh.version, "calculix": ccx.version}
        definition = {"origin": "buckling", "study": study.id, "part": part.id, "modes": p.modes, "quality": p.quality}
        design = design_key(doc, study)
        job.check()
        job.progress(0.94, "Guardando el resultado")
        head = {"title": study.name, "design": design, "definition": definition, "summary": summary}
        rid = modal.store_result(ctx, project, geo=geo, mesh=mesh, head=head, fields=[], shapes=shape_rows, study_id=study.id)
        job.progress(1.0, "Pandeo calculado")
        return {"result": rid, **summary}
    finally:
        shutil.rmtree(work, ignore_errors=True)


__all__ = ["BucklingParams", "buckling"]
