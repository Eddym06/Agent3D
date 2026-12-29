"""Demo en vivo: el conjunto abierto, puesto en un lugar y funcionando con física, con botones y objetos que se pueden coger.

Se guarda en `doc.ext["scenes"]["demos"]` como datos explícitos (qué hay, dónde y qué hace cada botón), nunca código.
El movimiento sale siempre de la física en vivo (motion/live.py): los objetos entran en el cálculo, pero no en el documento como piezas.
El lugar es una hoja de datos (places.py) y sus objetos salen de la biblioteca (library.py): aquí no se nombra ninguno.
"""

from __future__ import annotations

import math
from typing import Any, Literal

import numpy as np
from pydantic import Field, field_validator, model_validator

from ...core.bus import Context, Params, command
from ...core.errors import A3DError, NotFound
from ...core.models import Camera, Document, Joint, Vec3
from ...core.project import new_id
from ..motion.kinematics import DOFS, WORLD, Mechanism, limits_of
from ..motion.live import EFFORT, Live, Meter, Staging, StartParams, current, launch
from ..motion.mjc import Coupling, Extra
from ..motion.shapes import quat
from ..motion.simulate import design_key
from . import examples, places
from .bake import Baker
from .library import materials, models, skies
from .props import euler, unit
from .schema import ID, Place, SceneData

BASIC = places.BASIC
Look = Literal["wood", "steel", "brass", "rubber", "plastic"]
# Densidad (kg/m³) y rozamiento de cada acabado, para los objetos de forma sencilla.
LOOKS: dict[str, tuple[float, float]] = {"wood": (650, 0.45), "steel": (7850, 0.35), "brass": (8500, 0.35), "rubber": (1100, 0.9), "plastic": (1150, 0.4)}
GRIP = 800.0  # N que se suponen al apretar una mordaza a mano
PULL = 150.0  # N de un tirón fuerte con una mano
MAX_DEMOS = 20

TEXT = {
    "es": {
        "work": "Taco de madera", "tighten": "Aprieta", "loosen": "Afloja", "pull": "Tira del taco", "force": "Apriete", "gap": "Apertura",
        "tug": "Tirón", "start": "Ponlo en marcha", "stop": "Páralo", "turn": "Gira", "push": "Empuja", "open": "Mueve", "back": "Vuelve", "speed": "Giro", "stroke": "Carrera", "position": "Posición", "angle": "Ángulo",
        "a_grip": "Se supone que la mano aprieta hasta {n} N; el diseño no lo dice.", "a_pitch": "Se supone que el husillo avanza {n} mm por vuelta y que la rosca patina por encima de 1500 N: el diseño no lo dice.",
        "a_work": "El taco de {n} mm es de pino (650 kg/m³) y no forma parte del diseño.", "a_anchor": "«{part}» está sujeta al banco.", "a_effort": "Las juntas sin motor se accionan con un esfuerzo corriente: 5 N·m o 300 N.",
    },
    "en": {
        "work": "Wooden block", "tighten": "Tighten", "loosen": "Loosen", "pull": "Pull the block", "force": "Clamping", "gap": "Opening",
        "tug": "Pull", "start": "Start it", "stop": "Stop it", "turn": "Turn", "push": "Push", "open": "Move", "back": "Back", "speed": "Speed", "stroke": "Stroke", "position": "Position", "angle": "Angle",
        "a_grip": "The hand is assumed to clamp with up to {n} N; the design does not say.", "a_pitch": "The screw is assumed to advance {n} mm per turn and to slip above 1500 N: the design does not say.",
        "a_work": "The {n} mm block is pine (650 kg/m³) and is not part of the design.", "a_anchor": "“{part}” is fixed to the bench.", "a_effort": "Joints without a motor are driven with ordinary effort: 5 N·m or 300 N.",
    },
}


# --- Datos --------------------------------------------------------------------------------------


class DemoProp(Params):
    """Objeto que comparte escena con el conjunto. Tiene masa y rozamiento, y se puede coger, pero no es una pieza."""

    id: str = Field(pattern=ID, min_length=1)
    name: str = Field(min_length=1, max_length=80)
    model: str = Field("box", max_length=52, description="box, cylinder (eje Z) y sphere usan `size` y `look`; los demás, de scenes.demo_get(catalog=true), traen tamaño y masa reales")
    size: Vec3 = Field((40, 40, 40), description="mm. En cylinder [diámetro, diámetro, alto]; en sphere manda el primero. Los modelos no lo usan")
    look: Look = Field("wood", description="Acabado y densidad de box, cylinder y sphere")
    position: Vec3 = Field(description="mm del mundo: centro de su base")
    rotation: Vec3 = Field((0, 0, 0), description="grados alrededor de X, Y y Z del mundo, en ese orden")
    mass: float | None = Field(None, gt=0, le=200, description="kg; si falta, la de su material")
    friction: float | None = Field(None, ge=0, le=2)
    fixed: bool = Field(False, description="Clavado en el sitio: no se puede coger")

    @field_validator("model")
    @classmethod
    def _known(cls, v: str) -> str:
        if v not in BASIC and (v not in models() or models()[v].source == "actor"):
            raise ValueError(f"no hay ningún objeto «{v}»; mira scenes.demo_get(catalog=true)")
        return v


class DemoStep(Params):
    """Una orden sencilla. Todo se hace con esfuerzo limitado, así que lo que frena, frena de verdad."""

    do: Literal["drive", "spin", "free", "pull"] = Field(
        description="drive = lleva `joint` a `value` y la mantiene apretando; spin = la mueve sin parar a `speed`; free = la suelta; pull = una mano tira de `target` `by` mm")
    joint: str | None = None
    value: float | None = Field(None, description="Posición absoluta de la junta, grados o mm")
    speed: float | None = Field(None, description="grados/s o mm/s")
    max_force: float | None = Field(None, gt=0, le=1e6, description="N o N·m")
    target: str | None = Field(None, description="Pieza u objeto del que se tira")
    by: Vec3 | None = Field(None, description="mm")
    strength: float = Field(PULL, gt=0, le=20000, description="Fuerza máxima de la mano, N")
    seconds: float = Field(1.5, gt=0, le=15, description="Cuánto dura; el paso siguiente espera")

    @model_validator(mode="after")
    def _complete(self) -> DemoStep:
        need = {"drive": ("joint", "value"), "spin": ("joint", "speed"), "free": ("joint",), "pull": ("target", "by")}[self.do]
        if missing := [k for k in need if getattr(self, k) is None]:
            raise ValueError(f"un paso {self.do} necesita `{missing[0]}`")
        return self


class DemoButton(Params):
    """Botón unido con una línea a lo que acciona."""

    id: str = Field(pattern=ID, min_length=1)
    text: str = Field(min_length=1, max_length=32, description="Un verbo corto: «Aprieta»")
    text_back: str = Field("", max_length=32, description="Lo que dice cuando ya está accionado, si tiene `back`: «Afloja»")
    on: str = Field(description="Pieza u objeto al que va unido")
    steps: list[DemoStep] = Field(min_length=1, max_length=6)
    back: list[DemoStep] = Field([], max_length=6, description="Qué hace la segunda pulsación. Vacío = repite lo mismo")


class DemoReadout(Params):
    """Cifra en vivo de la barra inferior."""

    id: str = Field(pattern=ID, min_length=1)
    text: str = Field(min_length=1, max_length=32)
    kind: Literal["joint", "speed", "effort", "contact", "pull"] = Field(
        description="joint = posición de `joint`; speed = su velocidad; effort = lo que hace su motor; contact = fuerza entre lo de `a` y lo de `b`; pull = lo que tira la mano")
    joint: str | None = None
    scale: float = Field(1, description="La cifra es valor × scale + offset. Con speed, 0.1667 pasa de °/s a rpm")
    offset: float = 0
    unit: str = Field("", max_length=8, description="Si falta, la natural: mm, °, N…")
    a: list[str] = Field([], max_length=200, description="En contact: piezas u objetos de un lado")
    b: list[str] = Field([], max_length=200, description="En contact: los del otro")
    digits: int = Field(0, ge=0, le=3)

    @model_validator(mode="after")
    def _complete(self) -> DemoReadout:
        if self.kind in ("joint", "speed", "effort") and not self.joint:
            raise ValueError(f"una cifra {self.kind} necesita `joint`")
        if self.kind == "contact" and not (self.a and self.b):
            raise ValueError("una cifra contact necesita `a` y `b`")
        return self


class DemoScrew(Params):
    """Rosca entre una corredera y un giro: al apretar, la palanca da vueltas, y al girar la palanca, la corredera avanza."""

    slide: str
    turn: str
    pitch: float = Field(description="mm que avanza la corredera por vuelta; el signo dice hacia dónde")


class DemoBlock(Params):
    """Calzo de madera bajo el conjunto."""

    position: Vec3 = Field(description="mm del mundo: centro de su base")
    size: Vec3


def library_prop(model: str, position: Vec3, language: str, did: str, angle: float = 0) -> DemoProp:
    card = models()[model]
    return DemoProp(id=did, name=card.name["es" if language == "es" else "en"], model=model, size=card.size, position=position,
                    rotation=(0, 0, angle), fixed=not card.loose, mass=card.mass)


class DemoActor(Params):
    """Movimiento ilustrado. La zona se da como centro, semiejes X e Y en milímetros."""
    id: str = Field(pattern=ID, min_length=1)
    model: str = Field(max_length=52, description="Personaje de scenes.demo_get(catalog=true)")
    position: Vec3
    rotation: float = Field(-90, ge=-360, le=360, description="Grados alrededor de Z")
    behavior: Literal["wander", "stay", "sit"] = "wander"
    zone: tuple[float, float, float, float] = Field(description="x, y, semiancho y semifondo en mm")

    @field_validator("model")
    @classmethod
    def _known(cls, v: str) -> str:
        if v not in models() or models()[v].source != "actor":
            raise ValueError(f"no hay ningún personaje «{v}»; mira scenes.demo_get(catalog=true)")
        return v

    @model_validator(mode="after")
    def inside(self) -> DemoActor:
        x, y, w, h = self.zone
        if not (0 < w <= 20000 and 0 < h <= 20000 and abs(self.position[0] - x) <= w and abs(self.position[1] - y) <= h):
            raise ValueError("Pon al personaje dentro de su zona.")
        return self


class DemoData(Params):
    actors: list[DemoActor] = Field([], max_length=8)
    title: str = Field(min_length=1, max_length=120)
    place: str = Field("workshop", max_length=40, description="Id de scenes.places")
    on: Literal["table", "ground"] | None = Field(None, description="Dónde se apoya el diseño; lo decide su tamaño")
    table_z: float = Field(description="Altura de la superficie, mm del mundo")
    center: tuple[float, float] = Field((0, 0), description="mm: dónde queda el conjunto en el banco")
    bench: tuple[float, float] = Field((1900, 800), description="mm: largo y fondo del banco")
    hole: tuple[float, float, float, float] | None = Field(None, description="Hueco de la superficie: centro x, y, largo y ancho; ahí no se deja nada")
    block: DemoBlock | None = None
    anchors: list[str] = Field([], max_length=200, description="Piezas sujetas al banco")
    props: list[DemoProp] = Field([], max_length=24)
    buttons: list[DemoButton] = Field([], max_length=8)
    readouts: list[DemoReadout] = Field([], max_length=6)
    screws: list[DemoScrew] = Field([], max_length=8)
    camera: Camera | None = Field(None, description="Si falta, se encuadra el conjunto")
    assumptions: list[str] = Field([], max_length=20)


# --- Guardar y comprobar ------------------------------------------------------------------------


def demos(doc: Document) -> dict[str, dict[str, Any]]:
    return doc.ext.get("scenes", {}).get("demos", {})


def _get(doc: Document, did: str | None) -> dict[str, Any]:
    items = demos(doc)
    if did is None and items:
        return next(reversed(items.values()))
    if did not in items:
        if did is None:
            raise A3DError("demo_missing", "Este proyecto todavía no tiene demo.", status=404, hint="Créala con scenes.demo.")
        raise NotFound("demo", did, list(items))
    return items[did]


def check(doc: Document, d: DemoData) -> None:
    """Todo lo que se nombra existe y se puede accionar."""
    place = places.get(d.place, doc)
    if d.actors and not place.walkable:
        raise A3DError("actor_place", "Los personajes necesitan un lugar con suelo.", hint="Elige otro con scenes.places, por ejemplo garden.")
    for actor in d.actors:
        if not models()[actor.model].sits and actor.behavior == "sit":
            raise A3DError("actor_pose", "Este personaje no se sienta.", hint="Usa stay o wander.")
        if not all(math.isfinite(v) for v in [*actor.position, *actor.zone]):
            raise A3DError("actor_zone", "La zona necesita coordenadas finitas.")
    if not place.walkable and any(p.model in models() and models()[p.model].stands == "floor" for p in d.props):
        raise A3DError("place_floor", "Hay objetos de suelo y este lugar no lo tiene.", hint="Elige otro con scenes.places, por ejemplo garden.")
    ids = [x.id for x in [*d.props, *d.actors]]
    if len({*ids}) != len(ids) or set(ids) & set(doc.parts) or "block" in ids:
        raise A3DError("demo_ids", "Hay objetos con el mismo identificador o con el de una pieza.", hint="Usa un `id` distinto para cada objeto.")
    known = {*doc.parts, *(p.id for p in d.props)}

    def need(what: str) -> None:
        if what not in known:
            raise NotFound("part", what, sorted(known))

    def joint(jid: str | None) -> Joint:
        if jid not in doc.joints:
            raise NotFound("joint", str(jid), list(doc.joints))
        j = doc.joints[jid]
        if j.type not in DOFS or j.type == "ball":
            raise A3DError("joint_motor", f"«{j.name}» no se puede accionar.", hint="Usa una junta de giro o de avance.")
        return j

    for p in d.anchors:
        if p not in doc.parts:
            raise NotFound("part", p, list(doc.parts))
    for b in d.buttons:
        need(b.on)
        for s in [*b.steps, *b.back]:
            if s.target:
                need(s.target)
            if s.joint:
                lim = limits_of(joint(s.joint))[0]
                if s.do == "drive" and lim and s.value is not None and not lim.lower - 1e-6 <= s.value <= lim.upper + 1e-6:
                    raise A3DError("joint_limit", f"«{doc.joints[s.joint].name}» solo va de {lim.lower:g} a {lim.upper:g}.", details={"min": lim.lower, "max": lim.upper})
    for r in d.readouts:
        if r.joint:
            joint(r.joint)
        for x in [*r.a, *r.b]:
            need(x)
    for c in d.screws:
        if DOFS[joint(c.slide).type][0] != "t" or DOFS[joint(c.turn).type][0] != "r" or abs(c.pitch) < 1e-3:
            raise A3DError("demo_screw", "Una rosca une una junta de avance (`slide`) con una de giro (`turn`).", hint="Revisa las dos juntas y el paso.")


def _save(ctx: Context, did: str, data: DemoData, author: str, auto: bool, language: str) -> None:
    check(ctx.doc, data)
    items = {k: v for k, v in demos(ctx.doc).items() if k != did}
    if len(items) >= MAX_DEMOS:
        raise A3DError("too_many", f"Hay {MAX_DEMOS} demos. Borra alguna antes de crear otra.")
    items[did] = {"id": did, "author": author, "auto": auto, "language": language, "design": design_key(ctx.doc), "data": data.model_dump(mode="json")}
    ctx.doc.ext["scenes"] = {**ctx.doc.ext.get("scenes", {}), "demos": items}


def summary(item: dict[str, Any], doc: Document) -> dict[str, Any]:
    d = item["data"]
    return {"actors": d.get("actors", []), "id": item["id"], "place": d.get("place", "workshop"), "title": d["title"], "author": item["author"], "changed": item["design"] != design_key(doc),
            "buttons": [{"id": b["id"], "text": b["text"], "on": b["on"]} for b in d["buttons"]], "readouts": [r["id"] for r in d["readouts"]],
            "props": [{"id": p["id"], "name": p["name"]} for p in d["props"]], "assumptions": d["assumptions"]}


# --- A la física --------------------------------------------------------------------------------


def _extra(p: DemoProp) -> Extra:
    x, y, z = p.size
    if p.model in models():
        card = models()[p.model]
        shapes, mass, mu = card.solids(), card.mass, card.friction
    else:
        density, mu = LOOKS[p.look]
        if p.model == "box":
            shapes, volume = [("box", (x, y, z), (0, 0, z / 2))], x * y * z
        elif p.model == "cylinder":
            shapes, volume = [("cylinder", (x / 2, z), (0, 0, z / 2))], math.pi * x * x / 4 * z
        else:
            shapes, volume = [("sphere", x / 2, (0, 0, x / 2))], math.pi * x**3 / 6
        mass = volume * 1e-9 * density
    return Extra(p.id, p.name, shapes, p.position, quat(euler(p.rotation)), 0.0 if p.fixed else p.mass or mass, mu if p.friction is None else p.friction)


def staging(did: str, d: DemoData) -> Staging:
    extras = [_extra(p) for p in d.props]
    if d.block:
        x, y, z = d.block.size
        extras.append(Extra("block", "Calzo", [("box", (x, y, z), (0, 0, z / 2))], d.block.position, (0, 0, 0, 1)))
    # Los bordes del banco: nada debe irse rodando fuera de la vista.
    (cx, cy), (w, t) = d.center, d.bench
    for i, (px, py, sx, sy) in enumerate(((cx - w / 2 - 20, cy, 40, t), (cx + w / 2 + 20, cy, 40, t), (cx, cy + t * 0.62 - 90, w, 40), (cx, cy - t * 0.38 + 6, w, 12))):
        extras.append(Extra(f"edge_{i}", "Borde del banco", [("box", (sx, sy, 400 if i < 3 else 8), (0, 0, 0))], (px, py, d.table_z), (0, 0, 0, 1)))
    if d.hole:
        x, y, a, b = d.hole
        extras.append(Extra("hole", "Hueco de la superficie", [("box", (a, b, 400), (0, 0, 0))], (x, y, d.table_z), (0, 0, 0, 1)))
    return Staging(did, extras, [Coupling(c.slide, c.turn, c.pitch) for c in d.screws],
                   [Meter(r.id, r.kind, r.joint, r.scale, r.offset, frozenset(r.a), frozenset(r.b)) for r in d.readouts], d.table_z)


# --- Proponer una demo --------------------------------------------------------------------------


def support(d: DemoData, place: places.Place) -> str:
    """Si el diseño está en la mesa o en el suelo. Las demos guardadas antes de `on` se reconocen por el largo de la mesa."""
    if d.on:
        return d.on
    if not place.ground or not place.table:
        return "table" if place.table else "ground"
    return "table" if d.bench[0] == place.table.size[0] else "ground"


def _extent(model: str, heading: float, size: Vec3 | None = None) -> tuple[float, float]:
    """Medio ancho y medio fondo del hueco que ocupa, ya girado."""
    if model not in models():
        w, t, _ = size or (0, 0, 0)
    elif r := models()[model].space:
        return r, r
    else:
        w, t, _ = models()[model].size
    if w == t:
        return w / 2, t / 2
    a = math.radians(heading)
    u, v = abs(math.cos(a)), abs(math.sin(a))
    return (w * u + t * v) / 2, (w * v + t * u) / 2


def _edges(center: tuple[float, float], bench: tuple[float, float]) -> tuple[float, float, float, float]:
    """Izquierda, derecha, delante y detrás de la parte útil de la superficie."""
    (cx, cy), (w, t) = center, bench
    return cx - w / 2, cx + w / 2, cy - t * 0.38 + 14, cy + t * 0.62 - 116


def _around(place: places.Place, language: str, center: tuple[float, float], span: np.ndarray, bench: tuple[float, float], z: float) -> list[DemoProp]:
    """Los objetos sueltos de la hoja, apartados lo que ocupe el diseño. El que no quepa en la superficie no se pone."""
    left, right, front, back = _edges(center, bench)
    out: list[DemoProp] = []
    taken: list[tuple[float, float, float, float]] = [(*center, float(span[0]) / 2, float(span[1]) / 2)]
    if hole := place.hole(center, bench):
        taken.append((hole[0], hole[1], hole[2] / 2, hole[3] / 2))
    for x in place.loose:
        rx, ry = _extent(x.model, x.turn, x.size)
        at = [center[i] + x.at[i] + math.copysign(max(0.0, float(span[i]) / 2 - x.clear[i]), x.at[i]) for i in (0, 1)]
        free = [min(max(at[0], left + rx), right - rx), min(max(at[1], front + ry), back - ry)]
        # Solo si hubo que moverlo puede haber caído encima de otro: la hoja ya los trae separados.
        if free != at and any(abs(free[0] - a) < rx + u and abs(free[1] - b) < ry + v for a, b, u, v in taken):
            continue
        taken.append((*free, rx, ry))
        pos = (round(free[0], 1), round(free[1], 1), round(z + 0.2, 2))
        if x.model in models():
            p = library_prop(x.model, pos, language, x.id, x.turn)
        else:
            p = DemoProp(id=x.id, name=x.model, model=x.model, size=x.size, look=x.look or "wood", position=pos, rotation=(0, 0, x.turn))
        out.append(p.model_copy(update={"name": x.name.get(language) or next(iter(x.name.values()))}) if x.name else p)
    return out


def _cast(place: places.Place, center: tuple[float, float], bench: tuple[float, float], z: float) -> list[DemoActor]:
    out = []
    for c in place.cast:
        x, y = center[0] + c.at[0] + math.copysign(bench[0] / 2, c.at[0]), center[1] + c.at[1]
        out.append(DemoActor(id=c.id, model=c.model, position=(x, y, z), rotation=c.turn, behavior=c.behavior, zone=(x, y, *c.zone)))
    return out


def propose(ctx: Context, language: str, where: str = "workshop") -> DemoData:
    doc, say, place = ctx.doc, TEXT[language], places.get(where, ctx.doc)
    baker = Baker(doc, ctx.geometry, SceneData(title="x", place=Place(kind="none")), {})
    lo, hi = baker.bounds(baker.home)
    mech = Mechanism.build(doc)
    assumptions: list[str] = []
    grounded = set(mech.bodies[WORLD])
    anchors: list[str] = []
    linked = [p for j in doc.joints.values() for p in (j.parent, j.child) if p]
    if not grounded and linked:
        # Sin nada fijo, un mecanismo se caería: se sujeta su pieza más grande, como en un tornillo de banco.
        root = max(set(linked), key=lambda p: doc.geometries[doc.parts[p].geometry].volume)
        anchors = [root]
        assumptions.append(say["a_anchor"].format(part=doc.parts[root].name))
        mech = Mechanism.build(doc, anchors=anchors)
        grounded = set(mech.bodies[WORLD])

    clamp = examples.clamp(ctx, examples.TEXT[language], language)
    props: list[DemoProp] = []
    buttons: list[DemoButton] = []
    readouts: list[DemoReadout] = []
    screws: list[DemoScrew] = []
    if clamp:
        _clamp(doc, mech, clamp, say, language, props, buttons, readouts, screws, assumptions)
    else:
        _joints(doc, mech, say, buttons, readouts, assumptions)

    # El calzo levanta el conjunto lo justo para que nada de lo que gira toque el banco.
    block, table = None, float(lo[2])
    if grounded:
        low = _sweep(doc, baker, mech, grounded)
        rise = max(float(np.clip((hi - lo).max() * 0.16, 18, 60)), float(lo[2]) - low + 6)
        base_lo, base_hi, base_z = _footprint(baker, grounded)
        inset = min(6.0, float((base_hi - base_lo).min()) * 0.08)
        size = np.maximum(base_hi - base_lo - 2 * inset, 12)
        if base_z > float(lo[2]) + 1:  # Algo cuelga más abajo que la base, como unas ruedas: un pie estrecho les deja sitio para girar.
            size = np.maximum(size / 2, 12)
        table = float(lo[2]) - rise
        block = DemoBlock(position=(*((base_lo + base_hi) / 2).round(1).tolist(), round(table, 2)), size=(*size.round(1).tolist(), round(base_z - table, 2)))
    middle, span = ((lo + hi) / 2)[:2].round(1).tolist(), (hi - lo)[:2]
    center = (middle[0], middle[1])
    on, bench = place.surface(span)
    taken = {*doc.parts, *(p.id for p in props)}
    props += [p for p in _around(place, language, center, span, bench, table) if p.id not in taken]
    title = (place.title.get(language) or next(iter(place.title.values()))).replace("{name}", doc.name)
    return DemoData(
        place=where, on=on, actors=[a for a in _cast(place, center, bench, place.floor(round(table, 2), on)) if a.id not in taken], title=title[:120], table_z=round(table, 2),
        center=center, bench=bench, hole=place.hole(center, bench) if on == "table" else None, block=block, anchors=anchors, props=props, buttons=buttons, readouts=readouts, screws=screws, assumptions=assumptions)


def _clamp(doc: Document, mech: Mechanism, scene: SceneData, say: dict[str, str], language: str, props: list[DemoProp], buttons: list[DemoButton],
           readouts: list[DemoReadout], screws: list[DemoScrew], assumptions: list[str]) -> None:
    """Una mordaza: un taco entre las caras, un botón que aprieta y otro que tira de él."""
    work, slide, turn = scene.props[0], next(a for a in scene.actions if a.id == "slide"), next(a for a in scene.actions if a.id == "turn")
    travel, angle = slide.keys[-1].value, turn.keys[-1].value
    j, sign = doc.joints[slide.joint or ""], 1 if travel > 0 else -1
    size = np.array(work.size, float)
    k = int(np.argmax(np.abs(unit(j.axis))))
    moving = {p for i, b in enumerate(mech.bodies) if i != WORLD for p in b}
    at = np.array(work.position, float)
    at[k] += sign * -0.4  # Un respiro para que la física no empiece con el taco clavado en la mordaza.
    props.append(DemoProp(id="work", name=say["work"], model="box", size=tuple(size.round(2).tolist()), look="wood", position=(round(at[0], 2), round(at[1], 2), round(at[2] + 0.1, 2))))
    limits = j.limits
    assert limits is not None  # clamp() solo elige correderas con límites
    shut, wide = (limits.upper, max(limits.lower, -12)) if sign > 0 else (limits.lower, min(limits.upper, 12))
    buttons.append(DemoButton(
        id="tighten", text=say["tighten"], text_back=say["loosen"], on=j.child,
        steps=[DemoStep(do="drive", joint=j.id, value=shut, max_force=GRIP, seconds=2.2)], back=[DemoStep(do="drive", joint=j.id, value=wide, max_force=GRIP, seconds=1.6)]))
    buttons.append(DemoButton(id="pull", text=say["pull"], on="work", steps=[DemoStep(do="pull", target="work", by=(0, 0, 90), strength=PULL, seconds=1.8)]))
    screws.append(DemoScrew(slide=j.id, turn=turn.joint or "", pitch=360 * travel / angle))
    still = [p for p in doc.parts if p not in moving]
    readouts += [DemoReadout(id="force", text=say["force"], kind="contact", a=["work"], b=still, unit="N"),
                 DemoReadout(id="gap", text=say["gap"], kind="joint", joint=j.id, scale=-sign, offset=round(float(size[k]) + abs(travel), 2), unit="mm", digits=1),
                 DemoReadout(id="tug", text=say["tug"], kind="pull", unit="N")]
    n = lambda v: f"{v:g}".replace(".", "," if language == "es" else ".")  # noqa: E731
    assumptions += [say["a_work"].format(n=n(round(float(size[k])))), say["a_grip"].format(n=n(GRIP)), say["a_pitch"].format(n=n(examples.PITCH))]


SLIDE = 30.0  # mm


def _joints(doc: Document, mech: Mechanism, say: dict[str, str], buttons: list[DemoButton], readouts: list[DemoReadout], assumptions: list[str]) -> None:
    """Un botón por junta principal: primero las que llevan motor y después las que mueven más."""
    locked = {j.id for j in mech.locked} | {j.id for j in mech.cuts}
    free = [j for j in doc.joints.values() if j.type in DOFS and j.type not in ("fixed", "ball") and j.id not in locked]
    motors = [j for j in free if j.motor]
    volume = lambda j: doc.geometries[doc.parts[j.child].geometry].volume  # noqa: E731
    # En un lazo, una sola junta arrastra a las demás: accionar dos a la vez lo bloquearía.
    # Y ha de ser una que salga de la bancada: en una dirección de coche, la rueda es lo más grande pero no arrastra nada.
    grounded = set(mech.bodies[WORLD])
    loose = lambda j: bool(mech.cuts) and j.parent is not None and j.parent not in grounded and j.child not in grounded  # noqa: E731
    chosen = (motors or sorted(free, key=lambda j: (loose(j), -volume(j))))[:1 if mech.cuts else 3]
    for n, j in enumerate(chosen):
        spins, lim = DOFS[j.type][0] == "r", limits_of(j)[0]
        effort = (j.motor.max_force if j.motor else None) or EFFORT["r" if spins else "t"]
        if lim:
            far = lim.upper if abs(lim.upper - j.value) >= abs(lim.lower - j.value) else lim.lower
            home = min(max(0.0, lim.lower), lim.upper)
            steps, back = [DemoStep(do="drive", joint=j.id, value=far, max_force=effort, seconds=1.6)], [DemoStep(do="drive", joint=j.id, value=home, max_force=effort, seconds=1.6)]
            text, other = say["turn" if spins else "push"], say["back"]
        elif not spins and not j.motor:  # Sin topes, un avance continuo se saldría de la mesa.
            steps, back = ([DemoStep(do="drive", joint=j.id, value=v, max_force=effort, seconds=1.6)] for v in (SLIDE, 0.0))
            text, other = say["push"], say["back"]
        else:
            speed = j.motor.target if j.motor and j.motor.kind == "velocity" and j.motor.target else 360.0 if spins else 40.0
            steps, back = [DemoStep(do="spin", joint=j.id, speed=speed, max_force=effort, seconds=0.5)], [DemoStep(do="free", joint=j.id, seconds=0.2)]
            text, other = say["start"], say["stop"]
        if len(chosen) > 1:  # Tres botones iguales no dicen cuál es cuál.
            text = f"{text}: {doc.parts[j.child].name}"
            text = text if len(text) <= 32 else text[:31].rstrip() + "…"
        buttons.append(DemoButton(id=f"joint_{n + 1}", text=text, text_back=other, on=j.child, steps=steps, back=back))
        if len(readouts) < 2:
            if spins and not lim:
                readouts.append(DemoReadout(id=f"read_{n + 1}", text=say["speed"], kind="speed", joint=j.id, scale=1 / 6, unit="rpm"))
            else:
                readouts.append(DemoReadout(id=f"read_{n + 1}", text=say["angle" if spins else "position"], kind="joint", joint=j.id, unit="°" if spins else "mm", digits=0 if spins else 1))
    if chosen and not motors:
        assumptions.append(say["a_effort"])
    slider = next((j for j in doc.joints.values() if j.type == "slider" and j not in chosen and j.id not in {x.id for x in mech.locked}), None)
    if chosen and slider:
        readouts.append(DemoReadout(id="stroke", text=say["stroke"], kind="joint", joint=slider.id, unit="mm", digits=1))
    if chosen:
        readouts.append(DemoReadout(id="effort", text=say["tug"], kind="pull", unit="N"))


def _sweep(doc: Document, baker: Baker, mech: Mechanism, grounded: set[str]) -> float:
    """Lo más bajo que llega cualquier punto de lo que gira, dé las vueltas que dé."""
    low = math.inf
    for j in doc.joints.values():
        if j.type not in ("revolute", "cylindrical") or j.child in grounded:
            continue
        # En un lazo, lo que no gira sobre la bancada solo se balancea: contarlo como una vuelta entera pondría un calzo enorme.
        if mech.cuts and j.parent not in grounded:
            continue
        o, e = np.array(j.origin), unit(j.axis)
        i = mech.body_of[j.child]
        for p in mech.bodies[i]:
            m = baker.home[baker.index[p]]
            q = baker.points(p) @ m[:3, :3].T + m[:3, 3] - o
            along = q @ e
            r = np.linalg.norm(q - np.outer(along, e), axis=1)
            low = min(low, float((o[2] + along * e[2] - r * math.sqrt(max(1 - e[2] ** 2, 0))).min()))
    return low


def _footprint(baker: Baker, grounded: set[str]) -> tuple[np.ndarray, np.ndarray, float]:
    """Rectángulo en el que el conjunto se apoya, y su altura. La base no siempre es lo más bajo: en un eje de coche lo son las ruedas."""
    rows = []
    for p in grounded:
        m = baker.home[baker.index[p]]
        rows.append(baker.points(p) @ m[:3, :3].T + m[:3, 3])
    q = np.vstack(rows)
    z = float(q[:, 2].min())
    q = q[q[:, 2] < z + 4][:, :2]
    return q.min(axis=0), q.max(axis=0), z


# --- Comandos -----------------------------------------------------------------------------------


class DemoParams(Params):
    actors: list[DemoActor] | None = Field(None, max_length=8)
    place: str | None = Field(None, max_length=40, description="Dónde: id de scenes.places")
    demo: str | None = Field(None, description="Abrir esta; si falta, la última del proyecto o, si no hay ninguna, una nueva")
    fresh: bool = Field(False, description="Proponer otra vez la demo con el diseño de ahora, en lugar de la guardada")
    language: Literal["es", "en"] | None = Field(None, description="Idioma de los botones y cifras que se proponen; si falta, el que ya tenía o español")


@command("scenes.demo", "Abrir la demo en vivo", kind="control", job=True, examples=[{}, {"fresh": True}])
def demo(ctx: Context, p: DemoParams) -> dict[str, Any]:
    """Pone el conjunto abierto en su entorno, a su escala y funcionando con física de verdad: objetos sueltos que se cogen, botones que accionan sus juntas con
    esfuerzo limitado y cifras en vivo. Sirve para cualquier conjunto: si no hay demo guardada, la propone a partir de las juntas, la guarda (se deshace) y la abre.
    Lo que no sale del diseño queda en `assumptions`. Después: scenes.demo_press para pulsar un botón, motion.live_pull para coger algo (`part` admite el id
    de un objeto), motion.live_read para leer y agent.look para verla. Para cambiarla, scenes.demo_edit. El movimiento es simulado con cuerpos rígidos; el entorno y las manos, dibujados."""
    if not ctx.doc.parts:
        raise A3DError("nothing_visible", "No hay piezas que enseñar.", hint="Importa un STEP primero.")
    items, holder = demos(ctx.doc), {}
    item = None if p.fresh or (not items and p.demo is None) else _get(ctx.doc, p.demo)
    place = p.place or (item or {}).get("data", {}).get("place", "workshop")
    places.get(place, ctx.doc)
    if item and item["data"].get("place", "workshop") != place:
        item = next((v for v in reversed(items.values()) if v["data"].get("place", "workshop") == place), None)
    language = p.language or (item or {}).get("language", "es")
    # Una propuesta automática se rehace sola si el diseño o el idioma cambian; la que alguien retocó se respeta.
    if item is None or p.actors is not None or (item["auto"] and (item["design"] != design_key(ctx.doc) or item["language"] != language)):
        ctx.job.progress(None, "Preparando la demo")
        project = ctx.app.project
        data = DemoData.model_validate(item["data"]) if item and p.actors is not None else propose(ctx, language, place)
        if p.actors is not None:
            data.actors = p.actors
        did = item["id"] if item else next((k for k, v in items.items() if v["auto"] and v["data"].get("place", "workshop") == place), None) or new_id("dm")
        if ctx.app.project is not project:
            raise A3DError("project_changed", "Se abrió otro proyecto mientras se preparaba la demo.")
        ctx.commit(lambda doc: _save(Context(ctx.app, ctx.spec, ctx.actor, doc, ctx.session), did, data, "agent" if ctx.actor == "agent" else "human", p.actors is None, language),
                   # Que la persona mire la demo no cambia su proyecto; lo que pide la IA o rehacerla a propósito, sí.
                   history=ctx.actor == "agent" or p.fresh or p.place is not None or p.actors is not None)
        item = demos(ctx.app.project.document)[did]
    else:
        check(ctx.doc, DemoData.model_validate(item["data"]))
    d = DemoData.model_validate(item["data"])
    info = launch(ctx, StartParams(anchors=d.anchors, motors=False), lambda _: staging(item["id"], d))
    holder |= summary(item, ctx.app.project.document)
    with ctx.app.bus.lock:
        session = ctx.app.project.session.model_copy(deep=True)
        if session.mode == ctx.session.mode:  # Quien se fue a otro banco mientras se preparaba se queda en él
            session.mode = "demo"
            ctx.app.set_session(session, ctx.actor)
    ctx.emit("scenes.demo", {"demo": item["id"], "live": info["live"]})
    return {**holder, "live": info["live"], "notes": info["notes"], "basis": "simulated"}


def usable(model: str, place: places.Place) -> bool:
    return models()[model].stands == "table" or (models()[model].stands == "floor" and place.walkable)


def catalog(language: str, place: places.Place | None = None) -> list[dict[str, Any]]:
    return [{"model": k, "category": m.category, "name": m.name["es" if language == "es" else "en"], "size": list(m.size),
             "mass": m.mass, "grabbable": m.loose and m.source != "actor", "actor": m.source == "actor", "sits": m.source == "actor" and m.sits}
            for k, m in models().items() if m.stands in ("table", "floor") and (place is None or usable(k, place))]


class Addition(Params):
    model: str = Field(max_length=52, description="Id de catálogo de scenes.demo_get(catalog=true)")
    id: str | None = Field(None, pattern=ID, min_length=1)
    near: str | None = Field(None, description="Id junto al que se busca espacio")
    position: Vec3 | None = Field(None, description="Centro de la base en mm. Se ajusta Z al apoyo")
    rotation: float | None = Field(None, ge=-360, le=360)
    behavior: Literal["wander", "stay", "sit"] | None = None


class MoveItem(Params):
    id: str = Field(pattern=ID, min_length=1)
    near: str | None = None
    position: Vec3 | None = None
    rotation: float | None = Field(None, ge=-360, le=360)
    behavior: Literal["wander", "stay", "sit"] | None = None


def _spot(ctx: Context, scene: DemoData, model: str, request: Addition | MoveItem, angle: float) -> Vec3:
    """No mover el diseño para hacer sitio. Primero la franja visible y luego anillos de huecos."""
    cx, cy = scene.center
    w, t = scene.bench
    place = places.get(scene.place, ctx.doc)
    table, floor = support(scene, place) == "table", models()[model].stands == "floor"
    rx, ry = _extent(model, angle)
    z = place.floor(scene.table_z, "table" if table else "ground") if floor else scene.table_z
    if floor:
        assert place.ground is not None
        half, deep = place.ground.room(scene.bench)
        left, right, front, back = cx - half, cx + half, cy + 160, cy + deep
    else:
        left, right, front, back = _edges(scene.center, scene.bench)
    baker = Baker(ctx.doc, ctx.geometry, SceneData(title="x", place=Place(kind="none")), {})
    lo, hi = baker.bounds(baker.home)
    occupied = [(cx, cy, w / 2, t * 0.62 + 3)] if floor and table else [(cx, cy, float(hi[0] - lo[0]) / 2, float(hi[1] - lo[1]) / 2)]
    # Los muebles y objetos fijos también ocupan, donde los pone el montador (places/stage.ts).
    size = (place.table if table and place.table else place.ground or place.table).size  # type: ignore[union-attr]
    for q in place.decor:
        if q.on == ("floor" if floor else "table"):
            x = q.at[0] + math.copysign(max(0.0, (w - size[0]) / 2), q.at[0]) if floor else q.at[0] * max(1.0, w / size[0])
            u, v = _extent(q.model, q.turn[2])
            occupied.append((cx + x, q.at[1] + (cy + t * 0.62 if q.edge == "back" else cy), u * q.scale, v * q.scale))
    origin = (cx, cy)
    if scene.hole and not floor:
        occupied.append((scene.hole[0], scene.hole[1], scene.hole[2] / 2, scene.hole[3] / 2))
    if request.near:
        other = next((q for q in [*scene.props, *scene.actors] if q.id == request.near), None)
        if not other:
            raise NotFound("object", request.near, [q.id for q in [*scene.props, *scene.actors]])
        origin = other.position[:2]
    for obj in scene.props:
        if abs(z - obj.position[2]) > 400:
            continue
        a, b = _extent(obj.model, obj.rotation[2], obj.size)
        occupied.append((*obj.position[:2], a, b))
    if floor:
        for actor in scene.actors:
            r = _extent(actor.model, 0)[0]
            x, y, dx, dy = actor.zone
            occupied.append((x, y, r + dx, r + dy))

    def available(x: float, y: float) -> bool:
        if not (left + rx <= x <= right - rx and front + ry <= y <= back - ry):
            return False
        return all(abs(x - a) >= rx + u + 9 or abs(y - b) >= ry + v + 9 for a, b, u, v in occupied)

    if request.position:
        choices = [request.position[:2]]
    else:
        step = 70 if floor else 24
        ox, oy = origin
        points = [(x, y) for y in range(math.ceil(front + ry), int(back - ry) + 1, step)
                  for x in range(math.ceil(left + rx), int(right - rx) + 1, step)]
        # A igual distancia, el lado orientado a la cámara.
        choices = sorted(points, key=lambda p: (math.hypot(p[0] - ox, p[1] - oy), p[1]))
    for x, y in choices:
        if available(x, y):
            return float(x), float(y), round(z + (0.2 if not floor else 0), 2)
    raise A3DError("place_full", "No hay sitio libre en ese punto.", hint="Omite position para buscar automáticamente o quita un objeto.")


def _change_one(ctx: Context, data: DemoData, language: str, p: DemoEditParams) -> str:
    place, lib = places.get(data.place, ctx.doc), models()
    entries = {v.id: v for v in [*data.actors, *data.props]}
    used = {*entries, *ctx.doc.parts, "block", *(f"edge_{i}" for i in range(4))}
    if p.add:
        req: Addition | MoveItem = p.add
        model = p.add.model
        if model not in lib or not usable(model, place):
            raise NotFound("model", model, [e["model"] for e in catalog(language, place)])
        did = p.add.id or next(f"{model}_{i}" for i in range(1, 1000) if f"{model}_{i}" not in used)
        if did in used:
            raise A3DError("demo_ids", "Ese identificador ya existe.", hint="Omite id para generar uno disponible.")
        previous = None
    else:
        did = p.remove or (p.move.id if p.move else "")
        if did not in entries:
            raise NotFound("object", did, list(entries))
        previous = entries[did]
        if previous.model in BASIC or lib[previous.model].stands not in ("table", "floor"):
            raise A3DError("design_prop", "Este objeto pertenece al mecanismo.", hint="Edita sus pasos y objetos juntos.")
        model = previous.model
        data.actors = [a for a in data.actors if a.id != did]
        data.props = [q for q in data.props if q.id != did]
        if p.remove:
            return did
        assert p.move is not None
        req = p.move
    if req.near and req.position:
        raise A3DError("placement", "Elige near o position.", hint="Para colocación automática basta near.")
    rotation = previous.rotation if isinstance(previous, DemoActor) else previous.rotation[2] if previous else -90 if lib[model].source == "actor" else 0
    angle = rotation if req.rotation is None else req.rotation
    if previous and not req.near and not req.position:
        req.position = previous.position
    try:
        pos = _spot(ctx, data, model, req, angle)
    except A3DError as exc:
        if exc.code != "place_full" or req.position or req.rotation is not None:
            raise
        angle += 90  # Lo largo que no cabe de frente puede caber de lado.
        pos = _spot(ctx, data, model, req, angle)
    if lib[model].source == "actor":
        behavior = req.behavior or (previous.behavior if isinstance(previous, DemoActor) else "wander")
        if not lib[model].sits and behavior == "sit":
            raise A3DError("actor_pose", "Este personaje no se sienta.", hint="Usa stay o wander.")
        data.actors.append(DemoActor(id=did, model=model, position=pos, rotation=angle, behavior=behavior,
                                     zone=(pos[0], pos[1], 160, 235)))
    else:
        if req.behavior:
            raise A3DError("actor_only", "Solo los personajes tienen comportamiento.", hint="Quita behavior.")
        data.props.append(library_prop(model, pos, language, did, angle))
    return did


class DemoEditParams(Params):
    add: Addition | None = None
    move: MoveItem | None = None
    remove: str | None = Field(None, pattern=ID, min_length=1)
    actors: list[DemoActor] | None = Field(None, max_length=8)
    place: str | None = Field(None, max_length=40, description="Cambia de lugar y vuelve a proponer")
    demo: str | None = Field(None, description="Si falta, la última")
    title: str | None = Field(None, min_length=1, max_length=120)
    props: list[DemoProp] | None = Field(None, max_length=24, description="Sustituye todos los objetos")
    buttons: list[DemoButton] | None = Field(None, max_length=8, description="Sustituye todos los botones")
    readouts: list[DemoReadout] | None = Field(None, max_length=6, description="Sustituye todas las cifras")
    screws: list[DemoScrew] | None = Field(None, max_length=8)
    anchors: list[str] | None = Field(None, max_length=200)
    camera: Camera | None = None
    assumptions: list[str] | None = Field(None, max_length=20)


@command("scenes.demo_edit", "Cambiar la demo", kind="edit", examples=[{
    "props": [{"id": "work", "name": "Tubo de latón", "model": "cylinder", "look": "brass", "size": [24, 24, 40], "position": [-25, 0, 24]}],
    "buttons": [{"id": "tighten", "text": "Aprieta", "text_back": "Afloja", "on": "p_moving", "steps": [{"do": "drive", "joint": "j_jaw", "value": -20, "max_force": 500}],
                 "back": [{"do": "drive", "joint": "j_jaw", "value": 5}]}],
    "readouts": [{"id": "force", "text": "Apriete", "kind": "contact", "a": ["work"], "b": ["p_plate_f"], "unit": "N"}]}])
def demo_edit(ctx: Context, p: DemoEditParams) -> dict[str, Any]:
    """add={model,near?}, move={id,position?} o remove=id: se coloca solo donde haya hueco. Lee modelos con scenes.demo_get(catalog=true).
    Cambia los objetos, botones o cifras de la demo guardada; las listas se sustituyen enteras y lo demás no cambia. Son datos, no código: cada botón es una
    lista de pasos (drive, spin, free, pull) con esfuerzo limitado. Con scenes.demo_get lees la actual. Vuelve a abrirla con scenes.demo para que la física lo recoja."""
    item = _get(ctx.doc, p.demo)
    given = {k: v for k, v in p.model_dump(exclude={"demo", "add", "remove", "move"}).items() if v is not None}
    base = item["data"]
    if p.place and p.place != base.get("place", "workshop"):
        base = propose(ctx, item["language"], p.place).model_dump(mode="json")
    data = DemoData.model_validate({**base, **given})
    count = sum(v is not None for v in (p.add, p.move, p.remove))
    if count > 1 or (count and (p.props is not None or p.actors is not None)):
        raise A3DError("demo_operation", "Elige una sola edición.", hint="Usa add, move o remove en llamadas sucesivas.")
    affected = _change_one(ctx, data, item["language"], p) if count else None
    _save(ctx, item["id"], DemoData.model_validate(data.model_dump()), item["author"], False, item["language"])
    info = summary(demos(ctx.doc)[item["id"]], ctx.doc)
    return {**info, "affected": affected}


class CatalogRef(Params):
    demo: str | None = None
    catalog: bool = Field(False, description="Lista de modelos que caben en ese lugar: categoría, tamaño mm, masa kg y agarre")
    language: Literal["es", "en"] = "es"


class DemoRef(Params):
    demo: str | None = Field(None, description="Si falta, la última")


@command("scenes.demo_get", "Leer la demo", blocking=True)
def demo_get(ctx: Context, p: CatalogRef) -> dict[str, Any]:
    """Con catalog=true lees el catálogo para add y move. La demo entera, con todos sus datos: objetos, botones, cifras, calzo, banco y lo que se ha supuesto."""
    if p.catalog:
        item = demos(ctx.doc) and _get(ctx.doc, p.demo)
        return {"catalog": catalog(p.language, places.get(item["data"].get("place", "workshop"), ctx.doc) if item else None)}
    item = _get(ctx.doc, p.demo)
    return {"id": item["id"], "author": item["author"], "changed": item["design"] != design_key(ctx.doc), **item["data"]}


@command("scenes.demo_delete", "Borrar la demo", kind="edit")
def demo_delete(ctx: Context, p: DemoRef) -> dict[str, Any]:
    """Borra una demo guardada. No toca las piezas. Se puede deshacer."""
    item = _get(ctx.doc, p.demo)
    ctx.doc.ext["scenes"] = {**ctx.doc.ext["scenes"], "demos": {k: v for k, v in demos(ctx.doc).items() if k != item["id"]}}
    return {"deleted": item["id"]}


class PlacesParams(Params):
    place: str | None = Field(None, max_length=40, description="Da su hoja entera, para copiarla o partir de ella")
    demo: str | None = Field(None, description="Da todo lo que hace falta para dibujar esa demo")


@command("scenes.places", "Lugares para la demo", examples=[{}, {"place": "workshop"}])
def list_places(ctx: Context, p: PlacesParams) -> dict[str, Any]:
    """Lugares donde poner la demo, con lo que hay en cada uno. Se elige con scenes.demo(place=id); con scenes.place_save haces uno a partir de otro."""
    if p.demo:
        d = DemoData.model_validate(_get(ctx.doc, p.demo)["data"])
        sheet = places.get(d.place, ctx.doc)
        used = {q.model for q in [*sheet.decor, *d.props, *d.actors]} & set(models())
        return {"sheet": sheet.model_dump(mode="json"), "on": support(d, sheet), "materials": materials(), "skies": skies(),
                "models": {k: models()[k].model_dump(mode="json", exclude={"shapes"}) for k in sorted(used)}}
    if p.place:
        return {"sheet": places.get(p.place, ctx.doc).model_dump(mode="json", exclude_defaults=True)}
    out = []
    for k in places.names(ctx.doc):
        s = places.get(k, ctx.doc)
        out.append({"id": k, "name": s.name, "custom": k not in places.shipped(), "floor": s.walkable,
                    "items": {x.id: getattr(x, "model", None) or getattr(x, "kind", "") for x in [*s.build, *s.decor, *s.loose, *s.cast]}})
    return {"places": out}


class PlaceSave(Params):
    id: str = Field(pattern=ID, min_length=1, max_length=40)
    sheet: dict[str, Any] | None = Field(description="Hoja con lo que cambia respecto a `like`. null = borrar el lugar")


@command("scenes.place_save", "Guardar un lugar propio", kind="edit", examples=[{
    "id": "clean_shop", "sheet": {"like": "workshop", "without": ["lamp", "oil_can"], "name": {"es": "Taller despejado", "en": "Clean workshop"},
                                  "decor": [{"id": "laptop", "model": "laptop", "at": [-270, -190, 0], "turn": [0, 0, 20]}]}}])
def place_save(ctx: Context, p: PlaceSave) -> dict[str, Any]:
    """Guarda en el proyecto un lugar hecho con datos: `like` dice de cuál parte, `without` qué ids quita y lo demás cambia o añade por id.
    mm desde el centro del diseño; en `decor`, Y desde el borde del fondo. Mira una hoja con scenes.places(place=id)."""
    if p.id in places.shipped():
        raise A3DError("place_taken", f"«{p.id}» es un lugar de Agent3D.", hint="Usa otro id y parte de él con `like`.")
    mine = {k: v for k, v in places.custom(ctx.doc).items() if k != p.id}
    items = demos(ctx.doc)
    if p.sheet is None:
        if p.id not in places.custom(ctx.doc):
            raise NotFound("place", p.id, list(places.custom(ctx.doc)))
        if any(v["data"].get("place") == p.id for v in items.values()) or any(v.get("like") == p.id for v in mine.values()):
            raise A3DError("place_used", f"«{p.id}» se usa en una demo o en otro lugar.", hint="Borra antes lo que lo usa.")
    else:
        if len(mine) >= MAX_DEMOS:
            raise A3DError("too_many", f"Hay {MAX_DEMOS} lugares propios. Borra alguno antes.")
        places.build(p.id, p.sheet, ctx.doc)
        mine[p.id] = p.sheet
        # Las demos que nadie retocó se vuelven a proponer con el lugar nuevo.
        items = {k: {**v, "design": ""} if v["auto"] and v["data"].get("place") == p.id else v for k, v in items.items()}
    ctx.doc.ext["scenes"] = {**ctx.doc.ext.get("scenes", {}), "places": mine, "demos": items}
    for k in mine:  # Si otro lugar partía de este, tiene que seguir valiendo.
        places.get(k, ctx.doc)
    return {"places": list(mine), "saved": p.sheet is not None}


class PressParams(Params):
    button: str | None = None
    play: bool | None = Field(None, description="Sin `button`: true pone el diseño a hacer su movimiento sin parar; false lo detiene donde esté")

    @model_validator(mode="after")
    def _one(self) -> PressParams:
        if (self.button is None) == (self.play is None):
            raise ValueError("indica `button` o `play`")
        return self


class Cycle:
    """El movimiento propio del diseño, seguido: cada botón y su vuelta. Lo que tira de algo queda fuera: es una prueba, no su trabajo."""

    REST, SPIN = 0.5, 4.0  # s: parada entre dos movimientos, y lo que se deja girando lo que gira sin parar

    def __init__(self, buttons: list[DemoButton], live: Live | None = None) -> None:
        """Con `live` se deja fuera lo que ahora no se puede accionar, como una junta entre piezas que ya van unidas."""
        moves = lambda s: s.do != "pull" and (live is None or (s.joint in live.jm and live.jm[s.joint].actuator >= 0))  # noqa: E731
        ways = [(b, back, steps) for b in buttons if all(moves(s) for s in [*b.steps, *b.back])
                for back, steps in ((False, b.steps), (True, b.back)) if steps]
        self.steps = [(b, back, s, n == len(steps) - 1) for b, back, steps in ways for n, s in enumerate(steps)]
        # Si lo único que hace es girar, no se para: gira.
        self.endless = len({b.id for b, *_ in self.steps}) == 1 and any(s.do == "spin" for _, _, s, _ in self.steps)
        self.at, self.until, self.playing = 0, 0.0, False

    def play(self, live: Live) -> None:
        if not self.playing:  # Pedirlo dos veces no se salta el movimiento en curso
            self.playing, self.until = True, 0.0

    def pause(self, live: Live) -> None:
        """Se queda donde está, sujeto, y sigue desde ahí."""
        if self.playing:
            self.playing = False
            self.at = (self.at - 1) % len(self.steps)
            for jid in {s.joint for _, _, s, _ in self.steps if s.joint}:
                jm = live.jm[jid]
                if live.b.model.actuator_gainprm[jm.actuator, 0]:
                    live.drives.pop(jid, None)
                    live._hold(jid, float(live.b.data.qpos[jm.qpos[0]]), 0.05, float(live.b.model.actuator_forcerange[jm.actuator, 1]))

    def tick(self, live: Live) -> None:
        now = float(live.b.data.time)
        if not self.playing or now < self.until:
            return
        button, back, step, last = self.steps[self.at]
        self.at = (self.at + 1) % len(self.steps)
        _step(live, None, step)
        if button.back:
            (live.on.discard if back else live.on.add)(button.id)
        spin = step.do == "spin"
        self.until = math.inf if spin and self.endless else now + (self.SPIN if spin else step.seconds) + (self.REST if last else 0)


@command("scenes.demo_press", "Pulsar un botón de la demo", kind="control", blocking=True, examples=[{"button": "tighten"}])
def demo_press(ctx: Context, p: PressParams) -> dict[str, Any]:
    """Pulsa un botón de la demo abierta y espera a que acabe. Si el botón tiene dos sentidos, la segunda pulsación hace el contrario. Devuelve las cifras (`meters`),
    lo que se movió y, si tiraba de algo, `held`: true si aguantó en su sitio, con la fuerza máxima del tirón en `peak_pull_N`.
    Con `play` en vez de `button` se ve funcionar solo, sin parar, hasta play=false o hasta que se pulse un botón."""
    live = current(ctx.app)
    if live.staging is None:
        raise A3DError("demo_closed", "No hay ninguna demo abierta.", status=409, hint="Ábrela con scenes.demo.")
    d = DemoData.model_validate(_get(live.doc if live.staging.scene in demos(live.doc) else ctx.doc, live.staging.scene)["data"])
    if p.play is not None:
        cycle = live.cycle or Cycle(d.buttons, live)
        if not cycle.steps:
            raise A3DError("nothing_to_play", "Este diseño no tiene ningún movimiento propio que enseñar.", status=409,
                           hint="Dale juntas móviles, o añade botones con scenes.demo_edit.")

        def switch() -> None:
            live.cycle = cycle
            (cycle.play if p.play else cycle.pause)(live)
            live.paused = live.paused and not p.play

        live.order(switch)
        return {"playing": cycle.playing}
    button = next((b for b in d.buttons if b.id == p.button), None)
    if button is None:
        raise NotFound("button", p.button, [b.id for b in d.buttons])
    reverse = bool(button.back) and button.id in live.on
    out: dict[str, Any] = {}
    held: bool | None = None
    peak = 0.0
    for step in button.back if reverse else button.steps:
        before = live.index.get(step.target or "", -1)
        grips: list[Any] = []

        def act(step: DemoStep = step, grips: list[Any] = grips) -> None:
            live.cycle = None  # Quien pulsa un botón toma el mando.
            _step(live, ctx.actor, step)
            if button.back:
                (live.on.discard if reverse else live.on.add)(button.id)
            if step.do == "pull":
                grips.append(live.grips[ctx.actor])

        out = live.order(act, step.seconds)
        if step.do == "pull" and before >= 0 and step.by:
            moved = next((m["moved_mm"] for m in out.get("moved", []) if m["part"] == step.target), 0.0)
            held, peak = moved < max(3.0, 0.1 * float(np.linalg.norm(step.by))), max(peak, grips[0].peak if grips else 0.0)
    if held is not None:
        out |= {"held": held, "peak_pull_N": round(peak, 1)}
    return {"button": button.id, "reversed": reverse, **out}


def _step(live: Live, actor: Any, s: DemoStep) -> None:
    if s.do == "pull":
        live.grab(s.target or "", actor, None, None, s.by, None, s.strength, s.seconds, False, s.target not in live.doc.parts)
        return
    jid = s.joint or ""
    if jid not in live.jm or live.jm[jid].actuator < 0:
        raise A3DError("joint_motor", "Esa junta no se puede accionar.")
    j = live.doc.joints[jid]
    effort = s.max_force or (j.motor.max_force if j.motor else None) or EFFORT[DOFS[j.type][0]]
    if s.do == "drive":
        live._hold(jid, (s.value or 0) * live._unit(jid), s.seconds * 0.8, effort)
    elif s.do == "spin":
        live.spin(jid, (s.speed or 0) * live._unit(jid), effort)
    else:
        live._mute(jid)
