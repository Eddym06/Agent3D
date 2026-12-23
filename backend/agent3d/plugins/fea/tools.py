"""Gmsh y CalculiX como programas externos: localizarlos, descargarlos y comprobarlos. Nunca se importan.

La descarga son paquetes de conda-forge con versión, tamaño y sha256 fijados en `tools.lock.json`. De cada uno solo se
extraen los archivos que la lista nombra, uno a uno: nada de lo que diga el paquete puede escribir en otro sitio.
"""

from __future__ import annotations

import bz2
import hashlib
import io
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import tarfile
import threading
import time
import zipfile
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path, PurePosixPath
from typing import Any

import httpx

from ...core.errors import A3DError
from ...core.jobs import JobContext
from ...core.runtime import REPO

LOCK: dict[str, Any] = json.loads(Path(__file__).with_name("tools.lock.json").read_text("utf-8"))
ENV = {"gmsh": "AGENT3D_GMSH", "ccx": "AGENT3D_CCX"}
_busy = threading.Lock()


@dataclass(frozen=True)
class Tool:
    path: Path
    version: str
    source: str  # env, agent3d o system


def platform_key() -> str | None:
    if sys.maxsize < 2**32 or platform.machine().lower() not in ("amd64", "x86_64"):
        return None
    return {"nt": "win-64", "posix": "linux-64" if sys.platform.startswith("linux") else None}.get(os.name)


def stamp() -> str:
    """Cambia si cambia la lista de paquetes: una lista nueva no se mezcla con una instalación vieja."""
    return hashlib.sha256(json.dumps(LOCK["platforms"], sort_keys=True).encode()).hexdigest()[:8]


def folder(home: Path) -> Path:
    """`.tools/` del repositorio, que git ignora; si Agent3D se instaló como paquete, su carpeta de datos."""
    base = REPO / ".tools" if (REPO / "backend" / "pyproject.toml").is_file() else home / "herramientas"
    return base / f"resistencia-{stamp()}"


def _exe(name: str) -> str:
    return f"{name}.exe" if os.name == "nt" else name


@lru_cache(maxsize=16)
def _version(path: str, _mtime: float) -> str | None:
    """Ejecuta el programa para saber si arranca de verdad en este equipo."""
    gmsh = Path(path).stem.lower().startswith("gmsh")
    try:
        out = subprocess.run([path, "--version" if gmsh else "-v"], capture_output=True, text=True, timeout=60, stdin=subprocess.DEVNULL,  # noqa: S603
                             encoding="utf-8", errors="replace", creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
    except (OSError, subprocess.SubprocessError):
        return None
    m = re.search(r"\b(\d+\.\d+(?:\.\d+)?)", out.stdout + out.stderr)
    # Gmsh para Windows es un programa de ventana: si arranca bien pero no escribe nada, vale igual.
    return m.group(1) if m else "?" if out.returncode == 0 else None


def _known_folders() -> list[Path]:
    """Dónde suelen dejarlos otros programas en Windows: FreeCAD trae los dos."""
    if os.name != "nt":
        return []
    out = []
    for var in ("ProgramFiles", "LOCALAPPDATA"):
        if root := os.environ.get(var):
            base = Path(root) / "Programs" if var == "LOCALAPPDATA" else Path(root)
            for pattern in ("FreeCAD*/bin", "gmsh*", "CalculiX*", "CalculiX*/bin"):
                out += sorted(base.glob(pattern), reverse=True) if base.is_dir() else []
    return out


def find(home: Path, name: str) -> Tool | None:
    """El que indique la variable de entorno, el que descargó Agent3D (versión probada) o uno del sistema, en ese orden."""
    if raw := os.environ.get(ENV[name]):
        found = [(Path(raw), "env")]
    else:
        names = ["ccx", *(f"ccx_{v}" for v in ("2.24", "2.23", "2.22", "2.21"))] if name == "ccx" else ["gmsh"]
        found = [(folder(home) / "bin" / _exe(name), "agent3d")]
        found += [(Path(hit), "system") for n in names if (hit := shutil.which(n))]
        found += [(d / _exe(n), "system") for d in _known_folders() for n in names]
    for path, source in found:
        if path.is_file() and (version := _version(str(path), path.stat().st_mtime)):
            return Tool(path, version, source)
    return None


def require(home: Path) -> tuple[Tool, Tool]:
    gmsh, ccx = find(home, "gmsh"), find(home, "ccx")
    if not gmsh or not ccx:
        lost = [n for n, x in (("Gmsh", gmsh), ("CalculiX", ccx)) if not x]
        raise A3DError("fea_tools_missing", f"Falta {' y '.join(lost)} para calcular la resistencia.", status=409,
                       hint="Instálalos desde el banco Resistencia (fea.install_tools), con permiso del usuario, "
                            "o indica su ruta en AGENT3D_GMSH y AGENT3D_CCX.")
    return gmsh, ccx


def download_info() -> dict[str, Any] | None:
    key = platform_key()
    if key is None:
        return None
    p = LOCK["platforms"][key]
    every = p["zstd"] + p["packages"]
    return {"bytes": sum(x["size"] for x in every), "unpacked": p["unpacked"], "packages": len(every), "platform": key, "source": LOCK["base"],
            "gmsh": LOCK["gmsh"], "calculix": LOCK["calculix"], "licenses": {"gmsh": "GPL-2.0-or-later", "calculix": "GPL-2.0-or-later"}}


def target_of(member: str, windows: bool) -> str:
    """Sitio de un archivo del paquete. En Windows todo va junto a los .exe: así encuentran sus DLL sin tocar el PATH."""
    path = PurePosixPath(member)
    if path.is_absolute() or ".." in path.parts or "\\" in member or ":" in member:
        raise A3DError("unsafe_archive", "La lista de herramientas contiene una ruta no permitida.", details={"member": member})
    return f"bin/{path.name}" if windows else str(path)


def unpack(tar: tarfile.TarFile, package: dict[str, Any], dest: Path, *, windows: bool) -> None:
    """Escribe solo los archivos de `keep` y los enlaces de `links`; lo demás del paquete se ignora."""
    keep = set(package["keep"])
    for member in tar:
        if member.name not in keep:
            continue
        source = tar.extractfile(member) if member.isreg() else None
        if source is None:
            raise A3DError("unsafe_archive", "Un paquete no contiene lo esperado.", details={"package": package["file"], "member": member.name})
        out = dest / target_of(member.name, windows)
        out.parent.mkdir(parents=True, exist_ok=True)
        with out.open("wb") as f:
            shutil.copyfileobj(source, f, 1 << 20)
        if not windows and out.parent.name == "bin":
            out.chmod(0o755)
        keep.discard(member.name)
    if keep:
        raise A3DError("bad_archive", "A un paquete le faltan archivos.", details={"package": package["file"], "missing": sorted(keep)})
    for link, to in package.get("links", {}).items():
        out, real = dest / target_of(link, windows), dest / target_of(to, windows)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.unlink(missing_ok=True)
        out.symlink_to(os.path.relpath(real, out.parent))


def _licenses(tar: tarfile.TarFile, dest: Path) -> None:
    """Los textos de licencia acompañan a los programas."""
    for member in tar:
        if member.isreg() and member.name.startswith("info/licenses/") and member.size < 2_000_000 and (source := tar.extractfile(member)):
            name = re.sub(r"[^\w.\-]+", "_", member.name.removeprefix("info/licenses/"))[-120:].lstrip(".") or "LICENSE"
            dest.mkdir(parents=True, exist_ok=True)
            (dest / name).write_bytes(source.read())


def _fetch(client: httpx.Client, url: str, package: dict[str, Any], out: Path, job: JobContext, done: int, total: int) -> None:
    for attempt in range(3):
        digest, size = hashlib.sha256(), 0
        try:
            with client.stream("GET", url) as r, out.open("wb") as f:
                r.raise_for_status()
                for chunk in r.iter_bytes(1 << 18):
                    size += len(chunk)
                    if size > package["size"]:
                        break
                    f.write(chunk)
                    digest.update(chunk)
                    job.progress(0.9 * (done + size) / total, f"Descargando Gmsh y CalculiX: {(done + size) >> 20} de {total >> 20} MB")
        except httpx.HTTPError as exc:
            if attempt == 2:
                raise A3DError("download_failed", "No se pudieron descargar las herramientas de cálculo.",
                               hint="Comprueba la conexión y vuelve a intentarlo.", details={"file": package["file"], "error": str(exc)}) from exc
            time.sleep(1 + attempt)
            continue
        if size != package["size"] or digest.hexdigest() != package["sha256"]:
            raise A3DError("checksum", "Una descarga no coincide con la versión verificada y se ha descartado.",
                           hint="Prueba otra vez. Si se repite, instala Gmsh y CalculiX a mano.", details={"file": package["file"]})
        return


def install(home: Path, job: JobContext, key: str | None = None, dest: Path | None = None) -> Path:
    """Descarga, comprueba y prepara las herramientas. `key` y `dest` sirven para preparar aquí las de otro sistema."""
    key = key or platform_key()
    if key is None:
        raise A3DError("unsupported_os", "La descarga automática solo está preparada para Windows y Linux de 64 bits.",
                       hint="Instala Gmsh y CalculiX y define AGENT3D_GMSH y AGENT3D_CCX.")
    if not _busy.acquire(blocking=False):
        raise A3DError("already_installing", "Ya se están descargando las herramientas de cálculo.", status=409)
    target, windows = dest or folder(home), key == "win-64"
    work = target.with_name(target.name + ".tmp")
    try:
        spec = LOCK["platforms"][key]
        every = spec["zstd"] + spec["packages"]
        total, done = sum(p["size"] for p in every), 0
        shutil.rmtree(work, ignore_errors=True)
        (work / "zstd").mkdir(parents=True)
        # Para descomprimir hace falta el zstd de ESTE equipo, aunque se preparen las herramientas de otro.
        own = LOCK["platforms"][platform_key() or key]["zstd"]
        archive, plain, ready = work / "paquete", work / "paquete.tar", work / "listo"
        with httpx.Client(follow_redirects=True, timeout=60) as client:
            for p in own:
                _fetch(client, f"{LOCK['base']}/{platform_key() or key}/{p['file']}", p, archive, job, done, total)
                with tarfile.open(fileobj=io.BytesIO(bz2.decompress(archive.read_bytes()))) as tar:
                    unpack(tar, p, work / "zstd", windows=os.name == "nt")
                done += p["size"]
            zstd = work / "zstd" / "bin" / _exe("zstd")
            if os.name != "nt":
                lib = next((work / "zstd" / "lib").glob("libzstd.so.*"))
                (lib.parent / "libzstd.so.1").symlink_to(lib.name)
            for p in spec["packages"]:
                _fetch(client, f"{LOCK['base']}/{key}/{p['file']}", p, archive, job, done, total)
                done += p["size"]
                with zipfile.ZipFile(archive) as z:
                    for name in z.namelist():
                        if not name.endswith(".tar.zst") or not name.startswith(("pkg-", "info-")):
                            continue
                        packed = work / "contenido.zst"
                        with z.open(name) as src, packed.open("wb") as f:
                            shutil.copyfileobj(src, f, 1 << 20)
                        code, log = job.run_process([str(zstd), "-d", "-f", "-q", str(packed), "-o", str(plain)], cwd=work, timeout=300)
                        if code:
                            raise A3DError("unpack_failed", "No se pudo descomprimir una herramienta.", details={"file": p["file"], "log": log[-500:]})
                        with tarfile.open(plain) as tar:
                            if name.startswith("pkg-"):
                                unpack(tar, p, ready, windows=windows)
                            else:
                                _licenses(tar, ready / "licencias" / p["file"].rsplit(".", 1)[0])
        (ready / "ORIGEN.txt").write_text(
            f"Gmsh {LOCK['gmsh']} y CalculiX {LOCK['calculix']}, con las bibliotecas que necesitan, de {LOCK['base']}/{key}.\n"
            "Agent3D los ejecuta como programas aparte. El código fuente de cada paquete está en https://conda-forge.org.\n\n"
            + "\n".join(f"{p['file']}  {p['license']}  sha256 {p['sha256']}" for p in spec["packages"]) + "\n", "utf-8")
        job.progress(0.95, "Comprobando que arrancan")
        shutil.rmtree(target, ignore_errors=True)
        for attempt in range(5):  # En Windows el antivirus puede retener un archivo recién escrito.
            try:
                ready.replace(target)
                break
            except PermissionError:
                if attempt == 4:
                    raise
                time.sleep(1)
    except OSError as exc:
        raise A3DError("install_failed", "No se pudieron guardar las herramientas de cálculo.", hint="Comprueba el espacio libre y los permisos de la carpeta.",
                       details=str(exc)) from exc
    finally:
        shutil.rmtree(work, ignore_errors=True)
        _busy.release()
    if dest is None:
        require(home)
    return target
