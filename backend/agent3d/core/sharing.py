"""Varios autores sobre el mismo documento: quién firma, qué cambió de verdad y si dos cambios se pueden juntar.

Un cambio se mide en hojas. Una hoja es lo más pequeño que se guarda entero:
    ("parts", id, campo)        un campo de una pieza, junta, grupo…; ("parts", id) si se crea o se borra
    ("steps", id)               un paso; ("steps", "*") es su orden
    ("ext", plugin, …)          datos de un plugin. Solo se baja por los diccionarios cuyas claves son ids: un diseño o un requisito va entero
    ("name",)
El reparto entre varias IA (`ext.team`) no cuenta: no es diseño, y ni se deshace ni choca.
Dos cambios chocan si tocan la misma hoja, o si uno cambia la forma de una pieza (o borra algo) y el otro se apoya en ella.
"""

from __future__ import annotations

import json
import re
from contextvars import ContextVar
from dataclasses import dataclass
from typing import Any

from .models import Document

# Nombre de la IA que hace la llamada. Vacío: la persona, o una IA que no ha dicho su nombre.
WHO: ContextVar[str | None] = ContextVar("agent3d_who", default=None)

Key = tuple[str, ...]
Leaves = dict[Key, tuple[Any, Any]]  # hoja → (antes, después)
ENTITIES = ("groups", "parts", "materials", "joints", "couplings", "annotations", "cables")
_ID = re.compile(r"^[a-z]{1,8}_[0-9a-f]{6,}$")


class _Missing:
    def __repr__(self) -> str:
        return "—"


MISSING = _Missing()


@dataclass
class Touch:
    """La última vez que se tocó una hoja."""

    revision: int
    actor: str
    by: str | None
    label: str
    at: float


def known_ids(*docs: Document) -> set[str]:
    return {k for d in docs for s in ENTITIES for k in getattr(d, s)}


def _walk(key: Key, a: Any, b: Any, ids: set[str], out: Leaves) -> None:
    if a is b or a == b:
        return
    sides = [x for x in (a, b) if x is not MISSING]
    deep = all(isinstance(x, dict) for x in sides) and any(sides)
    if deep and (len(key) == 2 or all(k in ids or _ID.match(k) for x in sides for k in x)):
        left, right = (x if isinstance(x, dict) else {} for x in (a, b))
        for k in {**left, **right}:
            _walk((*key, k), left.get(k, MISSING), right.get(k, MISSING), ids, out)
    else:
        out[key] = (a, b)


def leaves(old: Document, new: Document) -> Leaves:
    """Lo que cambió de un documento a otro, hoja a hoja. Las formas no cuentan: su id sale de su contenido."""
    out: Leaves = {}
    if old is new:
        return out
    for section in ENTITIES:
        a, b = getattr(old, section), getattr(new, section)
        for k in {**a, **b}:
            x, y = a.get(k, MISSING), b.get(k, MISSING)
            if x is y or x == y:
                continue
            if x is MISSING or y is MISSING:
                out[section, k] = (x, y)
            else:
                for f in type(x).model_fields:
                    if (p := getattr(x, f)) != (q := getattr(y, f)):
                        out[section, k, f] = (p, q)
    if old.steps != new.steps:
        a, b = ({s.id: s for s in d.steps} for d in (old, new))
        for k in {**a, **b}:
            if (x := a.get(k, MISSING)) != (y := b.get(k, MISSING)):
                out["steps", k] = (x, y)
        if [k for k in a if k in b] != [k for k in b if k in a]:
            out["steps", "*"] = (list(a), list(b))
    if old.ext != new.ext:
        ids = known_ids(old, new)
        for k in {**old.ext, **new.ext}.keys() - {"team"}:
            _walk(("ext", k), old.ext.get(k, MISSING), new.ext.get(k, MISSING), ids, out)
    for f in ("id", "name"):
        if getattr(old, f) != getattr(new, f):
            out[(f,)] = (getattr(old, f), getattr(new, f))
    return out


def overlap(a: Key, b: Key) -> bool:
    n = min(len(a), len(b))
    return a[:n] == b[:n]


def head(key: Key) -> Key:
    return key[:2]


def _shared_list(key: Key) -> bool:
    """`ext.<plugin>.geometries` es la lista de formas que el plugin pide guardar: se juntan las de los dos."""
    return len(key) == 3 and key[0] == "ext" and key[2] == "geometries"


def _plain(value: Any) -> Any:
    return value.model_dump(mode="json") if hasattr(value, "model_dump") else value


def text_of(value: Any) -> str:
    return "" if value is MISSING else json.dumps(_plain(value), ensure_ascii=False, default=_plain)


def _shaken(changes: Leaves) -> set[str]:
    """Aquello en lo que otro no puede apoyarse sin mirar: piezas con otra forma y cosas borradas."""
    out = {k[1] for k in changes if len(k) == 3 and k[0] == "parts" and k[2] == "geometry"}
    return out | {k[1] for k, (_, after) in changes.items() if len(k) == 2 and k[0] in (*ENTITIES, "steps") and after is MISSING}


def _leaning(shaken: set[str], other: Leaves) -> list[Key]:
    """Hojas de `other` que nombran algo de `shaken`."""
    if not shaken:
        return []
    found = []
    for key, (_, after) in other.items():
        if key[0] == "parts" or _shared_list(key) or after is MISSING:
            continue
        text = "/".join(key) + text_of(after)
        if any(i in text for i in shaken):
            found.append(key)
    return found


def clashes(mine: Leaves, theirs: Leaves) -> list[Key]:
    """Hojas de `theirs` que impiden juntar los dos cambios."""
    by_head: dict[Key, list[Key]] = {}
    for k in theirs:
        by_head.setdefault(head(k), []).append(k)
    out: list[Key] = []
    for k, (_, after) in mine.items():
        for t in by_head.get(head(k), []):
            if overlap(k, t) and not _shared_list(k) and not (k == t and theirs[t][1] == after):
                out.append(t)
    out += _leaning(_shaken(mine), {k: v for k, v in theirs.items() if k not in mine})
    out += [k for k in theirs if k[0] in (*ENTITIES, "steps") and k[1] in _shaken(theirs) and _leaning({k[1]}, {m: v for m, v in mine.items() if m not in theirs})]
    return list(dict.fromkeys(out))


def apply(doc: Document, changes: Leaves, *, back: bool = False) -> None:
    """Pone en `doc`, que es una copia de trabajo, el lado de después de cada hoja; con `back`, el de antes."""
    order: list[str] | None = None
    for key, (before, after) in changes.items():
        value, other = (before, after) if back else (after, before)
        section = key[0]
        if section in ENTITIES:
            table = getattr(doc, section)
            if len(key) == 2:
                if value is MISSING:
                    table.pop(key[1], None)
                else:
                    table[key[1]] = value.model_copy(deep=True)
            elif key[1] in table:
                setattr(table[key[1]], key[2], value.model_copy(deep=True) if hasattr(value, "model_copy") else value)
        elif section == "steps":
            if key[1] == "*":
                order = value
                continue
            at = next((i for i, s in enumerate(doc.steps) if s.id == key[1]), None)
            rest = [s for s in doc.steps if s.id != key[1]]
            if value is not MISSING:
                rest.insert(len(rest) if at is None else at, value.model_copy(deep=True))
            doc.steps = rest
        elif section == "ext":
            _put(doc.ext, key[1:], value, other)
        else:
            setattr(doc, section, value)
    if order is not None:
        place = {k: i for i, k in enumerate(order)}
        doc.steps = sorted(doc.steps, key=lambda s: place.get(s.id, len(place)))
    if doc.joints or doc.couplings:
        doc.couplings = {k: c for k, c in doc.couplings.items() if c.first in doc.joints and c.second in doc.joints}


def _put(root: dict[str, Any], path: Key, value: Any, other: Any) -> None:
    node, trail = root, []
    for k in path[:-1]:
        if not isinstance(node.get(k), dict):
            node[k] = {}
        trail.append((node, k))
        node = node[k]
    last = path[-1]
    if last == "geometries" and len(path) == 2 and isinstance(node.get(last), list):
        gone = set(other if isinstance(other, list) else []) - set(value if isinstance(value, list) else [])
        value = sorted((set(node[last]) - gone) | set(value if isinstance(value, list) else []))
        if not value:
            value = MISSING
    if value is MISSING:
        node.pop(last, None)
        for parent, k in reversed(trail):
            if parent[k]:
                break
            del parent[k]
    else:
        node[last] = json.loads(json.dumps(value))


def merge(base: Document, mine: Document, now: Document, clone: Any) -> tuple[Document | None, list[Key]]:
    """Lleva a `now` lo que `mine` cambió desde `base`. Si no se pueden juntar, devuelve qué lo impide."""
    changes = leaves(base, mine)
    if found := clashes(changes, leaves(base, now)):
        return None, found
    out = clone(now)
    out.geometries.update({k: v for k, v in mine.geometries.items() if k not in out.geometries})
    apply(out, changes)
    return out, []


FIELDS = {"name": "el nombre", "color": "el color", "finish": "el acabado", "material": "el material", "geometry": "la forma", "pose": "la posición", "home": "el sitio", "visible": "si se ve",
          "locked": "el bloqueo", "parent": "el grupo", "density": "la densidad", "supply": "cómo se consigue", "value": "la posición", "limits": "los topes", "motor": "el motor"}
KINDS = {"parts": "la pieza", "joints": "la junta", "groups": "el grupo", "materials": "el material", "couplings": "el acople", "annotations": "la nota", "cables": "el cable"}


def name_of(key: Key, *docs: Document) -> str:
    """Una hoja, para leerla: «el color de «Base»», «el diseño de «Brazo»»."""
    if key[0] in ENTITIES:
        found = next((x for d in docs if (x := getattr(d, key[0]).get(key[1]))), None)
        called = getattr(found, "name", "") or key[1]
        if key[0] == "annotations":
            return "una nota"
        return f"{FIELDS.get(key[2], key[2])} de «{called}»" if len(key) == 3 else f"{KINDS[key[0]]} «{called}»"
    if key[0] == "steps":
        found = next((s for d in docs for s in d.steps if s.id == key[1]), None)
        return f"el paso «{found.title}»" if found else "los pasos"
    if key[0] == "ext":
        part = next((d.parts[k] for d in docs for k in key[2:] if k in d.parts), None)
        what = "el diseño" if key[1] == "forge" else f"los datos de {key[1]}"
        return f"{what} de «{part.name}»" if part else what
    return "el nombre del proyecto"
