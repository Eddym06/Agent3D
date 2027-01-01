"""Medidas de la caja y cuentas de sus embragues. Lo usan generar.py y montar.py.

El eje de la caja es Z en cada pieza, con el cero en la cara interior de la tapa delantera; en el conjunto apunta a +X. Milímetros, newton y N·m.
"""

from __future__ import annotations

import math

# --- Dientes: dos planetarios iguales con un sol común (tren Simpson) ---
M, R, S, P, NP, W = 1.25, 72, 30, 21, 3, 12.0  # módulo, corona, sol, satélite, satélites por tren, ancho
A = M * (S + P) / 2
assert R == S + 2 * P and (R + S) % NP == 0
assert 2 * A * math.sin(math.pi / NP) > M * (P + 2), "los satélites vecinos no se tocan"
RATIO = {"1": 2 + S / R, "2": 1 + S / R, "3": 1.0, "R": -R / S}
H = 95.0  # altura del eje sobre la mesa

# --- Discos ---
T, GAP, BACK = 1.6, 0.2, 3.0  # grueso de un disco, holgura entre discos sueltos y placa de apoyo


def disc_torque(faces: int, r1: float, r2: float, force: float, mu: float) -> float:
    """Par de un embrague de discos con presión uniforme: caras · μ · F · radio medio, con el radio medio 2/3·(r2³−r1³)/(r2²−r1²)."""
    return faces * mu * force * (2 / 3) * (r2**3 - r1**3) / (r2**2 - r1**2) / 1000


MU = 0.10  # fibra de papel sobre acero con aceite; el dato habitual va de 0,10 a 0,13
PRESSURE = 0.10  # MPa (1 bar) detrás del pistón. Es un dato supuesto: los conductos de aceite no están dibujados
# nombre: caras de rozamiento, radio menor y mayor del forro, radio menor y mayor del pistón, muelle de retorno (N)
PACKS = {
    "directo": (6, 32.2, 46.0, 23.0, 51.6, 80.0),
    "avance": (6, 32.2, 46.0, 15.0, 47.0, 80.0),
    "intermedio": (4, 57.5, 64.5, 57.5, 65.7, 40.0),
    "bajo": (8, 57.5, 64.5, 57.5, 65.7, 40.0),
}


def clutch(name: str) -> dict[str, float]:
    faces, r1, r2, p1, p2, spring = PACKS[name]
    force = PRESSURE * math.pi * (p2**2 - p1**2) - spring
    return {"caras": faces, "fuerza_N": force, "radio_medio_mm": (2 / 3) * (r2**3 - r1**3) / (r2**2 - r1**2), "par_Nm": disc_torque(faces, r1, r2, force, MU)}


TIN = 2.0  # N·m de entrada con los que se dimensiona
# Lo que aguanta cada uno en su peor marcha, en veces el par de entrada
NEED = {"avance": 1.0, "directo": 1.0, "intermedio": S / R, "bajo": 1 + R / S}

if __name__ == "__main__":
    for n in PACKS:
        c = clutch(n)
        need = NEED[n] * TIN
        print(f"{n:11} {c['caras']} caras  rm {c['radio_medio_mm']:.1f} mm  F {c['fuerza_N']:.0f} N  par {c['par_Nm']:.2f} N·m  pide {need:.2f}  margen {c['par_Nm'] / need:.1f}")
