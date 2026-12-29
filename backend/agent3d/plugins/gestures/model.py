"""Modelo que encuentra las manos en la imagen: descargarlo una vez, con permiso, y comprobarlo."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from ...core.downloads import Downloads
from ...core.errors import A3DError
from ...core.jobs import JobContext

LOCK: dict[str, Any] = json.loads(Path(__file__).with_name("model.lock.json").read_text("utf-8"))
MB = round(LOCK["size"] / 1e6)


def path(home: Path) -> Path:
    return home / "herramientas" / f"{LOCK['name']}-{LOCK['version']}" / "hand_landmarker.task"


def ready(home: Path) -> bool:
    p = path(home)
    return p.is_file() and p.stat().st_size == LOCK["size"]


def missing() -> A3DError:
    return A3DError("model_missing", "Falta el modelo que reconoce las manos.", status=409,
                    hint=f"Descárgalo desde el taller de gestos o con gestures.install_model, con permiso del usuario ({MB} MB, una sola vez).")


def install(home: Path, job: JobContext) -> Path:
    out = path(home)
    if ready(home):
        return out
    name = "Modelo de las manos"
    with Downloads(job, [(name, LOCK["size"])]) as d:
        d.fetch(name, LOCK["url"], LOCK["size"], LOCK["sha256"], out)
        d.done(name)
    (out.parent / "ORIGEN.txt").write_text(f"{LOCK['name']} {LOCK['version']}\n{LOCK['url']}\nLicencia: {LOCK['license']}\nsha256: {LOCK['sha256']}\n", encoding="utf-8")
    return out
