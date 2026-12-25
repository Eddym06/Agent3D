"""Retoques sobre piezas STEP: agujeros, bordes, caras y cortes, sin volver al CAD. El archivo original no se toca."""

from __future__ import annotations

import io
import re
from typing import Any, Literal

import numpy as np
from build123d import Compound, Location, Plane, Shape, Solid, chamfer, export_step
from pydantic import Field

from ...core.bus import Context, Params, command
from ...core.errors import A3DError, NotFound
from ...core.models import Document, Geometry, Joint, Part, Vec3
from ...core.project import new_id
from ..importer.revise import OFF_AXIS, _coaxial, _remap, match_faces
from ..making.plan import mm
from ..measure.edges import edges
from ..motion.kinematics import matrix_pose, pose_matrix
from . import build, record, solid
from . import recipe as lang

# Paso holgado medio (ISO 273). Alojamiento para cabeza Allen y avellanado a 90°, según las medidas habituales de cada métrica.
SCREWS = {"M2": (2.4, 4.3, 2.4), "M2.5": (2.9, 5.0, 2.9), "M3": (3.4, 6.5, 3.4), "M4": (4.5, 8.0, 4.4), "M5": (5.5, 10.0, 5.4), "M6": (6.6, 11.0, 6.4), "M8": (9.0, 15.0, 8.6), "M10": (11.0, 18.0, 10.6), "M12": (13.5, 20.0, 12.6)}
NOTE = "Cambia la pieza solo en Agent3D: el archivo del CAD sigue igual. Pásale esta lista a quien lleve el diseño, o el próximo STEP vendrá sin los cambios."


class Base(Params):
    part: str
    equal: bool = Field(False, description="Hacer lo mismo en las piezas idénticas")
    preview: bool = Field(False, description="Solo calcula y dice cómo quedaría; no cambia nada")


def _open(ctx: Context, pid: str) -> tuple[Part, Geometry, Shape]:
    part = ctx.part(pid)
    return part, ctx.geometry.meta(part.geometry), ctx.geometry.shape(part.geometry)


def _index(g: Geometry, part: Part, fid: str) -> int:
    i = next((k for k, f in enumerate(g.faces) if f.id == fid), None)
    if i is None:
        raise A3DError("face_not_found", f"«{part.name}» no tiene la cara {fid}.", status=404, hint="Los ids cambian al retocar la pieza. Míralos en shape.holes o measure.entities.")
    return i


def _in(part: Part, p: Any) -> np.ndarray:
    """Del mundo a los ejes de la pieza."""
    return (np.linalg.inv(pose_matrix(part.pose)) @ np.array([*map(float, p), 1.0]))[:3]


def _way(part: Part, v: Any) -> np.ndarray:
    return pose_matrix(part.pose)[:3, :3].T @ np.asarray(v, float)


def _world(part: Part, p: Any) -> list[float]:
    return [round(float(x), 4) + 0.0 for x in (pose_matrix(part.pose) @ np.array([*map(float, p), 1.0]))[:3]]


def _turned(part: Part, v: Any) -> list[float]:
    return [round(float(x), 4) + 0.0 for x in pose_matrix(part.pose)[:3, :3] @ np.asarray(v, float)]


def _size(g: Geometry) -> list[float]:
    return [round(b - a, 3) for a, b in zip(g.bbox_min, g.bbox_max, strict=True)]


def _set(ctx: Context, pid: str, was: Geometry, new: Geometry) -> dict[str, Any]:
    """Pone la forma nueva y hace que lo que apuntaba a sus caras las siga."""
    doc, part = ctx.doc, ctx.doc.parts[pid]
    table = {pid: match_faces(was, new)}
    lost: set[tuple[str, str]] = set()
    doc.geometries[new.id] = new
    part.geometry = new.id
    doc.ext = {k: v if k in ("importer", "retouch", "forge") else _remap(v, None, table, lost, set()) for k, v in doc.ext.items()}
    for a in doc.annotations.values():
        if a.anchor.part == pid and a.anchor.face in table[pid]:
            a.anchor.face = table[pid][a.anchor.face]
    kept = []
    for f in ctx.session.selection.faces:
        if f.part == pid and f.face in table[pid]:
            if (to := table[pid][f.face]) is None:
                continue
            f.face = to
        kept.append(f)
    ctx.session.selection.faces = kept
    home, loose = pose_matrix(part.home), []
    for j in doc.joints.values():
        if j.type != "fixed" and pid in (j.parent, j.child):
            origin, axis = np.array(j.origin), np.array(j.axis)
            before, now = _coaxial(was, home, origin, axis), _coaxial(new, home, origin, axis)
            if before is not None and before <= OFF_AXIS and (now is None or now > OFF_AXIS):
                loose.append({"joint": j.id, "name": j.name})
    return {"references_lost": len(lost), "suspect_joints": loose}


def _fresh(a: Geometry, b: Geometry) -> list[str]:
    """Caras de `b` que no están sobre ninguna superficie de `a`: lo nuevo, sin contar las que solo cambiaron de contorno."""
    def same(f: Any, h: Any) -> bool:
        if f.kind != h.kind:
            return False
        gap = np.subtract(f.center, h.center)
        if f.kind == "plane" and f.normal and h.normal:
            return float(np.dot(f.normal, h.normal)) > 1 - 1e-6 and abs(float(gap @ np.array(h.normal))) < 2e-3
        if f.axis and h.axis and f.axis_origin and h.axis_origin:
            off = np.cross(np.subtract(f.axis_origin, h.axis_origin), h.axis)
            return abs(float(np.dot(f.axis, h.axis))) > 1 - 1e-6 and float(np.linalg.norm(off)) < 2e-3 and abs((f.radius or 0) - (h.radius or 0)) < 1e-4
        return float(np.linalg.norm(gap)) < 2e-3 and abs(f.area - h.area) < 1e-2
    return [h.id for h in b.faces if not any(same(f, h) for f in a.faces)][:200]


def _finish(ctx: Context, p: Base, shape: Shape | Geometry, op: str, text: str, params: dict[str, Any], warnings: list[str] | None = None, split: bool = False, **more: Any) -> dict[str, Any]:
    part = ctx.part(p.part)
    was = ctx.geometry.meta(part.geometry)
    if split or (not isinstance(shape, Geometry) and len(shape.solids()) > len(ctx.geometry.shape(was.id).solids())):
        raise A3DError("broken_apart", "Con ese cambio la pieza se partiría en trozos sueltos.", status=422, hint="Para partirla a propósito usa shape.split.")
    new = shape if isinstance(shape, Geometry) else ctx.geometry.add(shape, was.name)
    if new.id == was.id:
        raise A3DError("nothing_changes", "Ese cambio no altera la pieza.", status=422)
    warnings = list(warnings or [])
    if part.supply == "buy":
        warnings.append("La pieza está marcada como comprada: habría que modificarla a mano al recibirla.")
    twins = [x.id for x in ctx.doc.parts.values() if x.geometry == was.id and x.id != p.part]
    faces = {"new_faces": _fresh(was, new), "gone_faces": _fresh(new, was)}
    out: dict[str, Any] = {"part": p.part, "name": part.name, "change": text, "volume_before_mm3": round(was.volume, 2), "volume_after_mm3": round(new.volume, 2), "size_before": _size(was), "size_after": _size(new),
                           "geometry_before": was.id, "geometry_after": new.id, "preview": p.preview, **faces, **more}
    if not p.preview:
        lost = 0
        checks: list[dict[str, Any]] = []
        for pid in [p.part, *(twins if p.equal else [])]:
            done = _set(ctx, pid, was, new)
            record.write(ctx.doc, pid, was, new, {"op": op, "text": text, "params": params, **faces})
            lost += done["references_lost"]
            checks += done["suspect_joints"]
        ctx.label = text[:80]
        if checks:
            out["suspect_joints"] = checks
            warnings.append("Alguna junta ya no coincide con ningún agujero o eje de la pieza.")
        if lost:
            warnings.append("Alguna medida, nota o estudio apuntaba a una cara que ya no está.")
        if p.part not in ctx.session.selection.parts and all(f.part != p.part for f in ctx.session.selection.faces):
            ctx.session.selection.parts, ctx.session.selection.faces = [p.part], []  # Para que se vea qué cambió.
        out["parts_changed"] = 1 + (len(twins) if p.equal else 0)
    if twins and not p.equal:
        out["equal_parts"] = twins
        warnings.append(f"Hay {len(twins)} {'pieza idéntica' if len(twins) == 1 else 'piezas idénticas'} que no cambia{'' if len(twins) == 1 else 'n'}. Con `equal` se hace en todas.")
    return out | {"warnings": warnings}


# --- Agujeros ---------------------------------------------------------------------------------------


class PartParams(Params):
    part: str


@command("shape.holes", "Ver los agujeros", targets=lambda p: [p.part], examples=[{"part": "p_1a2b3c4d"}])
def holes(ctx: Context, p: PartParams) -> dict[str, Any]:
    """Agujeros redondos de una pieza STEP, con sus tramos (un tornillo con la cabeza alojada tiene dos). `face` sirve para shape.edit_hole. `start` y `end` son sus bocas y
    `axis` su dirección, en el mundo (mm). `through` = atraviesa. Los redondeos y las ranuras no salen. `threaded` = con la
    rosca tallada; su diámetro es el interior."""
    part, g, shape = _open(ctx, p.part)
    rows = []
    found, seen = solid.holes(shape, g), set()
    for h in found:
        if id(h) in seen:
            continue
        if len(coil := solid.turns(found, h)) > 1:
            seen |= {id(x) for x in coil}
            a, b, wide = coil[0].a, coil[-1].b, round(2 * h.parts[0].ra, 4)
            rows.append({"face": g.faces[h.parts[0].faces[0]].id, "diameter": wide, "depth": round(b - a, 4), "threaded": True, "through": coil[0].open[0] and coil[-1].open[1], "steps": [], "start": _world(part, h.at(a)), "end": _world(part, h.at(b)), "axis": _turned(part, h.axis)})
            continue
        steps = [{"face": g.faces[s.faces[0]].id, "diameter": round(2 * s.ra, 4), "depth": round(s.b - s.a, 4)} if s.cylinder else
                 {"face": g.faces[s.faces[0]].id, "cone": [round(2 * s.ra, 4), round(2 * s.rb, 4)], "depth": round(s.b - s.a, 4)} for s in h.parts]
        main = min((s for s in steps if "diameter" in s), key=lambda s: s["diameter"])
        rows.append({"face": main["face"], "diameter": main["diameter"], "depth": round(h.b - h.a, 4), "through": all(h.open), "steps": steps, "start": _world(part, h.at(h.a)), "end": _world(part, h.at(h.b)), "axis": _turned(part, h.axis)})
    return {"part": p.part, "name": part.name, "holes": sorted(rows, key=lambda r: r["diameter"])}


class HoleParams(Base):
    face: str | None = Field(None, description="Pared del agujero, de shape.holes. Puede faltar si la pieza solo tiene uno")
    diameter: float | None = Field(None, gt=0, le=2000, description="Diámetro nuevo de ese tramo, mm")
    move: Vec3 | None = Field(None, description="Desplazamiento del agujero entero, mm, en el mundo")
    fill: bool = Field(False, description="Taparlo")


def _only_hole(part: Part, g: Geometry, shape: Shape, sizing: bool) -> int:
    """La pared del único agujero de la pieza. Si hay duda, dice cuáles hay para no tener que volver a preguntar."""
    found = solid.holes(shape, g)
    if not found:
        raise A3DError("no_holes", f"«{part.name}» no tiene agujeros redondos.", status=422, hint="¿Es esta la pieza? Mira las demás con shape.holes o pregunta.")
    walls = [(s, 2 * s.ra) for h in found for s in h.parts if s.cylinder]
    if len(found) > 1 or (sizing and len(walls) > 1):
        raise A3DError("which_hole", f"«{part.name}» tiene {len(found)} agujeros." if len(found) > 1 else "El agujero tiene varios tramos de distinto diámetro.", status=422,
                       hint="Repite con la `face` del que quieras cambiar.", details={"holes": [{"face": g.faces[s.faces[0]].id, "diameter": round(d, 4)} for s, d in walls]})
    return int(walls[0][0].faces[0])


@command("shape.edit_hole", "Cambiar un agujero", kind="edit", targets=lambda p: [p.part], examples=[
    {"part": "p_1a2b3c4d", "face": "f_9c8b7a6d", "diameter": 5.2}, {"part": "p_1a2b3c4d", "diameter": 5.2}, {"part": "p_1a2b3c4d", "face": "f_9c8b7a6d", "move": [2, 0, 0]}, {"part": "p_1a2b3c4d", "face": "f_9c8b7a6d", "fill": True}])
def edit_hole(ctx: Context, p: HoleParams) -> dict[str, Any]:
    """Agranda, achica, mueve o tapa un agujero redondo de una pieza STEP. Di solo una cosa: `diameter`, `move` o `fill`. Mover y tapar afectan al agujero entero, con su
    avellanado; el diámetro, solo a ese tramo. Se deshace. Los ids de las caras cambian: vuelve a pedirlos antes del siguiente retoque. Después comprueba lo que motivó el cambio
    (choques, ajuste, paredes finas). `inside` < 1 = parte del agujero movido cae fuera de la pieza."""
    if sum((p.diameter is not None, p.move is not None, p.fill)) != 1:
        raise A3DError("one_change", "Elige una sola cosa: diámetro, mover o tapar.", status=422)
    part, g, shape = _open(ctx, p.part)
    i = _index(g, part, p.face) if p.face else _only_hole(part, g, shape, p.diameter is not None)
    place = record.spot(g, i)
    if p.diameter is not None:
        out, old = solid.resize_hole(shape, g, i, p.diameter)
        return _finish(ctx, p, out, "hole.size", f"Agujero de Ø{mm(old)} a Ø{mm(p.diameter)} mm en «{part.name}»", {"spot": place, "diameter": p.diameter}, face=_same(ctx, g, out, place, p.diameter / 2))
    h = solid.hole_of(shape, g, i)
    wide = mm(2 * min(s.ra for s in h.parts))
    if p.fill:
        return _finish(ctx, p, solid.fill_hole(shape, h), "hole.fill", f"Agujero de Ø{wide} mm tapado en «{part.name}»", {"spot": place})
    by = _way(part, p.move)
    out, share = solid.move_hole(shape, h, by)
    warn = [f"El {100 * (1 - share):.0f} % del agujero queda fuera de la pieza."] if share < 0.995 else []
    return _finish(ctx, p, out, "hole.move", f"Agujero de Ø{wide} mm movido {mm(float(np.linalg.norm(by)))} mm en «{part.name}»", {"spot": place, "move": by.round(6).tolist()}, warn, inside=round(share, 3),
                   face=_same(ctx, g, out, {**place, "center": (np.array(place["center"]) + by).tolist(), "origin": (np.array(place["origin"]) + by).tolist()}, place["radius"]))


def _same(ctx: Context, g: Geometry, shape: Shape, place: dict[str, Any], radius: float | None) -> str | None:
    """El id nuevo de la cara que se acaba de cambiar, para encadenar retoques."""
    new = ctx.geometry.add(shape, g.name)
    if radius and place["radius"]:
        place = {**place, "area": place["area"] * radius / place["radius"], "radius": radius}
    i = record.find(new, place)
    return None if i is None else new.faces[i].id


class AddHoleParams(Base):
    at: Vec3 = Field(description="Punto de la superficie donde empieza, mm, en el mundo")
    face: str | None = Field(None, description="Cara plana donde empieza: el agujero entra recto y el punto se ajusta a ella")
    direction: Vec3 | None = Field(None, description="Hacia dónde entra, en el mundo. Hace falta si no das `face`")
    diameter: float | None = Field(None, gt=0, le=2000, description="mm. No hace falta con `screw`")
    screw: Literal["M2", "M2.5", "M3", "M4", "M5", "M6", "M8", "M10", "M12"] | None = Field(None, description="Paso holgado para ese tornillo")
    head: Literal["none", "counterbore", "countersink"] = Field("none", description="Alojar la cabeza: counterbore = Allen cilíndrica, countersink = avellanada a 90°")
    head_diameter: float | None = Field(None, gt=0, le=2000, description="mm. Vacío = el habitual de ese tornillo")
    head_depth: float | None = Field(None, gt=0, le=2000, description="mm, solo counterbore")
    depth: float | None = Field(None, gt=0, le=5000, description="mm. Vacío = atraviesa la primera pared")


@command("shape.add_hole", "Añadir un agujero", kind="edit", targets=lambda p: [p.part], examples=[
    {"part": "p_1a2b3c4d", "face": "f_9c8b7a6d", "at": [10, 0, 20], "screw": "M3", "head": "counterbore"}, {"part": "p_1a2b3c4d", "at": [10, 0, 20], "direction": [0, 0, -1], "diameter": 5, "depth": 12}])
def add_hole(ctx: Context, p: AddHoleParams) -> dict[str, Any]:
    """Taladra una pieza STEP, para un tornillo (`screw`) o de un diámetro dado. Sin `depth` atraviesa la primera pared que encuentra, no las de detrás. No hace roscas. En plástico
    impreso los agujeros salen algo más estrechos: si importa el ajuste, mira fits.suggest."""
    part, g, shape = _open(ctx, p.part)
    if (p.diameter is None) == (p.screw is None):
        raise A3DError("one_size", "Da un diámetro o un tornillo, uno de los dos.", status=422)
    at = _in(part, p.at)
    if p.face:
        f = g.faces[_index(g, part, p.face)]
        if f.kind != "plane" or f.normal is None:
            raise A3DError("not_flat", "Esa cara no es plana.", status=422, hint="Da `at` y `direction` en lugar de `face`.")
        n = np.array(f.normal)
        into = -n
        at = at - n * float((at - np.array(f.center)) @ n)
    elif p.direction:
        into = solid._u(_way(part, p.direction))
    else:
        raise A3DError("no_direction", "Falta la cara o la dirección del agujero.", status=422)
    size, seat = p.diameter or SCREWS[p.screw or "M3"][0], None
    if p.head != "none":
        known = SCREWS.get(p.screw or "")
        wide = p.head_diameter or (known and (known[1] if p.head == "counterbore" else round(2.24 * float((p.screw or "M3")[1:]) + known[0] - float((p.screw or "M3")[1:]), 2)))
        deep = 90.0 if p.head == "countersink" else p.head_depth or (known and known[2])
        if not wide or not deep:
            raise A3DError("head_size", "Sin `screw` hay que dar las medidas de la cabeza.", status=422, hint="Usa head_diameter y, en counterbore, head_depth.")
        seat = (p.head, wide, deep)
    return _add(ctx, p, shape, part, at, into, size, p.depth, seat, p.screw)


def _add(ctx: Context, p: Base, shape: Shape, part: Part, at: np.ndarray, into: np.ndarray, size: float, depth: float | None, seat: Any, screw: str | None) -> dict[str, Any]:
    out, deep, through = solid.add_hole(shape, at, into, size, depth, tuple(seat) if seat else None)
    text = f"Agujero nuevo de Ø{mm(size)} mm" + (f" para {screw}" if screw else "") + ("" if not seat else " con alojamiento" if seat[0] == "counterbore" else " avellanado") + ("" if through else f", {mm(deep)} mm de hondo") + f" en «{part.name}»"
    return _finish(ctx, p, out, "hole.add", text, {"at": at.round(6).tolist(), "into": into.round(9).tolist(), "diameter": size, "depth": depth, "seat": list(seat) if seat else None, "screw": screw},
                   diameter=size, depth=round(deep, 3), through=through, head=None if not seat else {"kind": seat[0], "diameter": seat[1], **({"depth": seat[2]} if seat[0] == "counterbore" else {"angle": seat[2]})})


# --- Bordes y caras ---------------------------------------------------------------------------------


class EdgeParams(Base):
    size: float = Field(gt=0, le=1000, description="Radio o lado del chaflán, mm")
    chamfer: bool = Field(False, description="Chaflán en vez de redondeo")
    edges: list[str] = Field([], max_length=400, description="Aristas, de measure.entities")
    faces: list[str] = Field([], max_length=50, description="Una cara = su contorno exterior, sin las bocas de los agujeros. Dos o más = solo las aristas que comparten")
    all: bool = Field(False, description="Todas las aristas de la pieza")


@command("shape.round_edges", "Redondear o achaflanar", kind="edit", targets=lambda p: [p.part], examples=[{"part": "p_1a2b3c4d", "faces": ["f_9c8b7a6d"], "size": 2}, {"part": "p_1a2b3c4d", "edges": ["e_5e4f3a2b"], "size": 1, "chamfer": True}])
def round_edges(ctx: Context, p: EdgeParams) -> dict[str, Any]:
    """Redondea o achaflana aristas de una pieza STEP. En un rincón interior añade material: es lo que necesita una fresa, y reduce la tensión. Sigue solo por
    las aristas tangentes a las elegidas. Si no cabe, el error dice en `largest` el mayor que sale y en `limited_by` qué aristas lo impiden."""
    part, g, shape = _open(ctx, p.part)
    table = edges(ctx.geometry, part.geometry)
    if p.all and (p.edges or p.faces):
        raise A3DError("one_choice", "Da `all`, `edges` o `faces`, no varios.", status=422)
    if p.all:
        chosen = list(table.values())
    elif p.edges:
        if missing := [e for e in p.edges if e not in table]:
            raise NotFound("edge", missing[0], list(table)[:20])
        chosen = [table[e] for e in dict.fromkeys(p.edges)]
    elif p.faces:
        faces = shape.faces()
        picked = [faces[_index(g, part, f)] for f in dict.fromkeys(p.faces)]
        sides = [[e.wrapped for e in (f.outer_wire() if len(picked) == 1 else f).edges()] for f in picked]
        count = [sum(any(e.shape.IsSame(x) for x in side) for side in sides) for e in table.values()]
        chosen = [e for e, n in zip(table.values(), count, strict=True) if n >= (1 if len(sides) == 1 else 2)]
        if not chosen:
            raise A3DError("no_shared_edge", "Esas caras no comparten ninguna arista.", status=422)
    else:
        raise A3DError("nothing_given", "Di qué aristas o qué caras.", status=422, hint="Da `edges`, `faces` o `all`: true para toda la pieza.")
    out = solid.soften(shape, [e.shape for e in chosen], p.size, p.chamfer, [e.id for e in chosen])
    many = f"{len(chosen)} aristas" if len(chosen) > 1 else "una arista"
    return _finish(ctx, p, out, "edges", f"{'Chaflán' if p.chamfer else 'Redondeo'} de {mm(p.size)} mm en {many} de «{part.name}»", {"edges": [e.snap() for e in chosen], "size": p.size, "chamfer": p.chamfer}, edges=len(chosen))


class FaceParams(Base):
    face: str = Field(description="Cara plana")
    distance: float = Field(ge=-1000, le=1000, description="mm. Positivo la saca (más material); negativo la mete")


@command("shape.move_face", "Mover una cara", kind="edit", targets=lambda p: [p.part], examples=[{"part": "p_1a2b3c4d", "face": "f_9c8b7a6d", "distance": 2}])
def move_face(ctx: Context, p: FaceParams) -> dict[str, Any]:
    """Saca o mete una cara plana de una pieza STEP para hacerla más gruesa, larga o fina. Los agujeros que salen a ella se alargan. Solo si las paredes de alrededor son rectas: con un
    borde redondeado o inclinado se niega en vez de dejar un escalón. Las demás piezas no se mueven: busca choques después."""
    part, g, shape = _open(ctx, p.part)
    i = _index(g, part, p.face)
    if g.faces[i].kind != "plane":
        raise A3DError("not_flat", "Solo se pueden mover caras planas.", status=422, hint="Para el diámetro de un agujero usa shape.edit_hole.")
    if abs(p.distance) < 1e-6:
        raise A3DError("nothing_changes", "La distancia es cero.", status=422)
    out = solid.move_face(shape, i, p.distance)
    return _finish(ctx, p, out, "face.move", f"Cara {'sacada' if p.distance > 0 else 'metida'} {mm(abs(p.distance))} mm en «{part.name}»", {"spot": record.spot(g, i), "distance": p.distance})


# --- Recetas ----------------------------------------------------------------------------------------


def _body(ctx: Context, pid: str | None, frame: np.ndarray, spots: dict[str, Any], snaps: dict[str, Any], others: dict[str, Any]) -> tuple[build.Exact | build.Mold, build.Run]:
    """La pieza lista para modelar. `others` guarda qué forma y dónde estaba cada pieza usada como herramienta, para poder repetirlo."""
    if pid is None:
        body: build.Exact | build.Mold = build.Exact(None)
    else:
        g = ctx.geometry.meta(ctx.part(pid).geometry)
        body = build.Mold(ctx.geometry.mesh(g.id), g.name) if g.source == "mesh" else build.Exact(ctx.geometry.shape(g.id))

    def other(x: str) -> tuple[Any, str]:
        if x == pid:
            raise A3DError("same_part", "Una pieza no puede ser su propia herramienta.", status=422)
        if x not in others:
            q = ctx.part(x)
            others[x] = {"geometry": q.geometry, "at": (frame @ pose_matrix(q.pose)).round(9).tolist(), "name": q.name}
        o = others[x]
        m = np.array(o["at"])
        if ctx.geometry.meta(o["geometry"]).source == "mesh":
            tool = build.to_manifold(ctx.geometry.mesh(o["geometry"]))
            if tool is None:
                raise A3DError("mesh_open", f"«{o['name']}» no es un sólido cerrado.", status=422)
            return tool.transform(m[:3]), o["name"]
        return build._place(ctx.geometry.shape(o["geometry"]), m), o["name"]

    return body, build.Run(body, frame, spots, snaps, other)


def _named(steps: list[Any]) -> tuple[set[str], set[str]]:
    faces, sides = set(), set()
    for s in steps:
        faces |= {x for x in [getattr(s, "on", None), getattr(s, "face", None), *getattr(s, "faces", []), *getattr(s, "open", [])] if isinstance(x, str)}
        sides |= {x for x in getattr(s, "edges", []) if isinstance(x, str)}
    return faces, sides


def _told(done: list[dict[str, Any]]) -> str:
    said = [d["text"] for d in done]
    return "; ".join(said[:3]) + (f" y {len(said) - 3} pasos más" if len(said) > 3 else "")


class BuildParams(Base):
    ops: list[dict[str, Any]] = Field(min_length=1, max_length=lang.MAX_STEPS, description=lang.GRAMMAR)


@command("shape.build", "Modelar con una receta", kind="edit", targets=lambda p: [p.part], examples=[
    {"part": "p_1a2b3c4d", "ops": [{"op": "add", "shape": "box", "size": [20, 6, 15], "on": "f_9c8b7a6d", "at": [0, 0, 20]}, {"op": "hole", "screw": "M4", "on": "f_9c8b7a6d", "at": [15, 0, 20], "repeat": {"mirror": [1, 0, 0]}}, {"op": "round", "size": 1, "edges": [[10, 3, 27]]}]},
    {"part": "p_1a2b3c4d", "preview": True, "ops": [{"op": "cut", "shape": "part", "part": "p_5e6f7a8b", "gap": 0.2}]}])
def build_shape(ctx: Context, p: BuildParams) -> dict[str, Any]:
    """Cambia la forma de una pieza con una lista de pasos: sumar y restar formas, agujeros, ejes, roscas, texto, copias, vaciar y quitar detalles. Si un paso
    falla dice cuál y la pieza queda igual. También vale en piezas STL cerradas, con menos pasos. Si la pieza tiene diseño (forge.read), cámbiala con forge.edit."""
    part = ctx.part(p.part)
    g = ctx.geometry.meta(part.geometry)
    steps = lang.read(p.ops)
    faces, sides = _named(steps)
    spots = {f.id: record.spot(g, i) for i, f in enumerate(g.faces) if f.id in faces}
    snaps = {k: e.snap() for k, e in edges(ctx.geometry, g.id).items() if k in sides} if sides else {}
    frame, others = np.linalg.inv(pose_matrix(part.pose)), {}  # type: ignore[var-annotated]
    body, job = _body(ctx, p.part, frame, spots, snaps, others)
    before = body.pieces
    done = build.run(job, steps)
    notes = list(dict.fromkeys(job.notes))
    if any(s.op == "add" and s.shape == "part" for s in steps):
        notes.append("La pieza que se ha sumado sigue también suelta en el proyecto: bórrala si ya no hace falta.")
    if isinstance(body, build.Mold):
        notes.append("Pieza de malla: el resultado son triángulos, no superficies exactas.")
    params = {"ops": p.ops, "frame": frame.round(12).tolist(), "spots": spots, "snaps": snaps, "others": others}
    out = _finish(ctx, p, body.result(ctx.geometry, g.name), "recipe", f"{_told(done)} en «{part.name}»", params, notes, split=body.pieces > before, steps=done)
    for k in ("new_faces", "gone_faces"):  # Un texto deja cientos: para seguir basta con señalar un punto.
        if len(out[k]) > 20:
            out[f"{k}_total"], out[k] = len(out[k]), out[k][:20]
    return out


class CreateParams(Params):
    name: str = Field(min_length=1, max_length=120)
    ops: list[dict[str, Any]] = Field(min_length=1, max_length=lang.MAX_STEPS, description="Los mismos pasos que en shape.build. El primero, un add con `at`")
    material: str | None = Field(None, description="Id del material")
    supply: Literal["buy", "print", "cut", "make"] | None = Field(None, description="Cómo se consigue")
    preview: bool = Field(False, description="Solo calcula y dice cómo quedaría; no cambia nada")


@command("shape.create", "Crear una pieza con una receta", kind="edit", agent=False, examples=[{"name": "Separador", "material": "pla", "ops": [{"op": "add", "shape": "cylinder", "d": 12, "h": 8, "at": [0, 0, 0]}, {"op": "hole", "screw": "M5", "at": [0, 0, 8], "dir": [0, 0, -1]}]}])
def create_shape(ctx: Context, p: CreateParams) -> dict[str, Any]:
    """Pieza nueva y sencilla en su sitio del montaje: un separador, un soporte, un adaptador, una tapa. Los puntos van en el mundo. Queda suelta: únela con joints.add. Si luego hay que
    cambiar sus medidas, diséñala mejor con forge.create."""
    if p.material and p.material not in ctx.doc.materials:
        raise NotFound("material", p.material, list(ctx.doc.materials)[:20])
    steps = lang.read(p.ops)
    if steps[0].op != "add":
        raise A3DError("recipe_invalid", "El primer paso de una pieza nueva tiene que ser add.", status=422)
    if _named(steps[:1])[0]:
        raise A3DError("recipe_invalid", "La pieza aún no tiene caras: el primer paso va con `at`, no con `on`.", status=422)
    others: dict[str, Any] = {}
    body, job = _body(ctx, None, np.eye(4), {}, {}, others)
    done = build.run(job, steps)
    if body.pieces > 1:
        raise A3DError("broken_apart", f"Saldrían {body.pieces} trozos sueltos.", status=422, hint="Haz que se toquen, o crea una pieza por cada uno.")
    g = body.result(ctx.geometry, p.name)
    out = {"name": p.name, "steps": done, "size": _size(g), "volume_mm3": round(g.volume, 2), "preview": p.preview, "warnings": list(dict.fromkeys(job.notes))}
    if p.preview:
        return out
    pid = new_id("p")
    ctx.doc.geometries[g.id] = g
    ctx.doc.parts[pid] = Part(id=pid, name=p.name, geometry=g.id, material=p.material, supply=p.supply)
    ctx.session.selection.parts, ctx.session.selection.faces = [pid], []
    ctx.label = f"Crear «{p.name}»"[:80]
    return {"part": pid, **out}


# --- Cortar en dos ----------------------------------------------------------------------------------


class SplitParams(Params):
    part: str
    normal: Vec3 = Field(description="Dirección perpendicular al corte, en el mundo. [1,0,0] la parte a lo largo de X")
    at: Vec3 | None = Field(None, description="Un punto del corte, en el mundo. Vacío = por la mitad")
    pins: int = Field(2, ge=0, le=6, description="Pasadores para unir las mitades; 0 = ninguno")
    pin_diameter: float = Field(5, gt=0.5, le=50, description="mm")
    pin_length: float = Field(16, gt=2, le=300, description="mm, la mitad en cada lado")
    clearance: float = Field(0.2, ge=0, le=2, description="Holgura del agujero, mm en el diámetro")


@command("shape.split", "Cortar en dos", kind="edit", targets=lambda p: [p.part], examples=[{"part": "p_1a2b3c4d", "normal": [1, 0, 0]}, {"part": "p_1a2b3c4d", "normal": [0, 0, 1], "at": [0, 0, 40], "pins": 0}])
def split(ctx: Context, p: SplitParams) -> dict[str, Any]:
    """Corta una pieza en dos con un plano, por ejemplo para que quepa en la impresora, y añade pasadores con sus agujeros donde hay material de sobra. La pieza original pasa a ser
    la primera mitad y conserva su id; las juntas se quedan con la mitad que tienen más cerca. Las mitades quedan unidas por una junta fija. Unida con pegamento o pasadores aguanta
    menos que entera: repite el estudio de resistencia si carga peso."""
    part = ctx.part(p.part)
    g = ctx.geometry.meta(part.geometry)
    normal = solid._u(_way(part, p.normal))
    at = _in(part, p.at) if p.at else (np.array(g.bbox_min) + np.array(g.bbox_max)) / 2
    warnings = []
    radius, half = p.pin_diameter / 2, p.pin_length / 2
    if g.source == "mesh":
        a, b, places = *build.halves(ctx.geometry.mesh(g.id), g.name, at, normal), []
        if p.pins:
            warnings.append("Es una malla: se corta sin pasadores. Puedes hacer los agujeros después con shape.build.")
    else:
        a, b = solid.split(ctx.geometry.shape(g.id), at, normal)
        places = solid.pin_places(a, b, at, normal, p.pins, radius + p.clearance / 2, half + 0.5) if p.pins else []
    if len(places) < p.pins and g.source != "mesh":
        warnings.append(f"Solo caben {len(places)} pasadores de esa medida." if places else "No hay sitio para pasadores de esa medida: prueba más finos o más cortos.")
    for q in places:
        hole = Solid.make_cylinder(radius + p.clearance / 2, 2 * half + 1, Plane(origin=tuple(q - normal * (half + 0.5)), z_dir=tuple(normal)))
        a, b = solid.cut(a, hole), solid.cut(b, hole)  # type: ignore[assignment]
        if a is None or b is None:
            raise A3DError("retouch_failed", "No se pudieron hacer los agujeros de los pasadores.", status=422, hint="Repite con pins=0.")
    doc, name = ctx.doc, part.name
    ga, gb = (x.result(ctx.geometry, f"{g.name} {k}") if isinstance(x, build.Mold) else ctx.geometry.add(x, f"{g.name} {k}") for x, k in ((a, "A"), (b, "B")))
    record.write(doc, p.part, g, ga, {"op": "split", "text": f"«{name}» cortada en dos" + (f", con {len(places)} pasadores de Ø{mm(p.pin_diameter)} mm" if places else ""),
                                      "params": {"at": at.round(6).tolist(), "normal": normal.round(9).tolist(), "pins": len(places), "pin_diameter": p.pin_diameter, "pin_length": p.pin_length, "clearance": p.clearance}})
    done = _set(ctx, p.part, g, ga)
    pb = new_id("p")
    doc.geometries[gb.id] = gb
    doc.parts[pb] = part.model_copy(deep=True, update={"id": pb, "geometry": gb.id, "name": f"{name} (B)"})
    part.name = f"{name} (A)"
    home = pose_matrix(part.home)
    base, way = (home @ [*at, 1])[:3], home[:3, :3] @ normal
    moved = 0
    for j in doc.joints.values():
        if p.part in (j.parent, j.child) and float((np.array(j.origin) - base) @ way) < 0:
            j.parent, j.child = (pb if x == p.part else x for x in (j.parent, j.child))  # type: ignore[assignment]
            moved += 1
    for s in doc.steps:
        if p.part in s.parts:
            s.parts.insert(s.parts.index(p.part) + 1, pb)
    _fix(doc, p.part, pb, base, f"Unión de {name}")
    pins = []
    if places:
        body = chamfer(Solid.make_cylinder(radius, p.pin_length).edges().filter_by(lambda e: e.geom_type.name == "CIRCLE"), min(0.5, radius / 3))
        gp = ctx.geometry.add(body if isinstance(body, Solid) else body.solids()[0], "Pasador")
        doc.geometries[gp.id] = gp
        for k, q in enumerate(places):
            place = Plane(origin=tuple(q - normal * half), z_dir=tuple(normal)).location.wrapped.Transformation()
            m = np.eye(4)
            m[:3] = [[place.Value(r + 1, c + 1) for c in range(4)] for r in range(3)]
            pid = new_id("p")
            doc.parts[pid] = Part(id=pid, name=f"Pasador de {name} ({k + 1})", geometry=gp.id, parent=part.parent, material=part.material, pose=matrix_pose(pose_matrix(part.pose) @ m), home=matrix_pose(home @ m), supply=part.supply if part.supply == "print" else None)
            _fix(doc, p.part, pid, (home @ [*q, 1])[:3], f"Pasador {k + 1} de {name}")
            pins.append(pid)
    ctx.label = f"Cortar «{name}»"[:80]
    ctx.session.selection.parts, ctx.session.selection.faces = [p.part, pb], []
    if done["references_lost"]:
        warnings.append("Alguna medida, nota o estudio apuntaba a una cara que ahora está en la otra mitad.")
    return {"parts": [p.part, pb], "pins": pins, "size_a": _size(ga), "size_b": _size(gb), "size_before": _size(g), "volume_a_mm3": round(ga.volume, 2), "volume_b_mm3": round(gb.volume, 2), "joints_moved": moved, "warnings": warnings}


def _fix(doc: Document, parent: str, child: str, origin: np.ndarray, name: str) -> None:
    jid = new_id("j")
    doc.joints[jid] = Joint(id=jid, name=name[:120], type="fixed", parent=parent, child=child, origin=tuple(origin.tolist()))


# --- Lista, repetición y exportación ----------------------------------------------------------------


@command("shape.changes", "Ver los retoques")
def changes(ctx: Context) -> dict[str, Any]:
    """Retoques hechos en cada pieza, en orden, para contárselos a quien lleva el CAD. `pending` = llegó otra versión del STEP con la pieza cambiada y sus retoques no están puestos:
    repítelos con shape.reapply. Las coordenadas de `params` van en los ejes de la pieza, los de su STEP."""
    return {"parts": [{"part": k, "name": ctx.doc.parts[k].name, "pending": bool(v.get("pending")), "original_volume_mm3": round(v["base"]["volume"], 2), "volume_mm3": round(ctx.doc.geometries[ctx.doc.parts[k].geometry].volume, 2),
                       "original": v["base"]["id"], "changes": [{x: y for x, y in e.items() if x in ("n", "op", "text", "params", "volume_before", "volume_after")} for e in v["log"]]}
                      for k, v in record.notes(ctx.doc).items() if k in ctx.doc.parts], "note": NOTE}


@command("shape.reapply", "Repetir los retoques", kind="edit", targets=lambda p: [p.part], examples=[{"part": "p_1a2b3c4d"}])
def reapply(ctx: Context, p: PartParams) -> dict[str, Any]:
    """Repite sobre la versión nueva de una pieza los retoques que tenía la anterior. Busca cada cara en su sitio; si no la encuentra con seguridad, se salta ese retoque y lo dice en
    `skipped`. Los cortes en dos no se repiten. Revisa el resultado."""
    mine = record.notes(ctx.doc).get(p.part)
    part = ctx.part(p.part)
    if not mine or not mine.get("pending"):
        raise A3DError("nothing_pending", f"«{part.name}» no tiene retoques pendientes.", status=409, hint="Solo hacen falta tras import.step con mode=revise.")
    ran, skipped = [], []
    base = Base(part=p.part)
    for e in mine["log"]:
        x, (_, g, shape) = e["params"], _open(ctx, p.part)
        try:
            i = record.find(g, x["spot"]) if "spot" in x else 0
            if i is None:
                raise A3DError("face_missing", "No se reconoce la cara en la versión nueva.")
            if e["op"] == "hole.size":
                out = solid.resize_hole(shape, g, i, x["diameter"])[0]
            elif e["op"] == "hole.fill":
                out = solid.fill_hole(shape, solid.hole_of(shape, g, i))
            elif e["op"] == "hole.move":
                out = solid.move_hole(shape, solid.hole_of(shape, g, i), np.array(x["move"]))[0]
            elif e["op"] == "hole.add":
                out = solid.add_hole(shape, np.array(x["at"]), np.array(x["into"]), x["diameter"], x["depth"], tuple(x["seat"]) if x["seat"] else None)[0]
            elif e["op"] == "recipe":
                frame = np.array(x["frame"])
                body, job = _body(ctx, p.part, frame, x["spots"], x["snaps"], x["others"])
                build.run(job, lang.read(x["ops"]))
                _finish(ctx, base, body.result(ctx.geometry, g.name), "recipe", e["text"], x, split=body.pieces > len(shape.solids()))
                ran.append(e["text"])
                continue
            elif e["op"] == "face.move":
                out = solid.move_face(shape, i, x["distance"])
            elif e["op"] == "edges":
                table = edges(ctx.geometry, g.id)
                found = [_edge(table, s) for s in x["edges"]]
                if None in found:
                    raise A3DError("edge_missing", "No se reconocen todas las aristas en la versión nueva.")
                out = solid.soften(shape, [f.shape for f in found], x["size"], x["chamfer"])  # type: ignore[union-attr]
            else:
                raise A3DError("not_repeatable", "Los cortes en dos hay que repetirlos a mano.")
            _finish(ctx, base, out, e["op"], e["text"], x)
            ran.append(e["text"])
        except A3DError as exc:
            skipped.append({"change": e["text"], "reason": exc.message})
    if not ran:  # Nada que apuntar: la lista vieja deja de estar pendiente.
        notes = record.notes(ctx.doc)
        notes.pop(p.part)
        record.keep(ctx.doc, notes)
    ctx.label = f"Repetir retoques en «{part.name}»"[:80]
    return {"done": ran, "skipped": skipped}


def _edge(table: dict[str, Any], snap: dict[str, Any]) -> Any:
    near = sorted((float(np.linalg.norm(e.mid - np.array(snap["mid"]))) + abs(e.length - snap["length"]), k) for k, e in table.items() if e.kind == snap["kind"])
    return table[near[0][1]] if near and near[0][0] < 0.05 + 0.1 * snap["length"] else None


class ExportParams(Params):
    parts: list[str] = Field([], description="Vacío = todas las que vienen de STEP")
    name: str | None = Field(None, max_length=80, description="Nombre del archivo")
    in_place: bool = Field(True, description="Colocadas como en el montaje. false = cada una en sus propios ejes, los de su STEP original")


@command("shape.export", "Exportar STEP", kind="control", blocking=True, targets=lambda p: p.parts, examples=[{"parts": ["p_1a2b3c4d"]}, {}])
def export(ctx: Context, p: ExportParams) -> dict[str, Any]:
    """Escribe un STEP nuevo con las piezas como están ahora, retoques incluidos, en la carpeta de exportes. Nunca pisa otro archivo. Las piezas de STL o 3MF no caben en un STEP y salen
    en `skipped`. Para llevarlo al CAD acompáñalo de shape.changes."""
    for pid in p.parts:
        ctx.part(pid)
    chosen = [ctx.doc.parts[x] for x in dict.fromkeys(p.parts)] or list(ctx.doc.parts.values())
    ready = [x for x in chosen if ctx.doc.geometries[x.geometry].source == "brep"]
    if not ready:
        raise A3DError("nothing_to_export", "Ninguna de esas piezas viene de un STEP.", status=422, hint="Una pieza de malla (esculpida o importada como malla) no tiene superficies exactas: no puede salir como STEP.")
    children = []
    for x in ready:
        wrapped = ctx.geometry.shape(x.geometry).wrapped
        child = Compound(wrapped) if wrapped.ShapeType().name == "TopAbs_COMPOUND" else Shape.cast(wrapped)
        if p.in_place:
            q = x.home
            child = child.moved(Location(tuple(q.position)) * _spin(q.quat))
        child.label = x.name
        children.append(child)
    name = re.sub(r"[^\w\- ()]+", "_", p.name or (ready[0].name if len(ready) == 1 else ctx.doc.name)).strip()[:80] or "pieza"
    buf = io.BytesIO()
    root = children[0] if len(children) == 1 else Compound(label=name, children=children)
    if not export_step(root, buf):
        raise A3DError("step_write_failed", "OpenCascade no pudo escribir la geometría.", status=500)
    folder, n = ctx.app.home / "exportes", 1
    while (path := folder / f"{name}{f' ({n})' if n > 1 else ''}.step").exists():
        n += 1
    path.write_bytes(buf.getvalue())
    return {"file": str(path), "url": f"/api/files/{path.name}", "parts": len(ready), "bytes": len(buf.getvalue()), "skipped": [x.name for x in chosen if x not in ready]}


def _spin(quat: Any) -> Location:
    from nanocct.gp import gp_Quaternion, gp_Trsf

    t = gp_Trsf()
    t.SetRotation(gp_Quaternion(*map(float, quat)))
    from nanocct.TopLoc import TopLoc_Location

    return Location(TopLoc_Location(t))
