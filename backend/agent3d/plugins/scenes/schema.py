"""Datos de una escena de uso. Se guardan en `doc.ext["scenes"]["items"]`.

Una escena no toca el ensamble: es un guion corto (dónde está puesto, qué objetos hay, qué se mueve y qué se dice) que se calcula aparte.
Lo que se mueve es `simulation` (sale de una simulación guardada) o es animación dibujada. Quién es quién lo decide el tipo de acción:
nadie puede etiquetar como simulado algo que no lo es.
"""

from __future__ import annotations

from typing import Literal

from pydantic import Field, model_validator

from ...core.bus import Params
from ...core.models import Camera, Vec3

ID = r"^[A-Za-z0-9_-]{0,40}$"
Shape = Literal["box", "cylinder", "sphere", "bar", "person"]
SIZES = {"box": (40.0, 40.0, 40.0), "cylinder": (30.0, 30.0, 60.0), "sphere": (40.0, 40.0, 40.0), "bar": (200.0, 12.0, 12.0), "person": (460.0, 280.0, 1700.0)}
MOVES = ("joint", "simulation", "parts", "prop")


class Place(Params):
    """Dónde está puesto el objeto."""

    kind: Literal["none", "table", "wall", "floor", "hand"] = Field(
        "table", description="table = sobre una mesa, a la altura de lo más bajo del ensamble; wall = pared justo detrás; floor = suelo; "
        "hand = lo sostiene una mano por `part`; none = nada")
    size: Vec3 | None = Field(None, description="mm: [ancho X, fondo Y, grosor]. En una pared, [ancho, alto, grosor]. Si falta, según el ensamble")
    offset: Vec3 = Field((0, 0, 0), description="mm: mueve el apoyo respecto a su sitio automático (centrado bajo el ensamble). Sirve para dejar algo al borde de la mesa")
    side: Literal["back", "front", "left", "right"] = Field("back", description="En una pared, a qué lado queda")
    part: str | None = Field(None, description="En hand, la pieza por la que se coge")


class Prop(Params):
    """Objeto sencillo de la escena. No es una pieza: no entra en la lista de materiales, ni en choques, ni se fabrica."""

    id: str = Field("", pattern=ID, description="Para nombrarlo en las acciones; vacío = se pone solo")
    name: str = Field("", max_length=80)
    shape: Shape = Field("box", description="box; cylinder (eje Z); sphere; bar = barra redonda a lo largo de X; person = maniquí de pie para dar escala")
    size: Vec3 | None = Field(None, description="mm, su caja: [X, Y, Z]. En cylinder [diámetro, diámetro, alto]; en bar [largo, diámetro, diámetro]; en person manda el alto (1700)")
    position: Vec3 = Field((0, 0, 0), description="mm del mundo: centro de su base")
    rotation: Vec3 = Field((0, 0, 0), description="grados alrededor de X, Y y Z del mundo, en ese orden, girando sobre `position`")
    color: str | None = Field(None, pattern=r"^#[0-9a-fA-F]{6}$", description="Si falta, gris de maqueta, para que destaque el objeto")
    start: float = Field(0, ge=0, description="s: cuándo aparece")
    end: float | None = Field(None, ge=0, description="s: cuándo desaparece; si falta, se queda")


class Key(Params):
    t: float = Field(ge=0, description="s de la escena")
    value: float = Field(0, description="En joint: posición absoluta de la junta, grados o mm; 0 = montado")
    offset: Vec3 = Field((0, 0, 0), description="En parts y prop: desplazamiento en mm respecto a su sitio")
    turn: float = Field(0, description="En parts y prop: giro en grados alrededor de `axis`, sobre su centro")


class Action(Params):
    """Algo que se mueve o actúa durante un rato."""

    id: str = Field("", pattern=ID)
    kind: Literal["joint", "simulation", "parts", "prop", "hand"] = Field(
        description="simulation = reproduce una simulación guardada de motion.simulate (lo único que cuenta como simulado). "
        "Todo lo demás es animación ilustrada: joint = mueve una junta según `keys`; parts = desplaza piezas según `keys`; "
        "prop = mueve un objeto, según `keys` o acompañando a `part`; hand = una mano llega, sujeta y se va")
    name: str = Field("", max_length=120, description="Qué está pasando, en pocas palabras")
    start: float = Field(0, ge=0, description="s")
    end: float = Field(ge=0, description="s. Lo que se movió se queda donde acabó")
    ease: Literal["smooth", "linear"] = Field("smooth", description="Entre puntos: arranca y frena con suavidad, o a ritmo constante")
    keys: list[Key] = Field([], max_length=60, description="Puntos en el tiempo, para joint, parts y prop")
    joint: str | None = None
    run: str | None = Field(None, description="En simulation: id de motion.list_runs; si falta, la última")
    run_start: float = Field(0, ge=0, description="s de la simulación por donde empieza")
    run_end: float | None = Field(None, ge=0, description="s de la simulación donde acaba; si dura distinto que end - start, se ve más rápida o más lenta")
    parts: list[str] = Field([], max_length=200, description="En parts: piezas que se desplazan juntas")
    part: str | None = Field(None, description="En hand: pieza que sujeta. En prop: pieza a la que acompaña, como si fuera pegado")
    prop: str | None = Field(None, description="En prop: objeto que se mueve. En hand: objeto que sujeta, en lugar de una pieza")
    axis: Vec3 = Field((0, 0, 1), description="Eje de `turn`")
    gesture: Literal["pinch", "grip", "press"] = Field("grip", description="En hand: pinch = con dos dedos; grip = con toda la mano; press = empuja con el índice")
    approach: Vec3 | None = Field(None, description="En hand: hacia dónde avanza al llegar, por ejemplo [0, 0, -1] desde arriba. Si falta, se elige")
    across: Vec3 | None = Field(None, description="En hand: dirección del pulgar a los dedos; si falta, el lado más estrecho")
    turns: bool = Field(False, description="En hand: true = gira con lo que sujeta; false = lo acompaña sin girar la muñeca, como al dar vueltas a una manivela")

    @model_validator(mode="after")
    def _complete(self) -> Action:
        if self.end <= self.start:
            raise ValueError("`end` debe ser mayor que `start`")
        need = {"joint": self.joint, "parts": self.parts, "prop": self.prop}
        if self.kind in need and not need[self.kind]:
            raise ValueError(f"una acción {self.kind} necesita `{self.kind}`")
        if self.kind in ("joint", "parts") and not self.keys:
            raise ValueError(f"una acción {self.kind} necesita `keys`")
        if self.kind == "prop" and not self.keys and not self.part:
            raise ValueError("una acción prop necesita `keys` o la pieza a la que acompaña en `part`")
        if self.kind == "hand" and bool(self.part) == bool(self.prop):
            raise ValueError("una mano sujeta una pieza (`part`) o un objeto (`prop`), uno de los dos")
        if any(b.t <= a.t for a, b in zip(self.keys, self.keys[1:], strict=False)):
            raise ValueError("los `keys` van en orden y sin repetir el instante")
        if self.keys and (self.keys[0].t < self.start - 1e-6 or self.keys[-1].t > self.end + 1e-6):
            raise ValueError("los `keys` tienen que estar entre `start` y `end`")
        if sum(x * x for x in self.axis) < 1e-12:
            raise ValueError("`axis` no puede ser cero")
        return self


class Label(Params):
    id: str = Field("", pattern=ID)
    text: str = Field(min_length=1, max_length=160)
    start: float = Field(0, ge=0, description="s")
    end: float | None = Field(None, ge=0, description="s; si falta, hasta el final")
    part: str | None = Field(None, description="Pieza a la que señala y acompaña")
    prop: str | None = Field(None, description="Objeto al que señala y acompaña")
    at: Vec3 | None = Field(None, description="Punto señalado, mm del mundo al empezar la escena. Si falta, lo alto de la pieza u objeto. Sin nada de esto, el rótulo va al pie")


class Shot(Params):
    """Dónde está la cámara en un instante. Entre dos planos se mueve con suavidad."""

    t: float = Field(0, ge=0, description="s")
    camera: Camera | None = Field(None, description="Cámara exacta; manda sobre lo demás")
    toward: Vec3 = Field((1, -1.25, 0.85), description="Hacia dónde está la cámara vista desde el objeto. X derecha, -Y frente, Z arriba")
    focus: list[str] = Field([], description="Ids de piezas u objetos que encuadrar; vacío = todo el ensamble")
    zoom: float = Field(1, gt=0.05, le=20, description="1 = lo justo para que quepa; 2 = el doble de cerca")


class SceneData(Params):
    title: str = Field(min_length=1, max_length=120)
    description: str = Field("", max_length=1000, description="Qué enseña, para quien la vea")
    duration: float = Field(6, ge=0.5, le=60, description="s")
    place: Place = Field(default_factory=Place)
    props: list[Prop] = Field([], max_length=40, description="Objetos que entran en juego")
    actions: list[Action] = Field([], max_length=60, description="Qué se mueve o actúa y cuándo")
    labels: list[Label] = Field([], max_length=40)
    shots: list[Shot] = Field([], max_length=30, description="Recorrido de cámara; vacío = todo el ensamble desde una esquina")
    assumptions: list[str] = Field([], max_length=20, description="Lo que se ha supuesto y no sale del diseño, por ejemplo un paso de rosca. Se enseña junto a la escena")
