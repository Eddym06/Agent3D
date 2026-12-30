"""Lo caro de calcular, guardado en el disco del equipo para no repetirlo en otra sesión.

Todo lo de aquí se puede volver a calcular: si falta, está roto o es de otra versión del programa, se ignora. Cada cosa se pide por una huella de todo
aquello de lo que depende. Hay un límite de tamaño y se tira primero lo que más tiempo lleva sin usarse.
"""

from __future__ import annotations

import contextlib
import hashlib
import importlib.metadata
import logging
import sqlite3
import threading
import time
from functools import lru_cache
from pathlib import Path

log = logging.getLogger("agent3d.shelf")
MB = 1024 * 1024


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
    """Un solo archivo SQLite: crear miles de archivos sueltos en Windows es lento. Lo nuevo se escribe aparte, por tandas, sin hacer esperar a nadie."""

    def __init__(self, file: Path, limit: float = 256 * MB) -> None:
        self.file, self.limit = file, limit
        self.lock = threading.RLock()  # La base
        self.queue: dict[str, bytes] = {}  # Lo que aún no está escrito
        self.more, self.closed = threading.Condition(), False
        self.db: sqlite3.Connection | None = None
        self.writer: threading.Thread | None = None

    @staticmethod
    def name(*parts: object) -> str:
        return hashlib.sha1(repr((build_stamp(), *parts)).encode()).hexdigest()

    def _open(self) -> sqlite3.Connection:
        if self.db is None:
            self.file.parent.mkdir(parents=True, exist_ok=True)
            db = sqlite3.connect(self.file, check_same_thread=False, timeout=2, isolation_level=None)
            try:
                db.execute("PRAGMA journal_mode=WAL")
                db.execute("PRAGMA synchronous=NORMAL")
                db.execute("CREATE TABLE IF NOT EXISTS kept (name TEXT PRIMARY KEY, used REAL, size INTEGER, sum BLOB, data BLOB)")
                db.execute("CREATE INDEX IF NOT EXISTS by_use ON kept (used)")
            except sqlite3.Error:
                db.close()  # Con él abierto, Windows no deja tirar el archivo
                raise
            self.db = db
        return self.db

    def _broken(self, exc: Exception) -> None:
        """Base dañada: se tira y se empieza otra. Ocupada por otro Agent3D o disco lleno: se deja estar."""
        log.debug("Lo guardado en disco no está disponible: %s", exc)
        if isinstance(exc, sqlite3.OperationalError):
            return
        with self.lock:
            self._shut()
            for end in ("", "-wal", "-shm"):
                with contextlib.suppress(OSError):
                    Path(f"{self.file}{end}").unlink(missing_ok=True)

    def _shut(self) -> None:
        if self.db is not None:
            with contextlib.suppress(sqlite3.Error):
                self.db.close()
            self.db = None

    def __contains__(self, name: str) -> bool:
        with self.more:
            if name in self.queue:
                return True
        return bool(self.known([name]))

    def known(self, names: list[str]) -> set[str]:
        """Cuáles de esos están."""
        with self.more:
            out = {n for n in names if n in self.queue}
        if not self.file.exists():
            return out
        try:
            with self.lock:
                db = self._open()
                for k in range(0, len(names), 500):
                    some = names[k:k + 500]
                    out |= {n for n, in db.execute(f"SELECT name FROM kept WHERE name IN ({','.join('?' * len(some))})", some)}  # noqa: S608 - solo interrogantes
        except sqlite3.Error as exc:
            self._broken(exc)
        return out

    def get(self, name: str) -> bytes | None:
        """Lo guardado, o None. Lleva su suma: algo a medias no llega nunca al núcleo de CAD."""
        with self.more:
            if name in self.queue:
                return self.queue[name]
        if not self.file.exists():
            return None
        try:
            with self.lock:
                db = self._open()
                row = db.execute("SELECT sum, data, used FROM kept WHERE name = ?", (name,)).fetchone()
                if row is None:
                    return None
                if hashlib.sha1(row[1]).digest() != row[0]:
                    db.execute("DELETE FROM kept WHERE name = ?", (name,))
                    return None
                if time.time() - row[2] > 3600:
                    db.execute("UPDATE kept SET used = ? WHERE name = ?", (time.time(), name))
                return bytes(row[1])
        except (sqlite3.Error, TypeError) as exc:
            self._broken(exc)
            return None

    def put(self, name: str, data: bytes) -> None:
        if len(data) > self.limit / 4:
            return
        with self.more:
            if self.closed:
                return
            self.queue[name] = data
            if self.writer is None:
                self.writer = threading.Thread(target=self._write, name="agent3d-guardado", daemon=True)
                self.writer.start()
            self.more.notify()

    def _write(self) -> None:
        while True:
            with self.more:
                while not self.queue and not self.closed:
                    if not self.more.wait(20):
                        self.writer = None  # Un hilo parado sobra: el próximo `put` abre otro
                        return
                if not self.queue:
                    return
                if not self.closed:
                    self.more.wait(0.3)  # Un momento, por si vienen más: se escriben juntos
                batch = dict(self.queue)
            self._save(batch)
            with self.more:
                for k, v in batch.items():
                    if self.queue.get(k) is v:
                        del self.queue[k]
                self.more.notify_all()

    def _save(self, batch: dict[str, bytes]) -> None:
        try:
            with self.lock:
                db, now = self._open(), time.time()
                db.execute("BEGIN IMMEDIATE")
                try:
                    db.executemany("INSERT OR REPLACE INTO kept VALUES (?, ?, ?, ?, ?)", [(k, now, len(v), hashlib.sha1(v).digest(), v) for k, v in batch.items()])
                    extra = db.execute("SELECT TOTAL(size) FROM kept").fetchone()[0] - self.limit
                    if extra > 0:
                        gone = []
                        for name, size in db.execute("SELECT name, size FROM kept ORDER BY used, rowid"):
                            if extra <= -0.1 * self.limit:  # De paso se deja aire, para no podar en cada escritura
                                break
                            gone.append((name,))
                            extra -= size
                        db.executemany("DELETE FROM kept WHERE name = ?", gone)
                    db.execute("COMMIT")
                except BaseException:
                    with contextlib.suppress(sqlite3.Error):
                        db.execute("ROLLBACK")
                    raise
        except sqlite3.Error as exc:
            self._broken(exc)

    def flush(self, timeout: float = 10) -> None:
        end = time.monotonic() + timeout
        with self.more:
            while self.queue and self.writer is not None and (left := end - time.monotonic()) > 0:
                self.more.wait(left)

    def close(self) -> None:
        with self.more:
            self.closed = True
            self.more.notify_all()
            writer = self.writer
        if writer is not None:
            writer.join(10)
        with self.lock:
            self._shut()
