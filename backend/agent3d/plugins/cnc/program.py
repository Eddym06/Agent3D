"""Lee el programa de una fresadora de tres ejes tal como lo leería la máquina: modos, ceros, arcos, ciclos de taladrado y herramientas.

Entiende lo común a Fanuc, GRBL y LinuxCNC. Lo que no entiende no se lo salta en silencio: sale en `issues` con su línea.
"""

from __future__ import annotations

import math
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

import numpy as np

RAPID, CUT, WAIT, CHANGE = 0, 1, 2, 3
KINDS = ["rapid", "cut", "wait", "change"]
SAG = 0.004  # mm que se separa como mucho un arco de sus trozos rectos
MAX_MOVES = 1_500_000
_WORD = re.compile(r"([A-Z])\s*([-+]?(?:\d+\.?\d*|\.\d+))")
_PLANE = {17: (0, 1, 2), 18: (2, 0, 1), 19: (1, 2, 0)}  # Los dos ejes del arco y el que avanza en hélice
_CENTRE = "IJK"
_TYPES = [("face", ("face", "planear")), ("ball", ("ball", "bola", "esfér", "spherical")), ("bull", ("bull", "radius mill", "tórica")), ("drill", ("drill", "broca")),
          ("vee", ("chamfer", "v-bit", "vbit", "engrav", "chaflán", "avellan", "countersink")), ("tap", ("tap", "macho")), ("flat", ("flat", "end mill", "endmill", "plana", "fresa"))]
# Cambian el recorrido y aquí no se simulan: el resultado no sería el de la máquina.
_REFUSED = {41: "compensación de radio (G41)", 42: "compensación de radio (G42)", 51: "escala (G51)", 68: "giro de coordenadas (G68)", 65: "macros (G65)", 66: "macros (G66)", 93: "avance inverso (G93)",
            16: "coordenadas polares (G16)", 10: "cambio de ceros (G10)", 92: "cambio de cero (G92)"}


@dataclass
class Program:
    moves: np.ndarray  # (n, 9): x, y, z, tipo, avance mm/min, giro rpm, herramienta, línea, radio del arco
    seconds: np.ndarray  # (n,) espera pedida, s
    start: tuple[float, float, float]
    tools: dict[int, dict[str, Any]]  # Lo que dicen los comentarios de cada herramienta
    used: list[int]
    issues: list[dict[str, Any]] = field(default_factory=list)
    changes: int = 0
    stops: list[int] = field(default_factory=list)  # Líneas con M0 o M1
    lines: int = 0
    coolant: np.ndarray = field(default_factory=lambda: np.zeros(0, np.uint8))  # Por movimiento: 0 cerrado, 1 chorro (M8), 2 niebla (M7)


def describe(comment: str) -> tuple[int, dict[str, Any]] | None:
    """«T1 D=6. CR=0.5 - bull nose end mill», como lo escriben Fusion y otros."""
    head = re.match(r"\s*T(\d+)\b", comment, re.IGNORECASE)
    d = re.search(r"(?:\bD(?:IA(?:METER)?)?\s*[=:]?\s*|[ØÃ˜])(\d*\.?\d+)", comment[head.end():] if head else "", re.IGNORECASE)
    if not head or not d or float(d[1]) <= 0:
        return None
    low = comment.lower()
    out: dict[str, Any] = {"diameter": float(d[1]), "type": next((k for k, words in _TYPES if any(w in low for w in words)), "flat")}
    if cr := re.search(r"\bCR\s*=\s*(\d*\.?\d+)", comment, re.IGNORECASE):
        out["corner"] = float(cr[1])
        if out["type"] == "flat" and out["corner"] > 0:
            out["type"] = "ball" if out["corner"] >= out["diameter"] / 2 - 1e-6 else "bull"
    if taper := re.search(r"\bTAPER\s*=\s*(\d*\.?\d+)", comment, re.IGNORECASE):
        out["angle"] = float(taper[1])
    return int(head[1]), out


def parse(text: str, home: float, progress: Callable[[float], None] | None = None, change_s: float = 0.0) -> Program:
    """`home`: altura en mm, desde el cero del programa, a la que se supone que se retira la máquina con G28 o G53. `change_s`: lo que tarda en cambiar de herramienta; 0 = no se cuenta."""
    at = [0.0, 0.0, home]
    start = (0.0, 0.0, home)
    moves: list[tuple[float, ...]] = []
    waits: list[float] = []
    tools: dict[int, dict[str, Any]] = {}
    used: list[int] = []
    found: dict[str, dict[str, Any]] = {}
    unit, absolute, centre_abs, plane, motion = 1.0, True, False, 17, None
    feed = spin = 0.0
    speed, tool, ready, turning_way = 0.0, 0, 0, 0  # turning_way: 1 = M3, -1 = M4, 0 = M5
    back_r, cycle, hole = False, {}, home  # G99, datos del ciclo y altura inicial
    offset, changes, stops = None, 0, []
    wet, flow = 0, []  # Refrigerante abierto y el de cada movimiento

    def issue(code: str, level: str, line: int, message: str, fix: str) -> None:
        one = found.setdefault(code + message, {"code": code, "level": level, "message": message, "fix": fix, "line": line, "count": 0})
        one["count"] += 1

    def go(p: list[float], kind: int, line: int, r: float = 0.0) -> None:
        nonlocal at
        if len(moves) >= MAX_MOVES:
            raise ValueError(f"el programa pasa de {MAX_MOVES} movimientos")
        moves.append((*p, kind, feed, spin, tool, line, r))
        waits.append(0.0)
        flow.append(wet)
        at = list(p)
        if tool not in used:
            used.append(tool)

    def dwell(s: float, line: int) -> None:
        if s > 0:
            moves.append((*at, WAIT, feed, spin, tool, line, 0))
            waits.append(s)
            flow.append(wet)

    rows = text.splitlines()
    done = False
    for n, raw in enumerate(rows, 1):
        if progress and n % 20_000 == 0:
            progress(n / len(rows))
        for note in re.findall(r"\(([^)]*)\)|;(.*)$", raw):
            if told := describe(note[0] or note[1]):
                tools.setdefault(*told)
        code = re.sub(r"\([^)]*\)", " ", raw).split(";", 1)[0].strip().upper()
        if done or not code or code[0] in "%O/":
            if code.startswith("/"):
                issue("optional_line", "medium", n, "Hay líneas que empiezan por «/»: la máquina las hace o no según un interruptor. Aquí se saltan.", "Quítalas o decide si van.")
            continue
        if "#" in code or "[" in code or re.search(r"\b(WHILE|GOTO|IF)\b", code):
            issue("macro", "high", n, "Usa variables o macros, que aquí no se calculan: falta parte del recorrido.", "Pide al programa CAM un código sin macros.")
            continue
        words = _WORD.findall(code)
        gs = [round(float(v) * 10) / 10 for k, v in words if k == "G"]
        ms = [int(float(v)) for k, v in words if k == "M"]
        w = {k: float(v) for k, v in words if k not in "GMN"}
        for g in gs:
            if int(g) in _REFUSED and g == int(g):
                issue(f"g{int(g)}", "high", n, f"Usa {_REFUSED[int(g)]}, que aquí no se simula: lo que ves no es lo que haría la máquina.", "Saca el código con esa opción desactivada en el programa CAM.")
        if 20 in gs:
            unit = 25.4
        if 21 in gs:
            unit = 1.0
        if 90 in gs:
            absolute = True
        if 91 in gs:
            absolute = False
        if 90.1 in gs:
            centre_abs = True
        if 91.1 in gs:
            centre_abs = False
        for g in (17, 18, 19):
            if g in gs:
                plane = g
        for g in (54, 55, 56, 57, 58, 59):
            if g in gs:
                if offset not in (None, g):
                    issue("offsets", "high", n, f"Cambia de cero de pieza (G{offset} a G{g}). Aquí se simula una sola sujeción con un solo cero.", "Separa el programa en uno por sujeción.")
                offset = g
        if 98 in gs:
            back_r = False
        if 99 in gs:
            back_r = True
        if "F" in w:
            feed = w["F"] * unit
        if "S" in w:
            speed = w["S"]
        if "T" in w:
            ready = int(w["T"])
        if 6 in ms or ("T" in w and tool == 0 and not moves):
            swap = ready != tool and bool(tool)
            tool = ready
            if swap:
                changes += 1
                if change_s > 0 and moves:  # La máquina para el husillo y cierra el refrigerante ella sola.
                    turning_way, wet = 0, 0
                    moves.append((*at, CHANGE, feed, 0.0, tool, n, 0))
                    waits.append(change_s)
                    flow.append(0)
        if 3 in ms or 4 in ms:
            turning_way = 1 if 3 in ms else -1
        if 5 in ms:
            turning_way = 0
        if 7 in ms or 8 in ms:
            wet = 1 if 8 in ms else 2
        if 9 in ms:
            wet = 0
        spin = turning_way * speed  # Con S0 no gira, pero un S posterior lo vuelve a poner en marcha.
        if 0 in ms or 1 in ms:
            stops.append(n)
        if 98 in ms or 97 in ms:
            issue("subprogram", "high", n, "Llama a un subprograma, que aquí no se abre: falta parte del recorrido.", "Pide al programa CAM un código en un solo archivo.")
        if 43 in gs and "H" in w and tool and int(w["H"]) != tool:
            issue("length_offset", "high", n, f"Con la herramienta T{tool} usa el corrector de largo H{int(w['H'])}: bajaría a otra altura.", f"Pon H{tool}, o confirma que es a propósito.")
        if 4 in gs:
            dwell(w["X"] if "X" in w else w.get("P", 0) / (1000 if w.get("P", 0) >= 100 or "." not in code else 1), n)
            continue
        target = [at[i] if a not in w else w[a] * unit + (0 if absolute else at[i]) for i, a in enumerate("XYZ")]
        given = [a in w for a in "XYZ"]
        if 28 in gs or 30 in gs or 53 in gs:
            # La posición de la máquina no se conoce: se supone que Z sube del todo y lo demás no estorba.
            if given[2] or not any(given):
                go([at[0], at[1], max(home, at[2])], RAPID, n)
            motion = 0 if 0 in gs else motion
            continue
        for g in gs:
            if g in (0, 1, 2, 3, 73, 81, 82, 83, 84, 85, 86, 89, 38.2):
                if g >= 73 and g != motion:
                    cycle, hole = {}, at[2]
                motion = g
            elif g == 80:
                motion = None
        if 2 in ms or 30 in ms:
            done = True
        turning = any(k in w for k in "IJKR")
        if not any(given) and not (turning and motion in (2, 3)):
            continue
        if motion is None:
            issue("no_mode", "medium", n, "Da coordenadas sin decir cómo moverse (falta G0 o G1).", "Revisa esa línea.")
            continue
        if motion in (0, 1):
            if motion == 1 and feed <= 0:
                issue("no_feed", "high", n, "Corta sin haber dicho a qué avance (falta F).", "Añade F en esa línea o antes.")
            # Los ejes que aún no se habían nombrado no cruzan la pieza desde un sitio inventado.
            if not moves:
                at = [target[i] if given[i] and i < 2 else at[i] for i in range(3)]
                start = (at[0], at[1], at[2])
            go(target, RAPID if motion == 0 else CUT, n)
        elif motion in (2, 3):
            if feed <= 0:
                issue("no_feed", "high", n, "Corta sin haber dicho a qué avance (falta F).", "Añade F en esa línea o antes.")
            points, r, miss = _arc(at, target, w, _PLANE[plane], motion == 2, unit, centre_abs)
            if miss > 0.02:
                issue("bad_arc", "high", n, f"Un arco no cierra: su final queda a {f'{miss:.2f}'.replace('.', ',')} mm del círculo. Muchas máquinas se paran ahí.", "Revisa I, J y K, o si el programa CAM los da absolutos.")
            for i, q in enumerate(points):
                go(q, CUT, n, r if i else 0)
        elif motion == 38.2:
            issue("probe", "medium", n, "Palpa la pieza (G38.2). Aquí se mueve hasta el final como si no tocara nada.", "Compruébalo en la máquina.")
            go(target, RAPID, n)
        else:
            _cycle(motion, w, target, given, absolute, unit, cycle, hole, back_r, at, go, dwell, n)
            if motion == 84:
                issue("tapping", "medium", n, "Rosca con macho (G84): aquí solo se quita el material del agujero.", "Comprueba paso y giro en la máquina.")
    if not moves:
        raise ValueError("no tiene movimientos")
    return Program(np.array(moves, float), np.array(waits), start, tools, used, sorted(found.values(), key=lambda i: (i["level"] != "high", i["line"])), changes, stops, len(rows), np.array(flow, np.uint8))


def _arc(a: list[float], b: list[float], w: dict[str, float], axes: tuple[int, int, int], clockwise: bool, unit: float, absolute: bool) -> tuple[list[list[float]], float, float]:
    """Trozos rectos de un arco o hélice, su radio y cuánto falla el final."""
    i, j, k = axes
    if "R" in w:
        r, dx, dy = w["R"] * unit, b[i] - a[i], b[j] - a[j]
        d = math.hypot(dx, dy)
        if d < 1e-9:
            return [b], 0, abs(r)
        h = math.sqrt(max(r * r - d * d / 4, 0)) * (1 if (r > 0) != clockwise else -1)
        cx, cy = (a[i] + b[i]) / 2 - dy / d * h, (a[j] + b[j]) / 2 + dx / d * h
    else:
        u, v = _CENTRE[i], _CENTRE[j]
        cx = w[u] * unit + (0 if absolute else a[i]) if u in w else a[i]
        cy = w[v] * unit + (0 if absolute else a[j]) if v in w else a[j]
    r0, r1 = math.hypot(a[i] - cx, a[j] - cy), math.hypot(b[i] - cx, b[j] - cy)
    if r0 < 1e-6:
        return [b], 0, r1
    t0, t1 = math.atan2(a[j] - cy, a[i] - cx), math.atan2(b[j] - cy, b[i] - cx)
    sweep = (t0 - t1 if clockwise else t1 - t0) % (2 * math.pi)
    if sweep < 1e-9 or math.hypot(b[i] - a[i], b[j] - a[j]) < 1e-6:
        sweep = 2 * math.pi  # Vuelta entera
    n = max(2, math.ceil(sweep / (2 * math.acos(max(1 - SAG / max(r0, SAG), -1)))))
    out = []
    for s in range(1, n + 1):
        f, p = s / n, [0.0, 0.0, 0.0]
        t, r = t0 + (-sweep if clockwise else sweep) * f, r0 + (r1 - r0) * f
        p[i], p[j], p[k] = cx + r * math.cos(t), cy + r * math.sin(t), a[k] + (b[k] - a[k]) * f
        out.append(p)
    out[-1] = list(b)
    return out, r0, abs(r1 - r0)


def _cycle(g: float, w: dict[str, float], target: list[float], given: list[bool], absolute: bool, unit: float, keep: dict[str, float], initial: float, back_r: bool,
           at: list[float], go: Callable[..., None], dwell: Callable[..., None], n: int) -> None:
    """Un agujero de un ciclo fijo, deshecho en sus movimientos."""
    if "R" in w:
        keep["r"] = w["R"] * unit if absolute else initial + w["R"] * unit
    if given[2]:
        keep["z"] = w["Z"] * unit if absolute else keep.get("r", initial) + w["Z"] * unit
    keep |= {k.lower(): w[k] for k in "QP" if k in w}
    if "z" not in keep:
        return
    r, bottom, peck = keep.get("r", initial), keep["z"], keep.get("q", 0) * unit
    x, y = target[0], target[1]
    top = max(at[2], r)
    if at[2] < r:
        go([at[0], at[1], r], RAPID, n)
    go([x, y, top], RAPID, n)
    go([x, y, r], RAPID, n)
    if g in (73, 83) and peck > 0:
        z = r
        while z > bottom + 1e-9:
            deep = max(z - peck, bottom)
            if g == 83 and z < r:
                go([x, y, min(z + 0.5, r)], RAPID, n)
            go([x, y, deep], CUT, n)
            z = deep
            if z > bottom + 1e-9:
                go([x, y, r if g == 83 else min(z + 0.5, r)], RAPID, n)
    else:
        go([x, y, bottom], CUT, n)
    if g in (82, 89) and keep.get("p"):
        dwell(keep["p"] / 1000, n)
    if g in (84, 85, 89):
        go([x, y, r], CUT, n)
    go([x, y, r if back_r else max(initial, r)], RAPID, n)
