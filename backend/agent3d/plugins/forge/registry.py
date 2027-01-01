"""Lo que ForgeDown sabe hacer. **Para ampliar el lenguaje se añade aquí, no en el lector.**

Cada entrada declara sus campos, un ejemplo que se ejecuta en las pruebas y las caras que nombra. De ese único sitio salen la comprobación de lo escrito, los
errores, `forge.learn`, la referencia de `docs/forgedown/` y, más adelante, los controles del editor. Guía completa: `docs/forgedown/ampliar.md`.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

# Qué puede ser un campo. La conversión está en bind.py; añade ahí el tuyo si no te vale ninguno.
KINDS = {
    "length": "longitud", "size": "longitud mayor que 0", "angle": "ángulo", "number": "número sin unidad", "count": "número entero", "flag": "palabra suelta, sin valor",
    "word": "una de sus palabras", "text": "texto entre comillas", "content": "texto largo entre comillas", "screw": "rosca M2…M12", "bore": "rosca M2…M12 o diámetro", "sizes2": "[x, y]", "sizes3": "[x, y, z]",
    "point": "[x, y, z]", "place": "[x, y], [x, y, z] o una lista de puntos", "vector": "[x, y, z] con longitud", "direction": "x, y, z, -x… o [x, y, z]", "plane": "xy, xz o yz",
    "outline": "lista de [x, y] o [x, y, radio]", "path": "lista de [x, y, z]", "seat": "una cara plana, xy, xz o yz", "face": "una cara", "faces": "caras, unidas con +",
    "edges": "aristas: a.top & b.front, a.top o all", "steps": "pasos anteriores, unidos con +, o all",
    "drawing": "un dibujo plano anterior", "spot": "[x, y] o una lista de [x, y]", "contour": "lista de [x, y] o un dibujo plano",
    "relations": "lista de relaciones entre tramos y puntos: [horizontal(side[0]), distance(side[0], 40 mm)]",
    "surface": "una superficie anterior, por su nombre", "contours": "uno o varios contornos [x, y], o dibujos planos",
    "guides": "lista de caminos [x, y, z] de guía", "levels": "lista de alturas, de menor a mayor", "shares": "de 0 a 1, o una lista: 0.7 o [0.2, 0.5, 0.8]", "ovals": "lista de óvalos [altura, ancho x, ancho y]", "heights": "rejilla de alturas: una lista de filas",
    "piece": "nombre de otra pieza anterior del conjunto", "mount": "pieza.punto, un punto de montaje de otra pieza anterior",
    "widths": "una medida o una lista de medidas", "angles": "un ángulo o una lista de ángulos",
    "route": "lista de [x, y, z], caras (pieza.paso.cara), spot(…) y around(…)",
}


@dataclass(frozen=True)
class Field:
    name: str
    kind: str
    doc: str
    required: bool = False
    default: Any = None
    bare: bool = False  # Puede ir sin su nombre, en orden, justo tras la operación
    words: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if self.kind not in KINDS:
            raise ValueError(f"campo {self.name}: no existe el tipo {self.kind}")


@dataclass(frozen=True)
class Entry:
    name: str
    group: str  # op | shape | func
    doc: str
    fields: tuple[Field, ...]
    example: str
    faces: dict[str, str] = field(default_factory=dict)
    run: Callable[..., Any] = lambda: None

    def get(self, name: str) -> Field | None:
        return next((f for f in self.fields if f.name == name), None)


OPS: dict[str, Entry] = {}
ASSEMBLY_OPS: dict[str, Entry] = {}  # Operaciones de pieza dentro de un conjunto: montajes, hueco y patrón
SHAPES: dict[str, Entry] = {}
DRAWS: dict[str, Entry] = {}
SURFS: dict[str, Entry] = {}
SURFACE_SHAPES: dict[str, Entry] = {}
FUNCS: dict[str, Entry] = {}
SCULPTS: dict[str, Entry] = {}  # Esculpir: se explican en su propio tema, `sculpt`
MASSES: dict[str, Entry] = {}  # Masas que solo valen en blob y carve


def _register(table: dict[str, Entry], entry: Entry) -> None:
    if entry.name in OPS or entry.name in ASSEMBLY_OPS or entry.name in SHAPES or entry.name in DRAWS or entry.name in SURFS or entry.name in SURFACE_SHAPES or entry.name in FUNCS or entry.name in SCULPTS or entry.name in MASSES:
        raise ValueError(f"«{entry.name}» ya existe en ForgeDown")
    table[entry.name] = entry


def op(name: str, doc: str, fields: list[Field], example: str, faces: dict[str, str] | None = None) -> Callable[[Any], Any]:
    """Operación: `fn(engine, name, a) -> str`. Cambia `engine.body` y devuelve qué hizo, en español. `a` trae los campos ya convertidos (mm, grados)."""
    def wrap(fn: Any) -> Any:
        _register(OPS, Entry(name, "op", doc, tuple(fields), example, faces or {}, fn))
        return fn
    return wrap


def assembly_op(name: str, doc: str, fields: list[Field], example: str, faces: dict[str, str] | None = None) -> Callable[[Any], Any]:
    """Operación de conjunto o de pieza con puntos de montaje. Se usa igual que una operación, pero vive en su propio tema (`bought`)."""
    def wrap(fn: Any) -> Any:
        _register(ASSEMBLY_OPS, Entry(name, "op", doc, tuple(fields), example, faces or {}, fn))
        return fn
    return wrap


def shape(name: str, doc: str, fields: list[Field], example: str, faces: dict[str, str] | None = None) -> Callable[[Any], Any]:
    """Forma para add, cut y keep: `fn(a, h, k) -> Drawn`. Se dibuja con la base en z=0 y crece hacia k·z (k es 1 o −1). `h` es el alto."""
    def wrap(fn: Any) -> Any:
        _register(SHAPES, Entry(name, "shape", doc, tuple(fields), example, faces or {}, fn))
        return fn
    return wrap


def draw(name: str, doc: str, fields: list[Field], example: str, faces: dict[str, str] | None = None) -> Callable[[Any], Any]:
    """Dibujo plano: `fn(engine, step, a) -> (Drawing, qué hizo)`. No cambia la pieza: su resultado se usa en add, cut, keep, revolve, sweep o en otro dibujo."""
    def wrap(fn: Any) -> Any:
        _register(DRAWS, Entry(name, "draw", doc, tuple(fields), example, faces or {}, fn))
        return fn
    return wrap


def surface(name: str, doc: str, fields: list[Field], example: str, faces: dict[str, str] | None = None) -> Callable[[Any], Any]:
    """Superficie abierta: `fn(engine, name, a) -> (SkinSurface, qué hizo)`. No cambia la pieza: se usa en `thicken`."""
    def wrap(fn: Any) -> Any:
        _register(SURFS, Entry(name, "surface", doc, tuple(fields), example, faces or {}, fn))
        return fn
    return wrap


def surface_shape(name: str, doc: str, fields: list[Field], example: str, faces: dict[str, str] | None = None) -> Callable[[Any], Any]:
    """Forma que usa superficies o una rejilla de alturas: `fn(a, h, k) -> Drawn`, como las formas de add, cut y keep."""
    def wrap(fn: Any) -> Any:
        _register(SURFACE_SHAPES, Entry(name, "shape", doc, tuple(fields), example, faces or {}, fn))
        return fn
    return wrap


def func(name: str, doc: str, example: str) -> Callable[[Any], Any]:
    """Función para fórmulas: recibe y devuelve cantidades (`Q`), puntos o listas."""
    def wrap(fn: Any) -> Any:
        _register(FUNCS, Entry(name, "func", doc, (), example, {}, fn))
        return fn
    return wrap


def sculpt(name: str, doc: str, fields: list[Field], example: str) -> Callable[[Any], Any]:
    """Paso de esculpido: `fn(engine, name, a) -> str` (blob y carve reciben además la masa). Cambia el barro, `engine.body.clay`."""
    def wrap(fn: Any) -> Any:
        _register(SCULPTS, Entry(name, "sculpt", doc, tuple(fields), example, {}, fn))
        return fn
    return wrap


def mass(name: str, doc: str, fields: list[Field], example: str) -> Callable[[Any], Any]:
    """Masa propia de blob y carve: `fn(a, matriz) -> clay.field.Mass`."""
    def wrap(fn: Any) -> Any:
        _register(MASSES, Entry(name, "mass", doc, tuple(fields), example, {}, fn))
        return fn
    return wrap


# Campos que comparten todas las formas y los componentes: dónde se ponen.
PLACE = (
    Field("on", "seat", "Cara plana o plano donde se apoya. add sale de la cara; cut y hole entran"),
    Field("at", "place", "Centro de la base. Con `on`, [x, y] desde el centro de esa cara; sin él, [x, y, z] del diseño, o [x, y] con z = 0. Una lista de puntos la repite"),
    Field("dir", "direction", "Hacia dónde crece, si no hay `on`. Por defecto z"),
    Field("turn", "angle", "Giro sobre su base", default=0.0),
    Field("lift", "length", "Separa la base de su sitio, hacia donde crece; negativo la hunde", default=0.0),
)
