"""El aspecto de una placa importada: lo dibuja el KiCad instalado, con los modelos 3D que trae. Aquí solo se le pide y se guarda.

Los modelos de KiCad no se copian al repositorio ni al proyecto: el archivo queda en la carpeta de Agent3D de este equipo.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import shutil
import subprocess
import tempfile
import threading
from pathlib import Path
from typing import Any

from . import spice

log = logging.getLogger("agent3d.electronics")
FOLDER = "exportes/placas-3d"
VERSION = 4  # Cambia si cambian las opciones: lo guardado antes ya no vale
MANY = 1500  # Con más tramos de pista, el dibujo de las pistas pesa más de 100 MB y tarda un minuto
LIMIT = 180  # s
_making: dict[str, threading.Lock] = {}
_guard = threading.Lock()


def cli() -> Path | None:
    """El programa de órdenes de KiCad: `AGENT3D_KICAD_CLI`, o el que está junto a su ngspice."""
    raw = os.environ.get("AGENT3D_KICAD_CLI", "").strip()
    name = "kicad-cli.exe" if os.name == "nt" else "kicad-cli"
    places = [Path(raw)] if raw else [p.with_name(name) for p in spice._known_places()] + [Path("/usr/bin/kicad-cli"), Path("/Applications/KiCad/KiCad.app/Contents/MacOS/kicad-cli")]
    return next((p for p in places if p.is_file()), None)


def remember(home: Path, path: Path, sha: str, center: list[float], segments: int, outline: list[float] | None = None) -> None:
    """Dónde está la placa que se acaba de importar, para dibujarla cuando alguien la mire. `outline`: el rectángulo que se supuso, si no traía contorno."""
    folder = home / FOLDER
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"{sha}.json").write_text(json.dumps({"path": str(path), "center": center, "segments": segments, "outline": outline}), encoding="utf-8")


def _closed(text: str, box: list[float]) -> str:
    """La misma placa con un rectángulo por contorno. Lo que hubiera a medias en Edge.Cuts pasa a una capa de dibujo."""
    x0, y0, x1, y1 = box
    text = re.sub(r'\(layer "?Edge\.Cuts"?\)', '(layer "Dwgs.User")', text).rstrip()
    return f'{text[:-1]}(gr_rect (start {x0} {y0}) (end {x1} {y1}) (stroke (width 0.05) (type solid)) (fill no) (layer "Edge.Cuts"))\n)\n'


def _models(text: str, program: Path) -> str:
    """Las placas de otras versiones buscan los modelos con el nombre de entonces (KICAD6_3DMODEL_DIR, KISYS3DMOD) y en .wrl: aquí, los de este KiCad."""
    folder = next((p for p in (program.parent.parent / "share/kicad/3dmodels", program.parent.parent / "SharedSupport/3dmodels") if p.is_dir()), None)
    if folder is None:
        return text

    def here(found: re.Match[str]) -> str:
        path = folder / found[1]
        solid = path.with_suffix(".step")
        return (solid if not path.is_file() and solid.is_file() else path).as_posix()

    return re.sub(r"\$\{(?:KICAD\d*_3DMODEL_DIR|KISYS3DMOD)\}/((?:(?!\.wrl)[^\"\n])+\.\w+)", here, text)


def draw(home: Path, sha: str) -> str | None:
    """La placa en GLB, con cada pieza en un nodo con su referencia. None si no se puede: sin KiCad, sin el archivo o si ya cambió."""
    folder = home / FOLDER
    out, note = folder / f"{sha}-{VERSION}.glb", folder / f"{sha}.json"
    with _guard:
        lock = _making.setdefault(sha, threading.Lock())
    with lock:
        if out.is_file():
            return out.name
        program = cli()
        if program is None or not note.is_file():
            return None
        how: dict[str, Any] = json.loads(note.read_text("utf-8"))
        source = Path(how["path"])
        if not source.is_file() or hashlib.sha256(source.read_bytes()).hexdigest() != sha:
            return None
        x, y = how["center"]
        tracks = ["--include-tracks", "--include-pads"] if how["segments"] <= MANY else []
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as work:  # KiCad deja sus preferencias junto a lo que abre: nunca en la carpeta del dueño
            copy, part = Path(work) / "placa.kicad_pcb", Path(work) / "placa.glb"
            text = source.read_text("utf-8").replace("${KIPRJMOD}", source.parent.as_posix())
            text = _models(text, program)
            copy.write_text(_closed(text, how["outline"]) if how.get("outline") else text, encoding="utf-8")  # Sin contorno, KiCad se inventaría otro
            order = [str(program), "pcb", "export", "glb", "--force", "--subst-models", "--no-dnp", "--no-board-body", "--include-silkscreen", "--include-soldermask", *tracks,
                     f"--user-origin={x}x{y}mm", "-o", str(part), str(copy)]
            try:
                done = subprocess.run(order, capture_output=True, timeout=LIMIT, creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)  # noqa: S603
            except (OSError, subprocess.TimeoutExpired) as exc:
                log.warning("KiCad no pudo dibujar la placa: %s", exc)
                return None
            if not part.is_file():
                log.warning("KiCad no pudo dibujar la placa: %s", done.stderr.decode("utf-8", "replace")[-400:])
                return None
            half = out.with_suffix(".part")
            shutil.copyfile(part, half)
            half.replace(out)
        return out.name
