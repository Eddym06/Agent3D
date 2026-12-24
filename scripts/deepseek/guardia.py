"""Ejecuta un script o un módulo con límites. Evita accidentes del código que escribe el modelo.

No es una jaula: el código nativo no pasa por aquí. Por eso, además, se trabaja en una copia del repositorio.
Uso: python guardia.py <carpeta permitida> -m modulo args… | -c código
"""
import os
import re
import runpy
import sys
import tempfile
from pathlib import Path

ROOT = Path(sys.argv[1]).resolve()
HOME = Path.home().resolve()
WRITABLE = [ROOT, Path(tempfile.gettempdir()).resolve()]
PRIVATE = re.compile(r"[\\/](\.agent3d-agente|\.ssh|\.aws|\.azure|\.gnupg|\.claude[^\\/]*|\.config|\.docker|\.netrc|\.git-credentials|\.npmrc|\.env[^\\/]*)([\\/]|$)|[\\/](Chrome|Edge|Firefox|Credentials|Protect|Vault)[\\/]", re.IGNORECASE)
# Módulos del propio Python y del entorno: se leen aunque estén dentro de la carpeta del usuario
LIBRARIES = [Path(p).resolve() for p in {sys.prefix, sys.base_prefix}]


def _path(value):
    if isinstance(value, bytes):
        value = os.fsdecode(value)
    if not isinstance(value, (str, os.PathLike)):
        return None
    text = os.path.abspath(os.fspath(value))
    return None if text.lower().endswith("nul") or text.startswith("\\\\.\\") else Path(os.path.realpath(text))


def _inside(path, folders):
    return any(path == f or f in path.parents for f in folders)


def _write(path):
    if path and not _inside(path, WRITABLE):
        raise PermissionError(f"guardia: no se escribe ni se borra fuera de la copia de trabajo: {path.name}")
    if path and _inside(path, [ROOT / ".git"]):
        raise PermissionError("guardia: .git no se toca")


def _read(path):
    if path and _inside(path, [HOME]) and not _inside(path, WRITABLE + LIBRARIES) and PRIVATE.search(str(path)):
        raise PermissionError("guardia: carpeta privada")


def hook(event, args):
    if event == "open":
        path, mode, flags = _path(args[0]), args[1] or "", args[2] or 0
        writing = any(c in mode for c in "wax+") if isinstance(mode, str) and mode else bool(flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT))
        (_write if writing else _read)(path)
    elif event in ("os.remove", "os.rmdir", "os.mkdir", "os.truncate", "shutil.rmtree"):
        _write(_path(args[0]))
    elif event in ("os.rename", "os.link", "os.symlink", "shutil.move", "shutil.copyfile"):
        _write(_path(args[1]))
        if event in ("os.rename", "shutil.move"):
            _write(_path(args[0]))
    elif event in ("os.listdir", "os.scandir"):
        _read(_path(args[0]))
    elif event in ("subprocess.Popen", "os.system", "os.exec", "os.spawn", "os.posix_spawn", "os.startfile", "_winapi.CreateProcess", "os.kill"):
        raise PermissionError("guardia: no se lanzan ni se paran otros programas")
    elif event == "socket.connect":
        address = args[1]
        # asyncio abre en Windows un enchufe consigo mismo, siempre en un puerto alto. Los servidores del usuario quedan fuera.
        if not (isinstance(address, tuple) and address[0] in ("127.0.0.1", "::1") and address[1] >= 49152):
            raise PermissionError("guardia: sin red")
    elif event in ("socket.getaddrinfo", "urllib.Request") and args[0] not in (None, "", "localhost", "127.0.0.1", "::1", b"localhost", b"127.0.0.1"):
        raise PermissionError("guardia: sin red")
    elif event == "winreg.OpenKey" and "environment" in str(args[1]).lower():
        raise PermissionError("guardia: el registro del usuario no se lee")
    elif event in ("winreg.SetValue", "winreg.DeleteKey", "winreg.DeleteValue", "winreg.CreateKey"):
        raise PermissionError("guardia: el registro no se cambia")


def main():
    kind, what, rest = sys.argv[2], sys.argv[3], sys.argv[4:]
    sys.path[0] = os.getcwd()  # como `python -m`: el código de la copia, no el instalado
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    sys.argv = [what if kind == "-m" else "-c", *rest]
    sys.addaudithook(hook)
    if kind == "-m":
        runpy.run_module(what, run_name="__main__", alter_sys=True)
    else:
        exec(compile(what, "<prueba>", "exec"), {"__name__": "__main__"})  # noqa: S102 — es su función: ejecutar la prueba que pide el modelo


if __name__ == "__main__":
    main()
