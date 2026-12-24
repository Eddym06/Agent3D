"""Exporta los gestos como conjunto de datos: una carpeta con índice, números en .npz y, si la persona lo guardó, el vídeo. Ver docs/gestos.md."""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any

import numpy as np

from .store import CHANNELS, TOOLS, GestureDoc, Library, Take, now

SCHEMA = 1
PHASES = ("approach", "grasp", "act", "release", "return")
README = """# Conjunto de datos de gestos de ensamblaje (esquema {schema})

`index.json` tiene una entrada por toma: etiqueta, herramienta, descripción, mano, fases en segundos y en fotogramas, y los archivos que la acompañan.

Cada `tomas/<gesto>_<toma>.npz` se abre con `numpy.load`. N = fotogramas:

| Nombre | Forma | Qué es |
|---|---|---|
| `t` | (N,) | Segundos desde el inicio de la toma: tiempos reales de la cámara, no fps supuestos |
| `phase` | (N,) | 0 acercar, 1 agarrar, 2 actuar, 3 soltar, 4 volver; -1 fuera del recorte |
| `<mano>_image` | (N, 21, 3) | Puntos en la imagen: x e y de 0 a 1, y profundidad relativa |
| `<mano>_world` | (N, 21, 3) | Puntos en metros respecto al centro de la mano, según el modelo |
| `<mano>_conf` | (N,) | Confianza del detector. 0 = en ese fotograma no se vio la mano y lo demás está rellenado |
| `<mano>_seen` | (N, 5) | Cuánto se ve cada dedo, del pulgar al meñique; por debajo de 0,5 está estimado |
| `<mano>_posture` | (N, 17) | Ángulos de las articulaciones, grados |
| `<mano>_wrist_p`, `<mano>_wrist_q` | (N, 3), (N, 4) | Muñeca respecto a la punta de la herramienta: mm y cuaternión x, y, z, w |

`<mano>` es `right` o `left`. El vídeo, si existe, empieza en `video.offset_ms`: el fotograma de la toma en el segundo `t` está en el segundo `t - offset_ms / 1000` del vídeo.

La profundidad sale de una sola cámara: es una estimación. No la trates como medida.
"""


def phase_of(take: Take, t: np.ndarray) -> np.ndarray:
    p, (a, b) = take.phases, take.trim
    out = np.searchsorted([p.grasp, p.act, p.release, p.back], t, side="right").astype(np.int8)
    out[(t < a - 1e-3) | (t > b + 1e-3)] = -1  # Los instantes se guardan redondeados a 0,1 ms.
    return out


def export(library: Library, docs: list[GestureDoc], out: Path, *, video: bool, all_takes: bool) -> dict[str, Any]:
    (out / "tomas").mkdir(parents=True)
    rows, clips = [], 0
    for doc in docs:
        for take in doc.takes if all_takes else [doc.take()]:
            stem, t = f"{doc.id}_{take.id}", take.t.values[:, 0] / 1000
            data: dict[str, np.ndarray] = {"t": t.astype(np.float32), "phase": phase_of(take, t)}
            for side, track in take.hands.items():
                for name in CHANNELS:
                    if (c := getattr(track, name)) is not None:
                        v = c.values.astype(np.float32)
                        data[f"{side}_{name}"] = v.reshape(-1, 21, 3) if name in ("image", "world") else v[:, 0] if name == "conf" else v
            np.savez_compressed(out / "tomas" / f"{stem}.npz", **data)
            row = {"gesture": doc.id, "take": take.id, "best": take.id == doc.best, "data": f"tomas/{stem}.npz", "name": doc.name, "label": doc.label, "description": doc.description,
                   "tool": doc.tool, "tool_name": TOOLS[doc.tool]["name"], "tool_size": doc.tool_size, "fastener": doc.fastener, "hand": doc.hand, "hands": sorted(take.hands),
                   "direction": doc.direction, "frames": take.frames, "fps": round(take.fps, 3), "duration_s": take.duration, "trim_s": list(take.trim),
                   "phases_s": take.phases.model_dump(include={"grasp", "act", "release", "back"}), "phases_source": take.phases.source,
                   "stats": take.stats.model_dump(), "setup": doc.setup.model_dump(), "video": None}
            source = library.video(doc.id, take.id) if video and take.video else None
            if source and take.video:
                (out / "video").mkdir(exist_ok=True)
                shutil.copy2(source, out / "video" / f"{stem}{source.suffix}")
                row["video"] = {**take.video.model_dump(), "file": f"video/{stem}{source.suffix}"}
                clips += 1
            rows.append(row)
    index = {"format": "agent3d.gesture-dataset", "version": SCHEMA, "created": now(), "phases": PHASES,
             "labels": sorted({r["label"] for r in rows}), "tools": sorted({r["tool"] for r in rows}), "items": rows}
    (out / "index.json").write_text(json.dumps(index, ensure_ascii=False, indent=1), encoding="utf-8")
    (out / "LEEME.md").write_text(README.format(schema=SCHEMA), encoding="utf-8")
    return {"path": str(out), "takes": len(rows), "videos": clips, "labels": index["labels"]}
