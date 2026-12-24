"""Demo en vivo: el conjunto abierto, puesto en un taller y funcionando con física, con botones y objetos que se pueden coger.

Se guarda en `doc.ext["scenes"]["demos"]` como datos explícitos (qué hay, dónde y qué hace cada botón), nunca código.
El movimiento sale siempre de la física en vivo (motion/live.py): los objetos entran en el cálculo, pero no en el documento como piezas.
El lugar es decorado: la interfaz lo dibuja a partir de `place`, `bench` y `table_z`.
"""

from __future__ import annotations

import json
import math
from functools import lru_cache
from pathlib import Path
from typing import Any, Literal

import numpy as np
from pydantic import Field, model_validator

from ...core.bus import Context, Params, command
from ...core.errors import A3DError, NotFound
from ...core.models import Camera, Document, Joint, Vec3
from ...core.project import new_id
from ..motion.kinematics import DOFS, WORLD, Mechanism, limits_of
from ..motion.live import EFFORT, Live, Meter, Staging, StartParams, current, launch
from ..motion.mjc import Coupling, Extra
from ..motion.shapes import quat
from ..motion.simulate import design_key
from . import examples
from .bake import Baker
from .props import euler, unit
from .schema import ID, Place, SceneData

MODELS: dict[str, dict[str, Any]] = json.loads((Path(__file__).parent / "models.json").read_text(encoding="utf-8"))
Model = Literal["box", "cylinder", "sphere", "screwdriver", "tape_measure", "tape_roll", "wrench", "hammer",
                "pot", "watering_can", "garden_ball", "gloves", "trowel", "rosemary", "aloe", "bench", "chair"]
Look = Literal["wood", "steel", "brass", "rubber", "plastic"]
# Densidad (kg/m³) y rozamiento de cada acabado, para los objetos de forma sencilla.
LOOKS: dict[str, tuple[float, float]] = {"wood": (650, 0.45), "steel": (7850, 0.35), "brass": (8500, 0.35), "rubber": (1100, 0.9), "plastic": (1150, 0.4)}
GRIP = 800.0  # N que se suponen al apretar una mordaza a mano
PULL = 150.0  # N de un tirón fuerte con una mano
MAX_DEMOS = 20

TEXT = {
    "es": {
        "garden": "{name} en el jardín", "title": "{name} en el taller", "work": "Taco de madera", "tighten": "Aprieta", "loosen": "Afloja", "pull": "Tira del taco", "force": "Apriete", "gap": "Apertura",
        "tug": "Tirón", "start": "Ponlo en marcha", "stop": "Páralo", "turn": "Gira", "push": "Empuja", "open": "Mueve", "back": "Vuelve", "speed": "Giro", "stroke": "Carrera", "position": "Posición", "angle": "Ángulo",
        "ball": "Bola de acero", "block": "Taco suelto", "screwdriver": "Destornillador", "wrench": "Llave combinada", "tape_roll": "Rollo de cinta", "tape_measure": "Cinta métrica", "hammer": "Martillo de peña",
        "a_grip": "Se supone que la mano aprieta hasta {n} N; el diseño no lo dice.", "a_pitch": "Se supone que el husillo avanza {n} mm por vuelta y que la rosca patina por encima de 1500 N: el diseño no lo dice.",
        "a_work": "El taco de {n} mm es de pino (650 kg/m³) y no forma parte del diseño.", "a_anchor": "«{part}» está sujeta al banco.", "a_effort": "Las juntas sin motor se accionan con un esfuerzo corriente: 5 N·m o 300 N.",
    },
    "en": {
        "garden": "{name} in the garden", "title": "{name} in the workshop", "work": "Wooden block", "tighten": "Tighten", "loosen": "Loosen", "pull": "Pull the block", "force": "Clamping", "gap": "Opening",
        "tug": "Pull", "start": "Start it", "stop": "Stop it", "turn": "Turn", "push": "Push", "open": "Move", "back": "Back", "speed": "Speed", "stroke": "Stroke", "position": "Position", "angle": "Angle",
        "ball": "Steel ball", "block": "Loose block", "screwdriver": "Screwdriver", "wrench": "Combination wrench", "tape_roll": "Tape roll", "tape_measure": "Tape measure", "hammer": "Cross-peen hammer",
        "a_grip": "The hand is assumed to clamp with up to {n} N; the design does not say.", "a_pitch": "The screw is assumed to advance {n} mm per turn and to slip above 1500 N: the design does not say.",
        "a_work": "The {n} mm block is pine (650 kg/m³) and is not part of the design.", "a_anchor": "“{part}” is fixed to the bench.", "a_effort": "Joints without a motor are driven with ordinary effort: 5 N·m or 300 N.",
    },
}


# --- Datos --------------------------------------------------------------------------------------


class DemoProp(Params):
    """Objeto que comparte escena con el conjunto. Tiene masa y rozamiento, y se puede coger, pero no es una pieza."""

    id: str = Field(pattern=ID, min_length=1)
    name: str = Field(min_length=1, max_length=80)
    model: Model = Field("box", description="box, cylinder (eje Z) y sphere usan `size` y `look`; los demás son modelos con su tamaño y su masa reales")
    size: Vec3 = Field((40, 40, 40), description="mm. En cylinder [diámetro, diámetro, alto]; en sphere manda el primero. Los modelos no lo usan")
    look: Look = Field("wood", description="Acabado y densidad de box, cylinder y sphere")
    position: Vec3 = Field(description="mm del mundo: centro de su base")
    rotation: Vec3 = Field((0, 0, 0), description="grados alrededor de X, Y y Z del mundo, en ese orden")
    mass: float | None = Field(None, gt=0, le=200, description="kg; si falta, la de su material")
    friction: float | None = Field(None, ge=0, le=2)
    fixed: bool = Field(False, description="Clavado en el sitio: no se puede coger")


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


# El tamaño incluye asas y hojas. La base de choque de cada planta es la maceta.
# id, categoría, español, inglés, volumen envolvente en mm, kg, se puede coger.
CATALOG = {
    "pot": ("garden", "Maceta de barro", "Clay pot", (116, 116, 103), 0.58, True),
    "watering_can": ("garden", "Regadera", "Watering can", (263, 110, 157), 0.48, True),
    "gloves": ("garden", "Guantes", "Gloves", (156, 174, 34), 0.14, True),
    "trowel": ("tools", "Pala de jardín", "Garden trowel", (232, 62, 30), 0.21, True),
    "garden_ball": ("toys", "Pelota", "Ball", (104, 104, 104), 0.22, True),
    "rosemary": ("plants", "Romero", "Rosemary", (188, 188, 267), 0.95, True),
    "aloe": ("plants", "Sábila", "Aloe", (250, 250, 267), 1.1, True),
    "bench": ("furniture", "Banco", "Bench", (1360, 560, 865), 32, False),
    "chair": ("furniture", "Silla", "Chair", (470, 560, 865), 7, False),
}


def garden_prop(model: Model, position: Vec3, language: str, did: str, angle: float = 0) -> DemoProp:
    _, es, en, size, mass, loose = CATALOG[model]
    return DemoProp(id=did, name=es if language == "es" else en, model=model, size=size, position=position,
                    rotation=(0, 0, angle), fixed=not loose, mass=mass)


DemoPlace = Literal["workshop", "garden"]


class DemoActor(Params):
    """Movimiento ilustrado. La zona se da como centro, semiejes X e Y en milímetros."""
    id: str = Field(pattern=ID, min_length=1)
    model: Literal["cat", "dog", "gardener"]
    position: Vec3
    rotation: float = Field(-90, ge=-360, le=360, description="Grados alrededor de Z")
    behavior: Literal["wander", "stay", "sit"] = "wander"
    zone: tuple[float, float, float, float] = Field(description="x, y, semiancho y semifondo en mm")

    @model_validator(mode="after")
    def inside(self) -> DemoActor:
        x, y, w, h = self.zone
        if not (0 < w <= 20000 and 0 < h <= 20000 and abs(self.position[0] - x) <= w and abs(self.position[1] - y) <= h):
            raise ValueError("Pon al personaje dentro de su zona.")
        return self


def cast(center: tuple[float, float], z: float, bench: tuple[float, float]) -> list[DemoActor]:
    x, y = center
    half = bench[0] / 2
    result = []
    for model, dx, dy, turn in [("cat", -half - 438, 530, -43), ("dog", half + 525, 664, -116), ("gardener", -half - 1400, 860, -62)]:
        result.append(DemoActor(id=model, model=model, position=(x + dx, y + dy, z), rotation=turn,
                                zone=(x + dx, y + dy, 188, 304)))
    return result


class DemoData(Params):
    actors: list[DemoActor] = Field([], max_length=8)
    title: str = Field(min_length=1, max_length=120)
    place: DemoPlace = "workshop"
    table_z: float = Field(description="Altura del banco, mm del mundo")
    center: tuple[float, float] = Field((0, 0), description="mm: dónde queda el conjunto en el banco")
    bench: tuple[float, float] = Field((1900, 800), description="mm: largo y fondo del banco")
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
    if d.actors and d.place != "garden":
        raise A3DError("actor_place", "Los personajes necesitan el jardín.", hint="Elige place=garden.")
    for actor in d.actors:
        if actor.model == "gardener" and actor.behavior == "sit":
            raise A3DError("actor_pose", "La jardinera necesita estar de pie.", hint="Usa stay o wander.")
        if not all(math.isfinite(v) for v in [*actor.position, *actor.zone]):
            raise A3DError("actor_zone", "La zona necesita coordenadas finitas.")
    if d.place != "garden" and any(p.model in CATALOG for p in d.props):
        raise A3DError("garden_needed", "Estos modelos son del jardín.", hint="Abre place=garden.")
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


@lru_cache(maxsize=1)
def _hulls() -> dict[str, list[tuple[str, Any, tuple[float, float, float]]]]:
    return {k: [("hull", h, (0.0, 0.0, 0.0)) for h in m["hulls"]] for k, m in MODELS.items() if "hulls" in m}


def _extra(p: DemoProp) -> Extra:
    x, y, z = p.size
    if p.model in CATALOG:
        _, _, _, (x, y, z), mass, _ = CATALOG[p.model]
        mu = 0.65
        shapes: list[tuple[str, Any, tuple[float, float, float]]]
        if p.model == "garden_ball":
            shapes = [("sphere", 52, (0, 0, 52))]
        elif p.model in ("pot", "rosemary", "aloe"):
            shapes = [("cylinder", (56, 103), (0, 0, 51.5))]
        elif p.model == "watering_can":
            shapes = [("cylinder", (54, 100), (0, 0, 50)), ("box", (66, 13, 60), (-70, 0, 53)),
                      ("box", (106, 24, 44), (93, 0, 73)), ("box", (80, 14, 50), (0, 0, 125))]
        else:
            shapes = [("box", (x, y, z), (0, 0, z / 2))]
    elif p.model in MODELS:
        shapes, mass, mu = _hulls()[p.model], MODELS[p.model]["mass"], 0.45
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
    return Staging(did, extras, [Coupling(c.slide, c.turn, c.pitch) for c in d.screws],
                   [Meter(r.id, r.kind, r.joint, r.scale, r.offset, frozenset(r.a), frozenset(r.b)) for r in d.readouts], d.table_z)


# --- Proponer una demo --------------------------------------------------------------------------


def surface(place: DemoPlace, span: np.ndarray) -> tuple[float, float]:
    if place == "garden":
        if max(span) > 600:
            return max(3200, float(span[0]) + 1600), max(3000, float(span[1]) * 1.5 + 1400)
        return 1600, 840
    return float(max(1900, span[0] * 2.4)), float(max(800, span[1] * 2.6 + 260))


def propose(ctx: Context, language: str, place: DemoPlace = "workshop") -> DemoData:
    doc, say = ctx.doc, TEXT[language]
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
        base_lo, base_hi = _footprint(baker, grounded, float(lo[2]))
        inset = min(6.0, float((base_hi - base_lo).min()) * 0.08)
        size = np.maximum(base_hi - base_lo - 2 * inset, 12)
        table = float(lo[2]) - rise
        block = DemoBlock(position=(*((base_lo + base_hi) / 2).round(1).tolist(), round(table, 2)), size=(*size.round(1).tolist(), round(rise, 2)))
    center = ((lo + hi) / 2)[:2].round(1)
    span = (hi - lo)[:2]
    if place == "workshop":
        props += _around(say, center, span, table, int(design_key(doc)[:4], 16) if design_key(doc)[:4].isalnum() else 0)
    else:
        for model, x, y in [("rosemary", -291, 151), ("garden_ball", 199, 123), ("trowel", -256, -58),
                            ("gloves", 398, 70), ("watering_can", -567, 214), ("pot", 630, 150)]:
            direction = -1 if x < 0 else 1
            at = (float(center[0]) + x + direction * max(0.0, float(span[0]) / 2 - 123),
                  float(center[1]) + y + max(0.0, float(span[1]) / 2 - 70), round(table + 0.3, 2))
            props.append(garden_prop(model, at, language, model, {"trowel": 14, "watering_can": 55}.get(model, 0)))
    bench = surface(place, span)
    actors = cast(tuple(center.tolist()), round(table, 2) - (750 if bench[0] == 1600 else 0), bench) if place == "garden" else []
    return DemoData(
        place=place, actors=actors, title=say["title" if place == "workshop" else "garden"].format(name=doc.name)[:120], table_z=round(table, 2), center=tuple(center.tolist()),
        bench=bench, block=block, anchors=anchors,
        props=props, buttons=buttons, readouts=readouts, screws=screws, assumptions=assumptions)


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
    chosen = (motors or sorted(free, key=volume, reverse=True))[:1 if mech.cuts else 3]
    for n, j in enumerate(chosen):
        spins, lim = DOFS[j.type][0] == "r", limits_of(j)[0]
        effort = (j.motor.max_force if j.motor else None) or EFFORT["r" if spins else "t"]
        if lim:
            far = lim.upper if abs(lim.upper - j.value[0] if j.value else lim.upper) >= abs(lim.lower - (j.value[0] if j.value else 0)) else lim.lower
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


def _footprint(baker: Baker, grounded: set[str], z: float) -> tuple[np.ndarray, np.ndarray]:
    """Rectángulo en el que el conjunto se apoya."""
    rows = []
    for p in grounded:
        m = baker.home[baker.index[p]]
        q = baker.points(p) @ m[:3, :3].T + m[:3, 3]
        rows.append(q[q[:, 2] < z + 4][:, :2])
    q = np.vstack(rows)
    return q.min(axis=0), q.max(axis=0)


def _around(say: dict[str, str], center: np.ndarray, span: np.ndarray, z: float, seed: int) -> list[DemoProp]:
    """Utillaje suelto a mano, alrededor del conjunto y sin taparlo."""
    w, d = max(float(span[0]) / 2, 40), max(float(span[1]) / 2, 30)
    at = lambda x, y: (round(float(center[0]) + x, 1), round(float(center[1]) + y, 1), round(z + 0.2, 2))  # noqa: E731
    return [
        DemoProp(id="screwdriver", name=say["screwdriver"], model="screwdriver", position=at(w + 128, -d - 52), rotation=(0, 0, 196)),
        DemoProp(id="wrench", name=say["wrench"], model="wrench", position=at(-w - 78, -d - 62), rotation=(0, 0, 24)),
        DemoProp(id="tape_roll", name=say["tape_roll"], model="tape_roll", position=at(-w - 60, d + 78)),
        DemoProp(id="ball", name=say["ball"], model="sphere", size=(22, 22, 22), look="steel", position=at(w + 46, -d + 2)),
        DemoProp(id="hammer", name=say["hammer"], model="hammer", position=at(w + 150, d + 70), rotation=(0, 0, -24)),
        DemoProp(id="block_a", name=say["block"], model="box", size=(62, 30, 30), look="wood", position=at(-w - 66, -d + 26), rotation=(0, 0, -34)),
    ]


# --- Comandos -----------------------------------------------------------------------------------


class DemoParams(Params):
    actors: list[DemoActor] | None = Field(None, max_length=8)
    place: DemoPlace | None = None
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
        session.mode = "demo"
        ctx.app.set_session(session, ctx.actor)
    ctx.emit("scenes.demo", {"demo": item["id"], "live": info["live"]})
    return {**holder, "live": info["live"], "notes": info["notes"], "basis": "simulated"}


PETS = {
    "cat": ("pets", "Gato atigrado", "Tabby cat", (790, 160, 390), 4.6, False),
    "dog": ("pets", "Border collie", "Border collie", (1210, 240, 590), 19, False),
    "gardener": ("people", "Jardinera", "Gardener", (430, 590, 1675), 67, False),
}
ACTOR_SPACE = {"cat": 310, "dog": 490, "gardener": 346}


def catalog(language: str) -> list[dict[str, Any]]:
    return [{"model": k, "category": category, "name": es if language == "es" else en, "size": list(size),
             "mass": mass, "grabbable": loose, "actor": k in PETS}
            for k, (category, es, en, size, mass, loose) in (CATALOG | PETS).items()]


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


def _extent(model: str, heading: float) -> tuple[float, float]:
    if model in PETS:
        return ACTOR_SPACE[model], ACTOR_SPACE[model]
    w, t, _ = CATALOG[model][3]
    if w == t:
        return w / 2, t / 2
    a = math.radians(heading)
    u, v = abs(math.cos(a)), abs(math.sin(a))
    return (w * u + t * v) / 2, (w * v + t * u) / 2


def _spot(ctx: Context, scene: DemoData, model: str, request: Addition | MoveItem, angle: float) -> Vec3:
    """No mover el diseño para hacer sitio. Primero la franja visible y luego anillos de huecos."""
    cx, cy = scene.center
    w, t = scene.bench
    floor = model in PETS or model in ("chair", "bench")
    table = w == 1600
    rx, ry = _extent(model, angle)
    z = scene.table_z - (750 if floor and table else 0)
    if floor:
        left, right = cx - max(3050, w / 2 + 1500), cx + max(3050, w / 2 + 1500)
        front, back = cy + 160, cy + max(2140, t * 0.62 + 800)
    else:
        left, right, front, back = cx - w / 2, cx + w / 2, cy - t * 0.38 + 14, cy + t * 0.62 - 116
    baker = Baker(ctx.doc, ctx.geometry, SceneData(title="x", place=Place(kind="none")), {})
    lo, hi = baker.bounds(baker.home)
    occupied = [(cx, cy, w / 2, 524)] if floor and table else [(cx, cy, float(hi[0] - lo[0]) / 2, float(hi[1] - lo[1]) / 2)]
    origin = (cx, cy)
    if request.near:
        other = next((q for q in [*scene.props, *scene.actors] if q.id == request.near), None)
        if not other:
            raise NotFound("object", request.near, [q.id for q in [*scene.props, *scene.actors]])
        origin = other.position[:2]
    for obj in scene.props:
        if abs(z - obj.position[2]) > 400:
            continue
        a, b = _extent(obj.model, obj.rotation[2]) if obj.model in CATALOG else (obj.size[0] / 2, obj.size[1] / 2)
        occupied.append((*obj.position[:2], a, b))
    if floor:
        for actor in scene.actors:
            r = ACTOR_SPACE[actor.model]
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
    raise A3DError("garden_full", "No hay sitio libre en ese punto.", hint="Omite position para buscar automáticamente o quita un objeto.")


def _change_one(ctx: Context, data: DemoData, language: str, p: DemoEditParams) -> str:
    if data.place != "garden":
        raise A3DError("garden_needed", "Abre el jardín para usar el catálogo.", hint="Usa place=garden.")
    entries = {v.id: v for v in [*data.actors, *data.props]}
    used = {*entries, *ctx.doc.parts, "block", *(f"edge_{i}" for i in range(4))}
    if p.add:
        req: Addition | MoveItem = p.add
        model = p.add.model
        if model not in CATALOG and model not in PETS:
            raise NotFound("model", model, [*CATALOG, *PETS])
        did = p.add.id or next(f"{model}_{i}" for i in range(1, 1000) if f"{model}_{i}" not in used)
        if did in used:
            raise A3DError("demo_ids", "Ese identificador ya existe.", hint="Omite id para generar uno disponible.")
        previous = None
    else:
        did = p.remove or (p.move.id if p.move else "")
        if did not in entries:
            raise NotFound("object", did, list(entries))
        previous = entries[did]
        if previous.model not in CATALOG and previous.model not in PETS:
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
    rotation = previous.rotation if isinstance(previous, DemoActor) else previous.rotation[2] if previous else -90 if model in PETS else 0
    angle = rotation if req.rotation is None else req.rotation
    if previous and not req.near and not req.position:
        req.position = previous.position
    pos = _spot(ctx, data, model, req, angle)
    if model in PETS:
        behavior = req.behavior or (previous.behavior if isinstance(previous, DemoActor) else "wander")
        if model == "gardener" and behavior == "sit":
            raise A3DError("actor_pose", "La jardinera necesita estar de pie.", hint="Usa stay o wander.")
        data.actors.append(DemoActor(id=did, model=model, position=pos, rotation=angle, behavior=behavior,
                                     zone=(pos[0], pos[1], 160, 235)))
    else:
        if req.behavior:
            raise A3DError("actor_only", "Solo los personajes tienen comportamiento.", hint="Quita behavior.")
        data.props.append(garden_prop(model, pos, language, did, angle))
    return did


class DemoEditParams(Params):
    add: Addition | None = None
    move: MoveItem | None = None
    remove: str | None = Field(None, pattern=ID, min_length=1)
    actors: list[DemoActor] | None = Field(None, max_length=8)
    place: DemoPlace | None = None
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
    """En el jardín, add={model,near?}, move={id,position?} o remove=id. Lee modelos con scenes.demo_get(catalog=true).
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
    catalog: bool = Field(False, description="Lista de modelos, categorías, tamaño mm, masa kg y agarre")
    language: Literal["es", "en"] = "es"


class DemoRef(Params):
    demo: str | None = Field(None, description="Si falta, la última")


@command("scenes.demo_get", "Leer la demo", blocking=True)
def demo_get(ctx: Context, p: CatalogRef) -> dict[str, Any]:
    """Con catalog=true lees el catálogo para add y move. La demo entera, con todos sus datos: objetos, botones, cifras, calzo, banco y lo que se ha supuesto."""
    if p.catalog:
        return {"catalog": catalog(p.language)}
    item = _get(ctx.doc, p.demo)
    return {"id": item["id"], "author": item["author"], "changed": item["design"] != design_key(ctx.doc), **item["data"]}


@command("scenes.demo_delete", "Borrar la demo", kind="edit")
def demo_delete(ctx: Context, p: DemoRef) -> dict[str, Any]:
    """Borra una demo guardada. No toca las piezas. Se puede deshacer."""
    item = _get(ctx.doc, p.demo)
    ctx.doc.ext["scenes"] = {**ctx.doc.ext["scenes"], "demos": {k: v for k, v in demos(ctx.doc).items() if k != item["id"]}}
    return {"deleted": item["id"]}


class PressParams(Params):
    button: str


@command("scenes.demo_press", "Pulsar un botón de la demo", kind="control", blocking=True, examples=[{"button": "tighten"}])
def demo_press(ctx: Context, p: PressParams) -> dict[str, Any]:
    """Pulsa un botón de la demo abierta y espera a que acabe. Si el botón tiene dos sentidos, la segunda pulsación hace el contrario. Devuelve las cifras (`meters`),
    lo que se movió y, si tiraba de algo, `held`: true si aguantó en su sitio, con la fuerza máxima del tirón en `peak_pull_N`."""
    live = current(ctx.app)
    if live.staging is None:
        raise A3DError("demo_closed", "No hay ninguna demo abierta.", status=409, hint="Ábrela con scenes.demo.")
    d = DemoData.model_validate(_get(live.doc if live.staging.scene in demos(live.doc) else ctx.doc, live.staging.scene)["data"])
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
            _step(live, ctx, step)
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


def _step(live: Live, ctx: Context, s: DemoStep) -> None:
    if s.do == "pull":
        live.grab(s.target or "", ctx.actor, None, None, s.by, None, s.strength, s.seconds, False, s.target not in live.doc.parts)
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
