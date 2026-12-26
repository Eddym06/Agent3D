"""Compara la biblioteca de componentes de Agent3D con la del repositorio kicad-ai-components y copia lo que toque.

    backend/.venv/Scripts/python scripts/sincronizar.py [--con RUTA] [--traer] [--mandar CARPETA --autor NOMBRE] [--publicar --autor USUARIO] [--json]

`--publicar` baja su última versión a una carpeta temporal, pone lo nuestro en una rama y abre un pull request. Queda público.
Sin opciones solo cuenta el plan. Sale con 1 si hay choques. Salvo al publicar, solo toca archivos: ni git ni red.
Nada del otro repositorio se ejecuta. Lo que se trae se revisa antes como `scripts/componente.py`."""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))
from agent3d.core.errors import A3DError  # noqa: E402
from agent3d.plugins.electronics import sync  # noqa: E402


def _counts(report: dict) -> str:
    c = report["counts"]
    return f"{c['equal']} iguales, {c['bring']} por traer, {c['send']} por mandar, {c['clash']} choques, {c['waiting']} en espera"


def _text(report: dict) -> str:
    lines = [f"Con {report['theirs']}"]
    for tipo, info in report["pieces"].items():
        if info["status"] == "equal":
            continue
        files = f" ({', '.join(info['files'])})" if info["files"] else ""
        lines.append(f"  {info['status']:8} {tipo}: {info['reason']}{files}")
    lines.append(_counts(report))
    return "\n".join(lines)


def _action_text(result: dict, verb: str) -> str:
    done = "traídas" if verb == "traer" else "mandadas"
    key = "brought" if verb == "traer" else "sent"
    lines = [f"{done.capitalize()}: {', '.join(result[key]) or 'ninguna'}"]
    if result["already"]:
        lines.append(f"ya estaban iguales: {', '.join(result['already'])}")
    for name, why in result["rejected"].items():
        lines.append(f"rechazada {name}: {why}")
    for name, warnings in result["warnings"].items():
        for warning in warnings:
            lines.append(f"aviso {name}: {warning}")
    return "\n".join(lines)


def _git(*args: str, where: Path | None = None) -> str:
    done = subprocess.run(["git", *args], cwd=where, capture_output=True, text=True, encoding="utf-8")
    if done.returncode:
        raise A3DError("sync_git", f"git {args[0]} falló: {done.stderr.strip()[-400:]}", status=422, hint="Mira la conexión y tu acceso a su repositorio.")
    return done.stdout.strip()


def publish(theirs: Path, author: str) -> int:
    """Una propuesta, nunca un cambio en su `main`. La rama se llama por su contenido: lo mismo no se manda dos veces."""
    url = _git("remote", "get-url", "origin", where=theirs)
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as home:
        copy = Path(home) / "copia"
        _git("clone", "-q", "--depth", "1", "--branch", "main", url, str(copy))
        result = sync.send(ROOT, copy, None, author, remember=False)
        print(_action_text(result, "mandar"))
        if not result["sent"]:
            return 1 if result["rejected"] else 0
        _git("add", "-A", "componentes", where=copy)
        branch = f"agent3d-{hashlib.sha256(_git('diff', '--cached', '--raw', '--no-abbrev', where=copy).encode()).hexdigest()[:10]}"
        if _git("ls-remote", "--heads", "origin", branch, where=copy):
            print(f"Esto ya está propuesto en la rama {branch}: falta que lo acepten.")
            return 0
        title = f"Componentes de Agent3D: {len(result['sent'])}"
        _git("switch", "-q", "-c", branch, where=copy)
        _git("-c", f"user.name={author}", "-c", f"user.email={author}@users.noreply.github.com", "commit", "-q", "-m", title, where=copy)
        _git("push", "-q", "origin", branch, where=copy)
        print(f"Rama subida: {branch}")
        if "github.com" in url:
            body = "Piezas nuevas o mejoradas en Agent3D:\n" + "\n".join(f"- `{name}`" for name in result["sent"])
            done = subprocess.run(["gh", "pr", "create", "--base", "main", "--head", branch, "--title", title, "--body", body], cwd=copy, capture_output=True, text=True, encoding="utf-8")
            print(done.stdout.strip() or f"No se pudo abrir el pull request: {done.stderr.strip()[-300:]}")
            return done.returncode
    return 0


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    ask = argparse.ArgumentParser(description="Mantiene iguales las dos bibliotecas de componentes electrónicos")
    ask.add_argument("--con", type=Path, metavar="RUTA", help="Carpeta del repositorio kicad-ai-components")
    ask.add_argument("--traer", action="store_true", help="Trae aquí las piezas que cambiaron solo allí")
    ask.add_argument("--mandar", type=Path, metavar="CARPETA", help="Manda allí las piezas que cambiaron solo aquí")
    ask.add_argument("--autor", metavar="NOMBRE", help="Autor que se pone en lo que se manda")
    ask.add_argument("--publicar", action="store_true", help="Abre un pull request con lo nuestro; --autor es tu usuario de GitHub")
    ask.add_argument("--json", action="store_true", help="Resultado en JSON")
    args = ask.parse_args()
    if args.mandar is not None and not args.autor:
        ask.error("--mandar necesita --autor NOMBRE")
    if args.publicar and (not args.autor or args.mandar is not None):
        ask.error("--publicar necesita --autor USUARIO y va sin --mandar")
    if args.autor and args.mandar is None and not args.publicar:
        ask.error("--autor solo vale con --mandar CARPETA o --publicar")
    if args.con is not None and args.mandar is not None and args.con.resolve() != args.mandar.resolve():
        ask.error("--con y --mandar tienen que ser la misma carpeta")
    theirs = args.mandar or args.con or sync.find(ROOT)
    if theirs is None:
        print("No encuentro kicad-ai-components. Indícalo con --con o en AGENT3D_KICAD_COMPONENTS.", file=sys.stderr)
        return 2
    try:
        if args.publicar:
            return publish(theirs, args.autor)
        output: dict = {}
        pieces: list[str] = []
        if args.traer:
            result = sync.bring(ROOT, theirs, None)
            output["traer"] = result
            pieces.append(_action_text(result, "traer"))
        if args.mandar is not None:
            result = sync.send(ROOT, theirs, None, args.autor)
            output["mandar"] = result
            pieces.append(_action_text(result, "mandar"))
        report = sync.plan(ROOT, theirs)
        output["plan"] = report
    except A3DError as exc:
        print(exc.message, file=sys.stderr)
        if exc.hint:
            print(exc.hint, file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(report if not pieces else output, ensure_ascii=False, indent=1))
    else:
        if pieces:
            print("\n".join(pieces))
        print(_text(report))
    rejected = any(output[k]["rejected"] for k in ("traer", "mandar") if k in output)
    return 1 if report["counts"]["clash"] or rejected else 0


if __name__ == "__main__":
    raise SystemExit(main())
