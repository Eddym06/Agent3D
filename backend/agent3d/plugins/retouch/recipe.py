"""El pequeño lenguaje de modelado: una receta es una lista de pasos en datos, no un programa. Aquí se leen; `build.py` los ejecuta.

Todos los puntos y direcciones van en el mundo, en mm. Una cara o arista se nombra por su id (de la pieza antes de la receta) o por un
punto que esté sobre ella, que es como se señala lo que crearon los pasos anteriores.
"""

from __future__ import annotations

from typing import Annotated, Any, Literal

from pydantic import Field, TypeAdapter, ValidationError, model_validator

from ...core.errors import A3DError
from ...core.models import Model

MAX_STEPS, MAX_COPIES = 40, 400
Num = Annotated[float, Field(ge=-5000, le=5000)]
Size = Annotated[float, Field(gt=0, le=5000)]
P3 = tuple[Num, Num, Num]
Corner = tuple[Num, Num] | tuple[Num, Num, Annotated[float, Field(ge=0, le=5000)]]  # x, y y radio de la esquina
Ref = str | P3
Metric = Literal["M2", "M2.5", "M3", "M4", "M5", "M6", "M8", "M10", "M12"]


class Line(Model):
    line: P3
    count: int = Field(ge=2, le=200)


class Circle(Model):
    circle: P3  # Un punto del eje
    axis: P3 = (0, 0, 1)
    count: int = Field(ge=2, le=200)
    angle: float = Field(360, ge=-360, le=360)


class Mirror(Model):
    mirror: P3  # Perpendicular al plano
    at: P3 | None = None  # Vacío = el centro de la pieza


Repeat = Line | Circle | Mirror


class Placed(Model):
    at: P3 | None = None
    on: Ref | None = None
    dir: P3 | None = None
    turn: float = Field(0, ge=-360, le=360)
    repeat: Repeat | list[Repeat] = Field(default_factory=list)

    @property
    def repeats(self) -> list[Repeat]:
        return self.repeat if isinstance(self.repeat, list) else [self.repeat]

    @model_validator(mode="after")
    def _where(self) -> Placed:
        if self.on is not None and self.dir is not None:
            raise ValueError("da `on` o `dir`, no los dos")
        return self


NEEDS: dict[str, tuple[str, ...]] = {
    "box": ("size",), "cylinder": ("d",), "cone": ("d", "d2"), "sphere": ("d",), "prism": ("sides", "across"), "slot": ("length", "width"), "profile": ("points",),
    "revolve": ("points",), "loft": ("points", "points2"), "tube": ("path", "d"), "text": ("text", "size"), "part": ("part",),
}
OPTIONAL: dict[str, tuple[str, ...]] = {"box": ("r", "h"), "revolve": ("angle",), "tube": ("bend", "hole"), "text": ("font", "h"), "part": ("gap",), "sphere": ()}
_SHAPE_FIELDS = ("size", "r", "h", "d", "d2", "sides", "across", "length", "width", "points", "points2", "angle", "path", "bend", "hole", "text", "font", "part", "gap")


class Solid(Placed):
    op: Literal["add", "cut", "keep"]
    shape: Literal["box", "cylinder", "cone", "sphere", "prism", "slot", "profile", "revolve", "loft", "tube", "text", "part"]
    size: Size | tuple[Size, Size] | tuple[Size, Size, Size] | None = None
    r: Size | None = None
    h: Size | None = None
    d: Size | None = None
    d2: Annotated[float, Field(ge=0, le=5000)] | None = None
    sides: int | None = Field(None, ge=3, le=60)
    across: Size | None = None
    length: Size | None = None
    width: Size | None = None
    points: list[Corner] | None = Field(None, min_length=3, max_length=200)
    points2: list[Corner] | None = Field(None, min_length=3, max_length=200)
    angle: float | None = Field(None, gt=0, le=360)
    path: list[P3] | None = Field(None, min_length=2, max_length=60)
    bend: Size | None = None
    hole: Size | None = None
    text: str | None = Field(None, min_length=1, max_length=80)
    font: str | None = Field(None, max_length=60)
    part: str | None = None
    gap: float | None = Field(None, ge=0, le=20)

    @model_validator(mode="after")
    def _fields(self) -> Solid:
        need, more = NEEDS[self.shape], OPTIONAL.get(self.shape, ("h",))
        given = [k for k in _SHAPE_FIELDS if getattr(self, k) is not None]
        if missing := [k for k in need if k not in given]:
            raise ValueError(f"a «{self.shape}» le falta {', '.join(missing)}")
        if extra := [k for k in given if k not in (*need, *more)]:
            raise ValueError(f"«{self.shape}» no usa {', '.join(extra)}: usa {', '.join((*need, *more))}")
        if self.shape == "text" and isinstance(self.size, tuple):
            raise ValueError("en «text», `size` es un número: el alto de la letra")
        if self.shape == "box":
            if not isinstance(self.size, tuple):
                raise ValueError("en «box», `size` es [x, y] o [x, y, h]")
            if len(self.size) == 3:
                if self.h is not None:
                    raise ValueError("da el alto en `size` o en `h`, no en los dos")
                self.__dict__.update(h=self.size[2], size=self.size[:2])
        if self.h is None and self.op != "cut" and "h" in (*need, *more):
            raise ValueError("falta `h`, el alto. Solo un corte puede ir sin él: atraviesa todo")
        if self.h is None and self.shape in ("cone", "loft"):
            raise ValueError(f"«{self.shape}» necesita `h`")
        if self.shape == "tube" and self.hole and self.d and self.hole >= self.d:
            raise ValueError("`hole` tiene que ser menor que `d`")
        if self.at is None and self.on is None and self.shape not in ("tube", "part"):
            raise ValueError("falta `at`, el punto donde se pone (o `on`, una cara)")
        return self


class Hole(Placed):
    op: Literal["hole"]
    d: Size | None = None
    screw: Metric | None = None
    kind: Literal["clear", "tap", "insert", "nut"] = "clear"
    head: Literal["none", "counterbore", "countersink"] = "none"
    depth: Size | None = None

    @model_validator(mode="after")
    def _one(self) -> Hole:
        if (self.d is None) == (self.screw is None):
            raise ValueError("da `d` o `screw`, uno de los dos")
        if self.screw is None and (self.kind != "clear" or self.head != "none"):
            raise ValueError("`kind` y `head` necesitan `screw`")
        if self.kind != "clear" and self.head != "none":
            raise ValueError("`head` solo va con kind=clear")
        if self.at is None and self.on is None:
            raise ValueError("falta `at` u `on`")
        if self.on is None and self.dir is None:
            raise ValueError("falta `on` (la cara donde entra) o `dir` (hacia dónde entra)")
        return self


class Resize(Model):
    op: Literal["resize"]
    face: Ref
    d: Size


class Thread(Model):
    op: Literal["thread"]
    face: Ref
    screw: Metric | None = None
    pitch: float | None = Field(None, ge=0.2, le=20)
    gap: float = Field(0, ge=0, le=2)


class Remove(Model):
    op: Literal["remove"]
    faces: list[Ref] = Field(min_length=1, max_length=60)


class Soften(Model):
    op: Literal["round", "chamfer"]
    size: Size
    edges: list[Ref] = Field([], max_length=200)
    faces: list[Ref] = Field([], max_length=50)
    last: bool = False
    all: bool = False

    @model_validator(mode="after")
    def _one(self) -> Soften:
        if sum((bool(self.edges), bool(self.faces), self.last, self.all)) != 1:
            raise ValueError("di qué aristas: `edges`, `faces`, `last` o `all`, una sola cosa")
        return self


class MoveFace(Model):
    op: Literal["move_face"]
    face: Ref
    by: Num


class Slice(Model):
    op: Literal["slice"]
    at: P3
    dir: P3


class Hollow(Model):
    op: Literal["hollow"]
    wall: Size
    open: list[Ref] = Field([], max_length=20)


class Draft(Model):
    op: Literal["draft"]
    faces: list[Ref] = Field(min_length=1, max_length=60)
    angle: float = Field(ge=-45, le=45)
    at: P3
    dir: P3 = (0, 0, 1)


class Scale(Model):
    op: Literal["scale"]
    by: float = Field(gt=0.01, le=100)
    at: P3 | None = None


class Flip(Model):
    op: Literal["mirror"]
    dir: P3
    at: P3 | None = None
    both: bool = False


Step = Annotated[Solid | Hole | Resize | Thread | Remove | Soften | MoveFace | Slice | Hollow | Draft | Scale | Flip, Field(discriminator="op")]
_step: TypeAdapter[Any] = TypeAdapter(Step)

GRAMMAR = """Cada paso es {"op": …}. Puntos y direcciones en el mundo, mm. Una cara o arista se nombra por su id (el de antes de la receta) o por un punto [x,y,z] que esté sobre ella.
- add | cut | keep (suma, resta, deja solo lo común) con `shape`: box size[x,y,h] r? · cylinder d h · cone d d2 h · sphere d · prism sides across h · slot length width h · profile points[[x,y,radio?]…] h · revolve points[[radio,alto]…] angle? · loft points points2 h · tube path[[x,y,z]…] d bend? hole? · text text size(alto de las mayúsculas) h font? · part part gap? (otra pieza del proyecto, con holgura).
  Sitio: `at` = centro de su base. `on` = cara plana donde se apoya: add sale de ella, cut entra; `at` se ajusta a la cara y sin él va a su centro. Sin `on`, crece hacia `dir` (por defecto +Z). Mirando esa cara de frente, la x de la forma (size[0], length, points[0]) va a la derecha y la y hacia arriba; en una horizontal, a +X. `turn` = giro en grados. cut sin `h` atraviesa todo.
  `repeat` (uno o varios, se multiplican): {line:[dx,dy,dz],count} · {circle:[punto del eje],axis,count,angle} · {mirror:[normal],at}.
- hole at on|dir, d o screw (M2…M12), kind clear|tap|insert|nut, head counterbore|countersink, depth?, repeat?
- resize face d (agujero o eje) · thread face screw|pitch gap? (rosca de verdad en un agujero o eje) · remove faces (quita ese detalle: redondeo, saliente, agujero)
- round | chamfer size, y edges, faces, last:true (lo que creó el paso anterior) o all:true (toda la pieza) · move_face face by · hollow wall open[caras] · draft faces angle at dir
- slice at dir (quita lo que queda hacia dir) · scale by at? · mirror dir at? both?"""


def read(ops: list[Any]) -> list[Any]:
    """Los pasos ya comprobados. El error dice en qué paso y qué le falta."""
    out = []
    for n, raw in enumerate(ops, 1):
        try:
            out.append(_step.validate_python(raw))
        except ValidationError as exc:
            said = []
            for e in exc.errors(include_url=False)[:4]:
                where = ".".join(str(x) for x in e["loc"][1:] if not (isinstance(x, str) and ("[" in x or x in ("Line", "Circle", "Mirror", "str", "list"))))
                text = str(e["ctx"]["error"]) if e["type"] == "value_error" else {"extra_forbidden": "no existe en este paso", "missing": "falta"}.get(e["type"], e["msg"])
                said.append(f"{where}: {text}" if where else text)
            what = raw.get("op") if isinstance(raw, dict) else None
            raise A3DError("recipe_invalid", f"Paso {n}{f' ({what})' if what else ''}: {'; '.join(dict.fromkeys(said))}.", status=422,
                           hint="Las formas exactas están en do=\"help\" y en la guía recetas.md. No se ha cambiado nada.", details={"step": n}) from exc
    return out
