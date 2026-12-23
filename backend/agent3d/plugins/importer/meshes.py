"""Importar STL y 3MF como piezas de malla: unidades confirmadas, defectos dichos y caras deducidas."""

from __future__ import annotations

import math
from collections import Counter
from pathlib import Path
from typing import Any, Literal

import numpy as np
from pydantic import Field

from ...core.bus import Context, Params, command
from ...core.errors import A3DError
from ...core.jobs import JobContext
from ...core.models import Document, Geometry, Group, Part, Pose, Vec3
from ...core.project import Project, new_id
from ..assembly.bounds import world_bounds
from .matching import clean
from .mesh_check import MAX_CROSS, Report, crossings, describe, repair
from .mesh_read import MAX_ITEMS, MAX_TRIANGLES, Body, Content, read
from .mesh_regions import build

Unit = Literal["mm", "cm", "m", "in", "ft", "um"]
MM: dict[str, float] = {"mm": 1.0, "cm": 10.0, "m": 1000.0, "in": 25.4, "ft": 304.8, "um": 0.001}
SUFFIXES = (".stl", ".3mf")
FILES = Field(min_length=1, max_length=200, description="Archivos .stl o .3mf dentro de las carpetas permitidas. Varios STL a la vez "
              "conservan su posición entre sí: así se trae un conjunto exportado pieza a pieza")
NOTES = {
    "truncated": ("mesh_truncated", "el archivo está cortado: puede que falten triángulos."),
    "not_finite": ("mesh_damaged", "se descartaron triángulos con números imposibles ({n})."),
    "skipped": ("mesh_skipped", "se omitieron {n} objetos que son soportes u otras ayudas de impresión."),
    "extensions": ("mesh_extension", "usa extensiones del formato que no se leen (celosías, capas o similares): puede faltar algo."),
}


def suggest(size: float) -> list[dict[str, Any]]:
    """Unidades por orden de verosimilitud para un modelo cuya mayor medida es `size`. Las piezas que se fabrican rondan los 80 mm."""
    def odd(unit: str) -> float:
        # Casi todos los STL vienen en milímetros: las demás tienen que explicar el tamaño mucho mejor.
        return abs(math.log10(max(size * MM[unit], 1e-12) / 80)) + (0.0 if unit == "mm" else 0.9)

    return [{"unit": u, "max_mm": float(f"{size * MM[u]:.4g}"), "fits": odd(u) < 1.9} for u in sorted(("mm", "cm", "in", "m", "um"), key=odd)]


def _span(contents: list[Content]) -> tuple[np.ndarray, np.ndarray]:
    low, high = np.full(3, np.inf), np.full(3, -np.inf)
    for b in (b for c in contents for b in c.bodies):
        p = b.vertices @ b.matrix[:3, :3].T + b.matrix[:3, 3]
        low, high = np.minimum(low, p.min(axis=0)), np.maximum(high, p.max(axis=0))
    return low, high


def _read_all(ctx: Context, paths: list[str], job: JobContext | None = None) -> list[tuple[Path, Content]]:
    files = [ctx.app.resolve(p, suffixes=SUFFIXES, base="") for p in dict.fromkeys(paths)]
    out: list[tuple[Path, Content]] = []
    total = 0
    for i, f in enumerate(files):
        if job:
            job.progress(0.15 * i / len(files), f"Leyendo «{f.name}»")
        out.append((f, read(f, job.check if job else lambda: None)))
        total += sum(len(b.faces) for b in out[-1][1].bodies)
        if total > MAX_TRIANGLES * 2:
            raise A3DError("mesh_too_large", "Los archivos suman demasiados triángulos.", hint="Impórtalos en varias tandas.")
    return out


def _units(files: list[tuple[Path, Content]]) -> tuple[str | None, dict[str, Any]]:
    """Unidad que dicen los propios archivos, si coinciden, y propuesta por tamaño."""
    said = {c.unit for _, c in files}
    low, high = _span([c for _, c in files])
    size = [float(f"{x:.6g}") for x in high - low]
    options = suggest(max(size))
    own = next(iter(said)) if len(said) == 1 else None
    return own, {"size": size, "file_unit": own, "suggested": own or options[0]["unit"], "sure": bool(own) or sum(o["fits"] for o in options) == 1,
                 "options": options}


class InfoParams(Params):
    paths: list[str] = FILES


@command("import.mesh_info", "Mirar un STL o 3MF", blocking=True, examples=[{"paths": ["subidas/u_1a2b3c4d/soporte.stl"]}])
def mesh_info(ctx: Context, p: InfoParams) -> dict[str, Any]:
    """Mira un STL o 3MF sin importarlo: tamaño, unidades, triángulos, cuerpos y si está abierto. Úsalo antes de import.mesh.

    Un STL no dice sus unidades. `size` son las medidas tal como vienen y `options` lo que serían en cada unidad, de más a menos verosímil;
    `suggested` es solo una propuesta por tamaño. Con `sure` = false pregunta al usuario cuánto mide de verdad la pieza."""
    files = _read_all(ctx, p.paths)
    own, units = _units(files)
    rows = []
    for path, content in files:
        # Los objetos repetidos de un 3MF comparten forma: se miran una vez.
        seen: dict[int, Report] = {}
        for b in content.bodies:
            if b.source not in seen:
                seen[b.source] = repair(b.vertices, b.faces)[3]
        first = {b.source: b for b in reversed(content.bodies)}
        rows.append({
            "path": str(path), "name": path.name, "format": content.kind, "objects": len(content.bodies),
            "triangles": sum(len(b.faces) for b in content.bodies), "bodies": sum(seen[b.source].bodies for b in content.bodies),
            "names": [clean(b.name) for b in content.bodies if b.name][:20], "has_color": any(b.color for b in content.bodies),
            "closed": all(r.closed for r in seen.values()),
            "issues": [w["message"] for s, r in seen.items() for w in describe(_scaled(r, units["suggested"]), first[s].name or path.stem)][:20],
        })
    return {**units, "files": rows, "triangles": sum(r["triangles"] for r in rows)}


def _scaled(r: Report, unit: str) -> Report:
    r.hole_span *= MM[unit]
    return r


class MeshParams(Params):
    paths: list[str] = FILES
    unit: Unit | None = Field(None, description="Unidad del archivo. Obligatoria en STL, que no la guarda: mira import.mesh_info y confírmala con "
                              "el usuario si hay duda. En 3MF se usa la del archivo salvo que la cambies aquí")
    mode: Literal["merge", "replace"] = Field("merge", description="merge añade las piezas al proyecto abierto; replace abre un proyecto nuevo")
    place: Literal["beside", "file"] = Field("beside", description="Con mode=merge y piezas ya en el proyecto: beside deja lo importado al lado del conjunto, "
                                             "separado en X y apoyado en Z = 0; file respeta las coordenadas del archivo, para una malla que ya viene en su sitio")
    position: Vec3 | None = Field(None, description="Dónde dejarlo, en mm: X e Y del centro y Z del punto más bajo de lo importado. Manda sobre `place`")
    split: bool = Field(False, description="Separar en una pieza cada cuerpo suelto, para un conjunto exportado en un solo STL")
    discard: bool = Field(False, description="Con mode=replace, descartar los cambios sin guardar del proyecto abierto")


@command("import.mesh", "Importar STL o 3MF", kind="control", job=True, examples=[
    {"paths": ["subidas/u_1a2b3c4d/soporte.stl"], "unit": "mm"},
    {"paths": ["subidas/u_1a2b3c4d/conjunto.3mf"], "split": True},
    {"paths": ["subidas/u_1a2b3c4d/tapa.stl"], "unit": "mm", "position": [0, 0, 40]},
])
def import_mesh(ctx: Context, p: MeshParams) -> dict[str, Any]:
    """Importa mallas STL o 3MF como piezas. Prefiere import.step cuando haya STEP: una malla no tiene superficies exactas.

    Se unen los vértices y se giran las caras del revés; los huecos no se tapan. Las caras se deducen (planas, cilíndricas, cónicas, esféricas
    y curvas), así que se pueden señalar y medir con error de malla. Lee siempre `warnings`: dice qué falta y qué está mal. Después suele
    hacer falta parts.set_material, porque sin material no hay masa. Si el proyecto ya tiene piezas, lo nuevo queda al lado y no dentro del
    conjunto (`place`, `position`); lo importado a la vez conserva su posición entre sí. `offset` dice cuánto se movió respecto al archivo."""
    from . import _unsaved

    app = ctx.app
    project, revision = app.project, app.project.revision
    if p.mode == "replace" and project.dirty and not p.discard:
        raise _unsaved()
    files = _read_all(ctx, p.paths, ctx.job)
    own, units = _units(files)
    unit = p.unit or own
    if unit is None:
        raise A3DError("unit_needed", "Falta la unidad: un STL no la guarda.", status=422,
                       hint=f"Por su tamaño parece {units['suggested']}. Confírmalo con el usuario y repite con `unit`.", details=units)
    warnings: list[dict[str, Any]] = []

    def warn(code: str, message: str, **extra: Any) -> None:
        if len(warnings) < 200:
            warnings.append({"code": code, "message": message, **extra})

    if p.unit and own and p.unit != own:
        warn("unit_changed", f"El archivo dice {own} y se ha leído en {p.unit}, como pediste.")
    for path, content in files:
        for key, n in content.notes.items():
            if n:
                warn(NOTES[key][0], f"«{path.name}»: {NOTES[key][1].format(n=n)}")

    target = project if p.mode == "merge" else Project()
    taken = {x.name.casefold() for x in ctx.doc.parts.values()} if p.mode == "merge" else set()
    # Cada forma distinta se prepara una vez; las repeticiones de un 3MF la comparten.
    jobs = [(path, b) for path, c in files for b in c.bodies]
    if p.split and len(jobs) > MAX_ITEMS:
        raise A3DError("mesh_too_large", "Demasiados objetos para separarlos en cuerpos.")
    done: dict[tuple[str, int, bytes], list[tuple[Geometry, np.ndarray]]] = {}
    placed: list[tuple[Path, Body, Geometry, np.ndarray, str]] = []
    for i, (path, b) in enumerate(jobs):
        base = clean(b.name) or path.stem
        label = f" {i + 1} de {len(jobs)}" if len(jobs) > 1 else ""
        matrix, bake = _rigid(b.matrix)
        key = (str(path), b.source, bake.round(9).tobytes())
        if key not in done:
            ctx.job.progress(0.15 + 0.8 * i / len(jobs), f"Revisando la malla{label}")
            done[key] = _prepare(ctx, target, b.vertices @ bake.T * MM[unit], b.faces, base[:120], p.split, warn)
        for n, (geo, offset) in enumerate(done[key]):
            m = matrix.copy()
            m[:3, 3] = m[:3, 3] * MM[unit] + m[:3, :3] @ offset
            placed.append((path, b, geo, m, f"{base[:112]} {n + 1}" if len(done[key]) > 1 else base[:120]))
    if not placed:
        raise A3DError("mesh_empty", "La malla no tiene ninguna superficie con área.", details=warnings)
    ctx.job.progress(0.97, "Colocando las piezas")

    ids: list[str] = []
    offset = np.zeros(3)

    def unique(name: str) -> str:
        n, out = 1, name
        while out.casefold() in taken:
            n += 1
            out = f"{name[:112]} ({n})"
        taken.add(out.casefold())
        return out

    def fill(doc: Document) -> None:
        folders: dict[Path, str] = {}
        for path, content in files:
            mine = sum(1 for x in placed if x[0] == path)
            if mine > 1:
                gid = new_id("a")
                doc.groups[gid] = Group(id=gid, name=(clean(content.title) or path.stem)[:120])
                folders[path] = gid
        for path, b, geo, m, name in placed:
            pid = new_id("p")
            ids.append(pid)
            pose = Pose(position=tuple(float(x) for x in m[:3, 3] + offset), quat=_quat(m[:3, :3]))
            doc.geometries[geo.id] = geo
            doc.parts[pid] = Part(id=pid, name=unique(name), geometry=geo.id, parent=folders.get(path), pose=pose, home=pose.model_copy(), color=b.color)

    if p.mode == "replace":
        d = target.document
        d.name = (clean(files[0][1].title) or files[0][0].stem)[:120]
        offset = _offset(p, target, placed)
        fill(d)
        for key_ in ("mode", "environment", "finish", "edges", "shadows", "grid"):
            setattr(target.session, key_, getattr(project.session, key_))
        with app.bus.lock:
            ctx.job.check()
            if app.project is not project or (project.revision != revision and not p.discard):
                raise _unsaved()
            app.replace_project(target, ctx.actor)
    else:
        with app.bus.lock:
            ctx.job.check()
            if app.project is not project:
                raise A3DError("project_changed", "Se abrió otro proyecto mientras se importaba.", hint="Repite la importación.")
            offset = _offset(p, project, placed)
            ctx.commit(fill, f"Importar {files[0][0].stem}" + (f" y {len(files) - 1} más" if len(files) > 1 else ""))
            session = project.session.model_copy(deep=True)
            session.selection.parts, session.selection.faces = ids[:], []
            app.set_session(session, ctx.actor)
            d = project.document

    low, high = world_bounds(target.geometry, [d.parts[x] for x in ids])
    biggest = max(b - a for a, b in zip(low, high, strict=True))
    if biggest > 10_000 or biggest < 0.5:
        warn("size_odd", f"En {unit} mide {biggest:.4g} mm de punta a punta. Comprueba la unidad; si no es esa, deshaz e impórtalo otra vez.")
    kind = "El 3MF" if all(c.kind == "3mf" for _, c in files) else "El STL"
    missing = ["materials", "exact_surfaces"] + ([] if any(b.color for _, b in jobs) else ["color"]) + ([] if all(b.name for _, b in jobs) and kind == "El 3MF" else ["names"])
    lacks = "material, color ni superficies exactas" if "color" in missing else "material ni superficies exactas"
    warn("mesh_only", f"{kind} no trae {lacks}: las caras se han deducido y sus medidas son aproximadas. Asigna un material para tener masa.")
    return {
        "name": d.name, "mode": p.mode, "parts": len(ids), "geometries": len({x[2].id for x in placed}), "unit": unit,
        "triangles": sum(x[2].triangles for x in placed), "faces": dict(Counter(f.kind for x in placed for f in x[2].faces)),
        "bounds": {"min": low, "max": high}, "offset": [round(float(x), 4) for x in offset], "closed": all(x[2].closed for x in placed), "part_ids": ids[:500], "missing": missing, "warnings": warnings,
    }


def _offset(p: MeshParams, project: Project, placed: list[tuple[Path, Body, Geometry, np.ndarray, str]]) -> np.ndarray:
    """Cuánto se mueve todo lo importado, en bloque, para dejarlo donde toca."""
    present = list(project.document.parts.values())
    if p.position is None and (p.place == "file" or not present):
        return np.zeros(3)
    points = [project.geometry.mesh(geo.id).positions @ m[:3, :3].T + m[:3, 3] for _, _, geo, m, _ in placed]
    low, high = np.min([x.min(axis=0) for x in points], axis=0), np.max([x.max(axis=0) for x in points], axis=0)
    base = np.array([(low[0] + high[0]) / 2, (low[1] + high[1]) / 2, low[2]])
    if p.position is not None:
        return np.array(p.position) - base
    a, b = (np.array(x) for x in world_bounds(project.geometry, present))
    gap = float(np.clip(0.15 * max(b[0] - a[0], high[0] - low[0]), 10, 60))
    return np.array([math.ceil(b[0] + gap - low[0]), (a[1] + b[1]) / 2 - base[1], -low[2]])


def _prepare(ctx: Context, target: Project, v: np.ndarray, f: np.ndarray, name: str, split: bool, warn: Any) -> list[tuple[Geometry, np.ndarray]]:
    """Arregla, comprueba y registra una forma. Con `split`, una por cuerpo suelto. `v` en mm."""
    v, f, label, report = repair(v, f)
    if not len(f):
        warn("mesh_empty", f"«{name}» se omitió: no tiene superficie.")
        return []
    if report.bodies > 1 and not split:
        warn("mesh_bodies", f"«{name}» son {report.bodies} cuerpos sueltos en una sola pieza. Si son piezas distintas, deshaz e impórtalo separando cuerpos (split=true).",
             bodies=report.bodies)
    pieces = [label == i for i in range(report.bodies)] if split and 1 < report.bodies <= 2000 else [np.ones(len(f), bool)]
    if split and report.bodies > 2000:
        warn("mesh_bodies", f"«{name}» tiene {report.bodies} cuerpos: demasiados para separarlos.")
    out = []
    for i, mask in enumerate(pieces):
        ctx.job.check()
        title = f"{name} {i + 1}" if len(pieces) > 1 else name
        used, index = np.unique(f[mask], return_inverse=True)
        pv, pf = v[used], index.reshape(-1, 3)
        r = report
        if len(pieces) > 1:
            pv, pf, _, r = repair(pv, pf)
        r.crossings, r.crossing_at = crossings(pv, pf, ctx.job.check) if len(pf) <= MAX_CROSS else (None, None)
        found = describe(r, title)
        for w in found:
            warn(w.pop("code"), w.pop("message"), **w)
        ctx.job.progress(None, f"Buscando las caras de «{title}»")
        mesh, faces = build(pv, pf)
        issues = [w for w in (x["message"].split("»: ", 1)[-1] for x in describe(r, "")) if "ha girado" not in w and "han girado" not in w]
        geo = target.geometry.add_mesh(mesh, title, faces=faces, closed=r.closed, issues=[w[0].upper() + w[1:] for w in issues])
        out.append((geo, np.zeros(3)))
    return out


def _rigid(m: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Separa un giro y traslación (la pose) de lo que deforma: escala o espejo, que se aplica a los vértices."""
    a = m[:3, :3]
    if abs(np.linalg.det(a)) < 1e-12:
        raise A3DError("mesh_invalid", "El 3MF aplasta un objeto con una transformación sin volumen.")
    u, _, vt = np.linalg.svd(a)
    r = u @ np.diag([1, 1, np.sign(np.linalg.det(u @ vt))]) @ vt
    bake = r.T @ a
    out = np.eye(4)
    out[:3, :3], out[:3, 3] = r, m[:3, 3]
    return out, np.eye(3) if np.allclose(bake, np.eye(3), atol=1e-6) else bake


def _quat(r: np.ndarray) -> tuple[float, float, float, float]:
    from scipy.spatial.transform import Rotation

    return tuple(float(x) + 0.0 for x in Rotation.from_matrix(r).as_quat())  # type: ignore[return-value]
