"""Impresión 3D: orientar, revisar, buscar la mejor combinación, laminar con OrcaSlicer y abrir el resultado en el programa del usuario."""

from __future__ import annotations

import json
import re
import shutil
import time
import zipfile
from typing import Any, Literal
from weakref import WeakKeyDictionary

import numpy as np
from fastapi import APIRouter, Request
from fastapi.responses import FileResponse
from pydantic import Field

from ...core.bus import Context, Params, command
from ...core.errors import A3DError, NotFound
from ...core.geometry import MeshData
from ...core.materials import CATALOG, family
from ...core.models import Part
from ..steps.propose import is_fastener
from . import cabin, explore, motion, orca, programs, slicing, together
from .check import WARP, Solid, best_orientations, quat_down, rotation, sure
from .slicing import FIELDS, Recipe
from .together import ALONE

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


def reviewed(ctx: Context, part: str, quat: list[float], **how: Any) -> dict[str, Any]:
    """La revisión de una pieza en esa postura."""
    return sure(_solid(ctx, part), lambda: _solid(ctx, part, "fine"), quat, **how)


def _included(ctx: Context, part: Part) -> bool:
    """Lo que alguien eligió; si nadie ha elegido, lo que tiene sentido imprimir. La interfaz aplica la misma regla."""
    return part.visible and _settings(ctx).get("include", {}).get(part.id, _printable(part))


def _odd(material: str | None) -> bool:
    """Un material conocido que no sale de una impresora de filamento: metal, caucho, madera."""
    return family(material) in CATALOG and family(material) not in WARP


def _printable(part: Part) -> bool:
    if part.supply in ("buy", "print"):
        return part.supply == "print"
    return not _odd(part.material) and not (is_fastener(part.name) and family(part.material) not in WARP)


def _parts(ctx: Context, parts: list[str]) -> list[str]:
    chosen = parts or [p.id for p in ctx.doc.parts.values() if _included(ctx, p)]
    for p in chosen:
        ctx.part(p)
    if not chosen:
        raise A3DError("nothing_to_print", "No hay ninguna pieza elegida para imprimir.",
                       hint="Elige con print.include. Las ocultas no cuentan, y lo comprado, los tornillos y las piezas de metal empiezan fuera.")
    return chosen


def _doubtful(ctx: Context, chosen: list[str]) -> dict[str, Any]:
    """Piezas de un material que no se imprime (un tornillo de acero) sin que nadie haya dicho cómo se consiguen."""
    picked = _settings(ctx).get("include", {})
    parts = [ctx.doc.parts[x] for x in chosen]
    found = [{"id": p.id, "name": p.name, "material": p.material} for p in parts
             if p.supply is None and p.id not in picked and _odd(p.material)]
    if not found:
        return {}
    return {"not_printable_material": found,
            "advice": "Estas piezas son de un material que no se imprime con filamento, así que de entrada no van a la cama. Pregunta si se compran o se "
                      "fabrican aparte y anótalo con guide(do=\"assign\"). Si la persona quiere una versión en plástico, ponlas con "
                      "print_prepare(do=\"include\") y avisa de que aguantará menos: compruébalo con un estudio en ese material."}


@command("print.parts", "Qué se imprime")
def parts_(ctx: Context) -> dict[str, Any]:
    """Piezas visibles y cuáles se van a imprimir. Son las que usan print.layout, print.check y print.slice cuando no les dices `parts`.
    De entrada quedan fuera lo comprado (supply = buy), los tornillos y lo que es de metal u otro material que no se imprime. `chosen` = true si alguien lo decidió a mano. Se cambia con print.include."""
    picked = _settings(ctx).get("include", {})
    rows = [{"id": p.id, "name": p.name, "supply": p.supply, "material": p.material, "include": _included(ctx, p), "chosen": p.id in picked}
            for p in ctx.doc.parts.values() if p.visible]
    return {"parts": rows, "included": sum(r["include"] for r in rows), "hidden": len(ctx.doc.parts) - len(rows),
            **_doubtful(ctx, [r["id"] for r in rows])}


class IncludeParams(Params):
    parts: list[str] = Field([], description="Vacío = todas las visibles")
    how: Literal["add", "remove", "only", "default"] = Field(
        "add", description="only = solo estas; default = volver a la regla de partida")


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
    settings = {k: v for k, v in _settings(ctx).items() if k not in ("include", "option")}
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
    if any(x in g["parts"] for g in _settings(ctx).get("together", []) for x in p.parts):
        raise A3DError("printed_together", "Esa pieza se imprime montada con otras: giran todas a la vez.", hint="Usa print.together con `face` o `quat`, o suéltalas con split.")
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
    ctx.doc.ext["print"] = {**{k: v for k, v in _settings(ctx).items() if k != "option"}, "quat": quats}
    return out


class TogetherParams(Params):
    parts: list[str] = Field(min_length=1, description="Todas, en la posición en que se imprimen")
    split: bool = Field(False, description="Las suelta")
    quat: tuple[float, float, float, float] | None = Field(None, description="Giro [x, y, z, w]; [0, 0, 0, 1] = como está. Vacío = el mejor")
    nozzle: float = Field(0.4, ge=0.1, le=1.2, description="mm")
    layer_height: float | None = Field(None, ge=0.04, le=0.8, description="mm")


@command("print.together", "Imprimir ya montado", kind="edit", targets=lambda p: p.parts, examples=[{"parts": ["p_1a2b3c4d", "p_5e6f7a8b"]}, {"parts": ["p_1a2b3c4d"], "split": True}])
def together_(ctx: Context, p: TogetherParams) -> dict[str, Any]:
    """Imprime un mecanismo ya montado, de una vez (bisagra, cadena). Capa a capa mira si las piezas se pegan (`gaps`) o un soporte queda dentro, si las juntas
    giran (`moves`) y qué se sale solo (`loose`). `ready` = nada grave. Después, print.slice sin soportes. Ejemplo: biblioteca.bisagra_impresa."""
    parts = list(dict.fromkeys(p.parts))
    for x in parts:
        ctx.part(x)
    settings = {k: v for k, v in _settings(ctx).items() if k != "option"}
    before = settings.get("together", [])
    gone = {x for g in before if any(y in parts for y in g["parts"]) for x in g["parts"]}
    kept = [g for g in before if not gone & set(g["parts"])]
    quats = {k: v for k, v in settings.get("quat", {}).items() if k not in gone}
    if p.split:
        ctx.doc.ext["print"] = {**settings, "quat": quats, "together": kept}
        return {"split": sorted(gone)}
    if odd := [ctx.part(x).name for x in parts if not _printable(ctx.part(x))]:
        raise A3DError("not_printable", f"No se imprime: {', '.join(odd)}.", hint="Un mecanismo que sale montado lleva todas sus piezas impresas: haz el pasador de plástico, parte de una hoja.")
    layer = p.layer_height or slicing.saved(ctx).get("layer_height") or 0.2
    poses = {x: together.pose_matrix(ctx.part(x).pose) for x in parts}
    if len(together.bodies_of(ctx, parts, np.eye(4), poses)) < 2:
        raise A3DError("one_body", "Esas piezas no se mueven entre sí.", hint="Da dos o más piezas unidas por una junta móvil, o sueltas.")
    material = next((family(ctx.part(x).material) for x in parts if family(ctx.part(x).material) in WARP), "pla")
    found: list[tuple[Any, ...]] = []
    for n, quat in enumerate([list(p.quat)] if p.quat else _ways(ctx, parts, poses)):
        turn = together.turn_of(quat)
        bodies = together.bodies_of(ctx, parts, turn, poses)
        seen = together.review(ctx, bodies, turn, nozzle=p.nozzle, layer=layer, material=str(material))
        levels = [w["level"] for w in seen["warnings"]]
        found.append(((levels.count("high"), levels.count("medium"), n), turn, bodies, seen))
        if not levels:
            break
    _, turn, bodies, seen = min(found, key=lambda f: f[0])
    group = together.frame(ctx, parts, turn)
    moved = together.moves(ctx, parts)
    for m in moved:
        if m["hits"]:
            seen["warnings"].append({"code": "blocked", "level": "high", "message": f"«{m['name']}» choca en {', '.join(f'{v:g}' for v in m['hits'][:6])} de su recorrido.", "fix": "Quita material donde choca o ajusta sus topes."})
    free = together.loose(bodies)
    if free:
        seen["warnings"].append({"code": "comes_apart", "level": "medium", "message": f"«{free[0]['name']}» se sale sola del resto hacia {', '.join(free[0]['toward'])} de la cama.",
                                 "fix": "Si no debe desmontarse, ponle un tope o un eje en cono por los dos lados."})
    ready = not any(w["level"] == "high" for w in seen["warnings"])
    ctx.doc.ext["print"] = {**settings, "quat": {**quats, **group["quats"]}, "together": [*kept, {**group, "warnings": seen["warnings"], "supports": seen["needs_supports"]}]}
    ctx.label = "Imprimir ya montado"
    return {"parts": parts, "bodies": [{"name": b.name, "parts": b.parts} for b in bodies], "ready": ready, "tried": len(found), "layer_height": layer, "nozzle": p.nozzle,
            **seen, "moves": moved, "loose": free, "note": together.NOTE}


def _ways(ctx: Context, parts: list[str], poses: dict[str, Any]) -> list[list[float]]:
    """Como está y, si así no sale limpio, las mejores posturas del conjunto."""
    pieces = [(ctx.geometry.mesh(ctx.part(x).geometry, "draft"), poses[x]) for x in parts]
    at, points, tri = 0, [], []
    for mesh, m in pieces:
        points.append(mesh.positions @ m[:3, :3].T + m[:3, 3])
        tri.append(mesh.triangles + at)
        at += len(mesh.positions)
    index = np.concatenate(tri).astype(np.uint32).ravel()
    whole = Solid(MeshData(np.concatenate(points).astype(np.float32), np.zeros((at, 3), np.float32), index, np.zeros((0, 6), np.float32), [("todo", 0, len(index))]))
    return [[0.0, 0.0, 0.0, 1.0], *(o["quat"] for o in best_orientations(whole, 45, 0.2, 5))]


def _units(ctx: Context, chosen: list[str]) -> list[dict[str, Any]]:
    """Lo que va a la cama de una pieza: una suelta, o un mecanismo ya montado."""
    tied = together.groups(ctx.doc, chosen)
    inside = {x for g in tied for x in g["parts"]}
    return [*tied, *({"parts": [x], "at": {x: [0.0, 0.0, 0.0]}, "quats": {x: _quat(ctx, x)}} for x in chosen if x not in inside)]


class LayoutParams(Params):
    parts: list[str] = Field([], description="Vacío = las elegidas en print.include")
    bed: tuple[float, float, float] = Field((256, 256, 256), description="Volumen de impresión en mm")


@command("print.layout", "Repartir en la cama")
def layout(ctx: Context, p: LayoutParams) -> dict[str, Any]:
    """Coloca las piezas en filas sobre la cama, centrada en el origen. Es una vista previa: al laminar, OrcaSlicer reparte a su manera."""
    boxes = []
    for unit in _units(ctx, _parts(ctx, p.parts)):
        pts = np.concatenate([ctx.geometry.mesh(ctx.part(x).geometry, "draft").positions @ rotation(unit["quats"][x]).T + unit["at"][x] for x in unit["parts"]])
        boxes.append((unit, pts.min(axis=0), pts.max(axis=0)))
    boxes.sort(key=lambda b: -(b[2][1] - b[1][1]))
    gap, x, y, row = 6.0, 0.0, 0.0, 0.0
    placed = []
    for unit, lo, hi in boxes:
        w, h = hi[0] - lo[0], hi[1] - lo[1]
        if x and x + w > p.bed[0]:
            x, y, row = 0.0, y + row + gap, 0.0
        placed.append((unit, x - lo[0], y - lo[1], -lo[2]))
        x, row = x + w + gap, max(row, h)
    depth = y + row
    width = max(px + hi[0] for (_, px, _, _), (_, _, hi) in zip(placed, boxes, strict=True))
    return {"bed": p.bed, "fits": bool(width <= p.bed[0] and depth <= p.bed[1]),
            "poses": {pid: {"position": [round(float(v), 4) for v in np.add(unit["at"][pid], [px - width / 2, py - depth / 2, pz])], "quat": unit["quats"][pid]}
                      for unit, px, py, pz in placed for pid in unit["parts"]}}


class CheckParams(Params):
    parts: list[str] = Field([], description="Vacío = las elegidas en print.include")
    material: str | None = Field(None, description="Id de plástico del catálogo (pla, asa, pa6_cf…). Vacío = el de cada pieza, o PLA")
    nozzle: float = Field(0.4, ge=0.1, le=1.2, description="Boquilla en mm")
    layer_height: float = Field(0.2, ge=0.04, le=0.8, description="Altura de capa en mm")
    overhang_angle: float = Field(45, ge=10, le=80, description="Grados desde la vertical")
    bed: tuple[float, float, float] = Field((256, 256, 256), description="Volumen de impresión en mm")


_CHECKED: dict[tuple[Any, ...], dict[str, Any]] = {}  # Lo ya revisado: una pieza que no ha cambiado dice lo mismo. Lo más viejo, primero


@command("print.check", "Revisar para imprimir", kind="query", job=True, targets=lambda p: p.parts,
         examples=[{}, {"parts": ["p_1a2b3c4d"], "material": "abs"}])
def check_(ctx: Context, p: CheckParams) -> dict[str, Any]:
    """Busca voladizos, paredes delgadas, poco apoyo, vuelco, tamaño y esquinas que se despegan. Cada aviso trae las caras afectadas y cómo arreglarlo."""
    if p.material and p.material not in WARP:
        raise A3DError("material_unknown", f"«{p.material}» no es un material de impresión conocido.", details={"known": list(WARP)})
    chosen = _parts(ctx, p.parts)
    built = together.groups(ctx.doc, chosen)
    tied = {x for g in built for x in g["parts"]}
    out = {}
    for i, pid in enumerate(chosen):
        part = ctx.part(pid)
        ctx.job.progress(i / len(chosen), part.name)
        material = p.material or (family(part.material) if family(part.material) in WARP else "pla")
        quat = _quat(ctx, pid)
        same = (part.geometry, tuple(quat), material, p.nozzle, p.layer_height, p.overhang_angle, tuple(p.bed))
        if (result := _CHECKED.pop(same, None)) is None:
            result = reviewed(ctx, pid, quat, material=material, nozzle=p.nozzle, layer=p.layer_height, limit=p.overhang_angle, bed=p.bed)
        _CHECKED[same] = result
        while len(_CHECKED) > 4000:
            _CHECKED.pop(next(iter(_CHECKED)), None)
        if pid in tied:  # Se sujetan unas a otras: el apoyo y los voladizos se miraron con todas juntas
            result = {**result, "warnings": [w for w in result["warnings"] if w["code"] not in ALONE], "needs_supports": False}
        out[pid] = {"name": part.name, "material": material, "material_assumed": p.material is None and family(part.material) not in WARP, **result}
    levels = [w["level"] for r in [*out.values(), *built] for w in r["warnings"]]
    return {"parts": out, **({"together": [{"parts": g["parts"], "warnings": g["warnings"], "needs_supports": g["supports"]} for g in built]} if built else {}), "high": levels.count("high"), "medium": levels.count("medium"), "bed": p.bed,
            **({} if "bed" in p.model_fields_set else {"bed_note": "Cama supuesta de 256 × 256 × 256 mm. Da `bed` con la tuya: print.profiles la dice por el nombre de la impresora."}),
            "note": _NOTE, **_doubtful(ctx, chosen)}


@command("print.slicer", "Estado del laminador")
def slicer(ctx: Context) -> dict[str, Any]:
    """Dice si OrcaSlicer está disponible y, si no, qué se descargaría."""
    exe = orca.find(ctx.app.home)
    return {"available": exe is not None, "path": str(exe) if exe else None,
            "download": None if exe else {"version": orca.VERSION, "bytes": orca.BYTES, "url": orca.URL, "license": "AGPL-3.0"}}


@command("print.install_slicer", "Descargar OrcaSlicer", kind="control", job=True, download=True,
         confirm=f"Descarga OrcaSlicer {orca.VERSION} ({orca.BYTES >> 20} MB) desde su GitHub oficial.")
def install(ctx: Context) -> dict[str, Any]:
    """Descarga la versión portátil fijada, comprueba su sha256 y la guarda en la carpeta de Agent3D. No instala nada en Windows."""
    return {"path": str(orca.find(ctx.app.home) or orca.install(ctx.app.home, ctx.job))}


class ProfilesParams(Params):
    search: str = Field("", description="Filtra impresoras por marca o modelo, por ejemplo «bambu a1 0.4»")
    printer: str | None = Field(None, description="Nombre exacto")


@command("print.profiles", "Perfiles de impresión", blocking=True, examples=[{"search": "ender 3"}, {"printer": "Bambu Lab A1 0.4 nozzle"}])
def profiles(ctx: Context, p: ProfilesParams) -> dict[str, Any]:
    """Lista impresoras o, para una impresora, sus calidades (process), filamentos compatibles y `enclosure` (heated = calienta la cabina, closed = solo cerrada, open)."""
    found_exe = orca.find(ctx.app.home)
    if found_exe is None:
        raise orca.missing()
    exe = str(found_exe)
    if p.printer is None:
        found = orca.printers(exe, p.search)
        return {"count": len(found), "printers": found[:60]}
    machine = orca.flat(exe, "machine", p.printer)
    return {"printer": p.printer, "bed": orca.bed_of(machine), "nozzle": machine.get("nozzle_diameter"),
            "default_process": orca.default_profile(exe, "process", p.printer, machine.get("default_print_profile") or ""),
            "default_filament": [orca.default_profile(exe, "filament", p.printer, f) for f in machine.get("default_filament_profile") or []],
            "enclosure": cabin.box_of(ctx.app.home, p.printer), "plates": list(orca.BEDS), "default_plate": orca.default_plate(exe, p.printer, machine),
            "processes": orca.compatible(exe, "process", p.printer), "filaments": orca.compatible(exe, "filament", p.printer)}


class SetupParams(Recipe, Params):
    reset: bool = Field(False, description="Olvida antes los ajustes guardados, salvo impresora, filamento y cama")


@command("print.setup", "Ajustar la impresión", kind="edit", merge=True, examples=[
    {"printer": "Bambu Lab A1 0.4 nozzle"}, {"infill": 25, "walls": 4}, {"reset": True}])
def setup_(ctx: Context, p: SetupParams) -> dict[str, Any]:
    """Guarda en el proyecto con qué se imprime, del filamento al ventilador. Solo cambia lo que envíes y es lo
    mismo que ve la persona. print.slice y print.explore lo usan cuando no les dices otra cosa. Cambiar de impresora olvida la calidad, el filamento, la cama y la capa."""
    old = {k: v for k, v in slicing.saved(ctx).items() if not p.reset or k in ("printer", "filament", "plate")}
    if p.printer and p.printer != old.get("printer"):
        old = {k: v for k, v in old.items() if k not in ("process", "filament", "plate", "layer_height", "chamber")}
    if p.process and p.process != old.get("process"):
        old.pop("layer_height", None)  # Cada calidad trae su capa.
    recipe = {**old, **p.model_dump(include=set(FIELDS), exclude_none=True)}
    recipe = {k: v for k, v in recipe.items() if v != -1}
    exe = orca.find(ctx.app.home)
    if exe and recipe.get("printer"):
        for kind, key in (("machine", "printer"), ("process", "process"), ("filament", "filament")):
            if recipe.get(key):
                orca.flat(str(exe), kind, recipe[key])  # Un nombre mal escrito se dice ahora, no al laminar.
    ctx.doc.ext["print"] = {**{k: v for k, v in _settings(ctx).items() if k != "option"}, "recipe": recipe}
    return {"recipe": recipe}


class SliceParams(Recipe, Params):
    parts: list[str] = Field([], description="Vacío = las elegidas en print.include")


@command("print.slice", "Laminar", kind="query", job=True, targets=lambda p: p.parts,
         examples=[{}, {"printer": "Bambu Lab A1 0.4 nozzle", "supports": True, "infill": 20}])
def slice_(ctx: Context, p: SliceParams) -> dict[str, Any]:
    """Lamina con OrcaSlicer. Lo que no digas sale de la receta del proyecto (print.setup o print.choose) y, si no hay, del perfil. Devuelve tiempo y gramos
    estimados y el archivo para la impresora, por placa (`plates`). `strings` cuenta los viajes por el aire, donde nacen hilos (`loose` = sin recoger el plástico).
    `cooling` dice qué hará el ventilador y avisa si el plástico no lo quiere. `plate` y `bed_temperature` son la cama para la que se laminó: tiene que ser la puesta. `warnings` es lo grave de print.check: no entregues el archivo con un `overhang` ahí. Con `printer_remembered`, confirma la impresora. No envía nada a ella."""
    ready = slicing.prepare(ctx, Recipe(**p.model_dump(include=set(FIELDS))))
    chosen = _parts(ctx, p.parts)
    built = together.groups(ctx.doc, chosen)
    tied = {x for g in built for x in g["parts"]}
    out = slicing.run(ctx, ready, chosen, {pid: _quat(ctx, pid) for pid in chosen}, ctx.job.progress)
    slicing.remember(ctx.app.home, ready.recipe)
    warnings = [{"parts": g["parts"], **w} for g in built for w in g["warnings"] if w["level"] == "high"]  # Lo grave de print.check, que el laminador calla
    if built and out["has_supports"]:
        warnings.append({"code": "trapped_support", "level": "high", "message": "Lleva soportes y hay piezas montadas: pueden quedar dentro y trabarlas.", "fix": "Lamina con supports=false."})
    for pid in chosen:
        name, layer = ctx.part(pid).name, ready.recipe.layer_height or 0.2
        seen = reviewed(ctx, pid, _quat(ctx, pid), material=cabin.plastic_of(ready.filament, str(ready.recipe.filament)) or "pla",
                     nozzle=float((ready.machine.get("nozzle_diameter") or [0.4])[0]), layer=layer, limit=45, bed=tuple(ready.bed))  # type: ignore[arg-type]
        warnings += [{"part": pid, "name": name, **w} for w in seen["warnings"] if w["level"] == "high" and not (pid in tied and w["code"] in ALONE) and not (out["has_supports"] and w["code"] in ("overhang", "unstable"))]
    out["warnings"] = warnings
    slicing.keep(ctx.app.home, out)
    _last[ctx.app.project] = out["id"]
    ctx.emit("print.sliced", {"slice": out})
    return {**out, "printer_remembered": ready.remembered}


# --- Buscar la mejor impresión --------------------------------------------------------------------

_OPTIONS = "print/opciones.json"


def _design(ctx: Context, parts: list[str]) -> str:
    """Si cambia, las opciones ya no son de estas piezas."""
    tied = [g["quats"] for g in _settings(ctx).get("together", []) if any(p in parts for p in g["parts"])]
    return json.dumps(sorted((pid, ctx.doc.parts[pid].geometry) for pid in parts if pid in ctx.doc.parts)) + (json.dumps(tied) if tied else "")


class ExploreParams(Params):
    goal: explore.Goal = Field("balanced", description="Qué pesa más: balanced, fast, light = menos material, strong, fine = acabado")
    parts: list[str] = Field([], description="Vacío = las elegidas en print.include")
    max_hours: float | None = Field(None, gt=0, le=1000, description="Tope de tiempo, si el usuario puso uno")
    max_grams: float | None = Field(None, gt=0, le=1e5, description="Tope de material")
    pull: dict[str, tuple[float, float, float]] = Field(
        {}, description="Hacia dónde se tira de cada pieza al usarla, ejes del mundo: {pieza: [x, y, z]}. Vacío = de su estudio o su forma")
    keep_orientation: bool = Field(False, description="No probar otras posturas")
    supports: bool | None = Field(None, description="false = ninguna opción lleva soportes. Vacío = solo donde hacen falta")
    printer: str | None = Recipe.model_fields["printer"]
    filament: str | None = Recipe.model_fields["filament"]
    plate: slicing.Plate | None = Recipe.model_fields["plate"]
    tries: int = Field(10, ge=3, le=24, description="Cuántas combinaciones se laminan")


@command("print.explore", "Buscar la mejor impresión", kind="control", job=True, targets=lambda p: p.parts, examples=[
    {"printer": "Bambu Lab A1 0.4 nozzle"}, {"goal": "strong", "max_hours": 3, "pull": {"p_1a2b3c4d": [0, 0, 1]}}])
def explore_(ctx: Context, p: ExploreParams) -> dict[str, Any]:
    """Encuentra cómo imprimir: lamina de verdad varias posturas y ajustes y devuelve las tres mejores, distintas
    entre sí, con su porqué. La primera es la recomendada para `goal`. Empieza por aquí, no por ajustes sueltos. Tarda hasta un par de minutos.
    `strength` (0-100) solo compara estas opciones entre sí: no es una carga. Mejora mucho si la pieza tiene un estudio de resistencia o dices `pull`.
    `over` avisa de los topes que no cumple y `within_limits` dice si alguna los cumple. `other_material` son piezas que
    constan de un material que no se imprime: pregunta. `shape_ideas` son cambios de forma para proponer.
    No cambia el proyecto: aplica una con print.choose. No imprime nada."""
    ready = slicing.prepare(ctx, Recipe(printer=p.printer, filament=p.filament, plate=p.plate))
    chosen, project = _parts(ctx, p.parts), ctx.app.project
    for pid in p.pull:
        ctx.part(pid)
    found = explore.run(ctx, ready, chosen, {pid: _quat(ctx, pid) for pid in chosen}, goal=p.goal, told=p.pull, keep=p.keep_orientation, supports=p.supports,
                        tries=p.tries, max_hours=p.max_hours, max_grams=p.max_grams)
    slicing.remember(ctx.app.home, ready.recipe)
    kept = {"created": time.time(), "design": _design(ctx, chosen), "parts": chosen, **found}
    with ctx.app.bus.lock:
        if ctx.app.project is not project:
            raise A3DError("project_changed", "Se abrió otro proyecto mientras se probaba.", hint="Vuelve a buscar.")
        project.results[_OPTIONS] = json.dumps(kept, ensure_ascii=False).encode()
        project.touch()
    ctx.app.publish_project(ctx.actor)
    ctx.emit("print.explored", {"options": [o["id"] for o in found["options"]]})
    return _brief(found)


def _brief(found: dict[str, Any]) -> dict[str, Any]:
    """Para quien lo pidió: sin las posturas en cuaterniones ni el detalle por placa."""
    return {**found, "options": [{k: v for k, v in o.items() if k not in ("quats", "slice", "recipe")} | {"file": o["slice"]["file"], "plates": len(o["slice"]["plates"])} for o in found["options"]]}


def _kept(ctx: Context) -> dict[str, Any] | None:
    raw = ctx.app.project.results.get(_OPTIONS)
    try:
        found = json.loads(raw) if raw else None
        return found if isinstance(found, dict) and isinstance(found.get("options"), list) else None
    except ValueError:
        return None


@command("print.options", "Opciones de impresión encontradas")
def options(ctx: Context) -> dict[str, Any]:
    """Las tres opciones de la última búsqueda (print.explore), con todo su detalle. `stale` = las piezas cambiaron después. `chosen` = la que está aplicada.
    `last` = impresora, filamento y cama que se usaron la última vez en este PC."""
    found, last = _kept(ctx), slicing.remembered(ctx.app.home)
    if found is None:
        return {"options": [], "stale": False, "chosen": None, "last": last}
    return {**found, "last": last, "stale": _design(ctx, found["parts"]) != found["design"], "chosen": _settings(ctx).get("option")}


class ChooseParams(Params):
    option: str | None = Field(None, description="`id` de la opción; vacío = la recomendada")


@command("print.choose", "Usar esta opción", kind="edit", examples=[{}, {"option": "9f8e7d6c5b"}])
def choose(ctx: Context, p: ChooseParams) -> dict[str, Any]:
    """Aplica una opción de print.explore: guarda su postura y sus ajustes en el proyecto. Se deshace. Su archivo ya está laminado: ábrelo con print.open."""
    found = _kept(ctx)
    if not found:
        raise A3DError("no_options", "Todavía no hay opciones que elegir.", status=404, hint="Búscalas con print.explore.")
    if _design(ctx, found["parts"]) != found["design"]:
        raise A3DError("options_stale", "Las piezas cambiaron desde que se buscaron estas opciones.", status=409, hint="Repite print.explore.")
    item = next((o for o in found["options"] if p.option in (None, o["id"])), None)
    if item is None:
        raise NotFound("option", str(p.option), [o["id"] for o in found["options"]])
    settings = _settings(ctx)
    _last.pop(ctx.app.project, None)  # Manda la opción recién elegida
    ctx.doc.ext["print"] = {**settings, "quat": {**settings.get("quat", {}), **item["quats"]}, "recipe": item["recipe"], "option": item["id"]}
    return {"option": item["id"], "title": item["title"], "recipe": item["recipe"], "file": item["slice"]["file"], "warnings": item["warnings"]}


# --- La impresora siguiendo el archivo --------------------------------------------------------------


_last: WeakKeyDictionary[Any, str] = WeakKeyDictionary()  # Lo último que se laminó a mano en cada proyecto abierto


def _which(ctx: Context, key: str | None) -> tuple[str, Any]:
    key = key or _last.get(ctx.app.project) or _settings(ctx).get("option")
    source = slicing.exported(ctx.app.home, key) if key else None
    if not key or source is None:
        raise A3DError("slice_missing", "No hay ningún laminado que simular." if not key else "Ese laminado ya no está en el disco.", status=404,
                       hint="Usa print.explore o print.slice y pasa su `id`.")
    return key, source


def _simulated(ctx: Context, key: str, plate: int) -> tuple[dict[str, Any], motion.Motion]:
    """Del disco si ya se hizo; si no, se calcula ahora."""
    name = key if plate == 1 else f"{key}_{plate}"
    home = slicing.folder(ctx.app.home)
    report, moves = home / f"{name}.sim2.json", home / f"{name}.a3dm"
    try:
        return json.loads(report.read_text("utf-8")), motion.Motion.decode(moves.read_bytes())
    except (OSError, ValueError):
        pass
    source = _which(ctx, key)[1]
    try:
        with zipfile.ZipFile(source) as z:
            text = z.read(f"Metadata/plate_{plate}.gcode").decode("utf-8", "replace")
    except KeyError:
        raise A3DError("plate_missing", f"Ese laminado no tiene placa {plate}.", status=404) from None
    try:
        machine, moving, found = motion.follow(text, ctx.job.progress if ctx.spec.job else lambda _f, _m: None)
    except ValueError as exc:
        raise A3DError("motion_unreadable", "No se pudo leer el recorrido de ese archivo.", details=str(exc)) from exc
    out = {"slice": key, "plate": plate, "motion": name, **found, "machine": machine.about(),
           "note": "Sigue el archivo real con una máquina genérica, con las medidas del perfil. El tiempo empieza en la primera capa: no cuenta calentar ni nivelar. "
                   "No mira temperatura, adherencia ni vibraciones, así que no asegura que la impresión salga bien."}
    moves.write_bytes(moving.encode())
    report.write_text(json.dumps(out, ensure_ascii=False), "utf-8")
    return out, moving


class SimulateParams(Params):
    slice: str | None = Field(None, description="`id` de un laminado o de una opción; vacío = la opción aplicada con print.choose")
    plate: int = Field(1, ge=1, le=100, description="Número de placa")


@command("print.simulate", "Simular la impresora", kind="query", job=True, examples=[{}, {"slice": "9f8e7d6c5b", "plate": 2}])
def simulate(ctx: Context, p: SimulateParams) -> dict[str, Any]:
    """Pone una impresora a seguir el archivo real, movimiento a movimiento, y lo comprueba: salirse de la cama, choques con
    lo ya impreso, trozos que empiezan en el aire y caudal de más. Hazlo antes de entregar un archivo. Cada aviso trae su capa, segundo,
    punto y arreglo. `time_s` es un cálculo propio con las aceleraciones de la máquina y `slicer_time_s` el del laminador, los dos sin contar la preparación (el `time_s` de print.slice sí la cuenta): si difieren mucho, dilo.
    `time_by` reparte los segundos por tipo de línea (`travel` = sin imprimir). `machine.assumed` son datos que el perfil no trae. Muévela en pantalla
    con print.machine. No envía nada a la impresora."""
    key, _ = _which(ctx, p.slice)
    out, _ = _simulated(ctx, key, p.plate)
    ctx.emit("print.simulated", {"simulation": out, "slice": slicing.recall(ctx.app.home, key)})
    return out


class MachineParams(SimulateParams):
    at_s: float | None = Field(None, ge=0, description="Segundo desde la primera capa")
    layer: int | None = Field(None, ge=1, description="O el principio de esta capa")
    play: bool = Field(False, description="Que siga en marcha desde ahí")
    speed: float = Field(30, gt=0, le=1000, description="Veces más rápido que la realidad")


@command("print.machine", "Mover la impresora simulada", kind="control", blocking=True, examples=[{"layer": 12}, {"at_s": 640, "play": True, "speed": 30}])
def machine_(ctx: Context, p: MachineParams) -> dict[str, Any]:
    """Lleva la impresora simulada a un momento, para enseñárselo a la persona o mirarlo tú con agent.look. Devuelve qué hace ahí: posición de la boquilla en la cama,
    capa, tipo de línea y velocidad. Es la simulación en pantalla: no mueve ninguna máquina real."""
    key, _ = _which(ctx, p.slice)
    out, moving = _simulated(ctx, key, p.plate)
    if p.layer is not None and p.layer > len(moving.layers):
        raise A3DError("layer_missing", f"Esa placa tiene {len(moving.layers)} capas.", status=422)
    t = p.at_s if p.at_s is not None else moving.layers[p.layer - 1][1] + 0.002 if p.layer else 0.0
    now = moving.at(t)
    ctx.emit("print.machine", {"simulation": out, "slice": slicing.recall(ctx.app.home, key), "time_s": now["time_s"], "play": p.play, "speed": p.speed})
    return now


# --- Llevarlo a otro programa -----------------------------------------------------------------------


@command("print.programs", "Programas de impresión instalados", blocking=True)
def programs_(ctx: Context) -> dict[str, Any]:
    """Programas de impresión 3D que hay en este PC y se pueden abrir con print.open. `keeps_settings` = entran también los ajustes; si no, solo las piezas ya
    colocadas y hay que elegir allí impresora y calidad. `ours` = es la copia de OrcaSlicer que descargó Agent3D."""
    return {"programs": programs.find(ctx.app.home)}


class OpenParams(Params):
    program: str = Field(description="`id` de print.programs, por ejemplo bambu u orca")
    slice: str | None = Field(None, description="`id` de un laminado o de una opción; vacío = la opción aplicada con print.choose")


@command("print.open", "Abrir en otro programa", kind="control", blocking=True, examples=[{"program": "bambu"}],
         confirm="Abre un programa de impresión en el PC del usuario, con las piezas y los ajustes ya cargados. No imprime.")
def open_(ctx: Context, p: OpenParams) -> dict[str, Any]:
    """Abre el programa de impresión del usuario con el proyecto cargado, para que lo revise, cambie lo que quiera e imprima él. No envía nada a la impresora
    ni la arranca. Pregunta siempre antes. `settings_included` = false: allí tendrá que elegir impresora, filamento y calidad."""
    found = programs.find(ctx.app.home)
    item = next((x for x in found if x["id"] == p.program), None)
    if item is None:
        raise A3DError("program_missing", "Ese programa no está instalado en este PC.", status=404, details={"installed": [x["id"] for x in found]},
                       hint=f"Hay: {', '.join(x['name'] for x in found)}." if found else "Entrega el archivo para que lo abra a mano.")
    key = p.slice or _last.get(ctx.app.project) or _settings(ctx).get("option")
    source = slicing.exported(ctx.app.home, key) if key else None
    if source is None:
        raise A3DError("slice_missing", "No hay ningún laminado que abrir." if not key else "Ese laminado ya no está en el disco.", status=404, hint="Usa print.explore o print.slice y vuelve a abrirlo.")
    # Con «.gcode.3mf» los programas enseñan solo el recorrido; el mismo archivo como «.3mf» se abre como proyecto y se puede cambiar todo.
    project = source.with_name(source.name.removesuffix(".gcode.3mf") + ".3mf")
    if not project.is_file():
        shutil.copyfile(source, project)
    programs.launch(item["path"], project)
    return {"opened": item["name"], "file": str(project), "settings_included": item["keeps_settings"]}


@router.get("/toolpath/{key}")
def toolpath(key: str, request: Request) -> FileResponse:
    path = slicing.folder(request.app.state.runtime.home) / f"{key}.a3dg"
    if not re.fullmatch(r"\w{4,40}", key) or not path.is_file():
        raise A3DError("toolpath_not_found", "Ese laminado ya no está disponible.", status=404, hint="Vuelve a laminar.")
    return FileResponse(path, media_type="application/octet-stream")


@router.get("/motion/{key}")
def moves(key: str, request: Request) -> FileResponse:
    path = slicing.folder(request.app.state.runtime.home) / f"{key}.a3dm"
    if not re.fullmatch(r"[0-9a-f]{10}(_\d+)?", key) or not path.is_file():
        raise NotFound("motion", key, [])
    return FileResponse(path, media_type="application/octet-stream")
