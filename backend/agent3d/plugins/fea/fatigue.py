"""Cuántas veces aguanta una pieza impresa un esfuerzo que se repite: solo el orden de magnitud, con curvas publicadas de piezas impresas.

Dos ensayos, los dos con piezas macizas: tracción que va y viene de cero (Rodrigues y otros, 2026) y flexión que da la vuelta entera
(Brčić y otros, 2021). De uno a otro ciclo se pasa con la recta de Goodman. Sin curva de ese plástico no hay respuesta."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Literal

import numpy as np

from ...core.errors import A3DError
from ...core.materials import CATALOG, across_of, family

Cycle = Literal["release", "reverse"]
PULL = "https://doi.org/10.3390/polym18020302"
BEND = "https://doi.org/10.3390/polym13071020"
MOST = 1e6  # Los ensayos se paran ahí: más allá no se sabe
SPREAD = 3.0  # Entre dos piezas iguales la vida cambia con facilidad el doble: el rango se abre esto por cada lado


@dataclass(frozen=True)
class Curve:
    source: str
    reversed_: bool  # el ensayo daba la vuelta entera (R = −1); si no, iba de cero a la tensión (R = 0,05)
    strength: float  # MPa, la rotura de aquellas probetas
    fits: tuple[tuple[float, float], ...]  # S = a·N^b, MPa: amplitud si da la vuelta, recorrido si va de cero
    most: float  # ciclos hasta los que vale
    endures: float | None = None  # MPa con los que llegó al final sin romperse


def _fit(points: tuple[tuple[float, float], ...]) -> tuple[tuple[float, float], ...]:
    s, n = np.log10(np.array(points)).T
    b, a = np.polyfit(n, s, 1)
    return ((float(10**a), float(b)),)


_ASA = ((28.63, 308), (21.89, 1519), (13.47, 29658), (11.79, 47978), (10.11, 123460), (10.11, 90640), (9.09, 320571), (9.09, 192376))
_PC = ((21.35, 3368), (13.35, 11269), (5.34, 182224), (4.80, 220112), (4.80, 299132), (4.54, 600516), (4.27, 834070), (4.27, 520942))
_PA12 = ((39.18, 1121), (29.96, 2551), (18.44, 29657), (13.83, 73546), (9.22, 429098), (9.22, 395066), (8.76, 658938), (8.76, 647745), (8.29, 951076))
_PC_ABS = ((28.18, 455), (13.26, 13927), (9.95, 35769), (8.29, 83566), (6.63, 256682), (5.97, 441289), (5.64, 688867), (5.64, 583107), (5.31, 964381))
CURVES: dict[str, tuple[Curve, ...]] = {
    "asa": (Curve(PULL, False, 31.7, _fit(_ASA), MOST, 8.42), Curve(BEND, True, 29.9, ((3797.1, -0.561), (6574.1, -0.671), (753.6, -0.361)), 1e5)),
    "pc": (Curve(PULL, False, 57.1, _fit(_PC), MOST, 3.74),),
    "nylon": (Curve(PULL, False, 37.0, _fit(_PA12), MOST, 7.84),),
    "pc_abs": (Curve(PULL, False, 31.4, _fit(_PC_ABS), MOST, 4.97),),
    "pla": (Curve(BEND, True, 32.1, ((1488.2, -0.4219), (349.6, -0.227), (474.5, -0.284)), 1e5),),
    "abs": (Curve(BEND, True, 22.8, ((70213.8, -0.926), (1133.9, -0.487), (236.8, -0.250)), 1e5),),
}


def _same(stress: float, cycle: Cycle, c: Curve) -> float:
    """La tensión máxima del ciclo, llevada a como se ensayó esa curva."""
    if c.reversed_:
        return stress if cycle == "reverse" else (stress / 2) / max(1 - stress / 2 / c.strength, 1e-3)
    return stress if cycle == "release" else 2 * stress / (1 + stress / c.strength)


def life(material: str, stress: float, cycle: Cycle) -> tuple[float, float]:
    """(ciclos, por lo bajo y por lo alto). Infinito = más de lo que se ensayó."""
    low, high = math.inf, 0.0
    alike = [c for c in CURVES[material] if c.reversed_ == (cycle == "reverse")]  # Si hay ensayo de ese mismo ciclo, manda
    for c in alike or CURVES[material]:
        s = _same(stress, cycle, c)
        if s >= c.strength:
            low = min(low, 1.0)
            high = max(high, 10.0)
            continue
        if c.endures and s <= 0.8 * c.endures:
            low, high = min(low, c.most), math.inf
            continue
        cycles = sorted((s / a) ** (1 / b) for a, b in c.fits)  # Una por velocidad de ensayo: cuenta la peor y la de en medio
        few, many = cycles[0] / SPREAD, cycles[len(cycles) // 2] * SPREAD
        if s > 0.8 * c.strength:
            few = min(few, 100.0)  # Tan cerca de la rotura las curvas ya no valen
        low, high = min(low, few, c.most), max(high, math.inf if many > c.most else many)
    return max(low, 1.0), max(high, 1.0)


_WORDS = ((10, "unos pocos"), (100, "decenas"), (1e3, "cientos"), (1e4, "miles"), (1e5, "decenas de miles"), (1e6, "cientos de miles"))


def words(n: float) -> str:
    return next((w for top, w in _WORDS if n < top), "más de un millón")


def say(low: float, high: float, most: float) -> str:
    a, b = words(low), words(high) if math.isfinite(high) else ("más de un millón" if most >= 1e6 else "más de cien mil")
    if low >= most:
        return b
    return a if a == b else f"entre {a} y {b}"


def estimate(summary: dict[str, Any], cycle: Cycle) -> dict[str, Any]:
    """Del resumen de un cálculo de resistencia a un orden de magnitud de ciclos."""
    material = family(summary.get("material")) or ""
    if summary.get("kind", "stress") != "stress" or not summary.get("max_von_mises"):
        raise A3DError("fatigue_result", "La fatiga sale de un cálculo de resistencia.", status=422, hint="Calcula antes con fea.solve.")
    if material not in CURVES:
        known = ", ".join(CATALOG[k].name for k in CURVES)
        raise A3DError("fatigue_unknown", f"No hay curvas de fatiga publicadas de «{summary.get('material_name')}» impreso: no se puede decir cuántas veces aguanta.", status=422,
                       hint=f"Hay datos de {known}. En una pieza que se dobla muchas veces, baja la tensión todo lo que puedas y ensáyala.", details={"known": list(CURVES)})
    if summary.get("plastic") and (summary["plastic"].get("max_strain_percent") or 0) > 0.01:
        raise A3DError("fatigue_yields", "La pieza ya cede con una sola carga: repetirla la rompe pronto.", status=422)
    away = summary.get("max_away")
    stress = float((away or summary["max_von_mises"])["value"])
    ways = [("plane", stress, *life(material, stress, cycle))]
    notes = ["Curvas de piezas macizas impresas por otros, a temperatura ambiente. El relleno, el calor (el ABS pierde dos tercios de su vida de 50 a 70 °C), la humedad y repetir deprisa la acortan.",
             "Se pasa de un tipo de ciclo al otro con la recta de Goodman, y el rango se abre tres veces por cada lado: entre dos piezas iguales la vida ya cambia mucho."]
    layers = summary.get("layers")
    if layers and layers["max_tension"]["value"] > 0:
        found, ratio = across_of(material), 0.5
        if found:
            ratio = found[0] / (CATALOG[material].ultimate_strength or found[0])
        weak = layers["max_tension"]["value"] / ratio
        ways.append(("layers", float(layers["max_tension"]["value"]), *life(material, weak, cycle)))
        notes.append(f"Entre capas no hay curvas de este plástico: se supone la misma, con el {100 * ratio:.0f} % de la resistencia"
                     f"{', como en la hoja del fabricante' if found else ', un supuesto prudente'}.")
    governs, used, low, high = min(ways, key=lambda w: (w[2], w[3]))
    most = max(c.most for c in CURVES[material])
    if away:
        notes.append("Se usa la tensión lejos de la esquina o del borde sujeto. Una grieta empieza justo en esas esquinas: con un canto vivo durará menos.")
    return {"draft": True, "cycle": cycle, "text": say(low, high, most), "cycles_low": round(low), "cycles_high": round(high) if math.isfinite(high) else None, "governs": governs,
            "stress_mpa": float(f"{used:.3g}"), "sources": sorted({c.source for c in CURVES[material]}), "notes": notes,
            "warning": "Es un orden de magnitud, no una vida útil. No lo uses en algo que haga daño si se rompe: ensáyalo."}
