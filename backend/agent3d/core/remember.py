"""Resultados de cálculos caros, guardados en el equipo por todo aquello de lo que dependen.

Cada uno se pide por una huella de sus datos exactos (forma, sitio, límites) y del código que lo calcula. Si cambia cualquiera de ellos la huella es otra y se
calcula de nuevo: nunca se busca «lo último de esta pieza». Así, tras cambiar una tapa, solo se miden otra vez las parejas donde está la tapa.
"""

from __future__ import annotations

import hashlib
import importlib.metadata
import io
import json
import weakref
from collections.abc import Callable
from functools import lru_cache
from pathlib import Path
from typing import TYPE_CHECKING, Any

import numpy as np

from .geometry import GeometryStore
from .models import Geometry, Pose
from .shelf import Shelf, build_stamp

if TYPE_CHECKING:
    from collections.abc import Iterable

shelf: Shelf | None = None  # Lo pone Runtime al arrancar

_marks: weakref.WeakKeyDictionary[GeometryStore, dict[str, tuple[Geometry, str]]] = weakref.WeakKeyDictionary()


@lru_cache(maxsize=1)
def _stamp() -> str:
    """Cambia con cualquier cambio del programa o de las bibliotecas que miden."""
    root = Path(__file__).resolve().parents[1]
    total = hashlib.sha1(build_stamp().encode())
    for file in sorted((root / "plugins").rglob("*.py")):
        total.update(str(file.relative_to(root)).encode())
        total.update(file.read_bytes())
    for name in ("scipy", "python-fcl", "trimesh"):
        try:
            total.update(f"{name} {importlib.metadata.version(name)}".encode())
        except importlib.metadata.PackageNotFoundError:
            continue
    return total.hexdigest()


def mark(store: GeometryStore, gid: str) -> str:
    """Huella de una forma: su malla y sus medidas enteras. El id no basta, porque sale de áreas redondeadas."""
    known, meta = _marks.setdefault(store, {}), store.meta(gid)
    kept = known.get(gid)
    if kept is None or kept[0] is not meta:
        mesh = store.mesh(gid)
        h = hashlib.sha1(meta.model_dump_json(exclude={"name"}).encode())
        for a in (mesh.positions, mesh.indices):
            h.update(np.ascontiguousarray(a).tobytes())
        h.update(repr(mesh.faces).encode())
        kept = known[gid] = meta, h.hexdigest()
    return kept[1]


def placed(store: GeometryStore, gid: str, pose: Pose) -> tuple[Any, ...]:
    return mark(store, gid), tuple(pose.position), tuple(pose.quat)


def _name(kind: str, key: Iterable[Any]) -> str:
    h = hashlib.sha1(f"{_stamp()}|{kind}".encode())
    for part in key:
        if isinstance(part, np.ndarray):
            h.update(f"|{part.dtype}{part.shape}|".encode())
            h.update(np.ascontiguousarray(part).tobytes())
        else:
            h.update(f"|{part!r}".encode())
    return h.hexdigest()


def recall[T](kind: str, key: Iterable[Any], make: Callable[[], T]) -> T:
    """Lo guardado para esa clave o, si no está, lo que dé `make`, que se guarda. Solo valores que pasan por JSON sin cambiar. Un error no se guarda."""
    if shelf is None:
        return make()
    name = _name(kind, key)
    if (raw := shelf.get(name)) is not None:
        return json.loads(raw)
    value = make()
    shelf.put(name, json.dumps(value, ensure_ascii=False).encode())
    return value


def recall_arrays(kind: str, key: Iterable[Any], make: Callable[[], dict[str, np.ndarray]]) -> dict[str, np.ndarray]:
    """Lo mismo para tablas de números."""
    if shelf is None:
        return make()
    name = _name(kind, key)
    if (raw := shelf.get(name)) is not None:
        with np.load(io.BytesIO(raw), allow_pickle=False) as data:
            return {k: data[k] for k in data.files}
    value = make()
    out = io.BytesIO()
    np.savez(out, **value)
    shelf.put(name, out.getvalue())
    return value
