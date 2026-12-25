"""Cantidades con unidad. Por dentro: mm, grados, gramos y segundos. Sumar cosas distintas es un error, no una conversión callada."""

from __future__ import annotations

from dataclasses import dataclass

Dims = tuple[int, int, int, int]  # Exponentes de longitud, ángulo, masa y tiempo
NONE: Dims = (0, 0, 0, 0)
LENGTH: Dims = (1, 0, 0, 0)
ANGLE: Dims = (0, 1, 0, 0)
MASS: Dims = (0, 0, 1, 0)

# Para añadir una unidad basta una línea: factor hasta mm·grado·gramo·segundo y sus exponentes.
UNITS: dict[str, tuple[float, Dims]] = {
    "mm": (1, LENGTH), "cm": (10, LENGTH), "m": (1000, LENGTH), "um": (1e-3, LENGTH), "inch": (25.4, LENGTH), "ft": (304.8, LENGTH),
    "mm2": (1, (2, 0, 0, 0)), "cm2": (100, (2, 0, 0, 0)), "m2": (1e6, (2, 0, 0, 0)),
    "mm3": (1, (3, 0, 0, 0)), "cm3": (1000, (3, 0, 0, 0)), "m3": (1e9, (3, 0, 0, 0)), "ml": (1000, (3, 0, 0, 0)),
    "deg": (1, ANGLE), "rad": (57.29577951308232, ANGLE), "rev": (360, ANGLE),
    "g": (1, MASS), "kg": (1000, MASS), "lb": (453.59237, MASS), "oz": (28.349523125, MASS),
    "s": (1, (0, 0, 0, 1)), "N": (1e6, (1, 0, 1, -2)), "kN": (1e9, (1, 0, 1, -2)), "Nm": (1e9, (2, 0, 1, -2)), "Nmm": (1e6, (2, 0, 1, -2)),
    "Pa": (1, (-1, 0, 1, -2)), "MPa": (1e6, (-1, 0, 1, -2)), "GPa": (1e9, (-1, 0, 1, -2)),
}
KINDS: dict[Dims, tuple[str, str]] = {
    NONE: ("un número sin unidad", ""), LENGTH: ("una longitud", "mm"), ANGLE: ("un ángulo", "deg"), MASS: ("una masa", "g"), (2, 0, 0, 0): ("un área", "mm2"),
    (3, 0, 0, 0): ("un volumen", "mm3"), (1, 0, 1, -2): ("una fuerza", "N"), (2, 0, 1, -2): ("un par", "Nm"), (0, 1, 0, -1): ("una velocidad angular", "deg/s"),
    (1, 0, 0, -1): ("una velocidad", "mm/s"), (-1, 0, 1, -2): ("una tensión", "MPa"), (-3, 0, 1, 0): ("una densidad", "g/cm3"),
}


def parse(unit: str) -> tuple[float, Dims]:
    first, *rest = unit.split("/")
    k, d = UNITS[first]
    for u in rest:
        f, e = UNITS[u]
        k, d = k / f, tuple(a - b for a, b in zip(d, e, strict=True))  # type: ignore[assignment]
    return k, d


def kind(d: Dims) -> str:
    return KINDS.get(d, ("una magnitud compuesta", ""))[0]


@dataclass(frozen=True)
class Q:
    v: float
    d: Dims = NONE

    def __str__(self) -> str:
        name = KINDS.get(self.d, ("", ""))[1]
        v = self.v / parse(name)[0] if name else self.v
        return f"{v:.6g}{' ' + name if name else ''}"

    def to(self, unit: str) -> float:
        return self.v / parse(unit)[0]
