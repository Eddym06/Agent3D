"""Generador repetible de diseños ForgeDown y comprobador independiente.

Uso desde ``backend``::

    python tests/forge/fuzz.py --seed 1 --count 200
    python tests/forge/fuzz.py --seed 1 --count 200 --family drawings --json fallos.json

Cada diseño se construye para ser válido y con las medidas lejos de sus límites. El resultado se mide por un
camino distinto al del motor: la malla triangulada (volumen por divergencia, aristas compartidas dos veces,
triángulos que se atraviesan) y, cuando se sabe, una cuenta a mano. También se comprueba que el mismo texto dé
lo mismo dos veces, que una pieza y su girada midan igual y que las caras conserven nombre.
"""

from __future__ import annotations

import argparse
import json
import math
import random
import time
import traceback
from dataclasses import dataclass, field
from typing import Any

import numpy as np

from agent3d.core.errors import A3DError
from agent3d.plugins.forge import engine
from agent3d.plugins.forge.evaluate import Wrong

PI = math.pi
MM = 1.0


@dataclass
class Design:
    source: str
    family: str
    kind: str = "part"  # part | assembly
    expected_volume: float | None = None
    volume_rel: float = 1e-4
    expected_size: tuple[float, float, float] | None = None
    size_abs: float = 1e-3
    probes: list[dict[str, Any]] = field(default_factory=list)
    labels: list[tuple[str, str]] = field(default_factory=list)
    rotatable: bool = True
    allow_refusal: bool = False
    must_refuse: bool = False
    bounds: tuple[tuple[float, float, float], tuple[float, float, float]] | None = None
    bounds_abs: float = 0.05
    joints: int = 0
    fits: int = 0
    twisted: bool = False  # Una cara torcida sale arrugada en la malla, siempre dentro de su tolerancia: ni su área ni sus cruces dicen nada
    note: str = ""


@dataclass
class Issue:
    kind: str
    source: str
    detail: str
    family: str = ""
    seconds: float = 0.0

    def row(self) -> dict[str, Any]:
        return {"kind": self.kind, "family": self.family, "detail": self.detail, "seconds": round(self.seconds, 3), "source": self.source}


def part(body: str, name: str = "Prueba") -> str:
    return f'forgedown 1\npart "{name}" {{\n{body}\n}}'


def assembly(body: str, name: str = "Prueba") -> str:
    return f'forgedown 1\nassembly "{name}" {{\n{body}\n}}'


def num(v: float) -> str:
    return f"{v:.4f}".rstrip("0").rstrip(".")


# --- Cuentas de áreas y volúmenes ---------------------------------------------------------------------

def box_volume(a: float, b: float, h: float, r: float = 0.0) -> float:
    return (a * b - (4 - PI) * r * r) * h


def cylinder_volume(d: float, h: float) -> float:
    return PI * (d / 2) ** 2 * h


def cone_volume(d: float, d2: float, h: float) -> float:
    return PI * h / 12 * (d * d + d * d2 + d2 * d2)


def prism_volume(sides: int, across: float, h: float) -> float:
    return sides * (across / 2) ** 2 * math.tan(PI / sides) * h


def slot_volume(length: float, width: float, h: float) -> float:
    return ((length - width) * width + PI * (width / 2) ** 2) * h


def sphere_volume(d: float) -> float:
    return 4 / 3 * PI * (d / 2) ** 3


def rect_area(a: float, b: float, r: float = 0.0) -> float:
    return a * b - (4 - PI) * r * r


def polygon_area(sides: int, across: float) -> float:
    return sides * (across / 2) ** 2 * math.tan(PI / sides)


def capsule_area(length: float, width: float) -> float:
    return (length - width) * width + PI * (width / 2) ** 2


def bend_cross(radius: float, thickness: float, length: float, angle: float) -> float:
    theta = math.radians(angle)
    return theta / 2 * ((radius + thickness) ** 2 - radius**2) + length * thickness


# --- Generadores --------------------------------------------------------------------------------------

def _pick_sizes(r: random.Random, lo: float = 18.0, hi: float = 90.0) -> tuple[float, float, float]:
    return round(r.uniform(lo, hi), 2), round(r.uniform(lo * 0.7, hi * 0.8), 2), round(r.uniform(5.0, 22.0), 2)


def gen_primitive(seed: int, index: int) -> Design:
    r = random.Random(seed * 1_000_003 + index * 97 + 11)
    kind = r.choice(["box", "box_r", "cylinder", "cone", "prism", "slot", "sphere", "profile", "revolve"])
    ox, oy, oz = round(r.uniform(-30, 30), 2), round(r.uniform(-25, 25), 2), round(r.uniform(-8, 8), 2)
    at = f"at [{num(ox)}, {num(oy)}, {num(oz)}] mm"
    body, vol, probes, labels = "", 0.0, [], []
    size: tuple[float, float, float] | None = None
    if kind == "box":
        a, b, h = _pick_sizes(r)
        body = f"b = add box [{num(a)}, {num(b)}, {num(h)}] mm {at}"
        vol = a * b * h
        size = (a, b, h)
        probes = [
            {"step": "b", "label": "top", "geom": "PLANE", "normal": [0, 0, 1], "point": [ox, oy, oz + h]},
            {"step": "b", "label": "bottom", "geom": "PLANE", "normal": [0, 0, -1], "point": [ox, oy, oz]},
            {"step": "b", "label": "right", "geom": "PLANE", "normal": [1, 0, 0], "point": [ox + a / 2, oy, oz + h / 2]},
            {"step": "b", "label": "left", "geom": "PLANE", "normal": [-1, 0, 0], "point": [ox - a / 2, oy, oz + h / 2]},
            {"step": "b", "label": "back", "geom": "PLANE", "normal": [0, 1, 0], "point": [ox, oy + b / 2, oz + h / 2]},
            {"step": "b", "label": "front", "geom": "PLANE", "normal": [0, -1, 0], "point": [ox, oy - b / 2, oz + h / 2]},
        ]
        labels = [("b", "top"), ("b", "side[0]"), ("b", "sides"), ("b", "start"), ("b", "end")]
    elif kind == "box_r":
        a, b, h = _pick_sizes(r)
        rad = round(min(a, b) * r.uniform(0.05, 0.22), 2)
        body = f"b = add box [{num(a)}, {num(b)}, {num(h)}] mm r {num(rad)} mm {at}"
        vol = box_volume(a, b, h, rad)
        size = (a, b, h)
        probes = [
            {"step": "b", "label": "top", "geom": "PLANE", "normal": [0, 0, 1], "point": [ox, oy, oz + h]},
            {"step": "b", "label": "side[0]", "geom": "PLANE", "normal": [0, -1, 0], "point": [ox, oy - b / 2, oz + h / 2]},
        ]
        labels = [("b", "top"), ("b", "corner[0]"), ("b", "side[0]")]
    elif kind == "cylinder":
        d, _, h = _pick_sizes(r)
        d = round(d * 0.7, 2)
        body = f"b = add cylinder d {num(d)} mm h {num(h)} mm {at}"
        vol = cylinder_volume(d, h)
        size = (d, d, h)
        probes = [
            {"step": "b", "label": "top", "geom": "PLANE", "normal": [0, 0, 1], "point": [ox, oy, oz + h]},
            {"step": "b", "label": "side", "geom": "CYLINDER", "radius": d / 2},
            {"step": "b", "label": "bottom", "geom": "PLANE", "normal": [0, 0, -1], "point": [ox, oy, oz]},
        ]
        labels = [("b", "top"), ("b", "bottom"), ("b", "side"), ("b", "sides")]
    elif kind == "cone":
        d = round(r.uniform(20, 60), 2)
        d2 = round(d * r.uniform(0.25, 0.8), 2)
        h = round(r.uniform(8, 35), 2)
        body = f"b = add cone d {num(d)} mm d2 {num(d2)} mm h {num(h)} mm {at}"
        vol = cone_volume(d, d2, h)
        size = (max(d, d2), max(d, d2), h)
        probes = [{"step": "b", "label": "top", "geom": "PLANE", "normal": [0, 0, 1], "point": [ox, oy, oz + h]}]
        labels = [("b", "top"), ("b", "bottom"), ("b", "side")]
    elif kind == "prism":
        sides = r.randint(3, 8)
        across = round(r.uniform(16, 52), 2)
        h = round(r.uniform(5, 20), 2)
        body = f"b = add prism sides {sides} across {num(across)} mm h {num(h)} mm {at}"
        vol = prism_volume(sides, across, h)
        labels = [("b", "top"), ("b", "bottom"), ("b", "sides")]
    elif kind == "slot":
        width = round(r.uniform(8, 22), 2)
        length = round(width + r.uniform(10, 50), 2)
        h = round(r.uniform(5, 18), 2)
        body = f"b = add slot length {num(length)} mm width {num(width)} mm h {num(h)} mm {at}"
        vol = slot_volume(length, width, h)
        size = (length, width, h)
        labels = [("b", "top"), ("b", "bottom"), ("b", "sides")]
    elif kind == "sphere":
        d = round(r.uniform(16, 60), 2)
        h = 0.0
        # La esfera se centra en `at` y no usa h en su forma; se da igual porque `add` lo pide en algunas versiones.
        body = f"b = add sphere {num(d)} mm {at}"
        vol = sphere_volume(d)
        size = (d, d, d)
        labels = [("b", "sides"), ("b", "side")]
    elif kind == "profile":
        a, b, h = _pick_sizes(r, 22, 65)
        rad = round(min(a, b) * 0.18, 2)
        pts = [[0, 0], [a, 0], [a, b], [0, b, rad]]
        body = f"b = add profile {[[round(x, 2) for x in p] for p in pts]} mm h {num(h)} mm at [{num(ox)}, {num(oy)}, {num(oz)}] mm"
        # El perfil se centra en x,y al levantarse; el chaflán es en el punto (0, b) y es convexo de 90°.
        vol = (a * b - (1 - PI / 4) * rad * rad) * h
        size = (a, b, h)
        labels = [("b", "top"), ("b", "bottom"), ("b", "side[0]"), ("b", "sides")]
    else:  # revolve de un cilindro: el contorno va sobre el eje [radio, alto]
        rad = round(r.uniform(6, 22), 2)
        h = round(r.uniform(8, 32), 2)
        body = f"b = add revolve [[0, 0], [{num(rad)}, 0], [{num(rad)}, {num(h)}], [0, {num(h)}]] mm {at}"
        vol = PI * rad * rad * h
        size = (2 * rad, 2 * rad, h)
        labels = [("b", "sides")]
    d = Design(part(body), "primitives", expected_volume=vol, probes=probes, labels=labels, expected_size=size)
    return d


def gen_boolean(seed: int, index: int) -> Design:
    """Una caja o cilindro con un corte, un taladro, una copia o un empuje cuya cuenta es exacta."""
    r = random.Random(seed * 1_000_003 + index * 97 + 23)
    op = r.choice(["hole", "hole_blind", "cut_box", "cut_cyl", "side_hole", "push", "hollow", "repeat", "spin", "mirror", "resize", "remove"])
    if op == "hollow":
        a, b, h = round(r.uniform(36, 70), 2), round(r.uniform(28, 55), 2), round(r.uniform(16, 30), 2)
        w = round(min(a, b) * r.uniform(0.08, 0.18), 2)
        body = (f"b = add box [{num(a)}, {num(b)}, {num(h)}] mm at [0, 0, 0]\n"
                f"v = hollow {num(w)} mm open b.top")
        vol = a * b * h - (a - 2 * w) * (b - 2 * w) * (h - w)
        probes = [{"step": "b", "label": "top", "geom": "PLANE", "normal": [0, 0, 1], "point": [0, 0, h]}]
        return Design(part(body), "primitives", expected_volume=vol, probes=probes,
                      labels=[("b", "top"), ("v", "new")])
    if op == "repeat":
        a, b, h = round(r.uniform(45, 80), 2), round(r.uniform(28, 55), 2), round(r.uniform(8, 20), 2)
        d = round(r.uniform(5, 9), 2)
        step = round(d + r.uniform(4, 10), 2)
        body = (f"b = add box [{num(a)}, {num(b)}, {num(h)}] mm at [0, 0, 0]\n"
                f"p = add cylinder d {num(d)} mm h {num(d * 0.8)} mm on b.top at [-{num(step)}, 0] mm\n"
                f"m = repeat p by [{num(step)}, 0, 0] mm count 3")
        vol = a * b * h + 3 * cylinder_volume(d, d * 0.8)
        probes = [{"step": "m", "label": "[1].top", "geom": "PLANE", "normal": [0, 0, 1], "point": [0, 0, h + d * 0.8]}]
        return Design(part(body), "primitives", expected_volume=vol, probes=probes,
                      labels=[("b", "top"), ("m", "[2].side")])
    if op == "spin":
        d0, h0 = round(r.uniform(50, 80), 2), round(r.uniform(5, 12), 2)
        r_hole = round(r.uniform(2.0, 3.4), 2)
        rad = round(d0 * r.uniform(0.22, 0.3), 2)
        body = (f"disco = add cylinder d {num(d0)} mm h {num(h0)} mm at [0, 0, 0]\n"
                f"tal = hole {num(r_hole)} mm on disco.top at [{num(rad)}, 0] mm\n"
                f"mas = spin tal count 4")
        vol = cylinder_volume(d0, h0) - 4 * cylinder_volume(r_hole, h0)
        return Design(part(body), "primitives", expected_volume=vol,
                      labels=[("disco", "top"), ("tal", "side"), ("mas", "[1].side")])
    if op == "mirror":
        a, b, h = round(r.uniform(30, 60), 2), round(r.uniform(20, 40), 2), round(r.uniform(8, 18), 2)
        d = round(r.uniform(5, 10), 2)
        x = round(a * 0.3, 2)
        body = (f"b = add box [{num(a)}, {num(b)}, {num(h)}] mm at [0, 0, 0]\n"
                f"o = add cylinder d {num(d)} mm h {num(d)} mm on b.top at [{num(x)}, 0] mm\n"
                f"m = mirror o across yz")
        vol = a * b * h + 2 * cylinder_volume(d, d)
        probes = [{"step": "m", "label": "top", "geom": "PLANE", "normal": [0, 0, 1], "point": [-x, 0, h + d]}]
        return Design(part(body), "primitives", expected_volume=vol, probes=probes, labels=[("m", "top")])
    if op == "push":
        a, b, h = round(r.uniform(28, 60), 2), round(r.uniform(20, 45), 2), round(r.uniform(8, 22), 2)
        by = round(r.uniform(-min(4, h * 0.3), 8), 2)
        if abs(by) < 0.5:
            by = 2.0
        body = f"b = add box [{num(a)}, {num(b)}, {num(h)}] mm at [0, 0, 0]\np = push b.top by {num(by)} mm"
        vol = a * b * (h + by)
        probes = [{"step": "b", "label": "top", "geom": "PLANE", "normal": [0, 0, 1], "point": [0, 0, h + by]}]
        return Design(part(body), "primitives", expected_volume=vol, probes=probes,
                      labels=[("b", "top"), ("p", "new")])
    if op == "resize":
        a, b, h = round(r.uniform(35, 70), 2), round(r.uniform(25, 50), 2), round(r.uniform(8, 18), 2)
        d1 = round(r.uniform(4, 8), 2)
        d2 = round(d1 + r.uniform(1, 4), 2)
        if d2 > min(a, b) * 0.4:
            d2 = min(a, b) * 0.4
        body = (f"b = add box [{num(a)}, {num(b)}, {num(h)}] mm at [0, 0, 0]\n"
                f"h1 = hole {num(d1)} mm on b.top at [0, 0] mm\n"
                f"h2 = resize h1.side d {num(d2)} mm")
        vol = a * b * h - cylinder_volume(d2, h)
        probes = [{"step": "h2", "label": "new", "geom": "CYLINDER", "radius": d2 / 2}]
        return Design(part(body), "primitives", expected_volume=vol, probes=probes,
                      labels=[("h2", "new"), ("b", "top")])
    if op == "remove":
        a, b, h = round(r.uniform(35, 70), 2), round(r.uniform(25, 50), 2), round(r.uniform(8, 18), 2)
        d = round(r.uniform(4, 8), 2)
        body = (f"b = add box [{num(a)}, {num(b)}, {num(h)}] mm at [0, 0, 0]\n"
                f"h1 = hole {num(d)} mm on b.top at [0, 0] mm\n"
                f"fuera = remove h1.side")
        vol = a * b * h
        return Design(part(body), "primitives", expected_volume=vol,
                      labels=[("b", "top")])
    # Caja con agujero o corte interior.
    a, b, h = _pick_sizes(r, 36, 75)
    a, b = max(a, 34), max(b, 28)
    h = max(h, 10)
    ox, oy, oz = round(r.uniform(-15, 15), 2), round(r.uniform(-12, 12), 2), round(r.uniform(-4, 4), 2)
    at = f"at [{num(ox)}, {num(oy)}, {num(oz)}] mm"
    margin = min(a, b) * 0.12
    if op in ("hole", "hole_blind"):
        d = round(min(a, b) * r.uniform(0.12, 0.3), 2)
        lx = round(r.uniform(-(a / 2 - d / 2 - margin), a / 2 - d / 2 - margin), 2)
        ly = round(r.uniform(-(b / 2 - d / 2 - margin), b / 2 - d / 2 - margin), 2)
        x, y = round(ox + lx, 2), round(oy + ly, 2)
        extra = "" if op == "hole" else f" depth {num(h * 0.55)} mm"
        removed = cylinder_volume(d, h if op == "hole" else h * 0.55)
        body = f"b = add box [{num(a)}, {num(b)}, {num(h)}] mm {at}\nh = hole {num(d)} mm on b.top at [{num(lx)}, {num(ly)}] mm{extra}"
        vol = a * b * h - removed
        probes = [{"step": "b", "label": "top", "geom": "PLANE", "normal": [0, 0, 1], "point": [ox, oy, oz + h]},
                  {"step": "h", "label": "side", "geom": "CYLINDER", "radius": d / 2}]
        if op == "hole_blind":
            probes.append({"step": "h", "label": "end", "geom": "PLANE", "normal": [0, 0, 1], "point": [x, y, oz + h - h * 0.55]})
        return Design(part(body), "primitives", expected_volume=vol, probes=probes,
                      labels=[("b", "top"), ("h", "side")] + ([] if op == "hole" else [("h", "end")]))
    if op in ("cut_box", "cut_cyl"):
        if op == "cut_box":
            dx = round(a * r.uniform(0.18, 0.3), 2)
            dy = round(b * r.uniform(0.18, 0.3), 2)
            lx = round(r.uniform(-(a - dx) * 0.25, (a - dx) * 0.25), 2)
            ly = round(r.uniform(-(b - dy) * 0.25, (b - dy) * 0.25), 2)
            body = f"b = add box [{num(a)}, {num(b)}, {num(h)}] mm {at}\nc = cut box [{num(dx)}, {num(dy)}, {num(h + 2)}] mm on b.top at [{num(lx)}, {num(ly)}] mm"
            vol = a * b * h - dx * dy * h
            probes = [{"step": "c", "label": "side[0]", "geom": "PLANE"}]
            return Design(part(body), "primitives", expected_volume=vol, probes=probes,
                          labels=[("b", "top"), ("c", "side[0]"), ("c", "sides")])
        d = round(min(a, b) * r.uniform(0.15, 0.28), 2)
        lx = round(r.uniform(-(a / 2 - d / 2 - margin), a / 2 - d / 2 - margin), 2)
        ly = round(r.uniform(-(b / 2 - d / 2 - margin), b / 2 - d / 2 - margin), 2)
        body = f"b = add box [{num(a)}, {num(b)}, {num(h)}] mm {at}\nc = cut cylinder d {num(d)} mm h {num(h + 2)} mm on b.top at [{num(lx)}, {num(ly)}] mm"
        vol = a * b * h - cylinder_volume(d, h)
        probes = [{"step": "c", "label": "side", "geom": "CYLINDER", "radius": d / 2}]
        return Design(part(body), "primitives", expected_volume=vol, probes=probes,
                      labels=[("b", "top"), ("c", "side")])
    # Taladro lateral que atraviesa la caja por una cara.
    d = round(min(a, b, h) * r.uniform(0.25, 0.4), 2)
    z = round(oz + h * 0.5, 2)
    y = round(oy + r.uniform(-b * 0.12, b * 0.12), 2)
    body = f"b = add box [{num(a)}, {num(b)}, {num(h)}] mm {at}\nc = cut cylinder d {num(d)} mm h {num(a + 2)} mm at [{num(ox - a / 2 - 1)}, {num(y)}, {num(z)}] mm dir x"
    vol = a * b * h - PI * (d / 2) ** 2 * a
    probes = [{"step": "c", "label": "side", "geom": "CYLINDER", "radius": d / 2}]
    return Design(part(body), "primitives", expected_volume=vol, probes=probes,
                  labels=[("b", "top"), ("c", "side")])


def gen_drawing(seed: int, index: int) -> Design:
    r = random.Random(seed * 1_000_003 + index * 97 + 31)
    mode = r.choice(["rect", "rect_r", "circle", "polygon", "capsule", "trace", "join", "minus", "common", "fillet", "offset_out", "offset_in", "revolve", "svg", "repeated"])
    h = round(r.uniform(2, 12), 2)
    _extra_body, _extra_vol, probes, labels = "", 0.0, [], []
    if mode == "rect":
        a, b = round(r.uniform(30, 90), 2), round(r.uniform(20, 70), 2)
        body = f"a = rect [{num(a)}, {num(b)}] mm\np = add a h {num(h)} mm at [0, 0, 0]"
        vol = a * b * h
        labels = [("p", "a.side[0]"), ("p", "top")]
    elif mode == "rect_r":
        a, b = round(r.uniform(30, 90), 2), round(r.uniform(20, 70), 2)
        rad = round(min(a, b) * r.uniform(0.08, 0.22), 2)
        body = f"a = rect [{num(a)}, {num(b)}] mm r {num(rad)} mm\np = add a h {num(h)} mm at [0, 0, 0]"
        vol = rect_area(a, b, rad) * h
        labels = [("p", "a.corner[0]")]
    elif mode == "circle":
        d = round(r.uniform(16, 70), 2)
        body = f"a = circle d {num(d)} mm\np = add a h {num(h)} mm at [0, 0, 0]"
        vol = PI * (d / 2) ** 2 * h
        probes = [{"step": "p", "label": "a.side[0]", "geom": "CYLINDER", "radius": d / 2}]
        labels = [("p", "a.side[0]")]
    elif mode == "polygon":
        sides = r.randint(3, 9)
        across = round(r.uniform(16, 60), 2)
        body = f"a = polygon sides {sides} across {num(across)} mm\np = add a h {num(h)} mm at [0, 0, 0]"
        vol = polygon_area(sides, across) * h
        labels = [("p", "a.side[0]")]
    elif mode == "capsule":
        width = round(r.uniform(8, 24), 2)
        length = round(width + r.uniform(12, 40), 2)
        body = f"a = capsule length {num(length)} mm width {num(width)} mm\np = add a h {num(h)} mm at [0, 0, 0]"
        vol = capsule_area(length, width) * h
        labels = [("p", "a.side[0]")]
    elif mode == "trace":
        a, b = round(r.uniform(30, 70), 2), round(r.uniform(20, 50), 2)
        rad = round(min(a, b) * 0.18, 2)
        body = (f"a = trace [[0, 0], [{num(a)}, 0], [{num(a)}, {num(b)}, {num(rad)}], [0, {num(b)}]] mm\n"
                f"p = add a h {num(h)} mm at [0, 0, 0]")
        vol = (a * b - (1 - PI / 4) * rad * rad) * h
        labels = [("p", "a.side[0]")]
    elif mode == "join":
        a, b = round(r.uniform(40, 80), 2), round(r.uniform(24, 50), 2)
        d = round(min(b * 0.8, 20), 2)
        body = (f"cuerpo = rect [{num(a)}, {num(b)}] mm\n"
                f"oreja = circle d {num(d)} mm at [{num(a / 2)}, 0] mm\n"
                f"a = join cuerpo oreja\np = add a h {num(h)} mm at [0, 0, 0]")
        vol = (a * b + PI * (d / 2) ** 2 / 2) * h
        labels = [("p", "cuerpo.side[0]"), ("p", "oreja.side[0]")]
    elif mode == "minus":
        a, b = round(r.uniform(40, 80), 2), round(r.uniform(24, 50), 2)
        d = round(min(a, b) * r.uniform(0.2, 0.4), 2)
        x = round(r.uniform(-a * 0.2, a * 0.2), 2)
        y = round(r.uniform(-b * 0.2, b * 0.2), 2)
        body = (f"cuerpo = rect [{num(a)}, {num(b)}] mm\n"
                f"hueco = circle d {num(d)} mm at [{num(x)}, {num(y)}] mm\n"
                f"a = minus cuerpo hueco\np = add a h {num(h)} mm at [0, 0, 0]")
        vol = (a * b - PI * (d / 2) ** 2) * h
        probes = [{"step": "p", "label": "hueco.side[0]", "geom": "CYLINDER", "radius": d / 2}]
        labels = [("p", "hueco.side[0]")]
    elif mode == "common":
        a, b = round(r.uniform(40, 70), 2), round(r.uniform(24, 46), 2)
        shift = round(a * r.uniform(0.15, 0.3), 2)
        body = (f"x = rect [{num(a)}, {num(b)}] mm\n"
                f"y = rect [{num(a)}, {num(b)}] mm at [{num(shift)}, 0] mm\n"
                f"a = common x y\np = add a h {num(h)} mm at [0, 0, 0]")
        vol = (a - shift) * b * h
        labels = [("p", "x.side[1]"), ("p", "y.side[3]")]
    elif mode == "fillet":
        a, b = round(r.uniform(40, 80), 2), round(r.uniform(24, 50), 2)
        rad = round(min(a, b) * r.uniform(0.1, 0.22), 2)
        body = (f"cuerpo = rect [{num(a)}, {num(b)}] mm\n"
                f"a = fillet cuerpo {num(rad)} mm\np = add a h {num(h)} mm at [0, 0, 0]")
        vol = rect_area(a, b, rad) * h
        labels = [("p", "a.corner[0]")]
    elif mode in ("offset_out", "offset_in"):
        a, b = round(r.uniform(40, 80), 2), round(r.uniform(26, 55), 2)
        if mode == "offset_out":
            off = round(min(a, b) * r.uniform(0.05, 0.14), 2)
            body = f"cuerpo = rect [{num(a)}, {num(b)}] mm\nb = offset cuerpo by {num(off)} mm\np = add b h {num(h)} mm at [0, 0, 0]"
            vol = (a * b + 2 * off * (a + b) + PI * off * off) * h
        else:
            off = round(min(a, b) * r.uniform(0.05, 0.14), 2)
            body = f"cuerpo = rect [{num(a)}, {num(b)}] mm\nb = offset cuerpo by -{num(off)} mm\np = add b h {num(h)} mm at [0, 0, 0]"
            vol = (a - 2 * off) * (b - 2 * off) * h
        labels = [("p", "b.corner[0]") if mode == "offset_out" else ("p", "cuerpo.side[0]")]
    elif mode == "revolve":
        ri = round(r.uniform(3, 8), 2)
        ro = ri + round(r.uniform(2, 8), 2)
        hh = round(r.uniform(6, 20), 2)
        body = (f"a = rect [{num(ro - ri)}, {num(hh)}] mm at [{num((ro + ri) / 2)}, {num(hh / 2)}] mm\n"
                f"p = add revolve a at [0, 0, 0]")
        vol = PI * (ro * ro - ri * ri) * hh
        labels = [("p", "sides")]
    elif mode == "svg":
        a, b = round(r.uniform(20, 60), 2), round(r.uniform(15, 40), 2)
        body = f'a = svg "M 0 0 L {num(a)} 0 L {num(a)} {num(b)} L 0 {num(b)} Z"\np = add a h {num(h)} mm at [0, 0, 0]'
        vol = a * b * h
        labels = [("p", "a.side[0]")]
    else:  # repeated
        a, b = round(r.uniform(60, 95), 2), round(r.uniform(30, 55), 2)
        d = round(r.uniform(6, 12), 2)
        sep = round(a * 0.25, 2)
        body = (f"cuerpo = rect [{num(a)}, {num(b)}] mm\n"
                f"h = circle d {num(d)} mm at [[-{num(sep)}, 0], [{num(sep)}, 0]] mm\n"
                f"a = minus cuerpo h\np = add a h {num(h)} mm at [0, 0, 0]")
        vol = (a * b - 2 * PI * (d / 2) ** 2) * h
        labels = [("p", "h[1].side[0]")]
    return Design(part(body), "drawings", expected_volume=vol, probes=probes, labels=labels, volume_rel=1e-5)


def gen_sweep(seed: int, index: int) -> Design:
    r = random.Random(seed * 1_000_003 + index * 97 + 41)
    mode = r.choice(["tube", "tube_hollow", "tube_bent", "sweep_bar", "sweep_drawing", "coil", "tube_closed"])
    if mode in ("tube", "tube_hollow"):
        d = round(r.uniform(5, 14), 2)
        length = round(r.uniform(20, 80), 2)
        hole = round(d * r.uniform(0.35, 0.65), 2) if mode == "tube_hollow" else None
        body = f"t = add tube [[0, 0, 0], [0, 0, {num(length)}]] mm d {num(d)} mm" + (f" hole {num(hole)} mm" if hole else "") + " at [0, 0, 0]"
        vol = (PI * (d / 2) ** 2 - (PI * (hole / 2) ** 2 if hole else 0)) * length
        labels = [("t", "start"), ("t", "end"), ("t", "sides"), ("t", "side[0]")] + ([("t", "bore")] if hole else [])
        return Design(part(body), "sweeps", expected_volume=vol, labels=labels, volume_rel=1e-3)
    if mode == "tube_bent":
        d = round(r.uniform(5, 10), 2)
        bend = round(d + r.uniform(4, 14), 2)
        l1 = round(bend * 2 + r.uniform(8, 30), 2)
        l2 = round(bend * 2 + r.uniform(8, 30), 2)
        body = f"t = add tube [[0, 0, 0], [0, 0, {num(l1)}], [{num(l2)}, 0, {num(l1)}]] mm d {num(d)} mm bend {num(bend)} mm at [0, 0, 0]"
        axis = l1 + l2 - 2 * bend + PI * bend / 2
        vol = PI * (d / 2) ** 2 * axis
        labels = [("t", "start"), ("t", "end"), ("t", "side[0]"), ("t", "side[1]"), ("t", "side[2]")]
        probes = [{"step": "t", "label": "start", "geom": "PLANE", "normal": [0, 0, -1], "point": [0, 0, 0]}]
        return Design(part(body), "sweeps", expected_volume=vol, labels=labels, probes=probes, volume_rel=1e-3)
    if mode == "tube_closed":
        d = round(r.uniform(5, 9), 2)
        side = round(r.uniform(32, 60), 2)
        bend = round(d + r.uniform(4, 10), 2)
        if side < 2 * bend + 8:
            side = 2 * bend + 12
        p = [[0, 0, 0], [side, 0, 0], [side, 0, side], [0, 0, side], [0, 0, 0]]
        body = f"t = add tube {p} mm d {num(d)} mm bend {num(bend)} mm at [0, 0, 0]"
        axis = 4 * side - 8 * bend + 2 * PI * bend
        vol = PI * (d / 2) ** 2 * axis
        return Design(part(body), "sweeps", expected_volume=vol, labels=[("t", "sides"), ("t", "side[0]")], volume_rel=1e-3)
    if mode == "sweep_bar":
        w = round(r.uniform(4, 12), 2)
        t = round(r.uniform(3, 9), 2)
        length = round(r.uniform(20, 70), 2)
        pts = [[-w / 2, -t / 2], [w / 2, -t / 2], [w / 2, t / 2], [-w / 2, t / 2]]
        body = f"b = add sweep {pts} mm path [[0, 0, 0], [0, 0, {num(length)}]] mm at [0, 0, 0]"
        vol = w * t * length
        labels = [("b", "start"), ("b", "end"), ("b", "side[0]")]
        return Design(part(body), "sweeps", expected_volume=vol, labels=labels, volume_rel=1e-3)
    if mode == "sweep_drawing":
        w = round(r.uniform(5, 12), 2)
        t = round(r.uniform(4, 10), 2)
        length = round(r.uniform(20, 70), 2)
        body = f"sec = rect [{num(w)}, {num(t)}] mm\nb = add sweep sec path [[0, 0, 0], [0, 0, {num(length)}]] mm at [0, 0, 0]"
        vol = w * t * length
        labels = [("b", "start"), ("b", "end"), ("b", "sides")]
        return Design(part(body), "sweeps", expected_volume=vol, labels=labels, volume_rel=1e-3)
    # coil pequeño
    d = round(r.uniform(14, 24), 2)
    wire = round(r.uniform(1.5, 2.5), 2)
    turns = round(r.uniform(1.5, 3.5), 2)
    pitch = round(wire + r.uniform(1.5, 3.0), 2)
    body = f"m = add coil {num(d)} mm pitch {num(pitch)} mm turns {num(turns)} wire {num(wire)} mm at [0, 0, 0]"
    vol = PI * (wire / 2) ** 2 * turns * math.hypot(PI * (d - wire), pitch)
    return Design(part(body), "sweeps", expected_volume=vol, labels=[("m", "start"), ("m", "end"), ("m", "side[0]")], volume_rel=5e-3)


def strand_profile(r: random.Random) -> tuple[str, float, float]:
    """Un perfil de strand, su área a mano y lo que sobresale del recorrido."""
    kind = r.choice(["round", "tube", "flat", "oval", "square", "rect", "hex", "dshape", "channel", "angle", "rope", "profile"])
    w, t = round(r.uniform(5, 14), 2), round(r.uniform(1.5, 4.5), 2)
    if kind == "round":
        return f"round d {num(t)} mm", PI * t * t / 4, t / 2
    if kind == "tube":
        wall = round(w * r.uniform(0.1, 0.35), 2)
        return f"tube d {num(w)} mm wall {num(wall)} mm", PI * wall * (w - wall), w / 2
    if kind == "flat":
        c = round(t * r.uniform(0.1, 0.45), 2)
        return f"flat wide {num(w)} mm thick {num(t)} mm r {num(c)} mm", rect_area(w, t, c), math.hypot(w, t) / 2
    if kind == "oval":
        t += 2  # Más fino, la malla de prueba se come un 3 % de su grosor
        return f"oval wide {num(w)} mm thick {num(t)} mm", PI * w * t / 4, w / 2
    if kind == "square":
        return f"square wide {num(t)} mm", t * t, t * 0.71
    if kind == "rect":
        return f"rect wide {num(w)} mm thick {num(t)} mm", w * t, math.hypot(w, t) / 2
    if kind == "hex":
        return f"hex wide {num(w)} mm", polygon_area(6, w), w * 0.58
    if kind == "dshape":
        high = round(w * r.uniform(0.55, 1.2), 2)
        return f"dshape wide {num(w)} mm high {num(high)} mm", w * (high - w / 2) + PI * w * w / 8, max(w, high)
    wall = round(r.uniform(0.8, 1.6), 2)
    if kind == "channel":
        return f"channel wide {num(w)} mm high {num(t + 2)} mm wall {num(wall)} mm", w * wall + 2 * (t + 2 - wall) * wall, math.hypot(w, t + 2)
    if kind == "angle":
        return f"angle wide {num(w)} mm high {num(t + 2)} mm wall {num(wall)} mm", w * wall + (t + 2 - wall) * wall, math.hypot(w, t + 2)
    if kind == "rope":  # Sin cuenta a mano: los cabos se meten uno en otro
        return f"rope d {num(w)} mm strands {r.randint(2, 6)} pitch {num(w * r.uniform(3, 5))} mm", 0.0, w / 2
    return "profile mi", 0.0, w / 2


def gen_strand(seed: int, index: int) -> Design:
    r = random.Random(seed * 1_000_003 + index * 97 + 43)
    said, area, reach = strand_profile(r)
    pre = ""
    if said == "profile mi":
        w, t = (float(x) for x in (round(reach * 1.6, 2), round(reach * 0.9, 2)))
        pre = f"f = rect [{num(w)}, {num(t)}] mm r 0.5 mm\ng = circle d 1 mm\nmi = minus f g\n"
        area, reach = rect_area(w, t, 0.5) - PI * 0.25, math.hypot(w, t) / 2
    mode = r.choice(["line", "arc", "ring", "corner", "free", "taper"])
    length, extra = None, ""
    if mode in ("line", "taper"):
        length = round(r.uniform(20, 70), 2)
        a, e = math.radians(r.uniform(0, 360)), math.radians(r.uniform(-80, 80))
        points = [(0.0, 0.0, 0.0), (length * math.cos(a) * math.cos(e), length * math.sin(a) * math.cos(e), length * math.sin(e))]
        if mode == "taper":
            d, d2 = round(r.uniform(4, 12), 2), round(r.uniform(4, 12), 2)
            said, pre, area = f"round d [{num(d)}, {num(d2)}] mm", "", cone_volume(d, d2, length) / length
        elif "rope" not in said and r.random() < 0.4:
            extra = f" twist {num(r.uniform(-200, 200))} deg"
    elif mode in ("arc", "ring"):
        radius = round(reach * r.uniform(2.5, 5) + 4, 2)
        turn = 2 * PI if mode == "ring" else math.radians(r.uniform(40, 270))
        n = r.randint(4, 6) if mode == "ring" else r.randint(3, 5)
        points = [(radius * math.cos(turn * i / (n if mode == "ring" else n - 1)), radius * math.sin(turn * i / (n if mode == "ring" else n - 1)), 0.0) for i in range(n)]
        length, extra = radius * turn, " closed" if mode == "ring" else ""
    elif mode == "corner":
        bend = round(reach * r.uniform(1.3, 2.5) + 1, 2)
        a, b = bend + round(r.uniform(5, 40), 2), bend + round(r.uniform(5, 40), 2)
        points = [(0.0, 0.0, 0.0), (a, 0.0, 0.0), (a, b, 0.0)]
        length, extra = a + b - 2 * bend + PI / 2 * bend, f" bend {num(bend)} mm"
    else:
        step = reach * 4 + 10
        points = [(i * step, r.uniform(-1, 1) * step * 0.6, r.uniform(-1, 1) * step * 0.6) for i in range(r.randint(3, 5))]
    through = ", ".join(f"[{', '.join(num(x) for x in p)}]" for p in points)
    if mode in ("line", "arc") and said.split()[0] in ("round", "flat", "rect", "hex") and length and length > 5 * reach and r.random() < 0.5:
        extra += f" {r.choice(['head', 'tail'])} {r.choice(['round', 'point'])}"
        area = 0.0  # Con una punta ya no es sección × largo
    body = f"{pre}s = add strand {said} through [{through}] mm{extra}"
    vol = area * length if area and length else None
    return Design(part(body), "strands", expected_volume=vol, volume_rel=5e-3, rotatable=False, allow_refusal=mode == "free", twisted="rope" in said or "twist" in extra,
                  labels=[] if mode == "ring" else [("s", "start"), ("s", "end")])


def gen_sheet(seed: int, index: int) -> Design:
    r = random.Random(seed * 1_000_003 + index * 97 + 51)
    w, d = round(r.uniform(55, 110), 2), round(r.uniform(38, 80), 2)
    t = round(r.uniform(1.2, 3.5), 2)
    k = round(r.uniform(0.25, 0.58), 2)
    side_len = {0: w, 1: d, 2: w, 3: d}
    body = f"base = sheet [{num(w)}, {num(d)}] mm thickness {num(t)} mm k {num(k)} at [0, 0, 0]"
    vol = w * d * t
    area = w * d
    labels: list[tuple[str, str]] = [("base", "top"), ("base", "sides")]
    radii: dict[int, float] = {}
    for corner in r.sample([0, 1, 2, 3], r.randint(0, 2)):
        rad = round(r.uniform(1.5, min(4.0, min(w, d) * 0.09)), 2)
        body += f"\nalv{corner} = relief base.side[{(corner - 1) % 4}] & base.side[{corner}] d {num(2 * rad)} mm"
        radii[corner] = rad
        vol -= PI * rad * rad / 4 * t
        area -= PI * rad * rad / 4
        labels.append((f"alv{corner}", "relief"))
    n_bends = r.randint(0, 4)
    sides = r.sample([0, 1, 2, 3], n_bends)
    bent = []
    for i, side in enumerate(sides):
        avail = side_len[side] - radii.get(side, 0.0) - radii.get((side + 1) % 4, 0.0)
        if avail < 12:
            continue
        angle_max = 160.0 if len(sides) == 1 else 90.0
        angle = round(r.uniform(20, angle_max), 2)
        radius = round(r.uniform(max(0.8, 0.7 * t), min(3.5, avail * 0.2)), 2)
        need = radius + 2 * t
        length = round(need + r.uniform(5, 18), 2)
        if length > max(need + 1, side_len[side] * 0.4):
            length = round(max(need + 1, side_len[side] * 0.35), 2)
        if length + 1e-6 < need:
            continue
        width = None
        actual_width = avail
        shift = 0.0
        if r.random() < 0.55:
            width = round(avail * r.uniform(0.45, 0.85), 2)
            room = (avail - width) / 2
            shift = round(r.uniform(-room * 0.85, room * 0.85), 2)
            actual_width = width
        down = " down" if r.random() < 0.3 else ""
        name = f"f{i}"
        bits = [f"{name} = bend base.side[{side}] angle {num(angle)} deg length {num(length)} mm radius {num(radius)} mm"]
        if width is not None:
            bits += [f"width {num(width)} mm", f"shift {num(shift)} mm"]
        body += "\n" + " ".join(bits) + down
        theta = math.radians(angle)
        allowance = theta * (radius + k * t)
        vol += actual_width * bend_cross(radius, t, length, angle)
        area += actual_width * (length + allowance)
        labels += [(name, "outer"), (name, "inner"), (name, "end"), (name, "bend_out"), (name, "bend_in")]
        bent.append((name, actual_width, length))
    if r.random() < 0.6:
        # Un taladro en la base, lejos de los bordes y de las pestañas.
        hd = round(r.uniform(3, 6), 2)
        x = round(r.uniform(-w * 0.18, w * 0.18), 2)
        y = round(r.uniform(-d * 0.18, d * 0.18), 2)
        body += f"\nag = hole {num(hd)} mm on base.top at [{num(x)}, {num(y)}] mm"
        vol -= PI * (hd / 2) ** 2 * t
        area -= PI * (hd / 2) ** 2
        labels.append(("ag", "side"))
    if bent and r.random() < 0.5:
        name, actual_width, length = r.choice(bent)
        hf = round(min(actual_width, length) * r.uniform(0.2, 0.35), 2)
        body += f"\ntf = hole {num(hf)} mm on {name}.outer at [0, 0] mm"
        vol -= PI * (hf / 2) ** 2 * t
        area -= PI * (hf / 2) ** 2
        labels.append(("tf", "side"))
    body += "\nplano = unfold"
    design = Design(part(body), "sheet", expected_volume=vol, labels=labels, rotatable=False, volume_rel=1e-5)
    design.note = f"area={area:.4f}"
    return design


def gen_assembly(seed: int, index: int) -> Design:
    r = random.Random(seed * 1_000_003 + index * 97 + 61)
    mode = r.choice(["stack", "shaft", "revolute", "slider", "cylindrical", "ball", "copies", "coupled", "subassembly"])
    if mode == "stack":
        a, b, h = round(r.uniform(30, 70), 2), round(r.uniform(24, 50), 2), round(r.uniform(8, 16), 2)
        a2, b2, h2 = round(r.uniform(10, 20), 2), round(r.uniform(8, 16), 2), round(r.uniform(5, 15), 2)
        tx, ty = round(r.uniform(-a * 0.2, a * 0.2), 2), round(r.uniform(-b * 0.2, b * 0.2), 2)
        src = f'''piece base "Base" {{
  p = add box [{num(a)}, {num(b)}, {num(h)}] mm at [0, 0, 0]
}}
piece torre "Torre" {{
  p = add box [{num(a2)}, {num(b2)}, {num(h2)}] mm at [0, 0, 0]
}}
place base at [0, 0, 0]
place torre on base.p.top at [{num(tx)}, {num(ty)}] mm'''
        vol = a * b * h + a2 * b2 * h2
        lo = [min(-a / 2, tx - a2 / 2), min(-b / 2, ty - b2 / 2), 0.0]
        hi = [max(a / 2, tx + a2 / 2), max(b / 2, ty + b2 / 2), h + h2]
        probes = [
            {"piece": "base", "step": "p", "label": "top", "geom": "PLANE", "normal": [0, 0, 1], "point": [0, 0, h]},
            {"piece": "torre", "step": "p", "label": "bottom", "geom": "PLANE", "normal": [0, 0, -1], "point": [0, 0, 0]},
        ]
        return Design(assembly(src), "assembly", kind="assembly", expected_volume=vol, probes=probes,
                      labels=[("p", "top")], rotatable=False, bounds=(tuple(lo), tuple(hi)))
    if mode in ("shaft", "revolute", "slider", "cylindrical", "ball"):
        d = round(r.uniform(5, 11), 2)
        length = round(r.uniform(35, 70), 2)
        clearance = round(r.uniform(0.15, 0.45), 2)
        bw = round(d + 12, 2)
        bh = round(r.uniform(10, 20), 2)
        joint = {
            "shaft": "",
            "revolute": "joint giro = revolute eje soporte on eje.cuerpo.side limits -90 deg to 90 deg",
            "slider": "joint desliza = slider eje soporte on eje.cuerpo.side limits 0 mm to 5 mm",
            "cylindrical": "joint giro = cylindrical eje soporte on eje.cuerpo.side limits -45 deg to 45 deg slide 0 mm to 5 mm",
            "ball": "joint rotula = ball eje soporte at [0, 0, 0] limits -30 deg to 30 deg",
        }[mode]
        src = f'''param eje = {num(d)} mm in 4..14
param holgura = {num(clearance)} mm in 0.1..0.6
piece eje "Eje" {{
  cuerpo = add cylinder d eje h {num(length)} mm at [0, 0, 0]
}}
piece soporte "Soporte" {{
  bloque = add box [{num(bw)}, {num(bw)}, {num(bh)}] mm at [0, 0, 0]
  agujero = cut cylinder d eje + 2*holgura h {num(bh + 2)} mm at [0, 0, -1] mm
}}
place eje at [0, 0, 0]
place soporte on axis eje.cuerpo.side
fit encaje = eje.cuerpo.side in soporte.agujero.side kind turn clearance holgura
{joint}'''
        vol = cylinder_volume(d, length) + bw * bw * bh - cylinder_volume(d + 2 * clearance, bh)
        return Design(assembly(src), "assembly", kind="assembly", expected_volume=vol,
                      labels=[("agujero", "side")], rotatable=False, joints=0 if mode == "shaft" else 1, fits=1)
    if mode == "copies":
        n = r.choice([2, 3, 4])
        a, b, h = round(r.uniform(40, 80), 2), round(r.uniform(30, 60), 2), round(r.uniform(6, 12), 2)
        pd = round(r.uniform(6, 12), 2)
        ph = round(r.uniform(8, 18), 2)
        radius = round(r.uniform(a * 0.32, a * 0.42), 2)
        src = f'''piece base "Base" {{
  p = add cylinder d {num(a)} mm h {num(h)} mm at [0, 0, 0]
}}
piece pata "Pata" {{
  p = add cylinder d {num(pd)} mm h {num(ph)} mm at [0, 0, 0]
}}
place base at [0, 0, 0]
place pata on base.p.top at ring({num(radius)} mm, {n}, 30 deg)'''
        vol = cylinder_volume(a, h) + n * cylinder_volume(pd, ph)
        return Design(assembly(src), "assembly", kind="assembly", expected_volume=vol,
                      labels=[("p", "side")], rotatable=False)
    if mode == "subassembly":
        d1, d2 = round(r.uniform(8, 14), 2), round(r.uniform(8, 14), 2)
        src = f'''assembly par "Par" {{
  param d = 10 mm in 5..20
  piece a "A" {{ c = add box [d, d, 4] mm at [0, 0, 0] }}
  piece b "B" {{ c = add box [d / 2, d / 2, 3] mm at [0, 0, 0] }}
  place a at [0, 0, 0]
  place b on a.c.top at [0, 0]
  joint f = fixed a b
}}
assembly "Prueba" {{
  piece base "Base" {{ c = add box [80, 30, 4] mm at [0, 0, 0] }}
  use p1 = par d {num(d1)} mm
  use p2 = par d {num(d2)} mm
  place base at [0, 0, 0]
  place p1 on base.c.top at [-20 mm, 0]
  place p2 on base.c.top at [25 mm, 0]
  joint g = fixed base p1.a
}}'''
        vol = 80 * 30 * 4 + d1 * d1 * 4 + (d1 / 2) ** 2 * 3 + d2 * d2 * 4 + (d2 / 2) ** 2 * 3
        return Design(f"forgedown 1\n{src}", "assembly", kind="assembly", expected_volume=vol,
                      labels=[], rotatable=False, joints=3, bounds=((-40, -15, 0), (40, 15, 11)))
    # Dos piezas con una unión fija y un encaje de holgura cero (mismo eje y mismo radio).
    d = round(r.uniform(6, 10), 2)
    bh = round(r.uniform(10, 16), 2)
    length = round(r.uniform(30, 55), 2)
    src = f'''param eje = {num(d)} mm in 4..14
piece eje "Eje" {{
  cuerpo = add cylinder d eje h {num(length)} mm at [0, 0, 0]
}}
piece tope "Tope" {{
  bloque = add box [{num(d + 14)}, {num(d + 14)}, {num(bh)}] mm at [0, 0, 0]
  agujero = cut cylinder d eje h {num(bh + 2)} mm at [0, 0, -1] mm
}}
place eje at [0, 0, 0]
place tope on axis eje.cuerpo.side at [0, 0, 4 mm]
fit giro = eje.cuerpo.side in tope.agujero.side kind slide clearance 0 mm
joint fija = fixed tope eje on tope.agujero.side'''
    vol = cylinder_volume(d, length) + (d + 14) ** 2 * bh - cylinder_volume(d, bh)
    return Design(assembly(src), "assembly", kind="assembly", expected_volume=vol,
                  labels=[("agujero", "side")], rotatable=False, joints=1, fits=1)


def lens_volume(a: float, b: float, d: float) -> float:
    """Lo que comparten dos esferas de radios a y b con los centros a distancia d."""
    if d >= a + b:
        return 0.0
    if d <= abs(a - b):
        return sphere_volume(2 * min(a, b))
    return PI * (a + b - d) ** 2 * (d * d + 2 * d * (a + b) - 3 * (a - b) ** 2) / (12 * d)


def gen_sculpt(seed: int, index: int) -> Design:
    r = random.Random(seed * 1_000_003 + index * 97 + 71)
    mode = r.choice(["ball", "ball_carve", "two_balls", "ball_cut"])
    rad = round(r.uniform(9, 16), 2)
    ox, oy, oz = round(r.uniform(-10, 10), 2), round(r.uniform(-10, 10), 2), round(rad + r.uniform(0, 6), 2)
    detail = round(r.uniform(0.9, 1.4), 2)
    body = f"a = blob sphere {num(2 * rad)} mm at [{num(ox)}, {num(oy)}, {num(oz)}] mm detail {num(detail)} mm"
    tags: list[tuple[str, str]] = [("a", "skin")]
    thin = False
    if mode == "ball":
        vol = sphere_volume(2 * rad)
    elif mode == "ball_carve":
        cr = round(rad * r.uniform(0.25, 0.4), 2)
        dx = round(r.uniform(rad * 0.35, rad * 0.55), 2)
        body += f"\nb = carve sphere {num(2 * cr)} mm at [{num(ox + dx)}, {num(oy)}, {num(oz + dx * 0.3)}] mm soft 0.4 mm"
        far = dx * math.sqrt(1 + 0.3**2)
        vol = sphere_volume(2 * rad) - lens_volume(rad, cr, far)
        thin = abs(rad - cr - far) < 2 * detail  # La pared o el labio que queda no se ve con ese detalle: puede negarse
        tags.append(("b", "skin"))
    elif mode == "two_balls":
        rad2 = round(rad * r.uniform(0.45, 0.7), 2)
        dx = round(rad + rad2 - r.uniform(2, 4), 2)
        body = f"a = blob sphere {num(2 * rad)} mm at [{num(ox)}, {num(oy)}, {num(oz)}] mm detail {num(detail)} mm\nb = blob sphere {num(2 * rad2)} mm at [{num(ox + dx)}, {num(oy)}, {num(oz)}] mm soft 2 mm"
        vol = sphere_volume(2 * rad) + sphere_volume(2 * rad2) - lens_volume(rad, rad2, dx)
    else:  # ball_cut: un corte exacto plano por abajo, a 3 mm de la base de la bola
        cap = 3.0
        body = f"a = blob sphere {num(2 * rad)} mm at [{num(ox)}, {num(oy)}, {num(oz)}] mm detail {num(detail)} mm\nb = cut box [80, 80, 10] mm at [{num(ox)}, {num(oy)}, {num(oz - rad - 10 + cap)}] mm"
        vol = sphere_volume(2 * rad) - PI * cap * cap * (rad - cap / 3)
        tags.append(("b", "end"))
    return Design(part(body), "sculpt", expected_volume=None if thin else vol, volume_rel=0.03, labels=tags, rotatable=False, allow_refusal=thin)


STANDARD = {
    "M3": {"pass": 3.4, "tap": 2.5, "insert": (4.0, 5.7), "nut": (5.5, 2.4), "seat": (6.5, 3.4)},
    "M4": {"pass": 4.5, "tap": 3.3, "insert": (5.6, 8.1), "nut": (7.0, 3.2), "seat": (8.0, 4.4)},
    "M5": {"pass": 5.5, "tap": 4.2, "insert": (6.4, 9.5), "nut": (8.0, 4.7), "seat": (10.0, 5.4)},
}


def gen_holes(seed: int, index: int) -> Design:
    r = random.Random(seed * 1_000_003 + index * 97 + 81)
    screw = r.choice(["M3", "M4", "M5"])
    sp = STANDARD[screw]
    a, b, h = round(r.uniform(48, 76), 2), round(r.uniform(42, 68), 2), round(r.uniform(17, 26), 2)
    lx, ly = round(r.uniform(-a * 0.15, a * 0.15), 2), round(r.uniform(-b * 0.15, b * 0.15), 2)
    base = f"b = add box [{num(a)}, {num(b)}, {num(h)}] mm at [0, 0, 0]"
    mode = r.choice(["pass", "tap", "blind_tap", "insert", "counterbore", "countersink", "nut", "list"])
    header = f"{base}\nh = hole {screw}"
    vol = a * b * h
    probes: list[dict[str, Any]] = []
    labels: list[tuple[str, str]] = [("b", "top")]
    if mode in ("pass", "tap"):
        d = sp["pass"] if mode == "pass" else sp["tap"]
        body = header + f"{'' if mode == 'pass' else ' tap'} on b.top at [{num(lx)}, {num(ly)}] mm"
        vol -= PI * (d / 2) ** 2 * h
        probes = [{"step": "h", "label": "side", "geom": "CYLINDER", "radius": d / 2, "point": [lx, ly, h / 2]}]
        labels.append(("h", "side"))
    elif mode == "blind_tap":
        d = sp["tap"]
        depth = round(h * 0.55, 2)
        body = header + f" tap on b.top at [{num(lx)}, {num(ly)}] mm depth {num(depth)} mm"
        vol -= PI * (d / 2) ** 2 * depth
        probes = [{"step": "h", "label": "side", "geom": "CYLINDER", "radius": d / 2},
                  {"step": "h", "label": "end", "geom": "PLANE", "normal": [0, 0, 1], "point": [lx, ly, h - depth]}]
        labels += [("h", "side"), ("h", "end")]
    elif mode == "insert":
        d, deep = sp["insert"]
        depth = deep + 1
        body = header + f" insert on b.top at [{num(lx)}, {num(ly)}] mm"
        vol -= PI * (d / 2) ** 2 * depth
        probes = [{"step": "h", "label": "side", "geom": "CYLINDER", "radius": d / 2},
                  {"step": "h", "label": "end", "geom": "PLANE", "normal": [0, 0, 1], "point": [lx, ly, h - depth]}]
        labels += [("h", "side"), ("h", "end")]
    elif mode == "counterbore":
        d = sp["pass"]
        wide, value = sp["seat"]
        body = header + f" counterbore on b.top at [{num(lx)}, {num(ly)}] mm"
        vol -= PI * (d / 2) ** 2 * h + PI * ((wide / 2) ** 2 - (d / 2) ** 2) * value
        probes = [{"step": "h", "label": "side", "geom": "CYLINDER", "radius": d / 2},
                  {"step": "h", "label": "seat", "geom": "CYLINDER", "radius": wide / 2, "any": True}]
        labels += [("h", "side"), ("h", "seat")]
    elif mode == "countersink":
        d = sp["pass"]
        size = float(screw[1:])
        wide = round(2.24 * size + d - size, 2)
        r0, big = d / 2, wide / 2
        high = (big - r0) / math.tan(math.radians(45))
        body = header + f" countersink on b.top at [{num(lx)}, {num(ly)}] mm"
        vol -= PI * r0 * r0 * h + PI * high / 3 * (big * big + big * r0 - 2 * r0 * r0)
        probes = [{"step": "h", "label": "side", "geom": "CYLINDER", "radius": r0},
                  {"step": "h", "label": "seat", "geom": "CONE", "any": True}]
        labels += [("h", "side"), ("h", "seat")]
    elif mode == "nut":
        d = sp["pass"]
        across, thick = sp["nut"]
        hex_area = 6 * ((across + 0.3) / 2) ** 2 * math.tan(PI / 6)
        depth = thick + 0.3
        body = header + f" nut on b.top at [{num(lx)}, {num(ly)}] mm"
        vol -= PI * (d / 2) ** 2 * h + (hex_area - PI * (d / 2) ** 2) * depth
        probes = [{"step": "h", "label": "side", "geom": "CYLINDER", "radius": d / 2},
                  {"step": "h", "label": "seat", "any": True}]
        labels += [("h", "side"), ("h", "seat")]
    else:  # varios taladros en una lista
        d = round(r.uniform(3.5, 5.5), 2)
        dx = round(a * 0.24, 2)
        body = base + f"\nh = hole {num(d)} mm on b.top at [[-{num(dx)}, 0], [{num(dx)}, 0]] mm"
        vol -= 2 * PI * (d / 2) ** 2 * h
        probes = [
            {"step": "h", "label": "[0].side", "geom": "CYLINDER", "radius": d / 2, "point": [-dx, 0, h / 2]},
            {"step": "h", "label": "[1].side", "geom": "CYLINDER", "radius": d / 2, "point": [dx, 0, h / 2]},
        ]
        labels += [("h", "[0].side"), ("h", "[1].side")]
    return Design(part(body), "holes", expected_volume=vol, probes=probes, labels=labels, expected_size=(a, b, h))


def gen_rounds(seed: int, index: int) -> Design:
    r = random.Random(seed * 1_000_003 + index * 97 + 91)
    a, b, h = round(r.uniform(34, 72), 2), round(r.uniform(28, 60), 2), round(r.uniform(12, 28), 2)
    rad = round(r.uniform(0.7, min(a, b, h) * 0.16), 2)
    op = r.choice(["round", "chamfer"])
    mode = r.choice(["top_front", "top_back", "left_front", "opposite_top", "sides_sides", "top_all", "all"])
    if mode == "top_front":
        expr, length, exact = "b.top & b.front", a, True
    elif mode == "top_back":
        expr, length, exact = "b.top & b.back", a, True
    elif mode == "left_front":
        expr, length, exact = "b.left & b.front", h, True
    elif mode == "opposite_top":
        expr, length, exact = "b.top & b.front + b.top & b.back", 2 * a, True
    elif mode == "sides_sides":
        expr, length, exact = "b.sides & b.sides", 4 * h, True
    elif mode == "top_all":
        expr, length, exact = "b.top", 0.0, False
    else:
        expr, length, exact = "all", 0.0, False
    factor = 0.5 if op == "chamfer" else 1 - PI / 4
    body = f"b = add box [{num(a)}, {num(b)}, {num(h)}] mm at [0, 0, 0]"
    vol = a * b * h
    labels: list[tuple[str, str]] = [("b", "top"), ("b", "bottom"), ("r", "new")]
    probes: list[dict[str, Any]] = [
        {"step": "b", "label": "top", "geom": "PLANE", "normal": [0, 0, 1], "point": [0, 0, h]},
        {"step": "b", "label": "bottom", "geom": "PLANE", "normal": [0, 0, -1], "point": [0, 0, 0]},
    ]
    if r.random() < 0.35:
        hd = round(r.uniform(3, 5), 2)
        body += f"\nh = hole {num(hd)} mm on b.top at [0, 0] mm"
        vol -= PI * (hd / 2) ** 2 * h
        labels.append(("h", "side"))
        probes.append({"step": "h", "label": "side", "geom": "CYLINDER", "radius": hd / 2})
    body += f"\nr = {op} {num(rad)} mm edges {expr}"
    if exact:
        vol -= factor * rad * rad * length
    return Design(part(body), "rounds", expected_volume=vol if exact else None, probes=probes, labels=labels, expected_size=(a, b, h))


def gen_patterns(seed: int, index: int) -> Design:
    r = random.Random(seed * 1_000_003 + index * 97 + 101)
    mode = r.choice(["repeat_add", "repeat_cut", "spin_cut", "mirror_cut", "mirror_add", "mirror_all"])
    if mode in ("repeat_add", "repeat_cut"):
        n = r.randint(2, 4)
        d = round(r.uniform(4, 7), 2)
        gap = round(r.uniform(3, 8), 2)
        dx = round(d + gap, 2)
        a = round(max(50, n * dx + 16), 2)
        b = round(r.uniform(34, 60), 2)
        h = round(r.uniform(8, 18), 2)
        x0 = round(-dx * (n - 1) / 2, 2)
        if mode == "repeat_add":
            ph = round(r.uniform(5, 10), 2)
            body = (f"b = add box [{num(a)}, {num(b)}, {num(h)}] mm at [0, 0, 0]\n"
                    f"p = add cylinder d {num(d)} mm h {num(ph)} mm on b.top at [{num(x0)}, 0] mm\n"
                    f"m = repeat p by [{num(dx)}, 0, 0] mm count {n}")
            vol = a * b * h + n * cylinder_volume(d, ph)
            probes = [{"step": "m", "label": f"[{k}].side", "geom": "CYLINDER", "radius": d / 2, "point": [x0 + dx * k, 0, h + ph / 2]} for k in range(1, n)]
            labels = [("b", "top"), ("m", f"[{n - 1}].side")]
            return Design(part(body), "patterns", expected_volume=vol, probes=probes, labels=labels, expected_size=(a, b, h + ph))
        body = (f"b = add box [{num(a)}, {num(b)}, {num(h)}] mm at [0, 0, 0]\n"
                f"h1 = hole {num(d)} mm on b.top at [{num(x0)}, 0] mm\n"
                f"m = repeat h1 by [{num(dx)}, 0, 0] mm count {n}")
        vol = a * b * h - n * cylinder_volume(d, h)
        probes = [{"step": "m", "label": f"[{k}].side", "geom": "CYLINDER", "radius": d / 2, "point": [x0 + dx * k, 0, h / 2]} for k in range(1, n)]
        labels = [("b", "top"), ("m", f"[{n - 1}].side")]
        return Design(part(body), "patterns", expected_volume=vol, probes=probes, labels=labels, expected_size=(a, b, h))
    if mode == "spin_cut":
        d = round(r.uniform(4, 6.5), 2)
        orbit = round(d * r.uniform(2.2, 3.2), 2)
        n = r.choice([3, 4, 5])
        angle = 360.0 if r.random() < 0.7 else r.choice([120.0, 180.0, 270.0])
        if angle != 360.0:
            n = r.choice([2, 3])
        a = round(2 * (orbit + d / 2 + 8), 2)
        h = round(r.uniform(8, 16), 2)
        body = (f"b = add box [{num(a)}, {num(a)}, {num(h)}] mm at [0, 0, 0]\n"
                f"h1 = hole {num(d)} mm on b.top at [{num(orbit)}, 0] mm\n"
                f"m = spin h1 count {n}" + ("" if angle == 360.0 else f" angle {num(angle)} deg"))
        vol = a * a * h - n * cylinder_volume(d, h)
        each = angle / (n if angle == 360.0 else n - 1)
        probes = []
        for k in range(1, n):
            ang = math.radians(each * k)
            probes.append({"step": "m", "label": f"[{k}].side", "geom": "CYLINDER", "radius": d / 2,
                           "point": [orbit * math.cos(ang), orbit * math.sin(ang), h / 2]})
        return Design(part(body), "patterns", expected_volume=vol, probes=probes, labels=[("b", "top")], expected_size=(a, a, h))
    if mode in ("mirror_cut", "mirror_add"):
        d = round(r.uniform(4, 8), 2)
        a, b, h = round(r.uniform(44, 72), 2), round(r.uniform(32, 56), 2), round(r.uniform(8, 18), 2)
        x0 = round(a * r.uniform(0.22, 0.34), 2)
        if mode == "mirror_add":
            ph = round(r.uniform(5, 10), 2)
            body = (f"b = add box [{num(a)}, {num(b)}, {num(h)}] mm at [0, 0, 0]\n"
                    f"p = add cylinder d {num(d)} mm h {num(ph)} mm on b.top at [{num(x0)}, 0] mm\n"
                    f"m = mirror p across yz")
            vol = a * b * h + 2 * cylinder_volume(d, ph)
            probes = [{"step": "m", "label": "[1].side", "geom": "CYLINDER", "radius": d / 2, "point": [-x0, 0, h + ph / 2]}]
            size = (a, b, h + ph)
        else:
            body = (f"b = add box [{num(a)}, {num(b)}, {num(h)}] mm at [0, 0, 0]\n"
                    f"h1 = hole {num(d)} mm on b.top at [{num(x0)}, 0] mm\n"
                    f"m = mirror h1 across yz")
            vol = a * b * h - 2 * cylinder_volume(d, h)
            probes = [{"step": "m", "label": "[1].side", "geom": "CYLINDER", "radius": d / 2, "point": [-x0, 0, h / 2]}]
            size = (a, b, h)
        return Design(part(body), "patterns", expected_volume=vol, probes=probes, labels=[("b", "top"), ("m", "[1].side")], expected_size=size)
    # mirror all: dos cajas que se pisan un poco, una sola pieza
    a, b, h = round(r.uniform(24, 42), 2), round(r.uniform(14, 28), 2), round(r.uniform(6, 14), 2)
    c = round(a * 0.35, 2)
    body = (f"b = add box [{num(a)}, {num(b)}, {num(h)}] mm at [{num(c)} mm, 0, 0]\n"
            f"m = mirror all across yz")
    overlap = max(0.0, a - 2 * c)
    vol = 2 * a * b * h - overlap * b * h
    return Design(part(body), "patterns", expected_volume=vol,
                  labels=[("b", "top")], expected_size=(2 * a - overlap, b, h))


def gen_component(seed: int, index: int) -> Design:
    r = random.Random(seed * 1_000_003 + index * 97 + 111)
    a, b, h = round(r.uniform(24, 46), 2), round(r.uniform(16, 32), 2), round(r.uniform(8, 18), 2)
    a2, b2, h2 = round(a * r.uniform(0.8, 1.2), 2), round(b * r.uniform(0.8, 1.2), 2), round(h * r.uniform(0.8, 1.2), 2)
    ox, oy, oz = round(r.uniform(-18, 18), 2), round(r.uniform(-14, 14), 2), round(r.uniform(-6, 9), 2)
    angle = round(r.uniform(-170, 170), 2)
    nested = r.random() < 0.35
    if nested:
        d = round(r.uniform(5, 10), 2)
        dh = round(r.uniform(5, 10), 2)
        source = f'''forgedown 1
component interno(d: {num(d)} mm, alto: {num(dh)} mm) {{
  c = add cylinder d d h alto at [0, 0, 0]
}}
component externo() {{
  caja = add box [{num(a)}, {num(b)}, {num(h)}] mm at [0, 0, 0]
  u = interno at [0, 0, {num(h)}] mm
}}
part "Prueba" {{
p = externo at [{num(ox)}, {num(oy)}, {num(oz)}] mm turn {num(angle)} deg
}}'''
        vol = a * b * h + cylinder_volume(d, dh)
        return Design(source, "components", expected_volume=vol, labels=[], rotatable=True)
    d = round(r.uniform(4, 8), 2)
    source = f'''forgedown 1
component bloque(a: {num(a)} mm, b: {num(b)} mm, h: {num(h)} mm) {{
  caja = add box [a, b, h] mm at [0, 0, 0]
  ag = hole {num(d)} mm on caja.top at [0, 0] mm
}}
part "Prueba" {{
p = bloque a {num(a2)} mm b {num(b2)} mm h {num(h2)} mm at [{num(ox)}, {num(oy)}, {num(oz)}] mm turn {num(angle)} deg
}}'''
    vol = box_volume(a2, b2, h2) - PI * (d / 2) ** 2 * h2
    return Design(source, "components", expected_volume=vol,
                  labels=[("p.caja", "top"), ("p.caja", "side[0]"), ("p.ag", "side")], rotatable=True)


def gen_drawing_extra(seed: int, index: int) -> Design:
    r = random.Random(seed * 1_000_003 + index * 97 + 121)
    mode = r.choice(["offset_hole", "offset_hole_in", "fillet_concave", "revolve_partial", "svg_holes", "join_ear_hole"])
    h = round(r.uniform(2, 10), 2)
    if mode in ("offset_hole", "offset_hole_in"):
        a, b = round(r.uniform(48, 82), 2), round(r.uniform(34, 62), 2)
        rh = round(min(a, b) * r.uniform(0.14, 0.22), 2)
        x, y = round(r.uniform(-a * 0.12, a * 0.12), 2), round(r.uniform(-b * 0.12, b * 0.12), 2)
        if mode == "offset_hole":
            o = round(r.uniform(0.4, min(rh * 0.45, min(a, b) * 0.07)), 2)
            body = (f"cuerpo = rect [{num(a)}, {num(b)}] mm\nhueco = circle d {num(2 * rh)} mm at [{num(x)}, {num(y)}] mm\n"
                    f"c = minus cuerpo hueco\nd = offset c by {num(o)} mm\np = add d h {num(h)} mm at [0, 0, 0]")
            new_r = rh - o
            outer = a * b + 2 * o * (a + b) + PI * o * o
        else:
            o = round(r.uniform(0.4, min(rh * 0.4, min(a, b) * 0.06)), 2)
            body = (f"cuerpo = rect [{num(a)}, {num(b)}] mm\nhueco = circle d {num(2 * rh)} mm at [{num(x)}, {num(y)}] mm\n"
                    f"c = minus cuerpo hueco\nd = offset c by -{num(o)} mm\np = add d h {num(h)} mm at [0, 0, 0]")
            new_r = rh + o
            outer = (a - 2 * o) * (b - 2 * o)
        vol = (outer - PI * new_r * new_r) * h
        probes = [{"step": "p", "label": "hueco.side[0]", "geom": "CYLINDER", "radius": new_r}]
        labels = [("p", "hueco.side[0]"), ("p", "cuerpo.side[0]")]
        return Design(part(body), "drawings", expected_volume=vol, probes=probes, labels=labels, volume_rel=1e-4)
    if mode == "fillet_concave":
        a, b = round(r.uniform(46, 80), 2), round(r.uniform(34, 60), 2)
        iw, ih = round(a * r.uniform(0.25, 0.4), 2), round(b * r.uniform(0.25, 0.4), 2)
        rad = round(min(iw, ih) * r.uniform(0.15, 0.3), 2)
        body = (f"a = rect [{num(a)}, {num(b)}] mm\nh = rect [{num(iw)}, {num(ih)}] mm\nc = minus a h\n"
                f"d = fillet c {num(rad)} mm concave\np = add d h {num(h)} mm at [0, 0, 0]")
        vol = (a * b - iw * ih + 4 * (1 - PI / 4) * rad * rad) * h
        return Design(part(body), "drawings", expected_volume=vol, labels=[("p", "top")], volume_rel=1e-4)
    if mode == "revolve_partial":
        ri = round(r.uniform(3, 8), 2)
        ro = ri + round(r.uniform(2, 7), 2)
        hh = round(r.uniform(6, 18), 2)
        angle = r.choice([45.0, 90.0, 135.0, 180.0, 225.0, 270.0, 315.0])
        body = (f"a = rect [{num(ro - ri)}, {num(hh)}] mm at [{num((ro + ri) / 2)}, {num(hh / 2)}] mm\n"
                f"p = add revolve a angle {num(angle)} deg at [0, 0, 0]")
        vol = PI * (ro * ro - ri * ri) * hh * angle / 360
        return Design(part(body), "drawings", expected_volume=vol, labels=[("p", "sides")], volume_rel=1e-4)
    if mode == "svg_holes":
        a, b = round(r.uniform(30, 70), 2), round(r.uniform(24, 50), 2)
        iw, ih = round(a * r.uniform(0.25, 0.45), 2), round(b * r.uniform(0.25, 0.45), 2)
        mx, my = round((a - iw) / 2, 2), round((b - ih) / 2, 2)
        path = f"M 0 0 L {num(a)} 0 L {num(a)} {num(b)} L 0 {num(b)} Z M {num(mx)} {num(my)} L {num(mx + iw)} {num(my)} L {num(mx + iw)} {num(my + ih)} L {num(mx)} {num(my + ih)} Z"
        body = f'a = svg "{path}"\np = add a h {num(h)} mm at [0, 0, 0]'
        vol = (a * b - iw * ih) * h
        return Design(part(body), "drawings", expected_volume=vol, labels=[("p", "a.side[0]")], volume_rel=1e-4)
    # join con oreja y hueco dentro del cuerpo
    a, b = round(r.uniform(48, 82), 2), round(r.uniform(30, 54), 2)
    d = round(min(b * 0.7, 18), 2)
    rh = round(min(a, b) * r.uniform(0.1, 0.16), 2)
    x = round(-a * r.uniform(0.08, 0.22), 2)
    body = (f"cuerpo = rect [{num(a)}, {num(b)}] mm\noreja = circle d {num(d)} mm at [{num(a / 2)}, 0] mm\n"
            f"forma = join cuerpo oreja\nhueco = circle d {num(2 * rh)} mm at [{num(x)}, 0] mm\n"
            f"a = minus forma hueco\np = add a h {num(h)} mm at [0, 0, 0]")
    vol = (a * b + PI * (d / 2) ** 2 / 2 - PI * rh * rh) * h
    probes = [{"step": "p", "label": "hueco.side[0]", "geom": "CYLINDER", "radius": rh, "point": [x, 0, h / 2]}]
    return Design(part(body), "drawings", expected_volume=vol, probes=probes,
                  labels=[("p", "cuerpo.side[0]"), ("p", "oreja.side[0]"), ("p", "hueco.side[0]")], volume_rel=1e-4)


def gen_edge(seed: int, index: int) -> Design:
    r = random.Random(seed * 1_000_003 + index * 97 + 131)
    mode = r.choice(["units", "dir_x", "dir_neg_z", "turn"])
    if mode == "units":
        a, b, h = round(r.uniform(2, 6), 2), round(r.uniform(1, 4), 2), round(r.uniform(5, 15), 2)
        ox, oy, oz = round(r.uniform(-20, 20), 2), round(r.uniform(-20, 20), 2), round(r.uniform(-5, 8), 2)
        body = f"b = add box [{num(a)} cm, {num(b)} inch, {num(h)} mm] at [{num(ox / 10)} cm, {num(oy)} mm, {num(oz)} mm]"
        vol = a * 10 * b * 25.4 * h
        probes = [{"step": "b", "label": "top", "geom": "PLANE", "normal": [0, 0, 1], "point": [ox, oy, oz + h]}]
        return Design(part(body), "primitive_extremes", expected_volume=vol, probes=probes,
                      labels=[("b", "top"), ("b", "sides")], expected_size=(a * 10, b * 25.4, h))
    if mode == "dir_x":
        a, b, h = round(r.uniform(24, 48), 2), round(r.uniform(10, 22), 2), round(r.uniform(5, 12), 2)
        ox, oy, oz = round(r.uniform(-15, 15), 2), round(r.uniform(-15, 15), 2), round(r.uniform(-8, 8), 2)
        dirs = {"x": [1, 0, 0], "-x": [-1, 0, 0], "y": [0, 1, 0], "z": [0, 0, 1], "-z": [0, 0, -1]}
        which = r.choice(list(dirs))
        body = f"b = add box [{num(a)}, {num(b)}, {num(h)}] mm at [{num(ox)}, {num(oy)}, {num(oz)}] mm dir {which}"
        size = {"x": (h, a, b), "-x": (h, a, b), "y": (a, h, b), "z": (a, b, h), "-z": (a, b, h)}[which]
        return Design(part(body), "primitive_extremes", expected_volume=a * b * h, labels=[("b", "top"), ("b", "sides")], expected_size=size)
    if mode == "dir_neg_z":
        a, b, h = round(r.uniform(24, 48), 2), round(r.uniform(14, 30), 2), round(r.uniform(6, 14), 2)
        body = f"b = add box [{num(a)}, {num(b)}, {num(h)}] mm at [0, 0, 30 mm] dir -z"
        return Design(part(body), "primitive_extremes", expected_volume=a * b * h, labels=[("b", "top"), ("b", "sides")], expected_size=(a, b, h))
    a, b, h = round(r.uniform(30, 60), 2), round(r.uniform(12, 24), 2), round(r.uniform(6, 16), 2)
    ox, oy, oz = round(r.uniform(-20, 20), 2), round(r.uniform(-20, 20), 2), round(r.uniform(-5, 5), 2)
    body = f"b = add box [{num(a)}, {num(b)}, {num(h)}] mm at [{num(ox)}, {num(oy)}, {num(oz)}] mm turn 90 deg"
    return Design(part(body), "primitive_extremes", expected_volume=a * b * h, labels=[("b", "top"), ("b", "sides")], expected_size=(b, a, h))


def gen_adversarial(seed: int, index: int) -> Design:
    r = random.Random(seed * 1_000_003 + index * 97 + 141)
    a = round(r.uniform(18, 32), 2)
    templates = [
        ("profile_negative", "b = add profile [[0, 0], [30, 0], [30, 20, -2], [0, 20]] mm h 5 mm at [0, 0, 0]"),
        ("profile_big", f"b = add profile [[0, 0], [{num(a)}, 0], [{num(a)}, 20, {num(a)}], [0, 20]] mm h 5 mm at [0, 0, 0]"),
        ("box_r_big", f"b = add box [{num(a)}, {num(a)}, 10] mm r {num(a)} mm at [0, 0, 0]"),
        ("prism_low", "b = add prism sides 2 across 20 mm h 5 mm at [0, 0, 0]"),
        ("slot_short", "b = add slot length 6 mm width 10 mm h 5 mm at [0, 0, 0]"),
        ("cone_negative", "b = add cone d 20 mm d2 -3 mm h 10 mm at [0, 0, 0]"),
        ("revolve_negative", "b = add revolve [[-2, 0], [8, 0], [8, 10], [0, 10]] mm at [0, 0, 0]"),
        ("round_zero", "b = add box [20, 20, 10] mm at [0, 0, 0]\nr = round 0 mm edges b.top"),
        ("round_big", "b = add box [20, 20, 10] mm at [0, 0, 0]\nr = round 30 mm edges b.top"),
        ("push_through", "b = add box [20, 20, 10] mm at [0, 0, 0]\np = push b.top by -25 mm"),
        ("hollow_thick", "b = add box [20, 20, 10] mm at [0, 0, 0]\nh = hollow 12 mm open b.top"),
        ("hole_outside", f"b = add box [{num(a)}, {num(a)}, 10] mm at [0, 0, 0]\nh = hole 4 mm on b.top at [100, 0] mm"),
        ("hole_deep", "b = add box [20, 20, 3] mm at [0, 0, 0]\nh = hole M4 counterbore on b.top"),
        ("sheet_short", "base = sheet [40, 30] mm thickness 2 mm at [0, 0, 0]\np = bend base.side[0] angle 90 deg length 4 mm radius 2 mm"),
        ("sheet_collide", "base = sheet [50, 20] mm thickness 2 mm at [0, 0, 0]\na = bend base.side[0] angle 180 deg length 20 mm radius 1 mm\nb = bend base.side[2] angle 180 deg length 20 mm radius 1 mm"),
        ("sheet_angle", "base = sheet [50, 30] mm thickness 2 mm at [0, 0, 0]\np = bend base.side[0] angle 0 deg length 12 mm radius 2 mm"),
        ("tube_tight", "b = add tube [[0, 0, 0], [0, 0, 20], [20, 0, 20]] mm d 12 mm bend 5 mm at [0, 0, 0]"),
        ("tube_cross", "b = add tube [[0, 0, 0], [30, 0, 0], [30, 0, 40], [10, 0, 40], [10, 0, -20]] mm d 6 mm bend 5 mm at [0, 0, 0]"),
        ("tube_hole_big", "b = add tube [[0, 0, 0], [0, 0, 20]] mm d 8 mm hole 8 mm at [0, 0, 0]"),
        ("coil_touch", "m = add coil 20 mm pitch 2 mm turns 4 wire 2 mm at [0, 0, 0]"),
        ("coil_zero", "m = add coil 20 mm pitch 4 mm turns 0 wire 2 mm at [0, 0, 0]"),
        ("svg_open", f'a = svg "M 0 0 L {num(a)} 0 L {num(a)} 15"\np = add a h 4 mm at [0, 0, 0]'),
        ("trace_cross", f"a = trace [[0, 0], [{num(a)}, 0], [0, {num(a)}], [{num(a)}, {num(a)}]] mm\np = add a h 4 mm at [0, 0, 0]"),
        ("minus_empty", "a = rect [20, 20] mm\nb = circle d 5 mm at [100, 0] mm\nc = common a b\np = add c h 4 mm at [0, 0, 0]"),
        ("offset_in_bad", "a = circle d 10 mm\nb = offset a by -6 mm\np = add b h 4 mm at [0, 0, 0]"),
        ("fillet_bad", "a = rect [20, 20] mm\nb = fillet a 15 mm\np = add b h 4 mm at [0, 0, 0]"),
        ("hm_negative", "b = add heightmap [[1, -2], [3, 4]] mm size [20, 20] mm at [0, 0, 0]"),
        ("hm_zero", "b = add heightmap [[0, 0], [0, 0]] mm size [20, 20] mm at [0, 0, 0]"),
        ("thicken_big", "a = circle d 10 mm\nb = circle d 10 mm\ns = skin [a, b] h 10 mm\np = add thicken s by 12 mm at [0, 0, 0]"),
        ("gear_small", "g = add gear module 2 mm teeth 8 h 5 mm at [0, 0, 0]"),
        ("text_empty", 'p = add text " " size 4 mm h 1 mm at [0, 0, 0]'),
    ]
    name, body = templates[index % len(templates)]
    if r.random() < 0.25:
        rx, ry = round(r.uniform(-30, 30), 2), round(r.uniform(-30, 30), 2)
        body = body.replace("at [0, 0, 0]", f"at [{num(rx)}, {num(ry)}, 0] mm", 1)
    return Design(part(body), "adversarial", must_refuse=True, rotatable=False, note=name)


def gen_surfaces(seed: int, index: int) -> Design:
    r = random.Random(seed * 1_000_003 + index * 97 + 151)
    mode = r.choice(["heightmap_plane", "heightmap_bowl", "loft", "thicken"])
    if mode in ("heightmap_plane", "heightmap_bowl"):
        nx, ny = r.choice([(3, 3), (3, 4), (4, 3), (4, 4)])
        width, depth = round(r.uniform(30, 60), 2), round(r.uniform(24, 48), 2)
        ox, oy, oz = round(r.uniform(-12, 12), 2), round(r.uniform(-10, 10), 2), round(r.uniform(-5, 6), 2)
        if mode == "heightmap_plane":
            base = round(r.uniform(3, 8), 2)
            sx, sy = round(r.uniform(-0.7, 0.7), 2), round(r.uniform(-0.5, 0.5), 2)
            rows = [[round(base + sx * (i - (nx - 1) / 2) + sy * (j - (ny - 1) / 2), 2) for i in range(nx)] for j in range(ny)]
            if min(min(row) for row in rows) < 0.2:
                rows = [[round(v + 2, 2) for v in row] for row in rows]
                base += 2
            # Cuenta con las alturas ya redondeadas: el volumen de la rejilla es la media de sus celdas.
            v = np.array(rows)
            vol = width * depth * float((v[:-1, :-1] + v[1:, :-1] + v[:-1, 1:] + v[1:, 1:]).mean()) / 4
        else:
            amp = round(r.uniform(0.3, 0.9), 2)
            rows = [[round(1.0 + amp * ((i - (nx - 1) / 2) ** 2 + (j - (ny - 1) / 2) ** 2), 2) for i in range(nx)] for j in range(ny)]
            vol = None
        body = f"b = add heightmap {rows} mm size [{num(width)}, {num(depth)}] mm at [{num(ox)}, {num(oy)}, {num(oz)}] mm"
        labels = [("b", "surface"), ("b", "bottom"), ("b", "sides"), ("b", "side[0]"), ("b", "side[2]")]
        probes = [{"step": "b", "label": "bottom", "geom": "PLANE", "normal": [0, 0, -1], "point": [ox, oy, oz]}]
        return Design(part(body), "surfaces", expected_volume=vol, probes=probes, labels=labels, rotatable=False, volume_rel=1e-3)
    if mode == "loft":
        a, b = round(r.uniform(24, 50), 2), round(r.uniform(18, 36), 2)
        s = round(r.uniform(0.35, 0.75), 2)
        h = round(r.uniform(10, 30), 2)
        base = [[-a / 2, -b / 2], [a / 2, -b / 2], [a / 2, b / 2], [-a / 2, b / 2]]
        top = [[-a * s / 2, -b * s / 2], [a * s / 2, -b * s / 2], [a * s / 2, b * s / 2], [-a * s / 2, b * s / 2]]
        body = f"b = add loft points {base} mm to {top} mm h {num(h)} mm at [0, 0, 0]"
        vol = a * b * h * (1 + s + s * s) / 3
        probes = [{"step": "b", "label": "start", "geom": "PLANE", "normal": [0, 0, -1], "point": [0, 0, 0]},
                  {"step": "b", "label": "end", "geom": "PLANE", "normal": [0, 0, 1], "point": [0, 0, h]}]
        return Design(part(body), "surfaces", expected_volume=vol, probes=probes,
                      labels=[("b", "start"), ("b", "end"), ("b", "sides")], expected_size=(max(a, a * s), max(b, b * s), h))
    d1 = round(r.uniform(14, 30), 2)
    d2 = round(r.uniform(d1 * 0.75, d1 * 1.25), 2)
    h = round(r.uniform(8, 25), 2)
    t = round(r.uniform(1.0, min(3.0, min(d1, d2) * 0.15)), 2)
    sign = r.choice(["", "-"])
    body = (f"a = circle d {num(d1)} mm\nb = circle d {num(d2)} mm\ns = skin [a, b] h {num(h)} mm\n"
            f"p = add thicken s by {sign}{num(t)} mm at [0, 0, 0]")
    vol: float | None = None
    if abs(d1 - d2) < 1e-6:
        if sign == "":
            vol = PI * ((d1 / 2 + t) ** 2 - (d1 / 2) ** 2) * h
        else:
            vol = PI * ((d1 / 2) ** 2 - max(0.2, d1 / 2 - t) ** 2) * h
    return Design(part(body), "surfaces", expected_volume=vol, labels=[("p", "skin"), ("p", "offset"), ("p", "rim")], rotatable=False, volume_rel=5e-3)


def gen_chaos(seed: int, index: int) -> Design:
    """Diseños al azar sin garantía de validez: si se aceptan, tienen que medir y cerrar bien; si no, negarse con mensaje."""
    r = random.Random(seed * 1_000_003 + index * 97 + 161)

    def dim(lo: float = 1.0, hi: float = 65.0) -> float:
        return round(r.uniform(lo, hi), 2)

    scenario = r.choice(["part_ops", "sheet_ops", "assembly_ops", "sculpt_ops", "drawing_ops"])
    if scenario == "part_ops":
        kind = r.choice(["box", "box", "cylinder", "cone", "prism", "slot", "profile", "revolve", "tube", "sweep", "coil", "heightmap"])
        if kind == "box":
            a, b, h = dim(2, 70), dim(2, 60), dim(2, 40)
            rad = r.choice([0.0, dim(0.2, min(a, b) * 0.6), dim(min(a, b) * 0.4, min(a, b))])
            body = f"b = add box [{num(a)}, {num(b)}, {num(h)}] mm" + (f" r {num(rad)} mm" if rad else "") + " at [0, 0, 0]"
        elif kind == "cylinder":
            body = f"b = add cylinder d {num(dim(2, 60))} mm h {num(dim(2, 50))} mm at [0, 0, 0]"
        elif kind == "cone":
            d = dim(2, 60)
            body = f"b = add cone d {num(d)} mm d2 {num(r.uniform(-d * 0.2, d * 1.2))} mm h {num(dim(2, 40))} mm at [0, 0, 0]"
        elif kind == "prism":
            body = f"b = add prism sides {r.randint(2, 10)} across {num(dim(3, 50))} mm h {num(dim(2, 30))} mm at [0, 0, 0]"
        elif kind == "slot":
            body = f"b = add slot length {num(dim(2, 70))} mm width {num(dim(2, 40))} mm h {num(dim(2, 30))} mm at [0, 0, 0]"
        elif kind == "profile":
            a, b = dim(6, 50), dim(6, 50)
            pts = [[0, 0], [a, 0], [a, b, r.uniform(-5, min(a, b) * 0.8)], [0, b]]
            body = f"b = add profile {[[round(x, 2) for x in p] for p in pts]} mm h {num(dim(2, 30))} mm at [0, 0, 0]"
        elif kind == "revolve":
            rad, h = dim(2, 30), dim(2, 30)
            body = f"b = add revolve [[{num(r.uniform(-3, 3))}, 0], [{num(rad)}, 0], [{num(rad)}, {num(h)}], [0, {num(h)}]] mm at [0, 0, 0]"
        elif kind == "tube":
            p = [[0, 0, 0], [round(r.uniform(5, 40), 2), 0, 0], [round(r.uniform(5, 40), 2), round(r.uniform(0, 30), 2), round(r.uniform(5, 40), 2)]]
            d = dim(2, 16)
            body = f"b = add tube {p} mm d {num(d)} mm" + (f" hole {num(r.uniform(0, d))} mm" if r.random() < 0.4 else "") + (f" bend {num(r.uniform(0, 20))} mm" if r.random() < 0.5 else "") + " at [0, 0, 0]"
        elif kind == "sweep":
            w, t = dim(2, 14), dim(2, 10)
            p = [[0, 0, 0], [0, 0, round(r.uniform(2, 50), 2)], [round(r.uniform(-30, 30), 2), 0, round(r.uniform(2, 50), 2)]]
            body = f"b = add sweep [[{-w / 2}, {-t / 2}], [{w / 2}, {-t / 2}], [{w / 2}, {t / 2}], [{-w / 2}, {t / 2}]] mm path {p} mm bend {num(r.uniform(1, 20))} mm at [0, 0, 0]"
        elif kind == "coil":
            d, wire = dim(5, 30), dim(0.8, 5)
            body = f"m = add coil {num(d)} mm pitch {num(r.uniform(0.5, 8))} mm turns {num(r.uniform(0, 5))} wire {num(wire)} mm at [0, 0, 0]"
        else:
            nx, ny = r.randint(2, 4), r.randint(2, 4)
            rows = [[round(r.uniform(-2, 10), 2) for _ in range(nx)] for _ in range(ny)]
            body = f"b = add heightmap {rows} mm size [{num(dim(10, 60))}, {num(dim(10, 50))}] mm at [0, 0, 0]"
        for n in range(r.randint(1, 4)):
            op = r.choice(["cut", "hole", "round", "chamfer", "push", "hollow", "draft", "slice", "add", "mirror", "repeat", "spin"])
            if op in ("cut", "add"):
                if r.random() < 0.5:
                    d, hh = dim(1, 20), dim(1, 30)
                    body += f"\nx{n} = {op} cylinder d {num(d)} mm h {num(hh)} mm at [{num(r.uniform(-20, 20))}, {num(r.uniform(-20, 20))}, {num(r.uniform(-10, 10))}] mm"
                else:
                    body += f"\nx{n} = {op} box [{num(dim(1, 25))}, {num(dim(1, 25))}, {num(dim(1, 25))}] mm at [{num(r.uniform(-20, 20))}, {num(r.uniform(-20, 20))}, {num(r.uniform(-10, 10))}] mm"
            elif op == "hole":
                body += f"\nx{n} = hole {num(dim(0.5, 15))} mm on b.top at [{num(r.uniform(-10, 10))}, {num(r.uniform(-10, 10))}] mm"
            elif op in ("round", "chamfer"):
                edges = r.choice(["b.top", "b.sides & b.sides", "all", "b.top & b.front", "b.sides"])
                body += f"\nx{n} = {op} {num(dim(0.1, 12))} mm edges {edges}"
            elif op == "push":
                body += f"\nx{n} = push b.top by {num(r.uniform(-15, 15))} mm"
            elif op == "hollow":
                body += f"\nx{n} = hollow {num(dim(0.2, 8))} mm" + (" open b.top" if r.random() < 0.7 else "")
            elif op == "draft":
                body += f"\nx{n} = draft {num(r.uniform(-20, 45))} deg faces b.sides from b.bottom"
            elif op == "slice":
                body += f"\nx{n} = slice {r.choice(['xy', 'xz', 'yz'])} shift {num(r.uniform(-20, 20))} mm"
            elif op == "mirror":
                body += f"\nx{n} = mirror {r.choice(['b.top', 'x', 'all'])} across {r.choice(['xy', 'xz', 'yz'])}"
            elif op == "repeat":
                body += f"\nx{n} = repeat b.top by [{num(r.uniform(-15, 15))}, 0, 0] mm count {r.randint(2, 5)}"
            else:
                body += f"\nx{n} = spin b.top count {r.randint(2, 5)}"
        return Design(part(body), "chaos", allow_refusal=True, rotatable=False, note=kind)
    if scenario == "sheet_ops":
        w, d, t = dim(10, 80), dim(10, 60), dim(0.4, 5)
        body = f"base = sheet [{num(w)}, {num(d)}] mm thickness {num(t)} mm k {num(r.uniform(-0.2, 1.2))} at [0, 0, 0]"
        if r.random() < 0.4:
            body += f"\nr = relief base.side[{r.randint(0, 3)}] & base.side[{r.randint(0, 3)}] d {num(dim(0.5, 30))} mm"
        for i in range(r.randint(1, 4)):
            body += f"\nf{i} = bend base.side[{r.randint(0, 3)}] angle {num(r.uniform(0, 200))} deg length {num(dim(0.5, 30))} mm radius {num(dim(0.2, 10))} mm"
            if r.random() < 0.4:
                body += f" width {num(dim(0.5, 30))} mm shift {num(r.uniform(-15, 15))} mm"
            if r.random() < 0.2:
                body += " down"
        body += "\nplano = unfold"
        return Design(part(body), "chaos", allow_refusal=True, rotatable=False, note="sheet")
    if scenario == "assembly_ops":
        a, b, h = dim(5, 40), dim(5, 40), dim(2, 25)
        src = f'''piece a "A" {{ c = add box [{num(a)}, {num(b)}, {num(h)}] mm at [0, 0, 0] }}
piece b "B" {{ c = add cylinder d {num(dim(2, 30))} mm h {num(dim(2, 30))} mm at [0, 0, 0] }}
place a at [0, 0, 0]
place b {r.choice(['at [0, 0, 25 mm]', 'on a.c.top at [0, 0]', f'on a.c.top at [{num(r.uniform(-10, 10))} mm, {num(r.uniform(-10, 10))} mm]', f'at [{num(r.uniform(-20, 20))} mm, 0, 0]'])}'''
        jointed = False
        if r.random() < 0.5:
            kind = r.choice(["fixed", "revolute", "slider", "ball", "cylindrical"])
            jointed = True
            if kind == "fixed":
                src += "\njoint j = fixed a b"
            elif kind == "ball":
                src += f"\njoint j = ball a b at [0, 0, {num(r.uniform(0, h))} mm]"
            elif kind == "slider":
                src += f"\njoint j = slider a b axis {r.choice(['x', 'y', 'z'])} at [0, 0, 0] limits 0 mm to {num(r.uniform(1, 10))} mm"
            elif kind == "revolute":
                src += f"\njoint j = revolute a b axis {r.choice(['x', 'y', 'z'])} at [0, 0, 0] limits -{num(r.uniform(1, 90))} deg to {num(r.uniform(1, 90))} deg"
            else:
                src += f"\njoint j = cylindrical a b axis z at [0, 0, 0] limits -{num(r.uniform(1, 90))} deg to {num(r.uniform(1, 90))} deg slide 0 mm to {num(r.uniform(1, 10))} mm"
        return Design(assembly(src), "chaos", kind="assembly", allow_refusal=True, rotatable=False, joints=1 if jointed else 0, note="assembly")
    if scenario == "sculpt_ops":
        d, detail = dim(5, 30), r.uniform(0.5, 3)
        body = f"a = blob sphere {num(d)} mm at [0, 0, {num(d / 2)}] mm detail {num(detail)} mm"
        if r.random() < 0.6:
            body += f"\nb = carve sphere {num(dim(1, d * 0.8))} mm at [{num(r.uniform(-d / 3, d / 3))}, 0, {num(d / 2)}] mm soft {num(r.uniform(0, d / 3))} mm"
        if r.random() < 0.4:
            body += f"\nc = blob sphere {num(dim(2, d))} mm at [{num(d * 0.5)}, 0, {num(d / 2)}] mm soft {num(r.uniform(0, d / 3))} mm"
        if r.random() < 0.4:
            body += "\nb2 = cut box [80, 80, 20] mm at [0, 0, -10] mm"
        return Design(part(body), "chaos", allow_refusal=True, rotatable=False, note="sculpt")
    # drawing_ops
    a, b = dim(10, 70), dim(10, 55)
    body = f"a = rect [{num(a)}, {num(b)}] mm" + (f" r {num(dim(0.5, min(a, b) * 0.7))} mm" if r.random() < 0.5 else "")
    body += f"\nh = circle d {num(dim(1, min(a, b) * 1.2))} mm at [{num(r.uniform(-a / 2, a / 2))}, {num(r.uniform(-b / 2, b / 2))}] mm"
    last = "a"
    for n in range(r.randint(1, 3)):
        op = r.choice(["minus", "join", "common", "fillet", "offset"])
        if op in ("minus", "join", "common"):
            other = "h"
            if n or r.random() < 0.5:
                other = f"q{n}"
                body += f"\n{other} = rect [{num(dim(3, 40))}, {num(dim(3, 30))}] mm at [{num(r.uniform(-20, 20))}, {num(r.uniform(-20, 20))}] mm turn {num(r.uniform(-60, 60))} deg"
            body += f"\nc{n} = {op} {last} {other}"
        elif op == "fillet":
            body += f"\nc{n} = fillet {last} {num(dim(0.2, 12))} mm" + (" concave" if r.random() < 0.4 else "")
        else:
            body += f"\nc{n} = offset {last} by {num(r.uniform(-6, 10))} mm"
        last = f"c{n}"
    body += f"\np = add {last} h {num(dim(1, 20))} mm at [0, 0, 0]"
    return Design(part(body), "chaos", allow_refusal=True, rotatable=False, note="drawing")


GENERATORS = [gen_primitive, gen_boolean, gen_holes, gen_rounds, gen_patterns, gen_drawing, gen_drawing_extra,
              gen_sweep, gen_strand, gen_sheet, gen_assembly, gen_component, gen_sculpt, gen_surfaces, gen_edge, gen_adversarial, gen_chaos]


FAMILIES = {
    "primitives": [gen_primitive, gen_boolean],
    "holes": [gen_holes],
    "rounds": [gen_rounds],
    "patterns": [gen_patterns],
    "drawings": [gen_drawing, gen_drawing_extra],
    "sweeps": [gen_sweep],
    "strands": [gen_strand],
    "sheet": [gen_sheet],
    "assembly": [gen_assembly],
    "components": [gen_component],
    "sculpt": [gen_sculpt],
    "surfaces": [gen_surfaces],
    "primitive_extremes": [gen_edge],
    "adversarial": [gen_adversarial],
    "chaos": [gen_chaos],
}


def generate(seed: int, index: int, family: str | None = None) -> Design:
    """Un diseño reproducible: el mismo (semilla, índice) da siempre el mismo texto."""
    if family:
        chosen = FAMILIES.get(family)
        if chosen is None:
            raise ValueError(f"familia desconocida: {family}; hay {', '.join(FAMILIES)}")
        gen = chosen[index % len(chosen)]
    else:
        gen = GENERATORS[index % len(GENERATORS)]
    return gen(seed, index)


# --- Medida independiente sobre la malla -------------------------------------------------------------

def _mesh(shape: Any, tol: float = 0.02, angular: float = 0.1) -> tuple[np.ndarray, np.ndarray]:
    if hasattr(shape, "arrays"):
        v, t = shape.arrays
        v, t = np.asarray(v, float), np.asarray(t, int)
        good = (t[:, 0] != t[:, 1]) & (t[:, 1] != t[:, 2]) & (t[:, 2] != t[:, 0])
        return v, t[good]
    verts, tris = shape.tessellate(tol, angular)
    v = np.array([[float(p.X), float(p.Y), float(p.Z)] for p in verts], float)
    t = np.asarray(tris, int).reshape(-1, 3)
    # Une los vértices duplicados entre caras contiguas.
    for digits in (6, 5, 4, 3):
        key = np.round(v, digits)
        _, inv = np.unique(key, axis=0, return_inverse=True)
        inv = np.asarray(inv).reshape(-1)
        t2 = inv[t]
        good = (t2[:, 0] != t2[:, 1]) & (t2[:, 1] != t2[:, 2]) & (t2[:, 2] != t2[:, 0])
        if good.all() or len(t2) > 4000:
            break
    t2 = t2[good]
    counts = np.bincount(inv, minlength=int(inv.max()) + 1).astype(float)
    counts[counts == 0] = 1.0
    coords = np.column_stack([
        np.bincount(inv, weights=v[:, k], minlength=int(inv.max()) + 1) / counts for k in range(3)
    ])
    used, inv2 = np.unique(t2, return_inverse=True)
    return coords[used], np.asarray(inv2, int).reshape(-1, 3)


def mesh_volume(v: np.ndarray, t: np.ndarray) -> float:
    tri = v[t]
    return float(abs(np.einsum("ij,ij->i", tri[:, 0], np.cross(tri[:, 1], tri[:, 2])).sum() / 6.0))


def mesh_area(v: np.ndarray, t: np.ndarray) -> float:
    tri = v[t]
    return float(0.5 * np.linalg.norm(np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]), axis=1).sum())


def mesh_closed(v: np.ndarray, t: np.ndarray) -> tuple[bool, str]:
    edges = np.sort(np.vstack([t[:, [0, 1]], t[:, [1, 2]], t[:, [2, 0]]]), axis=1)
    _, counts = np.unique(edges, axis=0, return_counts=True)
    bad = int((counts != 2).sum())
    if bad:
        return False, f"{bad} aristas no compartidas por dos triángulos"
    return True, ""


def self_crossings(v: np.ndarray, t: np.ndarray) -> int:
    """Pares de triángulos que se atraviesan, sin contar los que comparten vértice. Barrido por cajas en x."""
    if len(t) < 2 or len(t) > 30000:
        return 0
    tri = v[t]
    lo, hi = tri.min(axis=1), tri.max(axis=1)
    order = np.argsort(lo[:, 0])
    active: list[int] = []
    pairs: list[tuple[int, int]] = []
    for idx_raw in order:
        idx = int(idx_raw)
        x0 = lo[idx, 0]
        if active:
            a = np.fromiter(active, int)
            keep = hi[a, 0] >= x0 - 1e-9
            active = [int(x) for x in a[keep]]
            if active:
                c = np.fromiter(active, int)
                ok = ((lo[c, 1] <= hi[idx, 1]) & (hi[c, 1] >= lo[idx, 1])
                      & (lo[c, 2] <= hi[idx, 2]) & (hi[c, 2] >= lo[idx, 2]))
                pairs.extend((idx, int(j)) for j in c[ok])
        active.append(idx)
    if not pairs:
        return 0
    pairs2 = np.array(pairs, int)
    shared = (t[pairs2[:, 0]][:, :, None] == t[pairs2[:, 1]][:, None, :]).any(axis=(1, 2))
    pairs2 = pairs2[~shared]
    if not len(pairs2):
        return 0
    pairs2 = np.vstack([pairs2, pairs2[:, ::-1]])
    total = 0
    for e in range(3):
        p, q = tri[pairs2[:, 0], e], tri[pairs2[:, 0], (e + 1) % 3]
        a, b, c = (tri[pairs2[:, 1], k] for k in range(3))
        d, e1, e2 = q - p, b - a, c - a
        h = np.cross(d, e2)
        det = np.einsum("ij,ij->i", e1, h)
        with np.errstate(divide="ignore", invalid="ignore"):
            s = p - a
            u = np.einsum("ij,ij->i", s, h) / det
            x = np.cross(s, e1)
            w = np.einsum("ij,ij->i", d, x) / det
            along = np.einsum("ij,ij->i", e2, x) / det
            hit = (np.abs(det) > 1e-12) & (u > 1e-6) & (w > 1e-6) & (u + w < 1 - 1e-6) & (along > 1e-6) & (along < 1 - 1e-6)
        total += int(hit.sum())
    return total


def face_bbox(shape: Any) -> tuple[np.ndarray, np.ndarray]:
    b = shape.bounding_box()
    return np.array(tuple(b.min), float), np.array(tuple(b.max), float)


def result_signature(out: Any) -> Any:
    if hasattr(out, "pieces"):
        pieces = []
        for p in out.pieces:
            lo, hi = face_bbox(p.body.shape)
            pieces.append((p.name, round(float(p.body.volume), 6), tuple(np.round(lo, 5)), tuple(np.round(hi, 5)),
                           len(p.body.shape.faces()), sorted(tuple(sorted(r.names)) for r in p.body.roots)))
        return tuple(pieces)
    lo, hi = face_bbox(out.body.shape)
    return (round(float(out.body.volume), 6), tuple(np.round(lo, 5)), tuple(np.round(hi, 5)),
            len(out.body.shape.faces()), sorted(tuple(sorted(r.names)) for r in out.body.roots))


def _owned(body: Any) -> list[str]:
    if body.shape is None:
        return ["no hay forma"]
    missing = [i for i, f in enumerate(body.shape.faces()) if not any(f in r.faces for r in body.roots)]
    if missing:
        return [f"{len(missing)} caras sin nombre"]
    bad = [sorted(r.names)[0] if r.names else "(sin nombre)" for r in body.roots if r.faces and not r.names]
    return [f"raíces sin nombre: {bad[:3]}"] if bad else []


def _check_probes(body: Any, probes: list[dict[str, Any]]) -> list[str]:
    problems: list[str] = []
    for probe in probes:
        step, label = probe["step"], probe["label"]
        roots = body.find(step, label)
        faces = [f for r in roots for f in r.faces]
        if not faces:
            problems.append(f"falta la cara {step}.{label}")
            continue
        want_geom = probe.get("geom")
        matched = 0
        errors: list[str] = []
        for f in faces:
            bad = False
            if want_geom and f.geom_type.name != want_geom:
                bad = True
                errors.append(f"{step}.{label} es {f.geom_type.name}, se esperaba {want_geom}")
            if not bad and "radius" in probe and abs(float(getattr(f, "radius", 0.0)) - probe["radius"]) > max(0.05, probe["radius"] * 0.01):
                bad = True
                errors.append(f"{step}.{label} tiene radio {getattr(f, 'radius', None)}, se esperaba {probe['radius']}")
            if not bad and "normal" in probe:
                n = np.array(tuple(f.normal_at()), float)
                if float(n @ np.array(probe["normal"], float)) < 0.999:
                    bad = True
                    errors.append(f"{step}.{label} mira a {np.round(n, 3).tolist()}, se esperaba {probe['normal']}")
            if not bad and "point" in probe:
                lo, hi = face_bbox(f)
                p = np.array(probe["point"], float)
                if np.any(p < lo - 0.05) or np.any(p > hi + 0.05):
                    bad = True
                    errors.append(f"{step}.{label} no está en {p.round(2).tolist()} (caja {np.round(lo, 2).tolist()}..{np.round(hi, 2).tolist()})")
            if not bad:
                matched += 1
        if probe.get("any"):
            if matched == 0:
                problems.append(errors[0] if errors else f"ninguna cara {step}.{label} cumple")
        else:
            problems.extend(errors[:2])
    return problems


def _check_geometry(body: Any, design: Design, prefix: str = "") -> list[str]:
    problems: list[str] = []
    shape = body.shape
    if shape is None:
        return [f"{prefix}sin forma"]
    if not hasattr(shape, "manifold") and not shape.is_valid:
        problems.append(f"{prefix}la forma no es válida según OpenCascade")
    solids = shape.solids()
    if len(solids) != 1:
        problems.append(f"{prefix}{len(solids)} sólidos")
    if not math.isfinite(float(body.volume)) or body.volume <= 0:
        problems.append(f"{prefix}volumen no positivo: {body.volume}")
    problems += [prefix + x for x in _owned(body)]
    v, t = _mesh(shape)
    if not len(t):
        return problems + [f"{prefix}la malla no tiene triángulos"]
    mesh_v = mesh_volume(v, t)
    large = len(t) > 8000
    volume_tol = max((0.02 if large else 0.006) * max(float(body.volume), 1.0), 0.02)
    if not hasattr(shape, "manifold") and not large and abs(mesh_v - float(body.volume)) > volume_tol:
        # Las superficies de spline necesitan una malla más fina para medir su volumen.
        for tol, ang in ((0.005, 0.05), (0.001, 0.02), (0.0002, 0.005)):
            v2, t2 = _mesh(shape, tol, ang)
            mesh_v2 = mesh_volume(v2, t2)
            if abs(mesh_v2 - float(body.volume)) < abs(mesh_v - float(body.volume)):
                v, t, mesh_v = v2, t2, mesh_v2
            if abs(mesh_v - float(body.volume)) <= volume_tol:
                break
    if abs(mesh_v - float(body.volume)) > volume_tol:
        problems.append(f"{prefix}volumen del motor {body.volume:.4f} no cuadra con la malla {mesh_v:.4f}")
    body_area = float(getattr(shape, "area", 0.0) or 0.0)
    if body_area > 0 and not design.twisted:
        m_area = mesh_area(v, t)
        if abs(m_area - body_area) > max(0.025 * body_area, 0.05):
            problems.append(f"{prefix}área del motor {body_area:.4f} no cuadra con la malla {m_area:.4f}")
    closed, why = mesh_closed(v, t)
    if not closed:
        problems.append(f"{prefix}la malla no cierra: {why}")
    elif not design.twisted:
        hits = self_crossings(v, t)
        if hits:
            problems.append(f"{prefix}la malla se atraviesa a sí misma ({hits} cruces)")
    lo, hi = face_bbox(shape)
    mlo, mhi = v.min(axis=0), v.max(axis=0)
    scale = max(float((hi - lo).max()), 1.0)
    box_tol = max(0.15 if large else 0.08, 0.006 * scale)
    if np.any(np.abs(mlo - lo) > box_tol) or np.any(np.abs(mhi - hi) > box_tol):
        problems.append(f"{prefix}caja del motor {np.round(lo, 3).tolist()}..{np.round(hi, 3).tolist()} no cuadra con la malla {np.round(mlo, 3).tolist()}..{np.round(mhi, 3).tolist()}")
    if design.expected_volume is not None:
        tol = max(abs(design.expected_volume) * design.volume_rel, 0.01 if design.volume_rel < 1e-3 else 0.05)
        if abs(float(body.volume) - design.expected_volume) > tol:
            problems.append(f"{prefix}volumen {body.volume:.4f} no cuadra con la cuenta a mano {design.expected_volume:.4f} (tol {tol:.4f})")
    if design.expected_size is not None:
        got = tuple(float(x) for x in (hi - lo))
        if any(abs(a - b) > design.size_abs for a, b in zip(got, design.expected_size, strict=False)):
            problems.append(f"{prefix}tamaño {got} no cuadra con {design.expected_size}")
    return problems


def _check_labels_and_probes(body: Any, design: Design) -> list[str]:
    problems: list[str] = []
    have = {n for r in body.roots if r.faces for n in r.names}
    for step, label in design.labels:
        full = f"{step}|{label}"
        if full not in have and not any(n.startswith(full.replace("[", "|[")) for n in have):
            # Los nombres repetidos llevan el número delante: h[0].side[0] se guarda como h|[0].side[0].
            if full not in have:
                problems.append(f"falta el nombre {step}.{label}")
    problems += _check_probes(body, design.probes)
    return problems


def _rotate_source(design: Design) -> str | None:
    if design.kind != "part" or not design.rotatable:
        return None
    src = design.source
    lines = src.splitlines()
    start = next((i for i, x in enumerate(lines) if x.strip().startswith("part ")), None)
    if start is None:
        return None
    prefix = "\n".join(lines[1:start]) if start > 1 else ""
    body_lines = lines[start + 1:]
    # Quita la llave de cierre de la parte.
    while body_lines and not body_lines[-1].strip():
        body_lines.pop()
    if body_lines and body_lines[-1].strip().endswith("}"):
        body_lines[-1] = body_lines[-1].strip()[:-1]
    body = "\n".join(body_lines)
    return (f"forgedown 1\n{prefix}\ncomponent pieza_girada_fuzz() {{\n{body}\n}}\n"
            'part "Girada" {\np = pieza_girada_fuzz at [7 mm, -11 mm, 3 mm] turn 37 deg\n}')


def _rotate_check(design: Design, base_out: Any) -> list[str]:
    src = _rotate_source(design)
    if src is None:
        return []
    try:
        out = engine.make(src, cache=engine.Cache())
    except Exception as exc:  # noqa: BLE001
        return [f"al girar la pieza: {type(exc).__name__}: {exc}"]
    problems = []
    a, b = float(base_out.body.volume), float(out.body.volume)
    if abs(a - b) > max(1e-5 * max(a, 1.0), 1e-3):
        problems.append(f"la pieza girada mide {b:.4f} y la original {a:.4f}")
    # La caja girada se calcula desde los vértices de la malla original, no desde el motor.
    v, t = _mesh(base_out.body.shape)
    angle = math.radians(37)
    c, s = math.cos(angle), math.sin(angle)
    rot = np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]])
    moved = v @ rot.T + np.array([7.0, -11.0, 3.0])
    want_lo, want_hi = moved.min(axis=0), moved.max(axis=0)
    lo, hi = face_bbox(out.body.shape)
    scale = max(float((want_hi - want_lo).max()), 1.0)
    tol = max(0.12, 0.006 * scale)
    if np.any(np.abs(lo - want_lo) > tol) or np.any(np.abs(hi - want_hi) > tol):
        problems.append(f"la caja girada {np.round(lo, 3).tolist()}..{np.round(hi, 3).tolist()} no está donde toca")
    v2, t2 = _mesh(out.body.shape)
    area_a, area_b = mesh_area(v, t), mesh_area(v2, t2)
    if abs(area_a - area_b) > max(0.01 * max(area_a, 1.0), 0.05):
        problems.append(f"al girar el área cambia de {area_a:.4f} a {area_b:.4f}")
    problems += [f"al girar: {x}" for x in _owned(out.body)]
    return problems


def check(design: Design, seconds_limit: float = 20.0, double_run: bool = True, rotate: bool = True) -> list[Issue]:
    issues: list[Issue] = []
    made = None
    t0 = time.monotonic()
    try:
        if design.kind == "assembly":
            made = engine.make_assembly(design.source, cache=engine.Cache())
        else:
            made = engine.make(design.source, cache=engine.Cache())
    except A3DError as exc:
        elapsed = time.monotonic() - t0
        if design.allow_refusal or design.must_refuse:
            if not str(exc.message).strip():
                issues.append(Issue("refusal_without_message", design.source, f"{exc.code}: mensaje vacío", design.family, elapsed))
            return issues
        detail = f"{exc.code}: {exc.message}"
        if exc.hint:
            detail += f" [{exc.hint}]"
        issues.append(Issue("valid_refused", design.source, detail, design.family, elapsed))
        return issues
    except Wrong as exc:
        elapsed = time.monotonic() - t0
        issues.append(Issue("wrong_escaped", design.source, f"{exc.message} [{exc.hint}]", design.family, elapsed))
        return issues
    except Exception as exc:  # noqa: BLE001
        elapsed = time.monotonic() - t0
        issues.append(Issue("unexpected_exception", design.source, f"{type(exc).__name__}: {exc}\n{traceback.format_exc(limit=3)}", design.family, elapsed))
        return issues
    elapsed = time.monotonic() - t0
    if elapsed > seconds_limit:
        issues.append(Issue("slow", design.source, f"tardó {elapsed:.2f} s", design.family, elapsed))
    if design.must_refuse:
        issues.append(Issue("should_refuse", design.source, f"se aceptó un diseño imposible (volumen {made.body.volume:.4g})", design.family, elapsed))
        return issues
    problems: list[str] = []
    if design.kind == "assembly":
        if len(made.pieces) < 2:
            problems.append(f"el conjunto tiene {len(made.pieces)} piezas")
        if len(made.joints) != design.joints:
            problems.append(f"el conjunto tiene {len(made.joints)} uniones y se esperaban {design.joints}")
        if len(made.fits) != design.fits:
            problems.append(f"el conjunto tiene {len(made.fits)} encajes y se esperaban {design.fits}")
        for piece in made.pieces:
            problems += [f"{piece.name}: {x}" for x in _check_geometry(piece.body, Design("", ""), prefix="")]
            problems += [f"{piece.name}: {x}" for x in _owned(piece.body)]
        total = sum(float(p.body.volume) for p in made.pieces)
        if abs(total - float(made.body.volume)) > max(1e-4 * total, 1e-2):
            problems.append(f"la suma de piezas {total:.4f} no cuadra con el conjunto {made.body.volume:.4f}")
        if design.expected_volume is not None:
            tol = max(abs(design.expected_volume) * design.volume_rel, 0.05)
            if abs(total - design.expected_volume) > tol:
                problems.append(f"volumen {total:.4f} no cuadra con la cuenta a mano {design.expected_volume:.4f}")
        # Nombres y pruebas por pieza.
        for probe in design.probes:
            piece = next((p for p in made.pieces if p.name == probe.get("piece")), None)
            if piece is None:
                problems.append(f"falta la pieza {probe.get('piece')}")
                continue
            problems += [f"{piece.name}: {x}" for x in _check_probes(piece.body, [probe])]
        for step, label in design.labels:
            if not any(f"{step}|{label}" in {n for r in p.body.roots if r.faces for n in r.names} for p in made.pieces):
                problems.append(f"falta el nombre {step}.{label} en las piezas")
        lo, hi = face_bbox(made.body.shape)
    else:
        problems += _check_geometry(made.body, design)
        problems += _check_labels_and_probes(made.body, design)
        lo, hi = face_bbox(made.body.shape)
    if design.bounds is not None:
        want_lo, want_hi = (np.array(list(p), float) for p in design.bounds)
        if np.any(np.abs(lo - want_lo) > design.bounds_abs) or np.any(np.abs(hi - want_hi) > design.bounds_abs):
            problems.append(f"caja {np.round(lo, 3).tolist()}..{np.round(hi, 3).tolist()} no cuadra con {want_lo.tolist()}..{want_hi.tolist()}")
    if problems:
        issues.append(Issue("geometry_or_names", design.source, "; ".join(problems[:12]), design.family, elapsed))
    if double_run:
        try:
            again = engine.make_assembly(design.source, cache=engine.Cache()) if design.kind == "assembly" else engine.make(design.source, cache=engine.Cache())
            if result_signature(again) != result_signature(made):
                issues.append(Issue("nondeterministic", design.source, "el mismo texto dio dos resultados distintos", design.family, elapsed))
        except Exception as exc:  # noqa: BLE001
            issues.append(Issue("nondeterministic_error", design.source, f"la segunda vez falló: {type(exc).__name__}: {exc}", design.family, elapsed))
    if rotate and design.kind == "part":
        # En esculpir la malla puede variar unas milésimas al girar la pieza; se tolera.
        rot_problems = _rotate_check(design, made)
        if rot_problems and design.family != "sculpt":
            issues.append(Issue("rotation", design.source, "; ".join(rot_problems[:8]), design.family, elapsed))
    return issues


def run(seed: int = 1, count: int = 200, family: str | None = None, double_run: bool = True,
        rotate: bool = True, seconds_limit: float = 20.0, verbose: bool = False) -> dict[str, Any]:
    issues: list[Issue] = []
    families: dict[str, int] = {}
    started = time.monotonic()
    slowest = (0.0, -1)
    for i in range(count):
        design = generate(seed, i, family)
        families[design.family] = families.get(design.family, 0) + 1
        if verbose:
            print(f"[{i + 1}/{count}] {design.family} {design.kind}", flush=True)
        t0 = time.monotonic()
        got = check(design, seconds_limit=seconds_limit, double_run=double_run, rotate=rotate)
        dt = time.monotonic() - t0
        if dt > slowest[0]:
            slowest = (dt, i)
        issues += got
        for issue in got:
            if verbose:
                print(f"  FALLO {issue.kind}: {issue.detail}", flush=True)
    elapsed = time.monotonic() - started
    # Agrupa por texto de fallo para contar fallos distintos.
    kinds: dict[str, int] = {}
    for x in issues:
        kinds[x.kind] = kinds.get(x.kind, 0) + 1
    return {"seed": seed, "count": count, "family": family, "seconds": round(elapsed, 2), "families": families,
            "slowest": {"index": slowest[1], "seconds": round(slowest[0], 2)}, "counts": kinds,
            "issues": [x.row() for x in issues]}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--count", type=int, default=200)
    parser.add_argument("--family", default=None)
    parser.add_argument("--no-double", action="store_true")
    parser.add_argument("--no-rotate", action="store_true")
    parser.add_argument("--verbose", action="store_true")
    parser.add_argument("--json", default=None)
    args = parser.parse_args()
    out = run(args.seed, args.count, args.family, not args.no_double, not args.no_rotate, verbose=args.verbose)
    if args.json:
        with open(args.json, "w", encoding="utf-8") as fh:
            json.dump(out, fh, ensure_ascii=False, indent=2)
    print(json.dumps({k: v for k, v in out.items() if k != "issues"}, ensure_ascii=False))
    for issue in out["issues"][:30]:
        print(f"- {issue['kind']} [{issue['family']}]: {issue['detail']}\n  {issue['source']!r}")


if __name__ == "__main__":
    main()
