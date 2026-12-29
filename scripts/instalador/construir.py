"""Construye el instalador de Windows: un solo .exe con Python, Node, los paquetes y la web compilada.

    backend/.venv/Scripts/python scripts/instalador/construir.py [--salida CARPETA] [--rapido]

No descarga nada: usa lo que ya hace falta para desarrollar (uv, pnpm, Node, este Python y sus paquetes) y el compilador de C# que trae Windows. No firma ni publica
nada, y se niega si un paquete trae licencia GPL. `--rapido` casi no comprime: para probar cambios del propio instalador."""

from __future__ import annotations

import argparse
import email
import os
import re
import shutil
import struct
import subprocess
import sys
import sysconfig
import time
import zipfile
from importlib import metadata
from pathlib import Path

from PIL import Image, ImageDraw

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
CSC = Path(os.environ["SystemRoot"]) / "Microsoft.NET/Framework64/v4.0.30319/csc.exe"
MARK = "agent3d-instalado.txt"
# De Python: las pruebas, Tk, la documentación y lo de compilar extensiones
SKIP_PYTHON = {"site-packages", "test", "idlelib", "tkinter", "turtledemo", "ensurepip", "__pycache__", "lib2to3"}
SKIP_DLLS = re.compile(r"^(_tkinter|tcl|tk|_test|_ctypes_test|xxlimited)", re.I)
# De los paquetes: lo que nadie llama. También se quitan 86 MB de materiales de otros sitios que build123d ofrece y aquí no se usan
DROP = ("mujoco_studio", "mujoco_studio_wasm", "Cython", "cython.py", "pyximport", "pythonwin", "bin", "share", "adodbapi", "isapi")
DROP_FILES = {".pyc", ".pyi", ".chm", ".pdb", ".lib", ".c", ".cpp", ".pxd", ".pyx"}
# Bibliotecas de Microsoft que piden mujoco, coacd, fcl y lib3mf y que un Windows recién puesto no trae
MSVC = ("msvcp140.dll", "msvcp140_1.dll", "msvcp140_2.dll", "msvcp140_atomic_wait.dll", "vcomp140.dll", "vcruntime140.dll", "vcruntime140_1.dll")
GPL = re.compile(r"(?<!L)(?<!Lesser )\bA?GPL|(?<!Lesser )General Public License", re.I)


def run(*args: object, cwd: Path = REPO, env: dict[str, str] | None = None) -> str:
    done = subprocess.run([str(a) for a in args], cwd=cwd, env={**os.environ, **(env or {})}, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if done.returncode:
        raise SystemExit(f"Falló {args[0]} {args[1] if len(args) > 1 else ''}:\n{(done.stdout + done.stderr)[-3000:]}")
    return done.stdout


def tool(name: str) -> str:
    return shutil.which(name) or sys.exit(f"Falta {name}: mira «Desarrollar» en README.md")


def web() -> None:
    sys.path.insert(0, str(REPO / "backend"))
    from agent3d.cli import web_warning

    if web_warning(REPO / "frontend"):
        run(tool("pnpm"), "build", cwd=REPO / "frontend")


def redist() -> dict[str, Path]:
    """Las que reparte Visual Studio, la versión más nueva; si no está, las que ya usa este Windows."""
    found = {n: Path(os.environ["SystemRoot"]) / "System32" / n for n in MSVC}
    for root in sorted(Path(os.environ["ProgramFiles(x86)"]).parent.glob("Program Files*/Microsoft Visual Studio/*/*/VC/Redist/MSVC/14.*/x64"), key=lambda p: [int(x) for x in p.parent.name.split(".")]):
        found |= {p.name.lower(): p for p in root.glob("Microsoft.VC*.*/*.dll")}
    if missing := [n for n in MSVC if not found[n].is_file()]:
        raise SystemExit(f"Falta {missing[0]}: instala «Microsoft Visual C++ Redistributable» x64")
    return found


def python(out: Path) -> None:
    base = Path(sys.base_prefix)
    out.mkdir(parents=True)
    for name in ("python.exe", "python3.dll", f"python{sys.version_info[0]}{sys.version_info[1]}.dll", "LICENSE.txt"):
        shutil.copy2(base / name, out / name)
    shared = redist()
    for name in MSVC:
        shutil.copy2(shared[name], out / name)  # Junto a python.exe, que es donde Windows mira primero
    shutil.copytree(base / "DLLs", out / "DLLs", ignore=lambda _, names: [n for n in names if SKIP_DLLS.match(n)])
    shutil.copytree(base / "Lib", out / "Lib", ignore=lambda _, names: SKIP_PYTHON & set(names))
    site = out / "Lib/site-packages"
    copied = Path(sysconfig.get_path("purelib"))
    for need in re.findall(r"^([\w.-]+)==(\S+)(?: ; (.+?))?(?: \\\\)?$", run(tool("uv"), "export", "--frozen", "--no-dev", "--no-emit-project", "--no-hashes", cwd=REPO / "backend"), re.M):
        name, version, only = need
        try:
            found = metadata.distribution(name)
        except metadata.PackageNotFoundError:
            if only:  # Solo hace falta en otro sistema
                continue
            raise SystemExit(f"Falta {name}: ejecuta «uv sync» en backend") from None
        if found.version != version:
            raise SystemExit(f"{name} está en la versión {found.version} y uv.lock pide la {version}: ejecuta «uv sync» en backend")
        for file in found.files or []:
            source = copied / file
            if file.parts[0] != ".." and file.suffix not in DROP_FILES and source.is_file() and file.parts[0] not in DROP and "tests" not in file.parts[:-1]:
                target = site / file
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(source, target)
    shutil.rmtree(site / "threejs_materials/pbr_properties")
    # La segunda línea aparta los paquetes que tenga el Python de la persona: si no, se mezclan cuando lo arranca una IA sin -I
    own = "import sys, site; sys.path[:] = [p for p in sys.path if not p.lower().startswith(site.getusersitepackages().lower())]"
    (site / "agent3d.pth").write_text(f"../../../app/backend\n{own}\n", "utf-8")


def app(out: Path) -> None:
    """Solo lo que git conoce, para no colar archivos sueltos."""
    for name in filter(None, run("git", "ls-files", "-z", "backend/agent3d", "examples", "skill", "docs/LICENSES.md", "frontend/package.json", "LICENSE", "NOTICE.md").split("\0")):
        target = out / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(REPO / name, target)
    shutil.copytree(REPO / "frontend/dist", out / "frontend/dist")
    shutil.copytree((REPO / "frontend/node_modules/avr8js").resolve(), out / "frontend/node_modules/avr8js", ignore=shutil.ignore_patterns("*.map", "*.d.ts", "node_modules"))


def licenses(tree: Path) -> int:
    """Junta los textos de licencia y se para si algo es GPL: Gmsh, CalculiX, OrcaSlicer y los compiladores se descargan aparte."""
    out, rows = tree / "licencias", []
    for info in sorted((tree / "python/Lib/site-packages").glob("*.dist-info")):
        meta = email.message_from_string((info / "METADATA").read_text("utf-8", "replace"))
        said = [meta.get("License-Expression") or "", (meta.get("License") or "").split("\n")[0], *(c for c in meta.get_all("Classifier") or [] if c.startswith("License"))]
        texts = [p for p in info.rglob("*") if p.is_file() and re.match(r"(licen[sc]e|copying|notice|copyright|authors)", p.name, re.I)]
        if any(GPL.search(s) for s in said):
            raise SystemExit(f"{meta['Name']} declara licencia GPL y no se puede incluir: {said}")
        for text in texts:
            target = out / info.name.removesuffix(".dist-info") / text.name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(text, target)
        rows.append(f"{meta['Name']} {meta['Version']}: {next((s for s in said if s), 'sin declarar en el paquete')}{'' if texts else ' (el paquete no trae el texto)'}")
    avr = tree / "app/frontend/node_modules/avr8js"
    for text in avr.glob("LICENSE*"):
        (out / "avr8js").mkdir(parents=True, exist_ok=True)
        shutil.copy2(text, out / "avr8js" / text.name)
    shutil.copy2(tree / "app/LICENSE", out / "Agent3D.txt")
    shutil.copy2(tree / "app/NOTICE.md", out / "Agent3D-creditos.md")
    shutil.copy2(tree / "python/LICENSE.txt", out / "Python.txt")
    shutil.copy2(HERE / "licencia-node.txt", out / "Node.txt")
    (out / "LEEME.txt").write_text(
        "Agent3D by Eddy Manuel: AGPL-3.0, en Agent3D.txt y Agent3D-creditos.md. Código: https://github.com/Eddym06/Agent3D\n\nLo que va dentro de Agent3D y su licencia, según declara cada paquete.\nLas de la web y los modelos 3D están en app/docs/LICENSES.md.\n"
        "Gmsh, CalculiX, OrcaSlicer y los compiladores de Arduino no van aquí: se descargan aparte, si los pides.\n\n" + "\n".join(rows) + "\n", "utf-8-sig")
    return len(rows)


def icon(out: Path) -> None:
    """El logo de frontend/public/icon.svg, dibujado en grande y reducido."""
    svg, side = (REPO / "frontend/public/icon.svg").read_text("utf-8"), 1024
    x0, y0, width, _ = map(float, re.search(r'viewBox="([^"]+)"', svg)[1].split())
    image = Image.new("RGBA", (side, side))
    draw = ImageDraw.Draw(image)
    for points, fill in re.findall(r'<polygon points="([^"]+)" fill="([^"]+)"', svg):
        corners = [tuple(map(float, p.split(","))) for p in points.split()]
        draw.polygon([((x - x0) * side / width, (y - y0) * side / width) for x, y in corners], fill)
    image = image.resize((256, 256), Image.LANCZOS)
    image.save(out.with_suffix(".png"))  # El de dentro de las ventanas
    image.save(out, sizes=[(s, s) for s in (16, 20, 24, 32, 48, 64, 256)])


def program(work: Path, version: str) -> Path:
    source, manifest, art, exe = work / "Agent3D.cs", work / "Agent3D.manifest", work / "Agent3D.ico", work / "Agent3D.exe"
    source.write_text((HERE / "Agent3D.cs").read_text("utf-8").replace("@VERSION@", version), "utf-8-sig")
    # Sin este manifiesto, Windows pide permisos de administrador a cualquier programa cuyo nombre parezca un instalador
    manifest.write_text('<?xml version="1.0" encoding="utf-8"?><assembly xmlns="urn:schemas-microsoft-com:asm.v1" manifestVersion="1.0"><trustInfo xmlns="urn:schemas-microsoft-com:asm.v3">'
                        '<security><requestedPrivileges><requestedExecutionLevel level="asInvoker" uiAccess="false"/></requestedPrivileges></security></trustInfo></assembly>', "utf-8")
    icon(art)
    run(CSC, "/nologo", "/target:winexe", "/platform:x64", "/optimize", f"/out:{exe}", f"/win32icon:{art}", f"/resource:{art.with_suffix('.png')},logo.png", f"/win32manifest:{manifest}",
        "/r:System.IO.Compression.dll", "/r:System.Windows.Forms.dll", "/r:System.Drawing.dll", source)
    return exe


def pack(tree: Path, exe: Path, target: Path, level: int) -> None:
    raw = target.with_suffix(".zip")
    with zipfile.ZipFile(raw, "w", zipfile.ZIP_DEFLATED, compresslevel=level) as z:
        for path in sorted(p for p in tree.rglob("*") if p.is_file()):
            name = path.relative_to(tree).as_posix()
            if len(name) > 170:
                raise SystemExit(f"Ruta demasiado larga para Windows: {name}")
            z.write(path, name)
    with target.open("wb") as out:
        out.write(exe.read_bytes())
        with raw.open("rb") as body:
            shutil.copyfileobj(body, out, 1 << 20)
        out.write(struct.pack("<q", raw.stat().st_size) + b"AGENT3D1")
    raw.unlink()


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)
    ask = argparse.ArgumentParser(description="Construye el instalador de Windows")
    ask.add_argument("--salida", type=Path, default=REPO / "dist")
    ask.add_argument("--rapido", action="store_true", help="Casi sin comprimir")
    args = ask.parse_args()
    if os.name != "nt" or not CSC.is_file():
        raise SystemExit("El instalador se construye en Windows de 64 bits, con .NET Framework 4.")
    began = time.monotonic()
    version = re.search(r'version = "([\d.]+)"', (REPO / "backend/pyproject.toml").read_text("utf-8"))[1]
    out = args.salida.resolve()
    work = out / "obra"
    shutil.rmtree(work, ignore_errors=True)
    tree = work / "Agent3D"
    tree.mkdir(parents=True)

    def say(text: str) -> None:
        print(f"[{time.monotonic() - began:4.0f} s] {text}")

    say("La web")
    web()
    say("Python y sus paquetes")
    python(tree / "python")
    say("Agent3D y Node")
    app(tree / "app")
    (tree / "node").mkdir()
    shutil.copy2(tool("node"), tree / "node/node.exe")
    say(f"Licencias de {licenses(tree)} paquetes")
    say("Compilando")
    # Con la huella sin comprobar: así vale aunque el zip redondee las fechas, y el primer arranque no tiene que compilar nada
    run(tree / "python/python.exe", "-I", "-m", "compileall", "-q", "-j", "4", "--invalidation-mode", "unchecked-hash", tree / "python/Lib", tree / "app/backend")
    exe = program(work, version)
    shutil.copy2(exe, tree / "Agent3D.exe")
    commit = run("git", "rev-parse", "--short", "HEAD").strip()
    (tree / MARK).write_text(f"Agent3D {version} ({commit})\nEsta carpeta la crea y la borra el instalador. Tus proyectos no están aquí.\n", "utf-8-sig")
    size = sum(p.stat().st_size for p in tree.rglob("*") if p.is_file())
    say(f"Empaquetando {size >> 20} MB")
    target = out / f"Agent3D-Instalar-{version}.exe"
    pack(tree, exe, target, 1 if args.rapido else 9)
    shutil.rmtree(work)
    say(f"{target}: {target.stat().st_size / 1e6:.0f} MB, {size / 1e6:.0f} MB instalado")


if __name__ == "__main__":
    main()
