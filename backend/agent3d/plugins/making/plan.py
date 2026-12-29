"""Convierte la lectura de una pieza en un plan de taller: material de partida, operaciones en orden y avisos. No calcula tiempos ni precios."""

from __future__ import annotations

import math
from concurrent.futures import ThreadPoolExecutor
from typing import Any

import numpy as np

from ...core.materials import PRINTED, family
from ...core.models import Document, Part, Vec3
from ...core.project import Project
from ..guide.content import coupons
from ..guide.suggest import METAL, suggest
from .shape import DIRS, Hole, Reading, read

SUPPLY = {"print": "print", "laser": "cut", "saw": "cut", "mill": "make", "turn": "make"}
DRILL = 16.0  # mm. Por encima se abre con fresa
BARS = [3, 4, 5, 6, 8, 10, 12, 14, 16, 18, 20, 22, 25, 28, 30, 32, 35, 40, 45, 50, 55, 60, 65, 70, 75, 80, 85, 90, 100, 110, 120, 130, 140, 150, 160, 180, 200]
SIDES = {"+x": "un costado", "-x": "el otro costado", "+y": "un extremo", "-y": "el otro extremo", "+z": "la cara grande", "-z": "la cara opuesta"}
NOTE = ("Plan orientativo sacado de la forma: no conoce tolerancias, roscas, acabados ni tu máquina. La animación es ilustrada. "
        "Quien fabrique la pieza decide herramientas, velocidades y sujeción.")


def mm(v: float) -> str:
    return f"{v:.2f}".rstrip("0").rstrip(".").replace(".", ",")


def _quat(m: np.ndarray) -> list[float]:
    """Matriz de giro → [x, y, z, w]."""
    t = np.array([1 + m[0, 0] - m[1, 1] - m[2, 2], 1 - m[0, 0] + m[1, 1] - m[2, 2], 1 - m[0, 0] - m[1, 1] + m[2, 2], 1 + np.trace(m)])
    k = int(np.argmax(t))
    if k == 3:
        q = [m[2, 1] - m[1, 2], m[0, 2] - m[2, 0], m[1, 0] - m[0, 1], t[3]]
    elif k == 0:
        q = [t[0], m[0, 1] + m[1, 0], m[0, 2] + m[2, 0], m[2, 1] - m[1, 2]]
    elif k == 1:
        q = [m[0, 1] + m[1, 0], t[1], m[1, 2] + m[2, 1], m[0, 2] - m[2, 0]]
    else:
        q = [m[0, 2] + m[2, 0], m[1, 2] + m[2, 1], t[2], m[1, 0] - m[0, 1]]
    v = np.array(q) / np.linalg.norm(q)
    return [round(float(x), 9) for x in v]


def _drills(holes: list[Hole], way: str) -> list[dict[str, Any]]:
    return [{"diameter": h.diameter, "depth": h.depth, "at": list(h.at), "through": h.through, "face": h.face}
            for h in sorted(holes, key=lambda h: h.diameter) if h.way == way and h.diameter <= DRILL]


def _drill_text(holes: list[dict[str, Any]]) -> str:
    kinds: dict[tuple[float, float, bool], int] = {}
    for h in holes:
        key = h["diameter"], h["depth"], h["through"]
        kinds[key] = kinds.get(key, 0) + 1
    return "; ".join(f"{n} × Ø{mm(d)} mm, {mm(depth)} mm de hondo" for (d, depth, _), n in kinds.items()) + "."


def options(r: Reading, part: Part, closed: bool) -> list[dict[str, Any]]:
    """Qué procesos sirven para esta forma, con el motivo. `fits` falso = no sale así."""
    plastic, metal = family(part.material) in PRINTED, family(part.material) in METAL
    size = r.high - r.low
    return [
        {"process": "print", "fits": closed, "why": "La malla está abierta: hay que repararla antes." if not closed else
         "Su material se imprime bien." if plastic else "Sirve para un prototipo de plástico; será mucho menos resistente que en metal." if metal else "Cualquier forma cerrada se puede imprimir."},
        {"process": "mill", "fits": family(part.material) not in ("tpu", "rubber"), "why": f"Se hace en {len(r.ways)} posiciones." if family(part.material) not in ("tpu", "rubber") else "Es demasiado blando para fresarlo."},
        {"process": "turn", "fits": r.round_share >= 0.7, "why": "Su exterior es redondo alrededor de un eje." if r.round_share >= 0.7 else "Su exterior no es redondo."},
        {"process": "laser", "fits": r.sheet is not None, "why": f"Es una plancha de {mm(r.sheet)} mm de grosor constante." if r.sheet else "No tiene el mismo grosor en toda la pieza."},
        {"process": "saw", "fits": r.bar is not None or r.sheet is not None, "why": f"Es una barra o perfil de {mm(r.bar)} mm de largo." if r.bar else
         "Sale de una plancha." if r.sheet else f"Solo serviría para el tocho de {' × '.join(mm(math.ceil(v)) for v in sorted(size, reverse=True))} mm."},
    ]


def infer(doc: Document, part: Part, r: Reading) -> tuple[str, str, bool]:
    """(proceso, motivo, si es solo propuesta). «buy» y «none» no tienen operaciones."""
    kept = doc.ext.get("making", {}).get("parts", {}).get(part.id, {}).get("process")
    supply = part.supply
    guess = None if supply else suggest(doc, part)
    if supply == "buy" or (guess and guess["supply"] == "buy"):
        return "buy", guess["reason"] if guess else "Decidido: se compra.", supply is None
    if kept and (supply is None or SUPPLY[kept] == supply):
        return kept, "Decidido en Fabricación.", False
    want = supply or (guess["supply"] if guess else None)
    if want == "print":
        return "print", guess["reason"] if guess else "Decidido: se imprime.", supply is None
    if want == "cut":
        return ("laser", f"Plancha de {mm(r.sheet)} mm.", True) if r.sheet else ("saw", "Se corta de barra o perfil.", True)
    if r.round_share >= 0.7:
        return "turn", "Su exterior es redondo: sale de barra en el torno.", True
    if want == "make" or part.material:
        return "mill", "No es redonda ni de grosor constante: se fresa de un bloque.", True
    return "print", "Sin material decidido: se supone impresa.", True


def _mill_ops(r: Reading, *, side_only: bool = False) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for i, way in enumerate(r.ways):
        holes = _drills(r.holes, way)
        # Tras el torno solo queda lo que no es redondo.
        if not side_only or any(h.way == way and h.diameter > DRILL for h in r.holes):
            out.append({"op": "mill", "from": way, "title": f"Fresar {SIDES[way]}" if i else "Fresar la primera cara", "tool": "Fresa de planear y fresa recta",
                        "note": "Sujeta el bloque en la mordaza, planea y baja por capas hasta la medida." if not i else "Suelta, da la vuelta, apoya en una cara ya hecha y repite."})
        if holes:
            out.append({"op": "drill", "from": way, "title": f"Taladrar {len(holes)} {'agujero' if len(holes) == 1 else 'agujeros'}", "holes": holes, "tool": "Broca " + ", ".join(f"Ø{mm(d)}" for d in sorted({h["diameter"] for h in holes})) + " mm",
                        "note": _drill_text(holes) + " Marca el centro con broca de puntear."})
    return out


def _operations(process: str, r: Reading, part: Part, stock: dict[str, Any]) -> list[dict[str, Any]]:
    if process == "print":
        return [{"op": "print", "from": "+z", "title": "Imprimir por capas", "tool": "Impresora 3D de filamento", "note": "Orienta la pieza en el banco Producir: ahí se ven voladizos, soportes, tiempo y material."}]
    if process == "laser":
        return [{"op": "laser", "from": "+z", "title": "Cortar el contorno", "tool": "Láser o chorro de agua", "note": f"De plancha de {mm(stock['size'][2])} mm. Primero los huecos y al final el contorno."},
                {"op": "hand", "from": "+z", "title": "Quitar la rebaba", "tool": "Lima fina", "note": "Repasa los cantos: el corte los deja afilados."}]
    if process == "saw":
        way = "+" + "xyz"[int(np.argmax(r.high - r.low))]
        out = [{"op": "saw", "from": way, "title": f"Cortar a {mm(float((r.high - r.low).max()))} mm", "tool": "Sierra de cinta o de mano", "note": "Marca la medida, corta un poco largo y lima hasta la raya."}]
        for w in r.ways:
            if holes := _drills(r.holes, w):
                out.append({"op": "drill", "from": w, "title": f"Taladrar {len(holes)} {'agujero' if len(holes) == 1 else 'agujeros'}", "holes": holes, "tool": "Taladro de columna", "note": _drill_text(holes)})
        return out
    if process == "turn":
        out = [{"op": "turn", "from": "+z", "title": "Tornear el exterior", "tool": "Cuchilla de desbaste y de acabado",
                "note": f"De barra de Ø{mm(stock['size'][0])} mm. Refrenta la punta, cilindra por pasadas y tronza a la medida."}]
        return out + _mill_ops(r, side_only=True)
    return _mill_ops(r)


def _stock(process: str, r: Reading) -> tuple[dict[str, Any], np.ndarray]:
    """Material de partida y la matriz pieza → marco. En el torno, el eje es Z."""
    turn, low, high = r.turn, r.low, r.high
    if process == "turn" and r.axis is not None and r.axis_at is not None:
        axis = r.axis if r.axis[int(np.argmax(np.abs(r.axis)))] > 0 else -r.axis
        k = int(np.argmax(np.abs(turn @ axis)))
        if k != 2 or abs((turn @ axis)[2]) < 0.9999:  # El marco gira para que el eje de torno sea Z.
            side = turn[(k + 1) % 3]
            turn = np.array([side, np.cross(axis, side), axis])
        corners = np.array([[x, y, z] for x in (low[0], high[0]) for y in (low[1], high[1]) for z in (low[2], high[2])]) @ r.turn @ turn.T
        low, high = corners.min(0), corners.max(0)
        middle = turn @ r.axis_at
        need = 2 * r.radius
        d = next((b for b in BARS if b >= need - 0.01), math.ceil(need + 2))
        box = {"shape": "rod", "size": [d, d, round(float(high[2] - low[2]) + 4, 1)], "low": [middle[0] - d / 2, middle[1] - d / 2, low[2] - 2], "high": [middle[0] + d / 2, middle[1] + d / 2, high[2] + 2]}
    elif process == "laser":
        box = {"shape": "sheet", "size": [*(high - low)[:2] + 16, (high - low)[2]], "low": [*(low - 8)[:2], low[2]], "high": [*(high + 8)[:2], high[2]]}
    elif process == "saw":
        k = int(np.argmax(high - low))
        long = np.where(np.arange(3) == k, max(20.0, 0.35 * float((high - low)[k])), 0.0)
        box = {"shape": "rod" if r.round_share >= 0.7 else "bar", "size": (high - low + long), "low": low, "high": high + long}
    elif process == "print":
        box = {"shape": "none", "size": high - low, "low": low, "high": high}
    else:
        first = "xyz".index(r.ways[0][1])
        skin = np.full(3, 1.5)
        lo, hi = low - skin, high + skin
        grip = max(4.0, 0.12 * float((high - low)[first]))  # Lo que agarra la mordaza y se quita al dar la vuelta
        if r.ways[0][0] == "+":
            lo[first] = low[first] - grip
        else:
            hi[first] = high[first] + grip
        box = {"shape": "block", "size": hi - lo, "low": lo, "high": hi}
    return {k: v if isinstance(v, str) else [round(float(x), 3) for x in v] for k, v in box.items()}, turn


def _warnings(process: str, r: Reading, ops: list[dict[str, Any]], part: Part) -> list[dict[str, Any]]:
    out = []
    if process in ("mill", "turn"):
        if r.missed_faces:
            out.append({"code": "unreachable", "faces": r.missed_faces, "text": f"Hay {'una cara a la' if len(r.missed_faces) == 1 else f'{len(r.missed_faces)} caras a las'} que no llega una herramienta recta desde ningún lado: harían falta otra herramienta, partir la pieza o imprimirla."})
        if r.corners and process == "mill":
            out.append({"code": "sharp_corner", "faces": r.corners, "text": "Tiene rincones interiores en ángulo vivo: una fresa redonda siempre deja un radio ahí. Pon un radio en el diseño o prevé acabarlos a mano."})
    for op in ops:
        for h in op.get("holes", []):
            if h["depth"] > 8 * h["diameter"]:
                out.append({"code": "deep_hole", "faces": [h["face"]], "text": f"El agujero de Ø{mm(h['diameter'])} mm mide {mm(h['depth'])} mm, más de ocho veces su diámetro: la broca se desvía y hay que sacar viruta a menudo."})
    if process == "laser" and r.sheet and any(h.diameter < r.sheet for h in r.holes):
        out.append({"code": "small_hole", "faces": [h.face for h in r.holes if h.diameter < r.sheet], "text": "Hay agujeros más estrechos que el grosor de la plancha: el láser los deja mal; córtalos más pequeños y pásales una broca."})
    unique = {w["text"]: w for w in out}
    return list(unique.values())


def plan(project: Project, doc: Document, part: Part) -> dict[str, Any]:
    g = doc.geometries[part.geometry]
    r = read(project.geometry, g)
    process, why, proposal = infer(doc, part, r)
    material = doc.materials.get(part.material or "")
    out: dict[str, Any] = {"part": part.id, "name": part.name, "material": material.name if material else None, "process": process, "why": why, "proposal": proposal,
                           "options": options(r, part, g.closed)}
    if process == "buy":
        return out | {"operations": [], "warnings": []}
    stock, turn = _stock(process, r)
    if process == "turn" and not np.allclose(turn, r.turn):
        r = _turned(r, turn)
    ops = _operations(process, r, part, stock)
    edited = doc.ext.get("making", {}).get("parts", {}).get(part.id, {})
    if edited.get("operations") and edited.get("process") == process:
        drills = {op["from"]: op["holes"] for op in ops if op.get("holes")}
        ops = [{"tool": "", "note": "", **op} | ({"holes": drills.get(op["from"], [])} if op["op"] == "drill" else {}) for op in edited["operations"]]
    volume = float(np.prod(stock["size"])) * (math.pi / 4 if stock["shape"] == "rod" else 1)
    return out | {
        "stock": stock, "frame": {"quat": _quat(turn)}, "operations": [{"n": i + 1, **op} for i, op in enumerate(ops)], "edited": bool(edited.get("operations") and edited.get("process") == process),
        "wasted_percent": round(100 * (1 - g.volume / volume)) if process not in ("print", "laser") and 0 < g.volume < volume else None,
        "warnings": _warnings(process, r, ops, part)}


def _turned(r: Reading, turn: np.ndarray) -> Reading:
    """La misma lectura en otro marco (girado en múltiplos de 90°)."""
    from dataclasses import replace

    m = turn @ r.turn.T

    def way(w: str) -> str:
        v = m @ np.array(DIRS[w], float)
        k = int(np.argmax(np.abs(v)))
        return ("+" if v[k] > 0 else "-") + "xyz"[k]

    def at(p: tuple[float, float, float]) -> Vec3:
        return tuple(round(float(v), 4) for v in m @ np.array(p))  # type: ignore[return-value]

    ends = np.array([[x, y, z] for x in (r.low[0], r.high[0]) for y in (r.low[1], r.high[1]) for z in (r.low[2], r.high[2])]) @ m.T
    return replace(r, turn=turn, low=ends.min(0), high=ends.max(0), ways=[way(w) for w in r.ways], holes=[replace(h, way=way(h.way), at=at(h.at)) for h in r.holes])


def rows(project: Project, doc: Document) -> list[dict[str, Any]]:
    """Un plan por grupo de piezas iguales."""
    skip, out = coupons(doc), {}
    mine = doc.ext.get("making", {}).get("parts", {})
    for part in doc.parts.values():
        if part.id in skip:
            continue
        key = part.geometry, part.material, part.supply, repr(mine.get(part.id))
        if key in out:
            out[key]["parts"].append(part.id)
        else:
            out[key] = {"parts": [part.id], "plan": part}
    # Leer una forma es casi todo cuenta con matrices, que corre fuera del candado de Python: varias a la vez tardan la mitad o menos.
    shapes = list({v["plan"].geometry: doc.geometries[v["plan"].geometry] for v in out.values()}.values())
    if len(shapes) > 1:
        with ThreadPoolExecutor(min(6, len(shapes))) as pool:
            list(pool.map(lambda g: read(project.geometry, g), shapes))
    return [{**plan(project, doc, v["plan"]), "parts": v["parts"], "quantity": len(v["parts"])} for v in out.values()]
