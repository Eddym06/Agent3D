"""Impresión 3D: orientar, revisar, laminar con OrcaSlicer y leer el resultado."""

from __future__ import annotations

import re
import shutil
import tempfile
import uuid
from pathlib import Path
from typing import Any, Literal

import trimesh
from fastapi import APIRouter, Request
from fastapi.responses import FileResponse
from pydantic import Field

from ...core.bus import Context, Params, command
from ...core.errors import A3DError, NotFound
from ...core.models import Part
from . import gcode, orca
from .check import WARP, Solid, best_orientations, check, quat_down, rotation

router = APIRouter()
_NOTE = "Reglas geométricas orientativas. Confirma con el laminado y, si es crítico, con una pieza de prueba."


def _settings(ctx: Context) -> dict[str, Any]:
    return ctx.doc.ext.get("print", {})


def _quat(ctx: Context, part: str) -> list[float]:
    """Orientación elegida o, si no hay, la que tiene en el ensamble."""
    return _settings(ctx).get("quat", {}).get(part) or list(ctx.part(part).pose.quat)


def _solid(ctx: Context, part: str, quality: str = "draft") -> Solid:
    s = Solid(ctx.geometry.mesh(ctx.part(part).geometry, quality))
    if s.volume <= 0:
        raise A3DError("not_solid", f"«{ctx.part(part).name}» no es un sólido cerrado.", hint="Repárala en el CAD y vuelve a importarla.")
    return s


def _included(ctx: Context, part: Part) -> bool:
    """Lo que alguien eligió; si nadie ha elegido, todo menos lo que se compra. La interfaz aplica la misma regla."""
    return part.visible and _settings(ctx).get("include", {}).get(part.id, part.supply != "buy")


def _parts(ctx: Context, parts: list[str]) -> list[str]:
    chosen = parts or [p.id for p in ctx.doc.parts.values() if _included(ctx, p)]
    for p in chosen:
        ctx.part(p)
    if not chosen:
        raise A3DError("nothing_to_print", "No hay ninguna pieza elegida para imprimir.",
                       hint="Elige con print.include. Las ocultas no cuentan y las compradas empiezan fuera.")
    return chosen


@command("print.parts", "Qué se imprime")
def parts_(ctx: Context) -> dict[str, Any]:
    """Piezas visibles y cuáles se van a imprimir: son las que usan print.layout, print.check y print.slice cuando no les dices `parts`.
    De entrada van todas menos las compradas (supply = buy). `chosen` = true si alguien lo decidió a mano. Se cambia con print.include."""
    picked = _settings(ctx).get("include", {})
    rows = [{"id": p.id, "name": p.name, "supply": p.supply, "include": _included(ctx, p), "chosen": p.id in picked}
            for p in ctx.doc.parts.values() if p.visible]
    return {"parts": rows, "included": sum(r["include"] for r in rows), "hidden": len(ctx.doc.parts) - len(rows)}


class IncludeParams(Params):
    parts: list[str] = Field([], description="Vacío = todas las visibles")
    how: Literal["add", "remove", "only", "default"] = Field(
        "add", description="add las incluye, remove las aparta, only imprime solo estas, default olvida lo elegido y vuelve a la regla de partida")


@command("print.include", "Elegir qué se imprime", kind="edit", targets=lambda p: p.parts, examples=[
    {"parts": ["p_1a2b3c4d"], "how": "only"}, {"how": "remove"}])
def include(ctx: Context, p: IncludeParams) -> dict[str, Any]:
    """Elige qué piezas van a la cama. Se guarda con el proyecto y es lo mismo que ve la persona en «Piezas en la cama».
    No oculta ni cambia nada más: para decir cómo se consigue una pieza usa guide.assign."""
    for pid in p.parts:
        ctx.part(pid)
    chosen = set(p.parts) or {x.id for x in ctx.doc.parts.values() if x.visible}
    picked = {k: v for k, v in _settings(ctx).get("include", {}).items() if k in ctx.doc.parts}
    if p.how == "default":
        picked = {k: v for k, v in picked.items() if k not in chosen}
    elif p.how == "only":
        picked = {k: k in chosen for k in ctx.doc.parts}
    else:
        picked |= dict.fromkeys(chosen, p.how == "add")
    settings = {k: v for k, v in _settings(ctx).items() if k != "include"}
    ctx.doc.ext["print"] = {**settings, **({"include": picked} if picked else {})}
    return {"parts": [x.id for x in ctx.doc.parts.values() if _included(ctx, x)]}


class OrientParams(Params):
    parts: list[str] = Field(min_length=1)
    face: str | None = Field(None, description="Cara que va sobre la cama; exige una sola pieza")
    quat: tuple[float, float, float, float] | None = Field(None, description="Orientación exacta [x, y, z, w]")
    overhang_angle: float = Field(45, ge=10, le=80, description="Grados desde la vertical a partir de los que hace falta soporte")


@command("print.orient", "Orientar para imprimir", kind="edit", targets=lambda p: p.parts,
         examples=[{"parts": ["p_1a2b3c4d"]}, {"parts": ["p_1a2b3c4d"], "face": "f_9c8b7a6d"}])
def orient(ctx: Context, p: OrientParams) -> dict[str, Any]:
    """Elige cómo se apoya cada pieza en la cama. Sin `face` ni `quat` busca la mejor: menos soporte, más apoyo y menos altura.
    No mueve la pieza en el ensamble. Las capas son más débiles entre sí: si la pieza sufre tracción vertical, elige tú."""
    if (p.face or p.quat) and len(p.parts) != 1:
        raise A3DError("one_part", "Para elegir cara u orientación exacta indica una sola pieza.")
    out = {}
    quats = dict(_settings(ctx).get("quat", {}))
    for pid in p.parts:
        s = _solid(ctx, pid)
        if p.face:
            face = next((f for f in ctx.doc.geometries[ctx.part(pid).geometry].faces if f.id == p.face), None)
            if face is None:
                raise NotFound("face", p.face, [f.id for f in ctx.doc.geometries[ctx.part(pid).geometry].faces])
            if face.kind != "plane":
                raise A3DError("face_not_flat", "Esa cara no es plana y no puede apoyarse en la cama.", hint="Elige una cara de tipo plane.")
            mask = s.face_of == [f[0] for f in s.faces].index(p.face)
            quats[pid] = quat_down((s.normal[mask] * s.area[mask][:, None]).sum(axis=0))
            out[pid] = {"quat": quats[pid]}
        elif p.quat:
            quats[pid] = list(p.quat)
            out[pid] = {"quat": quats[pid]}
        else:
            options = best_orientations(s, p.overhang_angle, 0.2)
            quats[pid] = options[0]["quat"]
            out[pid] = {"quat": quats[pid], "options": options}
    ctx.doc.ext["print"] = {**_settings(ctx), "quat": quats}
    return out


class LayoutParams(Params):
    parts: list[str] = Field([], description="Vacío = las elegidas en print.include")
    bed: tuple[float, float, float] = Field((256, 256, 256), description="Volumen de impresión en mm")


@command("print.layout", "Repartir en la cama")
def layout(ctx: Context, p: LayoutParams) -> dict[str, Any]:
    """Coloca las piezas en filas sobre la cama, centrada en el origen. Es una vista previa: al laminar, OrcaSlicer reparte a su manera."""
    boxes = []
    for pid in _parts(ctx, p.parts):
        r = rotation(_quat(ctx, pid))
        pts = ctx.geometry.mesh(ctx.part(pid).geometry, "draft").positions @ r.T
        boxes.append((pid, pts.min(axis=0), pts.max(axis=0)))
    boxes.sort(key=lambda b: -(b[2][1] - b[1][1]))
    gap, x, y, row = 6.0, 0.0, 0.0, 0.0
    placed = []
    for pid, lo, hi in boxes:
        w, h = hi[0] - lo[0], hi[1] - lo[1]
        if x and x + w > p.bed[0]:
            x, y, row = 0.0, y + row + gap, 0.0
        placed.append((pid, x - lo[0], y - lo[1], -lo[2]))
        x, row = x + w + gap, max(row, h)
        width = x - gap
    depth = y + row
    width = max(px + hi[0] for (_, px, _, _), (_, _, hi) in zip(placed, boxes, strict=True))
    return {"bed": p.bed, "fits": bool(width <= p.bed[0] and depth <= p.bed[1]),
            "poses": {pid: {"position": [round(float(px - width / 2), 4), round(float(py - depth / 2), 4), round(float(pz), 4)],
                            "quat": _quat(ctx, pid)} for pid, px, py, pz in placed}}


class CheckParams(Params):
    parts: list[str] = Field([], description="Vacío = las elegidas en print.include")
    material: str | None = Field(None, description=f"Uno de {', '.join(WARP)}. Vacío = el de cada pieza, o PLA")
    nozzle: float = Field(0.4, ge=0.1, le=1.2, description="Boquilla en mm")
    layer_height: float = Field(0.2, ge=0.04, le=0.8, description="Altura de capa en mm")
    overhang_angle: float = Field(45, ge=10, le=80, description="Grados desde la vertical")
    bed: tuple[float, float, float] = Field((256, 256, 256), description="Volumen de impresión en mm")


@command("print.check", "Revisar para imprimir", kind="query", job=True, targets=lambda p: p.parts,
         examples=[{}, {"parts": ["p_1a2b3c4d"], "material": "abs"}])
def check_(ctx: Context, p: CheckParams) -> dict[str, Any]:
    """Busca problemas antes de laminar, sin necesidad de OrcaSlicer: voladizos, paredes delgadas, poco apoyo, vuelco, tamaño y
    riesgo de que se despeguen las esquinas (warping). Cada aviso trae las caras afectadas y cómo arreglarlo."""
    if p.material and p.material not in WARP:
        raise A3DError("material_unknown", f"«{p.material}» no es un material de impresión conocido.", details={"known": list(WARP)})
    chosen = _parts(ctx, p.parts)
    out = {}
    for i, pid in enumerate(chosen):
        part = ctx.part(pid)
        ctx.job.progress(i / len(chosen), part.name)
        material = p.material or (part.material if part.material in WARP else "pla")
        result = check(_solid(ctx, pid), _quat(ctx, pid), material=material, nozzle=p.nozzle, layer=p.layer_height,
                       limit=p.overhang_angle, bed=p.bed)
        out[pid] = {"name": part.name, "material": material, "material_assumed": p.material is None and part.material not in WARP, **result}
    levels = [w["level"] for r in out.values() for w in r["warnings"]]
    return {"parts": out, "high": levels.count("high"), "medium": levels.count("medium"), "note": _NOTE}


@command("print.slicer", "Estado del laminador")
def slicer(ctx: Context) -> dict[str, Any]:
    """Dice si OrcaSlicer está disponible y, si no, qué se descargaría."""
    exe = orca.find(ctx.app.home)
    return {"available": exe is not None, "path": str(exe) if exe else None,
            "download": None if exe else {"version": orca.VERSION, "bytes": orca.BYTES, "url": orca.URL, "license": "AGPL-3.0"}}


@command("print.install_slicer", "Descargar OrcaSlicer", kind="control", job=True,
         confirm=f"Descarga OrcaSlicer {orca.VERSION} ({orca.BYTES >> 20} MB) desde su GitHub oficial.")
def install(ctx: Context) -> dict[str, Any]:
    """Descarga la versión portátil fijada, comprueba su sha256 y la guarda en la carpeta de Agent3D. No instala nada en Windows."""
    return {"path": str(orca.find(ctx.app.home) or orca.install(ctx.app.home, ctx.job))}


def _exe(ctx: Context) -> Path:
    exe = orca.find(ctx.app.home)
    if exe is None:
        raise orca.missing()
    return exe


class ProfilesParams(Params):
    search: str = Field("", description="Filtra impresoras por marca o modelo, por ejemplo «bambu a1 0.4»")
    printer: str | None = Field(None, description="Nombre exacto: devuelve sus calidades y filamentos")


@command("print.profiles", "Perfiles de impresión", blocking=True, examples=[{"search": "ender 3"}, {"printer": "Bambu Lab A1 0.4 nozzle"}])
def profiles(ctx: Context, p: ProfilesParams) -> dict[str, Any]:
    """Lista impresoras o, para una impresora, sus calidades (process) y filamentos compatibles."""
    exe = str(_exe(ctx))
    if p.printer is None:
        found = orca.printers(exe, p.search)
        return {"count": len(found), "printers": found[:60]}
    machine = orca.flat(exe, "machine", p.printer)
    return {"printer": p.printer, "bed": orca.bed_of(machine), "nozzle": machine.get("nozzle_diameter"),
            "default_process": machine.get("default_print_profile"), "default_filament": machine.get("default_filament_profile"),
            "plates": list(orca.BEDS), "default_plate": orca.default_plate(exe, p.printer, machine),
            "processes": orca.compatible(exe, "process", p.printer), "filaments": orca.compatible(exe, "filament", p.printer)}


class SliceParams(Params):
    printer: str = Field(description="Nombre exacto de print.profiles")
    process: str | None = Field(None, description="Calidad; vacío = la predeterminada de la impresora")
    filament: str | None = Field(None, description="Filamento; vacío = el predeterminado de la impresora")
    plate: Literal["Textured PEI Plate", "High Temp Plate", "Cool Plate", "Engineering Plate", "Supertack Plate"] | None = Field(
        None, description="Cama montada en la impresora: fija su temperatura. Vacío = la que suele traer de fábrica. High Temp Plate = PEI liso")
    parts: list[str] = Field([], description="Vacío = las elegidas en print.include")
    supports: bool | None = Field(None, description="Vacío = lo que diga el perfil")
    infill: int | None = Field(None, ge=0, le=100, description="Relleno en %")
    layer_height: float | None = Field(None, ge=0.04, le=0.8, description="mm")
    walls: int | None = Field(None, ge=1, le=20)
    brim: bool | None = None


@command("print.slice", "Laminar", kind="query", job=True, targets=lambda p: p.parts,
         examples=[{"printer": "Bambu Lab A1 0.4 nozzle", "supports": True, "infill": 20}])
def slice_(ctx: Context, p: SliceParams) -> dict[str, Any]:
    """Lamina con OrcaSlicer. Devuelve tiempo, gramos y el archivo listo para la impresora, con el
    detalle de cada placa (`plates`): si las piezas no caben juntas, OrcaSlicer usa varias. El tiempo y el material son la estimación del laminador.
    `plate` es la cama para la que se laminó y `bed_temperature` sus °C: tiene que ser la que hay puesta. No envía nada a la impresora."""
    exe = _exe(ctx)
    machine = dict(orca.flat(str(exe), "machine", p.printer))
    process_name = p.process or machine.get("default_print_profile") or ""
    filament_name = p.filament or next(iter(machine.get("default_filament_profile") or []), "")
    process = dict(orca.flat(str(exe), "process", process_name))
    filament = dict(orca.flat(str(exe), "filament", filament_name))
    plate = p.plate or orca.default_plate(str(exe), p.printer, machine)
    heat = orca.bed_temperature(filament, plate)
    if heat == 0:
        fits = [b for b in orca.BEDS if orca.bed_temperature(filament, b)]
        raise A3DError("plate_unsupported", f"«{filament_name}» no se imprime sobre «{plate}».", details={"plates": fits},
                       hint=f"Con ese filamento sirven: {', '.join(fits)}. Elige la que tenga puesta la impresora." if fits else "Elige otro filamento.")
    changes = {"enable_support": None if p.supports is None else str(int(p.supports)),
               "sparse_infill_density": None if p.infill is None else f"{p.infill}%",
               "layer_height": None if p.layer_height is None else str(p.layer_height),
               "wall_loops": None if p.walls is None else str(p.walls),
               "brim_type": None if p.brim is None else ("outer_only" if p.brim else "no_brim")}
    process.update({k: v for k, v in changes.items() if v is not None})
    work = Path(tempfile.mkdtemp(prefix="a3d-print-", dir=ctx.app.home / "cache"))
    try:
        chosen = _parts(ctx, p.parts)
        stls, big, (bx, by, bz) = [], [], orca.bed_of(machine)
        for i, pid in enumerate(chosen):
            ctx.job.progress(0.1 * i / len(chosen), f"Preparando {ctx.part(pid).name}")
            mesh = ctx.geometry.mesh(ctx.part(pid).geometry, "fine")
            tm = trimesh.Trimesh(mesh.positions @ rotation(_quat(ctx, pid)).T, mesh.triangles, process=True)
            tm.apply_translation([0, 0, -tm.bounds[0][2]])
            x, y, z = tm.extents
            if z > bz or min(x, y) > min(bx, by) or max(x, y) > max(bx, by):
                big.append({"part": pid, "name": ctx.part(pid).name, "size": [round(float(v), 1) for v in (x, y, z)]})
            stls.append(work / f"{i:03d}.stl")
            tm.export(stls[-1])
        if big:
            raise A3DError("too_big", f"No cabe en {bx:.0f} × {by:.0f} × {bz:.0f} mm: {', '.join(b['name'] for b in big)}.",
                           hint="Exclúyela, oriéntala con print.orient, divídela en el CAD o elige una impresora mayor.", details={"parts": big})
        ctx.job.progress(0.12, "Laminando")
        texts, packed = orca.slice_(exe, stls, work, {"machine": machine, "process": process, "filament": filament}, plate, ctx.job)
        ctx.job.progress(0.78, "Leyendo el recorrido")
        paths = [gcode.parse(t, lambda f, i=i: ctx.job.progress(0.78 + 0.2 * (i + f) / len(texts))) for i, t in enumerate(texts)]
        key = uuid.uuid4().hex[:10]
        if not any(path.layers for path in paths):
            raise A3DError("slice_empty", "El laminado salió vacío.", hint="Comprueba que la pieza no sea más fina que una línea.")
        folder = _paths(ctx.app.home)
        for old in sorted(folder.glob("*.a3dg"), key=lambda f: -f.stat().st_mtime)[20:]:
            old.unlink(missing_ok=True)
        plates = []
        for i, path in enumerate(paths):
            name = key if i == 0 else f"{key}_{i + 1}"
            (folder / f"{name}.a3dg").write_bytes(path.encode())
            plates.append({"toolpath": name, "layers": len(path.layers), "time_s": path.info["time_s"], "filament_g": path.info["filament_g"],
                           "filament_m": round((path.info["filament_mm"] or 0) / 1000, 2), "share": path.info["share"]})
        stem = re.sub(r"[^\w\- ]+", "", ctx.doc.name).strip() or "impresion"
        out = ctx.app.home / "exportes" / f"{stem}-{key}.gcode.3mf"
        shutil.copyfile(packed, out)
    finally:
        shutil.rmtree(work, ignore_errors=True)
    def total(k: str) -> float | None:
        values = [plate[k] for plate in plates if plate[k] is not None]
        return round(sum(values), 2) if values else None

    return {"file": str(out), "url": f"/api/files/{out.name}", "plates": plates, "time_s": total("time_s"),
            "filament_g": total("filament_g"), "filament_m": total("filament_m"),
            "has_supports": any("support" in plate["share"] for plate in plates), "bed": orca.bed_of(machine),
            "printer": p.printer, "process": process_name, "filament": filament_name, "plate": plate, "bed_temperature": heat, "parts": chosen}


def _paths(home: Path) -> Path:
    folder = home / "cache" / "laminados"
    folder.mkdir(parents=True, exist_ok=True)
    return folder


@router.get("/toolpath/{key}")
def toolpath(key: str, request: Request) -> FileResponse:
    path = _paths(request.app.state.runtime.home) / f"{key}.a3dg"
    if not re.fullmatch(r"\w{4,40}", key) or not path.is_file():
        raise A3DError("toolpath_not_found", "Ese laminado ya no está disponible.", status=404, hint="Vuelve a laminar.")
    return FileResponse(path, media_type="application/octet-stream")
