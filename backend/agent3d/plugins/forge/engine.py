"""Ejecuta un diseño paso a paso. Cada paso guarda su resultado: al cambiar una medida solo se rehace desde el primero que la usa."""

from __future__ import annotations

import hashlib
import math
import threading
import time
from collections import OrderedDict
from collections.abc import Callable
from dataclasses import dataclass, field
from types import SimpleNamespace
from typing import Any

import numpy as np
from build123d import Plane, Shape
from nanocct.gp import gp_Trsf

from ...core.errors import A3DError
from ..retouch import build as old
from ..retouch import solid
from . import bind as b
from . import syntax as s
from .body import Body, Root, combine, moved, renamed
from .drawing import Drawing
from .evaluate import Scope, Wrong, close, value
from .registry import DRAWS, OPS, PLACE, SHAPES, Entry, Field
from .units import LENGTH, MASS, NONE, Q, kind, parse

SECONDS, MAX_STEPS, MAX_COPIES, MAX_NEST = 60, 300, 400, 6
SIDES = {"top": (0, 0, 1), "bottom": (0, 0, -1), "right": (1, 0, 0), "left": (-1, 0, 0), "back": (0, 1, 0), "front": (0, -1, 0)}


@dataclass(frozen=True)
class Drawn:
    """Lo que devuelve una forma. `segments` son los puntos de su contorno, para numerar los lados; `names` nombra cada cara
    cuando la forma lo sabe mejor que el motor (un tubo sabe dónde empieza su recorrido y cuál es su hueco)."""

    shape: Any
    segments: tuple[tuple[float, ...], ...] = ()
    names: Callable[[Any], tuple[str, ...]] | None = None


@dataclass(frozen=True)
class Tool:
    """Lo que un paso sumó o quitó, para poder copiarlo."""

    mode: str
    body: Body


@dataclass(frozen=True)
class State:
    body: Body
    tools: tuple[tuple[str, tuple[Tool, ...]], ...] = ()
    said: str = ""
    notes: tuple[str, ...] = ()
    drawing: Any = None  # El dibujo plano que deja un paso de dibujo, para no rehacerlo


class Cache:
    def __init__(self, size: int = 400) -> None:
        self.size, self.data, self.lock, self.hits = size, OrderedDict(), threading.Lock(), 0  # type: ignore[var-annotated]

    def get(self, key: str) -> State | None:
        with self.lock:
            if key in self.data:
                self.data.move_to_end(key)
                self.hits += 1
                return self.data[key]
            return None

    def put(self, key: str, state: State) -> None:
        with self.lock:
            self.data[key] = state
            while len(self.data) > self.size:
                self.data.popitem(last=False)


CACHE = Cache()


@dataclass
class Result:
    name: str
    body: Body
    steps: list[dict[str, Any]] = field(default_factory=list)
    params: list[dict[str, Any]] = field(default_factory=list)
    checks: list[dict[str, Any]] = field(default_factory=list)
    settings: dict[str, str] = field(default_factory=dict)
    notes: list[str] = field(default_factory=list)
    skipped: list[str] = field(default_factory=list)
    reused: int = 0


def frame(at: np.ndarray, n: np.ndarray, local: np.ndarray, turn: float) -> np.ndarray:
    """Ejes de una forma puesta en `at` mirando a `n`. De frente a esa cara, x va a la derecha e y hacia arriba; en una horizontal, x es la X del diseño."""
    w = local.T @ n
    x = np.array([1.0, 0, 0]) if abs(w[2]) > 0.999 else solid._u(np.cross((0, 0, 1), w))
    x = solid._u(x - w * float(x @ w))
    y = np.cross(w, x)
    a = math.radians(turn)
    m = np.eye(4)
    m[:3, 0], m[:3, 2], m[:3, 3] = local @ (x * math.cos(a) + y * math.sin(a)), n, at
    m[:3, 1] = np.cross(m[:3, 2], m[:3, 0])
    return m


class Engine:
    """Lo que usa una operación. `body` es la pieza hasta ahora; `local` lleva de los ejes del bloque (la pieza, o un componente colocado) a los de la pieza."""

    def __init__(self, program: s.Program, original: Any = None, cache: Cache | None = None, quick: bool = False) -> None:
        self.program, self.original, self.cache = program, original, cache or CACHE
        self.quick = quick  # Al fallar, no busca cuál es la mayor medida que sí cabe
        self.body, self.local = Body(None), np.eye(4)
        self.tools: dict[str, tuple[Tool, ...]] = {}
        self.notes: list[str] = []
        self.problems: list[s.Problem] = []
        self.out = Result(program.part.name, self.body)
        # La forma de partida entra en la clave: con otra versión del STEP no vale nada de lo guardado.
        self.key, self.count, self.start = f"forge {repr(original[1]) if original else ''}", 0, time.monotonic()

    # --- Para las operaciones -----------------------------------------------------------------------

    def bad(self, message: str, hint: str | None = None) -> Wrong:
        return Wrong(message, hint)

    def p(self, q: Any) -> np.ndarray:
        """Punto del bloque, en los ejes de la pieza."""
        return (self.local @ [*map(float, q), 1.0])[:3]

    def d(self, q: Any) -> np.ndarray:
        return solid._u(self.local[:3, :3] @ np.asarray(q, float))

    def box(self) -> tuple[np.ndarray, np.ndarray]:
        q = self.body.shape.bounding_box()
        return np.array(tuple(q.min)), np.array(tuple(q.max))

    def reach(self, at: np.ndarray) -> float:
        """Una distancia con la que seguro que se sale de la pieza."""
        if self.body.shape is None:
            return 1.0
        q = self.body.shape.bounding_box(optimal=False)  # Holgada, pero diez veces más rápida
        lo, hi = np.array(tuple(q.min)), np.array(tuple(q.max))
        return float(np.linalg.norm(hi - lo) + np.linalg.norm(at - (lo + hi) / 2)) + 1

    def need(self, what: str) -> None:
        if self.body.shape is None:
            raise Wrong(f"«{what}» necesita una pieza y aún no hay nada.", "Empieza con add.")

    def roots(self, ref: b.Faces) -> list[Root]:
        """Las raíces de esas caras. Si falta alguna, dice cuáles hay."""
        self.need("esa cara")
        out: list[Root] = []
        for step, label in ref.of:
            got = self.body.find(step, label)
            shown = step + (("" if label.startswith("[") else ".") + label if label else "")
            if not got:
                have = [x for x in self.body.labels(step, alive=False) if not x.startswith("[")]
                raise Wrong(f"«{shown}» no existe.{close(label or '', have)}", f"«{step}» tiene: {', '.join(have) or 'ninguna cara'}.")
            if not any(r.faces for r in got):
                raise Wrong(f"«{shown}» ya no está: un paso anterior la quitó entera.", f"De «{step}» quedan: {', '.join(x for x in self.body.labels(step) if not x.startswith('[')) or 'ninguna'}.")
            out += [r for r in got if r.faces]
        return out

    def faces(self, ref: b.Faces) -> list[Any]:
        return list(dict.fromkeys(f for r in self.roots(ref) for f in r.faces))

    def face(self, ref: b.Faces) -> Any:
        got = self.faces(ref)
        if len(got) != 1:
            raise Wrong(f"«{ref.text}» son {len(got)} caras y aquí va una.", "Elige una con su número, como side[0], o con un paso «face near […]».")
        return got[0]

    def index(self, face: Any) -> int:
        return next(i for i, f in enumerate(self.body.shape.faces()) if f.is_same(face))

    def edges(self, ref: b.Edges, only: str | None = None) -> list[Any]:
        """Aristas de una cara, entre dos grupos de caras, o todas. `only`: convex o concave."""
        self.need("esas aristas")
        around: dict[Any, list[Any]] = {}
        for f in self.body.shape.faces():
            for e in f.edges():
                around.setdefault(e, []).append(f)
        real, picked = {e: fs for e, fs in around.items() if len(set(fs)) > 1}, {}
        for first, second in ref.of:
            if first is None:
                picked = dict.fromkeys(real)
                break
            a, other = set(self.faces(first)), set(self.faces(second)) if second else None
            mine = [e for e, fs in real.items() if any(f in a and (other is None or any(g in other for g in fs if g != f)) for f in fs)]
            if not mine and second:
                raise Wrong(f"«{first.text}» y «{second.text}» no se tocan.", "Con «a & b» salen las aristas donde se tocan dos caras. Con «a» sola, todas las de a.")
            picked |= dict.fromkeys(mine)
        got = list(picked)
        if only or ref.of[0][0] is None:
            keep = {}
            for e in got:
                bend = self._bend(e, list(dict.fromkeys(around[e])))
                if bend and (only is None or bend == only):
                    keep[e] = None
            got = list(keep)
        if not got:
            raise Wrong(f"«{ref.text}» no da ninguna arista{f' {only}' if only else ''}.", "Con «a & b» las dos caras tienen que tocarse. Con «a» sola salen todas las de a.")
        return got

    def _bend(self, edge: Any, around: list[Any]) -> str | None:
        """convex, concave o None si las caras siguen una en otra sin canto."""
        p = edge.position_at(0.5)
        n, m = (np.array(tuple(f.normal_at(p))) for f in around[:2])
        if float(n @ m) > 0.9995:
            return None
        return "concave" if solid.inside(self.body.shape, np.array(tuple(p)) + 1e-3 * solid._u(n - m)) else "convex"

    def seat(self, a: Any) -> tuple[list[np.ndarray], bool]:
        """Dónde va la forma: una matriz por punto, y si se apoya en una cara de la pieza."""
        turn, on_face, center = self.local[:3, :3], False, None
        if a.on is not None and a.dir is not None:
            raise Wrong("lleva `on` y `dir`: da solo uno.")
        if isinstance(a.on, b.Faces):
            roots, on_face = self.roots(a.on), True
            flat = [f for r in roots for f in r.faces]
            if any(f.geom_type.name != "PLANE" for f in flat):
                raise Wrong(f"«{a.on.text}» no es plana.", "Usa `at` con `dir`, o elige una cara plana.")
            n = solid._u(tuple(flat[0].normal_at()))
            p = np.array(tuple(flat[0].position_at(0.5, 0.5)))
            if any(float(solid._u(tuple(f.normal_at())) @ n) < 1 - 1e-6 or abs(float((np.array(tuple(f.position_at(0.5, 0.5))) - p) @ n)) > 1e-3 for f in flat[1:]):
                raise Wrong(f"«{a.on.text}» son varias caras en planos distintos.", "Elige una, como side[0].")
            center = np.array(roots[0].center)
            center = center - n * float((center - p) @ n)
        elif isinstance(a.on, b.PlaneRef):
            n, center = turn @ np.array(b.PLANES[a.on.name], float), self.p((0, 0, 0))
        else:
            n = self.d(a.dir or (0, 0, 1))
            if a.at is None:
                raise Wrong("falta `at`, el punto donde se pone (o `on`, una cara).", "En el origen: at [0, 0, 0].")
        base = frame(np.zeros(3), n, turn, 0)
        out = []
        for q in a.at or ((0.0, 0.0),):
            if len(q) == 2:
                if center is None:  # Sin cara, [x, y] es sobre la mesa: z = 0
                    out.append((self.p((q[0], q[1], 0.0)), n))
                    continue
                spot = center + base[:3, 0] * q[0] + base[:3, 1] * q[1]
            else:
                spot = self.p(q)
                if center is not None:
                    spot = spot - n * float((spot - center) @ n)
            out.append((spot, n))
        if len(out) > MAX_COPIES:
            raise Wrong(f"son {len(out)} copias: el máximo es {MAX_COPIES}.")
        return [frame(p, n, turn, a.turn) for p, n in out], on_face

    def named(self, step: str, drawn: Drawn, high: float, m: np.ndarray) -> Body:
        """Coloca una forma y pone nombre a sus caras: start, end, sides, side[i], corner[i] y las seis direcciones."""
        faces, seg = drawn.shape.faces(), np.array([p[:2] for p in drawn.segments]) if drawn.segments else None
        names: list[set[str]] = []
        for f in faces:
            if drawn.names is not None:
                names.append(set(drawn.names(f)))
                continue
            c, flat = np.array(tuple(f.center())), f.geom_type.name == "PLANE"
            nz = abs(f.normal_at().Z) if flat else 0.0
            if flat and nz > 0.9999 and high and min(abs(c[2]), abs(c[2] - high)) < 1e-6:
                names.append({"start" if abs(c[2]) < 1e-6 else "end"})
                continue
            mine = {"sides"}
            if seg is not None:
                q = np.array(tuple(f.position_at(0.5, 0.5)))[:2]
                ends = np.roll(seg, -1, axis=0)
                along = np.clip(np.einsum("ij,ij->i", q - seg, ends - seg) / np.maximum(np.einsum("ij,ij->i", ends - seg, ends - seg), 1e-12), 0, 1)
                gap = np.linalg.norm(q - (seg + along[:, None] * (ends - seg)), axis=1)
                mine.add(f"side[{int(gap.argmin())}]" if gap.min() < 1e-5 and flat else f"corner[{int(np.linalg.norm(q - seg, axis=1).argmin())}]")
            names.append(mine)
        whole = np.eye(4)
        whole[:3, :3] = self.local[:3, :3].T @ m[:3, :3]
        ways = [whole[:3, :3] @ np.array(tuple(f.normal_at())) if f.geom_type.name == "PLANE" else None for f in faces]
        for side, way in SIDES.items():
            score = [float(w @ np.array(way)) if w is not None else -1.0 for w in ways]
            best = max(score)
            for i, x in enumerate(score):
                if best >= 0.7 and x > best - 1e-3:
                    names[i].add(side)
        if sum("sides" in x for x in names) == 1:
            next(x for x in names if "sides" in x).add("side")
        table = dict(zip(faces, names, strict=True))
        local = Body(drawn.shape, tuple(Root(frozenset(f"{step}|{n}" for n in table[f]), tuple(float(x) for x in f.center()), (f,)) for f in faces))  # type: ignore[arg-type]
        return moved(local, transform(m))

    def merge(self, bodies: list[Body]) -> Body:
        out = bodies[0]
        for x in bodies[1:]:
            got = combine("add", out, x)
            if got is None:
                raise Wrong("no se pudieron juntar las copias con un resultado fiable.", "Sepáralas o haz que se metan una en otra unas décimas.")
            out = got
        return out

    def many(self, step: str, bodies: list[Body]) -> list[Body]:
        """Con varias copias, cada una se nombra también por su número: patas[1].top."""
        if len(bodies) == 1:
            return bodies
        return [renamed(x, lambda n, k=k: (n, n.replace(f"{step}|", f"{step}|[{k}].", 1))) for k, x in enumerate(bodies)]

    def apply(self, step: str, mode: str, tool: Body) -> float:
        """Suma, resta o deja lo común, y guarda la herramienta para poder copiarla. Devuelve cuánto cambió el volumen."""
        before = self.body.volume
        if self.body.shape is None:
            if mode != "add":
                raise Wrong("aún no hay pieza a la que quitar material.", "Empieza con add.")
            self.body = tool
        else:
            out = combine(mode, self.body, tool)
            if out is None:
                raise Wrong("no se pudo hacer con un resultado fiable.", "Mueve la forma unas centésimas: suele pasar cuando dos superficies solo se tocan por una línea.")
            if out.shape is None:
                raise Wrong("no quedaría nada de la pieza.")
            self.body = out
        change = self.body.volume - before
        if abs(change) < 1e-6:
            raise Wrong("no cambia nada: la forma no toca material nuevo.", "Revisa `at`, `on` y `dir`.")
        self.tools[step] = (*self.tools.get(step, ()), Tool(mode, tool))
        return change

    def legacy(self, call: str, **fields: Any) -> tuple[Any, str]:
        """Usa una operación de las recetas (`retouch/build.py`) sobre la forma actual. Las caras van por su índice."""
        job = _Legacy(old.Exact(self.body.shape), np.linalg.inv(self.local), {}, {}, lambda _: None)
        said = getattr(job, "_" + call)(SimpleNamespace(**fields))
        self.notes += job.notes
        return job.body.shape, said

    # --- El recorrido -------------------------------------------------------------------------------

    def run(self, params: dict[str, Any] | None = None) -> Result:
        scope = Scope()
        known = {x.name for x in self.program.part.body if x.kind == "param"}
        if extra := set(params or {}) - known:
            raise A3DError("param_unknown", f"El diseño no tiene la medida {', '.join(sorted(extra))}.", status=422, hint=f"Tiene: {', '.join(sorted(known)) or 'ninguna'}.")
        self.block(self.program.part, scope, "", params or {}, 0)
        if self.problems:
            raise s.fail(self.problems, "forge_failed")
        if self.body.shape is None:
            raise s.fail([s.Problem(self.program.part.line, "el diseño no crea ninguna pieza.", "Añade al menos un paso «cuerpo = add …».")], "forge_failed")
        if (n := len(self.body.shape.solids())) > 1:
            raise A3DError("broken_apart", f"El diseño deja {n} trozos sueltos.", status=422, hint="Haz que se metan uno en otro unas décimas, o crea una pieza por cada uno. No se ha cambiado nada.")
        self.out.body, self.out.notes = self.body, list(dict.fromkeys(self.notes))
        self.checks(scope)
        return self.out

    def block(self, block: s.Block, scope: Scope, prefix: str, params: dict[str, Any], deep: int) -> None:
        for x in block.body:
            broken = len(self.problems)
            try:
                if x.kind == "param":
                    self.param(x, scope, params, prefix)
                elif x.kind == "let":
                    self.fresh(x.name, scope)
                    scope.values[x.name] = value(x.value, scope)
                elif x.kind == "set" and not prefix:
                    got = value(x.value, Scope(), words=True)
                    if not isinstance(got, str):
                        raise Wrong(f"«{x.word}» lleva una palabra o un texto.")
                    self.out.settings[x.word] = got
                elif x.kind == "step":
                    self.step(x, scope, prefix, deep)
            except Wrong as w:
                self.problems.append(s.Problem(x.line, f"{f'«{x.name}»: ' if x.name else ''}{w.message}", w.hint))
            except A3DError as e:
                if e.code == "forge_failed":
                    raise
                self.problems.append(s.Problem(x.line, f"«{x.name}»: {e.message}", e.hint))
            if len(self.problems) > broken and x.kind != "must":
                # Lo que sigue depende de esto: seguir daría errores falsos. Los fallos de escritura ya salieron todos juntos en el lector.
                return

    def fresh(self, name: str, scope: Scope) -> None:
        if name in scope.values or name in scope.steps or name in scope.skipped or name in scope.drawings:
            raise Wrong("ese nombre ya está usado.", "Cada medida, valor y paso lleva un nombre distinto.")

    def param(self, x: s.Stmt, scope: Scope, given: dict[str, Any], prefix: str) -> None:
        self.fresh(x.name, scope)
        v = value(x.value, scope, words=True)
        if isinstance(v, list) or isinstance(v, bool):
            raise Wrong("un param es un número o una palabra.", "Para puntos y listas usa let.")
        # La unidad en que está escrita: la toma el margen, y en ella se dice y se cambia.
        written = getattr(x.value.a if isinstance(x.value, s.Neg) else x.value, "unit", None)
        low = high = None
        if x.low is not None:
            if not isinstance(v, Q):
                raise Wrong("solo un número tiene mínimo y máximo.")
            low, high = (self._as(value(e, scope), v, written) for e in (x.low, x.high))
            if low.v > high.v:
                raise Wrong(f"el mínimo ({low}) es mayor que el máximo ({high}).")
        options = value(x.options, scope, words=True) if x.options is not None else None
        if x.name in given:
            new = given[x.name]
            v = new if isinstance(new, (Q, str)) else self._as(Q(float(new)), v, written)
        if low is not None and not low.v - 1e-9 <= v.v <= high.v + 1e-9:  # type: ignore[union-attr]
            raise Wrong(f"{v} se sale de su margen, de {low} a {high}.", "Cambia el valor o el margen.")
        if options is not None and not any(o == v for o in options):
            raise Wrong(f"{v} no está entre sus opciones: {', '.join(map(str, options))}.")
        scope.values[x.name] = v
        if not prefix:
            unit = "" if isinstance(v, str) else written or str(v).partition(" ")[2]
            literal = isinstance(x.value.a if isinstance(x.value, s.Neg) else x.value, (s.Num, s.Name, s.Text)) and not (isinstance(x.value, s.Name) and isinstance(v, Q))
            one = lambda q: q if isinstance(q, str) else round(q.v / parse(unit)[0], 9) if written else float(str(q).partition(" ")[0])  # noqa: E731
            self.out.params.append({"name": x.name, "label": x.label or x.name, "value": one(v), "unit": unit, **({"min": one(low), "max": one(high)} if low is not None else {}), **({"options": [one(o) for o in options]} if options else {}), **({} if literal else {"formula": True}), "line": x.line})

    @staticmethod
    def _as(q: Any, like: Any, written: str | None = None) -> Any:
        """Un número suelto toma la unidad del valor al que acompaña: `40 mm in 20..80`."""
        if isinstance(q, Q) and isinstance(like, Q):
            if q.d == NONE and like.d != NONE:
                from .units import KINDS
                unit = written or KINDS.get(like.d, ("", ""))[1]
                return Q(q.v * (parse(unit)[0] if unit else 1), like.d)
            if q.d != like.d:
                raise Wrong(f"{q} no es {kind(like.d)}.")
        return q

    def step(self, x: s.Stmt, scope: Scope, prefix: str, deep: int) -> None:
        self.fresh(x.name, scope)
        if x.when is not None:
            yes = value(x.when, scope)
            if not isinstance(yes, bool):
                raise Wrong("«when» lleva una comparación, como alto > 50 mm.")
            if not yes:
                scope.skipped.add(x.name)
                self.out.skipped.append(prefix + x.name)
                return
        self.count += 1
        if self.count > MAX_STEPS:
            raise Wrong(f"el diseño pasa de {MAX_STEPS} pasos.")
        if time.monotonic() - self.start > SECONDS:
            raise Wrong(f"el diseño lleva más de {SECONDS} s.", "Quita copias o roscas talladas mientras lo ajustas.")
        full = prefix + x.name
        if x.word in self.program.components:
            return self.component(x, scope, full, deep)
        entry, terms, fields = self._entry(x, scope)
        a = b.bind(x.word, terms, fields, scope, entry.example)
        # La clave lleva los valores ya calculados: una medida que este paso no usa no lo invalida.
        self.key = hashlib.sha1(repr((self.key, full, x.word, entry.name, sorted(vars(a).items(), key=lambda kv: kv[0]), self.local.round(9).tolist())).encode()).hexdigest()
        before = self.body.volume
        if (hit := self.cache.get(self.key)) is not None:
            self.body, self.tools = hit.body, dict(hit.tools)
            self.notes += hit.notes
            said = hit.said
            if entry.group == "draw":
                scope.drawings[x.name] = hit.drawing
            self.out.reused += 1
        else:
            had = len(self.notes)
            if entry.group == "draw":
                said = self._draw(entry, x.name, prefix, full, scope, a)
            else:
                run: Callable[..., str] = OPS[x.word].run
                said = run(self, full, a, entry) if entry.group == "shape" else run(self, full, a)
            self.cache.put(self.key, State(self.body, tuple(self.tools.items()), said, tuple(self.notes[had:]), scope.drawings.get(x.name)))
        if entry.group != "draw":
            scope.steps[x.name] = full
        self.out.steps.append({"name": full, "op": x.word, "line": x.line, "text": said, "volume_change_mm3": round(self.body.volume - before, 2)})

    def _draw(self, entry: Entry, name: str, prefix: str, full: str, scope: Scope, a: Any) -> str:
        """Un dibujo plano no cambia la pieza: se guarda con su nombre para los pasos que lo usan."""
        drawing, said = entry.run(self, full, a)
        if not isinstance(drawing, Drawing):
            raise Wrong("esa operación de dibujo no ha dado un dibujo.")
        scope.drawings[name] = drawing
        return said

    def _entry(self, x: s.Stmt, scope: Scope) -> tuple[Entry, list[Any], tuple[Field, ...]]:
        """La operación y sus campos. add, cut y keep toman además los de la forma que sigue."""
        if (draw := DRAWS.get(x.word)) is not None:
            return draw, x.terms, draw.fields
        op = OPS.get(x.word)
        if op is None:
            if x.word in SHAPES:
                raise Wrong(f"«{x.word}» es una forma: di si se suma o se quita.", f"Ejemplo: {SHAPES[x.word].example}")
            raise Wrong(f"no existe la operación «{x.word}».{close(x.word, [*OPS, *self.program.components])}", f"Hay: {', '.join(OPS)}." + (f" Componentes: {', '.join(self.program.components)}." if self.program.components else ""))
        if x.word not in ("add", "cut", "keep"):
            return op, x.terms, op.fields
        first = x.terms[0] if x.terms else None
        if isinstance(first, s.Name) and first.id in scope.skipped:
            raise Wrong(f"«{first.id}» no se ha hecho: su condición «when» no se cumple.", "Pon la misma condición a los pasos que dependen de él.")
        shape = SHAPES.get(first.id) if isinstance(first, s.Name) else None
        if shape is None and isinstance(first, s.Name) and first.id in scope.drawings:
            from .ops.draw import entry_for

            shape = entry_for(first.id)
            return shape, x.terms, shape.fields + op.fields
        if shape is None:
            said = s.show(first) if first is not None else "nada"
            drawings = f" Dibujos: {', '.join(scope.drawings)}." if scope.drawings else ""
            raise Wrong(f"tras «{x.word}» va una forma, no «{said}».{close(said, SHAPES)}", f"Hay: {', '.join(SHAPES)}.{drawings}")
        return shape, x.terms[1:], shape.fields + op.fields

    def component(self, x: s.Stmt, scope: Scope, full: str, deep: int) -> None:
        """Un componente es un trozo de diseño con sus medidas. Se coloca como una forma y sus pasos se nombran con punto: tapa.cuerpo.top."""
        block = self.program.components[x.word]
        if deep >= MAX_NEST:
            raise Wrong(f"hay más de {MAX_NEST} componentes metidos uno en otro.", "Un componente no puede usarse a sí mismo.")
        places, own = {f.name: f for f in PLACE}, {p.name for p in block.params}
        placed: list[Any] = []
        inner = Scope()
        for p in block.params:
            inner.values[p.name] = value(p.value, inner, words=True)
        i = 0
        while i < len(x.terms):
            t = x.terms[i]
            if not isinstance(t, s.Name) or t.id not in {*own, *places} or i + 1 >= len(x.terms):
                raise Wrong(f"«{x.word}» no sabe qué hacer con «{s.show(t)}».{close(s.show(t), [*own, *places])}", f"Medidas: {', '.join(sorted(own)) or 'ninguna'}. Sitio: {', '.join(places)}.")
            if t.id in own:
                was, new = inner.values[t.id], value(x.terms[i + 1], scope, words=True)
                if type(was) is not type(new):
                    raise Wrong(f"en «{t.id}» va algo como {was}.")
                if isinstance(new, Q) and new.d != was.d and not (new.v == 0 and new.d == NONE):
                    raise Wrong(f"en «{t.id}» va {kind(was.d)}, no {kind(new.d)} ({new}).")
                inner.values[t.id] = new
            else:
                placed += [t, x.terms[i + 1]]
            i += 2
        a = b.bind(x.word, placed, PLACE, scope, f"{x.name} = {x.word} at [0, 0, 0]")
        if a.at is None and a.on is None:
            a.at = ((0.0, 0.0, 0.0),)
        where, _ = self.seat(a)
        if len(where) > 1:
            raise Wrong("un componente va en un solo sitio.", "Colócalo una vez y cópialo con repeat, spin o mirror.")
        keep, m = self.local, where[0].copy()
        m[:3, 3] += m[:3, 2] * a.lift
        had = len(self.problems)
        self.local = m
        try:
            self.block(block, inner, full + ".", {}, deep + 1)
        finally:
            self.local = keep
        if len(self.problems) > had:
            p = self.problems[-1]
            self.problems[-1] = s.Problem(x.line, f"«{x.name}» usa «{x.word}» y falla en su línea {p.line}: {p.message}", p.hint)
            raise s.fail(self.problems, "forge_failed")
        scope.steps[x.name] = full
        for n, f in inner.steps.items():
            scope.steps[f"{x.name}.{n}"] = f

    def checks(self, scope: Scope) -> None:
        """Los `must`: se dicen todos, cumplan o no. No impiden crear la pieza."""
        rules = [x for x in self.program.part.body if x.kind == "must"]
        if not rules:
            return
        lo, hi = self.box()
        volume, density = self.body.volume, self.out.settings.get("density")
        facts: dict[str, Any] = {"volume": Q(volume, (3, 0, 0, 0)), "area": Q(float(self.body.shape.area), (2, 0, 0, 0)), "size": {k: Q(float(hi[i] - lo[i]), LENGTH) for i, k in enumerate("xyz")}}
        if density is not None:
            facts["mass"] = Q(volume * float(density) * 1e-6, MASS)
        inner = Scope({**facts, **scope.values}, scope.steps)
        for x in rules:
            try:
                ok = value(x.value, inner)
                if not isinstance(ok, bool):
                    raise Wrong("«must» lleva una comparación, como mass < 60 g.")
                sides = [value(e, inner) for e in (x.value.a, x.value.b)] if isinstance(x.value, s.Bin) else []
                self.out.checks.append({"line": x.line, "rule": s.show(x.value), "ok": ok, "value": str(sides[0]) if sides else str(ok), **({"why": x.label} if x.label else {})})
            except Wrong as w:
                hint = "Para usar mass, pon antes el material: material petg." if "«mass»" in w.message else w.hint or "Se puede medir volume, area, mass, size.x, size.y y size.z."
                raise s.fail([s.Problem(x.line, w.message, hint)], "forge_failed") from None


class _Legacy(old.Run):
    def face(self, ref: Any) -> int:
        return ref if isinstance(ref, int) else super().face(ref)


def transform(m: np.ndarray) -> gp_Trsf:
    return Plane(origin=tuple(m[:3, 3]), x_dir=tuple(m[:3, 0]), z_dir=tuple(m[:3, 2])).location.wrapped.Transformation()


def make(source: str, params: dict[str, Any] | None = None, original: Any = None, density: Callable[[str], float] | None = None, cache: Cache | None = None, quick: bool = False) -> Result:
    """Texto → pieza. `density` da los kg/m³ de un material, para los `must` de masa. `original` es la forma de un STEP para `import original`."""
    from . import ops  # noqa: F401  Al cargarse, las operaciones se registran solas

    program = s.parse(source)
    e = Engine(program, original, cache, quick)
    material = next((x for x in program.part.body if x.kind == "set" and x.word == "material"), None)
    if material is not None and density is not None:
        e.out.settings["density"] = str(density(str(getattr(material.value, "id", getattr(material.value, "value", "")))))
    out = e.run(params)
    out.settings.pop("density", None)
    return out


__all__ = ["Drawn", "Engine", "Result", "Shape", "make"]
