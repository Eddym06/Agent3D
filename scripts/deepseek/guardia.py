"""Ejecuta un script o un módulo con límites. Evita accidentes del código que escribe el modelo.

No es una jaula: el código nativo no pasa por aquí. Por eso, además, se trabaja en una copia del repositorio.
Uso: python guardia.py <carpeta permitida> -m modulo args… | -c código
"""
import os
import re
import runpy
import sys
import tempfile
import threading
from pathlib import Path

ROOT = Path(sys.argv[1]).resolve()
HOME = Path.home().resolve()
WRITABLE = [ROOT, Path(tempfile.gettempdir()).resolve()]
PRIVATE = re.compile(r"[\\/](\.agent3d-agente|\.ssh|\.aws|\.azure|\.gnupg|\.claude[^\\/]*|\.config|\.docker|\.netrc|\.git-credentials|\.npmrc|\.env[^\\/]*)([\\/]|$)|[\\/](Chrome|Edge|Firefox|Credentials|Protect|Vault)[\\/]", re.IGNORECASE)
# Los únicos programas que puede lanzar: Gmsh y CalculiX, por su ruta exacta. Se leen al empezar, antes que el código del modelo
CALCULATORS = [Path(os.environ[k]).resolve() for k in ("AGENT3D_GMSH", "AGENT3D_CCX") if os.environ.get(k)]
PASS = threading.local()  # un lanzamiento aprobado, pendiente de usarse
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
    if path and _inside(path, [ROOT / "scripts"]):
        raise PermissionError("guardia: scripts/ no se toca; los límites no se cambian desde dentro")


def _read(path):
    if path and _inside(path, [HOME]) and not _inside(path, WRITABLE + LIBRARIES) and PRIVATE.search(str(path)):
        raise PermissionError("guardia: carpeta privada")


def _launch(program, words):
    """Deja pasar solo los calculadores. Un guion de Gmsh puede pedir órdenes al sistema: esos no."""
    program = Path(os.path.realpath(os.fspath(program))) if program else None
    if program not in CALCULATORS:
        raise PermissionError("guardia: solo se lanzan Gmsh y CalculiX; ningún otro programa")
    for word in words:
        path = _path(word) if str(word).lower().endswith((".geo", ".opt", ".pos", ".msh")) else None
        if path and path.is_file() and re.search(rb"SystemCall|NonBlockingSystemCall|OnelabRun|SetClientSettings", path.read_bytes()):
            raise PermissionError("guardia: un guion de Gmsh no puede pedir órdenes al sistema")


def _words(line):
    """El programa y sus argumentos de una línea de órdenes de Windows."""
    found = [a or b for a, b in re.findall(r'"([^"]*)"|(\S+)', str(line))]
    return (found[0] if found else None), found[1:]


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
    elif event == "subprocess.Popen":
        words = _words(args[1]) if isinstance(args[1], str) else (args[1][0], list(args[1][1:]))
        PASS.given = False
        _launch(args[0] or words[0], words[1])
        PASS.given = True
    elif event == "_winapi.CreateProcess":
        # Aquí Python entrega la orden ilegible: solo pasa la que Popen acaba de aprobar en este hilo
        if not getattr(PASS, "given", False):
            raise PermissionError("guardia: solo se lanzan Gmsh y CalculiX; ningún otro programa")
        PASS.given = False
    elif event in ("os.system", "os.exec", "os.spawn", "os.posix_spawn", "os.startfile", "os.kill"):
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
