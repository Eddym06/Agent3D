"""La biblioteca de robótica: subconjuntos de ForgeDown listos para usar por su nombre.

Cada archivo de `biblioteca/` es un diseño ForgeDown normal cuyo `assembly` es el componente. `use copia = biblioteca.nombre …`
lo copia dentro de un conjunto. Las entradas se leen de `.forge`, no de Python: así cualquiera las lee, las copia y las cambia.
"""

from __future__ import annotations

import copy
import unicodedata
from dataclasses import dataclass
from pathlib import Path

from ...core.errors import A3DError
from . import syntax as s
from .evaluate import close

ROOT = Path(__file__).with_name("biblioteca")
BOUGHT = Path(__file__).parent.parent / "electronics" / "library"  # Componentes comprados: la forma de cada uno, junto a su electrónica
META_KEYS = ("título", "imprime", "tornillos", "montaje", "caras", "nota")
_CACHE: dict[tuple[str, int], LibraryEntry] = {}


@dataclass
class LibraryEntry:
    name: str
    title: str
    path: Path
    source: str
    block: s.Block
    meta: dict[str, str]


def _meta(source: str) -> dict[str, str]:
    """Las líneas `// @clave: valor` del encabezado del archivo."""
    out: dict[str, str] = {}
    for line in source.splitlines():
        text = line.strip()
        if not text:
            continue
        if text.startswith("forgedown "):
            continue
        if not text.startswith("//"):
            break
        body = text[2:].strip()
        if body.startswith("@"):
            key, _, value = body[1:].partition(":")
            out[key.strip().lower()] = value.strip()
    return out


def _load_file(path: Path) -> LibraryEntry:
    stat = path.stat()
    cached = _CACHE.get((str(path), stat.st_mtime_ns))
    if cached is not None:
        return cached
    source = path.read_text(encoding="utf-8")
    try:
        program = s.parse(source)
    except A3DError as error:
        raise A3DError("forge_library", f"La entrada de biblioteca «{path.stem}» no se puede leer: {error.message}", status=422, hint=error.hint) from None
    if program.assembly is None:
        raise A3DError("forge_library", f"La entrada de biblioteca «{path.stem}» tiene que ser un assembly.", status=422)
    if program.components or program.subassemblies:
        raise A3DError("forge_library", f"La entrada «{path.stem}» declara componentes o subconjuntos dentro del archivo; deja solo su assembly principal.", status=422)
    meta = _meta(source)
    title = meta.get("título") or program.assembly.label or path.stem
    entry = LibraryEntry(path.parent.name if path.parent.parent == BOUGHT else path.stem, title, path, source, program.assembly, meta)
    _CACHE[(str(path), stat.st_mtime_ns)] = entry
    return entry


def entries() -> dict[str, LibraryEntry]:
    """Todas las entradas de la biblioteca, por su nombre de archivo."""
    if not ROOT.is_dir():
        return {}
    table = {path.stem: _load_file(path) for path in sorted(ROOT.glob("*.forge"))}
    return table | {path.parent.name: _load_file(path) for path in sorted(BOUGHT.glob("*/forma.forge"))}


def _blocks(program: s.Program) -> list[s.Block]:
    seen: set[int] = set()
    out: list[s.Block] = []
    for block in [program.part, *program.components.values(), *program.subassemblies.values(), *program.library.values()]:
        if block is not None and id(block) not in seen:
            seen.add(id(block))
            out.append(block)
    return out


def _wanted(program: s.Program) -> list[tuple[s.Stmt, s.Block]]:
    return [(stmt, block) for block in _blocks(program) for stmt in block.body if stmt.kind == "use" and stmt.library]


def attach(program: s.Program) -> None:
    """Carga en `program.library` las entradas que el diseño pide con `biblioteca.nombre`."""
    pending = list(_wanted(program))
    if not pending:
        return  # Leer las cien entradas cuesta un tercio de segundo la primera vez
    table = entries()
    loaded: dict[str, s.Block] = {}
    while pending:
        stmt, owner = pending.pop(0)
        name = stmt.word
        if name in program.library:
            continue
        entry = table.get(name)
        if entry is None:
            raise s.fail([s.Problem(stmt.line, f"no existe en la biblioteca «{name}».{close(name, sorted(table))}",
                                    f"Hay: {', '.join(sorted(table)) or 'ninguna'}. Léelos con forge.learn, tema biblioteca.")], "forge_failed")
        block = copy.deepcopy(entry.block)
        block.name = f"biblioteca.{name}"
        block.label = entry.title
        block.reusable = True
        block.library = name
        program.library[name] = block
        loaded[name] = block
        pending.extend((child, block) for child in block.body if child.kind == "use" and child.library)
    if loaded:
        # Un uso dentro de la biblioteca no puede volver a pedirse a sí mismo.
        graph = {name: [st.word for st in block.body if st.kind == "use" and st.library] for name, block in loaded.items()}

        def visit(name: str, path: list[str]) -> None:
            for child in graph.get(name, []):
                if child in path:
                    loop = " -> ".join([*path[path.index(child):], child])
                    raise A3DError("forge_library", f"La biblioteca se contiene a sí misma: {loop}.", status=422)
                visit(child, [*path, child])

        for name in graph:
            visit(name, [name])


def _param(stmt: s.Stmt) -> str:
    text = f"{stmt.name} = {s.show(stmt.value)}"
    if stmt.low is not None:
        text += f" in {s.show(stmt.low)}..{s.show(stmt.high)}"
    elif stmt.options is not None:
        text += f" of {s.show(stmt.options)}"
    if stmt.label:
        text += f" \"{stmt.label}\""
    return text


def _plain(text: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", text.lower()) if not unicodedata.combining(c))


def help_text(words: list[str] | None = None) -> str:
    """Lo que lee `forge.learn` con el tema de la biblioteca: el índice, o las fichas de lo que lleve alguna de esas palabras."""
    table = entries()
    if words:
        stems = [_plain(w).removesuffix("s").removesuffix("e") for w in words]
        table = {n: x for n, x in table.items() if any(w in _plain(f"{n} {x.title}") for w in stems)}
        if not table:
            return f"En la biblioteca no hay nada con «{' '.join(words)}». El índice entero: tema biblioteca."
    lines = ["BIBLIOTECA DE ROBÓTICA: subconjuntos de ForgeDown listos para usar por su nombre.",
             "Se usan dentro de un assembly con: use copia = biblioteca.nombre medida valor …",
             "Solo cuentan las medidas que se dan; las demás toman su valor. Las reglas clear y reach van en el conjunto principal.",
             "Medidas, piezas y caras de unas cuantas: tema «biblioteca motor», con la palabra que busques. El texto entero de una: su nombre como tema.", ""]
    if not table:
        return "\n".join(lines + ["(No hay entradas en la biblioteca.)"])
    ready = [name for name, x in table.items() if x.path.parent.parent == BOUGHT]
    lines += ["COMPONENTES COMPRADOS: empieza por ellos y diseña las piezas a su medida. Su electrónica y su lógica, en electronics.catalog con el mismo nombre.", ""]
    for name, entry in [(n, table[n]) for n in ready] + [(n, x) for n, x in table.items() if n not in ready]:
        if name not in ready and not any("PIEZAS IMPRESAS" in x for x in lines):
            lines += ["", "PIEZAS IMPRESAS DE EJEMPLO: solo si encajan tal cual; si no, diseña la tuya.", ""]
        lines.append(f"• {name} — {entry.title}")
        if not words:
            continue
        params = [x for x in entry.block.body if x.kind == "param"]
        if params:
            lines.append("  Medidas: " + "; ".join(_param(x) for x in params))
        pieces = [f"{p.name} ({p.label})" for p in entry.block.pieces]
        if pieces:
            lines.append("  Piezas: " + ", ".join(pieces))
        for key, label in (("imprime", "Impresión"), ("tornillos", "Tornillos"), ("montaje", "Montaje"), ("caras", "Caras de montaje"), ("nota", "Nota")):
            if entry.meta.get(key):
                lines.append(f"  {label}: {entry.meta[key]}")
        lines.append(f"  Uso: use copia = biblioteca.{name}")
    return "\n".join(lines)
