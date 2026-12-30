"""Lo caro de calcular, guardado en el disco del equipo para no repetirlo en otra sesión.

Todo lo de aquí se puede volver a calcular: si falta, está roto o es de otra versión del programa, se ignora. Cada cosa se pide por una huella de todo
aquello de lo que depende. Hay un límite de tamaño y se tira primero lo que más tiempo lleva sin usarse.
"""

from __future__ import annotations

import hashlib
import importlib.metadata
import logging
import os
import threading
from functools import lru_cache
from pathlib import Path

log = logging.getLogger("agent3d.shelf")
MB = 1024 * 1024
MARK = b"A3DS1"


@lru_cache(maxsize=1)
def build_stamp() -> str:
    """Cambia si cambia el código que fabrica las piezas o el núcleo de CAD: lo guardado por otro no vale."""
    root = Path(__file__).resolve().parents[1]
    total = hashlib.sha1()
    for folder in ("core", "plugins/forge", "plugins/retouch"):
        for file in sorted((root / folder).rglob("*.py")):
            total.update(str(file.relative_to(root)).encode())
            total.update(file.read_bytes())
    for name in ("build123d", "nanocct", "cadquery-ocp", "manifold3d", "numpy"):
        try:
            total.update(f"{name} {importlib.metadata.version(name)}".encode())
        except importlib.metadata.PackageNotFoundError:
            continue
    return total.hexdigest()


class Shelf:
    def __init__(self, folder: Path, limit: float = 256 * MB) -> None:
        self.folder, self.limit = folder, limit
        self.lock = threading.Lock()
        self.known: dict[str, int] | None = None  # Lo que hay, del menos al más reciente, y cuánto ocupa

    @staticmethod
    def name(*parts: object) -> str:
        return hashlib.sha1(repr((build_stamp(), *parts)).encode()).hexdigest()

    def _index(self) -> dict[str, int]:
        if self.known is None:
            found = []
            try:
                for entry in os.scandir(self.folder):
                    if entry.name.endswith(".bin"):
                        s = entry.stat()
                        found.append((s.st_mtime, entry.name[:-4], s.st_size))
            except OSError:
                pass
            self.known = {n: size for _, n, size in sorted(found)}
        return self.known

    def _file(self, name: str) -> Path:
        return self.folder / f"{name}.bin"

    def __contains__(self, name: str) -> bool:
        with self.lock:
            return name in self._index()

    def get(self, name: str) -> bytes | None:
        """Lo guardado, o None. Lleva su suma: un archivo a medias no llega nunca al núcleo de CAD."""
        with self.lock:
            size = self._index().get(name)
            if size is None:
                return None
        file = self._file(name)
        try:
            raw = file.read_bytes()
            os.utime(file)
        except OSError:
            raw = b""
        head = len(MARK) + 20
        if raw[: len(MARK)] != MARK or hashlib.sha1(raw[head:]).digest() != raw[len(MARK):head]:
            self.drop(name)
            return None
        with self.lock:
            index = self._index()
            index[name] = index.pop(name, size)
        return raw[head:]

    def put(self, name: str, data: bytes) -> None:
        if len(data) > self.limit / 4:
            return
        file = self._file(name)
        temp = file.with_suffix(f".{os.getpid()}-{threading.get_ident()}.tmp")
        try:
            self.folder.mkdir(parents=True, exist_ok=True)
            temp.write_bytes(MARK + hashlib.sha1(data).digest() + data)
            os.replace(temp, file)
        except OSError:  # Disco lleno, o dos Agent3D a la vez: guardar es solo una ayuda
            log.debug("No se pudo guardar %s", name, exc_info=True)
            temp.unlink(missing_ok=True)
            return
        with self.lock:
            index = self._index()
            index.pop(name, None)
            index[name] = len(data)
            gone, total = [], sum(index.values())
            for k, size in index.items():
                if total <= self.limit:
                    break
                gone.append(k)
                total -= size
        for k in gone:
            self.drop(k)

    def drop(self, name: str) -> None:
        with self.lock:
            self._index().pop(name, None)
        try:
            self._file(name).unlink(missing_ok=True)
        except OSError:
            pass
