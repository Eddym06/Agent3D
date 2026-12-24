"""Modelo que encuentra las manos en la imagen: descargarlo una vez, con permiso, y comprobarlo."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import httpx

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
    raw = bytearray()
    try:
        with httpx.stream("GET", LOCK["url"], follow_redirects=True, timeout=30) as r:
            r.raise_for_status()
            for chunk in r.iter_bytes(1 << 17):
                job.check()
                raw += chunk
                if len(raw) > LOCK["size"]:
                    break
                job.progress(len(raw) / LOCK["size"], f"Descargando el modelo: {len(raw) / 1e6:.1f} de {MB} MB")
    except httpx.HTTPError as exc:
        raise A3DError("download_failed", "No se pudo descargar el modelo de manos.", hint="Comprueba la conexión y vuelve a intentarlo.", details=str(exc)) from exc
    if len(raw) != LOCK["size"] or hashlib.sha256(raw).hexdigest() != LOCK["sha256"]:
        raise A3DError("download_corrupt", "El modelo descargado no es el esperado. No se ha guardado.", hint="Vuelve a intentarlo. Si se repite, no lo uses: la suma no coincide.")
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_suffix(".tmp")
    tmp.write_bytes(raw)
    tmp.replace(out)
    (out.parent / "ORIGEN.txt").write_text(f"{LOCK['name']} {LOCK['version']}\n{LOCK['url']}\nLicencia: {LOCK['license']}\nsha256: {LOCK['sha256']}\n", encoding="utf-8")
    return out
