"""Nombres legibles y emparejado entre el STEP y su JSON."""

from __future__ import annotations

import re
import unicodedata
from collections import Counter
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field
from typing import Any

# Nombres que inventan los exportadores cuando la pieza no tenía uno.
_AUTO = re.compile(
    r"^(=>\[.*|\[?\d+(:\d+)+\]?|NAUO\s*\d*|(COMP)?SOLID\s*\d*|COMPOUND|SHELL|FACE|Open CASCADE.*|STEP translator.*|None|Unnamed.*|Untitled.*)$",
    re.IGNORECASE,
)


def clean(raw: str) -> str:
    """Nombre sin caracteres de control ni espacios sobrantes; vacío si lo generó el exportador."""
    text = "".join(c if unicodedata.category(c)[0] != "C" else " " for c in unicodedata.normalize("NFC", raw))
    text = " ".join(text.replace("\ufffd", "").split())[:120].strip()
    return "" if _AUTO.match(text) else text


def _norm(text: str) -> str:
    return " ".join(unicodedata.normalize("NFC", text).casefold().split())


@dataclass
class Leaf:
    """Pieza leída del STEP, antes de convertirse en Part."""

    shape: int
    matrix: list[list[float]]
    color: str | None
    product: str
    instance: str
    groups: list[str]  # nombres de los conjuntos que la contienen, de fuera a dentro
    parent: str | None  # id del grupo
    name: str = ""
    id: str = ""

    def aliases(self) -> list[str]:
        return [n for n in dict.fromkeys((self.name, self.instance, self.product)) if n]


@dataclass
class Tree:
    leaves: list[Leaf] = field(default_factory=list)
    groups: list[tuple[str, str, str | None]] = field(default_factory=list)  # id, nombre, padre
    notes: Counter[str] = field(default_factory=Counter)
    root_name: str = ""


def build_tree(roots: list[dict[str, Any]], new_id: Any) -> Tree:
    """Aplana el árbol del STEP. Un único conjunto raíz da nombre al proyecto en vez de ser un grupo."""
    out = Tree()
    above: list[str] = []
    while len(roots) == 1 and roots[0]["shape"] is None and roots[0]["children"] and "split" not in roots[0]["notes"]:
        name = clean(roots[0]["name"]) or clean(roots[0]["instance"])
        out.root_name = out.root_name or name
        above.append(name)
        roots = roots[0]["children"]
    if len(roots) == 1 and not out.root_name:
        out.root_name = clean(roots[0]["name"])

    def has_leaf(node: dict[str, Any]) -> bool:
        return node["shape"] is not None or any(has_leaf(c) for c in node["children"])

    def visit(node: dict[str, Any], path: list[str], parent: str | None) -> None:
        for note in node["notes"]:
            out.notes[note] += 1
        product, instance = clean(node["name"]), clean(node["instance"])
        if node["shape"] is not None:
            out.leaves.append(Leaf(node["shape"], node["matrix"], node["color"], product, instance, path, parent))
            return
        if not has_leaf(node):
            return
        name = instance or product or f"Conjunto {len(out.groups) + 1}"
        gid = new_id("g")
        out.groups.append((gid, name, parent))
        for child in node["children"]:
            visit(child, [*path, name], gid)

    for node in roots:
        visit(node, above, None)
    return out


def assign_names(leaves: Iterable[Leaf], taken: Iterable[str] = ()) -> None:
    """Nombre único y legible. Los repetidos se numeran: «Tornillo (1)», «Tornillo (2)»."""
    leaves = list(leaves)
    used = {_norm(n) for n in taken}
    # Un cuerpo sin nombre de una pieza partida hereda el de la pieza.
    base = [x.instance or x.product or (x.groups[-1] if x.groups and x.parent else "") for x in leaves]
    repeated = Counter(map(_norm, base))
    unique = {_norm(b) for b in base if repeated[_norm(b)] == 1 and b}
    counters: Counter[str] = Counter()
    for leaf, name in zip(leaves, base, strict=True):
        key = _norm(name)
        if name and repeated[key] == 1 and key not in used:
            leaf.name = name
        else:
            while True:
                counters[key] += 1
                candidate = f"{name} ({counters[key]})" if name else f"Pieza {counters[key]}"
                if _norm(candidate) not in used and _norm(candidate) not in unique:
                    break
            leaf.name = candidate
        used.add(_norm(leaf.name))


def _pattern(text: str) -> re.Pattern[str]:
    return re.compile("".join(".*" if c == "*" else "." if c == "?" else re.escape(c) for c in _norm(text)))


class Resolver:
    """Busca piezas por nombre o ruta. Gana siempre la coincidencia más precisa."""

    def __init__(self, leaves: list[Leaf]) -> None:
        self.leaves = leaves

    @staticmethod
    def _paths(leaf: Leaf) -> Iterator[str]:
        for alias in leaf.aliases():
            full = [_norm(g) for g in leaf.groups] + [_norm(alias)]
            for i in range(len(full) - 1):
                yield "/".join(full[i:])

    def find(self, text: str) -> list[Leaf]:
        wanted = _norm(text)
        if not wanted:
            return []
        if "*" in wanted or "?" in wanted:
            exact = [x for x in self.leaves if wanted in map(_norm, x.aliases())]
            if exact:
                return exact
            rx = _pattern(text)
            return [x for x in self.leaves if any(rx.fullmatch(_norm(a)) for a in x.aliases())
                    or ("/" in wanted and any(rx.fullmatch(p) for p in self._paths(x)))]
        for key in (lambda x: [x.name], lambda x: [x.instance], lambda x: [x.product], self._paths, lambda x: x.groups):
            hits = [x for x in self.leaves if wanted in (_norm(k) for k in key(x))]
            if hits:
                return hits
        return []
