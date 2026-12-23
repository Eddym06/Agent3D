"""Dónde y cómo coge una mano cada pieza: por qué lado llega, qué abertura necesita y en qué punto toca cada dedo.

Es geometría para una animación, no un cálculo de agarre: no hay fuerzas, rozamiento ni equilibrio. Se prueban muchas formas de
acercarse y se elige la que menos se mete en lo ya montado, menos tapa la pieza desde la cámara y resulta más natural.
La postura de los dedos la resuelve el visor (frontend/src/plugins/hands/solve.ts) a partir de estos contactos.
`reach.json` dice qué sitio ocupa la mano en cada agarre; sale de allí y una prueba del frontend lo mantiene al día.

Ejes de un agarre: `a` = avance (de la muñeca a las yemas), `c` = del pulgar a los dedos, `u` = hacia el lado del índice.
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass, field
from functools import cached_property, lru_cache
from pathlib import Path
from typing import Any

import numpy as np
from scipy.spatial import cKDTree

from ...core.geometry import GeometryStore
from ...core.models import Document, Step
from ..assembly.bounds import rotate
from ..steps.status import before
from ..steps.trajectory import _heading, waypoints

FINGERS = ("index", "middle", "ring", "pinky")
LANES = {"index": 30.0, "middle": 10.0, "ring": -10.0, "pinky": -28.0}  # mm de mano real, hacia el lado del índice
OPEN = 72.0  # Abertura cómoda entre pulgar y dedos, mm
PINCH = 45.0  # Hasta este lado mayor basta con dos dedos
LONG = 150.0  # A partir de este largo se usan las dos manos
SIZE = 185.0  # Largo de la mano, de la muñeca a la punta


@lru_cache(maxsize=1)
def _reach() -> dict[str, tuple[np.ndarray, np.ndarray]]:
    raw = json.loads(Path(__file__).with_name("reach.json").read_text(encoding="utf-8"))
    out = {}
    for style, table in raw.items():
        widths = sorted(table, key=float)
        out[style] = (np.array([float(w) for w in widths]), np.array([table[w] for w in widths], float))
    return out


def reach(style: str, width: float) -> np.ndarray:
    """Bolas (a, c, u, radio) que ocupa la mano, interpoladas según la abertura. mm de mano real."""
    widths, rows = _reach()[style]
    k = float(np.interp(width, widths, np.arange(len(widths))))
    i = min(int(k), len(widths) - 1)
    j = min(i + 1, len(widths) - 1)
    return rows[i] + (rows[j] - rows[i]) * (k - i)


@dataclass
class Body:
    """Una pieza montada, como triángulos y como puntos repartidos por su superficie."""

    triangles: np.ndarray  # (m, 3, 3)
    count: int = 2500

    @cached_property
    def _cross(self) -> np.ndarray:
        t = self.triangles
        return np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])

    @cached_property
    def normals(self) -> np.ndarray:
        n = np.linalg.norm(self._cross, axis=1, keepdims=True)
        return self._cross / np.where(n < 1e-20, 1, n)

    @cached_property
    def samples(self) -> tuple[np.ndarray, np.ndarray]:
        area = np.linalg.norm(self._cross, axis=1)
        share = np.cumsum(area) / max(area.sum(), 1e-20)
        pick = np.searchsorted(share, (np.arange(self.count) + 0.5) / self.count).clip(0, len(area) - 1)
        x, y = np.random.default_rng(0).random((2, self.count))
        flip = x + y > 1
        x[flip], y[flip] = 1 - x[flip], 1 - y[flip]
        t = self.triangles[pick]
        return t[:, 0] + x[:, None] * (t[:, 1] - t[:, 0]) + y[:, None] * (t[:, 2] - t[:, 0]), self.normals[pick]

    def hit(self, origin: np.ndarray, way: np.ndarray) -> tuple[np.ndarray, np.ndarray] | None:
        """Primer punto de la superficie que encuentra un rayo, y su normal."""
        a, e1, e2 = self.triangles[:, 0], self.triangles[:, 1] - self.triangles[:, 0], self.triangles[:, 2] - self.triangles[:, 0]
        h = np.cross(way, e2)
        det = (e1 * h).sum(axis=1)
        ok = np.abs(det) > 1e-12
        inv, s = 1 / np.where(ok, det, 1), origin - a
        q = np.cross(s, e1)
        x, y, t = (s * h).sum(axis=1) * inv, q @ way * inv, (e2 * q).sum(axis=1) * inv
        ok &= (x >= -1e-6) & (y >= -1e-6) & (x + y <= 1 + 1e-6) & (t > 0)
        if not ok.any():
            return None
        i = int(np.argmin(np.where(ok, t, np.inf)))
        n = self.normals[i]
        return origin + way * t[i], -n if n @ way > 0 else n


def body(doc: Document, store: GeometryStore, pid: str, count: int = 2500) -> Body:
    part = doc.parts[pid]
    mesh = store.mesh(part.geometry)
    p = rotate(part.home.quat, mesh.positions.astype(float)) + np.array(part.home.position)
    return Body(p[mesh.triangles.astype(np.int64)], count)


@dataclass
class Scene:
    """Lo que hay alrededor cuando la pieza llega a su sitio."""

    around: Body | None
    floor: float | None  # Altura de la mesa
    eye: np.ndarray  # De la pieza hacia la cámara, unitario
    scale: float
    names: list[str] = field(default_factory=list)

    @cached_property
    def tree(self) -> cKDTree | None:
        return cKDTree(self.around.samples[0]) if self.around else None

    def view(self, own: Body) -> np.ndarray:
        """Puntos de la pieza que miran a la cámara."""
        if (seen := self.__dict__.get("_view")) is None:
            points, normals = own.samples
            seen = self.__dict__["_view"] = points[normals @ self.eye > 0.1][::25]
            if not len(seen):
                seen = self.__dict__["_view"] = points[::50]
        return seen

    def depth(self, centers: np.ndarray, radii: np.ndarray, tips: list[int]) -> np.ndarray:
        """Cuánto se mete cada bola en lo que ya está montado o en la mesa, mm."""
        out = np.zeros(centers.shape[:-1])
        if self.tree is not None:
            gap, i = self.tree.query(centers)
            points, normals = self.around.samples
            inside = ((centers - points[i]) * normals[i]).sum(axis=-1) < 0
            out = np.maximum(radii - np.where(inside, -gap, gap), 0)
        if self.floor is not None:
            table = radii - (centers[:, 2] - self.floor)
            table[tips] = 0
            out = np.maximum(out, table)
        return np.minimum(np.maximum(out, 0), 40)


@dataclass
class Grasp:
    side: str
    style: str
    point: np.ndarray
    approach: np.ndarray
    close: np.ndarray
    width: float
    contacts: list[tuple[str, np.ndarray, np.ndarray]]
    clash: float = 0.0
    score: float = 0.0  # Menos es mejor

    def out(self, scale: float) -> dict[str, Any]:
        r = lambda v: [round(float(x), 4) + 0.0 for x in v]  # noqa: E731
        return {"side": self.side, "style": self.style, "point": r(self.point), "approach": r(self.approach), "close": r(self.close),
                "width_mm": round(self.width, 2), "scale": round(scale, 3), "clash_mm": round(self.clash, 1),
                "contacts": [{"digit": d, "point": r(p), "normal": r(n)} for d, p, n in self.contacts]}


def heading(step: Step | None) -> np.ndarray:
    d = _heading(waypoints(step)) if step else np.zeros(3)
    if not d.any() and step and step.axis:
        d = -np.array(step.axis, float)
    n = float(np.linalg.norm(d))
    return d / n if n > 1e-9 else np.array((0.0, 0.0, -1.0))


def _across(doc: Document, pid: str, d: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Dos direcciones perpendiculares al avance, alineadas con la pieza cuando se puede."""
    axes = [rotate(doc.parts[pid].home.quat, e) for e in np.eye(3)]
    e = min(axes, key=lambda v: abs(v @ d))
    e = e - d * (e @ d)
    e /= np.linalg.norm(e)
    return e, np.cross(d, e)


def _spin(v: np.ndarray, w: np.ndarray, angle: float) -> tuple[np.ndarray, np.ndarray]:
    """Gira a la vez v y w dentro de su plano."""
    c, s = math.cos(angle), math.sin(angle)
    return v * c + w * s, w * c - v * s


def _judge(scene: Scene, own: Body, style: str, width: float, point: np.ndarray, a: np.ndarray, c: np.ndarray, side: str,
           touching: tuple[str, ...]) -> tuple[float, float]:
    """Lo mal que queda una mano ahí (menos es mejor) y cuánto se mete en lo montado, mm."""
    s = scene.scale
    u = np.cross(c, a) * (1 if side == "right" else -1)
    rows = reach(style, width / s)
    centers = point + (rows[:, :1] * a + rows[:, 1:2] * c + rows[:, 2:3] * u) * s
    radii = rows[:, 3] * s
    # Las yemas que tocan la pieza pueden rozar la mesa, y no cuentan como choque con ella; el resto de la mano, sí.
    digits = ("thumb", *FINGERS)
    tips = [i * 5 + k for i, d in enumerate(digits) if d in touching for k in (3, 4)]
    deep = scene.depth(centers, radii, tips)
    points, normals = own.samples
    gap, i = _own_tree(own).query(centers)
    inside = ((centers - points[i]) * normals[i]).sum(axis=1) < 0
    mine = np.minimum(np.maximum(radii * 0.9 - np.where(inside, -gap, gap), 0), 40)
    mine[tips] = 0
    # Qué parte de lo que se ve de la pieza queda detrás de la mano.
    view = scene.view(own)
    rel = centers[None] - view[:, None]
    front = rel @ scene.eye
    off = np.linalg.norm(rel - front[..., None] * scene.eye, axis=2)
    hides = float(((front > 0) & (off < radii)).any(axis=1).mean())
    arm = centers[-1] - point
    arm = arm / max(float(np.linalg.norm(arm)), 1e-9)
    # Un codo por debajo de la mesa o que sale hacia la cámara resulta extraño.
    low = max(0.0, 0.1 - float(arm[2])) if scene.floor is not None else max(0.0, -0.4 - float(arm[2]))
    score = (float(deep.sum()) + float(mine.sum())) / (9 * s) + 4.5 * hides + 0.8 * (1 - float(u @ scene.eye)) + 1.2 * low + 9 * max(0.0, float(arm @ scene.eye) - 0.1) ** 2
    return score, float(deep.max()) / s



def _own_tree(own: Body) -> cKDTree:
    tree = getattr(own, "_tree", None)
    if tree is None:
        tree = own._tree = cKDTree(own.samples[0])  # type: ignore[attr-defined]
    return tree


def _lanes(half: float, s: float) -> dict[str, float]:
    """Reparte los dedos que caben en un ancho `half`·2."""
    room = max(2 * half - 10 * s, 0) / s
    n = min(4, 1 + int(room // 16))
    gap = min(20.0, room / (n - 1)) if n > 1 else 0
    return {f: (gap * (n - 1) / 2 - gap * i) * s for i, f in enumerate(FINGERS[:n])}


def _contacts(own: Body, style: str, g: np.ndarray, d: np.ndarray, c: np.ndarray, u: np.ndarray, half: float, width: float, s: float) -> list[tuple[str, np.ndarray, np.ndarray]]:
    far, out = width + 60 * s, []
    if style in ("twist", "uncap"):
        r = width / 2
        k = math.degrees(math.asin(min(1.0, 8.5 * s / (r + 7 * s))))
        if style == "twist":
            at = {"thumb": 174, "index": k, "middle": -k}
        else:
            k *= 2
            at = {"thumb": 180, "index": min(max(1.5 * k, 50), 75), "middle": min(max(0.5 * k, 16), 25), "ring": -min(max(0.5 * k, 18), 25), "pinky": -min(max(1.5 * k, 52), 75)}
        for digit, deg in at.items():
            way = c * math.cos(math.radians(deg)) + u * math.sin(math.radians(deg))
            if found := own.hit(g + way * far, -way):
                # En una rosca o un moleteado la normal local no dice nada: manda la dirección radial.
                n = found[1] * 0.35 + way
                out.append((digit, found[0], n / np.linalg.norm(n)))
        return out
    lanes = _lanes(half, s) if style == "grip" else {"index": 0.0}
    first = list(lanes.values())[:2]
    for digit, x, way in [("thumb", sum(first) / len(first) + (4 * s if len(lanes) > 2 else 0), -c), *((f, x, c) for f, x in lanes.items())]:
        found = own.hit(g + u * x + way * far, -way)
        if found and abs((found[0] - g) @ way - width / 2) < 14 * s:
            n = found[1] + way * 0.5
            out.append((digit, found[0], n / np.linalg.norm(n)))
    return out


def one_hand(doc: Document, pid: str, own: Body, scene: Scene, d: np.ndarray, style: str, side: str = "right") -> Grasp | None:
    """La mejor forma de coger la pieza con una mano, o None si no cabe."""
    s, points = scene.scale, own.samples[0]
    center = (points.max(axis=0) + points.min(axis=0)) / 2
    found: list[tuple[float, float, Any]] = []
    reach_across = 26 * s if style == "grip" else 9 * s
    ways = [(d, 0.0)]
    if style in ("pinch", "grip"):
        # También se puede llegar de lado, siempre que los dedos no queden delante ni detrás de la pieza al entrar.
        ways += [(w, 0.35) for e in _across(doc, pid, d) for w in (e, -e) if w[2] < 0.5]
    for way, detour in ways:
        e1, e2 = _across(doc, pid, way)
        along = points @ way
        top, length = float(along.min()), float(np.ptp(along))
        for depth in dict.fromkeys(min(x * s, length * 0.5) for x in (13, 8, 3)):
            near = np.abs(along - top - depth)
            layer = points[near <= max(5 * s, float(np.partition(near, 20)[20]))]
            for k in range(24):
                c = e1 * math.cos(k * math.pi / 12) + e2 * math.sin(k * math.pi / 12)
                if detour and abs(float(c @ d)) > 0.1:
                    continue
                u = np.cross(c, way) * (1 if side == "right" else -1)
                x = layer @ u
                lo, hi = float(x.min()), float(x.max())
                middle = (lo + hi) / 2 if hi - lo < 110 * s else float(np.clip(center @ u, lo + 40 * s, hi - 40 * s))
                zone = layer[np.abs(x - middle) <= reach_across] @ c
                if len(zone) < 3:
                    continue
                width = float(np.ptp(zone))
                if width > (50 if style == "pinch" else OPEN) * s:
                    continue
                g = way * (top + depth) + u * middle + c * float(zone.min() + zone.max()) / 2
                cost = detour + width / ((35 if style == "pinch" else 70) * s) + (13 * s - depth) / (40 * s) + (0.15 if k % 6 else 0)
                touching = ("thumb", *FINGERS) if style in ("grip", "uncap") else ("thumb", "index", "middle")
                for lean in (-40, 0, 40):
                    a, _ = _spin(way, u, math.radians(lean))
                    for lift in (0, 22, 44):
                        # Al levantar la muñeca, el eje pulgar → dedos se inclina; las yemas son redondas y siguen tocando.
                        a2, c2 = _spin(a, c, math.radians(lift))
                        bad, clash = _judge(scene, own, style, width, g, a2, c2, side, touching)
                        found.append((bad + cost + abs(lean) / 160 + lift / 130, clash, (g, a2, c2, c, u, width, (hi - lo) / 2)))
    found.sort(key=lambda f: f[0])
    best = None
    for score, clash, (g, a, c, c0, u, width, half) in found[:40]:
        contacts = _contacts(own, style, g, d, c0, u, half, width, s)
        names = {x[0] for x in contacts}
        if "thumb" not in names or len(names) < 2:
            continue
        # Apretar sobre una esquina o una cara inclinada resbala: se prefieren caras que miren al dedo.
        if style in ("pinch", "grip"):
            score += 8 * float(np.mean([1 - abs(float(n @ c0)) for _, _, n in contacts]))
        if style == "grip":
            score += 0.5 * max(0, 4 - len(names))  # Sujetar con un solo dedo no es sujetar.
        if best is None or score < best.score:
            best = Grasp(side, style, g, a, c, width, contacts, clash, score)
    return best


def push(doc: Document, pid: str, own: Body, scene: Scene, d: np.ndarray, flat: bool) -> Grasp | None:
    """Empujar desde atrás: con el índice, o con cuatro dedos si la cara es grande."""
    s, points = scene.scale, own.samples[0]
    e1, e2 = _across(doc, pid, d)
    center = (points.max(axis=0) + points.min(axis=0)) / 2
    start = center - d * (float(np.linalg.norm(np.ptp(points, axis=0))) + 60 * s)
    back = own.hit(start, d)
    if back is None:  # Un anillo: se empuja en su borde.
        near = points[np.argmin(points @ d + np.linalg.norm(np.cross(points - center, d), axis=1) * 0.05)]
        back = own.hit(near - d * 60 * s, d) or (near, -d)
    style = "push" if flat else "press"
    found = []
    for k in range(24):
        c = e1 * math.cos(k * math.pi / 12) + e2 * math.sin(k * math.pi / 12)
        touching = FINGERS if flat else ("index",)
        bad, clash = _judge(scene, own, style, 0, back[0], d, c, "right", touching)
        found.append((bad, k, clash, c))
    _, _, clash, c = min(found, key=lambda f: f[:2])
    u, contacts = np.cross(c, d), []
    for digit, x in (LANES.items() if flat else [("index", 0.0)]):
        at = back[0] + u * x * s + c * {"middle": 4, "pinky": -10}.get(digit, 0) * s
        hit = own.hit(at - d * 60 * s, d) if flat else back
        if hit and abs((hit[0] - back[0]) @ d) < 12 * s:
            contacts.append((digit, *hit))
    return Grasp("right", style, back[0], d, c, 0.0, contacts, clash) if contacts else None


def two_hands(doc: Document, pid: str, own: Body, scene: Scene, d: np.ndarray, across: np.ndarray) -> list[Grasp]:
    """Una mano en cada extremo, con las yemas en el costado y el antebrazo hacia fuera."""
    s, points = scene.scale, own.samples[0]
    axes = sorted(_across(doc, pid, d), key=lambda e: -float(np.ptp(points @ e)))
    long, short = (float(np.ptp(points @ e)) for e in axes)
    e = axes[1] if long > 600 and short > OPEN * s else axes[0]
    if e @ across < 0:
        e = -e  # La derecha, a la derecha de quien mira.
    top, length = float((points @ d).min()), float(np.ptp(points @ d))
    span, out = float(np.ptp(points @ e)), []
    for side, c in (("right", e), ("left", -e)):
        u, end = np.cross(e, d), float((points @ c).max())
        tip = points[points @ c > end - 6 * s]
        low, high = float((tip @ d).min()), float((tip @ d).max())  # Lo que ocupa ese extremo a lo largo del avance.
        across_tip = tip @ u
        half, middle = float(np.ptp(across_tip)) / 2, float(across_tip.max() + across_tip.min()) / 2
        depth = min(low + min(14 * s, (high - low) * 0.5), top + length)
        g = d * depth + u * middle + c * end
        contacts = []
        for digit, x in _lanes(half, s).items():
            found = own.hit(g + u * x + c * 60 * s, -c)
            if found and (found[0] - g) @ c > -14 * s:
                n = found[1] + c * 0.5
                contacts.append((digit, found[0], n / np.linalg.norm(n)))
        if not contacts:
            continue
        point = g + c * float(np.median([(p - g) @ c for _, p, _ in contacts]))
        a, c2 = _spin(d, -c, math.radians(38))  # Los antebrazos llegan desde fuera y desde arriba.
        _, clash = _judge(scene, own, "hold", 0, point, a, -c2, side, FINGERS)
        out.append(Grasp(side, "hold", point, a, -c2, span, contacts, clash))
    return out


def scale_of(doc: Document, store: GeometryStore) -> float:
    """La mano se dibuja a su tamaño real, salvo si el conjunto es tan pequeño que lo taparía."""
    boxes = [body(doc, store, p.id, 1).triangles.reshape(-1, 3) for p in doc.parts.values() if p.visible]
    if not boxes:
        return 1.0
    low, high = np.min([b.min(axis=0) for b in boxes], axis=0), np.max([b.max(axis=0) for b in boxes], axis=0)
    return float(np.clip(np.linalg.norm(high - low) * 0.62 / SIZE, 0.05, 1.0))


def plan(doc: Document, store: GeometryStore, pid: str, step: Step | None, gesture: str, eye: np.ndarray, scale: float, side: str = "right") -> list[Grasp]:
    """Manos que cogen una pieza en un paso, con la pieza ya en su sitio."""
    own, d = body(doc, store, pid), heading(step)
    placed = before(doc, step) if step else [p.id for p in doc.parts.values() if p.visible and p.id != pid]
    if step:
        placed = [*placed, *(p for p in step.parts if p != pid)]
    placed = [p for p in placed if p in doc.parts]
    around = Body(np.concatenate([body(doc, store, p, 1).triangles for p in placed]), 9000) if placed else None
    low = min(float(b.triangles[..., 2].min()) for b in (own, around) if b)
    size = np.ptp(own.samples[0], axis=0)
    scene = Scene(around, low if d[2] < 0.5 else None, eye / max(float(np.linalg.norm(eye)), 1e-9), scale)
    largest = float(size.max()) / scale
    if gesture == "press":
        wide = sorted(float(np.ptp(own.samples[0] @ e)) for e in _across(doc, pid, d))
        flat = push(doc, pid, own, scene, d, wide[0] > PINCH * scale)
        if flat:
            return [flat]
    style = {"pinch": "pinch", "twist": "twist", "uncap": "uncap"}.get(gesture, "grip")
    if gesture == "none":
        style = "twist" if step and step.turns else "pinch" if largest <= PINCH else "grip"
    single = None
    if style in ("twist", "uncap") or largest < LONG:
        # Entre pinzar y sujetar manda lo pedido, salvo que la otra forma quede claramente mejor.
        other = {"pinch": "grip", "grip": "pinch", "twist": "grip", "uncap": "grip"}[style]
        tries = [one_hand(doc, pid, own, scene, d, x, side) for x in ((style, other) if style in ("pinch", "grip") else (style,))]
        tries = [t for t in tries if t] or [t for t in [one_hand(doc, pid, own, scene, d, other, side)] if t]
        single = min(tries, key=lambda t: t.score + (1.2 if t.style != style else 0), default=None)
        if single and single.style == "grip" and len(single.contacts) == 2:
            single.style = "pinch"
    if single and (single.clash < 14 or largest < 60):
        return [single]
    pair = two_hands(doc, pid, own, scene, d, np.cross((0, 0, 1), scene.eye))
    if single and (not pair or max(g.clash for g in pair) > single.clash):
        return [single]
    if not pair and (last := one_hand(doc, pid, own, scene, d, "grip", side)):
        return [last]
    return pair
