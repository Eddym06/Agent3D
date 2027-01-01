"""El recorrido de una pieza larga, editado con la mano: qué se puede mover y cómo se escribe de vuelta en el texto.

La interfaz pide `forge.routes`, prueba un cambio con `forge.glimpse` y lo guarda con `forge.edit`, como hace la IA. Aquí el cambio se convierte en
la línea nueva del diseño: se toca solo lo que cambia y lo demás, comentarios incluidos, queda igual.
"""

from __future__ import annotations

import math
import re
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import numpy as np

from ...core.bus import Params
from ...core.errors import A3DError
from . import engine, syntax
from .bind import first_name
from .ops.strand import KINDS, SIZES
from .ops.strand_ref import Found, flat
from .registry import OPS, SHAPES

HOLD = ("on", "at", "dir", "turn", "lift")  # Lo que coloca un paso: sobra cuando el recorrido ya dice dónde va
CUT = 4  # Esquina propuesta: hasta tantas veces lo que sobresale el perfil
Attach = Callable[[str, str, "tuple[float, float, float] | None"], str]  # (pieza, cara, punto) del proyecto → cómo se nombra en el texto


class RoutePoint(Params):
    """Un sitio del recorrido: uno que ya estaba, un punto de la pieza en mm o una cara de otra."""

    keep: int | None = None  # con `at`, ese mismo punto en otro sitio
    at: tuple[float, float, float] | None = None  # con `face`, dónde se soltó, en los ejes de esa otra pieza
    part: str | None = None
    face: str | None = None


class RouteChange(Params):
    """Lo que cambia de una pieza larga. Un campo que no viene se queda como está; `length` y `bend` en null se quitan."""

    step: str | None = None
    points: list[RoutePoint] | None = None
    closed: bool | None = None
    kind: str | None = None
    sizes: dict[str, float | list[float]] | None = None
    smooth: bool | None = None
    bend: float | None = None
    edge: bool | None = None
    length: float | None = None


# --- La línea del texto -----------------------------------------------------------------------------


@dataclass
class Term:
    node: Any
    a: int
    z: int


@dataclass
class Written:
    """Un paso strand tal como está escrito: dónde empieza y acaba, y el sitio de cada campo."""

    a: int
    z: int
    fields: dict[str, tuple[int, Term | None]]  # campo → dónde empieza y su valor (None si es una marca)
    source: str

    def term(self, name: str) -> Term | None:
        return self.fields[name][1] if name in self.fields else None

    def items(self) -> list[Term] | None:
        """Los sitios de `through`, uno a uno. None si es una fórmula y no una lista."""
        t = self.term("through")
        return _inside(self.source, t) if t is not None and isinstance(t.node, syntax.List) else None


def _inside(source: str, t: Term) -> list[Term]:
    """Los valores de una lista, cada uno con su sitio."""
    p = syntax.Parser(source[t.a : t.z])
    p.take()
    out: list[Term] = []
    while not p.sees("]"):
        begin = p.now.start
        node = p.expr()
        out.append(Term(node, t.a + begin, t.a + p.t[p.i - 1].end))
        if not p.sees("]"):
            p.need(",")
    return out


def _statement(source: str, line: int, name: str, word: str = "") -> tuple[syntax.Parser, int]:
    """El lector, puesto en la línea pedida."""
    p = syntax.Parser(source)
    for i, t in enumerate(p.t):
        if t.line == line and t.text == name and t.kind == "id" and (p.t[i - 1].text == word if word else p.t[i + 1].text == "="):
            return p, i
    raise A3DError("route_missing", "No encuentro esa línea en el diseño.", status=409, hint="Vuelve a abrir la pieza.")


def written(source: str, st: syntax.Stmt) -> Written:
    p, i = _statement(source, st.line, st.name)
    begin, p.i = p.t[i].start, i + 3  # nombre = add …
    terms: list[Term] = []
    while p.now.kind not in ("nl", "end") and not p.sees("}"):
        if p.sees("when"):
            break
        a = p.now.start
        node = p.expr(loose=True)
        terms.append(Term(node, a, p.t[p.i - 1].end))
    table = {f.name: f for f in (*SHAPES["strand"].fields, *OPS["add"].fields)}
    out, k = Written(begin, terms[-1].z, {}, source), 1
    while k < len(terms):
        t = terms[k]
        f = table.get(t.node.id) if isinstance(t.node, syntax.Name) else None
        if f is None:
            out.fields["kind"] = t.a, t
        elif f.kind == "flag":
            out.fields[f.name] = t.a, None
        elif k + 1 < len(terms):
            k += 1
            out.fields[f.name] = t.a, terms[k]
        k += 1
    return out


def _blocks(program: syntax.Program) -> list[tuple[syntax.Block, dict[str, syntax.Block]]]:
    return [(b, {x.name: x for x in b.pieces}) for b in (program.assembly, *program.subassemblies.values()) if b]


def home(source: str, piece: str | None) -> tuple[syntax.Block | None, syntax.Block | None, str]:
    """De una pieza del proyecto, su bloque en el texto, el conjunto en que está escrita y su nombre para `edits`."""
    program = syntax.parse(source)
    if piece is None:
        return program.part, None, ""
    whole, prefix, name = program.assembly, "", re.sub(r"\[\d+\]", "", piece)
    while whole is not None:
        if (block := next((x for x in whole.pieces if x.name == name), None)) is not None:
            return block, whole, prefix + name
        first, _, name = name.partition(".")
        use = next((x for x in whole.body if x.kind == "use" and x.name == first), None)
        whole = program.subassemblies.get(use.word) if use is not None and not use.library and name else None
        prefix = f"{use.word}." if use is not None else ""
    return None, None, ""


def strands(block: syntax.Block) -> list[syntax.Stmt]:
    return [x for x in block.body if x.kind == "step" and x.word in ("add", "cut") and x.terms and getattr(x.terms[0], "id", None) == "strand"]


# --- Qué hay ----------------------------------------------------------------------------------------


def _number(node: Any) -> bool:
    node = node.a if isinstance(node, syntax.Neg) else node
    return isinstance(node, syntax.Num)


def _plain(node: Any) -> bool:
    """Un punto escrito con sus tres coordenadas: se puede mover."""
    return isinstance(node, syntax.List) and len(node.items) == 3


def _params(source: str) -> dict[str, syntax.Stmt]:
    return {x.name: x for x in syntax.parse(source).part.body if x.kind == "param" and _number(x.value)}


def _values(source: str, block: syntax.Block) -> set[str]:
    """Medidas y valores con nombre: lo que no es una pieza ni un paso."""
    program = syntax.parse(source)
    return {x.name for b in (program.part, block, *program.subassemblies.values()) for x in b.body if x.kind in ("param", "let")}


def _names(node: Any, values: set[str]) -> bool:
    """Si un sitio nombra algo por lo que pasa, en vez de decir sus coordenadas."""
    first = first_name(node)
    return isinstance(node, syntax.Call) and node.name in ("around", "spot") or first is not None and first not in values


def _unit(st: syntax.Stmt) -> str:
    node = st.value.a if isinstance(st.value, syntax.Neg) else st.value
    return node.unit or ""


def _linked(term: Term | None, params: dict[str, syntax.Stmt]) -> str | None:
    """La medida del diseño de la que sale un campo, si es solo su nombre."""
    return term.node.id if term is not None and isinstance(term.node, syntax.Name) and term.node.id in params and _unit(params[term.node.id]) in ("mm", "") else None


def _free(term: Term | None) -> bool:
    return term is None or _number(term.node) or isinstance(term.node, syntax.List) and all(map(_number, term.node.items))


def _site(node: Any, text: str, others: dict[str, str]) -> dict[str, Any]:
    """Un sitio que se nombra: a qué pieza va y en qué parte de ella."""
    kind = "around" if isinstance(node, syntax.Call) and node.name == "around" else "on"
    ref = syntax.show(node.args[0]) if isinstance(node, syntax.Call) and node.args else text
    mine = max((n for n in others if ref == n or ref.startswith((n + ".", n + "["))), key=len, default=None)
    rest = ref[len(mine) + 1 :] if mine else ref
    return {"kind": kind, "text": ref, "piece": mine, "part": others.get(mine) if mine else None, "where": rest.split(".")[0].replace("_", " ")}


def told(source: str, piece: str | None, found: dict[str, tuple[Any, Any]], steps: list[dict[str, Any]], others: dict[str, str]) -> list[dict[str, Any]]:
    """Las piezas largas de una pieza, con sus sitios y su línea en los ejes de la pieza. `others` es pieza del texto → pieza del proyecto."""
    block, _, _ = home(source, piece)
    if block is None:
        return []
    params, values, out = _params(source), _values(source, block), []
    for st in strands(block):
        if st.name not in found:
            continue
        a, rail = found[st.name]
        w = written(source, st)
        items = w.items()
        route = next((x["route"] for x in steps if x["name"] == st.name and "route" in x), {})
        along = bool(items) and isinstance(items[0].node, syntax.Call) and items[0].node.name == "along"
        if items and rail.closed and "closed" not in w.fields and len(items) == len(rail.marks) + 1:
            items = items[:-1]  # Se cierra repitiendo el primer punto
        fixed = items is None or len(items) != len(rail.marks)
        points = []
        for i, p in enumerate(rail.marks):
            node = None if fixed else items[i].node  # type: ignore[index]
            named = node is not None and _names(node, values)
            points.append({"at": np.round(p, 4).tolist(), "kind": "point", **({"loose": _loose(rail, i == 0)} if named and not rail.closed and i in (0, len(rail.marks) - 1) else {}), "fixed": not _plain(node), **(_site(node, source[items[i].a : items[i].z], others) if named else {})})  # type: ignore[index]
        sizes = {}
        for k in (*SIZES, "r", "strands", "pitch"):
            if k in w.fields or a.kind and k in KINDS[a.kind][1] or a.kind == "rope" and k in ("strands", "pitch"):
                v = getattr(a, k)
                v = {"strands": 3, "pitch": 3.5 * max(a.d or (0,))}.get(k) if v is None else v  # Lo que toma la cuerda si no se dice
                link = _linked(w.term(k), params)
                sizes[k] = {"value": list(v) if isinstance(v, tuple) else v, "fixed": not link and not _free(w.term(k)), **({"param": link} if link else {})}
        out.append({
            "step": st.name, "kind": a.kind or "profile", "drawing": None if a.kind else getattr(getattr(w.term("profile"), "node", None), "id", None), "kinds": {k: list(v[1]) for k, v in KINDS.items()}, "sizes": sizes,
            "closed": rail.closed, "edge": a.edge, "bend": a.bend, "length": a.length, "hang": a.hang, "points": points, "line": _drawn(rail),
            "length_mm": route.get("length_mm"), "min_radius_mm": route.get("min_radius_mm"),
            "locked": "along" if along else "formula" if fixed else "around" if any(x["kind"] == "around" for x in points) else None,
            "bend_fixed": not _free(w.term("bend")), "length_fixed": not _free(w.term("length")),
        })
    return out


def _loose(rail: Any, first: bool) -> list[float]:
    """Dónde queda un extremo al soltarlo: un poco más adentro, para que se vea suelto y no toque lo que tenía."""
    s = min(1.5 * float(rail.far.max()), 0.2 * rail.length)
    return [round(float(np.interp(s if first else rail.length - s, rail.s, rail.at[:, k])), 1) for k in range(3)]


def _drawn(rail: Any) -> list[list[float]]:
    """La línea por la que va, con los puntos justos para dibujarla."""
    at = rail.at
    keep = np.unique(np.linspace(0, len(at) - 1, min(len(at), 160)).round().astype(int))
    return np.round(at[keep], 3).tolist()


# --- Lo que cambia ----------------------------------------------------------------------------------


def _mm(v: float) -> str:
    return f"{0.0 if abs(v) < 5e-4 else round(float(v), 3):.10g}"


def _point(p: np.ndarray, unit: str | None) -> str:
    return f"[{', '.join(map(_mm, p))}]" + ("" if unit in (None, "mm") else " mm")


def _shift(source: str, item: Term, was: np.ndarray, now: np.ndarray, unit: str | None) -> str:
    """El mismo punto en otro sitio. Una coordenada con fórmula la conserva y suma lo que se movió: sigue atada a sus medidas."""
    if all(map(_number, item.node.items)):
        return _point(now, item.node.unit or unit)
    out = []
    for t, a, b in zip(_inside(source, item), was, now, strict=True):
        text, step = source[t.a : t.z], float(b - a)
        if abs(step) < 5e-4:
            out.append(text)
        elif _number(t.node):
            out.append(f"{_mm(b)} mm")
        else:
            if isinstance(t.node, syntax.Bin) and t.node.op in "+-" and isinstance(t.node.b, syntax.Num) and t.node.b.unit == "mm" and (at := text.rfind(t.node.op)) > 0:
                step += t.node.b.value if t.node.op == "+" else -t.node.b.value  # Lo que ya se le había sumado
                text = text[:at].rstrip()
            out.append(text if abs(step) < 5e-4 else f"{text} {'+' if step > 0 else '-'} {_mm(abs(step))} mm")
    return f"[{', '.join(out)}]" + (f" {item.node.unit}" if item.node.unit else "")


def _amount(k: str, v: float | list[float]) -> str:
    if k == "strands":
        return str(round(v if not isinstance(v, list) else v[0]))
    return f"[{', '.join(map(_mm, v))}] mm" if isinstance(v, list) else f"{_mm(v)} mm"


def _per_point(source: str, row: Term, values: list[float], same: list[int | None], unit: str) -> str:
    """Una medida por punto, con los puntos de ahora. Un punto nuevo lleva la media de sus vecinos."""
    parts = _inside(source, row)
    out = []
    for j, k in enumerate(same):
        if k is not None:
            out.append(source[parts[k].a : parts[k].z])
            continue
        i = next((x for x in reversed(same[:j]) if x is not None), 0)
        n = next((x for x in same[j:] if x is not None), i)
        a, b = parts[i], parts[n]
        plain = _number(a.node) and _number(b.node)
        out.append(_mm((values[i] + values[n]) / 2) + ("" if row.node.unit else f" {unit}") if plain else f"({source[a.a : a.z]} + {source[b.a : b.z]})/2")
    return f"[{', '.join(out)}]" + (f" {row.node.unit}" if row.node.unit else "")


def _fitting(kind: str, rail: Any) -> dict[str, float]:
    """Medidas de partida al cambiar de perfil: el nuevo ocupa más o menos lo mismo que el de antes."""
    far = rail.far.max(axis=0)
    w, h = float(far[0] + far[1]), float(far[2] + far[3])
    mean, wall, flat = math.sqrt(w * h), min(w, h) / 6, h if h < 0.75 * w else w / 3
    half = h if abs(h - w) > 0.05 * w else 0.7 * w
    sizes = {"round": {"d": mean}, "tube": {"d": mean, "wall": mean / 7}, "rope": {"d": mean}, "square": {"wide": mean}, "hex": {"wide": mean}, "flat": {"wide": w, "thick": flat},
             "rect": {"wide": w, "thick": flat}, "oval": {"wide": w, "thick": flat}, "dshape": {"wide": w, "high": half}, "channel": {"wide": w, "high": h, "wall": wall}, "angle": {"wide": w, "high": h, "wall": wall}}[kind]
    return {k: round(v, 1) if v >= 1 else round(v, 2) for k, v in sizes.items()}


def _corner(points: list[np.ndarray], closed: bool, rail: Any) -> float:
    """Un radio que cabe en todas las esquinas."""
    n, best = len(points), CUT * float(rail.far.max())
    for i in range(n) if closed else range(1, n - 1):
        a, b, c = points[i - 1], points[i], points[(i + 1) % n]
        u, v = b - a, c - b
        lu, lv = float(np.linalg.norm(u)), float(np.linalg.norm(v))
        if min(lu, lv) < 1e-6:
            continue
        turn = math.acos(max(-1.0, min(1.0, float(u @ v) / (lu * lv))))
        if turn > 1e-3:
            best = min(best, 0.45 * min(lu, lv) / math.tan(min(turn, 3.0) / 2))
    return max(round(best, 1), 0.1)


def rewrite(source: str, piece: str | None, found: dict[str, tuple[Any, Any]], change: RouteChange, matrix: np.ndarray, attach: Attach) -> dict[str, Any]:
    """El cambio como lo quiere forge.edit: `edits` con la línea nueva, `params` si la medida tiene nombre propio, o el texto entero si también cambia su place. Vacío si ya está así."""
    block, whole, name = home(source, piece)
    all_ = [x for x in strands(block) if x.name in found] if block is not None else []
    st = next((x for x in all_ if change.step in (None, x.name)), None)
    if block is None or st is None:
        raise A3DError("not_a_route", "Esta pieza no tiene un recorrido que se pueda editar aquí.", status=422, hint="Se editan las piezas largas hechas con strand. Para el resto, pídeselo a la IA.")
    a, rail = found[st.name]
    w, params = written(source, st), _params(source)
    swaps: list[tuple[int, int, str]] = []  # trozo del texto → lo que va en su sitio
    before: list[str] = []  # campos nuevos, delante de through
    after: list[str] = []
    given: dict[str, float] = {}

    def drop(k: str) -> None:
        if k in w.fields:
            begin, t = w.fields[k]
            swaps.append((begin, t.z if t else begin + len(k), ""))

    def put(k: str, text: str) -> None:
        if (t := w.term(k)) is not None:
            swaps.append((t.a, t.z, text))
        elif k not in w.fields:
            before.append(f"{k} {text}")

    def flag(k: str, on: bool) -> None:
        if on and k not in w.fields:
            after.append(k)
        elif not on:
            drop(k)

    def amount(k: str, v: float | list[float]) -> None:
        t = w.term(k)
        if (link := _linked(t, params)) and not isinstance(v, list):
            given[link] = v
        elif link or _free(t):
            put(k, _amount(k, v))
        else:
            raise A3DError("param_formula", f"«{k}» sale de una fórmula: {source[t.a : t.z]}.", status=422, hint="Cambia las medidas de las que depende.")  # type: ignore[union-attr]

    kind = a.kind
    if change.kind is not None and change.kind != a.kind:
        if change.kind not in KINDS:
            raise A3DError("profile_unknown", f"No hay ningún perfil «{change.kind}».", status=422, hint=f"Hay {', '.join(KINDS)}.")
        kind = change.kind
        need = KINDS[kind][1]
        for k in ("profile", *(k for k in SIZES if k not in need), *(() if kind == "rope" else ("strands", "pitch")), *(() if kind in ("flat", "rect", "square") else ("r",)),
                  *(("head", "tail") if kind in ("tube", "channel", "angle", "rope") else ())):
            drop(k)
        if (t := w.term("kind")) is not None:
            swaps.append((t.a, t.z, kind))
        else:
            before.insert(0, kind)
        fresh = _fitting(kind, rail)
        for k in need:
            if k not in w.fields and k not in (change.sizes or {}):
                before.append(f"{k} {_amount(k, fresh[k])}")
    for k, v in (change.sizes or {}).items():
        if k not in (*SIZES, "r", "strands", "pitch"):
            raise A3DError("field_unknown", f"«{k}» no es una medida del perfil.", status=422)
        amount(k, v)

    inv, marks = np.linalg.inv(rail.frame), list(rail.marks)
    closed = rail.closed if change.closed is None else change.closed
    moved_home: str | None = None
    items = w.items()
    twice = bool(items) and rail.closed and "closed" not in w.fields and len(items) == len(marks) + 1  # type: ignore[arg-type]
    if twice:
        items = items[:-1]  # type: ignore[index]
    if change.points is not None:
        t = w.term("through")
        if items is None or t is None or len(items) != len(marks):
            raise A3DError("route_formula", "Los puntos de este recorrido salen de una fórmula.", status=422, hint="Cambia sus medidas, o pídele a la IA que lo escriba con puntos.")
        named = [_names(x.node, _values(source, block)) for x in items]
        texts, at, tied = [], [], []
        unit = t.node.unit
        for p in change.points:
            if p.part is not None and p.face is not None:
                texts.append(attach(p.part, p.face, p.at))
                at.append(None)
                tied.append(True)
            elif p.at is not None:
                at.append(np.array(p.at, float))
                texts.append(None)
                tied.append(False)
            elif p.keep is not None and 0 <= p.keep < len(items):
                texts.append(source[items[p.keep].a : items[p.keep].z])
                at.append(marks[p.keep])
                tied.append(named[p.keep])
            else:
                raise A3DError("point_unknown", "Un punto del recorrido no dice dónde va.", status=422)
        # Un recorrido que toca otra pieza ya dice dónde va: su paso y su pieza no llevan otro sitio. Al soltarlo del todo, lo vuelven a llevar.
        was, now, hold = any(named), any(tied), np.eye(4)
        if now and not was:
            if piece is None:
                raise A3DError("route_alone", "Para engancharla, la otra pieza tiene que estar en el mismo conjunto.", status=422, hint="Pídele a la IA que las junte en un conjunto.")
            for k in HOLD:
                drop(k)
            hold, inv, moved_home = matrix, np.eye(4), "drop"
        elif was and not now and piece is not None:
            moved_home = "add"
        go = lambda p: (inv @ hold @ [*p, 1.0])[:3]  # noqa: E731
        for i, p in enumerate(change.points):
            if texts[i] is not None and (tied[i] or moved_home != "drop"):
                continue
            old = items[p.keep] if p.keep is not None and p.keep < len(items) else None
            if old is None or not _plain(old.node) or named[p.keep]:  # type: ignore[index]
                if texts[i] is not None:
                    raise A3DError("route_formula", "Un punto de este recorrido sale de una fórmula y no se puede llevar a los ejes del conjunto.", status=422, hint="Pídele el cambio a la IA.")
                texts[i] = _point(go(at[i]), unit)
            else:
                texts[i] = _shift(source, old, (np.linalg.inv(rail.frame) @ [*marks[p.keep], 1.0])[:3], go(at[i]), unit)  # type: ignore[index]
        n, was_n = len(texts), len(items)
        same = [p.keep for p in change.points]
        if n == was_n and not twice and moved_home is None:
            swaps += [(items[i].a, items[i].z, x) for i, x in enumerate(texts) if x != source[items[i].a : items[i].z]]
        else:
            swaps.append((items[0].a, (w.items() or items)[-1].z, ", ".join(texts)))
            if twice:
                flag("closed", closed)
        if n != was_n:
            for k in (*SIZES, "twist"):  # Una medida por punto: sigue habiendo una por cada uno
                row = w.term(k)
                if row is not None and isinstance(row.node, syntax.List) and len(row.node.items) == was_n and k not in (change.sizes or {}) and (was_n > 2 or n < 2):
                    swaps.append((row.a, row.z, _per_point(source, row, list(getattr(a, k)), same, "deg" if k == "twist" else "mm")))
        marks = [m if m is not None else np.zeros(3) for m in at]
    if change.closed is not None and change.closed != rail.closed or change.closed is not None and "closed" in w.fields and not change.closed:
        if twice and not change.closed and change.points is None:
            last = (w.items() or [])[-1]
            swaps.append((items[-1].z, last.z, ""))  # type: ignore[index]
        elif not (twice and change.points is not None):
            flag("closed", change.closed)
        if change.closed:
            drop("head")
            drop("tail")
    if change.edge is not None:
        flag("edge", change.edge)
    if change.smooth is True or "bend" in change.model_fields_set and change.bend is None:
        drop("bend")
    elif change.bend is not None:
        amount("bend", change.bend)
    elif change.smooth is False and a.bend is None:
        put("bend", _amount("bend", _corner(marks, closed, rail)))
    if "length" in change.model_fields_set:
        if change.length is None:
            drop("length")
        else:
            amount("length", change.length)

    out: dict[str, Any] = {"params": given} if given else {}
    if swaps or before or after:
        begin, t = w.fields["through"]
        if before:
            swaps.append((begin, begin, " ".join(before) + " "))
        if after:
            swaps.append((t.z, t.z, " " + " ".join(after)))  # type: ignore[union-attr]
        old = source[w.a : w.z]
        new = _swapped(source, swaps, w.a, w.z)
        text = source[: w.a] + new + source[w.z :]
        if moved_home and whole is not None:
            return out | {"source": _rehomed(text, name, moved_home)}
        a0, z0 = (0, len(source)) if not name else (source.find(block.text), source.find(block.text) + len(block.text))
        if source.count(old, a0, z0) == 1:
            out["edits"] = [{"old": old, "new": new, **({"piece": name} if name else {})}]
        else:
            out["source"] = text
    return out


def _swapped(source: str, swaps: list[tuple[int, int, str]], a: int, z: int) -> str:
    """El trozo con sus cambios. Un campo quitado se lleva el espacio que tenía delante."""
    out, at = "", z
    for i, j, text in sorted(swaps, key=lambda x: (x[0], x[1]), reverse=True):
        out, at = text + source[j:at] + out, i
        while not text and at > a and source[at - 1] in " \t":
            at -= 1
    return source[a:at] + out


def _rehomed(source: str, name: str, how: str) -> str:
    """Quita o pone el place de una pieza: la que va enganchada no lo lleva, y la suelta lo necesita."""
    short = name.rpartition(".")[2]
    program = syntax.parse(source)
    whole = next(b for b, pieces in _blocks(program) if short in pieces and (b is program.assembly) == ("." not in name))
    if how == "drop":
        for st in reversed([x for x in whole.body if x.kind == "place" and x.name == short]):
            p, i = _statement(source, st.line, short, "place")
            a, k = p.t[i - 1].start, i
            while p.t[k].kind not in ("nl", "end") and p.t[k].text != "}":
                k += 1
            z = p.t[k - 1].end
            while a > 0 and source[a - 1] in " \t":
                a -= 1
            if a > 0 and source[a - 1] == "\n" and source[z : z + 1] == "\n":
                a -= 1
            source = source[:a] + source[z:]
        return source
    block = next(x for x in whole.pieces if x.name == short)
    at = source.find(block.text) + len(block.text)
    later = [x for x in whole.pieces if source.find(x.text) >= at]
    if later:  # Las piezas van todas antes de los place
        at = max(source.find(x.text) + len(x.text) for x in later)
    return source[:at] + f"\n  place {short} at [0, 0, 0]" + source[at:]


def label_of(body: Any, face: int, piece: str, at: tuple[float, float, float] | None = None) -> str:
    """Cómo se nombra una cara en el texto. Se elige el nombre que sea solo suyo, y mejor el que dice qué es que hacia dónde mira.
    Si otro paso la partió en trozos con el mismo nombre, se señala el punto `at` donde se soltó, en los ejes de esa pieza."""
    f = body.shape.faces()[face]
    if f.geom_type.name not in ("PLANE", "CYLINDER", "CONE"):
        raise A3DError("face_shape", "Ahí no se puede enganchar: tiene que ser una cara plana, un agujero o un eje.", status=422)
    names = sorted({n for root in body.roots if f in root.faces for n in root.names})
    best = []
    for n in names:
        step, label = n.split("|", 1)
        roots = body.find(step, label)
        if label.startswith("f_") or label == "new" or not roots:
            continue
        text, whole = f"{piece}.{step}{'' if label.startswith('[') else '.'}{label}", sum(len(x.faces) for x in roots) == 1
        if not whole:
            if at is None or f.geom_type.name != "PLANE" or len(roots) != 1:
                continue
            center, normal = flat(Found(roots[0].faces, roots[0].center, False, np.eye(4), text))
            u, v = (np.linalg.inv(engine.frame(center, normal, np.eye(3), 0)) @ [*at, 1.0])[:2]
            text = f"spot({text}, [{round(float(u), 1):g}, {round(float(v), 1):g}] mm)"
        best.append((not whole, label in engine.SIDES, label.count("["), len(label), text))
    if not best:
        raise A3DError("face_unnamed", "Esa cara no tiene un nombre propio en el diseño.", status=422, hint="Prueba con otra, o pídele a la IA que la nombre.")
    return min(best)[4]

