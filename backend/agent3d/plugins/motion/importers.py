"""joints.import: juntas desde un URDF o desde un JSON sencillo. Solo lee juntas; las piezas ya tienen que estar.

URDF: metros y radianes, con los marcos encadenados desde el eslabón raíz. En los exportadores de Fusion y SolidWorks
ese marco raíz es el origen del ensamble, es decir, nuestro mundo; si no lo es, `base` lo coloca.

JSON: {"format": "agent3d.joints", "version": 1, "joints": [...]} en mm y grados, con los campos de joints.create pero
nombrando las piezas. También vale el JSON completo que acompaña a un STEP (agent3d.input): se leen solo sus juntas.
examples/fusion-juntas contiene un script de Fusion que lo escribe.
"""

from __future__ import annotations

import json
import math
import re
import unicodedata
import xml.etree.ElementTree as ET
from collections.abc import Callable
from pathlib import Path
from typing import Any
from xml.parsers import expat

import numpy as np
from pydantic import Field, ValidationError

from ...core.bus import Context, Params, command
from ...core.errors import A3DError
from ...core.models import Document, InputJoint, Joint, Limits, Pose
from ...core.project import new_id
from .joints import describe, refresh_values, validate
from .kinematics import Mechanism, pose_matrix
from .shapes import solid

MAX_BYTES = 20_000_000
MAX_JOINTS = 2000
GROUND = {"world", "ground", "suelo", "mundo", "base link", "base footprint", "root"}
URDF_TYPES = {"fixed": "fixed", "revolute": "revolute", "continuous": "revolute", "prismatic": "slider", "planar": "planar"}


def _norm(text: str) -> str:
    """Los exportadores cambian espacios, acentos y símbolos por guiones bajos: se comparan solo letras y cifras."""
    plain = "".join(c for c in unicodedata.normalize("NFD", text.casefold()) if unicodedata.category(c) != "Mn")
    return " ".join(re.findall(r"[a-z0-9]+", plain))


def parse_xml(raw: bytes) -> ET.Element:
    """XML sin DTD ni entidades propias: así no puede leer archivos, llamar a la red ni crecer sin límite."""
    builder, parser = ET.TreeBuilder(), expat.ParserCreate()
    depth = 0

    def refuse(*_: Any) -> None:
        raise A3DError("xml_forbidden", "El archivo declara un DTD o entidades, y eso no se admite.",
                       hint="Un URDF normal no lo necesita. Quita la línea <!DOCTYPE …>.")

    def start(tag: str, attrs: dict[str, str]) -> None:
        nonlocal depth
        depth += 1
        if depth > 60:
            raise A3DError("urdf_invalid", "El XML tiene demasiados niveles.")
        builder.start(tag, attrs)

    def end(tag: str) -> None:
        nonlocal depth
        depth -= 1
        builder.end(tag)

    parser.StartDoctypeDeclHandler = parser.EntityDeclHandler = refuse
    parser.StartElementHandler, parser.EndElementHandler = start, end
    try:
        parser.Parse(raw, True)
        return builder.close()
    except (expat.ExpatError, AssertionError) as exc:
        raise A3DError("urdf_invalid", "El archivo no es un XML válido.", details=str(exc)) from exc


def _numbers(text: str | None, count: int, default: tuple[float, ...], where: str) -> np.ndarray:
    if text is None:
        return np.array(default, float)
    try:
        out = np.array([float(x) for x in text.split()], float)
    except ValueError:
        out = np.array([])
    if len(out) != count or not np.isfinite(out).all():
        raise A3DError("urdf_invalid", f"«{where}» tiene números que no se entienden: «{text[:60]}».")
    return out


def _origin(node: ET.Element, where: str) -> np.ndarray:
    o = node.find("origin")
    m = np.eye(4)
    if o is not None:
        m[:3, 3] = _numbers(o.get("xyz"), 3, (0, 0, 0), where) * 1000
        r, p, y = _numbers(o.get("rpy"), 3, (0, 0, 0), where)
        (cr, sr), (cp, sp), (cy, sy) = ((math.cos(a), math.sin(a)) for a in (r, p, y))
        m[:3, :3] = [[cy * cp, cy * sp * sr - sy * cr, cy * sp * cr + sy * sr],
                     [sy * cp, sy * sp * sr + cy * cr, sy * sp * cr - cy * sr], [-sp, cp * sr, cp * cr]]
    return m


def read_urdf(raw: bytes, base: np.ndarray) -> tuple[list[InputJoint], list[str]]:
    root = parse_xml(raw)
    if root.tag != "robot":
        raise A3DError("urdf_invalid", "Falta el elemento <robot>: no parece un URDF.",
                       hint="Los archivos .xacro hay que convertirlos antes a URDF." if "xacro" in raw[:2000].decode("latin1") else None)
    notes: list[str] = []
    items = {}
    for node in root.findall("joint"):
        name = node.get("name") or f"Junta {len(items) + 1}"
        ends = [e.get("link") if (e := node.find(k)) is not None else None for k in ("parent", "child")]
        if not all(ends):
            raise A3DError("urdf_invalid", f"La junta «{name}» no dice qué eslabones une.")
        if ends[1] in items:
            raise A3DError("urdf_invalid", f"El eslabón «{ends[1]}» cuelga de dos juntas; un URDF solo admite árboles.")
        items[ends[1]] = (name, ends[0], node)
    frames: dict[str, np.ndarray] = {}

    def frame(link: str) -> np.ndarray:
        chain = []
        while link not in frames and link in items:
            if link in chain:
                raise A3DError("urdf_invalid", "Los eslabones forman un círculo; un URDF solo admite árboles.")
            chain.append(link)
            link = items[link][1]
        t = frames.setdefault(link, base)
        for x in reversed(chain):
            t = frames[x] = t @ _origin(items[x][2], items[x][0])
        return t

    out = []
    for link, (name, parent, node) in items.items():
        t, kind = frame(link), node.get("type", "")
        if kind == "floating":
            notes.append(f"«{name}» es flotante: la pieza queda libre, sin junta.")
            continue
        if kind not in URDF_TYPES:
            notes.append(f"«{name}» es de un tipo desconocido («{kind[:30]}») y se omitió.")
            continue
        a = node.find("axis")
        axis = _numbers(a.get("xyz") if a is not None else None, 3, (1, 0, 0), name)
        if np.linalg.norm(axis) < 1e-9:
            axis = np.array([1.0, 0, 0])
            if kind != "fixed":
                notes.append(f"«{name}» no tiene un eje válido; se usó X.")
        limits, friction, damping = None, 0.0, 0.0
        if (lim := node.find("limit")) is not None and kind in ("revolute", "prismatic"):
            unit = 1000 if kind == "prismatic" else math.degrees(1)
            lo, hi = (float(_numbers(lim.get(k), 1, (0,), name)[0]) * unit for k in ("lower", "upper"))
            if lo < hi:
                limits = Limits(lower=lo, upper=hi)
            else:
                notes.append(f"«{name}» traía límites vacíos ({lo:g} a {hi:g}) y se importó sin límites.")
        if (dyn := node.find("dynamics")) is not None and kind != "fixed":
            damping, friction = (max(0.0, float(_numbers(dyn.get(k), 1, (0,), name)[0])) for k in ("damping", "friction"))
        if node.find("mimic") is not None:
            notes.append(f"«{name}» imita a otra junta (mimic): se importa como junta independiente.")
        out.append(InputJoint(name=name, type=URDF_TYPES[kind], parent=parent, child=link, origin=tuple(t[:3, 3].tolist()),
                              axis=tuple((t[:3, :3] @ axis).tolist()), limits=limits, damping=damping, friction=friction))
    return out, notes


def read_json(raw: bytes) -> list[InputJoint]:
    try:
        data = json.loads(raw.decode("utf-8-sig"))
    except (ValueError, RecursionError) as exc:
        raise A3DError("json_invalid", "El archivo no es un JSON válido.", details=str(exc)[:200]) from exc
    if not isinstance(data, dict) or data.get("format") not in ("agent3d.joints", "agent3d.input") or not isinstance(data.get("joints"), list):
        raise A3DError("json_invalid", "No es un archivo de juntas de Agent3D.",
                       hint='Tiene que empezar por {"format": "agent3d.joints", "version": 1, "joints": [...]}.')
    if data.get("version") != 1:
        raise A3DError("json_version", f"La versión {str(data.get('version'))[:20]} del archivo no se admite; se esperaba la 1.")
    if len(data["joints"]) > MAX_JOINTS:
        raise A3DError("too_many", f"El archivo tiene más de {MAX_JOINTS} juntas.")
    out = []
    for i, item in enumerate(data["joints"]):
        try:
            out.append(InputJoint.model_validate(item))
        except ValidationError as exc:
            e = exc.errors()[0]
            raise A3DError("json_invalid", f"La junta {i + 1} no es válida: {'.'.join(map(str, e['loc']))}: {e['msg']}") from exc
    return out


def _finder(doc: Document, given: dict[str, str | None]) -> Callable[[str | None], str | None]:
    """De nombre a pieza. Lanza KeyError si no hay ninguna y ValueError si hay varias."""
    index: dict[str, list[str]] = {}
    for p in doc.parts.values():
        index.setdefault(_norm(p.name), []).append(p.id)

    def find(name: str | None) -> str | None:
        if name is None:
            return None
        if name in given:
            return given[name]
        for key in (_norm(name), re.sub(r" \d+$", "", _norm(name)), re.sub(r" (link|v\d+)( \d+)?$", "", _norm(name))):
            hits = index.get(key, [])
            if len(hits) > 1:
                raise ValueError(name)
            if hits:
                return hits[0]
        if _norm(name) in GROUND:
            return None
        raise KeyError(name)

    return find


class ImportParams(Params):
    path: str = Field(description="Archivo .urdf, .xml o .json ya subido, o dentro de una carpeta permitida")
    map: dict[str, str | None] = Field({}, description="Qué pieza (id) es cada nombre del archivo; null = suelo. Solo hace falta para los que no coinciden")
    base: Pose | None = Field(None, description="URDF: dónde está el marco raíz del robot en el mundo. Por defecto, el origen")
    replace: bool = Field(False, description="Borra antes las juntas que ya hubiera")


@command("joints.import", "Importar juntas", kind="edit", examples=[
    {"path": "brazo.urdf"}, {"path": "juntas.json", "replace": True}, {"path": "brazo.urdf", "map": {"link_2_v1": "p_1a2b3c4d", "base_link": None}}])
def import_(ctx: Context, p: ImportParams) -> dict[str, Any]:
    """Añade al ensamble abierto las juntas de un URDF (metros y radianes; se convierten) o de un JSON de juntas (mm y grados).
    Las piezas se buscan por su nombre, sin distinguir mayúsculas, acentos ni guiones; las que no aparezcan se devuelven en
    `skipped` para que repitas la llamada con `map`. Las posiciones se toman con el ensamble en su posición de montaje.
    No importa geometría, masas ni sensores. Revisa después el resultado con joints.list."""
    path: Path = ctx.app.resolve(p.path, suffixes=(".urdf", ".xml", ".json"), base="subidas")
    if path.stat().st_size > MAX_BYTES:
        raise A3DError("file_too_large", "El archivo de juntas supera 20 MB.")
    for pid in p.map.values():
        if pid is not None:
            ctx.part(pid)
    if not ctx.doc.parts:
        raise A3DError("no_parts", "Primero importa las piezas y después sus juntas.", hint="Usa import.step.")
    raw = path.read_bytes()
    notes: list[str] = []
    if path.suffix.lower() == ".json":
        items = read_json(raw)
    else:
        items, notes = read_urdf(raw, pose_matrix(p.base) if p.base else np.eye(4))
    if p.replace:
        ctx.doc.joints.clear()
    find = _finder(ctx.doc, p.map)
    added, skipped = [], []
    for item in items:
        try:
            parent, child = find(item.parent), find(item.child)
            if child is None:
                raise A3DError("joint_child", "la pieza que se mueve no puede ser el suelo")
            j = Joint(id=new_id("j"), **{**item.model_dump(), "parent": parent, "child": child})
            if any({k.parent, k.child} == {j.parent, j.child} and k.type == j.type and math.dist(k.origin, j.origin) < 0.01
                   for k in ctx.doc.joints.values()):
                raise A3DError("joint_exists", "ya existe una junta igual")
            notes += validate(ctx.doc, j)
        except KeyError as exc:
            skipped.append({"joint": item.name, "reason": f"ninguna pieza se llama «{exc.args[0]}»", "unmatched": exc.args[0]})
            continue
        except ValueError as exc:
            skipped.append({"joint": item.name, "reason": f"varias piezas se llaman «{exc.args[0]}»", "unmatched": str(exc.args[0])})
            continue
        except A3DError as exc:
            skipped.append({"joint": item.name, "reason": exc.message})
            continue
        ctx.doc.joints[j.id] = j
        added.append(j)
        if _far(ctx, j):
            notes.append(f"«{j.name}» queda lejos de «{ctx.doc.parts[j.child].name}»: comprueba el origen o usa `base`.")
    if not added:
        raise A3DError("nothing_imported", "No se pudo importar ninguna junta de ese archivo.",
                       hint="Indica con `map` qué pieza es cada nombre." if skipped else "El archivo no contiene juntas.",
                       details={"skipped": skipped[:50], "parts": {x.id: x.name for x in list(ctx.doc.parts.values())[:60]}})
    refresh_values(ctx.doc)
    mech = Mechanism.build(ctx.doc)
    brief = [{k: v for k, v in describe(mech, j).items() if k in ("id", "name", "type", "parent_name", "child_name", "limits")} for j in added[:60]]
    return {"imported": len(added), "joints": brief, "skipped": skipped[:50], "warnings": list(dict.fromkeys(notes))[:30]}


def _far(ctx: Context, j: Joint) -> bool:
    part = ctx.doc.parts[j.child]
    s, m = solid(ctx.geometry, part.geometry, "draft"), pose_matrix(part.home)
    local = m[:3, :3].T @ (np.array(j.origin) - m[:3, 3])
    outside = np.linalg.norm(np.maximum(0, np.maximum(s.lo - local, local - s.hi)))
    return bool(outside > np.linalg.norm(s.hi - s.lo))
