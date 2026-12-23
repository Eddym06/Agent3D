"""Adaptador de OrcaSlicer (AGPL-3.0). Siempre como programa aparte: nunca se importa ni se enlaza."""

from __future__ import annotations

import difflib
import hashlib
import json
import logging
import os
import re
import shutil
import zipfile
from collections.abc import Callable
from functools import lru_cache
from pathlib import Path
from typing import Any

import httpx

from ...core.errors import A3DError
from ...core.jobs import JobContext
from . import opc

log = logging.getLogger("agent3d.print")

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
                    hint="Instálalo desde el banco Producir (print.install_slicer), con permiso del usuario, o indica su ruta en AGENT3D_ORCA.")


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

Entry = dict[str, Any]  # vendor, own, inherits, includes, instantiation


def _json_vendor(index: Path) -> dict[str, dict[str, Entry]]:
    """Versiones anteriores a la 2.5: un índice y un JSON por perfil."""
    data = json.loads(index.read_text("utf-8"))
    out: dict[str, dict[str, Entry]] = {}
    for kind in opc.KINDS:
        out[kind] = {}
        for item in data.get(f"{kind}_list", []):
            try:
                own = json.loads((index.with_suffix("") / item["sub_path"]).read_text("utf-8"))
            except (OSError, ValueError, KeyError):
                continue
            inherits, active = own.pop("inherits", ""), own.pop("instantiation", "") == "true"
            out[kind][item["name"]] = {"own": own, "inherits": inherits, "includes": own.pop("include", []), "instantiation": active}
    return out


@lru_cache(maxsize=2)
def _index(exe: str) -> dict[str, dict[str, dict[str, Entry]]]:
    """{fabricante: {tipo: {nombre: perfil}}} de todos los fabricantes que trae el programa."""
    root = Path(exe).parent / "resources" / "profiles"
    out = {}
    for path in sorted([*root.glob("*.opc"), *root.glob("*.json")]):
        if path.stem in out:
            continue
        try:
            out[path.stem] = opc.read(path) if path.suffix == ".opc" else _json_vendor(path)
        except (OSError, ValueError) as exc:
            log.warning("Perfiles de %s ignorados: %s", path.stem, exc)
    if not any(v["machine"] for v in out.values()):
        raise A3DError("profiles_unreadable", "No se pueden leer los perfiles de esta versión de OrcaSlicer.",
                       hint=f"Usa la versión {VERSION}, que es la probada.")
    return out


_LIBRARY = "OrcaFilamentLibrary"


def _locate(exe: str, kind: str, name: str, vendor: str) -> tuple[str, Entry]:
    index = _index(exe)
    for v in (vendor, _LIBRARY, *index):
        if v in index and name in index[v][kind]:
            return v, index[v][kind][name]
    raise A3DError("profile_not_found", f"No existe el perfil «{name}».", status=404, hint="Consulta los nombres exactos con print.profiles.")


@lru_cache(maxsize=20_000)
def flat(exe: str, kind: str, name: str, vendor: str = "") -> dict[str, Any]:
    """Perfil con toda su herencia resuelta: la línea de comandos de Orca no la resuelve."""
    vendor, entry = _locate(exe, kind, name, vendor)
    out: dict[str, Any] = {}
    for parent in [entry["inherits"], *entry["includes"]]:
        if parent and parent != name:
            out.update(flat(exe, kind, parent, vendor))
    return {**out, **entry["own"], "name": name}


def printers(exe: str, search: str) -> list[dict[str, Any]]:
    words = search.lower().split()
    return [{"name": name, "vendor": vendor} for vendor, kinds in _index(exe).items() for name, e in kinds["machine"].items()
            if e["instantiation"] and all(w in f"{vendor} {name}".lower() for w in words)]


def bed_of(machine: dict[str, Any]) -> list[float]:
    points = [tuple(map(float, p.split("x"))) for p in machine.get("printable_area", [])]
    if not points:
        return [256.0, 256.0, 256.0]
    return [max(p[0] for p in points) - min(p[0] for p in points), max(p[1] for p in points) - min(p[1] for p in points),
            float(machine.get("printable_height", 256))]


BEDS = {"Textured PEI Plate": "textured_plate_temp", "High Temp Plate": "hot_plate_temp", "Cool Plate": "cool_plate_temp",
        "Engineering Plate": "eng_plate_temp", "Supertack Plate": "supertack_plate_temp"}


def default_plate(exe: str, name: str, machine: dict[str, Any]) -> str:
    """La cama que trae la impresora. Orca, sin interfaz, supone siempre «Cool Plate» y calentaría una cama texturizada a 35 °C."""
    raw = str(machine.get("default_bed_type") or "")
    if raw in BEDS:
        return raw
    return "Textured PEI Plate" if raw == "4" or _locate(exe, "machine", name, "")[0] == "BBL" else "High Temp Plate"


def bed_temperature(filament: dict[str, Any], plate: str) -> float | None:
    """°C de la primera capa. 0 = ese filamento no se usa en esa cama; None = el perfil no lo dice."""
    raw = filament.get(f"{BEDS[plate]}_initial_layer") or filament.get(BEDS[plate])
    try:
        return float(raw[0] if isinstance(raw, list) else raw)
    except (TypeError, ValueError, IndexError):
        return None


def compatible(exe: str, kind: str, machine: str) -> list[str]:
    vendor = _locate(exe, "machine", machine, "")[0]
    out = set()
    for v in {vendor, _LIBRARY} & set(_index(exe)):
        for name, entry in _index(exe)[v][kind].items():
            if not entry["instantiation"]:
                continue
            allowed = flat(exe, kind, name, v).get("compatible_printers") or []
            if machine in allowed or (not allowed and v == _LIBRARY):
                out.add(name)
    return sorted(out)


def _exists(exe: str, kind: str, name: str) -> bool:
    return any(name in vendor[kind] for vendor in _index(exe).values())


def default_profile(exe: str, kind: str, machine: str, named: str) -> str:
    """El perfil que la impresora trae por defecto. Algunos fabricantes lo citan con una errata: entonces, el compatible que más se parece."""
    named = named.split(";")[0]
    if not named or _exists(exe, kind, named):
        return named
    return next(iter(difflib.get_close_matches(named, compatible(exe, kind, machine), 1, 0)), named)


def slice_(exe: Path, stls: list[Path], work: Path, profiles: dict[str, dict[str, Any]], plate: str, job: JobContext,
           progress: Callable[[float, str], None]) -> tuple[list[str], Path]:
    """Lamina y devuelve (gcode de cada placa, archivo .gcode.3mf)."""
    files = {}
    for kind, data in profiles.items():
        files[kind] = work / f"{kind}.json"
        files[kind].write_text(json.dumps({**data, "from": "system", "type": kind}, ensure_ascii=False), "utf-8")
    out = work / "salida.gcode.3mf"
    args = [str(exe), "--load-settings", f"{files['machine']};{files['process']}", "--load-filaments", str(files["filament"]),
            "--arrange", "1", "--allow-rotations", "--orient", "0", "--allow-newer-file", "--slice", "0", "--curr-bed-type", plate, "--outputdir", str(work),
            "--export-3mf", out.name, *map(str, stls)]

    def on_line(line: str) -> None:
        if m := re.search(r"(\d{1,3})\s*%|percent[\"=: ]+(\d{1,3})", line):
            progress(0.15 + 0.6 * min(int(m.group(1) or m.group(2)), 100) / 100, "Laminando")

    code, log = job.run_process(args, cwd=work, on_line=on_line, timeout=1800)
    if out.is_file():
        with zipfile.ZipFile(out) as z:
            names = sorted((n for n in z.namelist() if n.endswith(".gcode")), key=lambda n: (len(n), n))
            if names:
                return [z.read(n).decode("utf-8", "replace") for n in names], out
    reason = ""
    result = work / "result.json"
    if result.is_file():
        reason = str(json.loads(result.read_text("utf-8", "replace")).get("error_string", ""))
    raise A3DError("slice_failed", "OrcaSlicer no pudo laminar las piezas.", details={"code": code, "reason": reason, "log": log[-2000:]},
                   hint=reason or "Revisa que las piezas quepan en la cama y que el perfil sea compatible.")
