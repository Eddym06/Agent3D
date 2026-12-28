"""Mantiene iguales las dos bibliotecas de componentes electrónicos: la de Agent3D y la de `kicad-ai-components`.

Comparar y copiar es solo con archivos; al arrancar, además, `git pull` en su carpeta. Nada del otro repositorio se ejecuta. Todo lo que viene de allí es desconocido: se
rechazan enlaces simbólicos, nombres raros, archivos que no tocan, GLB grandes o falsos y JSON que no sean objetos.
`fuente/` se copia como texto y nunca se lanza. Lo que se trae se revisa antes en una carpeta temporal con las mismas
comprobaciones que `scripts/componente.py`; si no cumple, no se copia y se dice por qué."""

from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import tempfile
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from ...core.errors import A3DError
from .checking import review
from .kinds import SPECS, checked

LIBRARY = Path("backend/agent3d/plugins/electronics/library")
MODELS = Path("frontend/src/plugins/electronics/library")
SOURCES = Path("modelos/componentes")
STATE_PATH = LIBRARY / "sincronizado.json"

STATUSES = ("equal", "bring", "send", "clash", "waiting")
NAME = re.compile(r"^[a-z0-9-]+$")
TIPO = re.compile(r"^[a-z0-9_]+$")
MAX_GLB = 900 * 1024

# kind → carpeta de clase en kicad-ai-components. Los tres últimos aún no existen en Agent3D: sus piezas quedan en espera.
CLASS_OF_KIND = {
    "board": "placas",
    "sensor": "sensores",
    "motor": "motores",
    "servo": "motores",
    "driver": "drivers",
    "battery": "alimentacion",
    "lcd": "pantallas",
    "chip": "chips",
    "semiconductor": "semiconductores",
    "passive": "pasivos",
}
KINDS_HERE = ("board", "sensor", "motor", "servo", "driver", "battery", "lcd", "stepper", "stepdriver", "brushless", "solenoid", "esc", "relay", "buzzer", "regulator", "charger", "keypad")

# TIPO → (pieza allí, ID en modelos/componentes). Los 30 nombres no se deducen con una regla.
PIECES: dict[str, tuple[str, str]] = {
    "arduino_leonardo": ("arduino-leonardo", "arduino-leonardo"),
    "arduino_mega": ("arduino-mega-2560", "arduino-mega"),
    "arduino_nano": ("arduino-nano", "arduino-nano"),
    "arduino_uno": ("arduino-uno-r3", "arduino-uno"),
    "arduino_uno_r4_wifi": ("arduino-uno-r4-wifi", "arduino-uno-r4-wifi"),
    "battery_aa_1": ("portapilas-aa-1", "portapilas-1"),
    "battery_aa_2": ("portapilas-aa-2", "portapilas-2"),
    "battery_aa_4": ("portapilas-aa-4", "portapilas-4"),
    "dht22": ("dht22", "dht22"),
    "driver_l298n": ("modulo-l298n", "l298n"),
    "esp32_c3_supermini": ("esp32-c3-supermini", "esp32-c3-supermini"),
    "esp32_cam": ("esp32-cam", "esp32-cam"),
    "esp32_devkit_v1": ("esp32-devkit-v1", "esp32-devkit-v1"),
    "esp32_p4_function_ev": ("esp32-p4-function-ev-board", "esp32-p4-function-ev"),
    "esp32_p4_wifi6": ("esp32-p4-wifi6", "esp32-p4-wifi6"),
    "esp32_s3_devkitc": ("esp32-s3-devkitc-1", "esp32-s3-devkitc"),
    "hc_sr04": ("hc-sr04", "hc-sr04"),
    "imu_mpu6050": ("modulo-mpu6050", "imu-mpu6050"),
    "ir_obstacle_fc51": ("fc-51", "ir-obstacle-fc51"),
    "lcd1602_i2c": ("lcd1602-i2c", "lcd1602-i2c"),
    "lidar_d500": ("lidar-d500", "lidar-d500"),
    "light_ldr": ("modulo-ldr", "light-ldr"),
    "limit_switch": ("final-de-carrera", "limit-switch"),
    "line_tcrt5000": ("modulo-tcrt5000", "line-tcrt5000"),
    "motor_dc_130": ("motor-dc-130", "motor-130"),
    "pir_hc_sr501": ("hc-sr501", "pir-hc-sr501"),
    "servo_mg90s": ("servo-mg90s", "mg90s"),
    "servo_mg996r": ("servo-mg996r", "mg996r"),
    "servo_sg90": ("servo-sg90", "sg90"),
    "sharp_gp2y0a21": ("sharp-gp2y0a21", "sharp-gp2y0a21"),
}
PIECE_TO_TYPE = {pieza: tipo for tipo, (pieza, _) in PIECES.items()}

# Campos de la ficha de allí que son suyos: no cuentan como diferencia, no se traen y nunca se borran al mandar.
THEIRS_ONLY = ("manufacturer", "mpn", "aliases", "license", "author", "kicad", "contains")
THEIRS_DEFAULTS = {"aliases": [], "license": "CC-BY-SA-4.0", "kicad": {}, "contains": []}

# Ranuras que se comparan. Los nombres son los que salen en el plan y en la huella guardada.
SLOTS = (
    "ficha.json",
    "forma.forge",
    "modelo.glb",
    "NOTAS.md",
    "fuente/modelo.mjs",
    "fuente/textura.py",
    "fuente/ficha.json",
    "vistas.jpg",
)
JSON_SLOTS = {"ficha.json", "fuente/ficha.json"}
TEXT_SLOTS = {"forma.forge", "NOTAS.md", "fuente/modelo.mjs", "fuente/textura.py"}

# Nombres de archivo permitidos en una pieza de allí.
ALLOWED_ROOT = {"ficha.json", "modelo.glb", "forma.forge", "NOTAS.md", "vista.jpg", "simulacion.json", "fuente"}
ALLOWED_FUENTE = {"modelo.mjs", "textura.py", "ficha.json"}
THEIR_TO_SLOT = {
    "ficha.json": "ficha.json",
    "forma.forge": "forma.forge",
    "modelo.glb": "modelo.glb",
    "NOTAS.md": "NOTAS.md",
    "fuente/modelo.mjs": "fuente/modelo.mjs",
    "fuente/textura.py": "fuente/textura.py",
    "fuente/ficha.json": "fuente/ficha.json",
    "vista.jpg": "vistas.jpg",
}
REPO_MARKERS = (("ORGANIZACION.md", "file"), ("tools/carpetas.py", "file"), ("componentes", "dir"))


def _unsafe(message: str) -> A3DError:
    return A3DError("sync_unsafe", message, status=422, hint="Todo lo que viene de kicad-ai-components se trata como desconocido: corrige o quita esa pieza antes de sincronizar.")


def _broken(message: str) -> A3DError:
    return A3DError("sync_broken", message, status=422, hint="Arregla esa pieza en su biblioteca; no se copia nada que no cumpla.")


def _piece_of(tipo: str) -> str:
    return PIECES[tipo][0] if tipo in PIECES else tipo.replace("_", "-")


def _ident_of(tipo: str) -> str:
    return PIECES[tipo][1] if tipo in PIECES else tipo.replace("_", "-")


def _type_of(pieza: str) -> str:
    return PIECE_TO_TYPE.get(pieza, pieza.replace("-", "_"))


# --- Dónde está el otro repositorio -------------------------------------------------------------------------------

def _is_repo(path: Path) -> bool:
    try:
        return all((path / rel).is_file() if kind == "file" else (path / rel).is_dir() for rel, kind in REPO_MARKERS)
    except OSError:
        return False


def _agent_root(start: Path) -> Path:
    current = start.resolve()
    if not current.is_dir():
        current = current.parent
    for folder in (current, *current.parents):
        if (folder / "backend/agent3d/plugins/electronics").is_dir():
            return folder
    return current


def find(start: Path | str | None = None) -> Path | None:
    """El repositorio `kicad-ai-components`: en AGENT3D_KICAD_COMPONENTS o, si no, junto a Agent3D y un nivel dentro de sus vecinas."""
    if raw := os.environ.get("AGENT3D_KICAD_COMPONENTS"):
        candidate = Path(raw)
        if _is_repo(candidate):
            return candidate.resolve()
    root = _agent_root(Path(start) if start is not None else Path.cwd())
    if _is_repo(root):
        return root.resolve()
    try:
        neighbours = sorted((p for p in root.parent.iterdir() if p.is_dir() and not p.name.startswith(".")), key=lambda p: p.name)
    except OSError:
        return None
    for folder in neighbours:
        if folder != root and _is_repo(folder):
            return folder.resolve()
    for folder in neighbours:
        if folder == root:
            continue
        try:
            children = sorted((p for p in folder.iterdir() if p.is_dir() and not p.name.startswith(".")), key=lambda p: p.name)
        except OSError:
            continue
        for child in children:
            if _is_repo(child):
                return child.resolve()
    return None


# --- Comprobaciones de las dos carpetas raíz ---------------------------------------------------------------------

def _require_ours(ours: Path) -> Path:
    root = Path(ours)
    if not root.is_dir():
        raise A3DError("sync_ours", f"«{root}» no es la carpeta raíz de Agent3D: no existe.", status=422,
                       hint="Pasa la carpeta que tiene backend/agent3d/plugins/electronics/library y modelos/componentes.")
    return root


def _require_theirs(theirs: Path) -> Path:
    root = Path(theirs)
    if not root.is_dir():
        raise A3DError("sync_repo", f"«{root}» no es una carpeta.", status=422,
                       hint="Pasa la raíz de kicad-ai-components en --con o en AGENT3D_KICAD_COMPONENTS.")
    missing = [rel for rel, kind in REPO_MARKERS
               if not ((root / rel).is_file() if kind == "file" else (root / rel).is_dir())]
    if missing:
        raise A3DError("sync_repo", f"«{root}» no parece el repositorio kicad-ai-components: falta {', '.join(missing)}.", status=422,
                       hint="Se reconoce porque tiene ORGANIZACION.md, tools/carpetas.py y componentes/.")
    for rel in ("ORGANIZACION.md", "tools/carpetas.py", "tools", "componentes"):
        if (root / rel).is_symlink():
            raise _unsafe(f"«{rel}» del repositorio de al lado es un enlace simbólico: no se sigue.")
    return root


def _our_types(ours: Path) -> dict[str, Path]:
    library = ours / LIBRARY
    if not library.is_dir():
        return {}
    return {p.name: p for p in sorted(library.iterdir(), key=lambda x: x.name)
            if p.is_dir() and not p.is_symlink() and TIPO.fullmatch(p.name)}


def _scan_theirs(theirs: Path) -> list[dict[str, Any]]:
    """Todas las piezas de `componentes/<clase>/<pieza>/`. Rechaza lo que no sea una carpeta con nombre válido."""
    root = theirs / "componentes"
    pieces: list[dict[str, Any]] = []
    try:
        classes = sorted(root.iterdir(), key=lambda p: p.name)
    except OSError as exc:
        raise _unsafe(f"no se puede leer «componentes»: {exc}") from exc
    for clase_dir in classes:
        if clase_dir.is_symlink() or not clase_dir.is_dir() or not NAME.fullmatch(clase_dir.name):
            raise _unsafe(f"en «componentes» hay algo que no es una clase válida: «{clase_dir.name}». Los nombres solo llevan [a-z0-9-].")
        try:
            entries = sorted(clase_dir.iterdir(), key=lambda p: p.name)
        except OSError as exc:
            raise _unsafe(f"no se puede leer «componentes/{clase_dir.name}»: {exc}") from exc
        for piece_dir in entries:
            if not NAME.fullmatch(piece_dir.name):
                raise _unsafe(f"en «componentes/{clase_dir.name}» hay un nombre que no vale: «{piece_dir.name}». Solo [a-z0-9-].")
            if piece_dir.is_symlink():
                pieces.append({"clase": clase_dir.name, "pieza": piece_dir.name, "path": piece_dir, "unsafe": f"la pieza «{piece_dir.name}» es un enlace simbólico"})
            elif not piece_dir.is_dir():
                raise _unsafe(f"en «componentes/{clase_dir.name}» hay un archivo que no toca: «{piece_dir.name}».")
            else:
                pieces.append({"clase": clase_dir.name, "pieza": piece_dir.name, "path": piece_dir, "unsafe": None})
    return pieces


def _scan_piece(piece_dir: Path) -> set[str]:
    """Nombres permitidos dentro de una pieza de allí. Rechaza enlaces simbólicos y archivos fuera de la lista."""
    if piece_dir.is_symlink() or not piece_dir.is_dir():
        raise _unsafe(f"allí «{piece_dir.name}» no es una carpeta normal.")
    base = piece_dir.resolve()
    found: set[str] = set()

    def inside(path: Path, rel: str) -> None:
        if path.is_symlink():
            raise _unsafe(f"allí «{piece_dir.name}» tiene un enlace simbólico: «{rel}».")
        try:
            path.resolve().relative_to(base)
        except ValueError:
            raise _unsafe(f"allí «{rel}» se sale de la pieza «{piece_dir.name}».") from None

    try:
        entries = sorted(piece_dir.iterdir(), key=lambda p: p.name)
    except OSError as exc:
        raise _unsafe(f"no se puede leer la pieza «{piece_dir.name}»: {exc}") from exc
    for entry in entries:
        if entry.name not in ALLOWED_ROOT:
            raise _unsafe(f"allí «{piece_dir.name}» tiene un archivo que no toca: «{entry.name}».")
        inside(entry, entry.name)
        if entry.name == "fuente":
            if not entry.is_dir():
                raise _unsafe(f"allí «{piece_dir.name}/fuente» no es una carpeta.")
            for sub in sorted(entry.iterdir(), key=lambda p: p.name):
                if sub.name not in ALLOWED_FUENTE:
                    raise _unsafe(f"allí «{piece_dir.name}/fuente» tiene un archivo que no toca: «{sub.name}».")
                inside(sub, f"fuente/{sub.name}")
                if not sub.is_file():
                    raise _unsafe(f"allí «{piece_dir.name}/fuente/{sub.name}» no es un archivo.")
                found.add(f"fuente/{sub.name}")
        else:
            if not entry.is_file():
                raise _unsafe(f"allí «{piece_dir.name}/{entry.name}» no es un archivo.")
            found.add(entry.name)
    return found


# --- Lectura y huellas ------------------------------------------------------------------------------------------

def _norm_json(obj: Any) -> bytes:
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


def _norm_text(raw: bytes) -> bytes:
    return raw.decode("utf-8").replace("\r\n", "\n").replace("\r", "\n").encode("utf-8")


def _pretty(obj: Any) -> bytes:
    return (json.dumps(obj, ensure_ascii=False, indent=1) + "\n").encode("utf-8")


def _fingerprint(norm: bytes) -> str:
    return hashlib.sha256(norm).hexdigest()


def _asset(slot: str, raw: bytes, where: str) -> dict[str, Any]:
    """Contenido normalizado para comparar. Rechaza JSON que no sea objeto, texto que no sea UTF-8 y GLB falsos o gordos."""
    if slot in JSON_SLOTS:
        try:
            obj = json.loads(raw.decode("utf-8"))
        except (json.JSONDecodeError, UnicodeDecodeError) as exc:
            raise _broken(f"{where} «{slot}» no es JSON válido: {exc}") from exc
        if not isinstance(obj, dict):
            raise _unsafe(f"{where} «{slot}» no es un objeto JSON.")
        return {"raw": raw, "norm": _norm_json(obj), "data": obj}
    if slot in TEXT_SLOTS:
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise _unsafe(f"{where} «{slot}» no es texto UTF-8.") from exc
        norm = text.replace("\r\n", "\n").replace("\r", "\n").encode("utf-8")
        return {"raw": raw, "norm": norm, "data": text}
    if slot == "modelo.glb":
        if len(raw) > MAX_GLB:
            raise _unsafe(f"{where} «modelo.glb» pesa {len(raw) // 1024} kB y el tope son 900 kB.")
        if not raw.startswith(b"glTF"):
            raise _unsafe(f"{where} «modelo.glb» no empieza por «glTF».")
        return {"raw": raw, "norm": raw}
    return {"raw": raw, "norm": raw}


def _our_paths(ours: Path, tipo: str, ident: str) -> dict[str, Path]:
    return {
        "ficha.json": ours / LIBRARY / tipo / "ficha.json",
        "forma.forge": ours / LIBRARY / tipo / "forma.forge",
        "modelo.glb": ours / MODELS / tipo / "modelo.glb",
        "NOTAS.md": ours / SOURCES / ident / "NOTAS.md",
        "fuente/modelo.mjs": ours / SOURCES / ident / "modelo.mjs",
        "fuente/textura.py": ours / SOURCES / ident / "textura.py",
        "fuente/ficha.json": ours / SOURCES / ident / "ficha.json",
        "vistas.jpg": ours / SOURCES / ident / "vistas.jpg",
    }


def _their_paths(piece_dir: Path) -> dict[str, Path]:
    return {slot: piece_dir / rel for rel, slot in THEIR_TO_SLOT.items()}


def _collect_ours(ours: Path, tipo: str, ident: str) -> dict[str, dict[str, Any]]:
    paths = _our_paths(ours, tipo, ident)
    root = Path(ours).resolve()
    out: dict[str, dict[str, Any]] = {}
    for slot in SLOTS:
        path = paths[slot]
        if not path.is_file():
            continue
        try:
            path.resolve().relative_to(root)
        except ValueError:
            raise _broken(f"aquí «{slot}» se sale de la biblioteca.") from None
        out[slot] = _asset(slot, path.read_bytes(), "aquí")
    return out


def _collect_theirs(piece_dir: Path) -> dict[str, dict[str, Any]]:
    found = _scan_piece(piece_dir)
    if "simulacion.json" in found:
        raw = (piece_dir / "simulacion.json").read_bytes()
        try:
            obj = json.loads(raw.decode("utf-8"))
        except (json.JSONDecodeError, UnicodeDecodeError) as exc:
            raise _broken(f"allí «simulacion.json» no es JSON válido: {exc}") from exc
        if not isinstance(obj, dict):
            raise _unsafe("allí «simulacion.json» no es un objeto JSON.")
    out: dict[str, dict[str, Any]] = {}
    for rel, slot in THEIR_TO_SLOT.items():
        if rel not in found:
            continue
        asset = _asset(slot, (piece_dir / rel).read_bytes(), "allí")
        if slot == "ficha.json":
            original = asset["data"]
            stripped = {k: v for k, v in original.items() if k not in THEIRS_ONLY}
            asset = {**asset, "norm": _norm_json(stripped), "data": stripped, "original": original}
        out[slot] = asset
    return out


def _fingerprints(assets: dict[str, dict[str, Any]]) -> dict[str, str]:
    """La lámina no cuenta: aquí git no la guarda y se vuelve a sacar del modelo."""
    return {slot: _fingerprint(asset["norm"]) for slot, asset in assets.items() if slot != "vistas.jpg"}


# --- Emparejar los nombres --------------------------------------------------------------------------------------

def _entries(our_types: dict[str, Path], their_pieces: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    entries: dict[str, dict[str, Any]] = {}

    def ensure(tipo: str) -> dict[str, Any]:
        if tipo not in entries:
            entries[tipo] = {"tipo": tipo, "pieza": _piece_of(tipo), "ident": _ident_of(tipo), "ours": None,
                             "theirs": None, "clase": None, "collision": None, "unsafe": None}
        return entries[tipo]

    for tipo in sorted(set(our_types) | set(PIECES)):
        ensure(tipo)
    for tipo, path in our_types.items():
        entries[tipo]["ours"] = path

    taken: dict[str, list[str]] = {}
    for tipo, entry in entries.items():
        taken.setdefault(entry["pieza"], []).append(tipo)
    for pieza, tipos in taken.items():
        if len(tipos) > 1:
            for tipo in tipos:
                entries[tipo]["collision"] = f"dos tipos comparten la pieza «{pieza}»: {', '.join(sorted(tipos))}"

    for piece in their_pieces:
        tipo = _type_of(piece["pieza"])
        entry = ensure(tipo)
        if piece["pieza"] != entry["pieza"]:
            entry["collision"] = entry["collision"] or (
                f"allí la pieza «{piece['pieza']}» también valdría para «{tipo}», pero la suya es «{entry['pieza']}»")
            continue
        if entry["theirs"] is not None:
            entry["collision"] = entry["collision"] or f"allí hay dos piezas con el nombre «{piece['pieza']}»"
            entry["theirs"] = None
            continue
        entry["theirs"] = piece["path"]
        entry["clase"] = piece["clase"]
        if piece["unsafe"]:
            entry["unsafe"] = piece["unsafe"]
    return entries


def _ficha_problem(ficha: dict[str, Any], tipo: str, where: str) -> str | None:
    for key, typ in (("name", str), ("kind", str), ("pins", dict), ("figures", list), ("size", list)):
        if key not in ficha:
            return f"{where} a la ficha le falta «{key}»"
        if not isinstance(ficha[key], typ):
            return f"{where} la ficha no tiene bien «{key}»"
    if len(ficha["size"]) != 3:
        return f"{where} `size` tiene que llevar tres medidas"
    kind = ficha["kind"]
    if kind not in KINDS_HERE:
        return f"{where} el kind «{kind}» no existe en Agent3D"
    if kind in SPECS:
        try:
            checked(tipo, ficha)
        except A3DError as exc:
            return f"{where} la ficha no vale: {exc.message}"
    return None


def _diff_slots(ours_fp: dict[str, str], theirs_fp: dict[str, str]) -> list[str]:
    return [slot for slot in SLOTS if ours_fp.get(slot) != theirs_fp.get(slot)]


def _assess(ours: Path, tipo: str, entry: dict[str, Any], old: dict[str, str] | None) -> tuple[dict[str, Any], dict[str, str] | None]:
    """Estado de una pieza: qué hacer y por qué. Devuelve también la huella cuando ya son iguales."""
    kind: str | None = None

    def out(status: str, reason: str, files: Iterable[str] = (), our_fp: dict[str, str] | None = None) -> tuple[dict[str, Any], dict[str, str] | None]:
        info = {"status": status, "reason": reason, "files": list(files), "pieza": entry["pieza"], "kind": kind}
        return info, our_fp if status == "equal" else None

    if entry["collision"]:
        return out("clash", entry["collision"])
    if entry["unsafe"]:
        return out("waiting", f"allí no se puede leer: {entry['unsafe']}")

    our_assets: dict[str, dict[str, Any]] = {}
    their_assets: dict[str, dict[str, Any]] = {}
    if entry["ours"] is not None:
        try:
            our_assets = _collect_ours(ours, tipo, entry["ident"])
        except A3DError as exc:
            return out("waiting", exc.message)
    if entry["theirs"] is not None:
        try:
            their_assets = _collect_theirs(entry["theirs"])
        except A3DError as exc:
            return out("waiting", exc.message)

    if "ficha.json" in our_assets:
        kind = our_assets["ficha.json"]["data"].get("kind")
    if not isinstance(kind, str) and "ficha.json" in their_assets:
        kind = their_assets["ficha.json"]["data"].get("kind")
    kind = kind if isinstance(kind, str) else None

    if entry["ours"] is not None:
        missing = [slot for slot in ("ficha.json", "modelo.glb") if slot not in our_assets]
        if missing:
            return out("waiting", f"aquí falta {', '.join(missing)}", missing)
    if entry["theirs"] is not None:
        missing = [slot for slot in ("ficha.json", "modelo.glb") if slot not in their_assets]
        if missing:
            return out("waiting", f"allí falta {', '.join(missing)}", missing)

    for where, assets in (("aquí", our_assets), ("allí", their_assets)):
        if not assets:
            continue
        problem = _ficha_problem(assets["ficha.json"]["data"], tipo, where)
        if problem:
            return out("waiting", problem, ["ficha.json"])

    ours_fp = _fingerprints(our_assets)
    theirs_fp = _fingerprints(their_assets)
    diffs = _diff_slots(ours_fp, theirs_fp)
    here, there = entry["ours"] is not None, entry["theirs"] is not None

    if here and not there:
        if old is None:
            return out("send", "está aquí y allí no", diffs)
        return out("clash", "se borró allí; no se copia nada", diffs)
    if there and not here:
        if old is None:
            return out("bring", "está allí y aquí no", diffs)
        return out("clash", "se borró aquí; no se copia nada", diffs)
    if old is None:
        if not diffs:
            return out("equal", "lo mismo en los dos lados", [], ours_fp)
        return out("clash", "difieren y no hay historia", diffs)

    deleted_here = [slot for slot in SLOTS if slot in old and slot not in ours_fp and slot in theirs_fp]
    deleted_there = [slot for slot in SLOTS if slot in old and slot not in theirs_fp and slot in ours_fp]
    if deleted_here:
        return out("clash", f"se borró {', '.join(deleted_here)} aquí; no se copia nada", deleted_here)
    if deleted_there:
        return out("clash", f"se borró {', '.join(deleted_there)} allí; no se copia nada", deleted_there)
    if not diffs:
        return out("equal", "lo mismo en los dos lados", [], ours_fp)
    changed_ours = [slot for slot in SLOTS if not (slot not in ours_fp and slot not in theirs_fp) and ours_fp.get(slot) != old.get(slot)]
    changed_theirs = [slot for slot in SLOTS if not (slot not in ours_fp and slot not in theirs_fp) and theirs_fp.get(slot) != old.get(slot)]
    if changed_ours and changed_theirs:
        return out("clash", "cambió en los dos lados", diffs)
    if changed_theirs:
        return out("bring", "cambió solo allí", diffs)
    if changed_ours:
        return out("send", "cambió solo aquí", diffs)
    return out("clash", "difieren y no se puede saber quién cambió", diffs)


# --- La huella de la última sincronización -----------------------------------------------------------------------

def _load_state(ours: Path) -> dict[str, Any]:
    path = ours / STATE_PATH
    if not path.is_file():
        return {"version": 1, "piezas": {}}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise A3DError("sync_state", f"No se puede leer «{STATE_PATH}»: {exc}", status=422,
                       hint="Es solo la huella de la última sincronización: restaura su contenido o bórralo para empezar sin historia.") from exc
    if not isinstance(data, dict) or data.get("version") != 1 or not isinstance(data.get("piezas"), dict):
        raise A3DError("sync_state", f"«{STATE_PATH}» no tiene el formato esperado.", status=422,
                       hint="Restaura su contenido o bórralo para empezar sin historia.")
    pieces: dict[str, dict[str, str]] = {}
    for tipo, files in data["piezas"].items():
        if not isinstance(tipo, str) or not isinstance(files, dict) or not all(isinstance(k, str) and isinstance(v, str) for k, v in files.items()):
            raise A3DError("sync_state", f"«{STATE_PATH}» está estropeado en «{tipo}».", status=422,
                           hint="Restaura su contenido o bórralo para empezar sin historia.")
        pieces[tipo] = dict(files)
    return {"version": 1, "piezas": pieces}


def _save_state(ours: Path, pieces: dict[str, dict[str, str]]) -> None:
    path = ours / STATE_PATH
    text = json.dumps({"version": 1, "piezas": pieces}, ensure_ascii=False, indent=1, sort_keys=True) + "\n"
    if path.is_file() and path.read_text(encoding="utf-8") == text:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)


def _run(ours: Path, theirs: Path, *, remember: bool = True) -> tuple[dict[str, dict[str, Any]], dict[str, Any]]:
    """Lee las dos bibliotecas, deja la huella de lo que ya es igual y devuelve el plan con sus rutas."""
    theirs = _require_theirs(Path(theirs))
    ours = _require_ours(Path(ours))
    store = _load_state(ours)
    old_pieces = store["piezas"]
    entries = _entries(_our_types(ours), _scan_theirs(theirs))
    pieces: dict[str, dict[str, Any]] = {}
    fresh = dict(old_pieces)
    for tipo in sorted(entries):
        entry = entries[tipo]
        if entry["ours"] is None and entry["theirs"] is None:
            continue
        info, our_fp = _assess(ours, tipo, entry, old_pieces.get(tipo))
        pieces[tipo] = info
        if our_fp is not None:
            fresh[tipo] = our_fp
    fresh = {tipo: files for tipo, files in fresh.items() if tipo in pieces}
    if remember and fresh != old_pieces:
        _save_state(ours, fresh)
    counts = {status: sum(1 for info in pieces.values() if info["status"] == status) for status in STATUSES}
    report = {"ours": str(ours.resolve()), "theirs": str(theirs.resolve()), "counts": counts, "pieces": pieces}
    return entries, report


def plan(ours: Path, theirs: Path) -> dict[str, Any]:
    """Solo lee las dos bibliotecas. Por pieza dice `equal`, `bring`, `send`, `clash` o `waiting`, con el motivo y los
    archivos que difieren. Guarda en `sincronizado.json` la huella de las que ya son iguales, para saber quién cambia."""
    return _run(ours, theirs)[1]


# --- Copiar sin dejar medias piezas ------------------------------------------------------------------------------

def _store(path: Path, data: bytes) -> None:
    path.write_bytes(data)


def _ensure_dirs(folder: Path, created: list[Path]) -> None:
    missing: list[Path] = []
    current = folder
    while not current.exists():
        missing.append(current)
        if current.parent == current:
            break
        current = current.parent
    for path in reversed(missing):
        path.mkdir()
        created.append(path)


def _write_all(files: dict[Path, bytes]) -> None:
    """Escribe todos los archivos o ninguno: si falla a mitad, deja lo anterior como estaba."""
    backups: dict[Path, bytes | None] = {}
    created: list[Path] = []
    done: list[Path] = []
    try:
        for path in files:
            if path.is_symlink():
                raise _unsafe(f"«{path}» es un enlace simbólico: no se escribe a través de él.")
            backups[path] = path.read_bytes() if path.is_file() else None
        for path in sorted(files):
            _ensure_dirs(path.parent, created)
            tmp = path.with_name(f".{path.name}.sync-tmp")
            try:
                _store(tmp, files[path])
                os.replace(tmp, path)
            finally:
                if tmp.exists():
                    try:
                        tmp.unlink()
                    except OSError:
                        pass
            done.append(path)
    except BaseException as exc:
        for path in reversed(done):
            try:
                previous = backups[path]
                if previous is None:
                    path.unlink(missing_ok=True)
                else:
                    path.write_bytes(previous)
            except OSError:
                pass
        for folder in reversed(created):
            try:
                folder.rmdir()
            except OSError:
                pass
        if isinstance(exc, A3DError):
            raise
        raise A3DError("sync_copy", f"No se pudo escribir la pieza: {exc}", status=500,
                       hint="Comprueba permisos y espacio en disco; no se dejó nada a medias.") from exc


def _select(names: Iterable[str] | str | None, pieces: dict[str, dict[str, Any]], status: str) -> list[tuple[str, str]]:
    if names is None:
        return [(tipo, "do") for tipo in sorted(pieces) if pieces[tipo]["status"] == status]
    if isinstance(names, str):
        names = [names]
    out: list[tuple[str, str]] = []
    seen: set[str] = set()
    for name in names:
        if name not in pieces and NAME.fullmatch(name):
            alt = _type_of(name)
            if alt in pieces and pieces[alt]["pieza"] == name:  # Vale tanto el TIPO como el nombre de allí
                name = alt
        if name in seen:
            continue
        seen.add(name)
        info = pieces.get(name)
        if info is None:
            raise A3DError("sync_unknown", f"No existe la pieza «{name}» en el plan.", status=422,
                           hint="Mira las piezas con scripts/sincronizar.py --json.")
        if info["status"] == "equal":
            out.append((name, "skip"))
        elif info["status"] == status:
            out.append((name, "do"))
        elif info["status"] == "waiting":
            out.append((name, "reject"))
        else:
            verb = "traer" if status == "bring" else "mandar"
            raise A3DError("sync_not_ready", f"No se puede {verb} «{name}»: está en «{info['status']}». {info['reason']}", status=422,
                           hint="Solo se mueven las piezas listas para esa dirección; resuelve antes lo que dice el plan.")
    return out


def _validate_temp(tipo: str, contents: dict[str, bytes]) -> list[str]:
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as home:
        tmp = Path(home)
        ficha, model_path, forma = tmp / "ficha.json", tmp / "modelo.glb", tmp / "forma.forge"
        ficha.write_bytes(contents["ficha.json"])
        model_path.write_bytes(contents["modelo.glb"])
        if "forma.forge" in contents:
            forma.write_bytes(contents["forma.forge"])
        return list(review(tipo, ficha, model_path, forma, echo=False).bad)


def _bring_payload(ours: Path, tipo: str, entry: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
    assets = _collect_theirs(entry["theirs"])
    if "ficha.json" not in assets or "modelo.glb" not in assets:
        raise _broken(f"allí falta {'ficha.json' if 'ficha.json' not in assets else 'modelo.glb'} en «{entry['pieza']}».")
    ficha = assets["ficha.json"]["data"]
    contents: dict[str, bytes] = {"ficha.json": _pretty(ficha), "modelo.glb": assets["modelo.glb"]["raw"]}
    for slot in ("forma.forge", "NOTAS.md", "fuente/modelo.mjs", "fuente/textura.py", "fuente/ficha.json", "vistas.jpg"):
        if slot in assets:
            contents[slot] = assets[slot]["raw"]
    missing = [slot for slot in ("NOTAS.md", "fuente/modelo.mjs", "fuente/ficha.json", "vistas.jpg") if slot not in assets]
    fingerprints = {"ficha.json": _fingerprint(_norm_json(ficha))}
    for slot, asset in assets.items():
        if slot != "ficha.json":
            if slot != "vistas.jpg":
                fingerprints[slot] = _fingerprint(asset["norm"])
    paths = _our_paths(ours, tipo, entry["ident"])
    files = {paths[slot]: data for slot, data in contents.items()}
    return {"files": files, "contents": contents, "fingerprints": fingerprints}, missing


def bring(ours: Path, theirs: Path, names: Iterable[str] | str | None = None) -> dict[str, Any]:
    """Trae las piezas `bring`. Las revisa en una carpeta temporal como `scripts/componente.py`; la que no cumple no se
    copia y dice por qué. Cada pieza se copia entera o no se copia. Devuelve `brought`, `already`, `rejected` y `warnings`."""
    ours, theirs = Path(ours), Path(theirs)
    entries, report = _run(ours, theirs)
    todo = _select(names, report["pieces"], "bring")
    state = _load_state(ours)["piezas"]
    out: dict[str, Any] = {"brought": [], "already": [], "rejected": {}, "warnings": {}}
    for tipo, action in todo:
        if action == "skip":
            out["already"].append(tipo)
            continue
        if action == "reject":
            out["rejected"][tipo] = report["pieces"][tipo]["reason"]
            continue
        try:
            payload, missing = _bring_payload(ours, tipo, entries[tipo])
            problems = _validate_temp(tipo, payload["contents"])
            if problems:
                raise A3DError("sync_invalid", f"«{tipo}» no cumple las comprobaciones de componente.py: " + " ".join(problems), status=422,
                               hint="Corrige la pieza en kicad-ai-components; no se copió nada.")
            _write_all(payload["files"])
            state[tipo] = payload["fingerprints"]
            out["brought"].append(tipo)
            if missing:
                out["warnings"][tipo] = [f"allí falta {', '.join(missing)}: la pieza queda incompleta aquí"]
        except A3DError as exc:
            out["rejected"][tipo] = exc.message
    if out["brought"]:
        _save_state(ours, state)
    return out


def _missing_send_text(ident: str, missing: list[str]) -> str:
    names = {"NOTAS.md": "NOTAS.md", "vistas.jpg": "vistas.jpg (vista.jpg)", "fuente/modelo.mjs": "modelo.mjs", "fuente/ficha.json": "ficha.json"}
    return ", ".join(f"modelos/componentes/{ident}/{names.get(slot, slot)}" for slot in missing)


def _send_payload(ours: Path, theirs: Path, tipo: str, entry: dict[str, Any], author: str) -> tuple[dict[str, Any], list[str]]:
    assets = _collect_ours(ours, tipo, entry["ident"])
    required = ("ficha.json", "modelo.glb", "NOTAS.md", "fuente/modelo.mjs", "fuente/ficha.json", "vistas.jpg")
    warnings: list[str] = []
    if entry["theirs"] is not None and "vistas.jpg" not in assets and "vistas.jpg" in (there := _collect_theirs(entry["theirs"])):
        assets["vistas.jpg"] = there["vistas.jpg"]
        warnings.append("aquí no hay vistas.jpg: se deja la lámina que tenían, que puede ser de la versión anterior")
    missing = [slot for slot in required if slot not in assets]
    if missing:
        raise A3DError("sync_incomplete", f"No se manda «{tipo}»: falta {_missing_send_text(entry['ident'], missing)}.", status=422,
                       hint="Sin ficha, modelo, NOTAS.md y vistas.jpg no se manda; completa la pieza aquí o quítala de la lista.")
    ficha = dict(assets["ficha.json"]["data"])
    kind = ficha["kind"]
    old: dict[str, Any] = {}
    if entry["theirs"] is not None:
        old = _collect_theirs(entry["theirs"])["ficha.json"]["original"]
    extras: dict[str, Any] = {}
    for key in THEIRS_ONLY:
        if key in old:
            extras[key] = old[key]
            continue
        if key == "manufacturer":
            extras[key] = "Genérico"
            warnings.append("fabricante desconocido: se pone «Genérico»")
        elif key == "mpn":
            name = ficha.get("name") or tipo
            extras[key] = name
            warnings.append(f"número de parte desconocido: se pone «{name}»")
        elif key == "author":
            extras[key] = author
        else:
            extras[key] = json.loads(json.dumps(THEIRS_DEFAULTS[key]))
    merged = {**ficha, **extras}
    if entry["theirs"] is not None:
        target = entry["theirs"]
    else:
        clase = CLASS_OF_KIND.get(kind)
        if clase is None:
            raise A3DError("sync_kind", f"No se sabe en qué clase de kicad-ai-components va el kind «{kind}».", status=422,
                           hint="La clase sale del kind de la ficha: placas, sensores, motores, drivers, alimentacion o pantallas.")
        target = theirs / "componentes" / clase / entry["pieza"]
        if target.exists() or target.is_symlink():
            raise A3DError("sync_clash", f"Allí ya hay algo en componentes/{clase}/{entry['pieza']}; no se pisa.", status=422,
                           hint="Renombra una de las dos piezas o resuélvelo a mano antes de mandar.")
    contents: dict[str, bytes] = {
        "ficha.json": _pretty(merged),
        "modelo.glb": assets["modelo.glb"]["raw"],
        "NOTAS.md": assets["NOTAS.md"]["raw"],
        "vistas.jpg": assets["vistas.jpg"]["raw"],
        "fuente/modelo.mjs": assets["fuente/modelo.mjs"]["raw"],
        "fuente/ficha.json": assets["fuente/ficha.json"]["raw"],
    }
    for slot in ("forma.forge", "fuente/textura.py"):
        if slot in assets:
            contents[slot] = assets[slot]["raw"]
    paths = _their_paths(target)
    files = {paths[slot]: data for slot, data in contents.items()}
    return {"files": files, "contents": contents, "fingerprints": _fingerprints(assets)}, warnings


def send(ours: Path, theirs: Path, names: Iterable[str] | str | None, author: str, *, remember: bool = True) -> dict[str, Any]:
    """Manda las piezas `send` a su biblioteca, con los campos que pide su formato. Nunca borra los campos suyos
    (`manufacturer`, `mpn`, `aliases`, `license`, `author`, `kicad`, `contains`) ni `simulacion.json`. Fabricante y
    número de parte desconocidos se ponen «Genérico» y el nombre, y se avisa. Sin vistas ni NOTAS no se manda.
    Con `remember=False` no apunta nada: es una propuesta, y lo mandado aún no está en su biblioteca."""
    ours, theirs = Path(ours), Path(theirs)
    author = author.strip() if isinstance(author, str) else ""
    if not author:
        raise A3DError("sync_author", "Falta el autor de lo que se manda.", status=422, hint="Pasa un nombre con --autor NOMBRE.")
    entries, report = _run(ours, theirs, remember=remember)
    todo = _select(names, report["pieces"], "send")
    state = _load_state(ours)["piezas"]
    out: dict[str, Any] = {"sent": [], "already": [], "rejected": {}, "warnings": {}}
    for tipo, action in todo:
        if action == "skip":
            out["already"].append(tipo)
            continue
        if action == "reject":
            out["rejected"][tipo] = report["pieces"][tipo]["reason"]
            continue
        try:
            payload, warnings = _send_payload(ours, theirs, tipo, entries[tipo], author)
            _write_all(payload["files"])
            state[tipo] = payload["fingerprints"]
            out["sent"].append(tipo)
            if warnings:
                out["warnings"][tipo] = warnings
        except A3DError as exc:
            out["rejected"][tipo] = exc.message
    if out["sent"] and remember:
        _save_state(ours, state)
    return out


def refresh(theirs: Path, seconds: float = 8) -> str | None:
    """Baja su última versión. Solo avanza: si la carpeta está en otra rama o tiene cambios sin guardar, no la toca y lo dice."""
    if not (theirs / ".git").exists():
        return None  # Copiada sin git: se usa como está

    def git(*args: str) -> tuple[int, str]:
        # La salida va a un archivo: con una tubería, un hijo de git colgado dejaría esperando para siempre
        with tempfile.TemporaryFile() as out:
            done = subprocess.run(["git", "-c", f"core.hooksPath={os.devnull}", *args], cwd=theirs, stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.DEVNULL,
                                  timeout=seconds, env={**os.environ, "GIT_TERMINAL_PROMPT": "0", "GCM_INTERACTIVE": "never"}, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            out.seek(0)
            return done.returncode, out.read().decode("utf-8", "replace").strip()

    try:
        if git("branch", "--show-current")[1] != "main":
            return "su carpeta no está en main: se usa como está"
        if git("status", "--porcelain", "--untracked-files=no")[1]:
            return "su carpeta tiene cambios sin guardar: no se actualiza"
        return "no se pudo bajar su última versión" if git("pull", "-q", "--ff-only")[0] else None
    except subprocess.TimeoutExpired:
        return "su última versión tarda demasiado en bajar: se usa la que hay"
    except OSError:
        return "no se encuentra git: se usa la versión que hay"


def at_start(ours: Path) -> str | None:
    """Al arrancar: si el otro repositorio está en este equipo, baja su última versión, trae lo que cumpla y cuenta el resto en una frase.

    Nunca impide arrancar ni publica nada. `AGENT3D_SYNC=0` lo apaga."""
    if os.environ.get("AGENT3D_SYNC") == "0" or not (Path(ours) / SOURCES).is_dir():
        return None
    try:
        if (theirs := find(ours)) is None:
            return None
        old = refresh(theirs)
        got = bring(ours, theirs)
        counts = plan(ours, theirs)["counts"]
    except (A3DError, OSError) as exc:
        return f"Componentes sin sincronizar: {getattr(exc, 'message', exc)}"
    said = [old] if old else []
    said += [f"traídos {', '.join(got['brought'])}"] if got["brought"] else []
    said += [f"{name} no se trajo: {why}" for name, why in got["rejected"].items()]
    said += [f"{counts[k]} {text}" for k, text in (("send", "por mandar"), ("clash", "cambiados en los dos lados")) if counts[k]]
    return f"Componentes de kicad-ai-components: {'; '.join(said)}. Detalle: scripts/sincronizar.py" if said else None
