"""Cuánta memoria queda, mirada antes de empezar un cálculo grande.

Agent3D no aparta memoria de antemano: la pide según trabaja. Si no queda, un cálculo largo moría a medias o el equipo entero se arrastraba. Aquí
cada cálculo grande dice cuánto va a pedir. Si cabe, sigue; si la tiene otro cálculo, espera su turno; si no cabe ni así, se niega antes de empezar y dice cuánto falta.

Además aprende: mide lo que pide cada trabajo, él y los programas que lanza, y lo apunta en el equipo por comando y tamaño del caso. La primera vez vale la
estimación prudente de quien lo calcula; después, lo medido.
"""

from __future__ import annotations

import contextlib
import ctypes
import gc
import json
import math
import os
import threading
import time
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

from .errors import A3DError

GB = 1024**3
SPARE = 0.5  # GB que se dejan para lo demás
SMALL = 0.25  # GB: por debajo no merece la pena mirar
cleaners: list[Callable[[], None]] = []  # Lo guardado que se puede volver a calcular
_lock = threading.Lock()
_taken: dict[int, float] = {}


class _Status(ctypes.Structure):
    _fields_ = [("length", ctypes.c_ulong), ("load", ctypes.c_ulong), *((n, ctypes.c_ulonglong) for n in ("total", "free", "total_page", "free_page", "total_virtual", "free_virtual", "extended"))]


def free() -> float | None:
    """GB que un programa puede pedir ahora sin que el equipo se arrastre; None si no se sabe."""
    if os.name == "nt":
        s = _Status(length=ctypes.sizeof(_Status))
        # Windows niega memoria al llegar al límite de compromiso aunque quede RAM; y con RAM de menos, va al disco
        return min(s.free, s.free_page) / GB if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(s)) else None
    with contextlib.suppress(OSError, ValueError, IndexError), open("/proc/meminfo", encoding="ascii") as f:
        rows = {x.split(":")[0]: x.split()[1] for x in f}
        return int(rows["MemAvailable"]) * 1024 / GB if "MemAvailable" in rows else None
    return None


def _gb(v: float) -> str:
    return f"{max(v, 0):.1f}".replace(".", ",")


# --- Lo que aprende -----------------------------------------------------------------------------------------------------------


class Ledger:
    """Cuánta memoria pidió de verdad cada clase de cálculo en este equipo, según el tamaño del caso. Si el archivo falta o está roto, se empieza de cero."""

    KEEP, KINDS = 10, 200  # medidas por clase, y clases

    def __init__(self) -> None:
        self.file: Path | None = None
        self.lock = threading.Lock()
        self.rows: dict[str, list[list[float]]] = {}  # clase → [tamaño, GB]

    def open(self, file: Path) -> None:
        with self.lock:
            self.file, self.rows = file, {}
            with contextlib.suppress(OSError, ValueError, AttributeError, TypeError):
                raw = json.loads(file.read_text("utf-8"))
                for kind, rows in raw.items():
                    good = [[float(s), float(g)] for s, g in rows if 0 < float(s) < 1e12 and 0 < float(g) < 4096]
                    if good:
                        self.rows[str(kind)] = good[-self.KEEP:]

    def note(self, kind: str, size: float, gb: float) -> None:
        if gb < SMALL / 4 or size <= 0:
            return
        with self.lock:
            rows = self.rows.pop(kind, [])
            # Del mismo tamaño queda lo más alto visto, que se olvida despacio: un pico raro no manda para siempre.
            near = [r for r in rows if abs(math.log(r[0] / size)) < 0.05]
            top = max([gb, *(0.9 * r[1] for r in near)])
            self.rows[kind] = [*(r for r in rows if r not in near), [size, round(top, 3)]][-self.KEEP:]
            while len(self.rows) > self.KINDS:
                self.rows.pop(next(iter(self.rows)))
            if self.file is None:
                return
            with contextlib.suppress(OSError):
                self.file.parent.mkdir(parents=True, exist_ok=True)
                half = self.file.with_suffix(f".{os.getpid()}.tmp")
                half.write_text(json.dumps(self.rows), "utf-8")
                half.replace(self.file)

    def guess(self, kind: str, size: float, shape: Callable[[float], float] = lambda s: s) -> float | None:
        """GB que pedirá, con un poco de margen; None si no hay medidas que valgan. `shape` dice cómo crece con el tamaño."""
        with self.lock:
            rows = sorted(self.rows.get(kind, []))
        close = [g for s, g in rows if abs(math.log(s / size)) < 0.25]
        if close:
            return 1.1 * max(close)
        under, over = [r for r in rows if r[0] < size], [r for r in rows if r[0] > size]
        if under and size / under[-1][0] < 30:
            s, g = under[-1]
            grown = g * max(1.0, shape(size) / max(shape(s), 1e-12))
            return 1.1 * (min(grown, over[0][1]) if over else grown)
        return 1.1 * over[0][1] if over else None


ledger = Ledger()


class Watch:
    """Mide lo que crece Agent3D y lo que piden los programas que lanza mientras dura un cálculo."""

    def __init__(self) -> None:
        self.start, self.top, self.out, self.alone = 0.0, 0.0, 0.0, True

    @property
    def peak(self) -> float:
        return (max(self.top - self.start, 0.0) if self.alone else 0.0) + self.out


_watching: list[Watch] = []
_mine = threading.local()
_bell = threading.Event()


def _look() -> None:
    while True:
        with _lock:
            if not _watching:
                _bell.clear()
            now = list(_watching)
        if not now:
            if not _bell.wait(30):
                with _lock:
                    if not _watching:
                        _look_thread[:] = []
                        return
            continue
        used = private()
        for w in now:
            w.top = max(w.top, used)
        time.sleep(0.1)


_look_thread: list[threading.Thread] = []


@contextlib.contextmanager
def watch() -> Iterator[Watch]:
    w = Watch()
    w.start = w.top = private()
    outer = getattr(_mine, "watches", [])
    with _lock:
        for o in _watching:
            if o not in outer:  # Dos cálculos a la vez: no se sabe de quién es lo que crece
                o.alone = w.alone = False
        _watching.append(w)
        if not _look_thread:
            _look_thread.append(threading.Thread(target=_look, name="agent3d-memoria", daemon=True))
            _look_thread[0].start()
        _bell.set()
    _mine.watches = [*outer, w]
    try:
        yield w
    finally:
        w.top = max(w.top, private())
        _mine.watches = outer
        with _lock:
            _watching.remove(w)


def outside(gb: float) -> None:
    """Un programa lanzado por el cálculo de este hilo llegó a pedir esto."""
    for w in getattr(_mine, "watches", []):
        w.out = max(w.out, gb)


class _Used(ctypes.Structure):
    _fields_ = [("cb", ctypes.c_ulong), ("faults", ctypes.c_ulong), *((n, ctypes.c_size_t) for n in ("top_ram", "ram", "a", "b", "c", "d", "paged", "top_paged", "private"))]


def private() -> float:
    """GB que tiene pedidos Agent3D ahora mismo; 0 si no se sabe."""
    if os.name == "nt":
        u = _Used(cb=ctypes.sizeof(_Used))
        k = ctypes.windll.kernel32
        return u.private / GB if k.K32GetProcessMemoryInfo(ctypes.c_void_p(-1), ctypes.byref(u), u.cb) else 0.0
    with contextlib.suppress(OSError, ValueError, IndexError), open("/proc/self/statm", encoding="ascii") as f:
        return int(f.read().split()[1]) * os.sysconf("SC_PAGE_SIZE") / GB
    return 0.0


class Family:
    """Un programa y todo lo que abra él: cuánta memoria llegaron a pedir juntos, y que no quede nada suelto al acabar. Solo en Windows."""

    def __init__(self, handle: int | None) -> None:
        self.job: Any = None
        if os.name != "nt" or not handle:
            return
        k = self.k = ctypes.WinDLL("kernel32", use_last_error=True)
        k.CreateJobObjectW.restype = ctypes.c_void_p
        job = k.CreateJobObjectW(None, None)
        if not job:
            return
        limits = (ctypes.c_ubyte * 144)()  # JOBOBJECT_EXTENDED_LIMIT_INFORMATION en 64 bits
        ctypes.c_uint32.from_buffer(limits, 16).value = 0x2000  # al cerrar el grupo, se cierran todos
        k.SetInformationJobObject(ctypes.c_void_p(job), 9, limits, 144)
        if k.AssignProcessToJobObject(ctypes.c_void_p(job), ctypes.c_void_p(handle)):
            self.job = ctypes.c_void_p(job)
        else:
            k.CloseHandle(ctypes.c_void_p(job))

    def close(self) -> float:
        """GB que pidieron como mucho."""
        if self.job is None:
            return 0.0
        limits = (ctypes.c_ubyte * 144)()
        ok = self.k.QueryInformationJobObject(self.job, 9, limits, 144, None)
        self.k.CloseHandle(self.job)
        self.job = None
        return ctypes.c_size_t.from_buffer(limits, 136).value / GB if ok else 0.0


@contextlib.contextmanager
def job_room(kind: str, size: float, job: Any = None) -> Iterator[None]:
    """Un trabajo entero. Si por lo visto otras veces va a pedir mucho, antes se suelta lo que se pueda recalcular y se espera turno. No se niega aquí:
    el resultado puede estar ya guardado; quien se niega es el paso que de verdad pide la memoria."""
    need = ledger.guess(kind, size)
    if need is not None and need >= SMALL and free() is not None and _left() < need:
        clean()
        told = False
        while _taken and _left() < need:
            if job is not None:
                job.check()
                if not told:
                    job.progress(None, WAITING)
                    told = True
            time.sleep(0.5)
    with watch() as w:
        yield
    if w.alone or w.out:
        ledger.note(kind, size, w.peak)


WAITING = "Esperando a que acabe otro cálculo: no hay memoria para los dos"


def _left() -> float:
    return (free() or 0.0) - SPARE - sum(_taken.values())


def clean() -> None:
    """Suelta lo guardado que se puede volver a calcular."""
    for c in cleaners:
        c()
    gc.collect()


@contextlib.contextmanager
def room(need: float, job: Any = None, hint: str = "Cierra otros programas y repite, o usa `quality` = draft.", kind: str | None = None) -> Iterator[None]:
    """Guarda sitio para un cálculo de `need` GB mientras dura. Con `kind`, `need` es solo la primera estimación: se mide lo que pide de verdad y la
    próxima vez se corrige con eso."""
    first = need
    if kind is not None and (seen := ledger.guess(kind, first)) is not None:
        need = min(max(seen, first / 4), first * 4)
    if kind is None:
        with _room(need, job, hint):
            yield
        return
    with _room(need, job, hint), watch() as w:
        yield
    if w.alone or w.out:
        ledger.note(kind, first, w.peak)


@contextlib.contextmanager
def _room(need: float, job: Any, hint: str) -> Iterator[None]:
    if need < SMALL or free() is None:
        yield
        return
    me, cleaned, told = object(), False, False
    while True:
        with _lock:
            left = _left()
            if left >= need:
                _taken[id(me)] = need
                break
            busy = bool(_taken)
        if not cleaned:
            clean()
            cleaned = True
        elif busy:
            if job is not None:
                job.check()
                if not told:
                    job.progress(None, WAITING)
                    told = True
            time.sleep(0.5)
        else:
            raise A3DError("low_memory", f"Este cálculo pide unos {_gb(need)} GB de memoria y solo se pueden usar {_gb(left)}. No se ha empezado.", status=507, hint=hint,
                           details={"needs_gb": round(need, 2), "free_gb": round(left, 2)})
    try:
        yield
    finally:
        with _lock:
            _taken.pop(id(me), None)
