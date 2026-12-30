"""Avisos del servidor en inglés. El servidor habla en español; la web los traduce al enseñarlos con frontend/src/core/avisos.en.json.

    python scripts/avisos.py faltan       dice qué textos del servidor no tienen traducción
    python scripts/avisos.py pide CARPETA escribe lo que falta en tandas para traducir
    python scripts/avisos.py junta CARPETA comprueba las tandas traducidas y las añade

Cada hueco de un texto se escribe {0}, {1}…, y la traducción debe llevar los mismos."""

from __future__ import annotations

import ast
import json
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
ROOT = REPO / "backend/agent3d"
TABLE = REPO / "frontend/src/core/avisos.en.json"
# Lo que solo lee la IA o quien usa la consola, y los ejemplos
SKIP = {"core/shelf.py", "plugins/forge/helping.py", "plugins/forge/registry.py", "plugins/agent/toolset.py", "plugins/agent/mcp_server.py", "cli.py", "skill_docs.py", "plugins/scenes/examples.py", "contracts.py"}
SILENT = {"Field", "field", "add_argument", "ArgumentParser", "print", "compile", "exception", "warning", "info", "debug", "RuntimeError", "TypeError", "Op", "Arg"}
GAP = re.compile(r"\{(\d+)\}")


def template(node: ast.AST) -> list[str | None] | None:
    """Trozos de un texto; None es un hueco."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return [node.value]
    if isinstance(node, ast.JoinedStr):
        return [v.value if isinstance(v, ast.Constant) else None for v in node.values]
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        left, right = template(node.left), template(node.right)
        return None if left is None and right is None else (left or [None]) + (right or [None])
    return None


def written(parts: list[str | None]) -> str:
    out, n = "", 0
    for p in parts:
        if p is None:
            if not re.search(r"\{\d+\}$", out):
                out, n = f"{out}{{{n}}}", n + 1
        else:
            out += p
    return out


def readable(text: str) -> bool:
    bare = GAP.sub(" ", text)
    verb = GAP.search(text) and re.match(r"[A-ZÁÉÍÓÚ][a-záéíóúñ]{3,} ", text)  # «Fresar {0}»
    if "\n" in text.strip() or len(bare.split()) < 2 and not verb or not re.search(r"[a-záéíóúñ]{3}", bare):
        return False
    # Órdenes de ForgeDown, rutas, código y nombres con símbolos no son avisos
    return not re.search(r"^\s*\w+ = |^[\w./:-]+$|\bat \[|</|\(\);|^Mesh\.|^\*|\\[dbw]|\(\?|max-age", text)


def texts() -> dict[str, str]:
    found: dict[str, str] = {}
    for path in sorted(ROOT.rglob("*.py")):
        name = path.relative_to(ROOT).as_posix()
        if name in SKIP:
            continue
        tree = ast.parse(path.read_text("utf-8"))
        parent, silent = {}, set()
        for node in ast.walk(tree):
            for child in ast.iter_child_nodes(node):
                parent[child] = node
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Module)) and node.body and isinstance(node.body[0], ast.Expr):
                silent.add(node.body[0].value)
            if isinstance(node, ast.Call):
                called = node.func.attr if isinstance(node.func, ast.Attribute) else getattr(node.func, "id", "")
                if called in SILENT:
                    silent.update(ast.walk(node))
                elif called == "command":  # Solo su título, que sale en la actividad y en «Deshacer»
                    silent.update(x for k in node.keywords for x in ast.walk(k))
        for node in ast.walk(tree):
            if node in silent or not isinstance(node, (ast.Constant, ast.JoinedStr, ast.BinOp)):
                continue
            up = parent.get(node)
            if isinstance(up, ast.JoinedStr) or isinstance(up, ast.BinOp) and isinstance(up.op, ast.Add) and template(up):
                continue  # Es un trozo de otro texto
            parts = template(node)
            title = isinstance(up, ast.Call) and getattr(up.func, "id", "") == "command" and len(up.args) > 1 and up.args[1] is node
            if parts and (readable(text := written(parts).strip()) or title):
                found.setdefault(text, name)
    return found


def wrong(source: str, target: object) -> str:
    if not isinstance(target, str) or not target.strip():
        return "vacía"
    if sorted(set(GAP.findall(source))) != sorted(set(GAP.findall(target))):
        return "huecos distintos"
    if re.search(r"[¿¡ñ]|[áéíóú]", target) and not re.search(r"[ñáéíóú]", re.sub(r"\w*[A-Z]\w*", "", source)):
        return "queda español"
    return ""


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    action = sys.argv[1] if len(sys.argv) > 1 else "faltan"
    table = json.loads(TABLE.read_text("utf-8")) if TABLE.is_file() else {}
    now = texts()
    missing = {k: v for k, v in now.items() if k not in table}
    if action == "faltan":
        for text, name in missing.items():
            print(f"{name}: {text}")
        print(f"{len(now)} textos, {len(missing)} sin traducir, {sum(k not in now for k in table)} que ya no se usan")
        return bool(missing)
    folder = Path(sys.argv[2])
    if action == "pide":
        folder.mkdir(parents=True, exist_ok=True)
        rows = list(missing)
        for i in range(0, len(rows), 20):
            (folder / f"{i // 20:03d}.es.json").write_text(json.dumps(rows[i:i + 20], ensure_ascii=False, indent=1), "utf-8")
        print(f"{len(rows)} textos en {-(-len(rows) // 20)} tandas")
        return 0
    bad = 0
    for source in sorted(folder.glob("*.es.json")):
        done = source.with_name(source.name.replace(".es.", ".en."))
        if not done.is_file():
            print(f"Falta {done.name}")
            continue
        answers = json.loads(done.read_text("utf-8"))
        for i, text in enumerate(json.loads(source.read_text("utf-8"))):
            why = wrong(text, answers.get(str(i)))
            if why:
                bad += 1
                print(f"{done.name} {i} {why}: {text} -> {answers.get(str(i))}")
            else:
                table[text] = answers[str(i)].strip()
    table = {k: table[k] for k in sorted(table) if k in now}
    TABLE.write_text(json.dumps(table, ensure_ascii=False, indent=0) + "\n", "utf-8", newline="\n")
    print(f"{len(table)} traducidos, {bad} rechazados")
    return bool(bad)


if __name__ == "__main__":
    raise SystemExit(main())
