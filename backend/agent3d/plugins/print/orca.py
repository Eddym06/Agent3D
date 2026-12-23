"""Adaptador de OrcaSlicer (AGPL-3.0). Siempre como programa aparte: nunca se importa ni se enlaza."""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import zipfile
from functools import lru_cache
from pathlib import Path
from typing import Any

import httpx

from ...core.errors import A3DError
from ...core.jobs import JobContext

VERSION = "2.5.4"
URL = f"https://github.com/OrcaSlicer/OrcaSlicer/releases/download/v{VERSION}/OrcaSlicer_Windows_V{VERSION}_x64_portable.zip"
SHA256 = "8378dc73f1915dd7bb7dae8fcb6c660e6e8aa875e47cdc4ba5340d344bebcf2d"
BYTES = 202_134_508
_EXE = ("orca-slicer.exe", "OrcaSlicer.exe", "orca-slicer")


def _tools(home: Path) -> Path:
    return home / "herramientas" / f"orcaslicer-{VERSION}"


def find(home: Path) -> Path | None:
    """El que indique AGENT3D_ORCA, uno instalado en el sistema o el que descargó Agent3D."""
    if raw := os.environ.get("AGENT3D_ORCA"):
        return Path(raw) if Path(raw).is_file() else None
    folders = [Path(os.environ[v]) / sub for v, sub in (
        ("ProgramFiles", "OrcaSlicer"), ("LOCALAPPDATA", "Programs/OrcaSlicer"), ("LOCALAPPDATA", "OrcaSlicer")) if v in os.environ]
    for folder in folders:
        for name in _EXE:
            if (folder / name).is_file():
                return folder / name
    if (hit := shutil.which("orca-slicer")):
        return Path(hit)
    tools = _tools(home)
    return next((p for name in _EXE for p in tools.rglob(name)), None) if tools.is_dir() else None


def missing() -> A3DError:
    return A3DError("slicer_missing", "OrcaSlicer no está instalado.", status=409,
                    hint="Instálalo desde el banco Imprimir (print.install_slicer), con permiso del usuario, o indica su ruta en AGENT3D_ORCA.")


def install(home: Path, job: JobContext) -> Path:
    if os.name != "nt":
        raise A3DError("unsupported_os", "La descarga automática solo está preparada para Windows.",
                       hint="Instala OrcaSlicer y define AGENT3D_ORCA.")
    target = _tools(home)
    target.parent.mkdir(parents=True, exist_ok=True)
    part = target.with_suffix(".zip.part")
    digest = hashlib.sha256()
    try:
        with httpx.stream("GET", URL, follow_redirects=True, timeout=30) as r, part.open("wb") as f:
            r.raise_for_status()
            done = 0
            for chunk in r.iter_bytes(1 << 20):
                job.check()
                f.write(chunk)
                digest.update(chunk)
                done += len(chunk)
                if done > BYTES:
                    break
                job.progress(0.85 * done / BYTES, f"Descargando OrcaSlicer {VERSION}: {done >> 20} de {BYTES >> 20} MB")
        if digest.hexdigest() != SHA256:
            raise A3DError("checksum", "La descarga no coincide con la versión verificada y se ha descartado.",
                           hint="Prueba otra vez. Si se repite, instala OrcaSlicer a mano.")
        job.progress(0.87, "Descomprimiendo")
        temp = target.with_name(target.name + ".tmp")
        shutil.rmtree(temp, ignore_errors=True)
        with zipfile.ZipFile(part) as z:
            z.extractall(temp)  # noqa: S202 - contenido verificado por sha256
        temp.replace(target)
    except httpx.HTTPError as exc:
        raise A3DError("download_failed", "No se pudo descargar OrcaSlicer.", hint="Comprueba la conexión.", details=str(exc)) from exc
    finally:
        part.unlink(missing_ok=True)
    exe = find(home)
    if exe is None:
        raise A3DError("slicer_missing", "La descarga no contiene el programa esperado.")
    return exe


# --- Perfiles ---

@lru_cache(maxsize=2)
def _index(exe: str) -> dict[str, dict[str, dict[str, Any]]]:
    """{tipo: {nombre: {vendor, path}}} leyendo los índices de cada fabricante."""
    root = Path(exe).parent / "resources" / "profiles"
    out: dict[str, dict[str, dict[str, Any]]] = {"machine": {}, "process": {}, "filament": {}}
    for index in sorted(root.glob("*.json")):
        try:
            data = json.loads(index.read_text("utf-8"))
        except (OSError, ValueError):
            continue
        for kind in out:
            for item in data.get(f"{kind}_list", []):
                path = root / index.stem / item.get("sub_path", "")
                out[kind].setdefault(item.get("name", ""), {"vendor": index.stem, "path": path})
    return out


@lru_cache(maxsize=20_000)
def flat(exe: str, kind: str, name: str) -> dict[str, Any]:
    """Perfil con toda su herencia resuelta: la línea de comandos de Orca no la resuelve."""
    entry = _index(exe)[kind].get(name)
    if entry is None:
        raise A3DError("profile_not_found", f"No existe el perfil «{name}».", status=404, hint="Consulta print.profiles.")
    data = json.loads(entry["path"].read_text("utf-8"))
    parent = data.get("inherits")
    base = dict(flat(exe, kind, parent)) if parent and parent != name else {}
    base.pop("instantiation", None)
    return {**base, **data}


def printers(exe: str, search: str) -> list[dict[str, Any]]:
    words = search.lower().split()
    out = []
    for name, entry in _index(exe)["machine"].items():
        if not all(w in f"{entry['vendor']} {name}".lower() for w in words) or not entry["path"].is_file():
            continue
        data = json.loads(entry["path"].read_text("utf-8"))
        if data.get("instantiation") == "true":
            out.append({"name": name, "vendor": entry["vendor"]})
    return out


def bed_of(machine: dict[str, Any]) -> list[float]:
    points = [tuple(map(float, p.split("x"))) for p in machine.get("printable_area", [])]
    if not points:
        return [256.0, 256.0, 256.0]
    return [max(p[0] for p in points) - min(p[0] for p in points), max(p[1] for p in points) - min(p[1] for p in points),
            float(machine.get("printable_height", 256))]


def compatible(exe: str, kind: str, machine: str) -> list[str]:
    vendor = _index(exe)["machine"][machine]["vendor"]
    out = []
    for name, entry in _index(exe)[kind].items():
        if entry["vendor"] not in (vendor, "OrcaFilamentLibrary"):
            continue
        try:
            data = flat(exe, kind, name)
        except (A3DError, OSError, ValueError):
            continue
        allowed = data.get("compatible_printers") or []
        if data.get("instantiation") == "true" and (machine in allowed or (not allowed and entry["vendor"] == "OrcaFilamentLibrary")):
            out.append(name)
    return sorted(out)


def slice_(exe: Path, stls: list[Path], work: Path, profiles: dict[str, dict[str, Any]], job: JobContext) -> tuple[str, Path]:
    """Lamina y devuelve (gcode, archivo .gcode.3mf)."""
    files = {}
    for kind, data in profiles.items():
        files[kind] = work / f"{kind}.json"
        files[kind].write_text(json.dumps({**data, "from": "system", "type": kind}, ensure_ascii=False), "utf-8")
    out = work / "salida.gcode.3mf"
    args = [str(exe), "--load-settings", f"{files['machine']};{files['process']}", "--load-filaments", str(files["filament"]),
            "--arrange", "1", "--orient", "0", "--allow-newer-file", "--slice", "0", "--outputdir", str(work),
            "--export-3mf", out.name, *map(str, stls)]

    def on_line(line: str) -> None:
        if m := re.search(r"(\d{1,3})\s*%|percent[\"=: ]+(\d{1,3})", line):
            job.progress(0.15 + 0.6 * min(int(m.group(1) or m.group(2)), 100) / 100, "Laminando")

    code, log = job.run_process(args, cwd=work, on_line=on_line, timeout=1800)
    if out.is_file():
        with zipfile.ZipFile(out) as z:
            if name := next((n for n in z.namelist() if n.endswith(".gcode")), None):
                return z.read(name).decode("utf-8", "replace"), out
    reason = ""
    result = work / "result.json"
    if result.is_file():
        reason = str(json.loads(result.read_text("utf-8", "replace")).get("error_string", ""))
    raise A3DError("slice_failed", "OrcaSlicer no pudo laminar las piezas.", details={"code": code, "reason": reason, "log": log[-2000:]},
                   hint=reason or "Revisa que las piezas quepan en la cama y que el perfil sea compatible.")
