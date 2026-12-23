"""Programas de impresión 3D instalados en este PC. Solo se detectan y se abren con un archivo: nunca se les manda imprimir."""

from __future__ import annotations

import os
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ...core.errors import A3DError
from . import orca


@dataclass(frozen=True)
class Known:
    id: str
    name: str
    folders: tuple[str, ...]  # patrones dentro de Program Files y de los programas del usuario
    exes: tuple[str, ...]
    settings: bool  # abre el 3MF con sus ajustes; si no, solo entran las piezas


KNOWN = (
    Known("bambu", "Bambu Studio", ("Bambu Studio*",), ("bambu-studio.exe",), True),
    Known("orca", "OrcaSlicer", ("OrcaSlicer*",), ("orca-slicer.exe", "OrcaSlicer.exe"), True),
    Known("creality", "Creality Print", ("Creality/Creality Print*", "Creality Print*"), ("CrealityPrint.exe",), False),
    Known("elegoo", "ElegooSlicer", ("ElegooSlicer*",), ("elegoo-slicer.exe", "ElegooSlicer.exe"), False),
    Known("anycubic", "Anycubic Slicer Next", ("AnycubicSlicerNext*",), ("AnycubicSlicerNext.exe",), False),
    Known("qidi", "QIDIStudio", ("QIDIStudio*",), ("qidi-studio.exe",), False),
    Known("prusa", "PrusaSlicer", ("Prusa3D/PrusaSlicer*", "PrusaSlicer*"), ("prusa-slicer.exe",), False),
    Known("cura", "UltiMaker Cura", ("UltiMaker Cura*", "Ultimaker Cura*"), ("UltiMaker-Cura.exe", "Ultimaker-Cura.exe", "Cura.exe"), False),
)


def _roots() -> list[Path]:
    env = [os.environ.get(v) for v in ("ProgramFiles", "ProgramW6432", "ProgramFiles(x86)")]
    local = os.environ.get("LOCALAPPDATA")
    return [Path(p) for p in dict.fromkeys([*env, f"{local}/Programs" if local else None, local]) if p and Path(p).is_dir()]


def _registry() -> dict[str, Path]:
    """{nombre: carpeta} de lo que Windows tiene como instalado, para lo que no está en su carpeta habitual."""
    if os.name != "nt":
        return {}
    import winreg

    out: dict[str, Path] = {}
    base = r"Software\Microsoft\Windows\CurrentVersion\Uninstall"
    for hive, path in ((winreg.HKEY_LOCAL_MACHINE, base), (winreg.HKEY_LOCAL_MACHINE, base.replace("Software", r"Software\WOW6432Node", 1)), (winreg.HKEY_CURRENT_USER, base)):
        try:
            root = winreg.OpenKey(hive, path)
        except OSError:
            continue
        with root:
            for i in range(winreg.QueryInfoKey(root)[0]):
                try:
                    with winreg.OpenKey(root, winreg.EnumKey(root, i)) as key:
                        name = str(winreg.QueryValueEx(key, "DisplayName")[0])
                        for value in ("InstallLocation", "DisplayIcon"):
                            try:
                                raw = str(winreg.QueryValueEx(key, value)[0]).strip('"').split(",")[0].strip('"')
                            except OSError:
                                continue
                            if raw:
                                found = Path(raw)
                                out[name] = found.parent if found.suffix else found
                                break
                except OSError:
                    continue
    return out


def _version(folder: Path) -> list[int]:
    return [int(n) for n in re.findall(r"\d+", folder.name)]


def find(home: Path) -> list[dict[str, Any]]:
    """Los que hay, el más reciente de cada uno."""
    roots, registry, out = _roots(), None, []
    for k in KNOWN:
        folders = [f for root in roots for pattern in k.folders for f in root.glob(pattern) if f.is_dir()]
        exe = next((f / e for f in sorted(folders, key=_version, reverse=True) for e in k.exes if (f / e).is_file()), None)
        if exe is None:
            registry = _registry() if registry is None else registry
            exe = next((f / e for name, f in registry.items() if name.lower().startswith(k.name.lower()) for e in k.exes if (f / e).is_file()), None)
        if exe is None and k.id == "orca":
            exe = orca.find(home)
        if exe:
            out.append({"id": k.id, "name": k.name, "path": str(exe), "keeps_settings": k.settings, "ours": home in exe.parents})
    return out


def launch(exe: str, file: Path) -> None:
    """Abre el programa con el archivo, suelto: sigue abierto aunque se cierre Agent3D."""
    flags = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP if os.name == "nt" else 0
    try:
        subprocess.Popen([exe, str(file)], cwd=file.parent, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,  # noqa: S603 - ruta detectada, sin shell
                         creationflags=flags, close_fds=True)
    except OSError as exc:
        raise A3DError("program_failed", f"No se pudo abrir {Path(exe).name}.", hint="Ábrelo a mano y arrastra el archivo.", details=str(exc)) from exc
