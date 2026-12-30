"""Esculpir: masas que se funden (`blob`, `carve`), retoques locales y texturas. El resultado es una pieza de malla.

Un paso de esculpido no triangula nada: añade un nodo al barro (`Body.clay`). La malla se saca una sola vez, al llegar el primer paso exacto
(`hole`, `cut`, `add`, `keep`) o al acabar el diseño. Por eso se esculpe primero y lo exacto va después.
"""

from __future__ import annotations

import hashlib
import math
import threading
import time
from collections import OrderedDict
from typing import Any

import numpy as np

from ...retouch import solid
from .. import builders
from ..body import Body
from ..clay import field as f
from ..clay import meshbody, surfacing
from ..engine import Engine
from ..evaluate import Wrong
from ..registry import MASSES, PLACE, SHAPES, Entry, Field, mass, sculpt

MAX_NODES, MAX_SMOOTH, MAX_COPIES = 200, 4, 60
FINEST, COARSEST = 0.15, 5.0

SOFT = Field("soft", "length", "Radio del empalme con lo que ya hay. 0 deja la arista viva", default=0.0)
MIRROR = Field("mirror", "word", "Repite también al otro lado del plano x = 0, y = 0 o z = 0", words=("x", "y", "z"))
DETAIL = Field("detail", "size", "Lado de la celda de la malla, en mm. Solo en el primer `blob`; sin él sale del tamaño")
SKIN = (Field("side", "direction", "En vez de `at`: desde qué lado se mira la pieza. El punto cae sobre la piel y la sigue si cambia de medidas"),
        Field("along", "shares", "Con `side`: a qué parte del largo, de 0 a 1, o varias. Sin él, 0.5"),
        Field("axis", "word", "Con `side`: hacia dónde se mide el largo. Sin él, z", words=("x", "y", "z")),
        Field("shift", "length", "Con `side`: cuánto se aparta del centro, a la derecha de quien mira", default=0.0))
WHERE = (Field("at", "place", "Punto [x, y, z] donde actúa, o varios: uno por copia"), Field("path", "path", "Recorrido [x, y, z] a lo largo del que actúa"),
         Field("r", "size", "Radio de la zona", True), *SKIN, MIRROR)
BASE = "cuerpo = blob sphere 40 mm at [0, 0, 20] mm\n"


# --- Las masas --------------------------------------------------------------------------------------


@mass("ellipsoid", "Elipsoide, con el centro en su sitio", [Field("size", "sizes3", "Sus tres diámetros [x, y, z]", True, bare=True)], "cuerpo = blob ellipsoid [30, 40, 50] mm at [0, 0, 25] mm")
def ellipsoid(a: Any, at: Any) -> f.Mass:
    return f.Egg(at, tuple(x / 2 for x in a.size))


@mass("cushion", "Caja con todas las aristas redondeadas, con el centro en su sitio", [Field("size", "sizes3", "[x, y, z]", True, bare=True), Field("r", "size", "Radio de las aristas. Sin él, un cuarto del lado menor")],
      "cuerpo = blob cushion [40, 24, 14] mm r 6 mm at [0, 0, 7] mm")
def cushion(a: Any, at: Any) -> f.Mass:
    x, y, z = a.size
    r = a.r or min(a.size) / 4
    if 2 * r > min(a.size) + 1e-9:
        raise Wrong(f"el radio {r:g} mm no cabe: el lado menor mide {min(a.size):g} mm.")
    return f.Slab(at, (x / 2, y / 2), (-z / 2, z / 2), r=r)


@mass("limb", "Recorrido de grosor variable (una cápsula, con dos puntos): cuello, cola, pata, mango", [
    Field("points", "path", "Por dónde pasa [x, y, z], contados desde `at`", True, bare=True),
    Field("d", "widths", "Diámetro: uno, dos (del principio al final) o uno por punto", True), Field("straight", "flag", "Tramos rectos en vez de curva suave")],
    "cuello = blob limb [[0, 0, 0], [0, -4, 20], [0, -10, 34]] mm d [18, 12] mm")
def limb(a: Any, at: Any) -> f.Mass:
    points = np.array(a.points, float)
    steps = np.linalg.norm(np.diff(points, axis=0), axis=1)
    if steps.min() < 1e-6:
        raise Wrong("hay dos puntos seguidos en el mismo sitio.")
    along = np.concatenate([[0], np.cumsum(steps)]) / steps.sum()
    if len(a.d) == 2:
        widths = a.d[0] + (a.d[1] - a.d[0]) * along
    elif len(a.d) in (1, len(points)):
        widths = np.broadcast_to(a.d, len(points)).astype(float)
    else:
        raise Wrong(f"«d» da {len(a.d)} diámetros y el recorrido tiene {len(points)} puntos.", "Da uno, dos (principio y final) o uno por punto.")
    if not a.straight:
        points, widths = f.spline(points, widths, 1.6)
        widths = np.maximum(widths, 0.05)
    return f.Limb(at, tuple(map(tuple, points.round(6).tolist())), tuple((widths / 2).round(6).tolist()))



def _shape_mass(entry: Entry, a: Any, at: Any) -> f.Mass:
    """Cualquier forma de `add` sirve de masa. Las simples tienen su distancia exacta; las demás salen de su malla."""
    name = entry.name
    if name == "sphere":
        return f.Ball(at, a.d / 2)
    if name == "ovals":
        return f.Tower(at, a.of)
    high = a.size[2] if name == "box" else getattr(a, "h", None)
    if (name == "box" or entry.get("h") is not None) and high is None:
        raise Wrong("falta `h`, el alto.", f"Ejemplo: blob {name} … h 20 mm")
    if name == "box":
        if a.r and 2 * a.r > min(a.size[:2]) + 1e-9:
            raise Wrong(f"el radio {a.r:g} mm no cabe: el lado menor mide {min(a.size[:2]):g} mm.")
        return f.Slab(at, (a.size[0] / 2, a.size[1] / 2), (0.0, high), edge=a.r or 0.0)
    if name == "cylinder":
        return f.Post(at, a.d / 2, a.d / 2, (0.0, high))
    if name == "cone":
        if a.d2 < 0:
            raise Wrong("`d2` no puede ser negativo.")
        return f.Post(at, a.d / 2, a.d2 / 2, (0.0, high))
    drawn = entry.run(a, high, 1)
    if not solid._ok(drawn.shape):
        raise Wrong("esa forma no da un sólido sano.", "Revisa las medidas y el orden de los puntos.")
    ball = drawn.shape.bounding_box(optimal=False)
    size = max(tuple(ball.max - ball.min))
    points, triangles = drawn.shape.tessellate(max(min(size * 2e-3, 0.1), 0.005), 0.2)
    v = np.array([(p.X, p.Y, p.Z) for p in points], float)
    _, first, back = np.unique(v.round(5), axis=0, return_index=True, return_inverse=True)
    t = back.reshape(-1)[np.array(triangles, np.int64)]
    t = t[(t[:, 0] != t[:, 1]) & (t[:, 1] != t[:, 2]) & (t[:, 0] != t[:, 2])]
    out = f.meshed(v[first], t, at)
    if f.MESHES[out.key].solid.is_empty():
        raise Wrong("esa forma no da una malla cerrada con la que esculpir.")
    return out


def entry_for(word: str) -> Entry | None:
    return MASSES.get(word) or SHAPES.get(word)


# --- Ayudas -----------------------------------------------------------------------------------------


def _start(e: Engine, what: str) -> f.Clay:
    if e.body.shape is not None:
        raise Wrong(f"«{what}» va antes que lo exacto: esta pieza ya tiene sus superficies.",
                    "Primero se esculpe y después add, cut, keep y hole. Para fundir una forma exacta, úsala de masa: blob cylinder …")
    if e.body.clay is None:
        raise Wrong(f"«{what}» necesita algo que esculpir y aún no hay nada.", "Empieza con blob.")
    return e.body.clay


def _keep(e: Engine, clay: f.Clay, node: f.Node, detail: float | None = None) -> None:
    if len(clay.nodes) >= MAX_NODES:
        raise Wrong(f"son más de {MAX_NODES} masas y retoques.")
    e.body = Body(None, clay=f.Clay((*clay.nodes, node), detail if detail is not None else clay.detail))


def _mirrored(e: Engine, axis: str | None) -> list[np.ndarray]:
    """La identidad y, con `mirror`, la reflexión en el plano del bloque."""
    out = [np.eye(4)]
    if axis:
        flip = np.eye(4)
        flip[("x", "y", "z").index(axis), ("x", "y", "z").index(axis)] = -1
        out.append(e.local @ flip @ np.linalg.inv(e.local))
    return out


def _turned(n: np.ndarray, turn: float) -> np.ndarray:
    """Lleva el eje Z a `n` por el camino más corto, tras girar `turn` sobre él."""
    z = np.array([0.0, 0, 1])
    v, c = np.cross(z, n), float(n[2])
    if np.linalg.norm(v) < 1e-9:
        r = np.diag([1.0, 1.0, 1.0] if c > 0 else [1.0, -1.0, -1.0])
    else:
        k = np.array([[0, -v[2], v[1]], [v[2], 0, -v[0]], [-v[1], v[0], 0]])
        r = np.eye(3) + k + k @ k / (1 + c)
    a = math.radians(turn)
    return r @ np.array([[math.cos(a), -math.sin(a), 0], [math.sin(a), math.cos(a), 0], [0, 0, 1]])


def _inside(e: Engine, clay: f.Clay, p: np.ndarray) -> np.ndarray:
    return clay.value(p @ e.local[:3, :3].T + e.local[:3, 3], 1e9) < 0


def _on_skin(e: Engine, clay: f.Clay, a: Any) -> list[tuple[np.ndarray, np.ndarray]]:
    """Los puntos de la piel que dicen `side`, `along`, `axis` y `shift`, con su normal, en los ejes del bloque.

    Se mira la pieza desde `side`, a la altura del centro de su sección en esa parte del largo: el primer sitio donde se la toca."""
    look = np.array(a.side, float)
    look /= np.linalg.norm(look)
    k = "xyz".index(a.axis or "z")
    if abs(look[k]) > 0.95:
        raise Wrong(f"se mira la pieza a lo largo de {'xyz'[k]}, que es donde se mide el largo.", f"Di otro largo con `axis {'xyz'[(k + 2) % 3]}`, o mira desde otro lado.")
    look[k] = 0.0
    look /= np.linalg.norm(look)
    up = np.eye(3)[k]
    right = np.cross(up, look)  # A la derecha de quien mira hacia la pieza con el largo hacia arriba
    lo, hi = clay.bounds()
    back = np.linalg.inv(e.local)
    ends = np.array([back[:3, :3] @ (x, y, z) + back[:3, 3] for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2])])
    lo, hi = ends.min(axis=0), ends.max(axis=0)
    others = [i for i in range(3) if i != k]

    def slice_(at: float, n: int) -> np.ndarray:
        u, v = np.meshgrid(*[np.linspace(lo[i], hi[i], n + 2)[1:-1] for i in others], indexing="ij")
        p = np.empty((u.size, 3))
        p[:, k], p[:, others[0]], p[:, others[1]] = at, u.ravel(), v.ravel()
        return p[_inside(e, clay, p)]

    levels = np.linspace(lo[k], hi[k], 41)
    fine, full = 0, []
    for fine in (17, 47):  # Primero a lo grueso: casi siempre basta
        full = [i for i, z in enumerate(levels) if len(slice_(float(z), fine))]
        if full:
            break
    if not full:
        raise Wrong("la pieza es demasiado fina para buscar un punto en su piel.", "Di el punto con `at`.")

    def end(inner: float, outer: float) -> float:
        for _ in range(9):
            middle = (inner + outer) / 2
            inner, outer = (middle, outer) if len(slice_(middle, max(fine, 25))) else (inner, middle)
        return inner

    low = end(float(levels[full[0]]), float(levels[max(full[0] - 1, 0)]))
    high = end(float(levels[full[-1]]), float(levels[min(full[-1] + 1, 40)]))
    out = []
    for share in a.along or (0.5,):
        section = slice_(low + (high - low) * min(max(share, 0.004), 0.996), 41)
        if not len(section):
            raise Wrong(f"a {_mm(share)} del largo la pieza no tiene material.", "Usa otra parte del largo.")
        far = float(np.linalg.norm(hi - lo))
        start = section.mean(axis=0) + right * a.shift
        t = np.linspace(far, -far, 401)
        ray = _inside(e, clay, start + look * t[:, None])
        if not ray.any():
            raise Wrong(f"mirando desde ahí, a {_mm(a.shift)} mm del centro no se toca la pieza.", "Baja `shift`.")
        i = int(np.argmax(ray))
        outside, inside = float(t[max(i - 1, 0)]), float(t[i])
        for _ in range(24):
            middle = (outside + inside) / 2
            if _inside(e, clay, (start + look * middle)[None])[0]:
                inside = middle
            else:
                outside = middle
        spot = start + look * inside
        _, g = clay.gradient((e.local[:3, :3] @ spot + e.local[:3, 3])[None], 0.05, 1e9)
        normal = e.local[:3, :3].T @ g[0]
        out.append((spot, normal / max(float(np.linalg.norm(normal)), 1e-9)))
    return out


def _by_side(a: Any) -> bool:
    if a.side is None:
        if a.along is not None or a.axis is not None or a.shift:
            raise Wrong("`along`, `axis` y `shift` van con `side`, que dice desde qué lado se mira.", "Ejemplo: side -y along 0.7")
        return False
    if a.at is not None or getattr(a, "path", None) is not None:
        raise Wrong("el sitio se dice con `at`, con `path` o con `side`, uno de los tres.")
    return True


def _places(e: Engine, a: Any) -> list[np.ndarray]:
    if a.on is not None:
        raise Wrong("una masa no se apoya en caras.", "Ponla con `at` y, si hace falta, `dir`.")
    if _by_side(a):
        out = []
        for spot, normal in _on_skin(e, _start(e, "side"), a):
            n = normal if a.dir is None else np.array(a.dir, float) / np.linalg.norm(a.dir)
            m = np.eye(4)
            m[:3, :3], m[:3, 3] = _turned(n, a.turn), spot + n * a.lift
            out.append(e.local @ m)
        return out
    n = np.array(a.dir or (0, 0, 1), float)
    n /= np.linalg.norm(n)
    out = []
    for q in a.at or ((0.0, 0.0, 0.0),):
        m = np.eye(4)
        m[:3, :3] = _turned(n, a.turn)
        m[:3, 3] = np.array((*q, 0.0)[:3], float) + n * a.lift
        out.append(e.local @ m)
    if len(out) > MAX_COPIES:
        raise Wrong(f"son {len(out)} copias: el máximo es {MAX_COPIES}.")
    return out


def _grid(mass_: f.Mass, n: int = 17) -> np.ndarray:
    lo, hi = mass_.bounds()
    return np.stack(np.meshgrid(*[np.linspace(lo[i], hi[i], n + 2)[1:-1] for i in range(3)], indexing="ij"), -1).reshape(-1, 3)


def _mm(v: float) -> str:
    return f"{v:.4g}".replace(".", ",")


# --- Masas en el diseño -----------------------------------------------------------------------------


def _blend(e: Engine, step: str, a: Any, entry: Entry, carve: bool) -> str:
    word = "carve" if carve else "blob"
    if carve or e.body.clay is not None or e.body.shape is not None:
        clay = _start(e, word)
    else:
        clay = f.Clay(())
    if a.detail is not None:
        if clay.nodes:
            raise Wrong("`detail` es de toda la forma y va solo en el primer `blob`.")
        if not FINEST <= a.detail <= COARSEST:
            raise Wrong(f"`detail` va de {FINEST:g} a {COARSEST:g} mm.")
    if a.soft < 0:
        raise Wrong("`soft` no puede ser negativo.")
    builder = MASSES[entry.name].run if entry.name in MASSES else None
    places = _places(e, a)
    mirrors = _mirrored(e, a.mirror)
    detail = a.detail if a.detail is not None else clay.detail
    said, copies = "", 0
    for place in places:
        both = []
        for flip in mirrors:
            at = f.flat(flip @ place)
            both.append(builder(a, at) if builder else _shape_mass(entry, a, at))
        thin = both[0].thin
        if a.soft > thin:
            raise Wrong(f"`soft` {_mm(a.soft)} mm es mayor que la masa, que mide {_mm(thin)} mm: la borraría.", "Usa un `soft` menor que su medida más estrecha.")
        if detail and thin < 2 * detail:
            raise Wrong(f"la masa mide {_mm(thin)} mm y con detail {_mm(detail)} mm no se vería.", f"Usa un detail de {_mm(thin / 3)} mm o una masa mayor.")
        if clay.nodes:
            touched = False
            for m in both:
                p = _grid(m)
                inside = m.distance(p, 1e9) < 0
                if inside.any():
                    old = clay.value(p[inside])
                    touched |= bool((old < 0).any() if carve else (old > 0).any())
            if not touched:
                raise Wrong("no cambia nada: " + ("ahí no hay material que quitar." if carve else "la masa queda entera dentro de lo que ya hay."), "Revisa `at` y su tamaño.")
        node = f.Blend(step, ripple=0.0, masses=tuple(both), k=float(a.soft), carve=carve)
        _keep(e, clay, node, a.detail)
        clay, copies = e.body.clay, copies + len(both)
    said = f"{'Quita' if carve else 'Funde'}: {NAMES.get(entry.name, entry.name)}"
    return said + (f" ({copies} veces)" if copies > 1 else "") + (f", empalme de {_mm(a.soft)} mm" if a.soft else "")


NAMES = {"sphere": "bola", "ellipsoid": "elipsoide", "cushion": "caja redondeada", "limb": "recorrido", "box": "caja", "cylinder": "cilindro", "cone": "cono", "revolve": "torneado", "profile": "contorno", "ovals": "forma por óvalos"}
BODY = [*PLACE, *SKIN, SOFT, MIRROR, DETAIL]


@sculpt("blob", "Funde una masa: una bola, un elipsoide, un recorrido o cualquier forma de `add`", BODY,
        BASE + "cabeza = blob sphere 24 mm at [0, -8, 44] mm soft 6 mm")
def blob(e: Engine, step: str, a: Any, entry: Entry) -> str:
    return _blend(e, step, a, entry, False)


@sculpt("carve", "Quita una masa, con el borde redondeado si lleva `soft`", BODY, BASE + "cuenca = carve sphere 14 mm at [0, -20, 26] mm soft 3 mm")
def carve(e: Engine, step: str, a: Any, entry: Entry) -> str:
    return _blend(e, step, a, entry, True)


# --- Retoques ---------------------------------------------------------------------------------------


def _zones(e: Engine, a: Any, what: str, surface: bool = True) -> tuple[f.Clay, list[f.Zone], list[np.ndarray]]:
    """Las zonas del retoque, con su reflejo, y la matriz de cada una. Se niega lo que no toca la superficie."""
    clay = _start(e, what)
    if _by_side(a):
        a.at = tuple(tuple(float(x) for x in spot.round(4)) for spot, _ in _on_skin(e, clay, a))
    if (a.at is None) == (a.path is None):
        raise Wrong("lleva `at` (un punto, o varios), `path` (un recorrido) o `side` (un punto de la piel), uno de los tres.")
    if a.path is not None:
        pts = np.array(a.path, float)
        if len(pts) > 2:
            pts, _ = f.spline(pts, None, a.r / 2)
        paths = [pts]
    else:
        if any(len(q) != 3 for q in a.at):
            raise Wrong("un retoque va en un punto del espacio, [x, y, z].")
        paths = [np.array([q], float) for q in a.at]
    mirrors = _mirrored(e, a.mirror)
    if len(paths) * len(mirrors) > MAX_COPIES:
        raise Wrong(f"son {len(paths) * len(mirrors)} zonas: el máximo es {MAX_COPIES}.")
    if clay.detail and a.r < 2 * clay.detail:
        raise Wrong(f"un radio de {_mm(a.r)} mm no se nota con detail {_mm(clay.detail)} mm.")
    zones, flips = [], []
    for path in paths:
        for flip in mirrors:
            world = np.array([(flip @ e.local @ (*q, 1.0))[:3] for q in path])
            zone = f.Zone(tuple(map(tuple, world.round(6).tolist())), float(a.r))
            if surface:
                probe = world if len(world) == 1 else np.vstack([world, (world[:-1] + world[1:]) / 2])
                gap = np.abs(clay.value(probe))
                if gap.min() > 0.85 * a.r:
                    near, _, far = clay.snap(probe[int(gap.argmin())])
                    back = np.linalg.inv(flip @ e.local) @ (*near, 1.0)
                    # Desde lo hondo de la pieza el punto más cercano no es fiable: se dice solo si lo es.
                    spot = f"El punto más cercano de la superficie es [{', '.join(f'{round(float(x), 1) + 0.0:g}' for x in back[:3])}] mm." if abs(float(clay.value(near)[0])) < 0.3 else "Acerca el punto a la superficie o sube `r`."
                    raise Wrong(f"el retoque queda fuera de la pieza: la superficie está a unos {_mm(float(gap.min()))} mm y la zona de {_mm(a.r)} mm no llega a tocarla.", spot)
            zones.append(zone)
            flips.append(flip @ e.local)
    return clay, zones, flips


def _faced(clay: f.Clay, zones: list[f.Zone]) -> tuple[f.Zone, ...]:
    """Las zonas con la normal de la superficie en cada punto de su recorrido."""
    out = []
    for z in zones:
        _, g = clay.gradient(np.array(z.path), 0.05, 1e9)
        length = np.linalg.norm(g, axis=1)
        if length.max() < 0.3:
            raise Wrong("desde ese punto no se sabe hacia dónde mira la superficie.", "Pon el punto sobre la superficie, no en lo hondo de la pieza.")
        good = np.flatnonzero(length >= 0.3)
        nearest = good[np.abs(np.arange(len(g))[:, None] - good).argmin(axis=1)]
        normal = g[nearest] / length[nearest][:, None]
        out.append(f.Zone(z.path, z.r, tuple(tuple(float(x) for x in n) for n in normal.round(6))))
    return tuple(out)


def _strength(value: float, r: float, most: float, name: str) -> None:
    if value <= 0:
        raise Wrong(f"`{name}` tiene que ser mayor que 0.")
    if value > most * r:
        raise Wrong(f"`{name}` {_mm(value)} mm es demasiado para un radio de {_mm(r)} mm: haría un bulto roto.", f"Como mucho {_mm(most * r)} mm, sube `r`, o usa una masa con blob o carve.")


def _count(zones: list[f.Zone]) -> str:
    return f" en {len(zones)} zonas" if len(zones) > 1 else ""


@sculpt("swell", "Infla: saca la superficie a lo largo de su normal, con caída suave", [*WHERE, Field("by", "size", "Cuánto sale en el centro", True)],
        BASE + "bulto = swell at [0, -20, 20] mm r 10 mm by 3 mm")
def swell(e: Engine, step: str, a: Any) -> str:
    clay, zones, _ = _zones(e, a, "swell")
    _strength(a.by, a.r, 0.5, "by")
    _keep(e, clay, f.Offset(step, grow=a.by, ripple=3 * a.by / a.r, zones=_faced(clay, zones), by=float(a.by)))
    return f"Infla {_mm(a.by)} mm{_count(zones)}"


@sculpt("dent", "Hunde: mete la superficie a lo largo de su normal. Un apoyo para un dedo", [*WHERE, Field("depth", "size", "Hondura en el centro", True)],
        BASE + "apoyo = dent at [0, -20, 20] mm r 10 mm depth 2 mm")
def dent(e: Engine, step: str, a: Any) -> str:
    clay, zones, _ = _zones(e, a, "dent")
    _strength(a.depth, a.r, 0.5, "depth")
    _keep(e, clay, f.Offset(step, ripple=3 * a.depth / a.r, zones=_faced(clay, zones), by=-float(a.depth)))
    return f"Hunde {_mm(a.depth)} mm{_count(zones)}"


@sculpt("pull", "Saca la superficie arrastrándola en una dirección: una punta, un pico, una oreja", [*WHERE, Field("by", "vector", "Hacia dónde y cuánto, [x, y, z]", True)],
        BASE + "punta = pull at [0, 0, 40] mm r 12 mm by [0, -3, 5] mm")
def pull(e: Engine, step: str, a: Any) -> str:
    clay, zones, flips = _zones(e, a, "pull")
    length = float(np.linalg.norm(a.by))
    _strength(length, a.r, 0.55, "by")
    moves = tuple(tuple(float(x) for x in (m[:3, :3] @ np.array(a.by)).round(6)) for m in flips)
    _keep(e, clay, f.Warp(step, grow=length, ripple=1.6 * length / a.r, zones=tuple(zones), moves=moves))
    return f"Saca {_mm(length)} mm{_count(zones)}"


@sculpt("pinch", "Pellizca: levanta un filo suave o una costura a lo largo de un punto o un recorrido", [*WHERE, Field("by", "size", "Altura del filo", True)],
        BASE + "filo = pinch path [[0, -18, 30], [0, -12, 36], [0, 0, 40]] mm r 10 mm by 2 mm")
def pinch(e: Engine, step: str, a: Any) -> str:
    clay, zones, _ = _zones(e, a, "pinch")
    _strength(a.by, a.r, 0.35, "by")
    _keep(e, clay, f.Pinch(step, grow=a.by, ripple=3 * a.by / a.r, zones=_faced(clay, zones), by=float(a.by)))
    return f"Pellizca {_mm(a.by)} mm{_count(zones)} (filo aproximado)"


SMOOTH = (
    Field("at", "place", "Punto [x, y, z] donde actúa, o varios: uno por copia"),
    Field("path", "path", "Recorrido [x, y, z] a lo largo del que actúa"),
    Field("r", "size", "Radio de la zona. Sin `all` es obligatorio"),
    MIRROR,
    Field("by", "size", "Radio del redondeo. Sin él, r/3; con `all`, 1 mm o 1,5 celdas"),
    Field("all", "flag", "Alisa toda la pieza, sin zona: no lleva `at`, `path`, `r` ni `mirror`"),
    *SKIN,
)


@sculpt("smooth", "Redondea una zona o toda la pieza: quita aristas vivas, rincones y costuras sin ondas en el borde", SMOOTH,
        BASE + "cabeza = blob sphere 24 mm at [0, -8, 44] mm\nliso = smooth at [0, -14, 34] mm r 8 mm by 3 mm")
def smooth(e: Engine, step: str, a: Any) -> str:
    if a.all:
        if a.at is not None or a.path is not None or a.side is not None or a.r is not None or a.mirror:
            raise Wrong("`all` ya alisa toda la pieza: no lleva `at`, `path`, `r` ni `mirror`.", "Usa solo `smooth all` o `smooth all by 2 mm`.")
        clay = _start(e, "smooth")
        if sum(isinstance(n, f.Smooth) for n in clay.nodes) >= MAX_SMOOTH:
            raise Wrong(f"son más de {MAX_SMOOTH} pasos «smooth».", "Junta las zonas en uno: smooth at [[…], […]] r …")
        cell = cell_of(clay)
        by = a.by if a.by is not None else max(1.0, 1.5 * cell)
        if by < cell:
            raise Wrong(f"un redondeo de {_mm(by)} mm no se ve con celdas de {_mm(cell)} mm.", f"Usa `by` de al menos {_mm(cell)} mm, o baja `detail`.")
        _keep(e, clay, f.Smooth(step, every=True, by=float(by)))
        return "Alisa toda la pieza (redondeo aproximado)"
    if a.r is None:
        raise Wrong("`smooth` lleva `r` (radio de la zona) o `all` (toda la pieza).", "Ejemplo: smooth at [0, -14, 34] mm r 8 mm by 3 mm")
    if a.side is None and (a.at is None) == (a.path is None):
        raise Wrong("`smooth` lleva `at` (un punto, o varios), `path` (un recorrido) o `all`, uno de los tres.", "Ejemplo: smooth at [0, -14, 34] mm r 8 mm by 3 mm")
    clay, zones, _ = _zones(e, a, "smooth")
    if sum(isinstance(n, f.Smooth) for n in clay.nodes) >= MAX_SMOOTH:
        raise Wrong(f"son más de {MAX_SMOOTH} pasos «smooth».", "Junta las zonas en uno: smooth at [[…], […]] r …")
    by = a.by if a.by is not None else max(a.r / 3, min(a.r, cell_of(clay)))
    if by > a.r + 1e-9:
        raise Wrong(f"un redondeo de {_mm(by)} mm no cabe en una zona de {_mm(a.r)} mm: la tocaría más allá de su borde.", f"Sube `r` a {_mm(by)} mm o más, o baja `by`.")
    cell = cell_of(clay)
    if by < cell:
        raise Wrong(f"un redondeo de {_mm(by)} mm no se ve con celdas de {_mm(cell)} mm.", f"Usa `by` de al menos {_mm(cell)} mm, o baja `detail`.")
    _keep(e, clay, f.Smooth(step, zones=tuple(zones), by=float(by)))
    return f"Alisa{_count(zones)}" + (f", redondeo aproximado de {_mm(by)} mm" if len(zones) == 1 else "")


@sculpt("flatten", "Aplana la zona en un plano que pasa por el punto: rebaja lo que sobresale y rellena los huecos", [*WHERE, Field("dir", "direction", "Hacia dónde mira el plano. Sin él, como la superficie ahí")],
        BASE + "llano = flatten at [0, -18, 20] mm r 12 mm")
def flatten(e: Engine, step: str, a: Any) -> str:
    clay, zones, flips = _zones(e, a, "flatten")
    planes = []
    for z, m in zip(zones, flips, strict=True):
        middle = np.array(z.path[len(z.path) // 2])
        _, normal, _ = clay.snap(middle)
        if a.dir is not None:
            normal = m[:3, :3] @ np.array(a.dir, float)
            normal /= np.linalg.norm(normal)
        planes.append((tuple(float(x) for x in middle.round(6)), tuple(float(x) for x in normal.round(6))))
    _keep(e, clay, f.Flatten(step, grow=0.2 * a.r, ripple=1.0, zones=tuple(zones), planes=tuple(planes)))
    return f"Aplana{_count(zones)}"


def _texture(e: Engine, step: str, a: Any, kind: str, depth: float, pitch: float, count: int, what: str) -> tuple[f.Clay, list[f.Zone], list[np.ndarray]]:
    clay, zones, flips = _zones(e, a, what)
    if clay.detail and pitch < 4 * clay.detail:
        raise Wrong(f"un paso de {_mm(pitch)} mm no se ve con detail {_mm(clay.detail)} mm.", f"Usa pitch de al menos {_mm(4 * clay.detail)} mm, o baja `detail`.")
    if depth > pitch / 2:
        raise Wrong(f"una hondura de {_mm(depth)} mm con paso {_mm(pitch)} mm deja paredes como cuchillas.", f"Como mucho {_mm(pitch / 2)} mm de hondo.")
    return clay, zones, flips


def _textured(e: Engine, a: Any, clay: f.Clay, zones: list[f.Zone], flips: list[np.ndarray], step: str, kind: str, depth: float, pitch: float, count: int) -> None:
    axis = np.array(a.dir or (0, 0, 1), float)
    axis /= np.linalg.norm(axis)
    frames = []
    for z, m in zip(zones, flips, strict=True):
        way = m[:3, :3] @ axis
        frames.append((z.path[0], tuple(float(x) for x in way.round(6))))
    _keep(e, clay, f.Texture(step, ripple=3.2 * depth / pitch, zones=tuple(zones), kind=kind, depth=float(depth), pitch=float(pitch), count=count, frames=tuple(frames)))


AXIS = Field("dir", "direction", "Eje de la textura. Por defecto z")


@sculpt("ribs", "Anillos hundidos, uno cada `pitch` a lo largo de `dir`, dentro de la zona", [*WHERE, Field("pitch", "size", "De una estría a la siguiente", True), Field("depth", "size", "Hondura", True), AXIS],
        BASE + "agarre = ribs at [0, 0, 20] mm r 30 mm pitch 4 mm depth 0.8 mm dir z")
def ribs(e: Engine, step: str, a: Any) -> str:
    clay, zones, flips = _texture(e, step, a, "ribs", a.depth, a.pitch, 0, "ribs")
    _textured(e, a, clay, zones, flips, step, "ribs", a.depth, a.pitch, 0)
    return f"Estrías cada {_mm(a.pitch)} mm, de {_mm(a.depth)} mm de hondo"


@sculpt("flutes", "Canales a lo largo de un eje, repartidos alrededor. El eje pasa por el primer punto de la zona", [*WHERE, Field("count", "count", "Cuántos canales", True), Field("depth", "size", "Hondura", True), AXIS],
        BASE + "canales = flutes path [[0, 0, 5], [0, 0, 35]] mm r 30 mm count 18 depth 0.8 mm")
def flutes(e: Engine, step: str, a: Any) -> str:
    clay = _start(e, "flutes")
    if not 3 <= a.count <= 120:
        raise Wrong("`count` va de 3 a 120 canales.")
    _, zones, flips = _zones(e, a, "flutes")
    axis = np.array(a.dir or (0, 0, 1), float)
    axis /= np.linalg.norm(axis)
    # El paso de un canal, medido donde está la superficie alrededor del eje.
    way = flips[0][:3, :3] @ axis
    probe = np.array(zones[0].path[len(zones[0].path) // 2])
    side = np.cross(way, (0, 0, 1) if abs(way[2]) < 0.9 else (1, 0, 0))
    side /= np.linalg.norm(side)
    far = np.linspace(0, zones[0].r, 200)
    values = clay.value(probe + side * far[:, None])
    radius = float(far[int(np.argmax(values > 0))]) if (values > 0).any() else zones[0].r
    pitch = 2 * math.pi * max(radius, 1e-3) / a.count
    _texture(e, step, a, "flutes", a.depth, pitch, a.count, "flutes")
    _textured(e, a, clay, zones, flips, step, "flutes", a.depth, pitch, a.count)
    return f"{a.count} canales de {_mm(a.depth)} mm de hondo, uno cada {_mm(round(pitch, 1))} mm"


@sculpt("grain", "Rugosidad de agarre: hoyos redondos repartidos sin orden, siempre los mismos", [*WHERE, Field("pitch", "size", "Separación media entre hoyos", True), Field("depth", "size", "Hondura", True)],
        BASE + "aspero = grain at [0, -20, 20] mm r 14 mm pitch 3 mm depth 0.6 mm")
def grain(e: Engine, step: str, a: Any) -> str:
    a.dir = None
    clay, zones, flips = _texture(e, step, a, "grain", a.depth, a.pitch, 0, "grain")
    _textured(e, a, clay, zones, flips, step, "grain", a.depth, a.pitch, 0)
    return f"Grano de {_mm(a.pitch)} mm, {_mm(a.depth)} mm de hondo"


# --- De barro a pieza -------------------------------------------------------------------------------

_MADE: OrderedDict[tuple[str, bool], tuple[Body, tuple[str, ...]]] = OrderedDict()
_LOCK = threading.Lock()
KEPT = 24


def cell_of(clay: f.Clay) -> float:
    """El lado de la celda: el escrito, o uno según el tamaño, fino como pida la textura."""
    if clay.detail:
        return clay.detail
    lo, hi = clay.bounds()
    cell = min(max(float(np.linalg.norm(hi - lo)) / 220, 0.35), 1.5)
    for n in clay.nodes:
        if isinstance(n, f.Texture):
            cell = min(cell, n.pitch / 5)
        if isinstance(n, f.Blend):
            cell = min(cell, n.masses[0].thin / 3)
    return round(max(cell, FINEST), 3)


def remember(more: dict[tuple[str, bool], tuple[Body, tuple[str, ...]]]) -> None:
    with _LOCK:
        _MADE.update(more)
        while len(_MADE) > KEPT:
            _MADE.popitem(last=False)


def solidify(e: Engine) -> None:
    """Triangula el barro. `e.body` pasa a ser una pieza de malla."""
    clay = e.body.clay
    with _LOCK:
        made = _MADE.get((clay.key, e.quick))
    if made is None:
        shelf = None if e.quick or not e.firm else e.cache.shelf
        name = f"clay 2 {clay.key}"  # El número sube cuando la misma forma da otra malla
        if (made := builders.fetch(shelf, name)) is None:
            began = time.perf_counter()
            made = _make(clay, e.quick)
            builders.shelve(shelf, name, made, time.perf_counter() - began)
        remember({(clay.key, e.quick): made})
    e.body = made[0]
    e.notes += made[1]
    # Lo exacto que venga después se calcula sobre esta malla: el borrador y la buena no comparten lo guardado.
    e.key = hashlib.sha1(f"{e.key}{clay.key}{e.quick}".encode()).hexdigest()


def _make(clay: f.Clay, quick: bool) -> tuple[Body, tuple[str, ...]]:
    cell = cell_of(clay)
    for n in clay.nodes:
        if isinstance(n, f.Blend) and n.masses[0].thin < 2 * cell:
            raise Wrong(f"«{n.step}» mide {_mm(n.masses[0].thin)} mm y con detail {_mm(cell)} mm no se vería.", "Escribe un `detail` menor en el primer blob.")
    used = min(cell * 2.4, COARSEST) if quick else cell  # El borrador del arrastre
    out = surfacing.surface(clay, used, rounds=1, check=not quick)
    for share in (0.025, 0.006):  # Aligerar puede doblar la malla sobre sí misma en una pared fina: entonces se aligera menos, o nada
        light = out.simplify(used * share)
        if quick or not surfacing.folded(light):
            out = light
            break
    notes: list[str] = []
    bits = out.decompose()
    kept = [x for x in bits if not 0 <= x.volume() < (2 * used) ** 3]
    if not any(x.volume() > 0 for x in kept):
        raise Wrong("la forma no tiene nada: no queda material, o solo láminas más finas que la celda.", "Revisa lo que se le ha quitado, engrosa las paredes o baja `detail`.")
    if len(kept) < len(bits):
        notes.append(f"Se quitaron {len(bits) - len(kept)} motas sueltas menores que la celda.")
        out = sum(kept[1:], start=kept[0])
    if any(x.volume() < 0 for x in out.decompose()):
        notes.append("Queda un hueco cerrado dentro de la pieza: al imprimirla, ese aire queda atrapado.")

    mesh = out.to_mesh64()
    v, t = np.asarray(mesh.vert_properties, float)[:, :3], np.asarray(mesh.tri_verts, np.int64)
    middles = v[t].mean(axis=1)
    owners = [n for n in clay.nodes if isinstance(n, f.Blend)]
    steps = list(dict.fromkeys(n.step for n in owners))
    near, tags = np.full(len(t), np.inf), np.zeros(len(t), np.int64)
    for n in owners:
        d = np.abs(n.own(middles, clay.margin(used)))
        closer = d < near
        near[closer], tags[closer] = d[closer], steps.index(n.step)

    pick = middles[:: max(len(middles) // 6000, 1)]
    value, g = clay.gradient(pick, used * 0.1, clay.margin(used))
    off = np.abs(value) / np.maximum(np.linalg.norm(g, axis=1), 0.5)
    info = {"exact": False, "detail_mm": round(used, 3), "triangles": len(t), "deviation_mm": round(float(np.percentile(off, 99)), 3),
            "max_deviation_mm": round(float(off.max()), 3)}
    patches = [meshbody.Patch("skin") for _ in steps]
    roots = [(frozenset({f"{s}|skin"}), (i,), None) for i, s in enumerate(steps)]
    return meshbody.build(out, tags, patches, roots, info), tuple(notes)


def hollow(e: Engine, step: str, a: Any) -> str:
    """Vacía una pieza de malla: el hueco es lo que queda a más de `wall` de la piel, medido de verdad y no sobre el campo del barro."""
    shape = e.body.shape
    faces = e.faces(a.open) if a.open else []
    if any(p.kind != "plane" for p in faces):
        raise Wrong("en una pieza esculpida solo se abre por una cara plana.", "Hazla antes con un corte: base = cut box …, y luego open base.end")
    v, t = shape.arrays
    opened = np.isin(shape.tags, [i for i, p in enumerate(shape.patches) if any(p is q for q in faces)])
    if opened.all():
        raise Wrong("no pueden quedar abiertas todas las caras.")
    cell = float(shape.info["detail_mm"])
    if a.wall < 1.5 * cell and not e.quick:
        raise Wrong(f"una pared de {_mm(a.wall)} mm no se ve con celdas de {_mm(cell)} mm.", f"Usa una pared de al menos {_mm(1.5 * cell)} mm, o baja `detail`.")
    planes = [(np.array(p.middle), np.array(p.normal)) for p in faces]
    key = hashlib.sha1(v.tobytes() + t.tobytes() + opened.tobytes() + repr(a.wall).encode()).hexdigest()
    f.HOLLOWS[key] = f.Hollow(v, t, float(a.wall), opened, planes)
    try:
        used = min(max(cell, a.wall / 4), a.wall / 1.5) if not e.quick else max(cell, a.wall / 1.5)
        clay = f.Clay((f.Blend(step, masses=(f.Cavity(f.flat(np.eye(4)), key),)),))
        try:
            room = surfacing.surface(clay, used, rounds=1, check=not e.quick)
        except Wrong:
            raise Wrong(f"con una pared de {_mm(a.wall)} mm no queda hueco dentro.", "Usa una pared más fina.") from None
    finally:
        del f.HOLLOWS[key]
    light = room.simplify(used * 0.025)
    room = light if e.quick or not surfacing.folded(light) else room
    bits = [x for x in room.decompose() if x.volume() > (2 * used) ** 3]
    if not bits:
        raise Wrong(f"con una pared de {_mm(a.wall)} mm no queda hueco dentro.", "Usa una pared más fina.")
    room = sum(bits[1:], start=bits[0])
    mesh = room.to_mesh64()
    inner = meshbody.build(room, np.zeros(len(mesh.tri_verts), np.int64), [meshbody.Patch("skin")], [(frozenset({f"{step}|new"}), (0,), None)], dict(shape.info))
    out = meshbody.combine("cut", e.body, inner)
    if out is None or out.shape is None:
        raise Wrong("no queda pieza tras vaciarla.", "Usa una pared más fina.")
    was, e.body = e.body.volume, out
    spots = [np.asarray(x.to_mesh64().vert_properties, float)[:, :3] for x in bits]
    if any(all(((p - spot) @ normal).max() <= 0 for spot, normal in planes) for p in spots):  # Un hueco que no asoma por ninguna cara abierta
        e.notes.append("El hueco ha quedado cerrado por dentro: con resina o polvo no se podría vaciar. Ábrelo con open, o hazle un agujero con hole.")
    if len(bits) > 1:
        e.notes.append(f"Salen {len(bits)} huecos separados: entre ellos la pieza es más estrecha que dos paredes.")
    return f"Vacía con pared de {_mm(a.wall)} mm: ahorra el {round(100 * (1 - out.volume / was))} % del volumen"


__all__ = ["cell_of", "entry_for", "hollow", "solidify"]
