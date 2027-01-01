"""Genera contracts/ desde los modelos, y la tabla de acabados que comparte la interfaz. No edites esos archivos a mano.

Los comandos no se vuelcan a un archivo compartido: se consultan en /api/commands, para que
añadir un plugin no provoque conflictos entre ramas.
"""

from __future__ import annotations

import hashlib
import json
import sys
from typing import Any

from pydantic import BaseModel
from pydantic.json_schema import models_json_schema

from .core import finishes
from .core import models as m
from .core.runtime import REPO

ROOTS: dict[str, type[BaseModel]] = {
    "manifest": m.Manifest,
    "input": m.InputManifest,
}
WIRE: list[type[BaseModel]] = [m.AppState, m.Manifest, m.InputManifest, m.Event, m.CommandRequest, m.CommandResponse, m.EntityRef]

FINISHES = REPO / "frontend/src/core/finishes.json"
FORMATS = "formatos.json"  # Huella de cada número del formato .a3d


def shape(schema: Any) -> Any:
    """Lo que decide si un archivo se entiende: campos, tipos y límites. Los textos y los valores por defecto no cuentan."""
    if isinstance(schema, list):
        return [shape(x) for x in schema]
    if not isinstance(schema, dict):
        return schema
    # Dentro de estos, las claves son nombres de campos o de modelos: uno puede llamarse «title»
    return {k: {n: shape(x) for n, x in v.items()} if k in ("properties", "$defs") else shape(v)
            for k, v in schema.items() if k not in ("title", "description", "examples", "default")}


def fingerprint(model: type[BaseModel] = m.Manifest) -> str:
    return hashlib.sha256(json.dumps(shape(model.model_json_schema()), sort_keys=True).encode()).hexdigest()[:16]


def formats(known: dict[str, str], version: int, now: str) -> dict[str, str] | None:
    """Las huellas con la de ahora, o None si el formato cambió sin subir su número."""
    return None if known.get(str(version), now) != now else {**known, str(version): now}


def write_contracts(check: bool = False) -> int:
    out = REPO / "contracts"
    out.mkdir(exist_ok=True)
    past = out / FORMATS
    seen = formats(json.loads(past.read_text("utf-8")) if past.exists() else {}, m.SCHEMA_VERSION, fingerprint())
    if seen is None:
        print(f"Cambió lo que se guarda en el .a3d y su número sigue en {m.SCHEMA_VERSION}. Sube SCHEMA_VERSION en core/models.py y guarda un proyecto "
              "del formato anterior en tests/data/formatos: docs/architecture.md, «El formato».", file=sys.stderr)
        return 1
    files = {f"{k}.schema.json": v.model_json_schema() for k, v in ROOTS.items()}
    _, wire = models_json_schema([(x, "serialization") for x in WIRE], title="Agent3D")
    files["wire.schema.json"] = wire
    files[FORMATS] = seen
    paths = {out / name: schema for name, schema in files.items()} | {FINISHES: finishes.table()}
    stale = []
    for path, schema in paths.items():
        text = json.dumps(schema, ensure_ascii=False, indent=1, sort_keys=True) + "\n"
        if not path.exists() or path.read_text(encoding="utf-8") != text:
            stale.append(path.name)
            if not check:
                path.write_text(text, encoding="utf-8", newline="\n")
    if check and stale:
        print("Desactualizados:", ", ".join(stale), "- ejecuta: agent3d contracts", file=sys.stderr)
        return 1
    return 0
