"""Genera contracts/ desde los modelos, y la tabla de acabados que comparte la interfaz. No edites esos archivos a mano.

Los comandos no se vuelcan a un archivo compartido: se consultan en /api/commands, para que
añadir un plugin no provoque conflictos entre ramas.
"""

from __future__ import annotations

import json
import sys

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


def write_contracts(check: bool = False) -> int:
    out = REPO / "contracts"
    out.mkdir(exist_ok=True)
    files = {f"{k}.schema.json": v.model_json_schema() for k, v in ROOTS.items()}
    _, wire = models_json_schema([(x, "serialization") for x in WIRE], title="Agent3D")
    files["wire.schema.json"] = wire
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
