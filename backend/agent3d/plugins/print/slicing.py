"""Del ajuste pedido al archivo laminado. Lo usan igual un laminado suelto y la búsqueda de la mejor impresión."""

from __future__ import annotations

import json
import re
import shutil
import tempfile
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

import numpy as np
import trimesh
from pydantic import BaseModel, Field

from ...core.bus import Context
from ...core.errors import A3DError
from . import cabin, gcode, orca, straight, together
from .check import rotation

Plate = Literal["Textured PEI Plate", "High Temp Plate", "Cool Plate", "Engineering Plate", "Supertack Plate"]
KEEP = 40  # laminados que se conservan en la caché


class Recipe(BaseModel):
    """Con qué se imprime. Lo vacío lo decide el perfil de la impresora."""

    printer: str | None = Field(None, description="Nombre exacto. Vacío = la del proyecto o la última usada en este PC")
    process: str | None = Field(None, description="Calidad; vacío = la predeterminada de la impresora")
    filament: str | None = Field(None, description="Filamento; vacío = el predeterminado de la impresora")
    plate: Plate | None = Field(None, description="Cama puesta: fija su temperatura. Vacío = la de fábrica. High Temp Plate = PEI liso")
    supports: bool | None = Field(None, description="Vacío = lo que diga el perfil")
    support_style: Literal["tree", "normal"] | None = Field(None, description="tree = de árbol, normal = rectos")
    infill: int | None = Field(None, ge=0, le=100, description="Relleno en %")
    layer_height: float | None = Field(None, ge=0.04, le=0.8, description="mm")
    walls: int | None = Field(None, ge=1, le=20)
    brim: bool | None = None
    fan: int | None = Field(None, ge=-1, le=100, description="Ventilador de capa, %; 0 en ABS y ASA; -1 = el del perfil")
    fan_bridges: int | None = Field(None, ge=-1, le=100, description="El mismo en puentes y voladizos")
    chamber: int | None = Field(None, ge=-1, le=100, description="°C de la cabina, si la calienta; -1 = la del perfil")

    def changes(self) -> dict[str, str]:
        raw = {"enable_support": None if self.supports is None else str(int(self.supports)),
               "support_type": None if self.support_style is None else f"{self.support_style}(auto)",
               "sparse_infill_density": None if self.infill is None else f"{self.infill}%",
               "layer_height": None if self.layer_height is None else str(self.layer_height),
               "wall_loops": None if self.walls is None else str(self.walls),
               "brim_type": None if self.brim is None else ("outer_only" if self.brim else "no_brim")}
        return {k: v for k, v in raw.items() if v is not None}

    def cooling(self, filament: dict[str, Any]) -> dict[str, Any]:
        """El filamento con el ventilador y la cabina pedidos."""
        out = dict(filament)
        for value, keys in ((self.fan, ("fan_min_speed", "fan_max_speed")), (self.fan_bridges, ("overhang_fan_speed",)), (self.chamber, ("chamber_temperature",))):
            if value is not None and value >= 0:
                for k in keys:
                    out[k] = [str(value)] * max(1, len(filament.get(k) or [""]))
        if (self.chamber or -1) > 0:
            out["activate_chamber_temp_control"] = ["1"] * max(1, len(filament.get("activate_chamber_temp_control") or [""]))
        if self.fan == 0 and self.fan_bridges in (None, -1):
            out["overhang_fan_speed"] = ["0"] * max(1, len(filament.get("overhang_fan_speed") or [""]))
        return out


FIELDS = tuple(Recipe.model_fields)
_ABOUT_PRINTER = ("process", "filament", "plate", "layer_height", "chamber")  # Solo valen para la impresora con la que se eligieron.


def saved(ctx: Context) -> dict[str, Any]:
    return ctx.doc.ext.get("print", {}).get("recipe", {})


NOZZLE = re.compile(r"(\d(?:[.,]\d+)?)\s*(?:mm\s*)?nozzle", re.IGNORECASE)


def nozzle(ctx: Context) -> tuple[float, str | None]:
    """La boquilla en mm y de qué impresora sale: la del proyecto o la última usada. Los perfiles la llevan en el nombre; sin impresora se supone de 0,4."""
    printer = saved(ctx).get("printer") or remembered(ctx.app.home).get("printer")
    found = NOZZLE.search(printer) if isinstance(printer, str) else None
    size = float(found.group(1).replace(",", ".")) if found else 0.4
    return (size, printer) if found and 0.1 <= size <= 1.2 else (0.4, None)


def _memory(home: Path) -> Path:
    return home / "impresora.json"


def remembered(home: Path) -> dict[str, Any]:
    try:
        data = json.loads(_memory(home).read_text("utf-8"))
        return {k: v for k, v in data.items() if k in ("printer", "filament", "plate") and isinstance(v, str)}
    except (OSError, ValueError, AttributeError):
        return {}


def remember(home: Path, recipe: Recipe) -> None:
    now = {k: v for k in ("printer", "filament", "plate") if (v := getattr(recipe, k))}
    if now != remembered(home):
        _memory(home).write_text(json.dumps(now, ensure_ascii=False), "utf-8")


@dataclass
class Setup:
    exe: Path
    recipe: Recipe  # con impresora, calidad, filamento y cama ya decididos
    machine: dict[str, Any]
    process: dict[str, Any]
    filament: dict[str, Any]
    heat: float | None
    remembered: bool  # la impresora no la dijo nadie en este proyecto: es la última que se usó aquí

    @property
    def bed(self) -> list[float]:
        return orca.bed_of(self.machine)


def merge(ctx: Context, asked: Recipe) -> tuple[Recipe, bool]:
    """Lo pedido, encima de la receta del proyecto y, si no hay, de lo último que se usó en este PC."""
    base, memory = saved(ctx), False
    if not (asked.printer or base.get("printer")):
        base, memory = {**base, **remembered(ctx.app.home)}, True
    if asked.printer and asked.printer != base.get("printer"):
        base = {k: v for k, v in base.items() if k not in _ABOUT_PRINTER}
    given = asked.model_dump(include=set(FIELDS), exclude_none=True)
    return Recipe(**{**{k: v for k, v in base.items() if k in FIELDS}, **given}), memory and not asked.printer


def prepare(ctx: Context, asked: Recipe) -> Setup:
    exe = orca.find(ctx.app.home)
    if exe is None:
        raise orca.missing()
    recipe, memory = merge(ctx, asked)
    if not recipe.printer:
        raise A3DError("printer_missing", "Falta saber en qué impresora se va a imprimir.", status=422,
                       hint="Pregunta al usuario y busca el nombre exacto con print.profiles. Después se recuerda.")
    path = str(exe)
    machine = dict(orca.flat(path, "machine", recipe.printer))
    recipe.process = recipe.process or orca.default_profile(path, "process", recipe.printer, machine.get("default_print_profile") or "")
    recipe.filament = recipe.filament or orca.default_profile(path, "filament", recipe.printer, next(iter(machine.get("default_filament_profile") or []), ""))
    process, filament = dict(orca.flat(path, "process", recipe.process)), dict(orca.flat(path, "filament", recipe.filament))
    recipe.plate = recipe.plate or orca.default_plate(path, recipe.printer, machine)  # type: ignore[assignment]
    heat = orca.bed_temperature(filament, str(recipe.plate))
    if heat == 0:
        fits = [b for b in orca.BEDS if orca.bed_temperature(filament, b)]
        raise A3DError("plate_unsupported", f"«{recipe.filament}» no se imprime sobre «{recipe.plate}».", details={"plates": fits},
                       hint=f"Con ese filamento sirven: {', '.join(fits)}. Elige la que tenga puesta la impresora." if fits else "Elige otro filamento.")
    if (recipe.chamber or 0) > 0 and cabin.box_of(ctx.app.home, recipe.printer) != "heated":
        raise A3DError("chamber_unsupported", f"«{recipe.printer}» no calienta la cabina.", status=422,
                       hint="Si es cerrada, se templa sola con la cama y la puerta cerrada; `air` de fea.warp sirve para decir cuánto marca su sensor.")
    return Setup(exe, recipe, machine, process, recipe.cooling(filament), heat, memory)


def folder(home: Path) -> Path:
    path = home / "cache" / "laminados"
    path.mkdir(parents=True, exist_ok=True)
    return path


def exported(home: Path, key: str) -> Path | None:
    """El archivo de un laminado, por su clave."""
    if not re.fullmatch(r"[0-9a-f]{10}", key):
        return None
    return next(iter((home / "exportes").glob(f"*-{key}.gcode.3mf")), None)


Progress = Callable[[float, str], None]


def run(ctx: Context, setup: Setup, parts: list[str], quats: dict[str, list[float]], progress: Progress) -> dict[str, Any]:
    """Lamina `parts` con esas posturas. `setup.recipe` manda sobre el perfil. No envía nada a la impresora."""
    home, recipe = ctx.app.home, setup.recipe
    (home / "cache").mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix="a3d-print-", dir=home / "cache"))
    try:
        stls, big, bent, (bx, by, bz) = [], [], [], setup.bed
        tied = together.groups(ctx.doc, parts)
        inside = {pid for g in tied for pid in g["parts"]}
        for i, unit in enumerate([*tied, *({"parts": [pid]} for pid in parts if pid not in inside)]):
            name = " + ".join(ctx.part(pid).name for pid in unit["parts"][:3])
            progress(0.1 * i / len(parts), f"Preparando {name}")
            shells = []
            for pid in unit["parts"]:
                made = straight.load(ctx.doc, ctx.app.project.results, pid, quats[pid]) if "at" not in unit else None
                if made:  # La doblada al revés, para que salga recta
                    bent.append(pid)
                    shells.append(trimesh.Trimesh(made[2].reshape(-1, 3), np.arange(3 * len(made[2])).reshape(-1, 3), process=True))
                else:
                    mesh = ctx.geometry.mesh(ctx.part(pid).geometry, "fine")
                    shells.append(trimesh.Trimesh(mesh.positions @ rotation(quats[pid]).T + unit.get("at", {}).get(pid, 0.0), mesh.triangles, process=True))
            tm = shells[0] if len(shells) == 1 else trimesh.util.concatenate(shells)  # Un mecanismo montado va en un solo archivo: el laminador no puede separarlo
            tm.apply_translation([0, 0, -tm.bounds[0][2]])
            x, y, z = tm.extents
            if z > bz or min(x, y) > min(bx, by) or max(x, y) > max(bx, by):
                big.append({"part": unit["parts"][0], "name": name, "size": [round(float(v), 1) for v in (x, y, z)]})
            stls.append(work / f"{i:03d}.stl")
            tm.export(stls[-1])
        if big:
            raise A3DError("too_big", f"No cabe en {bx:.0f} × {by:.0f} × {bz:.0f} mm: {', '.join(b['name'] for b in big)}.",
                           hint="Exclúyela, oriéntala con print.orient, divídela en el CAD o elige una impresora mayor.", details={"parts": big})
        progress(0.12, "Laminando")
        profiles = {"machine": setup.machine, "process": {**setup.process, **recipe.changes()}, "filament": setup.filament}
        texts, packed = orca.slice_(setup.exe, stls, work, profiles, str(recipe.plate), ctx.job, progress)
        progress(0.78, "Leyendo el recorrido")
        paths = [gcode.parse(t, lambda f, i=i: progress(0.78 + 0.2 * (i + f) / len(texts), "Leyendo el recorrido")) for i, t in enumerate(texts)]
        if not any(path.layers for path in paths):
            raise A3DError("slice_empty", "El laminado salió vacío.", hint="Comprueba que la pieza no sea más fina que una línea.")
        key, plates = uuid.uuid4().hex[:10], []
        for kind in ("*.a3dg", "*.a3dm", "*.json"):
            for old in sorted(folder(home).glob(kind), key=lambda f: -f.stat().st_mtime)[2 * KEEP if kind == "*.json" else KEEP :]:
                old.unlink(missing_ok=True)
        for i, path in enumerate(paths):
            name = key if i == 0 else f"{key}_{i + 1}"
            (folder(home) / f"{name}.a3dg").write_bytes(path.encode())
            plates.append({"toolpath": name, "layers": len(path.layers), "time_s": path.info["time_s"], "filament_g": path.info["filament_g"],
                           "filament_m": round((path.info["filament_mm"] or 0) / 1000, 2), "share": path.info["share"], "strings": path.info["strings"]})
        stem = re.sub(r"[^\w\- ]+", "", ctx.doc.name).strip() or "impresion"
        out = home / "exportes" / f"{stem}-{key}.gcode.3mf"
        out.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(packed, out)
    finally:
        shutil.rmtree(work, ignore_errors=True)

    def total(k: str) -> float | None:
        values = [plate[k] for plate in plates if plate[k] is not None]
        return round(sum(values), 2) if values else None

    result = {"id": key, "file": str(out), "url": f"/api/files/{out.name}", "plates": plates, "time_s": total("time_s"),
            "filament_g": total("filament_g"), "filament_m": total("filament_m"),
            "has_supports": any("support" in plate["share"] for plate in plates), "bed": setup.bed,
            "printer": recipe.printer, "process": recipe.process, "filament": recipe.filament, "plate": recipe.plate, "bed_temperature": setup.heat, "parts": parts,
            "cooling": cabin.cooling(home, recipe.printer or "", recipe.filament or "", setup.filament, texts), **({"compensated": bent} if bent else {})}
    keep(home, result)
    return result


def keep(home: Path, result: dict[str, Any]) -> None:
    (folder(home) / f"{result['id']}.json").write_text(json.dumps(result, ensure_ascii=False), "utf-8")


def recall(home: Path, key: str) -> dict[str, Any] | None:
    """Lo que devolvió un laminado, por su clave."""
    try:
        return json.loads((folder(home) / f"{key}.json").read_text("utf-8")) if re.fullmatch(r"[0-9a-f]{10}", key) else None
    except (OSError, ValueError):
        return None


def discard(home: Path, result: dict[str, Any]) -> None:
    """Borra los archivos de un laminado de prueba que no se va a enseñar."""
    Path(result["file"]).unlink(missing_ok=True)
    (folder(home) / f"{result['id']}.json").unlink(missing_ok=True)
    for plate in result["plates"]:
        (folder(home) / f"{plate['toolpath']}.a3dg").unlink(missing_ok=True)
