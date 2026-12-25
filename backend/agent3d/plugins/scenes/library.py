"""Biblioteca de los entornos: una ficha por objeto, más materiales y cielos. Son datos: un objeto nuevo es un archivo en `library/models/`.

La forma que se ve está en `frontend/src/plugins/scenes/library/`: un .glb por objeto, o código si `source` es «code».
Los prepara `scripts/biblioteca.py`. Los personajes también tienen ficha; su movimiento es dibujado.
"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

HERE = Path(__file__).parent / "library"
Vec = tuple[float, float, float]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Shape(Strict):
    """Forma de choque en mm, con el origen en el centro de la base del objeto."""

    kind: Literal["box", "cylinder", "sphere", "hull"]
    at: Vec = (0, 0, 0)
    size: Vec | None = None  # box
    radius: float | None = Field(None, gt=0)
    height: float | None = Field(None, gt=0)  # cylinder, eje Z
    points: list[Vec] | None = None  # hull

    def physics(self) -> tuple[str, Any, Vec]:
        return self.kind, {"box": self.size, "cylinder": (self.radius, self.height), "sphere": self.radius, "hull": self.points}[self.kind], self.at


class Model(Strict):
    id: str
    name: dict[Literal["es", "en"], str]
    category: str
    size: Vec  # mm: volumen que ocupa
    mass: float = Field(gt=0)  # kg
    loose: bool = True  # Se puede coger. Si no, queda fijo
    stands: Literal["table", "floor", "wall", "clamp"] = "table"  # wall y clamp (pinza al borde) solo los coloca una hoja
    top: float | None = None  # mm: altura a la que se apoyan otras cosas encima
    friction: float = Field(0.45, ge=0, le=2)
    shapes: list[Shape] = []  # Vacío = su caja entera
    source: Literal["glb", "code", "actor"] = "glb"
    sits: bool = True  # Un personaje que sabe sentarse
    space: float | None = None  # mm: hueco que pide un personaje a su alrededor
    license: str
    origin: str  # Página de donde salió, o quién lo hizo

    def solids(self) -> list[tuple[str, Any, Vec]]:
        return [s.physics() for s in self.shapes] or [("box", self.size, (0, 0, self.size[2] / 2))]


def _read(name: str) -> dict[str, dict[str, Any]]:
    return json.loads((HERE / name).read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def models() -> dict[str, Model]:
    return {p.stem: Model.model_validate({"id": p.stem, **json.loads(p.read_text(encoding="utf-8"))}) for p in sorted((HERE / "models").glob("*.json"))}


@lru_cache(maxsize=1)
def materials() -> dict[str, dict[str, Any]]:
    return _read("materials.json")


@lru_cache(maxsize=1)
def skies() -> dict[str, dict[str, Any]]:
    return _read("skies.json")
