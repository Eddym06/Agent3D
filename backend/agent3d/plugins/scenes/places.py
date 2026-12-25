"""Hojas de lugar: qué hay en un entorno y dónde, como datos. La interfaz las monta (frontend/src/plugins/scenes/places) y la física toma de ellas las superficies.

Medidas en mm desde el centro del diseño: X a la derecha, Y hacia el fondo, Z arriba desde la superficie. Una hoja puede partir de otra con `like`,
quitarle cosas con `without` y cambiar solo lo que nombre. Si hace falta código para un lugar, falta una pieza en la biblioteca.
"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any, Literal

from pydantic import Field, ValidationError, model_validator

from ...core.errors import A3DError, NotFound
from ...core.models import Document
from .library import Strict, materials, models, skies

HERE = Path(__file__).parent / "places"
Vec = tuple[float, float, float]
Pair = tuple[float, float]
Text = dict[Literal["es", "en"], str]
# Lo que la interfaz sabe construir a medida (places/builders).
BUILDERS = ("window", "outdoors", "cabinets", "rails", "lawn", "paving", "fence", "planting")


class Surface(Strict):
    """Dónde va el diseño. Crece con él: lado = máximo entre `size` y lo que ocupa × grow[0] + grow[1]."""

    size: Pair
    grow: tuple[Pair, Pair] = ((0, 0), (0, 0))
    material: str | None = None

    def fit(self, span: Any) -> Pair:
        w, d = (max(self.size[i], float(span[i]) * self.grow[i][0] + self.grow[i][1]) for i in (0, 1))
        return w, d


class Table(Surface):
    height: float | None = Field(None, gt=0)  # Hasta el suelo. Vacío = no se ve suelo debajo
    max: float | None = Field(None, gt=0)  # Un diseño mayor va al suelo
    thick: float = 46
    top: Literal["planks", "slab"] = "planks"  # De tablones o de una pieza, con los cantos redondeados
    hole: tuple[float, float, float, float] | None = None  # Hueco para un fregadero: x, y desde el fondo, largo y ancho. Solo en `slab`
    legs: str | None = None
    dapple: bool = False  # Sombra moteada de hojas


class Ground(Surface):
    # Espacio libre para muebles y personajes: a cada lado y hacia el fondo.
    half: float = 3050
    side: float = 1500
    back: float = 2140
    behind: float = 800

    def room(self, bench: Pair) -> Pair:
        return max(self.half, bench[0] / 2 + self.side), max(self.back, bench[1] * 0.62 + self.behind)


class Wall(Strict):
    material: str
    size: Pair
    gap: float = 26  # Detrás de la superficie
    center: float = 700  # Altura de su centro


class Key(Strict):
    toward: Vec  # De dónde viene la luz
    color: str
    power: float
    blur: float = 3


class Glow(Strict):
    sky: str
    intensity: float
    exposure: float
    key: Key


class Lamp(Strict):
    at: Vec  # Y se mide desde el borde del fondo
    color: str
    day: float
    night: float
    reach: float


class Light(Strict):
    day: Glow
    night: Glow
    backdrop: bool = False  # El cielo también se ve
    fill: tuple[str, float] | None = None
    lamps: list[Lamp] = []


class Named(Strict):
    id: str = Field(min_length=1, max_length=40)


class Build(Named):
    """Lo que se construye con código: vallas, césped, plantas… Cada constructor explica sus `params`."""

    kind: str
    params: dict[str, Any] = {}


class Decor(Named):
    """Mueble u objeto fijo del decorado. No choca con nada."""

    model: str
    at: Vec = (0, 0, 0)
    on: str = "table"  # table, floor, wall (colgado: at = x, altura de su borde de arriba, separación) o el `id` de otro, encima
    edge: Literal["center", "back"] = "back"  # Desde dónde se mide Y
    turn: Vec = (0, 0, 0)
    scale: float = Field(1, gt=0, le=20)


class Loose(Named):
    """Objeto suelto junto al diseño: se aparta de él lo que haga falta. `at` vale para un diseño de hasta 2 × clear."""

    model: str
    at: Pair
    clear: Pair = (120, 70)
    turn: float = 0
    name: Text | None = None
    size: Vec | None = None  # Solo box, cylinder y sphere
    look: str | None = None


class Cast(Named):
    model: str
    at: Pair  # X desde el borde de su lado de la superficie
    turn: float = -90
    zone: Pair = (188, 304)
    behavior: Literal["wander", "stay", "sit"] = "wander"


class Wide(Strict):
    """Vista del lugar entero, desde el suelo."""

    position: Vec
    target: Vec
    fov: float = 39


class View(Strict):
    toward: Vec  # Desde dónde mira la cámara de salida
    fov: float
    framing: Literal["close", "low"] = "close"
    tilt: Pair = (0.25, 1.49)
    turn: Pair = (-1.15, 1.15)
    distance: Pair = (90, 1250)  # Lo más cerca y lo más lejos
    blur: Pair = (0.55, 0.62)  # Desenfoque de día y de noche
    far: float | None = None
    drag: float = 0.36  # Parte del ancho por la que se arrastra
    wide: Wide | None = None


class Shade(Strict):
    """Zona con sombras: cuanto más justa, más nítidas."""

    half: float | None = None  # A cada lado del centro. Vacío = toda la superficie
    height: float = 420
    points: list[Vec] = []  # Puntos que también deben caer dentro, desde el centro. Solo cuentan con el diseño en la mesa


class Place(Strict):
    id: str
    like: str | None = None
    without: list[str] = []
    name: Text
    title: Text  # Con {name}
    table: Table | None = None
    ground: Ground | None = None
    walls: list[Wall] = []
    light: Light
    build: list[Build] = []
    decor: list[Decor] = []
    loose: list[Loose] = []
    cast: list[Cast] = []
    view: View
    shade: Shade = Shade()
    wood: str = "cherry"  # Material de los objetos de madera y del calzo

    @model_validator(mode="after")
    def _whole(self) -> Place:
        if not self.table and not self.ground:
            raise ValueError("hace falta `table` o `ground` donde poner el diseño")
        seen: set[str] = set()
        for x in [*self.build, *self.decor, *self.loose, *self.cast]:
            if x.id in seen:
                raise ValueError(f"el id «{x.id}» está repetido")
            seen.add(x.id)
        return self

    def surface(self, span: Any) -> tuple[Literal["table", "ground"], Pair]:
        if self.table and (not self.ground or self.table.max is None or max(span) <= self.table.max):
            return "table", self.table.fit(span)
        assert self.ground is not None
        return "ground", self.ground.fit(span)

    def floor(self, table_z: float, on: str) -> float:
        """Altura del suelo en el mundo."""
        return table_z - (self.table.height or 0 if on == "table" and self.table else 0)

    def hole(self, center: Pair, bench: Pair) -> tuple[float, float, float, float] | None:
        """El hueco de la superficie en el mundo: se aparta con ella, como lo que hay encima."""
        if not self.table or not self.table.hole:
            return None
        x, y, a, b = self.table.hole
        return center[0] + x * max(1.0, bench[0] / self.table.size[0]), center[1] + bench[1] * 0.62 + y, a, b

    @property
    def walkable(self) -> bool:
        return self.ground is not None


LISTS = ("build", "decor", "loose", "cast")


def _merge(base: Any, over: Any) -> Any:
    if isinstance(base, dict) and isinstance(over, dict):
        return {**base, **{k: _merge(base.get(k), v) for k, v in over.items()}}
    return over


@lru_cache(maxsize=1)
def shipped() -> dict[str, dict[str, Any]]:
    return {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in sorted(HERE.glob("*.json"))}


def custom(doc: Document | None) -> dict[str, dict[str, Any]]:
    return doc.ext.get("scenes", {}).get("places", {}) if doc else {}


def names(doc: Document | None) -> list[str]:
    return [*shipped(), *(k for k in custom(doc) if k not in shipped())]


def _whole(pid: str, raw: dict[str, Any], doc: Document | None, trail: tuple[str, ...] = ()) -> dict[str, Any]:
    if pid in trail:
        raise A3DError("place_loop", f"El lugar «{pid}» parte de sí mismo.", status=422, hint="Cambia `like`.")
    parent, gone = raw.get("like"), set(raw.get("without") or [])
    if not parent:
        return {k: v for k, v in raw.items() if k not in ("like", "without")}
    source = shipped().get(parent) or custom(doc).get(parent)
    if source is None:
        raise NotFound("place", parent, names(doc))
    base = _whole(parent, source, doc, (*trail, pid))
    known = {x["id"] for k in LISTS for x in base.get(k, [])}
    if missing := sorted(gone - known):
        raise A3DError("place_item", f"En «{parent}» no hay «{missing[0]}» que quitar.", status=422, hint="Mira sus `id` con scenes.places.", details={"known": sorted(known)})
    out = dict(base)
    for k, v in raw.items():
        if k in ("like", "without"):
            continue
        out[k] = v if k in LISTS else _merge(base.get(k), v)
    for k in LISTS:
        mine = {x.get("id"): x for x in raw.get(k) or [] if isinstance(x, dict)}
        # Uno con el mismo id cambia solo lo que nombra; los demás se añaden.
        kept = [_merge(x, mine.pop(x["id"])) if x["id"] in mine else x for x in base.get(k, []) if x["id"] not in gone]
        out[k] = [*kept, *mine.values()]
    return out


def build(pid: str, raw: dict[str, Any], doc: Document | None = None) -> Place:
    """La hoja entera y comprobada: todo lo que nombra existe en la biblioteca."""
    whole = _whole(pid, raw, doc)
    try:
        place = Place.model_validate({**whole, "id": pid})
    except ValidationError as exc:
        e = exc.errors()[0]
        where = ".".join(str(x) for x in e["loc"])
        raise A3DError("place_invalid", f"La hoja de «{pid}» no vale: {where or 'hoja'}: {e['msg']}.", status=422,
                       hint="Mira una hoja hecha con scenes.places o parte de ella con `like`.", details={"at": where}) from exc

    def known(kind: str, what: str | None, options: Any) -> None:
        if what is not None and what not in options:
            raise NotFound(kind, what, sorted(options))

    lib, mats = models(), materials()
    known("material", place.wood, mats)
    for s in (place.table, place.ground, *place.walls):
        known("material", s and s.material, mats)
    known("material", place.table and place.table.legs, mats)
    for g in (place.light.day, place.light.night):
        known("sky", g.sky, skies())
    for b in place.build:
        known("builder", b.kind, BUILDERS)
    ids = {d.id for d in place.decor}
    for d in place.decor:
        known("model", d.model, [k for k, m in lib.items() if m.source != "actor"])
        if d.on not in ("table", "floor", "wall"):
            known("object", d.on, ids - {d.id})
            under = next(x for x in place.decor if x.id == d.on)
            if lib[under.model].top is None:
                raise A3DError("place_support", f"Encima de «{d.on}» no se puede apoyar nada.", status=422, hint="Usa on=table o floor, o un objeto con `top` en su ficha.")
            if under.on == d.id:
                raise A3DError("place_loop", f"«{d.id}» y «{d.on}» se apoyan uno en otro.", status=422)
        if d.on == "wall" and not place.walls:
            raise A3DError("place_wall", f"«{d.id}» va colgado y el lugar no tiene pared.", status=422, hint="Añade `walls` o cambia `on`.")
        if d.on == "floor" and not place.ground:
            raise A3DError("place_floor", f"«{d.id}» va en el suelo y el lugar no tiene suelo.", status=422, hint="Añade `ground` y `table.height`.")
    for x in place.loose:
        known("model", x.model, [*BASIC, *(k for k, m in lib.items() if m.source != "actor")])
        if (x.model in BASIC) != (x.size is not None):
            raise A3DError("place_invalid", f"«{x.id}»: `size` es solo para box, cylinder y sphere, y ahí hace falta.", status=422)
    if place.cast and not place.walkable:
        raise A3DError("place_floor", "Los personajes necesitan suelo.", status=422, hint="Añade `ground`.")
    for c in place.cast:
        known("model", c.model, [k for k, m in lib.items() if m.source == "actor"])
    return place


BASIC = ("box", "cylinder", "sphere")


@lru_cache(maxsize=64)
def _shipped(pid: str) -> Place:
    return build(pid, shipped()[pid])


def get(pid: str, doc: Document | None = None) -> Place:
    if pid in shipped():
        return _shipped(pid)
    if pid in custom(doc):
        return build(pid, custom(doc)[pid], doc)
    raise NotFound("place", pid, names(doc))
