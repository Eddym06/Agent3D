"""Ejecuta un diseño paso a paso. Cada paso guarda su resultado: al cambiar una medida solo se rehace desde el primero que la usa."""

from __future__ import annotations

import hashlib
import math
import re
import threading
import time
from collections import OrderedDict
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field, fields, is_dataclass, replace
from functools import partial as bound
from types import SimpleNamespace
from typing import Any

import numpy as np
from build123d import Compound, Location, Shape
from nanocct.gp import gp_Trsf

from ...core import memory
from ...core.errors import A3DError
from ...core.geometry import tessellate
from ...core.materials import PRINTED, family
from ...core.models import Motor, Spring
from ..retouch import build as old
from ..retouch import solid
from ..verify.walls import least_wall
from . import bind as b
from . import builders, travel, twins
from . import syntax as s
from .body import Body, Root, combine, gather, moved, nothing_shared, renamed
from .clay import meshbody
from .drawing import Drawing
from .evaluate import Every, Scope, Wrong, close, value
from .registry import ASSEMBLY_OPS, DRAWS, OPS, PLACE, SCULPTS, SHAPES, SURFACE_SHAPES, SURFS, Entry, Field
from .units import LENGTH, MASS, NONE, Q, parse
from .units import kind as unit_kind

SECONDS, MAX_STEPS, MAX_COPIES, MAX_NEST = 60, 300, 400, 6
MAX_SUB_LEVELS = 3
FINISH = ("round", "chamfer", "draft", "hole", "cut", "thread", "relief", "mount")  # Si falla uno de estos, el material sigue ahí y lo de después se puede mirar
ON_MESH = ("add", "cut", "keep", "hole", "hollow", "repeat", "spin", "mirror")  # Lo que vale en una pieza de malla, además de esculpir
SIDES = {"top": (0, 0, 1), "bottom": (0, 0, -1), "right": (1, 0, 0), "left": (-1, 0, 0), "back": (0, 1, 0), "front": (0, -1, 0)}


@dataclass(frozen=True)
class Drawn:
    """Lo que devuelve una forma. `segments` son los puntos de su contorno, para numerar los lados; `names` nombra cada cara
    cuando la forma lo sabe mejor que el motor (un tubo sabe dónde empieza su recorrido y cuál es su hueco)."""

    shape: Any
    segments: tuple[tuple[float, ...], ...] = ()
    names: Callable[[Any], tuple[str, ...]] | None = None
    notes: tuple[str, ...] = ()
    said: str = ""  # Lo que conviene contar de ella además de su nombre
    route: dict[str, Any] | None = None  # Lo que mide su recorrido, si sigue uno
    rail: Any = None  # Ese recorrido, para poner cosas a lo largo


@dataclass(frozen=True)
class Tool:
    """Lo que un paso sumó o quitó, para poder copiarlo."""

    mode: str
    body: Body


@dataclass(frozen=True)
class State:
    body: Body
    tools: tuple[tuple[str, tuple[Tool, ...]], ...] = ()
    said: str = ""
    notes: tuple[str, ...] = ()
    drawing: Any = None  # El dibujo plano que deja un paso de dibujo, para no rehacerlo
    data: Any = None  # Lo que un paso deja como dato, como el desplegado de una chapa
    surface: Any = None  # La superficie abierta que deja un paso de superficie
    bought: str | None = None  # Identificador de la pieza comprada, si este paso la trae
    mounts: tuple[tuple[str, Any], ...] = ()  # Puntos de montaje que deja este paso
    copied: tuple[tuple[str, str, str], ...] = ()  # Patrones de agujeros que este paso tomó de otra pieza
    route: dict[str, Any] | None = None  # Lo que mide el recorrido de una pieza alargada
    rail: Any = None


class Cache:
    # Un conjunto de 600 piezas gasta de 2000 a 3000 pasos: si no caben todos, cada cambio lo recalcula entero.
    def __init__(self, size: int = 6000) -> None:
        self.size, self.data, self.lock, self.hits = size, OrderedDict(), threading.Lock(), 0  # type: ignore[var-annotated]
        self.fresh: set[str] = set()  # Pasos que acaba de hacer otro proceso: la primera vez que se piden no cuentan como reutilizados
        self.seen = builders.Seen()
        self.shelf: Any = None  # Dónde guardar en disco lo que cuesta mucho hacer

    def get(self, key: str, disk: bool = False) -> State | None:
        with self.lock:
            if key in self.data:
                self.data.move_to_end(key)
                self.hits += 1
                return self.data[key]
        state = builders.fetch(self.shelf, key) if disk else None
        if state is not None:
            self.put(key, state)
        return state

    def was_fresh(self, key: str) -> bool:
        with self.lock:
            new = key in self.fresh
            self.fresh.discard(key)
            return new

    def put(self, key: str, state: State, fresh: bool = False) -> None:
        with self.lock:
            if fresh:
                self.fresh.add(key)
            self.data[key] = state
            self.data.move_to_end(key)
            while len(self.data) > self.size:
                self.data.popitem(last=False)

    def slim(self) -> None:
        """Con la memoria justa: queda lo último, para que el próximo cambio pequeño siga siendo rápido."""
        with self.lock:
            while len(self.data) > 200:
                self.data.popitem(last=False)

    def clear(self) -> None:
        with self.lock:
            self.data.clear()
            self.fresh.clear()
            self.seen = builders.Seen()


CACHE = Cache()
memory.cleaners.append(CACHE.slim)


@dataclass(frozen=True)
class GearOut:
    """Un engranaje recto, corona o cremallera de un paso: sus medidas y dónde nace en su pieza."""

    step: str
    kind: str  # wheel | ring | rack | cone
    module: float
    teeth: int
    pressure: float
    gap: float
    shift: float
    height: float
    outer: float | None
    back: float | None
    frames: tuple[tuple[float, ...], ...]  # Matrices 4×4 (fila a fila) de sus copias, en ejes de la pieza
    helix: float = 0.0  # Grados, positivo a derechas
    double: bool = False  # En espiga
    mate: int = 0  # En un cónico, los dientes de la otra rueda
    axes: float = 0.0  # En un cónico, el ángulo entre los ejes, en grados


@dataclass(frozen=True)
class CouplingOut:
    """Una relación entre dos uniones: el valor de `second` es `ratio` por el de `first`."""

    name: str
    kind: str  # gear | rack | screw | belt | ratio
    first: str
    second: str
    ratio: float  # q_segundo = ratio · q_primero (grados, mm o mm/grado según el par)
    pitch: float | None = None  # Avance por vuelta, en mm, en un tornillo
    radius: float | None = None  # Radio primitivo de la primera polea, en mm
    pressure: float | None = None  # Ángulo de presión de los dientes, en grados
    backlash: float | None = None  # Juego total entre dientes, en lo que mide `second`
    loss: float | None = None  # Parte del esfuerzo que se pierde rozando
    teeth: dict[str, Any] | None = None  # Medidas de los dientes, para calcular lo que aguantan


@dataclass(frozen=True)
class MeshOut:
    """Un engrane colocado con `mesh` o con `place … on gear`: distancia y giro inicial calculados."""

    name: str
    first_piece: str
    first_gear: str
    second_piece: str
    second_gear: str
    distance: float
    rotation_deg: float


@dataclass
class Result:
    name: str
    body: Body
    steps: list[dict[str, Any]] = field(default_factory=list)
    params: list[dict[str, Any]] = field(default_factory=list)
    checks: list[dict[str, Any]] = field(default_factory=list)
    settings: dict[str, str] = field(default_factory=dict)
    notes: list[str] = field(default_factory=list)
    skipped: list[str] = field(default_factory=list)
    reused: int = 0
    flat: dict[str, Any] = field(default_factory=dict)  # Desplegados, por paso
    bought: str | None = None  # Identificador de la pieza comprada, si el diseño la trae
    mounts: dict[str, MountOut] = field(default_factory=dict)  # Puntos de montaje, por paso
    copied: list[tuple[str, str, str]] = field(default_factory=list)  # (paso, pieza, punto) de cada patrón tomado de otra
    gears: list[GearOut] = field(default_factory=list)  # Engranajes rectos, coronas y cremalleras de sus pasos
    strands: dict[str, tuple[Any, Any]] = field(default_factory=dict)  # De cada pieza larga, sus campos ya calculados y su recorrido: lo que se edita a mano


@dataclass
class MountOut:
    """Punto de montaje con nombre: un eje, una cara de apoyo o un patrón de agujeros, en ejes de su pieza."""

    kind: str  # axis | face | pattern
    origin: tuple[float, float, float]
    direction: tuple[float, float, float]
    radius: float | None = None
    centers: tuple[tuple[float, float, float], ...] = ()  # Una línea de eje por agujero, en un patrón


@dataclass
class PieceOut:
    """Una pieza de un conjunto: su forma, su sitio y lo que se dijo de ella."""

    name: str  # Identificador en el conjunto
    label: str  # Texto visible
    body: Body
    matrix: Any  # Local a conjunto, 4×4 (la misma forma que usa `Pose`)
    settings: dict[str, str] = field(default_factory=dict)
    params: list[dict[str, Any]] = field(default_factory=list)
    steps: list[dict[str, Any]] = field(default_factory=list)
    checks: list[dict[str, Any]] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    skipped: list[str] = field(default_factory=list)
    reused: int = 0
    flat: dict[str, Any] = field(default_factory=dict)
    bought: str | None = None  # Identificador de la forma comprada, si la pieza lo es
    mounts: dict[str, MountOut] = field(default_factory=dict)
    copied: list[tuple[str, str, str]] = field(default_factory=list)
    gears: list[GearOut] = field(default_factory=list)
    rails: dict[str, Any] = field(default_factory=dict)  # Recorridos de sus pasos que son piezas largas
    strands: dict[str, tuple[Any, Any]] = field(default_factory=dict)


@dataclass
class JointOut:
    """Una unión del conjunto, con su origen y su eje en coordenadas del conjunto."""

    name: str
    type: str  # fixed, revolute, slider, cylindrical o ball
    parent: str
    child: str
    origin: tuple[float, float, float]
    axis: tuple[float, float, float]
    limits: tuple[float, float] | None = None  # grados o mm, según el grado de libertad
    limits2: tuple[float, float] | None = None  # mm en cylindrical (su avance)
    motor: Motor | None = None  # Motor con velocidad y esfuerzo máximo, como datos
    spring: Spring | None = None


@dataclass
class FitOut:
    """Un encaje declarado entre un eje y un agujero, con su holgura radial (mm por lado)."""

    name: str
    kind: str  # press, snap, turn o slide
    clearance: float
    shaft_piece: str
    shaft_step: str
    shaft_face: str
    hole_piece: str
    hole_step: str
    hole_face: str
    shaft_radius: float
    hole_radius: float
    actual_clearance: float
    origin: tuple[float, float, float]
    axis: tuple[float, float, float]


@dataclass
class AssemblyResult:
    """Texto → conjunto: piezas colocadas, uniones y encajes como datos simples."""

    name: str
    pieces: list[PieceOut] = field(default_factory=list)
    joints: list[JointOut] = field(default_factory=list)
    fits: list[FitOut] = field(default_factory=list)
    params: list[dict[str, Any]] = field(default_factory=list)
    checks: list[dict[str, Any]] = field(default_factory=list)
    settings: dict[str, str] = field(default_factory=dict)
    notes: list[str] = field(default_factory=list)
    skipped: list[str] = field(default_factory=list)
    reused: int = 0
    body: Body = field(default_factory=lambda: Body(None))  # Vistas juntas, para leer y para las pruebas
    shared: list[list[str]] = field(default_factory=list)  # Grupos de piezas que comparten la misma forma
    couplings: list[CouplingOut] = field(default_factory=list)  # Relaciones entre uniones
    meshes: list[MeshOut] = field(default_factory=list)  # Engranes colocados con distancia y giro calculados
    clears: list[travel.ClearOut] = field(default_factory=list)  # Reglas clear: choques en todo el movimiento
    reaches: list[travel.ReachOut] = field(default_factory=list)  # Reglas reach: alcance de una cara
    routes: list[str] = field(default_factory=list)  # Piezas cuyo recorrido pasa por otras
    crossed: list[str] = field(default_factory=list)  # Las que, tras mover algo a mano, atraviesan otra
    # Solo con `partial`: lo que falló, lo que se dejó por culpa de eso y las piezas que se cortan.
    failed: list[dict[str, Any]] = field(default_factory=list)
    omitted: list[dict[str, str]] = field(default_factory=list)
    clashes: list[dict[str, Any]] = field(default_factory=list)
    known: list[str] = field(default_factory=list)  # Los nombres que valen, si algo falló por uno que no existe
    lost: dict[str, str] = field(default_factory=dict)  # Nombre que no salió → lo que falló primero

    @property
    def steps(self) -> list[dict[str, Any]]:
        return [{"name": f"{p.name}.{x['name']}", **{k: v for k, v in x.items() if k != "name"}} for p in self.pieces for x in p.steps]


def _sculpted_note(body: Body, piece: str = "") -> str:
    off = f"{max(body.shape.info['deviation_mm'], 0.01):.2f}".replace(".", ",")
    return f"Pieza esculpida{f' («{piece}»)' if piece else ''}: es una malla, no una forma exacta (se aparta unos {off} mm). No sale a STEP ni admite redondeos; su resistencia se calcula como borrador."


def _shape_key(shape: Any) -> str:
    """Huella estable de una forma comprada, para que un STEP nuevo invalide lo guardado."""
    if hasattr(shape, "manifold"):
        return hashlib.sha1(b"".join(x.tobytes() for x in shape.arrays)).hexdigest()
    box = shape.bounding_box(optimal=False)
    # El sitio de cada cara también cuenta: una pieza y su espejo tienen las mismas áreas, el mismo volumen y la misma caja.
    faces = sorted((f.geom_type.name, round(float(f.area), 4), round(float(getattr(f, "radius", 0.0) or 0.0), 6), tuple(round(float(x), 4) for x in f.center())) for f in shape.faces())
    data = (len(shape.solids()), round(float(solid.volume(shape)), 4), round(float(shape.area), 4),
            tuple(round(float(x), 6) for x in (*box.min, *box.max)), faces)
    return hashlib.sha1(repr(data).encode()).hexdigest()


def transform_about_z(turn: float) -> np.ndarray:
    m, a = np.eye(4), math.radians(turn)
    m[:2, :2] = [[math.cos(a), -math.sin(a)], [math.sin(a), math.cos(a)]]
    return m


def frame(at: np.ndarray, n: np.ndarray, local: np.ndarray, turn: float) -> np.ndarray:
    """Ejes de una forma puesta en `at` mirando a `n`. De frente a esa cara, x va a la derecha e y hacia arriba; en una horizontal, x es la X del diseño."""
    w = local.T @ n
    x = np.array([1.0, 0, 0]) if abs(w[2]) > 0.999 else solid._u(np.cross((0, 0, 1), w))
    x = solid._u(x - w * float(x @ w))
    y = np.cross(w, x)
    a = math.radians(turn)
    m = np.eye(4)
    m[:3, 0], m[:3, 2], m[:3, 3] = local @ (x * math.cos(a) + y * math.sin(a)), n, at
    m[:3, 1] = np.cross(m[:3, 2], m[:3, 0])
    return m


class Engine:
    """Lo que usa una operación. `body` es la pieza hasta ahora; `local` lleva de los ejes del bloque (la pieza, o un componente colocado) a los de la pieza."""

    def __init__(self, program: s.Program, original: Any = None, cache: Cache | None = None, quick: bool = False,
                 bought: Callable[[str], Any] | None = None, known: dict[str, PieceOut] | None = None) -> None:
        self.program, self.original, self.cache = program, original, cache or CACHE
        self.quick = quick  # Al fallar, no busca cuál es la mayor medida que sí cabe
        self.body, self.local = Body(None), np.eye(4)
        self.tools: dict[str, tuple[Tool, ...]] = {}
        self.data: Any = None
        self.surface: Any = None
        self.route: dict[str, Any] | None = None
        self.rail: Any = None
        self.beside: tuple[Any, list[float], str | None] | None = None  # Lo último que se puso a lo largo de una pieza larga: sobre cuál, dónde y en qué cara
        self.rails: dict[str, Any] = {}  # El recorrido de cada paso que es una pieza larga
        self.anchors: Callable[[Any], Any] | None = None  # Busca una cara de otra pieza ya colocada, para un recorrido
        self.notes: list[str] = []
        self.problems: list[s.Problem] = []
        self.spoiled: set[str] = set()  # Lo que falló y lo que depende de ello: no se vuelve a avisar
        self.blind = False  # Falta material que un paso no pudo poner: lo que sigue solo se mira por escrito
        self.out = Result(program.part.name, self.body)
        # Las piezas compradas se piden a quien ejecuta el diseño, por su identificador.
        self.bought_resolver: Callable[[str], Any] | None = bought
        self.known: dict[str, PieceOut] = known or {}  # Piezas anteriores del mismo conjunto
        self.assembly, self.locked = False, False  # locked: la pieza es comprada y no se puede cambiar
        self.shapes: dict[str, Any] = {}  # Formas compradas ya pedidas en esta ejecución
        # La forma de partida entra en la clave: con otra versión del STEP no vale nada de lo guardado.
        self.trail: list[str] = []
        self.firm = True
        self.key, self.count, self.start = f"forge {repr(original[1]) if original else ''}", 0, time.monotonic()

    def bought_shape(self, identifier: str) -> Any:
        """La forma de una pieza comprada, pedida a la función que la entrega. Se guarda para no pedirla dos veces."""
        if identifier in self.shapes:
            return self.shapes[identifier]
        if self.bought_resolver is None:
            raise Wrong(f"la pieza comprada «{identifier}» necesita que alguien le dé su forma.",
                        "Quien ejecuta el diseño pasa a make_assembly una función `bought` que devuelva cada forma por su identificador.")
        try:
            shape = self.bought_resolver(identifier)
        except Wrong:
            raise
        except A3DError:
            raise
        except Exception as exc:
            raise Wrong(f"no se pudo conseguir la forma de «{identifier}»: {exc}",
                        "Revisa la función `bought` que recibe make_assembly.") from None
        if shape is None:
            raise Wrong(f"no hay ninguna forma para la pieza comprada «{identifier}».",
                        "La función `bought` tiene que devolver una forma para cada identificador que nombre el diseño.")
        if not hasattr(shape, "faces"):
            raise Wrong(f"lo que entrega la función `bought` para «{identifier}» no es una forma.",
                        "Devuelve un Shape de build123d, como el de una pieza del proyecto.")
        if not solid._ok(shape):
            raise Wrong(f"la forma de la pieza comprada «{identifier}» no es un sólido cerrado y sano.",
                        "Revisa la forma que entrega la función `bought` (o su STEP).")
        solids = shape.solids()
        if len(solids) != 1:
            raise Wrong(f"la forma de la pieza comprada «{identifier}» tiene {len(solids)} sólidos y una pieza es uno.",
                        "Separa el STEP en una pieza por forma, o entrega solo la que uses.")
        self.shapes[identifier] = shape
        return shape

    # --- Para las operaciones -----------------------------------------------------------------------

    def bad(self, message: str, hint: str | None = None) -> Wrong:
        return Wrong(message, hint)

    def p(self, q: Any) -> np.ndarray:
        """Punto del bloque, en los ejes de la pieza."""
        return (self.local @ [*map(float, q), 1.0])[:3]

    def d(self, q: Any) -> np.ndarray:
        return solid._u(self.local[:3, :3] @ np.asarray(q, float))

    def box(self) -> tuple[np.ndarray, np.ndarray]:
        q = self.body.shape.bounding_box()
        return np.array(tuple(q.min)), np.array(tuple(q.max))

    def reach(self, at: np.ndarray) -> float:
        """Una distancia con la que seguro que se sale de la pieza."""
        if self.body.shape is None:
            return 1.0
        q = self.body.shape.bounding_box(optimal=False)  # Holgada, pero diez veces más rápida
        lo, hi = np.array(tuple(q.min)), np.array(tuple(q.max))
        return float(np.linalg.norm(hi - lo) + np.linalg.norm(at - (lo + hi) / 2)) + 1

    def need(self, what: str) -> None:
        if self.body.shape is None:
            raise Wrong(f"«{what}» necesita una pieza y aún no hay nada.", "Empieza con add.")

    def roots(self, ref: b.Faces) -> list[Root]:
        """Las raíces de esas caras. Si falta alguna, dice cuáles hay."""
        self.need("esa cara")
        out: list[Root] = []
        for step, label in ref.of:
            got = self.body.find(step, label)
            shown = step + (("" if label.startswith("[") else ".") + label if label else "")
            if not got:
                have = [x for x in self.body.labels(step, alive=False) if not x.startswith("[")]
                raise Wrong(f"«{shown}» no existe.{close(label or '', have)}", f"«{step}» tiene: {', '.join(have) or 'ninguna cara'}.")
            if not any(r.faces for r in got):
                raise Wrong(f"«{shown}» ya no está: un paso anterior la quitó entera.", f"De «{step}» quedan: {', '.join(x for x in self.body.labels(step) if not x.startswith('[')) or 'ninguna'}.")
            out += [r for r in got if r.faces]
        return out

    def faces(self, ref: b.Faces) -> list[Any]:
        return list(dict.fromkeys(f for r in self.roots(ref) for f in r.faces))

    def face(self, ref: b.Faces) -> Any:
        got = self.faces(ref)
        if len(got) != 1:
            raise Wrong(f"«{ref.text}» son {len(got)} caras y aquí va una.", _pick_one(self.body, ref.of[0][0], ref.of[0][1]))
        return got[0]

    def index(self, face: Any) -> int:
        return next(i for i, f in enumerate(self.body.shape.faces()) if f.is_same(face))

    def edges(self, ref: b.Edges, only: str | None = None) -> list[Any]:
        """Aristas de una cara, entre dos grupos de caras, o todas. `only`: convex o concave."""
        self.need("esas aristas")
        around: dict[Any, list[Any]] = {}
        for f in self.body.shape.faces():
            for e in f.edges():
                around.setdefault(e, []).append(f)
        real, picked = {e: fs for e, fs in around.items() if len(set(fs)) > 1}, {}
        for first, second in ref.of:
            if first is None:
                picked = dict.fromkeys(real)
                break
            a, other = set(self.faces(first)), set(self.faces(second)) if second else None
            mine = [e for e, fs in real.items() if any(f in a and (other is None or any(g in other for g in fs if g != f)) for f in fs)]
            if not mine and second:
                raise Wrong(f"«{first.text}» y «{second.text}» no se tocan.", "Con «a & b» salen las aristas donde se tocan dos caras. Con «a» sola, todas las de a.")
            picked |= dict.fromkeys(mine)
        got = list(picked)
        if only or ref.of[0][0] is None:
            keep = {}
            for e in got:
                bend = self._bend(e, list(dict.fromkeys(around[e])))
                if bend and (only is None or bend == only):
                    keep[e] = None
            got = list(keep)
        if not got:
            raise Wrong(f"«{ref.text}» no da ninguna arista{f' {only}' if only else ''}.", "Con «a & b» las dos caras tienen que tocarse. Con «a» sola salen todas las de a.")
        return got

    def _bend(self, edge: Any, around: list[Any]) -> str | None:
        """convex, concave o None si las caras siguen una en otra sin canto."""
        p = edge.position_at(0.5)
        n, m = (np.array(tuple(f.normal_at(p))) for f in around[:2])
        if float(n @ m) > 0.9995:
            return None
        return "concave" if solid.inside(self.body.shape, np.array(tuple(p)) + 1e-3 * solid._u(n - m)) else "convex"

    def seat(self, a: Any) -> tuple[list[np.ndarray], bool]:
        """Dónde va la forma: una matriz por punto, y si se apoya en una cara de la pieza."""
        turn, on_face, center = self.local[:3, :3], False, None
        self.beside = None
        if a.on is not None and a.dir is not None:
            raise Wrong("lleva `on` y `dir`: da solo uno.")
        if isinstance(a.on, b.Faces) and (rail := self.rails.get(a.on.of[0][0])) is not None and a.on.of[0][1] in rail.FACES:
            return self._along(a, rail, a.on.of[0][1]), True
        if isinstance(a.at, Every):
            raise Wrong("every reparte a lo largo de una pieza larga: necesita `on` con una cara de un strand.", "Para otras formas usa row, grid o ring.")
        if isinstance(a.on, b.Faces):
            roots, on_face = self.roots(a.on), True
            flat = [f for r in roots for f in r.faces]
            if any(f.geom_type.name != "PLANE" for f in flat):
                raise Wrong(f"«{a.on.text}» no es plana.", "Usa `at` con `dir`, o elige una cara plana.")
            n = solid._u(tuple(flat[0].normal_at()))
            p = np.array(tuple(flat[0].position_at(0.5, 0.5)))
            if any(float(solid._u(tuple(f.normal_at())) @ n) < 1 - 1e-6 or abs(float((np.array(tuple(f.position_at(0.5, 0.5))) - p) @ n)) > 1e-3 for f in flat[1:]):
                raise Wrong(f"«{a.on.text}» son varias caras en planos distintos.", "Elige una con un paso «cara = face near [x, y, z] mm» en su pieza, y usa ese nombre.")
            center = np.array(roots[0].center)
            center = center - n * float((center - p) @ n)
        elif isinstance(a.on, b.PlaneRef):
            n, center = turn @ np.array(b.PLANES[a.on.name], float), self.p((0, 0, 0))
        else:
            n = self.d(a.dir or (0, 0, 1))
            if a.at is None:
                raise Wrong("falta `at`, el punto donde se pone (o `on`, una cara).", "En el origen: at [0, 0, 0].")
        base = frame(np.zeros(3), n, turn, 0)
        out = []
        for q in a.at or ((0.0, 0.0),):
            if len(q) == 2:
                if center is None:  # Sin cara, [x, y] es sobre la mesa: z = 0
                    out.append((self.p((q[0], q[1], 0.0)), n))
                    continue
                spot = center + base[:3, 0] * q[0] + base[:3, 1] * q[1]
            else:
                spot = self.p(q)
                if on_face:  # Sobre una cara, el punto se lleva a ella; en un plano, [x, y, z] es ese punto
                    off = float((spot - center) @ n)
                    spot = spot - n * off
                    if abs(off) > 0.01:
                        self.notes.append(f"Un punto dado en `at` quedaba a {abs(off):.4g} mm de «{a.on.text}» y se llevó a esa cara. Para separarla: `lift`.")
            out.append((spot, n))
        if len(out) > MAX_COPIES:
            raise Wrong(f"son {len(out)} copias: el máximo es {MAX_COPIES}.")
        return [frame(p, n, turn, a.turn) for p, n in out], on_face

    def _along(self, a: Any, rail: Any, face: str | None) -> list[np.ndarray]:
        """Sobre una pieza larga, `at` es [lo recorrido desde el principio, hacia un lado]. Lo que se pone la sigue: su x va a lo largo."""
        if a.at is None:
            raise Wrong(f"falta `at`: a qué distancia del principio de «{a.on.text}».", "Ejemplos: at [20 mm, 0], at row([15 mm, 0], [50 mm, 0], 6), at every(5 mm).")
        long = rail.length
        if isinstance(a.at, Every):
            many = a.at.count or max(1, round(long / a.at.pitch) if rail.closed else math.floor(long / a.at.pitch + 1e-9))
            step = long / many if a.at.count or rail.closed else a.at.pitch
            first = 0.0 if rail.closed else (long - step * (many - 1)) / 2
            spots = [(first + step * k, 0.0) for k in range(many)]
            if a.at.pitch and abs(step - a.at.pitch) > 1e-6:
                self.notes.append(f"En {long:.4g} mm caben {many} seguidos: quedan cada {step:.4g} mm, no cada {a.at.pitch:.4g} mm.")
        else:
            if any(len(q) != 2 for q in a.at):
                raise Wrong(f"sobre «{a.on.text}», `at` lleva dos medidas: lo recorrido desde el principio y cuánto hacia un lado.", "Ejemplo: at [20 mm, 0].")
            spots = [(float(q[0]), float(q[1])) for q in a.at]
        if len(spots) > MAX_COPIES:
            raise Wrong(f"son {len(spots)} copias: el máximo es {MAX_COPIES}.")
        if out := [q for q, _ in spots if not -1e-6 <= q <= long + 1e-6]:
            raise Wrong(f"{out[0]:.4g} mm cae fuera: «{a.on.text}» mide {long:.4g} mm de largo.", "La primera medida de `at` va de 0 a su largo.")
        self.beside = rail, [q for q, _ in spots], face
        turn = transform_about_z(a.turn)
        return [rail.spot(q, across, face) @ turn for q, across in spots]

    def named(self, step: str, drawn: Drawn, high: float, m: np.ndarray) -> Body:
        """Coloca una forma y pone nombre a sus caras: start, end, sides, side[i], corner[i] y las seis direcciones."""
        faces, seg = drawn.shape.faces(), np.array([p[:2] for p in drawn.segments]) if drawn.segments else None
        names: list[set[str]] = []
        for f in faces:
            if drawn.names is not None:
                names.append(set(drawn.names(f)))
                continue
            c, flat = np.array(tuple(f.center())), f.geom_type.name == "PLANE"
            nz = abs(f.normal_at().Z) if flat else 0.0
            if flat and nz > 0.9999 and high and min(abs(c[2]), abs(c[2] - high)) < 1e-6:
                names.append({"start" if abs(c[2]) < 1e-6 else "end"})
                continue
            mine = {"sides"}
            if seg is not None:
                q = np.array(tuple(f.position_at(0.5, 0.5)))[:2]
                ends = np.roll(seg, -1, axis=0)
                along = np.clip(np.einsum("ij,ij->i", q - seg, ends - seg) / np.maximum(np.einsum("ij,ij->i", ends - seg, ends - seg), 1e-12), 0, 1)
                gap = np.linalg.norm(q - (seg + along[:, None] * (ends - seg)), axis=1)
                mine.add(f"side[{int(gap.argmin())}]" if gap.min() < 1e-5 and flat else f"corner[{int(np.linalg.norm(q - seg, axis=1).argmin())}]")
            names.append(mine)
        whole = np.eye(4)
        whole[:3, :3] = self.local[:3, :3].T @ m[:3, :3]
        ways = [whole[:3, :3] @ np.array(tuple(f.normal_at())) if f.geom_type.name == "PLANE" else None for f in faces]
        for side, way in SIDES.items():
            score = [float(w @ np.array(way)) if w is not None else -1.0 for w in ways]
            best = max(score)
            for i, x in enumerate(score):
                if best >= 0.7 and x > best - 1e-3:
                    names[i].add(side)
        if sum("sides" in x for x in names) == 1:
            next(x for x in names if "sides" in x).add("side")
        table = dict(zip(faces, names, strict=True))
        local = Body(drawn.shape, tuple(Root(frozenset(f"{step}|{n}" for n in table[f]), tuple(float(x) for x in f.center()), (f,)) for f in faces))  # type: ignore[arg-type]
        return moved(local, transform(m))

    def merge(self, bodies: list[Body]) -> Body:
        out = bodies[0]
        if len(bodies) > 1 and (got := gather(bodies)) is not None:
            return got
        for x in bodies[1:]:
            got = combine("add", out, x)
            if got is None:
                raise Wrong("no se pudieron juntar las copias con un resultado fiable.", "Sepáralas o haz que se metan una en otra unas décimas.")
            out = got
        return out

    def many(self, step: str, bodies: list[Body]) -> list[Body]:
        """Con varias copias, cada una se nombra también por su número: patas[1].top."""
        if len(bodies) == 1:
            return bodies
        return [renamed(x, lambda n, k=k: (n, n.replace(f"{step}|", f"{step}|[{k}].", 1))) for k, x in enumerate(bodies)]

    def apply(self, step: str, mode: str, tool: Body) -> float:
        """Suma, resta o deja lo común, y guarda la herramienta para poder copiarla. Devuelve cuánto cambió el volumen."""
        before = self.body.volume
        if self.body.shape is None:
            if mode != "add":
                raise Wrong("aún no hay pieza a la que quitar material.", "Empieza con add.")
            self.body = tool
        else:
            out = combine(mode, self.body, tool)
            if out is None:
                raise Wrong("no se pudo hacer con un resultado fiable.", "Mueve la forma unas centésimas: suele pasar cuando dos superficies solo se tocan por una línea.")
            if out.shape is None:
                raise Wrong("no quedaría nada de la pieza.")
            self.body = out
        change = self.body.volume - before
        if abs(change) < 1e-6:
            raise Wrong("no cambia nada: la forma no toca material nuevo.", "Revisa `at`, `on` y `dir`.")
        self.tools[step] = (*self.tools.get(step, ()), Tool(mode, tool))
        return change

    def legacy(self, call: str, **fields: Any) -> tuple[Any, str]:
        """Usa una operación de las recetas (`retouch/build.py`) sobre la forma actual. Las caras van por su índice."""
        job = _Legacy(old.Exact(self.body.shape), np.linalg.inv(self.local), {}, {}, lambda _: None)
        said = getattr(job, "_" + call)(SimpleNamespace(**fields))
        self.notes += job.notes
        return job.body.shape, said

    # --- El recorrido -------------------------------------------------------------------------------

    def run(self, params: dict[str, Any] | None = None) -> Result:
        scope = Scope()
        known = {x.name for x in self.program.part.body if x.kind == "param"}
        if extra := set(params or {}) - known:
            raise A3DError("param_unknown", f"El diseño no tiene la medida {', '.join(sorted(extra))}.", status=422, hint=f"Tiene: {', '.join(sorted(known)) or 'ninguna'}.")
        self.block(self.program.part, scope, "", params or {}, 0)
        if self.problems:
            raise s.fail(self.problems, "forge_failed")
        if self.body.clay is not None:
            try:
                self._solidify()
            except Wrong as w:
                raise s.fail([s.Problem(self.program.part.line, w.message, w.hint)], "forge_failed") from None
        if self.body.shape is None:
            raise s.fail([s.Problem(self.program.part.line, "el diseño no crea ninguna pieza.", "Añade al menos un paso «cuerpo = add …».")], "forge_failed")
        if (n := len(self.body.shape.solids())) > 1:
            raise A3DError("broken_apart", f"El diseño deja {n} trozos sueltos.", status=422, hint="Haz que se metan uno en otro unas décimas, o crea una pieza por cada uno." + (" Al esculpir, también sale así una pared más fina que la celda (`detail`)." if self.body.mesh else "") + " No se ha cambiado nada.")
        if self.body.mesh:
            self.notes.append(_sculpted_note(self.body))
        self._strained()
        self.out.body, self.out.notes = self.body, list(dict.fromkeys(self.notes))
        self.checks(scope)
        return self.out

    def _strained(self) -> None:
        """Avisa si un recorrido lleva un radio menor que el que aguanta su material al doblarlo."""
        if any("route" in x for x in self.out.steps):
            from .ops.strand import lasting

            self.notes += [f"«{x['name']}»: {told}" for x in self.out.steps if "route" in x and (told := lasting(x["route"], self.out.settings.get("material")))]

    def _solidify(self) -> None:
        from .ops.sculpt import solidify

        solidify(self)

    def block(self, block: s.Block, scope: Scope, prefix: str, params: dict[str, Any], deep: int) -> None:
        for x in block.body:
            broken = len(self.problems)
            if self.problems and x.kind != "set" and _uses(x) & self.spoiled:
                self.spoiled.add(x.name)
                self.blind = self.blind or (x.kind == "step" and x.word not in FINISH)
                continue
            try:
                if x.kind == "param":
                    self.param(x, scope, params, prefix)
                elif x.kind == "let":
                    self.fresh(x.name, scope)
                    scope.values[x.name] = value(x.value, scope)
                elif x.kind == "set" and not prefix:
                    got = value(x.value, Scope(), words=True)
                    if x.word == "weighs":
                        if block.kind == "assembly":
                            raise Wrong("«weighs» es de cada pieza, no del conjunto.", "Escríbelo dentro de su piece.")
                        if not isinstance(got, Q) or got.d != MASS or got.v <= 0:
                            raise Wrong("«weighs» lleva un peso, como weighs 13 g.")
                        self.out.settings[x.word] = repr(got.v)
                        continue
                    if not isinstance(got, str):
                        raise Wrong(f"«{x.word}» lleva una palabra o un texto.")
                    self.out.settings[x.word] = got
                elif x.kind == "step":
                    self.step(x, scope, prefix, deep)
            except Wrong as w:
                self.problems.append(s.Problem(x.line, f"{f'«{x.name}»: ' if x.name else ''}{w.message}", w.hint))
            except A3DError as e:
                if e.code == "forge_failed":
                    raise
                self.problems.append(s.Problem(x.line, f"«{x.name}»: {e.message}", e.hint))
            if len(self.problems) > broken:
                # Se sigue para decir de una vez todo lo que está mal, sin contar lo que falla solo por esto.
                if deep or len(self.problems) >= 8 or self.count > MAX_STEPS or time.monotonic() - self.start > SECONDS / 2:
                    return
                self.spoiled.add(x.name)
                self.blind = self.blind or (x.kind == "step" and x.word not in FINISH)

    def fresh(self, name: str, scope: Scope) -> None:
        if name in scope.values or name in scope.steps or name in scope.skipped or name in scope.drawings or name in scope.surfaces:
            raise Wrong("ese nombre ya está usado.", "Cada medida, valor y paso lleva un nombre distinto.")

    def param(self, x: s.Stmt, scope: Scope, given: dict[str, Any], prefix: str) -> None:
        self.fresh(x.name, scope)
        v = value(x.value, scope, words=True)
        if isinstance(v, list) or isinstance(v, bool):
            raise Wrong("un param es un número o una palabra.", "Para puntos y listas usa let.")
        # La unidad en que está escrita: la toma el margen, y en ella se dice y se cambia.
        written = getattr(x.value.a if isinstance(x.value, s.Neg) else x.value, "unit", None)
        low = high = None
        if x.low is not None:
            if not isinstance(v, Q):
                raise Wrong("solo un número tiene mínimo y máximo.")
            low, high = (self._as(value(e, scope), v, written) for e in (x.low, x.high))
            if low.v > high.v:
                raise Wrong(f"el mínimo ({low}) es mayor que el máximo ({high}).")
        options = value(x.options, scope, words=True) if x.options is not None else None
        if isinstance(options, list):
            options = [self._as(o, v, written) for o in options]
        if x.name in given:
            new = given[x.name]
            if isinstance(new, Q) and isinstance(v, Q) and new.d != v.d and not (new.v == 0 and new.d == NONE):
                raise Wrong(f"en «{x.name}» va {unit_kind(v.d)}, no {unit_kind(new.d)} ({new}).")
            if isinstance(new, str) != isinstance(v, str):
                raise Wrong(f"en «{x.name}» va un valor como {v}.")
            v = new if isinstance(new, (Q, str)) else self._as(Q(float(new)), v, written)
        if low is not None and not low.v - 1e-9 <= v.v <= high.v + 1e-9:  # type: ignore[union-attr]
            raise Wrong(f"{v} se sale de su margen, de {low} a {high}.", "Cambia el valor o el margen.")
        if options is not None and not any(o == v for o in options):
            raise Wrong(f"{v} no está entre sus opciones: {', '.join(map(str, options))}.")
        scope.values[x.name] = v
        if not prefix:
            unit = "" if isinstance(v, str) else written or str(v).partition(" ")[2]
            literal = isinstance(x.value.a if isinstance(x.value, s.Neg) else x.value, (s.Num, s.Name, s.Text)) and not (isinstance(x.value, s.Name) and isinstance(v, Q))
            one = lambda q: q if isinstance(q, str) else round(q.v / parse(unit)[0], 9) if written else float(str(q).partition(" ")[0])  # noqa: E731
            self.out.params.append({"name": x.name, "label": x.label or x.name, "value": one(v), "unit": unit, **({"min": one(low), "max": one(high)} if low is not None else {}), **({"options": [one(o) for o in options]} if options else {}), **({} if literal else {"formula": True}), "line": x.line})

    @staticmethod
    def _as(q: Any, like: Any, written: str | None = None) -> Any:
        """Un número suelto toma la unidad del valor al que acompaña: `40 mm in 20..80`."""
        if isinstance(q, Q) and isinstance(like, Q):
            if q.d == NONE and like.d != NONE:
                from .units import KINDS
                unit = written or KINDS.get(like.d, ("", ""))[1]
                return Q(q.v * (parse(unit)[0] if unit else 1), like.d)
            if q.d != like.d:
                raise Wrong(f"{q} no es {unit_kind(like.d)}.")
        return q

    def step(self, x: s.Stmt, scope: Scope, prefix: str, deep: int) -> None:
        self.fresh(x.name, scope)
        if x.when is not None:
            yes = value(x.when, scope)
            if not isinstance(yes, bool):
                raise Wrong("«when» lleva una comparación, como alto > 50 mm.")
            if not yes:
                scope.skipped.add(x.name)
                self.out.skipped.append(prefix + x.name)
                return
        self.count += 1
        if self.count > MAX_STEPS:
            raise Wrong(f"el diseño pasa de {MAX_STEPS} pasos.")
        if time.monotonic() - self.start > SECONDS:
            raise Wrong(f"el diseño lleva más de {SECONDS} s.", "Quita copias o roscas talladas mientras lo ajustas.")
        full = prefix + x.name
        if x.word in self.program.components:
            return self.component(x, scope, full, deep)
        entry, terms, fields = self._entry(x, scope)
        if self.locked and entry.name != "mount":
            raise Wrong(f"«{self.out.name}» es una pieza comprada y no se puede cambiar: «{x.word}» cambiaría su forma.",
                        "Sobre una pieza comprada solo valen puntos de montaje: nombre = mount …")
        if entry.group not in ("draw", "surface", "sculpt", "mass") and x.word not in SCULPTS:
            if self.body.clay is not None:
                self._solidify()
            if self.body.mesh and x.word not in ON_MESH:
                raise Wrong(f"«{x.word}» necesita superficies exactas y esta pieza es de malla, porque se ha esculpido.",
                            f"En una pieza esculpida valen {', '.join(ON_MESH)}. Un redondeo se hace con `soft` al fundir, o con smooth antes de lo exacto.")
        a = b.bind(x.word, terms, fields, scope, entry.example)
        if self.blind:
            self.spoiled.add(x.name)  # Está bien escrito; si cabe o no, se sabrá cuando esté lo que falta
            return
        gear = self._record_gear(full, x.word, entry.name, a)
        if entry.name == "strand":
            self._settle(a, scope)
        extra: Any = ""
        if entry.name == "import" and getattr(a, "what", None) == "bought" and a.id:
            extra = _shape_key(self.bought_shape(a.id))
        elif entry.name == "pocket":
            target = self.known.get(a.piece)
            extra = _shape_key(target.body.shape) if target is not None and target.body.shape is not None else "missing"
        elif entry.name == "pattern":
            target = self.known.get(a.of[0])
            point = target.mounts.get(a.of[1]) if target is not None else None
            extra = repr(None if point is None else (point.kind, point.origin, point.direction, point.radius, point.centers))
        # La clave lleva los valores ya calculados: una medida que este paso no usa no lo invalida.
        shown = repr((self.key, full, x.word, entry.name, sorted(vars(a).items(), key=lambda kv: kv[0]), self.local.round(9).tolist(), extra))
        self.key = hashlib.sha1(shown.encode()).hexdigest()
        self.trail.append(self.key)
        self.firm = self.firm and " at 0x" not in shown and "..." not in shown  # Con una dirección de memoria o un valor recortado, la clave solo vale en esta sesión
        before = self.body.volume
        self.data = self.route = self.rail = None
        if (hit := self.cache.get(self.key, self.firm)) is not None:
            self.body, self.tools = hit.body, dict(hit.tools)
            self.notes += hit.notes
            said = hit.said
            self.data, self.route, self.rail = hit.data, hit.route, hit.rail
            self.surface = hit.surface
            if hit.bought is not None:
                self.out.bought, self.locked = hit.bought, True
            if hit.mounts:
                self.out.mounts.update(hit.mounts)
            self.out.copied.extend(hit.copied)
            if entry.group == "draw":
                scope.drawings[x.name] = hit.drawing
            if entry.group == "surface":
                scope.surfaces[x.name] = hit.surface
            self.out.reused += not self.cache.was_fresh(self.key)
        else:
            had, began = len(self.notes), time.perf_counter()
            if entry.group == "draw":
                said = self._draw(entry, x.name, prefix, full, scope, a)
            elif entry.group == "surface":
                said = self._surface(entry, x.name, prefix, full, scope, a)
            else:
                run: Callable[..., str] = (SCULPTS.get(x.word) or OPS.get(x.word) or ASSEMBLY_OPS[x.word]).run
                said = run(self, full, a, entry) if entry.group in ("shape", "mass") else run(self, full, a)
            mounts = ((full, self.out.mounts[full]),) if full in self.out.mounts else ()
            state = State(self.body, tuple(self.tools.items()), said, tuple(self.notes[had:]), scope.drawings.get(x.name), self.data,
                          scope.surfaces.get(x.name), self.out.bought, mounts, tuple(c for c in self.out.copied if c[0] == full), self.route, self.rail)
            self.cache.put(self.key, state)
            if self.firm:
                builders.shelve(self.cache.shelf, self.key, state, time.perf_counter() - began)
        if gear is not None:
            self.out.gears.append(gear)
        if self.data is not None:
            self.out.flat[full] = self.data
        if entry.group not in ("draw", "surface"):
            scope.steps[x.name] = full
        record: dict[str, Any] = {"name": full, "op": x.word, "line": x.line, "text": said, "volume_change_mm3": round(self.body.volume - before, 2)}
        if self.body.clay is not None and entry.group != "draw":
            del record["volume_change_mm3"]  # Aún no hay malla que medir
        if self.data is not None:
            record["flat"] = self.data
        if self.route is not None:
            record["route"] = self.route
            self.rails[full] = self.rail
            self.out.strands[full] = a, self.rail
        self.out.steps.append(record)

    def _settle(self, a: Any, scope: Scope) -> None:
        """Cambia lo que nombra un recorrido por su sitio. Si nombra algo, ya dice dónde va la pieza."""
        from .ops.strand_ref import scoped, settle

        named = [x.text for x in a.through if isinstance(x, (b.Ask, b.Beside)) or isinstance(x, b.Round) and x.node is not None]
        if named:
            for k in ("on", "at", "dir", "turn", "lift"):
                if getattr(a, k):
                    raise Wrong(f"sobra «{k}»: su recorrido pasa por «{named[0]}», que ya dice dónde va.", f"Quita «{k}», o da todo el recorrido con puntos.")
        if a.on is None and a.at is None:
            a.at = ((0.0, 0.0, 0.0),)
        a.through = settle(a.through, scoped(self, scope), np.linalg.inv(self.local))

    def _record_gear(self, full: str, word: str, entry_name: str, a: Any) -> GearOut | None:
        """Guarda las medidas y el sitio de un engranaje recto, corona o cremallera para poder engranarlo después."""
        if word != "add" or entry_name != "gear":
            return None
        where, _ = self.seat(a)
        high = getattr(a, "h", None)
        frames = []
        for m in where:
            m = m.copy()
            m[:3, 3] += m[:3, 2] * float(a.lift)
            if getattr(a, "center", False) and high is not None:
                m[:3, 3] -= m[:3, 2] * float(high) / 2
            frames.append(tuple(float(v) for v in m.reshape(-1)))
        kind = "rack" if a.rack else "ring" if a.internal else "cone" if a.bevel is not None else "wheel"
        def maybe(name: str) -> float | None:
            raw = getattr(a, name, None)
            return None if raw is None else float(raw)
        return GearOut(full, kind, float(a.module), int(a.teeth), float(a.pressure), float(a.gap), float(a.shift),
                       float(high) if high is not None else 0.0, maybe("outer"), maybe("back"), tuple(frames), float(a.helix), bool(a.herringbone), int(a.bevel or 0), float(a.axes) if a.bevel else 0.0)

    def _draw(self, entry: Entry, name: str, prefix: str, full: str, scope: Scope, a: Any) -> str:
        """Un dibujo plano no cambia la pieza: se guarda con su nombre para los pasos que lo usan."""
        drawing, said = entry.run(self, full, a)
        if not isinstance(drawing, Drawing):
            raise Wrong("esa operación de dibujo no ha dado un dibujo.")
        scope.drawings[name] = drawing
        return said

    def _surface(self, entry: Entry, name: str, prefix: str, full: str, scope: Scope, a: Any) -> str:
        """Una superficie abierta no cambia la pieza: se guarda con su nombre para darle grosor."""
        from .ops.surfaces import SkinSurface

        surface, said = entry.run(self, full, a)
        if not isinstance(surface, SkinSurface):
            raise Wrong("esa operación de superficie no ha dado una superficie.")
        scope.surfaces[name] = surface
        return said

    def _entry(self, x: s.Stmt, scope: Scope) -> tuple[Entry, list[Any], tuple[Field, ...]]:
        """La operación y sus campos. add, cut y keep toman además los de la forma que sigue."""
        if (tool := SCULPTS.get(x.word)) is not None:
            return self._sculpt(tool, x, scope)
        if (draw := DRAWS.get(x.word)) is not None:
            return draw, x.terms, draw.fields
        if (surf := SURFS.get(x.word)) is not None:
            return surf, x.terms, surf.fields
        op = OPS.get(x.word) or ASSEMBLY_OPS.get(x.word)
        if op is None:
            if x.word in SHAPES or x.word in SURFACE_SHAPES:
                shape_ = SHAPES.get(x.word) or SURFACE_SHAPES[x.word]
                raise Wrong(f"«{x.word}» es una forma: di si se suma o se quita.", f"Ejemplo: {shape_.example}")
            names = [*OPS, *ASSEMBLY_OPS]
            raise Wrong(f"no existe la operación «{x.word}».{close(x.word, [*names, *self.program.components])}", f"Hay: {', '.join(names)}." + (f" Componentes: {', '.join(self.program.components)}." if self.program.components else ""))
        if x.word not in ("add", "cut", "keep"):
            return op, x.terms, op.fields
        first = x.terms[0] if x.terms else None
        if isinstance(first, s.Name) and first.id in scope.skipped:
            raise Wrong(f"«{first.id}» no se ha hecho: su condición «when» no se cumple.", "Pon la misma condición a los pasos que dependen de él.")
        shape = (SHAPES.get(first.id) or SURFACE_SHAPES.get(first.id)) if isinstance(first, s.Name) else None
        if shape is None and isinstance(first, s.Name) and first.id in scope.drawings:
            from .ops.draw import entry_for

            shape = entry_for(first.id)
            return shape, x.terms, shape.fields + op.fields
        if shape is None and isinstance(first, s.Name) and first.id in scope.surfaces:
            raise Wrong(f"«{first.id}» es una superficie: dale grosor antes de sumarla.", f"Ejemplo: {x.word} thicken {first.id} by 2 mm at [0, 0, 0]")
        if shape is None:
            said = s.show(first) if first is not None else "nada"
            drawings = f" Dibujos: {', '.join(scope.drawings)}." if scope.drawings else ""
            shapes = [*SHAPES, *SURFACE_SHAPES]
            raise Wrong(f"tras «{x.word}» va una forma, no «{said}».{close(said, shapes)}", f"Hay: {', '.join(shapes)}.{drawings}")
        return shape, x.terms[1:], shape.fields + op.fields

    def _sculpt(self, tool: Entry, x: s.Stmt, scope: Scope) -> tuple[Entry, list[Any], tuple[Field, ...]]:
        """Un paso de esculpido. blob y carve toman además los campos de la masa que sigue."""
        if x.word not in ("blob", "carve"):
            return tool, x.terms, tool.fields
        from .ops.sculpt import entry_for

        first = x.terms[0] if x.terms else None
        shape = entry_for(first.id) if isinstance(first, s.Name) else None
        terms = x.terms[1:]
        if shape is None and isinstance(first, s.Name) and first.id in scope.drawings:
            from .ops.draw import entry_for as drawn

            shape, terms = drawn(first.id), x.terms
        if shape is None:
            said = s.show(first) if first is not None else "nada"
            raise Wrong(f"tras «{x.word}» va una masa, no «{said}».", f"Hay: sphere, ellipsoid, cushion, limb y las formas de add ({', '.join(SHAPES)}).")
        fields = shape.fields + tuple(f for f in tool.fields if shape.get(f.name) is None)
        return replace(shape, group="mass"), terms, fields

    def component(self, x: s.Stmt, scope: Scope, full: str, deep: int) -> None:
        """Un componente es un trozo de diseño con sus medidas. Se coloca como una forma y sus pasos se nombran con punto: tapa.cuerpo.top."""
        block = self.program.components[x.word]
        if deep >= MAX_NEST:
            raise Wrong(f"hay más de {MAX_NEST} componentes metidos uno en otro.", "Un componente no puede usarse a sí mismo.")
        places, own = {f.name: f for f in PLACE}, {p.name for p in block.params}
        placed: list[Any] = []
        inner = Scope()
        for p in block.params:
            inner.values[p.name] = value(p.value, inner, words=True)
        i = 0
        while i < len(x.terms):
            t = x.terms[i]
            if not isinstance(t, s.Name) or t.id not in {*own, *places} or i + 1 >= len(x.terms):
                raise Wrong(f"«{x.word}» no sabe qué hacer con «{s.show(t)}».{close(s.show(t), [*own, *places])}", f"Medidas: {', '.join(sorted(own)) or 'ninguna'}. Sitio: {', '.join(places)}.")
            if t.id in own:
                was, new = inner.values[t.id], value(x.terms[i + 1], scope, words=True)
                if type(was) is not type(new):
                    raise Wrong(f"en «{t.id}» va algo como {was}.")
                if isinstance(new, Q) and new.d != was.d and not (new.v == 0 and new.d == NONE):
                    raise Wrong(f"en «{t.id}» va {unit_kind(was.d)}, no {unit_kind(new.d)} ({new}).")
                inner.values[t.id] = new
            else:
                placed += [t, x.terms[i + 1]]
            i += 2
        a = b.bind(x.word, placed, PLACE, scope, f"{x.name} = {x.word} at [0, 0, 0]")
        if a.at is None and a.on is None:
            a.at = ((0.0, 0.0, 0.0),)
        where, _ = self.seat(a)
        if len(where) > 1:
            raise Wrong("un componente va en un solo sitio.", "Colócalo una vez y cópialo con repeat, spin o mirror.")
        keep, m = self.local, where[0].copy()
        m[:3, 3] += m[:3, 2] * a.lift
        had = len(self.problems)
        self.local = m
        try:
            self.block(block, inner, full + ".", {}, deep + 1)
        finally:
            self.local = keep
        if len(self.problems) > had:
            p = self.problems[-1]
            self.problems[-1] = s.Problem(x.line, f"«{x.name}» usa «{x.word}» y falla en su línea {p.line}: {p.message}", p.hint)
            raise s.fail(self.problems, "forge_failed")
        scope.steps[x.name] = full
        for n, f in inner.steps.items():
            scope.steps[f"{x.name}.{n}"] = f

    def checks(self, scope: Scope, block: s.Block | None = None) -> None:
        """Los `must`: se dicen todos, cumplan o no. No impiden crear la pieza."""
        rules = [x for x in (block or self.program.part).body if x.kind == "must"]
        if not rules:
            return
        lo, hi = self.box()
        volume, density = self.body.volume, self.out.settings.get("density")
        facts: dict[str, Any] = {"volume": Q(volume, (3, 0, 0, 0)), "area": Q(float(self.body.shape.area), (2, 0, 0, 0)), "size": {k: Q(float(hi[i] - lo[i]), LENGTH) for i, k in enumerate("xyz")}}
        if density is not None:
            facts["mass"] = Q(volume * float(density) * 1e-6, MASS)
        if _asks_wall(rules, scope) and (thin := wall_of(self.body)) is not None:
            facts["wall"] = Q(round(thin[0], 3), LENGTH)
        inner = Scope({**facts, **scope.values}, scope.steps)
        for x in rules:
            try:
                ok = value(x.value, inner)
                if not isinstance(ok, bool):
                    raise Wrong("«must» lleva una comparación, como mass < 60 g.")
                sides = [value(e, inner) for e in (x.value.a, x.value.b)] if isinstance(x.value, s.Bin) else []
                self.out.checks.append({"line": x.line, "rule": s.show(x.value), "ok": ok, "value": str(sides[0]) if sides else str(ok), **_off(ok, sides), **({"why": x.label} if x.label else {})})
            except Wrong as w:
                hint = "Para usar mass, pon antes el material: material petg." if "«mass»" in w.message else w.hint or "Se puede medir volume, area, mass, wall, size.x, size.y y size.z."
                raise s.fail([s.Problem(x.line, w.message, hint)], "forge_failed") from None


WALLS = travel.Recent(300)


def _asks_wall(rules: list[s.Stmt], scope: Scope) -> bool:
    return "wall" not in scope.values and any("wall" in s.names(x.value) for x in rules)


def wall_of(body: Body) -> tuple[float, np.ndarray] | None:
    """El grosor de la pared más fina de la pieza y dónde está, medido por muestras: un pico de menos de 15 mm² no cuenta."""
    shape = body.shape
    if (kept := WALLS.get(id(shape))) is not None:
        return kept[0]
    if body.mesh:
        data, _ = meshbody.mesh_data(body)
        found = least_wall(data, shape.crossings)
    else:
        data = tessellate(shape, [SimpleNamespace(id=str(i)) for i, _ in enumerate(shape.faces())])  # type: ignore[misc]
        found = least_wall(data, bound(solid.crossings, shape))
    return WALLS.put(id(shape), (found,), (shape,))[0]


class _Legacy(old.Run):
    def face(self, ref: Any) -> int:
        return ref if isinstance(ref, int) else super().face(ref)


def transform(m: np.ndarray) -> gp_Trsf:
    t = gp_Trsf()
    t.SetValues(*[float(m[i, j]) for i in range(3) for j in range(4)])
    return t


def _placed_shape(body: Body, m: np.ndarray) -> Any:
    """La forma en su sitio, sin copiar caras ni raíces: para medir choques y componer."""
    return body.shape.moved(Location(transform(m)))


# --- Conjuntos --------------------------------------------------------------------------------------

FIT_KINDS = ("press", "snap", "turn", "slide")


@dataclass
class _PieceState:
    out: PieceOut
    scope: Scope
    placed: bool = True
    # Desde dónde cuenta `turn` si se coloca otra rueda en esta. Al engranar, la pieza gira sola unos grados para que sus dientes entren: eso no se cuenta,
    # y así un tren de ruedas sale recto.
    zero: np.ndarray | None = None


@dataclass
class _PieceSource:
    line: int
    out: PieceOut
    scope: Scope


@dataclass
class _UseSource:
    line: int
    sub: str
    template: _BuiltAssembly


@dataclass
class _BuiltAssembly:
    result: AssemblyResult
    pieces: list[_PieceState]


@dataclass
class _FaceRef:
    piece: str
    state: _PieceState
    step: str
    label: str | None
    text: str
    roots: tuple[Root, ...]
    faces: tuple[Any, ...]


@dataclass
class _Axis:
    origin: np.ndarray
    direction: np.ndarray
    axial: bool
    radius: float | None = None


@dataclass(frozen=True)
class _GearRef:
    piece: str
    state: _PieceState
    gear: GearOut
    text: str


def _world(m: np.ndarray, q: Any) -> np.ndarray:
    return m[:3, :3] @ np.asarray(q, float) + m[:3, 3]


def _world_dir(m: np.ndarray, d: Any) -> np.ndarray:
    return solid._u(m[:3, :3] @ np.asarray(d, float))


def _direction(node: Any, scope: Scope) -> tuple[float, ...]:
    if isinstance(node, s.Neg) and isinstance(node.a, s.Name) and f"-{node.a.id}" in b.WAYS:
        return b.WAYS[f"-{node.a.id}"]
    if isinstance(node, s.Name) and node.id in b.WAYS and node.id not in scope.values:
        return b.WAYS[node.id]
    return b.direction(value(node, scope))


def _gear_frame(gear: GearOut, text: str) -> np.ndarray:
    if len(gear.frames) != 1:
        raise Wrong(f"el engranaje «{text}» está repetido en {len(gear.frames)} copias y no sé cuál engranar.",
                    "Usa una copia o un paso de engranaje sin repetir.")
    return np.array(gear.frames[0], float).reshape(4, 4)


def _resolve_gear(node: Any, states: dict[str, _PieceState], scope: Scope, declared: set[str] | None = None, placing: str | None = None) -> _GearRef:
    """`pieza.paso` de un engranaje ya colocado, o de una pieza declarada."""
    base, trail, text = _split_ref(node, scope)
    found: list[tuple[int, str, int]] = []
    candidate = base
    if candidate in states:
        found.append((len(candidate), candidate, 0))
    for j, token in enumerate(trail):
        candidate += token if token.startswith("[") else f".{token}"
        if candidate in states:
            found.append((len(candidate), candidate, j + 1))
    if not found:
        if placing is not None and base == placing:
            raise Wrong("una pieza se coloca respecto de otra, no de sí misma.", "Usa un engranaje de otra pieza ya colocada.")
        if declared and base in declared:
            raise Wrong(f"coloca antes la pieza «{base}».", "La pieza que sirve de referencia va primero.")
        have = [*states, *(declared or ())]
        raise Wrong(f"no existe la pieza «{base}».{close(base, have)}", f"Piezas: {', '.join(states) or 'ninguna'}.")
    _, piece_id, used = max(found, key=lambda x: (x[0], x[2]))
    state = states[piece_id]
    rest = trail[used:]
    if not rest:
        raise Wrong(f"«{text}» nombra la pieza entera: falta el paso de su engranaje.", "Escribe pieza.paso, como piñon.rueda.")
    if any(t.startswith("[") for t in rest):
        raise Wrong(f"«{text}» indexa una copia de engranaje; aquí va un paso de engranaje.", "Escribe pieza.paso, como piñon.rueda.")
    step = ".".join(rest)
    gear = next((g for g in state.out.gears if g.step == step), None)
    if gear is None:
        have = [g.step for g in state.out.gears]
        raise Wrong(f"en «{piece_id}» no hay ningún engranaje «{step}».{close(step, have)}", f"Engranajes: {', '.join(have) or 'ninguno'}.")
    _gear_frame(gear, text)
    return _GearRef(piece_id, state, gear, text)


def _gear_on(state: _PieceState, explicit: Any | None, scope: Scope, text: str) -> GearOut:
    """El engranaje de una pieza, si es el único, o el que se nombra con `pieza.paso`."""
    if explicit is not None:
        ref = _resolve_gear(explicit, {state.out.name: state}, scope)
        if ref.piece != state.out.name:
            raise Wrong(f"«{ref.text}» no es un engranaje de «{state.out.name}».", "Nombra el engranaje de la pieza que se mueve.")
        return ref.gear
    gears = state.out.gears
    if not gears:
        raise Wrong(f"«{state.out.name}» no tiene ningún engranaje.", "Crea uno con «add gear» antes de engranarlo.")
    if len(gears) > 1:
        steps = ", ".join(g.step for g in gears)
        raise Wrong(f"«{state.out.name}» tiene {len(gears)} engranajes ({steps}) y no sé cuál engranar.",
                    f"Nómbralo en la orden: {state.out.name}.{gears[0].step}.")
    _gear_frame(gears[0], f"{state.out.name}.{gears[0].step}")
    return gears[0]


def _rz(angle: float) -> np.ndarray:
    c, s = math.cos(angle), math.sin(angle)
    return np.array([[c, -s, 0.0], [s, c, 0.0], [0.0, 0.0, 1.0]], float)


def _rigid(rotation: np.ndarray, origin: np.ndarray) -> np.ndarray:
    m = np.eye(4)
    m[:3, :3], m[:3, 3] = rotation, origin
    return m


def _tooth_phase(teeth: int, target: float) -> float:
    """Giro de una rueda para que el centro de un diente caiga en `target`."""
    step = 2 * math.pi / teeth
    return target - math.floor(target / step + 1e-9) * step


def _gap_phase(teeth: int, target: float) -> float:
    """Giro de una rueda para que el centro de un hueco entre dientes caiga en `target`."""
    step = 2 * math.pi / teeth
    m = math.ceil(target / step - 1e-9) - 1
    return target - (m + 0.5) * step


def _rack_gap_at_zero(teeth: int, module: float) -> float:
    """Dónde cae el hueco entre dientes más cercano a x=0 de una cremallera centrada."""
    return (math.floor(teeth / 2) - teeth / 2) * math.pi * module


def _center_distance(gear_a: GearOut, gear_b: GearOut) -> tuple[bool, float]:
    """Si una es corona interior, y a qué distancia van los ejes de dos ruedas para engranar."""
    internal = gear_a.kind == "ring" or gear_b.kind == "ring"
    if gear_a.kind == "ring" and gear_b.kind == "ring":
        raise Wrong("dos coronas interiores no engranan entre sí.", "Una corona engrana con un piñón exterior.")
    if internal:
        if gear_a.kind == "ring":
            crown, pinion = gear_a, gear_b
        else:
            crown, pinion = gear_b, gear_a
        if crown.teeth <= pinion.teeth:
            raise Wrong(f"la corona de {crown.teeth} dientes no puede engranar con una rueda de {pinion.teeth} dientes: la rueda no cabe dentro.",
                        "Usa una corona con más dientes que el piñón.")
        distance = crown.module * (crown.teeth - pinion.teeth) / 2
        if abs(pinion.shift) > 1e-12:
            from .ops import gears as gear_ops
            alpha = math.radians(gear_a.pressure)
            target = gear_ops._inv(alpha) - 2 * math.tan(alpha) * pinion.shift / (crown.teeth - pinion.teeth)
            if target <= 0:
                raise Wrong("con ese desplazamiento de perfil el piñón no encaja dentro de la corona: no hay ángulo de trabajo.",
                            "Baja el `shift` del piñón.")
            distance *= math.cos(alpha) / math.cos(gear_ops._angle_of_involute(target))
    else:
        from .ops import gears as gear_ops
        alpha = math.radians(gear_a.pressure)
        distance = gear_ops._distance(gear_a.module, gear_a.teeth, gear_b.teeth, alpha, gear_a.shift + gear_b.shift)
        if distance is None:
            raise Wrong("con esos desplazamientos no hay ángulo de trabajo: los dientes se atraviesan.", "Sube el desplazamiento o ponlo a 0.")
        if (room := gear_ops._clear(gear_a.module, gear_a.teeth, gear_b.teeth, alpha, gear_a.shift, gear_b.shift)) <= 0:
            raise Wrong(f"a {distance:.4g} mm la punta de una rueda toca el fondo de la otra: se cortan {-room:.3g} mm.", "Baja los desplazamientos de perfil.")
    return internal, float(distance)


def _same_teeth(a: GearOut, b_: GearOut) -> None:
    """Que la hélice y el cono de los dos encajen."""
    if (a.kind == "cone") != (b_.kind == "cone"):
        raise Wrong("un cónico solo engrana con otro cónico.", "Dale bevel a los dos, cada uno con los dientes del otro.")
    if a.kind == "cone":
        if (a.mate, b_.mate) != (b_.teeth, a.teeth) or abs(a.axes - b_.axes) > 1e-6:
            raise Wrong(f"esos cónicos no son pareja: tienen {a.teeth} y {b_.teeth} dientes, y se hicieron para {a.mate} y {b_.mate}, con ejes a {a.axes:g}° y {b_.axes:g}°.",
                        f"Pon bevel {b_.teeth} en el primero y bevel {a.teeth} en el segundo, con el mismo `axes`.")
        return
    if "rack" in (a.kind, b_.kind):
        if abs(a.helix) + abs(b_.helix) > 1e-9:
            raise Wrong("un helicoidal no engrana con una cremallera recta.", "Quita helix de la rueda.")
        return
    want = a.helix if "ring" in (a.kind, b_.kind) else -a.helix
    if abs(b_.helix - want) > 1e-6:
        raise Wrong(f"las hélices no encajan: {a.helix:g}° y {b_.helix:g}°.", f"Pon helix {want:g} deg en la segunda: dos ruedas exteriores llevan signos contrarios; corona y piñón, el mismo.")
    if a.double != b_.double or (a.double and abs(a.height - b_.height) > 1e-6):
        raise Wrong("dos ruedas en espiga tienen que llevar herringbone las dos y el mismo ancho `h`.", "Si no, las dos mitades no coinciden.")


def _cone_of(gear: GearOut) -> Any:
    from .ops import gears as gear_ops
    return gear_ops.cone(gear.module, gear.teeth, gear.mate, gear.axes, gear.pressure, gear.gap, gear.height, 2 * gear.module if gear.back is None else gear.back)


def _cone_matrix(a: GearOut, b_: GearOut, g_a: np.ndarray, turn: float) -> tuple[np.ndarray, float]:
    """El sitio de la segunda rueda cónica: comparte el vértice con la primera, y su eje se inclina hacia `turn`."""
    ca, cb = _cone_of(a), _cone_of(b_)
    x_a, y_a, z_a = g_a[:3, 0], g_a[:3, 1], g_a[:3, 2]
    way = x_a * math.cos(turn) + y_a * math.sin(turn)
    apex = g_a[:3, 3] + z_a * ca.apex
    line = way * math.sin(ca.pitch) - z_a * math.cos(ca.pitch)  # Donde se tocan los dos conos de paso
    z_b = z_a * math.cos(ca.axes) - way * math.sin(ca.axes)
    out = (line + z_b * math.cos(cb.pitch)) / math.sin(cb.pitch)
    step_a = 2 * math.pi / a.teeth
    off = turn - math.floor(turn / step_a + 0.5) * step_a
    # Lo que el diente de A se aparta de la línea de contacto, se aparta el hueco de B hacia el otro lado
    psi = off * a.teeth / b_.teeth - math.pi / b_.teeth
    x_b = out * math.cos(psi) + np.cross(z_b, out) * math.sin(psi)
    return _rigid(np.column_stack((x_b, np.cross(z_b, x_b), z_b)), apex - z_b * cb.apex), psi


def _zero_angle(ref: _GearRef) -> float:
    """Dónde cae, en los ejes de esa rueda, la dirección desde la que cuenta `turn`. En radianes."""
    zero = ref.state.zero
    if zero is None:
        return 0.0
    turned = (ref.state.out.matrix @ _gear_frame(ref.gear, ref.text))[:3, :3].T @ zero
    return math.atan2(float(turned[1]), float(turned[0])) if math.hypot(turned[0], turned[1]) > 0.5 else 0.0


def _next_zero(ref: _GearRef, kind: str) -> np.ndarray | None:
    """La misma dirección, para la rueda que se engrana en esa."""
    if ref.gear.kind not in ("wheel", "ring") or kind not in ("wheel", "ring"):
        return None
    if ref.state.zero is not None:
        return ref.state.zero
    return (ref.state.out.matrix @ _gear_frame(ref.gear, ref.text))[:3, 0]


def _mesh_matrix(ref_a: _GearRef, gear_b: GearOut, piece_b: str, turn_deg: float) -> tuple[np.ndarray, float, float]:
    """Coloca la pieza B para que `gear_b` engrane con el engranaje de `ref_a`. Devuelve la matriz, la distancia entre ejes y el giro relativo."""
    gear_a = ref_a.gear
    if abs(gear_a.module - gear_b.module) > 1e-9:
        raise Wrong(f"los engranajes tienen módulos distintos: {gear_a.module:g} y {gear_b.module:g} mm.", "Engrana ruedas del mismo módulo.")
    if abs(gear_a.pressure - gear_b.pressure) > 1e-6:
        raise Wrong(f"los engranajes tienen ángulos de presión distintos: {gear_a.pressure:g}° y {gear_b.pressure:g}°.", "Engrana ruedas con el mismo ángulo de presión.")
    _same_teeth(gear_a, gear_b)
    f_a, f_b = _gear_frame(gear_a, ref_a.text), _gear_frame(gear_b, f"{piece_b}.{gear_b.step}")
    g_a = ref_a.state.out.matrix @ f_a
    origin_a, rot_a = g_a[:3, 3], g_a[:3, :3]
    x_a, y_a, z_a = rot_a[:, 0], rot_a[:, 1], rot_a[:, 2]
    turn = math.radians(turn_deg) + (_zero_angle(ref_a) if gear_a.kind in ("wheel", "ring") else 0.0)
    direction = x_a * math.cos(turn) + y_a * math.sin(turn)
    if gear_a.kind == "cone":
        g_b, psi = _cone_matrix(gear_a, gear_b, g_a, turn)
        return g_b @ np.linalg.inv(f_b), 0.0, math.degrees(psi)
    rack_a, rack_b = gear_a.kind == "rack", gear_b.kind == "rack"
    if rack_a and rack_b:
        raise Wrong("dos cremalleras no engranan entre sí.", "Engrana una cremallera con una rueda.")
    if (rack_a or rack_b) and (gear_a.kind == "ring" or gear_b.kind == "ring"):
        raise Wrong("una corona interior no engrana con una cremallera.", "La corona engrana con un piñón y la cremallera con una rueda.")
    if rack_a or rack_b:
        if rack_b:
            if gear_a.kind != "wheel":
                raise Wrong("una cremallera solo engrana con una rueda.", "Usa una rueda recta.")
            radius = gear_b.module * (gear_a.teeth / 2 + gear_a.shift)
            contact = origin_a + radius * direction
            y_b = -direction
            z_b = z_a
            x_b = np.cross(y_b, z_b)
            x_b = x_b / np.linalg.norm(x_b)
            step_a = 2 * math.pi / gear_a.teeth
            u_a = turn - math.floor(turn / step_a + 1e-9) * step_a
            offset = -_rack_gap_at_zero(gear_b.teeth, gear_b.module) + gear_b.module * gear_a.teeth / 2 * u_a
            origin_b = contact + offset * x_b
            rot_b = np.column_stack((x_b, y_b, z_b))
            g_b = _rigid(rot_b, origin_b)
            rel = math.degrees(math.atan2(float(x_b @ y_a), float(x_b @ x_a)))
            return g_b @ np.linalg.inv(f_b), float(radius), rel
        if abs(turn_deg) > 1e-9:
            raise Wrong("con una cremallera como base, «turn» no tiene sentido.", "Da la vuelta a la cremallera antes de colocarla, o engrana desde la rueda.")
        if gear_b.kind != "wheel":
            raise Wrong("una cremallera solo engrana con una rueda.", "Usa una rueda recta.")
        radius = gear_b.module * (gear_b.teeth / 2 + gear_b.shift)
        x_r, y_r = rot_a[:, 0], rot_a[:, 1]
        contact = origin_a
        origin_b = contact + radius * y_r
        rack_tooth = gear_a.teeth % 2 == 1
        phi = -math.pi / 2
        psi = _gap_phase(gear_b.teeth, phi) if rack_tooth else _tooth_phase(gear_b.teeth, phi)
        rot_b = rot_a @ _rz(psi)
        g_b = _rigid(rot_b, origin_b)
        x_b = rot_b[:, 0]
        rel = math.degrees(math.atan2(float(x_b @ y_r), float(x_b @ x_r)))
        return g_b @ np.linalg.inv(f_b), float(radius), rel
    internal, distance = _center_distance(gear_a, gear_b)
    origin_b = origin_a + distance * direction
    if internal:
        phi_a = turn if gear_a.kind == "ring" else turn + math.pi
        phi_b = phi_a
        sign = 1.0
    else:
        phi_a, phi_b = turn, turn + math.pi
        sign = -1.0
    step_a = 2 * math.pi / gear_a.teeth
    k_a = math.floor(phi_a / step_a + 0.5)
    u_a = phi_a - k_a * step_a
    u_b = sign * (gear_a.teeth / gear_b.teeth) * u_a
    psi = _gap_phase(gear_b.teeth, phi_b - u_b)
    rot_b = rot_a @ _rz(psi)
    g_b = _rigid(rot_b, origin_b)
    return g_b @ np.linalg.inv(f_b), float(distance), math.degrees(psi)


def _split_ref(node: Any, scope: Scope) -> tuple[str, list[str], str]:
    """Separa `pinza.dedo.cuerpo.side[0]` en su nombre base y sus tramos, sin perder índices."""
    text, trail = s.show(node), []
    while isinstance(node, (s.Attr, s.Index)):
        if isinstance(node, s.Attr):
            trail.append(node.name)
        else:
            i = value(node.at, scope)
            if not isinstance(i, Q) or i.d != NONE or i.v != int(i.v) or i.v < 0:
                raise Wrong(f"en «{text}» el índice tiene que ser un número entero.", "Escribe un índice desde 0, como side[0].")
            trail.append(f"[{int(i.v)}]")
        node = node.of
    if not isinstance(node, s.Name):
        raise Wrong(f"«{text}» no es una cara ni un eje.", "Se escriben pieza.paso.cara, como hoja.cuerpo.top.")
    trail.reverse()
    return node.id, trail, text


def _piece_key(node: Any, scope: Scope) -> tuple[str, str]:
    """El nombre de una pieza, también con copias (`pata[2]`) y subconjuntos (`pinza.dedo`)."""
    if not isinstance(node, (s.Name, s.Attr, s.Index)):
        raise Wrong(f"«{s.show(node)}» no es una pieza.", "Se escribe el nombre de una pieza, como base o pata[1].")
    base, trail, text = _split_ref(node, scope)
    return base + "".join(t if t.startswith("[") else f".{t}" for t in trail), text


def _resolve_ref(node: Any, states: dict[str, _PieceState], scope: Scope, declared: set[str] | None = None, placing: str | None = None) -> _FaceRef:
    """`piece.paso.cara`, `pata[2].paso.cara` o `pinza.dedo.paso.cara` dentro del conjunto."""
    base, trail, text = _split_ref(node, scope)
    found: list[tuple[int, str, int]] = []
    candidate = base
    if candidate in states:
        found.append((len(candidate), candidate, 0))
    for j, token in enumerate(trail):
        candidate += token if token.startswith("[") else f".{token}"
        if candidate in states:
            found.append((len(candidate), candidate, j + 1))
    if not found:
        if placing is not None and base == placing:
            raise Wrong("una pieza se coloca respecto de otra, no de sí misma.", "Usa una cara o un eje de otra pieza ya colocada.")
        if declared and base in declared:
            raise Wrong(f"coloca antes la pieza «{base}».", "La pieza que sirve de referencia va primero.")
        have = [*states, *(declared or ())]
        raise Wrong(f"no existe la pieza «{base}».{close(base, have)}", f"Piezas: {', '.join(states) or 'ninguna'}.")
    _, piece_id, used = max(found, key=lambda x: (x[0], x[2]))
    state = states[piece_id]
    trail = trail[used:]
    if not trail:
        raise Wrong(f"«{text}» nombra la pieza entera: falta el paso y la cara.", "Escribe pieza.paso.cara, como hoja.cuerpo.top.")
    first = trail[0]
    if first not in state.scope.steps:
        raise Wrong(f"en «{piece_id}» no hay ningún paso «{first}».{close(first, state.scope.steps)}", f"Pasos: {', '.join(state.scope.steps) or 'ninguno'}.")
    full = state.scope.steps[first]
    trail = trail[1:]
    while trail and not trail[0].startswith("[") and f"{full}.{trail[0]}" in state.scope.steps:
        full = state.scope.steps[f"{full}.{trail[0]}"]
        trail.pop(0)
    label = "".join(t if t.startswith("[") else (f".{t}" if k else t) for k, t in enumerate(trail)) or None
    body = state.out.body
    roots = tuple(body.find(full, label))
    shown = full + (("" if label and label.startswith("[") else ".") + label if label else "")
    if not roots:
        have = [x for x in body.labels(full, alive=False) if not x.startswith("[")]
        raise Wrong(f"«{text}» no existe.{close(label or '', have)}", f"«{piece_id}» tiene: {', '.join(have) or 'ninguna cara'}.")
    if not any(r.faces for r in roots):
        raise Wrong(f"«{text}» ya no está: un paso anterior la quitó entera.", f"De «{shown}» quedan: {', '.join(x for x in body.labels(full) if not x.startswith('[')) or 'ninguna'}.")
    faces = tuple(dict.fromkeys(f for r in roots if r.faces for f in r.faces))
    return _FaceRef(piece_id, state, full, label, text, roots, faces)


def _anchor(node: Any, states: dict[str, _PieceState], scope: Scope, declared: set[str], shifted: dict[str, np.ndarray], mine: str) -> Any:
    """Una cara, un agujero o un paso de una pieza ya colocada, para el recorrido de otra. `shifted` es lo que se movió a mano desde el sitio del texto."""
    from .ops.strand_ref import Found

    ref = _resolve_ref(node, states, scope, declared=declared)
    way = np.linalg.inv(shifted.get(mine, np.eye(4))) @ shifted.get(ref.piece, np.eye(4))
    return Found(ref.faces, ref.roots[0].center, ref.label is None, way @ ref.state.out.matrix, ref.text, ref.state.out.rails.get(ref.step), ref.label)


def _pick_one(body: Body, step: str, label: str | None) -> str:
    """Cómo elegir una de varias caras, sin nombrar números que esa forma no tiene."""
    singles = [x for x in body.labels(step) if "[" in x and label and x.split("[")[0].rstrip("s") == label.split(".")[-1].rstrip("s")]
    first = f"Elige una con su número, como {step}.{singles[0]}, o" if singles else "Elige una"
    return f"{first} con un paso «cara = face near [x, y, z] mm» en su pieza, y usa ese nombre."


def _one_face(ref: _FaceRef, axis: bool = False) -> Any:
    """`axis`: de ella solo importa el eje, y entonces valen varias paredes del mismo taladro, como las dos orejas de una horquilla."""
    if axis and len(ref.faces) > 1 and all(f.geom_type.name == "CYLINDER" for f in ref.faces):
        first = ref.faces[0]
        at, way = np.array(tuple(first.axis_of_rotation.position)), np.array(tuple(first.axis_of_rotation.direction))
        apart = (np.array(tuple(f.axis_of_rotation.position)) - at for f in ref.faces)
        if all(abs(f.radius - first.radius) < 1e-4 and abs(abs(way @ np.array(tuple(f.axis_of_rotation.direction))) - 1) < 1e-8
               and np.linalg.norm(d - way * (d @ way)) < 1e-4 for f, d in zip(ref.faces, apart, strict=True)):
            return first
    if len(ref.faces) != 1:
        raise Wrong(f"«{ref.text}» son {len(ref.faces)} caras y aquí va una.", _pick_one(ref.state.out.body, ref.step, ref.label))
    return ref.faces[0]


def _face_axis(state: _PieceState, face: Any, ref: _FaceRef | None = None) -> _Axis:
    m, kind = state.out.matrix, face.geom_type.name
    if ref is not None and ref.label is None and (mount := state.out.mounts.get(ref.step)) is not None and mount.kind == "axis":
        return _Axis(_world(m, mount.origin), _world_dir(m, mount.direction), True, mount.radius)
    if kind in ("CYLINDER", "CONE", "TORUS", "SPHERE"):
        axis = face.axis_of_rotation
        return _Axis(_world(m, tuple(axis.position)), _world_dir(m, tuple(axis.direction)), True, float(face.radius) if kind in ("CYLINDER", "SPHERE") else None)
    if kind == "PLANE":
        return _Axis(_world(m, tuple(face.position_at(0.5, 0.5))), _world_dir(m, tuple(face.normal_at())), False)
    raise Wrong(f"esa cara ({kind.lower()}) no tiene eje.", "Usa una cara plana, un cilindro, un cono o un toro.")


def _place_fields(stmt: s.Stmt, scope: Scope) -> dict[str, Any]:
    vals: dict[str, Any] = {"on": None, "on_axis": None, "on_gear": None, "with_gear": None, "at": None, "dir": None, "turn": 0.0, "lift": 0.0, "flip": False, "as": None, "many": False}
    seen: set[str] = set()
    terms, i = stmt.terms, 0
    while i < len(terms):
        t = terms[i]
        i += 1
        if not isinstance(t, s.Name):
            raise Wrong(f"«place» no sabe qué hacer con «{s.show(t)}».", "Campos: on, on axis, on gear, at, dir, turn, lift, flip, as.")
        key = t.id
        if key == "flip":
            if key in seen:
                raise Wrong("«flip» está dos veces.", "Pon flip una sola vez.")
            seen.add(key)
            vals["flip"] = True
            continue
        if key == "as":
            if key in seen:
                raise Wrong("«as» está dos veces.", "Pon el nombre de la copia una sola vez.")
            seen.add(key)
            if i >= len(terms) or not isinstance(terms[i], s.Name):
                raise Wrong("«as» lleva el nombre de la copia.", "Ejemplo: place pata as pata_izquierda at [0, 0, 0].")
            vals["as"] = terms[i].id
            i += 1
            continue
        if key == "with":
            if key in seen:
                raise Wrong("«with» está dos veces.", "Pon el engranaje de la pieza una sola vez.")
            seen.add(key)
            if i >= len(terms):
                raise Wrong("«with» lleva el engranaje de la pieza: with pieza.paso.", "Ejemplo: place piñon on gear rueda.grande with piñon.chico.")
            vals["with_gear"] = terms[i]
            i += 1
            continue
        if key not in ("on", "at", "dir", "turn", "lift"):
            raise Wrong(f"«place» no sabe qué hacer con «{key}».", "Campos: on, on axis, on gear, at, dir, turn, lift, flip, as.")
        if key in seen:
            raise Wrong(f"«{key}» está dos veces.", "Da cada campo una sola vez.")
        seen.add(key)
        if i >= len(terms):
            raise Wrong(f"falta el valor de «{key}».", "Cada campo lleva su valor: on, on axis, on gear, at, dir, turn, lift o as.")
        v = terms[i]
        i += 1
        if key == "on":
            if isinstance(v, s.Name) and v.id == "axis":
                if i >= len(terms):
                    raise Wrong("falta la cara del eje: on axis pieza.paso.side.", "Escribe on axis pieza.paso.cara, como on axis hoja.rulo.side.")
                vals["on_axis"] = terms[i]
                i += 1
            elif isinstance(v, s.Name) and v.id == "gear":
                if i >= len(terms):
                    raise Wrong("falta el engranaje: on gear pieza.paso.", "Escribe on gear pieza.paso, como on gear rueda.rueda.")
                vals["on_gear"] = terms[i]
                i += 1
            else:
                vals["on"] = v
        elif key == "at":
            spots = value(b.in_mm(v), scope)
            vals["at"], vals["many"] = b.place(spots), bool(isinstance(spots, list) and spots and isinstance(spots[0], list))
        elif key == "dir":
            vals["dir"] = _direction(v, scope)
        elif key == "turn":
            raw = value(v, scope)
            vals["turn"] = tuple(b.angle(x) for x in raw) if isinstance(raw, list) else b.angle(raw)
        elif key == "lift":
            vals["lift"] = b.length(value(v, scope))
    return vals


def _copy_turns(turn: Any, count: int) -> list[float]:
    if isinstance(turn, tuple):
        if len(turn) != count:
            raise Wrong(f"«turn» da {len(turn)} giros y hay {count} copias.", "Da un giro por cada punto de at, o uno solo para todas.")
        return list(turn)
    return [float(turn)] * count


def _orientations(n: np.ndarray, turns: list[float]) -> list[np.ndarray]:
    """Una matriz de orientación por giro; se calcula una vez aunque haya muchas copias."""
    zero, seen = np.zeros(3), {}
    out = []
    for turn in turns:
        if turn not in seen:
            seen[turn] = frame(zero, n, np.eye(3), turn)
        out.append(seen[turn])
    return out


def _place_at(orientation: np.ndarray, spot: np.ndarray) -> np.ndarray:
    m = orientation.copy()
    m[:3, 3] = spot
    return m


def _copy_names(name: str, many: bool, count: int) -> list[str]:
    """Una lista de puntos numera siempre y desde 0, como todo en el lenguaje, también si es de uno: así pasar de una copia a dos no cambia el nombre de la primera."""
    return [f"{name}[{k}]" for k in range(count)] if many else [name]


def _groups_in(node: Any, groups: dict[str, int]) -> set[str]:
    """Los grupos de copias que un término nombra enteros: `pata`, `pata.poste.side`; no `pata[2]`."""
    if isinstance(node, s.Name):
        return {node.id} & set(groups)
    if isinstance(node, s.Attr) or (isinstance(node, s.Index) and not isinstance(node.of, s.Name)):
        return _groups_in(node.of, groups)
    return set()


def _of_copy(node: Any, groups: set[str], k: int) -> Any:
    if isinstance(node, s.Name):
        return s.Index(node, s.Num(float(k))) if node.id in groups else node
    if isinstance(node, s.Attr) or (isinstance(node, s.Index) and not isinstance(node.of, s.Name)):
        return replace(node, of=_of_copy(node.of, groups, k))
    return node


def _per_copy(stmt: s.Stmt, groups: dict[str, int], spots: tuple[int, ...]) -> list[s.Stmt]:
    """Una unión o un encaje que nombra un grupo entero es uno por copia: `fija[0]`, `fija[1]`… Con dos grupos, van por parejas.
    `spots` son los términos donde va una pieza o una cara; en los demás, una palabra igual es otra cosa."""
    where = {i for i in spots if i < len(stmt.terms)} | {i + 1 for i, t in enumerate(stmt.terms[:-1]) if i > 2 and isinstance(t, s.Name) and t.id == "on"}
    named = set().union(*(_groups_in(stmt.terms[i], groups) for i in where)) if where else set()
    if not named:
        return [stmt]
    if len({groups[n] for n in named}) > 1:
        raise Wrong(f"no hay las mismas copias de cada: {', '.join(f'{groups[n]} de «{n}»' for n in sorted(named))}.", "Con dos grupos se unen por parejas. Di cuál con su número, como pata[1].")
    count = groups[next(iter(named))]
    return [replace(stmt, name=f"{stmt.name}[{k}]", terms=[_of_copy(t, named, k) if i in where else t for i, t in enumerate(stmt.terms)]) for k in range(count)]


def _transformed(m: np.ndarray, q: Any, direction: bool = False) -> tuple[float, float, float]:
    v = m[:3, :3] @ np.asarray(q, float)
    if direction:
        v = solid._u(v)
    else:
        v = v + m[:3, 3]
    return tuple(float(round(x, 9)) for x in v)  # type: ignore[return-value]


def _instantiate_use(source: _UseSource, prefix: str, m: np.ndarray, states: dict[str, _PieceState], joints: list[JointOut], fits: list[FitOut],
                     joint_names: set[str], fit_names: set[str], pairs: dict[frozenset[str], str], couplings: list[CouplingOut],
                     coupling_names: set[str], meshes: list[MeshOut]) -> list[_PieceState]:
    """Copia todo un subconjunto en el sitio `m`, con sus piezas, uniones, acoples y encajes ya prefijados."""
    group: list[_PieceState] = []
    for tp in source.template.pieces:
        name = f"{prefix}.{tp.out.name}"
        if name in states:
            raise Wrong(f"dos copias con el mismo nombre «{name}».", "Cada copia lleva un nombre distinto.")
        out = replace(tp.out, name=name, label=f"{tp.out.label} ({prefix})", matrix=m @ tp.out.matrix, settings=dict(tp.out.settings), params=list(tp.out.params), steps=list(tp.out.steps),
                      checks=list(tp.out.checks), notes=list(tp.out.notes), skipped=list(tp.out.skipped), flat=dict(tp.out.flat), mounts=dict(tp.out.mounts), gears=list(tp.out.gears))
        state = _PieceState(out, tp.scope, True)
        states[name] = state
        group.append(state)
    for tj in source.template.result.joints:
        j = JointOut(f"{prefix}.{tj.name}", tj.type, f"{prefix}.{tj.parent}", f"{prefix}.{tj.child}", _transformed(m, tj.origin), _transformed(m, tj.axis, True), tj.limits,
                     tj.limits2, tj.motor, tj.spring)
        pair = frozenset((j.parent, j.child))
        if j.name in joint_names:
            raise Wrong(f"la unión «{j.name}» ya existe.", "Pon otro nombre a la unión.")
        if pair in pairs:
            raise Wrong(f"«{j.parent}» y «{j.child}» ya están unidas por «{pairs[pair]}».", "Dos piezas llevan una sola unión.")
        joint_names.add(j.name)
        pairs[pair] = j.name
        joints.append(j)
    for tf in source.template.result.fits:
        f = FitOut(f"{prefix}.{tf.name}", tf.kind, tf.clearance, f"{prefix}.{tf.shaft_piece}", tf.shaft_step, tf.shaft_face, f"{prefix}.{tf.hole_piece}", tf.hole_step, tf.hole_face,
                   tf.shaft_radius, tf.hole_radius, tf.actual_clearance, _transformed(m, tf.origin), _transformed(m, tf.axis, True))
        if f.name in fit_names:
            raise Wrong(f"el encaje «{f.name}» ya existe.", "Pon otro nombre al encaje.")
        fit_names.add(f.name)
        fits.append(f)
    for tc in source.template.result.couplings:
        c = CouplingOut(f"{prefix}.{tc.name}", tc.kind, f"{prefix}.{tc.first}", f"{prefix}.{tc.second}", tc.ratio, tc.pitch, tc.radius, tc.pressure, tc.backlash, tc.loss, tc.teeth)
        if c.name in coupling_names:
            raise Wrong(f"el acople «{c.name}» ya existe.", "Pon otro nombre al acople.")
        coupling_names.add(c.name)
        couplings.append(c)
    for tm in source.template.result.meshes:
        meshes.append(MeshOut(f"{prefix}.{tm.name}", f"{prefix}.{tm.first_piece}", tm.first_gear, f"{prefix}.{tm.second_piece}", tm.second_gear, tm.distance, tm.rotation_deg))
    return group


def _target_gear(node: Any, piece_sources: dict[str, _PieceSource], use_sources: dict[str, _UseSource], declared: set[str], scope: Scope) -> tuple[str, GearOut]:
    """Pieza y engranaje que nombra `pieza.paso` antes de colocar la pieza."""
    base, trail, text = _split_ref(node, scope)
    found: list[tuple[int, str, int]] = []
    candidate = base
    if candidate in piece_sources or candidate in use_sources:
        found.append((len(candidate), candidate, 0))
    for j, token in enumerate(trail):
        candidate += token if token.startswith("[") else f".{token}"
        if candidate in piece_sources or candidate in use_sources:
            found.append((len(candidate), candidate, j + 1))
    if not found:
        raise Wrong(f"no existe la pieza «{base}».{close(base, declared)}", f"Piezas: {', '.join(sorted(declared)) or 'ninguna'}.")
    _, piece_id, used = max(found, key=lambda x: (x[0], x[2]))
    if piece_id in use_sources:
        raise Wrong(f"«{piece_id}» es un subconjunto y mesh no coloca piezas de dentro de un subconjunto.", "Engrana esa pieza dentro de su propio assembly o coloca el subconjunto entero.")
    rest = trail[used:]
    if not rest or any(t.startswith("[") for t in rest):
        raise Wrong(f"«{text}» nombra la pieza entera: falta el paso de su engranaje.", "Escribe pieza.paso, como salida.rueda.")
    step = ".".join(rest)
    proto = piece_sources[piece_id].out
    gear = next((g for g in proto.gears if g.step == step), None)
    if gear is None:
        have = [g.step for g in proto.gears]
        raise Wrong(f"en «{piece_id}» no hay ningún engranaje «{step}».{close(step, have)}", f"Engranajes: {', '.join(have) or 'ninguno'}.")
    _gear_frame(gear, text)
    return piece_id, gear


def _piece_state_with_gear(piece_id: str, proto: _PieceSource, matrix: np.ndarray) -> _PieceState:
    out = replace(proto.out, matrix=matrix, settings=dict(proto.out.settings), params=list(proto.out.params), steps=list(proto.out.steps),
                  checks=list(proto.out.checks), notes=list(proto.out.notes), skipped=list(proto.out.skipped), flat=dict(proto.out.flat),
                  mounts=dict(proto.out.mounts), gears=list(proto.out.gears))
    return _PieceState(out, proto.scope, True)


def _apply_mesh(stmt: s.Stmt, states: dict[str, _PieceState], scope: Scope, piece_sources: dict[str, _PieceSource], use_sources: dict[str, _UseSource],
                declared: set[str], copies_by_source: dict[str, list[list[_PieceState]]], used_names: set[str], meshes: list[MeshOut]) -> None:
    if stmt.when is not None:
        raise Wrong("«when» no vale en mesh.", "Coloca el engrane siempre o quita la condición.")
    terms = stmt.terms
    if len(terms) < 2:
        raise Wrong(f"a «mesh {stmt.name}» le faltan los dos engranajes.", "Ejemplo: mesh malla = entrada.rueda salida.rueda turn 0 deg")
    ref_a = _resolve_gear(terms[0], states, scope, declared=declared)
    target, gear_b = _target_gear(terms[1], piece_sources, use_sources, declared, scope)
    turn_deg, i = 0.0, 2
    while i < len(terms):
        kw = terms[i]
        if not (isinstance(kw, s.Name) and kw.id == "turn"):
            raise Wrong(f"«mesh» no sabe qué hacer con «{s.show(kw)}».", "Campos: los dos engranajes y, si hace falta, turn ángulo.")
        if i + 1 >= len(terms):
            raise Wrong("falta el valor de «turn».", "Ejemplo: turn 90 deg.")
        turn_deg = b.angle(value(terms[i + 1], scope))
        i += 2
    if target in states or target in copies_by_source or target in used_names:
        raise Wrong(f"la pieza «{target}» ya está colocada.", "Cada pieza se coloca una sola vez; engrana la que falta.")
    matrix, distance, phase = _mesh_matrix(ref_a, gear_b, target, turn_deg)
    proto = piece_sources[target]
    state = _piece_state_with_gear(target, proto, matrix)
    state.zero = _next_zero(ref_a, gear_b.kind)
    states[target] = state
    copies_by_source.setdefault(target, []).append([state])
    used_names.add(target)
    meshes.append(MeshOut(stmt.name, ref_a.piece, f"{ref_a.piece}.{ref_a.gear.step}", target, f"{target}.{gear_b.step}", distance, phase))


def _apply_place(stmt: s.Stmt, states: dict[str, _PieceState], scope: Scope, piece_sources: dict[str, _PieceSource], use_sources: dict[str, _UseSource],
                 declared: set[str], copies_by_source: dict[str, list[list[_PieceState]]], used_names: set[str], joints: list[JointOut], fits: list[FitOut],
                 joint_names: set[str], fit_names: set[str], pairs: dict[frozenset[str], str], groups: dict[str, int], couplings: list[CouplingOut],
                 coupling_names: set[str], meshes: list[MeshOut]) -> None:
    if stmt.when is not None:
        raise Wrong("«when» no vale en place.", "Coloca la pieza siempre o quita la condición.")
    target = stmt.name
    if target not in piece_sources and target not in use_sources:
        raise Wrong(f"no existe la pieza «{target}».{close(target, declared)}", f"Piezas: {', '.join(sorted(declared)) or 'ninguna'}.")
    vals = _place_fields(stmt, scope)
    alias = vals["as"]
    if alias is None and target in copies_by_source:
        raise Wrong(f"la pieza «{target}» ya está colocada.", "Cada pieza va en un solo sitio. Para más copias usa «as nombre» o una lista de puntos en at.")
    lift = float(vals["lift"])
    mats: list[np.ndarray] = []
    zero: np.ndarray | None = None
    if vals["on_gear"] is not None:
        if any(vals[k] is not None for k in ("on", "on_axis", "at", "dir")):
            raise Wrong("«on gear» no va con on, on axis, at ni dir.", "Solo lleva on gear pieza.paso, with si hace falta, y turn.")
        if vals["flip"] or abs(lift) > 1e-12:
            raise Wrong("«on gear» no lleva flip ni lift.", "Quita flip o lift; el engrane ya fija el sitio y el giro.")
        if isinstance(vals["turn"], tuple):
            raise Wrong("«on gear» lleva un solo giro.", "Da un ángulo, no una lista.")
        if target in use_sources:
            raise Wrong(f"«{target}» es un subconjunto y on gear coloca una pieza.", "Engrana una pieza del subconjunto.")
        ref_a = _resolve_gear(vals["on_gear"], states, scope, declared=declared, placing=target)
        proto = piece_sources[target]
        temp = _PieceState(proto.out, proto.scope, False)
        gear_b = _gear_on(temp, vals["with_gear"], scope, target)
        matrix, distance, phase = _mesh_matrix(ref_a, gear_b, target, float(vals["turn"]))
        mats.append(matrix)
        zero = _next_zero(ref_a, gear_b.kind)
        meshes.append(MeshOut(stmt.name, ref_a.piece, f"{ref_a.piece}.{ref_a.gear.step}", target, f"{target}.{gear_b.step}", distance, phase))
        vals["many"] = False
    elif vals["with_gear"] is not None:
        raise Wrong("«with» solo vale con on gear.", "Escribe place pieza on gear otra.paso with pieza.paso.")
    elif vals["on"] is not None:
        if vals["dir"] is not None:
            raise Wrong("lleva «on» y «dir»: da solo uno.", "Elige una cara con on o una dirección con dir, no las dos.")
        node = vals["on"]
        if isinstance(node, s.Name) and node.id in b.PLANES:
            n, center = np.array(b.PLANES[node.id], float), np.zeros(3)
        else:
            ref = _resolve_ref(node, states, scope, declared=declared, placing=target)
            if any(f.geom_type.name != "PLANE" for f in ref.faces):
                if len(ref.faces) == 1 and ref.faces[0].geom_type.name in ("CYLINDER", "CONE", "TORUS"):
                    raise Wrong(f"«{ref.text}» es un eje, no una cara plana.", "Para alinear ejes usa «on axis …»; para apoyar, una cara plana.")
                raise Wrong(f"«{ref.text}» no es plana.", "Usa «on» con una cara plana o «on axis» con un cilindro.")
            pm = states[ref.piece].out.matrix
            n = solid._u(pm[:3, :3] @ np.array(tuple(ref.faces[0].normal_at()), float))
            p0 = _world(pm, tuple(ref.faces[0].position_at(0.5, 0.5)))
            if any(float(solid._u(pm[:3, :3] @ np.array(tuple(f.normal_at()), float)) @ n) < 1 - 1e-6 or abs(float((_world(pm, tuple(f.position_at(0.5, 0.5))) - p0) @ n)) > 1e-3 for f in ref.faces[1:]):
                raise Wrong(f"«{ref.text}» son varias caras en planos distintos.", "Elige una con un paso «cara = face near [x, y, z] mm» en su pieza, y usa ese nombre.")
            center = _world(pm, tuple(ref.roots[0].center))
            center = center - n * float((center - p0) @ n)
        pts = vals["at"] or ((0.0, 0.0),)
        turns = _copy_turns(vals["turn"], len(pts))
        orientations = _orientations(n, turns)
        base = frame(np.zeros(3), n, np.eye(3), 0.0)
        for k, q in enumerate(pts):
            if len(q) == 2:
                spot = center + base[:3, 0] * float(q[0]) + base[:3, 1] * float(q[1])
            else:
                spot = np.array(q, float)
                spot = spot - n * float((spot - center) @ n)
            mats.append(_place_at(orientations[k], spot + n * lift))
    elif vals["on_axis"] is not None:
        if vals["dir"] is not None:
            raise Wrong("lleva «on» y «dir»: da solo uno.", "Elige un eje con on axis o una dirección con dir, no las dos.")
        ref = _resolve_ref(vals["on_axis"], states, scope, declared=declared, placing=target)
        face = _one_face(ref, axis=True)
        ax = _face_axis(states[ref.piece], face, ref)
        if not ax.axial:
            raise Wrong(f"«{ref.text}» no es un eje: es una cara plana.", "Usa «on» para apoyar en una cara plana.")
        n = -ax.direction if vals["flip"] else ax.direction
        # Desde donde la cara empieza de verdad: el cilindro de un corte suele asomar por fuera.
        start = ax.origin + n * (_axial_span(states[ref.piece], ref.faces, n)[0] - float(ax.origin @ n))
        pts = vals["at"] if vals["at"] is not None else (None,)
        turns = _copy_turns(vals["turn"], len(pts))
        orientations = _orientations(n, turns)
        for k, q in enumerate(pts):
            origin = start
            if q is not None:
                if len(q) != 3:
                    raise Wrong("sobre un eje, at es un punto [x, y, z].", "Usa lift para deslizarlo por el eje.")
                at = np.array(q, float)
                origin = ax.origin + ax.direction * float((at - ax.origin) @ ax.direction)
            mats.append(_place_at(orientations[k], origin + n * lift))
    else:
        n = solid._u(np.array(vals["dir"], float)) if vals["dir"] is not None else np.array((0.0, 0.0, 1.0), float)
        pts = vals["at"] or ((0.0, 0.0, 0.0),)
        turns = _copy_turns(vals["turn"], len(pts))
        orientations = _orientations(n, turns)
        for k, q in enumerate(pts):
            spot = np.array((float(q[0]), float(q[1]), 0.0)) if len(q) == 2 else np.array(q, float)
            mats.append(_place_at(orientations[k], spot + n * lift))
    names = _copy_names(alias or target, vals["many"], len(mats))
    if vals["many"]:
        groups[alias or target] = len(mats)
    for name in names:
        allowed = name == target and name not in used_names and name not in states
        if name in used_names or name in states or (name in declared and not allowed):
            raise Wrong(f"dos copias con el mismo nombre «{name}».", "Cada copia lleva un nombre distinto.")
    for name, m in zip(names, mats, strict=True):
        if target in piece_sources:
            proto = piece_sources[target]
            label = proto.out.label if len(names) == 1 and alias is None and name == target else f"{proto.out.label} ({name})"
            out = replace(proto.out, name=name, label=label, matrix=m, settings=dict(proto.out.settings), params=list(proto.out.params), steps=list(proto.out.steps),
                          checks=list(proto.out.checks), notes=list(proto.out.notes), skipped=list(proto.out.skipped), flat=dict(proto.out.flat), mounts=dict(proto.out.mounts), gears=list(proto.out.gears))
            state = _PieceState(out, proto.scope, True, zero)
            states[name] = state
            copies_by_source.setdefault(target, []).append([state])
        else:
            group = _instantiate_use(use_sources[target], name, m, states, joints, fits, joint_names, fit_names, pairs, couplings, coupling_names, meshes)
            copies_by_source.setdefault(target, []).append(group)
    used_names.update(names)


SPRING_EXAMPLE = "Ejemplo: spring 0.5 N/mm rest -8 mm en un slider, o spring 0.01 Nm/deg rest -20 deg en un giro. «rest» es donde no empuja; sin él, la posición de montaje."


def _spring(kind: str, hard: Any, rest: Any, scope: Scope) -> Spring:
    if kind in ("fixed", "ball"):
        raise Wrong("un muelle va en una unión que gira o avanza en una dirección.", "Usa revolute, slider o cylindrical.")
    spins = kind in ("revolute", "cylindrical")
    unit = "Nm/deg" if spins else "N/mm"
    k = value(hard, scope)
    factor, dims = parse(unit)
    if not isinstance(k, Q) or k.d != dims:
        raise Wrong(f"la dureza del muelle va en {unit} en una unión {kind}.", SPRING_EXAMPLE)
    if k.v <= 0:
        raise Wrong("la dureza del muelle tiene que ser mayor que 0.", "El lado hacia el que empuja lo dice «rest».")
    return Spring(stiffness=float(k.v / factor), rest=(b.angle if spins else b.length)(value(rest, scope)) if rest is not None else 0.0)


def _apply_joint(stmt: s.Stmt, states: dict[str, _PieceState], scope: Scope, names: set[str], pairs: dict[frozenset[str], str]) -> JointOut:
    if stmt.when is not None:
        raise Wrong("«when» no vale en joint.", "Una unión se declara siempre.")
    terms = stmt.terms
    if len(terms) < 3:
        raise Wrong(f"a la unión «{stmt.name}» le faltan piezas.", "Ejemplo: joint giro = revolute base tapa on base.eje.side limits -90 deg to 90 deg")
    kind_term, parent_term, child_term = terms[0], terms[1], terms[2]
    joint_kinds = ("fixed", "revolute", "slider", "ball", "cylindrical")
    if not isinstance(kind_term, s.Name) or kind_term.id not in joint_kinds:
        raise Wrong(f"el tipo de unión «{s.show(kind_term)}» no vale.", "Usa fixed, revolute, slider, ball o cylindrical.")
    kind = kind_term.id
    try:
        parent, parent_text = _piece_key(parent_term, scope)
    except Wrong as w:
        raise Wrong(f"no existe la pieza «{s.show(parent_term)}».", w.hint) from None
    if parent not in states:
        raise Wrong(f"no existe la pieza «{parent_text}».{close(parent_text, states)}", f"Piezas: {', '.join(states)}.")
    try:
        child, child_text = _piece_key(child_term, scope)
    except Wrong as w:
        raise Wrong(f"no existe la pieza «{s.show(child_term)}».", w.hint) from None
    if child not in states:
        raise Wrong(f"no existe la pieza «{child_text}».{close(child_text, states)}", f"Piezas: {', '.join(states)}.")
    if parent == child:
        raise Wrong("una unión necesita dos piezas distintas.", "Elige otra pieza para la base o para la que se mueve.")
    vals: dict[str, Any] = {"on": None, "axis": None, "at": None, "limits": None, "limits2": None, "motor": None, "spring": None}
    seen: set[str] = set()
    i = 3
    while i < len(terms):
        kw = terms[i]
        i += 1
        if not isinstance(kw, s.Name) or kw.id not in ("on", "axis", "at", "limits", "slide", "limits2", "motor", "spring"):
            raise Wrong(f"«joint» no sabe qué hacer con «{s.show(kw)}».", "Campos: on, axis, at, limits a to b, slide a to b, motor torque|force … speed … y spring … rest ….")
        key = "limits2" if kw.id in ("slide", "limits2") else kw.id
        if key in seen:
            raise Wrong(f"«{kw.id}» está dos veces.", "Da cada campo una sola vez.")
        seen.add(key)
        if kw.id in ("limits", "slide", "limits2"):
            if i + 2 >= len(terms):
                raise Wrong(f"«{kw.id}» va de un tope a otro: {kw.id} -90 deg to 90 deg.", "Indica los dos topes con su unidad: grados en giros y mm en avances.")
            low_node = terms[i]
            i += 1
            if not (isinstance(terms[i], s.Name) and terms[i].id == "to"):
                raise Wrong(f"«{kw.id}» va de un tope a otro: {kw.id} -90 deg to 90 deg.", "Indica los dos topes con su unidad: grados en giros y mm en avances.")
            i += 1
            vals[key] = (low_node, terms[i])
            i += 1
        elif kw.id == "motor":
            parts: dict[str, Any] = {}
            while i < len(terms) and isinstance(terms[i], s.Name) and terms[i].id in ("torque", "force", "speed"):
                sub = terms[i].id
                i += 1
                if i >= len(terms):
                    raise Wrong(f"falta el valor de «{sub}» en el motor.", "Ejemplo: motor torque 2 Nm speed 60 deg/s")
                if sub in parts:
                    raise Wrong(f"«{sub}» está dos veces en el motor.", "Da cada valor una sola vez.")
                parts[sub] = terms[i]
                i += 1
            if not parts:
                raise Wrong("«motor» lleva su par o fuerza máxima y su velocidad.", "Ejemplo: motor torque 2 Nm speed 60 deg/s")
            vals["motor"] = parts
        elif kw.id == "spring":
            if i >= len(terms):
                raise Wrong("falta la dureza del muelle.", SPRING_EXAMPLE)
            hard, i, rest = terms[i], i + 1, None
            if i < len(terms) and isinstance(terms[i], s.Name) and terms[i].id == "rest":
                if i + 1 >= len(terms):
                    raise Wrong("falta el valor de «rest».", SPRING_EXAMPLE)
                rest, i = terms[i + 1], i + 2
            vals["spring"] = (hard, rest)
        else:
            if i >= len(terms):
                raise Wrong(f"falta el valor de «{kw.id}».", "Cada campo lleva su valor después de su nombre.")
            node = terms[i]
            i += 1
            if kw.id == "on":
                vals["on"] = node
            elif kw.id == "axis":
                vals["axis"] = _direction(node, scope)
            elif kw.id == "at":
                vals["at"] = b.point(value(b.in_mm(node), scope))
    if vals["on"] is not None and vals["axis"] is not None:
        raise Wrong("lleva «on» y «axis»: da solo uno.", "Usa una cara de la que sacar el eje, o axis con un punto at.")
    origin: np.ndarray | None = None
    axis_vec: np.ndarray | None = None
    if vals["on"] is not None:
        ref = _resolve_ref(vals["on"], states, scope)
        if ref.piece not in (parent, child):
            raise Wrong(f"la cara «{ref.text}» no es de «{parent}» ni de «{child}».", "El eje de la unión sale de una de las dos piezas.")
        ax = _face_axis(states[ref.piece], _one_face(ref, axis=True), ref)
        origin, axis_vec = ax.origin.copy(), ax.direction.copy()
        if vals["at"] is not None:
            p = np.array(vals["at"], float)
            if ax.axial:
                origin = ax.origin + ax.direction * float((p - ax.origin) @ ax.direction)
            else:
                origin = p - ax.direction * float((p - ax.origin) @ ax.direction)
    elif vals["axis"] is not None:
        axis_vec = solid._u(np.array(vals["axis"], float))
        if vals["at"] is not None:
            origin = np.array(vals["at"], float)
        elif kind in ("fixed", "ball"):
            origin = states[child].out.matrix[:3, 3].copy()
        else:
            raise Wrong("un eje pasa por un punto: falta «at».", "Añade at [x, y, z] mm con un punto del eje.")
    else:
        if kind == "fixed":
            origin = states[child].out.matrix[:3, 3].copy()
            axis_vec = np.array((0.0, 0.0, 1.0), float)
        elif kind == "ball":
            if vals["at"] is None:
                raise Wrong("una rótula necesita su punto: usa at [x, y, z] o una cara con on.", "Ejemplo: joint r = ball base bola at [0, 0, 10] mm.")
            origin, axis_vec = np.array(vals["at"], float), np.array((0.0, 0.0, 1.0), float)
        else:
            raise Wrong(f"una unión {kind} necesita su eje: usa «on <cara>» o «axis <dirección> at [...]».", "El eje puede salir de un cilindro, de un agujero o de una dirección.")

    def _pair_limits(nodes: tuple[Any, Any], conv: Callable[[Any], float]) -> tuple[float, float]:
        low, high = float(conv(value(nodes[0], scope))), float(conv(value(nodes[1], scope)))
        if low > high + 1e-9:
            raise Wrong(f"el tope de abajo ({low:g}) es mayor que el de arriba ({high:g}).", "Escribe primero el tope menor y después el mayor.")
        return low, high

    limits = None
    if vals["limits"] is not None:
        if kind == "fixed":
            raise Wrong("una unión fija no se mueve: no admite topes.", "Quita limits o usa revolute o slider.")
        conv = b.angle if kind in ("revolute", "cylindrical", "ball") else b.length
        limits = _pair_limits(vals["limits"], conv)
    limits2 = None
    if vals["limits2"] is not None:
        if kind != "cylindrical":
            raise Wrong("solo una unión cylindrical lleva «slide» para su avance.", "Quita slide, o usa cylindrical.")
        limits2 = _pair_limits(vals["limits2"], b.length)
    motor = None
    if vals["motor"] is not None:
        parts = vals["motor"]
        if kind == "fixed":
            raise Wrong("una unión fija no se mueve: no lleva motor.", "Quita motor o usa una unión móvil.")
        if kind == "ball":
            raise Wrong("una rótula no admite motor: gira en tres direcciones.", "Usa una bisagra si el giro es en un solo eje.")
        if kind in ("revolute", "cylindrical"):
            if "force" in parts:
                raise Wrong(f"una unión {kind} lleva par: usa torque, no force.", "Cambia force por torque, en Nm.")
            if "torque" not in parts:
                raise Wrong("al motor le falta su par máximo.", "Añade torque 2 Nm.")
            if "speed" not in parts:
                raise Wrong("al motor le falta su velocidad.", "Añade speed 60 deg/s.")
            effort_q, speed_q = value(parts["torque"], scope), value(parts["speed"], scope)
            if not isinstance(effort_q, Q) or effort_q.d != (2, 0, 1, -2):
                raise Wrong(f"el par tiene que ser un par en Nm, no {unit_kind(effort_q.d) if isinstance(effort_q, Q) else 'otra cosa'}.", "Escribe, por ejemplo, 2 Nm.")
            effort = float(effort_q.v / parse("Nm")[0])
            if effort <= 0:
                raise Wrong("el par máximo tiene que ser mayor que 0.", "Usa un par positivo en Nm.")
            if not isinstance(speed_q, Q) or speed_q.d != (0, 1, 0, -1):
                raise Wrong(f"la velocidad tiene que ser angular en deg/s, no {unit_kind(speed_q.d) if isinstance(speed_q, Q) else 'otra cosa'}.", "Escribe, por ejemplo, 60 deg/s.")
            speed = float(speed_q.v)
        else:
            if "torque" in parts:
                raise Wrong("una unión slider lleva fuerza: usa force, no torque.", "Cambia torque por force, en N.")
            if "force" not in parts:
                raise Wrong("al motor le falta su fuerza máxima.", "Añade force 20 N.")
            if "speed" not in parts:
                raise Wrong("al motor le falta su velocidad.", "Añade speed 30 mm/s.")
            effort_q, speed_q = value(parts["force"], scope), value(parts["speed"], scope)
            if not isinstance(effort_q, Q) or effort_q.d != (1, 0, 1, -2):
                raise Wrong(f"la fuerza tiene que ser una fuerza en N, no {unit_kind(effort_q.d) if isinstance(effort_q, Q) else 'otra cosa'}.", "Escribe, por ejemplo, 20 N.")
            effort = float(effort_q.v / parse("N")[0])
            if effort <= 0:
                raise Wrong("la fuerza máxima tiene que ser mayor que 0.", "Usa una fuerza positiva en N.")
            if not isinstance(speed_q, Q) or speed_q.d != (1, 0, 0, -1):
                raise Wrong(f"la velocidad tiene que ser lineal en mm/s, no {unit_kind(speed_q.d) if isinstance(speed_q, Q) else 'otra cosa'}.", "Escribe, por ejemplo, 30 mm/s.")
            speed = float(speed_q.v)
        motor = Motor(kind="velocity", target=speed, max_force=effort, enabled=False)  # Dice qué motor lleva; no lo pone en marcha
    spring = _spring(kind, *vals["spring"], scope) if vals["spring"] is not None else None
    if stmt.name in names:
        raise Wrong(f"la unión «{stmt.name}» ya existe.", "Pon otro nombre a la unión.")
    if (pair := frozenset((parent, child))) in pairs:
        raise Wrong(f"«{parent}» y «{child}» ya están unidas por «{pairs[pair]}».", "Dos piezas llevan una sola unión: deja la que describe su movimiento.")
    names.add(stmt.name)
    pairs[pair] = stmt.name
    assert origin is not None and axis_vec is not None
    return JointOut(stmt.name, kind, parent, child, tuple(float(round(x, 9)) for x in origin), tuple(float(round(x, 9)) for x in solid._u(axis_vec)), limits, limits2, motor, spring)


def _joint_text(node: Any, scope: Scope) -> str:
    if isinstance(node, s.Name):
        return node.id
    try:
        return _piece_key(node, scope)[0]
    except Wrong:
        raise Wrong(f"«{s.show(node)}» no es el nombre de una unión.", "Escribe el nombre de una unión, como giro o engrane[0].") from None


def _joint_gear(joint_name: str, joint: JointOut, node: Any | None, states: dict[str, _PieceState], scope: Scope) -> GearOut:
    child = states.get(joint.child)
    if child is None:
        raise Wrong(f"la unión «{joint_name}» apunta a una pieza que no está en el conjunto.", "Revisa las piezas de la unión.")
    if node is not None:
        ref = _resolve_gear(node, states, scope)
        if ref.piece != joint.child:
            raise Wrong(f"«{ref.text}» no es un engranaje de «{joint.child}», la pieza que mueve la unión «{joint_name}».",
                        "El acople usa el engranaje de la pieza que gira con esa unión.")
        return ref.gear
    return _gear_on(child, None, scope, joint_name)


def _joint_role(joint: JointOut, name: str) -> str:
    if joint.type in ("revolute", "cylindrical"):
        return "turn"
    if joint.type == "slider":
        return "slide"
    raise Wrong(f"la unión «{name}» es {joint.type} y no puede acoplarse a un movimiento de giro o avance.", "Usa revolute, slider o cylindrical.")


def _plain_ratio(node: Any, scope: Scope) -> float:
    q = value(node, scope)
    if not isinstance(q, Q) or q.d != NONE:
        raise Wrong("una relación escrita a mano es un número sin unidad.", "Escribe, por ejemplo, ratio 2.")
    if not math.isfinite(q.v) or abs(q.v) < 1e-12:
        raise Wrong("la relación no puede ser cero.", "Escribe una relación distinta de 0.")
    return float(q.v)


def _wheel(joint: JointOut, gear: GearOut, states: dict[str, _PieceState], text: str) -> np.ndarray:
    """El sitio de una rueda, tras comprobar que su unión la hace girar sobre su propio centro."""
    m = states[joint.child].out.matrix @ _gear_frame(gear, text)
    axis = np.array(joint.axis, float)
    gap = m[:3, 3] - np.array(joint.origin, float)
    off, tilt = float(np.linalg.norm(gap - axis * float(gap @ axis))), abs(float(axis @ m[:3, 2]))
    if off > 0.01 or tilt < 1 - 1e-6:
        raise Wrong(f"«{joint.name}» no gira sobre el centro de la rueda «{joint.child}.{gear.step}»" + (f": pasa a {off:.3g} mm." if off > 0.01 else ": está inclinada."),
                    f"Pon el eje de la unión en la rueda, como on {joint.child}.{gear.step}.bore.")
    return m


def _same_level(m_a: np.ndarray, a: GearOut, m_b: np.ndarray, b_: GearOut) -> None:
    along = m_a[:3, 2]
    start, way = float((m_b[:3, 3] - m_a[:3, 3]) @ along), float(m_b[:3, 2] @ along)
    low, high = sorted((start, start + way * b_.height))
    if min(high, a.height) - max(low, 0.0) < 1e-6:
        raise Wrong("esos dos engranajes no están a la misma altura: no se tocan.", "Ponlos en el mismo plano, o nombra los que engranan de verdad.")


def _same_base(a: JointOut, b_: JointOut, joints: dict[str, JointOut]) -> None:
    """La relación de los dientes vale si las dos uniones se miden desde lo mismo. Sobre un brazo que gira, no."""
    root: dict[str, str] = {}

    def top(x: str) -> str:
        while root.get(x, x) != x:
            x = root[x]
        return x

    for j in joints.values():
        if j.type == "fixed":
            root[top(j.child)] = top(j.parent)
    if top(a.parent) != top(b_.parent):
        raise Wrong(f"«{a.name}» se apoya en «{a.parent}» y «{b_.name}» en «{b_.parent}»: la relación solo vale si las dos uniones salen de la misma pieza.",
                    "Pon las dos sobre la misma base. En un planetario con el brazo móvil, todas salen del brazo. Si las bases van unidas, dilo con una unión fixed.")


def _apply_coupling(stmt: s.Stmt, states: dict[str, _PieceState], scope: Scope, joints_by_name: dict[str, JointOut], names: set[str]) -> CouplingOut:
    if stmt.when is not None:
        raise Wrong("«when» no vale en couple.", "Declara el acople siempre o quita la condición.")
    terms = stmt.terms
    if not terms or not isinstance(terms[0], s.Name):
        raise Wrong(f"a «couple {stmt.name}» le falta el tipo de relación.", "Tipos: gear, rack, screw, belt o ratio.")
    kind, rest = terms[0].id, terms[1:]
    kind = {"gears": "gear", "manual": "ratio"}.get(kind, kind)
    if kind not in ("gear", "rack", "screw", "belt", "ratio"):
        raise Wrong(f"el tipo de acople «{terms[0].id}» no vale.", "Usa gear, rack, screw, belt o ratio.")
    if stmt.name in names:
        raise Wrong(f"el acople «{stmt.name}» ya existe.", "Pon otro nombre al acople.")

    extra: dict[str, Any] = {}
    for word in ("backlash", "loss"):
        at = next((i for i, t in enumerate(rest) if i >= 2 and isinstance(t, s.Name) and t.id == word), None)
        if at is not None:
            if at + 1 >= len(rest):
                raise Wrong(f"«{word}» lleva su valor después.", "Ejemplo: couple c = gear giro1 rueda1 giro2 rueda2 backlash auto loss 0.03")
            extra[word], rest = rest[at + 1], rest[:at] + rest[at + 2:]
    teeth: dict[str, Any] | None = None

    def bite(one: GearOut, other: GearOut, off: float) -> dict[str, Any]:
        """`off`: cuánto más separadas están de lo justo."""
        return {"module": one.module, "first": one.teeth, "second": 0 if other.kind == "rack" else other.teeth, "width": min(one.height, other.height), "helix": abs(one.helix),
                "ring": "ring" in (one.kind, other.kind), "play": round(max(0.0, one.gap + other.gap + 2 * math.tan(math.radians(one.pressure)) * off), 6)}

    def pairs(parts: list[Any]) -> list[tuple[str, Any | None]]:
        if len(parts) == 2:
            return [(_joint_text(parts[0], scope), None), (_joint_text(parts[1], scope), None)]
        if len(parts) == 4:
            return [(_joint_text(parts[0], scope), parts[1]), (_joint_text(parts[2], scope), parts[3])]
        raise Wrong(f"«{kind}» va entre dos uniones, con sus engranajes si hace falta.", "Ejemplo: couple c = gear giro1 rueda1 giro2 rueda2")

    def lookup(name: str) -> JointOut:
        if name not in joints_by_name:
            raise Wrong(f"no existe la unión «{name}».{close(name, joints_by_name)}", f"Uniones: {', '.join(joints_by_name) or 'ninguna'}.")
        return joints_by_name[name]

    pitch: float | None = None
    by_radius = next((i for i, t in enumerate(rest) if kind == "rack" and isinstance(t, s.Name) and t.id == "radius"), None)
    if by_radius is not None:
        if by_radius + 1 >= len(rest):
            raise Wrong("falta el valor de «radius».", "Ejemplo: couple c = rack giro avance radius 7 mm")
        radius = b.length(value(rest[by_radius + 1], scope))
        parts = rest[:by_radius] + rest[by_radius + 2:]
        if len(parts) != 2:
            raise Wrong("con «radius» solo van las dos uniones, sin engranajes.", "Ejemplo: couple c = rack giro avance radius 7 mm")
        n1, n2 = _joint_text(parts[0], scope), _joint_text(parts[1], scope)
        if {_joint_role(lookup(n1), n1), _joint_role(lookup(n2), n2)} != {"turn", "slide"}:
            raise Wrong("una cremallera se acopla entre una unión de giro y una de avance.", "Usa una revolute y una slider.")
        turn_name, slide_name = (n1, n2) if _joint_role(lookup(n1), n1) == "turn" else (n2, n1)
        coupling = CouplingOut(stmt.name, "rack", turn_name, slide_name, radius * math.pi / 180)
    elif kind in ("gear", "rack"):
        ps = pairs(rest)
        pair_a, pair_b = ps[0], ps[1]
        ja_name, jb_name = pair_a[0], pair_b[0]
        ja, jb = lookup(ja_name), lookup(jb_name)
        if ja_name == jb_name:
            raise Wrong("una unión no se acopla consigo misma.", "Elige dos uniones distintas.")
        ra, rb = _joint_role(ja, ja_name), _joint_role(jb, jb_name)
        if kind == "gear":
            if ra != "turn" or rb != "turn":
                raise Wrong("dos ruedas dentadas se acoplan entre dos uniones de giro.", "Usa dos uniones revolute o cylindrical.")
            ga, gb = _joint_gear(ja_name, ja, pair_a[1], states, scope), _joint_gear(jb_name, jb, pair_b[1], states, scope)
            if ga.kind == "rack" or gb.kind == "rack":
                raise Wrong("una cremallera no se acopla con «gear»: usa «rack».", "Cambia el tipo de acople a rack.")
            if abs(ga.module - gb.module) > 1e-9:
                raise Wrong(f"las ruedas tienen módulos distintos: {ga.module:g} y {gb.module:g} mm.", "Usa ruedas del mismo módulo.")
            if abs(ga.pressure - gb.pressure) > 1e-6:
                raise Wrong(f"las ruedas tienen ángulos de presión distintos: {ga.pressure:g}° y {gb.pressure:g}°.", "Usa ruedas con el mismo ángulo de presión.")
            if ga.kind == "ring" and gb.kind == "ring":
                raise Wrong("dos coronas interiores no engranan entre sí.", "Una corona engrana con un piñón exterior.")
            _same_teeth(ga, gb)
            off = 0.0
            internal = ga.kind == "ring" or gb.kind == "ring"
            dot = float(np.dot(ja.axis, jb.axis))
            if ga.kind != "cone" and abs(dot) < 1 - 1e-6:
                raise Wrong(f"los ejes de «{ja_name}» y «{jb_name}» no son paralelos.", "Dos ruedas rectas o helicoidales giran sobre ejes paralelos. Para ejes que se cruzan, cónicos: add gear … bevel dientes_de_la_otra.")
            m_a, m_b = _wheel(ja, ga, states, ja_name), _wheel(jb, gb, states, jb_name)
            if ga.kind == "cone":
                tops = [m[:3, 3] + m[:3, 2] * _cone_of(g).apex for m, g in ((m_a, ga), (m_b, gb))]
                off, lean = float(np.linalg.norm(tops[0] - tops[1])), math.degrees(math.acos(max(-1.0, min(1.0, float(m_a[:3, 2] @ m_b[:3, 2])))))
                if off > 0.3 * ga.module or abs(lean - ga.axes) > 0.5:
                    raise Wrong(f"esos cónicos no engranan: sus vértices están a {off:.3g} mm y sus ejes a {lean:.4g}°, y tienen que coincidir y estar a {ga.axes:g}°.", "Colócalos con «mesh».")
                same = float(np.dot(ja.axis, m_a[:3, 2])) * float(np.dot(jb.axis, m_b[:3, 2])) > 0
            else:
                _same_level(m_a, ga, m_b, gb)
                gap = m_b[:3, 3] - m_a[:3, 3]
                apart, wanted = float(np.linalg.norm(gap - m_a[:3, 2] * float(gap @ m_a[:3, 2]))), _center_distance(ga, gb)[1]
                if abs(apart - wanted) > 0.3 * ga.module:
                    raise Wrong(f"esas ruedas no engranan: sus ejes están a {apart:.4g} mm y deberían estar a {wanted:.4g} mm.",
                                "Colócalas con «mesh». Si las enlaza otra cosa, usa belt o ratio.")
                same, off = dot > 0, (wanted - apart) if internal else (apart - wanted)
            teeth = bite(ga, gb, off)
            ratio = (1.0 if internal else -1.0) * (1.0 if same else -1.0) * (ga.teeth / gb.teeth)
            coupling = CouplingOut(stmt.name, "gear", ja_name, jb_name, ratio, pressure=ga.pressure)
        else:
            if {ra, rb} != {"turn", "slide"}:
                raise Wrong("una cremallera se acopla entre una unión de giro y una de avance.", "Usa una revolute y una slider.")
            turn_pair, slide_pair = (pair_a, pair_b) if ra == "turn" else (pair_b, pair_a)
            turn_name, slide_name = turn_pair[0], slide_pair[0]
            j_turn, j_slide = lookup(turn_name), lookup(slide_name)
            g_wheel = _joint_gear(turn_name, j_turn, turn_pair[1], states, scope)
            g_rack = _joint_gear(slide_name, j_slide, slide_pair[1], states, scope)
            if g_wheel.kind != "wheel" or g_rack.kind != "rack":
                raise Wrong("el acople «rack» necesita una rueda y una cremallera.", "Nombra sus engranajes o usa «gear» para dos ruedas.")
            if abs(g_wheel.module - g_rack.module) > 1e-9:
                raise Wrong(f"la rueda y la cremallera tienen módulos distintos: {g_wheel.module:g} y {g_rack.module:g} mm.", "Usa el mismo módulo.")
            if abs(g_wheel.pressure - g_rack.pressure) > 1e-6:
                raise Wrong("la rueda y la cremallera tienen ángulos de presión distintos.", "Usa el mismo ángulo de presión.")
            f_r = _gear_frame(g_rack, slide_name)
            g_w = _wheel(j_turn, g_wheel, states, turn_name)
            g_r = states[j_slide.child].out.matrix @ f_r
            x_r, y_r, z_r = g_r[:3, 0], g_r[:3, 1], g_r[:3, 2]
            h = float((g_w[:3, 3] - g_r[:3, 3]) @ y_r)
            if abs(h) < 1e-9:
                raise Wrong("la rueda y la cremallera están sobre la misma línea de paso: no engranan.", "Colócalas con «mesh» o «on gear».")
            a_turn, a_slide = np.array(j_turn.axis, float), np.array(j_slide.axis, float)
            along_slide = float(a_slide @ x_r)
            if abs(along_slide) < 1 - 1e-5:
                raise Wrong("el eje de la unión de avance no sigue la cremallera.", "El avance de una cremallera va por su eje X.")
            across = float(a_turn @ z_r)
            if abs(across) < 1 - 1e-5:
                raise Wrong("el eje de giro no es perpendicular al plano de la cremallera.", "Gira la rueda sobre la normal de la cremallera.")
            radius = g_wheel.module * g_wheel.teeth / 2
            wanted = radius + g_wheel.module * g_wheel.shift
            if abs(abs(h) - wanted) > 0.3 * g_wheel.module:
                raise Wrong(f"la rueda y la cremallera no engranan: están a {abs(h):.4g} mm y deberían estar a {wanted:.4g} mm.", "Colócalas con «mesh».")
            _same_level(g_w, g_wheel, g_r, g_rack)
            teeth = bite(g_wheel, g_rack, abs(h) - wanted)
            ratio = (1.0 if h > 0 else -1.0) * radius * across * along_slide * math.pi / 180
            coupling = CouplingOut(stmt.name, "rack", turn_name, slide_name, ratio, pressure=g_wheel.pressure)
    elif kind == "screw":
        pitch_pos = next((i for i, t in enumerate(rest) if isinstance(t, s.Name) and t.id == "pitch"), None)
        if pitch_pos is None or pitch_pos + 1 >= len(rest):
            raise Wrong("un tornillo necesita su paso: pitch 2 mm.", "Ejemplo: couple rosca = screw giro desliza pitch 2 mm")
        pitch = b.length(value(rest[pitch_pos + 1], scope))
        if abs(pitch) < 1e-12:
            raise Wrong("el paso del tornillo no puede ser cero.", "Escribe un paso distinto de 0, como 2 mm.")
        parts = rest[:pitch_pos] + rest[pitch_pos + 2:]
        if len(parts) != 2:
            raise Wrong("un tornillo acopla dos uniones: la de giro y la de avance.", "Ejemplo: screw giro desliza pitch 2 mm")
        j1, j2 = lookup(_joint_text(parts[0], scope)), lookup(_joint_text(parts[1], scope))
        n1, n2 = _joint_text(parts[0], scope), _joint_text(parts[1], scope)
        if n1 == n2:
            raise Wrong("una unión no se acopla consigo misma.", "Elige una unión de giro y otra de avance.")
        r1, r2 = _joint_role(j1, n1), _joint_role(j2, n2)
        if {r1, r2} != {"turn", "slide"}:
            raise Wrong("un tornillo acopla una unión de giro y otra de avance.", "Usa una revolute y una slider.")
        turn_name, slide_name = (n1, n2) if r1 == "turn" else (n2, n1)
        coupling = CouplingOut(stmt.name, "screw", turn_name, slide_name, pitch / 360.0, pitch)
    else:  # belt o ratio
        manual: float | None = None
        ratio_terms = [i for i, t in enumerate(rest) if isinstance(t, s.Name) and t.id == "ratio"]
        if ratio_terms:
            pos = ratio_terms[0]
            if pos + 1 >= len(rest):
                raise Wrong("«ratio» lleva su valor después.", "Ejemplo: belt giro1 giro2 ratio 2")
            manual = _plain_ratio(rest[pos + 1], scope)
            rest = rest[:pos] + rest[pos + 2:]
        elif kind == "belt" and len(rest) == 3 and not isinstance(rest[2], (s.Name, s.Attr, s.Index)):
            manual = _plain_ratio(rest[2], scope)
            rest = rest[:2]
        elif kind == "ratio":
            if len(rest) != 3:
                raise Wrong("una relación escrita a mano es ratio unión1 unión2 número.", "Ejemplo: couple c = ratio giro1 giro2 2")
            manual = _plain_ratio(rest[2], scope)
            rest = rest[:2]
        if manual is not None:
            if len(rest) != 2:
                raise Wrong(f"«{kind}» va entre dos uniones.", "Ejemplo: couple c = ratio giro1 giro2 2")
            ja_name, jb_name = _joint_text(rest[0], scope), _joint_text(rest[1], scope)
            ja, jb = lookup(ja_name), lookup(jb_name)
            if ja_name == jb_name:
                raise Wrong("una unión no se acopla consigo misma.", "Elige dos uniones distintas.")
            if ja.type in ("revolute", "cylindrical") and jb.type in ("revolute", "cylindrical"):
                pass
            elif ja.type == "slider" and jb.type == "slider":
                pass
            else:
                raise Wrong("una relación sin unidad une dos uniones del mismo tipo de movimiento.", "Para unir un giro con un avance: rack giro avance radius 7 mm, o screw giro avance pitch 2 mm.")
            coupling = CouplingOut(stmt.name, kind, ja_name, jb_name, manual)
        else:
            if kind != "belt":
                raise Wrong("una relación escrita a mano necesita su número.", "Ejemplo: couple c = ratio giro1 giro2 2")
            ps = pairs(rest)
            if len(ps) != 2:
                raise Wrong("una correa necesita dos uniones de giro y sus ruedas.", "Ejemplo: couple c = belt giro1 rueda1 giro2 rueda2")
            ja_name, jb_name = ps[0][0], ps[1][0]
            ja, jb = lookup(ja_name), lookup(jb_name)
            if ja_name == jb_name:
                raise Wrong("una unión no se acopla consigo misma.", "Elige dos uniones distintas.")
            if _joint_role(ja, ja_name) != "turn" or _joint_role(jb, jb_name) != "turn":
                raise Wrong("una correa une dos uniones de giro.", "Usa dos revolute o cylindrical.")
            ga, gb = _joint_gear(ja_name, ja, ps[0][1], states, scope), _joint_gear(jb_name, jb, ps[1][1], states, scope)
            if ga.kind != "wheel" or gb.kind != "wheel":
                raise Wrong("una correa une dos ruedas exteriores.", "Usa ruedas rectas, no coronas ni cremalleras.")
            if abs(ga.module - gb.module) > 1e-9:
                raise Wrong("las ruedas de la correa tienen módulos distintos.", "Usa el mismo módulo.")
            dot = float(np.dot(ja.axis, jb.axis))
            if abs(dot) < 1 - 1e-6:
                raise Wrong("los ejes de una correa tienen que ser paralelos.", "Usa uniones con ejes paralelos.")
            _same_level(_wheel(ja, ga, states, ja_name), ga, _wheel(jb, gb, states, jb_name), gb)
            coupling = CouplingOut(stmt.name, "belt", ja_name, jb_name, (1.0 if dot > 0 else -1.0) * ga.teeth / gb.teeth, radius=ga.module * ga.teeth / 2)
    if not math.isfinite(coupling.ratio) or abs(coupling.ratio) < 1e-12:
        raise Wrong("la relación de ese acople es cero.", "Revisa los dientes, el paso o la relación.")
    if kind != "ratio":
        _same_base(lookup(coupling.first), lookup(coupling.second), joints_by_name)
    names.add(stmt.name)
    return replace(coupling, teeth=teeth, **_play(extra, coupling, teeth, lookup(coupling.second), scope))


def _play(extra: dict[str, Any], c: CouplingOut, teeth: dict[str, Any] | None, second: JointOut, scope: Scope) -> dict[str, float | None]:
    """El juego y las pérdidas que se le piden a un acople. `backlash auto` los saca de la holgura de los dientes y de la distancia entre ejes."""
    out: dict[str, float | None] = {}
    turns = second.type in ("revolute", "cylindrical")
    if (node := extra.get("backlash")) is not None:
        if isinstance(node, s.Name) and node.id == "auto":
            if teeth is None:
                raise Wrong("«backlash auto» necesita dos engranajes de los que sacarlo.", "Escribe el juego: backlash 0.5 deg, o 0.2 mm si avanza.")
            radius = teeth["module"] * teeth["second"] / 2 / math.cos(math.radians(teeth["helix"]))
            v = math.degrees(teeth["play"] / radius) if turns else teeth["play"]
        else:
            v = b.angle(value(node, scope)) if turns else b.length(value(node, scope))
        if v < 0:
            raise Wrong("el juego de un acople no puede ser negativo.", "Escribe 0 o más.")
        out["backlash"] = v or None
    if (node := extra.get("loss")) is not None:
        v = b.number(value(node, scope))
        if not 0 <= v < 0.9:
            raise Wrong(f"«loss» es la parte que se pierde, de 0 a 0.9: {v:g} no vale.", "Un 3 % se escribe 0.03.")
        out["loss"] = v or None
    return out


def _check_couplings(couplings: list[CouplingOut], joints_by_name: dict[str, JointOut]) -> None:
    """En un lazo, el producto de las relaciones tiene que ser 1: un tren sí, un triángulo de ruedas que se engranan no."""
    graph: dict[str, list[tuple[str, float, str]]] = {}
    for c in couplings:
        if c.first not in joints_by_name or c.second not in joints_by_name:
            raise Wrong(f"el acople «{c.name}» apunta a una unión que no existe.", "Revisa los nombres de las uniones.")
        graph.setdefault(c.first, []).append((c.second, c.ratio, c.name))
        graph.setdefault(c.second, []).append((c.first, 1.0 / c.ratio, c.name))
    known: dict[str, tuple[float, str | None, str | None]] = {}
    for start in graph:
        if start in known:
            continue
        known[start] = (1.0, None, None)
        stack = [start]
        while stack:
            u = stack.pop()
            cu = known[u][0]
            for v, factor, cname in graph.get(u, []):
                cv = cu * factor
                if v not in known:
                    known[v] = (cv, u, cname)
                    stack.append(v)
                else:
                    old = known[v][0]
                    if abs(cv - old) > 1e-7 * max(1.0, abs(cv), abs(old)):
                        chain = [cname]
                        node = u
                        while known[node][2] is not None and len(chain) < 12:
                            chain.append(str(known[node][2]))
                            node = str(known[node][1])
                        raise Wrong(f"las relaciones entre uniones se contradicen en un lazo ({', '.join(reversed(chain))}): el producto no da 1.",
                                    "Revisa el sentido de giro o la relación de cada acople; en un lazo cerrado tiene que volver al mismo valor.")


def _axial_span(state: _PieceState, faces: tuple[Any, ...], direction: np.ndarray) -> tuple[float, float]:
    """De dónde a dónde llegan a lo largo del eje."""
    boxes = [f.bounding_box() for f in faces]
    corners = np.array([(x, y, z) for bb in boxes for x in (bb.min.X, bb.max.X) for y in (bb.min.Y, bb.max.Y) for z in (bb.min.Z, bb.max.Z)], float)
    world = corners @ state.out.matrix[:3, :3].T + state.out.matrix[:3, 3]
    along = world @ direction
    return float(along.min()), float(along.max())


def _apply_fit(stmt: s.Stmt, states: dict[str, _PieceState], scope: Scope, names: set[str]) -> FitOut:
    if stmt.when is not None:
        raise Wrong("«when» no vale en fit.", "Un encaje se declara siempre.")
    terms = stmt.terms
    if len(terms) != 7 or not (isinstance(terms[1], s.Name) and terms[1].id == "in") or not (isinstance(terms[3], s.Name) and terms[3].id == "kind") or not (isinstance(terms[5], s.Name) and terms[5].id == "clearance"):
        raise Wrong(f"un encaje se escribe «fit {stmt.name} = eje in agujero kind turn clearance 0.3 mm».", "Va entre dos caras cilíndricas, de la pieza del eje y de la del agujero.")
    kind_term = terms[4]
    if not isinstance(kind_term, s.Name) or kind_term.id not in FIT_KINDS:
        raise Wrong(f"el tipo de encaje «{s.show(kind_term)}» no vale.", f"Usa {', '.join(FIT_KINDS)}.")
    kind = kind_term.id
    clearance = float(b.length(value(terms[6], scope)))
    if clearance < 0:
        raise Wrong(f"la holgura no puede ser negativa ({clearance:g} mm).", "El eje tiene que caber en el agujero: usa una holgura mayor o igual que 0.")
    if stmt.name in names:
        raise Wrong(f"el encaje «{stmt.name}» ya existe.", "Pon otro nombre al encaje.")
    shaft_ref, hole_ref = _resolve_ref(terms[0], states, scope), _resolve_ref(terms[2], states, scope)
    if shaft_ref.piece == hole_ref.piece:
        raise Wrong("un encaje une dos piezas distintas.", "El eje y su agujero tienen que ser de piezas diferentes.")
    shaft_face, hole_face = _one_face(shaft_ref, axis=True), _one_face(hole_ref, axis=True)
    if shaft_face.geom_type.name != "CYLINDER" or hole_face.geom_type.name != "CYLINDER":
        raise Wrong("un encaje va entre dos caras cilíndricas: el eje y su agujero.", "Usa la pared de un cilindro o de un agujero.")
    shaft_radius, hole_radius = float(shaft_face.radius), float(hole_face.radius)
    shaft_axis, hole_axis = _face_axis(states[shaft_ref.piece], shaft_face, shaft_ref), _face_axis(states[hole_ref.piece], hole_face, hole_ref)
    if abs(float(shaft_axis.direction @ hole_axis.direction)) < 1 - 1e-6:
        raise Wrong("el eje y el agujero no están alineados.", "Coloca una pieza con «on axis» usando la cara del eje o del agujero.")
    gap = hole_axis.origin - shaft_axis.origin
    off_axis = float(np.linalg.norm(gap - shaft_axis.direction * float(gap @ shaft_axis.direction)))
    if off_axis > 1e-3:
        raise Wrong(f"el eje y el agujero no comparten eje: están a {off_axis:.3g} mm.", "Colócalos con «on axis» sobre la misma cara.")
    lo1, hi1 = _axial_span(states[shaft_ref.piece], shaft_ref.faces, shaft_axis.direction)
    lo2, hi2 = _axial_span(states[hole_ref.piece], hole_ref.faces, shaft_axis.direction)
    if min(hi1, hi2) - max(lo1, lo2) <= 1e-6:
        raise Wrong("el eje y el agujero no se solapan a lo largo del eje.", "Acerca la pieza con lift o con at.")
    actual = hole_radius - shaft_radius
    if actual < -1e-9:
        raise Wrong(f"el eje (Ø{2 * shaft_radius:g} mm) no cabe en el agujero (Ø{2 * hole_radius:g} mm).", "Reduce el eje o agranda el agujero.")
    if abs(actual - clearance) > 1e-3:
        raise Wrong(f"el encaje declara {clearance:g} mm de holgura por lado y mide {actual:g} mm.", "Iguala el diámetro del agujero al del eje más dos veces la holgura.")
    names.add(stmt.name)
    return FitOut(stmt.name, kind, clearance, shaft_ref.piece, shaft_ref.step, shaft_ref.label or "", hole_ref.piece, hole_ref.step, hole_ref.label or "", shaft_radius, hole_radius, actual,
                  tuple(float(round(x, 9)) for x in shaft_axis.origin), tuple(float(round(x, 9)) for x in shaft_axis.direction))


def _unmatched_patterns(sources: dict[str, _PieceSource], copies: dict[str, list[list[_PieceState]]]) -> list[str]:
    """Los agujeros tomados de otra pieza se hacen en los ejes de cada una: si luego se colocan distinto, no casan. Puede ser a propósito, así que se avisa."""
    def lines(state: _PieceState, point: MountOut) -> tuple[np.ndarray, np.ndarray]:
        return np.array([_world(state.out.matrix, c) for c in point.centers]), _world_dir(state.out.matrix, point.direction)

    def fits(mine: _PieceState, other: _PieceState, point: MountOut) -> bool:
        (a, way), (b_, their) = lines(mine, point), lines(other, point)
        if abs(float(way @ their)) < 1 - 1e-6:
            return False
        gaps = a[:, None, :] - b_[None, :, :]
        off = np.linalg.norm(gaps - (gaps @ way)[..., None] * way, axis=2)
        return bool((off.min(axis=1) < 0.01).all())

    out = []
    for name, source in sources.items():
        for step, target, mount in source.out.copied:
            point = sources[target].out.mounts[mount]
            others = [state for group in copies.get(target, []) for state in group]
            for state in (x for group in copies.get(name, []) for x in group):
                if not any(fits(state, other, point) for other in others):
                    out.append(f"Los agujeros «{state.out.name}.{step}» no quedan frente a los de «{target}.{mount}»: colócalas con el mismo place, o gira y mueve las dos igual.")
    return out


def _touching(a: travel.Mesh, b: travel.Mesh, ma: np.ndarray, mb: np.ndarray) -> bool:
    """Si, por sus mallas, como mucho se apoyan una en otra."""
    return travel.only_touching(a, b, *travel.placed_objects([a, b], np.array([ma, mb])))


def _apart(a: travel.Mesh, b: travel.Mesh, ma: np.ndarray, mb: np.ndarray) -> bool:
    """Si es seguro que no se cortan, mirando solo sus mallas: las superficies están más lejos que el error de las dos y ninguna está dentro de la otra."""
    if a.manifold is None or b.manifold is None:
        return False
    if travel.mesh_gap(travel.placed_objects([a, b], np.array([ma, mb]))) <= 2 * (a.error + b.error):
        return False
    return _outside(a, b, ma, mb)


def _outside(a: travel.Mesh, b: travel.Mesh, ma: np.ndarray, mb: np.ndarray) -> bool:
    """Si ninguna de las dos, que no se tocan, está dentro de la otra."""
    into = np.linalg.inv(mb) @ ma
    back = np.linalg.inv(into)
    p, q = into[:3, :3] @ a.vertices[0] + into[:3, 3], back[:3, :3] @ b.vertices[0] + back[:3, 3]
    return b.manifold.winding_number(p.reshape(1, 3))[0] == 0 and a.manifold.winding_number(q.reshape(1, 3))[0] == 0


def _by_mesh(a: travel.Mesh, b: travel.Mesh, ma: np.ndarray, mb: np.ndarray) -> tuple[float, np.ndarray, np.ndarray] | None:
    """Lo que comparten dos piezas según sus mallas, y entre qué esquinas: solo si es más de lo que explican sus errores al apoyarse una en otra."""
    if a.manifold is None or b.manifold is None:
        return None
    both = a.manifold.transform(ma[:3]) ^ b.manifold.transform(mb[:3])
    if both.volume() <= max(2 * (a.error + b.error) * both.surface_area(), 1e-2):
        return None
    box = both.bounding_box()
    return float(both.volume()), np.array(box[:3]), np.array(box[3:])


FREE = travel.Recent(4000)  # parejas de formas que ya se vio que no se cortan en ese sitio


def _check_overlaps(pieces: list[PieceOut], checked: Sequence[set[str]] = (), clashes: list[dict[str, Any]] | None = None, only: set[str] | None = None) -> list[str]:
    """Ninguna pieza se mete dentro de otra. Tocar una cara no es cortarse. Devuelve lo que no se pudo comprobar.
    Con `clashes`, los choques se apuntan ahí y se sigue; sin ella, el primero es un error.
    Las piezas de una misma copia de `checked` ya se comprobaron al construir su subconjunto. Con `only`, solo se miran esas contra las demás."""
    group = {name: k for k, names in enumerate(checked) for name in names}
    meshed: dict[int, travel.Mesh] = {}

    def mesh_of(i: int) -> travel.Mesh:
        key = id(pieces[i].body.shape)
        if key not in meshed:
            meshed[key] = travel.mesh_of(pieces[i].body.shape)
        return meshed[key]

    notes: list[str] = []
    boxes, shapes, local, sizes = [], {}, {}, {}

    def size_of(i: int) -> float:
        key = id(pieces[i].body.shape)
        if key not in sizes:
            sizes[key] = pieces[i].body.volume
        return sizes[key]

    def world_shape(i: int) -> Any:
        if i not in shapes:
            shapes[i] = _placed_shape(pieces[i].body, pieces[i].matrix)
        return shapes[i]

    for p in pieces:
        key = id(p.body.shape)
        if key not in local:
            local[key] = travel.corners_of(p.body.shape)
        corners = local[key]
        spot = corners @ p.matrix[:3, :3].T + p.matrix[:3, 3]
        lo, hi = spot.min(axis=0), spot.max(axis=0)
        boxes.append((float(lo[0]), float(lo[1]), float(lo[2]), float(hi[0]), float(hi[1]), float(hi[2])))
    for i in range(len(pieces)):
        ai = boxes[i]
        for j in range(i + 1, len(pieces)):
            bj = boxes[j]
            if ai[3] - bj[0] <= 1e-9 or bj[3] - ai[0] <= 1e-9 or ai[4] - bj[1] <= 1e-9 or bj[4] - ai[1] <= 1e-9 or ai[5] - bj[2] <= 1e-9 or bj[5] - ai[2] <= 1e-9:
                continue
            if only is not None and not {pieces[i].name, pieces[j].name} & only:
                continue
            if group.get(pieces[i].name, -1) == group.get(pieces[j].name, -2) or _apart(mesh_of(i), mesh_of(j), pieces[i].matrix, pieces[j].matrix):
                continue
            pair = (id(pieces[i].body.shape), id(pieces[j].body.shape), np.round(np.linalg.inv(pieces[i].matrix) @ pieces[j].matrix, 9).tobytes())
            if FREE.get(pair):
                continue
            fine = travel.fine_mesh_of(pieces[i].body.shape), travel.fine_mesh_of(pieces[j].body.shape)
            if _apart(*fine, pieces[i].matrix, pieces[j].matrix):  # Una holgura de décimas, como la de dos engranajes, se ve con unas mallas más finas
                FREE.put(pair, True, [pieces[i].body.shape, pieces[j].body.shape])
                continue
            if _touching(*fine, pieces[i].matrix, pieces[j].matrix) and nothing_shared(world_shape(i), world_shape(j)):
                FREE.put(pair, True, [pieces[i].body.shape, pieces[j].body.shape])
                continue
            got = combine("keep", Body(world_shape(i)), Body(world_shape(j)), (size_of(i), size_of(j)))
            # Con dos paredes casi pegadas el núcleo puede no ver nada, y su segunda cuenta se equivoca igual: ahí manda la malla.
            seen = _by_mesh(*fine, pieces[i].matrix, pieces[j].matrix) if got is None or got.shape is None else None
            if seen is not None:
                said, hint = f"las piezas «{pieces[i].name}» y «{pieces[j].name}» se cortan: se solapan unos {seen[0]:.3g} mm³{_zone(*seen[1:])}.", _untangle(pieces[i], pieces[j])
                if clashes is None:
                    raise Wrong(said, hint)
                clashes.append({"pieces": [pieces[i].name, pieces[j].name], "volume_mm3": round(seen[0], 1), "error": said, "hint": hint})
                continue
            if got is None:
                notes.append(f"No se pudo comprobar si «{pieces[i].name}» y «{pieces[j].name}» se cortan: revísalo con verify.")
                continue
            if got.shape is not None:
                shared = sum(x.volume() for x in meshbody.shared(got)) if got.mesh else got.volume
                if shared > 1e-4:
                    said, hint = f"las piezas «{pieces[i].name}» y «{pieces[j].name}» se cortan: se solapan {shared:.3g} mm³{_where(got)}.", _untangle(pieces[i], pieces[j])
                    if clashes is None:
                        raise Wrong(said, hint)
                    clashes.append({"pieces": [pieces[i].name, pieces[j].name], "volume_mm3": round(shared, 3), "error": said, "hint": hint})
                    continue
            FREE.put(pair, True, [pieces[i].body.shape, pieces[j].body.shape])
    return notes


class _LazyRoots(tuple):
    """Las raíces de la vista juntas se arman cuando alguien las mira, no en cada edición."""

    def __new__(cls, build: Callable[[], list[Root]]) -> Any:
        obj = super().__new__(cls)
        obj._build, obj._values = build, None
        return obj

    def _all(self) -> tuple[Root, ...]:
        if self._values is None:
            self._values = tuple(self._build())
        return self._values

    def __iter__(self) -> Any:
        return iter(self._all())

    def __len__(self) -> int:
        return len(self._all())

    def __getitem__(self, i: Any) -> Any:
        return self._all()[i]

    def __bool__(self) -> bool:
        return bool(self._all())

    def __contains__(self, x: Any) -> bool:
        return x in self._all()

    def __add__(self, other: Any) -> Any:
        return self._all() + other

    def __radd__(self, other: Any) -> Any:
        return other + self._all()

    def __eq__(self, other: Any) -> Any:
        return self._all() == other

    def __ne__(self, other: Any) -> Any:
        return self._all() != other

    def __repr__(self) -> str:
        return repr(self._all())

    def __hash__(self) -> int:
        return hash(self._all())


def _combined_body(pieces: list[PieceOut]) -> Body:
    world = [_placed_shape(p.body, p.matrix) for p in pieces]
    shape = world[0] if len(world) == 1 else meshbody.Gathered(world) if any(p.body.mesh for p in pieces) else Compound(children=world)

    def build() -> list[Root]:
        roots, index = [], {}
        for p in pieces:
            key = id(p.body.shape)
            if key not in index:
                order = {f: i for i, f in enumerate(p.body.shape.faces())}
                index[key] = ([tuple(r.names) for r in p.body.roots], [np.array(r.center, float) for r in p.body.roots],
                              [tuple(order[f] for f in r.faces) for r in p.body.roots])
            names, centers, face_ids = index[key]
            if not names:
                continue
            matrix = p.matrix
            local = p.body.shape.moved(Location(transform(matrix))).faces()
            spots = np.array(centers) @ matrix[:3, :3].T + matrix[:3, 3]
            for r_names, center, ids in zip(names, spots, face_ids, strict=True):
                roots.append(Root(frozenset(f"{p.name}|{n}" for n in r_names), tuple(float(x) for x in center), tuple(local[i] for i in ids)))
        return roots

    return Body(shape, _LazyRoots(build))


def _uses(x: s.Stmt) -> set[str]:
    """Las medidas y pasos que usa una línea. «h» en `cylinder d 5 mm h 8 mm` es un campo, aunque haya un paso llamado así."""
    words = {f.name for table in (SHAPES, OPS, SCULPTS, ASSEMBLY_OPS) for entry in table.values() for f in entry.fields}
    out, before = s.names([x.value, x.when, x.low, x.high, x.options]), None
    for t in x.terms:
        word = t.id if isinstance(t, s.Name) else None
        if word not in words or before in words:
            out |= s.names(t)
        before = word
    return out


def _routed(block: s.Block, others: set[str]) -> set[str]:
    """Las otras piezas por las que pasa el recorrido de esta. Si hay alguna, se hace cuando ya están en su sitio."""
    own = {x.name for x in block.body}
    out: set[str] = set()
    for x in block.body:
        if x.kind == "step" and x.word in ("add", "cut", "keep") and x.terms and getattr(x.terms[0], "id", None) == "strand":
            where = next((x.terms[i + 1] for i, t in enumerate(x.terms[:-1]) if getattr(t, "id", None) == "through"), None)
            out |= (s.names(where) if where is not None else set()) & (others - own)
    return out


def _missing(x: s.Stmt, lost: dict[str, str], bare: set[str] | None = None) -> str | None:
    """Lo que no salió y esta línea necesita: una pieza, una copia (`pata`), una de un subconjunto (`pinza.dedo`) o una medida.
    `bare`: los únicos nombres que cuentan sueltos; los demás, solo como `caja.tapa`."""
    if not lost:
        return None
    if used := sorted(_uses(x) & (lost.keys() if bare is None else lost.keys() & bare)):
        return used[0]
    todo: list[Any] = [x.terms, x.value]
    while todo:
        node = todo.pop()
        if isinstance(node, (s.Attr, s.Index)):
            text = s.show(node)
            if found := next((n for n in lost if text == n or text.startswith((f"{n}.", f"{n}["))), None):
                return found
            node = node.of
        if isinstance(node, (list, tuple)):
            todo += node
        elif is_dataclass(node):
            todo += [getattr(node, f.name) for f in fields(node)]
    return None


@dataclass
class _Troubles:
    """Lo que no sale de un conjunto, si se pidió quedarse con lo que sí (`partial`)."""

    failed: list[dict[str, Any]] = field(default_factory=list)
    omitted: list[dict[str, str]] = field(default_factory=list)
    lost: dict[str, str] = field(default_factory=dict)
    known: list[str] = field(default_factory=list)  # Los nombres que sí existen, si el fallo era uno que no

    def fail(self, what: str, error: A3DError | Wrong, line: int, *names: str) -> None:
        """Un fallo, con todas sus líneas. `names`: lo que por eso no sale."""
        found = getattr(error, "problems", None) or [s.Problem(((getattr(error, "details", None) or {}).get("lines") or [{"line": line}])[0]["line"], error.message, error.hint)]
        self.failed += [{"what": what, "line": p.line, "error": p.message, **({"hint": p.hint} if p.hint else {})} for p in found]
        self.known = self.known or list((getattr(error, "details", None) or {}).get("known") or [])
        for name in names:
            self.lost.setdefault(name, what)

    def omit(self, what: str, cause: str, *names: str, blame: str | None = None) -> None:
        """Algo que no tiene la culpa: necesita `cause`, que no salió."""
        first = blame or self.lost.get(cause, cause)
        self.omitted.append({"what": what, "because": first})
        for name in names:
            self.lost.setdefault(name, first)


WHOLE = "el conjunto entero"  # Lo que espera una regla que mide o mueve todas las piezas a la vez


def _called(kind: str, name: str) -> str:
    return {"joint": f"la unión «{name}»", "fit": f"el encaje «{name}»", "couple": f"el acople «{name}»", "coupling": f"el acople «{name}»"}[kind]


def refused(r: AssemblyResult) -> A3DError:
    """El error que daría este conjunto si no se aceptara a medias."""
    return s.fail([s.Problem(x["line"], x["error"], x.get("hint")) for x in r.failed] or [s.Problem(1, x["error"], x["hint"]) for x in r.clashes], "forge_failed")


def _fail_together(found: list[A3DError]) -> A3DError:
    """Los fallos de varias piezas en uno solo."""
    if len(found) == 1:
        return found[0]
    return s.fail([p for e in found for p in getattr(e, "problems", None) or [s.Problem((e.details or {}).get("lines", [{"line": 1}])[0]["line"], e.message, e.hint)]], "forge_failed")


def piece_engine(program: s.Program, block: s.Block, common: Scope, settings: dict[str, str], original: Any, cache: Cache | None, quick: bool,
                 known: dict[str, PieceOut] | None = None, bought: Callable[[str], Any] | None = None) -> tuple[Engine, Scope]:
    """El motor de una pieza de un conjunto, antes de su primer paso."""
    sub = Engine(program, original, cache, quick, bought=bought, known=known)
    sub.assembly = True
    sub.out = Result(block.label or block.name, sub.body)
    sub.out.settings = dict(settings)
    return sub, Scope(values=dict(common.values))


def _where(got: Body) -> str:
    """Dónde se cortan dos piezas, en los ejes del conjunto."""
    try:
        box = got.shape.bounding_box()
    except Exception:
        return ""
    return _zone(np.array([box.min.X, box.min.Y, box.min.Z]), np.array([box.max.X, box.max.Y, box.max.Z]))


def _zone(low: np.ndarray, high: np.ndarray) -> str:
    say = lambda v: ", ".join(f"{round(float(x), 1) + 0.0:g}" for x in v)  # noqa: E731
    return f", en una zona de [{say(high - low)}] mm alrededor de [{say((low + high) / 2)}] mm"


def _untangle(a: PieceOut, b_: PieceOut) -> str:
    """Qué hacer con dos piezas que se cortan. La tornillería tiene su sitio en un punto que no siempre se espera."""
    if long := next((x for x in (a, b_) if any("route" in y for y in x.steps)), None):
        return f"Da a «{long.name}» un punto intermedio que rodee a «{(b_ if long is a else a).name}», o adelgaza su perfil."
    names = " ".join(str(x.get("text", "")).lower() for p in (a, b_) if p.settings.get("supply") == "buy" for x in p.steps)
    if "inserto" in names:
        return "El sitio de un `insert` es su cara de arriba, a ras de la boca del agujero, y entra hacia abajo: ponlo en la boca, y dale un `hole … insert`."
    if "tornillo" in names:
        return "El sitio de un `screw` es donde apoya su cabeza y la caña va hacia abajo: ponlo ahí, y dale su `hole`."
    return "Muévelas con place o deja una holgura entre ellas."


METAL = re.compile(r"rodamiento|cojinete|bearing|tornillo|tuerca|arandela|pasador|varilla|muelle|circlip|anillo de retenci|screw|\bnut\b|washer|spring|\bdowel|\b6\d\dzz|\b6\d\d-?2rs", re.IGNORECASE)


def _build_piece(program: s.Program, block: s.Block, common: Scope, common_settings: dict[str, str], original: Any, cache: Cache | None, quick: bool, density: Callable[[str], float] | None,
                 known: dict[str, PieceOut] | None = None, bought: Callable[[str], Any] | None = None, anchors: Callable[[Any], Any] | None = None) -> tuple[Engine, Scope]:
    sub, scope = piece_engine(program, block, common, common_settings, original, cache, quick, known, bought)
    sub.anchors = anchors
    sub.block(block, scope, "", {}, 0)
    if sub.problems:
        raise s.fail([s.Problem(p.line, p.message if p.message.startswith("En «") else f"En «{block.label or block.name}»: {p.message}", p.hint) for p in sub.problems], "forge_failed")
    if sub.body.clay is not None:
        try:
            sub._solidify()
        except Wrong as w:
            raise s.fail([s.Problem(block.line, f"En «{block.label or block.name}»: {w.message}", w.hint)], "forge_failed") from None
    if sub.body.mesh:
        sub.notes.append(_sculpted_note(sub.body, block.label or block.name))
    if sub.body.shape is None:
        raise s.fail([s.Problem(block.line, f"la pieza «{block.name}» no crea ninguna pieza.", "Añade al menos un paso «cuerpo = add …».")], "forge_failed")
    if (n := len(sub.body.shape.solids())) > 1:
        raise s.fail([s.Problem(block.line, f"la pieza «{block.name}» deja {n} trozos sueltos.", "Haz que se metan uno en otro unas décimas, o sepáralos en otra pieza." + (" Al esculpir, también sale así una pared más fina que la celda (`detail`)." if sub.body.mesh else ""))], "forge_failed")
    if sub.out.bought is not None and not any(x.kind == "set" and x.word == "supply" for x in block.body):
        sub.out.settings["supply"] = "buy"
    if kinds := {k for x in block.body if x.word == "add" and x.terms and (k := getattr(x.terms[0], "id", None)) in ("screw", "nut", "washer", "insert")}:
        # Tornillería: comprada y de acero (los insertos, de latón), aunque el conjunto diga otra cosa, si la pieza no lo cambia.
        own = {x.word for x in block.body if x.kind == "set"}
        sub.out.settings |= {k: v for k, v in (("supply", "buy"), ("material", "brass" if kinds == {"insert"} else "steel")) if k not in own}
    elif sub.out.settings.get("supply") == "buy" and sub.out.bought is None and not any(x.kind == "set" and x.word == "material" for x in block.body) and (plastic := sub.out.settings.get("material")):
        # Algo comprado no es del plástico con el que se imprime el resto.
        name = block.label or block.name
        if METAL.search(name):
            sub.out.settings["material"] = "steel"
        elif family(plastic.strip().lower()) in PRINTED:
            sub.notes.append(f"«{name}» es comprada y no dice de qué es: cuenta como {plastic}, igual que el conjunto. Escribe `material` dentro de su piece.")
    sub._strained()
    material = sub.out.settings.get("material")
    if material is not None and density is not None:
        sub.out.settings["density"] = str(density(str(material)))
    if "weighs" in sub.out.settings and sub.body.volume > 0:  # Su peso de verdad manda sobre el del material: una pila no es plástico macizo
        sub.out.settings["density"] = repr(float(sub.out.settings["weighs"]) / sub.body.volume * 1e6)
    sub.checks(scope, block)
    own = sub.out.settings.pop("density", None)
    if "weighs" in sub.out.settings and own:
        sub.out.settings["weighs"] = own
    sub.out.body = sub.body
    return sub, scope


def _twin_source(item: s.Block, sources: dict[str, _PieceSource], block: s.Block, scope: Scope) -> _PieceSource:
    """La pieza en espejo de otra ya hecha."""
    assert item.mirror is not None
    of, plane, shift = item.mirror
    if (was := sources.get(of)) is None:
        later = any(p.name == of for p in block.pieces)
        raise Wrong(f"«{of}» va después: la original se escribe antes que su espejo." if later else f"no hay ninguna pieza «{of}» que reflejar.{close(of, sources)}",
                    "Escribe antes la pieza original." if later else "Se refleja una pieza de este conjunto; un subconjunto entero, no.")
    if shift is not None and ((q := value(shift, scope)).__class__ is not Q or (q.d != LENGTH and q.v != 0)):
        raise Wrong(f"shift es una longitud, no «{s.show(shift)}».", "Por ejemplo, shift 10 mm.")
    block_of = {p.name: p for p in block.pieces}
    root = block_of[of]
    while root.mirror is not None:
        root = block_of[root.mirror[0]]
    return _PieceSource(item.line, twins.twin(item.name, item.label or item.name, plane, was.out, set(builders._words(root))), was.scope)


def _place_twins(block: s.Block, sources: dict[str, _PieceSource], states: dict[str, _PieceState], scope: Scope, copies: dict[str, list[list[_PieceState]]],
                 used: set[str], groups: dict[str, int]) -> None:
    """Coloca cada espejo en cuanto está colocada su original: así otra pieza puede apoyarse en cualquiera de los dos lados."""
    for item in block.pieces:
        if item.mirror is None or item.name in copies or item.name not in sources or item.mirror[0] not in copies:
            continue
        (of, plane, shift), proto = item.mirror, sources[item.name]
        for (was,) in copies[of]:
            if was.out.name.split("[")[0] != of:
                continue  # Una copia con otro nombre, puesta con «as»
            name = item.name + was.out.name[len(of):]
            out = replace(proto.out, name=name, label=proto.out.label if name == item.name else f"{proto.out.label} ({name})",
                          matrix=twins.place(plane, value(shift, scope).v if shift is not None else 0.0, was.out.matrix))
            states[name] = _PieceState(out, proto.scope)
            copies.setdefault(item.name, []).append([states[name]])
            used.add(name)
        if of in groups:
            groups[item.name] = groups[of]


def _seconds(q: Any) -> float:
    """Un tiempo en segundos: 15 s o un número suelto, que se toma en segundos."""
    if not isinstance(q, Q):
        raise Wrong("aquí va un tiempo, como 15 s.")
    if q.d == NONE:
        value_ = float(q.v)
    elif q.d == (0, 0, 0, 1):
        value_ = float(q.v)
    else:
        raise Wrong(f"aquí va un tiempo en segundos, no {unit_kind(q.d)}.", "Escribe, por ejemplo, time 15 s.")
    if not math.isfinite(value_) or value_ <= 0:
        raise Wrong("el tiempo tiene que ser mayor que 0.", "Escribe un tiempo en segundos, como 15 s.")
    return value_


def _off(ok: bool, sides: list[Any]) -> dict[str, float]:
    """Por cuánto no se cumple una comparación de dos cantidades, en % de lo pedido."""
    if ok or len(sides) != 2 or not all(isinstance(x, Q) for x in sides) or not all(isinstance(x.v, (int, float)) for x in sides):
        return {}
    return {"off_percent": round(100 * abs(float(sides[0].v) - float(sides[1].v)) / max(abs(float(sides[1].v)), 1e-9), 3)}


def _check_for(st: s.Stmt, name: str, kind: str, outcome: Any, label: str) -> dict[str, Any]:
    """La regla que se cuenta en `checks`, con lo que hace falta para leerla."""
    if kind == "clear":
        detail = f"{len(outcome.clashes)} choques, {outcome.positions} posiciones"
        extra: dict[str, Any] = {"clashes": len(outcome.clashes), "positions": outcome.positions, "truncated": outcome.truncated, "note": outcome.note}
        if outcome.clearance is not None:
            extra["clearance_mm"] = round(float(outcome.clearance), 4)
    else:
        detail = ("sí llega" if outcome.reaches else "no llega") if outcome.reaches is not None else f"caja de {outcome.positions} posiciones"
        extra = {"positions": outcome.positions, "truncated": outcome.truncated, "note": outcome.note, **({"reaches": outcome.reaches} if outcome.reaches is not None else {})}
    return {"line": st.line, "rule": f"{kind} {name}", "ok": bool(outcome.ok), "value": detail, "kind": kind, "name": name, **extra, **({"why": label} if label else {})}


def _apply_clear(stmt: s.Stmt, pieces: list[PieceOut], joints: list[JointOut], fits: list[FitOut], couplings: list[CouplingOut], scope: Scope) -> tuple[travel.ClearOut, dict[str, Any]]:
    if stmt.when is not None:
        raise Wrong("«when» no vale en clear.", "Una regla clear se comprueba siempre o se quita.")
    terms = stmt.terms
    min_required: float | None = None
    time_limit = travel.DEFAULT_TIME
    label = ""
    i = 0
    while i < len(terms):
        term = terms[i]
        i += 1
        if isinstance(term, s.Text):
            if label:
                raise Wrong("«clear» lleva una sola etiqueta.", "Quita uno de los textos.")
            label = term.value
            continue
        if not isinstance(term, s.Name) or term.id not in ("min", "time"):
            raise Wrong(f"«clear» no sabe qué hacer con «{s.show(term)}».", "Campos: min longitud y time segundos, opcionalmente una etiqueta.")
        if i >= len(terms):
            raise Wrong(f"falta el valor de «{term.id}».", "Ejemplo: clear libre = min 0.5 mm time 15 s")
        value_ = value(terms[i], scope)
        i += 1
        if term.id == "min":
            min_required = b.length(value_)
            if min_required < 0:
                raise Wrong(f"la holgura mínima no puede ser negativa ({min_required:g} mm).", "Escribe una holgura mayor o igual que 0, o quita min.")
        else:
            time_limit = _seconds(value_)
    outcome = travel.clear_run(stmt.name, pieces, joints, fits, min_required, time_limit, label, couplings)
    return outcome, _check_for(stmt, stmt.name, "clear", outcome, label)


def _apply_reach(stmt: s.Stmt, states: dict[str, _PieceState], pieces: list[PieceOut], joints: list[JointOut], couplings: list[CouplingOut], scope: Scope) -> tuple[travel.ReachOut, dict[str, Any]]:
    if stmt.when is not None:
        raise Wrong("«when» no vale en reach.", "Una regla reach se comprueba siempre o se quita.")
    terms = stmt.terms
    if not terms:
        raise Wrong("«reach» necesita una cara.", "Ejemplo: reach punta = brazo.pie.end cloud at [80 mm, 0, 0]")
    face_node = terms[0]
    ref = _resolve_ref(face_node, states, scope)
    face = _one_face(ref)
    mode = "box"
    seen_mode = False
    samples = 256
    target: tuple[float, float, float] | None = None
    tolerance = 0.1
    time_limit = travel.DEFAULT_TIME
    label = ""
    i = 1
    while i < len(terms):
        term = terms[i]
        i += 1
        if isinstance(term, s.Text):
            if label:
                raise Wrong("«reach» lleva una sola etiqueta.", "Quita uno de los textos.")
            label = term.value
            continue
        if isinstance(term, s.Name) and term.id in ("box", "cloud"):
            if seen_mode:
                raise Wrong("«reach» elige box o cloud, una sola vez.", "Quita uno de los dos.")
            mode, seen_mode = term.id, True
            continue
        if not isinstance(term, s.Name) or term.id not in ("samples", "at", "tolerance", "time"):
            raise Wrong(f"«reach» no sabe qué hacer con «{s.show(term)}».", "Campos: box|cloud, samples, at [x, y, z], tolerance y time.")
        if i >= len(terms):
            raise Wrong(f"falta el valor de «{term.id}».", "Ejemplo: reach punta = brazo.pie.end cloud samples 200 at [80 mm, 0, 0]")
        value_ = value(b.in_mm(terms[i]) if term.id == "at" else terms[i], scope)
        i += 1
        if term.id == "samples":
            samples = b.count(value_)
            if samples > travel.MAX_CLOUD:
                raise Wrong(f"la nube pasa de {travel.MAX_CLOUD} puntos.", "Pide menos puntos.")
        elif term.id == "at":
            target = b.point(value_)
        elif term.id == "tolerance":
            tolerance = b.length(value_)
            if tolerance < 0:
                raise Wrong(f"la tolerancia no puede ser negativa ({tolerance:g} mm).", "Escribe una tolerancia mayor o igual que 0.")
        else:
            time_limit = _seconds(value_)
    motion = travel.Motion(pieces, joints, couplings)
    outcome = travel.reach_run(stmt.name, states[ref.piece].out, face, ref.step, ref.text, motion, mode, samples, target, tolerance, time_limit, label)
    return outcome, _check_for(stmt, stmt.name, "reach", outcome, label)


def _assembly_checks(rules: list[s.Stmt], scope: Scope, result: AssemblyResult, density: Callable[[str], float] | None) -> None:
    if not rules:
        return
    volume = sum(p.body.volume for p in result.pieces)
    area = sum(float(p.body.shape.area) for p in result.pieces)
    bb = result.body.shape.bounding_box(optimal=False)
    lo, hi = np.array(tuple(bb.min)), np.array(tuple(bb.max))
    facts: dict[str, Any] = {"volume": Q(volume, (3, 0, 0, 0)), "area": Q(area, (2, 0, 0, 0)), "size": {k: Q(float(hi[i] - lo[i]), LENGTH) for i, k in enumerate("xyz")}}
    if density is not None:
        masses, ok = [], True
        for p in result.pieces:
            material = p.settings.get("material")
            if material is None:
                ok = False
                break
            masses.append(p.body.volume * float(density(str(material))) * 1e-6)
        if ok:
            facts["mass"] = Q(sum(masses), MASS)
    if _asks_wall(rules, scope) and (least := [t[0] for p in result.pieces if p.settings.get("supply") != "buy" and (t := wall_of(p.body))]):
        facts["wall"] = Q(round(min(least), 3), LENGTH)
    inner = Scope({**facts, **scope.values})
    for x in rules:
        try:
            ok = value(x.value, inner)
            if not isinstance(ok, bool):
                raise Wrong("«must» lleva una comparación, como mass < 60 g.", "Compara una medida: volume, area, mass o size.x.")
            sides = [value(e, inner) for e in (x.value.a, x.value.b)] if isinstance(x.value, s.Bin) else []
            result.checks.append({"line": x.line, "rule": s.show(x.value), "ok": ok, "value": str(sides[0]) if sides else str(ok), **_off(ok, sides), **({"why": x.label} if x.label else {})})
        except Wrong as w:
            hint = "Para usar mass, pon antes el material en todas las piezas." if "«mass»" in w.message else w.hint or "Se puede medir volume, area, mass, wall, size.x, size.y y size.z."
            raise s.fail([s.Problem(x.line, w.message, hint)], "forge_failed") from None


def _freeze(value_: Any) -> Any:
    """Un valor de medida comparable y estable para la clave de la plantilla."""
    if isinstance(value_, Q):
        return ("Q", round(float(value_.v), 12), value_.d)
    if isinstance(value_, list):
        return tuple(_freeze(x) for x in value_)
    return value_


def _shared_groups(pieces: list[PieceOut]) -> list[list[str]]:
    """Qué piezas comparten la misma forma, en orden de primera aparición."""
    groups: dict[int, list[str]] = {}
    order: list[int] = []
    for p in pieces:
        key = id(p.body.shape)
        if key not in groups:
            groups[key] = []
            order.append(key)
        groups[key].append(p.name)
    return [groups[k] for k in order if len(groups[k]) > 1]


def _check_subassemblies(program: s.Program) -> None:
    """Ningún conjunto se contiene a sí mismo, ni directo ni a través de otro."""
    nodes = {("usuario", name): block for name, block in program.subassemblies.items()}
    nodes |= {("biblioteca", name): block for name, block in program.library.items()}
    state: dict[tuple[str, str], int] = {}

    def key_of(st: s.Stmt) -> tuple[str, str]:
        return ("biblioteca" if st.library else "usuario", st.word)

    def visit(node: tuple[str, str], path: list[tuple[str, str]]) -> None:
        state[node] = 1
        for st in nodes[node].body:
            if st.kind != "use":
                continue
            child = key_of(st)
            if child not in nodes:
                where = "la biblioteca" if st.library else "el conjunto"
                have = program.library if st.library else program.subassemblies
                raise s.fail([s.Problem(st.line, f"no existe {where} «{st.word}».{close(st.word, have)}", f"{'Entradas de la biblioteca' if st.library else 'Conjuntos declarados'}: {', '.join(have) or 'ninguno'}.")], "forge_failed")
            if state.get(child) == 1:
                at = path.index(child) if child in path else 0
                loop = " -> ".join(x[1] for x in [*path[at:], child])
                raise s.fail([s.Problem(st.line, f"el conjunto «{st.word}» se contiene a sí mismo: {loop}.", "Un conjunto no puede usarse dentro de sí mismo, ni directo ni a través de otro.")], "forge_failed")
            if not state.get(child):
                visit(child, [*path, child])
        state[node] = 2

    for node in nodes:
        if not state.get(node):
            visit(node, [node])


def _use_overrides(stmt: s.Stmt, sub_block: s.Block, scope: Scope) -> dict[str, Any]:
    """Las medidas que el uso da al subconjunto: pares «medida valor»."""
    known = {x.name for x in sub_block.body if x.kind == "param"}
    origin = f"la biblioteca «{stmt.word}»" if stmt.library else f"el conjunto «{stmt.word}»"
    example = f"biblioteca.{stmt.word}" if stmt.library else stmt.word
    out: dict[str, Any] = {}
    terms, i = stmt.terms, 0
    while i < len(terms):
        key = terms[i]
        if not isinstance(key, s.Name):
            raise Wrong(f"en el uso de {origin} se escribe «medida valor»: sobra «{s.show(key)}».", f"Ejemplo: use copia = {example} largo 40 mm")
        if key.id not in known:
            raise Wrong(f"{origin[0].upper() + origin[1:]} no tiene la medida «{key.id}».{close(key.id, known)}", f"Medidas: {', '.join(sorted(known)) or 'ninguna'}.")
        if key.id in out:
            raise Wrong(f"en el uso de {origin}, «{key.id}» está dos veces.", "Da cada medida una sola vez.")
        if i + 1 >= len(terms):
            raise Wrong(f"falta el valor de «{key.id}» en el uso de {origin}.", f"Ejemplo: use copia = {example} {key.id} 40 mm")
        out[key.id] = value(terms[i + 1], scope, words=True)
        i += 2
    return out


def _run_assembly_block(program: s.Program, block: s.Block, given: dict[str, Any], inherited_settings: dict[str, str], original: Any, cache: Cache | None, quick: bool,
                        density: Callable[[str], float] | None, depth: int, stack: tuple[str, ...], templates: dict[Any, _BuiltAssembly],
                        bought: Callable[[str], Any] | None = None, shifted: dict[str, np.ndarray] | None = None, overlaps: bool = True, partial: bool = False) -> _BuiltAssembly:
    """Ejecuta un conjunto; si viene de la biblioteca, un fallo dice de qué componente es."""
    try:
        return _run_assembly_block_inner(program, block, given, inherited_settings, original, cache, quick, density, depth, stack, templates, bought, shifted, overlaps, partial and not block.library)
    except A3DError as error:
        if not block.library:
            raise
        prefix = f"En la biblioteca «{block.library}»"
        if error.message.startswith(prefix):
            raise
        raise A3DError(error.code, f"{prefix}: {error.message}", status=error.status, hint=error.hint, details=error.details) from None


def _run_assembly_block_inner(program: s.Program, block: s.Block, given: dict[str, Any], inherited_settings: dict[str, str], original: Any, cache: Cache | None, quick: bool,
                              density: Callable[[str], float] | None, depth: int, stack: tuple[str, ...], templates: dict[Any, _BuiltAssembly],
                              bought: Callable[[str], Any] | None = None, shifted: dict[str, np.ndarray] | None = None, overlaps: bool = True, partial: bool = False) -> _BuiltAssembly:
    """Ejecuta un conjunto en sus propios ejes: piezas, copias, subconjuntos, uniones y encajes.
    Con `partial`, un fallo no tumba el resto: se queda lo que sale y se apunta lo demás."""
    trouble = _Troubles()
    common_stmts = [x for x in block.body if x.kind in ("param", "let", "must", "set")]
    common_engine = Engine(program, original, cache, quick, bought=bought)
    common_engine.assembly = True
    common_engine.out.settings = dict(inherited_settings)
    common_scope = Scope()
    common_engine.block(s.Block("assembly", block.name, block.line, body=common_stmts), common_scope, "", given, 0)
    if common_engine.problems and not partial:
        raise s.fail(common_engine.problems, "forge_failed")
    absent: set[str] = set()
    if common_engine.problems:
        absent = {x.name for x in common_stmts if x.kind in ("param", "let") and x.name not in common_scope.values}
        trouble.fail("las medidas comunes", s.fail(common_engine.problems, "forge_failed"), block.line)
        trouble.lost |= {name: f"la medida «{name}»" for name in absent}
    common_settings = dict(common_engine.out.settings)
    piece_sources: dict[str, _PieceSource] = {}
    use_sources: dict[str, _UseSource] = {}
    notes, skipped, reused = list(common_engine.notes), list(common_engine.out.skipped), common_engine.out.reused
    extra_checks: list[dict[str, Any]] = []
    declarations: list[tuple[int, str, Any]] = [(pb.line, "piece", pb) for pb in block.pieces]
    declarations += [(st.line, "use", st) for st in block.body if st.kind == "use"]
    declarations.sort(key=lambda x: x[0])
    declared = {item.name for _, _, item in declarations}
    routed = {pb.name: uses for pb in block.pieces if (uses := _routed(pb, declared - {pb.name} - set(common_scope.values)))}
    mirrored = {p.name: p.mirror[0] for p in block.pieces if p.mirror}

    def home(name: str) -> str:
        """La pieza de la que sale un espejo, aunque sea espejo de otro."""
        seen = {name}
        while (of := mirrored.get(name)) and of not in seen:
            seen.add(name := of)
        return name

    guided = {*routed, *(name for name in mirrored if home(name) in routed)}  # Lo que cambia de forma si se mueve otra pieza
    if not quick and len(declarations) >= 12 and any(x.kind == "clear" for x in block.body):
        travel.HELPERS.warm()  # Recorrer su movimiento será largo: los ayudantes arrancan mientras se hacen las piezas
    crew = builders.share(program, [x for x in block.pieces if x.name not in routed], common_scope.values, common_settings, cache or CACHE, quick) if original is None else None
    bad: list[A3DError] = []  # Lo que falla en cada pieza se dice junto
    lost: set[str] = set()

    def needs(item: s.Block) -> str | None:
        """Lo que no salió y esta pieza necesita. Un paso suyo que se llame como una pieza perdida no es esa pieza."""
        own = {x.name for x in item.body}
        gone = {k: v for k, v in trouble.lost.items() if k not in own}
        return next(iter(sorted(routed.get(item.name, set()) & gone.keys())), None) or next((m for x in item.body if (m := _missing(x, gone, absent))), None)

    def build(line: int, item: s.Block, anchors: Callable[[Any], Any] | None = None) -> None:
        nonlocal reused, skipped
        earlier = {name: source.out for name, source in piece_sources.items()}
        sub, scope = _build_piece(program, item, common_scope, common_settings, original, cache, quick, density, earlier, bought, anchors)
        if crew is not None and sub.firm and anchors is None:
            crew.made_here(item.name, sub.trail)
        out = PieceOut(item.name, item.label or item.name, sub.body, np.eye(4), dict(sub.out.settings), list(sub.out.params), list(sub.out.steps), list(sub.out.checks),
                       list(dict.fromkeys(sub.notes)), list(sub.out.skipped), sub.out.reused, dict(sub.out.flat),
                       bought=sub.out.bought, mounts=dict(sub.out.mounts), copied=list(sub.out.copied), gears=list(sub.out.gears), rails=dict(sub.rails), strands=dict(sub.out.strands))
        piece_sources[item.name] = _PieceSource(line, out, scope)
        skipped += out.skipped
        reused += out.reused

    def reflect(item: s.Block) -> None:
        """Hace la pieza en espejo de otra ya hecha."""
        try:
            piece_sources[item.name] = _twin_source(item, piece_sources, block, common_scope)
        except Wrong as w:
            error = s.fail([s.Problem(item.line, f"En «{item.label or item.name}»: {w.message}", w.hint)], "forge_failed")
            if not partial:
                raise error from None
            trouble.fail(f"la pieza «{item.name}»", error, item.line, item.name)

    for line, decl_kind, item in declarations:
        if decl_kind == "piece":
            if item.name in routed:
                continue
            if item.mirror is not None:
                if home(item.name) in routed:
                    continue  # Se refleja cuando su original ya tiene su recorrido
                if partial and item.mirror[0] in trouble.lost:
                    trouble.omit(f"la pieza «{item.name}»", item.mirror[0], item.name)
                elif item.mirror[0] in lost:
                    lost.add(item.name)
                else:
                    try:
                        reflect(item)
                    except A3DError as e:
                        bad.append(e)
                        lost.add(item.name)
                continue
            if partial and (cause := needs(item)):
                trouble.omit(f"la pieza «{item.name}»", cause, item.name)
                continue
            if bad and set().union(*(_uses(x) for x in item.body)) & lost:
                lost.add(item.name)
                continue
            if crew is not None:
                crew.wait(item.name)
            try:
                build(line, item)
            except A3DError as e:
                if partial:
                    trouble.fail(f"la pieza «{item.name}»", e, line, item.name)
                    continue
                if e.code != "forge_failed" or len(bad) > 6:
                    if crew is not None:
                        crew.close()
                    raise
                bad.append(e)
                lost.add(item.name)
            continue
        if bad:
            continue
        st: s.Stmt = item
        if partial and (cause := _missing(st, trouble.lost)):
            trouble.omit(f"el subconjunto «{st.name}»", cause, st.name)
            continue
        declared_subs = program.library if st.library else program.subassemblies
        if st.word not in declared_subs:
            where = "en la biblioteca" if st.library else "el conjunto"
            have = f"{'Entradas de la biblioteca' if st.library else 'Conjuntos declarados'}: {', '.join(declared_subs) or 'ninguno'}."
            raise s.fail([s.Problem(line, f"«{st.name}»: no existe {where} «{st.word}».{close(st.word, declared_subs)}", have)], "forge_failed")
        node = f"biblioteca.{st.word}" if st.library else st.word
        if node in stack:
            at = stack.index(node)
            loop = " -> ".join([*stack[at:], node])
            raise s.fail([s.Problem(line, f"el conjunto «{st.word}» se contiene a sí mismo: {loop}.", "Un conjunto no puede usarse dentro de sí mismo, ni directo ni a través de otro.")], "forge_failed")
        if depth + 1 > MAX_SUB_LEVELS:
            raise s.fail([s.Problem(line, f"un conjunto lleva más de {MAX_SUB_LEVELS} niveles de subconjuntos.", "Quita un nivel o declara ese trozo como una pieza.")], "forge_failed")
        try:
            overrides = _use_overrides(st, declared_subs[st.word], common_scope)
        except Wrong as w:
            if partial:
                trouble.fail(f"el subconjunto «{st.name}»", w, line, st.name)
                continue
            raise s.fail([s.Problem(line, f"«{st.name}»: {w.message}", w.hint)], "forge_failed") from None
        key = (node, tuple(sorted((k, _freeze(v)) for k, v in overrides.items())), tuple(sorted(common_settings.items())))
        template = templates.get(key)
        if template is None:
            try:
                template = _run_assembly_block(program, declared_subs[st.word], overrides, common_settings, original, cache, quick, density, depth + 1, (*stack, node), templates, bought, None, overlaps, partial)
            except A3DError as e:
                if not partial:
                    raise
                trouble.fail(f"el subconjunto «{st.name}»", e, line, st.name)
                continue
            templates[key] = template
            reused += template.result.reused
            trouble.failed += [{**x, "what": f"{x['what']} de «{st.word}»"} for x in template.result.failed]
            trouble.omitted += [{**x, "what": f"{x['what']} de «{st.word}»"} for x in template.result.omitted]
        extra_checks += template.result.checks
        use_sources[st.name] = _UseSource(line, st.word, template)

    if crew is not None:
        crew.close()
    if bad:
        raise _fail_together(bad)
    states: dict[str, _PieceState] = {}
    copies_by_source: dict[str, list[list[_PieceState]]] = {}
    used_names: set[str] = set()
    joints: list[JointOut] = []
    fits: list[FitOut] = []
    joint_names: set[str] = set()
    pairs: dict[frozenset[str], str] = {}
    fit_names: set[str] = set()
    groups: dict[str, int] = {}
    couplings: list[CouplingOut] = []
    coupling_names: set[str] = set()
    meshes: list[MeshOut] = []
    places = [x for x in block.body if x.kind in ("place", "mesh")]
    waiting = {pb.name: pb for pb in block.pieces if pb.name in routed}

    def run_route(name: str, trail: tuple[str, ...] = ()) -> None:
        """Hace una pieza que va de unas a otras y la deja en su sitio, que es el que dice su recorrido."""
        pb = waiting[name]
        if name in trail:
            raise s.fail([s.Problem(pb.line, f"el recorrido de «{name}» depende de sí mismo: {' -> '.join([*trail, name])}.", "Da con puntos el extremo de una de ellas.")], "forge_failed")
        for other in sorted({home(x) for x in routed[name]} & set(waiting)):
            try_route(other, (*trail, name))
        if name not in waiting:
            return  # Dependía de sí misma: ya se contó
        drop_twins()
        if none := sorted({home(x) for x in routed[name]} - {x.name for x in places} - set(copies_by_source) - trouble.lost.keys()):
            unplaced = s.fail([s.Problem(pb.line, f"a la pieza «{none[0]}» le falta su place, y por ella pasa el recorrido de «{name}».", "Cada pieza se coloca una vez con place, respecto de otra o en at [x, y, z].")], "forge_failed")
            if not partial:
                raise unplaced
            trouble.fail(f"la pieza «{none[0]}»", unplaced, pb.line, none[0])
            drop_twins()
        if partial and (cause := needs(pb)):
            trouble.omit(f"la pieza «{name}»", cause, name)
            del waiting[name]
            return
        if late := sorted(x for x in routed[name] if x not in copies_by_source):
            raise s.fail([s.Problem(pb.line, f"el recorrido de «{name}» pasa por «{late[0]}», que aún no está colocada.", f"Pon su place antes de colocar algo sobre «{name}».")], "forge_failed")
        build(pb.line, pb, bound(_anchor, states=states, scope=common_scope, declared=declared, shifted=shifted or {}, mine=name))
        del waiting[name]
        out = piece_sources[name].out
        states[name] = _PieceState(replace(out, matrix=np.eye(4)), piece_sources[name].scope, True, None)
        copies_by_source[name] = [[states[name]]]
        used_names.add(name)
        for twin in block.pieces:
            if twin.mirror is not None and home(twin.name) == name and twin.mirror[0] in piece_sources:
                reflect(twin)
        _place_twins(block, piece_sources, states, common_scope, copies_by_source, used_names, groups)

    def try_route(name: str, trail: tuple[str, ...] = ()) -> None:
        """Lo mismo; con `partial`, si falla se apunta y se sigue."""
        try:
            run_route(name, trail)
        except A3DError as e:
            if not partial:
                raise
            trouble.fail(f"la pieza «{name}»", e, waiting.pop(name).line, name)


    def drop_twins() -> None:
        """Sin la original no hay espejo."""
        for name, of in mirrored.items():
            if of in trouble.lost and name not in trouble.lost and not copies_by_source.get(of) and not copies_by_source.get(name):
                trouble.omit(f"la pieza «{name}»", of, name)

    for st in places:
        if st.name in routed:
            placed = s.fail([s.Problem(st.line, f"«{st.name}» no lleva place: su recorrido ya dice dónde va.", "Quita esa línea, o da su recorrido con puntos.")], "forge_failed")
            if not partial:
                raise placed
            trouble.fail(f"la pieza «{st.name}»", placed, st.line)  # Sobra la línea; la pieza sale igual
            continue
        for name in sorted({home(x) for x in s.names(st.terms)} & set(waiting)):
            if name in waiting:
                try_route(name)
        if st.kind == "place" and st.name in mirrored:
            placed = s.fail([s.Problem(st.line, f"«{st.name}»: es un espejo y no lleva place.", f"Quita esa línea: su sitio sale del de «{mirrored[st.name]}».")], "forge_failed")
            if not partial:
                raise placed
            trouble.fail(f"la pieza «{st.name}»", placed, st.line)
            continue
        if partial:
            drop_twins()
            goes = next(iter(sorted(_uses(replace(st, terms=st.terms[1:2])))), st.name) if st.kind == "mesh" else st.name
            told = f"la pieza «{goes}»" if goes in piece_sources else f"el subconjunto «{goes}»" if goes in use_sources else f"«{goes}»"
            alias = next((y.id for x, y in zip(st.terms, st.terms[1:], strict=False) if x == s.Name("as") and isinstance(y, s.Name)), goes) if st.kind == "place" else goes
            if goes in trouble.lost and goes not in copies_by_source:
                trouble.lost.setdefault(alias, trouble.lost[goes])
                continue  # Ya se contó por qué no está
            if cause := _missing(st, {k: v for k, v in trouble.lost.items() if k != goes}):
                trouble.omit(told if alias == goes else f"la copia «{alias}»", cause, alias)
                continue
            before = len(states), len(copies_by_source.get(goes, [])), [len(x) for x in (joints, fits, couplings, meshes)]
        try:
            if st.kind == "mesh":
                _apply_mesh(st, states, common_scope, piece_sources, use_sources, declared, copies_by_source, used_names, meshes)
            else:
                _apply_place(st, states, common_scope, piece_sources, use_sources, declared, copies_by_source, used_names, joints, fits, joint_names, fit_names, pairs, groups,
                             couplings, coupling_names, meshes)
            _place_twins(block, piece_sources, states, common_scope, copies_by_source, used_names, groups)
        except Wrong as w:
            if partial:  # Se deja como estaba antes de esta línea
                while len(states) > before[0]:
                    states.popitem()
                del copies_by_source.get(goes, [])[before[1]:]
                for x, n in zip((joints, fits, couplings, meshes), before[2], strict=True):
                    del x[n:]
                joint_names, fit_names, coupling_names = {x.name for x in joints}, {x.name for x in fits}, {x.name for x in couplings}
                pairs = {frozenset((x.parent, x.child)): x.name for x in joints}
                trouble.fail(told if alias == goes else f"la copia «{alias}»", w, st.line, alias)
                continue
            raise s.fail([s.Problem(st.line, f"«{st.name}»: {w.message}", w.hint)], "forge_failed") from None
    for name in list(waiting):
        if name in waiting:
            try:
                try_route(name)
            except A3DError as e:
                if e.code != "forge_failed":
                    raise
                bad.append(e)
                waiting = {k: v for k, v in waiting.items() if k != name and not routed[k] & {name}}
    if bad:
        raise _fail_together(bad)
    copies_by_source = {k: v for k, v in copies_by_source.items() if v}
    drop_twins()
    tried = {x.name for x in places if x.kind == "place"} | trouble.lost.keys()
    for name, line_, said, hint in [*((k, v.line, f"a la pieza «{k}» le falta su place.", "Cada pieza se coloca una vez con place, respecto de otra o en at [x, y, z].") for k, v in piece_sources.items()),
                                    *((k, v.line, f"al conjunto «{k}» le falta su place.", "Cada copia se coloca con place, respecto de otra o en at [x, y, z].") for k, v in use_sources.items())]:
        if name in copies_by_source or (partial and name in tried):
            continue
        if name in mirrored:
            if mirrored[name] not in copies_by_source:
                continue  # Lo dice su original
            said, hint = f"«{name}» es un espejo de «{mirrored[name]}», que solo tiene copias con otro nombre.", "Coloca la original una vez sin «as»."
        absent_place = s.fail([s.Problem(line_, said, hint)], "forge_failed")
        if not partial:
            raise absent_place
        trouble.fail(f"la pieza «{name}»" if name in piece_sources else f"el subconjunto «{name}»", absent_place, line_, name)
    if partial:
        drop_twins()
        for name, source in use_sources.items():
            for group in copies_by_source.get(name, []):  # Lo que le falta a un subconjunto le falta a cada copia suya
                if group:
                    prefix = group[0].out.name[: -len(source.template.pieces[0].out.name)]
                    trouble.lost |= {prefix + k: v for k, v in source.template.result.lost.items()}
        if not copies_by_source:
            none = s.fail([s.Problem(x["line"], x["error"], x.get("hint")) for x in trouble.failed], "forge_failed")
            none.details = {**(none.details or {}), **({"known": trouble.known} if trouble.known else {})}
            raise none
    ordered = [state for _, what, item in declarations for group in copies_by_source.get(item.name, []) for state in group]
    pieces = [state.out for state in ordered]
    notes += _unmatched_patterns(piece_sources, copies_by_source)
    clashes: list[dict[str, Any]] = []
    groups_of = [{state.out.name for state in group} for name, source in use_sources.items() if not source.template.result.clashes for group in copies_by_source.get(name, [])]
    crossed: list[str] = []
    try:
        if not overlaps:
            pass
        elif shifted and routed:  # Una pieza que va de unas a otras se mira contra lo que hay donde está de verdad
            there = [replace(p, matrix=shifted[p.name] @ p.matrix) if p.name in shifted else p for p in pieces]
            notes += _check_overlaps([p for p in pieces if p.name not in guided], groups_of, clashes if partial else None)
            across: list[dict[str, Any]] = []  # Lo que se movió a mano ya está movido: se avisa, no se rechaza
            notes += _check_overlaps(there, groups_of, across, guided)
            crossed += [f"Con lo que se movió a mano, {x['error']}" for x in across]
        else:
            notes += _check_overlaps(pieces, groups_of, clashes if partial else None)
    except Wrong as w:
        raise s.fail([s.Problem(block.line, w.message, w.hint)], "forge_failed") from None
    wrong: list[s.Problem] = []
    for st in block.body:
        if st.kind not in ("joint", "fit"):
            continue
        if partial and (cause := _missing(st, trouble.lost)):
            trouble.omit(_called(st.kind, st.name), cause, st.name)
            continue
        try:
            for one in _per_copy(st, groups, (1, 2) if st.kind == "joint" else (0, 2)):
                if st.kind == "joint":
                    joints.append(_apply_joint(one, states, common_scope, joint_names, pairs))
                else:
                    fits.append(_apply_fit(one, states, common_scope, fit_names))
        except Wrong as w:
            if partial:
                trouble.fail(_called(st.kind, st.name), w, st.line, st.name)
                continue
            wrong.append(s.Problem(st.line, f"«{st.name}»: {w.message}", w.hint))
            lost.add(st.name)
    joints_by_name = {j.name: j for j in joints}
    for st in block.body:
        if st.kind not in ("couple", "coupling") or (lost and _uses(st) & lost):
            continue
        if partial and (cause := _missing(st, trouble.lost)):
            trouble.omit(_called(st.kind, st.name), cause, st.name)
            continue
        try:
            couplings.append(_apply_coupling(st, states, common_scope, joints_by_name, coupling_names))
        except Wrong as w:
            if partial:
                trouble.fail(_called(st.kind, st.name), w, st.line, st.name)
                continue
            wrong.append(s.Problem(st.line, f"«{st.name}»: {w.message}", w.hint))
    if wrong:
        raise s.fail(wrong, "forge_failed")
    try:
        _check_couplings(couplings, joints_by_name)
    except Wrong as w:
        if not partial:
            raise s.fail([s.Problem(block.line, w.message, w.hint)], "forge_failed") from None
        trouble.fail("los acoples", w, block.line, *(c.name for c in couplings))
        couplings = []
    clears: list[travel.ClearOut] = []
    reaches: list[travel.ReachOut] = []
    late_checks: list[dict[str, Any]] = []
    for st in block.body:
        if st.kind not in ("clear", "reach"):
            continue
        if quick:  # Al arrastrar una medida no hay segundos para recorrer el movimiento: se hace al soltarla
            skipped.append(f"{st.kind} {st.name}")
            continue
        if trouble.failed:  # Recorrer un movimiento al que le faltan piezas no dice nada
            trouble.omit(f"la regla {st.kind} «{st.name}»", "", blame=WHOLE)
            continue
        if block.reusable:
            raise s.fail([s.Problem(st.line, f"«{st.kind}» no vale dentro del subconjunto «{block.name}»: sus copias cambian los nombres de las piezas.", "Escribe la regla en el conjunto principal, con las piezas ya colocadas.")], "forge_failed")
        try:
            if st.kind == "clear":
                outcome, check = _apply_clear(st, pieces, joints, fits, couplings, common_scope)
                clears.append(outcome)
            else:
                outcome, check = _apply_reach(st, states, pieces, joints, couplings, common_scope)
                reaches.append(outcome)
            late_checks.append(check)
        except Wrong as w:
            if partial:
                trouble.fail(f"la regla {st.kind} «{st.name}»", w, st.line)
                continue
            raise s.fail([s.Problem(st.line, f"«{st.name}»: {w.message}", w.hint)], "forge_failed") from None
    for p in pieces:
        notes += p.notes
    notes += crossed
    shared = _shared_groups(pieces)
    result = AssemblyResult(block.label or block.name if block.reusable else block.name, pieces, joints, fits, list(common_engine.out.params), list(extra_checks), dict(common_settings),
                            list(dict.fromkeys(notes)), list(dict.fromkeys(skipped)), reused, _combined_body(pieces), shared, couplings, meshes, clears, reaches, [x.name for x in block.pieces if x.name in guided], crossed)
    result.failed, result.omitted, result.clashes, result.lost, result.known = trouble.failed, trouble.omitted, clashes, trouble.lost, trouble.known
    rules = [x for x in common_stmts if x.kind == "must"]
    if trouble.failed:  # Su masa y su tamaño no serían los del conjunto entero
        for x in [x for x in rules if _missing(x, trouble.lost) or s.names(x.value) & {"mass", "volume", "area", "size", "wall"}]:
            rules.remove(x)
            trouble.omit(f"la regla must de la línea {x.line}", "", blame=WHOLE)
    _assembly_checks(rules, common_scope, result, density)
    result.checks.extend(late_checks)
    return _BuiltAssembly(result, ordered)


def make_assembly(source: str, params: dict[str, Any] | None = None, original: Any = None, density: Callable[[str], float] | None = None, cache: Cache | None = None, quick: bool = False,
                  bought: Callable[[str], Any] | None = None, travels: bool = True, shifted: dict[str, np.ndarray] | None = None,
                  overlaps: bool = True, partial: bool = False) -> AssemblyResult:
    """Texto de un bloque `assembly` → piezas colocadas, uniones y encajes como datos simples. Sin `travels`, las reglas clear y reach se saltan; sin `overlaps`, no se mira si dos piezas se cortan.
    Con `partial`, lo que falla no tumba lo demás: sale lo que sale y el resto va en `failed`, `omitted` y `clashes`. Si no sale ninguna pieza, es un error.
    `bought` busca la forma de cada pieza comprada por su identificador: recibe el nombre y devuelve un Shape."""
    from . import ops  # noqa: F401  Al cargarse, las operaciones se registran solas

    program = replace(s.parse(source), library={})  # El árbol leído se guarda y se comparte: no se toca
    block = program.assembly
    if block is None:
        raise A3DError("not_assembly", "ese diseño es una pieza, no un conjunto.", status=422, hint="Para una pieza usa engine.make.")
    from . import library

    library.attach(program)
    _check_subassemblies(program)
    common_stmts = [x for x in block.body if x.kind in ("param", "let", "must", "set")]
    known = {x.name for x in common_stmts if x.kind == "param"}
    if extra := set(params or {}) - known:
        raise A3DError("param_unknown", f"El diseño no tiene la medida {', '.join(sorted(extra))}.", status=422, hint=f"Tiene: {', '.join(sorted(known)) or 'ninguna'}.")
    late = [x for x in block.body if x.kind in ("clear", "reach")] if not travels else []
    if late:
        block = replace(block, body=[x for x in block.body if x not in late])
        program = replace(program, part=block, assembly=block)
    built = _run_assembly_block(program, block, params or {}, {}, original, cache, quick, density, 0, (), {}, bought, shifted, overlaps, partial)
    built.result.skipped += [f"{x.kind} {x.name}" for x in late]
    # Un componente de la biblioteca de una sola pieza (un soporte) se puede usar solo, como dice su ficha.
    if len(built.result.pieces) < 2 and not built.result.lost and not any(x.kind == "use" and x.library for x in block.body):
        raise s.fail([s.Problem(block.line, "un assembly lleva al menos dos piezas.", "Declara cada pieza con piece nombre \"Etiqueta\" { … } o usa un subconjunto con piezas.")], "forge_failed")
    return built.result


def make(source: str, params: dict[str, Any] | None = None, original: Any = None, density: Callable[[str], float] | None = None, cache: Cache | None = None, quick: bool = False,
         bought: Callable[[str], Any] | None = None, travels: bool = True, shifted: dict[str, np.ndarray] | None = None,
         overlaps: bool = True, partial: bool = False) -> Result | AssemblyResult:
    """Texto → pieza (o conjunto, con make_assembly; `partial` solo cuenta ahí). `density` da los kg/m³ de un material, para los `must` de masa.
    `original` es la forma de un STEP para `import original`; `bought` da la forma de cada pieza comprada por su identificador."""
    from . import ops  # noqa: F401  Al cargarse, las operaciones se registran solas

    program = s.parse(source)
    if program.assembly is not None:
        return make_assembly(source, params, original, density, cache, quick, bought, travels, shifted, overlaps, partial)
    e = Engine(program, original, cache, quick, bought=bought)
    material = next((x for x in program.part.body if x.kind == "set" and x.word == "material"), None)
    if material is not None and density is not None:
        e.out.settings["density"] = str(density(str(getattr(material.value, "id", getattr(material.value, "value", "")))))
    out = e.run(params)
    out.settings.pop("density", None)
    return out


__all__ = ["AssemblyResult", "CouplingOut", "Drawn", "Engine", "FitOut", "GearOut", "JointOut", "MeshOut", "PieceOut", "Result", "Shape", "make", "make_assembly",
           "travel"]
