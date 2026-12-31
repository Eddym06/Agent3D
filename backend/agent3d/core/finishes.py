"""Acabado de una pieza: cómo se ve su superficie, sin tocar su material, su masa ni su resistencia.

La interfaz usa la misma tabla: `agent3d contracts` la escribe en frontend/src/core/finishes.json."""

from __future__ import annotations

from typing import NamedTuple

from .models import Finish, Material, Part


class Surface(NamedTuple):
    """`metalness` None = la del material: un metal mate sigue siendo metal."""

    name: str
    roughness: float
    metalness: float | None = None
    opacity: float = 1.0


FINISHES: dict[Finish, Surface] = {
    "matte": Surface("mate", 0.95),
    "satin": Surface("satinado", 0.45),
    "gloss": Surface("brillante", 0.12),
    "mirror": Surface("espejo", 0.04, 1.0),
    "rubber": Surface("goma", 0.85, 0.0),
    "translucent": Surface("translúcido", 0.12, 0.0, 0.4),
}
NAMES = ", ".join(f"{k} ({v.name})" for k, v in FINISHES.items())
PLAIN = "#9aa3ab"  # Una pieza sin color ni material


class Look(NamedTuple):
    color: str
    roughness: float
    metalness: float
    opacity: float


def look_of(part: Part, material: Material | None) -> Look:
    """Cómo se dibuja una pieza. Sin acabado propio, como diga su material."""
    color = part.color or (material.color if material else PLAIN)
    rough, metal = (material.roughness, material.metalness) if material else (0.5, 0.0)
    if part.finish is None:
        return Look(color, rough, metal, 1.0)
    own = FINISHES[part.finish]
    return Look(color, own.roughness, metal if own.metalness is None else own.metalness, own.opacity)


def table() -> dict[str, dict[str, float | None]]:
    """Lo que necesita la interfaz."""
    return {k: {"roughness": v.roughness, "metalness": v.metalness, "opacity": v.opacity} for k, v in FINISHES.items()}
