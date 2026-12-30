"""Piezas de un conjunto hechas a la vez, en unos pocos procesos que ya están abiertos.

El núcleo de CAD no deja que dos hilos trabajen a la vez, así que hacen falta procesos. Cada uno hace los pasos de una pieza y devuelve lo mismo que se
habría guardado aquí; el diseño se recorre después en su orden, como siempre, y se los encuentra hechos. Por eso los nombres de las caras, los avisos y
los errores son los mismos se reparta o no: una pieza que un ayudante no pueda hacer se hace aquí. Arrancan solo si hay trabajo para compensar lo que
tardan, se piden según la memoria que quede y se cierran solos.
"""

from __future__ import annotations

import io
import os
import pickle
import queue
import sys
import threading
import types
from collections import OrderedDict, deque
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve()
SLOW = {"gear": 12.0, "thread": 10.0, "text": 8.0, "loft": 4.0, "coil": 8.0, "sweep": 4.0, "tube": 3.0, "round": 2.0, "hole": 2.0, "relief": 8.0, "insert": 6.0}  # En pasos sencillos
STEP = 0.012  # Segundos de un paso sencillo
COLD, WARM = 2.5, 0.35  # Desde cuántos segundos de trabajo compensa, sin ayudantes abiertos y con ellos
EACH = 0.35  # GB que ocupa cada ayudante
MAX = min(4, max(1, (os.cpu_count() or 2) // 4))


# --- Llevar formas de un proceso a otro -------------------------------------------------------------


class _Writer(pickle.Pickler):
    """Aparta las formas del núcleo y las escribe juntas: así siguen compartiendo sus caras, y una cara nombrada sigue siendo la de su sólido."""

    def __init__(self, to: io.BytesIO) -> None:
        super().__init__(to, protocol=5)
        self.shapes: list[Any] = []
        self.known: dict[int, int] = {}

    def persistent_id(self, obj: Any) -> Any:
        from nanocct.TopoDS import TopoDS_Shape

        if not isinstance(obj, TopoDS_Shape):
            return None
        if id(obj) not in self.known:
            self.known[id(obj)] = len(self.shapes)
            self.shapes.append(obj)
        return self.known[id(obj)]

    def reducer_override(self, obj: Any) -> Any:
        from build123d import BoundBox

        if isinstance(obj, BoundBox):
            return _box, (tuple(obj.min), tuple(obj.max))
        if type(obj).__module__.startswith("nanocct"):
            raise pickle.PicklingError(f"{type(obj).__name__} no se lleva a otro proceso")
        return NotImplemented


class _Reader(pickle.Unpickler):
    def __init__(self, of: io.BytesIO, shapes: list[Any]) -> None:
        super().__init__(of)
        self.shapes = shapes

    def persistent_load(self, pid: Any) -> Any:
        return self.shapes[pid]


def _box(low: tuple[float, ...], high: tuple[float, ...]) -> Any:
    from build123d import BoundBox
    from nanocct.Bnd import Bnd_Box

    box = Bnd_Box()
    box.SetGap(0.0)
    box.Update(*low, *high)
    return BoundBox(box)


def pack(what: Any) -> tuple[bytes, bytes]:
    from nanocct.BinTools import BinTools, BinTools_FormatVersion
    from nanocct.BRep import BRep_Builder
    from nanocct.TopoDS import TopoDS_Compound

    main = io.BytesIO()
    writer = _Writer(main)
    writer.dump(what)
    b, all_ = BRep_Builder(), TopoDS_Compound()
    b.MakeCompound(all_)
    for s in writer.shapes:
        b.Add(all_, s)
    return main.getvalue(), BinTools.Write_s(all_, False, False, BinTools_FormatVersion.BinTools_FormatVersion_VERSION_4)  # Sin mallas


def unpack(got: tuple[bytes, bytes]) -> Any:
    from build123d.topology.utils import downcast
    from nanocct.BinTools import BinTools
    from nanocct.TopoDS import TopoDS_Iterator, TopoDS_Shape

    all_, shapes = TopoDS_Shape(), []
    BinTools.Read_s(all_, io.BytesIO(got[1]))
    it = TopoDS_Iterator(all_)
    while it.More():
        shapes.append(downcast(it.Value().Oriented(it.Value().Orientation())))
        it.Next()
    return _Reader(io.BytesIO(got[0]), shapes).load()


# --- Los procesos -----------------------------------------------------------------------------------


def _helpers() -> Any:
    from .sweep import Helpers

    return Helpers([sys.executable, str(HERE)], MAX)


HELPERS: Any = None
_start = threading.Lock()


def helpers() -> Any:
    global HELPERS
    with _start:
        if HELPERS is None:
            HELPERS = _helpers()
    return HELPERS


class Seen:
    """Las piezas ya hechas, por su texto y las medidas comunes que usan: al cambiar una, las demás no se vuelven a encargar."""

    def __init__(self, size: int = 5000) -> None:
        self.size, self.data = size, OrderedDict()  # type: ignore[var-annotated]

    def __contains__(self, key: Any) -> bool:
        return key in self.data

    def add(self, key: Any) -> None:
        self.data[key] = None
        while len(self.data) > self.size:
            self.data.popitem(last=False)


def _words(block: Any) -> list[str]:
    out = []
    for x in block.body:
        if x.kind == "step":
            out.append(x.word)
            out += [i for t in x.terms[:1] if (i := getattr(t, "id", None))]
    return out


class Crew:
    """Reparte piezas mientras quien la abre hace las suyas: uno empieza por el principio y los ayudantes por el final."""

    def __init__(self, tasks: OrderedDict[str, Any], cache: Any, count: int) -> None:
        self.tasks, self.cache, self.count = tasks, cache, count
        self.left = list(tasks)
        self.done = {n: threading.Event() for n in tasks}
        self.stop, self.lock, self.made = False, threading.Lock(), 0
        for _ in range(count):
            threading.Thread(target=self._serve, daemon=True).start()

    def _next(self) -> list[str]:
        """Un puñado de piezas del final. Van varias juntas porque cada ida y vuelta espera a que el núcleo suelte el turno; menos según se acaban."""
        with self.lock:
            if self.stop or not self.left:
                return []
            size = max(1, min(12, len(self.left) // (3 * self.count)))
            names, self.left = self.left[-size:][::-1], self.left[:-size]
            return names

    def _serve(self) -> None:
        pool = helpers()
        proc, sane = None, False
        sent: deque[list[str]] = deque()
        try:
            proc = pool.take()
            if not getattr(proc, "a3d_ready", False):
                pickle.load(proc.stdout)  # noqa: S301 - Avisa de que ya ha arrancado; hasta entonces no se le aparta nada
                proc.a3d_ready = True
            while True:
                while len(sent) < 2 and (names := self._next()):  # Uno en marcha y otro esperando: así no se queda parado
                    sent.append(names)
                    pickle.dump([self.tasks[n] for n in names], proc.stdin, protocol=5)
                    proc.stdin.flush()
                if not sent:
                    break
                got = pickle.load(proc.stdout)  # noqa: S301 - lo escribe este mismo archivo
                if got is not None:
                    for key, state in unpack(got).items():
                        self.cache.put(key, state, fresh=True)
                    self.made += len(sent[0])
                for n in sent.popleft():
                    self.done[n].set()
            sane = True
        except Exception:  # Lo que no se pudo traer se hace en casa
            sane = False
        finally:
            for names in sent:
                for n in names:
                    self.done[n].set()
            if proc is not None:
                (pool.give if sane else pool.drop)(proc)

    def wait(self, name: str) -> None:
        """Espera a esa pieza si la está haciendo un ayudante; si nadie la ha cogido, la hace quien pregunta."""
        if name not in self.done:
            return
        with self.lock:
            if name in self.left:
                self.left.remove(name)
                return
        self.done[name].wait()

    def close(self) -> None:
        with self.lock:
            self.stop = True


def share(program: Any, pieces: list[Any], common: dict[str, Any], settings: dict[str, str], cache: Any) -> Crew | None:
    """Reparte las piezas que no dependen de otras, si compensa. None si es más rápido hacerlas aquí."""
    if MAX < 2 or os.environ.get("AGENT3D_BUILDERS") == "0" or len(pieces) < 3:
        return None
    from ...core import memory
    from . import syntax
    from .registry import ASSEMBLY_OPS, SCULPTS

    alone = {k: v for k, v in program.components.items()}
    inside = {w for b in alone.values() for w in _words(b)}
    never = ({"import", "blob", "carve"} | set(SCULPTS) | set(ASSEMBLY_OPS)) - {"mount"}  # Miran otra pieza o dan una malla
    if inside & never:
        return None
    tasks: OrderedDict[str, Any] = OrderedDict()
    work, heaviest = 0.0, 0.0
    shown = repr((sorted(settings.items()), sorted((k, v.text or repr(v)) for k, v in alone.items())))
    for block in pieces:
        words = _words(block)
        if not block.text or set(words) & never:
            continue
        used = syntax.names([[x.terms, x.value, x.when, x.low, x.high, x.options] for x in block.body])
        mine = {k: v for k, v in common.items() if k in used}
        key = (block.name, block.text, repr(sorted(mine.items(), key=lambda kv: kv[0])), shown)
        if key in cache.seen:
            continue
        cache.seen.add(key)
        cost = STEP * sum(SLOW.get(w, 1.0) for w in words) * (1 + len(inside))
        work, heaviest = work + cost, max(heaviest, cost)
        tasks[block.name] = (alone, block, mine, settings)
    ready = HELPERS is not None and bool(HELPERS.idle)
    if len(tasks) < 2 or work - heaviest < (WARM if ready else COLD):
        return None
    left = memory.free()
    count = min(MAX, len(tasks) - 1, int(((left if left is not None else 4.0) - 1.5) / EACH) + (len(HELPERS.idle) if ready else 0))
    return Crew(tasks, cache, count) if count > 0 else None


# --- Lo que hace cada proceso -----------------------------------------------------------------------


def _light() -> None:
    """Carga solo el motor de ForgeDown: los paquetes de alrededor traen el servidor y la física, que aquí no se usan."""
    root = HERE.parents[2]
    sys.path.insert(0, str(root.parent))
    import agent3d.core  # noqa: F401

    for name in ("plugins", "plugins.forge", "plugins.retouch", "plugins.importer", "plugins.measure", "plugins.motion"):
        module = types.ModuleType(f"agent3d.{name}")
        module.__path__ = [str(root / name.replace(".", "/"))]
        sys.modules[f"agent3d.{name}"] = module


def _build(engine: Any, syntax: Any, geometry: Any, tasks: list[Any]) -> tuple[bytes, bytes] | None:
    done: dict[str, Any] = {}
    for components, block, common, settings in tasks:
        cache = engine.Cache()
        e, scope = engine.piece_engine(syntax.Program(1, block, components), block, engine.Scope(values=dict(common)), settings, None, cache, True)
        try:
            e.block(block, scope, "", {}, 0)
        except Exception:
            continue  # Falla o no se puede aquí: que la haga quien pregunta, y dé su aviso
        body = e.body
        if not e.problems and body.shape is not None and not body.mesh and body.clay is None:
            geometry.prepare(body.shape)
        done.update(cache.data)
    try:
        return pack(done)
    except Exception:
        return None


def _work() -> None:
    to = sys.stdout.buffer
    sys.stdout = sys.stderr  # Nada de lo que escriba el núcleo puede mezclarse con las respuestas
    _light()
    from agent3d.core import geometry
    from agent3d.plugins.forge import engine, ops, syntax  # noqa: F401  ops registra las operaciones
    from agent3d.plugins.forge.builders import _build as build

    pickle.dump("listo", to, protocol=5)
    to.flush()
    asked: queue.Queue[Any] = queue.Queue()

    def read() -> None:  # Aparte: si no se leyera mientras se trabaja, los dos lados podrían quedarse esperando a que el otro vacíe su tubería
        try:
            while True:
                asked.put(pickle.load(sys.stdin.buffer))  # noqa: S301 - lo manda Agent3D
        except Exception:
            os._exit(0)  # Agent3D ya no está: no hay a quién contestar

    threading.Thread(target=read, daemon=True).start()
    while True:
        pickle.dump(build(engine, syntax, geometry, asked.get()), to, protocol=5)
        to.flush()


if __name__ == "__main__":
    _work()
