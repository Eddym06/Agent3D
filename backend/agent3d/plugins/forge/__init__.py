"""ForgeDown: el lenguaje de diseño de Agent3D. La pieza es su texto; la geometría se rehace a partir de él.

Mapa: `syntax.py` lee, `registry.py` dice qué existe, `bind.py` reparte campos, `engine.py` ejecuta, `body.py` sigue las caras, `ops/` son las operaciones y `assemblies.py` lleva un conjunto al proyecto.
Cómo ampliarlo: `docs/forgedown/ampliar.md`.
"""

from __future__ import annotations

import base64
import random
import re
import time
from collections.abc import Iterator
from contextlib import contextmanager
from typing import TYPE_CHECKING, Any, Literal
from weakref import WeakKeyDictionary

import numpy as np
from pydantic import Field

from ...core.bus import Context, Params, command
from ...core.errors import A3DError, NotFound
from ...core.finishes import FINISHES, NAMES
from ...core.models import Document, Geometry, Part
from ...core.project import new_id
from ..importer.revise import match_faces
from ..motion.kinematics import matrix_pose
from ..print import slicing
from . import advice, assemblies, builders, engine, follow, margins, reroute, syntax, unfinished
from .clay import meshbody
from .evaluate import Wrong, close
from .helping import overview, topic
from .units import Q

if TYPE_CHECKING:
    from ...core.runtime import Runtime

KEY = "forge"
SUPPLY = ("buy", "print", "cut", "make")
LOOK = {"material": "material", "color": "color", "finish": "acabado", "supply": "cómo se consigue"}  # Lo que el texto dice de una pieza y se puede cambiar a mano
SEVERAL = 4  # Piezas: desde aquí, que todas sean del mismo material suele ser un olvido


_last: WeakKeyDictionary[Runtime, tuple[Any, engine.AssemblyResult, dict[str, Geometry]]] = WeakKeyDictionary()  # el último conjunto leído


def setup(rt: Runtime) -> None:
    """Al abrir otro proyecto, los pasos guardados del anterior solo ocupan memoria."""
    def clean(e: Any) -> None:
        if e.type == "project.opened":
            engine.CACHE.clear()
            _last.pop(rt, None)

    rt.hub.listen(clean)
    rt.bus.after.append(lambda spec, params, result, actor, by, seen: unfinished.warn(rt.project.document, spec, params, result))
    engine.CACHE.shelf = rt.shelf
    rt.bus.finish.append(lambda ctx, base, result: follow.follow(ctx, base, result, _again, _store, designs, sets, _keep))


# --- Dónde se guarda --------------------------------------------------------------------------------


def designs(doc: Document) -> dict[str, dict[str, Any]]:
    """El diseño de cada pieza. El texto de un conjunto se guarda una sola vez, en `sets`: aquí lo lleva cada una de sus piezas."""
    kept = doc.ext.get(KEY, {})
    whole = kept.get("sets", {})
    return {k: v if "source" in v else {**v, "source": whole.get(v.get("set"), {}).get("source", "")} for k, v in kept.get("parts", {}).items() if k in doc.parts}


def sets(doc: Document) -> dict[str, dict[str, Any]]:
    """De cada conjunto, su grupo y qué junta es cada unión del texto."""
    return dict(doc.ext.get(KEY, {}).get("sets", {}))


def _keep(doc: Document, mine: dict[str, dict[str, Any]], more: dict[str, dict[str, Any]] | None = None) -> None:
    mine = {k: v for k, v in mine.items() if k in doc.parts}
    if mine:
        # `geometries`: el proyecto guarda también las formas de partida, aunque ya no las use ninguna pieza.
        used = {v["set"] for v in mine.values() if v.get("set")}
        now = {k: v for k, v in (sets(doc) | (more or {})).items() if k in used}
        for sid in now:
            now[sid] = {**now[sid], "source": next(v["source"] for v in mine.values() if v.get("set") == sid)}
        mine = {k: {a: b for a, b in v.items() if a != "source"} if v.get("set") in now else v for k, v in mine.items()}
        doc.ext[KEY] = {"parts": mine, "geometries": sorted({v["original"] for v in mine.values() if v.get("original")} | {g for v in now.values() for g in v.get("bought", {}).values()}), **({"sets": now} if now else {})}
    else:
        doc.ext.pop(KEY, None)


def _mine(ctx: Context, pid: str) -> tuple[Part, dict[str, Any]]:
    part = ctx.part(pid)
    mine = designs(ctx.doc).get(pid)
    if mine is None:
        raise A3DError("not_forged", f"«{part.name}» no tiene diseño en ForgeDown.", status=409, hint="Con forge.adopt se parte de su forma actual; con forge.create se hace una nueva.")
    return part, mine


def _original(ctx: Context, gid: str | None) -> Any:
    return (ctx.geometry.shape(gid), [f.id for f in ctx.geometry.meta(gid).faces]) if gid else None


def _material(doc: Document, name: str) -> str:
    low = name.strip().lower()
    for m in doc.materials.values():
        if low in (m.id.lower(), m.name.lower()):
            return m.id
    raise NotFound("material", name, list(doc.materials)[:60])


def _bought(ctx: Context, mine: dict[str, Any]) -> dict[str, str]:
    """Identificador del texto → forma que se tomó. El diseño la recuerda: sigue valiendo aunque se borre la pieza de la que salió."""
    return dict(sets(ctx.doc).get(mine.get("set") or "", {}).get("bought", {}))


def _shop(ctx: Context, table: dict[str, str], used: dict[str, str], name: str) -> Any:
    """La forma de una pieza comprada, por su id o su nombre en el proyecto. Apunta en `used` cuál fue."""
    if (gid := table.get(name)) is None:
        ours = {k for k, v in designs(ctx.doc).items() if v.get("set")}  # Las de un conjunto se rehacen: por su nombre no se toman
        found = [x for x in ctx.doc.parts.values() if x.id == name] or [x for x in ctx.doc.parts.values() if x.name.strip().lower() == name.strip().lower() and x.id not in ours]
        if len({x.geometry for x in found}) > 1:
            raise Wrong(f"hay {len(found)} piezas distintas llamadas «{name}».", f"Nómbrala por su id: {', '.join(x.id for x in found[:6])}.")
        if not found:
            loose = [x.name for x in ctx.doc.parts.values() if x.id not in ours and ctx.geometry.meta(x.geometry).source == "brep"]
            raise Wrong(f"en el proyecto no hay ninguna pieza «{name}».{close(name, loose)}", f"Importa antes su STEP con import.step. Hay: {', '.join(loose[:12]) or 'ninguna'}.")
        gid = found[0].geometry
    if ctx.geometry.meta(gid).source == "mesh":
        raise Wrong(f"«{name}» es una malla y aquí hacen falta superficies exactas.", "Consigue el STEP de la pieza.")
    used[name] = gid
    return ctx.geometry.shape(gid)


def _make(ctx: Context, source: str, original: str | None, params: dict[str, Any] | None = None, quick: bool = False, bought: dict[str, str] | None = None,
          used: dict[str, str] | None = None, travels: bool = True, shifted: follow.Shifts | None = None, overlaps: bool = True, partial: bool = False) -> engine.Result | engine.AssemblyResult:
    table, seen = bought or {}, used if used is not None else {}
    out = engine.make(source, params, _original(ctx, original), lambda m: ctx.doc.materials[_material(ctx.doc, m)].density, quick=quick, bought=lambda name: _shop(ctx, table, seen, name), travels=travels, shifted=shifted, overlaps=overlaps, partial=partial)
    for said in (out.settings, *(x.settings for x in getattr(out, "pieces", []))):
        if (how := said.get("supply")) and how not in SUPPLY:
            raise A3DError("forge_failed", f"supply «{how}» no vale: usa {', '.join(SUPPLY)}.", status=422)
        if (c := said.get("color")) and not re.fullmatch(r"#[0-9a-fA-F]{6}", c):
            raise A3DError("forge_failed", f"color «{c}» no vale: usa \"#rrggbb\".", status=422)
        if (look := said.get("finish")) and look not in FINISHES:
            raise A3DError("forge_failed", f"finish «{look}» no vale: usa {NAMES}.", status=422)
    return out


def _again(ctx: Context, mine: dict[str, Any], shifted: follow.Shifts) -> engine.AssemblyResult:
    """El mismo conjunto con lo que se movió a mano donde está, para lo que va de unas piezas a otras."""
    r = _make(ctx, mine["source"], None, bought=_bought(ctx, mine), travels=False, shifted=shifted, partial=True)
    assert isinstance(r, engine.AssemblyResult)
    return r


def _store(ctx: Context, body: engine.Body, name: str) -> Geometry:
    """Guarda la forma: exacta, o como malla si se esculpió. Una malla nunca se disfraza de exacta."""
    if not body.mesh:
        return ctx.geometry.add(body.shape, name)
    data, faces = meshbody.mesh_data(body)
    return ctx.geometry.add_mesh(data, name, faces=faces)


def _thin(ctx: Context, r: engine.Result | engine.AssemblyResult) -> list[str]:
    return advice.walls(r, lambda name: _material(ctx.doc, name) if name else None, slicing.nozzle(ctx)[0])


def _told(ctx: Context, r: engine.Result, g: Geometry) -> dict[str, Any]:
    out: dict[str, Any] = {"size": [round(b - a, 3) for a, b in zip(g.bbox_min, g.bbox_max, strict=True)], "volume_mm3": round(g.volume, 2), "steps": r.steps, "params": r.params}
    if r.checks:
        out |= {"checks": r.checks, "checks_ok": all(c["ok"] for c in r.checks)}
    if r.skipped:
        out["skipped"] = r.skipped
    if r.body.mesh:
        out["mesh"] = dict(r.body.shape.info)
    return out | {"warnings": [*r.notes, *_thin(ctx, r)]}


def _advice(ctx: Context, r: engine.AssemblyResult) -> dict[str, Any]:
    """Lo que aguantan sus dientes, calculado sin pedirlo."""
    known = {**{m.name.lower(): m for m in ctx.doc.materials.values()}, **{m.id.lower(): m for m in ctx.doc.materials.values()}}
    found = advice.gears(r, lambda name: known.get(name.strip().lower())) if r.couplings else None
    return {"teeth": found} if found else {}


def _one_material(ctx: Context, source: str, r: engine.AssemblyResult) -> list[str]:
    """Aviso si un conjunto grande es todo del mismo material y su texto no dice por qué. La explicación es un comentario en la línea de `material` o en la de encima."""
    used = {p.settings.get("material") for p in r.pieces}
    if len(r.pieces) < SEVERAL or None in used or len(ids := {_material(ctx.doc, str(m)) for m in used}) != 1:
        return []
    lines = source.splitlines()
    for i, line in enumerate(lines):
        code, _, why = line.partition("//")
        if re.search(r"\bmaterial\s+[\"\w]", code) and (why.strip() or i and re.match(r"\s*//\s*\S", lines[i - 1])):
            return []
    return [f"Las {len(r.pieces)} piezas son de {ctx.doc.materials[ids.pop()].name}. Si alguna es de goma, vidrio, metal u otra cosa, dilo con `material` dentro de su piece (tema materials). "
            "Si es a propósito, explica por qué en un comentario junto a `material`."]


def _whole(ctx: Context, source: str, r: engine.AssemblyResult, shapes: dict[str, Geometry], ids: dict[str, str] | None = None) -> dict[str, Any]:
    """Lo que se cuenta de un conjunto al crearlo o cambiarlo."""
    out = assemblies.told(r, shapes, ids) | _advice(ctx, r)
    out["warnings"] = _one_material(ctx, source, r) + out["warnings"] + _thin(ctx, r)
    return out


def _shapes(ctx: Context, r: engine.AssemblyResult) -> dict[str, Geometry]:
    """Las copias de una pieza comparten forma: se guarda una vez."""
    kept: dict[int, Geometry] = {}
    for p in r.pieces:
        if id(p.body.shape) not in kept:
            kept[id(p.body.shape)] = _store(ctx, p.body, p.label)
    return {p.name: kept[id(p.body.shape)] for p in r.pieces}


def _read_set(ctx: Context, mine: dict[str, Any]) -> tuple[engine.Result | engine.AssemblyResult, dict[str, Geometry]]:
    """El diseño ya calculado. Se mira pieza a pieza, y en un conjunto todas salen del mismo cálculo: se guarda el último."""
    shifted = follow.unpack(sets(ctx.doc).get(mine.get("set", ""), {}))
    key = (id(ctx.project), mine["source"], sorted((k, v.tobytes()) for k, v in shifted.items()), mine.get("original"), sorted(_bought(ctx, mine).items()), [(m.id, m.name, m.density) for m in ctx.doc.materials.values()])
    if (kept := _last.get(ctx.app)) and kept[0] == key and all(ctx.geometry.has(g.id) for g in kept[2].values()):
        return kept[1], kept[2]
    r = _make(ctx, mine["source"], mine.get("original"), bought=_bought(ctx, mine), travels=False, shifted=shifted, partial=True)
    if not isinstance(r, engine.AssemblyResult):
        return r, {}
    shapes = _shapes(ctx, r)
    _last[ctx.app] = key, r, shapes
    return r, shapes


def _dress(ctx: Context, part: Part, name: str, settings: dict[str, str], was: dict[str, str] | None = None) -> tuple[dict[str, str], list[str]]:
    """Nombre, material, color, acabado y suministro que dice el diseño. Si alguien cambió uno a mano y el diseño sigue diciendo lo mismo
    que antes (`was`), manda lo puesto a mano. Devuelve lo que dice el diseño, para la próxima vez, y qué se respetó."""
    part.name = name[:120]
    said = {k: _material(ctx.doc, v) if k == "material" else v.lower() if k == "color" else v for k, v in settings.items() if k in LOOK}
    kept = []
    if "weighs" in settings:  # Ya llega como densidad, kg/m³
        said["weighs"], part.density = settings["weighs"], round(float(settings["weighs"]), 3)
    elif was and "weighs" in was:
        part.density = None
    if was and "finish" not in said and part.finish == was.get("finish"):
        part.finish = None  # El texto ya no lo pide y nadie lo cambió a mano
    for k, v in said.items():
        if k == "weighs":
            continue
        if was is not None and was.get(k) == v and getattr(part, k) not in (v, None):
            kept.append(LOOK[k])
        else:
            setattr(part, k, v)
    return said, kept


def _respected(kept: dict[str, list[str]]) -> list[str]:
    """Un aviso por cada cosa puesta a mano que se conservó."""
    out = []
    for what in dict.fromkeys(k for v in kept.values() for k in v):
        names = [n for n, v in kept.items() if what in v]
        out.append(f"Se conserva lo que se puso a mano ({what}) en {', '.join(f'«{n}»' for n in names[:5])}{f' y {len(names) - 5} más' if len(names) > 5 else ''}. Para que mande el diseño, escríbelo en su texto.")
    return out


def with_params(source: str, given: dict[str, float | str]) -> str:
    """Escribe medidas nuevas en el texto. Solo cambia su valor: el resto, comentarios incluidos, queda igual.
    Un número va en la unidad con la que está escrita la medida, que es la que dan forge.read y `params`."""
    program = syntax.parse(source)
    lines = {x.name: x for x in program.part.body if x.kind == "param"}
    if extra := [k for k in given if k not in lines]:
        raise A3DError("param_unknown", f"El diseño no tiene la medida {', '.join(extra)}.", status=422, hint=f"Tiene: {', '.join(lines) or 'ninguna'}.")
    for name in sorted(given, key=lambda k: -lines[k].span[0]):
        x, new = lines[name], given[name]
        a, b = x.span
        if isinstance(new, str):
            text = new if re.fullmatch(r"[^\W\d][\w.]*|-?\d+(\.\d+)?\s*[A-Za-z]\w*(/[A-Za-z]\w*)*", new) else syntax.show(syntax.Text(new))
        else:
            unit = x.value.unit if isinstance(x.value, syntax.Num) else x.value.a.unit if isinstance(x.value, syntax.Neg) and isinstance(x.value.a, syntax.Num) else None
            if unit is None and not isinstance(x.value, (syntax.Num, syntax.Neg)):
                raise A3DError("param_formula", f"«{name}» es una fórmula: {source[a:b]}.", status=422, hint="Cambia las medidas de las que depende, o su línea con edits.")
            text = f"{new:.10g}" + (f" {unit}" if unit else "")
        source = source[:a] + text + source[b:]
    return source


# --- Comandos ---------------------------------------------------------------------------------------

SOURCE = "El diseño: «forgedown 1» y una part \"Nombre\" { … }, o un assembly con varias piezas"


class LearnParams(Params):
    topic: str | None = Field(None, description="Una operación, forma o función (hole, box, row…). Vacío = todo en una página")


@command("forge.learn", "Aprender ForgeDown", examples=[{}, {"topic": "hole"}])
def learn(ctx: Context, p: LearnParams) -> dict[str, Any]:
    """El lenguaje ForgeDown en una página, o una operación con sus campos, caras y ejemplo. Léelo antes de tu primer diseño."""
    return {"text": topic(p.topic) if p.topic else overview()}


class CreateParams(Params):
    source: str = Field(min_length=10, max_length=syntax.MAX_SOURCE, description=SOURCE)
    preview: bool = Field(False, description="Solo calcula y dice cómo quedaría; no cambia nada")
    travels: bool = Field(True, description="false se salta clear y reach, lo lento de un conjunto, mientras ajustas. El último cambio, con true")


@command("forge.create", "Crear piezas con ForgeDown", kind="edit", examples=[{"source": 'forgedown 1\npart "Separador" {\n  material petg\n  param alto = 8 mm in 4..20 "Alto"\n  cuerpo = add cylinder d 12 mm h alto at [0, 0, 0]\n  paso = hole M5 on cuerpo.top\n}'}])
def create(ctx: Context, p: CreateParams) -> dict[str, Any]:
    """Pieza nueva desde un diseño en texto, con medidas que luego se cambian. Lee antes forge.learn. Queda suelta en el
    origen: colócala con parts.move y únela con joints. Varias que encajan entre sí van juntas en un `assembly` (tema
    assembly): sale una pieza por cada `piece`, ya colocadas y con sus juntas. Si alguna falla, salen las demás y `failed` da todos los errores: corrígelos con forge.edit, sin crearlo otra vez. Para formas orgánicas (mangos, figuras),
    tema sculpt: salen como malla."""
    used: dict[str, str] = {}
    r = _make(ctx, p.source, None, used=used, travels=p.travels, partial=True)
    if isinstance(r, engine.AssemblyResult):
        shapes = _shapes(ctx, r)
        if p.preview:
            return _brief({"name": r.name, "preview": True, **_whole(ctx, p.source, r, shapes)})
        mine, sid, made = assemblies.create(ctx, p.source, r, shapes, _dress)
        made |= ({"bought": used} if used else {}) | ({"routes": r.routes} if r.routes else {})
        _keep(ctx.doc, {**designs(ctx.doc), **mine}, {sid: made})
        ctx.session.selection.parts, ctx.session.selection.faces = list(mine), []
        ctx.label = f"Diseñar «{r.name}»"[:80]
        return _brief({"name": r.name, "preview": False, "parts": list(mine), "group": made["group"], **_whole(ctx, p.source, r, shapes, assemblies.members(mine, sid)), "joint_ids": made["joints"]})
    g = _store(ctx, r.body, r.name)
    out = {"name": r.name, "preview": p.preview, **_told(ctx, r, g)}
    if p.preview:
        return out
    pid = new_id("p")
    ctx.doc.geometries[g.id] = g
    ctx.doc.parts[pid] = Part(id=pid, name=r.name, geometry=g.id)
    said, _ = _dress(ctx, ctx.doc.parts[pid], r.name, r.settings)
    _keep(ctx.doc, {**designs(ctx.doc), pid: {"source": p.source, "geometry": g.id, "original": None, "said": said}})
    ctx.session.selection.parts, ctx.session.selection.faces = [pid], []
    ctx.label = f"Diseñar «{r.name}»"[:80]
    return {"part": pid, **out}


class PartParams(Params):
    part: str


@command("forge.adopt", "Seguir una pieza importada con ForgeDown", kind="edit", targets=lambda p: [p.part], examples=[{"part": "p_1a2b3c4d"}])
def adopt(ctx: Context, p: PartParams) -> dict[str, Any]:
    """Empieza un diseño a partir de la forma actual de una pieza STEP. Sus medidas originales no se recuperan: solo lo que
    se añada después será editable. No cambia la forma."""
    part = ctx.part(p.part)
    if p.part in designs(ctx.doc):
        raise A3DError("already_forged", f"«{part.name}» ya tiene su diseño.", status=409, hint="Léelo con forge.read y cámbialo con forge.edit.")
    g = ctx.geometry.meta(part.geometry)
    if g.source == "mesh":
        raise A3DError("step_only", f"«{part.name}» es una malla y ForgeDown necesita superficies exactas.", status=422, hint="Consigue el STEP. Para cambios sueltos en una malla vale shape.build.")
    source = f'forgedown 1\npart "{part.name.replace(chr(34), "")}" {{\n  base = import original\n}}\n'
    _keep(ctx.doc, {**designs(ctx.doc), p.part: {"source": source, "geometry": g.id, "original": g.id}})
    ctx.label = f"Seguir «{part.name}» con ForgeDown"[:80]
    return {"part": p.part, "source": source, "faces": len(g.faces)}


def _drifted(ctx: Context, mine: dict[str, Any]) -> list[str]:
    """Piezas de un conjunto que cambiaron de forma por otro lado."""
    all_ = designs(ctx.doc)
    return [ctx.doc.parts[pid].name for pid in assemblies.members(all_, mine["set"]).values() if ctx.doc.parts[pid].geometry != all_[pid]["geometry"]]


LONG = 20_000  # Letras: un texto más largo se lee por trozos
MANY = 40  # Piezas: con más, las respuestas cuentan solo las que importan


def _blocks(source: str) -> dict[str, tuple[syntax.Block, int, int]]:
    """Cada `piece` del texto, con dónde empieza y acaba. Las de un subconjunto se llaman `conjunto.pieza`."""
    program = syntax.parse(source)
    out = {}
    for prefix, whole in [("", program.assembly), *((f"{n}.", b) for n, b in program.subassemblies.items())]:
        for b in whole.pieces if whole else []:
            if b.text and (at := source.find(b.text)) >= 0:
                out[prefix + b.name] = b, at, at + len(b.text)
    return out


def _block(source: str, name: str) -> tuple[syntax.Block, int, int]:
    all_ = _blocks(source)
    if name not in all_:
        raise A3DError("piece_unknown", f"El diseño no tiene la pieza «{name}».{close(name, all_)}", status=422, hint=f"Tiene: {', '.join(list(all_)[:30])}{'…' if len(all_) > 30 else ''}.")
    return all_[name]


def _excerpt(source: str, name: str) -> dict[str, Any]:
    """El texto de una pieza, las medidas comunes y las líneas que la colocan o la unen."""
    block, a, b = _block(source, name)
    whole = syntax.parse(source).assembly
    lines, own = source.splitlines(), block.name
    shared = [lines[x.line - 1].strip() for x in whole.body if x.kind in ("param", "let", "must", "set")] if whole else []
    links = [lines[x.line - 1].strip() for x in whole.body if x.kind not in ("param", "let", "must", "set") and own in syntax.names([x.terms, x.value]) | {x.name}] if whole else []
    return {"source": source[a:b], "line": block.line, "common": shared, "links": links[:MANY]}


def _index(source: str) -> dict[str, Any]:
    return {"index": [f"{n} «{b.label}», líneas {b.line}-{b.line + b.text.count(chr(10))}" for n, (b, _, _) in _blocks(source).items()],
            "long": f"El texto entero son {len(source)} letras: pide `piece` para una pieza o `whole` para todo."}


def _brief(out: dict[str, Any], matter: set[str] | None = None) -> dict[str, Any]:
    """Con muchas piezas, la respuesta lleva solo las que cambian (`matter`) y sin repetir lo de siempre: contarlas todas llenaría la memoria de la IA."""
    pieces = out.get("pieces")
    if not isinstance(pieces, list) or len(pieces) <= MANY:
        return out
    some = [x for x in pieces if matter is None or x["piece"] in matter]
    out["pieces"] = [{k: v for k, v in x.items() if k != "steps"} for x in some[:MANY]]
    out["pieces_total"] = len(pieces)
    out["pieces_note"] = f"{'Las que cambian' if matter is not None else 'Las primeras'}, {len(out['pieces'])} de {len(pieces)}. Otra, con forge.read y `piece`."
    return out


class ReadParams(PartParams):
    piece: str | None = Field(None, description="Solo esa `piece` del texto y lo que la coloca o une")
    whole: bool = Field(False, description="Todo el texto aunque sea largo; si no, un diseño grande da su índice")
    faces: bool = Field(False, description="Da también el id de cada cara, para medir o anotar")


@command("forge.read", "Leer un diseño", blocking=True, targets=lambda p: [p.part], examples=[{"part": "p_1a2b3c4d"}])
def read(ctx: Context, p: ReadParams) -> dict[str, Any]:
    """El texto del diseño, sus medidas y las caras de cada paso. `in_sync` es falso si la pieza se retocó por otro lado.
    Si es de un conjunto, da también las demás piezas y sus uniones; clear y reach no se recorren al leer, solo al crear, editar o probar."""
    part, mine = _mine(ctx, p.part)
    if p.piece:
        return {"part": p.part, "piece": p.piece, **_excerpt(mine["source"], p.piece), "in_sync": not _drifted(ctx, mine) if mine.get("set") else part.geometry == mine["geometry"],
                "parts": [pid for name, pid in assemblies.members(designs(ctx.doc), mine["set"]).items() if name == p.piece or name.startswith(f"{p.piece}[")] if mine.get("set") else [p.part]}
    r, shapes = _read_set(ctx, mine)
    out: dict[str, Any] = {"part": p.part, "name": part.name, "source": mine["source"], "in_sync": part.geometry == mine["geometry"]}
    if isinstance(r, engine.AssemblyResult):
        # Las cifras y los pasos son los de esta pieza; las medidas y las reglas, las del conjunto.
        ids_of = assemblies.members(designs(ctx.doc), mine["set"])
        whole = assemblies.told(r, shapes, ids_of)
        if mine["piece"] not in shapes:  # No sale con el texto de ahora: se cuenta su última forma buena
            g = ctx.geometry.meta(mine["geometry"])
            one = engine.PieceOut(mine["piece"], part.name, engine.Body(None), None)
            whole["pieces"].append({"piece": one.name, "part": p.part, "size": [round(b - a, 3) for a, b in zip(g.bbox_min, g.bbox_max, strict=True)], "volume_mm3": round(g.volume, 2), "steps": []})
            out["last_good_shape"] = " ".join(x["error"] for x in unfinished.reasons(r, one.name))[:600]
        else:
            one = assemblies.piece_of(r, mine["piece"])
        body, me = one.body, next(x for x in whole["pieces"] if x["piece"] == one.name)
        me["steps"] = [dict(x) for x in me["steps"]]  # Abajo se les añaden caras, y el cálculo guardado no se toca
        rest = {k: v for k, v in whole.items() if k not in ("size", "volume_mm3", "pieces", "skipped")}
        out |= {"assembly": r.name, "piece": one.name, "size": me["size"], "volume_mm3": me["volume_mm3"], "steps": me["steps"], **rest,
                "pieces": [{k: v for k, v in x.items() if k != "steps"} for x in whole["pieces"]], **({"skipped": [*one.skipped, *r.skipped]} if one.skipped or r.skipped else {})}
        out["in_sync"] = not _drifted(ctx, mine)
        if not p.whole:
            _brief(out)
            if len(mine["source"]) > LONG:
                out |= _index(out.pop("source"))
    else:
        body = r.body
        out |= _told(ctx, r, ctx.geometry.meta(mine["geometry"]))
    for x in out["steps"]:
        x["faces"] = [n for n in body.labels(x["name"]) if not n.startswith(("[", "f_")) and n != "new"][:16]
    if p.faces and out["in_sync"] and body.shape is not None:
        ids = {f: m.id for f, m in zip(body.shape.faces(), ctx.geometry.meta(mine["geometry"]).faces, strict=False)}
        table: dict[str, list[str]] = {}
        for root in body.roots:
            for n in root.names:
                if "|f_" not in n:
                    table.setdefault(n.replace("|", "."), []).extend(ids[f] for f in root.faces if f in ids)
        out["face_ids"] = {k: list(dict.fromkeys(v)) for k, v in sorted(table.items()) if v}
    return out


class Change(Params):
    old: str = Field(min_length=1, description="Trozo exacto del texto, que salga una sola vez")
    new: str
    piece: str | None = Field(None, description="Busca solo dentro de esa `piece`")


def _edited(source: str, edits: list[Change]) -> str:
    for i, c in enumerate(edits, 1):
        a, z = _block(source, c.piece)[1:] if c.piece else (0, len(source))
        if (n := source.count(c.old, a, z)) != 1:
            raise A3DError("edit_not_found" if n == 0 else "edit_ambiguous", f"El cambio {i} {'no encuentra' if n == 0 else f'encuentra {n} veces'} «{c.old[:80]}».", status=422, hint="Copia el trozo exacto de forge.read, con más texto alrededor si se repite. No se ha cambiado nada.")
        source = source[:a] + source[a:z].replace(c.old, c.new) + source[z:]
    return source


class EditParams(PartParams):
    params: dict[str, float | str] | None = Field(None, description='Medidas nuevas en su unidad: {"ancho": 50}')
    edits: list[Change] | None = Field(None, max_length=60, description="Cambios en el texto")
    source: str | None = Field(None, max_length=syntax.MAX_SOURCE, description="El texto entero")
    refresh: bool = Field(False, description="Toma otra vez del proyecto la forma de las piezas compradas, por si su STEP cambió")
    preview: bool = Field(False, description="Solo calcula y dice cómo quedaría; no cambia nada")
    travels: bool = Field(True, description="false se salta clear y reach, lo lento de un conjunto, mientras ajustas. El último cambio, con true")
    drift: Literal["stop", "discard", "rebase"] = Field("stop", description="Si la pieza cambió por otro lado: parar, perder ese cambio o partir de la forma nueva")


@command("forge.edit", "Cambiar un diseño", kind="edit", targets=lambda p: [p.part], examples=[{"part": "p_1a2b3c4d", "params": {"ancho": 50}}, {"part": "p_1a2b3c4d", "edits": [{"old": "round 2 mm", "new": "round 3 mm"}]}])
def edit(ctx: Context, p: EditParams) -> dict[str, Any]:
    """Cambia medidas (`params`), líneas (`edits`) o todo el texto (`source`) y rehace la pieza en su sitio. Notas, juntas y estudios siguen a
    sus caras. En un conjunto vale cualquiera de sus piezas y se rehacen todas: las de `piece` nuevo se crean, las que se quitan del texto se borran y la que falla conserva su última forma buena."""
    from ..retouch import _set, record

    part, mine = _mine(ctx, p.part)
    if not (p.params or p.edits or p.source or p.refresh):
        raise A3DError("nothing_changes", "Di qué cambia: params, edits, source o refresh.", status=422)
    source, original = p.source or mine["source"], mine.get("original")
    drifted = _drifted(ctx, mine) if mine.get("set") else [part.name] if part.geometry != mine["geometry"] else []
    if drifted:
        if p.drift == "stop":
            raise A3DError("design_drifted", f"«{drifted[0]}» cambió por otro lado después de su último diseño.", status=409,
                           hint="drift=\"discard\" pierde ese cambio" + ("; drift=\"rebase\" parte de la forma nueva." if original else "."))
        if p.drift == "rebase":
            if not original:
                raise A3DError("not_imported", "Este diseño no parte de una pieza importada: no hay de dónde partir.", status=422, hint="Escribe ese cambio en el diseño y usa drift=\"discard\".")
            table = match_faces(ctx.geometry.meta(original), ctx.geometry.meta(part.geometry))
            used = set(re.findall(r"\bf_[0-9a-z]+", source))
            if lost := sorted(f for f in used if table.get(f) is None):
                raise A3DError("face_missing", f"En la forma nueva no se reconoce {', '.join(lost)}.", status=422, hint="Cambia esas caras en el texto por otras de la pieza nueva y repite.")
            source = re.sub(r"\bf_[0-9a-z]+", lambda m: str(table[m.group()]), source)
            original = part.geometry
    source = _edited(source, p.edits or [])
    if p.params:
        source = with_params(source, p.params)
    used: dict[str, str] = {}
    shifted = follow.unpack(sets(ctx.doc).get(mine.get("set", ""), {}))
    r = _make(ctx, source, original, bought=None if p.refresh else _bought(ctx, mine), used=used, travels=p.travels, shifted=shifted, partial=True)
    assemblies.same_kind(bool(mine.get("set")), isinstance(r, engine.AssemblyResult))
    if isinstance(r, engine.AssemblyResult):
        sid, shapes, all_ = mine["set"], _shapes(ctx, r), designs(ctx.doc)
        old = assemblies.members(all_, sid)
        differ = {x.name for x in r.pieces if x.name not in old or ctx.doc.parts[old[x.name]].geometry != shapes[x.name].id or all_[old[x.name]]["at"] != matrix_pose(x.matrix).model_dump(mode="json")}
        plan = {"name": r.name, "preview": p.preview, "added": [x.name for x in r.pieces if x.name not in old], "removed": [n for n in old if n not in shapes and not unfinished.held(n, r.lost)], "steps_reused": r.reused}
        if waiting := [n for n in old if n not in shapes and unfinished.held(n, r.lost)]:
            plan["kept_last_shape"] = waiting
        if p.preview:
            return _brief(plan | _whole(ctx, source, r, shapes, old), differ)
        fresh, kept, done = assemblies.edit(ctx, source, r, shapes, {k: v for k, v in all_.items() if v.get("set") == sid}, sid, sets(ctx.doc).get(sid, {}), _dress, _set)
        kept = {k: v for k, v in kept.items() if k not in ("bought", "routes")} | ({"bought": used} if used else {}) | ({"routes": r.routes} if r.routes else {})
        if p.drift != "stop":
            record.keep(ctx.doc, {k: v for k, v in record.notes(ctx.doc).items() if k not in fresh})
        _keep(ctx.doc, {**{k: v for k, v in all_.items() if v.get("set") != sid}, **fresh}, {sid: kept})
        ctx.label = (f"Cambiar {', '.join(p.params)} en «{r.name}»" if p.params and not (p.edits or p.source) else f"Cambiar el diseño de «{r.name}»")[:80]
        out = plan | _whole(ctx, source, r, shapes, assemblies.members(fresh, sid)) | {"joint_ids": kept["joints"]}
        out["warnings"] += done.pop("warnings") + _respected(done.pop("by_hand"))
        return _brief(out | done, differ)
    was, g = ctx.geometry.meta(part.geometry), _store(ctx, r.body, r.name)
    out = {"part": p.part, "name": r.name, "preview": p.preview, "volume_before_mm3": round(was.volume, 2), "steps_reused": r.reused, **_told(ctx, r, g)}
    if p.preview:
        return out
    if g.id != was.id:
        done = _set(ctx, p.part, was, g)
        if done["references_lost"]:
            out["warnings"].append("Alguna medida, nota o estudio apuntaba a una cara que ya no está.")
        if done["suspect_joints"]:
            out["suspect_joints"] = done["suspect_joints"]
            out["warnings"].append("Alguna junta ya no coincide con ningún agujero o eje de la pieza.")
    if p.drift != "stop":
        record.keep(ctx.doc, {k: v for k, v in record.notes(ctx.doc).items() if k != p.part})
    said, by_hand = _dress(ctx, ctx.doc.parts[p.part], r.name, r.settings, mine.get("said"))
    out["warnings"] += _respected({r.name: by_hand})
    _keep(ctx.doc, {**designs(ctx.doc), p.part: {"source": source, "geometry": g.id, "original": original, "said": said}})
    ctx.label = (f"Cambiar {', '.join(p.params)} en «{r.name}»" if p.params and not (p.edits or p.source) else f"Cambiar el diseño de «{r.name}»")[:80]
    return out


def _routes(ctx: Context, part: Part, mine: dict[str, Any], r: engine.Result | engine.AssemblyResult, source: str) -> list[dict[str, Any]]:
    one = r if isinstance(r, engine.Result) else assemblies.piece_of(r, mine["piece"])
    return reroute.told(source, mine.get("piece"), one.strands, one.steps, assemblies.members(designs(ctx.doc), mine["set"]) if mine.get("set") else {})


@command("forge.routes", "Ver el recorrido de una pieza larga", agent=False, blocking=True, targets=lambda p: [p.part])
def routes(ctx: Context, p: PartParams) -> dict[str, Any]:
    """Por dónde pasa cada pieza larga de un diseño (strand), con su perfil y sus medidas, para moverla en el visor. La IA lo lee en el texto, con forge.read."""
    part, mine = _mine(ctx, p.part)
    r = _read_set(ctx, mine)[0]
    if isinstance(r, engine.AssemblyResult) and mine["piece"] not in {x.name for x in r.pieces}:
        return {"routes": []}  # Con el texto de ahora no sale: no hay recorrido que mover
    return {"routes": _routes(ctx, part, mine, r, mine["source"])}


def _rerouted(ctx: Context, mine: dict[str, Any], change: reroute.RouteChange) -> dict[str, Any]:
    """El cambio de un recorrido, escrito como lo pide forge.edit."""
    r = _read_set(ctx, mine)[0]
    one = r if isinstance(r, engine.Result) else assemblies.piece_of(r, mine["piece"])

    def attach(pid: str, face: str, at: tuple[float, float, float] | None) -> str:
        other = designs(ctx.doc).get(pid)
        if other is None or not mine.get("set") or other.get("set") != mine["set"] or other["piece"] == mine["piece"]:
            raise A3DError("route_alone", "Para engancharla, la otra pieza tiene que estar en el mismo conjunto.", status=422, hint="Pídele a la IA que las junte en un conjunto.")
        ids = [f.id for f in ctx.geometry.meta(other["geometry"]).faces]
        assert isinstance(r, engine.AssemblyResult)
        if face not in ids:
            raise A3DError("face_missing", "Esa cara ya no está.", status=409)
        return reroute.label_of(assemblies.piece_of(r, other["piece"]).body, ids.index(face), other["piece"], at)

    return reroute.rewrite(mine["source"], mine.get("piece"), one.strands, change, getattr(one, "matrix", np.eye(4)), attach)


class GlimpseParams(PartParams):
    params: dict[str, float | str] = Field({}, description="Medidas que se prueban, en su unidad")
    route: reroute.RouteChange | None = Field(None, description="Cambio que se prueba en el recorrido de una pieza larga")


@command("forge.glimpse", "Ver una medida mientras se mueve", agent=False, blocking=True, targets=lambda p: [p.part])
def glimpse(ctx: Context, p: GlimpseParams) -> dict[str, Any]:
    """Cómo quedaría la pieza con otras medidas, con su malla (A3DM en base64) para dibujarla ya. No cambia nada ni guarda la forma.
    Con `route`, da también en `change` lo que hay que pasarle a forge.edit para guardarlo. La IA tiene lo mismo, en cifras, con forge.edit y preview."""
    part, mine = _mine(ctx, p.part)
    if _drifted(ctx, mine) if mine.get("set") else part.geometry != mine["geometry"]:
        raise A3DError("design_drifted", f"«{part.name}» cambió por otro lado después de su último diseño.", status=409, hint="Pide a la IA que lo ponga al día.")
    change = _rerouted(ctx, mine, p.route) if p.route else {}
    source = with_params(_edited(change.get("source") or mine["source"], [Change(**x) for x in change.get("edits", [])]), {**change.get("params", {}), **p.params})
    r = _make(ctx, source, mine.get("original"), quick=True, bought=_bought(ctx, mine), shifted=follow.unpack(sets(ctx.doc).get(mine.get("set", ""), {})),
              overlaps=p.route is None, partial=True)  # Al arrastrar un punto, si se cortan se mira al soltarlo: tarda más que la propia pieza
    if isinstance(r, engine.AssemblyResult) and unfinished.worse(r, sets(ctx.doc).get(mine.get("set") or "", {}).get("pending")):
        raise engine.refused(r)  # Al arrastrar, la medida que rompe algo que salía no vale
    body = r.body if isinstance(r, engine.Result) else assemblies.piece_of(r, mine["piece"]).body
    if body.mesh:
        mesh = meshbody.mesh_data(body)[0]
        size = [round(float(v), 2) for v in (mesh.positions.max(axis=0) - mesh.positions.min(axis=0))]
    else:
        mesh, size = ctx.geometry.glimpse(body.shape)
    return {"mesh": base64.b64encode(mesh.encode()).decode(), "size": size, "volume_mm3": round(body.volume, 2), "params": r.params, "checks": assemblies.rules(r), "skipped": r.skipped, "warnings": r.notes,
            **({"change": change, "routes": _routes(ctx, part, mine, r, source)} if p.route else {})}


class TryParams(Params):
    part: str | None = Field(None, description="Una pieza con diseño")
    source: str | None = Field(None, max_length=syntax.MAX_SOURCE, description="O un texto, sin crear la pieza")
    count: int = Field(20, ge=1, le=60, description="Combinaciones")
    skip: int = Field(0, ge=0, le=59, description="Sigue desde ahí, si no dio tiempo a todas")


@command("forge.try", "Probar los márgenes de un diseño", blocking=True, targets=lambda p: [p.part] if p.part else [], examples=[{"part": "p_1a2b3c4d"}])
def try_(ctx: Context, p: TryParams) -> dict[str, Any]:
    """Rehace el diseño con medidas mínimas, máximas y mezcladas, y dice cuáles fallan. Hazlo antes de darlo por bueno.
    `travels_checked` dice en cuántas se recorrió el movimiento (clear, reach). Si no da tiempo a todas, `note` dice cómo seguir."""
    if (p.part is None) == (p.source is None):
        raise A3DError("one_design", "Da `part` o `source`, uno de los dos.", status=422)
    mine = _mine(ctx, p.part)[1] if p.part else {"source": p.source}
    shelf = _bought(ctx, mine)
    first = _make(ctx, str(mine["source"]), mine.get("original"), bought=shelf, travels=False)
    late = bool(getattr(first, "skipped", None)) and isinstance(first, engine.AssemblyResult)
    free = [x for x in first.params if "min" in x or "options" in x]
    if not free:
        raise A3DError("no_ranges", "Ninguna medida tiene margen.", status=422, hint="Dales uno: param ancho = 40 mm in 20..80.")
    rng, whole = random.Random(7), {x["name"] for x in free if "min" in x and not x["unit"] and all(float(x[k]).is_integer() for k in ("value", "min", "max"))}
    cases: list[dict[str, Any]] = []
    for x in free:
        cases += [{x["name"]: v} for v in ((x["min"], x["max"]) if "min" in x else x["options"])]
    if "min" in free[0] or len(free) > 1:
        cases += [{x["name"]: x[k] for x in free if k in x} for k in ("min", "max")]
    rng.shuffle(cases)
    while len(cases) < p.count:
        cases.append({x["name"]: rng.choice(x["options"]) if "options" in x else rng.randint(int(x["min"]), int(x["max"])) if x["name"] in whole else round(rng.uniform(x["min"], x["max"]), 2) for x in free})
    cases = cases[: p.count]
    if late:
        cases.sort(key=lambda c: -len(c))  # Primero las que más cambian de golpe: ahí es donde una pieza alcanza a otra
    cases = cases[p.skip :]
    if not cases:
        raise A3DError("nothing_left", f"Con count = {p.count} no queda nada desde {p.skip}.", status=422, hint="Sube count o baja skip.")
    units = {x["name"]: x["unit"] for x in free}
    given = [{k: v if isinstance(v, str) or not units[k] else Q(v * syntax_unit(units[k])[0], syntax_unit(units[k])[1]) for k, v in case.items()} for case in cases]
    source, original = str(mine["source"]), mine.get("original")
    # Lo importado y lo comprado vive en este proceso: esos diseños se prueban aquí
    portable = original is None and not shelf and not re.search(r"\bimport\b", source)
    density = {k.lower(): m.density for m in ctx.doc.materials.values() for k in (m.name, m.id)}
    start, seen = time.monotonic(), {}
    trials = margins.each(
        given,
        lambda x: margins.verdict(lambda: _make(ctx, source, original, x, bought=shelf, travels=late), one_clash=late),
        lambda rest, cost: builders.errands("agent3d.plugins.forge.margins:trial", [(source, x, density, late) for x in rest], cost, each=margins.HEAVY) if portable else None,
    )
    for i, got in trials:
        seen[i] = got
        if time.monotonic() - start > margins.SECONDS:
            break
    trials.close()
    told = [(cases[i], seen[i]) for i in sorted(seen)]
    failed = [{"params": case, "error": got["error"], "hint": got["hint"]} for case, got in told if "error" in got]
    broken = [{"params": case, "rules": got["rules"]} for case, got in told if got.get("rules")]
    out: dict[str, Any] = {"tried": len(told), "built": len(told) - len(failed), "failed": failed[:8], "rules_broken": broken[:8], "ok": not failed and not broken}
    if late:
        out["travels_checked"] = out["built"]
    if len(told) < len(cases):
        later = p.skip + next(i for i in range(len(cases)) if i not in seen)
        out["note"] = f"Dio tiempo a {len(told)} de {len(cases)}. Para las que faltan, repite con skip = {later}."
    return out


class FixParams(Params):
    part: str | None = Field(None, description="Una pieza del diseño; vacío si solo hay uno")
    only: list[str] = Field([], description="Medidas que puede mover; vacío = todas las que tienen margen")
    apply: bool = Field(True, description="false = solo di el arreglo")
    minutes: float = Field(5, ge=0.5, le=60)


@command("forge.fix", "Reparar lo que no cumple", kind="control", job=True, targets=lambda p: [p.part] if p.part else [], examples=[{}, {"only": ["espesor"], "apply": False}])
def fix(ctx: Context, p: FixParams) -> dict[str, Any]:
    """Si fallan must, clear, reach o requisitos (checks), busca él solo el menor cambio de medidas con margen que los cumple sin estropear los demás,
    lo confirma y lo aplica en un paso que se deshace. Úsalo antes de tantear tú. `not_found` = no basta con medidas: cambia el diseño; `moves` dice qué hizo cada una."""
    from . import fixing

    with _copy(ctx, p, "reparar") as (lab, params, mine):
        if extra := [x for x in p.only if x not in {y["name"] for y in params if "min" in y or "options" in y}]:
            raise A3DError("param_unknown", f"Sin margen o no existe: {', '.join(extra)}.", status=422, hint="Dale uno: param ancho = 40 mm in 20..80.")
        out = fixing.repair(lab, params, p.only)
    status = out["status"]
    said = {"nothing": "Todo lo que se pudo medir ya cumple.", "no_rules": "No hay nada que cumplir: escribe must en el diseño o requisitos con checks.add.", "no_ranges": "Ninguna medida tiene margen: dales uno (in a..b).",
            "broken": "El diseño no se puede hacer ni como está.", "not_found": "Ninguna medida con margen lo arregla: hay que cambiar el diseño, o ampliar los márgenes."}
    if status != "fixed":
        return {**out, "applied": False, "note": "Se acabó el tiempo: dale más minutos o di qué medidas mover." if out.get("out_of_time") else said[status], "draft": True}
    return _finish(ctx, p, mine, params, out, {"params": out["params"]})


def rules(ctx: Context) -> list[dict[str, Any]]:
    """Lo que piden los propios diseños (must, clear y reach), con todo su recorrido y lo movido a mano donde está. `ok` es None si ese diseño no se pudo mirar."""
    out: list[dict[str, Any]] = []
    broken = unfinished.pending(ctx.doc)
    for pid, mine in {v.get("set") or k: (k, v) for k, v in designs(ctx.doc).items()}.values():
        kept = sets(ctx.doc).get(mine.get("set") or "", {})
        row = {"part": pid, "name": ctx.doc.groups[g].name if (g := kept.get("group")) in ctx.doc.groups else ctx.doc.parts[pid].name}
        if _drifted(ctx, mine) if kept else ctx.doc.parts[pid].geometry != mine["geometry"]:
            out.append({**row, "ok": None, "text": "Cambió por otro lado: las reglas de su diseño ya no hablan de esta forma."})
            continue
        try:
            made = _make(ctx, mine["source"], mine.get("original"), bought=_bought(ctx, mine), shifted=follow.unpack(kept), overlaps=False, partial=True)
        except A3DError as exc:
            out.append({**row, "ok": None, "text": f"No se pudo rehacer desde su diseño: {exc.message}"})
            continue
        if getattr(made, "failed", None) and mine.get("set") not in broken:
            out.append({**row, "ok": None, "text": "Al rehacerlo desde su diseño falta algo: no se pudieron mirar todas sus reglas."})
        for c in margins.rules(made):
            said, got = f"{c['why']} ({c['rule']})" if c.get("why") else c["rule"], c.get("value")
            out.append({**row, "ok": bool(c["ok"]), "text": f"{said}." if c["ok"] else f"No se cumple: {said}{'' if got in (None, 'True', 'False') else f'; da {got}'}."})
    return out


@contextmanager
def _copy(ctx: Context, p: FixParams | LightenParams, name: str) -> Iterator[tuple[Any, list[dict[str, Any]], dict[str, Any]]]:
    """Abre una copia del proyecto en otro proceso, con el diseño que toca. Deja en `p.part` cuál es."""
    from ..team.bench import ready
    from . import fixing

    all_ = designs(ctx.doc)
    if p.part is None:
        first = {v.get("set") or k: k for k, v in all_.items()}
        if len(first) != 1:
            raise A3DError("which_design", "Di qué diseño: hay varios." if first else "No hay ningún diseño en ForgeDown.", status=422, hint=f"Da una pieza de cada uno: {', '.join(list(first.values())[:8])}." if first else "Usa forge.create o forge.adopt.")
        p.part = next(iter(first.values()))
    part, mine = _mine(ctx, p.part)
    if _drifted(ctx, mine) if mine.get("set") else part.geometry != mine["geometry"]:
        raise A3DError("design_drifted", f"«{part.name}» cambió por otro lado después de su último diseño.", status=409, hint="Ponlo al día con forge.edit y drift.")
    bench, start, sound = ready(ctx.app).take(name), time.monotonic(), False

    def tick(text: str) -> None:
        ctx.job.check()
        ctx.job.progress(min((time.monotonic() - start) / (p.minutes * 60), 0.97), text)

    tick("Preparando una copia")
    params = _make(ctx, mine["source"], mine.get("original"), quick=True, bought=_bought(ctx, mine), travels=False).params
    try:
        bench.load()
        lab = fixing.Lab(lambda name, **k: bench.ask(name, k, ctx.job.check), p.part, time.monotonic() + p.minutes * 60, tick)
        lab.fetch = bench.fetch
        yield lab, params, mine
        sound = True
    finally:
        if sound:
            ready(ctx.app).give(bench)
        else:
            bench.close()  # Puede quedarle un trabajo a medias


def _finish(ctx: Context, p: FixParams | LightenParams, mine: dict[str, Any], params: list[dict[str, Any]], out: dict[str, Any], change: dict[str, Any]) -> dict[str, Any]:
    """Cuenta qué cambia y, si se pidió, lo aplica en un solo paso, siempre que el diseño siga siendo el mismo."""
    was = {x["name"]: x for x in params}
    out["changed"] = [{"name": k, "label": was[k]["label"], "from": was[k]["value"], "to": v, "unit": was[k].get("unit", "")} for k, v in out["params"].items()]
    out |= {"applied": False, "draft": True, "note": "Comprobado en una copia con el cálculo completo. Es una estimación, no una prueba."}
    if p.apply:
        ctx.job.progress(0.98, "Aplicando")
        with ctx.app.bus.lock:
            if designs(ctx.app.project.document).get(p.part or "", {}).get("source") != mine["source"]:
                raise A3DError("design_changed", "El diseño cambió mientras se buscaba.", status=409, hint="Repítelo.", details=change)
            done = ctx.app.bus.execute("forge.edit", {"part": p.part, **{k: v for k, v in change.items() if v}, "travels": False}, actor=ctx.actor)
        if not done.ok:
            raise A3DError("fix_not_applied", f"El cambio no se pudo aplicar: {(done.error or {}).get('message', '')}", status=409, details=change)
        out["applied"] = True
        out["next"] = "Repite aquí checks.run y, si hay requisito de resistencia, fea.solve: lo medido en la copia no se guarda."
    return out


class LightenParams(FixParams):
    only: list[str] = Field([], description="Medidas a adelgazar; vacío = los grosores")
    holes: bool = Field(True, description="false = solo grosores")
    rib: float = Field(4, ge=1, le=50, description="mm mínimos entre huecos")
    style: Literal["organic", "round"] = Field("organic", description="Curvas suaves o agujeros redondos")
    closed: bool = Field(False, description="Huecos ciegos")
    ribs: float = Field(0, ge=0, le=60, description="mm que pueden sobresalir los nervios")
    minutes: float = Field(8, ge=0.5, le=60)


@command("forge.lighten", "Aligerar una pieza", kind="control", job=True, targets=lambda p: [p.part] if p.part else [], examples=[{}, {"rib": 5, "apply": False}])
def lighten_(ctx: Context, p: LightenParams) -> dict[str, Any]:
    """Quita material donde casi no trabaja mientras cumpla los requisitos y no pandee: huecos y grosores. Hace falta un requisito de resistencia (checks).
    No toca las caras con carga o sujeción."""
    from ..fea import results
    from ..fea.study import studies
    from . import lighten

    with _copy(ctx, p, "aligerar") as (lab, params, mine):
        every = studies(ctx.doc)
        ours = {k: s for k, s in every.items() if s.part in ([p.part] if not mine.get("set") else assemblies.members(designs(ctx.doc), mine["set"]).values())}
        ruled = {c["rule"]["study"] for c in lab.ask("checks.list")["checks"] if c["rule"]["kind"] == "strength" and c["rule"]["study"] in ours}
        parts = {ours[k].part for k in ruled}
        if len(parts) > 1 and p.part not in parts:
            raise A3DError("which_part", "Hay estudios de varias piezas: di cuál se aligera.", status=422, hint=f"Una de {', '.join(sorted(parts))}.")
        pid = p.part if p.part in parts else next(iter(parts), p.part)
        piece, geo = designs(ctx.doc)[pid].get("piece"), ctx.geometry.meta(ctx.doc.parts[pid].geometry)
        if piece and (own := _blocks(mine["source"]).get(piece.split("[")[0])) and (of := own[0].mirror):
            raise A3DError("mirrored_piece", f"«{piece}» es un espejo de «{of[0]}» y no tiene pasos propios.", status=422, hint=f"Aligera «{of[0]}» con su estudio y este lado la seguirá.")
        blocked = {f.split(":")[-1] for s in every.values() if s.part == pid or pid in s.joined for x in (*s.fixtures, *s.loads) for f in x.faces}

        def field_of(study: str) -> Any:
            rid = next(x["result"] for x in lab.ask("fea.list_results") if x["study"] == study and not x["stale"])
            return results.decode(lab.fetch(f"/api/x/fea/results/{rid}"))

        out = lighten.reduce(lab, params, p.only, mine["source"], piece, geo, ctx.geometry.mesh(geo.id, "fine"), blocked, p.rib,
                             p.holes and geo.source == "brep" and not (piece and ("." in piece or "[" in piece)), lambda k: k in ruled and ours[k].part == pid, field_of,
                             p.style, p.closed, min(p.ribs, 6 * p.rib))
    said = {"no_strength": "Falta saber qué aguanta: crea un estudio de resistencia de la pieza y un requisito con checks.add.", "failing": "Ahora mismo no cumple: arréglalo antes con forge.fix.",
            "unknown": "No se pudo calcular su resistencia.", "broken": "El diseño no se puede hacer ni como está.", "out_of_time": "Se acabó el tiempo: dale más minutos.",
            "not_found": "No se puede quitar nada sin dejar de cumplir, o no hay dónde: prueba un `rib` menor o da margen a sus grosores."}
    if out["status"] != "lighter":
        return {**out, "applied": False, "note": "Todo lo probado se doblaba de lado con la carga: hazla más gruesa o con más nervio." if out.get("buckles") else said[out["status"]], "draft": True}
    source = out.pop("source")
    return _finish(ctx, p, mine, params, out, {"params": out["params"], **({"source": source} if out["lines"] else {})})


def syntax_unit(unit: str) -> Any:
    from .units import parse
    return parse(unit)
