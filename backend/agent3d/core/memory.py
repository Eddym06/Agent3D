"""Cuánta memoria queda, mirada antes de empezar un cálculo grande.

Agent3D no aparta memoria de antemano: la pide según trabaja. Si no queda, un cálculo largo moría a medias o el equipo entero se arrastraba. Aquí
cada cálculo grande dice cuánto va a pedir. Si cabe, sigue; si la tiene otro cálculo, espera su turno; si no cabe ni así, se niega antes de empezar y dice cuánto falta.
"""

from __future__ import annotations

import contextlib
import ctypes
import gc
import os
import threading
import time
from collections.abc import Callable, Iterator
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


@contextlib.contextmanager
def room(need: float, job: Any = None, hint: str = "Cierra otros programas y repite, o usa `quality` = draft.") -> Iterator[None]:
    """Guarda sitio para un cálculo de `need` GB mientras dura."""
    if need < SMALL or free() is None:
        yield
        return
    me, cleaned, told = object(), False, False
    while True:
        with _lock:
            left = (free() or 0.0) - SPARE - sum(_taken.values())
            if left >= need:
                _taken[id(me)] = need
                break
            busy = bool(_taken)
        if not cleaned:
            for clean in cleaners:
                clean()
            gc.collect()
            cleaned = True
        elif busy:
            if job is not None:
                job.check()
                if not told:
                    job.progress(None, "Esperando a que acabe otro cálculo: no hay memoria para los dos")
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
