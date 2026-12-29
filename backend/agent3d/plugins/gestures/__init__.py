"""Taller de gestos: movimientos de manos que graba la persona con su cámara y que el simulador reproduce en los pasos.

La cámara vive solo en el navegador y solo la enciende la persona con un clic. Aquí no hay ningún comando que la encienda ni que grabe:
guardar tomas (`gestures.save`) está cerrado para la IA, que sí puede listar, etiquetar, recortar, borrar con permiso y asignar.
"""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any, Literal

import numpy as np
from fastapi import APIRouter, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse
from pydantic import Field

from ...core.bus import Context, Params, command
from ...core.errors import A3DError
from ...core.models import Document
from ...core.project import new_id
from ..steps.edit import get_step
from . import dataset, model
from . import target as aim
from .store import (
    MAX_FILE,
    TOOLS,
    Fit,
    GestureDoc,
    Label,
    Library,
    Phases,
    Side,
    Video,
    compact,
    parse,
    summary,
)

router = APIRouter()
MAX_VIDEO = 400_000_000
LABELS = ("screw = atornillar; tighten = apretar; loosen = aflojar; fit = encajar; press = presionar; hold = sujetar; uncap = destapar; strike = golpear; "
          "cut = cortar; solder = soldar; drill = taladrar; measure = medir; pick = coger; place = colocar; plug = enchufar; other = otro")
NOTE = "Movimiento grabado con una sola cámara: la profundidad es estimada. Es una guía visual, no calcula fuerza ni par."
_library: dict[Path, Library] = {}


def library(home: Path) -> Library:
    return _library.setdefault(home, Library(home))


def _lib(ctx: Context) -> Library:
    return library(ctx.app.home)


def _changed(ctx: Context, gid: str) -> None:
    ctx.emit("gestures.changed", {"gesture": gid})


def _human(ctx: Context, what: str) -> None:
    if ctx.actor == "agent":
        raise A3DError("human_only", f"Solo la persona puede {what}.", status=403, hint="Abre el taller con gestures.open y pídeselo.")


# --- Consultar ------------------------------------------------------------------------------


@command("gestures.status", "Estado del taller de gestos")
def status(ctx: Context) -> dict[str, Any]:
    """Dice si está descargado el modelo que reconoce las manos, cuántos gestos hay y cuánto ocupan los vídeos guardados en este PC."""
    lib = _lib(ctx)
    clips = list(lib.videos.glob("*-*.*")) if lib.videos.is_dir() else []
    return {"model": model.ready(ctx.app.home), "download": None if model.ready(ctx.app.home) else {"mb": model.MB, "license": model.LOCK["license"], "url": model.LOCK["url"]},
            "gestures": len(lib.ids()), "videos": len(clips), "videos_mb": round(sum(p.stat().st_size for p in clips) / 1e6, 1), "folder": str(lib.root)}


class ToolsParams(Params):
    label: Label | None = Field(None, description="Solo las que valen para esa acción")


@command("gestures.tools", "Herramientas de ensamblaje", examples=[{}, {"label": "tighten"}])
def tools(ctx: Context, p: ToolsParams) -> dict[str, Any]:
    """Las herramientas que se pueden poner en la mano de un gesto: para qué sirven, tallas, por dónde se cogen y cómo se mueven. Medidas en mm;
    en los ejes de cada una la punta está en el origen y +Z sale de la pieza. `motion`: spin = gira sobre su eje; swing = vaivén y se saca en cada
    vuelta; ratchet = vaivén sin sacarla; power = gira sola; squeeze = abre y cierra; strike = golpea; draw = se arrastra; hold = se apoya."""
    return {"tools": [t for t in TOOLS.values() if p.label is None or p.label in t["labels"]]}


class ListParams(Params):
    label: Label | None = Field(None, description=LABELS)
    tool: str | None = Field(None, description="Id de gestures.tools")
    for_step: str | None = Field(None, description="Ordena primero los que mejor encajan con ese paso de armado")


_FITS = {"screw": ("screw", "tighten"), "press": ("press", "strike"), "snap": ("fit", "press"), "insert": ("fit", "plug", "place"), "place": ("place", "pick", "fit"), "glue": ("place", "hold")}


@command("gestures.list", "Gestos guardados", examples=[{}, {"label": "screw"}, {"for_step": "s_1a2b3c4d"}])
def list_(ctx: Context, p: ListParams) -> dict[str, Any]:
    """Los gestos que ha grabado la persona, del más reciente al más antiguo. Con `for_step`, cada uno lleva `match` de 0 a 1 según su acción
    y su herramienta. `unreadable` son archivos dañados o de una versión más nueva."""
    docs, bad = _lib(ctx).all()
    rows = [summary(d, takes=False) for d in docs if (p.label in (None, d.label)) and p.tool in (None, d.tool)]
    if p.for_step:
        step = get_step(ctx.doc, p.for_step)
        want = _FITS.get("screw" if step.turns else step.action, ())
        named = (step.tool or "").lower()
        for r in rows:
            words = [w for w in r["tool_name"].lower().split() if len(w) > 3]
            hit = bool(named) and any(w in named for w in words)
            r["match"] = round(min(1.0, (0.6 if r["label"] in want[:1] else 0.45 if r["label"] in want else 0) + (0.4 if hit else 0.2 if not named else 0)), 2)
        rows.sort(key=lambda r: -r["match"])
    return {"gestures": rows, "unreadable": bad}


class GetParams(Params):
    gesture: str
    data: bool = Field(False, description="Incluye los números de cada fotograma, en base64. Ocupa cientos de kB: casi nunca hace falta")


@command("gestures.get", "Leer un gesto", examples=[{"gesture": "g_1a2b3c4d"}])
def get(ctx: Context, p: GetParams) -> dict[str, Any]:
    """Un gesto con sus tomas: fases en segundos, recorte, giro medido (`twist_deg`, `drive_deg` por vaivén), y cuánto no se vio (`lost`, `guessed`).
    `phases.source` dice si las propuso el programa (auto) o las corrigió alguien."""
    doc = _lib(ctx).get(p.gesture)
    return {**summary(doc), **({"file": doc.model_dump(exclude_none=True)} if p.data else {}), "note": NOTE}


# --- Guardar y editar -----------------------------------------------------------------------


class SaveParams(Params):
    gesture: dict[str, Any] = Field(description="Gesto completo en formato agent3d.gesture")


@command("gestures.save", "Guardar un gesto grabado", kind="control", agent=False)
def save(ctx: Context, p: SaveParams) -> dict[str, Any]:
    """Guarda lo que la persona acaba de grabar en su taller. La IA no puede usarlo: no graba ni inventa gestos."""
    _human(ctx, "grabar y guardar gestos")
    lib, doc = _lib(ctx), parse(p.gesture)
    if doc.id in lib.ids():
        old = lib.get(doc.id)
        doc.created = old.created
        kept = {t.id for t in doc.takes}
        for take in old.takes:
            if take.id not in kept:
                lib.drop_video(doc.id, take.id)
    # Qué vídeo hay lo dice el disco, no quien guarda.
    for take in doc.takes:
        if take.video and lib.video(doc.id, take.id) is None:
            take.video = None
    doc = lib.put(doc)
    _changed(ctx, doc.id)
    return summary(doc)


class UpdateParams(Params):
    gesture: str
    name: str | None = Field(None, min_length=1, max_length=120)
    label: Label | None = Field(None, description=LABELS)
    description: str | None = Field(None, max_length=4000)
    tool: str | None = Field(None, description="Id de gestures.tools")
    tool_size: str | None = Field(None, description="Una de `sizes` de la herramienta")
    fastener: str | None = Field(None, max_length=120, description="«M4 Allen», «clip»…")
    hand: Side | None = Field(None, description="Mano que trabaja")
    direction: Literal["cw", "ccw"] | None = Field(None, description="Sentido de giro visto desde la herramienta: cw aprieta una rosca normal")
    fit: Fit | None = Field(None, description="Ajuste de la herramienta en la mano: mm y grados")
    best: str | None = Field(None, description="Toma elegida")
    take: str | None = Field(None, description="Toma cuyas fases se cambian; por defecto, la elegida")
    phases: Phases | None = Field(None, description="Segundos: inicio de agarrar, actuar, soltar y volver")


@command("gestures.update", "Etiquetar un gesto", kind="control",
         examples=[{"gesture": "g_1a2b3c4d", "label": "tighten", "name": "Apretar M6 con Allen", "tool": "hex_key", "tool_size": "5"}])
def update(ctx: Context, p: UpdateParams) -> dict[str, Any]:
    """Cambia el nombre, la etiqueta, la descripción, la herramienta, la toma elegida o las fases de un gesto. No toca lo grabado.
    No entra en el historial de deshacer: es de la biblioteca de la persona, no del proyecto. Los pasos que ya lo usan no cambian hasta volver a asignarlo."""
    lib = _lib(ctx)
    doc = lib.get(p.gesture)
    given = p.model_dump(exclude_unset=True, exclude={"gesture", "take", "phases"})
    if "tool" in given and given["tool"] != doc.tool and "tool_size" not in given:
        given["tool_size"] = TOOLS.get(given["tool"], {}).get("size")
    raw = doc.model_dump()
    raw.update({k: v for k, v in given.items() if v is not None or k == "tool_size"})
    if p.phases:
        tid = doc.take(p.take).id
        for t in raw["takes"]:
            if t["id"] == tid:
                t["phases"] = {**p.phases.model_dump(), "source": "agent" if ctx.actor == "agent" else "human", "confidence": 1.0}
    doc = lib.put(parse(raw))
    _changed(ctx, doc.id)
    return summary(doc)


class TrimParams(Params):
    gesture: str
    take: str | None = Field(None, description="Por defecto, la elegida")
    start: float = Field(ge=0, description="s")
    end: float = Field(gt=0, description="s")


@command("gestures.trim", "Recortar una toma", kind="control", examples=[{"gesture": "g_1a2b3c4d", "start": 0.4, "end": 5.2}])
def trim(ctx: Context, p: TrimParams) -> dict[str, Any]:
    """Deja solo el trozo entre `start` y `end`, en segundos de la toma. No borra lo grabado: se puede volver a abrir el recorte.
    Las fases que queden fuera se arriman al nuevo borde."""
    lib = _lib(ctx)
    raw = lib.get(p.gesture)
    take = raw.take(p.take)
    if not p.start < p.end <= take.duration + 1e-3 or p.end - p.start < 0.1:
        raise A3DError("trim_range", f"El recorte tiene que caber entre 0 y {take.duration:.2f} s y dejar al menos 0,1 s.")
    clamp = lambda v: min(max(v, p.start), p.end)  # noqa: E731
    q = take.phases
    grasp, act, release, back = (clamp(v) for v in (q.grasp, q.act, q.release, q.back))
    if release - act < 0.05:
        raise A3DError("trim_action", "El recorte deja fuera la parte en que se actúa.", hint=f"Actuar va de {q.act:.2f} a {q.release:.2f} s. Cambia antes las fases con gestures.update.")
    take.trim, take.phases = (p.start, p.end), Phases(grasp=grasp, act=act, release=release, back=back, source=q.source, confidence=q.confidence)
    doc = lib.put(raw)
    _changed(ctx, doc.id)
    return summary(doc)


class DeleteParams(Params):
    gesture: str
    take: str | None = Field(None, description="Solo esa toma. Sin ella se borra el gesto entero")
    video_only: bool = Field(False, description="Borra solo el vídeo guardado y conserva el movimiento")


@command("gestures.delete", "Borrar un gesto", kind="control", confirm="Borrar un gesto, una toma o su vídeo no se puede deshacer. ¿Lo borro?", examples=[{"gesture": "g_1a2b3c4d"}])
def delete(ctx: Context, p: DeleteParams) -> dict[str, Any]:
    """Borra del PC un gesto entero, una de sus tomas o solo su vídeo. Los proyectos que ya lo usan guardan su propia copia del movimiento y siguen igual."""
    lib = _lib(ctx)
    doc = lib.get(p.gesture)
    if p.video_only:
        n = 0
        for take in doc.takes:
            if p.take in (None, take.id):
                n, take.video = n + lib.drop_video(doc.id, take.id), None
        lib.put(doc)
        out: dict[str, Any] = {"deleted": "video", "videos": n}
    elif p.take and len(doc.takes) > 1:
        doc.take(p.take)
        n = lib.drop_video(doc.id, p.take)
        doc.takes = [t for t in doc.takes if t.id != p.take]
        doc.best = doc.best if doc.best != p.take else doc.takes[-1].id
        lib.put(doc)
        out = {"deleted": "take", "videos": n, "left": len(doc.takes)}
    else:
        if p.take:
            doc.take(p.take)
        out = {"deleted": "gesture", "videos": lib.delete(doc.id)}
    _changed(ctx, doc.id)
    return {"gesture": p.gesture, **out}


# --- Usarlo en un paso ----------------------------------------------------------------------


def _used(doc: Document) -> dict[str, Any]:
    return doc.ext.get("gestures") or {"steps": {}, "library": {}}


class AssignParams(Params):
    step: str
    gesture: str | None = Field(description="Gesto de la biblioteca, o null para volver a las manos automáticas")
    take: str | None = Field(None, description="Por defecto, la toma elegida")
    yaw: float = Field(0, ge=-360, le=360, description="Grados que se gira la mano alrededor del eje del tornillo respecto al lado elegido solo")
    repeats: int | None = Field(None, ge=1, le=200, description="Veces que se repite la fase de actuar. null = las que pidan las vueltas y quepan en la duración del paso")


@command("gestures.assign", "Usar un gesto en un paso", kind="edit", examples=[{"step": "s_1a2b3c4d", "gesture": "g_1a2b3c4d"}, {"step": "s_1a2b3c4d", "gesture": None}])
def assign(ctx: Context, p: AssignParams) -> dict[str, Any]:
    """Hace que la mano de un paso de armado repita un gesto grabado, con su herramienta: la punta va al tornillo y al eje del paso. El proyecto se queda
    con una copia del movimiento (sin puntos de la cámara ni vídeo), así que se ve igual en otro PC. Se deshace con project.undo.
    `repeats` dice cuántos vaivenes harían falta de verdad para las vueltas del paso, cuántos caben en su duración y `real_seconds`, lo que
    tardaría al ritmo grabado: si sale mucho más que la duración, propón alargarla con steps.update."""
    step = get_step(ctx.doc, p.step)
    mine = json.loads(json.dumps(_used(ctx.doc)))
    if p.gesture is None:
        mine["steps"].pop(step.id, None)
        out: dict[str, Any] = {"step": step.id, "gesture": None}
    else:
        if not step.parts:
            raise A3DError("step_empty", "Ese paso no coloca ninguna pieza: no hay a qué llevar la mano.")
        own = mine["library"].get(p.gesture) if p.gesture not in _lib(ctx).ids() else None
        doc = parse(own) if own else _lib(ctx).get(p.gesture)
        take = doc.take(p.take)
        mine["library"][doc.id] = compact(doc, take.id)
        mine["steps"][step.id] = {"gesture": doc.id, "yaw": p.yaw, "repeats": p.repeats}
        stats, warnings = take.stats, []
        need = max(1, round(abs(step.turns) * 360 / stats.drive_deg)) if step.turns and stats.drive_deg > 5 else 1
        act = take.phases.release - take.phases.act
        real = (take.trim[1] - take.trim[0]) - act + (need * stats.cycle_s if step.turns and stats.cycle_s else act)
        if step.turns and stats.drive_deg <= 5 and TOOLS[doc.tool]["motion"] != "power":
            warnings.append("En la toma apenas se gira la muñeca: la mano acompañará al tornillo sin enroscarlo.")
        if stats.lost > 0.2:
            warnings.append(f"En el {stats.lost:.0%} de la toma no se vio la mano: ese trozo está rellenado.")
        out = {"step": step.id, "gesture": doc.id, "name": doc.name, "tool": doc.tool, "repeats": {"real": need, "asked": p.repeats},
               "real_seconds": round(real, 1), "duration": step.duration, "warnings": warnings, "note": NOTE}
    live = {s.id for s in ctx.doc.steps}
    mine["steps"] = {k: v for k, v in mine["steps"].items() if k in live}
    used = {v["gesture"] for v in mine["steps"].values()}
    mine["library"] = {k: v for k, v in mine["library"].items() if k in used}
    if mine["steps"]:
        ctx.doc.ext["gestures"] = mine
    else:
        ctx.doc.ext.pop("gestures", None)
    return out


class PlanParams(Params):
    step: str
    tool: str | None = Field(None, description="Herramienta, si el paso no tiene gesto")


@command("gestures.plan", "Dónde trabaja la herramienta", examples=[{"step": "s_1a2b3c4d"}])
def plan(ctx: Context, p: PlanParams) -> dict[str, Any]:
    """Para un paso con gesto asignado, dónde apoya la punta en cada pieza (`point`, mm del mundo con la pieza en su sitio), el eje de trabajo hacia fuera
    y el lado por el que entra la mano. `clash_mm` es cuánto se metería el puño en lo ya montado (aproximado): por encima de 8 puede que
    no quepa una mano de verdad con esa herramienta. `hold`: con qué se sujeta por detrás la tuerca o el tornillo mientras tanto."""
    step = get_step(ctx.doc, p.step)
    used = _used(ctx.doc)["steps"].get(step.id)
    if not used and not p.tool:
        raise A3DError("no_gesture", f"«{step.title}» no tiene ningún gesto asignado.", hint="Usa gestures.assign, o da `tool`.")
    if not used and p.tool not in TOOLS:
        raise A3DError("tool_unknown", f"No existe la herramienta «{p.tool}».", hint="Mira gestures.tools.", details={"tools": list(TOOLS)})
    tool = _used(ctx.doc)["library"][used["gesture"]]["tool"] if used else p.tool
    cam = ctx.session.camera
    eye = np.array(cam.position) - np.array(cam.target)
    scale = aim.scale_of(ctx.doc, ctx.geometry)
    out = {pid: aim.target(ctx.doc, ctx.geometry, step, pid, tool, eye if eye.any() else np.array((1.0, -1.25, 0.85)), scale) for pid in step.parts}
    if not used:
        for pid, got in out.items():
            if held := aim.hold(ctx.doc, ctx.geometry, step, pid, eye if eye.any() else np.array((1.0, -1.25, 0.85)), scale):
                got["hold"] = held
    tight = [ctx.doc.parts[k].name for k, v in out.items() if v["clash_mm"] > 8]
    return {"step": step.id, "gesture": used["gesture"] if used else None, "tool": tool, "scale": round(scale, 3), "targets": out,
            "warnings": [f"Hay poco sitio para la mano en «{tight[0]}»" + (f" y {len(tight) - 1} más." if len(tight) > 1 else ".")] if tight else [], "note": NOTE}


class OpenParams(Params):
    gesture: str | None = Field(None, description="Lo abre ya elegido")
    tool: str | None = Field(None, description="Deja elegida una herramienta para la próxima toma")
    label: Label | None = Field(None, description=LABELS)


@command("gestures.open", "Abrir el taller de gestos", kind="session", examples=[{"tool": "hex_key", "label": "tighten"}])
def open_(ctx: Context, p: OpenParams) -> dict[str, Any]:
    """Abre en la pantalla del usuario el taller donde graba sus manos, con la herramienta y la etiqueta ya puestas. **No enciende la cámara ni graba**:
    eso solo lo hace la persona, con un clic. Después de abrirlo, dile qué movimiento te vendría bien y espera a que lo grabe."""
    if p.gesture:
        _lib(ctx).get(p.gesture)
    if p.tool and p.tool not in TOOLS:
        raise A3DError("tool_unknown", f"No existe la herramienta «{p.tool}».", hint="Mira gestures.tools.", details={"tools": list(TOOLS)})
    ctx.emit("gestures.open", p.model_dump())
    return {"opened": True, "camera": "apagada: la enciende la persona"}


# --- Entrar y salir -------------------------------------------------------------------------


class ExportParams(Params):
    gesture: str


@command("gestures.export", "Exportar un gesto", kind="control", examples=[{"gesture": "g_1a2b3c4d"}])
def export(ctx: Context, p: ExportParams) -> dict[str, Any]:
    """Escribe un gesto, con todas sus tomas, en un solo archivo .json de la carpeta de exportes. Nunca incluye el vídeo."""
    raw = _lib(ctx).get(p.gesture)
    for take in raw.takes:
        take.video = None
    folder = ctx.app.home / "exportes" / f"gesto-{time.strftime('%Y%m%d-%H%M%S')}-{raw.id[2:]}"
    folder.mkdir(parents=True, exist_ok=True)
    stem = "".join(c if c.isalnum() or c in " -_" else "_" for c in raw.name).strip()[:60] or raw.id
    path = folder / f"{stem}.gesto.json"
    path.write_text(json.dumps(raw.model_dump(exclude_none=True), ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    return {"path": str(path), "url": f"/api/files/{folder.name}/{path.name}", "bytes": path.stat().st_size}


class ImportParams(Params):
    path: str = Field(description="Archivo .json subido o dentro de las carpetas permitidas")


@command("gestures.import", "Importar un gesto", kind="control", examples=[{"path": "subidas/u_1a2b3c4d/apretar.gesto.json"}])
def import_(ctx: Context, p: ImportParams) -> dict[str, Any]:
    """Añade a la biblioteca un gesto exportado. Si ya hay uno con ese identificador, entra como copia: nunca sustituye nada."""
    path = ctx.app.resolve(p.path, suffixes=(".json",), base="subidas")
    if path.stat().st_size > MAX_FILE:
        raise A3DError("file_too_large", "El archivo del gesto es demasiado grande.", status=413)
    try:
        raw = json.loads(path.read_text("utf-8"))
    except ValueError as exc:
        raise A3DError("gesture_invalid", "Ese archivo no es un gesto.", hint="Tiene que ser un .json exportado desde el taller.") from exc
    lib, doc = _lib(ctx), parse(raw)
    if copied := doc.id in lib.ids():
        doc.id = new_id("g")
    for take in doc.takes:
        take.video = None
    doc = lib.put(doc)
    _changed(ctx, doc.id)
    return {**summary(doc), "copied": copied}


class DatasetParams(Params):
    gestures: list[str] = Field([], description="Vacío = todos")
    video: bool = Field(True, description="Incluye el vídeo de las tomas en que la persona lo guardó")
    all_takes: bool = Field(True, description="Todas las tomas, no solo la elegida de cada gesto")


@command("gestures.export_dataset", "Exportar conjunto de datos", kind="control", job=True, examples=[{}, {"video": False}])
def export_dataset(ctx: Context, p: DatasetParams) -> dict[str, Any]:
    """Prepara una carpeta en este PC para entrenar una red: índice con etiquetas, herramienta, descripción y fases; números de cada toma en .npz con
    tiempos reales; y el vídeo de las tomas en que la persona quiso guardarlo. No sale nada del PC. El formato está en docs/gestos.md."""
    lib = _lib(ctx)
    docs = [lib.get(g) for g in p.gestures] or lib.all()[0]
    if not docs:
        raise A3DError("no_gestures", "Todavía no hay gestos que exportar.", hint="La persona los graba en el taller de gestos.")
    return dataset.export(lib, docs, ctx.app.home / "exportes" / f"gestos-datos-{time.strftime('%Y%m%d-%H%M%S')}-{new_id('d')[2:6]}", video=p.video, all_takes=p.all_takes)


@command("gestures.install_model", "Descargar el modelo de manos", kind="control", job=True, download=True,
         confirm=f"Descarga el modelo de manos de MediaPipe ({model.MB} MB, licencia {model.LOCK['license']}) desde los servidores de Google, una sola vez. Después todo funciona sin conexión.")
def install_model(ctx: Context) -> dict[str, Any]:
    """Descarga el modelo que encuentra las manos en la imagen, con versión y suma fijadas, a la carpeta de herramientas de Agent3D. Si ya está, no hace nada."""
    return {"path": str(model.install(ctx.app.home, ctx.job)), "version": model.LOCK["version"], "license": model.LOCK["license"]}


# --- Binarios -------------------------------------------------------------------------------


def _home(request: Request) -> Path:
    return request.app.state.runtime.home


@router.get("/model")
def get_model(request: Request) -> FileResponse:
    if not model.ready(_home(request)):
        raise model.missing()
    return FileResponse(model.path(_home(request)), media_type="application/octet-stream", headers={"Cache-Control": "private, max-age=31536000, immutable"})


@router.get("/video/{gid}/{tid}")
def get_video(request: Request, gid: str, tid: str) -> FileResponse:
    lib = library(_home(request))
    lib.path(gid)
    path = next((lib.video(gid, t.id) for t in lib.get(gid).takes if t.id == tid), None)
    if path is None:
        raise A3DError("no_video", "De esa toma no se guardó vídeo.", status=404)
    return FileResponse(path)


@router.put("/video/{gid}/{tid}")
async def put_video(request: Request, gid: str, tid: str, offset_ms: float = 0, width: int = 0, height: int = 0) -> dict[str, Any]:
    """Guarda el vídeo de una toma que ya existe. Solo lo llama el taller, y solo si la persona encendió el interruptor."""
    rt = request.app.state.runtime
    lib = library(rt.home)
    doc = lib.get(gid)
    take = doc.take(tid)
    kind = (request.headers.get("content-type") or "").split(";")[0]
    if kind not in ("video/webm", "video/mp4"):
        raise A3DError("file_type", "El vídeo tiene que ser WebM o MP4.")
    data = bytearray()
    async for chunk in request.stream():
        data += chunk
        if len(data) > MAX_VIDEO:
            raise A3DError("file_too_large", "El vídeo supera 400 MB.", status=413)
    if not (data[:4] == b"\x1a\x45\xdf\xa3" or data[4:8] == b"ftyp"):
        raise A3DError("file_type", "Eso no es un vídeo.")
    lib.videos.mkdir(parents=True, exist_ok=True)
    out = lib.videos / f"{doc.id}-{take.id}.{kind.split('/')[1]}"
    await run_in_threadpool(out.write_bytes, data)
    take.video = Video(type=kind, bytes=len(data), offset_ms=offset_ms, width=width, height=height)  # type: ignore[arg-type]
    lib.put(doc)
    rt.hub.publish("gestures.changed", {"gesture": gid}, "human")
    return {"bytes": len(data)}


__all__ = ["GestureDoc", "library"]
