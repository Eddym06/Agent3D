"""Piezas de un conjunto hechas a la vez, en unos pocos procesos que ya están abiertos.

El núcleo de CAD no deja que dos hilos trabajen a la vez, así que hacen falta procesos. Cada uno hace los pasos de una pieza y devuelve lo mismo que se
habría guardado aquí; el diseño se recorre después en su orden, como siempre, y se los encuentra hechos. Por eso los nombres de las caras, los avisos y
los errores son los mismos se reparta o no: una pieza que un ayudante no pueda hacer se hace aquí. Arrancan solo si hay trabajo para compensar lo que
tardan, se piden según la memoria que quede y se cierran solos.
"""

from __future__ import annotations

import importlib
import io
import logging
import os
import pickle
import queue
import sys
import threading
import time
import types
from collections import OrderedDict, deque
from collections.abc import Iterator
from pathlib import Path
from typing import Any

log = logging.getLogger("agent3d.forge")
HERE = Path(__file__).resolve()
SLOW = {"gear": 12.0, "thread": 10.0, "text": 8.0, "loft": 4.0, "coil": 8.0, "sweep": 4.0, "tube": 3.0, "strand": 6.0, "round": 2.0, "hole": 2.0, "relief": 8.0, "insert": 6.0}  # En pasos sencillos
SCULPT = 60.0
STEP = 0.012  # Segundos de un paso sencillo
COLD, WARM = 2.5, 0.35  # Desde cuántos segundos de trabajo compensa, sin ayudantes abiertos y con ellos
PATIENCE = 120.0  # Segundos sin respuesta para dar por colgado a un ayudante: lo suyo se hace en casa
EACH = 0.35  # GB que ocupa cada ayudante
MAX = min(4, max(1, (os.cpu_count() or 2) // 4))


# --- Llevar formas de un proceso a otro -------------------------------------------------------------


class _Writer(pickle.Pickler):
    """Aparta las formas del núcleo y las escribe juntas: así siguen compartiendo sus caras, y una cara nombrada sigue siendo la de su sólido."""

    def __init__(self, to: io.BytesIO) -> None:
        super().__init__(to, protocol=5)
        self.shapes: list[Any] = []
        self.known: dict[int, int] = {}
        from nanocct.TopoDS import TopoDS_Shape

        self.kind = TopoDS_Shape

    def persistent_id(self, obj: Any) -> Any:
        if not isinstance(obj, self.kind):  # se pregunta por cada objeto: cientos de miles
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
    from ...core.geometry import write_shapes

    main = io.BytesIO()
    writer = _Writer(main)
    writer.dump(what)
    return main.getvalue(), write_shapes(writer.shapes)


def unpack(got: tuple[bytes, bytes]) -> Any:
    from ...core.geometry import read_shapes

    return _Reader(io.BytesIO(got[0]), read_shapes(got[1])).load()


# --- El disco ---------------------------------------------------------------------------------------

CLAY = "barro"  # Con esta clave viajan las formas esculpidas ya trianguladas
DEAR = 0.25  # Segundos: un paso más barato se repite antes que ir al disco


def _glue(parts: tuple[bytes, bytes]) -> bytes:
    return len(parts[0]).to_bytes(8, "little") + parts[0] + parts[1]


def _cut(raw: bytes) -> tuple[bytes, bytes]:
    size = int.from_bytes(raw[:8], "little")
    return raw[8:8 + size], raw[8 + size:]


def shelve(shelf: Any, key: str, state: Any, took: float) -> None:
    """Guarda un paso que costó mucho, como una rosca o un engranaje: en otra sesión no se repite."""
    if shelf is None or took < DEAR:
        return
    try:
        shelf.put(shelf.name("step", key), _glue(pack(state)))
    except Exception:
        log.debug("Este paso no se puede guardar en disco", exc_info=True)


def fetch(shelf: Any, key: str) -> Any:
    if shelf is None:
        return None
    try:
        name = shelf.name("step", key)
        return unpack(_cut(raw)) if (raw := shelf.get(name)) else None
    except Exception:
        log.warning("Un paso guardado no se pudo leer; se vuelve a hacer", exc_info=True)
        return None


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
            from ...core import memory

            HELPERS = _helpers()
            memory.cleaners.append(HELPERS.clear)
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

    def __init__(self, tasks: OrderedDict[str, Any], names: dict[str, str], cache: Any, count: int) -> None:
        self.names = names  # Cómo se llama cada pieza en el disco
        self.here: dict[str, list[str]] = {}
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
                with pool.watch(proc, PATIENCE):
                    pickle.load(proc.stdout)  # noqa: S301 - Avisa de que ya ha arrancado; hasta entonces no se le aparta nada
                proc.a3d_ready = True
            while True:
                while len(sent) < 2 and (names := self._next()):  # Uno en marcha y otro esperando: así no se queda parado
                    sent.append(names)
                    with pool.watch(proc, PATIENCE):
                        pickle.dump([self.tasks[n] for n in names], proc.stdin, protocol=5)
                        proc.stdin.flush()
                if not sent:
                    break
                with pool.watch(proc, PATIENCE):
                    got = pickle.load(proc.stdout)  # noqa: S301 - lo escribe este mismo archivo
                for n, one in zip(sent[0], got, strict=True):
                    if one is not None:
                        parts, firm = one
                        _take_in(self.cache, parts)
                        self.made += 1
                        if firm and self.cache.shelf is not None:
                            self.cache.shelf.put(self.names[n], _glue(parts))
                    self.done[n].set()
                sent.popleft()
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

    def made_here(self, name: str, keys: list[str]) -> None:
        if name in self.tasks:
            self.here[name] = list(keys)

    def close(self) -> None:
        with self.lock:
            self.stop = True
        if self.cache.shelf is not None and self.here:
            threading.Thread(target=self._keep, daemon=True).start()

    def _keep(self) -> None:
        """Las que se hicieron aquí también van al disco, sin hacer esperar a nadie."""
        for name, keys in self.here.items():
            with self.cache.lock:
                states = {k: self.cache.data[k] for k in keys if k in self.cache.data}
            try:
                if len(states) == len(keys):
                    self.cache.shelf.put(self.names[name], _glue(pack(states)))
            except Exception:
                log.debug("Una pieza no se puede guardar en disco", exc_info=True)
            time.sleep(0.002)


def _take_in(cache: Any, parts: tuple[bytes, bytes]) -> None:
    states = unpack(parts)
    if made := states.pop(CLAY, None):
        from .ops import sculpt

        sculpt.remember(made)
    for key, state in states.items():
        cache.put(key, state, fresh=True)


def share(program: Any, pieces: list[Any], common: dict[str, Any], settings: dict[str, str], cache: Any, quick: bool = False) -> Crew | None:
    """Reparte las piezas que no dependen de otras, si compensa. None si es más rápido hacerlas aquí."""
    if MAX < 2 or os.environ.get("AGENT3D_BUILDERS") == "0" or len(pieces) < 3:
        return None
    from ...core import memory
    from . import syntax
    from .registry import ASSEMBLY_OPS, SCULPTS

    alone = {k: v for k, v in program.components.items()}
    inside = {w for b in alone.values() for w in _words(b)}
    never = ({"import"} | set(ASSEMBLY_OPS)) - {"mount"}  # Miran otra pieza
    if inside & never:
        return None
    tasks: OrderedDict[str, Any] = OrderedDict()
    names: dict[str, str] = {}
    costs: dict[str, float] = {}
    work, heaviest = 0.0, 0.0
    shown = repr((sorted(settings.items()), sorted((k, v.text or repr(v)) for k, v in alone.items())))
    for block in pieces:
        words = _words(block)
        if not block.text or block.mirror or set(words) & never:
            continue
        used = syntax.names([[x.terms, x.value, x.when, x.low, x.high, x.options] for x in block.body])
        mine = {k: v for k, v in common.items() if k in used}
        # Sin su nombre: dos piezas con el mismo contenido se hacen una vez, y la segunda la encuentra hecha
        key = (block.text[block.text.find("{") :], repr(sorted(mine.items(), key=lambda kv: kv[0])), shown)
        if key in cache.seen:
            continue
        cache.seen.add(key)
        if cache.shelf is not None:
            names[block.name] = cache.shelf.name("piece", key)
        cost = STEP * sum(SLOW.get(w, SCULPT if w in SCULPTS else 1.0) for w in words) * (1 + len(inside))
        costs[block.name] = cost
        work, heaviest = work + cost, max(heaviest, cost)
        tasks[block.name] = (alone, block, mine, settings, quick or not set(words) & set(SCULPTS))
    if cache.shelf is not None and tasks:
        there = cache.shelf.known(list(names.values()))
        for name in [n for n in tasks if names[n] in there]:
            try:
                if (raw := cache.shelf.get(names[name])) is not None:
                    _take_in(cache, _cut(raw))
                    work -= costs[name]
                    del tasks[name]
            except Exception:
                log.warning("Una pieza guardada no se pudo leer; se vuelve a hacer", exc_info=True)
    ready = HELPERS is not None and bool(HELPERS.idle)
    if len(tasks) < 2 or work - heaviest < (WARM if ready else COLD):
        return None
    left = memory.free()
    count = min(MAX, len(tasks) - 1, int(((left if left is not None else 4.0) - 1.5) / EACH) + (len(HELPERS.idle) if ready else 0))
    return Crew(tasks, names, cache, count) if count > 0 else None


def errands(target: str, items: list[Any], seconds: float, count: int | None = None, each: float = EACH) -> Iterator[tuple[int, Any]] | None:
    """Encarga a los ayudantes una función del programa («módulo:función») con cada cosa, y va dando (cuál, resultado) según llegan; None en lo que
    falle. `seconds` es lo que cuesta cada una y `each`, los GB que ocupa un ayudante con ella. None si es más rápido hacerlo aquí o no hay memoria."""
    if MAX < 2 or os.environ.get("AGENT3D_BUILDERS") == "0" or len(items) < 2:
        return None
    from ...core import memory

    pool = helpers()
    ready = len(pool.idle)
    if len(items) * seconds < (WARM if ready else COLD):
        return None
    left = memory.free()
    many = min(count or MAX, len(items), int(((left if left is not None else 4.0) - 1.5 + ready * EACH) / each))
    return _errands(pool, target, items, seconds, many) if many > 0 else None


def _errands(pool: Any, target: str, items: list[Any], seconds: float, many: int) -> Iterator[tuple[int, Any]]:
    size = max(1, min(int(0.5 / max(seconds, 1e-3)), -(-len(items) // (2 * many))))
    packs: deque[list[int]] = deque(list(range(k, min(k + size, len(items)))) for k in range(0, len(items), size))
    out: queue.Queue[Any] = queue.Queue()

    def serve() -> None:
        proc = None
        try:
            proc = pool.take()
            if not getattr(proc, "a3d_ready", False):
                with pool.watch(proc, PATIENCE):
                    pickle.load(proc.stdout)  # noqa: S301 - avisa de que ya ha arrancado
                proc.a3d_ready = True
            while True:
                try:
                    mine = packs.popleft()
                except IndexError:
                    break
                try:
                    with pool.watch(proc, PATIENCE + 20 * seconds * len(mine)):
                        pickle.dump((target, [items[i] for i in mine]), proc.stdin, protocol=5)
                        proc.stdin.flush()
                        got = pickle.load(proc.stdout)  # noqa: S301 - lo escribe este mismo archivo
                except Exception:
                    out.put([(i, None) for i in mine])
                    raise
                out.put(list(zip(mine, got, strict=True)))
            pool.give(proc)
        except Exception:
            log.debug("Un ayudante no pudo con su encargo", exc_info=True)
            if proc is not None:
                pool.drop(proc)
        finally:
            out.put(None)

    try:
        for _ in range(many):
            threading.Thread(target=serve, daemon=True).start()
        while many:
            if (got := out.get()) is None:
                many -= 1
            else:
                yield from got
        for pack_ in packs:  # Si se cayeron todos
            yield from ((i, None) for i in pack_)
    finally:
        packs.clear()  # Quien lo pidió ya no espera: que no empiecen más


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


def _build(engine: Any, syntax: Any, geometry: Any, tasks: list[Any]) -> list[Any]:
    from .ops import sculpt

    done: list[Any] = []
    for components, block, common, settings, quick in tasks:
        cache = engine.Cache()
        e, scope = engine.piece_engine(syntax.Program(1, block, components), block, engine.Scope(values=dict(common)), settings, None, cache, quick)
        try:
            sculpt._MADE.clear()
            e.block(block, scope, "", {}, 0)
            if e.body.clay is not None and not e.problems:
                e._solidify()
        except Exception:
            done.append(None)  # Falla o no se puede aquí: que la haga quien pregunta, y dé su aviso
            continue
        body = e.body
        if not e.problems and body.shape is not None and not body.mesh and body.clay is None:
            geometry.prepare(body.shape)
        try:
            done.append((pack(dict(cache.data) | ({CLAY: dict(sculpt._MADE)} if sculpt._MADE else {})), e.firm) if not e.problems else None)
        except Exception:
            done.append(None)
    return done


def _errand(target: str, items: list[Any]) -> list[Any]:
    module, name = target.split(":")
    do = getattr(importlib.import_module(module), name)
    out = []
    for x in items:
        try:
            out.append(do(x))
        except Exception:
            out.append(None)
    return out


def _work() -> None:
    to = sys.stdout.buffer
    sys.stdout = sys.stderr  # Nada de lo que escriba el núcleo puede mezclarse con las respuestas
    _light()
    from agent3d.core import geometry
    from agent3d.plugins.forge import engine, ops, syntax  # noqa: F401  ops registra las operaciones
    from agent3d.plugins.forge.builders import _build as build
    from agent3d.plugins.forge.builders import _errand as errand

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
        job = asked.get()
        pickle.dump(errand(*job) if isinstance(job, tuple) else build(engine, syntax, geometry, job), to, protocol=5)
        to.flush()


if __name__ == "__main__":
    _work()
