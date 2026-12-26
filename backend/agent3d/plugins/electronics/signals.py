"""Señales rápidas: impedancia, retardo, pares y rebotes de las pistas de una placa importada. Siempre borrador.

La sección de cada pista (su ancho, el plano de arriba y el de abajo, el aislante de en medio) se resuelve como un campo eléctrico en dos dimensiones, no con fórmulas de manual.
El rebote, con ondas que van y vienen por los tramos: cada cambio de impedancia devuelve una parte.
No ve vías como discontinuidad, diafonía entre señales distintas, ni lo que hay dentro de los chips.
"""

from __future__ import annotations

import math
import re
from functools import lru_cache
from typing import Any

import numpy as np

from ...core.errors import A3DError

C0 = 299_792_458.0
FR4, TAND = 4.3, 0.02  # Lo que se supone si la placa no dice su aislante
CELL = 0.1  # mm: finura con la que se mira si hay cobre debajo
NOTE = "Borrador: líneas sin vías ni diafonía, rebote sin contar pérdidas (sale algo peor de lo que es), barniz sin contar y chips ideales. Compara con la calculadora del fabricante de la placa antes de pedirla."
PAIRS = ((r"\+$", "-"), (r"_P$", "_N"), (r"(?<=[A-Z\d])P$", "N"), (r"DP$", "DM"), (r"_P(?=[_.\d])", "_N"))


# --- La placa por capas ------------------------------------------------------------------------------


def levels(copper: dict[str, Any]) -> tuple[list[dict[str, Any]], bool]:
    """Las capas de cobre de arriba abajo, cada una con su altura y el aislante que tiene debajo. Y si el aislante es supuesto."""
    names, stack = copper["layers"], copper.get("stackup") or []
    known = [x for x in stack if x["name"] in names]
    if len(known) != len(names):
        gap = max(copper["thickness_mm"] - 0.035 * len(names), 0.1) / max(len(names) - 1, 1)
        stack = [y for k, n in enumerate(names) for y in ([{"name": n, "mm": 0.035}] + ([{"name": "", "mm": gap, "er": FR4, "tand": TAND}] if k < len(names) - 1 else []))]
    out, z = [], 0.0
    for x in stack:
        if x["name"] in names:
            out.append({"name": x["name"], "t": x["mm"] or 0.035, "z": z, "h": 0.0, "er": 0.0, "tand": 0.0})
        elif out:
            here = out[-1]
            total = here["h"] + x["mm"]
            if total > 0:
                here["er"] = (here["er"] * here["h"] + x["er"] * x["mm"]) / total
                here["tand"] = (here["tand"] * here["h"] + x["tand"] * x["mm"]) / total
            here["h"] = total
        z += x["mm"]
    return out, len(known) != len(names)


class Planes:
    """Dónde hay zona de cobre en cada capa."""

    def __init__(self, copper: dict[str, Any]) -> None:
        points = [p for t in copper["tracks"] for p in (t["start"], t["end"])] + [[p["x"], p["y"]] for p in copper["pads"]]
        points += [p for z in copper["zones"] for poly in z["filled_polygons"] or z["polygons"] for p in poly]
        at = np.asarray(points or [[0, 0]], float)
        self.low = at.min(axis=0) - 1
        self.shape = np.maximum(((at.max(axis=0) + 1 - self.low) / CELL).astype(int) + 1, 1)
        self.copper, self.masks = copper, {}

    def on(self, layer: str, x: float, y: float) -> bool:
        if layer not in self.masks:
            from PIL import Image, ImageDraw

            image = Image.new("1", (int(self.shape[0]), int(self.shape[1])))
            draw = ImageDraw.Draw(image)
            for z in self.copper["zones"]:
                if layer in z["layers"]:
                    for poly in z["filled_polygons"] or z["polygons"]:
                        if len(poly) > 2:
                            draw.polygon([((a - self.low[0]) / CELL, (b - self.low[1]) / CELL) for a, b in poly], fill=1)
            self.masks[layer] = np.asarray(image)
        i, j = int((x - self.low[0]) / CELL), int((y - self.low[1]) / CELL)
        mask = self.masks[layer]
        return 0 <= j < mask.shape[0] and 0 <= i < mask.shape[1] and bool(mask[j, i])


# --- La sección, como campo eléctrico ----------------------------------------------------------------


def _axis(marks: list[float], fine: float, end: float) -> np.ndarray:
    """Una malla fina junto a las marcas, que se abre al alejarse."""
    cuts = sorted({round(m, 7) for m in marks} | {0.0, end})
    out = [0.0]
    edges = np.array(sorted(set(marks)))
    for a, b in zip(cuts, cuts[1:], strict=False):
        inside = []
        x, y = a, b
        left, right = [], []
        while True:  # Desde los dos extremos, para que la malla sea fina en ambos
            step_l = max(fine, 0.18 * float(np.min(np.abs(edges - x))))
            step_r = max(fine, 0.18 * float(np.min(np.abs(edges - y))))
            if step_l + step_r >= y - x:
                break
            if step_l <= step_r:
                x += step_l
                left.append(x)
            else:
                y -= step_r
                right.append(y)
        inside = left + right[::-1]
        out += [*inside, b]
    return np.array(out)


@lru_cache(maxsize=2048)
def section(width: float, thick: float, below: tuple[float, float] | None, above: tuple[float, float] | None, gap: float | None = None) -> tuple[float, float]:
    """`(impedancia, permitividad efectiva)` de una pista sobre un plano a `below` = (mm, er), bajo otro a `above`, o con aire.
    Con `gap`, la de una pista de un par que lleva señales opuestas: la diferencial es el doble."""
    from scipy.sparse import coo_matrix
    from scipy.sparse.linalg import spsolve

    if below is None:
        below, above = above, None
    if below is None:
        raise ValueError("Una pista sin plano no tiene impedancia definida")
    h, er = below
    top = h + thick
    reach = 12 * max(h, width, thick, above[0] if above else 0.0) + (gap or 0.0)
    ceiling = top + above[0] if above else top + reach
    x0 = gap / 2 if gap is not None else 0.0  # Media sección: el eje de simetría está en x = 0
    x1 = x0 + (width if gap is not None else width / 2)
    fine = min(width, h, thick * 2, gap or 1e9, above[0] if above else 1e9) / 14
    xs, ys = _axis([x0, x1], fine, x1 + reach), _axis([0.0, h, top] + ([ceiling] if above else []), fine, ceiling)
    nx, ny = len(xs), len(ys)
    dx, dy = np.diff(xs), np.diff(ys)
    middle = (ys[:-1] + ys[1:]) / 2
    # Por debajo de la pista, su aislante; por encima, el de arriba o aire
    layer = np.where(middle < h, er, above[1] if above else 1.0)
    number = np.arange(nx * ny).reshape(ny, nx)
    X, Y = np.meshgrid(xs, ys)
    trace = (X >= x0 - 1e-9) & (X <= x1 + 1e-9) & (Y >= h - 1e-9) & (Y <= top + 1e-9)
    ground = (np.arange(ny)[:, None] == 0) | (np.arange(ny)[:, None] == ny - 1) | (np.arange(nx)[None, :] == nx - 1)
    if gap is not None:
        ground = ground | (np.arange(nx)[None, :] == 0)  # Entre dos señales opuestas hay un cero
    fixed = (trace | ground).ravel()
    volts = np.where(trace, 1.0, 0.0).ravel()

    def charge(eps: np.ndarray) -> float:
        half_x = np.concatenate([[0], dx]) / 2 + np.concatenate([dx, [0]]) / 2
        across = (np.concatenate([[0], eps * dy]) + np.concatenate([eps * dy, [0]]))[:, None] / 2 / dx[None, :]
        along = (eps / dy)[:, None] * half_x[None, :]
        a = np.concatenate([number[:, :-1].ravel(), number[:-1].ravel()])
        b = np.concatenate([number[:, 1:].ravel(), number[1:].ravel()])
        g = np.concatenate([across.ravel(), along.ravel()])
        m = coo_matrix((np.concatenate([g, g, -g, -g]), (np.concatenate([a, b, a, b]), np.concatenate([a, b, b, a]))), shape=(nx * ny, nx * ny)).tocsr()
        free = np.flatnonzero(~fixed)
        v = volts.copy()
        v[free] = spsolve(m[free][:, free].tocsc(), -(m[free] @ volts))
        return float(v @ (m @ v)) * (1 if gap is not None else 2) * 8.8541878128e-12

    c, bare = charge(layer), charge(np.ones_like(layer))
    return 1 / (C0 * math.sqrt(c * bare)), c / bare


# --- El rebote ---------------------------------------------------------------------------------------


def bounce(line: list[tuple[float, float]], rise: float, volts: float, driver: float, load: float, farads: float) -> dict[str, float]:
    """Un flanco por una línea de tramos `(ohmios, segundos)`: cuánto se pasa, cuánto rebota y cuándo queda quieta en el extremo."""
    total = sum(t for _, t in line)
    step = min(rise / 40, max(total / 60, rise / 400))
    count = [max(1, round(t / step)) for _, t in line]
    z = [o for o, _ in line]
    right = [np.zeros(n) for n in count]
    left = [np.zeros(n) for n in count]
    goal = volts * load / (load + driver)
    steps = min(int((14 * total + 5 * rise + 12 * z[-1] * farads) / step), 60_000)
    held, seen = 0.0, np.empty(steps)
    companion = step / (2 * farads) if farads else 0.0
    past = 0.0
    for k in range(steps):
        p = k % 1_000_000
        ends = [(r[p % n], q[p % n]) for r, q, n in zip(right, left, count, strict=True)]  # Lo que llega a cada extremo
        source = volts * min((k + 1) * step / rise, 1.0)
        # Principio: el que manda, con su resistencia
        back = ends[0][1]
        v = (source / driver + 2 * back / z[0]) / (1 / driver + 1 / z[0])
        right[0][p % count[0]] = v - back
        for j in range(len(z) - 1):
            on, off = ends[j][0], ends[j + 1][1]
            v = (2 * on / z[j] + 2 * off / z[j + 1]) / (1 / z[j] + 1 / z[j + 1])
            left[j][p % count[j]] = v - on
            right[j + 1][p % count[j + 1]] = v - off
        on = ends[-1][0]
        g = 1 / z[-1] + 1 / load + (1 / companion if companion else 0.0)
        v = (2 * on / z[-1] + ((held / companion + past) if companion else 0.0)) / g
        if companion:
            past = (v - held) / companion - past
        held = v
        left[-1][p % count[-1]] = v - on
        seen[k] = v
    top = int(np.argmax(seen))
    away = np.flatnonzero(np.abs(seen - goal) > 0.1 * abs(goal))
    return {"goal_V": goal, "peak_V": float(seen[top]), "dip_V": float(goal - seen[top:].min()), "settle_ns": float((away[-1] + 1 if len(away) else 0) * step * 1e9)}


# --- La placa entera ---------------------------------------------------------------------------------


def partner(net: str, nets: set[str]) -> str | None:
    """La otra mitad de un par diferencial, por su nombre."""
    for how, other in PAIRS:
        if re.search(how, net, re.I) and (twin := re.sub(how, other, net, count=1, flags=re.I)) in nets and twin != net:
            return twin
    return None


def _gap(track: dict[str, Any], others: dict[str, np.ndarray]) -> float | None:
    """El hueco hasta la otra pista del par, si va a su lado."""
    lines = others.get(track["layer"])
    if lines is None:
        return None
    middle = (np.asarray(track["start"]) + np.asarray(track["end"])) / 2
    a, b = lines[:, :2], lines[:, 2:4]
    way = b - a
    s = np.clip(((middle - a) * way).sum(1) / np.maximum((way**2).sum(1), 1e-12), 0, 1)
    far = np.hypot(*(a + way * s[:, None] - middle).T)
    k = int(np.argmin(far))
    gap = float(far[k] - (lines[k, 4] + track["width"]) / 2)
    return gap if 0.01 < gap < 4 * track["width"] else None


def analyze(copper: dict[str, Any], *, rise_ns: float, nets: list[str], volts: float = 3.3, driver_ohm: float = 25.0, load_pF: float = 5.0, limit: int = 40, job: Any = None) -> dict[str, Any]:
    """Cada red con pistas: largo, retardo, impedancia, rebote; y cada par, su impedancia y su desajuste."""
    stack, guessed = levels(copper)
    place = {x["name"]: k for k, x in enumerate(stack)}
    planes = Planes(copper)
    tracks: dict[str, list[dict[str, Any]]] = {}
    for t in copper["tracks"]:
        if t["net"] and t["length"] > 0 and t["width"] > 0 and t["layer"] in place:
            tracks.setdefault(t["net"], []).append(t)
    names = set(tracks)
    poured = {z["net"] for z in copper["zones"]}
    if nets:
        if missing := [n for n in nets if n not in names]:
            raise A3DError("not_found", f"No hay pistas de la red «{missing[0]}».", status=404, hint="Los nombres son los de KiCad, con su ruta: /CSI/CLK+.")
        chosen = list(dict.fromkeys([*nets, *(q for n in nets if (q := partner(n, names)))]))
    else:  # Las que no son de alimentación
        chosen = [n for n in names if n not in poured and not re.search(r"(^|/)\+|\b(GND|VCC|VDD|VIN|VBUS)", n, re.I)]
    ends: dict[str, int] = {}
    for p in copper["pads"]:
        ends[p["net"]] = ends.get(p["net"], 0) + 1
    rise = rise_ns * 1e-9
    knee = 0.35 / rise

    def cross(t: dict[str, Any], gap: float | None) -> tuple[float, float, float] | None:
        """`(impedancia, permitividad, dB)` de un tramo; None si no tiene plano ni encima ni debajo."""
        k = place[t["layer"]]
        points = t.get("points") or [t["start"], t["end"]]
        x, y = np.mean(points[len(points) // 2 - 1 : len(points) // 2 + 1], axis=0)
        sides: list[tuple[float, float] | None] = []
        tand = TAND
        for way in (1, -1):
            j, tall, weighed = k, 0.0, 0.0
            while 0 <= j + way < len(stack):
                between = stack[j if way == 1 else j - 1]
                tall, weighed = tall + between["h"], weighed + between["h"] * between["er"]
                tand = between["tand"] or tand
                j += way
                if planes.on(stack[j]["name"], x, y):
                    break
                tall, weighed = tall + stack[j]["t"], weighed + stack[j]["t"] * between["er"]
            else:
                tall = 0.0
            sides.append((round(tall, 3), round(weighed / tall, 2)) if tall > 0 else None)
        below, above = sides
        if below is None and above is None:
            return None
        if k == 0:
            above = None
        elif k == len(stack) - 1:
            below = None
        # Un plano mucho más lejos que el otro apenas cuenta; y sin él, el aislante de ese lado se toma por aire
        width = round(t["width"], 3)
        ohms, eff = section(width, round(stack[k]["t"], 3), below, above, None if gap is None else round(gap, 2))
        er = (below or above or (0, FR4))[1]
        metal = math.sqrt(math.pi * knee * 4e-7 * math.pi * 1.72e-8) / (ohms * width * 1e-3)  # Piel del cobre, por un lado
        diel = math.pi * knee / C0 * er * max(eff - 1, 0) / (math.sqrt(eff) * max(er - 1, 1e-6)) * tand
        return ohms, eff, 8.686 * (metal + diel)

    def walk(net: str, twin: str | None) -> dict[str, Any]:
        others: dict[str, Any] = {}
        for t in tracks.get(twin or "", []):
            others.setdefault(t["layer"], []).append([*t["start"], *t["end"], t["width"]])
        others = {k: np.asarray(v, float) for k, v in others.items()}
        long = delay = bare = db = coupled = pairwise = 0.0
        line: list[tuple[float, float]] = []
        weights: dict[float, float] = {}
        for t in tracks[net]:
            long += t["length"]
            got = cross(t, None)
            if got is None:
                bare += t["length"]
                got = (120.0, (1 + FR4) / 2, 0.0)
            ohms, eff, loss = got
            took = t["length"] * 1e-3 * math.sqrt(eff) / C0
            delay, db = delay + took, db + loss * t["length"] * 1e-3
            weights[round(ohms, 1)] = weights.get(round(ohms, 1), 0.0) + t["length"]
            line.append((ohms, took))
            if others and (gap := _gap(t, others)) is not None and (odd := cross(t, gap)) is not None:
                coupled, pairwise = coupled + t["length"], pairwise + 2 * odd[0] * t["length"]
        ordered = sorted(weights)
        tail = (sum(weights.values()) - weights[ordered[0]]) if len(ordered) > 1 else 0
        out = {"length_mm": round(long, 2), "delay_ps": round(delay * 1e12, 1), "ohm": round(sum(o * w for o, w in weights.items()) / long, 1),
               "loss_dB": round(db, 2), "pads": ends.get(net, 0), "_line": line, "_bare": bare, "_delay": delay}
        if tail and ordered[-1] - ordered[0] > 5:
            out["ohm_range"] = [ordered[0], ordered[-1]]
        if coupled > 0:
            out["_pair"] = (pairwise / coupled, coupled / long)
        return out

    seen: dict[str, dict[str, Any]] = {}
    for k, net in enumerate(chosen):
        if job and k % 25 == 0:
            job.progress(0.05 + 0.85 * k / len(chosen), "Mirando las pistas rápidas")
        seen[net] = walk(net, partner(net, names))
    warnings: list[dict[str, Any]] = []
    bits = rise / 6  # Con menos retardo que esto, el rebote se pierde dentro del flanco
    rows, pairs = [], []
    for net, x in seen.items():
        line, bare, took = x.pop("_line"), x.pop("_bare"), x.pop("_delay")
        x["_two"] = x.pop("_pair", None)
        row = {"net": net, **{a: b for a, b in x.items() if a != "_two"}, "long": took > bits}
        if row["pads"] > 2:
            row["branched"] = True  # El rebote se calcula como si fuera una línea sin ramas
        if bare > 0.5:
            row["no_plane_mm"] = round(bare, 2)
            if took > bits and bare > max(3.0, 0.1 * x["length_mm"]):  # Los claros junto a un pad no cuentan
                warnings.append({"code": "no_return_plane", "level": "warning", "net": net, "text": f"«{net}» recorre {bare:.1f} mm sin un plano debajo ni encima: su corriente vuelve dando un rodeo.", "fix": "Pon una zona de masa en la capa de al lado."})
        rows.append(row)
        row["_line"] = line
        twin = partner(net, names)
        if twin in seen and (net < twin or twin not in chosen) and not any(net in p["nets"] for p in pairs):
            other = seen[twin]
            skew = abs(x["delay_ps"] - other["delay_ps"])
            pair = {"nets": [net, twin], "skew_mm": round(abs(x["length_mm"] - other["length_mm"]), 2), "skew_ps": round(skew, 1)}
            if x["_two"]:
                pair |= {"ohm": round(x["_two"][0], 1), "together": round(x["_two"][1], 2)}
            pairs.append(pair)
            if skew > 0.1 * rise_ns * 1000:
                warnings.append({"code": "pair_skew", "level": "warning", "net": net, "text": f"Las dos pistas de «{net}» llegan con {skew:.0f} ps de diferencia, más de una décima del flanco.", "fix": f"Alarga la corta unos {pair['skew_mm']:.1f} mm."})
    rows.sort(key=lambda r: -r["delay_ps"])
    paired = {n for p in pairs for n in p["nets"]}
    shown = rows[: None if nets else limit]
    for row in shown:
        line = row.pop("_line")
        if not row["long"] or row["net"] in paired:  # Un par lleva su terminación dentro del chip: su rebote no es este
            continue
        # Los tramos se juntan por impedancia: el dibujo no dice el orden si la red se ramifica
        joined: list[tuple[float, float]] = []
        for ohms, t in line:
            if joined and abs(joined[-1][0] - ohms) < 0.05 * ohms:
                a, b = joined[-1]
                joined[-1] = ((a * b + ohms * t) / (b + t), b + t)
            else:
                joined.append((ohms, t))
        if len(joined) > 12:
            joined = [(row["ohm"], sum(t for _, t in line))]
        got = bounce(joined, rise, volts, driver_ohm, 1e6, load_pF * 1e-12)
        over = got["peak_V"] - got["goal_V"]
        row |= {"overshoot_V": round(over, 2), "settle_ns": round(got["settle_ns"], 2)}
        if over > 0.15 * volts:
            row["series_ohm"] = round(max(row["ohm"] - driver_ohm, 0))
            warnings.append({"code": "reflection", "level": "warning", "net": row["net"], "text": f"«{row['net']}» se pasa {over:.2f} V al rebotar.", "fix": f"Pon unos {row['series_ohm']} Ω en serie junto a quien manda."})
    for row in rows:
        row.pop("_line", None)
    if guessed:
        warnings.append({"code": "stackup_assumed", "level": "warning", "text": "La placa no dice el grosor de sus aislantes: se reparten por igual y como FR4.", "fix": "Pon las capas en KiCad: Configuración de la placa, Apilado."})
    order = {"no_return_plane": 1, "pair_skew": 0, "reflection": 2, "stackup_assumed": -1}
    warnings.sort(key=lambda w: order[w["code"]])
    return {"rise_ns": rise_ns, "critical_mm": round(bits * C0 / math.sqrt((1 + FR4) / 2) * 1000, 1), "nets": shown, "more": len(rows) - len(shown), "pairs": pairs[: None if nets else limit],
            "warnings": warnings[: None if nets else limit], "more_warnings": 0 if nets else max(len(warnings) - limit, 0), "note": NOTE}
