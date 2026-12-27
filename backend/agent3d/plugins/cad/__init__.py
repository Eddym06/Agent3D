"""De un ensamble de SolidWorks a un proyecto: STEP, JSON con materiales y juntas, e importación, sin tocar el original."""

from __future__ import annotations

import csv
import io
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any, Literal

import numpy as np
from pydantic import Field

from ...core.bus import Context, Params, command
from ...core.errors import A3DError
from ...core.materials import recognise
from ...core.models import InputJoint, InputManifest, InputPart, Material
from ...core.project import new_id
from ..importer import ImportParams, _read, import_step_file
from ..importer.matching import Leaf, assign_names, build_tree
from ..motion.hardware import Link, idle_leaves, is_hardware, settle
from .mates import COUPLED, _plain, solve

WORKER = Path(__file__).with_name("solidworks.py")
SUFFIXES = (".sldasm", ".sldprt")
STAGES = {"start": "Arrancando SolidWorks sin ventana", "open": "Abriendo el ensamble", "read": "Leyendo piezas, restricciones y materiales", "export": "Escribiendo el STEP", "done": "Emparejando las piezas"}
FAILS = {"no_start": ("cad_start", "SolidWorks no arrancó.", "Ábrelo una vez a mano: puede pedir la licencia o iniciar sesión. Después ciérralo y repite."),
         "no_open": ("cad_open", "SolidWorks no pudo abrir ese archivo.", "Comprueba que se abre a mano y que no es de una versión más nueva."),
         "no_step": ("cad_step", "SolidWorks no pudo escribir el STEP.", "Prueba a exportarlo a mano para ver el motivo.")}


def _installed() -> bool:
    """Está registrado en Windows. No lo arranca."""
    if os.name != "nt":
        return False
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, "SldWorks.Application\\CLSID"):
            return True
    except OSError:
        return False


def _running() -> set[int]:
    if os.name != "nt":
        return set()
    out = subprocess.run(["tasklist", "/FI", "IMAGENAME eq SLDWORKS.exe", "/FO", "CSV", "/NH"], capture_output=True, text=True, errors="replace", creationflags=subprocess.CREATE_NO_WINDOW, check=False).stdout
    return {int(r[1]) for r in csv.reader(io.StringIO(out)) if len(r) > 1 and r[1].isdigit()}


def _samples() -> Path:
    return Path(os.environ.get("PUBLIC", r"C:\Users\Public")) / "Documents" / "SOLIDWORKS"


class FindParams(Params):
    query: str = Field("", max_length=80, description="Parte del nombre o de la carpeta")
    limit: int = Field(40, ge=1, le=300)


@command("cad.find", "Buscar ensambles de CAD", blocking=True, examples=[{}, {"query": "robot"}])
def find(ctx: Context, p: FindParams) -> dict[str, Any]:
    """Si SolidWorks está en este PC y qué ensambles suyos se pueden abrir: los de las carpetas permitidas y los ejemplos que trae. No arranca nada."""
    words, files = p.query.casefold().split(), []
    for root in dict.fromkeys([*ctx.app.roots, _samples()]):
        if root.is_dir():
            files += [f for f in root.rglob("*") if f.suffix.lower() == ".sldasm" and not f.name.startswith("~") and all(w in str(f).casefold() for w in words)]
    files = sorted(set(files), key=lambda f: str(f).casefold())
    return {"solidworks": _installed(), "open_now": bool(_running()), "total": len(files), "files": [{"path": str(f), "name": f.stem, "kb": f.stat().st_size // 1024} for f in files[: p.limit]]}


class ConvertParams(Params):
    path: str = Field(description="Archivo .sldasm o .sldprt, con sus piezas al lado. Los da cad.find")
    mode: Literal["replace", "merge", "revise", "none"] = Field("replace", description="Qué hacer después: abrir un proyecto nuevo, añadirlo al abierto, actualizarlo con esta versión, o solo escribir el STEP y el JSON")
    config: str = Field("", max_length=200, description="Configuración; vacío = la última guardada")
    up: Literal["x", "y", "z"] = Field("y", description="Eje vertical en el CAD. SolidWorks suele usar y; si sale tumbado, prueba z")
    free_pose: bool = Field(True, description="No bloquear las juntas con las restricciones que solo fijan una postura (ángulos y puntos de boceto)")
    fix_hardware: bool = Field(True, description="Dejar fijos los tornillos, tuercas y pasadores cuyo giro no mueve nada. false = todos con su junta, como en el CAD")
    discard: bool = Field(False, description="Con mode=replace, descartar los cambios sin guardar del proyecto abierto")


@command("cad.convert", "Traer de SolidWorks", kind="control", job=True, examples=[
    {"path": "C:/Users/Public/Documents/SOLIDWORKS/SOLIDWORKS 2026/samples/tutorial/motionstudies/weldingrobot/weldingrobot.sldasm"}, {"path": "subidas/robot/robot.sldasm", "mode": "revise"}])
def convert(ctx: Context, p: ConvertParams) -> dict[str, Any]:
    """Abre un ensamble con el SolidWorks de este PC, oculto y en solo lectura, y crea el STEP, el JSON y el proyecto. El JSON lleva nombres, colores, materiales con sus
    propiedades y las juntas con sus límites, deducidas de todas las restricciones a la vez. Tarda de 15 a 60 s. Lee `notes`: dice qué no se pudo traducir. `check` compara masa
    y posiciones con las del CAD. Necesita SolidWorks con licencia y cerrado; nunca guarda en el original. Repasa las juntas con joints.list antes de simular."""
    app = ctx.app
    source = Path(p.path)
    if source.is_absolute() and not app.remote(source) and source.resolve().is_relative_to(_samples()) and source.suffix.lower() in SUFFIXES and source.is_file():
        source = source.resolve()
    else:
        source = app.resolve(p.path, suffixes=SUFFIXES, base="")
    if p.mode == "replace" and app.project.dirty and not p.discard:
        raise A3DError("unsaved_changes", "El proyecto abierto tiene cambios sin guardar.", status=409, hint="Guárdalo con project.save o repite con discard=true si el usuario acepta perderlos.")
    if not _installed():
        raise A3DError("cad_missing", "SolidWorks no está en este PC.", status=409, hint="Exporta el ensamble a STEP AP214 desde donde esté y usa import.step.")
    before = _running()
    if before:
        raise A3DError("cad_busy", "SolidWorks está abierto y podría estar trabajando alguien en él.", status=409, hint="Pide que guarden y lo cierren, y repite.")
    stem = re.sub(r"[^\w\- ()]+", "_", source.stem).strip() or "ensamble"
    folder = app.home / "subidas" / "cad" / stem
    folder.mkdir(parents=True, exist_ok=True)
    fails: list[str] = []

    def line(text: str) -> None:
        if text.startswith("@@"):
            ctx.job.progress(None, STAGES.get(text[2:], STAGES["read"]))
        elif text.startswith("@!"):
            fails.append(text[2:])

    ctx.job.progress(None, STAGES["start"])
    try:
        code, output = ctx.job.run_process([sys.executable, str(WORKER), str(source), str(folder), p.config], cwd=folder, on_line=line, env={"PYTHONIOENCODING": "utf-8"}, timeout=900)
    finally:
        # Si se canceló o falló a medias, el SolidWorks que arrancó este trabajo no debe quedarse oculto.
        for pid in _running() - before:
            subprocess.run(["taskkill", "/PID", str(pid), "/F"], capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW, check=False)
    if code:
        name, message, hint = FAILS.get((fails or [""])[0].split(" ")[0], ("cad_failed", "SolidWorks falló al leer el ensamble.", "Comprueba que se abre a mano sin avisos."))
        raise A3DError(name, message, hint=hint, details=output[-1500:].strip() or None)
    step = folder / f"{stem}.step"
    (folder / "modelo.step").replace(step)
    raw = json.loads((folder / "crudo.json").read_text(encoding="utf-8"))
    (folder / "crudo.json").unlink()

    tree = build_tree(_read(ctx, step)[0], new_id)
    assign_names(tree.leaves, [x.name for x in ctx.doc.parts.values()] if p.mode == "merge" else ())
    manifest, notes, placed = build(raw, tree.leaves, p.up, p.free_pose, p.fix_hardware)
    path = folder / f"{stem}.json"
    path.write_text(json.dumps(manifest.model_dump(mode="json", exclude_defaults=True) | {"format": manifest.format, "version": manifest.version}, ensure_ascii=False, indent=1), encoding="utf-8")
    kinds: dict[str, int] = {}
    for j in manifest.joints:
        kinds[j.type] = kinds.get(j.type, 0) + 1
    out: dict[str, Any] = {"step": str(step), "manifest": str(path), "cad": f"SolidWorks {raw['version']}", "config": raw["config"], "materials": [m.name for m in manifest.materials], "joints": kinds, "notes": notes}
    if p.mode != "none":
        done = import_step_file(ctx, ImportParams(path=str(step), manifest=str(path), mode=p.mode, discard=p.discard, up=None, drop_missing=False))
        out["project"] = done
        doc = app.project.document
        ids = done["part_ids"]
        mass = sum(doc.geometries[q.geometry].volume * 1e-9 * (q.density or (doc.materials[q.material].density if q.material else 0)) for q in (doc.parts[i] for i in ids if i in doc.parts))
        out["check"] = {"cad_mass_kg": raw.get("mass"), "mass_kg": round(mass, 6), "without_material": sum(doc.parts[i].material is None for i in ids if i in doc.parts), "parts_in_place": placed}
    return out


def build(raw: dict[str, Any], leaves: list[Leaf], up: str = "y", free_pose: bool = True, still: bool = True) -> tuple[InputManifest, list[str], str]:
    """El JSON que acompaña al STEP. Cada pieza del CAD se busca en el STEP por su sitio y su nombre."""
    notes = []
    real = [c for c in raw["components"] if not c["assembly"]]
    left, found = list(leaves), {}
    for strict in (True, False):
        for c in real:
            if c["name"] in found:
                continue
            m, base = np.array(c["matrix"], float), re.sub(r"-\d+$", "", c["name"].rpartition("/")[2]).casefold()
            near = [x for x in left if np.allclose(np.array(x.matrix, float)[:3, :3], m[:3, :3], atol=2e-3) and np.allclose(np.array(x.matrix, float)[:3, 3], m[:3, 3], atol=0.02)]
            mine = [x for x in near if x.product.casefold().startswith(base) or (x.groups and x.groups[-1].casefold().startswith(base))]
            exact = [x for x in mine if x.product.casefold() in (base, f"{base}_{c['config'].casefold()}")]
            hits = exact[:1] or mine if strict else near[:1]
            if hits:
                found[c["name"]] = hits
                left = [x for x in left if all(x is not h for h in hits)]
    lost = [_plain(c["name"]) for c in real if c["name"] not in found]
    if lost:
        notes.append("No se encontraron en el STEP: " + ", ".join(f"«{x}»" for x in lost[:12]) + ".")

    materials = {}
    for k, (ref, v) in enumerate(raw["materials"].items()):
        some = [c for c in real if c.get("material") == ref]
        density = v.get("DENS") or next((c["density"] for c in some if c.get("density")), None)
        if density:
            metal = density > 2500
            like = recognise(v["name"], density, (v.get("SIGYLD") or 0) / 1e6)
            materials[ref] = Material(id=f"{like or 'cad'}__{re.sub(r'[^a-z0-9]+', '_', v['name'].casefold()).strip('_') or k}", name=v["name"], density=density, color=next((c["color"] for c in some if c.get("color")), None) or "#9aa3ab",
                                      metalness=0.8 if metal else 0.0, roughness=0.4 if metal else 0.55, young=(v.get("EX") or 0) / 1e6 or None, poisson=v.get("NUXY") if 0 < v.get("NUXY", 0) < 0.5 else None,
                                      yield_strength=(v.get("SIGYLD") or 0) / 1e6 or None, ultimate_strength=(v.get("SIGXT") or 0) / 1e6 or None, source="Biblioteca de materiales de SolidWorks")
        else:
            notes.append(f"El material «{v['name']}» no está en las bibliotecas de SolidWorks: queda sin propiedades.")
    bare = [_plain(c["name"]) for c in real if not c.get("material")]
    if bare:
        notes.append(f"Sin material en el CAD ({len(bare)}): " + ", ".join(f"«{x}»" for x in dict.fromkeys(bare[:8])) + ". SolidWorks las cuenta como agua; ponles uno.")

    wanted = [_plain(n) for n in found]
    parts, joints = [], []
    for c in real:
        for k, x in enumerate(found.get(c["name"], [])):
            m, name = materials.get(c.get("material") or ""), _plain(c["name"])
            own = name if wanted.count(name) == 1 else c["name"]
            extra = c.get("density") if m and c.get("density") and abs(c["density"] / m.density - 1) > 0.01 else None
            parts.append(InputPart(match=x.name, name=own + (f" · cuerpo {k + 1}" if len(found[c["name"]]) > 1 else ""), material=m.id if m else None, density=extra, color=c.get("color")))
            if k:
                joints.append(InputJoint(name=f"{own}: cuerpos unidos", type="fixed", parent=found[c["name"]][0].name, child=x.name, origin=tuple(x.matrix[i][3] for i in range(3))))
    got = solve(raw, free_pose)
    for j in got["joints"]:
        ends = [None if n is None else found.get(n, [None])[0] for n in (j["parent"], j["child"])]
        if ends[1] is None or (ends[0] is None and j["parent"] is not None):
            notes.append(f"Junta «{j['name']}» omitida: una de sus piezas no está en el STEP.")
            continue
        joints.append(InputJoint(name=j["name"], type=j["type"], parent=ends[0].name if ends[0] else None, child=ends[1].name, origin=j["origin"], **{k: j[k] for k in ("axis", "axis2", "limits") if k in j}))
    if still:
        called = {x.name: c["name"] for c in real for x in found.get(c["name"], [])}
        coupled = {f"{m['inside']}/{e['component']}" if m["inside"] else e["component"] for m in raw["mates"] if m["type"] in COUPLED and not m["suppressed"] for e in m["entities"] if e["component"]}
        links = [Link(i, j.type, j.parent, j.child, j.origin, j.axis, bool(j.limits) or called.get(j.parent) in coupled or called.get(j.child) in coupled) for i, j in enumerate(joints)]
        fixed = settle(links, {n for n, c in called.items() if is_hardware(c.rpartition("/")[2])})
        for i in fixed:
            joints[i].type, joints[i].axis2 = "fixed", None
        if fixed:
            notes.append(f"Tornillería fijada: {len(fixed)} juntas de tornillos, tuercas o pasadores que giraban sin mover nada.")
        if free := [_plain(called[x]) for x in dict.fromkeys(idle_leaves(links, fixed)) if x in called]:
            notes.append("Giran libres y no llevan nada detrás: " + ", ".join(f"«{x}»" for x in free[:12]) + ". Una rueda está bien así; si alguna va sujeta, fíjala con joints.fix_hardware y `parts`.")
    return InputManifest(name=raw["name"], up=up, materials=list(materials.values()), parts=parts, joints=joints), notes + got["notes"], f"{len(found)} de {len(real)}"
