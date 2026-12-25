"""Acorta una respuesta demasiado larga para la IA sin dar por fallida la acción: resume las listas más pesadas y dice qué quitó."""

from __future__ import annotations

import json
from typing import Any

START = 40_000  # caracteres a partir de los que se acorta
GOAL = 24_000
TEXT = 2_000  # un texto más largo que esto se pidió a propósito (el de un diseño): no cuenta ni se toca
FEW = 5


def weight(x: Any) -> int:
    """Caracteres, sin contar los textos largos."""
    if isinstance(x, str):
        return len(x) + 2 if len(x) <= TEXT else 0
    if isinstance(x, dict):
        return 2 + sum(len(str(k)) + 6 + weight(v) for k, v in x.items())
    if isinstance(x, (list, tuple)):
        return 2 + sum(2 + weight(v) for v in x)
    return len(json.dumps(x, default=str))


def _lists(x: Any, path: tuple[Any, ...] = ()) -> list[tuple[int, tuple[Any, ...]]]:
    out = []
    items = x.items() if isinstance(x, dict) else enumerate(x) if isinstance(x, list) else ()
    for k, v in items:
        if isinstance(v, list) and len(v) > FEW or isinstance(v, dict) and len(v) > 20:
            out.append((weight(v), (*path, k)))
        out += _lists(v, (*path, k))
    return out


def _name(path: tuple[Any, ...]) -> str:
    return ".".join(str(k) for k in path if not isinstance(k, int)) or "resultado"


def shorten(result: Any, goal: int = GOAL) -> tuple[Any, list[str]]:
    """Copia resumida y qué falta en ella. Quita primero lo anidado de cada elemento; solo si no basta, deja los primeros."""
    top = json.loads(json.dumps({"r": result}, ensure_ascii=False, default=str))
    cut: dict[str, str] = {}
    plain: set[tuple[Any, ...]] = set()
    for _ in range(60):
        over = weight(top) - goal
        found = sorted(_lists(top), key=lambda x: (-x[0], len(x[1])))
        if over <= 0 or not found:
            break
        # Entre los que pesan casi lo mismo, el de más adentro: la lista de piezas, no el sobre que la lleva.
        heavy = [p for w, p in found if w >= found[0][0] * 0.8]
        path = max(heavy, key=len)
        holder = top
        for k in path[:-1]:
            holder = holder[k]
        items = holder[path[-1]]
        name = _name(path[1:])
        if isinstance(items, list) and path not in plain and all(isinstance(v, dict) for v in items):
            plain.add(path)
            gone = sorted({k for v in items for k, y in v.items() if isinstance(y, (dict, list)) and weight(y) > 60})
            if gone:
                for v in items:
                    for k in gone:
                        v.pop(k, None)
                cut[name] = f"sin {', '.join(gone)}"
                continue
        each = max(1.0, weight(items) / len(items))
        keep = max(FEW, min(len(items) - 1, int((weight(items) - over) / each)))
        total, before = len(items), cut.get(name)
        holder[path[-1]] = items[:keep] if isinstance(items, list) else dict(list(items.items())[:keep])
        cut[name] = (before.split("; ")[0] + "; " if before and before.startswith("sin ") else "") + f"los primeros {keep} de {total if not before or ' de ' not in before else before.rsplit(' de ', 1)[1]}"
        if keep == FEW and len(holder[path[-1]]) == total:
            break
    return top["r"], [f"{k}: {v}" for k, v in cut.items()]
